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

    def test_header_pc_is_zero_so_it_reads_as_version_3(self):
        self.assertEqual(0, self.raw[6] | (self.raw[7] << 8))
        self.assertEqual(54, self.raw[30] | (self.raw[31] << 8))
        self.assertEqual(0x8A42, self.raw[32] | (self.raw[33] << 8))

    def test_hardware_mode_is_48k(self):
        self.assertEqual(0, self.raw[34])

    def test_file_is_headers_plus_three_uncompressed_pages(self):
        self.assertEqual(30 + 2 + 54 + 3 * (3 + 16384), len(self.raw))
        offset = 32 + 54
        pages = []
        for _ in range(3):
            self.assertEqual(0xFFFF, self.raw[offset] | (self.raw[offset + 1] << 8))
            pages.append(self.raw[offset + 2])
            offset += 3 + 16384
        self.assertEqual([8, 4, 5], pages)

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

    def test_round_trip_with_pc_zero(self):
        # PC=0 in a v1 header is the marker for a v2/v3 header, so a v1
        # file saved at PC 0 was misparsed. v3 keeps the PC elsewhere.
        self.cpu.pc = 0
        save_z80(self.path, self.cpu, border=5)
        loaded = CPU(ROM(b'\x00' * 0x4000), RAM())
        load_z80(self.path, loaded)
        self.assertEqual(0, loaded.pc)
        self.assertEqual(0x6000, loaded.SP)
        self.assertEqual(0x22, loaded.ram[0x8000])
