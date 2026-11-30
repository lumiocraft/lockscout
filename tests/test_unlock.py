import os, subprocess, sys, tempfile, unittest
from lumio_unlock import rm
from lumio_unlock.cli import main

class Portable(unittest.TestCase):
    def test_expand_file(self):
        self.assertEqual(rm.expand_targets("x.txt"), ["x.txt"])

    def test_expand_folder(self):
        d = tempfile.mkdtemp()
        os.makedirs(os.path.join(d, "a"))
        open(os.path.join(d, "a", "f.txt"), "w").close()
        open(os.path.join(d, "g.txt"), "w").close()
        self.assertEqual(len(rm.expand_targets(d)), 2)

    @unittest.skipIf(os.name == "nt", "non-Windows message")
    def test_non_windows(self):
        self.assertEqual(main(["x"]), 2)

@unittest.skipUnless(os.name == "nt", "needs Windows Restart Manager")
class WindowsOnly(unittest.TestCase):
    def test_finds_own_process(self):
        d = tempfile.mkdtemp(); p = os.path.join(d, "locked.txt")
        with open(p, "w") as fh:
            fh.write("x")
            res = rm.lockers([p])
        self.assertIn(os.getpid(), [x["pid"] for x in res])

    def test_unlocked_is_empty(self):
        d = tempfile.mkdtemp(); p = os.path.join(d, "free.txt")
        open(p, "w").close()
        self.assertEqual(rm.lockers([p]), [])

    def test_cli_exit_codes(self):
        d = tempfile.mkdtemp(); p = os.path.join(d, "free.txt")
        open(p, "w").close()
        self.assertEqual(main([p]), 0)

if __name__ == "__main__":
    unittest.main()
