"""Status parser, watcher and isolated Windows named-pipe tests."""

import json
import threading
import time
import unittest
import uuid
from unittest.mock import patch

import zone_status as z


_SNAPSHOT = dict(hidden=False, active_deck="sample", monitoring=True, auth_pending=False)
_REPLY = dict(_SNAPSHOT, type="status", elevated=False, hidden_sets=[])


class StatusTests(unittest.TestCase):
    def parse(self, line):
        with patch.object(z, "_win", object()), patch.object(z, "_query", return_value=line):
            return z.read_status()

    def test_only_expected_fields_are_returned(self):
        self.assertEqual(self.parse(json.dumps(_REPLY).encode()), _SNAPSHOT)

    def test_unusable_responses_are_disconnects(self):
        for line in (None, b"", b"{", b"\xff", b"[]", b'{"type":"error"}'):
            self.assertIsNone(self.parse(line))
        for key, value in (("hidden", 1), ("monitoring", None), ("auth_pending", "false"),
                           ("active_deck", []), ("type", "state")):
            self.assertIsNone(self.parse(json.dumps({**_REPLY, key: value}).encode()))
            missing = _REPLY.copy()
            missing.pop(key)
            self.assertIsNone(self.parse(json.dumps(missing).encode()))

    def test_expired_deadline_does_not_query(self):
        with patch.object(z, "_query") as query:
            self.assertIsNone(z.read_status(0))
            query.assert_not_called()


class WatcherTests(unittest.TestCase):
    def test_drain_initial_changes_and_reconnection(self):
        hidden = dict(_SNAPSHOT, hidden=True)
        states = iter([None, None, _SNAPSHOT, _SNAPSHOT, hidden, None, None, hidden])
        complete = threading.Event()

        def sample():
            try:
                return next(states)
            except StopIteration:
                complete.set()
                return hidden

        with patch.object(z, "read_status", side_effect=sample), patch.object(z, "_INTERVAL", 0.003):
            watcher = z.ZoneWatcher()
            try:
                watcher.start()
                watcher.start()
                self.assertTrue(complete.wait(2))
                self.assertEqual(watcher.drain(), [None, _SNAPSHOT, hidden, None, hidden])
                self.assertEqual(watcher.drain(), [])
            finally:
                watcher.close()
                watcher.close()
            self.assertFalse(watcher._thread.is_alive())

    def test_close_before_start(self):
        watcher = z.ZoneWatcher()
        watcher.close()
        watcher.start()
        self.assertIsNone(watcher._thread)
        self.assertEqual(watcher.drain(), [])

    def test_disconnect_backoff_and_reset(self):
        watcher = z.ZoneWatcher()
        waits = []

        def wait(seconds):
            waits.append(seconds)
            return len(waits) == 5

        with patch.object(z, "read_status", side_effect=[None] * 4 + [_SNAPSHOT]), \
                patch.object(watcher._stop, "wait", side_effect=wait):
            watcher._run()
        self.assertEqual(waits, [0.3, 0.6, 1.2, 1.2, 0.3])


@unittest.skipUnless(z._win, "Requires Windows named pipes")
class LocalPipeTests(unittest.TestCase):
    """Always use a fresh test pipe. No real ZoneDeck instance is contacted."""

    def setUp(self):
        patcher = patch.object(z, "_PIPE", r"\\.\pipe\guard-test-" + uuid.uuid4().hex)
        patcher.start()
        self.addCleanup(patcher.stop)

    def server(self):
        win = z._win
        handle = win.CreateNamedPipe(
            z._PIPE, win.PIPE_ACCESS_DUPLEX | win.FILE_FLAG_OVERLAPPED |
            win.FILE_FLAG_FIRST_PIPE_INSTANCE, win.PIPE_WAIT, 1, 4096, 4096, 0, 0,
        )
        self.addCleanup(win.CloseHandle, handle)
        return handle

    def test_no_server(self):
        self.assertIsNone(z.read_status())

    def test_busy_pipe_respects_deadline(self):
        self.server()
        occupied = z._connect(time.monotonic() + 1.0)
        self.addCleanup(z._win.CloseHandle, occupied)
        started = time.monotonic()
        self.assertIsNone(z.read_status(60))
        self.assertLess(time.monotonic() - started, 1.0)

    def test_close_while_waiting_for_reply(self):
        win = z._win
        server = self.server()
        connected = win.ConnectNamedPipe(server, overlapped=True)
        watcher = z.ZoneWatcher()
        self.addCleanup(watcher.close)
        watcher.start()
        self.assertEqual(win.WaitForSingleObject(connected.event, 2000), win.WAIT_OBJECT_0)
        connected.GetOverlappedResult(True)
        started = time.monotonic()
        watcher.close()
        self.assertLess(time.monotonic() - started, 1.0)
        self.assertFalse(watcher._thread.is_alive())

    def test_silent_server_times_out_and_client_releases_pipe(self):
        server = self.server()
        started = time.monotonic()
        self.assertIsNone(z.read_status(60))
        elapsed = time.monotonic() - started
        self.assertGreaterEqual(elapsed, 0.04)
        self.assertLess(elapsed, 1.0)
        # The client's request can still be read after it closed its handle.
        reply, _ = z._win.ReadFile(server, 4096, overlapped=True)
        reply.GetOverlappedResult(True)
        self.assertEqual(reply.getbuffer(), b'{"cmd":"get_status"}\n')
        with self.assertRaises(BrokenPipeError):
            z._win.ReadFile(server, 1, overlapped=True)

    def test_single_read_only_request_and_fragmented_reply(self):
        win = z._win
        server = self.server()
        connected = win.ConnectNamedPipe(server, overlapped=True)
        result = []
        client = threading.Thread(target=lambda: result.append(z.read_status(1500)), daemon=True)
        client.start()
        self.addCleanup(client.join, 2)
        self.assertEqual(win.WaitForSingleObject(connected.event, 2000), win.WAIT_OBJECT_0)
        connected.GetOverlappedResult(True)
        request, _ = win.ReadFile(server, 4096, overlapped=True)
        request.GetOverlappedResult(True)
        self.assertEqual(request.getbuffer(), b'{"cmd":"get_status"}\n')
        payload = json.dumps(_REPLY).encode()
        for part in (payload[:10], payload[10:] + b"\n"):
            write, _ = win.WriteFile(server, part, overlapped=True)
            self.assertEqual(write.GetOverlappedResult(True), (len(part), 0))
            time.sleep(0.01)
        client.join(2)
        self.assertEqual(result, [_SNAPSHOT])


if __name__ == "__main__":
    unittest.main()
