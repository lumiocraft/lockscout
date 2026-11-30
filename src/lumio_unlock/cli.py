from __future__ import annotations

import argparse
import json
import subprocess
import sys

from . import __version__
from . import rm


def collect(path):
    seen = {}
    targets = rm.expand_targets(path)
    # Restart Manager copes with batches; keep them modest.
    for i in range(0, len(targets), 200):
        for p in rm.lockers(targets[i:i + 200]):
            seen.setdefault(p["pid"], p)
    for p in seen.values():
        p["exe"] = rm.exe_path(p["pid"])
    return sorted(seen.values(), key=lambda p: p["pid"])


def main(argv=None):
    ap = argparse.ArgumentParser(prog="lumio-unlock",
        description="Find which programs hold a file or folder open on Windows.")
    ap.add_argument("path", help="file or folder")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--kill", action="store_true",
                    help="close the listed programs with taskkill /F (asks first unless --yes)")
    ap.add_argument("--yes", action="store_true", help="do not ask before --kill")
    ap.add_argument("--version", action="version", version=__version__)
    a = ap.parse_args(argv)
    if not rm.IS_WINDOWS:
        print("lumio-unlock works on Windows only (it uses the Restart Manager API).", file=sys.stderr)
        return 2
    try:
        procs = collect(a.path)
    except OSError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    if a.json:
        print(json.dumps(procs, indent=2))
    elif not procs:
        print("Nothing is holding it open.")
    else:
        print(f"{len(procs)} program(s) holding {a.path}:\n")
        for p in procs:
            print(f"  PID {p['pid']:<7} {p['name']}  [{p['type']}]")
            if p.get("exe"):
                print(f"              {p['exe']}")
    if a.kill and procs:
        crit = [p for p in procs if p["type"] in ("critical", "service", "explorer")]
        if crit:
            print("\nRefusing to kill services, explorer or critical processes: "
                  + ", ".join(f"{p['name']} ({p['pid']})" for p in crit), file=sys.stderr)
            return 3
        if not a.yes and input("\nClose these programs? Unsaved work in them is lost. [y/N] ").strip().lower() != "y":
            return 1
        for p in procs:
            subprocess.run(["taskkill", "/PID", str(p["pid"]), "/F"], check=False)
    return 1 if procs else 0


if __name__ == "__main__":
    sys.exit(main())
