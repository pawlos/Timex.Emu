# Selecting which zexall/zexdoc test groups to run.
#
# The exercisers have no option for this: the driver walks a
# null-terminated table of pointers to test descriptors, and each
# descriptor ends with its '$'-terminated name. Rewriting that table in
# the emulated memory before starting the program runs only the groups
# we keep. Nothing else is touched - every group still computes and
# checks its own CRC, so a group that passes here passes as it would in
# a full run.

import re

BASE = 0x100  # .com files load at 0x100
MIN_TABLE_ENTRIES = 20
MAX_DESCRIPTOR_SIZE = 800
MIN_NAME_LENGTH = 10
NAME_WIDTH = 30  # names are a fixed-width field, dot-padded


class ZexGroupError(Exception):
    pass


def _word(data, i):
    return data[i] | (data[i + 1] << 8)


def find_table(data):
    """Return (file offset, entry count) of the test pointer table."""
    lo, hi = BASE, BASE + len(data)
    best = None
    for start in range(0, len(data) - 2):
        i, count = start, 0
        while i + 1 < len(data) and lo <= _word(data, i) < hi:
            count += 1
            i += 2
        if count >= MIN_TABLE_ENTRIES and i + 1 < len(data) and _word(data, i) == 0:
            if best is None or count > best[1]:
                best = (start, count)
    if best is None:
        raise ZexGroupError("no test table found - is this a zexall/zexdoc binary?")
    return best


def _name_at(data, addr, limit=None):
    """The descriptor ends with a '$'-terminated, dot-padded name field.
    `limit` is where the next descriptor starts, which bounds the search:
    test data can contain '$' bytes of its own."""
    i = addr - BASE
    end = min(limit if limit is not None else i + MAX_DESCRIPTOR_SIZE, len(data))
    dollar = data.rfind(b'$', i, end)
    if dollar < 0:
        raise ZexGroupError("no group name at 0x{:04X}".format(addr))
    k = dollar
    while k > i and 32 <= data[k - 1] < 127 and dollar - k < NAME_WIDTH:
        k -= 1
    if dollar - k < MIN_NAME_LENGTH:
        raise ZexGroupError("no group name at 0x{:04X}".format(addr))
    return data[k:dollar].decode('ascii', 'replace')


def _limits(addresses):
    """Map each descriptor address to where the next one starts, so a
    name search never runs past the end of its own descriptor."""
    ordered = sorted(addresses)
    return {a: (ordered[n + 1] - BASE if n + 1 < len(ordered) else None)
            for n, a in enumerate(ordered)}


def group_names(data, offset, count):
    addresses = [_word(data, offset + 2 * k) for k in range(count)]
    limits = _limits(addresses)
    return [_name_at(data, a, limits[a]) for a in addresses]


def select(data, pattern=None):
    """[(descriptor address, name)] for groups matching `pattern`, in
    table order. `None` selects every group."""
    offset, count = find_table(data)
    addresses = [_word(data, offset + 2 * k) for k in range(count)]
    limits = _limits(addresses)
    groups = [(a, _name_at(data, a, limits[a])) for a in addresses]
    if pattern is None:
        return groups
    chosen = [g for g in groups if re.search(pattern, g[1], re.IGNORECASE)]
    if not chosen:
        raise ZexGroupError(
            "no group matches {!r}. Available:\n  {}".format(
                pattern, "\n  ".join(name for _, name in groups)))
    return chosen


def write_table(memory, table_addr, groups):
    """Replace the in-memory pointer table with `groups` + terminator."""
    for k, (addr, _) in enumerate(groups):
        memory[table_addr + 2 * k] = addr & 0xFF
        memory[table_addr + 2 * k + 1] = addr >> 8
    memory[table_addr + 2 * len(groups)] = 0
    memory[table_addr + 2 * len(groups) + 1] = 0


def apply_selection(data, memory, pattern):
    """Restrict an already-loaded exerciser to the matching groups.
    Returns the chosen names."""
    offset, _ = find_table(data)
    chosen = select(data, pattern)
    write_table(memory, offset + BASE, chosen)
    return [name for _, name in chosen]


if __name__ == '__main__':
    import sys
    binary = sys.argv[1] if len(sys.argv) > 1 else 'zexdoc.com'
    with open(binary, 'rb') as f:
        blob = f.read()
    pattern = sys.argv[2] if len(sys.argv) > 2 else None
    for _, name in select(blob, pattern):
        print(name)
