"""Run this project's GUI tests on a fresh, non-input Windows desktop.

Run `python -B test_desktop.py` for the standalone Tk smoke test. This isolates
windows only. Tests still need their own fixtures for files, IPC and settings.
"""

import ctypes as C
from ctypes import wintypes as W
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import uuid


_ROOT = Path(__file__).resolve().parent
_TESTS = {"test_desktop.py", "test_isolated_ui.py"}
_PREFIX = "WindowGuardTest-"


class _StartupInfo(C.Structure):
    # CPython's subprocess.STARTUPINFO.copy() drops lpDesktop.
    _fields_ = [
        ("cb", W.DWORD), ("lpReserved", W.LPWSTR), ("lpDesktop", W.LPWSTR),
        ("lpTitle", W.LPWSTR), ("dwX", W.DWORD), ("dwY", W.DWORD),
        ("dwXSize", W.DWORD), ("dwYSize", W.DWORD), ("dwXCountChars", W.DWORD),
        ("dwYCountChars", W.DWORD), ("dwFillAttribute", W.DWORD),
        ("dwFlags", W.DWORD), ("wShowWindow", W.WORD), ("cbReserved2", W.WORD),
        ("lpReserved2", W.LPBYTE), ("hStdInput", W.HANDLE),
        ("hStdOutput", W.HANDLE), ("hStdError", W.HANDLE),
    ]


class _ProcessInfo(C.Structure):
    _fields_ = [
        ("hProcess", W.HANDLE), ("hThread", W.HANDLE),
        ("dwProcessId", W.DWORD), ("dwThreadId", W.DWORD),
    ]


def _bind(lib, name, result, *args):
    fn = getattr(lib, name)
    fn.argtypes, fn.restype = args, result
    return fn


if os.name == "nt":
    _u = C.WinDLL("user32", use_last_error=True)
    _k = C.WinDLL("kernel32", use_last_error=True)
    _create_desktop = _bind(_u, "CreateDesktopW", W.HDESK, W.LPCWSTR, W.LPCWSTR,
                            W.LPVOID, W.DWORD, W.DWORD, W.LPVOID)
    _close_desktop = _bind(_u, "CloseDesktop", W.BOOL, W.HDESK)
    _thread_desktop = _bind(_u, "GetThreadDesktop", W.HDESK, W.DWORD)
    _thread_id = _bind(_k, "GetCurrentThreadId", W.DWORD)
    _info = _bind(_u, "GetUserObjectInformationW", W.BOOL, W.HANDLE, C.c_int,
                  W.LPVOID, W.DWORD, W.LPDWORD)
    _create = _bind(_k, "CreateProcessW", W.BOOL, W.LPCWSTR, W.LPWSTR,
                    W.LPVOID, W.LPVOID, W.BOOL, W.DWORD, W.LPVOID, W.LPCWSTR,
                    C.POINTER(_StartupInfo), C.POINTER(_ProcessInfo))
    _job = _bind(_k, "CreateJobObjectW", W.HANDLE, W.LPVOID, W.LPCWSTR)
    _assign = _bind(_k, "AssignProcessToJobObject", W.BOOL, W.HANDLE, W.HANDLE)
    _stop_job = _bind(_k, "TerminateJobObject", W.BOOL, W.HANDLE, W.UINT)
    _stop_process = _bind(_k, "TerminateProcess", W.BOOL, W.HANDLE, W.UINT)
    _resume = _bind(_k, "ResumeThread", W.DWORD, W.HANDLE)
    _wait = _bind(_k, "WaitForSingleObject", W.DWORD, W.HANDLE, W.DWORD)
    _exit_code = _bind(_k, "GetExitCodeProcess", W.BOOL, W.HANDLE, W.LPDWORD)
    _close = _bind(_k, "CloseHandle", W.BOOL, W.HANDLE)


def _checked(value):
    if not value:
        raise C.WinError(C.get_last_error())
    return value


def _verify_desktop(expected, handle=None):
    if handle is None:
        handle = _checked(_thread_desktop(_thread_id()))
    name, is_input, size = C.create_unicode_buffer(256), W.BOOL(), W.DWORD()
    for index, dest in ((2, name), (6, is_input)):  # UOI_NAME, UOI_IO
        _checked(_info(handle, index, C.byref(dest), C.sizeof(dest), C.byref(size)))
    if not expected.startswith(_PREFIX) or name.value != expected or is_input.value:
        raise RuntimeError("Refusing to run outside the private non-input desktop")


def _script(filename):
    if filename not in _TESTS:
        raise ValueError("Only Window Guard GUI tests are allowed")
    path = _ROOT / filename
    if path.resolve(strict=True) != path or not path.is_file():
        raise ValueError("Expected an ordinary local test script")
    return path


def _child(desktop, filename, output_dir):
    # Check our actual Python thread, including after any venv redirection,
    # before importing Tk or the application. No desktop handles are inherited.
    _verify_desktop(desktop)
    path = _script(filename)
    sys.path.insert(0, str(_ROOT))
    sys.argv = [filename]
    sys.stdout = open(Path(output_dir) / "out", "w", encoding="utf-8", buffering=1)
    sys.stderr = open(Path(output_dir) / "err", "w", encoding="utf-8", buffering=1)
    if filename == "test_desktop.py":
        import tkinter as tk

        root = tk.Tk()
        try:
            root.withdraw()
            root.update_idletasks()
            _verify_desktop(desktop)
            print("Tk OK — private desktop verified, input disabled")
        finally:
            root.destroy()
    else:
        runpy.run_path(str(path), run_name="__main__")


def _run_process(command, env, desktop, timeout, args):
    entries = []
    for key, value in sorted(env.items(), key=lambda item: item[0].upper()):
        if not key or "=" in key or "\0" in key or "\0" in value:
            raise ValueError("Invalid environment entry")
        entries.append(f"{key}={value}\0")
    block = C.create_unicode_buffer("".join(entries))
    cmdline = C.create_unicode_buffer(subprocess.list2cmdline(command))
    startup = _StartupInfo(cb=C.sizeof(_StartupInfo), lpDesktop=desktop)
    process = _ProcessInfo()
    # Suspend before assignment so even a venv launcher and its child belong
    # to our own anonymous job. Never use process names or global job handles.
    flags = subprocess.CREATE_NO_WINDOW | 0x400 | 0x04  # UNICODE_ENVIRONMENT | SUSPENDED
    job = _checked(_job(None, None))
    assigned = False
    try:
        _checked(_create(sys.executable, cmdline, None, None, False, flags, block,
                         str(_ROOT), C.byref(startup), C.byref(process)))
        _checked(_assign(job, process.hProcess))
        assigned = True
        if _resume(process.hThread) == 0xFFFFFFFF:
            raise C.WinError(C.get_last_error())
        result = _wait(process.hProcess, int(timeout * 1000))
        if result == 258:  # WAIT_TIMEOUT
            raise subprocess.TimeoutExpired(args, timeout)
        if result != 0:
            raise C.WinError(C.get_last_error())
        code = W.DWORD()
        _checked(_exit_code(process.hProcess, C.byref(code)))
        return code.value
    finally:
        try:
            if process.hProcess:
                if assigned:
                    _checked(_stop_job(job, 1))
                else:
                    _checked(_stop_process(process.hProcess, 1))
                if _wait(process.hProcess, 5000) != 0:
                    raise RuntimeError("Isolated test process did not stop")
        finally:
            if process.hProcess:
                _close(process.hThread)
                _close(process.hProcess)
            _close(job)


def run_isolated(args, env, timeout=45) -> subprocess.CompletedProcess:
    """Accept [sys.executable, '-B', 'test_isolated_ui.py'] or the Tk smoke test."""
    if os.name != "nt":
        raise OSError("Isolated GUI tests require Windows")
    args = list(map(os.fspath, args))
    if len(args) != 3 or args[:2] != [sys.executable, "-B"]:
        raise ValueError("Expected current Python, -B, and one project test filename")
    _script(args[2])
    if not 0 < timeout < 4294967:
        raise ValueError("A finite, positive timeout is required")
    name = _PREFIX + uuid.uuid4().hex
    # CreateDesktop can associate the calling thread with the new desktop.
    # Use a short-lived worker to keep the caller's desktop unchanged.
    with ThreadPoolExecutor(max_workers=1) as worker:
        handle = worker.submit(
            lambda: _checked(_create_desktop(name, None, None, 0, 0x0003, None))
        ).result()  # DESKTOP_READOBJECTS | DESKTOP_CREATEWINDOW
    try:
        _verify_desktop(name, handle)
        with tempfile.TemporaryDirectory(prefix="wg-ui-", dir=env.get("TEMP")) as scratch:
            command = [sys.executable, "-I", "-B", "-X", "utf8", str(Path(__file__).resolve()),
                       "--child", name, args[2], scratch]
            code = _run_process(command, env, name, timeout, args)
            if not (Path(scratch) / "out").exists():
                raise RuntimeError(f"Isolated Python startup or desktop check failed ({code})")
            out, err = [(Path(scratch) / file).read_text(encoding="utf-8")
                        for file in ("out", "err")]
            return subprocess.CompletedProcess(args, code, out, err)
    finally:
        _checked(_close_desktop(handle))


if __name__ == "__main__":
    if len(sys.argv) == 5 and sys.argv[1] == "--child":
        _child(*sys.argv[2:])
    elif len(sys.argv) == 1:
        result = run_isolated([sys.executable, "-B", "test_desktop.py"], os.environ.copy())
        print(result.stdout, end="")
        print(result.stderr, end="", file=sys.stderr)
        result.check_returncode()
    else:
        raise SystemExit("Run test_desktop.py without arguments for the smoke test")
