# lumio-unlock

"The action can't be completed because the file is open in another program." Which program? Windows will not tell you.

`lumio-unlock` asks Windows itself (the Restart Manager API, the same one installers use) which programs hold a file or a whole folder open, and prints their name, PID and path. It works from a terminal or a script, with JSON output. It can close them too, but only after asking.

No dependencies. Windows 7 and newer, Python 3.8 or newer.

## Install

```
pip install git+https://github.com/botyoiu852/lumio-unlock
```

## Use

```
lumio-unlock C:\path\to\file.docx
lumio-unlock C:\Projects\site          # every file inside the folder
lumio-unlock report.xlsx --json        # for scripts
lumio-unlock report.xlsx --kill        # asks before closing the programs
```

Exit code is 0 when nothing holds it, 1 when something does, 2 on errors. That makes it easy to use in a build script before deleting or moving a folder.

## Safety

- It never kills anything unless you pass `--kill`, and then it asks (unless you add `--yes`).
- It refuses to kill services, Explorer and critical system processes.
- Unsaved work in a closed program is lost. Look at the list first.

## Screenshots

See the `docs` folder: real output captured from a Windows runner in CI.

## Develop

```
pip install -e .
python -m unittest discover -s tests -v
```

The tests include a real lock: the test opens a file and checks that its own process is reported. CI runs them on Windows.

MIT licensed. Made by Lumio.
