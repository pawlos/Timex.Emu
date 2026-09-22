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
from debugger_ui.state import DebugState, Action
from debugger_ui.ui import DebugUI


class tests_register_editing(unittest.TestCase):

    def setUp(self):
        self.state = DebugState()
        self.state.focus = 'regs'

    def test_tab_cycle_includes_the_register_pane(self):
        state = DebugState()
        seen = [state.focus]
        for _ in range(3):
            state.handle_key(pygame.K_TAB)
            seen.append(state.focus)
        self.assertIn('regs', seen)

    def test_arrows_move_between_registers(self):
        self.assertEqual(0, self.state.reg_cursor)
        self.state.handle_key(pygame.K_DOWN)
        self.assertEqual(1, self.state.reg_cursor)

    def test_cursor_wraps(self):
        self.state.reg_cursor = len(DebugState.EDITABLE_REGS) - 1
        self.state.handle_key(pygame.K_DOWN)
        self.assertEqual(0, self.state.reg_cursor)

    def test_e_opens_a_register_prompt(self):
        self.state.handle_key(pygame.K_e, 0, 'e')
        self.assertEqual('reg', self.state.prompt)

    def test_four_digits_and_enter_set_the_register(self):
        self.state.reg_cursor = DebugState.EDITABLE_REGS.index('HL')
        self.state.handle_key(pygame.K_e, 0, 'e')
        for ch in '4000':
            self.state.handle_key(pygame.K_0, 0, ch)
        self.assertEqual(Action('set_reg', ('HL', 0x4000)),
                         self.state.handle_key(pygame.K_RETURN))

    def test_escape_cancels_the_register_prompt(self):
        self.state.handle_key(pygame.K_e, 0, 'e')
        self.state.handle_key(pygame.K_ESCAPE)
        self.assertEqual('', self.state.prompt)


class FakeMachine:
    def __init__(self):
        self.debugger = Debugger()
        self.cpu = CPU(ROM(b'\x00' * 0x4000), RAM(), debugger=self.debugger)
        self.screen = Screen(scale=2)

    def save_state(self):
        pass

    def _screen_bytes(self):
        return bytearray(6912)


class tests_apply_set_reg(unittest.TestCase):

    def setUp(self):
        self.machine = FakeMachine()
        self.ui = DebugUI(self.machine)
        self.ui.toggle()

    def tearDown(self):
        self.machine.screen.close()

    def test_setting_a_16_bit_register_while_broken(self):
        self.ui.break_here()
        self.ui.apply(Action('set_reg', ('HL', 0x4000)))
        self.assertEqual(0x4000, self.machine.cpu.HL)

    def test_setting_pc_while_broken(self):
        self.ui.break_here()
        self.ui.apply(Action('set_reg', ('PC', 0x8000)))
        self.assertEqual(0x8000, self.machine.cpu.pc)

    def test_edits_are_refused_while_running(self):
        self.ui.resume()
        self.ui.apply(Action('set_reg', ('HL', 0x4000)))
        self.assertEqual(0x0000, self.machine.cpu.HL)
        self.assertIn('only while stopped', self.ui.state.message)


class tests_focus_grab(unittest.TestCase):

    def setUp(self):
        self.machine = FakeMachine()
        self.ui = DebugUI(self.machine)
        self.ui.toggle()

    def tearDown(self):
        self.machine.screen.close()

    def _event(self, key, char=''):
        return pygame.event.Event(pygame.KEYDOWN, key=key, mod=0, unicode=char)

    def test_backquote_grabs_focus_while_running(self):
        self.assertTrue(self.ui.handle_key(
            self._event(pygame.K_BACKQUOTE, '`')))
        self.assertTrue(self.ui.focus_grabbed)

    def test_grabbed_focus_sends_ordinary_keys_to_the_panel(self):
        self.ui.handle_key(self._event(pygame.K_BACKQUOTE, '`'))
        self.assertTrue(self.ui.handle_key(self._event(pygame.K_g, 'g')))
        self.assertEqual('goto', self.ui.state.prompt)

    def test_escape_releases_focus_back_to_the_game(self):
        self.ui.handle_key(self._event(pygame.K_BACKQUOTE, '`'))
        self.ui.handle_key(self._event(pygame.K_ESCAPE))
        self.assertFalse(self.ui.focus_grabbed)
        self.assertFalse(self.ui.handle_key(self._event(pygame.K_j, 'j')))
