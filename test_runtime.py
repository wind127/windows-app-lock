import ctypes as ct
from ctypes import wintypes as wt
import unittest
from unittest.mock import patch
import sys
from pathlib import Path
import tempfile
import json
import uuid

import standalone_guard as guard
import window_guard as wg
from desktop_controls import HOTKEYS
from desktop_windows import DesktopWindows, suitable


class Checks(unittest.TestCase):
    def test_language_preference_only_overrides_defaults_in_the_local_profile(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        folder, source = home/'data', home/'reference.json'
        guard.save_json(source, {'language': 'en'})
        cfg = guard.load_local(folder, source)
        self.assertNotIn('language', cfg)
        for saved, expected in [('zh-CN', 'zh-CN'), ('en', 'en'), ('auto', 'auto'),
                                ('unknown', 'auto'), ([], 'auto')]:
            with self.subTest(saved=saved):
                path = folder/'config.json'
                guard.save_json(path, dict(cfg, hotkey=HOTKEYS[-1], language=saved))
                before = path.read_bytes()
                loaded = guard.load_local(folder, source)
                self.assertEqual(expected, loaded['language'])
                self.assertEqual(HOTKEYS[-1], loaded['hotkey'])
                self.assertEqual(before, path.read_bytes())

    def test_fresh_start_has_no_default_pin_or_apps(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            fresh = guard.load_local(home/'data', home/'missing.json')
            self.assertEqual(fresh, dict(pin=None, protected_apps=[]))

    def test_only_supported_local_hotkeys_are_loaded(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)/'data'
            source = Path(tmp)/'reference.json'
            guard.save_json(source, {'hotkey': HOTKEYS[-1], 'unlock_all': True})
            self.assertEqual(guard.load_local(folder, source), dict(pin=None, protected_apps=[]))
            for key in (*HOTKEYS, 'unknown', '', None, 1, False, [], {}):
                with self.subTest(key=key):
                    guard.save_json(folder/'config.json', {'hotkey': key, 'unlock_all': True})
                    cfg = guard.load_local(folder, source)
                    self.assertNotIn('unlock_all', cfg)
                    if key in HOTKEYS:
                        self.assertEqual(cfg['hotkey'], key)
                    else:
                        self.assertNotIn('hotkey', cfg)

    def test_config_import_is_separate(self):
        folder=Path(self.enterContext(tempfile.TemporaryDirectory()))
        original=folder/'reference.json'
        config=dict(protected_apps=[dict(name='test.exe',path=str(folder/'test.exe'))],pin=wg.make_pin('415726'),start_with_windows=True)
        source=json.dumps(config)
        original.write_text(source,encoding='utf-8')
        appdata=folder/'local'
        cfg=guard.load_local(appdata, original)
        self.assertEqual(config['protected_apps'],cfg['protected_apps'])
        self.assertTrue(wg.check_pin('415726',cfg['pin']))
        self.assertNotIn('415726',(appdata/'config.json').read_text(encoding='utf-8'))
        self.assertEqual(source, original.read_text(encoding='utf-8'))
        self.assertNotIn('start_with_windows',cfg)
        other=folder/'other.json'
        other.write_text('{"protected_apps":[]}',encoding='utf-8')
        self.assertEqual(cfg,guard.load_local(appdata,other))

    def test_no_invalid_settings_overwrite(self):
        folder=Path(self.enterContext(tempfile.TemporaryDirectory()))
        (folder/'config.json').write_text('{bad', encoding='utf-8')
        with self.assertRaises(ValueError): guard.load_local(folder, folder/'not-real')
        self.assertEqual('{bad',(folder/'config.json').read_text(encoding='utf-8'))

    def test_ignore_non_application_windows(self):
        self.assertTrue(suitable('Chrome_WidgetWin_1',0,1100,580,False))
        self.assertTrue(suitable('Chrome_WidgetWin_1',0,0,0,True))
        self.assertFalse(suitable('tooltips_class32',0,0,0,True))
        self.assertFalse(suitable('tooltips_class32',0,130,75,False))
        self.assertFalse(suitable('Chrome_WidgetWin_1',0x80,130,75,False))
        self.assertFalse(suitable('Chrome_WidgetWin_1',0x08000000,130,75,False))
        self.assertFalse(suitable('Chrome_WidgetWin_1',0,0,0,False))

    def test_guard_never_hides_own_process(self):
        import os
        exe=Path(sys.executable)
        win=DesktopWindows([dict(name=exe.name,path=str(exe))])
        self.assertFalse(win.accepts(exe.name,123,os.getpid()))


class InstanceTests(unittest.TestCase):
    def test_one_instance_per_session_and_release(self):
        key='Local\\WindowGuardTest'+uuid.uuid4().hex
        with guard.Instance(key) as first:
            self.assertTrue(first.primary)
            with guard.Instance(key) as second:
                self.assertFalse(second.primary)
        with guard.Instance(key) as replacement:
            self.assertTrue(replacement.primary)

    def test_duplicate_does_not_signal_previous_version(self):
        # Simulate the previous version's named event without touching a real instance.
        kernel = ct.WinDLL('kernel32', use_last_error=True)
        kernel.CreateEventW.argtypes = (ct.c_void_p, wt.BOOL, wt.BOOL, wt.LPCWSTR)
        kernel.CreateEventW.restype = wt.HANDLE
        kernel.WaitForSingleObject.argtypes = (wt.HANDLE, wt.DWORD)
        kernel.WaitForSingleObject.restype = wt.DWORD
        kernel.CloseHandle.argtypes = (wt.HANDLE,)
        key = 'Local\\WindowGuardTest'+uuid.uuid4().hex
        event = kernel.CreateEventW(None, False, False, key)
        self.assertTrue(event)
        try:
            with guard.Instance(key) as duplicate:
                self.assertFalse(duplicate.primary)
            self.assertEqual(kernel.WaitForSingleObject(event, 0), 258)  # WAIT_TIMEOUT
        finally:
            kernel.CloseHandle(event)


class StartupTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(wg, 'program_dir', return_value=self.home))
        self.enterContext(patch.object(wg, 'CONFIG_FILE', self.home/'reference.json'))
        self.enterContext(patch.object(guard, 'load_local', side_effect=AssertionError('profile access')))
        self.enterContext(patch.object(guard.tk, 'Tk', side_effect=AssertionError('unexpected UI')))
        self.instance = self.enterContext(patch.object(guard, 'Instance'))
        self.instance.return_value.__enter__.return_value.primary = False

    def invoke(self, *options):
        with patch.object(sys, 'argv', ['WindowGuard.exe', *options]):
            code = guard.main()
        self.assertEqual([], list(self.home.iterdir()))
        return code

    def test_check_only_reads_packaged_resources(self):
        self.assertEqual(0, self.invoke('--check'))
        with patch.object(guard, 'icons_ready', return_value=False):
            self.assertEqual(2, self.invoke('--check'))
        self.instance.assert_not_called()

    def test_unknown_or_mixed_options_never_launch(self):
        for args in (('--unknown',), ('--tray', 'extra'), ('--check', '--tray'), ('--check', 'extra')):
            with self.subTest(args=args):
                self.assertEqual(2, self.invoke(*args))
        self.instance.assert_not_called()

    def test_normal_and_tray_duplicate_exit_silently(self):
        self.assertEqual(0, self.invoke())
        self.assertEqual(0, self.invoke('--tray'))
        self.assertEqual(2, self.instance.call_count)


class ShowEvents(unittest.TestCase):
    def setUp(self):
        import desktop_windows as d
        self.app = 'SampleBrowser.exe'
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.path = str(self.folder/self.app)
        self.windows = DesktopWindows([dict(name=self.app, path=self.path)])
        self.log = []
        self.protection = guard.Protection([self.app], True, self.windows,
                                           lambda *ev: self.log.append(ev), lambda _: None)
        self.protection.lock()
        self.log.clear()
        self.windows.on_show = self.protection.cover_shown
        self.api = self.enterContext(patch.object(d, 'u'))
        self.style = self.enterContext(patch.object(d, '_style', return_value=0))
        self.enterContext(patch.object(d, '_iconic', return_value=False))
        self.enterContext(patch.object(d, '_main_window', return_value=True))
        self.show = self.enterContext(patch.object(d, '_async', return_value=True))
        self.enterContext(patch.object(wg, 'window_pid', return_value=711))
        self.process = self.enterContext(patch.object(wg, 'process_path', return_value=self.path))

    def notify(self, event, child=0):
        self.windows._notification(None, event, 951, 0, child, 0, 0)

    def test_hide_precedes_scan_and_prompt_even_for_new_process(self):
        import desktop_windows as d
        self.notify(d.EVENT_SHOW)
        self.show.assert_called_once_with(951, 0)
        self.assertEqual({(951, 711)}, self.protection.held[self.app])
        self.notify(d.EVENT_FOREGROUND)
        self.show.assert_called_once_with(951, 0)
        self.assertEqual([], self.log)
        self.assertEqual([], self.protection.pending)
        self.notify(d.EVENT_HIDE)
        self.notify(d.EVENT_SHOW)
        self.assertEqual(2, self.show.call_count)
        self.protection.flush_wakeups()
        self.protection.flush_wakeups()
        self.assertEqual([self.app], self.protection.pending)
        self.assertEqual([(self.app, '窗口唤回', '待验证')], self.log)

    def test_skip_children_wrong_path_and_unlocked_apps(self):
        import desktop_windows as d
        self.notify(d.EVENT_SHOW, child=1)
        self.style.return_value = 0x40000000
        self.notify(d.EVENT_SHOW)
        self.style.return_value = 0
        self.windows._pids[711] = self.app
        self.process.return_value = str(self.folder/'other'/self.app)
        self.notify(d.EVENT_FOREGROUND)
        self.protection.release(self.app)
        self.process.return_value = self.path
        self.notify(d.EVENT_SHOW)
        self.show.assert_not_called()

    def test_release_before_tick_restores_new_window_without_stale_prompt(self):
        import desktop_windows as d
        self.notify(d.EVENT_SHOW)
        self.protection.release(self.app)
        self.show.assert_called_with(951, 8)
        self.protection.lock()
        self.protection.flush_wakeups()
        self.assertEqual([], self.protection.pending)

    def test_cancel_before_tick_or_lookup_error_never_leaves_a_prompt(self):
        import desktop_windows as d
        self.process.side_effect = OSError()
        self.notify(d.EVENT_SHOW)
        self.show.assert_not_called()
        self.assertTrue(self.windows.events)
        self.process.side_effect = None
        self.notify(d.EVENT_SHOW)
        self.show.assert_called_once_with(951, 0)
        self.protection.cancel()
        self.protection.flush_wakeups()
        self.assertEqual([], self.protection.pending)


class Edges(unittest.TestCase):
    def test_different_path_does_not_keep_an_exited_target_running(self):
        import desktop_windows as d
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        name = 'DemoNotes.exe'
        win = d.DesktopWindows([dict(name=name, path=str(folder/'Demo'/name))])
        with patch.object(wg, 'processes', return_value={23783: {'name':name}}), \
             patch.object(wg, 'process_path', return_value=str(folder/'Copy'/name)):
            win._reload(42)
        self.assertEqual(set(), win.running)
        self.assertEqual({}, win._pids)

    def test_same_filename_elsewhere_not_locked(self):
        import desktop_windows as d
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        browser = str(folder/'Edge'/'msedge.exe')
        win=d.DesktopWindows([dict(name='msedge.exe',path=browser)])
        with patch.object(wg,'process_path',return_value=str(folder/'other'/'msedge.exe')):
            self.assertFalse(win.accepts('msedge.exe',99,238081))
        with patch.object(wg,'process_path',return_value=browser.swapcase()):
            self.assertTrue(win.accepts('msedge.exe',99,238081))
        prefix=str(folder/'Program Files'/'WindowsApps'/'OpenAI.Codex_')
        suffix=r'_x64__testid\app\ChatGPT.exe'
        win=d.DesktopWindows([dict(name='ChatGPT.exe',path=prefix+'1.2.3.4'+suffix)])
        with patch.object(wg,'process_path',return_value=prefix+'3.1.4.0'+suffix):
            self.assertTrue(win.accepts('ChatGPT.exe',10,31459))

    def test_restore_keeps_minimized_state_without_activation(self):
        import desktop_windows as d
        app = 'DemoNotes.exe'
        ref = (123, 456)
        win = DesktopWindows([dict(name=app, path='')])
        with patch.object(win, '_same', return_value=True), \
             patch.object(d, 'u') as user, patch.object(d, '_iconic') as iconic, \
             patch.object(d, '_async', return_value=True) as show:
            user.IsWindowVisible.return_value = True
            # Same window twice. The first lock must not affect the next restore.
            for minimized, mode in ((True, 7), (False, 8)):
                iconic.return_value = minimized
                self.assertTrue(win.hide(app, ref))
                show.assert_called_with(ref[0], 0)
                self.assertTrue(win.restore(app, ref))
                show.assert_called_with(ref[0], mode)

    def test_slow_hide_is_not_an_activation(self):
        import desktop_windows as d
        app='sample.exe'
        w=d.DesktopWindows([dict(name=app,path='')])
        ref=(313,603)
        self.assertTrue(hasattr(w,'settle'),'No hide acknowledgement')
        w._queued[ref]=1.0
        w.visible[app]={ref}
        self.assertEqual({app:set()},w.settle(1.8))
        self.assertEqual([app],w.hide_failures)
        self.assertEqual({app:set()},w.settle(1.9))
        self.assertEqual([],w.hide_failures)
        w.visible[app]=set()
        w.settle(2)
        w.visible[app]={ref}
        self.assertEqual({app:{ref}},w.settle(2.2))

    def test_edge_extra_uses_nonactivating_minimize_for_one_restore_only(self):
        import desktop_windows as d
        app = 'msedge.exe'
        ref = (4321, 321)
        win = DesktopWindows([dict(name=app, path='')])
        with patch.object(win, '_same', return_value=True), \
             patch.object(d, '_async', return_value=True) as show:
            self.assertTrue(win.restore(app, ref, minimize=True))
            show.assert_called_once_with(ref[0], 7)
            self.assertTrue(win.restore(app, ref))
            show.assert_called_with(ref[0], 8)
            win._same.return_value = False
            self.assertFalse(win.restore(app, ref, minimize=True))
            self.assertEqual(2, show.call_count)
