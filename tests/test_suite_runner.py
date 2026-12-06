"""Tests for the suite runner, on made-up cases only."""

import os
import unittest

from sf_field_check.suite import (
    MAX_FILE_BYTES,
    SuiteError,
    load_cases,
    run_parse_case,
    run_serialisation_case,
    run_suite,
)
from sf_field_check.suitejson import loads

HERE = os.path.dirname(os.path.abspath(__file__))
MINI = os.path.join(HERE, "..", "samples", "suite-mini")
FAILING = os.path.join(HERE, "..", "samples", "suite-failing")


class ParseCaseTests(unittest.TestCase):
    def run_one(self, text):
        return run_parse_case(loads(text))

    def test_pass(self):
        self.assertEqual(self.run_one('{"raw": ["1"], "header_type": "item", "expected": [1, []]}'), "pass")

    def test_must_fail_that_fails_passes(self):
        self.assertEqual(self.run_one('{"raw": ["?2"], "header_type": "item", "must_fail": true}'), "pass")

    def test_must_fail_that_parses_fails(self):
        self.assertEqual(self.run_one('{"raw": ["1"], "header_type": "item", "must_fail": true}'), "fail")

    def test_wrong_expected_value(self):
        self.assertEqual(self.run_one('{"raw": ["1"], "header_type": "item", "expected": [2, []]}'), "fail")

    def test_integer_is_not_decimal(self):
        self.assertEqual(self.run_one('{"raw": ["1"], "header_type": "item", "expected": [1.0, []]}'), "fail")

    def test_wrong_canonical(self):
        self.assertEqual(self.run_one('{"raw": ["-0"], "header_type": "item", "expected": [0, []]}'), "fail")

    def test_can_fail(self):
        self.assertEqual(self.run_one(
            '{"raw": ["?2"], "header_type": "item", "can_fail": true, "expected": [1, []]}'), "can_fail")

    def test_unexpected_failure(self):
        self.assertEqual(self.run_one('{"raw": ["?2"], "header_type": "item", "expected": [1, []]}'), "fail")

    def test_bad_case(self):
        cases = [
            ('{"name": "x", "raw": ["1"], "header_type": "param"}', 'bad header_type in case "x"'),
            ('{"name": "y", "raw": "1", "header_type": "item"}', 'bad raw in case "y"'),
            ('{"raw": [1], "header_type": "item"}', 'bad raw in case "None"'),
        ]
        for text, message in cases:
            with self.subTest(message=message):
                with self.assertRaises(SuiteError) as ctx:
                    self.run_one(text)
                self.assertEqual(str(ctx.exception), message)


class SerialisationCaseTests(unittest.TestCase):
    def run_one(self, text):
        return run_serialisation_case(loads(text))

    def test_pass(self):
        self.assertEqual(self.run_one(
            '{"header_type": "item", "expected": [0.0025, []], "canonical": ["0.002"]}'), "pass")

    def test_wrong_canonical(self):
        self.assertEqual(self.run_one(
            '{"header_type": "item", "expected": [0.0025, []], "canonical": ["0.003"]}'), "fail")

    def test_must_fail(self):
        self.assertEqual(self.run_one(
            '{"header_type": "item", "expected": [1000000000000000, []], "must_fail": true}'), "pass")
        self.assertEqual(self.run_one(
            '{"header_type": "item", "expected": [1, []], "must_fail": true}'), "fail")

    def test_bad_shape_counts_as_failure_to_serialize(self):
        self.assertEqual(self.run_one('{"header_type": "item", "expected": [1], "must_fail": true}'), "pass")
        self.assertEqual(self.run_one('{"header_type": "item", "expected": [1], "canonical": ["1"]}'), "fail")


class LoadCasesTests(unittest.TestCase):
    def test_limit_is_8_mib(self):
        self.assertEqual(MAX_FILE_BYTES, 8 * 1024 * 1024)

    def test_valid_file(self):
        self.assertEqual(load_cases(b'[{"name": "a"}]', "a.json"), [{"name": "a"}])

    def test_errors(self):
        cases = [
            (b"[" + b" " * (8 * 1024 * 1024) + b"]", "big.json", "big.json is larger than 8 MiB"),
            (b"[1,]", "x.json", "x.json is not valid JSON"),
            (b"\xff", "x.json", "x.json is not valid JSON"),
            (b"[NaN]", "x.json", "x.json is not valid JSON"),
            (b"{}", "x.json", "x.json is not an array of test objects"),
            (b"[1]", "x.json", "x.json is not an array of test objects"),
            (b"{}", "a\nb.json", "a\\nb.json is not an array of test objects"),
        ]
        for data, name, message in cases:
            with self.subTest(message=message):
                with self.assertRaises(SuiteError) as ctx:
                    load_cases(data, name)
                self.assertEqual(str(ctx.exception), message)


class RunSuiteTests(unittest.TestCase):
    def test_mini_suite(self):
        parse_counts, ser_counts, failures = run_suite(MINI)
        self.assertEqual(parse_counts, {"cases": 6, "pass": 6, "fail": 0, "can_fail": 0})
        self.assertEqual(ser_counts, {"cases": 4, "pass": 4, "fail": 0})
        self.assertEqual(failures, [])

    def test_failing_suite(self):
        parse_counts, ser_counts, failures = run_suite(FAILING)
        self.assertEqual(parse_counts, {"cases": 5, "pass": 1, "fail": 3, "can_fail": 1})
        self.assertEqual(ser_counts, {"cases": 1, "pass": 0, "fail": 1})
        self.assertEqual(failures, [
            "bad.json: made-up wrong expected value",
            "bad.json: made-up must_fail that parses",
            "bad.json: made-up name with \u00fc and a\nnewline",
            "serialisation-tests/bad.json: made-up wrong canonical",
        ])

    def test_missing_directory(self):
        with self.assertRaises(SuiteError) as ctx:
            run_suite(os.path.join(MINI, "no-such-folder"))
        self.assertEqual(str(ctx.exception), "not a directory")

    def test_directory_without_tests(self):
        with self.assertRaises(SuiteError) as ctx:
            run_suite(os.path.join(HERE))
        self.assertEqual(str(ctx.exception), "no test files found")


if __name__ == "__main__":
    unittest.main()
