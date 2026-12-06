"""Parser tests (RFC 9651 Section 4.2).

Cases are made up, taken from the RFC text, or short values that also
appear in the HTTP WG structured-field-tests suite.
"""

import unittest
from decimal import Decimal

from sf_field_check.model import Date, DisplayString, InnerList, Item, Token
from sf_field_check.parser import ParseError, join_lines, parse


def item(text):
    return parse(text, "item")


class ParseErrorTests(unittest.TestCase):
    def assertFails(self, text, field_type, message, offset):
        with self.assertRaises(ParseError) as ctx:
            parse(text, field_type)
        self.assertEqual(ctx.exception.message, message)
        self.assertEqual(ctx.exception.offset, offset)
        self.assertEqual(str(ctx.exception), "%s at offset %d" % (message, offset))

    def test_error_is_not_value_error(self):
        self.assertFalse(issubclass(ParseError, ValueError))

    def test_unknown_field_type_is_value_error(self):
        with self.assertRaises(ValueError):
            parse("1", "params")

    def test_empty_item(self):
        self.assertFails("", "item", "expected an item", 0)

    def test_non_ascii(self):
        self.assertFails('%"f\u00fc"', "item", "non-ASCII or control character", 3)

    def test_control_character(self):
        self.assertFails("a" + chr(0), "item", "non-ASCII or control character", 1)

    def test_trailing_text(self):
        self.assertFails("1 2", "item", "unexpected text after the value", 2)

    def test_unexpected_character(self):
        self.assertFails("&", "item", "unexpected character", 0)

    def test_sign_only(self):
        self.assertFails("-", "item", "expected a digit", 1)

    def test_sign_then_letter(self):
        self.assertFails("-a", "item", "expected a digit", 1)

    def test_sixteen_digit_integer(self):
        self.assertFails("1234567890123456", "item", "integer has more than 15 digits", 0)

    def test_negative_sixteen_digit_integer(self):
        self.assertFails("-1234567890123456", "item", "integer has more than 15 digits", 0)

    def test_thirteen_integer_digits_in_decimal(self):
        self.assertFails("1234567890123.0", "item", "decimal has more than 12 integer digits", 0)

    def test_decimal_too_long(self):
        self.assertFails("123456789012.1234", "item", "decimal is too long", 0)

    def test_decimal_trailing_dot(self):
        self.assertFails("1.", "item", "decimal ends with '.'", 0)

    def test_four_fraction_digits(self):
        self.assertFails("0.5015", "item", "decimal has more than 3 fraction digits", 0)

    def test_string_not_closed(self):
        self.assertFails('"abc', "item", "string not closed", 0)

    def test_string_backslash_at_end(self):
        self.assertFails('"a\\', "item", "string not closed", 0)

    def test_string_bad_escape(self):
        self.assertFails('"a\\n"', "item", "invalid escape in string", 3)

    def test_string_tab(self):
        self.assertFails('"a\tb"', "item", "invalid character in string", 2)

    def test_byte_sequence_not_closed(self):
        self.assertFails(":aGVsbG8=", "item", "byte sequence not closed", 0)

    def test_byte_sequence_bad_character(self):
        self.assertFails(":aGVs-bG8=:", "item", "invalid character in byte sequence", 5)

    def test_byte_sequence_inner_padding(self):
        self.assertFails(":aG=sbG8=:", "item", "invalid base64 in byte sequence", 0)

    def test_byte_sequence_one_char_group(self):
        self.assertFails(":a:", "item", "invalid base64 in byte sequence", 0)

    def test_boolean_value(self):
        self.assertFails("?2", "item", "boolean must be ?0 or ?1", 1)

    def test_boolean_empty(self):
        self.assertFails("?", "item", "boolean must be ?0 or ?1", 1)

    def test_date_decimal(self):
        self.assertFails("@1659578233.12", "item", "date must be an integer", 0)

    def test_date_empty(self):
        self.assertFails("@", "item", "expected a digit", 1)

    def test_date_too_large(self):
        self.assertFails("@1000000000000000", "item", "integer has more than 15 digits", 1)

    def test_display_string_uppercase_escape(self):
        self.assertFails('%"f%C3%BC"', "item", "invalid percent escape in display string", 3)

    def test_display_string_short_escape(self):
        self.assertFails('%"a%2', "item", "invalid percent escape in display string", 3)

    def test_display_string_bad_utf8(self):
        self.assertFails('%"%c3"', "item", "display string is not valid UTF-8", 0)

    def test_display_string_tab(self):
        self.assertFails('%"a\tb"', "item", "invalid character in display string", 3)

    def test_display_string_not_closed(self):
        self.assertFails('%"abc', "item", "display string not closed", 0)

    def test_display_string_needs_quote(self):
        self.assertFails("%a", "item", 'display string must start with %"', 0)

    def test_key_uppercase(self):
        self.assertFails("A=1", "dictionary", "key must start with a lowercase letter or '*'", 0)

    def test_parameter_key_missing(self):
        self.assertFails("1;", "item", "key must start with a lowercase letter or '*'", 2)

    def test_list_missing_comma(self):
        self.assertFails("1 2", "list", "expected ',' between list members", 2)

    def test_list_trailing_comma(self):
        self.assertFails("1, 2,", "list", "trailing ',' in list", 5)

    def test_list_empty_member(self):
        self.assertFails("1, , 42", "list", "unexpected character", 3)

    def test_dictionary_double_comma(self):
        self.assertFails("a=1,,b=2,", "dictionary", "key must start with a lowercase letter or '*'", 4)

    def test_dictionary_trailing_comma(self):
        self.assertFails("a=1,", "dictionary", "trailing ',' in dictionary", 4)

    def test_dictionary_missing_comma(self):
        self.assertFails("a=1 b=2", "dictionary", "expected ',' between dictionary members", 4)

    def test_inner_list_not_closed(self):
        self.assertFails("(1 2", "list", "inner list not closed", 4)

    def test_inner_list_bad_separator(self):
        self.assertFails("(1,2)", "list", "expected ' ' or ')' in inner list", 2)

    def test_leading_tab(self):
        self.assertFails("\t1", "list", "unexpected character", 0)


class ParseValueTests(unittest.TestCase):
    def test_integers(self):
        self.assertEqual(item("42"), Item(42, ()))
        self.assertEqual(item("-0"), Item(0, ()))
        self.assertEqual(item("000000000000001"), Item(1, ()))
        self.assertEqual(item("-999999999999999"), Item(-999999999999999, ()))

    def test_decimals_are_decimal_not_float(self):
        value = item("4.500").bare
        self.assertIsInstance(value, Decimal)
        self.assertEqual(value, Decimal("4.5"))
        self.assertEqual(item("-0.0").bare, Decimal("0"))
        self.assertFalse(item("-0.0").bare.is_signed())
        self.assertEqual(item("123456789012.123").bare, Decimal("123456789012.123"))

    def test_strings(self):
        self.assertEqual(item('"say \\"hi\\" \\\\ ok"').bare, 'say "hi" \\ ok')
        self.assertEqual(item('""').bare, "")

    def test_tokens(self):
        self.assertEqual(item("text/html").bare, Token("text/html"))
        self.assertEqual(item("*foo:bar").bare, Token("*foo:bar"))

    def test_byte_sequences(self):
        self.assertEqual(item(":aGVsbG8=:").bare, b"hello")
        self.assertEqual(item(":aGVsbG8:").bare, b"hello")
        self.assertEqual(item("::").bare, b"")

    def test_booleans(self):
        self.assertIs(item("?1").bare, True)
        self.assertIs(item("?0").bare, False)

    def test_dates(self):
        self.assertEqual(item("@1659578233").bare, Date(1659578233))
        self.assertEqual(item("@-62135596800").bare, Date(-62135596800))
        self.assertEqual(item("@253402214400").bare, Date(253402214400))
        self.assertEqual(item("@-0").bare, Date(0))
        self.assertEqual(item("@999999999999999").bare, Date(999999999999999))

    def test_display_strings(self):
        self.assertEqual(item('%"foo bar"').bare, DisplayString("foo bar"))
        self.assertEqual(item('%"f%c3%bc%c3%bc"').bare, DisplayString("f\u00fc\u00fc"))
        self.assertEqual(item('%"100%25"').bare, DisplayString("100%"))

    def test_parameters(self):
        self.assertEqual(item("1;a;b=?0;c=x"), Item(1, (("a", True), ("b", False), ("c", Token("x")))))
        self.assertEqual(item("1; a=1;a=2"), Item(1, (("a", 2),)))

    def test_surrounding_spaces(self):
        self.assertEqual(item("  1  "), Item(1, ()))

    def test_list(self):
        self.assertEqual(parse("a, (b c);x, ?1", "list"), [
            Item(Token("a"), ()),
            InnerList((Item(Token("b"), ()), Item(Token("c"), ())), (("x", True),)),
            Item(True, ()),
        ])

    def test_list_tabs_around_comma(self):
        self.assertEqual(parse("1\t,\t2", "list"), [Item(1, ()), Item(2, ())])

    def test_empty_list_and_dictionary(self):
        self.assertEqual(parse("", "list"), [])
        self.assertEqual(parse("   ", "dictionary"), [])

    def test_empty_inner_list(self):
        self.assertEqual(parse("( )", "list"), [InnerList((), ())])

    def test_dictionary(self):
        self.assertEqual(parse("a=1, b;foo=9, c=3", "dictionary"), [
            ("a", Item(1, ())),
            ("b", Item(True, (("foo", 9),))),
            ("c", Item(3, ())),
        ])

    def test_dictionary_repeated_key_keeps_first_position(self):
        self.assertEqual(parse("a=1,b=2,a=3", "dictionary"), [("a", Item(3, ())), ("b", Item(2, ()))])

    def test_dictionary_duplicates_are_reported(self):
        found = []
        parse("a=1, b=2, a=3, b, a", "dictionary", found)
        self.assertEqual(found, ["a", "b", "a"])

    def test_dictionary_1024_members(self):
        text = ", ".join("k%d=%d" % (n, n) for n in range(1024))
        value = parse(text, "dictionary")
        self.assertEqual(len(value), 1024)
        self.assertEqual(value[1023], ("k1023", Item(1023, ())))

    def test_64_character_key(self):
        key = "a" * 64
        self.assertEqual(parse(key + "=1", "dictionary"), [(key, Item(1, ()))])

    def test_join_lines(self):
        self.assertEqual(join_lines(["1", "42"]), "1, 42")
        self.assertEqual(parse(join_lines(["a=1", "b=2"]), "dictionary"),
                         [("a", Item(1, ())), ("b", Item(2, ()))])
        with self.assertRaises(ParseError):
            parse(join_lines(["1", "", "42"]), "list")


if __name__ == "__main__":
    unittest.main()
