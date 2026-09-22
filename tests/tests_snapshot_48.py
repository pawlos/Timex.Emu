import tests_suite

import os
import tempfile
import unittest

from cpu import CPU
from ram import RAM
from rom import ROM
from snapshot import load_z80, save_z80


def make_state():
    cpu = CPU(ROM(b'\x00' * 0x4000), RAM())
    cpu.AF, cpu.BC, cpu.DE, cpu.HL = 0x1234, 0x5678, 0x9ABC, 0xDEF0
    cpu.AFPrim, cpu.BCPrim = 0x1122, 0x3344
    cpu.DEPrim, cpu.HLPrim = 0x5566, 0x7788
    cpu.IX, cpu.IY, cpu.SP = 0xAAAA, 0xBBBB, 0x6000
    cpu.I, cpu.R = 0x3F, 0xA5
    cpu.im, cpu.iff1, cpu.iff2 = 1, 1, 0
    cpu.pc = 0x8A42
    cpu.ram[0x4000] = 0x11
    cpu.ram[0x8000] = 0x22
    cpu.ram[0xFFFF] = 0x33
    return cpu


class tests_save_48k(unittest.TestCase):

    def setUp(self):
        self.cpu = make_state()
        self.path = tempfile.mktemp(suffix='.z80')
        save_z80(self.path, self.cpu, border=5)
        with open(self.path, 'rb') as f:
            self.raw = f.read()

    def tearDown(self):
        os.unlink(self.path)

    def test_header_carries_pc_so_it_reads_as_version_1(self):
        self.assertEqual(0x8A42, self.raw[6] | (self.raw[7] << 8))

    def test_file_is_header_plus_48k_of_ram(self):
        self.assertEqual(30 + 49152, len(self.raw))

    def test_border_and_r_bit_share_the_flags_byte(self):
        self.assertEqual(5, (self.raw[12] >> 1) & 0x07)
        r = (self.raw[11] & 0x7F) | ((self.raw[12] & 1) << 7)
        self.assertEqual(0xA5, r)

    def test_round_trip_restores_registers(self):
        loaded = CPU(ROM(b'\x00' * 0x4000), RAM())
        border = load_z80(self.path, loaded)
        for name in ('AF', 'BC', 'DE', 'HL', 'IX', 'IY', 'SP',
                     'AFPrim', 'BCPrim', 'DEPrim', 'HLPrim'):
            self.assertEqual(getattr(self.cpu, name),
                             getattr(loaded, name), name)
        self.assertEqual(0x8A42, loaded.pc)
        self.assertEqual(1, loaded.im)
        self.assertEqual(0xA5, loaded.R)
        self.assertEqual(5, border)

    def test_round_trip_restores_memory(self):
        loaded = CPU(ROM(b'\x00' * 0x4000), RAM())
        load_z80(self.path, loaded)
        self.assertEqual(0x11, loaded.ram[0x4000])
        self.assertEqual(0x22, loaded.ram[0x8000])
        self.assertEqual(0x33, loaded.ram[0xFFFF])
