import tests_suite

import unittest
from cpu import CPU
from ram import RAM
from rom import ROM
from debugger import Debugger


def make_cpu(program, at=0x8000, debugger=None):
    debugger = debugger or Debugger()
    cpu = CPU(ROM(b'\x00' * 0x4000), RAM(), debugger=debugger)
    for addr, code in program.items():
        for i, byte in enumerate(code):
            # straight into the array: RST handlers live under the ROM,
            # where CPU writes are ignored
            cpu.ram.ram[addr + i] = byte
    cpu.pc = at
    cpu.SP = 0x7000
    return cpu, debugger


def run_until_break(cpu, debugger, limit=200):
    """Run instructions the way a machine loop does, returning the address
    of the instruction the debugger broke on, or None."""
    stopped = []
    debugger.break_sink = lambda c: stopped.append(c.prev_pc)
    for _ in range(limit):
        cpu.readOp()
        cpu._checkInterrupts()
        if stopped:
            return stopped[0]
    return None


class tests_step_over_call(unittest.TestCase):

    def setUp(self):
        # 8000 CALL 8010 / 8003 NOP / 8010 RET
        self.cpu, self.debugger = make_cpu({
            0x8000: b'\xcd\x10\x80\x00\x00',
            0x8010: b'\xc9',
        })

    def test_arming_reports_that_it_stepped_over(self):
        self.assertTrue(self.debugger.stepOver(self.cpu))

    def test_execution_stops_after_the_call_returns(self):
        self.debugger.stepOver(self.cpu)
        self.assertEqual(0x8003, run_until_break(self.cpu, self.debugger))

    def test_the_temporary_breakpoint_is_removed_afterwards(self):
        self.debugger.stepOver(self.cpu)
        run_until_break(self.cpu, self.debugger)
        self.assertEqual([], list(self.debugger.breakpoints))

    def test_a_second_step_over_still_works(self):
        # the bug showed up as step-over turning into a free run
        self.debugger.stepOver(self.cpu)
        self.assertEqual(0x8003, run_until_break(self.cpu, self.debugger))
        cpu, debugger = make_cpu({
            0x8000: b'\xcd\x10\x80\x00\x00',
            0x8010: b'\xc9',
        })
        debugger.stepOver(cpu)
        self.assertEqual(0x8003, run_until_break(cpu, debugger))


class tests_step_over_other_instructions(unittest.TestCase):

    def test_a_plain_instruction_is_not_stepped_over(self):
        cpu, debugger = make_cpu({0x8000: b'\x00'})
        self.assertFalse(debugger.stepOver(cpu))

    def test_a_jump_is_not_stepped_over(self):
        cpu, debugger = make_cpu({0x8000: b'\xc3\x00\x90'})
        self.assertFalse(debugger.stepOver(cpu))

    def test_a_conditional_call_that_is_not_taken_stops_after_it(self):
        # 8000 CALL NZ,8010 with Z set, so the call is skipped
        cpu, debugger = make_cpu({
            0x8000: b'\xc4\x10\x80\x00',
            0x8010: b'\xc9',
        })
        cpu.ZFlag = True
        self.assertTrue(debugger.stepOver(cpu))
        self.assertEqual(0x8003, run_until_break(cpu, debugger))


class tests_step_over_rst(unittest.TestCase):

    def test_rst_is_stepped_over(self):
        cpu, debugger = make_cpu({
            0x8000: b'\xd7\x00',   # RST 10
            0x0010: b'\xc9',       # RET
        })
        self.assertTrue(debugger.stepOver(cpu))
        self.assertEqual(0x8001, run_until_break(cpu, debugger))

    def test_a_routine_returning_past_inline_data_still_stops(self):
        # RST 28-style: the routine pops its return address, skips the
        # inline byte and jumps back, so a breakpoint at pc+1 never hits.
        # The stack-unwind net catches it instead: execution stops on the
        # instruction after the pop - inside the routine, but stopped,
        # rather than running away.
        cpu, debugger = make_cpu({
            0x8000: b'\xef\xaa\x00\x00',   # RST 28, then one inline byte
            0x0028: b'\xe1\x23\xe9',       # POP HL / INC HL / JP (HL)
        })
        self.assertTrue(debugger.stepOver(cpu))
        self.assertEqual(0x0029, run_until_break(cpu, debugger))

    def test_the_step_over_is_disarmed_after_the_unwind(self):
        cpu, debugger = make_cpu({
            0x8000: b'\xef\xaa\x00\x00',
            0x0028: b'\xe1\x23\xe9',
        })
        debugger.stepOver(cpu)
        run_until_break(cpu, debugger)
        self.assertIsNone(debugger._step_over)
        self.assertEqual([], list(debugger.breakpoints))


class tests_step_over_and_breakpoints(unittest.TestCase):

    def test_a_real_breakpoint_inside_the_routine_still_breaks(self):
        cpu, debugger = make_cpu({
            0x8000: b'\xcd\x10\x80\x00',
            0x8010: b'\x00\xc9',
        })
        debugger.setBreakpoint(0x8011)
        debugger.stepOver(cpu)
        self.assertEqual(0x8011, run_until_break(cpu, debugger))

    def test_a_user_breakpoint_at_the_return_address_survives_the_step_over(self):
        cpu, debugger = make_cpu({
            0x8000: b'\xcd\x10\x80\x00',
            0x8010: b'\xc9',
        })
        debugger.setBreakpoint(0x8003)
        debugger.stepOver(cpu)
        run_until_break(cpu, debugger)
        self.assertIn(0x8003, debugger.breakpoints)
