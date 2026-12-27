"""Model tests. No real user configuration, programs or desktop operations."""
from datetime import datetime
import unittest
from importlib.util import find_spec

import window_guard as original

if find_spec('protection'):
    from protection import Protection
else:
    Protection = None


APPS = ['ChatGPT.exe', 'msedge.exe']
A, B = APPS
ON = {'hidden': True, 'active_deck': 'demo', 'monitoring': True, 'auth_pending': False}
OFF = {**ON, 'hidden': False}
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
        self.assertIsNotNone(Protection, 'Original release has no silent ZoneDeck state machine')
        self.windows = SampleWindows()
        self.events = []
        self.saved = set()
        self.manager = Protection(APPS, self.pin, self.windows,
                                  lambda *e: self.events.append(e), self.saved_update)
        self.manager.zone(OFF)

    def saved_update(self, armed):
        self.saved = set(armed)

    def tick(self):
        for app in APPS:
            self.manager.observe(app, set(self.windows.visible[app]))

    def test_hide_and_polling_never_prompt(self):
        self.manager.zone(ON)
        self.assertEqual(set(APPS), self.saved)
        self.assertFalse(self.windows.visible[A])
        for _ in range(6):
            self.manager.zone(ON)
            self.tick()
        self.assertEqual([], self.manager.pending)
        self.assertEqual(2, len(self.events))
        self.assertTrue(all(row[-1]=='已静默上锁' for row in self.events))

    def test_same_handle_new_handle_separate_apps_and_reload(self):
        self.manager.zone(ON)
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
        self.assertEqual({B}, self.saved)
        self.assertEqual([B], self.manager.pending)
        self.manager.zone(ON)
        self.assertEqual({B}, self.manager.armed)
        self.manager.zone(OFF)
        self.assertEqual({B}, self.manager.armed)
        self.assertFalse(self.windows.visible[B])
        self.manager.zone(ON)
        self.assertEqual([], self.manager.pending)
        self.assertEqual(set(APPS), self.manager.armed)

    def test_cancel_retries_and_secret_never_logged(self):
        self.manager.zone(ON)
        self.windows.visible[A].add(NEW)
        self.tick()
        self.assertEqual('失败', self.manager.verify(A,'481300'))
        self.manager.cancel(A)
        self.tick()
        self.assertEqual([],self.manager.pending)
        self.assertFalse(self.windows.visible[A])
        self.windows.visible[A].add(NEW)
        self.tick()
        self.assertEqual([A],self.manager.pending)
        self.assertEqual('成功',self.manager.verify(A,'024893'))
        self.assertEqual([r[-1] for r in self.events if r[0]==A],
                         ['已静默上锁','待验证','失败','已取消','待验证','成功'])
        for secret in ('024893','481300'):
            self.assertNotIn(secret,repr(self.events))

    def test_global_throttle_survives_cancel_and_changing_apps(self):
        self.manager.lock()
        for n in range(3):
            self.manager.request(A)
            self.assertEqual('失败',self.manager.verify(A,'5555', now=11))
            self.manager.cancel(A)
        self.manager.request(B)
        self.assertEqual('过于频繁',self.manager.verify(B,'024893', now=12))
        self.assertEqual('成功',self.manager.verify(B,'024893', now=27))

    def test_no_pin_no_lock(self):
        self.manager.pin = None
        self.manager.zone(ON)
        self.assertFalse(self.manager.armed)
        self.assertFalse(self.manager.pending)
        self.assertEqual({MARK},self.windows.visible[A])
        self.assertEqual('未设置密码',self.events[-1][-1])

    def test_outage_does_not_unlock_or_prompt(self):
        self.manager.zone(ON)
        self.manager.zone(None)
        self.manager.zone(OFF)
        self.assertEqual(set(APPS),self.manager.armed)
        self.assertFalse(self.manager.pending)
        self.windows.visible[B].add(NEW)
        self.tick()
        self.assertEqual([B],self.manager.pending)

    def test_only_windows_held_by_guard_return(self):
        self.windows.visible[A].clear()  # ZoneDeck already handled this application
        self.manager.zone(ON)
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

    def test_visible_before_zone_reply_is_a_real_request(self):
        self.windows.visible[A].clear()
        self.manager.zone(ON, attempts={A:{NEW}})
        self.assertEqual([A],self.manager.pending)
        self.assertFalse(self.windows.visible[A])


if __name__ == '__main__':
    unittest.main()
