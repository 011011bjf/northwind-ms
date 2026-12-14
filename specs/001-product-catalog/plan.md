# Implementation Plan: Catálogo de productos

**Branch**: `001-product-catalog` | **Date**: 2026-12-13 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/001-product-catalog/spec.md`

## Summary

Servicio `catalog`: API REST para listar, consultar, crear y actualizar productos, categorías
y proveedores de Northwind. Lectura abierta; escritura protegida con una clave compartida en
`X-API-Key` (FR-010). Concurrencia optimista con campo `version` expuesto como `ETag` y exigido
en `If-Match` al actualizar (FR-011). Los listados se cachean en Redis con TTL corto. Los datos
viven en el esquema `catalog` de PostgreSQL con el usuario `catalog_svc`, y la carga inicial se
hace desde `northwind.sql` (solo las tablas del dominio catálogo). Detalle de decisiones en
[research.md](research.md).

## Technical Context

**Language/Version**: Python 3.12

**Primary Dependencies**: FastAPI, SQLAlchemy 2 (síncrono) con psycopg 3, Alembic, pydantic-settings, redis-py, uvicorn

**Storage**: PostgreSQL 192.168.254.10, esquema `catalog`, usuario `catalog_svc`; Redis 192.168.254.135 (solo caché de listados)

**Testing**: pytest, httpx (TestClient), fakeredis; integración contra un PostgreSQL de pruebas indicado por `TEST_DATABASE_URL`

**Target Platform**: contenedor Docker en Linux, host 192.168.254.50

**Project Type**: web-service (un microservicio)

**Performance Goals**: p95 < 1 s en listado y detalle con el catálogo completo (SC-002)

**Constraints**: sin secretos en git; toda configuración por variables de entorno; Redis caído NO MUST tumbar el servicio (la caché falla en abierto, con timeout corto); PostgreSQL caído se responde con 503 y mensaje genérico sin tumbar el proceso; ningún error expone trazas ni credenciales

**Scale/Scope**: dataset Northwind: 77 productos, 8 categorías, 29 proveedores; 3 recursos, 14 operaciones HTTP (incluidos `/health` y `/health/ready`)

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principio | Cumplimiento | Estado |
|-----------|--------------|--------|
| I. Un servicio por responsabilidad | Solo `catalog`, un dominio (productos, categorías, proveedores) | Pasa |
| II. Aislamiento de datos | Esquema `catalog` y usuario `catalog_svc` con privilegios solo sobre ese esquema; sin lecturas a otros esquemas. La carga inicial toma solo tres tablas del `.sql`, no las instala en `public` | Pasa |
| III. SQLAlchemy 2 + Alembic + pydantic-settings | Modelos 2.0, migraciones propias, `Settings` validado al arranque | Pasa |
| IV. Config y secretos por entorno | `DATABASE_URL`, `REDIS_URL`, `WRITE_API_KEY` por entorno; solo `.env.example` ficticio; `.env` en `.gitignore` | Pasa |
| V. Contrato operativo mínimo | `/health`, Dockerfile y pytest incluidos; tests de contrato para respuestas | Pasa |
| Stack e infraestructura | Direcciones inyectadas por entorno, no en código | Pasa |

Sin violaciones; la sección Complexity Tracking no aplica. Re-evaluación tras el diseño (Fase 1): sigue sin violaciones.

## Project Structure

### Documentation (this feature)

```text
specs/001-product-catalog/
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
services/catalog/
├── Dockerfile
├── .dockerignore
├── .env.example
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
│   ├── concurrency.py       # ETag e If-Match (campo version)
│   ├── errors.py            # sobre de error y manejadores (422, 503, 500)
│   ├── cache.py             # caché de listados en Redis (falla en abierto)
│   ├── crud.py              # paginación, alta y actualización compartidas
│   ├── models.py            # modelos SQLAlchemy 2
│   ├── schemas.py           # esquemas Pydantic
│   ├── routers/
│   │   ├── health.py
│   │   ├── categories.py
│   │   ├── suppliers.py
│   │   └── products.py
│   └── seed.py              # carga inicial desde northwind.sql
└── tests/
    ├── unit/
    ├── integration/
    ├── contract/
    ├── fixtures/            # northwind_sample.sql para el test del seed
    └── performance/         # check_latency.py (SC-002, contra un despliegue)
```

**Structure Decision**: un directorio por servicio bajo `services/`, de modo que `customers` y
`orders` se añadan después con la misma forma y su propio Dockerfile, sin código compartido.

## Complexity Tracking

Sin violaciones que justificar.
