from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time

from . import __version__
from . import rm

PROTECTED = ("critical", "service", "explorer")
# Names Windows itself relies on. Restart Manager classification is not trusted alone.
DENY_NAMES = {"csrss", "wininit", "winlogon", "lsass", "smss", "services", "svchost", "dwm",
              "system", "registry", "msmpeng", "explorer"}


def _base(s):
    s = (s or "").replace("/", "\\").rsplit("\\", 1)[-1].lower()
    return s[:-4] if s.endswith(".exe") else s


def _in_system32(exe):
    """True when exe lives under %SystemRoot%\\System32 (or SysWOW64). Case-insensitive."""
    if not exe:
        return False
    root = os.environ.get("SystemRoot") or os.environ.get("windir") or r"C:\Windows"
    norm = lambda s: s.replace("/", "\\").rstrip("\\").lower()
    e = norm(exe)
    return any(e.startswith(norm(root) + "\\" + d + "\\") for d in ("system32", "syswow64"))


def collect(path):
    """Every program holding path (or any file inside it) open."""
    seen = {}
    targets, truncated = rm.scan_targets(path)
    # Restart Manager copes with batches; keep them modest.
    for i in range(0, len(targets), 200):
        for p in rm.lockers(targets[i:i + 200]):
            seen.setdefault(p["pid"], p)
    for p in seen.values():
        p["exe"] = rm.exe_path(p["pid"])
        p["protected"] = (p["type"] in PROTECTED or p["pid"] in (0, 4, os.getpid())
                          or _base(p["name"]) in DENY_NAMES or _base(p.get("exe")) in DENY_NAMES
                          or _in_system32(p.get("exe")))
    return sorted(seen.values(), key=lambda p: p["pid"]), truncated


def _report(path, procs, truncated=False):
    return {"path": os.path.abspath(path), "locked": bool(procs), "count": len(procs),
            "truncated": truncated,
            "holders": procs}


def _print_human(path, procs, out):
    if not procs:
        print("Nothing is holding it open.", file=out)
        return
    print(f"{len(procs)} program(s) holding {path}:\n", file=out)
    for p in procs:
        flag = "  (protected)" if p.get("protected") else ""
        print(f"  PID {p['pid']:<7} {p['name']}  [{p['type']}]{flag}", file=out)
        if p.get("exe"):
            print(f"              {p['exe']}", file=out)


def _fail(msg, as_json, out=None):
    if as_json:
        print(json.dumps({"error": msg}), file=out or sys.stdout)
    else:
        print(f"error: {msg}", file=sys.stderr)
    return 2


def main(argv=None, out=None, sleep=time.sleep, now=time.monotonic):
    out = out or sys.stdout
    ap = argparse.ArgumentParser(prog="lumio-unlock",
        description="Find which programs hold a file or folder open on Windows. "
                    "Exit codes: 0 free, 1 locked, 2 error, 3 refused to close a protected program.")
    ap.add_argument("path", help="file or folder")
    ap.add_argument("--json", action="store_true", help="print one JSON object (also for errors)")
    ap.add_argument("-q", "--quiet", action="store_true", help="print nothing, only set the exit code")
    ap.add_argument("--wait", type=float, metavar="SECONDS",
                    help="keep checking until nothing holds it (exit 0) or the time runs out (exit 1)")
    ap.add_argument("--kill", action="store_true",
                    help="close the listed programs with taskkill /F (asks first unless --yes)")
    ap.add_argument("--yes", action="store_true", help="do not ask before --kill")
    ap.add_argument("--version", action="version", version=__version__)
    a = ap.parse_args(argv)
    if a.kill and a.wait:
        return _fail("use either --kill or --wait, not both", a.json, out)
    if not rm.IS_WINDOWS:
        return _fail("lumio-unlock works on Windows only (it uses the Restart Manager API).", a.json, out)
    if not os.path.exists(a.path):
        return _fail(f"{a.path}: no such file or folder", a.json, out)
    try:
        procs, truncated = collect(a.path)
        if a.wait and procs:
            end = now() + a.wait
            while procs and now() < end:
                sleep(1)
                procs, truncated = collect(a.path)
    except OSError as e:
        return _fail(str(e), a.json, out)

    killed = []
    if a.kill and procs and truncated:
        return _fail(f"folder has more than {rm.MAX_FILES} files and only the first {rm.MAX_FILES} were checked, "
                     "so --kill is refused. Point it at a smaller folder or a single file.", a.json, out)
    if a.kill and procs:
        crit = [p for p in procs if p["protected"]]
        if crit:
            if not a.quiet:
                print(("" if a.json else "\n") + "Refusing to close services, explorer or critical programs: "
                      + ", ".join(f"{p['name']} ({p['pid']})" for p in crit), file=sys.stderr)
            if a.json:
                print(json.dumps(_report(a.path, procs, truncated), indent=2), file=out)
            return 3
        if not a.quiet and not a.json:
            _print_human(a.path, procs, out)
        if not a.yes:
            if a.quiet or a.json:
                return _fail("--kill needs --yes when output is quiet or JSON", a.json, out)
            if input("\nClose these programs? Unsaved work in them is lost. [y/N] ").strip().lower() != "y":
                return 1
        for p in procs:
            r = subprocess.run(["taskkill", "/PID", str(p["pid"]), "/F"], capture_output=True, text=True)
            if r.returncode == 0:
                killed.append(p["pid"])
            elif not a.quiet:
                print(f"could not close {p['name']} ({p['pid']}): {(r.stderr or r.stdout).strip()}", file=sys.stderr)
        sleep(0.5)
        try:
            procs, truncated = collect(a.path)
        except OSError as e:
            return _fail(str(e), a.json, out)
        if a.json:
            rep = _report(a.path, procs, truncated)
            rep["closed"] = killed
            print(json.dumps(rep, indent=2), file=out)
        elif not a.quiet:
            print(f"Closed {len(killed)} program(s). " + ("Now free." if not procs else "Still held by:"), file=out)
            if procs:
                _print_human(a.path, procs, out)
        return 1 if procs else 0

    if not a.quiet:
        if a.json:
            print(json.dumps(_report(a.path, procs, truncated), indent=2), file=out)
        else:
            _print_human(a.path, procs, out)
            if truncated:
                print(f"\nNote: only the first {rm.MAX_FILES} files in this folder were checked.", file=out)
    return 1 if procs else 0


if __name__ == "__main__":
    sys.exit(main())
