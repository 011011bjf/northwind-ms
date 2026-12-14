from types import SimpleNamespace

from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.errors import register_error_handlers
from app.security import require_write_key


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
