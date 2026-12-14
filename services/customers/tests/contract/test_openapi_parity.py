"""La app y specs/002-customers/contracts/openapi.yaml deben declarar lo mismo."""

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


def _contract_operations():
    for path, item in load_spec()["paths"].items():
        for method, operation in item.items():
            if method in HTTP_METHODS:
                yield path, method, operation


def test_app_and_contract_declare_same_operations():
    in_app = _operations(_app().openapi()["paths"])
    in_contract = _operations(load_spec()["paths"])
    assert in_app == in_contract, {"solo_en_app": in_app - in_contract, "solo_en_contrato": in_contract - in_app}


def test_success_codes_match():
    app_paths = _app().openapi()["paths"]
    for path, method, operation in _contract_operations():
        app_success = {c for c in app_paths[path][method]["responses"] if c.startswith("2")}
        contract_success = {c for c in operation["responses"] if c.startswith("2")}
        assert app_success == contract_success, f"{method.upper()} {path}"


# FastAPI anuncia 422 en toda ruta con parámetros, pero aquí el código de la ruta es un texto libre:
# uno mal formado se trata como inexistente (404, research.md punto 2) y nunca produce 422.
NEVER_VALIDATION_ERROR = {("/customers/{customer_id}", "get")}


def test_contract_declares_validation_error_wherever_the_app_does():
    app_paths = _app().openapi()["paths"]
    for path, method, operation in _contract_operations():
        if (path, method) in NEVER_VALIDATION_ERROR:
            assert "422" not in operation["responses"], f"{method.upper()} {path} declara un 422 imposible"
        elif "422" in app_paths[path][method]["responses"]:
            assert "422" in operation["responses"], f"{method.upper()} {path} no declara 422"


def test_operations_declare_the_error_codes_the_service_returns():
    contract = load_spec()["paths"]
    for method in ("get",):
        assert {"422", "500", "503"} <= set(contract["/customers"][method]["responses"])
    assert {"401", "409", "422", "500", "503"} <= set(contract["/customers"]["post"]["responses"])
    assert {"404", "500", "503"} <= set(contract["/customers/{customer_id}"]["get"]["responses"])
    assert {"401", "404", "412", "422", "428", "500", "503"} <= set(
        contract["/customers/{customer_id}"]["patch"]["responses"]
    )


def _params(operation: dict, spec: dict) -> dict[str, dict]:
    found = {}
    for param in operation.get("parameters", []):
        if "$ref" in param:
            param = spec["components"]["parameters"][param["$ref"].rsplit("/", 1)[1]]
        found[param["name"]] = param["schema"]
    return found


def _non_null(schema: dict) -> dict:
    """Los parámetros opcionales de FastAPI llegan como `anyOf: [<tipo>, null]`."""
    branches = [b for b in schema.get("anyOf", []) if b.get("type") != "null"]
    return branches[0] if branches else schema


def test_pagination_and_filter_limits_match_the_app():
    spec = load_spec()
    app_params = {
        p["name"]: _non_null(p["schema"])
        for p in _app().openapi()["paths"]["/customers"]["get"]["parameters"]
    }
    contract_params = _params(spec["paths"]["/customers"]["get"], spec)
    assert set(contract_params) == set(app_params)
    for name, schema in contract_params.items():
        for bound in ("minimum", "maximum", "maxLength"):
            assert schema.get(bound) == app_params[name].get(bound), f"{name}.{bound}"
