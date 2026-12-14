"""Contratos de los servicios que `orders` consume (Principio V).

Se leen los `openapi.yaml` de `customers` y de `catalog` y se comprueba que lo que `orders` espera
de ellos sigue declarado, y que las respuestas simuladas de los tests cumplen esos esquemas. Si uno
de esos contratos cambia, estos tests fallan antes de que falle la integración real.
"""

from pathlib import Path

import pytest
import yaml
from jsonschema import Draft202012Validator, ValidationError

from tests.fakes import FakeServices, customer_body, product_body

SPECS = Path(__file__).resolve().parents[4] / "specs"
CUSTOMERS = yaml.safe_load((SPECS / "002-customers" / "contracts" / "openapi.yaml").read_text(encoding="utf-8"))
CATALOG = yaml.safe_load((SPECS / "001-product-catalog" / "contracts" / "openapi.yaml").read_text(encoding="utf-8"))


def _resolve(spec: dict, ref: str) -> dict:
    node = spec
    for part in ref.lstrip("#/").split("/"):
        node = node[part]
    return node


def _properties(spec: dict, schema: dict) -> dict:
    """Propiedades declaradas de un esquema, siguiendo `$ref` y `allOf`."""
    if "$ref" in schema:
        return _properties(spec, _resolve(spec, schema["$ref"]))
    found = dict(schema.get("properties", {}))
    for part in schema.get("allOf", []):
        found.update(_properties(spec, part))
    return found


def _validate(spec: dict, schema_name: str, instance) -> None:
    schema = {"$ref": f"#/components/schemas/{schema_name}", "components": spec["components"]}
    Draft202012Validator(schema).validate(instance)


def _operation(spec: dict, path: str) -> dict:
    return spec["paths"][path]["get"]


@pytest.mark.parametrize("spec,path", [(CUSTOMERS, "/customers/{customer_id}"), (CATALOG, "/products/{product_id}")])
def test_consulted_operations_declare_200_and_404(spec, path):
    responses = _operation(spec, path)["responses"]
    assert "200" in responses and "404" in responses


def test_customer_response_declares_the_code_orders_reads():
    ref = _operation(CUSTOMERS, "/customers/{customer_id}")["responses"]["200"]["content"]["application/json"]["schema"]
    props = _properties(CUSTOMERS, ref)
    assert props["customer_id"]["type"] == "string"
    assert "customer_id" in _resolve(CUSTOMERS, "#/components/schemas/Customer")["required"]


def test_product_response_declares_price_and_discontinued_status():
    """Declarados con su tipo; el contrato de `catalog` no los marca como obligatorios (research.md §8),
    por eso el cliente de `orders` trata su ausencia como fallo del servicio."""
    ref = _operation(CATALOG, "/products/{product_id}")["responses"]["200"]["content"]["application/json"]["schema"]
    props = _properties(CATALOG, ref)
    assert props["unit_price"]["type"] == "number"
    assert props["discontinued"]["type"] == "boolean"


def test_path_parameters_match_what_orders_sends():
    customer_param = CUSTOMERS["paths"]["/customers/{customer_id}"]["parameters"][0]
    assert customer_param["in"] == "path" and customer_param["schema"]["type"] == "string"
    product_param = CATALOG["paths"]["/products/{product_id}"]["parameters"][0]
    assert product_param["schema"]["type"] == "integer" and product_param["schema"]["minimum"] == 1


def test_simulated_customer_and_product_responses_validate_against_the_contracts():
    _validate(CUSTOMERS, "Customer", customer_body())
    _validate(CATALOG, "ProductDetail", product_body(1, 18.0))
    _validate(CATALOG, "ProductDetail", product_body(5, 21.35, discontinued=True))
    fake = FakeServices()
    for body in (*fake.products.values(), *fake.customers.values()):
        assert isinstance(body, dict)
    for body in fake.products.values():
        _validate(CATALOG, "ProductDetail", body)
    for body in fake.customers.values():
        _validate(CUSTOMERS, "Customer", body)


def test_simulated_not_found_matches_the_error_schema():
    error = {"error": {"code": "not_found", "message": "no existe"}}
    _validate(CUSTOMERS, "Error", error)
    _validate(CATALOG, "Error", error)


def test_a_product_that_breaks_the_contract_is_detected():
    broken = product_body(1)
    broken["unit_price"] = "18"
    with pytest.raises(ValidationError):
        _validate(CATALOG, "ProductDetail", broken)
