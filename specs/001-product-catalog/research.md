# Research: Catálogo de productos

No quedan `NEEDS CLARIFICATION`. Las decisiones siguientes cierran lo que la spec dejaba abierto.

## 1. Acceso a datos síncrono

- **Decision**: SQLAlchemy 2 síncrono con psycopg 3; endpoints `def` de FastAPI (hilos).
- **Rationale**: el servicio es CRUD simple; evita la complejidad de async en tests y migraciones. Alembic es síncrono de todos modos.
- **Alternatives**: SQLAlchemy async + asyncpg (más piezas, sin beneficio a esta escala).

## 2. Concurrencia optimista (FR-011)

- **Decision**: columna `version` entera (inicia en 1) en las tres tablas. Respuestas de detalle y de escritura llevan `ETag: "<version>"`. `PATCH` exige `If-Match`; la actualización se hace con `UPDATE ... WHERE id = :id AND version = :v` y `version = version + 1`.
- **Rationale**: es atómico en una sola sentencia, sin bloqueos. Sin `If-Match` → 428; versión distinta → 412; recurso inexistente → 404.
- **Alternatives**: bloqueo pesimista (`SELECT FOR UPDATE`), que retiene transacciones; comparar por `updated_at`, que depende de la precisión del reloj.

## 3. Autenticación de escritura (FR-010)

- **Decision**: cabecera `X-API-Key` comparada con `WRITE_API_KEY` (variable de entorno) usando `hmac.compare_digest`. Solo `POST` y `PATCH`; `GET` abierto. Sin clave o inválida → 401. Si `WRITE_API_KEY` no está definida, el servicio no arranca (principio III).
- **Rationale**: lo más simple que da protección real y respeta el principio IV.
- **Alternatives**: JWT con roles (sin servicio de identidad todavía); sin autenticación (descartada por la entrada del plan).

## 4. Caché de listados en Redis

- **Decision**: se cachean solo `GET /products`, `/categories` y `/suppliers` (listados). Clave `catalog:list:<recurso>:g<generación>:<hash de parámetros>`. TTL corto configurable (`CACHE_TTL_SECONDS`, 30 por defecto). Cada escritura incrementa la clave de generación del recurso (`catalog:gen:<recurso>`) e invalida de golpe solo ese recurso: los items de los listados de productos llevan identificadores de categoría y proveedor, no sus datos, así que escribir en categorías o proveedores no invalida los listados de productos. Si Redis falla, se registra y se sirve desde la base de datos.
- **Rationale**: el detalle no se cachea para que `ETag` siempre refleje la versión real. Invalidar por generación evita borrar claves una a una.
- **Alternatives**: cachear detalle (arriesga ETag obsoleto); `SCAN` + `DEL` por prefijo (lento y no atómico).

## 5. Esquema, migraciones y permisos

- **Decision**: la base de datos y el esquema `catalog` con el usuario `catalog_svc` los prepara previamente un administrador (`CREATE SCHEMA`, `GRANT USAGE, CREATE` sobre ese esquema solamente); Alembic crea las tablas dentro del esquema y guarda `alembic_version` en él.
- **Rationale**: el usuario del servicio no necesita permisos globales (principio II).
- **Alternatives**: que Alembic cree el esquema (obliga a dar `CREATE` en la base de datos).

## 6. Carga inicial desde `northwind.sql`

- **Decision**: comando `python -m app.seed --file <ruta>` que lee solo las sentencias de datos de `categories`, `suppliers` y `products` y las inserta en el esquema `catalog` mediante SQLAlchemy. Es idempotente (inserta con `ON CONFLICT DO NOTHING` por clave primaria) y, al terminar, reajusta las secuencias al máximo identificador. Se ignora la columna de imagen de categorías (fuera de alcance). La ruta llega por argumento o por la variable `NORTHWIND_SQL_PATH`.
- **Rationale**: ejecutar el `.sql` completo crearía todas las tablas de Northwind en `public`, lo que viola el aislamiento (principio II) y exigiría permisos que `catalog_svc` no tiene.
- **Verificado contra el archivo real** (`C:\Users\program\Downloads\northwind.sql`, 349 810 bytes): contiene `DROP TABLE IF EXISTS` de todas las tablas de Northwind, así que ejecutarlo entero sería destructivo y confirma la decisión. Los datos son sentencias `INSERT INTO <tabla> VALUES (...);` de una línea, posicionales, sin `COPY`, con comillas escapadas como `''`. Conteos: 8 categorías, 29 proveedores, 77 productos, que coinciden con SC-003.
- **Conversiones necesarias**: `products.unit_price` es `real` en el origen (p. ej. `21.3500004`); se redondea a 2 decimales al cargar. `products.discontinued` es entero 0/1; se convierte a booleano. Se descartan `categories.picture`, `suppliers.fax` y `suppliers.homepage`, que la spec no incluye.
- **Orden de columnas** (posicional): categories `(id, nombre, descripción, imagen)`; suppliers `(id, empresa, contacto, cargo, dirección, ciudad, región, código postal, país, teléfono, fax, web)`; products `(id, nombre, supplier_id, category_id, cantidad por unidad, precio, stock, en pedido, reposición, descontinuado)`. Nótese que en el origen `supplier_id` va antes que `category_id`.
- **Ubicación**: el archivo no se versiona; se pasa por `NORTHWIND_SQL_PATH` o `--file`. Los tests usarán un fixture reducido con el mismo formato.
- **Alternatives**: cargar el `.sql` completo en `public` y copiar a `catalog` (rompe II); convertir antes a CSV (paso manual extra).

## 7. Paginación y errores

- **Decision**: `limit` (1–100, por defecto 20) y `offset`; la respuesta del listado incluye `items`, `total`, `limit`, `offset`. Errores con cuerpo `{"error": {"code", "message", "details"}}`; validación de Pydantic mapeada a 422 con detalle por campo.
- **Rationale**: cubre FR-001 y FR-007 con un formato uniforme.

## 8. Despliegue y pruebas

- **Decision**: imagen `python:3.12-slim`, usuario no root, `uvicorn`; se ejecuta en 192.168.254.50 con `docker run --env-file` (el archivo de entorno vive solo en ese host). Tests: unitarios con dobles, integración contra PostgreSQL de pruebas (`TEST_DATABASE_URL`) y `fakeredis`, y de contrato contra `contracts/openapi.yaml`.
- **Rationale**: respeta principios IV y V sin añadir orquestación que el proyecto no pidió.

## 9. Fallos de conexión con PostgreSQL y Redis

- **Decision**:
  - **PostgreSQL:** los errores de conexión o de tiempo de espera se traducen a `503 database_unavailable` con `Retry-After`, mensaje genérico y detalle solo en el log. El engine usa `pool_pre_ping=True` y `connect_timeout` configurable (`DB_CONNECT_TIMEOUT_SECONDS`, 3 s por defecto) para que una base de datos caída no deje las peticiones colgadas y las conexiones muertas se descarten tras un reinicio.
  - **Redis:** además del fallo en abierto, el cliente usa `socket_connect_timeout` y `socket_timeout` (`REDIS_TIMEOUT_SECONDS`, 0,5 s por defecto); si la invalidación tras una escritura falla, se registra y la escritura no falla. Efecto aceptado: los listados pueden estar desactualizados hasta que venza el TTL (30 s).
  - **Error inesperado:** un manejador global devuelve `500 internal_error` con un identificador que también se escribe en el log; nunca se expone la traza.
  - **Health:** `/health` es liveness y no depende de nada externo (lo usa el `HEALTHCHECK` de Docker, así un fallo de base de datos no reinicia el contenedor en bucle). `/health/ready` es readiness: comprueba PostgreSQL (503 si falla) e informa `cache: degraded` si Redis no responde, sin fallar por ello.
- **Rationale**: el proceso nunca se cae por una dependencia externa; el cliente recibe un mensaje claro y puede reintentar. Redis es opcional (solo caché); PostgreSQL es imprescindible, por eso su caída es un 503 y no un fallo en abierto.
- **Alternatives**: reintentos automáticos dentro del servicio (ocultan el problema y alargan las peticiones); que `/health` compruebe la base de datos (Docker reiniciaría el contenedor sin arreglar nada); un circuit breaker (excesivo para este alcance).
