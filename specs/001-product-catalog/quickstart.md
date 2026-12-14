# Quickstart: validar el servicio `catalog`

Guía para comprobar de punta a punta que la funcionalidad cumple la spec. Contrato en
[contracts/openapi.yaml](contracts/openapi.yaml); tablas en [data-model.md](data-model.md).

## Requisitos previos

- PostgreSQL en 192.168.254.10 con el esquema `catalog` y el usuario `catalog_svc` ya creados por un administrador. `catalog_svc` solo tiene privilegios sobre ese esquema.
- Redis accesible en 192.168.254.135.
- Docker en 192.168.254.50 para el despliegue.
- El archivo `northwind.sql` (no se versiona; se pasa por ruta, p. ej. `C:\Users\program\Downloads\northwind.sql`). No ejecutarlo directamente con `psql`: contiene `DROP TABLE` de todas las tablas de Northwind.

## Configuración (variables de entorno)

Se define en un archivo `.env` local o en el host de despliegue, nunca en git. El repositorio solo incluye `services/catalog/.env.example` con valores ficticios.

| Variable | Descripción |
|----------|-------------|
| `DATABASE_URL` | Conexión de `catalog_svc` a PostgreSQL |
| `REDIS_URL` | Conexión a Redis |
| `WRITE_API_KEY` | Clave que se espera en `X-API-Key` para escribir |
| `CACHE_TTL_SECONDS` | TTL de la caché de listados (30 por defecto) |
| `DB_CONNECT_TIMEOUT_SECONDS` | Tiempo máximo para conectar a PostgreSQL (3 por defecto) |
| `REDIS_TIMEOUT_SECONDS` | Tiempo máximo de espera a Redis (0.5 por defecto) |
| `NORTHWIND_SQL_PATH` | Ruta de `northwind.sql` para la carga inicial |
| `TEST_DATABASE_URL` | Base de datos de pruebas para los tests de integración |

El servicio no arranca si falta alguna de las obligatorias.

## 1. Tests

```bash
cd services/catalog
pip install -e ".[dev]"
pytest
```

Esperado: unitarios, integración y contrato en verde, con cobertura mínima del 80 %.

- Sin `TEST_DATABASE_URL`, los tests de integración usan un PostgreSQL embebido temporal.
- Si se define, el nombre de la base DEBE contener `test`: los tests borran y recrean el esquema `catalog`, y el conftest se niega a ejecutarse contra cualquier otra base.
- Si se define `NORTHWIND_SQL_PATH`, se activa además un test opcional que carga el `northwind.sql` real (8, 29 y 77 filas).

## 2. Migraciones y carga inicial

```bash
cd services/catalog
python -m alembic upgrade head
python -m app.seed --file "$NORTHWIND_SQL_PATH"
```

Esperado: 8 categorías, 29 proveedores y 77 productos (SC-003). Repetir el comando no duplica datos.

## 3. Despliegue

```bash
docker build -t catalog:latest services/catalog
docker run -d --name catalog --env-file <ruta-del-env-en-el-host> -p 8000:8000 catalog:latest
```

## 4. Escenarios de validación

Sustituir `$BASE` por `http://192.168.254.50:8000` y `$KEY` por el valor de `WRITE_API_KEY`.

| # | Acción | Resultado esperado | Spec |
|---|--------|--------------------|------|
| 1 | `GET $BASE/health` | 200 `{"status":"ok"}` | Principio V |
| 2 | `GET $BASE/products?limit=10` | 200 con `items`, `total`=77, `limit`=10 | FR-001 |
| 3 | `GET $BASE/products?category_id=1` | Solo productos de esa categoría | FR-001 |
| 4 | `GET $BASE/products/1` | 200 con `category`, `supplier` y cabecera `ETag` | FR-002 |
| 5 | `GET $BASE/products/99999` | 404 con mensaje de error | FR-007 |
| 6 | `POST $BASE/products` sin `X-API-Key` | 401, nada se crea | FR-010 |
| 7 | `POST $BASE/products` con clave y datos válidos | 201, `ETag: "1"` | FR-003 |
| 8 | `POST $BASE/products` con precio negativo o categoría inexistente | 422 con detalle por campo | FR-003, SC-004 |
| 9 | `PATCH $BASE/products/{id}` con clave, sin `If-Match` | 428 | FR-011 |
| 10 | `PATCH` con `If-Match` vigente | 200, `version` +1, nuevo `ETag` | FR-004, FR-011 |
| 11 | Repetir el `PATCH` con el `If-Match` anterior | 412, sin cambios | FR-011 |
| 12 | `POST $BASE/categories` con un nombre ya existente | 409 | Historia 3 |
| 13 | Dos `GET /products` seguidos, el segundo tras un `PATCH` | El segundo refleja el cambio de inmediato | Caché |
| 14 | Detener Redis y repetir `GET /products` | Sigue respondiendo 200 en menos de 2 s (la caché falla en abierto) | Caché |
| 15 | Con Redis detenido, `PATCH` de un producto con `If-Match` vigente | 200; el listado puede mostrar el dato anterior hasta 30 s | Caché |
| 16 | Hacer inaccesible PostgreSQL y llamar `GET /products` y `POST /products` | 503 `database_unavailable` con `Retry-After`, sin traza ni credenciales; el contenedor sigue vivo | Resiliencia |
| 17 | Con PostgreSQL inaccesible, `GET /health` y `GET /health/ready` | `/health` 200; `/health/ready` 503. Al volver PostgreSQL, `/health/ready` da 200 y `GET /products` funciona sin reiniciar | Resiliencia |
