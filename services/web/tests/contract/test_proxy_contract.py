"""Lo que `web` reenvía existe en los contratos OpenAPI de los servicios (specs 001–003)."""

import re
from functools import lru_cache
from pathlib import Path

import pytest
import yaml
from app.allowlist import ALLOWED
from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[4]
SPECS = {
    "catalog": ROOT / "specs" / "001-product-catalog" / "contracts" / "openapi.yaml",
    "customers": ROOT / "specs" / "002-customers" / "contracts" / "openapi.yaml",
    "orders": ROOT / "specs" / "003-orders" / "contracts" / "openapi.yaml",
}


@lru_cache
def load(service: str) -> dict:
    return yaml.safe_load(SPECS[service].read_text(encoding="utf-8"))


def normalize(template: str) -> str:
    return re.sub(r"\{[^}]+\}", "{}", template)


def validate(service: str, schema_name: str, instance) -> list[str]:
    spec = load(service)
    schema = {"$ref": f"#/components/schemas/{schema_name}", "components": spec["components"]}
    return [e.message for e in Draft202012Validator(schema).iter_errors(instance)]


def operations():
    return [(service, route.method, route.template) for service, routes in ALLOWED.items() for route in routes]


@pytest.mark.parametrize(("service", "method", "template"), operations())
def test_every_forwarded_operation_exists_in_the_service_contract(service, method, template):
    paths = {normalize(path): item for path, item in load(service)["paths"].items()}
    assert normalize(template) in paths, f"{service} no declara {template}"
    assert method.lower() in paths[normalize(template)], f"{service} no declara {method} {template}"


@pytest.mark.parametrize("service", SPECS)
def test_health_endpoints_used_by_the_diagnostics_exist(service):
    paths = load(service)["paths"]
    assert "get" in paths["/health"]
    assert "get" in paths["/health/ready"]


SAMPLES = [
    ("catalog", "CategoryCreate", {"category_name": "Bebidas", "description": "x"}),
    ("catalog", "SupplierCreate", {"company_name": "Proveedor SA", "city": "Quito"}),
    ("catalog", "ProductCreate", {"product_name": "Té", "supplier_id": 1, "category_id": 1, "unit_price": 10.5, "discontinued": False}),
    ("catalog", "ProductUpdate", {"unit_price": 12, "discontinued": True}),
    ("customers", "CustomerCreate", {"customer_id": "ABCDE", "company_name": "Empresa", "country": "Ecuador"}),
    ("customers", "CustomerUpdate", {"phone": "0999999999"}),
    ("orders", "OrderCreate", {"customer_id": "ABCDE", "lines": [{"product_id": 1, "quantity": 2, "discount": 0.1}], "freight": 3.5}),
]


@pytest.mark.parametrize(("service", "schema", "body"), SAMPLES)
def test_example_bodies_sent_by_the_pages_validate_against_the_contract(service, schema, body):
    assert validate(service, schema, body) == []


def test_error_envelopes_of_web_follow_the_services_error_schema(client, upstream):
    responses = [
        client.get("/api/catalog/health"),
        client.delete("/api/catalog/products/3"),
        client.post("/api/catalog/categories", content=b"x", headers={"Content-Type": "text/plain"}),
    ]
    for response in responses:
        assert validate("catalog", "Error", response.json()) == []
