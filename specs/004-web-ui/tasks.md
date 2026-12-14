---

description: "Task list for the web service (interfaz web sencilla, CRUD)"
---

# Tasks: Interfaz web sencilla (CRUD)

**Input**: Design documents from `/specs/004-web-ui/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/routes.yaml, quickstart.md

**Tests**: Incluidos. La constitución (Principio V) exige tests con pytest y que los tests que cubren comunicación entre servicios verifiquen el contrato; el requisito de que ninguna clave llegue al navegador (SC-005) solo se garantiza con pruebas.

**Organization**: Tareas agrupadas por historia de usuario para implementarlas y probarlas de forma independiente.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Se puede ejecutar en paralelo (archivos distintos, sin dependencias pendientes)
- **[Story]**: Historia de usuario a la que pertenece (US1–US3)
- Las restricciones de campos viven en `data-model.md`; cada tarea cita `Entidad.campo` en lugar de repetirlas.

## Path Conventions

Servicio único bajo `services/web/` (ver plan.md). Las rutas de abajo son relativas a la raíz del repositorio.

**Alcance**: no se modifica ningún servicio (`catalog`, `customers`, `orders`). No hay login, sesiones, plantillas ni base de datos: `web` sirve una página estática y reenvía las llamadas a los servicios. `services/orders/` es la referencia de forma (Dockerfile, configuración, pruebas con servicios simulados).

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Inicialización del proyecto

- [ ] T001 Crear la estructura `services/web/` según plan.md (carpetas `app/`, `app/static/js/views/`, `tests/unit/`, `tests/integration/`, `tests/contract/`) y `services/web/pyproject.toml` con Python 3.12, FastAPI, httpx, pydantic-settings, uvicorn y, como dependencias de desarrollo, pytest, pytest-cov, pyyaml, jsonschema y ruff; pytest con umbral de cobertura del 80 % y ruff con la misma configuración que los otros servicios (`web` no usa Jinja2, SQLAlchemy, Alembic, Redis ni pgserver)
- [ ] T002 [P] Crear `services/web/Dockerfile` (como el de `services/orders`: imagen base fijada por digest, dependencias desde `requirements.txt` con `--require-hashes` en su propia capa, `ARG GIT_SHA` y etiqueta de revisión, usuario sin privilegios, `HEALTHCHECK` sobre `GET /health`, sin Alembic; copia `app/` con `static/`) y `services/web/.dockerignore`
- [ ] T003 [P] Crear `services/web/.env.example` con todas las variables de `Settings` (data-model.md, sección 1) y solo valores ficticios que no parezcan credenciales reales, y `services/web/.gitignore` (`.venv/`, `.coverage`, `.env`); comprobar que `.env` queda ignorado
- [ ] T004 Añadir `web` a `SERVICES` en `tools/update_locks.py` y generar `services/web/requirements.txt` y `services/web/requirements-dev.txt` con hashes (`python tools/update_locks.py`); comprobar con `pip-audit` que no hay vulnerabilidades conocidas (depende de T001)

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: El servidor: configuración, reenvío, página servida y cabeceras de seguridad

**⚠️ CRITICAL**: Ninguna historia puede empezar hasta terminar esta fase

- [ ] T005 [P] Implementar `services/web/app/config.py` con `Settings` (pydantic-settings), con los campos y reglas de data-model.md (Settings.catalog_base_url, Settings.customers_base_url, Settings.orders_base_url, Settings.catalog_write_api_key, Settings.customers_write_api_key, Settings.orders_write_api_key, Settings.upstream_timeout_seconds); las obligatorias hacen fallar el arranque si faltan; las direcciones se normalizan sin barra final y solo admiten `http` y `https`; los secretos son `SecretStr` y no aparecen en `repr`
- [ ] T006 [P] Test unitario de configuración (falla sin variable obligatoria, aplica el valor por defecto de `Settings.upstream_timeout_seconds`, rechaza plazos no positivos, direcciones que no sean `http` o `https` y claves vacías, y no filtra secretos en `repr`) en `services/web/tests/unit/test_config.py`
- [ ] T007 [P] Implementar `services/web/app/proxy.py` según research.md punto 2 y contracts/routes.yaml: rutas `/api/<servicio>/<ruta>` con una lista cerrada de 19 operaciones (método y patrón de ruta, identificadores validados; otras rutas → 404 y otros métodos → 405 con el sobre de error de los servicios); reenvía solo `Content-Type`, `If-Match` y `Accept` y descarta `X-API-Key`, `Cookie` y `Authorization`; añade la clave de escritura del servicio de destino (`Settings.catalog_write_api_key`, `Settings.customers_write_api_key`, `Settings.orders_write_api_key`) solo en `POST` y `PATCH`; exige `application/json` (415) y un cuerpo de hasta 256 KB (413) en las escrituras y rechaza con 403 un `Origin` que no coincida con el `Host`; devuelve estado y cuerpo tal cual y solo las cabeceras `Content-Type`, `ETag`, `Location` y `Retry-After` más `Cache-Control: no-store`; plazo de `Settings.upstream_timeout_seconds`, sin reintentos ni redirecciones ni proxies del entorno; servicio que no responde → 503 `service_unavailable` con `Retry-After`; 401 de un servicio → 502 genérico sin mencionar la clave; registros solo con método, ruta, estado y duración
- [ ] T008 Crear `services/web/app/main.py` con `create_app(settings=None, transport=None)`: sirve `app/static/` en `/static` y `index.html` en `/`, registra el reenvío de `proxy.py` y `GET /health` (200 `{"status":"ok"}` sin tocar los servicios), y añade a todas las respuestas `Content-Security-Policy` (`default-src 'self'`, `script-src 'self'`, `style-src 'self'`, `connect-src 'self'`, `frame-ancestors 'none'`, `base-uri 'none'`, `form-action 'self'`), `X-Content-Type-Options: nosniff` y `Referrer-Policy: same-origin`; errores del propio servidor con el sobre `{"error": {...}}` sin trazas (depende de T005, T007)
- [ ] T009 Crear `services/web/tests/conftest.py` y `services/web/tests/fakes.py`: servicios `catalog`, `customers` y `orders` simulados con `httpx.MockTransport` (datos de ejemplo con las claves de escritura esperadas por servicio, y modos por servicio: correcto, caído, lento, 5xx, 401 por clave incorrecta), fábrica de la app con `Settings` de prueba (claves de prueba generadas en tiempo de ejecución) y `TestClient` (depende de T008)
- [ ] T010 Test de integración del reenvío con los servicios simulados (la clave correcta de cada servicio llega solo a su servicio y solo en `POST` y `PATCH`; una `X-API-Key`, `Cookie` o `Authorization` del navegador no llega; `If-Match` y el cuerpo llegan; `ETag` y `Location` vuelven; escrituras sin JSON → 415; cuerpo grande → 413; `Origin` distinto → 403; `DELETE` y `PUT` → 405; rutas fuera de la lista como `/docs` o `/health` de un servicio → 404; identificadores mal formados → 404; la consulta se reenvía; servicio caído o lento → 503 `service_unavailable` en menos de 5 s sin direcciones ni claves en el cuerpo y los otros servicios siguen respondiendo; 401 de un servicio → 502 genérico; los registros no contienen claves ni cuerpos) en `services/web/tests/integration/test_proxy.py` (depende de T009)
- [ ] T011 Test de integración de la base (`/health` sin depender de los servicios, `/` sirve la página, los archivos de `/static` se sirven con su tipo correcto, la política de seguridad y las demás cabeceras están en todas las respuestas, una ruta desconocida da un error sin detalles técnicos) en `services/web/tests/integration/test_foundation.py` (depende de T009)

---

**Checkpoint**: El servidor sirve la página y reenvía a los servicios; las historias pueden comenzar.

---

## Phase 3: User Story 1 - Consultar productos, clientes y pedidos (Priority: P1) 🎯 MVP

**Goal**: Abrir la página sin login y consultar productos, categorías, proveedores, clientes y pedidos, con los nombres de las relaciones y con degradación si un servicio cae.

**Independent Test**: Escenarios 2–7 y 20–21 de `quickstart.md`: la página carga, se lista, filtra y abre cada detalle con sus nombres, un servicio caído solo afecta a su sección y los datos con etiquetas se muestran como texto.

### Tests for this story ⚠️

> Escribir primero y comprobar que FALLAN antes de implementar

- [ ] T012 [P] [US1] Test de los archivos estáticos en `services/web/tests/integration/test_static_assets.py`: `index.html` solo referencia archivos que existen, los módulos de JavaScript solo importan módulos que existen, no hay scripts ni estilos en línea (incluidos atributos `style` y manejadores `on…`), no hay direcciones externas, ningún módulo usa `innerHTML`, `outerHTML`, `insertAdjacentHTML` ni `document.write`, y toda ruta `/api/…` que usa el JavaScript coincide con una operación de la lista permitida de contracts/routes.yaml
- [ ] T013 [P] [US1] Test de integración de las consultas por el reenvío (listados de productos con filtros de categoría, proveedor y estado, de categorías, de proveedores con país, de clientes con búsqueda, país y ciudad y de pedidos con cliente y fechas; detalles con su `ETag`; paginación; un identificador inexistente → 404 del servicio; un listado vacío; un parámetro inválido → 422 del servicio tal cual) en `services/web/tests/integration/test_reads.py`

### Implementation

- [ ] T014 [P] [US1] Crear `services/web/app/static/index.html` (navegación Productos, Categorías, Proveedores, Clientes y Pedidos; contenedores de vista, de avisos y de errores; `<html lang="es">`; carga `js/app.js` como módulo; sin scripts ni estilos en línea ni recursos externos) y `services/web/app/static/app.css` (hoja de estilos propia sencilla con foco visible)
- [ ] T015 [P] [US1] Crear `services/web/app/static/js/api.js`: llamadas `fetch` a `/api/<servicio>/…` con resultado tipado (éxito con cuerpo y `ETag`, no encontrado, validación con `details`, conflicto, versión desactualizada, no disponible por 503 o por fallo de red o plazo), sin enviar nunca ninguna clave; las rutas coinciden con contracts/routes.yaml
- [ ] T016 [P] [US1] Crear `services/web/app/static/js/ui.js`: utilidades de DOM que construyen elementos con `createElement` y `textContent` (nunca HTML a partir de datos), tablas, paginación, avisos con «reintentar», formato de importes (`1.234,56`) y de fechas (`dd/mm/aaaa`), valores vacíos como «—» y las listas en memoria (clientes, productos, categorías y proveedores, hasta 20 páginas de 100) que se recargan tras una escritura
- [ ] T017 [P] [US1] Crear `services/web/app/static/js/views/products.js`: listado de productos con filtros de categoría, proveedor y estado y paginación, y detalle con el nombre de su categoría y de su proveedor
- [ ] T018 [P] [US1] Crear `services/web/app/static/js/views/catalog.js`: listado y detalle de categorías y de proveedores (con filtro de país), con sus productos
- [ ] T019 [P] [US1] Crear `services/web/app/static/js/views/customers.js`: listado y búsqueda de clientes por nombre, país y ciudad con paginación, y detalle con sus pedidos
- [ ] T020 [P] [US1] Crear `services/web/app/static/js/views/orders.js`: listado de pedidos con el nombre de la empresa y filtros de cliente y fechas, y detalle con la empresa, el nombre de cada producto, los importes y el total; si un nombre no se puede obtener se muestra su código con «nombre no disponible» y un aviso
- [ ] T021 [US1] Crear `services/web/app/static/js/app.js`: arranque y navegación por el fragmento de la dirección (`#/products`, `#/products/3`, `#/customers`, `#/orders/10248`, …) que monta la vista correspondiente y muestra «no encontrado» para una dirección desconocida; un servicio caído solo afecta a la vista que lo necesita (depende de T014, T015, T016, T017, T018, T019, T020)

**Checkpoint**: La historia 1 funciona y se prueba sola (MVP).

---

## Phase 4: User Story 2 - Crear y editar productos, categorías, proveedores y clientes (Priority: P2)

**Goal**: Dar de alta y editar los datos maestros con errores junto al campo y aviso ante cambios concurrentes.

**Independent Test**: Escenarios 8–14 de `quickstart.md`: se crea una categoría, un proveedor y un producto que los use, se edita su precio, un cliente repetido se rechaza y una edición desactualizada avisa sin pisar el cambio ajeno.

### Tests for this story ⚠️

> Escribir primero y comprobar que FALLAN antes de implementar

- [ ] T022 [P] [US2] Test de integración de las escrituras por el reenvío (alta y edición de productos, categorías, proveedores y clientes con la clave del servicio correspondiente; edición con `If-Match` y versión desactualizada → 412 del servicio tal cual; nombre de categoría o código de cliente repetido → 409; datos inválidos → 422 con `details` por campo; una clave de `web` incorrecta no se revela en ninguna respuesta) en `services/web/tests/integration/test_writes.py`

### Implementation

- [ ] T023 [US2] Crear `services/web/app/static/js/forms.js`: constructor de formularios a partir de una descripción de campos con las restricciones de HTML5 (`required`, `maxlength`, `min`, `max`, `step`, `pattern`) de data-model.md (ProductForm.product_name, ProductForm.supplier_id, ProductForm.category_id, ProductForm.quantity_per_unit, ProductForm.unit_price, ProductForm.units_in_stock, ProductForm.units_on_order, ProductForm.reorder_level, ProductForm.discontinued; CategoryForm.category_name, CategoryForm.description; SupplierForm.company_name, SupplierForm.contact_name, SupplierForm.contact_title, SupplierForm.address, SupplierForm.city, SupplierForm.region, SupplierForm.postal_code, SupplierForm.country, SupplierForm.phone; CustomerForm.customer_id, CustomerForm.company_name, CustomerForm.contact_name, CustomerForm.contact_title, CustomerForm.address, CustomerForm.city, CustomerForm.region, CustomerForm.postal_code, CustomerForm.country, CustomerForm.phone), listas desplegables de categoría y de proveedor, recorte de espacios, errores por campo desde `details` conservando lo escrito, conflicto de versión («este dato cambió mientras lo editabas», con botón para recargar) y aviso de nombre o código repetido; `CustomerForm.customer_id` solo es editable al crear
- [ ] T024 [US2] Añadir alta y edición a `services/web/app/static/js/views/products.js`, `services/web/app/static/js/views/catalog.js` y `services/web/app/static/js/views/customers.js` con `forms.js`: botones «Nuevo» y «Editar», `PATCH` con `If-Match` tomado del `ETag` del recurso cargado y solo con los campos que cambian, recarga de las listas afectadas tras guardar y navegación al detalle (depende de T023, T021)

**Checkpoint**: Las historias 1 y 2 funcionan de forma independiente.

---

## Phase 5: User Story 3 - Crear pedidos (Priority: P3)

**Goal**: Crear pedidos eligiendo cliente y líneas con el precio vigente a la vista, sin envíos repetidos y con errores junto a su campo.

**Independent Test**: Escenarios 15–19 de `quickstart.md`: se crea un pedido de varias líneas con su total, no se pueden elegir descontinuados, los errores conservan lo escrito y un envío repetido crea un solo pedido.

### Tests for this story ⚠️

> Escribir primero y comprobar que FALLAN antes de implementar

- [ ] T025 [P] [US3] Test de integración de la creación de pedidos por el reenvío (alta correcta con la clave de `orders`; 422 con `details` de línea y de campo tal cual; 503 de `orders` con `Retry-After`; `orders` caído → 503 `service_unavailable` en menos de 5 s; el pedido enviado tiene el formato que acepta el contrato de `orders`) en `services/web/tests/integration/test_orders_write.py`

### Implementation

- [ ] T026 [US3] Crear `services/web/app/static/js/views/order_form.js` y enlazarlo desde `services/web/app/static/js/views/orders.js` y `services/web/app/static/js/app.js` (`#/orders/new`): selector de cliente, selector de productos activos, añadir y quitar líneas (consulta el producto en ese momento para el precio y el estado vigentes; rechaza descontinuados, inexistentes y repetidos), total estimado con aritmética de enteros en céntimos y redondeo half-up, límite de 100 líneas, restricciones de data-model.md (OrderForm.customer_id, OrderForm.lines, OrderForm.lines[].product_id, OrderForm.lines[].quantity, OrderForm.lines[].discount, OrderForm.required_date, OrderForm.freight, OrderForm.ship_name, OrderForm.ship_address, OrderForm.ship_city, OrderForm.ship_region, OrderForm.ship_postal_code, OrderForm.ship_country), errores por campo y por línea conservando lo escrito, botón deshabilitado mientras el envío está en curso, borrador conservado si falla el envío y pantalla del pedido creado con su total definitivo y un aviso si difiere de la estimación (depende de T024)

**Checkpoint**: Las tres historias funcionan de forma independiente.

---

## Phase 6: Polish & Cross-Cutting Concerns



- [ ] T027 [P] Test de contrato en `services/web/tests/contract/test_routes_contract.py`: las rutas de la app coinciden con `specs/004-web-ui/contracts/routes.yaml` y cada una de las 19 operaciones reenviadas existe (método y ruta) en el `openapi.yaml` de su servicio (`catalog`, `customers` u `orders`), sin operaciones de más ni de menos
- [ ] T028 [P] Test de contrato de las respuestas en `services/web/tests/contract/test_consumed_contracts.py`: las respuestas simuladas de `tests/fakes.py` validan contra los esquemas de los `openapi.yaml` de los tres servicios y los cuerpos de alta y edición de ejemplo que la página envía validan contra sus esquemas de entrada (Principio V)
- [ ] T029 [P] Test de paridad de límites en `services/web/tests/contract/test_form_limits.py`: las restricciones de los formularios descritas en `services/web/app/static/js/forms.js` y `services/web/app/static/js/views/order_form.js` (longitudes, rangos, pasos y patrones) coinciden con las de los esquemas de entrada de los contratos de `catalog`, `customers` y `orders`
- [ ] T030 [P] Test de ausencia de secretos en `services/web/tests/integration/test_no_secrets.py`: con claves de escritura conocidas, recorre `/`, todos los archivos de `/static`, `/health`, las respuestas del reenvío (correctas y de error) y los registros, y comprueba que ningún valor de clave aparece en cuerpos, cabeceras ni registros (SC-005, FR-010)
- [ ] T031 Ampliar `tools/e2e/run_e2e.py` y `tools/e2e/common.py` para arrancar `web` como cuarto proceso (con claves de prueba) y ejercer por HTTP el reenvío con los servicios reales: lectura de las tres secciones, alta y edición con `If-Match` (y 412 con una versión vieja), alta de pedido, caída de `customers` y de `catalog` → 503 sin afectar a los demás, y ausencia de claves en todo lo entregado
- [ ] T032 [P] Ampliar `tools/smoke_deployed.py` con `--web`: `/health`, que `/` y los archivos estáticos se sirven con la política de seguridad y que las lecturas por `/api/<servicio>/…` devuelven los mismos datos que los servicios (solo lecturas)
- [ ] T033 [P] Actualizar `tools/check_shared_modules.py` y `tools/test_check_shared_modules.py`: incluir `web` en `SERVICES`, mantener `Dockerfile` y `.dockerignore` comparables y excluir de la comparación, con su motivo, los módulos que `web` no tiene (`errors`, `security`, `cache`, `db`, `concurrency`, `routers/health`, Alembic)
- [ ] T034 Añadir `web` a la matriz de servicios de `.github/workflows/ci.yml` (instalación con hashes, `ruff`, `pytest`, `pip-audit`) y comprobar que el job de punta a punta sigue pasando con los cuatro servicios
- [ ] T035 [P] Documentar `web`: `services/web/README.md` (qué es y por qué reenvía, operaciones, variables de entorno, tests, Docker, errores y resiliencia, límites conocidos: sin login ni borrado), el README de la raíz (tabla de servicios, diagrama, puerto 8003) y `docs/despliegue.md` (construir y desplegar `web`, archivo de entorno del host)
- [ ] T036 [P] Búsqueda de secretos antes de commit: verificar que ningún archivo versionado de `services/web/` ni de `specs/004-web-ui/` contiene credenciales, claves, direcciones IP en el código ni `.env` (Principio IV)
- [ ] T037 Medir cobertura (`pytest --cov`) y alcanzar el 80 % mínimo añadiendo tests unitarios donde falte en `services/web/tests/unit/`
- [ ] T038 Revisión de seguridad ligera del servicio (claves solo en el servidor, lista cerrada de operaciones, descarte de cabeceras, JSON y `Origin`, política de seguridad de contenido, datos mostrados como texto, tamaños de cuerpo y plazos) y registro del resultado, incluidos los riesgos aceptados (sin autenticación, sin TLS, sin auditoría, sin límite de peticiones)
- [ ] T039 Construir la imagen con `services/web/Dockerfile` y comprobar que arranca y responde en `/health`
- [ ] T040 Desplegar `web` en 192.168.254.50 (puerto 8003, con las direcciones y las claves de los tres servicios en el archivo de entorno del host) y recorrer los 24 escenarios de `specs/004-web-ui/quickstart.md` (requiere `catalog`, `customers` y `orders` desplegados)

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Fase 1)**: sin dependencias; T004 necesita T001.
- **Foundational (Fase 2)**: depende de Setup. T008 necesita T005 y T007; T009, T010 y T011 cierran la fase.
- **Historias (Fases 3–5)**: dependen de la Fase 2.
  - US1 no depende de otras historias y es el MVP.
  - US2 amplía las vistas de US1 (T024 depende de T021) pero se prueba por separado; su prueba de servidor (T022) no necesita JavaScript.
  - US3 amplía `orders.js` y `app.js` de US1; va después de US2 solo porque reutiliza `forms.js`.
- **Polish (Fase 6)**: depende de las historias deseadas; T039 y T040 dependen de todo lo anterior, de acceso a Docker y de que `catalog`, `customers` y `orders` estén desplegados.

### Within Each Story

- Tests primero y en rojo; luego los módulos de JavaScript, y por último el enlace en `app.js`.
- Tareas que editan el mismo archivo (`app.js`, `orders.js`, `products.js`, `catalog.js`, `customers.js`) van en secuencia.

### Parallel Opportunities

- Fase 1: T002 y T003 en paralelo tras T001.
- Fase 2: T005, T006 y T007 en paralelo; T008 después; T009 y los tests al final.
- US1: T012, T013 y los módulos T014–T020 en paralelo; T021 al final.
- US2: T022 en paralelo con T023; luego T024.
- Polish: T027–T030, T032, T033, T035 y T036 en paralelo.

---

## Implementation Strategy

### MVP First (US1)

1. Fase 1 y Fase 2.
2. Fase 3 (US1): la página con todas las consultas.
3. **Parar y validar** con los escenarios 2–7 y 20–21 del quickstart.

### Incremental Delivery

1. Base + US1 → panel de lectura funcionando (MVP).
2. + US2 → alta y edición de datos maestros.
3. + US3 → creación de pedidos.
4. Polish, pruebas entre servicios y despliegue.

### Notes

- Los tests no necesitan los otros servicios: se simulan y se validan contra sus `openapi.yaml`.
- Ninguna clave llega al navegador ni a los registros (Principio IV, SC-005): comprobarlo es la tarea T030, pero el servidor y la página deben respetarlo desde el principio.
- La lógica de JavaScript se mantiene pequeña: no hay navegador automatizado; el comportamiento visual se valida con el quickstart.
- Los valores de prueba de claves se generan en tiempo de ejecución, no como literales, para no disparar detectores de secretos.
