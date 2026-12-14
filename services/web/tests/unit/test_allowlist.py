import pytest
from app.allowlist import ALLOWED, resolve

PROXY = {
    "catalog": [
        ("GET", "/products"), ("GET", "/products/3"), ("POST", "/products"), ("PATCH", "/products/3"),
        ("GET", "/categories"), ("GET", "/categories/3"), ("POST", "/categories"), ("PATCH", "/categories/3"),
        ("GET", "/suppliers"), ("GET", "/suppliers/3"), ("POST", "/suppliers"), ("PATCH", "/suppliers/3"),
    ],
    "customers": [
        ("GET", "/customers"), ("GET", "/customers/ALFKI"), ("POST", "/customers"), ("PATCH", "/customers/ALFKI"),
    ],
    "orders": [("GET", "/orders"), ("GET", "/orders/10248"), ("POST", "/orders")],
}


def test_the_closed_list_has_nineteen_operations():
    assert sum(len(items) for items in PROXY.values()) == 19
    assert sum(len(routes) for routes in ALLOWED.values()) == 19


@pytest.mark.parametrize(("service", "method", "path"), [(s, m, p) for s, ops in PROXY.items() for m, p in ops])
def test_allowed_operations_are_accepted(service, method, path):
    assert resolve(service, method, path).status == "ok"


@pytest.mark.parametrize(
    ("service", "path"),
    [
        ("catalog", "/health"), ("catalog", "/health/ready"), ("catalog", "/docs"), ("catalog", "/openapi.json"),
        ("catalog", "/products/abc"), ("catalog", "/products/1/extra"), ("catalog", "/products/"),
        ("catalog", "/products/%32"), ("catalog", "/products/../categories"), ("catalog", "//products"),
        ("catalog", "/products/١٢"), ("catalog", "/products/99999999999"),
        ("customers", "/customers/ABCD"), ("customers", "/customers/ABCDEF"), ("customers", "/customers/AB-DE"),
        ("orders", "/orders/x"), ("orders", "/health"), ("orders", ""), ("nope", "/products"),
    ],
)
def test_unlisted_paths_are_not_found(service, path):
    assert resolve(service, "GET", path).status == "not_found"


@pytest.mark.parametrize(
    ("service", "method", "path"),
    [
        ("catalog", "DELETE", "/products/3"), ("catalog", "PUT", "/products/3"), ("catalog", "PATCH", "/products"),
        ("orders", "PATCH", "/orders/3"), ("orders", "DELETE", "/orders/3"), ("orders", "POST", "/orders/3"),
        ("customers", "DELETE", "/customers/ALFKI"), ("customers", "POST", "/customers/ALFKI"),
    ],
)
def test_known_paths_with_other_methods_are_not_allowed(service, method, path):
    result = resolve(service, method, path)
    assert result.status == "method_not_allowed"
    assert result.allowed


def test_customer_id_is_case_insensitive_alphanumeric():
    assert resolve("customers", "GET", "/customers/alfki").status == "ok"
