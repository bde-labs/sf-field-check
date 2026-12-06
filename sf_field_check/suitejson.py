import base64
import binascii
import json
from decimal import Decimal
from .model import Date, DisplayString, InnerList, Item, Token, FIELD_TYPES

MAX_DEPTH = 32
MAX_NUMBER_CHARS = 40
class ShapeError(Exception): pass
class _HookError(Exception): pass

def nesting_depth(text):
    depth = maximum = 0; string = escape = False
    for c in text:
        if string:
            if escape: escape = False
            elif c == '\\': escape = True
            elif c == '"': string = False
        elif c == '"': string = True
        elif c in '[{': depth += 1; maximum = max(maximum, depth)
        elif c in ']}': depth -= 1
    return maximum

def loads(text):
    if nesting_depth(text) > MAX_DEPTH: raise ShapeError('JSON is nested too deeply')
    def number(s, decimal=False):
        if len(s) > MAX_NUMBER_CHARS: raise _HookError('number is too long')
        v = Decimal(s) if decimal else int(s)
        if decimal and (not v.is_finite() or abs(v.adjusted()) > 40): raise _HookError('number is out of range')
        return v
    def constant(s): raise _HookError('NaN and Infinity are not allowed')
    def pairs(items):
        result = {}
        for k, v in items:
            if k in result: raise _HookError('repeated member name')
            result[k] = v
        return result
    try: return json.loads(text, parse_int=number, parse_float=lambda s: number(s, True), parse_constant=constant, object_pairs_hook=pairs)
    except _HookError as e: raise ShapeError(str(e))
    except (ValueError, RecursionError): raise ShapeError('not valid JSON')

def _bare_to(value):
    if isinstance(value, Token): return {'__type': 'token', 'value': value.value}
    if isinstance(value, Date): return {'__type': 'date', 'value': value.value}
    if isinstance(value, DisplayString): return {'__type': 'displaystring', 'value': value.value}
    if isinstance(value, bytes): return {'__type': 'binary', 'value': base64.b32encode(value).decode('ascii')}
    return value

def _member_to(m):
    value = [_member_to(i) for i in m.items] if isinstance(m, InnerList) else _bare_to(m.bare)
    return [value, [[k, _bare_to(v)] for k, v in m.params]]

def to_json(value, field_type):
    if field_type == 'item': return _member_to(value)
    if field_type == 'list': return [_member_to(m) for m in value]
    if field_type == 'dictionary': return [[k, _member_to(v)] for k, v in value]
    raise ValueError('unknown field type')

def _bare_from(v):
    if type(v) in (bool, int, str, Decimal): return v
    if isinstance(v, dict) and set(v) == {'__type', 'value'}:
        kind, value = v['__type'], v['value']
        if kind == 'token' and isinstance(value, str): return Token(value)
        if kind == 'displaystring' and isinstance(value, str): return DisplayString(value)
        if kind == 'date' and type(value) is int: return Date(value)
        if kind == 'binary' and isinstance(value, str):
            try: return base64.b32decode(value)
            except (binascii.Error, ValueError): raise ShapeError('binary value is not base32')
    raise ShapeError('unknown bare item')

def _params(v):
    if not isinstance(v, list): raise ShapeError('parameters must be an array')
    result = []
    for pair in v:
        if not isinstance(pair, list) or len(pair) != 2 or not isinstance(pair[0], str): raise ShapeError('parameter must be [name, value]')
        result.append((pair[0], _bare_from(pair[1])))
    return tuple(result)

def _member(v, nested=False):
    if not isinstance(v, list) or len(v) != 2: raise ShapeError('member must be [value, parameters]')
    params = _params(v[1])
    if isinstance(v[0], list):
        if nested: raise ShapeError('inner lists cannot nest')
        return InnerList(tuple(_member(x, True) for x in v[0]), params)
    return Item(_bare_from(v[0]), params)

def from_json(obj, field_type):
    if field_type == 'item': return _member(obj)
    if field_type not in FIELD_TYPES: raise ValueError('unknown field type')
    if not isinstance(obj, list): raise ShapeError('expected an array')
    if field_type == 'list': return [_member(x) for x in obj]
    result = []
    for pair in obj:
        if not isinstance(pair, list) or len(pair) != 2 or not isinstance(pair[0], str): raise ShapeError('dictionary member must be [name, value]')
        result.append((pair[0], _member(pair[1])))
    return result

def same(a, b):
    if type(a) is not type(b): return False
    if isinstance(a, list): return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
    if isinstance(a, dict): return a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
    return a == b

def dumps(obj):
    if isinstance(obj, Decimal): return format(obj, 'f')
    if isinstance(obj, list): return '[' + ', '.join(dumps(x) for x in obj) + ']'
    if isinstance(obj, dict): return '{' + ', '.join(json.dumps(k) + ': ' + dumps(v) for k, v in obj.items()) + '}'
    return json.dumps(obj)
