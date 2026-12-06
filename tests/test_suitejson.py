"""Tests for the test-suite JSON shape and the guarded JSON reader."""

import unittest
from decimal import Decimal

from sf_field_check.model import Date, DisplayString, InnerList, Item, Token
from sf_field_check.parser import parse
from sf_field_check.suitejson import (
    MAX_DEPTH,
    MAX_NUMBER_CHARS,
    ShapeError,
    dumps,
    from_json,
    loads,
    nesting_depth,
    same,
    to_json,
)


class LoadsTests(unittest.TestCase):
    def test_limits(self):
        self.assertEqual((MAX_DEPTH, MAX_NUMBER_CHARS), (32, 40))

    def test_decimals_keep_written_digits(self):
        value = loads("[0.5015, 1, true]")
        self.assertEqual(value, [Decimal("0.5015"), 1, True])
        self.assertIsInstance(value[0], Decimal)
        self.assertIs(type(value[1]), int)

    def test_rejections(self):
        cases = [
            ("[NaN]", "NaN and Infinity are not allowed"),
            ("[-Infinity]", "NaN and Infinity are not allowed"),
            ("[1e999]", "number is out of range"),
            ("[" + "1" * 41 + "]", "number is too long"),
            ("[0." + "1" * 40 + "]", "number is too long"),
            ('{"a": 1, "a": 2}', "repeated member name"),
            ("[" * 33 + "]" * 33, "JSON is nested too deeply"),
            ("[1,]", "not valid JSON"),
            ("", "not valid JSON"),
        ]
        for text, message in cases:
            with self.subTest(text=text[:20]):
                with self.assertRaises(ShapeError) as ctx:
                    loads(text)
                self.assertEqual(str(ctx.exception), message)

    def test_depth_32_is_allowed(self):
        self.assertEqual(nesting_depth("[" * 32 + "]" * 32), 32)
        loads("[" * 32 + "]" * 32)

    def test_depth_ignores_brackets_in_strings(self):
        self.assertEqual(nesting_depth('["[[[\\"[["]'), 1)


class ShapeTests(unittest.TestCase):
    def test_all_bare_types_round_trip(self):
        value = Item(1, (
            ("d", Decimal("2.5")), ("s", "x"), ("t", Token("tok")), ("b", b"hi"),
            ("o", False), ("w", Date(5)), ("u", DisplayString("\u00fc")),
        ))
        obj = to_json(value, "item")
        self.assertEqual(obj, [1, [
            ["d", Decimal("2.5")], ["s", "x"], ["t", {"__type": "token", "value": "tok"}],
            ["b", {"__type": "binary", "value": "NBUQ===="}], ["o", False],
            ["w", {"__type": "date", "value": 5}], ["u", {"__type": "displaystring", "value": "\u00fc"}],
        ]])
        self.assertEqual(from_json(obj, "item"), value)

    def test_list_and_dictionary(self):
        value = parse("a=(1 2);q, b", "dictionary")
        obj = to_json(value, "dictionary")
        self.assertEqual(obj, [["a", [[[1, []], [2, []]], [["q", True]]]], ["b", [True, []]]])
        self.assertEqual(from_json(obj, "dictionary"), value)
        self.assertEqual(from_json([[1, []], [[], []]], "list"), [Item(1, ()), InnerList((), ())])

    def test_bad_shapes(self):
        cases = [
            ("item", [1], "member must be [value, parameters]"),
            ("item", [1, {}], "parameters must be an array"),
            ("item", [1, [["a"]]], "parameter must be [name, value]"),
            ("item", [None, []], "unknown bare item"),
            ("item", [{"__type": "token"}, []], "unknown bare item"),
            ("item", [{"__type": "date", "value": True}, []], "unknown bare item"),
            ("item", [{"__type": "binary", "value": "1"}, []], "binary value is not base32"),
            ("item", [[[[[1, []]], []]], []], "inner lists cannot nest"),
            ("list", {}, "expected an array"),
            ("dictionary", [["a"]], "dictionary member must be [name, value]"),
        ]
        for field_type, obj, message in cases:
            with self.subTest(obj=obj):
                with self.assertRaises(ShapeError) as ctx:
                    from_json(obj, field_type)
                self.assertEqual(str(ctx.exception), message)


class SameAndDumpsTests(unittest.TestCase):
    def test_same_is_type_strict(self):
        self.assertTrue(same([Decimal("1.50")], [Decimal("1.5")]))
        self.assertFalse(same([1], [Decimal("1.0")]))
        self.assertFalse(same([1], [True]))
        self.assertFalse(same([0], [False]))
        self.assertFalse(same(["a"], ["a", "b"]))
        self.assertTrue(same({"__type": "date", "value": 1}, {"__type": "date", "value": 1}))
        self.assertFalse(same({"__type": "date", "value": 1}, {"__type": "token", "value": 1}))

    def test_dumps_keeps_decimal_digits(self):
        self.assertEqual(dumps([Decimal("4.500"), 1, True, None, "\u00fc"]), '[4.500, 1, true, null, "\\u00fc"]')
        self.assertEqual(dumps({"__type": "token", "value": "a"}), '{"__type": "token", "value": "a"}')


if __name__ == "__main__":
    unittest.main()
