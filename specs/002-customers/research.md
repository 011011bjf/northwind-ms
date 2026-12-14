# Research: Clientes

No quedan `NEEDS CLARIFICATION`. Las decisiones comunes con `catalog` se reutilizan (ver
[research de catalog](../001-product-catalog/research.md)); aquí se recogen las que cambian o son
propias de este servicio.

## 1. Reutilizadas de `catalog` sin cambios

- **Acceso a datos**: SQLAlchemy 2 síncrono con psycopg 3; endpoints `def`.
- **Concurrencia (FR-008)**: columna `version` (inicia en 1); `ETag: "<version>"`; `PATCH` exige `If-Match` (428 sin él, 412 si no coincide, 404 si no existe) y actualiza con `UPDATE ... WHERE customer_id = :id AND version = :v ... RETURNING`.
- **Escritura (FR-007)**: `X-API-Key` contra `WRITE_API_KEY` con `hmac.compare_digest`; `POST` y `PATCH` solamente; 401 si falta o es inválida; el servicio no arranca sin la variable.
- **Lectura abierta (FR-013)**: decisión de la sesión de aclaración; `GET` sin credencial.
- **Fallos de infraestructura (FR-010, SC-006)**: errores de PostgreSQL → `503 database_unavailable` con `Retry-After: 5` (`pool_pre_ping`, `DB_CONNECT_TIMEOUT_SECONDS` = 3); Redis con timeouts de 0,5 s y fallo en abierto; error inesperado → `500 internal_error` con identificador; `/health` es liveness y `/health/ready` es readiness (PostgreSQL obligatorio, Redis informa `cache: degraded`).
- **Paginación y errores**: `limit` 1–100 (20 por defecto), `offset`; respuesta `{items, total, limit, offset}`; errores `{"error": {"code", "message", "details"}}`.
- **Esquema y permisos**: el administrador crea el esquema `customers` y el usuario `customers_svc` (`USAGE, CREATE` solo sobre ese esquema); Alembic crea las tablas y guarda `alembic_version` en el esquema.

## 2. Clave primaria natural de cinco caracteres

- **Decision**: la clave primaria es `customer_id`, `varchar(5)`, asignada por quien crea el cliente (no hay secuencia). Se valida con el patrón `^[A-Za-z0-9]{5}$` y se normaliza a mayúsculas antes de guardar; la base de datos añade una restricción `CHECK (customer_id ~ '^[A-Z0-9]{5}$')`. El mismo patrón se aplica al identificador de la ruta.
- **Rationale**: conserva los códigos de Northwind (`ALFKI`, …), que otros servicios usarán como referencia. La normalización evita que `alfki` y `ALFKI` sean clientes distintos. Se verificó en el archivo real que los 91 códigos son únicos y de cinco letras mayúsculas.
- **Código inexistente o malformado en la ruta**: un código con formato inválido (p. ej. `ab`) devuelve 404, igual que uno bien formado que no existe; no hace falta distinguirlos y se evita revelar el formato interno. En el cuerpo de un `POST`, un formato inválido sí devuelve 422 con detalle.
- **Alternatives**: clave sustituta autonumérica con el código como columna única (más piezas y el código dejaría de ser la referencia natural); aceptar cualquier longitud (rompe la compatibilidad con Northwind).

## 3. Alta con código duplicado (FR-004)

- **Decision**: el `POST` inserta directamente y traduce la violación de la clave primaria a `409 conflict` con un mensaje que indica que el código ya existe. No se hace una consulta previa.
- **Rationale**: la restricción de la base de datos es la única comprobación libre de condiciones de carrera: dos altas simultáneas con el mismo código dejan exactamente una y un 409.
- **Alternatives**: `SELECT` previo y luego `INSERT` (carrera entre ambos pasos).

## 4. Inmutabilidad del código (FR-005)

- **Decision**: el esquema de actualización no incluye `customer_id` y rechaza campos desconocidos (`extra=forbid`), de modo que enviar `customer_id` en un `PATCH` devuelve 422. No se compara con el código de la ruta aunque coincida.
- **Rationale**: una regla simple y uniforme: el código nunca se envía en una actualización.

## 5. Campos opcionales vacíos (edge case de la spec)

- **Decision**: en el servicio de clientes, un texto opcional vacío o solo con espacios se convierte en `NULL` al validar (en alta y en actualización), y los obligatorios (`company_name`) con solo espacios se rechazan con 422. Se recortan los espacios de los extremos en todos los textos.
- **Rationale**: la spec lo exige ("se tratan como ausentes"). Resuelve en este servicio la ambigüedad U2 que `catalog` dejó abierta; `catalog` no se modifica en esta feature.
- **Alternatives**: guardar la cadena vacía (contradice la spec).

## 6. Filtros y búsqueda (FR-001)

- **Decision**: parámetros opcionales `country` y `city` (coincidencia exacta sin distinguir mayúsculas, con `lower(col) = lower(:v)`) y `search` (coincidencia parcial en `company_name` con `ILIKE`, escapando `%`, `_` y `\` del texto del usuario para que se traten como literales). Orden por `customer_id` ascendente. Índices funcionales sobre `lower(country)` y `lower(city)`.
- **Rationale**: lo pedido por la spec con consultas parametrizadas; el escape evita que `search=%` devuelva todo o cargue el motor con patrones patológicos.
- **Alternatives**: búsqueda de texto completo (excesiva para 91 filas); `country` por prefijo (no pedido).

## 7. Caché de listados

- **Decision**: solo se cachea `GET /customers`. Clave `customers:list:customers:g<generación>:<hash de parámetros>`, generación en `customers:gen:customers`, TTL de 30 s (`CACHE_TTL_SECONDS`). Cada escritura incrementa la generación. El detalle no se cachea para que `ETag` refleje siempre la versión real. Redis es el mismo servidor que usa `catalog`; el prefijo `customers:` evita colisiones y no se comparten claves (Principio II). Opcionalmente puede usarse otro número de base en `REDIS_URL`.
- **Rationale**: mismo razonamiento y mecanismo que en `catalog`.
- **Alternatives**: cachear detalle (ETag obsoleto); instancia de Redis dedicada (infraestructura extra no pedida).

## 8. Carga inicial desde `northwind.sql` (FR-011)

- **Decision**: `python -m app.seed --file <ruta>` lee solo las sentencias `INSERT INTO customers VALUES (...);` y las inserta en el esquema `customers` con `ON CONFLICT DO NOTHING` (idempotente). Ruta por argumento o por `NORTHWIND_SQL_PATH`. Nunca se ejecuta el `.sql` completo.
- **Verificado contra el archivo real** (`C:\Users\program\Downloads\northwind.sql`): 91 sentencias de una línea, posicionales, con 11 valores: `(customer_id, company_name, contact_name, contact_title, address, city, region, postal_code, country, phone, fax)`. Los 91 códigos son únicos y cumplen `^[A-Z]{5}$`; 72 filas contienen `NULL` (sobre todo `region`) y 7 contienen comillas escapadas (`''`). Coincide con SC-003.
- **Conversión**: se descarta `fax` (la spec no lo incluye); `NULL` se conserva; las comillas escapadas se reutilizan del analizador de `catalog` (se copia y se adapta, no se importa).
- **Alternatives**: cargar el `.sql` completo en `public` (viola el aislamiento y es destructivo: contiene `DROP TABLE` de todas las tablas de Northwind).

## 9. Despliegue y pruebas

- **Decision**: imagen `python:3.12-slim`, usuario no root, `uvicorn`; en 192.168.254.50 con `docker run --env-file` y puerto `8001:8000` para convivir con `catalog` (8000). Tests: unitarios, integración contra PostgreSQL de pruebas y `fakeredis`, y de contrato contra `contracts/openapi.yaml`. Desde el inicio el test de paridad del contrato compara también los códigos de error declarados y los límites de los parámetros (lección de la revisión de `catalog`).
- **Rationale**: mismo contrato operativo (Principio V) sin orquestación adicional.
- **Seguridad pendiente de decisión**: sin límite de peticiones, `X-API-Key` en claro sin TLS delante y `/docs` público, igual que en `catalog`; y la lectura abierta expone datos de contacto (supuesto de la spec). Se decide junto con `catalog`, no por servicio.
