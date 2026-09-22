import tests_suite

import unittest
from cpu import CPU
from ram import RAM
from rom import ROM
from debugger import Debugger
from debugger_ui.state import DebugState


def make_cpu(code=b'\x00' * 16, at=0x8000):
    cpu = CPU(ROM(b'\x00' * 0x4000), RAM())
    for i, b in enumerate(code):
        cpu.ram[at + i] = b
    cpu.pc = at
    return cpu


class tests_register_lines(unittest.TestCase):

    def test_first_line_shows_pc_and_main_registers(self):
        cpu = make_cpu()
        cpu.AF, cpu.BC, cpu.DE, cpu.HL = 0x4A28, 0x0001, 0x5C3A, 0x5CCB
        line = DebugState().register_lines(cpu)[0]
        self.assertIn('PC 8000', line)
        self.assertIn('AF 4A28', line)
        self.assertIn('BC 0001', line)
        self.assertIn('DE 5C3A', line)
        self.assertIn('HL 5CCB', line)

    def test_second_line_shows_index_and_shadow_registers(self):
        cpu = make_cpu()
        cpu.IX, cpu.IY, cpu.SP = 0x8000, 0x5C3A, 0x61F8
        line = DebugState().register_lines(cpu)[1]
        self.assertIn('SP 61F8', line)
        self.assertIn('IX 8000', line)
        self.assertIn('IY 5C3A', line)

    def test_flag_line_spells_out_set_flags(self):
        cpu = make_cpu()
        cpu.F = 0b01000100  # Z and PV set
        line = DebugState().register_lines(cpu)[2]
        self.assertIn('.Z...P..', line)

    def test_flag_line_shows_interrupt_mode_and_iff(self):
        cpu = make_cpu()
        cpu.im, cpu.iff1 = 2, 1
        line = DebugState().register_lines(cpu)[2]
        self.assertIn('IM2', line)
        self.assertIn('EI', line)

    def test_lines_fit_the_panel_width(self):
        cpu = make_cpu()
        state = DebugState(cols=56)
        for line in state.register_lines(cpu):
            self.assertLessEqual(len(line), 56)


class tests_disasm_lines(unittest.TestCase):

    def test_marks_the_pc_line(self):
        cpu = make_cpu(b'\x00\xc9')
        lines = DebugState().disasm_lines(cpu, Debugger())
        self.assertTrue(lines[0].startswith(' >'), lines[0])
        self.assertIn('8000', lines[0])
        self.assertIn('NOP', lines[0])

    def test_decodes_following_instructions(self):
        cpu = make_cpu(b'\x00\xc9')
        lines = DebugState().disasm_lines(cpu, Debugger())
        self.assertIn('8001', lines[1])
        self.assertIn('RET', lines[1])

    def test_marks_breakpoints(self):
        cpu = make_cpu(b'\x00\xc9')
        debugger = Debugger()
        debugger.setBreakpoint(0x8001)
        lines = DebugState().disasm_lines(cpu, debugger)
        self.assertIn('*', lines[1])

    def test_follows_an_explicit_address_when_not_following_pc(self):
        cpu = make_cpu(b'\x00\xc9')
        state = DebugState()
        state.follow_pc = False
        state.disasm_addr = 0x8001
        self.assertIn('8001', state.disasm_lines(cpu, Debugger())[0])


class tests_memory_lines(unittest.TestCase):

    def test_rows_show_address_hex_bytes_and_ascii(self):
        cpu = make_cpu()
        for i, b in enumerate(b'ZX Spectrum'):
            cpu.ram[0x5C00 + i] = b
        state = DebugState()
        state.memory_addr = 0x5C00
        row = state.memory_lines(cpu)[0]
        self.assertTrue(row.startswith('5C00'))
        self.assertIn('5A 58 20 53', row)
        self.assertIn('ZX S', row)

    def test_unprintable_bytes_show_as_dots(self):
        cpu = make_cpu()
        cpu.ram[0x5C00] = 0x00
        state = DebugState()
        state.memory_addr = 0x5C00
        self.assertIn('.', state.memory_lines(cpu)[0].split('  ')[-1])

    def test_rows_advance_by_eight_bytes(self):
        cpu = make_cpu()
        state = DebugState()
        state.memory_addr = 0x5C00
        rows = state.memory_lines(cpu)
        self.assertTrue(rows[1].startswith('5C08'))

    def test_changed_bytes_are_reported(self):
        cpu = make_cpu()
        state = DebugState()
        state.memory_addr = 0x5C00
        state.memory_lines(cpu)
        cpu.ram[0x5C02] = 0x99
        state.memory_lines(cpu)
        self.assertIn(0x5C02, state.changed)

    def test_unchanged_bytes_are_not_reported(self):
        cpu = make_cpu()
        state = DebugState()
        state.memory_addr = 0x5C00
        state.memory_lines(cpu)
        state.memory_lines(cpu)
        self.assertEqual(set(), state.changed)


class tests_list_lines(unittest.TestCase):

    def test_shows_breakpoints_and_watchpoints(self):
        debugger = Debugger()
        debugger.setBreakpoint(0x8A42)
        debugger.setWatchpoint(0x5C78, mode='rw')
        text = ' '.join(DebugState().list_lines(debugger))
        self.assertIn('b 8A42', text)
        self.assertIn('w 5C78 rw', text)

    def test_shows_the_last_message(self):
        state = DebugState()
        state.note('watch: write 5C78 0D -> 0E @8A42')
        self.assertIn('watch: write 5C78 0D -> 0E @8A42',
                      ' '.join(state.list_lines(Debugger())))


class tests_lines(unittest.TestCase):

    def test_panel_is_the_configured_height(self):
        cpu = make_cpu()
        state = DebugState(cols=56, rows=30)
        self.assertEqual(30, len(state.lines(cpu, Debugger())))

    def test_no_line_exceeds_the_configured_width(self):
        cpu = make_cpu()
        state = DebugState(cols=56, rows=30)
        for line in state.lines(cpu, Debugger()):
            self.assertLessEqual(len(line), 56)


class tests_disasm_cursor(unittest.TestCase):

    def test_cursor_tracks_pc_while_following(self):
        import pygame
        from debugger_ui.state import Action
        cpu = make_cpu(b'\x00\xc9')
        state = DebugState()
        state.disasm_lines(cpu, Debugger())
        self.assertEqual(Action('toggle_bp', cpu.pc),
                         state.handle_key(pygame.K_b, 0, 'b'))

    def test_cursor_keeps_its_own_address_when_not_following(self):
        import pygame
        from debugger_ui.state import Action
        cpu = make_cpu(b'\x00\xc9')
        state = DebugState()
        state.follow_pc = False
        state.disasm_addr = 0x9000
        state.disasm_lines(cpu, Debugger())
        self.assertEqual(Action('toggle_bp', 0x9000),
                         state.handle_key(pygame.K_b, 0, 'b'))


class tests_highlight(unittest.TestCase):

    def test_pc_row_is_highlighted(self):
        cpu = make_cpu(b'\x00\xc9')
        state = DebugState()
        lines = state.lines(cpu, Debugger())
        self.assertTrue(state.highlight, 'no row marked for highlight')
        row = min(state.highlight)
        self.assertIn('8000', lines[row])
        self.assertIn('>', lines[row])

    def test_highlight_follows_pc(self):
        cpu = make_cpu(b'\x00\x00\xc9')
        state = DebugState()
        state.lines(cpu, Debugger())
        first = set(state.highlight)
        cpu.pc = 0x8001
        state.lines(cpu, Debugger())
        self.assertEqual(first, set(state.highlight))  # PC row keeps its place

    def test_highlight_rows_are_inside_the_panel(self):
        cpu = make_cpu()
        state = DebugState(rows=30)
        state.lines(cpu, Debugger())
        for row in state.highlight:
            self.assertLess(row, 30)


class tests_help_lines(unittest.TestCase):

    def setUp(self):
        import pygame
        self.cpu = make_cpu()
        self.state = DebugState()
        self.state.handle_key(pygame.K_QUESTION, 0, '?')

    def test_help_replaces_the_panes(self):
        text = '\n'.join(self.state.lines(self.cpu, Debugger()))
        self.assertIn('F7', text)
        self.assertIn('step over', text)
        self.assertIn('watch', text)
        self.assertNotIn('PC 8000', text)

    def test_help_documents_every_key_the_panel_handles(self):
        text = '\n'.join(self.state.lines(self.cpu, Debugger()))
        for key in ('F3', 'F4', 'F7', 'F8', 'F9', 'F10', 'Tab', 'Esc'):
            self.assertIn(key, text, 'help does not mention ' + key)
        for word in ('goto', 'breakpoint', 'watch', 'edit'):
            self.assertIn(word, text, 'help does not mention ' + word)

    def test_help_fits_the_panel(self):
        lines = self.state.lines(self.cpu, Debugger())
        self.assertEqual(30, len(lines))
        for line in lines:
            self.assertLessEqual(len(line), 56)

    def test_help_clears_a_highlight_left_by_the_panes(self):
        import pygame
        state = DebugState()
        state.lines(self.cpu, Debugger())      # panes light the PC row
        self.assertTrue(state.highlight)
        state.handle_key(pygame.K_QUESTION, 0, '?')
        state.lines(self.cpu, Debugger())
        self.assertEqual(set(), state.highlight)

    def test_help_says_how_it_is_actually_closed(self):
        import pygame
        state = DebugState()
        state.handle_key(pygame.K_QUESTION, 0, '?')
        text = '\n'.join(state.lines(self.cpu, Debugger())).lower()
        self.assertIn('any key', text)
        # closing really is any key, not just ? or Esc
        state.handle_key(pygame.K_F1)
        self.assertFalse(state.show_help)
