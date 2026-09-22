import tests_suite

import os
import unittest

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')

import pygame
from cpu import CPU
from ram import RAM
from rom import ROM
from debugger import Debugger
from screen import Screen
from debugger_ui.state import Action
from debugger_ui.ui import DebugUI


class FakeMachine:
    """Only what DebugUI touches."""

    def __init__(self):
        self.debugger = Debugger()
        self.cpu = CPU(ROM(b'\x00' * 0x4000), RAM(), debugger=self.debugger)
        self.cpu.pc = 0x8000
        self.screen = Screen(scale=2)
        self.saved = 0

    def save_state(self):
        self.saved += 1

    def _screen_bytes(self):
        return bytearray(6912)


class tests_debug_ui(unittest.TestCase):

    def setUp(self):
        self.machine = FakeMachine()
        self.ui = DebugUI(self.machine)

    def tearDown(self):
        self.machine.screen.close()

    def test_starts_closed(self):
        self.assertFalse(self.ui.open)
        self.assertEqual(0, self.machine.screen.panel_width)

    def test_toggle_opens_and_docks_the_panel(self):
        self.ui.toggle()
        self.assertTrue(self.ui.open)
        self.assertGreater(self.machine.screen.panel_width, 0)

    def test_toggle_twice_closes_and_undocks(self):
        self.ui.toggle()
        self.ui.toggle()
        self.assertFalse(self.ui.open)
        self.assertEqual(0, self.machine.screen.panel_width)

    def test_opening_registers_the_break_sink(self):
        self.ui.toggle()
        self.assertIsNotNone(self.machine.debugger.break_sink)

    def test_closing_removes_the_break_sink_and_resumes(self):
        self.ui.toggle()
        self.ui.break_here()
        self.ui.toggle()
        self.assertIsNone(self.machine.debugger.break_sink)
        self.assertFalse(self.ui.broken)

    def test_take_step_releases_exactly_one_instruction(self):
        self.ui.toggle()
        self.ui.break_here()
        self.ui.apply(Action('step', None))
        self.assertTrue(self.ui.take_step())
        self.assertFalse(self.ui.take_step())

    def test_run_clears_the_break(self):
        self.ui.toggle()
        self.ui.break_here()
        self.ui.apply(Action('run', None))
        self.assertFalse(self.ui.broken)

    def test_break_action_stops_execution(self):
        self.ui.toggle()
        self.ui.apply(Action('break', None))
        self.assertTrue(self.ui.broken)

    def test_toggle_bp_adds_then_removes_a_breakpoint(self):
        self.ui.toggle()
        self.ui.apply(Action('toggle_bp', 0x8A42))
        self.assertTrue(self.machine.debugger.isBreakpoint(0x8A42))
        self.ui.apply(Action('toggle_bp', 0x8A42))
        self.assertFalse(self.machine.debugger.isBreakpoint(0x8A42))

    def test_watch_action_sets_a_watchpoint_and_wraps_memory(self):
        self.ui.toggle()
        plain = self.machine.cpu.ram
        self.ui.apply(Action('watch', 0x5C78))
        self.assertEqual([(0x5C78, 0x5C78, 'w')],
                         self.machine.debugger.watchpointList())
        self.assertIsNot(plain, self.machine.cpu.ram)
        self.assertIs(plain, self.machine.cpu.ram.memory)

    def test_watching_twice_removes_the_watchpoint_and_unwraps(self):
        self.ui.toggle()
        plain = self.machine.cpu.ram
        self.ui.apply(Action('watch', 0x5C78))
        self.ui.apply(Action('watch', 0x5C78))
        self.assertEqual([], self.machine.debugger.watchpointList())
        self.assertIs(plain, self.machine.cpu.ram)

    def test_a_watched_write_breaks_and_is_reported(self):
        self.ui.toggle()
        self.ui.apply(Action('watch', 0x5C78))
        self.machine.cpu.pc = 0x8A42
        self.machine.cpu.ram[0x5C78] = 0x0E
        self.assertTrue(self.ui.broken)
        self.assertIn('5C78', self.ui.state.message)
        self.assertIn('0E', self.ui.state.message)

    def test_poke_writes_through_rom_protection(self):
        rom_ram = RAM()
        rom_ram.load(ROM(b'\xAA' * 0x100, mapAt=0x0))
        self.machine.cpu.ram = rom_ram
        self.ui.toggle()
        self.ui.apply(Action('poke', (0x0000, 0x55)))
        self.assertEqual(0x55, rom_ram[0x0000])

    def test_save_state_action_delegates_to_the_machine(self):
        self.ui.toggle()
        self.ui.apply(Action('save_state', None))
        self.assertEqual(1, self.machine.saved)

    def test_keys_are_consumed_only_while_broken_or_function_keys(self):
        self.ui.toggle()
        game_key = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_j,
                                      mod=0, unicode='j')
        self.assertFalse(self.ui.handle_key(game_key))
        self.ui.break_here()
        self.assertTrue(self.ui.handle_key(game_key))

    def test_function_keys_are_consumed_while_running(self):
        self.ui.toggle()
        event = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_F7,
                                   mod=0, unicode='')
        self.assertTrue(self.ui.handle_key(event))

    def test_break_message_names_the_instruction_not_the_fetch_position(self):
        # readOp consumes the opcode byte before the debugger sees it, so
        # cpu.pc is already one past the instruction at break time.
        self.ui.toggle()
        self.machine.cpu.prev_pc = 0x8A42
        self.machine.cpu.pc = 0x8A43
        self.ui._on_break(self.machine.cpu)
        self.assertIn('8A42', self.ui.state.message)

    def test_step_key_while_running_breaks_first(self):
        self.ui.toggle()
        event = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_F7,
                                   mod=0, unicode='')
        self.ui.handle_key(event)
        self.assertTrue(self.ui.broken)

    def test_keys_are_ignored_while_the_panel_is_closed(self):
        event = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_F7,
                                   mod=0, unicode='')
        self.assertFalse(self.ui.handle_key(event))


class tests_break_sink(unittest.TestCase):

    def test_breakpoint_calls_the_sink_instead_of_the_repl(self):
        calls = []
        debugger = Debugger()
        debugger.break_sink = lambda cpu: calls.append(cpu.pc)
        cpu = CPU(ROM(b'\x00' * 0x4000), RAM(), debugger=debugger)
        cpu.pc = 0x8000
        debugger.setBreakpoint(0x8000)
        debugger.next_opcode(0x8000, cpu)
        self.assertEqual([0x8000], calls)

    def test_without_a_sink_the_repl_is_used(self):
        debugger = Debugger()
        used = []
        debugger.stop = lambda cpu: used.append(True)
        cpu = CPU(ROM(b'\x00' * 0x4000), RAM(), debugger=debugger)
        debugger.setBreakpoint(0x8000)
        debugger.next_opcode(0x8000, cpu)
        self.assertEqual([True], used)


class tests_help_key(unittest.TestCase):

    def setUp(self):
        self.machine = FakeMachine()
        self.ui = DebugUI(self.machine)
        self.ui.toggle()

    def tearDown(self):
        self.machine.screen.close()

    def _question(self):
        return pygame.event.Event(pygame.KEYDOWN, key=pygame.K_QUESTION,
                                  mod=pygame.KMOD_SHIFT, unicode='?')

    def test_question_mark_opens_help_while_running(self):
        # the emulated keyboard has no '?', so the panel can always take it
        self.assertTrue(self.ui.handle_key(self._question()))
        self.assertTrue(self.ui.state.show_help)

    def test_question_mark_works_while_stopped_too(self):
        self.ui.break_here()
        self.assertTrue(self.ui.handle_key(self._question()))
        self.assertTrue(self.ui.state.show_help)

    def test_help_is_ignored_when_the_panel_is_closed(self):
        self.ui.toggle()
        self.assertFalse(self.ui.handle_key(self._question()))
        self.assertFalse(self.ui.state.show_help)
