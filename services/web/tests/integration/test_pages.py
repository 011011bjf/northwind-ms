import pytest


def test_root_redirects_to_catalog(client):
    response = client.get("/", follow_redirects=False)
    assert response.status_code in (302, 307)
    assert response.headers["location"] == "/catalog"


@pytest.mark.parametrize("path", ["/catalog", "/customers", "/orders", "/config"])
def test_each_page_is_served_as_html_with_security_headers(client, path):
    response = client.get(path)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    csp = response.headers["content-security-policy"]
    assert "default-src 'self'" in csp
    assert "script-src 'self'" in csp
    assert "frame-ancestors 'none'" in csp
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["referrer-policy"] == "no-referrer"
    assert 'lang="es"' in response.text


def test_static_assets_are_served(client):
    assert client.get("/static/css/app.css").status_code == 200
    assert client.get("/static/js/common/dom.js").status_code == 200
    assert client.get("/static/js/common/missing.js").status_code == 404


@pytest.mark.parametrize("path", ["/docs", "/redoc", "/openapi.json"])
def test_the_interactive_docs_do_not_exist(client, path):
    assert client.get(path).status_code == 404


def test_health_does_not_call_any_service(client, upstream):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert not upstream.requests


def test_unknown_route_returns_the_error_envelope(client):
    response = client.get("/nada")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_a_500_still_carries_the_security_headers():
    from app.main import create_app
    from fastapi.testclient import TestClient
    from tests.conftest import make_settings

    app = create_app(make_settings())

    @app.get("/boom")
    def boom():
        raise RuntimeError("secreto interno")

    with TestClient(app, raise_server_exceptions=False) as test_client:
        response = test_client.get("/boom")
    assert response.status_code == 500
    assert "secreto interno" not in response.text
    assert response.headers["x-content-type-options"] == "nosniff"
    assert "default-src 'self'" in response.headers["content-security-policy"]
