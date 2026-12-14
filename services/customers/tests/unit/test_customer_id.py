import pytest

from app.schemas import CUSTOMER_ID_PATTERN, normalize_customer_id


@pytest.mark.parametrize("raw,expected", [("alfki", "ALFKI"), (" AlFkI ", "ALFKI"), ("ALFKI", "ALFKI"), ("a1b2c", "A1B2C")])
def test_ascii_codes_are_uppercased_and_trimmed(raw, expected):
    assert normalize_customer_id(raw) == expected


@pytest.mark.parametrize("raw", ["ABCß", "alfkı", "ＡＬＦＫＩ", "café!", "ßABC"])
def test_non_ascii_codes_are_left_untouched_so_the_pattern_rejects_them(raw):
    assert normalize_customer_id(raw) == raw.strip()
    assert not CUSTOMER_ID_PATTERN.fullmatch(normalize_customer_id(raw))


def test_unicode_whitespace_is_trimmed_before_checking_ascii():
    assert normalize_customer_id(" alfki ") == "ALFKI"
