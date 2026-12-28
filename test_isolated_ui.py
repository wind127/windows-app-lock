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
import secrets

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
    def test_language_switch_keeps_lock_prompt_history_and_preferences(self):
        require_isolated()
        from unittest.mock import Mock, patch
        from standalone_guard import StandaloneGuard, load_local, read_json, save_json, HOTKEYS
        from guard_i18n import LANGUAGES
        import window_guard as wg

        folder = Path(tempfile.mkdtemp(prefix='guard-language-'))
        path = folder/'config.json'
        app = 'Sample.exe'
        secret = str(100000 + secrets.randbelow(900000))
        initial = dict(protected_apps=[dict(name=app, path='')], pin=wg.make_pin(secret),
                       hotkey=HOTKEYS[-1])
        save_json(path, initial)
        original = path.read_bytes()
        windows = Mock(running={app}, visible={}, events=[], hide_failures=[])
        windows.snapshot.return_value = {}
        root = tk.Tk()
        root.withdraw()
        with patch('guard_i18n.system_language', return_value='zh-CN'):
            ui = StandaloneGuard(root, folder, load_local(folder, path), windows, tray=False)
        self.addCleanup(ui.shutdown)
        ui.show()
        root.update()
        self.assertEqual(original, path.read_bytes())
        self.assertEqual('跟随系统', ui.language_box.get())
        self.assertEqual('添加应用', ui.add_button.cget('text'))

        def choose(language):
            ui.language_box.current(LANGUAGES.index(language))
            ui.language_box.event_generate('<<ComboboxSelected>>')
            root.update()

        ui.tray, ui.tray_thread = Mock(visible=True), Mock()
        ui.hotkey_result(HOTKEYS[-1], True)
        ui.apps_list.selection_set(app)
        choose('en')
        ui.tray.refresh_language.assert_called_once()
        ui.tray.change_hotkey.assert_not_called()
        self.assertEqual('Off', ui.hotkey_box.get())
        self.assertEqual('Add app', ui.add_button.cget('text'))
        self.assertEqual('Change PIN', ui.pin_button.cget('text'))
        self.assertEqual('Application', ui.apps_list.heading('#0','text'))
        self.assertEqual((app,), ui.apps_list.selection())
        self.assertEqual('Running', ui.apps_list.item(app, 'values')[0].strip())
        self.assertEqual(dict(initial, language='en'), read_json(path))
        self.assertEqual('en', load_local(folder, path)['language'])
        ui.change_hotkey()
        ui.tray.change_hotkey.assert_called_once_with(HOTKEYS[-1])
        ui.hotkey_result(HOTKEYS[-1], True)
        with patch('standalone_guard.save_json', side_effect=OSError), \
             patch('standalone_guard.messagebox.showerror') as error:
            choose('zh-CN')
            error.assert_called_once()
        self.assertEqual('English', ui.language_box.get())
        self.assertEqual('en', ui.tr.language)
        self.assertEqual(dict(initial, language='en'), read_json(path))

        ui.manual_lock()
        ui.unlock_all()
        root.update()
        self.assertEqual('Unlock all', ui.confirm.cget('text'))
        self.assertIn('1 app.', ui.prompt_hint.cget('text'))
        ui.pin_entry.insert(0,'x')
        ui.submit()
        self.assertIn('Incorrect PIN', ui.auth_text.get())
        ui.show()
        ui.pin_entry.insert(0, secret)
        prompt = ui.prompt
        choose('zh-CN')
        self.assertIs(prompt, ui.prompt)
        self.assertIn('不正确', ui.auth_text.get())
        self.assertEqual('解锁全部', ui.confirm.cget('text'))
        self.assertEqual({app}, ui.guard.armed)
        self.assertEqual([app], ui.guard.pending)
        ui.submit()
        self.assertIsNone(ui.prompt)
        self.assertFalse(ui.guard.armed)
        ui.book.select(1)
        root.update()
        ui.filter_events('成功')
        events = ui.history.recent()
        with patch('guard_i18n.system_language', return_value='en'):
            choose('auto')
        self.assertEqual('System default', ui.language_box.get())
        self.assertEqual('Event', ui.history_list.heading('事件','text'))
        self.assertEqual('成功', ui.result_filter)
        self.assertEqual('1 event', ui.match_count.cget('text'))
        row, = ui.history_list.get_children()
        self.assertEqual('All apps', ui.history_list.item(row, 'values')[1].strip())
        self.assertEqual('PIN check', ui.history_list.item(row, 'values')[2].strip())
        self.assertEqual(events, ui.history.recent())
        self.assertEqual(dict(initial, language='auto'), read_json(path))

    def test_unlock_scope_in_real_dialog(self):
        require_isolated()
        from unittest.mock import Mock, patch
        from standalone_guard import StandaloneGuard, load_local, read_json, save_json
        import window_guard as wg

        a,b='DemoNotes.exe','SampleBrowser.exe'
        value=str(100000+secrets.randbelow(900000))
        cfg=dict(language='zh-CN',protected_apps=[dict(name=name,path='') for name in (a,b)],
                 pin=wg.make_pin(value))
        windows=Mock(running={a,b},visible={},events=[],hide_failures=[])
        windows.snapshot.return_value={}
        folder=Path(tempfile.mkdtemp(prefix='guard-scope-'))
        save_json(folder/'config.json',cfg)
        root=tk.Tk()
        root.withdraw()
        ui=StandaloneGuard(root,folder,cfg,windows,tray=False)
        self.addCleanup(ui.shutdown)

        from desktop_controls import HOTKEYS
        ui.show()
        ui.tray=Mock(visible=True)
        ui.tray_thread=Mock()
        ui._dispatch(('hotkey', HOTKEYS[0], True))
        ui.hotkey_box.current(1)
        ui.hotkey_box.event_generate('<<ComboboxSelected>>')
        root.update()
        ui.tray.change_hotkey.assert_called_once_with(HOTKEYS[1])
        ui._dispatch(('hotkey', HOTKEYS[1], False))
        self.assertEqual(HOTKEYS[0],ui.hotkey_box.get())
        self.assertIn('注册失败',ui.status.get())
        ui._dispatch(('hotkey', HOTKEYS[2], True))
        self.assertEqual(HOTKEYS[2],load_local(folder,folder/'missing')['hotkey'])
        ui._dispatch('toggle')
        self.assertEqual('withdrawn',root.state())
        self.assertIsNone(ui.prompt)
        maps, reveals = [], []
        original = tk.Toplevel.attributes
        def capture_map(event):
            if event.widget is ui.prompt:
                maps.append((ui.prompt.wm_geometry(), ui.prompt.attributes('-alpha')))
        def attributes(win, *args):
            if win is ui.prompt and args == ('-alpha', 1.0):
                reveals.append((win.wm_geometry(), ui.pin_entry.winfo_ismapped(),
                                ui.confirm.winfo_ismapped(), ui.cancel_button.winfo_ismapped()))
            return original(win, *args)
        root.bind_class('Toplevel', '<Map>', capture_map, add='+')
        with patch.object(tk.Toplevel, 'attributes', attributes):
            ui._dispatch('toggle')
            root.update()
            self.assertTrue(ui.prompt.winfo_viewable())
            previous=ui.prompt
            ui._dispatch('toggle')
            root.update()
            self.assertIs(previous,ui.prompt)
            final = ui.prompt.wm_geometry()
            self.assertEqual([(final, 0.0)], maps)
            self.assertEqual([(final, 1, 1, 1)], reveals)
            self.assertEqual(1.0, ui.prompt.attributes('-alpha'))
        self.assertEqual('解锁全部',ui.confirm.cget('text'))
        self.assertLessEqual(ui.confirm.winfo_rooty()+ui.confirm.winfo_height(),
                             ui.prompt.winfo_rooty()+ui.prompt.winfo_height())
        ui.pin_entry.insert(0,'x')
        ui.confirm.invoke()
        self.assertEqual({a,b},ui.guard.armed)
        self.assertEqual('',ui.pin_entry.get())
        ui.cancel_button.invoke()
        self.assertIsNone(ui.prompt)
        self.assertFalse(ui.guard.pending)
        self.assertEqual({a,b},ui.guard.armed)
        self.assertNotIn('unlock_all',read_json(folder/'config.json'))

        ui._dispatch('toggle')
        root.update()
        ui.pin_entry.insert(0,value)
        # A non-input desktop drops keyboard events. Exercise the actual
        # Return binding via a widget-local Tk event without taking focus.
        on_return=ui.prompt.bind('<Return>')
        self.assertTrue(on_return)
        ui.prompt.bind('<<TestReturn>>',on_return)
        ui.prompt.event_generate('<<TestReturn>>')
        root.update()
        self.assertIsNone(ui.prompt)
        self.assertFalse(ui.guard.armed)
        self.assertFalse(ui.guard.pending)
        self.assertEqual([],read_json(folder/'state.json')['armed'])
        self.assertEqual(HOTKEYS[2],load_local(folder,folder/'missing')['hotkey'])

        ui.guard.lock()
        ui._dispatch('toggle')
        root.update()
        ui.pin_entry.insert(0,value)
        # A new locking action invalidates the previously entered PIN.
        ui.guard.lock()
        ui.guard.request(a)
        ui.submit()
        self.assertEqual({a,b},ui.guard.armed)
        self.assertEqual('',ui.pin_entry.get())
        ui.guard.request(b)
        ui.pin_entry.insert(0,value)
        ui.confirm.invoke()
        self.assertFalse(ui.guard.armed)
        self.assertIsNone(ui.prompt)
        windows.visible={a:{(100, 20)}}
        windows.hide.return_value=False
        ui._dispatch('toggle')
        root.update()
        self.assertEqual('normal',root.state())
        self.assertIn('未能隐藏',ui.status.get())
        ui._dispatch('no_tray')
        self.assertEqual('normal',root.state())
        self.assertTrue(ui.hotkey_box.instate(['disabled']))

    def test_reopen_after_unlock_keeps_three_apps_together(self):
        require_isolated()
        from unittest.mock import Mock
        from standalone_guard import StandaloneGuard, read_json
        import window_guard as wg

        apps=('DemoNotes.exe','SampleBrowser.exe','SampleChat.exe')
        first=apps[0]
        value=str(100000+secrets.randbelow(900000))
        cfg=dict(language='zh-CN',protected_apps=[dict(name=name,path='') for name in apps],
                 pin=wg.make_pin(value))
        visible={name:{(100+i,20+i)} for i,name in enumerate(apps)}
        windows=Mock(running=set(apps),visible=visible,events=[],hide_failures=[])
        windows.snapshot.side_effect=lambda: {name:refs.copy() for name,refs in visible.items()}

        def hide(name,ref):
            visible[name].remove(ref)
            return True

        windows.hide.side_effect=hide
        windows.restore.side_effect=lambda name,ref: visible[name].add(ref)
        folder=Path(self.enterContext(tempfile.TemporaryDirectory(prefix='guard-reopen-')))
        root=tk.Tk()
        root.withdraw()
        ui=StandaloneGuard(root,folder,cfg,windows,tray=False)
        self.addCleanup(ui.shutdown)

        def scan():
            # Drive the normal running-set comparison without timing sleeps.
            root.after_cancel(ui.timer)
            ui._last_scan=0
            ui.tick()
            self.assertEqual(windows.running,ui.last_running)

        def unlock_once():
            self.assertEqual(set(apps),ui.prompt_scope)
            labels=[w.cget('text') for w in ui.pin_entry.master.winfo_children()
                    if isinstance(w,tk.Label)]
            self.assertTrue(any('解锁 3 个应用' in text for text in labels),labels)
            ui.pin_entry.insert(0,value)
            ui.confirm.invoke()
            self.assertIsNone(ui.prompt)
            self.assertFalse(ui.guard.armed)
            self.assertEqual([],read_json(folder/'state.json')['armed'])
            self.assertTrue(all(visible.values()))

        ui._dispatch('toggle')
        self.assertFalse(any(visible.values()))
        ui._dispatch('toggle')
        unlock_once()
        windows.running.remove(first)
        visible[first].clear()
        scan()
        self.assertFalse(ui.guard.armed)
        windows.running.add(first)
        visible[first].add((200,40))
        scan()
        self.assertIsNone(ui.prompt)
        self.assertTrue(all(visible.values()))
        self.assertEqual([],read_json(folder/'state.json')['armed'])

        ui._dispatch('toggle')
        self.assertEqual(set(apps),ui.guard.armed)
        self.assertFalse(any(visible.values()))
        self.assertIsNone(ui.prompt)
        visible[first].add((200,40))
        scan()
        unlock_once()
        self.assertEqual({(200,40)},visible[first])

    def test_windows_activation_and_pin(self):
        require_isolated()
        import window_guard as wg
        from standalone_guard import StandaloneGuard
        from desktop_windows import DesktopWindows
        from guard_history import History
        pwd=str(100000+secrets.randbelow(900000))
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
        second=tk.Toplevel(root)
        second.geometry('380x240+600+200')
        root.update()
        other=int(second.frame(),16)
        names={handle:app, other:'SecondFixture.exe'}
        cfg=dict(language='zh-CN',protected_apps=[dict(name=name,path='') for name in names.values()],
                 pin=wg.make_pin(pwd))
        class OwnFixture(DesktopWindows):
            def accepts(self,name,hwnd,pid):
                return pid==os.getpid() and name==names.get(hwnd)
            def _identity(self,hwnd):
                if hwnd in names:
                    return names[hwnd],(hwnd,os.getpid())
            def _reload(self,now):
                self.running=set(names.values())
                self._check_after=now+1
        windows=OwnFixture(cfg['protected_apps'])
        desk=StandaloneGuard(root,folder,cfg,windows,tray=False)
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
            desk.jobs.put('toggle')
            pump(.7)
            self.assertFalse(u.IsWindowVisible(handle))
            self.assertFalse(u.IsWindowVisible(other))
            self.assertIn(app,desk.guard.armed)
            self.assertIsNone(desk.prompt)
            self.assertEqual([],desk.guard.pending)
            desk.jobs.put('history')
            pump(.15)
            desk.jobs.put('show')
            pump(.2)
            self.assertEqual(0,desk.book.index('current'))
            self.assertFalse(u.IsWindowVisible(handle))
            self.assertFalse(u.IsWindowVisible(other))
            self.assertIsNone(desk.prompt)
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
            self.assertTrue(u.IsWindowVisible(other))
            desk.jobs.put('toggle')
            pump()
            self.assertFalse(u.IsWindowVisible(handle))
            self.assertFalse(u.IsWindowVisible(other))
            self.assertIsNone(desk.prompt)
            desk.jobs.put('toggle')
            pump()
            self.assertEqual(set(names.values()),desk.prompt_scope)
            desk.pin_entry.insert(0,pwd)
            desk.confirm.invoke()
            pump()
            self.assertTrue(u.IsWindowVisible(handle))
            self.assertTrue(u.IsWindowVisible(other))
            self.assertIsNone(desk.prompt)
            u.ShowWindow(other,7)
            pump()
            self.assertTrue(u.IsIconic(other))
            desk._dispatch('toggle')
            pump()
            self.assertFalse(u.IsWindowVisible(other))
            desk._dispatch('toggle')
            desk.pin_entry.insert(0,pwd)
            desk.submit()
            pump()
            self.assertTrue(u.IsWindowVisible(other))
            self.assertTrue(u.IsIconic(other))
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
                popup=next(w for w in children(root,tk.Toplevel) if w not in (win,second))
                field=next(children(popup,ttk.Entry))
                field.insert(0,pwd)
                button=next(b for b in children(popup,ttk.Button) if b.cget('text')=='确认')
                button.invoke()
            root.after(250,confirm_dialog)
            self.assertTrue(desk.authorize())
            fixture=dict(name='DemoNotes.exe',title='Example',path=str(folder/'DemoNotes.exe'))
            with patch.object(wg,'visible_apps',return_value=[fixture]), \
                 patch.object(desk,'authorize',return_value=True), \
                 patch.object(desk,'add_app') as added:
                desk.add()
                pump(.16)
                popup=next(w for w in children(root,tk.Toplevel) if w not in (win,second))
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
                before = table.selection()
                desk.language_box.current(2)
                desk.language_box.event_generate('<<ComboboxSelected>>')
                pump(.12)
                self.assertEqual('Add app', choose.cget('text'))
                self.assertEqual('Window title', table.heading('title','text'))
                self.assertEqual('EXAMPLE', search.get())
                self.assertEqual(before, table.selection())
                choose.invoke()
                added.assert_called_once_with(fixture['name'],fixture['path'])
        finally:
            desk.shutdown()


if __name__=='__main__':
    require_isolated()
    unittest.main(verbosity=2)
