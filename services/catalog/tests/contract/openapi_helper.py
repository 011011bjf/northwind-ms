"""Valida respuestas reales contra specs/001-product-catalog/contracts/openapi.yaml."""

from functools import lru_cache
from pathlib import Path

import yaml
from jsonschema import Draft202012Validator

SPEC_PATH = (
    Path(__file__).resolve().parents[4] / "specs" / "001-product-catalog" / "contracts" / "openapi.yaml"
)


@lru_cache
def load_spec() -> dict:
    return yaml.safe_load(SPEC_PATH.read_text(encoding="utf-8"))


def _resolve(node: dict) -> dict:
    spec = load_spec()
    while "$ref" in node:
        target = spec
        for part in node["$ref"].lstrip("#/").split("/"):
            target = target[part]
        node = target
    return node


def validate_instance(schema_name: str, instance) -> None:
    schema = {"$ref": f"#/components/schemas/{schema_name}", "components": load_spec()["components"]}
    Draft202012Validator(schema).validate(instance)


def validate_response(response, path: str, method: str) -> None:
    """La respuesta debe usar un código declarado y un cuerpo que cumpla su esquema."""
    operation = load_spec()["paths"][path][method.lower()]
    declared = operation["responses"]
    assert str(response.status_code) in declared, (
        f"{method} {path}: el contrato no declara el código {response.status_code}"
    )
    definition = _resolve(declared[str(response.status_code)])
    content = definition.get("content", {}).get("application/json")
    if content is not None:
        validate_instance_schema(content["schema"], response.json())


def validate_instance_schema(schema_node: dict, instance) -> None:
    schema = dict(schema_node)
    schema["components"] = load_spec()["components"]
    Draft202012Validator(schema).validate(instance)
