from typing import NamedTuple
from decimal import Decimal

class Token(NamedTuple):
    value: str

class Date(NamedTuple):
    value: int

class DisplayString(NamedTuple):
    value: str

class Item(NamedTuple):
    bare: object
    params: tuple

class InnerList(NamedTuple):
    items: tuple
    params: tuple

FIELD_TYPES = ('item', 'list', 'dictionary')

def bare_type(bare):
    for cls, name in ((bool, 'boolean'), (int, 'integer'), (Decimal, 'decimal'), (str, 'string'), (Token, 'token'), (bytes, 'binary'), (Date, 'date'), (DisplayString, 'displaystring')):
        if isinstance(bare, cls):
            return name
    raise TypeError('not a bare item')
