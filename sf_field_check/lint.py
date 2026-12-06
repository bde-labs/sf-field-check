import json
from typing import NamedTuple, Optional, Tuple

from .model import FIELD_TYPES, InnerList, bare_type
from .parser import TCHAR, ParseError, join_lines, parse
from .serializer import serialize
from .suitejson import ShapeError, loads, nesting_depth

ITEM_TYPES = ('integer', 'decimal', 'string', 'token', 'binary', 'boolean', 'date', 'displaystring')
FIELD_NAME_CHARS = TCHAR
MAX_SPEC_BYTES = 65536
MAX_SPEC_DEPTH = 8
MAX_SPEC_FIELDS = 256
MAX_HEADERS_BYTES = 1048576

class SpecError(Exception):
    pass

class FieldSpec(NamedTuple):
    field_type: str
    items: Optional[Tuple[str, ...]]

class Finding(NamedTuple):
    severity: str
    field: str
    code: str
    message: str

def load_spec(text):
    if len(text.encode('utf-8', 'surrogatepass')) > MAX_SPEC_BYTES:
        raise SpecError('spec is larger than 65536 bytes')
    if nesting_depth(text) > MAX_SPEC_DEPTH:
        raise SpecError('spec is nested too deeply')
    try:
        obj = loads(text)
    except ShapeError as exc:
        raise SpecError(str(exc))
    if not isinstance(obj, dict) or not obj:
        raise SpecError('spec must be a non-empty JSON object')
    if len(obj) > MAX_SPEC_FIELDS:
        raise SpecError('spec has more than 256 fields')
    result = {}
    for name, value in obj.items():
        shown = json.dumps(name)
        if not name or any(c not in FIELD_NAME_CHARS for c in name):
            raise SpecError('invalid field name ' + shown)
        key = name.lower()
        if key in result:
            raise SpecError('field %s is repeated (names ignore case)' % shown)
        if not isinstance(value, dict):
            raise SpecError('field %s must be an object' % shown)
        extra = sorted(set(value) - {'type', 'items'})
        if extra:
            raise SpecError('field %s has unknown member %s' % (shown, json.dumps(extra[0])))
        kind = value.get('type')
        if kind not in FIELD_TYPES:
            raise SpecError('field %s needs type item, list or dictionary' % shown)
        items = value.get('items')
        if 'items' in value:
            if (not isinstance(items, list) or not items or
                    any(not isinstance(item, str) or item not in ITEM_TYPES for item in items) or
                    len(set(items)) != len(items)):
                raise SpecError('field %s items must be unique item type names' % shown)
            items = tuple(items)
        result[key] = FieldSpec(kind, items)
    return result

def read_headers(text):
    fields = {}
    findings = []
    for number, line in enumerate(text.split('\n'), 1):
        if line.endswith('\r'):
            line = line[:-1]
        if not line or line.startswith('#'):
            continue
        if line[0] in ' \t':
            findings.append(Finding('error', '-', 'OBS_FOLD', 'line %d starts with whitespace (obsolete line folding)' % number))
            continue
        name, separator, value = line.partition(':')
        if not separator or not name or any(c not in FIELD_NAME_CHARS for c in name):
            findings.append(Finding('error', '-', 'BAD_LINE', "line %d is not 'Name: value'" % number))
            continue
        fields.setdefault(name.lower(), []).append(value.strip(' \t'))
    return list(fields.items()), findings

def lint_field(name, lines, spec):
    text = join_lines(lines)
    duplicates = []
    try:
        value = parse(text, spec.field_type, duplicates)
    except ParseError as exc:
        for kind in FIELD_TYPES:
            if kind == spec.field_type:
                continue
            try:
                parse(text, kind)
            except ParseError:
                continue
            return [Finding('error', name, 'WRONG_TYPE', 'expected %s, value parses as %s' % (spec.field_type, kind))]
        return [Finding('error', name, 'PARSE', str(exc))]
    findings = [Finding('warning', name, 'DUPLICATE_KEY', 'key %s repeats; the earlier value is lost' % key) for key in duplicates]
    def check(member, place):
        if isinstance(member, InnerList):
            for index, item in enumerate(member.items, 1):
                check(item, '%s item %d' % (place, index))
        else:
            kind = bare_type(member.bare)
            if kind not in spec.items:
                findings.append(Finding('error', name, 'ITEM_TYPE', '%s is %s; allowed: %s' % (place, kind, ', '.join(spec.items))))
    if spec.items:
        if spec.field_type == 'item':
            check(value, 'item')
        elif spec.field_type == 'list':
            for index, member in enumerate(value, 1):
                check(member, 'member %d' % index)
        else:
            for key, member in value:
                check(member, 'member ' + key)
    canonical = serialize(value, spec.field_type)
    if canonical is None:
        findings.append(Finding('info', name, 'NOT_CANONICAL', 'empty List or Dictionary: omit the field'))
    elif canonical != text:
        findings.append(Finding('info', name, 'NOT_CANONICAL', 'canonical form: ' + canonical))
    return findings

def lint(spec, headers_text):
    fields, findings = read_headers(headers_text)
    for name, lines in fields:
        if name not in spec:
            findings.append(Finding('info', name, 'NOT_IN_SPEC', 'field is not in the spec; skipped'))
        else:
            findings.extend(lint_field(name, lines, spec[name]))
    return findings

def counts(findings):
    return {key: sum(f.severity == severity for f in findings) for key, severity in
            (('errors', 'error'), ('warnings', 'warning'), ('infos', 'info'))}
