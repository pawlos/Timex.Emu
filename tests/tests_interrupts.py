import tests_suite

import unittest
from cpu import CPU
from ram import RAM
from rom import ROM


class tests_interrupts(unittest.TestCase):
    def test_di(self):
        cpu = CPU(ROM(b'\xf3'))
        cpu.readOp()

        self.assertEqual(0x00, cpu.iff1)

    def test_di_(self):
        cpu = CPU(ROM(b'\xfb'))
        cpu.readOp()

        self.assertEqual(0x01, cpu.iff1)

    def test_checkInterrupts_pushes_pc_and_decrements_sp(self):
        ram = RAM()
        cpu = CPU(ROM(b'\x00' * 0x4000), ram)
        cpu.pc = 0x1234
        cpu.SP = 0x6000
        cpu.iff1 = 1
        cpu.im = 1
        # trigger interrupt
        cpu.generateInterrupt()
        cpu._checkInterrupts()
        # SP should be decremented by 2
        self.assertEqual(0x5FFE, cpu.SP)
        # return address 0x1234 on stack: high byte at SP+1, low byte at SP
        self.assertEqual(0x34, ram[0x5FFE])  # low byte
        self.assertEqual(0x12, ram[0x5FFF])  # high byte
        # should jump to 0x0038 in IM 1
        self.assertEqual(0x0038, cpu.pc)

    def test_generateInterrupt_can_be_called_twice(self):
        ram = RAM()
        cpu = CPU(ROM(b'\x00' * 0x4000), ram)
        cpu.im = 1
        cpu.SP = 0x6000

        # first interrupt cycle
        cpu.iff1 = 1
        cpu.pc = 0x1000
        cpu.generateInterrupt()
        cpu._checkInterrupts()
        self.assertEqual(0x0038, cpu.pc)

        # re-enable interrupts and trigger again
        cpu.iff1 = 1
        cpu.pc = 0x2000
        cpu.SP = 0x6000
        cpu.generateInterrupt()  # should still be callable
        cpu._checkInterrupts()
        self.assertEqual(0x0038, cpu.pc)

    def _cpu_with_pending_interrupt(self, code):
        ram = RAM()
        cpu = CPU(ROM(code), ram)
        cpu.SP = 0x6000
        cpu.im = 1
        cpu.generateInterrupt()
        return cpu, ram

    def test_interrupt_not_accepted_right_after_ei(self):
        cpu, _ = self._cpu_with_pending_interrupt(b'\xfb\x00\x00')  # EI; NOP
        cpu.readOp()
        cpu._checkInterrupts()
        self.assertEqual(0x0001, cpu.pc)

    def test_interrupt_accepted_after_instruction_following_ei(self):
        cpu, ram = self._cpu_with_pending_interrupt(b'\xfb\x00\x00')  # EI; NOP
        cpu.readOp()
        cpu._checkInterrupts()
        cpu.readOp()
        cpu._checkInterrupts()
        self.assertEqual(0x0038, cpu.pc)
        self.assertEqual(0x02, ram[0x5FFE])  # return address after NOP
        self.assertEqual(0x00, ram[0x5FFF])

    def test_consecutive_ei_keep_deferring_interrupt(self):
        cpu, _ = self._cpu_with_pending_interrupt(b'\xfb\xfb\x00')  # EI; EI; NOP
        cpu.readOp()
        cpu._checkInterrupts()
        cpu.readOp()
        cpu._checkInterrupts()
        self.assertEqual(0x0002, cpu.pc)

    def test_interrupt_accepted_immediately_when_already_enabled(self):
        cpu, _ = self._cpu_with_pending_interrupt(b'\x00\x00')  # NOP
        cpu.iff1 = cpu.iff2 = 1
        cpu.readOp()
        cpu._checkInterrupts()
        self.assertEqual(0x0038, cpu.pc)


class tests_interrupt_line(unittest.TestCase):
    """The ULA holds INT low for ~32 T-states. An interrupt that the CPU
    cannot accept within that window is missed, not queued forever."""

    def _cpu(self, code):
        cpu = CPU(ROM(code), RAM())
        cpu.SP = 0x6000
        cpu.im = 1
        return cpu

    def test_interrupt_is_dropped_if_window_passes_with_interrupts_off(self):
        cpu = self._cpu(b'\x00' * 20 + b'\xfb\x00')  # NOPs, then EI; NOP
        cpu.iff1 = 0
        cpu.generateInterrupt()
        for _ in range(10):  # 10 NOPs = 40 T-states > the 32 T window
            cpu.readOp()
            cpu._checkInterrupts()
        cpu.pc = 20  # EI
        cpu.readOp()
        cpu._checkInterrupts()
        cpu.readOp()
        cpu._checkInterrupts()
        self.assertEqual(22, cpu.pc)

    def test_interrupt_is_accepted_when_enabled_inside_the_window(self):
        cpu = self._cpu(b'\xfb\x00')  # EI; NOP
        cpu.iff1 = 0
        cpu.generateInterrupt()
        cpu.readOp()          # EI, 4 T
        cpu._checkInterrupts()  # deferred by EI
        cpu.readOp()          # NOP, 4 T — still inside the window
        cpu._checkInterrupts()
        self.assertEqual(0x0038, cpu.pc)

    def test_window_is_measured_from_the_interrupt_request(self):
        cpu = self._cpu(b'\x00' * 20)
        cpu.iff1 = 0
        for _ in range(5):  # 20 T-states pass before the request
            cpu.readOp()
            cpu._checkInterrupts()
        cpu.generateInterrupt()
        cpu.iff1 = 1
        cpu.readOp()
        cpu._checkInterrupts()
        self.assertEqual(0x0038, cpu.pc)

    def test_halted_cpu_accepts_interrupt_and_resumes(self):
        cpu = self._cpu(b'\x76\x00')  # HALT
        cpu.iff1 = 1
        cpu.readOp()
        self.assertTrue(cpu.halted)
        cpu.generateInterrupt()
        cpu.haltStep()
        cpu._checkInterrupts()
        self.assertFalse(cpu.halted)
        self.assertEqual(0x0038, cpu.pc)


class tests_interrupt_timing(unittest.TestCase):

    def _accept(self, im):
        cpu = CPU(ROM(b'\x00' * 0x4000), RAM())
        cpu.SP = 0x6000
        cpu.im = im
        cpu.iff1 = 1
        cpu.tstates = 0
        cpu.mcycles = 0
        cpu.generateInterrupt()
        cpu._checkInterrupts()
        return cpu

    def test_im1_acknowledge_takes_13_t_states(self):
        self.assertEqual(13, self._accept(1).t_states)

    def test_im2_acknowledge_takes_19_t_states(self):
        self.assertEqual(19, self._accept(2).t_states)

    def test_im0_acknowledge_takes_13_t_states(self):
        self.assertEqual(13, self._accept(0).t_states)

    def test_acknowledge_counts_m_cycles(self):
        self.assertEqual(3, self._accept(1).m_cycles)
        self.assertEqual(5, self._accept(2).m_cycles)

    def test_no_time_passes_when_no_interrupt_is_taken(self):
        cpu = CPU(ROM(b'\x00' * 0x4000), RAM())
        cpu.iff1 = 0
        cpu.tstates = 0
        cpu.generateInterrupt()
        cpu._checkInterrupts()
        self.assertEqual(0, cpu.t_states)
