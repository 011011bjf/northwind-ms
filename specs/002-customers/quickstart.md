# Quickstart: validar el servicio `customers`

Guía para comprobar de punta a punta que la funcionalidad cumple la spec. Contrato en
[contracts/openapi.yaml](contracts/openapi.yaml); tabla en [data-model.md](data-model.md).

## Requisitos previos

- PostgreSQL en 192.168.254.10 con el esquema `customers` y el usuario `customers_svc` ya creados por un administrador. `customers_svc` solo tiene privilegios sobre ese esquema.
  Un administrador lo prepara una sola vez, por ejemplo (la contraseña la define el administrador y nunca se guarda en git):

  ```sql
  CREATE SCHEMA customers;
  CREATE USER customers_svc PASSWORD '<definida-por-el-administrador>';
  GRANT USAGE, CREATE ON SCHEMA customers TO customers_svc;
  ALTER ROLE customers_svc SET search_path = customers;
  ```

  No se otorga ningún privilegio sobre los demás esquemas (Principio II). Alembic crea las tablas y `alembic_version` dentro de `customers`.
- Redis accesible en 192.168.254.135 (compartido con `catalog`; las claves llevan el prefijo `customers:`).
- Docker en 192.168.254.50 para el despliegue; el puerto 8000 lo usa `catalog`, así que este servicio se publica en el 8001.
- El archivo `northwind.sql` (no se versiona; se pasa por ruta, p. ej. `C:\Users\program\Downloads\northwind.sql`). No ejecutarlo directamente con `psql`: contiene `DROP TABLE` de todas las tablas de Northwind.

## Configuración (variables de entorno)

Se define en un archivo `.env` local o en el host de despliegue, nunca en git. El repositorio solo incluye `services/customers/.env.example` con valores ficticios.

| Variable | Descripción |
|----------|-------------|
| `DATABASE_URL` | Conexión de `customers_svc` a PostgreSQL |
| `REDIS_URL` | Conexión a Redis |
| `WRITE_API_KEY` | Clave que se espera en `X-API-Key` para escribir |
| `CACHE_TTL_SECONDS` | TTL de la caché de listados (30 por defecto) |
| `DB_CONNECT_TIMEOUT_SECONDS` | Tiempo máximo para conectar a PostgreSQL (3 por defecto) |
| `REDIS_TIMEOUT_SECONDS` | Tiempo máximo de espera a Redis (0.5 por defecto) |
| `NORTHWIND_SQL_PATH` | Ruta de `northwind.sql` para la carga inicial |
| `TEST_DATABASE_URL` | Base de datos de pruebas; su nombre DEBE contener `test` porque los tests recrean el esquema `customers`. Si no se define, se usa un PostgreSQL embebido |

El servicio no arranca si falta alguna de las obligatorias.

## 1. Tests

```bash
cd services/customers
pip install -e ".[dev]"
pytest
```

Esperado: unitarios, integración y contrato en verde, con cobertura mínima del 80 %. Si se define `NORTHWIND_SQL_PATH`, se activa además un test opcional que carga el `northwind.sql` real (91 filas).

## 2. Migraciones y carga inicial

```bash
cd services/customers
python -m alembic upgrade head
python -m app.seed --file "$NORTHWIND_SQL_PATH"
```

Esperado: 91 clientes (SC-003). Repetir el comando no duplica datos.

## 3. Despliegue

```bash
docker build -t customers:latest services/customers
docker run -d --name customers --env-file <ruta-del-env-en-el-host> -p 8001:8000 customers:latest
```

## 4. Escenarios de validación

Sustituir `$BASE` por `http://192.168.254.50:8001` y `$KEY` por el valor de `WRITE_API_KEY`.

| # | Acción | Resultado esperado | Spec |
|---|--------|--------------------|------|
| 1 | `GET $BASE/health` | 200 `{"status":"ok"}` | Principio V |
| 2 | `GET $BASE/customers?limit=10` | 200 con `items`, `total`=91, `limit`=10, orden por código | FR-001 |
| 3 | `GET $BASE/customers?country=germany` | Solo clientes de Alemania (sin distinguir mayúsculas) | FR-001 |
| 4 | `GET $BASE/customers?search=futter` | Incluye `ALFKI` (Alfreds Futterkiste) | FR-001 |
| 5 | `GET $BASE/customers/ALFKI` y `GET $BASE/customers/alfki` | Ambos 200 con la misma ficha y cabecera `ETag` | FR-002 |
| 6 | `GET $BASE/customers/ZZZZZ` y `GET $BASE/customers/ab` | 404 con mensaje de error | FR-002 |
| 7 | `POST $BASE/customers` sin `X-API-Key` | 401, nada se crea | FR-007 |
| 8 | `POST $BASE/customers` con clave y `{"customer_id":"e2e01","company_name":"Prueba"}` | 201, `customer_id` = `E2E01`, `ETag: "1"` | FR-003 |
| 9 | Repetir el `POST` del escenario 8 | 409; el cliente existente no cambia | FR-004 |
| 10 | `POST` con código `abc`, empresa vacía o `city` de más de 15 caracteres | 422 con detalle por campo | FR-006, SC-004 |
| 11 | `PATCH $BASE/customers/E2E01` con clave, sin `If-Match` | 428 | FR-008 |
| 12 | `PATCH` con `If-Match: "1"` y `{"phone":"555-0100","region":"  "}` | 200, `version` 2, `phone` actualizado, `region` nulo | FR-005, FR-008 |
| 13 | Repetir el `PATCH` con `If-Match: "1"` | 412, sin cambios | FR-008, SC-005 |
| 14 | `PATCH` con `{"customer_id":"OTRO1"}` | 422; el código no cambia | FR-005 |
| 15 | Dos `GET /customers` seguidos, el segundo tras un `PATCH` | El segundo refleja el cambio de inmediato | FR-009 |
| 16 | Detener Redis y repetir `GET /customers` | Sigue respondiendo 200 en menos de 2 s | FR-010 |
| 17 | Hacer inaccesible PostgreSQL y llamar `GET /customers` y `POST /customers` | 503 `database_unavailable` con `Retry-After`, sin traza ni credenciales; el contenedor sigue vivo | FR-010, SC-006 |
| 18 | Con PostgreSQL inaccesible, `GET /health` y `GET /health/ready` | `/health` 200; `/health/ready` 503. Al volver PostgreSQL, `/health/ready` da 200 y `GET /customers` funciona sin reiniciar | FR-010, SC-006 |

## 5. Latencia (SC-002)

```bash
python tests/performance/check_latency.py --base-url $BASE
```

Esperado: p95 menor de 1 s sobre al menos 200 peticiones de listado y detalle.
