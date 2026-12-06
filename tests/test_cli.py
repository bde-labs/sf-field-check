"""Command-line tests. They read the bundled samples and write nothing."""

import contextlib
import io
import os
import subprocess
import sys
import unittest

from sf_field_check.cli import UsageError, check_dash_values, decode_input, main

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def sample(name):
    return os.path.join(ROOT, "samples", name)


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = main(list(argv))
        except SystemExit as exc:
            code = exc.code
    return code, out.getvalue(), err.getvalue()


FAILING_OUTPUT = """error - BAD_LINE: line 7 is not 'Name: value'
warning priority DUPLICATE_KEY: key u repeats; the earlier value is lost
info priority NOT_CANONICAL: canonical form: u=5, i
error example-list ITEM_TYPE: member 1 is decimal; allowed: token, string
info example-list NOT_CANONICAL: canonical form: 1.5, "ok"
error example-date WRONG_TYPE: expected item, value parses as list
error example-when PARSE: date must be an integer at offset 0
info x-unlisted NOT_IN_SPEC: field is not in the spec; skipped
summary: 4 errors, 1 warnings, 3 infos
"""


class ParseCommandTests(unittest.TestCase):
    def test_parse_item(self):
        self.assertEqual(run("parse", "--type", "item", "4.500;q=?1"), (0, '[4.500, [["q", true]]]\n', ""))

    def test_parse_negative_number_argument(self):
        self.assertEqual(run("parse", "--type", "item", "-0"), (0, "[0, []]\n", ""))

    def test_parse_display_string_is_ascii_json(self):
        self.assertEqual(run("parse", "--type", "item", '%"f%c3%bc%c3%bc"'),
                         (0, '[{"__type": "displaystring", "value": "f\\u00fc\\u00fc"}, []]\n', ""))

    def test_value_starting_with_dash_needs_double_dash(self):
        code, out, err = run("parse", "--type", "item", "-1;a=1")
        self.assertEqual((code, out), (2, ""))
        self.assertEqual(run("parse", "--type", "item", "--", "-1;a=1"), (0, '[-1, [["a", 1]]]\n', ""))
        self.assertEqual(check_dash_values(["parse", "--type", "item", "-1;a=1"], "parse", ["-1;a=1"]), "-1;a=1")
        self.assertEqual(check_dash_values(["parse", "--type", "item", "-1e3"], "parse", ["-1e3"]), "-1e3")
        self.assertEqual(check_dash_values(["parse", "--type", "item", "-1_0"], "parse", ["-1_0"]), "-1_0")
        self.assertEqual(
            check_dash_values(["parse", "--type", "item", "-1;a=1", "--", "-2;b=2"], "parse", ["-1;a=1", "-2;b=2"]),
            "-1;a=1",
        )
        self.assertIsNone(check_dash_values(["parse", "--type", "item", "--", "-1;a=1"], "parse", ["-1;a=1"]))
        self.assertIsNone(check_dash_values(["parse", "--type", "item", "-0"], "parse", ["-0"]))
        self.assertIsNone(check_dash_values(["parse", "--type", "item", "-1.5"], "parse", ["-1.5"]))
        self.assertIsNone(check_dash_values(["parse", "--type", "item", "-"], "parse", ["-"]))

    def test_parse_joins_several_values(self):
        self.assertEqual(run("parse", "--type", "dictionary", "a=1", "b=2"),
                         (0, '[["a", [1, []]], ["b", [2, []]]]\n', ""))

    def test_parse_json(self):
        self.assertEqual(run("parse", "--type", "list", "--json", "a"),
                         (0, '{"ok": true, "type": "list", "value": [[{"__type": "token", "value": "a"}, []]]}\n', ""))

    def test_parse_error(self):
        self.assertEqual(run("parse", "--type", "item", "1234567890123456"),
                         (1, "error: integer has more than 15 digits at offset 0\n", ""))

    def test_parse_error_json(self):
        self.assertEqual(run("parse", "--type", "dictionary", "--json", "a=1,,b=2,"),
                         (1, '{"ok": false, "error": "key must start with a lowercase letter or \'*\'", "offset": 4}\n', ""))


class CanonCommandTests(unittest.TestCase):
    def test_canon_text(self):
        self.assertEqual(run("canon", "--type", "dictionary", "a=1,b=2,a=3"), (0, "a=3, b=2\n", ""))
        self.assertEqual(run("canon", "--type", "item", "000000000000001"), (0, "1\n", ""))

    def test_canon_empty_list_prints_empty_line(self):
        self.assertEqual(run("canon", "--type", "list", ""), (0, "\n", ""))
        self.assertEqual(run("canon", "--type", "list", "--json", " "), (0, '{"ok": true, "canonical": null}\n', ""))

    def test_canon_four_fraction_digits_is_a_parse_error(self):
        self.assertEqual(run("canon", "--type", "item", "0.5015"),
                         (1, "error: decimal has more than 3 fraction digits at offset 0\n", ""))

    def test_canon_from_json_rounding(self):
        cases = [
            ("0.0015", "0.002"), ("0.0025", "0.002"), ("0.5015", "0.502"), ("-0.5015", "-0.502"),
            ("0.5035", "0.504"), ("2.0005", "2.0"), ("9.9995", "10.0"), ("-0.0005", "0.0"),
        ]
        for given, want in cases:
            with self.subTest(given=given):
                self.assertEqual(run("canon", "--type", "item", "--from-json", "[%s, []]" % given),
                                 (0, want + "\n", ""))

    def test_canon_from_json_errors(self):
        self.assertEqual(run("canon", "--type", "item", "--from-json", "[999999999999.9996, []]"),
                         (1, "error: decimal has more than 12 integer digits after rounding\n", ""))
        self.assertEqual(run("canon", "--type", "item", "--json", "--from-json", "[NaN, []]"),
                         (1, '{"ok": false, "error": "NaN and Infinity are not allowed"}\n', ""))
        self.assertEqual(run("canon", "--type", "list", "--from-json", "[]"), (0, "\n", ""))

    def test_canon_from_json_usage(self):
        self.assertEqual(run("canon", "--type", "item", "--from-json", "[1, []]", "[2, []]"),
                         (2, "", "error: --from-json takes exactly one JSON argument\n"))
        self.assertEqual(run("canon", "--type", "item", "--from-json", "[" + " " * 65536 + "]"),
                         (2, "", "error: JSON argument is longer than 65536 characters\n"))


class LintCommandTests(unittest.TestCase):
    def test_clean_sample(self):
        self.assertEqual(run("lint", sample("fields.json"), sample("clean.txt")),
                         (0, "summary: 0 errors, 0 warnings, 0 infos\n", ""))

    def test_failing_sample(self):
        self.assertEqual(run("lint", sample("fields.json"), sample("failing.txt")), (1, FAILING_OUTPUT, ""))

    def test_readme_shows_real_output(self):
        with open(os.path.join(ROOT, "README.md"), encoding="ascii") as fh:
            readme = fh.read()
        self.assertIn(FAILING_OUTPUT, readme)
        self.assertIn("parse: 1607 cases, 1607 passed, 0 failed, 0 can_fail\n", readme)

    def test_failing_sample_json(self):
        code, out, err = run("lint", "--json", sample("fields.json"), sample("failing.txt"))
        self.assertEqual((code, err), (1, ""))
        self.assertTrue(out.startswith('{"findings": [{"severity": "error", "field": "-", "code": "BAD_LINE"'))
        self.assertTrue(out.endswith('"errors": 4, "warnings": 1, "infos": 3}\n'))

    def test_unreadable_files(self):
        self.assertEqual(run("lint", sample("missing.json"), sample("clean.txt")),
                         (2, "", "error: cannot read spec file\n"))
        self.assertEqual(run("lint", sample("fields.json"), sample("suite-mini")),
                         (2, "", "error: cannot read headers file\n"))

    def test_bad_spec(self):
        self.assertEqual(run("lint", sample("clean.txt"), sample("clean.txt")),
                         (2, "", "error: spec: not valid JSON\n"))

    def test_decode_input(self):
        self.assertEqual(decode_input(b"a: 1\n", "headers file", 10, True), "a: 1\n")
        cases = [
            (b"a: \xc3\xbc\n", True, "headers file is not ASCII"),
            (b"\xff", False, "headers file is not UTF-8"),
            (b"x" * 11, True, "headers file is larger than 10 bytes"),
        ]
        for data, ascii_only, message in cases:
            with self.subTest(message=message):
                with self.assertRaises(UsageError) as ctx:
                    decode_input(data, "headers file", 10, ascii_only)
                self.assertEqual(str(ctx.exception), message)


class SuiteCommandTests(unittest.TestCase):
    def test_no_directory(self):
        self.assertEqual(run("suite"), (0, "suite not present, skipped\n", ""))
        self.assertEqual(run("suite", "--json"), (0, '{"skipped": true}\n', ""))

    def test_mini_suite(self):
        self.assertEqual(run("suite", sample("suite-mini")), (0, (
            "parse: 6 cases, 6 passed, 0 failed, 0 can_fail\n"
            "serialisation: 4 cases, 4 passed, 0 failed\n"), ""))

    def test_mini_suite_json(self):
        self.assertEqual(run("suite", "--json", sample("suite-mini")), (0, (
            '{"parse": {"cases": 6, "pass": 6, "fail": 0, "can_fail": 0}, '
            '"serialisation": {"cases": 4, "pass": 4, "fail": 0}, "failures": []}\n'), ""))

    def test_failing_suite(self):
        self.assertEqual(run("suite", sample("suite-failing")), (1, (
            "FAIL bad.json: made-up wrong expected value\n"
            "FAIL bad.json: made-up must_fail that parses\n"
            "FAIL bad.json: made-up name with \\u00fc and a\\nnewline\n"
            "FAIL serialisation-tests/bad.json: made-up wrong canonical\n"
            "parse: 5 cases, 1 passed, 3 failed, 1 can_fail\n"
            "serialisation: 1 cases, 0 passed, 1 failed\n"), ""))

    def test_failing_suite_json(self):
        code, out, err = run("suite", "--json", sample("suite-failing"))
        self.assertEqual((code, err), (1, ""))
        self.assertEqual(out, (
            '{"parse": {"cases": 5, "pass": 1, "fail": 3, "can_fail": 1}, '
            '"serialisation": {"cases": 1, "pass": 0, "fail": 1}, "failures": ['
            '"bad.json: made-up wrong expected value", "bad.json: made-up must_fail that parses", '
            '"bad.json: made-up name with \\u00fc and a\\nnewline", '
            '"serialisation-tests/bad.json: made-up wrong canonical"]}\n'))

    def test_missing_directory(self):
        self.assertEqual(run("suite", sample("nowhere")), (2, "", "error: suite: not a directory\n"))


class UsageTests(unittest.TestCase):
    def test_usage_errors_exit_2(self):
        for argv in ([], ["parse", "1"], ["parse", "--type", "param", "1"], ["lint", "x"], ["frobnicate"]):
            with self.subTest(argv=argv):
                code, out, err = run(*argv)
                self.assertEqual(code, 2)
                self.assertEqual(out, "")
                self.assertIn("usage:", err)

    def test_module_entry_point(self):
        result = subprocess.run(
            [sys.executable, "-B", "-m", "sf_field_check", "canon", "--type", "item", "@-0"],
            cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, check=False)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "@0\n", ""))


if __name__ == "__main__":
    unittest.main()
