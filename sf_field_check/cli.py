import argparse
import json
import re
import sys

from .lint import MAX_HEADERS_BYTES, MAX_SPEC_BYTES, SpecError, counts, lint, load_spec
from .model import FIELD_TYPES
from .parser import ParseError, join_lines, parse
from .serializer import SerializeError, serialize
from .suite import SuiteError, run_suite
from .suitejson import ShapeError, dumps, from_json, loads, to_json

class UsageError(Exception):
    pass

_PLAIN_NUMBER_RE = re.compile(r'-(?:[0-9]+|[0-9]*\.[0-9]+)\Z', re.ASCII)

def check_dash_values(raw_argv, command, text_args):
    """Return the first dash-prefixed value passed before '--' that is not a plain number or bare '-'."""
    sub_idx = raw_argv.index(command)
    sub_tokens = raw_argv[sub_idx + 1:]
    post_count = len(sub_tokens) - sub_tokens.index('--') - 1 if '--' in sub_tokens else 0
    pre_count = max(0, len(text_args) - post_count)
    for token in text_args[:pre_count]:
        if token.startswith('-') and len(token) > 1 and _PLAIN_NUMBER_RE.fullmatch(token) is None:
            return token
    return None

def decode_input(data, what, limit, ascii_only):
    if len(data) > limit:
        raise UsageError('%s is larger than %d bytes' % (what, limit))
    try:
        return data.decode('ascii' if ascii_only else 'utf-8')
    except UnicodeDecodeError:
        raise UsageError('%s is not %s' % (what, 'ASCII' if ascii_only else 'UTF-8'))

def read_file(path, what, limit, ascii_only):
    try:
        with open(path, 'rb') as source:
            data = source.read(limit + 1)
    except OSError:
        raise UsageError('cannot read ' + what)
    return decode_input(data, what, limit, ascii_only)

def output_error(exc, as_json):
    if as_json:
        result = {'ok': False, 'error': exc.message if isinstance(exc, ParseError) else str(exc)}
        if isinstance(exc, ParseError):
            result['offset'] = exc.offset
        print(json.dumps(result, ensure_ascii=True))
    else:
        print('error: ' + str(exc))
    return 1

def command_value(args):
    if args.command == 'canon' and args.from_json:
        if len(args.text) != 1:
            raise UsageError('--from-json takes exactly one JSON argument')
        if len(args.text[0]) > 65536:
            raise UsageError('JSON argument is longer than 65536 characters')
        try:
            canonical = serialize(from_json(loads(args.text[0]), args.type), args.type)
        except (ShapeError, SerializeError) as exc:
            return output_error(exc, args.json)
    else:
        try:
            value = parse(join_lines(args.text), args.type)
        except ParseError as exc:
            return output_error(exc, args.json)
        if args.command == 'parse':
            rendered = dumps(to_json(value, args.type))
            if args.json:
                print('{"ok": true, "type": ' + json.dumps(args.type) + ', "value": ' + rendered + '}')
            else:
                print(rendered)
            return 0
        canonical = serialize(value, args.type)
    if args.json:
        print(json.dumps({'ok': True, 'canonical': canonical}, ensure_ascii=True))
    else:
        print(canonical if canonical is not None else '')
    return 0

def command_lint(args):
    spec_text = read_file(args.spec, 'spec file', MAX_SPEC_BYTES, False)
    try:
        spec = load_spec(spec_text)
    except SpecError as exc:
        raise UsageError('spec: ' + str(exc))
    headers = read_file(args.headers, 'headers file', MAX_HEADERS_BYTES, True)
    findings = lint(spec, headers)
    totals = counts(findings)
    if args.json:
        result = {'findings': [f._asdict() for f in findings]}
        result.update(totals)
        print(json.dumps(result, ensure_ascii=True))
    else:
        for finding in findings:
            print('%s %s %s: %s' % finding)
        print('summary: %(errors)d errors, %(warnings)d warnings, %(infos)d infos' % totals)
    return 1 if totals['errors'] else 0

def command_suite(args):
    if args.directory is None:
        print(json.dumps({'skipped': True}) if args.json else 'suite not present, skipped')
        return 0
    try:
        parsed, serialised, failures = run_suite(args.directory)
    except SuiteError as exc:
        raise UsageError('suite: ' + str(exc))
    if args.json:
        print(json.dumps({'parse': parsed, 'serialisation': serialised, 'failures': failures}, ensure_ascii=True))
    else:
        for failure in failures:
            print('FAIL ' + json.dumps(failure, ensure_ascii=True)[1:-1])
        print('parse: %(cases)d cases, %(pass)d passed, %(fail)d failed, %(can_fail)d can_fail' % parsed)
        print('serialisation: %(cases)d cases, %(pass)d passed, %(fail)d failed' % serialised)
    return 1 if failures else 0

def main(argv=None):
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(prog='sf-field-check')
    sub = parser.add_subparsers(dest='command', required=True)
    value_parsers = {}
    for name in ('parse', 'canon'):
        cmd = sub.add_parser(name)
        cmd.add_argument('--type', required=True, choices=FIELD_TYPES)
        cmd.add_argument('--json', action='store_true')
        if name == 'canon':
            cmd.add_argument('--from-json', action='store_true')
        cmd.add_argument('text', nargs='+')
        value_parsers[name] = cmd
    cmd = sub.add_parser('lint')
    cmd.add_argument('--json', action='store_true')
    cmd.add_argument('spec')
    cmd.add_argument('headers')
    cmd = sub.add_parser('suite')
    cmd.add_argument('--json', action='store_true')
    cmd.add_argument('directory', nargs='?')
    args = parser.parse_args(raw_argv)
    if args.command in value_parsers:
        bad = check_dash_values(raw_argv, args.command, args.text)
        if bad is not None:
            value_parsers[args.command].error("use '--' before value starting with '-': " + bad)
    try:
        if args.command in ('parse', 'canon'):
            return command_value(args)
        if args.command == 'lint':
            return command_lint(args)
        return command_suite(args)
    except UsageError as exc:
        print('error: ' + str(exc), file=sys.stderr)
        return 2

if __name__ == '__main__':
    sys.exit(main())
