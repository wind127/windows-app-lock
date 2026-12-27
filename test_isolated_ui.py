"""Run as a script under test_desktop.run_isolated, never on the input desktop."""
import ctypes as ct
from ctypes import wintypes as wt
import os
from pathlib import Path
from time import monotonic, sleep
import tempfile
import tkinter as tk
import unittest
import sys
from importlib.util import find_spec

def require_isolated():
    u = ct.WinDLL('user32',use_last_error=True)
    u.GetThreadDesktop.argtypes=[wt.DWORD]
    u.GetThreadDesktop.restype=wt.HANDLE
    desk = u.GetThreadDesktop(ct.windll.kernel32.GetCurrentThreadId())
    input_flag=wt.BOOL(1)
    size=wt.DWORD()
    if not desk or not u.GetUserObjectInformationW(wt.HANDLE(desk),6,ct.byref(input_flag),ct.sizeof(input_flag),ct.byref(size)) or input_flag.value:
        raise RuntimeError("Refusing to run on the interactive desktop")


@unittest.skipUnless(__name__=='__main__','Run with test_desktop.run_isolated')
class RealWindow(unittest.TestCase):
    def test_windows_activation_and_pin(self):
        require_isolated()
        self.assertTrue(find_spec('linked_guard'), 'Linked desktop UI is not implemented')
        import window_guard as wg
        from linked_guard import LinkedGuard
        from desktop_windows import DesktopWindows
        from guard_history import History
        import zone_status as zs
        import uuid, threading, json
        zs._PIPE=r'\\.\pipe\wg-fixture-'+uuid.uuid4().hex
        zs._INTERVAL=.06
        class Pipe(zs.ZoneWatcher):
            def __init__(self):
                super().__init__()
                self.mode=False
                self.running=True
                self.good=0
                self.ready=threading.Event()
                threading.Thread(target=self.answer,daemon=True).start()
                assert self.ready.wait(3)
            def answer(self):
                win=zs._win
                while self.running:
                    handle=win.CreateNamedPipe(zs._PIPE,win.PIPE_ACCESS_DUPLEX | win.FILE_FLAG_OVERLAPPED |
                        win.FILE_FLAG_FIRST_PIPE_INSTANCE, win.PIPE_WAIT,1,4096,4096,0,0)
                    try:
                        op=win.ConnectNamedPipe(handle,overlapped=True)
                        self.ready.set()
                        op.GetOverlappedResult(True)
                        op,_=win.ReadFile(handle,4096,overlapped=True)
                        op.GetOverlappedResult(True)
                        assert bytes(op.getbuffer())==b'{"cmd":"get_status"}\n'
                        data=dict(type='status',hidden=self.mode,monitoring=True,auth_pending=False,active_deck='test')
                        buf=json.dumps(data).encode()+b'\n'
                        op,_=win.WriteFile(handle,buf,overlapped=True)
                        op.GetOverlappedResult(True)
                        self.good+=1
                        try:
                            ack,_=win.ReadFile(handle,1,overlapped=True)
                            ack.GetOverlappedResult(True)
                        except OSError:
                            pass
                    finally:
                        win.CloseHandle(handle)
            def post(self, mode):
                self.mode=mode
            def close(self):
                super().close()
                self.running=False
                zs.read_status(300)
        pwd='851276'
        folder=Path(tempfile.mkdtemp(prefix="guard-check-"))
        app=Path(sys.executable).name
        root=tk.Tk()
        root.withdraw()
        # Two real Tk top-levels on a separate non-interactive test desktop.
        win=tk.Toplevel(root)
        win.title('private-not-for-log')
        win.geometry('460x300+50+50')
        root.update()
        handle=int(win.frame(),16)
        u=wg.user32
        watcher=Pipe()
        watcher.post(False)
        cfg=dict(protected_apps=[dict(name=app,path=sys.executable)],pin=wg.make_pin(pwd))
        class OwnFixture(DesktopWindows):
            def accepts(self,name,hwnd,pid):
                return pid==os.getpid() and hwnd in (0,handle)
        windows=OwnFixture(cfg['protected_apps'])
        desk=LinkedGuard(root,folder,cfg,watcher,windows,tray=False)
        def pump(seconds=0.36):
            stop=monotonic()+seconds
            while monotonic()<stop:
                root.update()
                sleep(.008)
        try:
            pump()
            self.assertTrue(u.IsWindowVisible(handle))
            desk.show()
            pump(.15)
            self.assertTrue(desk.navigation[0].winfo_viewable())
            normal = root.geometry()
            width, height = root.minsize()
            root.geometry(f'{width}x{height}')
            pump(.12)
            for button in (desk.tray_button, desk.exit_button, desk.lock_button, desk.add_button):
                self.assertTrue(button.winfo_viewable())
                self.assertGreaterEqual(button.winfo_height(), desk.view.px(28))
            root.geometry(normal)
            pump(.12)
            self.assertTrue(desk.remove_button.instate(['disabled']))
            self.assertTrue(desk.unlock_button.instate(['disabled']))
            desk.apps_list.selection_set(app)
            pump(.15)
            self.assertTrue(desk.remove_button.instate(['!disabled']))
            self.assertTrue(desk.unlock_button.instate(['disabled']))
            desk.hide_main()
            # ZoneDeck owns the initial hide. It should never trigger a PIN.
            u.ShowWindow(handle,0)
            watcher.post(True)
            pump(.7)
            self.assertIn(app,desk.guard.armed)
            self.assertIsNone(desk.prompt)
            self.assertEqual([],desk.guard.pending)
            desk.show()
            pump(.15)
            self.assertTrue(desk.unlock_button.instate(['!disabled']))
            desk.hide_main()
            u.ShowWindow(handle,5)
            pump()
            self.assertFalse(u.IsWindowVisible(handle))
            self.assertIsNotNone(desk.prompt)
            self.assertTrue(desk.prompt.winfo_viewable())
            self.assertEqual('●', desk.pin_entry.cget('show'))
            self.assertTrue(desk.confirm.winfo_viewable())
            self.assertLessEqual(desk.confirm.winfo_rooty()+desk.confirm.winfo_height(),
                                 desk.prompt.winfo_rooty()+desk.prompt.winfo_height())
            desk.pin_entry.insert(0,'000000')
            desk.submit()
            pump(.2)
            self.assertFalse(u.IsWindowVisible(handle))
            self.assertEqual('',desk.pin_entry.get())
            self.assertIn('不正确',desk.auth_text.get())
            self.assertTrue(desk.cancel_button.winfo_viewable())
            self.assertNotEqual(desk.auth_label.cget('foreground'),desk.view.dim)
            desk.dismiss()
            pump(.4)
            self.assertIsNone(desk.prompt)
            self.assertFalse(u.IsWindowVisible(handle))
            u.ShowWindow(handle,5)
            pump()
            self.assertIsNotNone(desk.prompt)
            desk.pin_entry.insert(0,pwd)
            desk.submit()
            pump()
            self.assertTrue(u.IsWindowVisible(handle))
            self.assertIsNone(desk.prompt)
            self.assertFalse(desk.guard.armed)
            watcher.post(False)
            pump(.22)
            watcher.post(True)
            pump()
            self.assertFalse(u.IsWindowVisible(handle))
            self.assertIsNone(desk.prompt)
            desk.guard.request(app,manual=True)
            pump()
            desk.pin_entry.insert(0,pwd)
            desk.submit()
            pump()
            self.assertTrue(u.IsWindowVisible(handle))
            self.assertGreater(watcher.good,3)
            desk.show()
            desk.navigation[1].invoke()
            pump(.3)
            self.assertTrue(desk.unlock_button.instate(['disabled']))
            self.assertTrue(desk.history_button.winfo_viewable())
            self.assertGreater(len(desk.history_list.get_children()),4)
            self.assertTrue(desk.history_list.winfo_viewable())
            self.assertGreater(desk.history_list.winfo_height(),75)
            events=History(folder/'history').recent()
            for value in ['待验证','已取消','失败','成功','已静默上锁']:
                self.assertTrue(any(r['result']==value for r in events),value)
            self.assertNotIn(pwd,str(events))
            self.assertNotIn('private-not-for-log',str(events))
            self.assertIn('time',events[0])
            for result in ('成功', '失败', '已取消'):
                desk.filters[result].invoke()
                pump(.08)
                self.assertEqual([result for r in events if r['result'] == result],
                                 list(desk.history_list.results.values()))
            desk.filters['全部'].invoke()
            self.assertEqual(len(events), len(desk.history_list.results))
            self.assertEqual(events, History(folder/'history').recent())

            # Exercise the history viewport, including the final row after a scroll.
            desk.history_list.show_events((events*40)[:200])
            pump(.12)
            bar = desk.history_list.bar
            self.assertTrue(bar.winfo_viewable())
            self.assertGreater(bar.winfo_width(), 4)
            self.assertIn('thumb', bar.identify(bar.winfo_width()//2, 5))
            desk.history_list.yview_moveto(1)
            pump(.18)
            displayed={b.row_id for b in desk.history_list.badges if b.winfo_viewable()}
            self.assertIn(desk.history_list.get_children()[-1],displayed)
            self.assertLess(len(desk.history_list.badges),25)

            from tkinter import ttk
            from unittest.mock import patch
            def children(parent,kind):
                for child in parent.winfo_children():
                    if isinstance(child,kind):
                        yield child
                    yield from children(child,kind)
            def confirm_dialog():
                popup=next(w for w in children(root,tk.Toplevel) if w is not win)
                field=next(children(popup,ttk.Entry))
                field.insert(0,pwd)
                button=next(b for b in children(popup,ttk.Button) if b.cget('text')=='确认')
                button.invoke()
            root.after(250,confirm_dialog)
            self.assertTrue(desk.authorize())
            fixture=dict(name='DemoNotes.exe',title='Example',path=r'X:\Example\DemoNotes.exe')
            with patch.object(wg,'visible_apps',return_value=[fixture]), \
                 patch.object(desk,'authorize',return_value=True), \
                 patch.object(desk,'add_app') as added:
                desk.add()
                pump(.16)
                popup=next(w for w in children(root,tk.Toplevel) if w is not win)
                table=next(children(popup,ttk.Treeview))
                choose=next(b for b in children(popup,ttk.Button) if b.cget('text')=='添加应用')
                self.assertTrue(choose.instate(['disabled']))
                search = next(children(popup, ttk.Entry))
                search.insert(0, 'no-match')
                pump(.06)
                self.assertFalse(table.get_children())
                self.assertTrue(choose.instate(['disabled']))
                search.delete(0, 'end')
                search.insert(0, 'EXAMPLE')
                pump(.06)
                self.assertEqual(len(table.get_children()), 1)
                table.selection_set(table.get_children()[0])
                pump(.12)
                choose.invoke()
                added.assert_called_once_with(fixture['name'],fixture['path'])
        finally:
            desk.shutdown()


if __name__=='__main__':
    require_isolated()
    unittest.main(verbosity=2)
