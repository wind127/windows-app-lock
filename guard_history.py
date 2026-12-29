"""本机事件记录。每天一个 UTF-8 JSON Lines 文件，只追加，不自动清理。

days 仅控制查看范围，默认包含今天在内的最近 30 个本地自然日。
调用方只传入程序文件名和简短的固定中文事件、结果，勿传用户输入。
"""

import json
import re
from collections import deque
from datetime import datetime, timedelta
from pathlib import Path, PureWindowsPath
from threading import Lock


_TEXT = re.compile(r"[\u4e00-\u9fff]{1,32}")
_EXE = re.compile(r'[^<>:"/\\|?*\x00-\x1f]{1,251}\.[eE][xX][eE]')
_FIELDS = {"time", "app", "event", "result"}
# 写入的字段都有长度上限，完整记录不足 2 KiB。损坏行分块跳过。
_LINE_LIMIT = 4096


def _valid(app: str, event: str, result: str) -> bool:
    return (
        all(isinstance(s, str) for s in (app, event, result))
        and (app in ("系统", "全部应用") or _EXE.fullmatch(app) is not None)
        and _TEXT.fullmatch(event) is not None
        and _TEXT.fullmatch(result) is not None
    )


def _parse(line: bytes, day: str) -> dict | None:
    try:
        entry = json.loads(line.decode("utf-8"))
        if not isinstance(entry, dict) or entry.keys() != _FIELDS:
            return None
        stamp = datetime.fromisoformat(entry["time"])
        if (stamp.tzinfo is None or stamp.date().isoformat() != day
                or stamp.isoformat(timespec="seconds") != entry["time"]):
            return None
        if _valid(entry["app"], entry["event"], entry["result"]):
            return entry
    except (ValueError, TypeError, RecursionError, OverflowError):
        pass
    return None


class History:
    def __init__(self, folder: Path, days: int = 30):
        self.folder = Path(folder)
        self.days = days
        self._lock = Lock()

    def _file(self, day: str) -> Path:
        return self.folder / f"guard-history-{day}.jsonl"

    def record(self, app: str, event: str, result: str) -> bool:
        """写入成功返回 True。输入不合规或记录不可用时不影响保护操作。"""
        try:
            if not isinstance(app, str):
                return False
            if app not in ("系统", "全部应用"):
                app = PureWindowsPath(app).name
                if not _EXE.fullmatch(app):
                    return False
            if not _valid(app, event, result):
                return False
            with self._lock:
                now = datetime.now().astimezone()
                entry = dict(time=now.isoformat(timespec="seconds"),
                             app=app, event=event, result=result)
                line = (json.dumps(entry, ensure_ascii=False) + "\n").encode("utf-8")
                path = self._file(now.date().isoformat())
                self.folder.mkdir(parents=True, exist_ok=True)
                if path.is_symlink():
                    return False
                with path.open("ab") as out:
                    return out.write(line) == len(line)
        except (OSError, ValueError, OverflowError):
            return False

    def recent(self, limit: int = 200) -> list[dict]:
        """按天倒查。同一文件按追加顺序倒排，跳过损坏或不可读的记录。"""
        rows = []
        if not isinstance(limit, int) or limit <= 0:
            return rows
        today = datetime.now().date()
        for offset in range(self.days):
            try:
                day = (today - timedelta(days=offset)).isoformat()
                path = self._file(day)
                if path.is_symlink():
                    continue
                tail = deque(maxlen=limit - len(rows))
                with path.open("rb") as src:
                    while line := src.readline(_LINE_LIMIT + 1):
                        if len(line) > _LINE_LIMIT:
                            while line and not line.endswith(b"\n"):
                                line = src.readline(_LINE_LIMIT)
                            continue
                        entry = _parse(line, day)
                        if entry is not None:
                            tail.append(entry)
                rows.extend(reversed(tail))
                if len(rows) >= limit:
                    break
            except (OSError, ValueError, OverflowError):
                continue
        return rows
