from types import SimpleNamespace

from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.errors import register_error_handlers
from pydantic import BaseModel

from app.security import install_write_key_guard, require_write_key


def _client() -> TestClient:
    app = FastAPI()
    app.state.settings = SimpleNamespace(write_api_key=SecretStr("clave-correcta"))
    register_error_handlers(app)

    @app.post("/write", dependencies=[Depends(require_write_key)])
    def write() -> dict[str, str]:
        return {"ok": "yes"}

    return TestClient(app)


def test_accepts_valid_key():
    assert _client().post("/write", headers={"X-API-Key": "clave-correcta"}).status_code == 200


def test_rejects_missing_key():
    response = _client().post("/write")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthorized"


def test_rejects_invalid_key():
    assert _client().post("/write", headers={"X-API-Key": "otra"}).status_code == 401


def test_rejects_non_ascii_key_without_error():
    assert _client().post("/write", headers={"X-API-Key": "clavé".encode("utf-8")}).status_code == 401


# ---------- La clave se comprueba antes de leer el cuerpo ----------


class _Item(BaseModel):
    name: str


def _guarded_client() -> TestClient:
    app = FastAPI()
    app.state.settings = SimpleNamespace(write_api_key=SecretStr("clave-correcta"))
    register_error_handlers(app)
    install_write_key_guard(app)

    @app.post("/items", dependencies=[Depends(require_write_key)])
    def create(item: _Item) -> dict[str, str]:
        return {"ok": item.name}

    @app.get("/items")
    def read() -> dict[str, str]:
        return {"ok": "read"}

    return TestClient(app)


_JSON = {"Content-Type": "application/json"}
_GOOD_KEY = {"X-API-Key": "clave-correcta"}


def test_malformed_json_without_key_is_401_not_422():
    response = _guarded_client().post("/items", content="{no es json", headers=_JSON)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthorized"


def test_invalid_body_without_key_is_401_not_422():
    assert _guarded_client().post("/items", json={"otro": 1}).status_code == 401


def test_invalid_key_wins_over_a_valid_body():
    response = _guarded_client().post("/items", json={"name": "x"}, headers={"X-API-Key": "otra"})
    assert response.status_code == 401


def test_malformed_json_with_a_valid_key_is_422():
    response = _guarded_client().post("/items", content="{no es json", headers={**_JSON, **_GOOD_KEY})
    assert response.status_code == 422


def test_valid_key_and_body_pass_through():
    response = _guarded_client().post("/items", json={"name": "x"}, headers=_GOOD_KEY)
    assert response.status_code == 200


def test_reads_never_need_the_key():
    assert _guarded_client().get("/items").status_code == 200


def test_any_write_method_without_key_is_401_even_on_unknown_routes():
    client = _guarded_client()
    assert client.delete("/items").status_code == 401
    assert client.patch("/no-existe", json={}).status_code == 401
    assert client.get("/no-existe").status_code == 404
