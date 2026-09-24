import tests_suite

import unittest

from cpu import CPU
from ram import RAM
from rom import ROM
from tape import TapeBlock, TapeFile
from tape_loader import TapeLoader


def load_block(ix, data):
    """Run the LD-BYTES trap for one data block loading to `ix`."""
    cpu = CPU(ROM(), RAM())
    cpu.SP = 0x8000
    cpu.IX, cpu.DE = ix, len(data)
    cpu.A, cpu.CFlag = 0xFF, True
    loader = TapeLoader(TapeFile.from_blocks([TapeBlock(0xFF, data, 0)]))
    loader.hook(cpu)
    return cpu


class tests_tape_loader(unittest.TestCase):

    def test_load_wraps_past_ffff(self):
        cpu = load_block(0xFFFE, b'\x11\x22\x33\x44')
        self.assertTrue(cpu.CFlag)
        self.assertEqual(0x11, cpu.ram[0xFFFE])
        self.assertEqual(0x22, cpu.ram[0xFFFF])
        self.assertEqual(0x33, cpu.ram[0x0000])
        self.assertEqual(0x44, cpu.ram[0x0001])


if __name__ == '__main__':
    unittest.main()
