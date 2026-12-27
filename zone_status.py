"""Read-only, short-lived ZoneDeck v4 status queries for the app lock."""

import json
import math
import sys
import threading
import time

if sys.platform == "win32":
    import _winapi as _win
else:
    _win = None


_PIPE = r"\\.\pipe\zonedeck"
_REQUEST = b'{"cmd":"get_status"}\n'
_MAX_LINE = 65536
_INTERVAL = 0.3
_MAX_BACKOFF = 1.2
_SECURITY_SQOS_PRESENT = 0x00100000  # SECURITY_ANONYMOUS, no impersonation


def _remaining_ms(deadline):
    remaining = math.ceil((deadline - time.monotonic()) * 1000)
    if remaining <= 0:
        raise TimeoutError
    return remaining


def _connect(deadline):
    while True:
        _remaining_ms(deadline)
        try:
            return _win.CreateFile(
                _PIPE, _win.GENERIC_READ | _win.GENERIC_WRITE, 0, 0,
                _win.OPEN_EXISTING, _win.FILE_FLAG_OVERLAPPED | _SECURITY_SQOS_PRESENT, 0,
            )
        except OSError as err:
            if err.winerror != _win.ERROR_PIPE_BUSY:
                raise
            _win.WaitNamedPipe(_PIPE, _remaining_ms(deadline))


def _complete(operation, error, deadline):
    # Keep the operation and its buffer alive until Windows confirms cancellation.
    try:
        if error == _win.ERROR_IO_PENDING:
            if _win.WaitForSingleObject(operation.event, _remaining_ms(deadline)) != _win.WAIT_OBJECT_0:
                raise TimeoutError
    except BaseException:
        operation.cancel()
        raise
    finally:
        count, error = operation.GetOverlappedResult(True)
    if error:
        raise OSError
    return count


def _query(deadline):
    handle = _connect(deadline)
    try:
        _remaining_ms(deadline)
        op, error = _win.WriteFile(handle, _REQUEST, overlapped=True)
        if _complete(op, error, deadline) != len(_REQUEST):
            return None
        data = bytearray()
        while len(data) < _MAX_LINE:
            _remaining_ms(deadline)
            op, error = _win.ReadFile(handle, 4096, overlapped=True)
            if not _complete(op, error, deadline):
                return None
            data.extend(op.getbuffer())
            newline = data.find(b"\n")
            if newline >= 0:
                return data[:newline] if newline < _MAX_LINE else None
    finally:
        # The agent has only one pipe instance. Release it before parsing.
        _win.CloseHandle(handle)
    return None


def read_status(timeout_ms=120) -> dict | None:
    """Return a validated snapshot, or None if the agent is unavailable."""
    if _win is None or timeout_ms <= 0:
        return None
    try:
        line = _query(time.monotonic() + timeout_ms / 1000)
        if not line:
            return None
        reply = json.loads(line.decode("utf-8"))
    except (OSError, ValueError, RecursionError, OverflowError):
        return None
    if not isinstance(reply, dict) or reply.get("type") != "status":
        return None
    if not isinstance(reply.get("active_deck"), str):
        return None
    if not all(isinstance(reply.get(k), bool) for k in ("hidden", "monitoring", "auth_pending")):
        return None
    return {k: reply[k] for k in ("hidden", "active_deck", "monitoring", "auth_pending")}


class ZoneWatcher:
    """Queue initial state, disconnects and changes without blocking the UI."""

    def __init__(self):
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._pending: list[dict | None] = []
        self._thread = None

    def start(self):
        with self._lock:
            if self._thread is None and not self._stop.is_set():
                self._thread = threading.Thread(target=self._run, name="ZoneWatcher", daemon=True)
                self._thread.start()

    def _run(self):
        previous = object()
        delay = _INTERVAL
        while not self._stop.is_set():
            snapshot = read_status()
            if snapshot != previous:
                with self._lock:
                    if self._stop.is_set():
                        break
                    self._pending.append(snapshot.copy() if snapshot is not None else None)
                previous = snapshot
            if snapshot is not None:
                delay = _INTERVAL
            if self._stop.wait(delay):
                break
            delay = min(delay * 2, _MAX_BACKOFF)

    def drain(self) -> list[dict | None]:
        with self._lock:
            pending, self._pending = self._pending, []
            return pending

    def close(self):
        with self._lock:
            self._stop.set()
            thread = self._thread
        if thread is not None and thread is not threading.current_thread():
            thread.join()
