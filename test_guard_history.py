"""Fictional data only. Journal I/O stays in memory, including failure tests."""

import io
import json
import unittest
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

from guard_history import History


class HistoryTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path("F:/fictional-history")
        self.files = {}
        self.now = datetime(2031, 1, 31, 12, 34, 56)
        self.today = self.folder / "guard-history-2031-01-31.jsonl"

        @contextmanager
        def memory_open(path, mode):
            if mode == "rb":
                if path not in self.files:
                    raise FileNotFoundError
                yield io.BytesIO(self.files[path])
            else:
                self.assertEqual(mode, "ab")
                buf = io.BytesIO()
                yield buf
                self.files[path] = self.files.get(path, b"") + buf.getvalue()

        def start(patcher):
            self.addCleanup(patcher.stop)
            return patcher.start()

        self.clock = start(patch("guard_history.datetime", wraps=datetime))
        self.clock.now.return_value = self.now
        self.mkdir = start(patch.object(Path, "mkdir"))
        self.symlink = start(patch.object(Path, "is_symlink", return_value=False))
        start(patch.object(Path, "open", memory_open))
        self.log = History(self.folder)

    def test_format_and_privacy(self):
        self.assertEqual(self.log.folder, self.folder)
        self.assertTrue(self.log.record(r"F:\fictional\Sample.EXE", "窗口唤回", "待验证"))
        raw = self.files[self.today].decode("utf-8")
        self.assertNotIn("fictional", raw)
        self.assertIn("窗口唤回", raw)
        self.assertEqual(json.loads(raw), {
            "time": self.now.astimezone().isoformat(timespec="seconds"),
            "app": "Sample.EXE", "event": "窗口唤回", "result": "待验证",
        })
        self.assertEqual(self.log.recent(), [json.loads(raw)])

    def test_input_validation(self):
        for values in [
            ("附件.pdf", "身份验证", "失败"), ("文档标题", "窗口唤回", "失败"),
            ("系统", "123456", "失败"), ("应用.exe", "身份验证", "123456"),
            ("应用.exe", "身份验证", "取消\n附言"), ("系统", "状态", "x.json"),
            (None, "系统状态", "失败"), ("系统", "设置", {"value": "example"}),
        ]:
            with self.subTest(values=values):
                self.assertFalse(self.log.record(*values))
        self.assertFalse(self.files)

    def test_read_window_never_removes_older_data(self):
        for age in (30, 29, 1, 0):
            self.clock.now.return_value = self.now - timedelta(days=age)
            self.assertTrue(self.log.record(f"Sample{age}.exe", "身份验证", "成功"))
        self.assertTrue(self.log.record("全部应用", "离席保护", "已静默上锁"))
        saved = self.files.copy()
        self.assertEqual([r["app"] for r in self.log.recent()],
                         ["全部应用", "Sample0.exe", "Sample1.exe", "Sample29.exe"])
        self.assertEqual(len(History(self.folder, days=1).recent()), 2)
        self.assertEqual(len(History(self.folder, days=31).recent()), 5)
        self.assertEqual(self.log.recent(1)[0]["app"], "全部应用")
        self.assertEqual(self.log.recent(0), [])
        self.assertEqual(self.files, saved)

    def test_bad_lines_do_not_hide_valid_entries(self):
        self.assertTrue(self.log.record("系统", "系统状态", "监控已恢复"))
        good = json.loads(self.files[self.today])
        self.files[self.today] += b"\xff\n[]\nnull\n{\n"
        for invalid in [dict(good, app="F:/fake/test.exe"), dict(good, title="example"),
                        dict(good, time=None), dict(good, result="1234")]:
            self.files[self.today] += (json.dumps(invalid) + "\n").encode()
        self.assertEqual(self.log.recent(1), [good])
        self.assertEqual(self.log.recent(), [good])

    def test_oversized_line_is_skipped_in_bounded_reads(self):
        self.assertTrue(self.log.record("系统", "系统状态", "监控已恢复"))
        good = self.files[self.today]
        self.files[self.today] = good + b" " * 50000 + good + good
        self.assertEqual(self.log.recent(), [json.loads(good)] * 2)

    def test_failure_does_not_raise(self):
        self.mkdir.side_effect = PermissionError
        self.assertFalse(self.log.record("系统", "系统状态", "失败"))
        self.mkdir.side_effect = None
        self.symlink.return_value = True
        self.assertFalse(self.log.record("系统", "系统状态", "失败"))
        self.symlink.side_effect = OSError
        self.assertEqual(self.log.recent(), [])
        self.assertFalse(self.files)


if __name__ == "__main__":
    unittest.main()
