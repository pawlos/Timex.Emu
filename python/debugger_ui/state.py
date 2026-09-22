# Panel model: turns CPU and debugger state into the panel's text lines.
# Holds no pygame surface, so the whole layout is testable without a window.

from collections import namedtuple

import pygame

from disassembler import Disassembler

Action = namedtuple('Action', 'kind value')

FLAG_NAMES = 'SZ5H3PNC'
BYTES_PER_ROW = 8
HEX_DIGITS = '0123456789abcdefABCDEF'
HELP_LINES = [
    'Debugger panel keys',
    '',
    '  F3         close the panel',
    '  F7         step one instruction',
    '  F8         step over (Ctrl+F8 saves state)',
    '  F4         run to the disassembly cursor',
    '  F9         run          F10  break',
    '',
    '  Tab        next pane: disasm, memory, list, regs',
    '  arrows     move in the pane (PgUp/PgDn by a page)',
    '  g          goto address',
    '  b          toggle breakpoint at the cursor',
    '  w          watch the byte under the cursor',
    '  e          edit byte, or the selected register',
    '  Esc        cancel a prompt',
    '  `          give keys to the panel while running',
    '',
    '  Edits and register writes need a stopped CPU.',
    '  Watchpoints break on writes to the address.',
    '',
    '  any key closes this help',
]

CONTROL_KEYS = {
    pygame.K_F7: 'step',
    pygame.K_F9: 'run',
    pygame.K_F10: 'break',
    pygame.K_F3: 'close',
}


class DebugState:
    EDITABLE_REGS = ('PC', 'AF', 'BC', 'DE', 'HL', 'SP', 'IX', 'IY')

    def __init__(self, cols=56, rows=30, disasm_rows=10, memory_rows=10):
        self.cols = cols
        self.rows = rows
        self.disasm_rows = disasm_rows
        self.memory_rows = memory_rows
        self.memory_addr = 0x5C00
        self.disasm_addr = 0x0000
        self.follow_pc = True
        self.focus = 'disasm'
        self.message = ''
        self.changed = set()
        self.highlight = set()
        self.show_help = False
        self.prompt = ''
        self.entry = ''
        self.reg_cursor = 0
        self._previous = {}
        self._disasm = Disassembler()

    def note(self, text):
        self.message = text

    def register_lines(self, cpu):
        flags = ''.join(
            name if cpu.F & (1 << (7 - i)) else '.'
            for i, name in enumerate(FLAG_NAMES))
        third = 'F {}   IM{} {}   t {}'.format(
            flags, cpu.im, 'EI' if cpu.iff1 else 'DI', cpu.tstates)
        lines = [
            'PC {:04X}  AF {:04X}  BC {:04X}  DE {:04X}  HL {:04X}'.format(
                cpu.pc, cpu.AF, cpu.BC, cpu.DE, cpu.HL),
            "SP {:04X}  IX {:04X}  IY {:04X}  AF' {:04X} HL' {:04X}".format(
                cpu.SP, cpu.IX, cpu.IY, cpu.AFPrim, cpu.HLPrim),
            third,
        ]
        page_select = getattr(cpu.ram, 'page_select', None)
        if page_select is None:
            lines.append('')
        else:
            lines.append('page {}  rom {}  screen {}'.format(
                page_select, cpu.ram.rom_select,
                5 if cpu.ram.screen_select == 0 else 7))
        if self.focus == 'regs':
            lines[3] = 'edit: {}'.format(self.EDITABLE_REGS[self.reg_cursor])
        return [line[:self.cols] for line in lines]

    def disasm_lines(self, cpu, debugger):
        if self.follow_pc:
            # The cursor is the top line, so keys like `b` act on what the
            # pane is actually showing.
            self.disasm_addr = cpu.pc
        addr = self.disasm_addr
        lines = []
        for _ in range(self.disasm_rows):
            text, length = self._disasm.decode(cpu.ram, addr)
            marks = '*' if debugger.isBreakpoint(addr) else ' '
            marks += '>' if addr == cpu.pc else ' '
            lines.append('{} {:04X}  {}'.format(marks, addr, text)[:self.cols])
            addr = (addr + length) & 0xFFFF
        return lines

    def memory_lines(self, cpu):
        self.changed = set()
        lines = []
        addr = self.memory_addr
        for _ in range(self.memory_rows):
            values = [cpu.ram[(addr + i) & 0xFFFF]
                      for i in range(BYTES_PER_ROW)]
            for i, value in enumerate(values):
                at = (addr + i) & 0xFFFF
                if at in self._previous and self._previous[at] != value:
                    self.changed.add(at)
                self._previous[at] = value
            hexpart = ' '.join('{:02X}'.format(v) for v in values)
            text = ''.join(chr(v) if 32 <= v < 127 else '.' for v in values)
            lines.append(
                '{:04X}  {}  {}'.format(addr, hexpart, text)[:self.cols])
            addr = (addr + BYTES_PER_ROW) & 0xFFFF
        return lines

    def list_lines(self, debugger):
        marks = ['b {:04X}'.format(pc)
                 for pc, active in sorted(debugger.breakpoints.items())
                 if active]
        marks += ['w {:04X} {}'.format(start, mode) if start == end
                  else 'w {:04X}-{:04X} {}'.format(start, end, mode)
                  for start, end, mode in debugger.watchpointList()]
        status = self.message
        if self.prompt:
            status = '{}: {}_'.format(self.prompt, self.entry)
        return ['   '.join(marks)[:self.cols], status[:self.cols]]

    def lines(self, cpu, debugger):
        if self.show_help:
            self.highlight = set()
            out = [line[:self.cols] for line in HELP_LINES]
            out += [''] * (self.rows - len(out))
            return out[:self.rows]
        rule = '-' * self.cols
        out = self.register_lines(cpu) + [rule]
        disasm = self.disasm_lines(cpu, debugger)
        disasm_top = len(out)
        out += disasm + [rule]
        out += self.memory_lines(cpu) + [rule]
        self.highlight = {disasm_top + row
                          for row, line in enumerate(disasm)
                          if line[1:2] == '>'}
        out += self.list_lines(debugger)
        out.append('F7 step  F8 over  F9 run  F10 break  ^F8 save  ? keys')
        out = [line[:self.cols] for line in out]
        out += [''] * (self.rows - len(out))
        return out[:self.rows]

    # --- input ---------------------------------------------------------
    def handle_key(self, key, mod=0, char=''):
        if self.show_help:
            # Any key dismisses the help; none of them also act.
            self.show_help = False
            return None
        if char == '?':
            self.show_help = True
            return None
        if self.prompt:
            return self._handle_prompt_key(key, char)
        if key == pygame.K_F8:
            if mod & pygame.KMOD_CTRL:
                return Action('save_state', None)
            return Action('step_over', None)
        if key == pygame.K_F4:
            return Action('run_to', self._disasm_cursor())
        if key in CONTROL_KEYS:
            return Action(CONTROL_KEYS[key], None)
        if key == pygame.K_TAB:
            order = ['disasm', 'memory', 'list', 'regs']
            self.focus = order[(order.index(self.focus) + 1) % len(order)]
            return None
        if key in (pygame.K_UP, pygame.K_DOWN,
                   pygame.K_PAGEUP, pygame.K_PAGEDOWN):
            self._move(key)
            return None
        if char in ('g', 'G'):
            self.prompt, self.entry = 'goto', ''
            return None
        if char in ('e', 'E') and self.focus == 'regs':
            self.prompt, self.entry = 'reg', ''
            return None
        if char in ('e', 'E') and self.focus == 'memory':
            self.prompt, self.entry = 'poke', ''
            return None
        if char in ('b', 'B'):
            return Action('toggle_bp', self._disasm_cursor())
        if char in ('w', 'W'):
            return Action('watch', self.memory_addr)
        return None

    def _handle_prompt_key(self, key, char):
        if key == pygame.K_ESCAPE:
            self.prompt, self.entry = '', ''
            return None
        if key == pygame.K_BACKSPACE:
            self.entry = self.entry[:-1]
            return None
        if key == pygame.K_RETURN:
            prompt, entry = self.prompt, self.entry
            self.prompt, self.entry = '', ''
            if not entry:
                return None
            if prompt == 'goto':
                self.memory_addr = int(entry, 16) & 0xFFFF
                return None
            if prompt == 'reg':
                return Action('set_reg',
                              (self.EDITABLE_REGS[self.reg_cursor],
                               int(entry, 16) & 0xFFFF))
            return Action('poke', (self.memory_addr, int(entry, 16) & 0xFF))
        if char in HEX_DIGITS:
            limit = 2 if self.prompt == 'poke' else 4
            if len(self.entry) < limit:
                self.entry += char
        return None

    def _disasm_cursor(self):
        return self.disasm_addr

    def _move(self, key):
        rows = {pygame.K_UP: -1, pygame.K_DOWN: 1,
                pygame.K_PAGEUP: -self.memory_rows,
                pygame.K_PAGEDOWN: self.memory_rows}[key]
        if self.focus == 'regs':
            step = 1 if rows > 0 else -1
            self.reg_cursor = (self.reg_cursor + step) % len(self.EDITABLE_REGS)
        elif self.focus == 'memory':
            self.memory_addr = (
                self.memory_addr + rows * BYTES_PER_ROW) & 0xFFFF
        else:
            self.follow_pc = False
            self.disasm_addr = (self.disasm_addr + rows) & 0xFFFF
