import tests_suite

import os
import tempfile
import unittest

from ay8910 import AY8910
from banked_ram import BankedRAM, PAGE_SIZE
from cpu import CPU
from rom import ROM
from snapshot import load_z80, save_z80_128

HEADER = 30
EXTRA_LENGTH = 54


def make_machine_state():
    """A CPU with banked RAM, distinctive registers, paging and AY state."""
    ram = BankedRAM()
    cpu = CPU(ROM(), ram)
    cpu.AF, cpu.BC, cpu.DE, cpu.HL = 0x1234, 0x5678, 0x9ABC, 0xDEF0
    cpu.AFPrim, cpu.BCPrim = 0x1122, 0x3344
    cpu.DEPrim, cpu.HLPrim = 0x5566, 0x7788
    cpu.IX, cpu.IY, cpu.SP = 0xAAAA, 0xBBBB, 0x6000
    cpu.I, cpu.R = 0x3F, 0xA5
    cpu.im, cpu.iff1, cpu.iff2 = 2, 1, 1
    cpu.pc = 0x8A42
    ram.write_port_7ffd(0x1B)  # page 3, shadow screen (bit 3), ROM 1 (bit 4)
    for bank in range(8):
        ram.pages[bank][0] = 0xE0 + bank
        ram.pages[bank][PAGE_SIZE - 1] = bank
    ay = AY8910()
    for reg in range(16):
        ay.write_reg_select(reg)
        ay.write_reg_data(0x10 + reg)
    ay.write_reg_select(7)
    return cpu, ram, ay


def save_to_temp(cpu, ay, border=3):
    path = tempfile.mktemp(suffix='.z80')
    save_z80_128(path, cpu, border, ay)
    return path


class tests_header(unittest.TestCase):

    def setUp(self):
        self.cpu, self.ram, self.ay = make_machine_state()
        self.path = save_to_temp(self.cpu, self.ay)
        with open(self.path, 'rb') as f:
            self.raw = f.read()

    def tearDown(self):
        os.unlink(self.path)

    def test_pc_in_the_v1_header_is_zero_to_mark_v2_or_later(self):
        self.assertEqual(0, self.raw[6] | (self.raw[7] << 8))

    def test_extra_header_length_is_54_for_v3(self):
        self.assertEqual(EXTRA_LENGTH, self.raw[30] | (self.raw[31] << 8))

    def test_real_pc_lives_in_the_extra_header(self):
        self.assertEqual(0x8A42, self.raw[32] | (self.raw[33] << 8))

    def test_hardware_mode_is_128k(self):
        self.assertEqual(4, self.raw[34])

    def test_paging_latch_is_stored(self):
        self.assertEqual(0x1B, self.raw[35])

    def test_ay_selected_register_and_registers_are_stored(self):
        self.assertEqual(7, self.raw[38])
        self.assertEqual(bytes(range(0x10, 0x20)), self.raw[39:55])

    def test_border_is_in_the_flags_byte(self):
        self.assertEqual(3, (self.raw[12] >> 1) & 0x07)

    def test_r_register_keeps_its_top_bit(self):
        r = (self.raw[11] & 0x7F) | ((self.raw[12] & 1) << 7)
        self.assertEqual(0xA5, r)

    def test_all_eight_pages_are_written_uncompressed(self):
        offset = HEADER + 2 + EXTRA_LENGTH
        pages = []
        while offset < len(self.raw):
            length = self.raw[offset] | (self.raw[offset + 1] << 8)
            pages.append(self.raw[offset + 2])
            self.assertEqual(0xFFFF, length, 'page should be uncompressed')
            offset += 3 + PAGE_SIZE
        self.assertEqual(list(range(3, 11)), sorted(pages))

    def test_file_is_the_expected_size(self):
        expected = HEADER + 2 + EXTRA_LENGTH + 8 * (3 + PAGE_SIZE)
        self.assertEqual(expected, len(self.raw))


class tests_round_trip(unittest.TestCase):

    def setUp(self):
        self.cpu, self.ram, self.ay = make_machine_state()
        self.path = save_to_temp(self.cpu, self.ay, border=3)
        self.loaded_ram = BankedRAM()
        self.loaded_cpu = CPU(ROM(), self.loaded_ram)
        self.loaded_ay = AY8910()
        self.border = load_z80(self.path, self.loaded_cpu, self.loaded_ay)

    def tearDown(self):
        os.unlink(self.path)

    def test_main_registers(self):
        for name in ('AF', 'BC', 'DE', 'HL', 'IX', 'IY', 'SP'):
            self.assertEqual(getattr(self.cpu, name),
                             getattr(self.loaded_cpu, name), name)

    def test_shadow_registers(self):
        for name in ('AFPrim', 'BCPrim', 'DEPrim', 'HLPrim'):
            self.assertEqual(getattr(self.cpu, name),
                             getattr(self.loaded_cpu, name), name)

    def test_pc_and_interrupt_state(self):
        self.assertEqual(0x8A42, self.loaded_cpu.pc)
        self.assertEqual(2, self.loaded_cpu.im)
        self.assertEqual(1, self.loaded_cpu.iff1)
        self.assertEqual(0x3F, self.loaded_cpu.I)
        self.assertEqual(0xA5, self.loaded_cpu.R)

    def test_border(self):
        self.assertEqual(3, self.border)

    def test_paging_latch(self):
        self.assertEqual(3, self.loaded_ram.page_select)
        self.assertEqual(1, self.loaded_ram.screen_select)
        self.assertEqual(1, self.loaded_ram.rom_select)

    def test_every_page_comes_back(self):
        for bank in range(8):
            self.assertEqual(0xE0 + bank, self.loaded_ram.pages[bank][0], bank)
            self.assertEqual(bank, self.loaded_ram.pages[bank][PAGE_SIZE - 1],
                             bank)

    def test_ay_registers_come_back(self):
        self.assertEqual(bytes(range(0x10, 0x20)), bytes(self.loaded_ay.regs))
        self.assertEqual(7, self.loaded_ay.selected)

    def test_loading_without_an_ay_still_works(self):
        cpu = CPU(ROM(), BankedRAM())
        load_z80(self.path, cpu)
        self.assertEqual(0x8A42, cpu.pc)


class tests_paging_lock(unittest.TestCase):

    def test_locked_paging_survives_the_round_trip(self):
        cpu, ram, ay = make_machine_state()
        ram.write_port_7ffd(0x20 | 0x02)  # lock, page 2
        path = save_to_temp(cpu, ay)
        try:
            loaded_ram = BankedRAM()
            load_z80(path, CPU(ROM(), loaded_ram), AY8910())
            self.assertTrue(loaded_ram.paging_locked)
            self.assertEqual(2, loaded_ram.page_select)
        finally:
            os.unlink(path)
