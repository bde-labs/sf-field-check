import base64
import binascii
from decimal import Decimal
from .model import Date, DisplayString, InnerList, Item, Token, FIELD_TYPES

DIGITS = '0123456789'
LCALPHA = 'abcdefghijklmnopqrstuvwxyz'
ALPHA = LCALPHA + 'ABCDEFGHIJKLMNOPQRSTUVWXYZ'
KEY_CHARS = LCALPHA + DIGITS + '_-.*'
TCHAR = "!#$%&'*+-.^_|~`" + DIGITS + ALPHA
TOKEN_CHARS = TCHAR + ':/'
BASE64_CHARS = ALPHA + DIGITS + '+/='
HEX_LOWER = '0123456789abcdef'

class ParseError(Exception):
    def __init__(self, message, offset):
        self.message, self.offset = message, offset
        super().__init__('%s at offset %d' % (message, offset))

def join_lines(lines):
    return ', '.join(lines)

class Parser:
    def __init__(self, text):
        self.text, self.i = text, 0
    def peek(self):
        return self.text[self.i:self.i+1]
    def fail(self, message, offset=None):
        raise ParseError(message, self.i if offset is None else offset)
    def skip(self, chars):
        while self.peek() and self.peek() in chars:
            self.i += 1
    def key(self):
        if not self.peek() or self.peek() not in LCALPHA + '*':
            self.fail("key must start with a lowercase letter or '*'")
        start = self.i
        self.i += 1
        self.skip(KEY_CHARS)
        return self.text[start:self.i]
    def number(self):
        start = self.i
        if self.peek() == '-': self.i += 1
        begin = self.i
        if not self.peek() or self.peek() not in DIGITS: self.fail('expected a digit')
        while self.peek() and self.peek() in DIGITS:
            self.i += 1
            if self.i - begin > 15: self.fail('integer has more than 15 digits', start)
        if self.peek() != '.': return int(self.text[start:self.i])
        if self.i - begin > 12: self.fail('decimal has more than 12 integer digits', start)
        self.i += 1
        fraction = self.i
        while self.peek() and self.peek() in DIGITS:
            self.i += 1
            if self.i - begin > 16: self.fail('decimal is too long', start)
            if self.i - fraction > 3: self.fail('decimal has more than 3 fraction digits', start)
        if self.i == fraction: self.fail("decimal ends with '.'", start)
        value = Decimal(self.text[start:self.i])
        return abs(value) if value.is_zero() else value
    def bare(self):
        c = self.peek()
        if not c: self.fail('expected an item')
        if c in DIGITS + '-': return self.number()
        if c == '@':
            start = self.i; self.i += 1
            value = self.number()
            if isinstance(value, Decimal): self.fail('date must be an integer', start)
            return Date(value)
        if c == '?':
            self.i += 1
            if self.peek() not in ('0', '1'): self.fail('boolean must be ?0 or ?1')
            value = self.peek() == '1'; self.i += 1; return value
        if c == '"':
            start = self.i; self.i += 1; out = ''
            while True:
                c = self.peek()
                if not c: self.fail('string not closed', start)
                if c == '"': self.i += 1; return out
                if c == '\\':
                    self.i += 1; c = self.peek()
                    if not c: self.fail('string not closed', start)
                    if c not in '\\"': self.fail('invalid escape in string')
                if not 32 <= ord(c) <= 126: self.fail('invalid character in string')
                out += c; self.i += 1
        if c == ':':
            start = self.i; self.i += 1; begin = self.i
            while self.peek() and self.peek() != ':':
                if self.peek() not in BASE64_CHARS: self.fail('invalid character in byte sequence')
                self.i += 1
            if not self.peek(): self.fail('byte sequence not closed', start)
            body = self.text[begin:self.i]; self.i += 1
            stripped = body.rstrip('=')
            if '=' in stripped or len(body)-len(stripped)>2 or len(stripped)%4 == 1: self.fail('invalid base64 in byte sequence', start)
            try: return base64.b64decode(stripped + '=' * (-len(stripped)%4), validate=True)
            except (binascii.Error, ValueError): self.fail('invalid base64 in byte sequence', start)
        if c == '%':
            start = self.i; self.i += 1
            if self.peek() != '"': self.fail('display string must start with %"', start)
            self.i += 1; out = bytearray()
            while True:
                c = self.peek()
                if not c: self.fail('display string not closed', start)
                if c == '"':
                    self.i += 1
                    try: return DisplayString(out.decode('utf-8'))
                    except UnicodeDecodeError: self.fail('display string is not valid UTF-8', start)
                if c == '%':
                    digits = self.text[self.i+1:self.i+3]
                    if len(digits) != 2 or any(x not in HEX_LOWER for x in digits): self.fail('invalid percent escape in display string')
                    out.append(int(digits, 16)); self.i += 3; continue
                if not 32 <= ord(c) <= 126: self.fail('invalid character in display string')
                out.append(ord(c)); self.i += 1
        if c in ALPHA + '*':
            start = self.i; self.i += 1; self.skip(TOKEN_CHARS)
            return Token(self.text[start:self.i])
        self.fail('unexpected character')
    def params(self):
        result = {}
        while self.peek() == ';':
            self.i += 1; self.skip(' '); key = self.key(); value = True
            if self.peek() == '=': self.i += 1; value = self.bare()
            result[key] = value
        return tuple(result.items())
    def item(self):
        return Item(self.bare(), self.params())
    def member(self):
        if self.peek() != '(': return self.item()
        self.i += 1; items = []
        while True:
            self.skip(' ')
            if not self.peek(): self.fail('inner list not closed')
            if self.peek() == ')':
                self.i += 1; return InnerList(tuple(items), self.params())
            items.append(self.item())
            if not self.peek(): self.fail('inner list not closed')
            if self.peek() not in ' )': self.fail("expected ' ' or ')' in inner list")
    def collection(self, dictionary, duplicates):
        result = {} if dictionary else []
        while self.peek():
            if dictionary:
                key = self.key()
                if self.peek() == '=': self.i += 1; value = self.member()
                else: value = Item(True, self.params())
                if key in result and duplicates is not None: duplicates.append(key)
                result[key] = value
            else: result.append(self.member())
            self.skip(' \t')
            if not self.peek(): break
            kind = 'dictionary' if dictionary else 'list'
            if self.peek() != ',': self.fail("expected ',' between %s members" % kind)
            self.i += 1; self.skip(' \t')
            if not self.peek(): self.fail("trailing ',' in %s" % kind)
        return list(result.items()) if dictionary else result

def parse(text, field_type, duplicates=None):
    if field_type not in FIELD_TYPES: raise ValueError('unknown field type')
    for i, c in enumerate(text):
        if c != '\t' and not 32 <= ord(c) <= 126: raise ParseError('non-ASCII or control character', i)
    p = Parser(text); p.skip(' ')
    value = p.item() if field_type == 'item' else p.collection(field_type == 'dictionary', duplicates)
    p.skip(' ')
    if p.peek(): p.fail('unexpected text after the value')
    return value
