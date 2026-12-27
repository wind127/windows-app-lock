"""Per-application privacy state. All transitions run on the UI thread."""
from __future__ import annotations

from collections import defaultdict
from time import monotonic
import window_guard as wg


class Protection:
    def __init__(self, apps, pin, windows, record, persist):
        self.apps = list(dict.fromkeys(apps))
        self.pin = pin
        self.windows = windows
        self.record = record
        self.persist = persist
        self.armed = set()
        self.pending = []
        self.held = defaultdict(set)
        self._failed = defaultdict(set)
        self._last_hidden = False
        self._failures = 0
        self.until = 0.0
        self.once_protected = set()
        self.revision = 0

    def zone(self, status, attempts=None):
        # Losing the pipe, or ZoneDeck reporting "shown", never authorizes access.
        if status is None:
            return
        rising = status['hidden'] and not self._last_hidden
        self._last_hidden = status['hidden']
        if rising:
            self.lock(attempts=attempts)

    def lock(self, apps=None, attempts=None):
        if not self.pin:
            self.record('全部应用', '离席保护', '未设置密码')
            return
        targets = list(self.apps if apps is None else apps)
        self.revision += 1
        for app in targets:
            if app in self.pending:
                self.cancel(app)
            self.armed.add(app)
            self.once_protected.add(app)
            self.record(app, '离席保护', '已静默上锁')
            self._cover(app, set(self.windows.visible.get(app, ())))
        self.persist(self.armed)
        for app in targets:
            if attempts and attempts.get(app):
                self.request(app)

    def _cover(self, app, visible):
        failed = self._failed[app]
        failed.intersection_update(visible)
        for ref in visible:
            if self.windows.hide(app, ref):
                self.held[app].add(ref)
                failed.discard(ref)
            elif ref not in failed:
                failed.add(ref)
                self.record(app, '窗口保护', '遮挡失败')

    def observe(self, app, visible, attempt=False):
        if app not in self.armed:
            return
        new = visible.difference(self._failed[app])
        self._cover(app, visible)
        if attempt or new:
            self.request(app)

    def request(self, app, manual=False):
        if app in self.armed and app not in self.pending:
            self.pending.append(app)
            self.record(app, '手动解锁' if manual else '窗口唤回', '待验证')

    def cancel(self, app):
        if app in self.pending:
            self.pending.remove(app)
            self.record(app, '身份验证', '已取消')

    def authenticate(self, app, secret, now=None):
        now = monotonic() if now is None else now
        if now < self.until:
            result = '过于频繁'
        elif wg.check_pin(secret, self.pin):
            self._failures = 0
            self.until = 0.0
            result = '成功'
        else:
            self._failures += 1
            if self._failures >= wg.FAILED_LIMIT:
                self.until = now + wg.COOLDOWN_SECONDS
                self._failures = 0
            result = '失败'
        self.record(app, '身份验证', result)
        return result

    def verify(self, app, secret, now=None):
        if app not in self.armed or app not in self.pending:
            return '无待验证请求'
        result = self.authenticate(app, secret, now)
        if result == '成功':
            self.release(app)
        return result

    def release(self, app):
        if app in self.pending:
            self.pending.remove(app)
        self.armed.discard(app)
        self._failed.pop(app, None)
        self.persist(self.armed)
        for ref in self.held.pop(app, ()):
            self.windows.restore(app, ref)

    def closed(self, app):
        self.cancel(app)
        self.held.pop(app, None)
        self._failed.pop(app, None)
        if self.pin and app in self.once_protected and app not in self.armed:
            self.armed.add(app)
            self.persist(self.armed)
            self.record(app, '程序已退出', '已重新上锁')
