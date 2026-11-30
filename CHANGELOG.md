# Changelog

## 0.1.0

- Find the programs holding a file or folder open, through the Windows Restart Manager.
- One JSON object (`--json`), `-q`, and stable exit codes: 0 free, 1 locked, 2 error, 3 protected program refused.
- `--wait SECONDS` for build and deploy scripts.
- `--kill` with confirmation, refusing services, Explorer, critical processes and a built-in name list of Windows system programs and anything under System32/SysWOW64 (best-effort, unproven on real Windows); re-checks afterwards. Refused on folders with more than 2000 files (only the first 2000 are checked, `truncated` is exact).
- A path that does not exist is an error, never reported as free.
