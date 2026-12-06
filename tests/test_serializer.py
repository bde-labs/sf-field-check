"""Serializer tests (RFC 9651 Section 4.1)."""

import unittest
from decimal import Decimal

from sf_field_check.model import Date, DisplayString, InnerList, Item, Token
from sf_field_check.parser import parse
from sf_field_check.serializer import (
    DECIMAL_LIMIT,
    MAX_INTEGER,
    SerializeError,
    serialize,
    serialize_bare,
    serialize_decimal,
)


class LimitTests(unittest.TestCase):
    def test_limits(self):
        self.assertEqual(MAX_INTEGER, 999999999999999)
        self.assertEqual(DECIMAL_LIMIT, Decimal(10) ** 12)


class DecimalRoundingTests(unittest.TestCase):
    CASES = [
        ("0.0015", "0.002"),
        ("0.0025", "0.002"),
        ("0.5015", "0.502"),
        ("-0.5015", "-0.502"),
        ("0.5035", "0.504"),
        ("2.0005", "2.0"),
        ("9.9995", "10.0"),
        ("-0.0005", "0.0"),
        ("-0.0", "0.0"),
        ("1.50", "1.5"),
        ("100", "100.0"),
        ("999999999999.999", "999999999999.999"),
    ]

    def test_round_half_even_on_written_digits(self):
        for given, want in self.CASES:
            with self.subTest(given=given):
                self.assertEqual(serialize_decimal(Decimal(given)), want)

    def test_float_reading_would_differ(self):
        # The binary double nearest 0.5015 is below the midpoint.
        self.assertLess(Decimal(0.5015), Decimal("0.5015"))
        self.assertEqual(serialize_decimal(Decimal(0.5015)), "0.501")

    def test_too_many_integer_digits_after_rounding(self):
        with self.assertRaises(SerializeError) as ctx:
            serialize_decimal(Decimal("999999999999.9996"))
        self.assertEqual(str(ctx.exception), "decimal has more than 12 integer digits after rounding")

    def test_out_of_range(self):
        for given in ("1000000000000.1", "-1000000000000", "1E+30", "Infinity", "NaN"):
            with self.subTest(given=given):
                with self.assertRaises(SerializeError) as ctx:
                    serialize_decimal(Decimal(given))
                self.assertEqual(str(ctx.exception), "decimal out of range")


def message(func, *args):
    try:
        func(*args)
    except SerializeError as exc:
        return str(exc)
    raise AssertionError("no SerializeError")


class BareItemTests(unittest.TestCase):
    def test_integers(self):
        self.assertEqual(serialize_bare(999999999999999), "999999999999999")
        self.assertEqual(serialize_bare(-999999999999999), "-999999999999999")
        for bad in (1000000000000000, -1000000000000000):
            self.assertEqual(message(serialize_bare, bad), "integer out of range")

    def test_booleans_are_not_integers(self):
        self.assertEqual(serialize_bare(True), "?1")
        self.assertEqual(serialize_bare(False), "?0")

    def test_strings(self):
        self.assertEqual(serialize_bare('a "b" \\c'), '"a \\"b\\" \\\\c"')
        for bad in ("tab\there", "line\n", chr(127), "caf\u00e9"):
            self.assertEqual(message(serialize_bare, bad), "invalid character in string")

    def test_tokens(self):
        self.assertEqual(serialize_bare(Token("text/html")), "text/html")
        self.assertEqual(serialize_bare(Token("*a:b")), "*a:b")
        for bad in ("", "1a", "-a"):
            self.assertEqual(message(serialize_bare, Token(bad)), "token must start with a letter or '*'")
        for bad in ("a b", "a,b", "a\"b"):
            self.assertEqual(message(serialize_bare, Token(bad)), "invalid character in token")

    def test_byte_sequences_are_padded(self):
        self.assertEqual(serialize_bare(b"hello"), ":aGVsbG8=:")
        self.assertEqual(serialize_bare(b""), "::")

    def test_dates(self):
        self.assertEqual(serialize_bare(Date(-62135596800)), "@-62135596800")
        self.assertEqual(message(serialize_bare, Date(1000000000000000)), "integer out of range")

    def test_display_strings(self):
        self.assertEqual(serialize_bare(DisplayString("f\u00fc\u00fc")), '%"f%c3%bc%c3%bc"')
        self.assertEqual(serialize_bare(DisplayString('50% "off"')), '%"50%25 %22off%22"')
        self.assertEqual(serialize_bare(DisplayString("a\tb")), '%"a%09b"')
        self.assertEqual(message(serialize_bare, DisplayString("\ud800")), "display string is not valid Unicode")

    def test_unknown_type(self):
        self.assertEqual(message(serialize_bare, 1.5), "not a bare item")


class StructureTests(unittest.TestCase):
    def test_empty_list_and_dictionary_mean_omit(self):
        self.assertIsNone(serialize([], "list"))
        self.assertIsNone(serialize([], "dictionary"))

    def test_item_field_needs_item(self):
        self.assertEqual(message(serialize, [], "item"), "an item field needs an item")

    def test_list_member_must_be_item_or_inner_list(self):
        self.assertEqual(message(serialize, [1], "list"), "a member must be an item or an inner list")

    def test_unknown_field_type(self):
        with self.assertRaises(ValueError):
            serialize([], "params")

    def test_list_with_inner_list(self):
        value = [Item(1, ()), InnerList((Item(Token("a"), ()), Item(2, (("x", True),))), (("q", Decimal("0.5")),))]
        self.assertEqual(serialize(value, "list"), "1, (a 2;x);q=0.5")

    def test_dictionary_true_values_drop_equals(self):
        value = [("a", Item(True, (("p", 1),))), ("b", Item(False, ())), ("c", InnerList((), ()))]
        self.assertEqual(serialize(value, "dictionary"), "a;p=1, b=?0, c=()")

    def test_invalid_keys(self):
        cases = [("", "key must be a non-empty string"), (None, "key must be a non-empty string")]
        cases += [(bad, "invalid character in key") for bad in ("A", "1a", "a b", "a!")]
        for bad, want in cases:
            with self.subTest(key=bad):
                self.assertEqual(message(serialize, [(bad, Item(1, ()))], "dictionary"), want)
                self.assertEqual(message(serialize, Item(1, ((bad, True),)), "item"), want)

    def test_round_trip_canonical(self):
        cases = [
            ("item", "1;a=1;a=2", "1;a=2"),
            ("list", "1 ,  2", "1, 2"),
            ("list", "( 1  2 )", "(1 2)"),
            ("dictionary", "a=?1, b=1, a=2", "a=2, b=1"),
            ("item", ":aGVsbG8:", ":aGVsbG8=:"),
            ("item", "-0", "0"),
            ("item", "000000000000001", "1"),
            ("item", "@-0", "@0"),
            ("item", "4.500", "4.5"),
        ]
        for field_type, text, want in cases:
            with self.subTest(text=text):
                self.assertEqual(serialize(parse(text, field_type), field_type), want)


if __name__ == "__main__":
    unittest.main()
