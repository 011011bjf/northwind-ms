# Quickstart: validar el servicio `orders`

Guía para comprobar de punta a punta que la funcionalidad cumple la spec. Contrato en
[contracts/openapi.yaml](contracts/openapi.yaml); tablas en [data-model.md](data-model.md).

## Requisitos previos

- PostgreSQL en 192.168.254.10 con el esquema `orders` y el usuario `orders_svc` ya creados por un administrador. `orders_svc` solo tiene privilegios sobre ese esquema. El administrador lo prepara una sola vez, por ejemplo (la contraseña la define el administrador y nunca se guarda en git):

  ```sql
  CREATE SCHEMA orders;
  CREATE USER orders_svc PASSWORD '<definida-por-el-administrador>';
  GRANT USAGE, CREATE ON SCHEMA orders TO orders_svc;
  ALTER ROLE orders_svc SET search_path = orders;
  ```

  No se otorga ningún privilegio sobre los demás esquemas (Principio II). Alembic crea las tablas y `alembic_version` dentro de `orders`.
- Los servicios `catalog` (192.168.254.50:8000) y `customers` (192.168.254.50:8001) desplegados y con sus datos cargados (77 productos y 91 clientes).
- Redis accesible en 192.168.254.135 (compartido con los otros servicios; las claves llevan el prefijo `orders:`).
- Docker en 192.168.254.50 para el despliegue; este servicio se publica en el puerto 8002.
- El archivo `northwind.sql` (no se versiona; se pasa por ruta, p. ej. `C:\Users\program\Downloads\northwind.sql`). No ejecutarlo directamente con `psql`: contiene `DROP TABLE` de todas las tablas de Northwind.

## Configuración (variables de entorno)

Se define en un archivo `.env` local o en el host de despliegue, nunca en git. El repositorio solo incluye `services/orders/.env.example` con valores ficticios.

| Variable | Descripción |
|----------|-------------|
| `DATABASE_URL` | Conexión de `orders_svc` a PostgreSQL |
| `REDIS_URL` | Conexión a Redis |
| `WRITE_API_KEY` | Clave que se espera en `X-API-Key` para crear pedidos |
| `CUSTOMERS_BASE_URL` | Dirección base del servicio de clientes. En un contenedor no puede ser `localhost`: usar la del host (`http://192.168.254.50:8001`) |
| `CATALOG_BASE_URL` | Dirección base del servicio de catálogo (`http://192.168.254.50:8000`) |
| `UPSTREAM_TIMEOUT_SECONDS` | Plazo de cada llamada a los otros servicios (2 por defecto) |
| `CACHE_TTL_SECONDS` | TTL de la caché de listados (30 por defecto) |
| `DB_CONNECT_TIMEOUT_SECONDS` | Tiempo máximo para conectar a PostgreSQL (3 por defecto) |
| `REDIS_TIMEOUT_SECONDS` | Tiempo máximo de espera a Redis (0.5 por defecto) |
| `NORTHWIND_SQL_PATH` | Ruta de `northwind.sql` para la carga inicial |
| `TEST_DATABASE_URL` | Base de datos de pruebas; su nombre DEBE contener `test` porque los tests recrean el esquema `orders`. Si no se define, se usa un PostgreSQL embebido |

El servicio no arranca si falta alguna de las obligatorias.

## 1. Tests

```bash
cd services/orders
pip install -e ".[dev]"
pytest
```

Esperado: unitarios, integración y contrato en verde, con cobertura mínima del 80 %. Los tests no necesitan que `customers` ni `catalog` estén levantados: sus respuestas se simulan y se validan contra sus contratos. Si se define `NORTHWIND_SQL_PATH`, se activa además un test opcional que carga el `northwind.sql` real (830 pedidos y 2 155 líneas).

## 2. Migraciones y carga inicial

```bash
cd services/orders
python -m alembic upgrade head
python -m app.seed --file "$NORTHWIND_SQL_PATH"
```

Esperado: 830 pedidos y 2 155 líneas (SC-004). Repetir el comando no duplica datos.

## 3. Despliegue

```bash
docker build -t orders:latest services/orders
docker run -d --name orders --env-file <ruta-del-env-en-el-host> -p 8002:8000 orders:latest
```

## 4. Escenarios de validación

Sustituir `$BASE` por `http://192.168.254.50:8002` y `$KEY` por el valor de `WRITE_API_KEY`.

| # | Acción | Resultado esperado | Spec |
|---|--------|--------------------|------|
| 1 | `GET $BASE/health` | 200 `{"status":"ok"}` | Principio V |
| 2 | `GET $BASE/orders?limit=10` | 200 con `items`, `total`=830, `limit`=10, orden por número, cada pedido con `line_count` y `total_amount` | FR-001 |
| 3 | `GET $BASE/orders?customer_id=vinet` | Solo pedidos de `VINET` (sin distinguir mayúsculas) | FR-001 |
| 4 | `GET $BASE/orders?date_from=1996-07-01&date_to=1996-07-31` | Solo pedidos de julio de 1996, extremos incluidos | FR-001 |
| 5 | `GET $BASE/orders/10248` | 200 con cabecera, 3 líneas ordenadas por producto, `line_amount` y `total_amount` | FR-002 |
| 6 | `GET $BASE/orders/99999` y `GET $BASE/orders/99999999999` | 404 con mensaje de error | FR-002 |
| 7 | `POST $BASE/orders` sin `X-API-Key` | 401, nada se crea | FR-010 |
| 8 | `POST $BASE/orders` con clave, `{"customer_id":"alfki","lines":[{"product_id":3,"quantity":2},{"product_id":4,"quantity":1,"discount":0.1}]}` | 201 con `Location`, número 11078 o mayor, `customer_id` = `ALFKI`, `order_date` = hoy, `shipped_date` nula, precios iguales a los vigentes en `catalog` (comparar con `GET http://192.168.254.50:8000/products/3` y `/products/4`) y total correcto | FR-003, FR-006 |
| 9 | `GET` del pedido creado y del listado | Aparece con sus líneas y el mismo total; el listado lo refleja de inmediato | FR-002, FR-013 |
| 10 | `POST` con `customer_id` inexistente (`ZZZZZ`) | 422 con detalle en `customer_id`; no se crea nada | FR-004 |
| 11 | `POST` con un producto inexistente (`99999`) | 422 con detalle en `lines.0.product_id`; no se crea nada | FR-005 |
| 12 | `POST` con un producto descontinuado (por ejemplo el 5, descontinuado en Northwind) | 422 con detalle en esa línea; no se crea nada | FR-005 |
| 13 | `POST` sin líneas, con cantidad 0, con descuento 1.5, con el mismo producto dos veces, con `unit_price` en una línea, con `shipped_date` o con `required_date` pasada | 422 con un detalle por error; no se crea nada | FR-007, SC-005 |
| 14 | Cambiar el precio de un producto en `catalog` (`PATCH` con `If-Match`) y consultar el pedido del escenario 8 | El pedido conserva el precio con el que se creó | FR-009 |
| 15 | Dos `POST` idénticos | Dos pedidos con números distintos | Edge case |
| 16 | Arrancar un contenedor temporal de `orders` con `CUSTOMERS_BASE_URL` inalcanzable y repetir el `POST` válido | 503 `dependency_unavailable` con `Retry-After` en menos de 5 s, sin URL interna ni traza; no se crea nada; `GET /orders` y `GET /orders/10248` siguen en 200 | FR-011, SC-007 |
| 17 | Lo mismo con `CATALOG_BASE_URL` inalcanzable | Igual que el escenario 16 | FR-011, SC-007 |
| 18 | Detener Redis (o usar un contenedor temporal con Redis inaccesible) y repetir `GET /orders` | Sigue respondiendo 200 en menos de 2 s; un `POST` válido también termina con éxito | FR-012 |
| 19 | Hacer inaccesible PostgreSQL y llamar `GET /orders` y `POST /orders` | 503 `database_unavailable` con `Retry-After`, sin traza ni credenciales; el contenedor sigue vivo | FR-012, SC-008 |
| 20 | Con PostgreSQL inaccesible, `GET /health` y `GET /health/ready`; luego devolverlo | `/health` 200 y `/health/ready` 503; al volver PostgreSQL, `/health/ready` da 200 y `GET /orders` funciona sin reiniciar | FR-012, SC-008 |

Los escenarios 8, 11 y 12 usan datos reales de `catalog`: los productos 3 y 4 están activos y el 5 está descontinuado (en este catálogo también lo están el 1, el 2 y el 9, entre otros). Si se cambió algún producto, ajustar los números. Los pedidos creados en la validación quedan en la base de datos (no se pueden borrar desde el servicio).

## 5. Latencia (SC-002 y SC-003)

```bash
python tests/performance/check_latency.py --base-url $BASE
```

Esperado: p95 menor de 1 s sobre al menos 200 peticiones de listado y detalle. La comprobación de creación (SC-003, p95 menor de 2 s) es obligatoria para dar por buena la feature y requiere la clave en la variable de entorno `WRITE_API_KEY` (no como argumento, para que no quede en el historial): `WRITE_API_KEY=... python tests/performance/check_latency.py --base-url $BASE --creations 20`. Crea 20 pedidos de prueba que quedan en la base de datos, porque el servicio no permite borrarlos.
