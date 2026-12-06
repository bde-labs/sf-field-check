# sf-field-check

Check that an HTTP header written in RFC 9651 Structured Fields syntax is valid, see what it means, and get its one canonical spelling, offline.

[![Checks](https://github.com/bde-labs/sf-field-check/actions/workflows/checks.yml/badge.svg)](https://github.com/bde-labs/sf-field-check/actions/workflows/checks.yml)
![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue)
![Zero dependencies](https://img.shields.io/badge/dependencies-0-brightgreen)
![License: MIT](https://img.shields.io/badge/license-MIT-green)

Many new HTTP headers (`Priority`, `Cache-Status`, `Content-Digest`, `Signature-Input` and others) use Structured Fields. Hand-written parsers often get the corners wrong: 16-digit integers, uppercase percent escapes in Display Strings, repeated Dictionary keys, and decimal rounding. `sf-field-check` is a small, standard-library-only reference that passes every case of the HTTP Working Group test suite.

## Quickstart (30 seconds)

```bash
# Run without installing
uvx --from git+https://github.com/bde-labs/sf-field-check sf-field-check canon --type dictionary 'a=1,b=2,a=3'

# Or install the command
pipx install git+https://github.com/bde-labs/sf-field-check
sf-field-check parse --type list 'text/html;q=0.9, "two words"'

# Or run from a checkout, no install
python3 -B -m sf_field_check lint samples/fields.json samples/failing.txt
```

## Example

`samples/fields.json` says which top-level type each field has and which item types it may hold. `samples/failing.txt` holds made-up header lines.

```console
$ python3 -B -m sf_field_check lint samples/fields.json samples/failing.txt
error - BAD_LINE: line 7 is not 'Name: value'
warning priority DUPLICATE_KEY: key u repeats; the earlier value is lost
info priority NOT_CANONICAL: canonical form: u=5, i
error example-list ITEM_TYPE: member 1 is decimal; allowed: token, string
info example-list NOT_CANONICAL: canonical form: 1.5, "ok"
error example-date WRONG_TYPE: expected item, value parses as list
error example-when PARSE: date must be an integer at offset 0
info x-unlisted NOT_IN_SPEC: field is not in the spec; skipped
summary: 4 errors, 1 warnings, 3 infos
```

The same command on `samples/clean.txt` prints `summary: 0 errors, 0 warnings, 0 infos` and exits 0.

```console
$ python3 -B -m sf_field_check parse --type dictionary 'a=1, b;foo=9, c=3'
[["a", [1, []]], ["b", [true, [["foo", 9]]]], ["c", [3, []]]]
$ python3 -B -m sf_field_check canon --type item --from-json '[0.5015, []]'
0.502
$ python3 -B -m sf_field_check canon --type item 1234567890123456
error: integer has more than 15 digits at offset 0
```

## Commands

| Command | What it does |
|---|---|
| `parse --type {item,list,dictionary} TEXT...` | Parses the value and prints it as JSON in the test-suite shape. Several `TEXT` arguments are joined with `, `, like several header lines. |
| `canon --type T TEXT...` | Prints the canonical serialization. An empty List or Dictionary prints an empty line: omit the field. |
| `canon --type T --from-json JSON` | Serializes one value given in the test-suite JSON shape. Use it to see decimal rounding. |
| `lint SPEC.json HEADERS.txt` | Checks saved `Name: value` lines against a field spec. |
| `suite [DIR]` | Runs a local copy of the HTTP WG test suite. Without `DIR` it prints `suite not present, skipped`. |

Every command takes `--json` for one line of JSON output. Put `--` before a value that starts with `-` and is not a plain number, for example `parse --type item -- '-1;a=1'`. Exit codes: `0` no errors, `1` any error, `2` usage error or unreadable input.

The field spec is a JSON object. Each key is a field name (case is ignored). Each value has `type` (`item`, `list` or `dictionary`) and, optionally, `items`: the allowed item types (`integer`, `decimal`, `string`, `token`, `binary`, `boolean`, `date`, `displaystring`). Item types inside parameters are not checked.

## What it checks

- All eight item types, including Date (`@1659578233`) and Display String (`%"f%c3%bc"`, lowercase escapes only). RFC 9651 Erratum 8869 adds Display String to the list of item types.
- Integer and Decimal limits: 15 digits, and 12 integer plus 3 fraction digits.
- Decimals are read as the digits written, never as binary floats. Serialization rounds half to even on those digits: `0.5015` becomes `0.502`, not `0.501`.
- Lists, Inner Lists, Dictionaries and Parameters. A repeated key keeps its first position and takes the last value.
- Parsers must support Dictionaries with 1024 members and 64-character keys. This one does.
- Errors give a character offset into the value.

## Test suite

```console
$ git clone https://github.com/httpwg/structured-field-tests
$ python3 -B -m sf_field_check suite structured-field-tests
parse: 1607 cases, 1607 passed, 0 failed, 0 can_fail
serialisation: 555 cases, 555 passed, 0 failed
```

These counts are for suite commit `d2631437`: 1607 parse cases (873 `must_fail`, 8 `can_fail`) and 555 serialisation cases (543 `must_fail`). `bash check` does not need the suite. Set `SF_SUITE_DIR` to a local copy to run it as well.

## Scope and non-goals

- It checks syntax and the canonical form only. It does not know what any specific header means.
- It does not verify signatures or digests, and it does not handle HTTP/2 or HTTP/3 field encoding.
- It makes no network calls. Header files must be ASCII.

## Contributing

Issues, new fixtures and pull requests are welcome. If you find a value that this tool and another parser disagree on, please open an issue with the value and the type. Run `bash check` before you send a change.
