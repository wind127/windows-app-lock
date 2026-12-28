"""Read public top-level visibility events. No keyboard or input monitoring."""
from collections import deque
import ctypes as ct
from ctypes import wintypes as wt
import os
import re
from pathlib import Path
import time

import window_guard as wg

u = wg.user32
HW = wt.HWND
EVENT_FOREGROUND, EVENT_SHOW, EVENT_HIDE = 3, 0x8002, 0x8003
WCALL = ct.WINFUNCTYPE(None, wt.HANDLE, wt.DWORD, HW, wt.LONG, wt.LONG, wt.DWORD, wt.DWORD)


def _use(name, result, *arguments):
    fn = getattr(u, name)
    fn.argtypes, fn.restype = arguments, result
    return fn


_event = _use('SetWinEventHook',wt.HANDLE,wt.DWORD,wt.DWORD,wt.HMODULE,WCALL,wt.DWORD,wt.DWORD,wt.DWORD)
_remove = _use('UnhookWinEvent',wt.BOOL,wt.HANDLE)
_class = _use('GetClassNameW',ct.c_int,HW,wt.LPWSTR,ct.c_int)
_iconic = _use('IsIconic',wt.BOOL,HW)
_rect = _use('GetWindowRect',wt.BOOL,HW,ct.POINTER(wt.RECT))
_style = _use('GetWindowLongW',wt.LONG,HW,ct.c_int)
_async = _use('ShowWindowAsync',wt.BOOL,HW,ct.c_int)
_ignored = {'tooltips_class32','#32768','ime','msctfime ui','sysshadow','chrome_legacyrenderwidgethosthwnd',
            'chrome_systemmessagewindow','applicationmanager_immersiveshellwindow','syspager'}


def suitable(cls, exstyle, width, height, minimized):
    return (not exstyle & (0x80 | 0x08000000) and
            cls.casefold() not in _ignored and (minimized or (width > 8 and height > 8)))


def _main_window(hwnd):
    r, cls = wt.RECT(), ct.create_unicode_buffer(256)
    if not _rect(hwnd,ct.byref(r)) or not _class(hwnd,cls,len(cls)):
        return False
    return suitable(cls.value,_style(hwnd,-20),r.right-r.left,r.bottom-r.top,bool(_iconic(hwnd)))


class DesktopWindows:
    def __init__(self, apps):
        self.visible = {}
        self.running = set()
        self.events = deque(maxlen=512)
        self._hooks = []
        self._minimized = set()
        self._queued = {}
        self._delayed=set()
        self.hide_failures=[]
        self.on_show = None
        self._dispatching = False
        self._callback = WCALL(self._notification)
        self.configure(apps)

    def configure(self, apps):
        self.names = {a['name'].casefold():a['name'] for a in apps}
        self.paths = {a['name'].casefold():a.get('path','') for a in apps}
        self.visible = {name:set() for name in self.names.values()}
        self._pids = {}
        self._check_after = 0

    def start(self):
        # Out-of-context notifications are delivered to the Tk message loop.
        for low,high in ((EVENT_FOREGROUND,EVENT_FOREGROUND),(EVENT_SHOW,EVENT_HIDE)):
            handle = _event(low,high,None,self._callback,0,0,2)
            if handle:
                self._hooks.append(handle)
        return len(self._hooks) == 2

    def close(self):
        self.on_show = None
        for h in self._hooks:
            _remove(h)
        self._hooks.clear()

    def _notification(self, hook, event, hwnd, obj, child, thread, stamp):
        if not hwnd or obj or child:
            return
        hwnd = int(hwnd)
        self.events.append((time.monotonic(), event, hwnd))
        # Hooks run on the registering UI thread and can re-enter. Acknowledge
        # hides in event order so an old HIDE cannot cancel a newer request.
        if event == EVENT_HIDE:
            if self._queued:
                ref = (hwnd, wg.window_pid(hwnd))
                self._queued.pop(ref, None)
                self._delayed.discard(ref)
            return
        if self.on_show is None or self._dispatching:
            return
        self._dispatching = True
        try:
            self._shown(hwnd)
        except (OSError, ValueError, RuntimeError):
            # The queued event still triggers a complete scan on the next tick.
            self.rescan()
        finally:
            self._dispatching = False

    def _shown(self, hwnd):
        # A new top-level window can appear between process snapshots. Look
        # up just its owner here. hide() revalidates the PID and complete path.
        if not u.IsWindowVisible(hwnd) or _style(hwnd, -16) & 0x40000000:  # WS_CHILD
            return
        pid = wg.window_pid(hwnd)
        ref = (hwnd, pid)
        if not pid or pid == os.getpid() or ref in self._queued:
            return
        name = self._pids.get(pid)
        if not name:
            path = wg.process_path(pid)
            name = self.names.get(Path(path).name.casefold()) if path else None
        if name and _main_window(hwnd) and self.on_show is not None:
            self.on_show(name, ref)

    def accepts(self,name,hwnd,pid):
        if not pid or pid==os.getpid() or name.casefold() not in self.names:
            return False
        path=wg.process_path(pid)
        if not path or Path(path).name.casefold()!=name.casefold():
            return False
        expected=self.paths[name.casefold()]
        if not expected:
            return True
        def identity(p):
            # Only the Store package version can change, not publisher, architecture or executable.
            return re.sub(r'(\\windowsapps\\[^\\]+_)\d+(?:\.\d+){3}(?=_[a-z0-9]+_)',
                          r'\g<1>VERSION',wg.norm(p).casefold())
        return identity(path)==identity(expected)

    def _identity(self,hwnd):
        pid=wg.window_pid(hwnd)
        name=self._pids.get(pid)
        if not name:
            return None
        return name,(hwnd,pid)

    def _reload(self,now):
        procs=wg.processes()
        if not procs:
            return
        # Only the configured executable counts as running.
        matches={}
        for pid,proc in procs.items():
            name=self.names.get(proc['name'].casefold())
            if name and self.accepts(name,0,pid):
                matches[pid]=name
        self._pids=matches
        self.running=set(self._pids.values())
        self._check_after=now+1.0

    def rescan(self):
        # A program started just before locking may not have generated a foreground event.
        self._check_after=0

    def snapshot(self):
        now=time.monotonic()
        events=list(self.events)
        self.events.clear()
        if now>=self._check_after or any(e in (EVENT_FOREGROUND,EVENT_SHOW)
                                        and wg.window_pid(h) not in self._pids for _,e,h in events):
            self._reload(now)
        visible={n:set() for n in self.names.values()}
        @wg.WNDENUMPROC
        def cb(hwnd,_):
            if u.IsWindowVisible(hwnd):
                identity=self._identity(hwnd)
                if identity:
                    name,ref=identity
                    if _main_window(hwnd) and self.accepts(name,hwnd,ref[1]):
                        visible[name].add(ref)
            return True
        u.EnumWindows(cb,0)
        self.visible=visible
        return self.settle(now)

    def settle(self,now):
        self.hide_failures=[]
        by_ref={ref:app for app,refs in self.visible.items() for ref in refs}
        for ref,stamp in list(self._queued.items()):
            if ref not in by_ref:
                self._queued.pop(ref,None)
                self._delayed.discard(ref)
            elif now-stamp>.5:
                if ref not in self._delayed:
                    self._delayed.add(ref)
                    self.hide_failures.append(by_ref[ref])
                if now-stamp>1.0 and self._same(by_ref[ref],ref):
                    _async(ref[0],0)
                    self._queued[ref]=now
        return {app:refs.difference(self._queued) for app,refs in self.visible.items()}

    def _same(self,app,ref):
        hwnd,pid=ref
        return u.IsWindow(hwnd) and wg.window_pid(hwnd)==pid and self.accepts(app,hwnd,pid)

    def hide(self, app, ref):
        if not self._same(app,ref):
            return False
        if not u.IsWindowVisible(ref[0]):
            return False
        if ref in self._queued:
            return True
        minimized=bool(_iconic(ref[0]))
        ok=bool(_async(ref[0],0))
        if ok:
            if minimized:
                self._minimized.add(ref)
            self._queued[ref]=time.monotonic()
        return ok

    def restore(self, app, ref, *, minimize=False):
        self._queued.pop(ref,None)
        self._delayed.discard(ref)
        mode=7 if minimize or ref in self._minimized else 8  # No activation.
        self._minimized.discard(ref)
        if self._same(app,ref):
            return bool(_async(ref[0],mode))
        return False
