import tests_suite

import os
import unittest

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')

from banked_ram import BankedRAM
from cpu import CPU
from debugger import Debugger
from machines.spectrum128 import Spectrum128Machine
from rom import ROM


def make_machine(code):
    """A headless Spectrum 128 whose ROM 0 holds `code`, starting at 0."""
    ram = BankedRAM()
    ram.load_rom(0, code)
    cpu = CPU(debugger=Debugger(), rom=ROM(), ram=ram)
    machine = Spectrum128Machine(cpu, ram)
    return cpu, ram, machine


def run(cpu, instructions):
    for _ in range(instructions):
        cpu.readOp()


class tests_spectrum128_port_writes(unittest.TestCase):

    def test_out_c_to_7ffd_pages(self):
        # LD BC,$7FFD ; LD A,3 ; OUT (C),A
        cpu, ram, _ = make_machine(b'\x01\xfd\x7f\x3e\x03\xed\x79')
        run(cpu, 3)
        self.assertEqual(3, ram.page_select)

    def test_out_n_a_pages_using_a_as_high_byte(self):
        # LD A,$13 ; OUT ($FD),A  -> port $13FD: A15=0, A1=0, so paging.
        # B holds $FF, which the old code took for an AY register select.
        cpu, ram, machine = make_machine(b'\x3e\x13\xd3\xfd')
        cpu.B = 0xFF
        run(cpu, 2)
        self.assertEqual(3, ram.page_select)
        self.assertEqual(1, ram.rom_select)
        self.assertEqual(0, machine.ay.select_writes)

    def test_paging_mirror_3ffd(self):
        # LD BC,$3FFD ; LD A,4 ; OUT (C),A
        cpu, ram, _ = make_machine(b'\x01\xfd\x3f\x3e\x04\xed\x79')
        run(cpu, 3)
        self.assertEqual(4, ram.page_select)

    def test_ay_select_mirror_fefd(self):
        # LD BC,$FEFD ; LD A,7 ; OUT (C),A  -> A15=1, A14=1: AY select
        cpu, ram, machine = make_machine(b'\x01\xfd\xfe\x3e\x07\xed\x79')
        run(cpu, 3)
        self.assertEqual(7, machine.ay.selected)
        self.assertEqual(0, ram.page_select)

    def test_ay_data_mirror_befd(self):
        # LD BC,$FFFD ; LD A,8 ; OUT (C),A ; LD B,$BE ; LD A,$0F ; OUT (C),A
        cpu, _, machine = make_machine(
            b'\x01\xfd\xff\x3e\x08\xed\x79\x06\xbe\x3e\x0f\xed\x79')
        run(cpu, 6)
        self.assertEqual(0x0F, machine.ay.regs[8])

    def test_otir_uses_decremented_b(self):
        # OUTI puts B on the bus after decrementing it: B=$80 -> port $7FFD.
        # LD HL,$0010 ; LD BC,$80FD ; OUTI ; with byte 5 at $0010
        code = bytearray(0x11)
        code[0:7] = b'\x21\x10\x00\x01\xfd\x80\xed'
        code[7] = 0xA3
        code[0x10] = 0x05
        cpu, ram, _ = make_machine(bytes(code))
        run(cpu, 3)
        self.assertEqual(5, ram.page_select)


class tests_spectrum128_port_reads(unittest.TestCase):

    def test_in_fffd_reads_selected_ay_register(self):
        # LD BC,$FFFD ; LD A,9 ; OUT (C),A ; LD B,$BF ; LD A,$0A ; OUT (C),A
        # LD B,$FF ; IN A,(C)
        cpu, _, _ = make_machine(
            b'\x01\xfd\xff\x3e\x09\xed\x79\x06\xbf\x3e\x0a\xed\x79'
            b'\x06\xff\xed\x78')
        run(cpu, 8)
        self.assertEqual(0x0A, cpu.A)

    def test_in_a_n_reads_ay_when_a_selects_it(self):
        # IN A,($FD) with A=$FF -> port $FFFD
        cpu, _, machine = make_machine(b'\x3e\xff\xdb\xfd')
        machine.ay.write_reg_select(3)
        machine.ay.write_reg_data(0x0C)
        machine.ay.write_reg_select(3)
        run(cpu, 2)
        self.assertEqual(0x0C, cpu.A)

    def test_read_does_not_echo_last_written_value(self):
        # Writing $7FFD then reading it must not return the paging byte.
        cpu, _, machine = make_machine(
            b'\x01\xfd\x7f\x3e\x07\xed\x79\xed\x78')
        run(cpu, 4)
        self.assertEqual(0xFF, cpu.A)


class tests_spectrum128_reset(unittest.TestCase):

    def test_reset_silences_ay_and_beeper(self):
        cpu, _, machine = make_machine(b'\x00')
        machine.ay.write_reg_select(8)
        machine.ay.write_reg_data(0x0F)
        machine.beeper.set_speaker(1, 100)
        machine.reset()
        self.assertEqual(bytes(16), bytes(machine.ay.regs))
        self.assertEqual(0, machine.beeper.speaker_state)
        self.assertEqual([], machine.beeper.speaker_toggles)


if __name__ == '__main__':
    unittest.main()
