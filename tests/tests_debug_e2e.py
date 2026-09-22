import tests_suite

import os
import unittest

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')

from debugger import Debugger
from debugger_ui.state import Action
from emulate import parse_args
from machines import MACHINES

FRAMES = 0x5C78  # ROM interrupt routine increments this every frame


class Clock:
    def tick(self, *args):
        return 0

    def get_fps(self):
        return 0


def boot(frames=200, watch=None):
    """Boot the Timex ROM headless with the panel open, optionally with a
    watchpoint, and run until it breaks or `frames` frames pass."""
    params = parse_args(['--machine=timex2048'])
    cpu, machine = MACHINES['timex2048'](params, Debugger())
    machine._clock = Clock()
    machine.debug_ui.toggle()
    if watch is not None:
        machine.debug_ui.apply(Action('watch', watch))
    original_update = machine.update
    original_service = machine.debug_ui.service

    def done():
        # Once broken, the run loop services the panel instead of calling
        # update(), so both paths must be able to end the test.
        if machine.debug_ui.broken or machine._frame_count > frames:
            raise SystemExit

    def update():
        original_update()
        done()

    def service():
        done()
        original_service()

    machine.update = update
    machine.debug_ui.service = service
    try:
        machine.run(0)
    except SystemExit:
        pass
    return cpu, machine


class tests_debug_e2e(unittest.TestCase):

    def test_panel_docks_onto_the_real_machine(self):
        _, machine = boot(frames=5)
        self.assertGreater(machine.screen.panel_width, 0)
        machine.close()

    def test_watchpoint_on_frames_breaks_with_the_write_reported(self):
        _, machine = boot(frames=400, watch=FRAMES)
        self.assertTrue(machine.debug_ui.broken)
        self.assertIn('5C78', machine.debug_ui.state.message)
        self.assertIn('write', machine.debug_ui.state.message)
        machine.close()

    def test_stepping_advances_the_program_counter(self):
        cpu, machine = boot(frames=50)
        machine.debug_ui.break_here()
        before = cpu.pc
        machine.debug_ui.apply(Action('step', None))
        self.assertTrue(machine.debug_ui.take_step())
        cpu.readOp()
        self.assertNotEqual(before, cpu.pc)
        machine.close()

    def test_panel_lines_describe_the_running_machine(self):
        cpu, machine = boot(frames=20)
        lines = machine.debug_ui.state.lines(cpu, cpu.debugger)
        self.assertTrue(lines[0].startswith('PC '))
        self.assertEqual(30, len(lines))
        machine.close()
