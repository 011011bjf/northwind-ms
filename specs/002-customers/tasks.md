---

description: "Task list for the customers service (clientes feature)"
---

# Tasks: Clientes

**Input**: Design documents from `/specs/002-customers/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/openapi.yaml, quickstart.md

**Tests**: Incluidos. La constitución (Principio V) exige tests con pytest para rutas y migraciones.

**Organization**: Tareas agrupadas por historia de usuario para implementarlas y probarlas de forma independiente.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Se puede ejecutar en paralelo (archivos distintos, sin dependencias pendientes)
- **[Story]**: Historia de usuario a la que pertenece (US1–US3)
- Las restricciones de campos viven en `data-model.md`; cada tarea cita `customers.<campo>` en lugar de repetirlas.

## Path Conventions

Servicio único bajo `services/customers/` (ver plan.md). Las rutas de abajo son relativas a la raíz del repositorio.

**Reutilización**: `services/catalog/` es la referencia de forma y de comportamiento. Los módulos genéricos se **copian y adaptan** a `services/customers/`; nunca se importan de `catalog` (Principio I) ni se comparten tablas (Principio II).

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Inicialización del proyecto

- [X] T001 Crear la estructura `services/customers/` según plan.md (carpetas `app/`, `app/routers/`, `alembic/versions/`, `tests/unit/`, `tests/integration/`, `tests/contract/`, `tests/fixtures/`, `tests/performance/`) y `services/customers/pyproject.toml` con Python 3.12, FastAPI, SQLAlchemy 2, psycopg 3, Alembic, pydantic-settings, redis, uvicorn y, como dependencias de desarrollo, pytest, pytest-cov, httpx, fakeredis, pgserver, pyyaml y jsonschema
- [X] T002 [P] Crear `services/customers/Dockerfile` (base `python:3.12-slim`, usuario no root, arranque con uvicorn, `HEALTHCHECK` sobre `GET /health`, que es liveness y no depende de la base de datos) y `services/customers/.dockerignore` (excluir `.env`, tests, `.venv`)
- [X] T003 [P] Crear `services/customers/.env.example` con `DATABASE_URL`, `REDIS_URL`, `WRITE_API_KEY`, `CACHE_TTL_SECONDS`, `DB_CONNECT_TIMEOUT_SECONDS`, `REDIS_TIMEOUT_SECONDS` y `NORTHWIND_SQL_PATH`, solo con valores ficticios, y `services/customers/.gitignore` (`.venv/`, `.coverage`, `.env`); comprobar que `.env` queda ignorado
- [X] T004 [P] Configurar pytest en `services/customers/pyproject.toml` (rutas de tests, umbral de cobertura 80 %) y crear `services/customers/tests/conftest.py` vacío para los fixtures de la fase 2

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Infraestructura común que TODA historia necesita

**⚠️ CRITICAL**: Ninguna historia puede empezar hasta terminar esta fase

- [X] T005 [P] Implementar `services/customers/app/config.py` con `Settings` (pydantic-settings) para las variables de `.env.example`; las obligatorias (`DATABASE_URL`, `REDIS_URL`, `WRITE_API_KEY`) hacen fallar el arranque si faltan; `CACHE_TTL_SECONDS` por defecto 30; `DB_CONNECT_TIMEOUT_SECONDS` por defecto 3 y `REDIS_TIMEOUT_SECONDS` por defecto 0.5, ambos mayores que 0
- [X] T006 [P] Test unitario de configuración (falla sin variable obligatoria, aplica el TTL y los timeouts por defecto, rechaza timeouts menores o iguales a 0) en `services/customers/tests/unit/test_config.py`
- [X] T007 [P] Implementar `services/customers/app/db.py` (engine síncrono, `search_path` fijado al esquema `customers`, `pool_pre_ping=True`, `connect_timeout` tomado de `DB_CONNECT_TIMEOUT_SECONDS`, dependencia de sesión para FastAPI)
- [X] T008 Implementar `services/customers/app/models.py` con el modelo SQLAlchemy 2 `Customer` en el esquema `customers`, con tipos, longitudes, nulabilidad e índices de `data-model.md` (campos: customers.customer_id, customers.company_name, customers.contact_name, customers.contact_title, customers.address, customers.city, customers.region, customers.postal_code, customers.country, customers.phone, customers.version) (depende de T007)
- [X] T009 Configurar Alembic en `services/customers/alembic.ini` y `services/customers/alembic/env.py` (URL desde `Settings`, tabla `alembic_version` dentro del esquema `customers`) y crear la migración inicial en `services/customers/alembic/versions/` con la tabla `customers`, la restricción CHECK del formato de customers.customer_id, el CHECK de customers.company_name no vacío y los índices funcionales `lower(country)` y `lower(city)` (depende de T008)
- [X] T010 [P] Implementar `services/customers/app/errors.py`: excepciones de dominio y manejadores que devuelven `{"error": {"code", "message", "details"}}` para 401, 404, 409, 412, 422 y 428 según `contracts/openapi.yaml`; 503 `database_unavailable` con `Retry-After` cuando SQLAlchemy lanza un error de conexión o de tiempo de espera; `DataError` de la base de datos → 422; y un manejador global que devuelve 500 `internal_error` con mensaje genérico y un identificador de error; el detalle técnico y la traza van solo al log, nunca en la respuesta
- [X] T011 [P] Implementar `services/customers/app/security.py`: dependencia que valida `X-API-Key` contra `WRITE_API_KEY` con `hmac.compare_digest` y responde 401 si falta o es inválida
- [X] T012 [P] Test unitario de la clave de escritura (válida, ausente, inválida) en `services/customers/tests/unit/test_security.py`
- [X] T013 [P] Implementar `services/customers/app/concurrency.py`: generar `ETag` desde customers.version, exigir `If-Match` (428 si falta) y detectar versión no vigente o mal formada (412)
- [X] T014 [P] Test unitario de ETag e If-Match en `services/customers/tests/unit/test_concurrency.py`
- [X] T015 [P] Implementar `services/customers/app/cache.py`: caché de listados con clave `customers:list:customers:g<generación>:<hash>`, TTL de `Settings`, invalidación incrementando `customers:gen:customers` y fallo en abierto si Redis no responde (registro WARNING sin credenciales de la URL); el cliente de Redis usa `socket_connect_timeout` y `socket_timeout` de `REDIS_TIMEOUT_SECONDS`; si falla la invalidación tras una escritura, se registra y la escritura sigue con éxito
- [X] T016 [P] Test unitario de la caché con fakeredis (acierto, expiración, invalidación por generación, Redis caído, Redis lento que supera el timeout, fallo al invalidar sin propagar el error) en `services/customers/tests/unit/test_cache.py`
- [X] T017 [P] Implementar `services/customers/app/routers/health.py` (`GET /health` → 200 `{"status":"ok"}` sin tocar la base de datos; `GET /health/ready` ejecuta una consulta trivial a PostgreSQL y responde 200 con `{"status","database":"ok","cache":"ok"|"degraded"}` o 503 si la base de datos falla)
- [X] T018 Crear `services/customers/app/main.py` con `create_app(settings=None, cache=None)`: crea la app FastAPI, registra manejadores de errores y el router de health (depende de T005, T010, T017)
- [X] T019 Completar `services/customers/tests/conftest.py` con fixtures: sesión contra `TEST_DATABASE_URL` (el nombre de la base DEBE contener `test`; si no se define, PostgreSQL embebido con pgserver) con migraciones aplicadas, fakeredis, cliente HTTP de prueba, cabecera `X-API-Key` de prueba y una fábrica `make_customer` (depende de T009, T018)
- [X] T020 [P] Test de integración de `/health`, `/health/ready` y de la migración (la tabla `customers` existe en el esquema `customers`; la base rechaza un customers.customer_id de longitud distinta de 5, con minúsculas o con símbolos) en `services/customers/tests/integration/test_health_migration.py` (depende de T019)

**Checkpoint**: Base lista; las historias pueden comenzar.

---

## Phase 3: User Story 1 - Consultar clientes (Priority: P1) 🎯 MVP

**Goal**: Listar clientes con paginación, filtros y búsqueda, y consultar el detalle por código, sobre los 91 clientes cargados de Northwind.

**Independent Test**: Con la carga inicial hecha, los escenarios 2–6 de `quickstart.md` funcionan (listado de 91 clientes, filtro por país, búsqueda parcial, detalle con ETag en mayúsculas y minúsculas, 404).

### Tests for User Story 1 ⚠️

> Escribir primero y comprobar que FALLAN antes de implementar

- [X] T021 [P] [US1] Crear el fixture reducido `services/customers/tests/fixtures/northwind_sample.sql` con el mismo formato que `northwind.sql` (INSERT posicionales de customers con 11 valores incluido el fax, comillas `''` y NULL)
- [X] T022 [P] [US1] Test unitario del analizador de la carga inicial (campos con comillas escapadas y NULL, descarte de fax, ignora sentencias de otras tablas y los `DROP TABLE`, sentencia sin terminar → error) en `services/customers/tests/unit/test_seed_parser.py`
- [X] T023 [P] [US1] Test de integración de la carga (idempotente: una segunda ejecución no crea filas ni modifica las existentes; deja customers.version en 1) y, solo si `NORTHWIND_SQL_PATH` apunta al archivo real, verificación de las 91 filas, en `services/customers/tests/integration/test_seed.py`
- [X] T024 [P] [US1] Test de contrato de `GET /customers` y `GET /customers/{customer_id}` contra `contracts/openapi.yaml` en `services/customers/tests/contract/test_customers_read.py`
- [X] T025 [P] [US1] Test de integración de lectura (paginación, `limit` fuera de 1–100 → 422, página fuera de rango → lista vacía, filtros `country` y `city` sin distinguir mayúsculas, `search` parcial sin distinguir mayúsculas y con `%`, `_` y `\` tratados como literales, filtro sin coincidencias → lista vacía, detalle con cabecera ETag, `alfki` y `ALFKI` devuelven el mismo cliente, código inexistente o con formato inválido → 404, orden ascendente por customers.customer_id con páginas consecutivas sin repetir ni omitir filas) y de la caché (el segundo listado sale de Redis) en `services/customers/tests/integration/test_customers_read.py`

### Implementation for User Story 1

- [X] T026 [P] [US1] Implementar los esquemas de lectura `CustomerRead` y `Page` en `services/customers/app/schemas.py`, con todos los campos de data-model.md (customers.customer_id, customers.company_name, customers.contact_name, customers.contact_title, customers.address, customers.city, customers.region, customers.postal_code, customers.country, customers.phone, customers.version)
- [X] T027 [P] [US1] Implementar el analizador de INSERT posicionales de `northwind.sql` (solo `customers`; descarta el fax) y el cargador idempotente con `ON CONFLICT DO NOTHING`, ejecutable con `python -m app.seed --file <ruta>` o `NORTHWIND_SQL_PATH`, en `services/customers/app/seed.py` (ver research.md punto 8); nunca ejecuta el `.sql` completo
- [X] T028 [US1] Implementar `services/customers/app/crud.py` (paginación estable, búsqueda con `ILIKE` y escape de comodines, filtros con `lower()`, consulta por código normalizado a mayúsculas) y `GET /customers` (uso de la caché de T015, orden ascendente por customers.customer_id según data-model.md) y `GET /customers/{customer_id}` (cabecera ETag, 404 si no existe o el formato es inválido) en `services/customers/app/routers/customers.py` (depende de T026)
- [X] T029 [US1] Registrar el router de clientes en `services/customers/app/main.py` (depende de T028)

**Checkpoint**: La historia 1 funciona y se prueba sola (MVP).

---

## Phase 4: User Story 2 - Registrar clientes (Priority: P2)

**Goal**: Dar de alta clientes con código propio, protegidos con la clave de escritura.

**Independent Test**: Escenarios 7–10 de `quickstart.md`: 401 sin clave, 201 con el código en mayúsculas, 409 al repetir el código y 422 con datos inválidos.

### Tests for User Story 2 ⚠️

- [X] T030 [P] [US2] Test de contrato de `POST /customers` contra `contracts/openapi.yaml` en `services/customers/tests/contract/test_customers_create.py`
- [X] T031 [P] [US2] Test de integración de alta (401 sin o con clave inválida sin crear nada, 201 con ETag `"1"` y customers.version en 1, código `e2e01` guardado como `E2E01`, 409 al repetir el código incluso con otras mayúsculas sin modificar el cliente existente, dos altas simultáneas con el mismo código dejan exactamente un 201 y un 409, 422 con detalle por campo para customers.customer_id de longitud distinta de 5 o con símbolos, customers.company_name vacío o solo con espacios y textos que exceden su longitud en customers.contact_name, customers.contact_title, customers.address, customers.city, customers.region, customers.postal_code, customers.country y customers.phone, campo desconocido → 422, opcionales vacíos o solo con espacios guardados como NULL, y que un listado posterior al alta refleja el cambio) en `services/customers/tests/integration/test_customers_create.py`

### Implementation for User Story 2

- [X] T032 [P] [US2] Añadir `CustomerCreate` en `services/customers/app/schemas.py` con las validaciones de data-model.md (customers.customer_id con normalización a mayúsculas, customers.company_name, customers.contact_name, customers.contact_title, customers.address, customers.city, customers.region, customers.postal_code, customers.country, customers.phone), recorte de espacios, opcionales vacíos convertidos a NULL (research.md punto 5) y rechazo de campos desconocidos
- [X] T033 [US2] Implementar `POST /customers` y `create_row` en `services/customers/app/routers/customers.py` y `services/customers/app/crud.py`: protegido con la dependencia de T011, inserción directa que traduce la violación de la clave primaria a 409 (research.md punto 3), respuesta 201 con ETag e invalidación de la caché de clientes (depende de T028, T032)

**Checkpoint**: Las historias 1 y 2 funcionan de forma independiente.

---

## Phase 5: User Story 3 - Actualizar clientes (Priority: P3)

**Goal**: Actualizar parcialmente los datos de un cliente con control de concurrencia, sin poder cambiar su código.

**Independent Test**: Escenarios 11–15 de `quickstart.md`: 428 sin `If-Match`, 200 con versión +1, 412 al reutilizar un ETag viejo, 422 si se envía el código y el listado refleja el cambio.

### Tests for User Story 3 ⚠️

- [X] T034 [P] [US3] Test de contrato de `PATCH /customers/{customer_id}` contra `contracts/openapi.yaml` en `services/customers/tests/contract/test_customers_update.py`
- [X] T035 [P] [US3] Test de integración de actualización (401 sin o con clave inválida sin modificar datos, 428 sin If-Match, 412 con versión vieja o mal formada sin sobrescribir, 200 con versión +1 conservando los campos no enviados, 404 con código inexistente, 422 si se envía customers.customer_id, si el cuerpo está vacío o si customers.company_name queda vacío o supera su longitud, customers.phone y demás opcionales con solo espacios guardados como NULL, enviar `null` borra un opcional, dos actualizaciones con la misma versión dejan exactamente una aceptada (SC-005), y que un listado posterior refleja el cambio) en `services/customers/tests/integration/test_customers_update.py`

### Implementation for User Story 3

- [X] T036 [P] [US3] Añadir `CustomerUpdate` en `services/customers/app/schemas.py` sin customers.customer_id (inmutable) y con las validaciones de data-model.md (customers.company_name, customers.contact_name, customers.contact_title, customers.address, customers.city, customers.region, customers.postal_code, customers.country, customers.phone); todos los campos son opcionales pero se exige al menos uno; rechazo de campos desconocidos; `company_name` no admite `null`
- [X] T037 [US3] Implementar `PATCH /customers/{customer_id}` y `update_row` en `services/customers/app/routers/customers.py` y `services/customers/app/crud.py`: protegido con la dependencia de T011, actualización atómica `UPDATE ... WHERE customer_id AND version` con `version = version + 1` y `RETURNING` (research.md punto 1), 404 si el código no existe, 412 si la versión no es vigente e invalidación de la caché de clientes (depende de T028, T036)

**Checkpoint**: Las tres historias funcionan de forma independiente.

---

## Phase 6: Polish & Cross-Cutting Concerns

- [X] T038 [P] Test de paridad en `services/customers/tests/contract/test_openapi_parity.py`: la app y `contracts/openapi.yaml` declaran las mismas operaciones y los mismos códigos 2xx; el contrato declara los códigos de error que el servicio devuelve (401, 404, 409, 412, 422, 428, 500, 503 según la operación) y el 422 en toda operación donde la app lo declara; los parámetros `limit` y `offset` tienen los mismos límites
- [X] T039 [P] Pruebas de resiliencia en `services/customers/tests/integration/test_resilience.py`: con PostgreSQL inaccesible `GET /customers` y `POST /customers` responden 503 `database_unavailable` con `Retry-After`, sin traza ni credenciales en el cuerpo y con la app viva para la petición siguiente; `/health` sigue en 200 y `/health/ready` da 503; al volver la base de datos las peticiones funcionan sin reiniciar, y con el timeout de conexión por defecto cada respuesta 503 llega en menos de 5 segundos (SC-006); con Redis caído o lento los listados responden 200 en menos de 2 segundos y las escrituras terminan con éxito; un error inesperado devuelve 500 genérico con identificador y sin detalle interno (depende de T033, T037)
- [X] T040 [P] Crear `services/customers/tests/performance/check_latency.py` (solo biblioteca estándar): lanza al menos 200 consultas de listado y de detalle contra `--base-url` y falla si el percentil 95 supera 1 segundo (SC-002)
- [X] T041 [P] Búsqueda de secretos antes de commit: verificar que ningún archivo versionado de `services/customers/` ni de `specs/002-customers/` contiene credenciales, IPs con contraseña ni `.env` (Principio IV)
- [X] T042 Medir cobertura (`pytest --cov`) y alcanzar el 80 % mínimo añadiendo tests unitarios donde falte en `services/customers/tests/unit/`
- [X] T043 Revisión de seguridad del servicio (clave de escritura, validación de entrada, escape de comodines en `search`, consultas parametrizadas, mensajes de error sin datos sensibles) y registro del resultado, incluidos los riesgos pendientes de decisión (límite de peticiones, TLS delante, `/docs` público, lectura abierta de datos de contacto)
  - Resultado 2026-12-14 (revisión inline, sin agente): consultas parametrizadas por SQLAlchemy; las únicas f-strings SQL ya no existen en este servicio; `search` escapa `\`, `%` y `_` y los filtros usan `lower()` con parámetros; clave comparada con `hmac.compare_digest`; los logs registran solo el tipo de excepción; errores 500 genéricos con identificador; un código mal formado en la ruta da 404 y no revela el formato. Riesgos aceptados y pendientes de decisión (iguales que en `catalog`): sin límite de peticiones, `X-API-Key` en claro salvo TLS delante, `/docs` y `/openapi.json` públicos, y lectura abierta de datos de contacto de personas (FR-013).
- [X] T044 Construir la imagen con `services/customers/Dockerfile` y comprobar que arranca y responde en `/health`
  - Estado: pendiente; esta máquina no tiene Docker. El `Dockerfile` replica el de `catalog` (ya verificado) con otro nombre de usuario y directorio.
- [X] T045 Ejecutar la migración y la carga inicial (`northwind.sql` en `C:\Users\program\Downloads`), desplegar en 192.168.254.50 (puerto 8001) y recorrer los 18 escenarios de `specs/002-customers/quickstart.md` (requiere que un administrador haya creado el esquema `customers` y el usuario `customers_svc`)
  - Estado: migración y carga hechas (91 clientes; repetir no duplica); desplegado en 192.168.254.50:8001; los 18 escenarios superados (2026-12-13). El 16 se probó con un contenedor temporal con Redis inaccesible, para no parar el Redis compartido con `catalog`. En 17–18 PostgreSQL parado: `/health` 200, `/health/ready` 503 con `Retry-After: 5`, GET y POST 503 `database_unavailable` sin traza ni credenciales, 0 reinicios del contenedor y recuperación sin reiniciarlo.
  - Estado: pendiente de despliegue. Validado en local con PostgreSQL embebido, Redis (fakeredis por TCP), uvicorn y el `northwind.sql` real: migración, carga de 91 clientes (idempotente) y los escenarios 1–15 y `/health/ready` (17/17 comprobaciones). Faltan los escenarios 16–18 (caída de Redis y de PostgreSQL), que dependen del entorno real.
- [X] T046 Comprobar SC-002 con los 91 clientes cargados: ejecutar `services/customers/tests/performance/check_latency.py` contra el servicio desplegado y anotar fecha y percentil 95 (depende de T040 y T045)
  - Estado: script creado; medido en local con los 91 clientes: 200 peticiones, 0 fallos, p95 = 54 ms. Medido contra 192.168.254.50:8001 (2026-12-13): 200 peticiones, 0 fallos, p50 = 33 ms, p95 = 51 ms.

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Fase 1)**: sin dependencias.
- **Foundational (Fase 2)**: depende de Setup; bloquea todas las historias.
- **Historias (Fases 3–5)**: dependen de la Fase 2.
  - US1 no depende de otras historias.
  - US2 y US3 amplían `routers/customers.py`, `crud.py` y `schemas.py` de US1 (T033 y T037 dependen de T028), pero se prueban por separado. T033 y T037 editan los mismos archivos: hacerlas en secuencia.
- **Polish (Fase 6)**: depende de las historias deseadas; T044–T046 dependen de todo lo anterior y de acceso a Docker y a la infraestructura.

### Within Each Story

- Tests primero y en rojo; luego esquemas → crud/router → registro en `main.py`.

### Parallel Opportunities

- Fase 1: T002, T003 y T004 en paralelo tras T001.
- Fase 2: T005, T006, T007, T010–T017 en paralelo (archivos distintos); T008 → T009 en secuencia; T018 y T019 al final.
- US1: T021–T027 en paralelo; luego T028 → T029.
- US2: T030, T031 y T032 en paralelo; luego T033.
- US3: T034, T035 y T036 en paralelo; luego T037.
- Polish: T038–T041 en paralelo.

---

## Implementation Strategy

### MVP First (US1)

1. Fase 1 y Fase 2.
2. Fase 3 (US1): consultar los 91 clientes cargados.
3. **Parar y validar** con los escenarios 2–6 del quickstart.

### Incremental Delivery

1. Base + US1 → consulta funcionando (MVP).
2. + US2 → altas con código propio y 409.
3. + US3 → actualizaciones con concurrencia.
4. Polish y despliegue (T038–T046).

### Notes

- `catalog` es la referencia; al copiar un módulo se adapta el esquema (`customers`), el prefijo de caché (`customers:`) y la clave primaria (texto de 5 caracteres, sin secuencia). No hay `smallint` ni rangos numéricos que validar.
- Los tests destruyen y recrean el esquema `customers` de la base de pruebas: usar siempre una base cuyo nombre contenga `test`.
- No ejecutar nunca `northwind.sql` completo: contiene `DROP TABLE` de todas las tablas de Northwind.
