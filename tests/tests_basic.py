import tests_suite

import unittest
from basic import (tokenize, encode_number, program_tap_blocks,
                   BasicSyntaxError)
from tape import TapeFile

ZERO5 = b'\x0e\x00\x00\x00\x00\x00'


def num(text, value):
    """Number literal as stored: ASCII text + 0x0E + 5-byte form."""
    return text.encode('ascii') + b'\x0e' + encode_number(value)


def line(number, body):
    body = body + b'\x0d'
    return bytes([number >> 8, number & 0xFF,
                  len(body) & 0xFF, len(body) >> 8]) + body


class tests_encode_number(unittest.TestCase):

    def test_zero_uses_small_integer_form(self):
        self.assertEqual(b'\x00\x00\x00\x00\x00', encode_number(0))

    def test_small_integer_is_little_endian(self):
        self.assertEqual(b'\x00\x00\x0a\x00\x00', encode_number(10))
        self.assertEqual(b'\x00\x00\xff\xff\x00', encode_number(65535))

    def test_65536_uses_floating_point_form(self):
        self.assertEqual(b'\x91\x00\x00\x00\x00', encode_number(65536))

    def test_half(self):
        self.assertEqual(b'\x80\x00\x00\x00\x00', encode_number(0.5))

    def test_one_and_half(self):
        self.assertEqual(b'\x81\x40\x00\x00\x00', encode_number(1.5))

    def test_one_tenth(self):
        self.assertEqual(b'\x7d\x4c\xcc\xcc\xcd', encode_number(0.1))

    def test_too_big_raises(self):
        with self.assertRaises(BasicSyntaxError):
            encode_number(1e39)


class tests_tokenize(unittest.TestCase):

    def test_print_string(self):
        self.assertEqual(line(10, b'\xf5"HELLO"'),
                         tokenize('10 PRINT "HELLO"'))

    def test_line_number_is_big_endian_and_length_little_endian(self):
        out = tokenize('1000 CLS')
        self.assertEqual(b'\x03\xe8\x02\x00\xfb\x0d', out)

    def test_number_gets_hidden_binary_form(self):
        self.assertEqual(line(20, b'\xec' + num('10', 10)),
                         tokenize('20 GO TO 10'))

    def test_goto_without_space_is_same_token(self):
        self.assertEqual(tokenize('20 GO TO 10'), tokenize('20 GOTO 10'))

    def test_keywords_are_case_insensitive(self):
        self.assertEqual(tokenize('10 PRINT 1'), tokenize('10 print 1'))

    def test_string_contents_are_not_tokenized(self):
        self.assertEqual(line(10, b'\xf5"PRINT 1"'),
                         tokenize('10 PRINT "PRINT 1"'))

    def test_doubled_quote_stays_inside_string(self):
        self.assertEqual(line(10, b'\xf5"a""b"'),
                         tokenize('10 PRINT "a""b"'))

    def test_rem_rest_of_line_is_literal(self):
        self.assertEqual(line(10, b'\xeaPRINT 10: GO TO 5'),
                         tokenize('10 REM PRINT 10: GO TO 5'))

    def test_statements_after_colon(self):
        self.assertEqual(line(10, b'\xfb:\xf5' + num('1', 1)),
                         tokenize('10 CLS : PRINT 1'))

    def test_keyword_inside_variable_name_is_not_tokenized(self):
        self.assertEqual(line(10, b'\xf1total=' + num('1', 1)),
                         tokenize('10 LET total=1'))

    def test_digits_in_variable_name_are_not_numbers(self):
        self.assertEqual(line(10, b'\xf1a1=' + num('2', 2)),
                         tokenize('10 LET a1=2'))

    def test_operator_keywords(self):
        self.assertEqual(line(10, b'\xfaa\xc9b\xc5c\xc7d\xc6e\xc8f\xcb\xe2'),
                         tokenize('10 IF a<>b OR c<=d AND e>=f THEN STOP'))

    def test_keyword_directly_after_number(self):
        self.assertEqual(line(10, b'\xfaa=' + num('1', 1) + b'\xcb\xe2'),
                         tokenize('10 IF a=1THEN STOP'))

    def test_string_functions_with_dollar(self):
        self.assertEqual(line(10, b'\xf5\xc2' + num('65', 65) + b';\xc1a'),
                         tokenize('10 PRINT CHR$ 65;STR$ a'))

    def test_inkey_is_not_split_into_ink(self):
        self.assertEqual(line(10, b'\xf1k$=\xa6'),
                         tokenize('10 LET k$=INKEY$'))

    def test_input_is_not_split_into_in(self):
        self.assertEqual(line(10, b'\xeea'), tokenize('10 INPUT a'))

    def test_decimal_and_exponent_literals(self):
        self.assertEqual(
            line(10, b'\xf5' + num('.5', 0.5) + b',' + num('1e3', 1000)),
            tokenize('10 PRINT .5,1e3'))

    def test_bin_literal_value_is_binary(self):
        self.assertEqual(line(10, b'\xf1a=\xc4' + num('101', 5)),
                         tokenize('10 LET a=BIN 101'))

    def test_def_fn_parameters_get_placeholders(self):
        self.assertEqual(
            line(10, b'\xcef(x' + ZERO5 + b',y$' + ZERO5 + b')=x'),
            tokenize('10 DEF FN f(x,y$)=x'))

    def test_open_hash_is_single_token(self):
        self.assertEqual(line(10, b'\xd3' + num('4', 4)),
                         tokenize('10 OPEN #4'))

    def test_pound_sign_maps_to_0x60(self):
        self.assertEqual(line(10, b'\xf5"\x60"'), tokenize('10 PRINT "£"'))

    def test_lines_are_sorted(self):
        self.assertEqual(tokenize('10 CLS\n20 STOP'),
                         tokenize('20 STOP\n10 CLS'))

    def test_blank_lines_are_ignored(self):
        self.assertEqual(tokenize('10 CLS\n20 STOP'),
                         tokenize('\n10 CLS\n\n   \n20 STOP\n'))

    def test_crlf_line_endings(self):
        self.assertEqual(tokenize('10 CLS\n20 STOP'),
                         tokenize('10 CLS\r\n20 STOP\r\n'))

    def test_play_is_not_a_keyword_on_48k(self):
        self.assertEqual(line(10, b'\xf1play=' + num('1', 1)),
                         tokenize('10 LET play=1'))

    def test_play_is_a_keyword_with_128k_tokens(self):
        self.assertEqual(line(10, b'\xa4"c"'),
                         tokenize('10 PLAY "c"', tokens_128=True))

    def test_missing_line_number_raises(self):
        with self.assertRaises(BasicSyntaxError):
            tokenize('PRINT 1')

    def test_line_number_above_9999_raises(self):
        with self.assertRaises(BasicSyntaxError):
            tokenize('10000 CLS')

    def test_duplicate_line_number_raises(self):
        with self.assertRaises(BasicSyntaxError):
            tokenize('10 CLS\n10 STOP')

    def test_unterminated_string_raises(self):
        with self.assertRaises(BasicSyntaxError):
            tokenize('10 PRINT "oops')

    def test_error_mentions_source_line(self):
        with self.assertRaises(BasicSyntaxError) as ctx:
            tokenize('10 CLS\n20 PRINT "€"')
        self.assertIn('line 2', str(ctx.exception))


class tests_program_tap_blocks(unittest.TestCase):

    def setUp(self):
        self.program = tokenize('10 PRINT 1')
        self.header, self.data = program_tap_blocks(self.program, 'hello')

    def test_header_block_describes_program(self):
        h = self.header.data
        self.assertEqual(0x00, self.header.flag)
        self.assertEqual(17, len(h))
        self.assertEqual(0, h[0])  # type: Program
        self.assertEqual(b'hello     ', h[1:11])
        n = len(self.program)
        self.assertEqual(bytes([n & 0xFF, n >> 8]), h[11:13])  # length
        self.assertEqual(bytes([n & 0xFF, n >> 8]), h[15:17])  # prog len

    def test_no_autorun_uses_line_32768(self):
        self.assertEqual(b'\x00\x80', self.header.data[13:15])

    def test_autorun_line(self):
        header, _ = program_tap_blocks(self.program, 'x', autorun=10)
        self.assertEqual(b'\x0a\x00', header.data[13:15])

    def test_long_name_is_truncated(self):
        header, _ = program_tap_blocks(self.program, 'averylongname')
        self.assertEqual(b'averylongn', header.data[1:11])

    def test_data_block_holds_program(self):
        self.assertEqual(0xFF, self.data.flag)
        self.assertEqual(self.program, self.data.data)

    def test_checksums_are_valid(self):
        self.assertTrue(self.header.verify_checksum())
        self.assertTrue(self.data.verify_checksum())

    def test_tape_file_can_be_built_from_blocks(self):
        tape = TapeFile.from_blocks([self.header, self.data])
        self.assertIs(self.header, tape.next_block())
        self.assertIs(self.data, tape.next_block())
        self.assertIsNone(tape.next_block())
        tape.rewind()
        self.assertIs(self.header, tape.next_block())
