import tests_suite

import unittest
from ram import RAM
from rom import ROM
from banked_ram import BankedRAM
from debugger import Debugger
from watched_memory import WatchedMemory, install


class tests_watched_memory(unittest.TestCase):

    def setUp(self):
        self.events = []
        self.ram = RAM()
        self.wrapped = WatchedMemory(self.ram, self._record)

    def _record(self, kind, addr, old, new):
        self.events.append((kind, addr, old, new))

    def test_write_outside_watch_is_silent(self):
        self.wrapped.watch(0x5C78, 0x5C78, 'w')
        self.wrapped[0x6000] = 0x42
        self.assertEqual([], self.events)
        self.assertEqual(0x42, self.ram[0x6000])

    def test_write_inside_watch_reports_old_and_new(self):
        self.ram[0x5C78] = 0x0D
        self.wrapped.watch(0x5C78, 0x5C78, 'w')
        self.wrapped[0x5C78] = 0x0E
        self.assertEqual([('write', 0x5C78, 0x0D, 0x0E)], self.events)
        self.assertEqual(0x0E, self.ram[0x5C78])

    def test_read_watch_reports_value(self):
        self.ram[0x4000] = 0x77
        self.wrapped.watch(0x4000, 0x4000, 'r')
        value = self.wrapped[0x4000]
        self.assertEqual(0x77, value)
        self.assertEqual([('read', 0x4000, 0x77, 0x77)], self.events)

    def test_write_only_watch_ignores_reads(self):
        self.wrapped.watch(0x4000, 0x4000, 'w')
        self.wrapped[0x4000]
        self.assertEqual([], self.events)

    def test_rw_watch_covers_a_range(self):
        self.wrapped.watch(0x4000, 0x4002, 'rw')
        self.wrapped[0x4001] = 0x01
        self.wrapped[0x4002]
        self.assertEqual(['write', 'read'], [e[0] for e in self.events])

    def test_attributes_of_the_wrapped_object_are_reachable(self):
        self.assertIs(self.ram.ram, self.wrapped.ram)

    def test_methods_of_the_wrapped_object_are_reachable(self):
        self.ram[0x6000] = 0x42
        self.wrapped.clear()
        self.assertEqual(0x00, self.ram[0x6000])

    def test_wraps_banked_ram_too(self):
        banked = BankedRAM()
        wrapped = WatchedMemory(banked, self._record)
        wrapped.watch(0x4000, 0x4000, 'w')
        wrapped[0x4000] = 0x55
        self.assertEqual([('write', 0x4000, 0x00, 0x55)], self.events)
        self.assertIs(banked.pages, wrapped.pages)

    def test_rom_protection_of_the_wrapped_memory_still_applies(self):
        ram = RAM()
        ram.load(ROM(b'\xAA' * 0x100, mapAt=0x0))
        wrapped = WatchedMemory(ram, self._record)
        wrapped.watch(0x0000, 0x0000, 'w')
        wrapped[0x0000] = 0x55
        self.assertEqual(0xAA, ram[0x0000])


class tests_install(unittest.TestCase):

    def _record(self, kind, addr, old, new):
        pass

    def test_no_watchpoints_returns_the_plain_memory(self):
        ram = RAM()
        debugger = Debugger()
        self.assertIs(ram, install(ram, debugger, self._record))

    def test_watchpoints_return_a_wrapper_over_the_same_memory(self):
        ram = RAM()
        debugger = Debugger()
        debugger.setWatchpoint(0x5C78, mode='rw')
        wrapped = install(ram, debugger, self._record)
        self.assertIsInstance(wrapped, WatchedMemory)
        self.assertIs(ram, wrapped.memory)
        self.assertIn(0x5C78, wrapped.reads)
        self.assertIn(0x5C78, wrapped.writes)

    def test_installing_over_an_existing_wrapper_does_not_nest(self):
        ram = RAM()
        debugger = Debugger()
        debugger.setWatchpoint(0x5C78)
        once = install(ram, debugger, self._record)
        twice = install(once, debugger, self._record)
        self.assertIs(ram, twice.memory)

    def test_clearing_the_last_watchpoint_unwraps(self):
        ram = RAM()
        debugger = Debugger()
        debugger.setWatchpoint(0x5C78)
        wrapped = install(ram, debugger, self._record)
        debugger.clearWatchpoint(0x5C78)
        self.assertIs(ram, install(wrapped, debugger, self._record))
