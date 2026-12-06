"""Cases copied by hand from the HTTP WG structured-field-tests suite.

Source: https://github.com/httpwg/structured-field-tests at commit
d2631437ac370a3a231be9f1d71aa8bfbf91a007. Each case keeps its name and
the file it comes from. The suite's licence follows.
"""

# Copyright (c) 2018- IETF Trust and the persons identified as authors of the code. All rights
# reserved.
#
# Redistribution and use in source and binary forms, with or without modification, are permitted
# provided that the following conditions are met:
#
# * Redistributions of source code must retain the above copyright notice, this list of conditions
#   and the following disclaimer.
#
# * Redistributions in binary form must reproduce the above copyright notice, this list of conditions
#   and the following disclaimer in the documentation and/or other materials provided with the
#   distribution.
#
# * Neither the name of Internet Society, IETF or IETF Trust, nor the names of specific contributors,
#   may be used to endorse or promote products derived from this software without specific prior
#   written permission.
#
# THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS" AND ANY EXPRESS OR
# IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND
# FITNESS FOR A PARTICULAR PURPOSE ARE DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT OWNER OR
# CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL
# DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES; LOSS OF USE,
# DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER
# IN CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT
# OF THE USE OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.

import unittest

from sf_field_check.suite import run_parse_case, run_serialisation_case
from sf_field_check.suitejson import loads

PARSE_CASES = r'''[
 {"name": "date - 2022-08-04 01:57:13", "raw": ["@1659578233"], "header_type": "item", "expected": [{"__type": "date", "value": 1659578233}, []], "file": "date.json"},
 {"name": "date - decimal", "raw": ["@1659578233.12"], "header_type": "item", "must_fail": true, "file": "date.json"},
 {"name": "interoperability max date - 9999-12-31 00:00:00", "raw": ["@253402214400"], "header_type": "item", "expected": [{"__type": "date", "value": 253402214400}, []], "file": "date.json"},
 {"name": "interoperability min date - 0001-01-01 00:00:00", "raw": ["@-62135596800"], "header_type": "item", "expected": [{"__type": "date", "value": -62135596800}, []], "file": "date.json"},
 {"name": "date with negative zero", "raw": ["@-0"], "header_type": "item", "expected": [{"__type": "date", "value": 0}, []], "canonical": ["@0"], "file": "date.json"},
 {"name": "basic display string (ascii content)", "raw": ["%\"foo bar\""], "header_type": "item", "expected": [{"__type": "displaystring", "value": "foo bar"}, []], "file": "display-string.json"},
 {"name": "non-ascii display string (uppercase escaping)", "raw": ["%\"f%C3%BC%C3%BC\""], "header_type": "item", "must_fail": true, "file": "display-string.json"},
 {"name": "non-ascii display string (lowercase escaping)", "raw": ["%\"f%c3%bc%c3%bc\""], "header_type": "item", "expected": [{"__type": "displaystring", "value": "f\u00fc\u00fc"}, []], "file": "display-string.json"},
 {"name": "non-ascii display string (unescaped)", "raw": ["%\"f\u00fc\u00fc\""], "header_type": "item", "must_fail": true, "file": "display-string.json"},
 {"name": "display string quoting", "raw": ["%\"foo %22bar%22 \\ baz\""], "header_type": "item", "expected": [{"__type": "displaystring", "value": "foo \"bar\" \\ baz"}, []], "file": "display-string.json"},
 {"name": "negative zero", "raw": ["-0"], "header_type": "item", "expected": [0, []], "canonical": ["0"], "file": "number.json"},
 {"name": "too long integer", "raw": ["1234567890123456"], "header_type": "item", "must_fail": true, "file": "number.json"},
 {"name": "15 digit integer with leading zeros", "raw": ["000000000000001"], "header_type": "item", "expected": [1, []], "canonical": ["1"], "file": "number.json"},
 {"name": "tricky precision decimal", "raw": ["123456789012.1"], "header_type": "item", "expected": [123456789012.1, []], "file": "number.json"},
 {"name": "missing value with params dictionary", "raw": ["a=1, b;foo=9, c=3"], "header_type": "dictionary", "expected": [["a", [1, []]], ["b", [true, [["foo", 9]]]], ["c", [3, []]]], "file": "dictionary.json"},
 {"name": "empty item dictionary", "raw": ["a=1,,b=2,"], "header_type": "dictionary", "must_fail": true, "file": "dictionary.json"},
 {"name": "duplicate key dictionary", "raw": ["a=1,b=2,a=3"], "header_type": "dictionary", "expected": [["a", [3, []]], ["b", [2, []]]], "canonical": ["a=3, b=2"], "file": "dictionary.json"},
 {"name": "two lines dictionary", "raw": ["a=1", "b=2"], "header_type": "dictionary", "expected": [["a", [1, []]], ["b", [2, []]]], "canonical": ["a=1, b=2"], "file": "dictionary.json"},
 {"name": "basic binary", "raw": [":aGVsbG8=:"], "header_type": "item", "expected": [{"__type": "binary", "value": "NBSWY3DP"}, []], "file": "binary.json"},
 {"name": "unpadded", "raw": [":aGVsbG8:"], "header_type": "item", "expected": [{"__type": "binary", "value": "NBSWY3DP"}, []], "can_fail": true, "canonical": [":aGVsbG8=:"], "file": "binary.json"},
 {"name": "non-zero pad bits", "raw": [":iZ==:"], "header_type": "item", "expected": [{"__type": "binary", "value": "RE======"}, []], "can_fail": true, "canonical": [":iQ==:"], "file": "binary.json"},
 {"name": "base64url binary", "raw": [":_-Ah:"], "header_type": "item", "must_fail": true, "file": "binary.json"},
 {"name": "basic true boolean", "raw": ["?1"], "header_type": "item", "expected": [true, []], "file": "boolean.json"},
 {"name": "unknown boolean", "raw": ["?Q"], "header_type": "item", "must_fail": true, "file": "boolean.json"},
 {"name": "two line list", "raw": ["1", "42"], "header_type": "list", "expected": [[1, []], [42, []]], "canonical": ["1, 42"], "file": "list.json"},
 {"name": "empty list", "raw": [""], "header_type": "list", "expected": [], "canonical": [], "file": "list.json"},
 {"name": "trailing comma list", "raw": ["1, 42,"], "header_type": "list", "must_fail": true, "file": "list.json"},
 {"name": "empty item list (multiple field lines)", "raw": ["1", "", "42"], "header_type": "list", "must_fail": true, "file": "list.json"},
 {"name": "basic list of lists", "raw": ["(1 2), (42 43)"], "header_type": "list", "expected": [[[[1, []], [2, []]], []], [[[42, []], [43, []]], []]], "file": "listlist.json"},
 {"name": "nested inner lists", "raw": ["((1))"], "header_type": "list", "must_fail": true, "file": "listlist.json"},
 {"name": "duplicate parameter with different positions", "raw": ["a;b=1;c=2;b=3"], "header_type": "list", "expected": [[{"__type": "token", "value": "a"}, [["b", 3], ["c", 2]]]], "canonical": ["a;b=3;c=2"], "file": "param-list.json"},
 {"name": "trailing semicolon in parameters", "raw": ["a;b=1;"], "header_type": "list", "must_fail": true, "file": "param-list.json"},
 {"name": "string quoting", "raw": ["\"foo \\\"bar\\\" \\\\ baz\""], "header_type": "item", "expected": ["foo \"bar\" \\ baz", []], "file": "string.json"},
 {"name": "bad string quoting", "raw": ["\"foo \\,\""], "header_type": "item", "must_fail": true, "file": "string.json"},
 {"name": "token starting with capitals - item", "raw": ["FooBar"], "header_type": "item", "expected": [{"__type": "token", "value": "FooBar"}, []], "file": "token.json"},
 {"name": "leading and trailing space", "raw": ["  1  "], "header_type": "item", "expected": [1, []], "canonical": ["1"], "file": "item.json"}
]'''

SERIALISATION_CASES = r'''[
 {"name": "decimal rounds up to too many integer digits - serialize", "header_type": "item", "expected": [999999999999.9996, []], "must_fail": true, "file": "serialisation-tests/number.json"},
 {"name": "round positive odd decimal - serialize", "header_type": "item", "expected": [0.0015, []], "canonical": ["0.002"], "file": "serialisation-tests/number.json"},
 {"name": "round positive even decimal - serialize", "header_type": "item", "expected": [0.0025, []], "canonical": ["0.002"], "file": "serialisation-tests/number.json"},
 {"name": "round tie to even, below the midpoint as a float - serialize", "header_type": "item", "expected": [0.5015, []], "canonical": ["0.502"], "file": "serialisation-tests/number.json"},
 {"name": "round negative tie to even, below the midpoint as a float - serialize", "header_type": "item", "expected": [-0.5015, []], "canonical": ["-0.502"], "file": "serialisation-tests/number.json"},
 {"name": "round tie to even, above the midpoint as a float - serialize", "header_type": "item", "expected": [2.0005, []], "canonical": ["2.0"], "file": "serialisation-tests/number.json"},
 {"name": "round tie to even, second below-midpoint witness - serialize", "header_type": "item", "expected": [0.5035, []], "canonical": ["0.504"], "file": "serialisation-tests/number.json"},
 {"name": "decimal round up to integer part - serialize", "header_type": "item", "expected": [9.9995, []], "canonical": ["10.0"], "file": "serialisation-tests/number.json"},
 {"name": "negative decimal rounds to zero - serialize", "header_type": "item", "expected": [-0.0001, []], "canonical": ["0.0"], "file": "serialisation-tests/number.json"}
]'''


class SuiteCaseTests(unittest.TestCase):
    def test_parse_cases(self):
        cases = loads(PARSE_CASES)
        self.assertEqual(len(cases), 36)
        for case in cases:
            with self.subTest(name=case["name"]):
                self.assertEqual(run_parse_case(case), "pass")

    def test_serialisation_cases(self):
        cases = loads(SERIALISATION_CASES)
        self.assertEqual(len(cases), 9)
        for case in cases:
            with self.subTest(name=case["name"]):
                self.assertEqual(run_serialisation_case(case), "pass")


if __name__ == "__main__":
    unittest.main()
