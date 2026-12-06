import json
import os
from .model import FIELD_TYPES
from .parser import ParseError, join_lines, parse
from .serializer import SerializeError, serialize
from .suitejson import ShapeError, loads, from_json, to_json, same

MAX_FILE_BYTES = 8 * 1024 * 1024
class SuiteError(Exception): pass

def _shown(name): return json.dumps(name)[1:-1]

def load_cases(data, name):
    shown = _shown(name)
    if len(data) > MAX_FILE_BYTES: raise SuiteError(shown + ' is larger than 8 MiB')
    try: cases = loads(data.decode('utf-8'))
    except (UnicodeDecodeError, ShapeError): raise SuiteError(shown + ' is not valid JSON')
    if not isinstance(cases, list) or any(not isinstance(c, dict) for c in cases): raise SuiteError(shown + ' is not an array of test objects')
    return cases

def _field(case):
    field = case.get('header_type')
    if field not in FIELD_TYPES: raise SuiteError('bad header_type in case ' + json.dumps(str(case.get('name'))))
    return field

def _lines(value): return [] if value is None else [value]

def run_parse_case(case):
    field = _field(case); raw = case.get('raw')
    if not isinstance(raw, list) or any(not isinstance(x, str) for x in raw): raise SuiteError('bad raw in case ' + json.dumps(str(case.get('name'))))
    try: value = parse(join_lines(raw), field)
    except ParseError:
        return 'pass' if case.get('must_fail') else 'can_fail' if case.get('can_fail') else 'fail'
    if case.get('must_fail') or not same(to_json(value, field), case.get('expected')): return 'fail'
    try: return 'pass' if _lines(serialize(value, field)) == case.get('canonical', raw) else 'fail'
    except SerializeError: return 'fail'

def run_serialisation_case(case):
    field = _field(case)
    try: result = serialize(from_json(case.get('expected'), field), field)
    except (ShapeError, SerializeError): return 'pass' if case.get('must_fail') else 'fail'
    if case.get('must_fail'): return 'fail'
    return 'pass' if _lines(result) == case.get('canonical') else 'fail'

def run_suite(directory):
    if not os.path.isdir(directory): raise SuiteError('not a directory')
    parse_counts = {'cases': 0, 'pass': 0, 'fail': 0, 'can_fail': 0}
    ser_counts = {'cases': 0, 'pass': 0, 'fail': 0}
    failures = []
    for sub, counts, runner in (('', parse_counts, run_parse_case), ('serialisation-tests', ser_counts, run_serialisation_case)):
        folder = os.path.join(directory, sub)
        if not os.path.isdir(folder): continue
        for name in sorted(os.listdir(folder)):
            if not name.endswith('.json'): continue
            shown = sub + '/' + name if sub else name
            try:
                with open(os.path.join(folder, name), 'rb') as f: data = f.read(MAX_FILE_BYTES + 1)
            except OSError: raise SuiteError('cannot read ' + _shown(shown))
            for case in load_cases(data, shown):
                result = runner(case); counts['cases'] += 1; counts[result] += 1
                if result == 'fail': failures.append(shown + ': ' + str(case.get('name')))
    if not parse_counts['cases'] and not ser_counts['cases']: raise SuiteError('no test files found')
    return parse_counts, ser_counts, failures
