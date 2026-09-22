import tests_suite

import unittest
import pygame
from debugger_ui.state import DebugState, Action


class tests_control_keys(unittest.TestCase):

    def setUp(self):
        self.state = DebugState()

    def test_f7_steps(self):
        self.assertEqual('step', self.state.handle_key(pygame.K_F7).kind)

    def test_f8_steps_over(self):
        self.assertEqual('step_over', self.state.handle_key(pygame.K_F8).kind)

    def test_ctrl_f8_saves_state(self):
        action = self.state.handle_key(pygame.K_F8, pygame.KMOD_CTRL)
        self.assertEqual('save_state', action.kind)

    def test_f9_runs(self):
        self.assertEqual('run', self.state.handle_key(pygame.K_F9).kind)

    def test_f10_breaks(self):
        self.assertEqual('break', self.state.handle_key(pygame.K_F10).kind)

    def test_f3_closes(self):
        self.assertEqual('close', self.state.handle_key(pygame.K_F3).kind)

    def test_unknown_key_returns_none(self):
        self.assertIsNone(self.state.handle_key(pygame.K_j))


class tests_navigation(unittest.TestCase):

    def setUp(self):
        self.state = DebugState()
        self.state.focus = 'memory'
        self.state.memory_addr = 0x5C00

    def test_down_advances_one_row(self):
        self.state.handle_key(pygame.K_DOWN)
        self.assertEqual(0x5C08, self.state.memory_addr)

    def test_up_goes_back_one_row(self):
        self.state.handle_key(pygame.K_UP)
        self.assertEqual(0x5BF8, self.state.memory_addr)

    def test_page_down_advances_a_screenful(self):
        self.state.handle_key(pygame.K_PAGEDOWN)
        self.assertEqual(0x5C00 + 8 * self.state.memory_rows,
                         self.state.memory_addr)

    def test_address_wraps_at_64k(self):
        self.state.memory_addr = 0xFFF8
        self.state.handle_key(pygame.K_DOWN)
        self.assertEqual(0x0000, self.state.memory_addr)

    def test_tab_cycles_focus(self):
        state = DebugState()
        self.assertEqual('disasm', state.focus)
        for expected in ('memory', 'list', 'regs', 'disasm'):
            state.handle_key(pygame.K_TAB)
            self.assertEqual(expected, state.focus)

    def test_disasm_navigation_stops_following_pc(self):
        state = DebugState()
        state.disasm_addr = 0x8000
        state.handle_key(pygame.K_DOWN)
        self.assertFalse(state.follow_pc)


class tests_goto_prompt(unittest.TestCase):

    def setUp(self):
        self.state = DebugState()
        self.state.focus = 'memory'

    def test_g_opens_the_prompt(self):
        self.state.handle_key(pygame.K_g, 0, 'g')
        self.assertEqual('goto', self.state.prompt)

    def test_typed_digits_accumulate(self):
        self.state.handle_key(pygame.K_g, 0, 'g')
        for ch in '4000':
            self.state.handle_key(pygame.K_0, 0, ch)
        self.assertEqual('4000', self.state.entry)

    def test_non_hex_characters_are_ignored(self):
        self.state.handle_key(pygame.K_g, 0, 'g')
        self.state.handle_key(pygame.K_z, 0, 'z')
        self.assertEqual('', self.state.entry)

    def test_enter_moves_the_memory_view(self):
        self.state.handle_key(pygame.K_g, 0, 'g')
        for ch in '4000':
            self.state.handle_key(pygame.K_0, 0, ch)
        self.state.handle_key(pygame.K_RETURN)
        self.assertEqual(0x4000, self.state.memory_addr)
        self.assertEqual('', self.state.prompt)

    def test_escape_cancels(self):
        self.state.handle_key(pygame.K_g, 0, 'g')
        self.state.handle_key(pygame.K_ESCAPE)
        self.assertEqual('', self.state.prompt)
        self.assertEqual(0x5C00, self.state.memory_addr)


class tests_breakpoints_and_watchpoints(unittest.TestCase):

    def test_b_toggles_a_breakpoint_at_the_disasm_cursor(self):
        state = DebugState()
        state.follow_pc = False
        state.disasm_addr = 0x8A42
        action = state.handle_key(pygame.K_b, 0, 'b')
        self.assertEqual(Action('toggle_bp', 0x8A42), action)

    def test_w_watches_the_memory_cursor(self):
        state = DebugState()
        state.focus = 'memory'
        state.memory_addr = 0x5C78
        self.assertEqual(Action('watch', 0x5C78),
                         state.handle_key(pygame.K_w, 0, 'w'))


class tests_poke(unittest.TestCase):

    def setUp(self):
        self.state = DebugState()
        self.state.focus = 'memory'
        self.state.memory_addr = 0x5C00

    def test_e_opens_the_poke_prompt(self):
        self.state.handle_key(pygame.K_e, 0, 'e')
        self.assertEqual('poke', self.state.prompt)

    def test_two_digits_and_enter_produce_a_poke_action(self):
        self.state.handle_key(pygame.K_e, 0, 'e')
        self.state.handle_key(pygame.K_0, 0, 'f')
        self.state.handle_key(pygame.K_0, 0, 'e')
        action = self.state.handle_key(pygame.K_RETURN)
        self.assertEqual(Action('poke', (0x5C00, 0xFE)), action)

    def test_enter_with_no_digits_cancels(self):
        self.state.handle_key(pygame.K_e, 0, 'e')
        self.assertIsNone(self.state.handle_key(pygame.K_RETURN))
        self.assertEqual('', self.state.prompt)


class tests_help(unittest.TestCase):

    def setUp(self):
        self.state = DebugState()

    def test_question_mark_opens_help(self):
        self.state.handle_key(pygame.K_QUESTION, 0, '?')
        self.assertTrue(self.state.show_help)

    def test_question_mark_closes_it_again(self):
        self.state.handle_key(pygame.K_QUESTION, 0, '?')
        self.state.handle_key(pygame.K_QUESTION, 0, '?')
        self.assertFalse(self.state.show_help)

    def test_escape_closes_help(self):
        self.state.handle_key(pygame.K_QUESTION, 0, '?')
        self.state.handle_key(pygame.K_ESCAPE)
        self.assertFalse(self.state.show_help)

    def test_other_keys_are_swallowed_while_help_is_up(self):
        self.state.focus = 'memory'
        before = self.state.memory_addr
        self.state.handle_key(pygame.K_QUESTION, 0, '?')
        self.assertIsNone(self.state.handle_key(pygame.K_DOWN))
        self.assertEqual(before, self.state.memory_addr)

    def test_a_swallowed_key_closes_help(self):
        self.state.handle_key(pygame.K_QUESTION, 0, '?')
        self.state.handle_key(pygame.K_DOWN)
        self.assertFalse(self.state.show_help)
