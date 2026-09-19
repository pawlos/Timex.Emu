# Sinclair BASIC tokenizer: plain-text .bas listing -> tokenized program,
# packaged as the two .tap blocks (header + data) that LOAD "" expects.
#
# Stored line format:
#   line number (2 bytes, big-endian), length (2 bytes, little-endian),
#   tokenized body, 0x0D
# Keywords become one byte (0xA5..0xFF; 0xA3/0xA4 on 128K). Every number
# literal keeps its text and is followed by 0x0E + its 5-byte value.

import math
import os
import re

from tape import TapeBlock, TapeFile

KEYWORDS_48K = [
    'RND', 'INKEY$', 'PI', 'FN', 'POINT', 'SCREEN$', 'ATTR', 'AT', 'TAB',
    'VAL$', 'CODE', 'VAL', 'LEN', 'SIN', 'COS', 'TAN', 'ASN', 'ACS', 'ATN',
    'LN', 'EXP', 'INT', 'SQR', 'SGN', 'ABS', 'PEEK', 'IN', 'USR', 'STR$',
    'CHR$', 'NOT', 'BIN', 'OR', 'AND', '<=', '>=', '<>', 'LINE', 'THEN',
    'TO', 'STEP', 'DEF FN', 'CAT', 'FORMAT', 'MOVE', 'ERASE', 'OPEN #',
    'CLOSE #', 'MERGE', 'VERIFY', 'BEEP', 'CIRCLE', 'INK', 'PAPER', 'FLASH',
    'BRIGHT', 'INVERSE', 'OVER', 'OUT', 'LPRINT', 'LLIST', 'STOP', 'READ',
    'DATA', 'RESTORE', 'NEW', 'BORDER', 'CONTINUE', 'DIM', 'REM', 'FOR',
    'GO TO', 'GO SUB', 'INPUT', 'LOAD', 'LIST', 'LET', 'PAUSE', 'NEXT',
    'POKE', 'PRINT', 'PLOT', 'RUN', 'SAVE', 'RANDOMIZE', 'IF', 'CLS', 'DRAW',
    'CLEAR', 'RETURN', 'COPY',
]
FIRST_48K_TOKEN = 0xA5
KEYWORDS_128K = ['SPECTRUM', 'PLAY']  # 0xA3, 0xA4

TOKEN_REM = 0xEA
TOKEN_BIN = 0xC4
TOKEN_DEF_FN = 0xCE

NUMBER_MARKER = 0x0E
NO_AUTORUN = 0x8000

# Characters outside ASCII that exist in the Spectrum character set.
CHAR_MAP = {'£': 0x60, '©': 0x7F, '\t': 0x20}

_NUMBER_RE = re.compile(r'(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?')
_BINARY_RE = re.compile(r'\s*([01]+)')
_DEF_FN_RE = re.compile(r'\s*([A-Za-z]\$?)\s*\(([^)]*)\)')
_PARAM_RE = re.compile(r'\s*([A-Za-z]\$?)\s*$')
_LINE_RE = re.compile(r'\s*(\d+)\s*(.*)$')


class BasicSyntaxError(Exception):
    pass


def _keyword_table(tokens_128):
    table = [(kw, FIRST_48K_TOKEN + i) for i, kw in enumerate(KEYWORDS_48K)]
    if tokens_128:
        table += [(kw, 0xA3 + i) for i, kw in enumerate(KEYWORDS_128K)]
    # Longest first so INKEY$ wins over INK and INPUT over IN.
    table.sort(key=lambda entry: -len(entry[0]))
    compiled = []
    for kw, token in table:
        # Multi-word keywords accept any spacing: GOTO, GO TO, OPEN#...
        pattern = r'\s*'.join(re.escape(part) for part in kw.split(' '))
        if kw[-1].isalpha():
            pattern += r'(?![A-Za-z])'
        compiled.append((re.compile(pattern, re.IGNORECASE), token))
    return compiled


def encode_number(value):
    """5-byte Sinclair BASIC representation of a non-negative number."""
    if value == int(value) and 0 <= value <= 0xFFFF:
        n = int(value)
        return bytes([0x00, 0x00, n & 0xFF, n >> 8, 0x00])
    mantissa, exponent = math.frexp(value)  # value = mantissa * 2**exponent
    m = round(mantissa * (1 << 32))
    if m == 1 << 32:
        m >>= 1
        exponent += 1
    if not -127 <= exponent <= 127:
        raise BasicSyntaxError("number out of range: {}".format(value))
    m &= 0x7FFFFFFF  # the implicit leading 1 is replaced by the sign bit
    return bytes([exponent + 128]) + m.to_bytes(4, 'big')


def _hidden_number(value):
    return bytes([NUMBER_MARKER]) + encode_number(value)


def _char_byte(ch):
    if ch in CHAR_MAP:
        return CHAR_MAP[ch]
    code = ord(ch)
    if 0x20 <= code <= 0x7E:
        return code
    raise BasicSyntaxError("character {!r} has no Spectrum equivalent".format(ch))


def _tokenize_body(text, keywords):
    out = bytearray()
    i = 0
    n = len(text)

    def drop_trailing_spaces():
        while out and out[-1] == 0x20:
            out.pop()

    def skip_spaces(pos):
        while pos < n and text[pos] in ' \t':
            pos += 1
        return pos

    while i < n:
        ch = text[i]

        if ch == '"':
            end = i + 1
            while True:
                end = text.find('"', end)
                if end < 0:
                    raise BasicSyntaxError("unterminated string")
                if text.startswith('""', end):
                    end += 2  # doubled quote is a literal quote
                    continue
                break
            out.extend(_char_byte(c) for c in text[i:end + 1])
            i = end + 1
            continue

        if ch.isdigit() or (ch == '.' and i + 1 < n and text[i + 1].isdigit()):
            m = _NUMBER_RE.match(text, i)
            literal = m.group(0)
            out.extend(literal.encode('ascii'))
            out.extend(_hidden_number(float(literal)))
            i = m.end()
            continue

        for pattern, token in keywords:
            m = pattern.match(text, i)
            if m:
                break
        else:
            m = None

        if m:
            drop_trailing_spaces()
            out.append(token)
            i = skip_spaces(m.end())
            if token == TOKEN_REM:
                out.extend(_char_byte(c) for c in text[i:])
                break
            if token == TOKEN_BIN:
                b = _BINARY_RE.match(text, i)
                if b:
                    out.extend(b.group(1).encode('ascii'))
                    out.extend(_hidden_number(int(b.group(1), 2)))
                    i = b.end()
            elif token == TOKEN_DEF_FN:
                i = _def_fn_signature(text, i, out)
            continue

        if ch.isalpha():
            # Variable name: letters and digits, never split into keywords.
            end = i
            while end < n and text[end].isalnum():
                end += 1
            out.extend(_char_byte(c) for c in text[i:end])
            i = end
            continue

        out.append(_char_byte(ch))
        i += 1

    return bytes(out)


def _def_fn_signature(text, i, out):
    """DEF FN f(x,y$): the ROM reserves 0x0E + 5 bytes after each
    parameter to hold its value while the function is evaluated."""
    m = _DEF_FN_RE.match(text, i)
    if not m:
        return i
    params = m.group(2).split(',') if m.group(2).strip() else []
    names = [_PARAM_RE.match(p) for p in params]
    if not all(names):
        return i
    out.extend(m.group(1).encode('ascii'))
    out.append(ord('('))
    for idx, name in enumerate(names):
        if idx:
            out.append(ord(','))
        out.extend(name.group(1).encode('ascii'))
        out.append(NUMBER_MARKER)
        out.extend(bytes(5))
    out.append(ord(')'))
    return m.end()


def tokenize(source, tokens_128=False):
    """Turn a plain-text listing into the bytes of a BASIC program area."""
    keywords = _keyword_table(tokens_128)
    lines = {}
    for src_no, raw in enumerate(source.splitlines(), start=1):
        if not raw.strip():
            continue
        try:
            m = _LINE_RE.match(raw.rstrip())
            if not m:
                raise BasicSyntaxError("missing line number")
            number = int(m.group(1))
            if number > 9999:
                raise BasicSyntaxError(
                    "line number {} above 9999".format(number))
            if number in lines:
                raise BasicSyntaxError(
                    "duplicate line number {}".format(number))
            if not m.group(2):
                raise BasicSyntaxError("line {} is empty".format(number))
            lines[number] = _tokenize_body(m.group(2), keywords) + b'\x0d'
        except BasicSyntaxError as e:
            raise BasicSyntaxError("line {}: {}".format(src_no, e)) from None

    program = bytearray()
    for number in sorted(lines):
        body = lines[number]
        program += bytes([number >> 8, number & 0xFF,
                          len(body) & 0xFF, len(body) >> 8])
        program += body
    return bytes(program)


def _block(flag, data):
    checksum = flag
    for b in data:
        checksum ^= b
    return TapeBlock(flag, bytes(data), checksum)


def program_tap_blocks(program, name, autorun=None):
    """Header + data blocks for a BASIC program, as SAVE "name" writes them."""
    length = len(program)
    start = NO_AUTORUN if autorun is None else autorun
    header = bytearray([0x00])  # type 0 = Program
    header += name.encode('ascii', 'replace')[:10].ljust(10, b' ')
    header += bytes([length & 0xFF, length >> 8,
                     start & 0xFF, start >> 8,
                     length & 0xFF, length >> 8])  # no variables area
    return _block(0x00, header), _block(0xFF, program)


def bas_tape(filename, autorun=None, tokens_128=False):
    """Load a .bas file and return a TapeFile ready for LOAD ""."""
    with open(filename, encoding='utf-8') as f:
        source = f.read()
    program = tokenize(source, tokens_128=tokens_128)
    name = os.path.splitext(os.path.basename(filename))[0]
    blocks = program_tap_blocks(program, name, autorun)
    print("[+] BASIC: {} -> {} bytes{}".format(
        filename, len(program),
        "" if autorun is None else ", autorun at line {}".format(autorun)))
    return TapeFile.from_blocks(blocks)
