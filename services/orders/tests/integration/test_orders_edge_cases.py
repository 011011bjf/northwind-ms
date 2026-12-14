import datetime as dt

from sqlalchemy import text

from app import schemas
from app.main import create_app
from fastapi.testclient import TestClient

LATE_EVENING_UTC = dt.datetime(2026, 12, 15, 2, 0, tzinfo=dt.timezone.utc)  # 21:00 del día 14 en Bogotá
VALID = {"customer_id": "ALFKI", "lines": [{"product_id": 1, "quantity": 1}]}


def test_order_created_in_the_evening_uses_the_local_date(
    settings, cache, db_engine, upstreams, write_headers, monkeypatch
):
    monkeypatch.setattr(schemas, "_utcnow", lambda: LATE_EVENING_UTC)
    local = settings.model_copy(update={"business_timezone": "America/Bogota"})
    try:
        with TestClient(create_app(local, cache, upstreams)) as client:
            ok = client.post("/orders", json={**VALID, "required_date": "2026-12-14"}, headers=write_headers)
            assert ok.status_code == 201
            assert ok.json()["order_date"] == "2026-12-14"
            late = client.post("/orders", json={**VALID, "required_date": "2026-12-13"}, headers=write_headers)
            assert late.status_code == 422
            assert late.json()["error"]["details"][0]["field"] == "required_date"
    finally:
        schemas.set_business_timezone("UTC")


def test_orders_without_lines_do_not_make_the_listing_inconsistent(client, make_order, db_engine):
    make_order(lines=[(1, "10.00", 2, "0")])
    with db_engine.begin() as conn:  # un pedido huérfano: no puede crearse por la API, solo por daño de datos
        conn.execute(
            text("INSERT INTO orders.orders (customer_id, order_date) VALUES ('ALFKI', '1996-07-05')")
        )
    body = client.get("/orders").json()
    assert body["total"] == len(body["items"]) == 2
    empty = [o for o in body["items"] if o["line_count"] == 0]
    assert len(empty) == 1 and empty[0]["total_amount"] == 0
