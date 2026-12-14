# customers

Servicio REST de los **clientes** de Northwind: lista, consulta, crea y actualiza clientes. Es el servicio que `orders` consulta para comprobar que un cliente existe; la interfaz [`web`](../web) también lo consulta y lo modifica por REST.

| | |
|---|---|
| Puerto publicado | `8001` (el contenedor escucha en el 8000) |
| Esquema PostgreSQL | `customers` (usuario `customers_svc`, con privilegios solo sobre ese esquema) |
| Datos iniciales | 91 clientes (de `northwind.sql`) |
| Caché | Redis, solo para listados (TTL corto) |
| Documentación de diseño | [`specs/002-customers`](../../specs/002-customers) |
| Contrato OpenAPI | [`specs/002-customers/contracts/openapi.yaml`](../../specs/002-customers/contracts/openapi.yaml) |

## Operaciones

Las lecturas son abiertas. `POST` y `PATCH` exigen la cabecera `X-API-Key`.

| Método y ruta | Acceso | Qué hace |
|---|---|---|
| `GET /health` | abierto | Liveness: el proceso vive. No toca la base de datos ni Redis |
| `GET /health/ready` | abierto | Readiness: PostgreSQL obligatorio (503 si falla); Redis solo se informa como `cache: degraded` |
| `GET /customers` | abierto | Listado paginado. Filtros: `country`, `city`, `search` |
| `GET /customers/{customer_id}` | abierto | Detalle de un cliente; devuelve `ETag` |
| `POST /customers` | clave | Crea un cliente (201). El código lo elige quien lo crea |
| `PATCH /customers/{customer_id}` | clave + `If-Match` | Actualización parcial con control de versión |

Documentación interactiva: `GET /docs` y `GET /openapi.json` (públicas).

### Reglas importantes

- **Código del cliente**: exactamente 5 caracteres alfanuméricos **ASCII**; se guarda en mayúsculas y **nunca cambia**. `alfki` y `ALFKI` son el mismo cliente. Los caracteres no ASCII se rechazan (por ejemplo `ABCß` no se convierte en `ABCSS`).
- **Código malformado en la URL** (`/customers/ab`): se trata como inexistente (404), igual que uno bien formado que no existe.
- **Alta duplicada**: 409, sin tocar al cliente existente. La unicidad la garantiza la clave primaria, así que también es correcta con altas simultáneas.
- **Filtros**: `country` y `city` son coincidencia exacta sin distinguir mayúsculas; `search` busca texto contenido en el nombre de la empresa (sin distinguir mayúsculas; `%`, `_` y `\` se buscan como literales).
- **Textos opcionales**: se recortan los espacios; vacíos o solo con espacios se guardan como `NULL`. En un `PATCH`, enviar `null` o un texto vacío **borra** el valor; un campo que no se envía no se toca. `company_name` no admite `null`.
- **Paginación**: `limit` 1–100 (20 por defecto) y `offset`, ordenado por código.
- **Concurrencia optimista**: `PATCH` exige `If-Match` con el `ETag` obtenido al consultar. Sin él, **428**; con una versión desactualizada, **412**. El campo `customer_id` no se puede enviar en un `PATCH` (422).
- No hay borrado de clientes. El campo `fax` de Northwind no se importa.

## Configuración

Todo por variables de entorno (o un archivo `.env` local, nunca versionado). El servicio **no arranca** si falta una obligatoria. Copia [`.env.example`](.env.example) a `.env` y rellénalo.

| Variable | Obligatoria | Por defecto | Descripción |
|---|---|---|---|
| `DATABASE_URL` | sí | | Conexión de `customers_svc` a PostgreSQL (`postgresql+psycopg://…`) |
| `REDIS_URL` | sí | | Conexión a Redis |
| `WRITE_API_KEY` | sí | | Clave que se espera en `X-API-Key` para escribir |
| `CACHE_TTL_SECONDS` | no | 30 | TTL de la caché de listados |
| `DB_CONNECT_TIMEOUT_SECONDS` | no | 3 | Tiempo máximo para conectar a PostgreSQL |
| `REDIS_TIMEOUT_SECONDS` | no | 0.5 | Tiempo máximo de espera a Redis |
| `NORTHWIND_SQL_PATH` | no | | Ruta de `northwind.sql` para la carga inicial |
| `TEST_DATABASE_URL` | no | | Solo tests: base de pruebas; su nombre **debe contener `test`** |

## Desarrollo local

Requiere Python 3.12.

```bash
cd services/customers
python -m venv .venv && source .venv/bin/activate     # en Windows: .venv\Scripts\activate
pip install --require-hashes -r requirements-dev.txt   # versiones exactas, con hashes
pytest                    # cobertura mínima exigida: 80 %
ruff check .
```

Las dependencias están **fijadas en `requirements.txt` (ejecución) y `requirements-dev.txt` (ejecución + desarrollo)**, con hashes; lo único que se edita a mano es `pyproject.toml`. No hace falta instalar el paquete: los tests importan `app` desde esta carpeta. Para actualizar versiones, ver el [README de la raíz](../../README.md#actualizar-dependencias-e-imagen-base).

Sin `TEST_DATABASE_URL`, los tests de integración usan un PostgreSQL embebido temporal (`pgserver`). Si lo defines, el nombre de la base **debe contener `test`**: los tests borran y recrean el esquema `customers` y se niegan a ejecutarse contra otra base. Si defines `NORTHWIND_SQL_PATH`, se activa además un test que carga el archivo real (91 clientes).

### Base de datos y datos iniciales

Antes de la primera ejecución, un administrador crea el esquema y el usuario (la contraseña nunca se guarda en git):

```sql
CREATE SCHEMA customers;
CREATE USER customers_svc PASSWORD '<definida-por-el-administrador>';
GRANT USAGE, CREATE ON SCHEMA customers TO customers_svc;
ALTER ROLE customers_svc SET search_path = customers;
```

Después, con las variables definidas:

```bash
python -m alembic upgrade head
python -m app.seed --file "$NORTHWIND_SQL_PATH"
```

La carga es **idempotente** y solo extrae los `INSERT` de la tabla de clientes.

> **Nunca ejecutes `northwind.sql` completo con `psql`**: contiene `DROP TABLE` de todas las tablas de Northwind.

### Ejecutar

```bash
uvicorn app.main:create_app --factory --port 8001
```

## Docker

```bash
docker build --build-arg GIT_SHA=$(git rev-parse --short HEAD) -t customers:latest services/customers
docker run -d --name customers --env-file <ruta-del-env-en-el-host> -p 8001:8000 customers:latest
```

La imagen parte de `python:3.12-slim` **fijada por digest**, instala las dependencias solo desde `requirements.txt` (`pip --require-hashes`, que rechaza cualquier paquete cuyo hash no coincida), corre con un usuario sin privilegios y su `HEALTHCHECK` consulta `/health`. Las dependencias van en su propia capa, así que un cambio de código no las reinstala. El archivo de entorno vive solo en el host de despliegue.

## Ejemplos

```bash
BASE=http://localhost:8001; KEY=<WRITE_API_KEY>

curl "$BASE/customers?country=germany&limit=5"
curl "$BASE/customers?search=futter"
curl -i "$BASE/customers/alfki"                              # ver la cabecera ETag

curl -X POST "$BASE/customers" -H "X-API-Key: $KEY" -H "Content-Type: application/json" \
     -d '{"customer_id":"demo1","company_name":"Empresa de prueba","city":"Berlin"}'

curl -X PATCH "$BASE/customers/DEMO1" -H "X-API-Key: $KEY" -H "If-Match: \"1\"" \
     -H "Content-Type: application/json" -d '{"phone":"555-0100","region":null}'
```

## Errores y resiliencia

Los errores tienen siempre la misma forma, sin trazas ni credenciales:

```json
{"error": {"code": "validation_error", "message": "...", "details": [{"field": "customer_id", "message": "..."}]}}
```

| Código HTTP | `code` | Cuándo |
|---|---|---|
| 401 | `unauthorized` | Falta la clave o es inválida (se comprueba **antes** de leer el cuerpo) |
| 404 | `not_found` | El cliente no existe o el código está mal formado |
| 409 | `conflict` | Ya existe un cliente con ese código |
| 412 / 428 | `version_mismatch` / `precondition_required` | `If-Match` desactualizado o ausente |
| 422 | `validation_error` | Datos inválidos, con detalle por campo |
| 503 | `database_unavailable` | PostgreSQL no responde; incluye `Retry-After: 5` |
| 500 | `internal_error` | Error inesperado; el mensaje trae un identificador que también está en el log |

- **Pool de conexiones agotado**: el pool es pequeño (5 conexiones y hasta 10 más) y esperar una libre dura como mucho `DB_CONNECT_TIMEOUT_SECONDS`; con el servicio saturado la petición recibe 503 `database_unavailable` en unos segundos, no tras los 30 s que tendría SQLAlchemy por defecto.
- **PostgreSQL caído**: 503 con mensaje genérico; el proceso sigue vivo y se recupera solo.
- **Redis caído o lento**: nunca tumba el servicio. Los listados salen de la base de datos y, tras un fallo, no se vuelve a probar Redis durante 10 s. Los listados pueden mostrar datos de hasta `CACHE_TTL_SECONDS` de antigüedad. El detalle no se cachea.

## Rendimiento

```bash
python tests/performance/check_latency.py --base-url http://<host>:8001
```

Lanza 200 consultas de listado y detalle y falla si el percentil 95 supera 1 s (SC-002).

## Límites conocidos

Sin límite de peticiones, sin TLS propio y con `/docs` público. **La lectura es abierta y expone datos de contacto de personas** (nombre, dirección, teléfono); se aceptó para un entorno de red interna y de pruebas. Ver el [README de la raíz](../../README.md).
