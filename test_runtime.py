import unittest
import sys
from importlib.util import find_spec
from pathlib import Path
import tempfile
import json
import window_guard as wg


class Checks(unittest.TestCase):
    def test_fresh_start_has_no_default_pin_or_apps(self):
        import linked_guard as lg
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            fresh = lg.load_local(home/'data', home/'missing.json')
            self.assertEqual(fresh, dict(pin=None, protected_apps=[]))

    def test_prepare_handles_any_selected_app(self):
        import linked_guard as lg
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            source = home/'source.json'
            config = dict(pin=wg.make_pin('742159'), protected_apps=[
                dict(name='DemoNotes.exe', path=r'X:\Demo\DemoNotes.exe')])
            source.write_text(json.dumps(config), encoding='utf-8')
            with patch.object(wg, 'CONFIG_FILE', source), \
                 patch.object(lg, 'DesktopWindows') as windows, \
                 patch.object(lg, 'read_status', return_value={'hidden': False}):
                preview = windows.return_value
                preview.running = {'DemoNotes.exe'}
                preview._pids = {222: 'DemoNotes.exe'}
                preview.accepts.return_value = True
                self.assertEqual(0, lg.prepare(home/'data'))

    def test_handoff_rejects_missing_pin_or_wrong_programs(self):
        import linked_guard as lg
        self.assertTrue(hasattr(lg,'handoff_profile'),'No verified handoff of current apps')
        valid=dict(pin=wg.make_pin('420325'),protected_apps=[dict(name='msedge.exe',path='x')])
        with self.assertRaises(ValueError):
            lg.handoff_profile(dict(pin=None,protected_apps=[]),{'msedge.exe'})
        with self.assertRaises(ValueError):
            lg.handoff_profile(valid,{'other.exe'})
        self.assertTrue(lg.handoff_profile(valid,{'msedge.exe'}))

    def test_config_import_is_separate(self):
        self.assertTrue(find_spec('linked_guard'), 'No configuration importer yet')
        from linked_guard import load_local
        folder=Path(tempfile.mkdtemp())
        original=folder/'reference.json'
        config=dict(protected_apps=[dict(name='test.exe',path=r'F:\Demo\test.exe')],pin=wg.make_pin('415726'),start_with_windows=True)
        source=json.dumps(config)
        original.write_text(source,encoding='utf-8')
        appdata=folder/'local'
        cfg=load_local(appdata, original)
        self.assertEqual(1,len(cfg['protected_apps']))
        self.assertTrue(wg.check_pin('415726',cfg['pin']))
        self.assertNotIn('415726',(appdata/'config.json').read_text(encoding='utf-8'))
        self.assertEqual(source, original.read_text(encoding='utf-8'))
        self.assertNotIn('start_with_windows',cfg)
        other=folder/'other.json'
        other.write_text('{"protected_apps":[]}',encoding='utf-8')
        self.assertEqual(cfg,load_local(appdata,other))

    def test_no_invalid_settings_overwrite(self):
        self.assertTrue(find_spec('linked_guard'),'No configuration importer yet')
        from linked_guard import load_local
        folder=Path(tempfile.mkdtemp())
        (folder/'config.json').write_text('{bad', encoding='utf-8')
        with self.assertRaises(ValueError): load_local(folder, folder/'not-real')
        self.assertEqual('{bad',(folder/'config.json').read_text(encoding='utf-8'))

    def test_ignore_non_application_windows(self):
        self.assertTrue(find_spec('desktop_windows'),'Window classification missing')
        from desktop_windows import suitable
        self.assertTrue(suitable('Chrome_WidgetWin_1',0,1100,580,False))
        self.assertFalse(suitable('Chrome_WidgetWin_1',0,1100,580,True))
        self.assertFalse(suitable('tooltips_class32',0,130,75,False))
        self.assertFalse(suitable('Chrome_WidgetWin_1',0x80,130,75,False))
        self.assertFalse(suitable('Chrome_WidgetWin_1',0x08000000,130,75,False))
        self.assertFalse(suitable('Chrome_WidgetWin_1',0,0,0,False))

    def test_guard_never_hides_own_process(self):
        self.assertTrue(find_spec('desktop_windows'),'Window classification missing')
        from desktop_windows import DesktopWindows
        import os
        exe=Path(sys.executable)
        win=DesktopWindows([dict(name=exe.name,path=str(exe))])
        self.assertFalse(win.accepts(exe.name,123,os.getpid()))


class InstanceTests(unittest.TestCase):
    def test_one_instance_and_notify(self):
        import linked_guard as lg
        import uuid
        self.assertTrue(hasattr(lg,'Instance'),'Avoid duplicate processes and duplicate prompts')
        key='Local\\WindowGuardZDTest'+uuid.uuid4().hex
        with lg.Instance(key) as first:
            self.assertTrue(first.primary)
            self.assertFalse(first.wake())
            with lg.Instance(key) as second:
                self.assertFalse(second.primary)
            self.assertTrue(first.wake())
            self.assertFalse(first.wake())

class Edges(unittest.TestCase):
    def test_different_path_does_not_keep_an_exited_target_running(self):
        import desktop_windows as d
        from unittest.mock import patch
        name = 'DemoNotes.exe'
        win = d.DesktopWindows([dict(name=name, path=r'X:\Demo\DemoNotes.exe')])
        with patch.object(wg, 'processes', return_value={23783: {'name':name}}), \
             patch.object(wg, 'process_path', return_value=r'X:\Copy\DemoNotes.exe'):
            win._reload(42)
        self.assertEqual(set(), win.running)
        self.assertEqual({}, win._pids)

    def test_same_filename_elsewhere_not_locked(self):
        import desktop_windows as d
        from unittest.mock import patch
        win=d.DesktopWindows([dict(name='msedge.exe',path=r'F:\Edge\msedge.exe')])
        with patch.object(wg,'process_path',return_value=r'E:\other\msedge.exe'):
            self.assertFalse(win.accepts('msedge.exe',99,238081))
        with patch.object(wg,'process_path',return_value=r'f:\Edge\msedge.exe'):
            self.assertTrue(win.accepts('msedge.exe',99,238081))
        prefix=r'F:\Program Files\WindowsApps\OpenAI.Codex_'
        suffix=r'_x64__testid\app\ChatGPT.exe'
        win=d.DesktopWindows([dict(name='ChatGPT.exe',path=prefix+'1.2.3.4'+suffix)])
        with patch.object(wg,'process_path',return_value=prefix+'3.1.4.0'+suffix):
            self.assertTrue(win.accepts('ChatGPT.exe',10,31459))

    def test_frontmost_sibling_does_not_count_as_reopening(self):
        import desktop_windows as d
        app='msedge.exe'
        w=d.DesktopWindows([dict(name=app,path='')])
        a,b=(2,33),(3,33)
        self.assertTrue(hasattr(w,'track_transition'),'No event correlation')
        w.visible[app]={a,b}
        w.track_transition(app,a,d.EVENT_HIDE,1.0)
        w.track_transition(app,b,d.EVENT_FOREGROUND,1.05)
        self.assertEqual({},w.early_requests())
        w.track_transition(app,a,d.EVENT_HIDE,1.0)
        w.track_transition(app,a,d.EVENT_SHOW,1.1)
        self.assertEqual({app:{a}},w.early_requests())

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
