# orders

Servicio REST de los **pedidos** de Northwind: lista, consulta y crea pedidos con sus líneas. Es el único servicio que depende de otros dos: al crear un pedido valida el cliente con `customers` y cada producto con `catalog`, y copia el precio vigente. La interfaz [`web`](../web) lo usa para listar y crear pedidos.

| | |
|---|---|
| Puerto publicado | `8002` (el contenedor escucha en el 8000) |
| Esquema PostgreSQL | `orders` (usuario `orders_svc`, con privilegios solo sobre ese esquema) |
| Datos iniciales | 830 pedidos y 2 155 líneas (de `northwind.sql`) |
| Depende de | [`customers`](../customers) y [`catalog`](../catalog), solo por REST |
| Caché | Redis, solo para listados (TTL corto) |
| Documentación de diseño | [`specs/003-orders`](../../specs/003-orders) |
| Contrato OpenAPI | [`specs/003-orders/contracts/openapi.yaml`](../../specs/003-orders/contracts/openapi.yaml) |

## Operaciones

Las lecturas son abiertas. `POST` exige la cabecera `X-API-Key`. Los pedidos **no se modifican ni se eliminan**.

| Método y ruta | Acceso | Qué hace |
|---|---|---|
| `GET /health` | abierto | Liveness: el proceso vive. No toca la base de datos, Redis ni otros servicios |
| `GET /health/ready` | abierto | Readiness: solo PostgreSQL es obligatorio (503 si falla); Redis se informa como `cache: degraded`. **No** comprueba `customers` ni `catalog` |
| `GET /orders` | abierto | Listado paginado con `line_count` y `total_amount`. Filtros: `customer_id`, `date_from`, `date_to` |
| `GET /orders/{order_id}` | abierto | Pedido con sus líneas (ordenadas por producto), el importe de cada línea y el total |
| `POST /orders` | clave | Crea un pedido (201, cabecera `Location`) |

Documentación interactiva: `GET /docs` y `GET /openapi.json` (públicas).

### Cómo se crea un pedido

```
cliente ──POST /orders──▶ orders
                            │ 1. valida el cuerpo (si es inválido, 422 sin llamar a nadie)
                            │ 2. consulta en paralelo, con un plazo total:
                            ├──▶ customers  GET /customers/{id}      ¿existe el cliente?
                            └──▶ catalog    GET /products/{id}       ¿existe, está activo? ¿precio?
                            │ 3. guarda cabecera + líneas en UNA transacción, con el precio copiado
                            ▼
                         201 + Location
```

- **Precio**: lo fija `catalog` en el momento de crear el pedido. Si el cuerpo trae `unit_price`, se rechaza (422). Un cambio posterior de precio **no** altera pedidos ya creados.
- **Productos descontinuados** o inexistentes y **clientes inexistentes**: 422 con el campo exacto (`customer_id`, `lines.2.product_id`). No se guarda nada.
- **Si `customers` o `catalog` no responden** (caídos, lentos, 5xx o respuesta inválida): 503 `dependency_unavailable` con `Retry-After`, sin guardar nada. Ese 503 **tiene prioridad** sobre un 422: si no se pudo comprobar todo, no se informa de un error parcial.
- **Plazo**: `UPSTREAM_TIMEOUT_SECONDS` (2 s) es el plazo **total** de toda la validación, no por llamada. Al primer fallo o al vencer el plazo se abandonan las llamadas pendientes, así que el 503 llega en poco más de 2 s aunque el pedido tenga 100 productos distintos.
- **Las lecturas no dependen de nadie**: aunque `customers` y `catalog` estén caídos, `GET /orders` sigue funcionando.

### Reglas importantes

- **Líneas**: de 1 a 100; un producto no puede repetirse. `quantity` entero de 1 a 32 767; `discount` entre 0 y 1 (por defecto 0) con como máximo dos decimales (más se rechazan, no se redondean).
- **Importes**: línea = `round(unit_price × quantity × (1 − discount), 2)` (half-up); total = suma de las líneas. Se calculan al consultar; el listado y el detalle usan la misma fórmula.
- **Fechas**: `order_date` es el día de hoy en la zona `BUSINESS_TIMEZONE` (UTC por defecto) y no se envía. `required_date` no puede ser anterior a hoy. Un pedido nuevo no puede traer `shipped_date`.
- **Cliente**: 5 caracteres alfanuméricos ASCII, se guarda en mayúsculas.
- **Destino** (`ship_*`): opcional; vacío o solo con espacios se guarda como `NULL`. `freight` entre 0 y 99 999 999,99 con dos decimales.
- **Duplicados**: dos peticiones idénticas crean **dos** pedidos; no hay control de duplicados.
- **Números de pedido**: la secuencia continúa tras el mayor cargado (los nuevos empiezan en 11 078) y puede dejar huecos. Un número mayor que el máximo representable es 404; uno no numérico, 422.
- No hay control de versión, `ETag` ni `If-Match`: los pedidos no se modifican.

## Configuración

Todo por variables de entorno (o un archivo `.env` local, nunca versionado). El servicio **no arranca** si falta una obligatoria. Copia [`.env.example`](.env.example) a `.env` y rellénalo.

| Variable | Obligatoria | Por defecto | Descripción |
|---|---|---|---|
| `DATABASE_URL` | sí | | Conexión de `orders_svc` a PostgreSQL (`postgresql+psycopg://…`) |
| `REDIS_URL` | sí | | Conexión a Redis |
| `WRITE_API_KEY` | sí | | Clave que se espera en `X-API-Key` para crear pedidos |
| `CUSTOMERS_BASE_URL` | sí | | Dirección base de `customers`, `http` o `https` |
| `CATALOG_BASE_URL` | sí | | Dirección base de `catalog`, `http` o `https` |
| `UPSTREAM_TIMEOUT_SECONDS` | no | 2 | Plazo total de la validación contra los otros servicios |
| `BUSINESS_TIMEZONE` | no | `UTC` | Zona horaria (nombre IANA) para la fecha de pedido |
| `CACHE_TTL_SECONDS` | no | 30 | TTL de la caché de listados |
| `DB_CONNECT_TIMEOUT_SECONDS` | no | 3 | Tiempo máximo para conectar a PostgreSQL |
| `REDIS_TIMEOUT_SECONDS` | no | 0.5 | Tiempo máximo de espera a Redis |
| `NORTHWIND_SQL_PATH` | no | | Ruta de `northwind.sql` para la carga inicial |
| `TEST_DATABASE_URL` | no | | Solo tests: base de pruebas; su nombre **debe contener `test`** |

> **En un contenedor, `CUSTOMERS_BASE_URL` y `CATALOG_BASE_URL` no pueden ser `localhost`**: tienen que apuntar a la dirección del host donde publican su puerto (`customers` en el 8001, `catalog` en el 8000). Se configuran en el archivo de entorno del host, nunca en el código.

## Desarrollo local

Requiere Python 3.12.

```bash
cd services/orders
python -m venv .venv && source .venv/bin/activate     # en Windows: .venv\Scripts\activate
pip install --require-hashes -r requirements-dev.txt   # versiones exactas, con hashes
pytest                    # cobertura mínima exigida: 80 %
ruff check .
```

Las dependencias están **fijadas en `requirements.txt` (ejecución) y `requirements-dev.txt` (ejecución + desarrollo)**, con hashes; lo único que se edita a mano es `pyproject.toml`. No hace falta instalar el paquete: los tests importan `app` desde esta carpeta. Para actualizar versiones, ver el [README de la raíz](../../README.md#actualizar-dependencias-e-imagen-base).

Los tests **no necesitan `customers` ni `catalog` levantados**: sus respuestas se simulan (`tests/fakes.py`) y se validan contra los `openapi.yaml` de esos servicios (`tests/contract/test_consumed_contracts.py`), de modo que si un contrato cambia el test falla. Sin `TEST_DATABASE_URL` se usa un PostgreSQL embebido temporal; si lo defines, el nombre de la base **debe contener `test`** porque los tests borran y recrean el esquema `orders`. Si defines `NORTHWIND_SQL_PATH`, se activa además un test que carga el archivo real.

### Base de datos y datos iniciales

Antes de la primera ejecución, un administrador crea el esquema y el usuario (la contraseña nunca se guarda en git):

```sql
CREATE SCHEMA orders;
CREATE USER orders_svc PASSWORD '<definida-por-el-administrador>';
GRANT USAGE, CREATE ON SCHEMA orders TO orders_svc;
ALTER ROLE orders_svc SET search_path = orders;
```

Después, con las variables definidas:

```bash
python -m alembic upgrade head
python -m app.seed --file "$NORTHWIND_SQL_PATH"
```

La carga es **idempotente**, se hace en una sola transacción (pedidos y luego líneas) y **no consulta a otros servicios**: son datos históricos, que incluyen productos hoy descontinuados. Descarta `employee_id` y `ship_via`, y redondea importes y descuentos a dos decimales.

> **Nunca ejecutes `northwind.sql` completo con `psql`**: contiene `DROP TABLE` de todas las tablas de Northwind.

### Ejecutar

```bash
uvicorn app.main:create_app --factory --port 8002
```

## Docker

```bash
docker build --build-arg GIT_SHA=$(git rev-parse --short HEAD) -t orders:latest services/orders
docker run -d --name orders --env-file <ruta-del-env-en-el-host> -p 8002:8000 orders:latest
```

La imagen parte de `python:3.12-slim` **fijada por digest**, instala las dependencias solo desde `requirements.txt` (`pip --require-hashes`, que rechaza cualquier paquete cuyo hash no coincida), corre con un usuario sin privilegios y su `HEALTHCHECK` consulta `/health`. Las dependencias van en su propia capa, así que un cambio de código no las reinstala.

## Ejemplos

```bash
BASE=http://localhost:8002; KEY=<WRITE_API_KEY>

curl "$BASE/orders?customer_id=vinet&date_from=1996-07-01&date_to=1996-07-31"
curl "$BASE/orders/10248"

curl -i -X POST "$BASE/orders" -H "X-API-Key: $KEY" -H "Content-Type: application/json" -d '{
  "customer_id": "alfki",
  "lines": [{"product_id": 3, "quantity": 2}, {"product_id": 4, "quantity": 1, "discount": 0.1}],
  "ship_city": "Berlin"
}'
```

## Errores y resiliencia

Los errores tienen siempre la misma forma, sin trazas, credenciales ni direcciones internas:

```json
{"error": {"code": "validation_error", "message": "...", "details": [{"field": "lines.1.product_id", "message": "El producto indicado no existe."}]}}
```

| Código HTTP | `code` | Cuándo |
|---|---|---|
| 401 | `unauthorized` | Falta la clave o es inválida (se comprueba **antes** de leer el cuerpo) |
| 404 | `not_found` | El pedido no existe |
| 422 | `validation_error` | Datos inválidos, cliente o producto inexistente, producto descontinuado |
| 503 | `database_unavailable` | PostgreSQL no responde; incluye `Retry-After: 5` |
| 503 | `dependency_unavailable` | Solo al crear: `customers` o `catalog` no responden; no se guardó nada |
| 500 | `internal_error` | Error inesperado; el mensaje trae un identificador que también está en el log |

- **Atomicidad**: la cabecera y todas las líneas se guardan juntas o no se guarda nada; nunca hay pedidos sin líneas.
- **Pool de conexiones agotado**: el pool es pequeño (5 conexiones y hasta 10 más) y esperar una libre dura como mucho `DB_CONNECT_TIMEOUT_SECONDS`; con el servicio saturado la petición recibe 503 `database_unavailable` en unos segundos, no tras los 30 s que tendría SQLAlchemy por defecto.
- **PostgreSQL caído**: 503 con mensaje genérico; el proceso sigue vivo y se recupera solo.
- **Redis caído o lento**: nunca tumba el servicio; las altas terminan con éxito y los listados salen de la base de datos.

## Rendimiento

```bash
python tests/performance/check_latency.py --base-url http://<host>:8002
WRITE_API_KEY=... python tests/performance/check_latency.py --base-url http://<host>:8002 --creations 20
```

Mide listado y detalle (p95 < 1 s, SC-002) y, con `--creations`, la creación (p95 < 2 s, SC-003). La clave se lee **de la variable de entorno**, nunca de un argumento. **Cada creación deja un pedido de prueba que el servicio no puede borrar**; úsalo con cuidado fuera de un entorno de pruebas.

## Límites conocidos

Sin límite de peticiones, sin TLS propio y con `/docs` público. Una creación autenticada puede lanzar hasta 100 llamadas a `catalog` (acotado por el máximo de 100 líneas, 10 hilos y el plazo total). La lectura es abierta y expone datos de destino de personas. Los servicios consultados tampoco exigen credencial a `orders`. Ver el [README de la raíz](../../README.md).
