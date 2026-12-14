# Implementation Plan: Pedidos

**Branch**: `003-orders` | **Date**: 2026-12-14 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/003-orders/spec.md`

## Summary

Servicio `orders`: API REST para consultar, listar y crear pedidos de Northwind con sus líneas.
Lectura abierta; creación protegida con una clave compartida en `X-API-Key` (FR-010). Al crear un
pedido el servicio valida el cliente consultando a `customers` y cada producto (existencia, estado
y precio vigente) consultando a `catalog`, siempre por REST (Principio II). La cabecera y las líneas
se guardan en una sola transacción con el precio copiado (FR-006, FR-008, FR-009). Las consultas no
dependen de los otros servicios (FR-011). Los listados se cachean en Redis con TTL corto. Los datos
viven en el esquema `orders` de PostgreSQL con el usuario `orders_svc`, y la carga inicial sale de
`northwind.sql` (solo pedidos y líneas). Misma forma y convenciones que `catalog` y `customers`;
la novedad es el cliente HTTP hacia los otros dos servicios. Decisiones en [research.md](research.md).

## Technical Context

**Language/Version**: Python 3.12

**Primary Dependencies**: FastAPI, SQLAlchemy 2 (síncrono) con psycopg 3, Alembic, pydantic-settings, redis-py, httpx (cliente hacia `customers` y `catalog`), uvicorn

**Storage**: PostgreSQL 192.168.254.10, esquema `orders`, usuario `orders_svc`; Redis 192.168.254.135 (solo caché de listados, claves con prefijo `orders:`)

**Testing**: pytest, httpx (`TestClient` y `MockTransport`), fakeredis; integración contra un PostgreSQL de pruebas indicado por `TEST_DATABASE_URL` (o uno embebido); contratos de los servicios consumidos verificados contra sus `openapi.yaml`

**Target Platform**: contenedor Docker en Linux, host 192.168.254.50, puerto publicado 8002 (8000 es `catalog`, 8001 es `customers`)

**Project Type**: web-service (un microservicio)

**Performance Goals**: p95 < 1 s en listado y detalle con el historial completo (SC-002); p95 < 2 s en la creación, validación con los otros servicios incluida (SC-003)

**Constraints**: sin secretos en git; toda configuración, incluidas las URL de los otros servicios, por variables de entorno; Redis caído NO MUST tumbar el servicio; PostgreSQL caído se responde con 503 sin tumbar el proceso (SC-008); `customers` o `catalog` caídos o lentos: lecturas intactas y creación con 503 en menos de 5 s (SC-007); ningún error expone trazas, credenciales ni URL internas

**Scale/Scope**: dataset Northwind: 830 pedidos y 2 155 líneas; 2 tablas; 3 operaciones HTTP de negocio (listar, crear, consultar) más `/health` y `/health/ready` (5 en total)

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principio | Cumplimiento | Estado |
|-----------|--------------|--------|
| I. Un servicio por responsabilidad | Solo `orders`, un dominio (pedidos y sus líneas); no importa código de `catalog` ni de `customers` | Pasa |
| II. Aislamiento de datos y comunicación | Esquema `orders` y usuario `orders_svc` con privilegios solo sobre ese esquema. `customer_id` y `product_id` son valores sin clave foránea (no hay claves entre esquemas). Cliente y productos se consultan solo por REST | Pasa |
| III. SQLAlchemy 2 + Alembic + pydantic-settings | Modelos 2.0, migraciones propias (`alembic_version` dentro del esquema), `Settings` validado al arranque | Pasa |
| IV. Config y secretos por entorno | `DATABASE_URL`, `REDIS_URL`, `WRITE_API_KEY`, `CUSTOMERS_BASE_URL` y `CATALOG_BASE_URL` por entorno; solo `.env.example` ficticio; `.env` en `.gitignore`; ninguna IP en el código | Pasa |
| V. Contrato operativo mínimo | `/health`, Dockerfile y pytest; tests de contrato del propio servicio y de las respuestas consumidas de `customers` y `catalog` | Pasa |
| Stack e infraestructura | Direcciones inyectadas por entorno, no en código | Pasa |

Sin violaciones; la sección Complexity Tracking no aplica. Re-evaluación tras el diseño (Fase 1): sigue sin violaciones.

## Project Structure

### Documentation (this feature)

```text
specs/003-orders/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   └── openapi.yaml
├── checklists/
│   └── requirements.md
└── tasks.md             # lo genera /speckit-tasks
```

### Source Code (repository root)

```text
services/orders/
├── Dockerfile
├── .dockerignore
├── .env.example
├── .gitignore
├── pyproject.toml
├── alembic.ini
├── alembic/
│   ├── env.py
│   └── versions/
├── app/
│   ├── main.py              # creación de la app, routers, manejo de errores
│   ├── config.py            # Settings (pydantic-settings)
│   ├── db.py                # engine y sesión
│   ├── security.py          # verificación de X-API-Key
│   ├── errors.py            # sobre de error y manejadores (422, 503, 500)
│   ├── cache.py             # caché de listados en Redis (falla en abierto)
│   ├── clients.py           # clientes HTTP de customers y catalog (timeouts, errores)
│   ├── pricing.py           # importes de línea y total (Decimal, redondeo)
│   ├── crud.py              # paginación, consulta y alta atómica
│   ├── models.py            # modelos SQLAlchemy 2 (Order, OrderLine)
│   ├── schemas.py           # esquemas Pydantic
│   ├── routers/
│   │   ├── health.py
│   │   └── orders.py
│   └── seed.py              # carga inicial desde northwind.sql
└── tests/
    ├── unit/
    ├── integration/
    ├── contract/
    ├── fixtures/            # northwind_sample.sql para el test del seed
    └── performance/         # check_latency.py (SC-002 y SC-003, contra un despliegue)
```

**Structure Decision**: un directorio por servicio bajo `services/`, con la misma forma que
`services/catalog` y `services/customers` y su propio Dockerfile. Sin código compartido
(Principio I): los módulos genéricos se copian y se adaptan. La única pieza nueva respecto a los
otros servicios es `clients.py`, el cliente HTTP, junto con `pricing.py` para el cálculo de importes.

## Complexity Tracking

Sin violaciones que justificar.
