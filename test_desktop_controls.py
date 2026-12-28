"""Deterministic tray tests. No real notification icons, hotkeys or input."""
from queue import SimpleQueue
import unittest
from unittest.mock import Mock, call, patch

import desktop_controls as dc


class Inputs(unittest.TestCase):
    def setUp(self):
        self.jobs = SimpleQueue()
        self.api = Mock()
        self.api.GetDoubleClickTime.return_value = 410
        self.api.SetTimer.return_value = 1
        self.api.RegisterHotKey.return_value = True
        self.api.UnregisterHotKey.return_value = True
        self.events = dc._Input(10, self.jobs, self.api)

    def expect(self, *messages):
        for message in messages:
            self.assertEqual(self.jobs.get_nowait(), message)
        self.assertTrue(self.jobs.empty())

    def test_single_click_waits_for_double_click_interval(self):
        self.events.click(dc._DOWN)
        self.events.click(dc._UP)
        self.api.SetTimer.assert_called_once_with(10, 1, 410, None)
        self.expect()
        self.events.timeout(1, 0)
        self.events.timeout(1, 0)
        self.api.KillTimer.assert_called_once_with(10, 1)
        self.expect('toggle')

    def test_double_click_only_opens_settings(self):
        for messages in ((dc._DOWN, dc._UP, dc._DOUBLE, dc._UP),
                         (dc._DOWN, dc._UP, dc._DOWN, dc._UP)):
            with self.subTest(messages=messages):
                for message in messages:
                    self.events.click(message)
                stale = self.events.sequence
                self.expect('show')
                self.assertEqual(self.events.timer, 0)
                self.events.click(dc._UP)
                self.events.timeout(stale, 0)
                self.expect()
                self.events.timeout(self.events.timer, 0)
                self.expect('toggle')

    def test_right_click_and_shutdown_cancel_pending_toggle(self):
        self.events.click(dc._UP)
        self.events.click(dc._RIGHT)
        self.events.timeout(1, 0)
        self.events.click(dc._UP)
        self.events.close()
        self.events.timeout(2, 0)
        self.expect()

    def test_failed_timer_never_hides(self):
        self.api.SetTimer.return_value = 0
        self.events.click(dc._UP)
        self.events.timeout(1, 0)
        self.expect('show')

    def test_menu_dispatch(self):
        items = [i for i in dc._menu(self.jobs).items if i is not dc.Menu.SEPARATOR]
        self.assertEqual([i.text for i in items], ['打开设置', '隐藏或解锁', '触发记录', '退出'])
        for item in items:
            item(None)
        self.expect('show', 'toggle', 'history', 'exit')

    def test_translated_menu_preserves_actions(self):
        from guard_i18n import I18n
        owner = dc.DesktopControls(None, self.jobs, tr=I18n('en'))
        items = [i for i in owner.menu.items if i is not dc.Menu.SEPARATOR]
        self.assertEqual([i.text for i in items],
                         ['Open settings', 'Hide or unlock', 'Activity', 'Exit'])
        for item in items:
            item(None)
        self.expect('show', 'toggle', 'history', 'exit')

    def test_switch_during_popup_replaces_menu_on_next_open_only(self):
        tr = Mock(side_effect=str)
        owner = dc.DesktopControls(None, self.jobs, tr=tr)
        with patch.object(dc.Icon, '_register_class', return_value=1):
            tray = dc._Tray(owner)
        tray.controls = self.events
        owner._ready(tray)
        self.expect(('hotkey', dc.HOTKEYS[0], True))
        original = tray.menu
        def switch_while_open(*args):
            tr.side_effect = lambda label: 'translated ' + label
            owner.refresh_language()
            tray._on_notify(0, dc._RIGHT)
            self.assertIs(tray.menu, original)
        with patch.object(dc.Icon, 'update_menu') as rebuild, \
             patch.object(dc.Icon, '_on_notify', side_effect=switch_while_open) as popup:
            tray._on_notify(0, dc._RIGHT)
            popup.assert_called_once()
            rebuild.assert_not_called()
            popup.side_effect = None
            tray._on_notify(0, dc._RIGHT)
            self.assertIs(tray.menu, owner.menu)
            self.assertEqual(tray.menu.items[0].text, 'translated 打开设置')
            tray._on_notify(0, dc._RIGHT)
            rebuild.assert_called_once()
        self.api.RegisterHotKey.assert_called_once()
        self.api.UnregisterHotKey.assert_not_called()
        self.events.hotkey(1, (ord('Q') << 16) | 3)
        self.expect('toggle')

    def test_default_shortcut_and_no_repeat(self):
        self.events.change(dc.HOTKEYS[0])
        self.events.change(dc.HOTKEYS[0])
        self.api.RegisterHotKey.assert_called_once_with(10, 1, 0x4003, ord('Q'))
        self.expect(('hotkey', 'Ctrl+Alt+Q', True), ('hotkey', 'Ctrl+Alt+Q', True))
        self.events.hotkey(1, (ord('Q') << 16) | 2)
        self.events.hotkey(1, (ord('A') << 16) | 3)
        self.events.hotkey(2, (ord('Q') << 16) | 3)
        self.events.click(dc._UP)
        self.events.hotkey(1, (ord('Q') << 16) | 3)
        self.events.timeout(1, 0)
        self.expect('toggle')
        self.events.close()
        self.api.UnregisterHotKey.assert_called_once_with(10, 1)

    def test_conflict_keeps_previous_hotkey(self):
        self.api.RegisterHotKey.side_effect = [True, False]
        self.events.change('Ctrl+Alt+Q')
        self.events.change('Ctrl+Q')
        self.api.UnregisterHotKey.assert_not_called()
        self.events.hotkey(1, (ord('Q') << 16) | 3)
        self.expect(('hotkey', 'Ctrl+Alt+Q', True), ('hotkey', 'Ctrl+Q', False), 'toggle')

    def test_change_and_disable_ignore_queued_keys(self):
        self.events.change('Ctrl+Q')
        self.events.change('Ctrl+Shift+F11')
        self.events.hotkey(2, (ord('Q') << 16) | 2)
        self.events.hotkey(3, (0x7a << 16) | 6)
        self.events.change('关闭')
        self.events.hotkey(3, (0x7a << 16) | 6)
        self.events.close()
        self.assertEqual(self.api.UnregisterHotKey.call_args_list, [call(10, 2), call(10, 3)])
        self.expect(('hotkey', 'Ctrl+Q', True), ('hotkey', 'Ctrl+Shift+F11', True),
                    'toggle', ('hotkey', '关闭', True))

    def test_failed_unregister_rolls_back_and_retries_cleanup(self):
        self.api.UnregisterHotKey.return_value = False
        self.events.change('Ctrl+Alt+Q')
        self.events.change('Ctrl+Q')
        self.events.change('关闭')
        self.events.hotkey(2, (ord('Q') << 16) | 2)
        self.events.hotkey(1, (ord('Q') << 16) | 3)
        self.expect(('hotkey', 'Ctrl+Alt+Q', True), ('hotkey', 'Ctrl+Q', False),
                    ('hotkey', '关闭', False), 'toggle')
        self.assertEqual(self.events.registered, {1, 2})
        self.api.UnregisterHotKey.return_value = True
        self.events.close()
        self.assertFalse(self.events.registered)

    def test_disable_clears_inactive_reservation_after_failed_rollback(self):
        self.api.UnregisterHotKey.side_effect = [False, False, True, True]
        self.events.change('Ctrl+Alt+Q')
        self.events.change('Ctrl+Q')
        self.events.change('关闭')
        self.expect(('hotkey', 'Ctrl+Alt+Q', True), ('hotkey', 'Ctrl+Q', False),
                    ('hotkey', '关闭', True))
        self.assertFalse(self.events.registered)

    def test_startup_with_disabled_hotkey_and_unsupported_name(self):
        self.events.change('关闭')
        self.events.change('Ctrl+Shift+F12')
        self.api.RegisterHotKey.assert_not_called()
        self.expect(('hotkey', '关闭', True), ('hotkey', 'Ctrl+Shift+F12', False))

    def test_callback_window_creation_failed(self):
        owner = dc.DesktopControls(None, self.jobs)
        with patch.object(dc, '_Tray', side_effect=OSError()):
            owner.run()
        self.assertFalse(owner.visible)
        self.expect('no_tray')

    def test_failed_shell_add_stops_without_registration(self):
        owner = dc.DesktopControls(None, self.jobs)
        tray = Mock(_hwnd=10, _icon_handle=12, title='Window Guard', owner=owner)
        with patch.object(dc.win32, 'Shell_NotifyIcon', return_value=False):
            dc._Tray._show(tray)
        tray._stop.assert_called_once()
        self.assertFalse(tray._visible)
        with patch.object(dc, '_Tray'):
            owner.run()
        self.assertFalse(owner.visible)
        self.expect('no_tray')

    def test_change_before_ready_and_post_failure(self):
        owner = dc.DesktopControls(None, self.jobs)
        owner.change_hotkey('Ctrl+Q')
        tray = Mock(_hwnd=10, owner=owner, controls=self.events)
        tray._change.side_effect = lambda *args: dc._Tray._change(tray, *args)
        owner._ready(tray)
        self.expect(('hotkey', 'Ctrl+Alt+Q', True), ('hotkey', 'Ctrl+Q', True))
        with patch.object(dc.win32, 'PostMessage', return_value=False):
            owner.change_hotkey('关闭')
        tray._change(0, 0)
        owner.stop()
        owner.change_hotkey('Ctrl+Q')
        self.expect(('hotkey', '关闭', False), ('hotkey', 'Ctrl+Q', False))
        tray._stop.assert_called_once()


if __name__ == '__main__':
    unittest.main()
