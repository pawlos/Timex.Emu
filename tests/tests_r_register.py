import tests_suite

import unittest
from cpu import CPU
from ram import RAM
from rom import ROM


class tests_r_register(unittest.TestCase):

    def test_unprefixed_opcode_increments_r_by_1(self):
        cpu = CPU(ROM(b'\x00'), RAM())
        cpu.readOp()
        self.assertEqual(1, cpu.R)

    def test_cb_prefixed_opcode_increments_r_by_2(self):
        cpu = CPU(ROM(b'\xcb\x07'), RAM())  # RLC A
        cpu.readOp()
        self.assertEqual(2, cpu.R)

    def test_ed_prefixed_opcode_increments_r_by_2(self):
        cpu = CPU(ROM(b'\xed\x44'), RAM())  # NEG
        cpu.readOp()
        self.assertEqual(2, cpu.R)

    def test_dd_prefixed_opcode_increments_r_by_2(self):
        cpu = CPU(ROM(b'\xdd\x23'), RAM())  # INC IX
        cpu.readOp()
        self.assertEqual(2, cpu.R)

    def test_ddcb_opcode_increments_r_by_2(self):
        cpu = CPU(ROM(b'\xdd\xcb\x00\x06'), RAM())  # RLC (IX+0)
        cpu.IX = 0x8000
        cpu.readOp()
        self.assertEqual(2, cpu.R)

    def test_increment_wraps_lower_7_bits_and_keeps_bit_7(self):
        cpu = CPU(ROM(b'\x00\x00'), RAM())
        cpu.R = 0xFF
        cpu.readOp()
        self.assertEqual(0x80, cpu.R)
        cpu.R = 0x7F
        cpu.readOp()
        self.assertEqual(0x00, cpu.R)

    def test_ld_a_r_sees_r_after_both_fetches(self):
        cpu = CPU(ROM(b'\xed\x5f'), RAM())
        cpu.R = 0x11
        cpu.readOp()
        self.assertEqual(0x13, cpu.A)

    def test_ld_r_a_value_is_not_incremented_by_its_own_fetch(self):
        cpu = CPU(ROM(b'\xed\x4f'), RAM())
        cpu.A = 0x42
        cpu.readOp()
        self.assertEqual(0x42, cpu.R)

    def test_interrupt_acknowledge_keeps_bit_7(self):
        cpu = CPU(ROM(b'\x00' * 0x4000), RAM())
        cpu.SP = 0x6000
        cpu.im = 1
        cpu.iff1 = 1
        cpu.R = 0xFF
        cpu.generateInterrupt()
        cpu._checkInterrupts()
        self.assertEqual(0x80, cpu.R)

    def test_halted_cpu_increments_r_each_step(self):
        cpu = CPU(ROM(b'\x00'), RAM())
        cpu.halted = 1
        cpu.haltStep()
        cpu.haltStep()
        self.assertEqual(2, cpu.R)
