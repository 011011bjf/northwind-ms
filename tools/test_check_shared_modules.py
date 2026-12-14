"""Tests del chequeo de copias compartidas (tools/check_shared_modules.py)."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import check_shared_modules as chk

CACHE = '''"""Caché de {name}."""
logger = logging.getLogger("{name}.cache")
_PREFIX = "{name}"
# Cumple FR-{fr}.
'''

ERRORS = '''class AppError(Exception):
    pass


DB_RETRY_AFTER_SECONDS = 5


{extra}def error_body(code):
    return {{"error": code}}
'''

DEPENDENCY = '''def dependency_unavailable(service: str):
    """Solo orders."""
    return service


'''

SEED = '''import re


def _skip_whitespace(sql, pos):
    return pos


def _read_values(sql, pos, table):
    return [], pos


def _{name}(v):
    return v
'''


def write(root: Path, service: str, relative: str, content: str) -> None:
    path = root / "services" / service / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


@pytest.fixture
def repo(tmp_path):
    for i, service in enumerate(chk.SERVICES):
        write(tmp_path, service, "app/cache.py", CACHE.format(name=service, fr=10 + i))
        write(tmp_path, service, "app/errors.py", ERRORS.format(extra=""))
        write(tmp_path, service, "app/seed.py", SEED.format(name=service))
    return tmp_path


def test_identical_copies_pass_even_with_different_service_names_and_requirement_ids(repo, capsys):
    assert chk.main(repo) == 0
    assert "OK" in capsys.readouterr().out


def test_a_diverging_copy_is_reported_with_a_diff(repo, capsys):
    write(repo, "orders", "app/cache.py", CACHE.format(name="orders", fr=1) + "RETRY = 99\n")
    assert chk.main(repo) == 1
    out = capsys.readouterr().out
    assert "RETRY = 99" in out and "orders/app/cache.py" in out


def test_a_fix_applied_to_only_one_service_is_detected(repo):
    write(repo, "catalog", "app/errors.py", ERRORS.format(extra="").replace("= 5", "= 10"))
    assert chk.main(repo) == 1


def test_the_registered_extra_block_is_allowed(repo):
    write(repo, "orders", "app/errors.py", ERRORS.format(extra=DEPENDENCY))
    assert chk.main(repo) == 0


def test_an_unregistered_extra_block_is_not_allowed(repo):
    write(repo, "orders", "app/errors.py", ERRORS.format(extra="def surprise():\n    pass\n\n\n"))
    assert chk.main(repo) == 1


def test_a_file_missing_in_some_services_is_compared_among_those_that_have_it(repo):
    write(repo, "catalog", "app/concurrency.py", "def etag_for(v):\n    return v  # catalog\n")
    write(repo, "customers", "app/concurrency.py", "def etag_for(v):\n    return v  # customers\n")
    assert chk.main(repo) == 0  # orders no lo tiene


def test_the_seed_parser_block_is_compared_but_other_seed_code_is_not(repo):
    assert chk.main(repo) == 0  # `_catalog` / `_customers` / `_orders` difieren y no importan
    write(repo, "customers", "app/seed.py", SEED.format(name="customers").replace("return [], pos", "return [1], pos"))
    assert chk.main(repo) == 1


def test_line_endings_and_trailing_spaces_do_not_count(repo):
    text = CACHE.format(name="orders", fr=12).replace("\n", "  \r\n")
    (repo / "services" / "orders" / "app" / "cache.py").write_bytes(text.encode("utf-8"))  # sin traducir saltos
    assert chk.main(repo) == 0


def test_no_services_found_is_an_error(tmp_path):
    assert chk.main(tmp_path) == 2


def test_the_real_repository_has_no_drift():
    assert chk.main() == 0
