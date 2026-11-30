# Changelog

## 0.1.0

- Find the programs holding a file or folder open, through the Windows Restart Manager.
- One JSON object (`--json`), `-q`, and stable exit codes: 0 free, 1 locked, 2 error, 3 protected program refused.
- `--wait SECONDS` for build and deploy scripts.
- `--kill` with confirmation, refusing services, Explorer and critical processes; re-checks afterwards.
- A path that does not exist is an error, never reported as free.
