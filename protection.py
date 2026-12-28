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
        self._wakeups = {}
        self.held = defaultdict(set)
        self._edge_at_lock = {}
        self._failed = defaultdict(set)
        self._failures = 0
        self.until = 0.0
        self.revision = 0

    @property
    def all_locked(self):
        return bool(self.apps) and self.armed == set(self.apps)

    def lock(self, apps=None):
        if not self.pin:
            self.record('全部应用', '离席保护', '未设置密码')
            return
        targets = list(self.apps if apps is None else apps)
        self.revision += 1
        self.cancel()
        for app in targets:
            visible = set(self.windows.visible.get(app, ()))
            if app.casefold() == 'msedge.exe' and app not in self.armed:
                self._edge_at_lock[app] = visible
            self.armed.add(app)
            self.record(app, '离席保护', '已静默上锁')
            self._cover(app, visible)
        self.persist(self.armed)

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

    def cover_shown(self, app, ref):
        # WinEvent callback: hide and take ownership together. Do not touch Tk
        # or the history file until we return to the normal UI loop.
        if app in self.armed and self.windows.hide(app, ref):
            self.held[app].add(ref)
            self._wakeups[app] = None

    def flush_wakeups(self):
        if self._wakeups:
            wakeups, self._wakeups = self._wakeups, {}
            for app in wakeups:
                self.request(app)

    def observe(self, app, visible):
        if app not in self.armed:
            return
        new = visible.difference(self._failed[app])
        self._cover(app, visible)
        if new:
            self.request(app)

    def request(self, app, manual=False):
        if app in self.armed and app not in self.pending:
            self.pending.append(app)
            self.record(app, '手动解锁' if manual else '窗口唤回', '待验证')

    def cancel(self):
        self._wakeups.clear()
        if self.pending:
            self.pending.clear()
            self.record('全部应用', '身份验证', '已取消')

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
        result = self.authenticate('全部应用', secret, now)
        if result == '成功':
            self._release(set(self.armed))
        return result

    def release(self, app):
        self._release({app})

    def _release(self, targets):
        # Commit the whole decision before restoring any windows. Restores can
        # produce new visibility events, which must not requeue another prompt.
        self.pending[:] = [app for app in self.pending if app not in targets]
        self.armed.difference_update(targets)
        self.persist(self.armed)
        for app in sorted(targets):
            self._wakeups.pop(app, None)
            self._failed.pop(app, None)
            held = self.held.pop(app, set())
            original = held.intersection(self._edge_at_lock.pop(app, ()))
            restored_pids = set()
            for ref in original:
                if self.windows.restore(app, ref):
                    restored_pids.add(ref[1])
            # An extra Edge window can appear before the PIN is accepted.
            # Keep it reachable without covering the original. Never close it
            # or assume it is empty. If no original survived, show it normally.
            for ref in held - original:
                if restored_pids and ref[1] in restored_pids:
                    if self.windows.restore(app, ref, minimize=True):
                        self.record(app, '窗口恢复', '新增窗口请求最小化')
                    else:
                        self.windows.restore(app, ref)
                else:
                    self.windows.restore(app, ref)

    def closed(self, app):
        # Window identities expire with the process. Exiting must neither arm
        # an unlocked app nor release an existing lock on its next launch.
        self._wakeups.pop(app, None)
        if app in self.pending:
            self.pending.remove(app)
        self.held.pop(app, None)
        self._edge_at_lock.pop(app, None)
        self._failed.pop(app, None)
