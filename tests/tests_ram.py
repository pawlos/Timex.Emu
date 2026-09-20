import tests_suite

import os
import tempfile
import unittest
from ram import RAM
from rom import ROM


class tests_ram(unittest.TestCase):

    def test_loadProgramAt_preserves_ram_size(self):
        ram = RAM()
        # Create a temp file with 4 bytes of data
        # but a filename longer than 4 chars
        with tempfile.NamedTemporaryFile(
            prefix='test_program_longname_',
            suffix='.bin',
            delete=False
        ) as f:
            f.write(b'\x01\x02\x03\x04')
            fname = f.name

        try:
            ram.loadProgramAt(fname, 0x8000)
            # RAM should still be 65536 bytes
            self.assertEqual(65536, len(ram.ram))
            # The 4 bytes should be loaded at 0x8000
            self.assertEqual(0x01, ram[0x8000])
            self.assertEqual(0x02, ram[0x8001])
            self.assertEqual(0x03, ram[0x8002])
            self.assertEqual(0x04, ram[0x8003])
            # Byte after the program should be 0 (untouched)
            self.assertEqual(0x00, ram[0x8004])
        finally:
            os.unlink(fname)


class tests_ram_rom_protection(unittest.TestCase):
    """Writes into the area a ROM is mapped over must be ignored, the way
    the real machine's ROM chip ignores them."""

    def _ram_with_rom(self, size=0x4000, mapAt=0x0):
        ram = RAM()
        ram.load(ROM(b'\xAA' * size, mapAt=mapAt))
        return ram

    def test_write_into_rom_area_is_ignored(self):
        ram = self._ram_with_rom()
        ram[0x0000] = 0x55
        ram[0x3FFF] = 0x55
        self.assertEqual(0xAA, ram[0x0000])
        self.assertEqual(0xAA, ram[0x3FFF])

    def test_write_just_above_rom_is_stored(self):
        ram = self._ram_with_rom()
        ram[0x4000] = 0x55
        self.assertEqual(0x55, ram[0x4000])

    def test_rom_mapped_higher_up_protects_that_area_only(self):
        ram = self._ram_with_rom(size=0x100, mapAt=0x8000)
        ram[0x7FFF] = 0x55
        ram[0x8000] = 0x55
        ram[0x8080] = 0x55
        ram[0x8100] = 0x55
        self.assertEqual(0x55, ram[0x7FFF])
        self.assertEqual(0xAA, ram[0x8000])
        self.assertEqual(0xAA, ram[0x8080])
        self.assertEqual(0x55, ram[0x8100])

    def test_ram_without_rom_is_fully_writable(self):
        ram = RAM()
        ram[0x0000] = 0x55
        self.assertEqual(0x55, ram[0x0000])

    def test_protection_survives_clear(self):
        ram = self._ram_with_rom()
        ram.clear()
        ram[0x0000] = 0x55
        self.assertEqual(0x00, ram[0x0000])

    def test_loading_a_new_rom_replaces_the_protected_area(self):
        ram = self._ram_with_rom(size=0x100, mapAt=0x8000)
        ram.load(ROM(b'\xBB' * 0x100, mapAt=0x0))
        ram[0x0000] = 0x55
        ram[0x8000] = 0x55
        self.assertEqual(0xBB, ram[0x0000])
        self.assertEqual(0x55, ram[0x8000])

    def test_program_loading_still_writes_under_the_rom(self):
        # loadProgramAt is an emulator-side operation, not a CPU write.
        ram = self._ram_with_rom(size=0x100, mapAt=0x0)
        with tempfile.NamedTemporaryFile(suffix='.bin', delete=False) as f:
            f.write(b'\x01\x02')
            fname = f.name
        try:
            ram.loadProgramAt(fname, 0x0000)
            self.assertEqual(0x01, ram[0x0000])
        finally:
            os.unlink(fname)

    def test_rom_marked_writable_is_not_protected(self):
        # A .com/.bin image loaded through ROM is a program, not a ROM chip.
        ram = RAM()
        ram.load(ROM(b'\xAA' * 0x100, mapAt=0x0100, writable=True))
        ram[0x0100] = 0x55
        self.assertEqual(0x55, ram[0x0100])
