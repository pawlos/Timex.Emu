# Memory wrapper that reports watched reads and writes.
#
# Installed around cpu.ram only while watchpoints exist, so ordinary
# execution runs exactly the code it runs without a debugger: the hot
# __getitem__ path has no test to perform when nothing is watched.


class WatchedMemory:
    def __init__(self, memory, on_event):
        self.memory = memory
        self.on_event = on_event
        self.reads = set()
        self.writes = set()

    def watch(self, start, end, mode):
        addresses = range(start, end + 1)
        if 'r' in mode:
            self.reads.update(addresses)
        if 'w' in mode:
            self.writes.update(addresses)

    def is_watching(self):
        return bool(self.reads or self.writes)

    def __getitem__(self, addr):
        value = self.memory[addr]
        if addr in self.reads:
            self.on_event('read', addr, value, value)
        return value

    def __setitem__(self, addr, value):
        if addr in self.writes:
            old = self.memory[addr]
            self.memory[addr] = value
            self.on_event('write', addr, old, value)
        else:
            self.memory[addr] = value

    def __getattr__(self, name):
        # Anything else (ram, pages, clear, load, current_screen, ...)
        # belongs to the wrapped memory.
        return getattr(self.memory, name)


def install(memory, debugger, on_event):
    """Wrap `memory` while the debugger holds watchpoints, unwrap when it
    doesn't. Safe to call repeatedly; never nests wrappers."""
    plain = memory.memory if isinstance(memory, WatchedMemory) else memory
    watchpoints = debugger.watchpointList()
    if not watchpoints:
        return plain
    wrapper = WatchedMemory(plain, on_event)
    for start, end, mode in watchpoints:
        wrapper.watch(start, end, mode)
    return wrapper
