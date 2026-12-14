import pytest

from app.concurrency import etag_for, parse_if_match
from app.errors import AppError


def test_etag_is_quoted_version():
    assert etag_for(3) == '"3"'


@pytest.mark.parametrize("header,expected", [('"3"', 3), ("3", 3), ('W/"7"', 7), (' "12" ', 12)])
def test_parses_valid_if_match(header, expected):
    assert parse_if_match(header) == expected


@pytest.mark.parametrize("header", [None, "", "   "])
def test_missing_if_match_is_428(header):
    with pytest.raises(AppError) as excinfo:
        parse_if_match(header)
    assert excinfo.value.status_code == 428


@pytest.mark.parametrize("header", ['"abc"', '"-1"', "*", '"1.5"'])
def test_malformed_if_match_is_412(header):
    with pytest.raises(AppError) as excinfo:
        parse_if_match(header)
    assert excinfo.value.status_code == 412
