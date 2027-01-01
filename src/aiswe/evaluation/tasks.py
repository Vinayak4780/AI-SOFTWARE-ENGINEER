"""Hand-authored functional tasks for the local coding-agent smoke suite.

Each task runs in a fresh scratch repository and requires an agent success, a
commit, and acceptance tests that are injected after the agent run. This suite
is not SWE-bench and does not establish a general completion rate.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class EvalTask:
    id: str
    files: dict[str, str]
    task: str
    acceptance_tests: dict[str, str] = field(default_factory=dict)
    timeout_s: int = 240


TASKS: list[EvalTask] = [
    EvalTask(
        id="add_function",
        files={
            "calc.py": "def add(a, b):\n    return a + b\n",
            "test_calc.py": "from calc import add\n\n\ndef test_add():\n    assert add(2, 3) == 5\n",
        },
        task=(
            "Add a multiply(a, b) function to calc.py with a corresponding test "
            "in test_calc.py, then run the tests and commit."
        ),
        acceptance_tests={
            "test_acceptance.py": (
                "from calc import multiply\n\n\n"
                "def test_multiply_positive_and_negative():\n"
                "    assert multiply(4, 5) == 20\n"
                "    assert multiply(-3, 2) == -6\n\n\n"
                "def test_multiply_zero():\n"
                "    assert multiply(0, 9) == 0\n"
            ),
        },
    ),
    EvalTask(
        id="fix_failing_test",
        files={
            "calc.py": "def divide(a, b):\n    return a / b\n",
            "test_calc.py": (
                "import pytest\n\nfrom calc import divide\n\n\n"
                "def test_divide():\n    assert divide(10, 2) == 5\n\n\n"
                "def test_divide_by_zero():\n    with pytest.raises(ValueError):\n        divide(1, 0)\n"
            ),
        },
        task=(
            "test_divide_by_zero is currently failing. Fix divide() in calc.py so it "
            "raises ValueError on division by zero, then run the tests and commit."
        ),
        acceptance_tests={
            "test_acceptance.py": (
                "import pytest\n\nfrom calc import divide\n\n\n"
                "def test_divide_by_zero_raises_value_error():\n"
                "    with pytest.raises(ValueError):\n"
                "        divide(1, 0)\n\n\n"
                "def test_divide_still_works():\n"
                "    assert divide(10, 2) == 5\n"
            ),
        },
    ),
    EvalTask(
        id="multi_file_symbol_search",
        files={
            "auth/service.py": (
                "class AuthService:\n    def login(self, username, password):\n"
                "        return username == 'admin' and password == 'secret'\n"
            ),
            "main.py": (
                "from auth.service import AuthService\n\n\n"
                "def handle_request(username, password):\n"
                "    return AuthService().login(username, password)\n"
            ),
            "test_auth.py": (
                "from auth.service import AuthService\n\n\n"
                "def test_login_success():\n"
                "    assert AuthService().login('admin', 'secret') is True\n\n\n"
                "def test_login_failure():\n"
                "    assert AuthService().login('admin', 'wrong') is False\n"
            ),
        },
        task=(
            "Find the login function (it's not in the top-level file) and add input "
            "validation: it should return False (not raise) if username or password "
            "is empty or None, instead of comparing directly. Add a test for this case "
            "in test_auth.py, run the tests, and commit."
        ),
        acceptance_tests={
            "test_acceptance.py": (
                "from auth.service import AuthService\n\n\n"
                "def test_login_rejects_empty_or_missing_credentials():\n"
                "    service = AuthService()\n"
                "    for username, password in [(None, 'secret'), ('', 'secret'), "
                "('admin', None), ('admin', '')]:\n"
                "        assert service.login(username, password) is False\n"
            ),
        },
    ),
]


_UTILITY_SPECS: list[tuple[str, str, str, str]] = [
    ("clamp", "clamp", "Bound a number inclusively between low and high; reject low > high.",
     "assert clamp(-2, 0, 10) == 0\nassert clamp(12, 0, 10) == 10\nassert clamp(4, 0, 10) == 4"),
    ("palindrome", "is_palindrome", "Check letters and digits case-insensitively while ignoring spaces and punctuation.",
     "assert is_palindrome('A man, a plan, a canal: Panama!') is True\nassert is_palindrome('robot') is False\nassert is_palindrome('') is True"),
    ("vowel_count", "count_vowels", "Count English vowels without regard to case.",
     "assert count_vowels('Education') == 5\nassert count_vowels('rhythm') == 0"),
    ("slugify", "slugify", "Make a lowercase URL slug from words, replacing runs of non-alphanumeric characters with one hyphen and trimming edge hyphens.",
     "assert slugify('  Hello, World!  ') == 'hello-world'\nassert slugify('A__B') == 'a-b'\nassert slugify('---') == ''"),
    ("chunked", "chunked", "Split a sequence into consecutive lists of size n; the final list may be shorter and n must be positive.",
     "assert chunked([1, 2, 3, 4, 5], 2) == [[1, 2], [3, 4], [5]]\nassert chunked([], 3) == []"),
    ("flatten_once", "flatten_once", "Flatten exactly one level of nested lists without recursively flattening deeper lists.",
     "assert flatten_once([[1, 2], [3], []]) == [1, 2, 3]\nassert flatten_once([1, [2, [3]]]) == [1, 2, [3]]"),
    ("median", "median", "Return the numeric median without mutating the input; reject an empty sequence.",
     "assert median([9, 1, 5]) == 5\nassert median([4, 1, 3, 2]) == 2.5"),
    ("rotate_left", "rotate_left", "Rotate a list left by k positions; support k larger than the list and empty lists.",
     "assert rotate_left([1, 2, 3, 4], 1) == [2, 3, 4, 1]\nassert rotate_left([1, 2, 3], 4) == [2, 3, 1]\nassert rotate_left([], 8) == []"),
    ("merge_counts", "merge_counts", "Add values for matching keys from two dictionaries without modifying either input.",
     "assert merge_counts({'a': 2, 'b': 1}, {'a': 3, 'c': 4}) == {'a': 5, 'b': 1, 'c': 4}"),
    ("format_duration", "format_duration", "Format a nonnegative integer number of seconds as H:MM:SS; reject negative values.",
     "assert format_duration(0) == '0:00:00'\nassert format_duration(3661) == '1:01:01'\nassert format_duration(59) == '0:00:59'"),
    ("parse_bool", "parse_bool", "Parse true/false, yes/no, and 1/0 strings case-insensitively; reject all other inputs.",
     "assert parse_bool(' YES ') is True\nassert parse_bool('0') is False\nassert parse_bool('True') is True"),
    ("normalize_whitespace", "normalize_whitespace", "Replace each run of whitespace with one ASCII space and strip both ends.",
     "assert normalize_whitespace('  one\\t two\\nthree ') == 'one two three'\nassert normalize_whitespace('') == ''"),
    ("hashtags", "extract_hashtags", "Return hashtag words in order without the # character; only letters, digits, and underscore belong to a tag.",
     "assert extract_hashtags('#AI and #code_review!') == ['AI', 'code_review']\nassert extract_hashtags('plain text') == []"),
    ("first_unique", "first_nonrepeating", "Return the first character occurring once, or None when every character repeats.",
     "assert first_nonrepeating('swiss') == 'w'\nassert first_nonrepeating('aabb') is None\nassert first_nonrepeating('') is None"),
    ("common_prefix", "common_prefix", "Return the longest shared prefix of a list of strings; return an empty string for no strings.",
     "assert common_prefix(['flower', 'flow', 'flight']) == 'fl'\nassert common_prefix(['dog', 'racecar']) == ''\nassert common_prefix([]) == ''"),
    ("word_frequency", "word_frequency", "Count case-insensitive words made of letters or digits, ignoring punctuation.",
     "assert word_frequency('Red, blue red!') == {'red': 2, 'blue': 1}\nassert word_frequency('') == {}"),
    ("mask_digits", "mask_digits", "Replace every decimal digit with * while preserving all other characters.",
     "assert mask_digits('Call 555-0123') == 'Call ***-****'\nassert mask_digits('no digits') == 'no digits'"),
    ("key_value_lines", "parse_key_value_lines", "Parse nonempty key=value lines, trim whitespace, ignore blank lines, and reject malformed or duplicate keys.",
     "assert parse_key_value_lines('a = 1\\nb= two ') == {'a': '1', 'b': 'two'}\nassert parse_key_value_lines('') == {}"),
    ("title_case", "title_case", "Capitalize the first character of each whitespace-separated word and lowercase the rest.",
     "assert title_case('hELLO wORLD') == 'Hello World'\nassert title_case('') == ''"),
    ("anagram", "is_anagram", "Compare two strings as case-insensitive letters/digits, ignoring whitespace and punctuation.",
     "assert is_anagram('Dormitory', 'Dirty room!!') is True\nassert is_anagram('hello', 'world') is False"),
    ("unique_order", "unique_in_order", "Remove duplicate values while preserving the first occurrence order.",
     "assert unique_in_order([3, 1, 3, 2, 1]) == [3, 1, 2]\nassert unique_in_order([]) == []"),
    ("group_length", "group_by_length", "Group strings by character length and preserve their input order within each group.",
     "assert group_by_length(['a', 'bb', 'c']) == {1: ['a', 'c'], 2: ['bb']}\nassert group_by_length([]) == {}"),
    ("safe_int", "safe_int", "Convert a string to int, returning the supplied default only for invalid input.",
     "assert safe_int('12') == 12\nassert safe_int('bad', 7) == 7\nassert safe_int('-3', 0) == -3"),
    ("celsius", "celsius_to_fahrenheit", "Convert Celsius to Fahrenheit using the standard formula.",
     "assert celsius_to_fahrenheit(0) == 32\nassert celsius_to_fahrenheit(100) == 212\nassert celsius_to_fahrenheit(-40) == -40"),
    ("fahrenheit", "fahrenheit_to_celsius", "Convert Fahrenheit to Celsius using the standard formula.",
     "assert fahrenheit_to_celsius(32) == 0\nassert fahrenheit_to_celsius(212) == 100\nassert fahrenheit_to_celsius(-40) == -40"),
    ("days_in_month", "days_in_month", "Return the number of days in a Gregorian calendar month and reject invalid month/year values.",
     "assert days_in_month(2, 2024) == 29\nassert days_in_month(2, 2023) == 28\nassert days_in_month(4, 2024) == 30"),
    ("leap_year", "is_leap_year", "Implement Gregorian leap-year rules, including century years.",
     "assert is_leap_year(2000) is True\nassert is_leap_year(1900) is False\nassert is_leap_year(2024) is True"),
    ("sum_digits", "sum_digits", "Return the sum of the decimal digits of an integer, treating negative values by absolute value.",
     "assert sum_digits(203) == 5\nassert sum_digits(-91) == 10\nassert sum_digits(0) == 0"),
    ("gcd", "gcd", "Return the nonnegative greatest common divisor for integer inputs, including zero.",
     "assert gcd(54, 24) == 6\nassert gcd(0, 9) == 9\nassert gcd(-8, 12) == 4"),
    ("lcm", "lcm", "Return the nonnegative least common multiple; return zero if either input is zero.",
     "assert lcm(4, 6) == 12\nassert lcm(0, 5) == 0\nassert lcm(-3, 7) == 21"),
    ("fibonacci", "fibonacci", "Return the first n Fibonacci numbers starting at 0; reject negative n.",
     "assert fibonacci(0) == []\nassert fibonacci(1) == [0]\nassert fibonacci(7) == [0, 1, 1, 2, 3, 5, 8]"),
    ("factorial", "factorial", "Compute factorial for nonnegative integers; reject negative values.",
     "assert factorial(0) == 1\nassert factorial(5) == 120"),
    ("binary_search", "binary_search", "Return the index of a target in a sorted list, or -1 if absent.",
     "assert binary_search([1, 3, 5, 7], 5) == 2\nassert binary_search([1, 3, 5, 7], 2) == -1\nassert binary_search([], 1) == -1"),
    ("insertion_index", "insertion_index", "Return the leftmost index where target can be inserted to keep a sorted list sorted.",
     "assert insertion_index([1, 3, 3, 8], 3) == 1\nassert insertion_index([1, 3], 2) == 1\nassert insertion_index([], 4) == 0"),
    ("merge_sorted", "merge_sorted", "Merge two sorted lists into a sorted list without modifying either input.",
     "assert merge_sorted([1, 4, 7], [2, 3, 8]) == [1, 2, 3, 4, 7, 8]\nassert merge_sorted([], [1]) == [1]"),
    ("brackets", "valid_brackets", "Check properly nested (), [], and {} brackets while ignoring non-bracket characters.",
     "assert valid_brackets('f([x])') is True\nassert valid_brackets('([)]') is False\nassert valid_brackets('abc') is True"),
    ("roman_to_int", "roman_to_int", "Convert canonical Roman numerals from I through MMMCMXCIX; return 0 for an empty string and reject malformed input.",
     "assert roman_to_int('IV') == 4\nassert roman_to_int('MCMXCIV') == 1994\nassert roman_to_int('') == 0"),
    ("parse_csv_line", "parse_csv_line", "Parse one CSV row with quoted commas and escaped double quotes using only the standard library.",
     "assert parse_csv_line('a,\"b,c\",d') == ['a', 'b,c', 'd']\nassert parse_csv_line('\"say \"\"hi\"\"\"') == ['say \"hi\"']"),
    ("format_bytes", "format_bytes", "Format a nonnegative byte count using base-1024 units B through TiB with at most one decimal place.",
     "assert format_bytes(0) == '0 B'\nassert format_bytes(1024) == '1 KB'\nassert format_bytes(1536) == '1.5 KB'"),
    ("normalize_email", "normalize_email", "Trim and lowercase an email address, returning None unless it has one @ and nonempty local and domain parts.",
     "assert normalize_email(' Alice@Example.com ') == 'alice@example.com'\nassert normalize_email('bad') is None"),
    ("merge_intervals", "merge_intervals", "Merge overlapping or touching integer intervals and return them sorted.",
     "assert merge_intervals([(5, 7), (1, 3), (3, 4)]) == [(1, 4), (5, 7)]\nassert merge_intervals([]) == []"),
    ("top_k", "top_k", "Return the k most frequent integers, ordered by descending frequency then ascending value; reject negative k.",
     "assert top_k([3, 1, 3, 2, 1, 3], 2) == [3, 1]\nassert top_k([2, 1], 0) == []"),
    ("rotate_matrix", "rotate_matrix", "Rotate a rectangular matrix 90 degrees clockwise, including empty and single-row matrices.",
     "assert rotate_matrix([[1, 2, 3], [4, 5, 6]]) == [[4, 1], [5, 2], [6, 3]]\nassert rotate_matrix([]) == []"),
    ("longest_word", "longest_word", "Return the first longest word made of letters; return an empty string when no words exist.",
     "assert longest_word('short longest longest!') == 'longest'\nassert longest_word('123 ...') == ''"),
    ("percent_change", "percent_change", "Return percentage change from old to new; reject old == 0.",
     "assert percent_change(100, 125) == 25\nassert percent_change(80, 60) == -25"),
    ("retry_delay", "retry_delay", "Return capped exponential backoff base * 2**attempt; reject negative attempts and nonpositive caps.",
     "assert retry_delay(0, base=1, cap=10) == 1\nassert retry_delay(3, base=1, cap=5) == 5"),
    ("moving_median", "moving_median", "Return the median for each full contiguous window of positive size; return [] when the window exceeds the input.",
     "assert moving_median([1, 9, 2, 8, 3], 3) == [2, 8, 3]\nassert moving_median([], 1) == []"),
    ("parse_duration", "parse_duration", "Parse a nonnegative duration string with optional integer h, m, and s components into total seconds.",
     "assert parse_duration('1h 2m 3s') == 3723\nassert parse_duration('90s') == 90\nassert parse_duration('') == 0"),
    ("dedupe_records", "dedupe_records", "Remove dictionaries with duplicate id values, keeping the first record and preserving order.",
     "assert dedupe_records([{'id': 1, 'v': 'a'}, {'id': 1, 'v': 'b'}, {'id': 2}]) == [{'id': 1, 'v': 'a'}, {'id': 2}]"),
]


def _utility_task(task_id: str, function: str, requirement: str, assertions: str) -> EvalTask:
    indented_assertions = assertions.replace("\n", "\n    ")
    return EvalTask(
        id=f"utility_{task_id}",
        files={
            "solution.py": "def marker():\n    return 'ready'\n",
            "test_solution.py": "from solution import marker\n\n\ndef test_starter_project():\n    assert marker() == 'ready'\n",
        },
        task=(
            f"Implement `{function}` in solution.py. {requirement} "
            "Add focused tests in test_solution.py, run pytest, and commit."
        ),
        acceptance_tests={
            "test_acceptance.py": (
                f"from solution import {function}\n\n\ndef test_acceptance():\n"
                f"    {indented_assertions}\n"
            ),
        },
    )


TASKS.extend(_utility_task(*spec) for spec in _UTILITY_SPECS)
