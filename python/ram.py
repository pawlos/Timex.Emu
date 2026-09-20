#Z80 RAM implementation
from utility import Bits


class RAM(object):
    def __init__(self):
        #64 kB RAM space
        self.ram = bytearray([0] * 65536)
        # Range covered by the ROM chip; writes there are ignored.
        self.rom_start = 0
        self.rom_end = 0

    def load(self, rom):
        self.ram = self.ram[0:rom.mapAt] + rom[:] + self.ram[rom.mapAt+len(rom):]
        if getattr(rom, 'writable', False):
            self.rom_start = self.rom_end = 0
        else:
            self.rom_start = rom.mapAt
            self.rom_end = rom.mapAt + len(rom)

    def loadProgramAt(self, program, startAt):
        with open(program, 'rb') as f:
            program_data = bytearray(f.read())
            self.ram = self.ram[0:startAt] + program_data[:] + self.ram[startAt+len(program_data):]

    def clear(self):
        self.ram = bytearray([0] * 65536)

    def __setitem__(self, addr, value):
        if self.rom_start <= addr < self.rom_end:
            return  # ROM — writes ignored
        self.ram[addr] = Bits.limitTo8Bits(value)

    def __getitem__(self, addr):
        return self.ram[addr]
