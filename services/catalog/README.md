# catalog

Servicio REST del catálogo de Northwind: **productos, categorías y proveedores**. Lista, consulta, crea y actualiza cada uno. Es el servicio del que depende `orders` para conocer el precio vigente y el estado de un producto; la interfaz [`web`](../web) también lo consulta y lo modifica por REST.

| | |
|---|---|
| Puerto publicado | `8000` (el contenedor escucha en el 8000) |
| Esquema PostgreSQL | `catalog` (usuario `catalog_svc`, con privilegios solo sobre ese esquema) |
| Datos iniciales | 8 categorías, 29 proveedores, 77 productos (de `northwind.sql`) |
| Caché | Redis, solo para listados (TTL corto) |
| Documentación de diseño | [`specs/001-product-catalog`](../../specs/001-product-catalog) |
| Contrato OpenAPI | [`specs/001-product-catalog/contracts/openapi.yaml`](../../specs/001-product-catalog/contracts/openapi.yaml) |

## Operaciones

Las lecturas son abiertas. Toda escritura (`POST`/`PATCH`) exige la cabecera `X-API-Key`.

| Método y ruta | Acceso | Qué hace |
|---|---|---|
| `GET /health` | abierto | Liveness: el proceso vive. No toca la base de datos ni Redis |
| `GET /health/ready` | abierto | Readiness: PostgreSQL obligatorio (503 si falla); Redis solo se informa como `cache: degraded` |
| `GET /products` | abierto | Listado paginado. Filtros: `category_id`, `supplier_id`, `discontinued` |
| `GET /products/{id}` | abierto | Detalle con su categoría y su proveedor; devuelve `ETag` |
| `POST /products` | clave | Crea un producto (201) |
| `PATCH /products/{id}` | clave + `If-Match` | Actualización parcial con control de versión |
| `GET/POST /categories`, `GET/PATCH /categories/{id}` | igual | Categorías; nombre único (409 si se repite) |
| `GET/POST /suppliers`, `GET/PATCH /suppliers/{id}` | igual | Proveedores; filtro `country` en el listado |

Documentación interactiva: `GET /docs` y `GET /openapi.json` (públicas).

### Reglas importantes

- **Paginación**: `limit` 1–100 (20 por defecto) y `offset`. Respuesta `{items, total, limit, offset}`, ordenada por identificador ascendente.
- **Concurrencia optimista**: cada recurso tiene `version`. `GET` devuelve `ETag: "<version>"`; `PATCH` exige `If-Match` con ese valor. Sin él, **428**; con una versión que ya no es la vigente, **412**; el recurso no se modifica.
- **Identificadores**: enteros de 1 a 32 767. Uno mayor se trata como inexistente (404). Un valor no numérico es 422.
- **Validación**: precio entre 0 y 99 999 999,99 (dos decimales), stock y reposición entre 0 y 32 767, categoría y proveedor deben existir. Cada error se devuelve por campo.
- **Productos**: no se borran; se retiran con `discontinued: true` y siguen siendo consultables.
- **Importes** en JSON como números (`18.0`).

## Configuración

Todo por variables de entorno (o un archivo `.env` local, nunca versionado). El servicio **no arranca** si falta una obligatoria. Copia [`.env.example`](.env.example) a `.env` y rellénalo.

| Variable | Obligatoria | Por defecto | Descripción |
|---|---|---|---|
| `DATABASE_URL` | sí | | Conexión de `catalog_svc` a PostgreSQL (`postgresql+psycopg://…`) |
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
cd services/catalog
python -m venv .venv && source .venv/bin/activate     # en Windows: .venv\Scripts\activate
pip install --require-hashes -r requirements-dev.txt   # versiones exactas, con hashes
pytest                    # cobertura mínima exigida: 80 %
ruff check .
```

Las dependencias están **fijadas en `requirements.txt` (ejecución) y `requirements-dev.txt` (ejecución + desarrollo)**, con hashes; lo único que se edita a mano es `pyproject.toml`. No hace falta instalar el paquete: los tests importan `app` desde esta carpeta. Para actualizar versiones, ver el [README de la raíz](../../README.md#actualizar-dependencias-e-imagen-base).

Sin `TEST_DATABASE_URL`, los tests de integración usan un PostgreSQL embebido temporal (`pgserver`). Si lo defines, el nombre de la base **debe contener `test`**: los tests borran y recrean el esquema `catalog` y se niegan a ejecutarse contra otra base. Si defines `NORTHWIND_SQL_PATH`, se activa además un test que carga el archivo real.

### Base de datos y datos iniciales

Antes de la primera ejecución, un administrador crea el esquema y el usuario (la contraseña nunca se guarda en git):

```sql
CREATE SCHEMA catalog;
CREATE USER catalog_svc PASSWORD '<definida-por-el-administrador>';
GRANT USAGE, CREATE ON SCHEMA catalog TO catalog_svc;
ALTER ROLE catalog_svc SET search_path = catalog;
```

Después, con las variables definidas:

```bash
python -m alembic upgrade head
python -m app.seed --file "$NORTHWIND_SQL_PATH"
```

La carga es **idempotente** (repetirla no duplica nada) y solo extrae los `INSERT` de categorías, proveedores y productos.

> **Nunca ejecutes `northwind.sql` completo con `psql`**: contiene `DROP TABLE` de todas las tablas de Northwind.

### Ejecutar

```bash
uvicorn app.main:create_app --factory --port 8000
```

## Docker

```bash
docker build --build-arg GIT_SHA=$(git rev-parse --short HEAD) -t catalog:latest services/catalog
docker run -d --name catalog --env-file <ruta-del-env-en-el-host> -p 8000:8000 catalog:latest
```

La imagen parte de `python:3.12-slim` **fijada por digest**, instala las dependencias solo desde `requirements.txt` (`pip --require-hashes`, que rechaza cualquier paquete cuyo hash no coincida), corre con un usuario sin privilegios y su `HEALTHCHECK` consulta `/health`. Las dependencias van en su propia capa, así que un cambio de código no las reinstala. El archivo de entorno vive solo en el host de despliegue.

## Ejemplos

```bash
BASE=http://localhost:8000; KEY=<WRITE_API_KEY>

curl "$BASE/products?category_id=1&limit=5"
curl -i "$BASE/products/3"                                   # ver la cabecera ETag

curl -X POST "$BASE/products" -H "X-API-Key: $KEY" -H "Content-Type: application/json" \
     -d '{"product_name":"Té de prueba","category_id":1,"supplier_id":1,"unit_price":12.5}'

curl -X PATCH "$BASE/products/3" -H "X-API-Key: $KEY" -H "If-Match: \"1\"" \
     -H "Content-Type: application/json" -d '{"unit_price":11}'
```

## Errores y resiliencia

Los errores tienen siempre la misma forma, sin trazas ni credenciales:

```json
{"error": {"code": "validation_error", "message": "...", "details": [{"field": "unit_price", "message": "..."}]}}
```

| Código HTTP | `code` | Cuándo |
|---|---|---|
| 401 | `unauthorized` | Falta la clave o es inválida (se comprueba **antes** de leer el cuerpo) |
| 404 | `not_found` | El recurso no existe |
| 409 | `conflict` | Nombre de categoría duplicado |
| 412 / 428 | `version_mismatch` / `precondition_required` | `If-Match` desactualizado o ausente |
| 422 | `validation_error` | Datos inválidos, con detalle por campo |
| 503 | `database_unavailable` | PostgreSQL no responde; incluye `Retry-After: 5` |
| 500 | `internal_error` | Error inesperado; el mensaje trae un identificador que también está en el log |

- **Pool de conexiones agotado**: el pool es pequeño (5 conexiones y hasta 10 más) y esperar una libre dura como mucho `DB_CONNECT_TIMEOUT_SECONDS`; con el servicio saturado la petición recibe 503 `database_unavailable` en unos segundos, no tras los 30 s que tendría SQLAlchemy por defecto.
- **PostgreSQL caído**: 503 con mensaje genérico; el proceso sigue vivo y se recupera solo al volver la base de datos.
- **Redis caído o lento**: nunca tumba el servicio. Los listados salen de la base de datos y, tras un fallo, no se vuelve a probar Redis durante 10 s para no frenar cada petición. Una escritura nunca falla porque falle la invalidación; los listados pueden mostrar datos de hasta `CACHE_TTL_SECONDS` de antigüedad.
- **Caché**: solo los listados. El detalle no se cachea, para que el `ETag` refleje siempre la versión real. Las escrituras invalidan por generación solo su propio recurso.

## Rendimiento

```bash
python tests/performance/check_latency.py --base-url http://<host>:8000
```

Lanza 200 consultas de listado y detalle y falla si el percentil 95 supera 1 s (SC-002).

## Límites conocidos

Sin límite de peticiones, sin TLS propio (la `X-API-Key` viaja en claro si no hay TLS delante) y con `/docs` público. Son decisiones pendientes comunes a los tres servicios; ver el [README de la raíz](../../README.md).
