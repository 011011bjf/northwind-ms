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

- [ ] T001 Crear la estructura `services/catalog/` según plan.md (carpetas `app/`, `app/routers/`, `alembic/versions/`, `tests/unit/`, `tests/integration/`, `tests/contract/`) y `services/catalog/pyproject.toml` con Python 3.12, FastAPI, SQLAlchemy 2, psycopg 3, Alembic, pydantic-settings, redis, uvicorn y, como dependencias de desarrollo, pytest, pytest-cov, httpx y fakeredis
- [ ] T002 [P] Crear `services/catalog/Dockerfile` (base `python:3.12-slim`, usuario no root, arranque con uvicorn) y `services/catalog/.dockerignore` (excluir `.env`, tests, `.venv`)
- [ ] T003 [P] Crear `services/catalog/.env.example` con `DATABASE_URL`, `REDIS_URL`, `WRITE_API_KEY`, `CACHE_TTL_SECONDS` y `NORTHWIND_SQL_PATH`, solo con valores ficticios; comprobar que `.gitignore` excluye `.env`
- [ ] T004 [P] Configurar pytest en `services/catalog/pyproject.toml` (rutas de tests, umbral de cobertura 80 %) y crear `services/catalog/tests/conftest.py` vacío para los fixtures de la fase 2

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Infraestructura común que TODA historia necesita

**⚠️ CRITICAL**: Ninguna historia puede empezar hasta terminar esta fase

- [ ] T005 [P] Implementar `services/catalog/app/config.py` con `Settings` (pydantic-settings) para las variables de `.env.example`; las obligatorias (`DATABASE_URL`, `REDIS_URL`, `WRITE_API_KEY`) hacen fallar el arranque si faltan; `CACHE_TTL_SECONDS` por defecto 30
- [ ] T006 [P] Test unitario de configuración (falla sin variable obligatoria, aplica el TTL por defecto) en `services/catalog/tests/unit/test_config.py`
- [ ] T007 [P] Implementar `services/catalog/app/db.py` (engine síncrono, `search_path` fijado al esquema `catalog`, dependencia de sesión para FastAPI)
- [ ] T008 Implementar `services/catalog/app/models.py` con los modelos SQLAlchemy 2 `Category`, `Supplier` y `Product` en el esquema `catalog`, con tipos, longitudes, nulabilidad, valores por defecto, claves foráneas e índices de `data-model.md` (campos: categories.category_id, categories.category_name, categories.description, categories.version; suppliers.supplier_id, suppliers.company_name, suppliers.contact_name, suppliers.contact_title, suppliers.address, suppliers.city, suppliers.region, suppliers.postal_code, suppliers.country, suppliers.phone, suppliers.version; products.product_id, products.product_name, products.supplier_id, products.category_id, products.quantity_per_unit, products.unit_price, products.units_in_stock, products.units_on_order, products.reorder_level, products.discontinued, products.version) (depende de T007)
- [ ] T009 Configurar Alembic en `services/catalog/alembic.ini` y `services/catalog/alembic/env.py` (URL desde `Settings`, tabla `alembic_version` dentro del esquema `catalog`) y crear la migración inicial en `services/catalog/alembic/versions/` con las tres tablas, restricciones CHECK `>= 0` de products.unit_price, products.units_in_stock, products.units_on_order y products.reorder_level, la unicidad de categories.category_name y los índices (depende de T008)
- [ ] T010 [P] Implementar `services/catalog/app/errors.py`: excepciones de dominio y manejadores que devuelven `{"error": {"code", "message", "details"}}` para 401, 404, 409, 412, 422 y 428 según `contracts/openapi.yaml`
- [ ] T011 [P] Implementar `services/catalog/app/security.py`: dependencia que valida `X-API-Key` contra `WRITE_API_KEY` con `hmac.compare_digest` y responde 401 si falta o es inválida
- [ ] T012 [P] Test unitario de la clave de escritura (válida, ausente, inválida) en `services/catalog/tests/unit/test_security.py`
- [ ] T013 [P] Implementar `services/catalog/app/concurrency.py`: generar `ETag` desde `version` (categories.version, suppliers.version, products.version), exigir `If-Match` (428 si falta) y detectar versión no vigente (412)
- [ ] T014 [P] Test unitario de ETag e If-Match en `services/catalog/tests/unit/test_concurrency.py`
- [ ] T015 [P] Implementar `services/catalog/app/cache.py`: caché de listados con clave `catalog:list:<recurso>:g<generación>:<hash>`, TTL de `Settings`, invalidación incrementando `catalog:gen:<recurso>` y fallo en abierto si Redis no responde
- [ ] T016 [P] Test unitario de la caché con fakeredis (acierto, expiración, invalidación por generación, Redis caído) en `services/catalog/tests/unit/test_cache.py`
- [ ] T017 [P] Implementar `services/catalog/app/routers/health.py` (`GET /health` → 200 `{"status":"ok"}`)
- [ ] T018 Crear `services/catalog/app/main.py`: crea la app FastAPI, registra manejadores de errores y el router de health (depende de T005, T010, T017)
- [ ] T019 Completar `services/catalog/tests/conftest.py` con fixtures: sesión contra `TEST_DATABASE_URL` con migraciones aplicadas, fakeredis, cliente HTTP de prueba y cabecera `X-API-Key` de prueba (depende de T009, T018)
- [ ] T020 [P] Test de integración de `/health` y de la migración (las tres tablas existen en el esquema `catalog`) en `services/catalog/tests/integration/test_health_migration.py` (depende de T019)

**Checkpoint**: Base lista; las historias pueden comenzar.

---

## Phase 3: User Story 1 - Consultar el catálogo (Priority: P1) 🎯 MVP

**Goal**: Listar productos con paginación y filtros, y consultar el detalle con categoría y proveedor, sobre los datos cargados de Northwind.

**Independent Test**: Con la carga inicial hecha, el escenario 2–5 de `quickstart.md` funciona (listado de 77 productos, filtro por categoría, detalle con ETag, 404).

### Tests for User Story 1 ⚠️

> Escribir primero y comprobar que FALLAN antes de implementar

- [ ] T021 [P] [US1] Crear el fixture reducido `services/catalog/tests/fixtures/northwind_sample.sql` con el mismo formato que `northwind.sql` (INSERT posicionales de categories, suppliers y products, comillas `''`, NULL, `unit_price` con ruido de coma flotante y `discontinued` 0/1)
- [ ] T022 [P] [US1] Test unitario del analizador de la carga inicial (campos con comillas escapadas y NULL, orden `supplier_id` antes de `category_id`, redondeo de products.unit_price a 2 decimales, conversión de products.discontinued a booleano, descarte de picture/fax/homepage) en `services/catalog/tests/unit/test_seed_parser.py`
- [ ] T023 [P] [US1] Test de integración de la carga (idempotente, reajusta secuencias, deja products con sus claves foráneas válidas) en `services/catalog/tests/integration/test_seed.py`
- [ ] T024 [P] [US1] Test de contrato de `GET /products` y `GET /products/{product_id}` contra `contracts/openapi.yaml` en `services/catalog/tests/contract/test_products_read.py`
- [ ] T025 [P] [US1] Test de integración de lectura de productos (paginación, `limit` fuera de 1–100 → 422, página fuera de rango → lista vacía, filtros por category_id, supplier_id y discontinued, detalle con categoría y proveedor y cabecera ETag, 404) y de la caché (el segundo listado sale de Redis) en `services/catalog/tests/integration/test_products_read.py`

### Implementation for User Story 1

- [ ] T026 [P] [US1] Implementar los esquemas de lectura `CategoryRead`, `SupplierRead`, `ProductRead`, `ProductDetail` y `Page` en `services/catalog/app/schemas.py`, con los campos de data-model.md (categories.category_name, categories.description, suppliers.company_name, products.product_name, products.unit_price, products.discontinued y el resto de los campos de products)
- [ ] T027 [P] [US1] Implementar el analizador de INSERT posicionales de `northwind.sql` (solo categories, suppliers y products) y el cargador idempotente con `ON CONFLICT DO NOTHING` y reajuste de secuencias, ejecutable con `python -m app.seed --file <ruta>` o `NORTHWIND_SQL_PATH`, en `services/catalog/app/seed.py` (ver research.md punto 6)
- [ ] T028 [US1] Implementar `GET /products` (paginación `limit`/`offset`, filtros `category_id`, `supplier_id`, `discontinued`, uso de la caché de T015) y `GET /products/{product_id}` (con categoría, proveedor y cabecera ETag, 404 si no existe) en `services/catalog/app/routers/products.py` (depende de T026)
- [ ] T029 [US1] Registrar el router de productos en `services/catalog/app/main.py` (depende de T028)

**Checkpoint**: La historia 1 funciona y se prueba sola (MVP).

---

## Phase 4: User Story 2 - Gestionar productos (Priority: P2)

**Goal**: Crear y actualizar productos con clave de escritura y control de concurrencia.

**Independent Test**: Escenarios 6–11 de `quickstart.md`: 401 sin clave, 201 al crear, 422 con datos inválidos, 428 sin `If-Match`, 200 con versión +1 y 412 al reutilizar un ETag viejo.

### Tests for User Story 2 ⚠️

- [ ] T030 [P] [US2] Test de contrato de `POST /products` y `PATCH /products/{product_id}` contra `contracts/openapi.yaml` en `services/catalog/tests/contract/test_products_write.py`
- [ ] T031 [P] [US2] Test de integración de escritura de productos (401 sin o con clave inválida sin modificar datos, 201 con ETag `"1"`, 422 con precio o stock negativos, nombre vacío o demasiado largo, categoría o proveedor inexistente con detalle por campo, 428 sin If-Match, 412 con versión vieja sin sobrescribir, 200 con versión +1, 404, y que un listado posterior a la escritura refleja el cambio) en `services/catalog/tests/integration/test_products_write.py`

### Implementation for User Story 2

- [ ] T032 [P] [US2] Añadir `ProductCreate` y `ProductUpdate` en `services/catalog/app/schemas.py` con las validaciones de data-model.md (products.product_name, products.supplier_id, products.category_id, products.quantity_per_unit, products.unit_price, products.units_in_stock, products.units_on_order, products.reorder_level, products.discontinued); en `ProductUpdate` todos los campos son opcionales pero se exige al menos uno
- [ ] T033 [US2] Implementar `POST /products` y `PATCH /products/{product_id}` en `services/catalog/app/routers/products.py`: protegidos con la dependencia de T011, actualización atómica `UPDATE ... WHERE id AND version` con `version = version + 1` (research.md punto 2), traducción de violaciones de clave foránea a 422, e invalidación de la caché de productos (depende de T028, T032)

**Checkpoint**: Las historias 1 y 2 funcionan de forma independiente.

---

## Phase 5: User Story 3 - Gestionar categorías (Priority: P3)

**Goal**: Listar, consultar, crear y actualizar categorías con nombre único.

**Independent Test**: Crear una categoría, actualizarla con `If-Match` y verla en el listado; un nombre repetido da 409.

### Tests for User Story 3 ⚠️

- [ ] T034 [P] [US3] Test de contrato de los endpoints de `/categories` contra `contracts/openapi.yaml` en `services/catalog/tests/contract/test_categories.py`
- [ ] T035 [P] [US3] Test de integración de categorías (listado paginado, detalle con ETag, creación 201, nombre duplicado 409 también al actualizar, 422 con categories.category_name vacío o de más de 15 caracteres, 401, 428, 412, 404) en `services/catalog/tests/integration/test_categories.py`

### Implementation for User Story 3

- [ ] T036 [P] [US3] Añadir `CategoryCreate` y `CategoryUpdate` en `services/catalog/app/schemas.py` con las validaciones de data-model.md (categories.category_name, categories.description)
- [ ] T037 [US3] Implementar `GET/POST /categories` y `GET/PATCH /categories/{category_id}` en `services/catalog/app/routers/categories.py` (caché de listado, clave de escritura, If-Match, 409 por categories.category_name duplicado; una escritura invalida también la caché de productos porque el detalle de producto incluye la categoría) (depende de T036)
- [ ] T038 [US3] Registrar el router de categorías en `services/catalog/app/main.py` (depende de T037)

**Checkpoint**: Las historias 1–3 funcionan de forma independiente.

---

## Phase 6: User Story 4 - Gestionar proveedores (Priority: P3)

**Goal**: Listar, consultar, crear y actualizar proveedores, y ver los productos que suministra.

**Independent Test**: Crear un proveedor, actualizar su contacto con `If-Match` y consultar `GET /products?supplier_id=` para ver sus productos.

### Tests for User Story 4 ⚠️

- [ ] T039 [P] [US4] Test de contrato de los endpoints de `/suppliers` contra `contracts/openapi.yaml` en `services/catalog/tests/contract/test_suppliers.py`
- [ ] T040 [P] [US4] Test de integración de proveedores (listado paginado con filtro `country`, detalle con ETag, creación 201, 422 con suppliers.company_name vacío o campos que exceden su longitud, 401, 428, 412, 404, y productos del proveedor vía `supplier_id`) en `services/catalog/tests/integration/test_suppliers.py`

### Implementation for User Story 4

- [ ] T041 [P] [US4] Añadir `SupplierCreate` y `SupplierUpdate` en `services/catalog/app/schemas.py` con las validaciones de data-model.md (suppliers.company_name, suppliers.contact_name, suppliers.contact_title, suppliers.address, suppliers.city, suppliers.region, suppliers.postal_code, suppliers.country, suppliers.phone)
- [ ] T042 [US4] Implementar `GET/POST /suppliers` y `GET/PATCH /suppliers/{supplier_id}` en `services/catalog/app/routers/suppliers.py` (caché de listado, filtro `country`, clave de escritura, If-Match; una escritura invalida también la caché de productos) (depende de T041)
- [ ] T043 [US4] Registrar el router de proveedores en `services/catalog/app/main.py` (depende de T042)

**Checkpoint**: Las cuatro historias funcionan de forma independiente.

---

## Phase 7: Polish & Cross-Cutting Concerns

- [ ] T044 [P] Test que compara las rutas de la app con `contracts/openapi.yaml` (mismos paths, métodos y códigos de respuesta) en `services/catalog/tests/contract/test_openapi_parity.py`
- [ ] T045 [P] Búsqueda de secretos antes de commit: verificar que ningún archivo versionado contiene credenciales, IPs con contraseña ni `.env` (Principio IV)
- [ ] T046 Medir cobertura (`pytest --cov`) y alcanzar el 80 % mínimo añadiendo tests unitarios donde falte en `services/catalog/tests/unit/`
- [ ] T047 Revisión de seguridad del servicio (clave de escritura, validación de entrada, consultas parametrizadas, mensajes de error sin datos sensibles)
- [ ] T048 Construir la imagen con `services/catalog/Dockerfile` y comprobar que arranca y responde en `/health`
- [ ] T049 Ejecutar la migración y la carga inicial (`northwind.sql` en `C:\Users\program\Downloads`), desplegar en 192.168.254.50 y recorrer los 14 escenarios de `specs/001-product-catalog/quickstart.md`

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
- `app/errors.py` y `app/concurrency.py` son archivos nuevos respecto al árbol de plan.md (soporte transversal de FR-007 y FR-011).
