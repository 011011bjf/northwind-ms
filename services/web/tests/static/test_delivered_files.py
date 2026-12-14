"""Comprobaciones sobre todo lo que `web` entrega al navegador (SC-005, SC-008, FR-002, FR-017)."""

import re
from pathlib import Path

import pytest

STATIC = Path(__file__).resolve().parents[2] / "static"
APP = Path(__file__).resolve().parents[2] / "app"
FILES = [p for p in STATIC.rglob("*") if p.is_file()]
TEXT = [p for p in FILES if p.suffix in {".html", ".js", ".mjs", ".css", ".svg", ".json"}]
HTML = [p for p in FILES if p.suffix == ".html"]
JS = [p for p in FILES if p.suffix in {".js", ".mjs"}]

FORBIDDEN_JS = [
    "innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(", "new Function", "setTimeout(\"", "javascript:",
]


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_there_are_delivered_files():
    assert HTML and JS, "no hay páginas ni módulos que revisar"


@pytest.mark.parametrize("path", JS, ids=lambda p: p.name)
def test_javascript_never_builds_markup_from_strings(path):
    text = read(path)
    for token in FORBIDDEN_JS:
        assert token not in text, f"{path.name} usa {token}"


@pytest.mark.parametrize("path", HTML, ids=lambda p: p.name)
def test_html_has_no_inline_script_style_or_handlers(path):
    text = read(path)
    assert not re.search(r"<script(?![^>]*\bsrc=)[^>]*>", text), "script en línea"
    assert not re.search(r"<style[\s>]", text), "estilo en línea"
    assert not re.search(r"\sstyle\s*=", text), "atributo style"
    assert not re.search(r"\son[a-z]+\s*=", text, re.IGNORECASE), "manejador en línea"
    assert 'lang="es"' in text
    assert not re.search(r'type\s*=\s*["\']password', text, re.IGNORECASE), "no hay login"


@pytest.mark.parametrize("path", TEXT, ids=lambda p: p.name)
def test_no_external_resources(path):
    assert not re.search(r"https?://", read(path)), f"{path.name} referencia un recurso externo"
    assert "//cdn" not in read(path)


@pytest.mark.parametrize("path", [p for p in TEXT if p.suffix == ".js"], ids=lambda p: p.name)
def test_javascript_does_not_use_storage_for_secrets_or_keys(path):
    text = read(path).lower()
    assert "x-api-key" not in text
    assert "write_api_key" not in text


def test_no_write_key_value_in_delivered_files_or_sources():
    from tests.conftest import KEYS

    pattern_keys = [value for value in KEYS.values()]
    for path in [*TEXT, *APP.rglob("*.py")]:
        text = read(path)
        for key in pattern_keys:
            assert key not in text, f"{path.name} contiene una clave"


def test_scripts_are_loaded_from_self_only():
    for path in HTML:
        for src in re.findall(r'<script[^>]*\bsrc="([^"]+)"', read(path)):
            assert src.startswith("/static/"), f"{path.name}: {src}"
