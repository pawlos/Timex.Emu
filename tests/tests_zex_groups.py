import tests_suite

import os
import unittest

from zex_groups import (BASE, find_table, group_names, select,
                        write_table, ZexGroupError)


FILLERS = 20  # a real table has 67 entries; the finder needs >= 20


def fake_image(names, table_at=0x10):
    """Minimal stand-in for a zex binary: a pointer table followed by
    descriptors, each ending in its '$'-terminated name. Padded with
    filler groups so the table is as long as a real one."""
    names = list(names) + ['zzfiller%02d...' % i for i in range(FILLERS)]
    data = bytearray(0x1000)
    body = table_at + 2 * (len(names) + 1) + 4
    pos, start = table_at, body
    for name in names:
        addr = start + BASE
        data[pos] = addr & 0xFF
        data[pos + 1] = addr >> 8
        pos += 2
        data[start:start + 8] = b'\x00\xc7\x01\x02\x03\x04\x05\x06'
        text = start + 8
        data[text:text + len(name)] = name.encode('ascii')
        data[text + len(name)] = ord('$')
        start = text + len(name) + 1
    data[pos] = data[pos + 1] = 0
    return bytes(data)


class tests_find_table(unittest.TestCase):

    def test_finds_table_in_a_synthetic_image(self):
        data = fake_image(['alpha.......', 'beta........'])
        offset, count = find_table(data)
        self.assertEqual(0x10, offset)
        self.assertEqual(2 + FILLERS, count)

    def test_raises_when_no_table_is_present(self):
        with self.assertRaises(ZexGroupError):
            find_table(b'\x00' * 256)


class tests_group_names(unittest.TestCase):

    def test_reads_names_from_descriptors(self):
        data = fake_image(['alpha.......', 'beta........'])
        offset, count = find_table(data)
        self.assertEqual(['alpha.......', 'beta........'],
                         group_names(data, offset, count)[:2])


class tests_select(unittest.TestCase):

    def setUp(self):
        self.data = fake_image(['add hl,rr...', 'neg.........',
                                'shf/rot (<ix,iy>+1)...'])

    def test_selects_matching_groups_in_table_order(self):
        chosen = select(self.data, 'neg|add')
        self.assertEqual(['add hl,rr...', 'neg.........'],
                         [name for _, name in chosen])

    def test_pattern_is_case_insensitive(self):
        self.assertEqual(1, len(select(self.data, 'NEG')))

    def test_matching_nothing_raises(self):
        with self.assertRaises(ZexGroupError):
            select(self.data, 'nosuchtest')

    def test_default_pattern_selects_everything(self):
        self.assertEqual(3 + FILLERS, len(select(self.data, None)))


class tests_write_table(unittest.TestCase):

    def test_writes_pointers_and_terminator(self):
        memory = bytearray(0x400)
        write_table(memory, 0x0110, [(0x1234, 'a'), (0xBEEF, 'b')])
        self.assertEqual([0x34, 0x12, 0xEF, 0xBE, 0x00, 0x00],
                         list(memory[0x0110:0x0116]))

    def test_leaves_the_rest_of_memory_alone(self):
        memory = bytearray(b'\xAA' * 0x400)
        write_table(memory, 0x0110, [(0x1234, 'a')])
        self.assertEqual(0xAA, memory[0x010F])
        self.assertEqual(0xAA, memory[0x0116])


@unittest.skipUnless(os.path.exists('zexdoc.com'), 'zexdoc.com not present')
class tests_real_zexdoc_binary(unittest.TestCase):

    def setUp(self):
        with open('zexdoc.com', 'rb') as f:
            self.data = f.read()

    def test_table_has_67_groups(self):
        _, count = find_table(self.data)
        self.assertEqual(67, count)

    def test_known_group_names_are_decoded(self):
        names = [name for _, name in select(self.data, None)]
        self.assertIn('neg...........................', names)
        self.assertIn('<adc,sbc> hl,<bc,de,hl,sp>....', names)
        self.assertIn('shf/rot (<ix,iy>+1)...........', names)

    def test_every_group_name_is_readable(self):
        for _, name in select(self.data, None):
            self.assertRegex(name, r'^[ -~]{10,}$')

    def test_names_are_the_fixed_30_character_field(self):
        for _, name in select(self.data, None):
            self.assertEqual(30, len(name), repr(name))

    def test_names_have_no_leading_junk_from_the_test_data(self):
        for _, name in select(self.data, None):
            self.assertRegex(name, r'^[<a-z]', repr(name))

    def test_zexall_names_decode_too(self):
        with open('zexall.com', 'rb') as f:
            names = [n for _, n in select(f.read(), None)]
        self.assertEqual(67, len(names))
        for name in names:
            self.assertEqual(30, len(name), repr(name))
            self.assertRegex(name, r'^[<a-z]', repr(name))

    def test_indexed_groups_can_be_selected(self):
        chosen = select(self.data, r'\(<ix,iy>\+1\)')
        self.assertTrue(4 <= len(chosen) <= 20)
        for _, name in chosen:
            self.assertIn('(<ix,iy>+1)', name)
