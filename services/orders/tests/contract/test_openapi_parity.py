"""La app y specs/003-orders/contracts/openapi.yaml deben declarar lo mismo."""

from app.config import Settings
from app.main import create_app
from tests.contract.openapi_helper import load_spec

HTTP_METHODS = {"get", "post", "patch", "put", "delete"}


def _operations(paths: dict) -> set[tuple[str, str]]:
    return {(path, method) for path, item in paths.items() for method in item if method in HTTP_METHODS}


def _app():
    settings = Settings(
        database_url="postgresql+psycopg://u:p@127.0.0.1:1/x",
        redis_url="redis://127.0.0.1:1/0",
        write_api_key="k",
        customers_base_url="http://127.0.0.1:1",
        catalog_base_url="http://127.0.0.1:2",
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


def test_contract_declares_validation_error_wherever_the_app_does():
    app_paths = _app().openapi()["paths"]
    for path, method, operation in _contract_operations():
        if "422" in app_paths[path][method]["responses"]:
            assert "422" in operation["responses"], f"{method.upper()} {path} no declara 422"


def test_operations_declare_the_error_codes_the_service_returns():
    contract = load_spec()["paths"]
    assert {"422", "500", "503"} <= set(contract["/orders"]["get"]["responses"])
    assert {"401", "422", "500", "503"} <= set(contract["/orders"]["post"]["responses"])
    assert {"404", "422", "500", "503"} <= set(contract["/orders/{order_id}"]["get"]["responses"])
    assert "503" in contract["/health/ready"]["get"]["responses"]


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


def test_query_parameters_and_limits_match_the_app():
    spec = load_spec()
    app_params = {
        p["name"]: _non_null(p["schema"])
        for p in _app().openapi()["paths"]["/orders"]["get"]["parameters"]
    }
    contract_params = _params(spec["paths"]["/orders"]["get"], spec)
    assert set(contract_params) == set(app_params) == {"limit", "offset", "customer_id", "date_from", "date_to"}
    for name, schema in contract_params.items():
        for bound in ("minimum", "maximum", "pattern", "format"):
            assert schema.get(bound) == app_params[name].get(bound), f"{name}.{bound}"


def test_request_bodies_have_the_same_fields_and_limits():
    spec = load_spec()
    app_schemas = _app().openapi()["components"]["schemas"]
    for name in ("OrderCreate", "OrderLineCreate"):
        contract_fields = set(spec["components"]["schemas"][name]["properties"])
        assert contract_fields == set(app_schemas[name]["properties"]), name
    assert spec["components"]["schemas"]["OrderCreate"]["properties"]["lines"]["maxItems"] == 100
    assert app_schemas["OrderCreate"]["properties"]["lines"]["maxItems"] == 100
    assert app_schemas["OrderCreate"]["properties"]["lines"]["minItems"] == 1
