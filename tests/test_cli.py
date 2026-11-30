"""CLI behaviour with a fake Restart Manager, so these run on every OS."""
import io, json, os, tempfile, unittest
from unittest import mock

from lumio_unlock import cli, rm


def proc(pid, name="WINWORD.EXE", typ="application", exe=r"C:\Office\WINWORD.EXE"):
    return {"pid": pid, "name": name, "type": typ, "service": None, "exe": exe}


class Fake:
    """Pretends to be Windows with some programs holding a file."""
    def __init__(self, holders):
        self.holders = list(holders)
        self.killed = []

    def lockers(self, paths):
        return [dict(p) for p in self.holders]

    def run(self, cmd, **kw):
        pid = int(cmd[2]); self.killed.append(pid)
        self.holders = [p for p in self.holders if p["pid"] != pid]
        return mock.Mock(returncode=0, stdout="", stderr="")


def invoke(argv, fake, stdin="", exe=r"C:\x.exe", **kw):
    out = io.StringIO()
    with mock.patch.object(rm, "IS_WINDOWS", True), mock.patch.object(rm, "lockers", fake.lockers), \
         mock.patch.object(rm, "exe_path", lambda pid: exe), mock.patch("subprocess.run", fake.run), \
         mock.patch("builtins.input", lambda _="": stdin), mock.patch("sys.stderr", io.StringIO()) as err:
        code = cli.main(argv, out=out, sleep=lambda s: None, **kw)
    return code, out.getvalue(), err.getvalue()


class T(unittest.TestCase):
    def setUp(self):
        d = tempfile.mkdtemp()
        self.f = os.path.join(d, "report.docx")
        open(self.f, "w").close()

    def test_free_exit_0(self):
        code, out, _ = invoke([self.f], Fake([]))
        self.assertEqual(code, 0)
        self.assertIn("Nothing is holding it open", out)

    def test_locked_exit_1_and_lists_program(self):
        code, out, _ = invoke([self.f], Fake([proc(1234)]))
        self.assertEqual(code, 1)
        self.assertIn("WINWORD.EXE", out)
        self.assertIn("1234", out)

    def test_json_shape(self):
        code, out, _ = invoke([self.f, "--json"], Fake([proc(1234)]))
        d = json.loads(out)
        self.assertEqual(code, 1)
        self.assertTrue(d["locked"]); self.assertEqual(d["count"], 1)
        h = d["holders"][0]
        self.assertEqual((h["pid"], h["name"], h["protected"]), (1234, "WINWORD.EXE", False))

    def test_json_free(self):
        code, out, _ = invoke([self.f, "--json"], Fake([]))
        d = json.loads(out)
        self.assertEqual((code, d["locked"], d["holders"]), (0, False, []))

    def test_missing_path_is_error_not_free(self):
        code, out, err = invoke([self.f + ".nope"], Fake([]))
        self.assertEqual(code, 2)
        self.assertIn("no such file", err)
        code, out, _ = invoke([self.f + ".nope", "--json"], Fake([]))
        self.assertEqual(code, 2)
        self.assertIn("error", json.loads(out))

    def test_quiet_prints_nothing(self):
        code, out, err = invoke([self.f, "-q"], Fake([proc(5)]))
        self.assertEqual((code, out), (1, ""))

    def test_protected_flag(self):
        _, out, _ = invoke([self.f, "--json"], Fake([proc(8, "svchost.exe", "service")]))
        self.assertTrue(json.loads(out)["holders"][0]["protected"])

    def test_kill_refuses_protected(self):
        fake = Fake([proc(1234), proc(8, "svchost.exe", "service")])
        code, _, err = invoke([self.f, "--kill", "--yes"], fake)
        self.assertEqual(code, 3)
        self.assertEqual(fake.killed, [])
        self.assertIn("svchost.exe", err)

    def test_kill_asks_and_declines(self):
        fake = Fake([proc(1234)])
        code, _, _ = invoke([self.f, "--kill"], fake, stdin="n")
        self.assertEqual((code, fake.killed), (1, []))

    def test_kill_yes_frees_it(self):
        fake = Fake([proc(1234)])
        code, out, _ = invoke([self.f, "--kill", "--yes"], fake)
        self.assertEqual((code, fake.killed), (0, [1234]))
        self.assertIn("Now free", out)

    def test_kill_json_needs_yes(self):
        fake = Fake([proc(1234)])
        code, _, _ = invoke([self.f, "--kill", "--json"], fake)
        self.assertEqual((code, fake.killed), (2, []))

    def test_kill_json_reports_closed(self):
        fake = Fake([proc(1234)])
        code, out, _ = invoke([self.f, "--kill", "--yes", "--json"], fake)
        d = json.loads(out)
        self.assertEqual((code, d["closed"], d["locked"]), (0, [1234], False))

    def test_never_kills_own_pid(self):
        fake = Fake([proc(os.getpid())])
        code, _, _ = invoke([self.f, "--kill", "--yes"], fake)
        self.assertEqual((code, fake.killed), (3, []))

    def test_wait_until_free(self):
        fake = Fake([proc(7)])
        calls = {"n": 0}
        orig = fake.lockers
        def lockers(paths):
            calls["n"] += 1
            return orig(paths) if calls["n"] < 3 else []
        fake.lockers = lockers
        t = iter(range(0, 100))
        code, out, _ = invoke([self.f, "--wait", "30"], fake, now=lambda: next(t))
        self.assertEqual(code, 0)
        self.assertGreaterEqual(calls["n"], 3)

    def test_wait_times_out(self):
        t = iter(range(0, 100))
        code, _, _ = invoke([self.f, "--wait", "3"], Fake([proc(7)]), now=lambda: next(t))
        self.assertEqual(code, 1)

    def test_kill_and_wait_together_rejected(self):
        code, _, err = invoke([self.f, "--kill", "--wait", "5"], Fake([]))
        self.assertEqual(code, 2)

    def test_folder_scan_uses_files_inside(self):
        d = tempfile.mkdtemp(); open(os.path.join(d, "a.txt"), "w").close()
        seen = []
        fake = Fake([proc(9)])
        orig = fake.lockers
        fake.lockers = lambda paths: (seen.extend(paths), orig(paths))[1]
        invoke([d], fake)
        self.assertEqual([os.path.basename(p) for p in seen], ["a.txt"])

    def _big_folder(self, n):
        d = tempfile.mkdtemp()
        for i in range(n):
            open(os.path.join(d, f"f{i}.txt"), "w").close()
        return d

    def test_exactly_at_limit_is_not_truncated(self):
        d = self._big_folder(5)
        with mock.patch.object(rm, "MAX_FILES", 5):
            code, out, _ = invoke([d, "--json"], Fake([proc(9)]))
        self.assertFalse(json.loads(out)["truncated"])

    def test_over_limit_is_truncated(self):
        d = self._big_folder(6)
        with mock.patch.object(rm, "MAX_FILES", 5):
            code, out, _ = invoke([d, "--json"], Fake([proc(9)]))
        self.assertTrue(json.loads(out)["truncated"])

    def test_kill_refused_when_truncated(self):
        d = self._big_folder(6)
        fake = Fake([proc(9)])
        with mock.patch.object(rm, "MAX_FILES", 5):
            code, out, _ = invoke([d, "--kill", "--yes", "--json"], fake)
        self.assertEqual(code, 2)
        self.assertIn("refused", json.loads(out)["error"])
        self.assertEqual(fake.killed, [])

    def test_truncated_human_output_warns(self):
        d = self._big_folder(6)
        with mock.patch.object(rm, "MAX_FILES", 5):
            code, out, _ = invoke([d], Fake([]))
        self.assertIn("only the first 5 files", out)

    def test_denylist_protects_by_name_even_if_rm_says_application(self):
        for n, exe in [("Windows Logon", r"C:\Windows\System32\winlogon.exe"),
                       ("x", r"C:\Windows\System32\LSASS.EXE"), ("Service Host", r"C:\Windows\System32\svchost.exe"),
                       ("MsMpEng.exe", r"C:\ProgramData\x\MsMpEng.exe")]:
            fake = Fake([proc(500, name=n, typ="application", exe=exe)])
            code, out, _ = invoke([self.f, "--kill", "--yes", "--json"], fake, exe=exe)
            self.assertEqual(code, 3, n)
            self.assertEqual(fake.killed, [], n)

    def test_system32_exe_is_protected(self):
        for exe in [r"C:\Windows\System32\notepad.exe", r"c:\windows\system32\wbem\x.exe",
                    r"C:\WINDOWS\SysWOW64\foo.exe"]:
            fake = Fake([proc(600, name="Something", exe=exe)])
            code, out, _ = invoke([self.f, "--kill", "--yes", "--json"], fake, exe=exe)
            self.assertEqual(code, 3, exe)
            self.assertEqual(fake.killed, [], exe)

    def test_system32_lookalike_not_protected(self):
        for exe in [r"C:\Users\me\System32\a.exe", r"C:\Windows\System32x\a.exe", r"D:\Tools\Windows\System32\a.exe"]:
            fake = Fake([proc(601, name="Thing", exe=exe)])
            code, out, _ = invoke([self.f, "--kill", "--yes", "--json"], fake, exe=exe)
            self.assertEqual(code, 0, exe)

    def test_normal_program_not_denied(self):
        fake = Fake([proc(500, name="Notepad", exe=r"C:\Windows\notepad.exe")])
        code, out, _ = invoke([self.f, "--kill", "--yes", "--json"], fake, exe=r"C:\Windows\notepad.exe")
        self.assertEqual(code, 0)


if __name__ == "__main__":
    unittest.main()
