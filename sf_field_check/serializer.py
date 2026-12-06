import base64
from decimal import Decimal, ROUND_HALF_EVEN, localcontext
from .model import Date, DisplayString, InnerList, Item, Token, FIELD_TYPES
from .parser import ALPHA, LCALPHA, KEY_CHARS, TOKEN_CHARS

class SerializeError(Exception): pass
MAX_INTEGER = 999_999_999_999_999
DECIMAL_LIMIT = Decimal(10) ** 12

def serialize_key(key):
    if not isinstance(key, str) or not key: raise SerializeError('key must be a non-empty string')
    if key[0] not in LCALPHA + '*' or any(c not in KEY_CHARS for c in key): raise SerializeError('invalid character in key')
    return key

def serialize_integer(n):
    if abs(n) > MAX_INTEGER: raise SerializeError('integer out of range')
    return str(n)

def serialize_decimal(d):
    if not d.is_finite() or abs(d) >= DECIMAL_LIMIT: raise SerializeError('decimal out of range')
    with localcontext() as ctx:
        ctx.prec = max(32, len(d.as_tuple().digits) + 4)
        r = d.quantize(Decimal('0.001'), rounding=ROUND_HALF_EVEN)
    if abs(r) >= DECIMAL_LIMIT: raise SerializeError('decimal has more than 12 integer digits after rounding')
    s = format(abs(r), 'f').rstrip('0')
    if s.endswith('.'): s += '0'
    return ('-' if r < 0 else '') + s

def serialize_bare(value):
    if isinstance(value, bool): return '?1' if value else '?0'
    if isinstance(value, int): return serialize_integer(value)
    if isinstance(value, Decimal): return serialize_decimal(value)
    if isinstance(value, str):
        if any(not 32 <= ord(c) <= 126 for c in value): raise SerializeError('invalid character in string')
        return '"' + value.replace('\\', '\\\\').replace('"', '\\"') + '"'
    if isinstance(value, Token):
        s = value.value
        if not s or s[0] not in ALPHA + '*': raise SerializeError("token must start with a letter or '*'")
        if any(c not in TOKEN_CHARS for c in s): raise SerializeError('invalid character in token')
        return s
    if isinstance(value, bytes): return ':' + base64.b64encode(value).decode('ascii') + ':'
    if isinstance(value, Date): return '@' + serialize_integer(value.value)
    if isinstance(value, DisplayString):
        try: data = value.value.encode('utf-8')
        except UnicodeEncodeError: raise SerializeError('display string is not valid Unicode')
        return '%"' + ''.join(chr(c) if 32 <= c <= 126 and c not in (34, 37) else '%%%02x' % c for c in data) + '"'
    raise SerializeError('not a bare item')

def serialize_params(params):
    return ''.join(';' + serialize_key(k) + ('' if v is True else '=' + serialize_bare(v)) for k, v in params)

def serialize_item(item):
    return serialize_bare(item.bare) + serialize_params(item.params)

def serialize_member(member):
    if isinstance(member, Item): return serialize_item(member)
    if isinstance(member, InnerList): return '(' + ' '.join(serialize_item(i) for i in member.items) + ')' + serialize_params(member.params)
    raise SerializeError('a member must be an item or an inner list')

def serialize(value, field_type):
    if field_type not in FIELD_TYPES: raise ValueError('unknown field type')
    if field_type == 'item':
        if not isinstance(value, Item): raise SerializeError('an item field needs an item')
        return serialize_item(value)
    if not value: return None
    if field_type == 'list': return ', '.join(serialize_member(m) for m in value)
    return ', '.join(serialize_key(k) + (serialize_params(v.params) if isinstance(v, Item) and v.bare is True else '=' + serialize_member(v)) for k, v in value)
