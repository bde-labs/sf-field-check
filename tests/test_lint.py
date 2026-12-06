"""Tests for the field spec loader and the header linter."""

import unittest

from sf_field_check.lint import (
    MAX_HEADERS_BYTES,
    MAX_SPEC_BYTES,
    MAX_SPEC_DEPTH,
    MAX_SPEC_FIELDS,
    FieldSpec,
    Finding,
    SpecError,
    counts,
    lint,
    load_spec,
    read_headers,
)

SPEC = load_spec('{"Priority": {"type": "dictionary", "items": ["integer", "boolean"]},'
                 ' "Example-List": {"type": "list", "items": ["token"]},'
                 ' "Example-Item": {"type": "item"}}')


class LoadSpecTests(unittest.TestCase):
    def test_limits(self):
        self.assertEqual((MAX_SPEC_BYTES, MAX_SPEC_DEPTH, MAX_SPEC_FIELDS), (65536, 8, 256))
        self.assertEqual(MAX_HEADERS_BYTES, 1048576)

    def test_valid_spec(self):
        self.assertEqual(SPEC, {
            "priority": FieldSpec("dictionary", ("integer", "boolean")),
            "example-list": FieldSpec("list", ("token",)),
            "example-item": FieldSpec("item", None),
        })

    def test_spec_errors(self):
        cases = [
            ("[]", "spec must be a non-empty JSON object"),
            ("{}", "spec must be a non-empty JSON object"),
            ("{", "not valid JSON"),
            ('{"a": {"type": "item"}, "a": {"type": "item"}}', "repeated member name"),
            ('{"a": {"type": "item", "x": NaN}}', "NaN and Infinity are not allowed"),
            ('{"a": {"type": "item", "x": 1e999}}', "number is out of range"),
            ('{"a": {"type": "item", "x": ' + "1" * 41 + "}}", "number is too long"),
            ('{"a": {"type": "item", "x": ' + "1" * 5000 + "}}", "number is too long"),
            ('{"A": {"type": "item"}, "a": {"type": "item"}}', 'field "a" is repeated (names ignore case)'),
            ('{"a b": {"type": "item"}}', 'invalid field name "a b"'),
            ('{"": {"type": "item"}}', 'invalid field name ""'),
            ('{"a": "item"}', 'field "a" must be an object'),
            ('{"a": {"type": "item", "note": 1}}', 'field "a" has unknown member "note"'),
            ('{"a": {}}', 'field "a" needs type item, list or dictionary'),
            ('{"a": {"type": "params"}}', 'field "a" needs type item, list or dictionary'),
            ('{"a": {"type": "item", "items": []}}', 'field "a" items must be unique item type names'),
            ('{"a": {"type": "item", "items": ["float"]}}', 'field "a" items must be unique item type names'),
            ('{"a": {"type": "item", "items": ["date", "date"]}}', 'field "a" items must be unique item type names'),
            ('{"a": ' * 9 + "1" + "}" * 9, "spec is nested too deeply"),
            ('{"a": {"type": "item", "x": "' + "y" * 65536 + '"}}', "spec is larger than 65536 bytes"),
        ]
        for text, message in cases:
            with self.subTest(message=message):
                with self.assertRaises(SpecError) as ctx:
                    load_spec(text)
                self.assertEqual(str(ctx.exception), message)

    def test_too_many_fields(self):
        text = "{" + ", ".join('"f%d": {"type": "item"}' % n for n in range(257)) + "}"
        with self.assertRaises(SpecError) as ctx:
            load_spec(text)
        self.assertEqual(str(ctx.exception), "spec has more than 256 fields")


class ReadHeadersTests(unittest.TestCase):
    def test_grouping_and_line_rules(self):
        text = "# note\r\nA: 1\r\n\r\nb:\t2 \n a: folded\nno colon\nbad name: 3\na:4\n"
        fields, findings = read_headers(text)
        self.assertEqual(fields, [("a", ["1", "4"]), ("b", ["2"])])
        self.assertEqual(findings, [
            Finding("error", "-", "OBS_FOLD", "line 5 starts with whitespace (obsolete line folding)"),
            Finding("error", "-", "BAD_LINE", "line 6 is not 'Name: value'"),
            Finding("error", "-", "BAD_LINE", "line 7 is not 'Name: value'"),
        ])


class LintTests(unittest.TestCase):
    def test_clean(self):
        text = "Priority: u=3, i\nExample-List: a, b\nexample-list: (c d)\nExample-Item: 5\n"
        self.assertEqual(lint(SPEC, text), [])

    def test_every_finding_code(self):
        text = ("Priority: u=3, i, u=5\n"
                "Example-List: 1, \"x\", (a ?1)\n"
                "Example-Item: 1, 2\n"
                "Other: x\n")
        findings = lint(SPEC, text)
        self.assertEqual(findings, [
            Finding("warning", "priority", "DUPLICATE_KEY", "key u repeats; the earlier value is lost"),
            Finding("info", "priority", "NOT_CANONICAL", "canonical form: u=5, i"),
            Finding("error", "example-list", "ITEM_TYPE", "member 1 is integer; allowed: token"),
            Finding("error", "example-list", "ITEM_TYPE", "member 2 is string; allowed: token"),
            Finding("error", "example-list", "ITEM_TYPE", "member 3 item 2 is boolean; allowed: token"),
            Finding("error", "example-item", "WRONG_TYPE", "expected item, value parses as list"),
            Finding("info", "other", "NOT_IN_SPEC", "field is not in the spec; skipped"),
        ])
        self.assertEqual(counts(findings), {"errors": 4, "warnings": 1, "infos": 2})

    def test_dictionary_member_names_and_parameters_ignored(self):
        findings = lint(SPEC, "Priority: u=3;x=\"s\", z=tok\n")
        self.assertEqual(findings, [
            Finding("error", "priority", "ITEM_TYPE", "member z is token; allowed: integer, boolean"),
        ])

    def test_item_type(self):
        spec = load_spec('{"d": {"type": "item", "items": ["date"]}}')
        self.assertEqual(lint(spec, "d: 5\n"), [
            Finding("error", "d", "ITEM_TYPE", "item is integer; allowed: date"),
        ])

    def test_parse_error(self):
        self.assertEqual(lint(SPEC, "Example-Item: \"open\n"), [
            Finding("error", "example-item", "PARSE", "string not closed at offset 0"),
        ])

    def test_empty_list_value(self):
        self.assertEqual(lint(SPEC, "Example-List:\n"), [
            Finding("info", "example-list", "NOT_CANONICAL", "empty List or Dictionary: omit the field"),
        ])

    def test_lines_are_joined_before_parsing(self):
        self.assertEqual(lint(SPEC, "Example-List: a\nExample-List: \nExample-List: b\n"), [
            Finding("error", "example-list", "PARSE", "unexpected character at offset 3"),
        ])


if __name__ == "__main__":
    unittest.main()
