"""Windows tray and global hotkeys. Only the tray message loop touches registrations."""
from __future__ import annotations

from collections import deque
import ctypes as ct
from ctypes import wintypes as wt
import threading

from pystray import Menu, MenuItem
from pystray._win32 import Icon, win32


_CTRL, _ALT, _SHIFT, _NOREPEAT = 2, 1, 4, 0x4000
_KEYS = {
    'Ctrl+Alt+Q': (_CTRL | _ALT, ord('Q')),
    'Ctrl+Q': (_CTRL, ord('Q')),
    'Ctrl+Shift+F11': (_CTRL | _SHIFT, 0x7a),
}
_OFF = '关闭'
HOTKEYS = (*_KEYS, _OFF)
_HOTKEY, _TIMER, _CHANGE = 0x0312, 0x0113, 0x8001
_DOWN, _UP, _DOUBLE, _RIGHT = 0x0201, 0x0202, 0x0203, 0x0205

_user = ct.WinDLL('user32', use_last_error=True)
_user.RegisterHotKey.argtypes = (wt.HWND, ct.c_int, wt.UINT, wt.UINT)
_user.RegisterHotKey.restype = wt.BOOL
_user.UnregisterHotKey.argtypes = (wt.HWND, ct.c_int)
_user.UnregisterHotKey.restype = wt.BOOL
_user.SetTimer.argtypes = (wt.HWND, ct.c_size_t, wt.UINT, ct.c_void_p)
_user.SetTimer.restype = ct.c_size_t
_user.KillTimer.argtypes = (wt.HWND, ct.c_size_t)
_user.KillTimer.restype = wt.BOOL
_user.GetDoubleClickTime.argtypes = ()
_user.GetDoubleClickTime.restype = wt.UINT


class _Input:
    def __init__(self, hwnd, jobs, user=_user):
        self.hwnd, self.jobs, self.user = hwnd, jobs, user
        self.timer = 0
        self.sequence = 0
        self.skip_up = False
        self.active = None
        self.registered = set()

    def _forget(self, ident):
        if not self.user.UnregisterHotKey(self.hwnd, ident):
            return False
        self.registered.discard(ident)
        return True

    def _switch(self, name):
        if name not in HOTKEYS:
            return False
        # An unsuccessful rollback can leave a reserved, inactive key. Never
        # report "off" or a successful switch while that reservation remains.
        for ident in tuple(self.registered):
            if ident != self.active and not self._forget(ident):
                return False
        new = None if name == _OFF else HOTKEYS.index(name) + 1
        if new == self.active:
            return True
        # Acquire first. A conflicting shortcut must not disable the working one.
        if new is not None:
            mods, key = _KEYS[name]
            if not self.user.RegisterHotKey(self.hwnd, new, mods | _NOREPEAT, key):
                return False
            self.registered.add(new)
        if self.active is not None and not self._forget(self.active):
            if new is not None:
                self._forget(new)
            return False
        self.active = new
        return True

    def change(self, name):
        self.jobs.put(('hotkey', name, self._switch(name)))

    def hotkey(self, ident, detail):
        if ident == self.active and ident is not None:
            mods, key = _KEYS[HOTKEYS[ident - 1]]
            if (detail >> 16, detail & 0xffff & ~_NOREPEAT) == (key, mods):
                self.cancel_timer()
                self.jobs.put('toggle')

    def cancel_timer(self):
        if self.timer:
            self.user.KillTimer(self.hwnd, self.timer)
            self.timer = 0

    def click(self, message):
        if message == _DOWN:
            self.skip_up = False
        elif message == _DOUBLE:
            self.cancel_timer()
            self.skip_up = True
            self.jobs.put('show')
        elif message == _RIGHT:
            self.cancel_timer()
        elif message == _UP:
            if self.skip_up:
                self.skip_up = False
            elif self.timer:
                # Some notification hosts send two releases, without DBLCLK.
                self.cancel_timer()
                self.jobs.put('show')
            else:
                # Windows can leave a cancelled WM_TIMER in the queue. Do not
                # reuse the same id for the next click.
                self.sequence += 1
                if self.user.SetTimer(self.hwnd, self.sequence,
                                      self.user.GetDoubleClickTime(), None):
                    self.timer = self.sequence
                else:
                    # Never interpret a potential double click as a hide.
                    self.jobs.put('show')

    def timeout(self, ident, detail):
        if ident and ident == self.timer:
            self.cancel_timer()
            self.jobs.put('toggle')

    def close(self):
        self.cancel_timer()
        self.active = None
        for ident in tuple(self.registered):
            self._forget(ident)


def _menu(jobs, tr=str):
    return Menu(MenuItem(tr('打开设置'), lambda: jobs.put('show'), default=True),
                MenuItem(tr('隐藏或解锁'), lambda: jobs.put('toggle')),
                MenuItem(tr('触发记录'), lambda: jobs.put('history')),
                Menu.SEPARATOR,
                MenuItem(tr('退出'), lambda: jobs.put('exit')))


class _Tray(Icon):
    """Adapt pystray 0.19.5's Win32 callback window, not its setup thread."""
    def __init__(self, owner):
        self.owner = owner
        self._in_popup = False
        super().__init__('WindowGuard', owner.image, 'Window Guard', owner.menu)

    def _show(self):
        self._assert_icon_handle()
        info = win32.NOTIFYICONDATAW(
            cbSize=ct.sizeof(win32.NOTIFYICONDATAW), hWnd=self._hwnd,
            uFlags=win32.NIF_MESSAGE | win32.NIF_ICON | win32.NIF_TIP,
            uCallbackMessage=win32.WM_NOTIFY, hIcon=self._icon_handle, szTip=self.title)
        self._visible = bool(win32.Shell_NotifyIcon(win32.NIM_ADD, info))
        if not self._visible:
            self._stop()

    def _mainloop(self):
        self.controls = _Input(self._hwnd, self.owner.jobs)
        self._message_handlers.update({_HOTKEY: self.controls.hotkey,
                                       _TIMER: self.controls.timeout, _CHANGE: self._change})
        try:
            # pystray's property setter assumes that NIM_ADD always succeeds.
            self._show()
            if self.visible:
                self.owner._ready(self)
        except Exception:
            self._stop()
        try:
            super()._mainloop()
        finally:
            self._running = self._visible = False

    def _change(self, wparam, lparam):
        with self.owner._lock:
            requests = list(self.owner._requests)
            self.owner._requests.clear()
        for name in requests:
            self.controls.change(name)

    def _on_notify(self, wparam, lparam):
        self.controls.click(lparam)
        if lparam == _RIGHT and not self._in_popup:
            # pystray destroys the old HMENU when assigning .menu. Only do
            # this on the tray thread, outside TrackPopupMenuEx's nested loop.
            self._in_popup = True
            try:
                menu = self.owner.menu
                if self.menu is not menu:
                    self.menu = menu
                super()._on_notify(wparam, lparam)
            finally:
                self._in_popup = False

    def _on_stop(self, wparam, lparam):
        try:
            self.controls.close()
        finally:
            super()._on_stop(wparam, lparam)


class DesktopControls:
    def __init__(self, image, jobs, hotkey=HOTKEYS[0], *, tr=str):
        self.image, self.jobs = image, jobs
        self._tr = tr
        self._menu = _menu(jobs, tr)
        self._requests = deque([hotkey])
        self._lock = threading.Lock()
        self._tray = None
        self._stopping = False

    @property
    def menu(self):
        with self._lock:
            return self._menu

    def refresh_language(self):
        # Snapshot translated labels on the UI thread. The next right click
        # picks up the latest snapshot even if the tray was still starting.
        menu = _menu(self.jobs, self._tr)
        with self._lock:
            self._menu = menu

    @property
    def visible(self):
        tray = self._tray
        return bool(tray and tray.visible)

    def _ready(self, tray):
        with self._lock:
            if self._stopping:
                tray._stop()
                return
            self._tray = tray
        tray._change(0, 0)

    def run(self):
        try:
            # Visibility and registrations are managed in _mainloop.
            _Tray(self).run(setup=lambda icon: None)
        except OSError:
            # Failure creating the callback window is reported via no_tray.
            pass
        finally:
            with self._lock:
                self._tray = None
                if not self._stopping:
                    self.jobs.put('no_tray')
                self._stopping = True

    def change_hotkey(self, name):
        with self._lock:
            if self._stopping or name not in HOTKEYS:
                self.jobs.put(('hotkey', name, False))
                return
            self._requests.append(name)
            if self._tray and not win32.PostMessage(self._tray._hwnd, _CHANGE, 0, 0):
                self._requests.pop()
                self.jobs.put(('hotkey', name, False))

    def stop(self):
        with self._lock:
            self._stopping = True
            if self._tray:
                self._tray._stop()
