import tests_suite

import unittest
from debugger import Debugger


class tests_watchpoints(unittest.TestCase):

    def test_set_single_address_watchpoint(self):
        d = Debugger()
        d.setWatchpoint(0x5C78)
        self.assertEqual([(0x5C78, 0x5C78, 'w')], d.watchpointList())

    def test_set_range_watchpoint_with_mode(self):
        d = Debugger()
        d.setWatchpoint(0x4000, 0x4010, 'rw')
        self.assertEqual([(0x4000, 0x4010, 'rw')], d.watchpointList())

    def test_clear_watchpoint(self):
        d = Debugger()
        d.setWatchpoint(0x5C78)
        d.clearWatchpoint(0x5C78)
        self.assertEqual([], d.watchpointList())

    def test_invalid_mode_raises(self):
        d = Debugger()
        with self.assertRaises(ValueError):
            d.setWatchpoint(0x5C78, mode='x')

    def test_watch_changed_callback_fires_on_set_and_clear(self):
        d = Debugger()
        calls = []
        d.watch_changed = lambda: calls.append(1)
        d.setWatchpoint(0x5C78)
        d.clearWatchpoint(0x5C78)
        self.assertEqual(2, len(calls))
