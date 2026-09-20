import tests_suite

import io
import unittest
from contextlib import redirect_stdout

from cpu import CPU
from ram import RAM
from rom import ROM


def run(code, setup=None):
    cpu = CPU(ROM(code), RAM())
    cpu.SP = 0x6000
    if setup:
        setup(cpu)
    cpu.readOp()
    return cpu


class tests_indexed_cb_undocumented(unittest.TestCase):
    """DDCB/FDCB opcodes whose low 3 bits are not 6 do the same operation
    on (IX+d) and also copy the result into that register."""

    def _cpu(self, opcode, value=0x81, ix=0x8000, prefix=b'\xdd'):
        cpu = CPU(ROM(prefix + bytes([0xCB, 0x00, opcode])), RAM())
        if prefix == b'\xdd':
            cpu.IX = ix
        else:
            cpu.IY = ix
        cpu.ram[ix] = value
        cpu.readOp()
        return cpu

    def test_rlc_copies_result_into_b(self):
        cpu = self._cpu(0x00)  # RLC (IX+0),B
        self.assertEqual(0x03, cpu.ram[0x8000])
        self.assertEqual(0x03, cpu.B)

    def test_rlc_copies_result_into_a(self):
        cpu = self._cpu(0x07)  # RLC (IX+0),A
        self.assertEqual(0x03, cpu.A)

    def test_documented_form_touches_no_register(self):
        cpu = self._cpu(0x06)  # RLC (IX+0)
        self.assertEqual(0x03, cpu.ram[0x8000])
        self.assertEqual(0x00, cpu.B)
        self.assertEqual(0x00, cpu.A)

    def test_undocumented_form_sets_the_same_flags(self):
        plain = self._cpu(0x06)
        copied = self._cpu(0x00)
        self.assertEqual(plain.F, copied.F)

    def test_undocumented_form_takes_the_same_time(self):
        plain = self._cpu(0x06)
        copied = self._cpu(0x00)
        self.assertEqual(plain.t_states, copied.t_states)
        self.assertEqual(plain.m_cycles, copied.m_cycles)

    def test_srl_copies_result_into_c(self):
        cpu = self._cpu(0x39, value=0x03)  # SRL (IX+0),C
        self.assertEqual(0x01, cpu.ram[0x8000])
        self.assertEqual(0x01, cpu.C)
        self.assertTrue(cpu.CFlag)

    def test_res_copies_result_into_d(self):
        cpu = self._cpu(0x82, value=0xFF)  # RES 0,(IX+0),D
        self.assertEqual(0xFE, cpu.ram[0x8000])
        self.assertEqual(0xFE, cpu.D)

    def test_set_copies_result_into_e(self):
        cpu = self._cpu(0xC3, value=0x00)  # SET 0,(IX+0),E
        self.assertEqual(0x01, cpu.ram[0x8000])
        self.assertEqual(0x01, cpu.E)

    def test_set_high_bit_copies_result_into_l(self):
        cpu = self._cpu(0xFD, value=0x00)  # SET 7,(IX+0),L
        self.assertEqual(0x80, cpu.ram[0x8000])
        self.assertEqual(0x80, cpu.L)

    def test_bit_variants_behave_like_the_documented_one(self):
        plain = self._cpu(0x46, value=0x00)  # BIT 0,(IX+0)
        alias = self._cpu(0x45, value=0x00)
        self.assertEqual(plain.F, alias.F)
        self.assertTrue(alias.ZFlag)
        self.assertEqual(0x00, alias.L)  # no register was written

    def test_iy_form_copies_result_too(self):
        cpu = self._cpu(0x00, prefix=b'\xfd')  # RLC (IY+0),B
        self.assertEqual(0x03, cpu.ram[0x8000])
        self.assertEqual(0x03, cpu.B)

    def test_negative_displacement(self):
        cpu = CPU(ROM(b'\xdd\xcb\xff\x00'), RAM())  # RLC (IX-1),B
        cpu.IX = 0x8001
        cpu.ram[0x8000] = 0x81
        cpu.readOp()
        self.assertEqual(0x03, cpu.ram[0x8000])
        self.assertEqual(0x03, cpu.B)


class tests_ed_undocumented(unittest.TestCase):

    def test_in_f_c_sets_flags_without_writing_a_register(self):
        cpu = CPU(ROM(b'\xed\x70'), RAM())
        cpu.C = 0x10
        cpu.io.ports[0x10] = 0x00
        before = list(cpu.regs)
        cpu.readOp()
        self.assertTrue(cpu.ZFlag)
        after = list(cpu.regs)
        after[8] = before[8]  # F is the point of IN F,(C)
        self.assertEqual(before, after)

    def test_out_c_0_writes_zero(self):
        def setup(cpu):
            cpu.C = 0x10
            cpu.io.ports[0x10] = 0xFF
        cpu = run(b'\xed\x71', setup)
        self.assertEqual(0x00, cpu.io.ports[0x10])

    def test_neg_mirrors(self):
        for opcode in (0x4C, 0x54, 0x5C, 0x64, 0x6C, 0x74, 0x7C):
            cpu = run(b'\xed' + bytes([opcode]), lambda c: setattr(c, 'A', 0x01))
            self.assertEqual(0xFF, cpu.A, hex(opcode))

    def test_retn_mirrors(self):
        for opcode in (0x5D, 0x6D, 0x7D):
            def setup(cpu):
                cpu.SP = 0x6000
                cpu.ram[0x6000] = 0x34
                cpu.ram[0x6001] = 0x12
                cpu.iff2 = 1
            cpu = run(b'\xed' + bytes([opcode]), setup)
            self.assertEqual(0x1234, cpu.pc, hex(opcode))
            self.assertEqual(1, cpu.iff1, hex(opcode))

    def test_im_mirrors(self):
        for opcode, mode in ((0x4E, 0), (0x66, 0), (0x6E, 0),
                             (0x76, 1), (0x7E, 2)):
            cpu = run(b'\xed' + bytes([opcode]))
            self.assertEqual(mode, cpu.im, hex(opcode))

    def test_undefined_ed_opcode_is_a_nop(self):
        cpu = run(b'\xed\x77')
        self.assertEqual(0x0002, cpu.pc)
        self.assertEqual(8, cpu.t_states)

    def test_undefined_ed_opcode_prints_nothing(self):
        out = io.StringIO()
        with redirect_stdout(out):
            run(b'\xed\x00')
        self.assertEqual('', out.getvalue())

    def test_every_ed_opcode_is_handled(self):
        out = io.StringIO()
        with redirect_stdout(out):
            for opcode in range(256):
                cpu = CPU(ROM(b'\xed' + bytes([opcode]) + b'\x00' * 4), RAM())
                cpu.SP = 0x6000
                cpu.readOp()
        self.assertEqual('', out.getvalue())

    def test_every_indexed_cb_opcode_is_handled(self):
        out = io.StringIO()
        with redirect_stdout(out):
            for prefix in (0xDD, 0xFD):
                for opcode in range(256):
                    cpu = CPU(ROM(bytes([prefix, 0xCB, 0x00, opcode])), RAM())
                    cpu.IX = cpu.IY = 0x8000
                    cpu.readOp()
        self.assertEqual('', out.getvalue())
