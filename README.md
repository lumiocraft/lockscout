# lockscout

[![CI](https://github.com/lumiocraft/lockscout/actions/workflows/ci.yml/badge.svg)](https://github.com/lumiocraft/lockscout/actions/workflows/ci.yml) [![License: MIT](https://img.shields.io/badge/license-MIT-2ea44f.svg)](LICENSE) ![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-2ea44f) ![Windows](https://img.shields.io/badge/platform-Windows-555555) [![Release](https://img.shields.io/github/v/release/lumiocraft/lockscout?color=555555)](https://github.com/lumiocraft/lockscout/releases)

"The action can't be completed because the file is open in another program." Which program? Windows will not tell you.

`lockscout` asks Windows itself (the Restart Manager API, the same one installers use) which programs hold a file or a whole folder open, and prints their name, PID and path. It works from a terminal or a script, with JSON output. It can close them too, but only after asking.

No dependencies. Windows 10 or newer with Python 3.10 or newer (what CI tests). Made to be used from scripts: one JSON object, stable exit codes, `--wait`.

## Install

```
pip install git+https://github.com/lumiocraft/lockscout
```

## Use

```
lockscout C:\path\to\file.docx
lockscout C:\Projects\site          # every file inside the folder
lockscout report.xlsx --json        # one JSON object, for scripts
lockscout report.xlsx -q            # no output, only the exit code
lockscout build --wait 60           # wait up to 60 s for the lock to clear
lockscout report.xlsx --kill        # asks before closing the programs
```

| Exit code | Meaning |
|---|---|
| 0 | nothing holds it open (or `--kill` / `--wait` freed it) |
| 1 | something still holds it, or you answered no, or `--wait` ran out |
| 2 | error: path does not exist, not Windows, bad options |
| 3 | `--kill` refused because a service, Explorer, a Windows system process or another protected program holds it |

A path that does not exist is an error (2), never "free", so a typo cannot pass a script check.

### In a script

```powershell
lockscout dist\app.exe --wait 30
if ($LASTEXITCODE -ne 0) { throw "app.exe is still in use" }
Remove-Item dist\app.exe
```

```powershell
$r = lockscout C:\Projects\site --json | ConvertFrom-Json
$r.holders | ForEach-Object { "$($_.name) $($_.pid) $($_.exe)" }
```

### JSON

Example shape, not a real capture (the real capture is in Screenshots below). It uses made-up values:

```json
{
  "path": "C:\\Users\\me\\report.docx",
  "locked": true,
  "count": 1,
  "truncated": false,
  "holders": [
    {"pid": 4120, "name": "Microsoft Word", "type": "application", "service": null,
     "exe": "C:\\Program Files\\Office\\WINWORD.EXE", "protected": false}
  ]
}
```

`truncated` is true when a folder has more than 2000 files and only the first 2000 were checked. Errors are `{"error": "..."}` with exit code 2. After `--kill --yes --json`, `closed` lists the PIDs that were ended.

## Safety

- It never kills anything unless you pass `--kill`, and then it asks (unless you add `--yes`; with `--json` or `-q` `--yes` is required, since nobody could answer).
- It refuses to kill anything Windows reports as a service, Explorer or critical process, anything on a built-in name list (csrss, wininit, winlogon, lsass, smss, services, svchost, dwm, System, Registry, MsMpEng, explorer), anything whose program file is under `%SystemRoot%\System32` or `SysWOW64`, PID 0 and 4, and itself. This protection list is best-effort and has not been proven on real Windows with a protected holder: only fake-Restart-Manager unit tests cover it. Do not treat it as a security boundary, and look at the list before using `--kill`. Programs that ship in the Windows system folder, such as classic Notepad and Windows PowerShell, count as protected, so close those yourself. One protected holder blocks the whole `--kill` (exit 3), nothing is closed.
- After `--kill` it checks again and reports what still holds the file.
- Unsaved work in a closed program is lost. Look at the list first.

## Screenshots

Real output from a `windows-latest` GitHub Actions runner. A separate program holds `demo-report.docx` open, and `lockscout` asks the Windows Restart Manager who it is. The runner's folder is shortened to `~` in the JSON image, nothing else is edited. The raw log is the `real-output` artifact of the CI run.

![Who holds the file](docs/locked.png)

![JSON for scripts](docs/json.png)

![Close the holder, then the file is free](docs/kill.png)

![A missing path is an error, not "free"](docs/missing.png)

## Limits

- Windows only. It reports what the Restart Manager reports: processes that hold a handle through the Win32 file APIs. Locks by the kernel itself (System, PID 4) show as protected.
- Processes of other users or elevated programs may be listed but cannot be closed without an administrator terminal. Closing then fails and the output says so.
- Folders: only the first 2000 files are checked. If a folder has more, `truncated` is true, the human output says so, and `--kill` is refused (exit 2) because it could not know what else holds the folder.
- Tested on a real runner only with a plain Python process holding a single file. Services, Explorer and other protected holders, programs run by another user or elevated, and real folder scans are covered by unit tests with a fake Restart Manager, not by a real-Windows run.

## Develop

```
pip install -e .
python -m unittest discover -s tests -v
```

The CLI logic (exit codes, JSON, `--wait`, kill rules) is tested on every OS with a fake Restart Manager. On Windows the tests also take a real lock and check that their own process is reported, and CI runs a demo with a separate program holding a file.

See [CONTRIBUTING.md](CONTRIBUTING.md), [CHANGELOG.md](CHANGELOG.md) and [SECURITY.md](SECURITY.md).

MIT licensed. Made by Lumio.

---

Made by Lumiocraft - https://github.com/lumiocraft
