import tests_suite

import unittest
from cpu import CPU
from ram import RAM
from rom import ROM


# A DD/FD prefix in front of an opcode that does not use HL/H/L behaves
# like a 4 T-state NOP; the following byte then executes as a normal
# unprefixed opcode.
class tests_ignored_index_prefix(unittest.TestCase):

    def test_dd_before_ld_a_n_executes_ld_a_n(self):
        cpu = CPU(ROM(b'\xdd\x3e\x42\x00'), RAM())
        cpu.readOp()
        cpu.readOp()
        self.assertEqual(0x42, cpu.A)
        self.assertEqual(0x0003, cpu.pc)

    def test_fd_before_ld_a_n_executes_ld_a_n(self):
        cpu = CPU(ROM(b'\xfd\x3e\x42\x00'), RAM())
        cpu.readOp()
        cpu.readOp()
        self.assertEqual(0x42, cpu.A)
        self.assertEqual(0x0003, cpu.pc)

    def test_ignored_prefix_takes_4_t_states(self):
        cpu = CPU(ROM(b'\xdd\x3e\x42'), RAM())
        cpu.readOp()
        self.assertEqual(4, cpu.t_states)
        self.assertEqual(0x0001, cpu.pc)

    def test_dd_dd_uses_last_prefix(self):
        cpu = CPU(ROM(b'\xdd\xdd\x21\x34\x12'), RAM())  # LD IX,0x1234
        cpu.readOp()
        cpu.readOp()
        self.assertEqual(0x1234, cpu.IX)

    def test_fd_dd_uses_last_prefix(self):
        cpu = CPU(ROM(b'\xfd\xdd\x21\x34\x12'), RAM())  # LD IX,0x1234
        cpu.readOp()
        cpu.readOp()
        self.assertEqual(0x1234, cpu.IX)
        self.assertEqual(0x0000, cpu.IY)

    def test_dd_before_ed_executes_ed_instruction(self):
        cpu = CPU(ROM(b'\xdd\xed\x44'), RAM())  # NEG
        cpu.A = 0x01
        cpu.readOp()
        cpu.readOp()
        self.assertEqual(0xFF, cpu.A)

    def test_ignored_prefix_counts_as_one_r_increment(self):
        cpu = CPU(ROM(b'\xdd\x00'), RAM())
        cpu.readOp()
        cpu.readOp()
        self.assertEqual(2, cpu.R)
