# Implementation Plan: Clientes

**Branch**: `002-customers` | **Date**: 2026-12-14 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/002-customers/spec.md`

## Summary

Servicio `customers`: API REST para listar, consultar, crear y actualizar los clientes de Northwind.
Lectura abierta (FR-013); escritura protegida con una clave compartida en `X-API-Key` (FR-007).
Concurrencia optimista con campo `version` expuesto como `ETag` y exigido en `If-Match` al
actualizar (FR-008). Los listados se cachean en Redis con TTL corto. Los datos viven en el esquema
`customers` de PostgreSQL con el usuario `customers_svc`, y la carga inicial se hace desde
`northwind.sql` (solo la tabla de clientes). Sigue la misma forma y convenciones que `catalog`
(otro servicio, sin código compartido). Decisiones en [research.md](research.md).

## Technical Context

**Language/Version**: Python 3.12

**Primary Dependencies**: FastAPI, SQLAlchemy 2 (síncrono) con psycopg 3, Alembic, pydantic-settings, redis-py, uvicorn

**Storage**: PostgreSQL 192.168.254.10, esquema `customers`, usuario `customers_svc`; Redis 192.168.254.135 (solo caché de listados, claves con prefijo `customers:`)

**Testing**: pytest, httpx (TestClient), fakeredis; integración contra un PostgreSQL de pruebas indicado por `TEST_DATABASE_URL` (o un PostgreSQL embebido si no se define)

**Target Platform**: contenedor Docker en Linux, host 192.168.254.50, puerto publicado 8001 (el 8000 lo usa `catalog`)

**Project Type**: web-service (un microservicio)

**Performance Goals**: p95 < 1 s en listado y detalle con los 91 clientes cargados (SC-002)

**Constraints**: sin secretos en git; toda configuración por variables de entorno; Redis caído NO MUST tumbar el servicio (la caché falla en abierto, con timeout corto); PostgreSQL caído se responde con 503 y mensaje genérico sin tumbar el proceso (SC-006); ningún error expone trazas ni credenciales

**Scale/Scope**: dataset Northwind: 91 clientes; 1 recurso, 4 operaciones HTTP de negocio (listar, crear, consultar, actualizar) más `/health` y `/health/ready` (6 en total)

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principio | Cumplimiento | Estado |
|-----------|--------------|--------|
| I. Un servicio por responsabilidad | Solo `customers`, un dominio (clientes); no importa código de `catalog` | Pasa |
| II. Aislamiento de datos | Esquema `customers` y usuario `customers_svc` con privilegios solo sobre ese esquema; sin lecturas a otros esquemas. La carga inicial toma solo la tabla de clientes del `.sql`, no la instala en `public` | Pasa |
| III. SQLAlchemy 2 + Alembic + pydantic-settings | Modelos 2.0, migraciones propias (`alembic_version` dentro del esquema), `Settings` validado al arranque | Pasa |
| IV. Config y secretos por entorno | `DATABASE_URL`, `REDIS_URL`, `WRITE_API_KEY` por entorno; solo `.env.example` ficticio; `.env` en `.gitignore` | Pasa |
| V. Contrato operativo mínimo | `/health`, Dockerfile y pytest incluidos; tests de contrato para respuestas | Pasa |
| Stack e infraestructura | Direcciones inyectadas por entorno, no en código | Pasa |

Sin violaciones; la sección Complexity Tracking no aplica. Re-evaluación tras el diseño (Fase 1): sigue sin violaciones.

## Project Structure

### Documentation (this feature)

```text
specs/002-customers/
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
services/customers/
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
│   ├── concurrency.py       # ETag e If-Match (campo version)
│   ├── errors.py            # sobre de error y manejadores (409, 422, 503, 500)
│   ├── cache.py             # caché de listados en Redis (falla en abierto)
│   ├── crud.py              # paginación, alta y actualización
│   ├── models.py            # modelo SQLAlchemy 2 (Customer)
│   ├── schemas.py           # esquemas Pydantic
│   ├── routers/
│   │   ├── health.py
│   │   └── customers.py
│   └── seed.py              # carga inicial desde northwind.sql
└── tests/
    ├── unit/
    ├── integration/
    ├── contract/
    ├── fixtures/            # northwind_sample.sql para el test del seed
    └── performance/         # check_latency.py (SC-002, contra un despliegue)
```

**Structure Decision**: un directorio por servicio bajo `services/`, con la misma forma que
`services/catalog` y su propio Dockerfile. No hay código compartido (Principio I): los módulos
genéricos (`config`, `db`, `security`, `concurrency`, `errors`, `cache`) se copian y se adaptan,
no se importan. Si más adelante la duplicación pesa, se extraerá a un paquete versionado mediante
una decisión explícita, fuera de esta feature.

## Complexity Tracking

Sin violaciones que justificar.
