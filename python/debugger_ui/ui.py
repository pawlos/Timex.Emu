# Glue between the machine loop and the debugger panel.

import pygame

import watched_memory
from debugger_ui.render import PanelRenderer
from debugger_ui.state import DebugState

FUNCTION_KEYS = (pygame.K_F3, pygame.K_F4, pygame.K_F7,
                 pygame.K_F8, pygame.K_F9, pygame.K_F10)
BREAK_FIRST = ('step', 'step_over', 'run_to')


class DebugUI:
    def __init__(self, machine):
        self.machine = machine
        self.state = DebugState()
        self.renderer = None
        self.open = False
        self.broken = False
        self.focus_grabbed = False
        self._pending_steps = 0

    @property
    def debugger(self):
        # The debugger belongs to the CPU; the machine only passes it on.
        return self.machine.cpu.debugger

    # --- opening and closing -------------------------------------------
    def toggle(self):
        self.open = not self.open
        if self.open:
            if self.renderer is None:
                self.renderer = PanelRenderer(
                    cols=self.state.cols, rows=self.state.rows,
                    scale=self.machine.screen.scale)
            self.machine.screen.open_panel(self.renderer.width)
            self.debugger.break_sink = self._on_break
        else:
            self.debugger.break_sink = None
            self.broken = False
            self.machine.screen.close_panel()

    # --- break control -------------------------------------------------
    def _on_break(self, cpu):
        # The opcode byte is already consumed when the debugger is called,
        # so prev_pc is the instruction's own address.
        self.broken = True
        self.state.note('break at {:04X}'.format(
            getattr(cpu, 'prev_pc', cpu.pc)))

    def break_here(self):
        self.broken = True

    def resume(self):
        self.broken = False
        self.focus_grabbed = False
        self._pending_steps = 0

    def take_step(self):
        if self._pending_steps:
            self._pending_steps -= 1
            return True
        return False

    # --- actions -------------------------------------------------------
    def apply(self, action):
        if action is None:
            return
        kind, value = action.kind, action.value
        if kind in BREAK_FIRST and not self.broken:
            self.broken = True
        if kind == 'step':
            self._pending_steps = 1
        elif kind == 'step_over':
            self._step_over()
        elif kind == 'run':
            self.resume()
        elif kind == 'break':
            self.break_here()
        elif kind == 'run_to':
            self.debugger.setBreakpoint(value)
            self.resume()
        elif kind == 'toggle_bp':
            debugger = self.debugger
            if debugger.isBreakpoint(value):
                debugger.clearBreakpoint(value)
            else:
                debugger.setBreakpoint(value)
        elif kind == 'watch':
            self._toggle_watch(value)
        elif kind == 'poke':
            addr, byte = value
            self._poke(addr, byte)
        elif kind == 'set_reg':
            name, word = value
            if not self.broken:
                self.state.note('edits only while stopped')
                return
            if name == 'PC':
                self.machine.cpu.pc = word
            else:
                setattr(self.machine.cpu, name, word)
            self.state.note('{} = {:04X}'.format(name, word))
        elif kind == 'save_state':
            self.machine.save_state()
        elif kind == 'close':
            self.toggle()

    def _step_over(self):
        cpu = self.machine.cpu
        op = cpu.ram[cpu.pc]
        is_call = op == 0xCD or (op & 0xC7) == 0xC4
        is_rst = (op & 0xC7) == 0xC7
        if is_call or is_rst:
            after = (cpu.pc + (3 if is_call else 1)) & 0xFFFF
            self.debugger.setBreakpoint(after)
            self.debugger._step_over_bp = after
            self.resume()
        else:
            self._pending_steps = 1

    def _toggle_watch(self, addr):
        debugger = self.debugger
        if (addr, addr) in debugger.watchpoints:
            debugger.clearWatchpoint(addr)
            self.state.note('watch cleared {:04X}'.format(addr))
        else:
            debugger.setWatchpoint(addr, mode='w')
            self.state.note('watching {:04X}'.format(addr))
        self._install_watch()

    def _install_watch(self):
        cpu = self.machine.cpu
        cpu.ram = watched_memory.install(
            cpu.ram, self.debugger, self._on_watch_event)

    def _on_watch_event(self, kind, addr, old, new):
        self.state.note('watch: {} {:04X} {:02X} -> {:02X} @{:04X}'.format(
            kind, addr, old, new, self.machine.cpu.pc))
        self.broken = True

    def _poke(self, addr, byte):
        # Debugger writes are the user's, not the CPU's: they go under the
        # ROM write protection.
        memory = self.machine.cpu.ram
        memory = getattr(memory, 'memory', memory)
        raw = getattr(memory, 'ram', None)
        if raw is not None:
            raw[addr] = byte
        else:
            memory[addr] = byte
        self.state.note('poke {:04X} = {:02X}'.format(addr, byte))

    # --- input and drawing ---------------------------------------------
    def handle_key(self, event):
        if not self.open:
            return False
        key = event.key
        char = getattr(event, 'unicode', '')
        if char == '`' and not self.broken:
            self.focus_grabbed = True
            self.state.note('panel focus - Esc returns keys to the machine')
            return True
        if (self.focus_grabbed and key == pygame.K_ESCAPE
                and not self.state.prompt):
            self.focus_grabbed = False
            self.state.note('')
            return True
        if (not (self.broken or self.focus_grabbed)
                and key not in FUNCTION_KEYS
                and char != '?' and not self.state.show_help):
            # '?' (and dismissing the help again) always belongs to the
            # panel: the emulated keyboard has no such key.
            return False
        self.apply(self.state.handle_key(key, getattr(event, 'mod', 0), char))
        return True

    def panel(self):
        lines = self.state.lines(self.machine.cpu, self.debugger)
        return self.renderer.render(lines, self.state.highlight)

    def update(self):
        if self.open:
            self.machine.screen.render(
                self.machine._screen_bytes(), self.panel())
        else:
            self.machine.screen.render(self.machine._screen_bytes())

    def service(self):
        self.machine.keyboard.handle_events(
            self.machine.screen, self.machine.joystick, self.machine, self)
        self.update()
        self.machine._clock.tick(50)
