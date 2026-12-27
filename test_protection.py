"""Model tests. No real user configuration, programs or desktop operations."""
import unittest
from unittest.mock import patch

import window_guard as original
from protection import Protection


APPS = ['ChatGPT.exe', 'msedge.exe']
A, B = APPS
MARK = (101, 11)
NEW = (102, 21)


class SampleWindows:
    """Stateful double for only the OS visibility and identity boundary."""
    def __init__(self):
        self.visible = {A: {MARK}, B: set()}
        self.hiding_failed = False

    def hide(self, app, ref):
        if not self.hiding_failed:
            self.visible[app].discard(ref)
        return not self.hiding_failed

    def restore(self, app, ref):
        self.visible[app].add(ref)


class GuardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pin = original.make_pin('024893')

    def setUp(self):
        self.windows = SampleWindows()
        self.events = []
        self.saved = set()
        self.manager = Protection(APPS, self.pin, self.windows,
                                  lambda *e: self.events.append(e), self.saved_update)

    def saved_update(self, armed):
        self.saved = set(armed)

    def tick(self):
        for app in APPS:
            self.manager.observe(app, set(self.windows.visible[app]))

    def test_hide_and_polling_never_prompt(self):
        self.manager.lock()
        self.assertEqual(set(APPS), self.saved)
        self.assertFalse(self.windows.visible[A])
        for _ in range(6):
            self.tick()
        self.assertEqual([], self.manager.pending)
        self.assertEqual(2, len(self.events))
        self.assertTrue(all(row[-1]=='已静默上锁' for row in self.events))

    def test_same_handle_new_handle_separate_apps_and_reload(self):
        self.manager.lock()
        self.windows.visible[A].add(MARK)
        self.tick()
        self.tick()
        self.assertEqual([A], self.manager.pending)
        self.assertFalse(self.windows.visible[A])
        self.windows.visible[B].add(NEW)
        self.tick()
        self.assertEqual([A,B], self.manager.pending)
        self.assertEqual('成功', self.manager.verify(A,'024893'))
        self.assertEqual({MARK}, self.windows.visible[A])
        self.assertFalse(self.saved)
        self.assertFalse(self.manager.pending)
        self.assertEqual({NEW},self.windows.visible[B])
        self.manager.lock()
        self.assertTrue(self.manager.all_locked)
        self.assertEqual({A:set(),B:set()},self.windows.visible)

    def test_cancel_retries_and_secret_never_logged(self):
        self.manager.lock()
        self.windows.visible[A].add(NEW)
        self.tick()
        self.assertEqual('失败', self.manager.verify(A,'481300'))
        self.manager.cancel()
        self.tick()
        self.assertEqual([],self.manager.pending)
        self.assertFalse(self.windows.visible[A])
        self.windows.visible[A].add(NEW)
        self.tick()
        self.assertEqual([A],self.manager.pending)
        self.assertEqual('成功',self.manager.verify(A,'024893'))
        self.assertEqual([r[-1] for r in self.events if r[0] in (A,'全部应用')],
                         ['已静默上锁','待验证','失败','已取消','待验证','成功'])
        for secret in ('024893','481300'):
            self.assertNotIn(secret,repr(self.events))

    def test_global_throttle_survives_cancel_and_changing_apps(self):
        self.manager.lock()
        for n in range(3):
            self.manager.request(A)
            self.assertEqual('失败',self.manager.verify(A,'5555', now=11))
            self.manager.cancel()
        self.manager.request(B)
        self.assertEqual('过于频繁',self.manager.verify(B,'024893', now=12))
        self.assertEqual('成功',self.manager.verify(B,'024893', now=27))

    def test_no_pin_no_lock(self):
        self.manager.pin = None
        self.manager.lock()
        self.assertFalse(self.manager.armed)
        self.assertFalse(self.manager.pending)
        self.assertEqual({MARK},self.windows.visible[A])
        self.assertEqual('未设置密码',self.events[-1][-1])

    def test_new_window_while_locked(self):
        self.manager.lock()
        self.assertEqual(set(APPS),self.manager.armed)
        self.assertFalse(self.manager.pending)
        self.windows.visible[B].add(NEW)
        self.tick()
        self.assertEqual([B],self.manager.pending)

    def test_only_windows_held_by_guard_return(self):
        self.windows.visible[A].clear()  # Already hidden before this lock cycle
        self.manager.lock()
        self.windows.visible[A].add(NEW)
        self.tick()
        self.manager.verify(A,'024893')
        self.assertEqual({NEW},self.windows.visible[A])

    def test_failed_hide_does_not_flood_the_log(self):
        self.windows.hiding_failed = True
        self.manager.lock()
        for _ in range(10):
            self.tick()
        self.assertTrue(any(r[-1]=='遮挡失败' for r in self.events))
        self.assertLess(len(self.events),6)

    def test_arm_again_when_last_process_exits(self):
        self.manager.lock()
        self.manager.request(A)
        self.manager.verify(A,'024893')
        self.manager.closed(A)
        self.assertIn(A,self.saved)
        self.assertFalse(self.manager.pending)

    def test_partial_rearm_is_not_a_global_lock(self):
        self.manager.lock()
        self.manager.request(A)
        self.manager.verify(A,'024893')
        self.manager.closed(B)
        self.assertFalse(self.manager.all_locked)
        self.manager.lock()
        self.assertTrue(self.manager.all_locked)
        self.assertFalse(self.windows.visible[A])

    def test_relocking_invalidates_a_pending_unlock(self):
        self.manager.lock()
        self.manager.request(A)
        self.manager.request(B)
        self.manager.lock()
        self.assertFalse(self.manager.pending)
        self.assertEqual('无待验证请求',self.manager.verify(A,'024893'))
        self.assertTrue(self.manager.all_locked)

    def test_unlock_all_verifies_and_persists_once_then_rearms(self):
        self.manager.lock()
        self.windows.visible[A].add(MARK)
        self.windows.visible[B].add(NEW)
        self.tick()
        self.assertEqual([A, B], self.manager.pending)
        with patch.object(original, 'check_pin', wraps=original.check_pin) as check, \
             patch.object(self.manager, 'persist', wraps=self.saved_update) as persist:
            self.assertEqual('成功', self.manager.verify(A, '024893'))
            self.assertEqual(1, check.call_count)
            self.assertEqual(1, persist.call_count)
        self.tick()
        self.assertEqual({A: {MARK}, B: {NEW}}, self.windows.visible)
        self.assertFalse(self.manager.pending)
        self.assertFalse(self.manager.armed)
        self.assertFalse(self.saved)
        self.assertNotIn('024893', repr(self.events))
        self.manager.lock()
        self.assertEqual(set(APPS), self.saved)
        self.assertEqual({A: set(), B: set()}, self.windows.visible)
        self.assertEqual('无待验证请求', self.manager.verify(A, '024893'))
        self.assertEqual(set(APPS), self.manager.armed)

    def test_unlock_all_includes_armed_apps_without_pending_requests(self):
        self.manager.lock()
        self.manager.request(B, manual=True)
        self.assertEqual([B], self.manager.pending)
        self.assertEqual('成功', self.manager.verify(B, '024893'))
        self.assertFalse(self.saved)
        self.assertEqual({A: {MARK}, B: set()}, self.windows.visible)
        self.windows.visible[B].add(NEW)
        self.tick()
        self.assertFalse(self.manager.pending)
        self.assertEqual({NEW}, self.windows.visible[B])
        self.windows.visible[B].clear()
        self.manager.closed(B)
        self.assertEqual({B}, self.saved)

    def test_cancel_all_and_stale_requests_preserve_every_lock(self):
        self.manager.lock()
        for app in APPS:
            self.manager.request(app)
        self.assertEqual('失败', self.manager.verify(A, '481300'))
        self.assertEqual([A, B], self.manager.pending)
        self.manager.cancel()
        self.tick()
        self.assertFalse(self.manager.pending)
        self.manager.request(B)
        self.assertEqual('无待验证请求', self.manager.verify(A, '024893'))
        self.assertEqual([B], self.manager.pending)
        self.assertEqual(set(APPS), self.saved)
        self.assertEqual(set(APPS), self.manager.armed)
        self.assertFalse(self.windows.visible[A])
        self.assertNotIn('481300', repr(self.events))

    def test_unlock_all_shares_cooldown_with_management(self):
        self.manager.lock()
        self.manager.request(A)
        for _ in range(3):
            self.assertEqual('失败', self.manager.authenticate('系统', '5555', now=11))
        self.manager.cancel()
        self.manager.request(B)
        self.assertEqual('过于频繁', self.manager.verify(B, '024893', now=12))
        self.assertEqual(set(APPS), self.saved)
        self.assertFalse(self.windows.visible[A])
        self.assertEqual('成功', self.manager.verify(B, '024893', now=27))
        self.assertFalse(self.saved)

    def test_system_authentication_never_releases_apps(self):
        self.manager.lock()
        self.manager.request(A)
        self.assertEqual('成功', self.manager.authenticate('系统', '024893'))
        self.assertEqual([A], self.manager.pending)
        self.assertEqual(set(APPS), self.manager.armed)
        self.assertEqual(set(APPS), self.saved)
        self.assertFalse(self.windows.visible[A])


if __name__ == '__main__':
    unittest.main()
