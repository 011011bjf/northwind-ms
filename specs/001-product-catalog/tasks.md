---

description: "Task list for the catalog service (product catalog feature)"
---

# Tasks: Catálogo de productos

**Input**: Design documents from `/specs/001-product-catalog/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/openapi.yaml, quickstart.md

**Tests**: Incluidos. La constitución (Principio V) exige tests con pytest para rutas y migraciones.

**Organization**: Tareas agrupadas por historia de usuario para implementarlas y probarlas de forma independiente.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Se puede ejecutar en paralelo (archivos distintos, sin dependencias pendientes)
- **[Story]**: Historia de usuario a la que pertenece (US1–US4)
- Las restricciones de campos viven en `data-model.md`; cada tarea cita `tabla.campo` en lugar de repetirlas.

## Path Conventions

Servicio único bajo `services/catalog/` (ver plan.md). Las rutas de abajo son relativas a la raíz del repositorio.

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Inicialización del proyecto

- [X] T001 Crear la estructura `services/catalog/` según plan.md (carpetas `app/`, `app/routers/`, `alembic/versions/`, `tests/unit/`, `tests/integration/`, `tests/contract/`) y `services/catalog/pyproject.toml` con Python 3.12, FastAPI, SQLAlchemy 2, psycopg 3, Alembic, pydantic-settings, redis, uvicorn y, como dependencias de desarrollo, pytest, pytest-cov, httpx y fakeredis
- [X] T002 [P] Crear `services/catalog/Dockerfile` (base `python:3.12-slim`, usuario no root, arranque con uvicorn, `HEALTHCHECK` sobre `GET /health`, que es liveness y no depende de la base de datos) y `services/catalog/.dockerignore` (excluir `.env`, tests, `.venv`)
- [X] T003 [P] Crear `services/catalog/.env.example` con `DATABASE_URL`, `REDIS_URL`, `WRITE_API_KEY`, `CACHE_TTL_SECONDS`, `DB_CONNECT_TIMEOUT_SECONDS`, `REDIS_TIMEOUT_SECONDS` y `NORTHWIND_SQL_PATH`, solo con valores ficticios; comprobar que `.gitignore` excluye `.env`
- [X] T004 [P] Configurar pytest en `services/catalog/pyproject.toml` (rutas de tests, umbral de cobertura 80 %) y crear `services/catalog/tests/conftest.py` vacío para los fixtures de la fase 2

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Infraestructura común que TODA historia necesita

**⚠️ CRITICAL**: Ninguna historia puede empezar hasta terminar esta fase

- [X] T005 [P] Implementar `services/catalog/app/config.py` con `Settings` (pydantic-settings) para las variables de `.env.example`; las obligatorias (`DATABASE_URL`, `REDIS_URL`, `WRITE_API_KEY`) hacen fallar el arranque si faltan; `CACHE_TTL_SECONDS` por defecto 30; `DB_CONNECT_TIMEOUT_SECONDS` por defecto 3 y `REDIS_TIMEOUT_SECONDS` por defecto 0.5, ambos mayores que 0
- [X] T006 [P] Test unitario de configuración (falla sin variable obligatoria, aplica el TTL y los timeouts por defecto, rechaza timeouts menores o iguales a 0) en `services/catalog/tests/unit/test_config.py`
- [X] T007 [P] Implementar `services/catalog/app/db.py` (engine síncrono, `search_path` fijado al esquema `catalog`, `pool_pre_ping=True` para descartar conexiones muertas, `connect_timeout` tomado de `DB_CONNECT_TIMEOUT_SECONDS`, dependencia de sesión para FastAPI)
- [X] T008 Implementar `services/catalog/app/models.py` con los modelos SQLAlchemy 2 `Category`, `Supplier` y `Product` en el esquema `catalog`, con tipos, longitudes, nulabilidad, valores por defecto, claves foráneas e índices de `data-model.md` (campos: categories.category_id, categories.category_name, categories.description, categories.version; suppliers.supplier_id, suppliers.company_name, suppliers.contact_name, suppliers.contact_title, suppliers.address, suppliers.city, suppliers.region, suppliers.postal_code, suppliers.country, suppliers.phone, suppliers.version; products.product_id, products.product_name, products.supplier_id, products.category_id, products.quantity_per_unit, products.unit_price, products.units_in_stock, products.units_on_order, products.reorder_level, products.discontinued, products.version) (depende de T007)
- [X] T009 Configurar Alembic en `services/catalog/alembic.ini` y `services/catalog/alembic/env.py` (URL desde `Settings`, tabla `alembic_version` dentro del esquema `catalog`) y crear la migración inicial en `services/catalog/alembic/versions/` con las tres tablas, restricciones CHECK `>= 0` de products.unit_price, products.units_in_stock, products.units_on_order y products.reorder_level, la unicidad de categories.category_name y los índices (depende de T008)
- [X] T010 [P] Implementar `services/catalog/app/errors.py`: excepciones de dominio y manejadores que devuelven `{"error": {"code", "message", "details"}}` para 401, 404, 409, 412, 422 y 428 según `contracts/openapi.yaml`; además, 503 `database_unavailable` con cabecera `Retry-After` cuando SQLAlchemy lanza un error de conexión o de tiempo de espera (`OperationalError`, `TimeoutError`), y un manejador global que devuelve 500 `internal_error` con mensaje genérico y un identificador de error; el detalle técnico y la traza van solo al log, nunca en la respuesta
- [X] T011 [P] Implementar `services/catalog/app/security.py`: dependencia que valida `X-API-Key` contra `WRITE_API_KEY` con `hmac.compare_digest` y responde 401 si falta o es inválida
- [X] T012 [P] Test unitario de la clave de escritura (válida, ausente, inválida) en `services/catalog/tests/unit/test_security.py`
- [X] T013 [P] Implementar `services/catalog/app/concurrency.py`: generar `ETag` desde `version` (categories.version, suppliers.version, products.version), exigir `If-Match` (428 si falta) y detectar versión no vigente (412)
- [X] T014 [P] Test unitario de ETag e If-Match en `services/catalog/tests/unit/test_concurrency.py`
- [X] T015 [P] Implementar `services/catalog/app/cache.py`: caché de listados con clave `catalog:list:<recurso>:g<generación>:<hash>`, TTL de `Settings`, invalidación incrementando `catalog:gen:<recurso>` y fallo en abierto si Redis no responde, registrando el error con el módulo `logging` (nivel WARNING, sin incluir credenciales de la URL); el cliente de Redis usa `socket_connect_timeout` y `socket_timeout` de `REDIS_TIMEOUT_SECONDS` para que el fallo en abierto sea rápido; si falla la invalidación tras una escritura, se registra y la escritura sigue con éxito (los listados pueden quedar desactualizados hasta el TTL)
- [X] T016 [P] Test unitario de la caché con fakeredis (acierto, expiración, invalidación por generación, Redis caído, Redis lento que supera el timeout, fallo al invalidar sin propagar el error) en `services/catalog/tests/unit/test_cache.py`
- [X] T017 [P] Implementar `services/catalog/app/routers/health.py` (`GET /health` → 200 `{"status":"ok"}` sin tocar la base de datos, como liveness; `GET /health/ready` ejecuta una consulta trivial a PostgreSQL y responde 200 con `{"status","database":"ok","cache":"ok"|"degraded"}` o 503 si la base de datos falla; Redis caído solo marca `cache: degraded`)
- [X] T018 Crear `services/catalog/app/main.py`: crea la app FastAPI, registra manejadores de errores y el router de health (depende de T005, T010, T017)
- [X] T019 Completar `services/catalog/tests/conftest.py` con fixtures: sesión contra `TEST_DATABASE_URL` con migraciones aplicadas, fakeredis, cliente HTTP de prueba y cabecera `X-API-Key` de prueba (depende de T009, T018)
- [X] T020 [P] Test de integración de `/health`, `/health/ready` y de la migración (las tres tablas existen en el esquema `catalog`) en `services/catalog/tests/integration/test_health_migration.py` (depende de T019)

**Checkpoint**: Base lista; las historias pueden comenzar.

---

## Phase 3: User Story 1 - Consultar el catálogo (Priority: P1) 🎯 MVP

**Goal**: Listar productos con paginación y filtros, y consultar el detalle con categoría y proveedor, sobre los datos cargados de Northwind.

**Independent Test**: Con la carga inicial hecha, el escenario 2–5 de `quickstart.md` funciona (listado de 77 productos, filtro por categoría, detalle con ETag, 404).

### Tests for User Story 1 ⚠️

> Escribir primero y comprobar que FALLAN antes de implementar

- [X] T021 [P] [US1] Crear el fixture reducido `services/catalog/tests/fixtures/northwind_sample.sql` con el mismo formato que `northwind.sql` (INSERT posicionales de categories, suppliers y products, comillas `''`, NULL, `unit_price` con ruido de coma flotante y `discontinued` 0/1)
- [X] T022 [P] [US1] Test unitario del analizador de la carga inicial (campos con comillas escapadas y NULL, orden `supplier_id` antes de `category_id`, redondeo de products.unit_price a 2 decimales, conversión de products.discontinued a booleano, descarte de picture/fax/homepage) en `services/catalog/tests/unit/test_seed_parser.py`
- [X] T023 [P] [US1] Test de integración de la carga (idempotente, reajusta secuencias, deja products con sus claves foráneas válidas) en `services/catalog/tests/integration/test_seed.py`
- [X] T024 [P] [US1] Test de contrato de `GET /products` y `GET /products/{product_id}` contra `contracts/openapi.yaml` en `services/catalog/tests/contract/test_products_read.py`
- [X] T025 [P] [US1] Test de integración de lectura de productos (paginación, `limit` fuera de 1–100 → 422, página fuera de rango → lista vacía, filtros por category_id, supplier_id y discontinued, detalle con categoría y proveedor y cabecera ETag, 404, producto con products.discontinued en verdadero consultable por identificador, orden ascendente por products.product_id con páginas consecutivas sin repetir ni omitir filas) y de la caché (el segundo listado sale de Redis) en `services/catalog/tests/integration/test_products_read.py`

### Implementation for User Story 1

- [X] T026 [P] [US1] Implementar los esquemas de lectura `CategoryRead`, `SupplierRead`, `ProductRead`, `ProductDetail` y `Page` en `services/catalog/app/schemas.py`, con todos los campos de data-model.md (categories.category_id, categories.category_name, categories.description, categories.version; suppliers.supplier_id, suppliers.company_name, suppliers.contact_name, suppliers.contact_title, suppliers.address, suppliers.city, suppliers.region, suppliers.postal_code, suppliers.country, suppliers.phone, suppliers.version; products.product_id, products.product_name, products.supplier_id, products.category_id, products.quantity_per_unit, products.unit_price, products.units_in_stock, products.units_on_order, products.reorder_level, products.discontinued, products.version)
- [X] T027 [P] [US1] Implementar el analizador de INSERT posicionales de `northwind.sql` (solo categories, suppliers y products) y el cargador idempotente con `ON CONFLICT DO NOTHING` y reajuste de secuencias, ejecutable con `python -m app.seed --file <ruta>` o `NORTHWIND_SQL_PATH`, en `services/catalog/app/seed.py` (ver research.md punto 6)
- [X] T028 [US1] Implementar `GET /products` (paginación `limit`/`offset`, filtros `category_id`, `supplier_id`, `discontinued`, orden ascendente por products.product_id según la sección "Orden de los listados" de data-model.md, uso de la caché de T015) y `GET /products/{product_id}` (con categoría, proveedor y cabecera ETag, 404 si no existe) en `services/catalog/app/routers/products.py` (depende de T026)
- [X] T029 [US1] Registrar el router de productos en `services/catalog/app/main.py` (depende de T028)

**Checkpoint**: La historia 1 funciona y se prueba sola (MVP).

---

## Phase 4: User Story 2 - Gestionar productos (Priority: P2)

**Goal**: Crear y actualizar productos con clave de escritura y control de concurrencia.

**Independent Test**: Escenarios 6–11 de `quickstart.md`: 401 sin clave, 201 al crear, 422 con datos inválidos, 428 sin `If-Match`, 200 con versión +1 y 412 al reutilizar un ETag viejo.

### Tests for User Story 2 ⚠️

- [X] T030 [P] [US2] Test de contrato de `POST /products` y `PATCH /products/{product_id}` contra `contracts/openapi.yaml` en `services/catalog/tests/contract/test_products_write.py`
- [X] T031 [P] [US2] Test de integración de escritura de productos (401 sin o con clave inválida sin modificar datos, 201 con ETag `"1"`, 422 con precio o stock negativos o por encima del máximo de products.unit_price, products.units_in_stock, products.units_on_order y products.reorder_level (nunca un 500), identificadores fuera del rango de products.supplier_id y products.category_id, nombre vacío o demasiado largo, categoría o proveedor inexistente con detalle por campo, 428 sin If-Match, 412 con versión vieja sin sobrescribir, 200 con versión +1, 404, y que un listado posterior a la escritura refleja el cambio) en `services/catalog/tests/integration/test_products_write.py`

### Implementation for User Story 2

- [X] T032 [P] [US2] Añadir `ProductCreate` y `ProductUpdate` en `services/catalog/app/schemas.py` con las validaciones de data-model.md, incluidos sus rangos mínimo y máximo (products.product_name, products.supplier_id, products.category_id, products.quantity_per_unit, products.unit_price, products.units_in_stock, products.units_on_order, products.reorder_level, products.discontinued); en `ProductUpdate` todos los campos son opcionales pero se exige al menos uno
- [X] T033 [US2] Implementar `POST /products` y `PATCH /products/{product_id}` en `services/catalog/app/routers/products.py`: protegidos con la dependencia de T011, actualización atómica `UPDATE ... WHERE id AND version` con `version = version + 1` (research.md punto 2), traducción de violaciones de clave foránea a 422, e invalidación de la caché de productos (depende de T028, T032)

**Checkpoint**: Las historias 1 y 2 funcionan de forma independiente.

---

## Phase 5: User Story 3 - Gestionar categorías (Priority: P3)

**Goal**: Listar, consultar, crear y actualizar categorías con nombre único.

**Independent Test**: Crear una categoría, actualizarla con `If-Match` y verla en el listado; un nombre repetido da 409.

### Tests for User Story 3 ⚠️

- [X] T034 [P] [US3] Test de contrato de los endpoints de `/categories` contra `contracts/openapi.yaml` en `services/catalog/tests/contract/test_categories.py`
- [X] T035 [P] [US3] Test de integración de categorías (listado paginado, detalle con ETag, creación 201, nombre duplicado 409 también al actualizar, 422 con categories.category_name vacío o de más de 15 caracteres, 401, 428, 412, 404) en `services/catalog/tests/integration/test_categories.py`

### Implementation for User Story 3

- [X] T036 [P] [US3] Añadir `CategoryCreate` y `CategoryUpdate` en `services/catalog/app/schemas.py` con las validaciones de data-model.md (categories.category_name, categories.description)
- [X] T037 [US3] Implementar `GET/POST /categories` y `GET/PATCH /categories/{category_id}` en `services/catalog/app/routers/categories.py` (caché de listado ordenado por categories.category_id, clave de escritura, If-Match, 409 por categories.category_name duplicado; cada escritura invalida solo la caché de categorías) (depende de T036)
- [X] T038 [US3] Registrar el router de categorías en `services/catalog/app/main.py` (depende de T037)

**Checkpoint**: Las historias 1–3 funcionan de forma independiente.

---

## Phase 6: User Story 4 - Gestionar proveedores (Priority: P3)

**Goal**: Listar, consultar, crear y actualizar proveedores, y ver los productos que suministra.

**Independent Test**: Crear un proveedor, actualizar su contacto con `If-Match` y consultar `GET /products?supplier_id=` para ver sus productos.

### Tests for User Story 4 ⚠️

- [X] T039 [P] [US4] Test de contrato de los endpoints de `/suppliers` contra `contracts/openapi.yaml` en `services/catalog/tests/contract/test_suppliers.py`
- [X] T040 [P] [US4] Test de integración de proveedores (listado paginado con filtro `country`, detalle con ETag, creación 201, 422 con suppliers.company_name vacío o campos que exceden su longitud, 401, 428, 412, 404, y productos del proveedor vía `supplier_id`) en `services/catalog/tests/integration/test_suppliers.py`

### Implementation for User Story 4

- [X] T041 [P] [US4] Añadir `SupplierCreate` y `SupplierUpdate` en `services/catalog/app/schemas.py` con las validaciones de data-model.md (suppliers.company_name, suppliers.contact_name, suppliers.contact_title, suppliers.address, suppliers.city, suppliers.region, suppliers.postal_code, suppliers.country, suppliers.phone)
- [X] T042 [US4] Implementar `GET/POST /suppliers` y `GET/PATCH /suppliers/{supplier_id}` en `services/catalog/app/routers/suppliers.py` (caché de listado ordenado por suppliers.supplier_id, filtro `country`, clave de escritura, If-Match; cada escritura invalida solo la caché de proveedores) (depende de T041)
- [X] T043 [US4] Registrar el router de proveedores en `services/catalog/app/main.py` (depende de T042)

**Checkpoint**: Las cuatro historias funcionan de forma independiente.

---

## Phase 7: Polish & Cross-Cutting Concerns

- [X] T044 [P] Test que compara las rutas de la app con `contracts/openapi.yaml` (mismos paths, métodos y códigos de respuesta) en `services/catalog/tests/contract/test_openapi_parity.py`
- [X] T045 [P] Búsqueda de secretos antes de commit: verificar que ningún archivo versionado contiene credenciales, IPs con contraseña ni `.env` (Principio IV)
- [X] T046 Medir cobertura (`pytest --cov`) y alcanzar el 80 % mínimo añadiendo tests unitarios donde falte en `services/catalog/tests/unit/`
- [X] T047 Revisión de seguridad del servicio (clave de escritura, validación de entrada, consultas parametrizadas, mensajes de error sin datos sensibles)
  - Resultado 2026-12-14 (revisión inline, sin agente): consultas parametrizadas por SQLAlchemy; las únicas f-strings SQL (`app/seed.py`) usan nombres de tabla y columna internos, no entrada de usuario; clave comparada con `hmac.compare_digest`; los logs registran solo el tipo de excepción; errores 500 genéricos con identificador. Riesgos aceptados y pendientes de decisión para el despliegue: sin límite de peticiones (solo en la regla global, no en la constitución), `X-API-Key` viaja en claro salvo que haya TLS delante, y `/docs` y `/openapi.json` son públicos.
- [X] T048 Construir la imagen con `services/catalog/Dockerfile` y comprobar que arranca y responde en `/health`
- [X] T049 Ejecutar la migración y la carga inicial (`northwind.sql` en `C:\Users\program\Downloads`), desplegar en 192.168.254.50 y recorrer los 17 escenarios de `specs/001-product-catalog/quickstart.md`
- [X] T050 Comprobar SC-002 con el catálogo completo cargado: script de prueba en `services/catalog/tests/performance/check_latency.py` que lance al menos 200 consultas de listado y de detalle contra el servicio desplegado y verifique que el percentil 95 es menor de 1 segundo (depende de T049)
  - Estado: script creado y probado en local contra el servicio real con los 77 productos (p95 = 37 ms, 0 fallos). Medido contra el despliegue en 192.168.254.50:8000 el 2026-12-14: 200 peticiones, 0 fallos, p50 = 33 ms, p95 = 48 ms, máx = 76 ms (umbral 1000 ms). `/health` y `/health/ready` responden 200 y el listado devuelve total = 77. SC-002 cumplido.
- [X] T051 Pruebas de resiliencia en `services/catalog/tests/integration/test_resilience.py`: con PostgreSQL inaccesible `GET /products` y `POST /products` responden 503 `database_unavailable` con `Retry-After`, sin traza ni credenciales en el cuerpo y con la app viva para la petición siguiente; `/health` sigue en 200 y `/health/ready` da 503; con Redis caído o lento los listados responden 200 en menos de 2 segundos y las escrituras terminan con éxito; un error inesperado devuelve 500 genérico con identificador y sin detalle interno (depende de T028, T033)

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Fase 1)**: sin dependencias.
- **Foundational (Fase 2)**: depende de Setup; bloquea todas las historias.
- **Historias (Fases 3–6)**: dependen de la Fase 2.
  - US1 no depende de otras historias.
  - US2 amplía `routers/products.py` de US1 (T033 depende de T028) pero se prueba por separado.
  - US3 y US4 son independientes de US1 y US2; solo comparten `schemas.py` y `main.py` (editar en secuencia).
- **Polish (Fase 7)**: depende de las historias deseadas.

### Within Each Story

- Tests primero y en rojo; luego esquemas → router → registro en `main.py`.

### Parallel Opportunities

- Fase 1: T002, T003 y T004 en paralelo tras T001.
- Fase 2: T005, T007, T010, T011, T013, T015, T017 y sus tests en paralelo; T008 → T009 → T019 en secuencia.
- Tras la Fase 2, US3 y US4 pueden avanzar en paralelo con US1 y US2 (cuidando los archivos compartidos).
- Dentro de cada historia, todos los tests [P] se escriben juntos.

---

## Parallel Example: User Story 1

```bash
# Tests de US1 juntos:
Task: "Fixture reducido en services/catalog/tests/fixtures/northwind_sample.sql"
Task: "Test del analizador en services/catalog/tests/unit/test_seed_parser.py"
Task: "Test de contrato en services/catalog/tests/contract/test_products_read.py"
Task: "Test de integración en services/catalog/tests/integration/test_products_read.py"

# Luego en paralelo:
Task: "Esquemas de lectura en services/catalog/app/schemas.py"
Task: "Analizador y cargador en services/catalog/app/seed.py"
```

---

## Implementation Strategy

### MVP First (solo User Story 1)

1. Fase 1: Setup.
2. Fase 2: Foundational.
3. Fase 3: US1 (consulta con datos de Northwind).
4. **Detenerse y validar** con los escenarios 2–5 del quickstart.

### Incremental Delivery

1. Setup + Foundational → base lista.
2. US1 → validar (MVP).
3. US2 → validar (escritura segura).
4. US3 y US4 → validar.
5. Polish y despliegue en 192.168.254.50.

---

## Notes

- [P] = archivos distintos y sin dependencias pendientes.
- Cada tarea cita `tabla.campo` de `data-model.md` para sus restricciones; no se repiten aquí.
- `northwind.sql` no se versiona ni se ejecuta con `psql` (contiene `DROP TABLE` de todas las tablas de Northwind).
- Confirmar que los tests fallan antes de implementar y hacer commit por tarea o grupo lógico.
- Antes de cada commit se repite la comprobación de secretos de T045 (constitución, "Flujo de Desarrollo y Calidad"); no se deja solo para el final.
- `app/errors.py` y `app/concurrency.py` son archivos nuevos respecto al árbol de plan.md (soporte transversal de FR-007 y FR-011).
