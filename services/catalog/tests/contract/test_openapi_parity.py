"""La app y specs/001-product-catalog/contracts/openapi.yaml deben declarar las mismas operaciones."""

from app.config import Settings
from app.main import create_app
from tests.contract.openapi_helper import load_spec

HTTP_METHODS = {"get", "post", "patch", "put", "delete"}


def _operations(paths: dict) -> set[tuple[str, str]]:
    return {(path, method) for path, item in paths.items() for method in item if method in HTTP_METHODS}


def _app():
    settings = Settings(
        database_url="postgresql+psycopg://u:p@127.0.0.1:1/x", redis_url="redis://127.0.0.1:1/0", write_api_key="k"
    )
    return create_app(settings)


def test_app_and_contract_declare_same_operations():
    in_app = _operations(_app().openapi()["paths"])
    in_contract = _operations(load_spec()["paths"])
    assert in_app == in_contract, {"solo_en_app": in_app - in_contract, "solo_en_contrato": in_contract - in_app}


def test_success_codes_match():
    app_paths = _app().openapi()["paths"]
    for path, item in load_spec()["paths"].items():
        for method, operation in item.items():
            if method not in HTTP_METHODS:
                continue
            app_success = {c for c in app_paths[path][method]["responses"] if c.startswith("2")}
            contract_success = {c for c in operation["responses"] if c.startswith("2")}
            assert app_success == contract_success, f"{method.upper()} {path}"


def test_write_operations_declare_the_error_codes_the_service_returns():
    contract = load_spec()["paths"]
    for path in ("/products", "/categories", "/suppliers"):
        assert {"401", "422", "503", "500"} <= set(contract[path]["post"]["responses"])
    for path in ("/products/{product_id}", "/categories/{category_id}", "/suppliers/{supplier_id}"):
        assert {"401", "404", "412", "428", "503"} <= set(contract[path]["patch"]["responses"])


def test_contract_declares_validation_error_wherever_the_app_does():
    app_paths = _app().openapi()["paths"]
    for path, item in load_spec()["paths"].items():
        for method, operation in item.items():
            if method not in HTTP_METHODS or "422" not in app_paths[path][method]["responses"]:
                continue
            assert "422" in operation["responses"], f"{method.upper()} {path} no declara 422"
