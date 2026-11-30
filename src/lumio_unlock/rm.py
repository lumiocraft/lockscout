"""Windows Restart Manager wrapper: which processes hold a file open."""
from __future__ import annotations

import os
import sys

IS_WINDOWS = os.name == "nt"
ERROR_MORE_DATA = 234
CCH_RM_SESSION_KEY = 33
CCH_RM_MAX_APP_NAME = 255
CCH_RM_MAX_SVC_NAME = 63

APP_TYPES = {0: "unknown", 1: "application", 2: "window", 3: "service", 4: "explorer",
             5: "console", 1000: "critical"}


def _types():
    import ctypes
    from ctypes import wintypes

    class FILETIME(ctypes.Structure):
        _fields_ = [("dwLowDateTime", wintypes.DWORD), ("dwHighDateTime", wintypes.DWORD)]

    class RM_UNIQUE_PROCESS(ctypes.Structure):
        _fields_ = [("dwProcessId", wintypes.DWORD), ("ProcessStartTime", FILETIME)]

    class RM_PROCESS_INFO(ctypes.Structure):
        _fields_ = [("Process", RM_UNIQUE_PROCESS),
                    ("strAppName", ctypes.c_wchar * (CCH_RM_MAX_APP_NAME + 1)),
                    ("strServiceShortName", ctypes.c_wchar * (CCH_RM_MAX_SVC_NAME + 1)),
                    ("ApplicationType", ctypes.c_int),
                    ("AppStatus", ctypes.c_ulong),
                    ("TSSessionId", wintypes.DWORD),
                    ("bRestartable", wintypes.BOOL)]

    return RM_PROCESS_INFO


def lockers(paths):
    """Return [{'pid', 'name', 'type', 'service', 'path'?}] for processes locking any of paths."""
    if not IS_WINDOWS:
        raise OSError("Restart Manager is only available on Windows")
    import ctypes
    from ctypes import wintypes
    rm = ctypes.WinDLL("rstrtmgr")
    RM_PROCESS_INFO = _types()
    session = wintypes.DWORD(0)
    key = ctypes.create_unicode_buffer(CCH_RM_SESSION_KEY + 1)
    rc = rm.RmStartSession(ctypes.byref(session), 0, key)
    if rc:
        raise OSError(rc, "RmStartSession failed")
    try:
        arr = (wintypes.LPCWSTR * len(paths))(*[os.path.abspath(p) for p in paths])
        rc = rm.RmRegisterResources(session, len(paths), arr, 0, None, 0, None)
        if rc:
            raise OSError(rc, "RmRegisterResources failed")
        needed, have, reasons = wintypes.UINT(0), wintypes.UINT(0), wintypes.DWORD(0)
        rc = rm.RmGetList(session, ctypes.byref(needed), ctypes.byref(have), None, ctypes.byref(reasons))
        if rc == 0:
            return []
        if rc != ERROR_MORE_DATA:
            raise OSError(rc, "RmGetList failed")
        for _ in range(3):
            buf = (RM_PROCESS_INFO * needed.value)()
            have = wintypes.UINT(needed.value)
            rc = rm.RmGetList(session, ctypes.byref(needed), ctypes.byref(have), buf, ctypes.byref(reasons))
            if rc != ERROR_MORE_DATA:
                break
        if rc:
            raise OSError(rc, "RmGetList failed")
        out = []
        for i in range(have.value):
            e = buf[i]
            out.append({"pid": e.Process.dwProcessId, "name": e.strAppName,
                        "type": APP_TYPES.get(e.ApplicationType, "unknown"),
                        "service": e.strServiceShortName or None})
        return out
    finally:
        rm.RmEndSession(session)


MAX_FILES = 2000


def scan_targets(path, limit=None):
    """Files to check for path, and whether the folder has more files than were checked.

    A folder means every file inside it (recursively). truncated is True only when at
    least one more file exists beyond the limit."""
    limit = MAX_FILES if limit is None else limit
    if os.path.isdir(path):
        found = []
        for d, _, files in os.walk(path):
            for f in files:
                if len(found) >= limit:
                    return found, True
                found.append(os.path.join(d, f))
        return (found or [path]), False
    return [path], False


def expand_targets(path):
    return scan_targets(path)[0]


def exe_path(pid):
    if not IS_WINDOWS:
        return None
    import ctypes
    from ctypes import wintypes
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    h = k.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return None
    try:
        buf = ctypes.create_unicode_buffer(32768)
        size = wintypes.DWORD(len(buf))
        if k.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
            return buf.value
    finally:
        k.CloseHandle(h)
    return None
