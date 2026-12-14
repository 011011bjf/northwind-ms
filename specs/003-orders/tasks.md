---

description: "Task list for the orders service (pedidos feature)"
---

# Tasks: Pedidos

**Input**: Design documents from `/specs/003-orders/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/openapi.yaml, quickstart.md

**Tests**: Incluidos. La constitución (Principio V) exige tests con pytest para rutas y migraciones, y que los tests que cubren comunicación entre servicios verifiquen el contrato de la respuesta.

**Organization**: Tareas agrupadas por historia de usuario para implementarlas y probarlas de forma independiente.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Se puede ejecutar en paralelo (archivos distintos, sin dependencias pendientes)
- **[Story]**: Historia de usuario a la que pertenece (US1–US2)
- Las restricciones de campos viven en `data-model.md`; cada tarea cita `orders.<campo>` u `order_lines.<campo>` en lugar de repetirlas.

## Path Conventions

Servicio único bajo `services/orders/` (ver plan.md). Las rutas de abajo son relativas a la raíz del repositorio.

**Reutilización**: `services/customers/` y `services/catalog/` son la referencia de forma y de comportamiento. Los módulos genéricos se **copian y adaptan** a `services/orders/`; nunca se importan de otro servicio (Principio I) ni se comparten tablas (Principio II). Lo nuevo respecto a ellos es el cliente HTTP (`clients.py`) y el cálculo de importes (`pricing.py`).

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Inicialización del proyecto

- [X] T001 Crear la estructura `services/orders/` según plan.md (carpetas `app/`, `app/routers/`, `alembic/versions/`, `tests/unit/`, `tests/integration/`, `tests/contract/`, `tests/fixtures/`, `tests/performance/`) y `services/orders/pyproject.toml` con Python 3.12, FastAPI, SQLAlchemy 2, psycopg 3, Alembic, pydantic-settings, redis, httpx, uvicorn y, como dependencias de desarrollo, pytest, pytest-cov, fakeredis, pgserver, pyyaml y jsonschema (`httpx` es dependencia de ejecución: es el cliente hacia los otros servicios)
- [X] T002 [P] Crear `services/orders/Dockerfile` (base `python:3.12-slim`, usuario no root, arranque con uvicorn, `HEALTHCHECK` sobre `GET /health`, que es liveness y no depende de la base de datos ni de otros servicios) y `services/orders/.dockerignore` (excluir `.env`, tests, `.venv`)
- [X] T003 [P] Crear `services/orders/.env.example` con `DATABASE_URL`, `REDIS_URL`, `WRITE_API_KEY`, `CUSTOMERS_BASE_URL`, `CATALOG_BASE_URL`, `UPSTREAM_TIMEOUT_SECONDS`, `CACHE_TTL_SECONDS`, `DB_CONNECT_TIMEOUT_SECONDS`, `REDIS_TIMEOUT_SECONDS` y `NORTHWIND_SQL_PATH`, solo con valores ficticios, y `services/orders/.gitignore` (`.venv/`, `.coverage`, `.env`); comprobar que `.env` queda ignorado
- [X] T004 [P] Configurar pytest en `services/orders/pyproject.toml` (rutas de tests, umbral de cobertura 80 %) y crear `services/orders/tests/conftest.py` vacío para los fixtures de la fase 2

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Infraestructura común que TODA historia necesita

**⚠️ CRITICAL**: Ninguna historia puede empezar hasta terminar esta fase

- [X] T005 [P] Implementar `services/orders/app/config.py` con `Settings` (pydantic-settings) para las variables de `.env.example`; las obligatorias (`DATABASE_URL`, `REDIS_URL`, `WRITE_API_KEY`, `CUSTOMERS_BASE_URL`, `CATALOG_BASE_URL`) hacen fallar el arranque si faltan; las dos direcciones deben ser URL `http` o `https`; `UPSTREAM_TIMEOUT_SECONDS` por defecto 2, `CACHE_TTL_SECONDS` por defecto 30, `DB_CONNECT_TIMEOUT_SECONDS` por defecto 3 y `REDIS_TIMEOUT_SECONDS` por defecto 0.5, todos mayores que 0
- [X] T006 [P] Test unitario de configuración (falla sin variable obligatoria, aplica los valores por defecto, rechaza plazos menores o iguales a 0 y direcciones que no sean `http`/`https`) en `services/orders/tests/unit/test_config.py`
- [X] T007 [P] Implementar `services/orders/app/db.py` (engine síncrono, `search_path` fijado al esquema `orders`, `pool_pre_ping=True`, `connect_timeout` tomado de `DB_CONNECT_TIMEOUT_SECONDS`, dependencia de sesión para FastAPI)
- [X] T008 Implementar `services/orders/app/models.py` con los modelos SQLAlchemy 2 `Order` y `OrderLine` en el esquema `orders`, con tipos, longitudes, nulabilidad, valores por defecto e índices de `data-model.md` y la clave foránea de las líneas a su pedido (campos: orders.order_id, orders.customer_id, orders.order_date, orders.required_date, orders.shipped_date, orders.freight, orders.ship_name, orders.ship_address, orders.ship_city, orders.ship_region, orders.ship_postal_code, orders.ship_country; order_lines.order_id, order_lines.product_id, order_lines.unit_price, order_lines.quantity, order_lines.discount); sin clave foránea sobre orders.customer_id ni order_lines.product_id (Principio II) (depende de T007)
- [X] T009 Configurar Alembic en `services/orders/alembic.ini` y `services/orders/alembic/env.py` (URL desde `Settings`, tabla `alembic_version` dentro del esquema `orders`) y crear la migración inicial en `services/orders/alembic/versions/` con las dos tablas, las restricciones CHECK de orders.customer_id, orders.required_date, orders.shipped_date, orders.freight, order_lines.product_id (mayor que 0), order_lines.unit_price, order_lines.quantity y order_lines.discount, y los índices `ix_orders_customer_id` e `ix_orders_order_date` (depende de T008)
- [X] T010 [P] Implementar `services/orders/app/errors.py`: excepciones de dominio y manejadores que devuelven `{"error": {"code", "message", "details"}}` para 401, 404, 422 y 503 según `contracts/openapi.yaml`; 503 `database_unavailable` con `Retry-After` cuando SQLAlchemy lanza un error de conexión o de tiempo de espera; 503 `dependency_unavailable` con `Retry-After` cuando falla el servicio de clientes o el de catálogo (mensaje que nombra el servicio, sin dirección ni detalle); `DataError` de la base de datos → 422; y un manejador global que devuelve 500 `internal_error` con mensaje genérico y un identificador de error; el detalle técnico y la traza van solo al log
- [X] T011 [P] Implementar `services/orders/app/security.py`: dependencia que valida `X-API-Key` contra `WRITE_API_KEY` con `hmac.compare_digest` y responde 401 si falta o es inválida
- [X] T012 [P] Test unitario de la clave de escritura (válida, ausente, inválida) en `services/orders/tests/unit/test_security.py`
- [X] T013 [P] Implementar `services/orders/app/cache.py`: caché de listados con clave `orders:list:orders:g<generación>:<hash>`, TTL de `Settings`, invalidación incrementando `orders:gen:orders` y fallo en abierto si Redis no responde (registro WARNING sin credenciales de la URL); el cliente de Redis usa `socket_connect_timeout` y `socket_timeout` de `REDIS_TIMEOUT_SECONDS`; si falla la invalidación tras una escritura, se registra y la escritura sigue con éxito
- [X] T014 [P] Test unitario de la caché con fakeredis (acierto, expiración, invalidación por generación, Redis caído, Redis lento que supera el timeout, fallo al invalidar sin propagar el error) en `services/orders/tests/unit/test_cache.py`
- [X] T015 [P] Implementar `services/orders/app/pricing.py`: importe de línea `round(unit_price × quantity × (1 − discount), 2)` y total del pedido como suma de importes de línea, con `Decimal` y redondeo half-up (research.md punto 3); funciones puras, sin acceso a base de datos
- [X] T016 [P] Test unitario del cálculo de importes (descuento 0 y con descuento, redondeo half-up en el límite, cantidades de 1 y de 32 767, total de varias líneas, suma ya redondeada por línea) en `services/orders/tests/unit/test_pricing.py`
- [X] T017 [P] Implementar `services/orders/app/routers/health.py` (`GET /health` → 200 `{"status":"ok"}` sin tocar la base de datos ni otros servicios; `GET /health/ready` ejecuta una consulta trivial a PostgreSQL y responde 200 con `{"status","database":"ok","cache":"ok"|"degraded"}` o 503 si la base de datos falla; no comprueba `customers` ni `catalog`)
- [X] T018 Crear `services/orders/app/main.py` con `create_app(settings=None, cache=None)`: crea la app FastAPI, registra manejadores de errores y el router de health (depende de T005, T010, T017)
- [X] T019 Completar `services/orders/tests/conftest.py` con fixtures: sesión contra `TEST_DATABASE_URL` (el nombre de la base DEBE contener `test`; si no se define, PostgreSQL embebido con pgserver) con migraciones aplicadas, fakeredis, cliente HTTP de prueba, cabecera `X-API-Key` de prueba y una fábrica `make_order` que inserta un pedido con sus líneas (depende de T009, T018)
- [X] T020 [P] Test de integración de `/health`, `/health/ready` y de la migración (las tablas `orders` y `order_lines` existen en el esquema `orders`; la base rechaza orders.customer_id con formato inválido, orders.required_date o orders.shipped_date anteriores a orders.order_date, orders.freight negativo, order_lines.product_id igual a 0 o negativo, order_lines.quantity igual a 0, order_lines.discount mayor que 1, order_lines.unit_price negativo, un producto repetido en el mismo pedido y una línea sin pedido; no existe ninguna clave foránea sobre orders.customer_id ni order_lines.product_id) en `services/orders/tests/integration/test_health_migration.py` (depende de T019)

**Checkpoint**: Base lista; las historias pueden comenzar.

---

## Phase 3: User Story 1 - Consultar pedidos (Priority: P1) 🎯 MVP

**Goal**: Listar pedidos con paginación y filtros por cliente y por fechas, y consultar el detalle con sus líneas y su total, sobre los 830 pedidos cargados de Northwind, sin depender de otros servicios.

**Independent Test**: Con la carga inicial hecha, los escenarios 2–6 de `quickstart.md` funcionan (listado de 830 pedidos con `line_count` y `total_amount`, filtro por cliente y por fechas, detalle del pedido 10248 con 3 líneas, 404).

### Tests for User Story 1 ⚠️

> Escribir primero y comprobar que FALLAN antes de implementar

- [X] T021 [P] [US1] Crear el fixture reducido `services/orders/tests/fixtures/northwind_sample.sql` con el mismo formato que `northwind.sql` (INSERT posicionales de orders con 14 valores y de order_details con 5, comillas `''`, NULL en shipped_date, region y postal_code, importes con ruido de coma flotante como `0.150000006` y `9.80000019`, y sentencias de otras tablas y `DROP TABLE` que deben ignorarse)
- [X] T022 [P] [US1] Test unitario del analizador de la carga inicial (campos con comillas escapadas y NULL, descarte de employee_id y ship_via, redondeo a dos decimales half-up de orders.freight, order_lines.unit_price y order_lines.discount, fechas leídas como `YYYY-MM-DD`, ignora sentencias de otras tablas, sentencia sin terminar o con número de columnas distinto → error) en `services/orders/tests/unit/test_seed_parser.py`
- [X] T023 [P] [US1] Test de integración de la carga (idempotente: una segunda ejecución no crea filas ni modifica las existentes; la secuencia continúa tras el mayor número cargado, de modo que un pedido nuevo recibe el siguiente; no llama a ningún otro servicio) y, solo si `NORTHWIND_SQL_PATH` apunta al archivo real, verificación de 830 pedidos y 2 155 líneas, en `services/orders/tests/integration/test_seed.py`
- [X] T024 [P] [US1] Test de contrato de `GET /orders` y `GET /orders/{order_id}` contra `contracts/openapi.yaml` en `services/orders/tests/contract/test_orders_read.py`
- [X] T025 [P] [US1] Test de integración de lectura (paginación, `limit` fuera de 1–100 → 422, página fuera de rango → lista vacía, filtro por orders.customer_id sin distinguir mayúsculas, formato de cliente inválido → 422, rango de orders.order_date con extremos incluidos, `date_from` posterior a `date_to` o fecha con formato inválido → 422, filtro sin coincidencias → lista vacía, orden ascendente por orders.order_id con páginas consecutivas sin repetir ni omitir filas, detalle con líneas ordenadas por order_lines.product_id, `line_amount` y `total_amount` correctos, el `total_amount` y el `line_count` del listado coinciden con los del detalle en todos los pedidos de prueba, 404 para número inexistente o mayor que el máximo representable, 422 para número no numérico, y que el segundo listado sale de la caché) en `services/orders/tests/integration/test_orders_read.py`

### Implementation for User Story 1

- [X] T026 [P] [US1] Implementar los esquemas de lectura `OrderLineRead`, `OrderSummary`, `OrderRead` y `Page` en `services/orders/app/schemas.py`, con todos los campos de data-model.md (orders.order_id, orders.customer_id, orders.order_date, orders.required_date, orders.shipped_date, orders.freight, orders.ship_name, orders.ship_address, orders.ship_city, orders.ship_region, orders.ship_postal_code, orders.ship_country; order_lines.product_id, order_lines.unit_price, order_lines.quantity, order_lines.discount) más los valores calculados `line_amount`, `line_count` y `total_amount`; los importes se serializan como números
- [X] T027 [P] [US1] Implementar el analizador de INSERT posicionales de `northwind.sql` (solo `orders` y `order_details`; descarta employee_id y ship_via) y el cargador idempotente en una sola transacción (pedidos y luego líneas, `ON CONFLICT DO NOTHING`, inserción por bloques, reajuste de la secuencia al máximo número de pedido), ejecutable con `python -m app.seed --file <ruta>` o `NORTHWIND_SQL_PATH`, en `services/orders/app/seed.py` (ver research.md punto 9); nunca ejecuta el `.sql` completo ni consulta a otros servicios
- [X] T028 [US1] Implementar `services/orders/app/crud.py` (listado paginado con subconsulta agregada de `line_count` y `total_amount` calculados con la misma fórmula que `pricing.py`, filtros por cliente normalizado y por rango de fechas, consulta de un pedido con sus líneas; un número mayor que el máximo representable se trata como inexistente) y `GET /orders` (uso de la caché de T013, orden ascendente por orders.order_id según data-model.md) y `GET /orders/{order_id}` (404 si no existe) en `services/orders/app/routers/orders.py` (depende de T015, T026)
- [X] T029 [US1] Registrar el router de pedidos en `services/orders/app/main.py` (depende de T028)

**Checkpoint**: La historia 1 funciona y se prueba sola (MVP).

---

## Phase 4: User Story 2 - Crear un pedido (Priority: P2)

**Goal**: Crear pedidos para clientes existentes con productos del catálogo, copiando el precio vigente, de forma atómica y protegida con la clave de escritura.

**Independent Test**: Escenarios 7–15 de `quickstart.md`: 401 sin clave, 201 con precios vigentes y total correcto, 422 con cliente o productos inexistentes o descontinuados y con datos inválidos, el precio no cambia si cambia el catálogo, y 503 sin guardar nada si falla otro servicio.

### Tests for User Story 2 ⚠️

- [X] T030 [P] [US2] Test unitario de los clientes HTTP con `httpx.MockTransport` (cliente y producto encontrados; 404 → «no existe»; 5xx, otro código, plazo agotado, conexión rechazada, JSON inválido y campos ausentes → fallo de servicio; las llamadas salen en paralelo y comparten un plazo total; con 100 productos distintos y un servicio lento la fase termina en menos de 5 segundos y abandona las llamadas pendientes; el identificador va normalizado en la ruta; no se siguen redirecciones; el registro de fallos no contiene cuerpos ni cabeceras) en `services/orders/tests/unit/test_clients.py`
- [X] T031 [P] [US2] Test de contrato de los servicios consumidos en `services/orders/tests/contract/test_consumed_contracts.py`: carga `specs/002-customers/contracts/openapi.yaml` y `specs/001-product-catalog/contracts/openapi.yaml`, comprueba que `GET /customers/{customer_id}` y `GET /products/{product_id}` declaran el 200 y el 404, que `customer_id`, `unit_price` y `discontinued` están declarados con el tipo que `orders` espera (declarados, no necesariamente obligatorios; ver research.md punto 8), y que las respuestas simuladas que usan los tests de `orders` validan contra esos esquemas (Principio V)
- [X] T032 [P] [US2] Test de contrato de `POST /orders` contra `contracts/openapi.yaml` (respuestas 201, 401, 422 y 503 por servicio externo caído) en `services/orders/tests/contract/test_orders_create.py`
- [X] T033 [P] [US2] Test de integración de alta con los otros servicios simulados (401 sin o con clave inválida sin crear nada, 201 con `Location`, número mayor que el máximo cargado, orders.customer_id normalizado a mayúsculas, orders.order_date igual a la fecha de hoy, orders.shipped_date nula, precio de cada línea igual al del catálogo simulado, `total_amount` correcto, y que el pedido consultado después coincide; 422 con detalle por campo o línea para cliente inexistente, producto inexistente, producto descontinuado, pedido sin líneas, más de 100 líneas, order_lines.quantity 0, negativa o mayor que el máximo, order_lines.discount fuera de 0–1 o con más de dos decimales, producto repetido, `unit_price` enviado en una línea, `shipped_date` u `order_date` enviados, orders.required_date anterior a hoy, orders.freight negativo o con más de dos decimales, textos de destino que exceden su longitud y campos desconocidos, sin crear nada y sin llamar a otros servicios cuando el cuerpo es inválido; destino vacío o solo con espacios guardado como NULL; el precio del pedido no cambia si el catálogo simulado cambia después; si falla la base de datos a mitad del alta no queda ni pedido ni líneas; si el cliente no existe y el catálogo está caído la respuesta es 503 y no 422; dos altas idénticas crean dos pedidos con números distintos; altas simultáneas obtienen números distintos (la secuencia puede dejar huecos); un listado posterior al alta refleja el cambio) en `services/orders/tests/integration/test_orders_create.py`

### Implementation for User Story 2

- [X] T034 [P] [US2] Añadir `OrderLineCreate` y `OrderCreate` en `services/orders/app/schemas.py` con las validaciones de data-model.md (orders.customer_id con normalización a mayúsculas, orders.required_date, orders.freight, orders.ship_name, orders.ship_address, orders.ship_city, orders.ship_region, orders.ship_postal_code, orders.ship_country; order_lines.product_id, order_lines.quantity, order_lines.discount), recorte de espacios, textos opcionales vacíos convertidos a NULL, rechazo de campos desconocidos (incluidos `unit_price`, `order_date` y `shipped_date`), de importes con más de dos decimales, de productos repetidos y de menos de 1 o más de 100 líneas; orders.required_date no puede ser anterior a la fecha de hoy (estrechamiento de la regla del modelo, que lo compara con orders.order_date, que al crear es hoy)
- [X] T035 [P] [US2] Implementar `services/orders/app/clients.py`: cliente HTTP (`httpx`, sin redirecciones ni variables de proxy del entorno) con `CUSTOMERS_BASE_URL`, `CATALOG_BASE_URL` y `UPSTREAM_TIMEOUT_SECONDS`; consulta del cliente y de cada producto distinto en paralelo con un máximo de 10 hilos y un único plazo total (`UPSTREAM_TIMEOUT_SECONDS`) para toda la fase, no por llamada: al primer fallo o al vencer el plazo se abandonan las llamadas pendientes (research.md puntos 6 y 7); interpretación de respuestas según research.md punto 6 (200 → datos, 404 → «no existe», cualquier otra cosa → fallo de servicio con el nombre del servicio); registro WARNING del servicio y del tipo de fallo sin cuerpos ni cabeceras
- [X] T036 [US2] Añadir a `services/orders/app/crud.py` la creación atómica del pedido y de todas sus líneas en una sola transacción (precio copiado, orders.order_date = fecha UTC del día, orders.shipped_date nula), devolviendo el pedido con sus líneas, su total y el número asignado por la secuencia (depende de T028)
- [X] T037 [US2] Implementar `POST /orders` en `services/orders/app/routers/orders.py`: protegido con la dependencia de T011; primero valida el cuerpo y solo después consulta a los otros servicios (T035); traduce «no existe» a 422 con detalle en `customer_id` o `lines.<i>.product_id`, rechaza los productos descontinuados con detalle en su línea y los fallos de servicio a 503 `dependency_unavailable`, que tiene prioridad sobre cualquier 422 por validación de otro servicio (research.md punto 6); crea el pedido con T036, responde 201 con `Location` e invalida la caché de pedidos (depende de T034, T035, T036)
- [X] T038 [US2] Construir los clientes de T035 en `services/orders/app/main.py` a partir de `Settings` y permitir inyectarlos en `create_app(settings, cache, upstreams)` para los tests (depende de T035, T037)

**Checkpoint**: Las dos historias funcionan de forma independiente.

---

## Phase 5: Polish & Cross-Cutting Concerns

- [X] T039 [P] Test de paridad en `services/orders/tests/contract/test_openapi_parity.py`: la app y `contracts/openapi.yaml` declaran las mismas operaciones y los mismos códigos 2xx; el contrato declara los códigos de error que el servicio devuelve (401, 404, 422, 500, 503 según la operación) y el 422 en toda operación donde la app lo declara; los parámetros de consulta (`limit`, `offset`, `customer_id`, `date_from`, `date_to`) tienen los mismos límites
- [X] T040 [P] Pruebas de resiliencia en `services/orders/tests/integration/test_resilience.py`: con PostgreSQL inaccesible `GET /orders` y `POST /orders` responden 503 `database_unavailable` con `Retry-After`, sin traza ni credenciales y con la app viva para la petición siguiente; `/health` sigue en 200 y `/health/ready` da 503; al volver la base de datos las peticiones funcionan sin reiniciar y cada 503 llega en menos de 5 segundos (SC-008); con Redis caído o lento los listados responden 200 en menos de 2 segundos y las altas terminan con éxito; con el servicio de clientes o el de catálogo caídos, lentos (también con un pedido de 100 productos distintos), con 5xx o con una respuesta inválida, `POST /orders` responde 503 `dependency_unavailable` en menos de 5 segundos sin guardar nada y sin direcciones ni trazas en el cuerpo, mientras `GET /orders` y `GET /orders/{order_id}` siguen en 200 (SC-007, FR-011); un error inesperado devuelve 500 genérico con identificador y sin detalle interno (depende de T037, T038)
- [X] T041 [P] Crear `services/orders/tests/performance/check_latency.py` (solo biblioteca estándar): lanza al menos 200 consultas de listado y de detalle contra `--base-url` y falla si el percentil 95 supera 1 segundo (SC-002); con `--creations N` crea N pedidos de prueba y falla si su percentil 95 supera 2 segundos (SC-003); la clave de escritura se lee de la variable de entorno `WRITE_API_KEY`, nunca de un argumento de línea de comandos
- [X] T042 [P] Búsqueda de secretos antes de commit: verificar que ningún archivo versionado de `services/orders/` ni de `specs/003-orders/` contiene credenciales, direcciones IP en el código ni `.env` (Principio IV)
- [X] T043 Medir cobertura (`pytest --cov`) y alcanzar el 80 % mínimo añadiendo tests unitarios donde falte en `services/orders/tests/unit/`
- [X] T044 Revisión de seguridad del servicio (clave de escritura, validación de entrada, que los identificadores insertados en las rutas hacia otros servicios están validados, que no se siguen redirecciones, consultas parametrizadas, mensajes de error sin datos sensibles ni direcciones internas) y registro del resultado, incluidos los riesgos pendientes de decisión (límite de peticiones, TLS delante, `/docs` público, lectura abierta de datos de destino, ausencia de credencial entre servicios)
  - Resultado 2026-12-14 (revisión inline, sin agente): consultas parametrizadas por SQLAlchemy y sin f-strings SQL; la clave se compara con `hmac.compare_digest` y las escrituras sin clave se rechazan antes de leer el cuerpo; los identificadores que se insertan en las rutas hacia otros servicios se validan antes (`^[A-Z0-9]{5}$` y enteros 1–32 767, con tests) y las direcciones base son configuración validada como `http`/`https`; el cliente no sigue redirecciones ni lee proxies del entorno; los registros de fallos de otros servicios contienen solo el nombre del servicio y el tipo de error, y las respuestas 503 no incluyen direcciones ni cuerpos ajenos; los errores 500 son genéricos con identificador. Riesgos aceptados y pendientes de decisión (los mismos que en `catalog` y `customers`): sin límite de peticiones, `X-API-Key` en claro salvo TLS delante, `/docs` y `/openapi.json` públicos, lectura abierta de datos de destino de personas y ausencia de credencial entre servicios. Específico de `orders`: una creación autenticada puede lanzar hasta 100 llamadas a `catalog` (acotado por el máximo de 100 líneas, los 10 hilos y el plazo total; sin límite de peticiones podría repetirse).
- [X] T045 Construir la imagen con `services/orders/Dockerfile` y comprobar que arranca y responde en `/health`
  - Estado: imagen construida y contenedor `orders` en marcha en 192.168.254.50:8002 (usuario no root, `healthy`; 2026-12-14).
- [X] T046 Ejecutar la migración y la carga inicial (`northwind.sql` en `C:\Users\program\Downloads`), desplegar en 192.168.254.50 (puerto 8002, con `CUSTOMERS_BASE_URL` y `CATALOG_BASE_URL` apuntando al host y no a `localhost`) y recorrer los 20 escenarios de `specs/003-orders/quickstart.md` (requiere que un administrador haya creado el esquema `orders` y el usuario `orders_svc`, y que `customers` y `catalog` estén desplegados)
  - Estado (2026-12-14): migración y carga hechas en la VM (830 pedidos, 2 155 líneas, idempotente), desplegado en 192.168.254.50:8002; escenarios 1–18 superados (16–18 con contenedores temporales con `customers`, `catalog` y Redis inalcanzables: 503 en ~100 ms sin guardar nada, y el alta termina con Redis caído). Escenarios 19–20 con PostgreSQL parado: `/health` 200, `/health/ready` 503 con `Retry-After`, GET de detalle y de listado 503 `database_unavailable` en ~45 ms y POST 503 con `Retry-After` en ~120 ms (como `customers` y `catalog` comparten PostgreSQL, el POST responde `dependency_unavailable` al fallar su validación, antes de llegar a la base propia), sin traza, credenciales ni IP; 0 reinicios, 0 líneas con credenciales en los logs, recuperación sin reiniciar y sin pedidos nuevos. Los 20 escenarios superados. Validación previa: validado en local con PostgreSQL embebido, Redis falso por TCP, uvicorn, el `northwind.sql` real y los servicios `customers` y `catalog` REALES desplegados (solo con `GET`): migración, carga de 830 pedidos y 2 155 líneas (idempotente) y los escenarios 1–15 más `/health/ready` (17/17 comprobaciones, incluidos precios reales del catálogo y el rechazo de productos descontinuados). Faltan los escenarios 16–20 (caída de `customers`, de `catalog`, de Redis y de PostgreSQL), que dependen del entorno real. Requiere que un administrador cree el esquema `orders` y el usuario `orders_svc`.
- [X] T047 Comprobar SC-002 y SC-003 con los 830 pedidos cargados: ejecutar `services/orders/tests/performance/check_latency.py` contra el servicio desplegado, con y sin creaciones (SC-003 es un requisito: la medición con creaciones es obligatoria), y anotar fecha y percentiles 95; los pedidos de prueba creados quedan en la base de datos porque el servicio no permite borrarlos (depende de T041 y T046)
  - Estado: script creado; medido en local contra los servicios reales con los 830 pedidos: SC-002 con 200 peticiones, 0 fallos, p95 = 36 ms; SC-003 con 10 creaciones, 0 fallos, p95 = 67 ms. Medido contra 192.168.254.50:8002 (2026-12-14): SC-002 con 200 peticiones, 0 fallos, p50 = 27 ms, p95 = 48 ms; SC-003 con 40 creaciones, 0 fallos, p50 = 32 ms, p95 = 61 ms. Los pedidos de prueba (≥ 11078) se eliminaron por SQL y la secuencia volvió a 11 077.

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Fase 1)**: sin dependencias.
- **Foundational (Fase 2)**: depende de Setup; bloquea todas las historias.
- **Historias (Fases 3–4)**: dependen de la Fase 2.
  - US1 no depende de otras historias ni de otros servicios.
  - US2 amplía `routers/orders.py`, `crud.py`, `schemas.py` y `main.py` de US1 (T036 depende de T028 y T037 de T028), pero se prueba por separado. T036, T037 y T038 editan archivos de US1: hacerlas en secuencia.
- **Polish (Fase 5)**: depende de las historias deseadas; T045–T047 dependen de todo lo anterior, de acceso a Docker y a la infraestructura, y de que `customers` y `catalog` estén desplegados.

### Within Each Story

- Tests primero y en rojo; luego esquemas → crud → router → registro en `main.py`.

### Parallel Opportunities

- Fase 1: T002, T003 y T004 en paralelo tras T001.
- Fase 2: T005–T007, T010–T017 en paralelo (archivos distintos); T008 → T009 en secuencia; T018 y T019 al final.
- US1: T021–T027 en paralelo; luego T028 → T029.
- US2: T030–T035 en paralelo; luego T036 → T037 → T038.
- Polish: T039–T042 en paralelo.

---

## Implementation Strategy

### MVP First (US1)

1. Fase 1 y Fase 2.
2. Fase 3 (US1): consultar los 830 pedidos cargados, sin depender de otros servicios.
3. **Parar y validar** con los escenarios 2–6 del quickstart.

### Incremental Delivery

1. Base + US1 → consulta funcionando (MVP).
2. + US2 → altas con validación contra `customers` y `catalog`, precio copiado y atomicidad.
3. Polish y despliegue (T039–T047).

### Notes

- `customers` es la referencia más cercana (misma estructura, filtros, caché y errores); al copiar un módulo se adapta el esquema (`orders`), el prefijo de caché (`orders:`) y las tablas.
- `orders` no tiene `version`, `ETag` ni `If-Match`: los pedidos no se modifican.
- Los tests no necesitan `customers` ni `catalog` levantados: el cliente se prueba con `httpx.MockTransport` y las respuestas simuladas se validan contra los `openapi.yaml` de esos servicios.
- Los tests destruyen y recrean el esquema `orders` de la base de pruebas: usar siempre una base cuyo nombre contenga `test`.
- No ejecutar nunca `northwind.sql` completo: contiene `DROP TABLE` de todas las tablas de Northwind.
