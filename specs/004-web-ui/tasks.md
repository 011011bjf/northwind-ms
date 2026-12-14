---

description: "Lista de tareas de la interfaz web de los servicios Northwind"
---

# Tasks: Interfaz web de los servicios Northwind

**Input**: Documentos de diseño en `/specs/004-web-ui/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/routes.yaml, quickstart.md

**Tests**: Se incluyen. La constitución (Principio V) exige pytest en todo servicio y pruebas de contrato de lo que se reenvía; la cobertura mínima es del 80 %.

**Organization**: Las tareas se agrupan por historia de usuario para poder implementar y probar cada una por separado.

## Format: `[ID] [P?] [Story] Descripción con ruta de archivo`

- **[P]**: se puede hacer en paralelo (archivos distintos, sin depender de tareas incompletas)
- **[Story]**: historia de usuario a la que pertenece (US1–US4)
- Todas las rutas son relativas a la raíz del repositorio; `W` = `services/web`

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: esqueleto del servicio `web` y su integración en el repositorio

- [X] T001 Enmendar la constitución a la versión 1.1.1 (PATCH): aclarar que la interfaz son «cuatro páginas estáticas» en `.specify/memory/constitution.md` (frase de «Infraestructura y Stack»), actualizar el Sync Impact Report y `Last Amended`
- [X] T002 Crear la estructura de directorios de `services/web/` según plan.md (`app/`, `app/routers/`, `static/css/`, `static/pages/`, `static/js/common/`, `tests/{unit,contract,integration,static,js}/`) con los `__init__.py` de Python
- [X] T003 [P] Crear `services/web/pyproject.toml` (dependencias fastapi, uvicorn, httpx, pydantic-settings; extras dev pytest, pytest-cov, pyyaml, jsonschema, ruff; pytest con `--cov=app --cov-fail-under=80`; ruff como en `services/orders/pyproject.toml`)
- [X] T004 [P] Crear `services/web/.gitignore`, `services/web/.dockerignore` y `services/web/.env.example` con valores ficticios de las variables de `data-model.md` Settings (URL, claves, `*_PUBLIC_URL`, `upstream_timeout_seconds`, `max_body_bytes`)
- [X] T005 Añadir `web` a `SERVICES` en `tools/update_locks.py` y generar `services/web/requirements.txt` y `services/web/requirements-dev.txt` con hashes
- [X] T006 [P] Crear `services/web/Dockerfile` (imagen base fijada por digest como en `services/orders/Dockerfile`, usuario sin privilegios, sin Alembic, `HEALTHCHECK` sobre `/health`, `COPY app` y `COPY static`)
- [X] T007 Añadir `web` a la matriz del trabajo `service` en `.github/workflows/ci.yml` y un paso `node --test tests/js/` dentro de `working-directory: services/web` (Node 20, sin `npm install`; confirmar que la ruta se resuelve con la versión de Node del runner)

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: servidor, reenvío seguro y módulos de navegador comunes. ⚠️ Ninguna historia puede empezar hasta terminar esta fase.

### Tests de la fase (escribirlos primero y comprobar que fallan)

- [X] T008 [P] Test de configuración en `services/web/tests/unit/test_config.py`: falla al arrancar si falta una variable obligatoria o una URL no es válida; las claves son `SecretStr` y no aparecen en `repr`; valores por defecto de `upstream_timeout_seconds` y `max_body_bytes` según `data-model.md` Settings.upstream_timeout_seconds y Settings.max_body_bytes
- [X] T009 [P] Test de la lista cerrada en `services/web/tests/unit/test_allowlist.py`: las 19 operaciones de `contracts/routes.yaml` (sección `proxy`) se aceptan; rutas no listadas dan 404; método no listado en ruta conocida da 405; `{id}` rechaza no dígitos y `{customer_id}` rechaza longitud distinta de 5; `/health` y `/health/ready` de los servicios no se reenvían; rutas con `..` o `%2e` se rechazan
- [X] T010 [P] Test de reenvío en `services/web/tests/integration/test_proxy.py` con `httpx.MockTransport`: solo se envían `Accept`, `Content-Type` e `If-Match`; se descartan `X-API-Key`, `Cookie` y `Authorization` del navegador; la clave del servicio correcta se añade solo en POST y PATCH y nunca en GET; se devuelven `Content-Type`, `ETag` y `Location` reescrita; `Cache-Control: no-store`; 415 sin `application/json`; 413 sobre `max_body_bytes`; servicio caído o con tiempo agotado → 503 `service_unavailable` con el nombre del servicio y sin su dirección; los errores 4xx del servicio se devuelven tal cual; las escrituras no se reintentan; ningún registro capturado con `caplog` contiene el valor de una clave de escritura (FR-014)
- [X] T011 [P] Test de contratos en `services/web/tests/contract/test_proxy_contract.py`: cada operación de la lista cerrada existe en `specs/001-product-catalog/contracts/openapi.yaml`, `specs/002-customers/contracts/openapi.yaml` o `specs/003-orders/contracts/openapi.yaml` según su servicio, y los cuerpos de ejemplo de las escrituras validan contra sus esquemas (como `services/orders/tests/contract/openapi_helper.py`)
- [X] T012 [P] Test de cabeceras de seguridad y páginas en `services/web/tests/integration/test_pages.py`: `/` redirige a `/catalog`; `/catalog`, `/customers`, `/orders` y `/config` sirven HTML; cabeceras `Content-Security-Policy`, `X-Content-Type-Options`, `Referrer-Policy` y `frame-ancestors 'none'`; `/docs`, `/redoc` y `/openapi.json` de `web` no existen; `/health` responde `{"status":"ok"}` sin llamar a ningún servicio
- [X] T013 [P] Test estático en `services/web/tests/static/test_delivered_files.py`: en `services/web/static/` no aparecen `innerHTML`, `outerHTML`, `insertAdjacentHTML`, `document.write`, `eval(`, `new Function`, scripts o estilos en línea, atributos `on*=` ni URL `http://`/`https://` externas; ni en `static/` ni en los archivos entregados aparece el valor de ninguna clave de escritura (SC-005, SC-008); las páginas declaran `lang="es"` y no contienen formularios de acceso (campos `type="password"`, FR-002)
- [X] T014 [P] Tests de lógica pura de JavaScript en `services/web/tests/js/format.test.mjs` y `services/web/tests/js/prefs.test.mjs` (`node --test`): importes y fechas en los tres formatos de `data-model.md` Preferencias.dateFormat; lectura de preferencias con valores inválidos, parciales o `localStorage` no disponible según `data-model.md` Preferencias.pageSize, Preferencias.dateFormat y Preferencias.theme

### Implementación

- [X] T015 Implementar `services/web/app/config.py` (`Settings` con pydantic-settings y `get_settings`) con los campos de `data-model.md` Settings.catalog_base_url, Settings.customers_base_url, Settings.orders_base_url, Settings.catalog_write_api_key, Settings.customers_write_api_key, Settings.orders_write_api_key, Settings.catalog_public_url, Settings.customers_public_url, Settings.orders_public_url, Settings.upstream_timeout_seconds y Settings.max_body_bytes
- [X] T016 [P] Implementar `services/web/app/errors.py`: envoltura `{"error": {"code","message","details"?}}` idéntica a la de los servicios y manejadores para 404, 405, 413, 415, 422 y 503 sin trazas ni direcciones internas
- [X] T017 [P] Implementar `services/web/app/allowlist.py`: tabla `(servicio, método, patrón)` de `contracts/routes.yaml` con patrones estrictos y función que resuelve una ruta a «permitida», «404» o «405»
- [X] T018 Implementar `services/web/app/proxy.py`: cliente `httpx.AsyncClient` compartido con el tiempo máximo de `Settings.upstream_timeout_seconds`, filtrado de cabeceras de petición y respuesta, clave por servicio en POST/PATCH, comprobación de `Content-Type` y tamaño de cuerpo, reescritura de `Location`, traducción de fallos de conexión o tiempo agotado a 503 (depende de T015–T017)
- [X] T019 Implementar `services/web/app/routers/health.py` (`GET /health`) y `services/web/app/routers/api.py` con la ruta `/api/{service}/{path:path}` para GET, POST y PATCH que usa `allowlist` y `proxy`
- [X] T020 Implementar `services/web/app/routers/pages.py` (redirección de `/` y las cuatro páginas desde `static/pages/`) y `services/web/app/main.py` (fábrica `create_app`, montaje de `/static`, middleware de cabeceras de seguridad, `docs_url=None`, `redoc_url=None`, `openapi_url=None`, registro de manejadores); `uvicorn app.main:create_app --factory` debe arrancar
- [X] T021 [P] Crear `services/web/static/css/app.css`: diseño sencillo y responsivo, variables CSS con tema claro y oscuro (`[data-theme="oscuro"]`), tablas, formularios, avisos de error y estados de carga y vacío
- [X] T022 [P] Crear `services/web/static/js/common/dom.js` (función `el()` que construye nodos solo con `textContent` y atributos permitidos) y `services/web/static/js/common/format.js` (importes con dos decimales y fechas según `Preferencias.dateFormat`)
- [X] T023 [P] Crear `services/web/static/js/common/prefs.js` (lectura y validación por campo, escritura, valores predeterminados y evento `storage`, según `data-model.md` Preferencias.pageSize, Preferencias.dateFormat y Preferencias.theme) y `services/web/static/js/common/theme.js` (aplica el tema antes de pintar, cargado en `<head>` como script externo)
- [X] T024 [P] Crear `services/web/static/js/common/api.js` (`fetch` hacia `/api/...` con tiempo máximo, lectura de `ETag`, conversión de errores a objetos con `code`, `message`, `details` y `service`) y `services/web/static/js/common/errors.js` (mensajes en español, aviso por campo y botón «Reintentar»)
- [X] T025 [P] Crear `services/web/static/js/common/nav.js` (barra de navegación común con la página actual marcada) y `services/web/static/js/common/pager.js` (paginación con `limit` de las preferencias y `offset`)

**Checkpoint**: `pytest` y `node --test` pasan; `web` arranca y reenvía solo lo permitido.

---

## Phase 3: User Story 1 - Consultar catálogo, clientes y pedidos (Priority: P1) 🎯 MVP

**Goal**: tres páginas de consulta con filtros, paginación, detalles con nombres legibles y manejo de fallos por servicio.

**Independent Test**: abrir Catálogo, Clientes y Pedidos, filtrar, paginar y abrir detalles; comparar con los servicios; detener un servicio y comprobar que solo su página falla.

### Tests de la historia

- [X] T026 [P] [US1] Tests de integración de lecturas en `services/web/tests/integration/test_proxy_reads.py`: el filtrado de productos por `category_id`, `supplier_id` y `discontinued`, la búsqueda de clientes (`search`, `country`, `city`) y el filtrado de pedidos (`customer_id`, `date_from`, `date_to`) pasan con su cadena de consulta intacta; el detalle de un producto devuelve categoría y proveedor
- [X] T027 [P] [US1] Test de lógica pura en `services/web/tests/js/names.test.mjs`: la resolución de nombres (cliente y productos distintos, máximo 6 llamadas simultáneas, caché por carga, sustitución por el código cuando una consulta falla) con un `fetch` simulado

### Implementación

- [X] T028 [P] [US1] Crear `services/web/static/js/common/names.js`: resolución de nombres de clientes y productos con límite de concurrencia y caché en memoria, según research.md §8
- [X] T029 [P] [US1] Crear `services/web/static/pages/catalog.html` y `services/web/static/js/catalog.js`: pestañas Productos, Categorías y Proveedores; listado de productos paginado con filtros por categoría, proveedor y estado (las listas de categorías y proveedores se cargan completas paginando de 100 en 100); detalle de producto con nombre de categoría y proveedor; listados de categorías y proveedores; el tamaño de página y el formato de fecha salen de `common/prefs.js` (`pageSize`, `dateFormat`)
- [X] T030 [P] [US1] Crear `services/web/static/pages/customers.html` y `services/web/static/js/customers.js`: listado paginado con búsqueda por empresa, país y ciudad, y detalle de cliente; tamaño de página y formato de fecha desde `common/prefs.js`
- [X] T031 [P] [US1] Crear `services/web/static/pages/orders.html` y `services/web/static/js/orders.js`: listado con filtros por cliente y fechas (nombre de la empresa en cada fila) y detalle con empresa, destino, línea por línea con el nombre del producto, precio, cantidad, descuento e importe, y total; tamaño de página y formato de fecha desde `common/prefs.js`
- [X] T032 [US1] Estados vacío, «no encontrado» y fallo de servicio con «Reintentar» en las tres páginas (FR-011, escenarios 6 y 7 de US1), sin mostrar detalles técnicos ni direcciones; si falla la resolución de nombres se muestran los códigos
- [X] T033 [US1] Validar US1 siguiendo los pasos 1, 2 y 6 de `specs/004-web-ui/quickstart.md`

**Checkpoint**: `web` ya funciona como panel de lectura de los tres servicios (MVP).

---

## Phase 4: User Story 2 - Crear y editar datos maestros (Priority: P2)

**Goal**: formularios de alta y edición de productos, categorías, proveedores y clientes, con errores por campo y control de cambios concurrentes.

**Independent Test**: crear categoría, proveedor y producto; editar su precio; marcarlo descontinuado; crear un cliente y editar su teléfono; provocar un 412 con dos pestañas.

### Tests de la historia

- [X] T034 [P] [US2] Tests de integración de escrituras en `services/web/tests/integration/test_proxy_writes.py`: POST y PATCH de productos, categorías, proveedores y clientes llevan la clave del servicio correcto; `If-Match` se reenvía; un 412 `version_mismatch`, un 409 de duplicado y un 422 con `details` llegan intactos al navegador
- [X] T035 [P] [US2] Test de lógica pura en `services/web/tests/js/forms.test.mjs`: conversión de los campos de un formulario a un cuerpo de petición (campos vacíos opcionales a `null`, solo los campos cambiados en el PATCH) y asociación de los `details` de un error al campo correspondiente

### Implementación

- [X] T036 [P] [US2] Crear `services/web/static/js/common/forms.js`: construcción del cuerpo, PATCH con solo los campos cambiados, manejo del `ETag` guardado según `data-model.md` Estado de edición.etag y Estado de edición.valores, conservación de lo escrito, error junto al campo y bloqueo del botón durante el envío
- [X] T037 [US2] Ampliar `services/web/static/js/catalog.js` y `services/web/static/pages/catalog.html`: formularios de alta y edición de producto (categoría y proveedor elegidos de una lista; casilla «descontinuado»), categoría y proveedor, con aviso de nombre repetido
- [X] T038 [US2] Ampliar `services/web/static/js/customers.js` y `services/web/static/pages/customers.html`: formularios de alta y edición de cliente; el código se puede escribir al crear y aparece de solo lectura al editar; aviso de código repetido
- [X] T039 [US2] Aviso de cambio concurrente en las ediciones: ante un 412 mostrar «el dato cambió», conservar lo escrito y ofrecer recargar para obtener el `ETag` nuevo (FR-010, SC-007), en `services/web/static/js/common/forms.js`
- [X] T040 [US2] Validar US2 siguiendo los pasos 3, 4 y 9 de `specs/004-web-ui/quickstart.md`

**Checkpoint**: US1 y US2 funcionan juntas.

---

## Phase 5: User Story 3 - Crear pedidos (Priority: P3)

**Goal**: formulario de pedido de 1 a 100 líneas con total estimado, errores por línea y envío único.

**Independent Test**: crear un pedido de cinco líneas y verlo en el listado con su total; probar producto descontinuado, datos inválidos, `orders` caído y doble clic.

### Tests de la historia

- [X] T041 [P] [US3] Test de lógica pura en `services/web/tests/js/order_form.test.mjs`: total estimado en céntimos enteros con descuento, sin redondeos erróneos; rechazo de 0 líneas, de más de 100, de productos repetidos, de cantidad < 1 y de descuento fuera de 0–100 %, según `data-model.md` «Pedido en preparación» (`lines[]`, `lines[].quantity`, `lines[].discount`); el indicador `submitting` impide un segundo envío
- [X] T042 [P] [US3] Test de integración en `services/web/tests/integration/test_proxy_orders_create.py`: `POST /api/orders/orders` con la clave de `orders`, `Location` reescrita, 422 con `details` por línea (`lines.N.product_id`) y 503 de `orders` por dependencia caída llegan intactos; no hay reintento tras un fallo

### Implementación

- [X] T043 [P] [US3] Crear `services/web/static/js/common/order_form.js`: modelo del pedido en preparación según `data-model.md` Pedido en preparación.customer_id, Pedido en preparación.lines[], Pedido en preparación.lines[].product_id, Pedido en preparación.lines[].quantity, Pedido en preparación.lines[].discount, Pedido en preparación.ship_* y Pedido en preparación.submitting; validación y cálculo del total estimado en céntimos, sin tocar el DOM (para poder probarlo con `node --test`)
- [X] T044 [US3] Ampliar `services/web/static/pages/orders.html` y `services/web/static/js/orders.js` con el formulario de pedido: selector de cliente, añadir y quitar líneas (solo productos activos, sin repetidos), precio vigente por producto, total estimado marcado como tal, campos opcionales de envío (FR-008)
- [X] T045 [US3] Envío del pedido en `services/web/static/js/orders.js`: botón deshabilitado durante el envío, errores junto a su campo o línea sin perder lo escrito, mensaje claro si falla un servicio (reintentar sin reescribir) y, ante una respuesta que no llega, aviso de comprobar el listado antes de reenviar (research.md §10); al crear, mostrar el pedido con número, líneas y total definitivo
- [X] T046 [US3] Validar US3 siguiendo el paso 5 de `specs/004-web-ui/quickstart.md`

**Checkpoint**: las tres tablas principales tienen consulta y alta.

---

## Phase 6: User Story 4 - Diagnóstico y preferencias en Configuración (Priority: P4)

**Goal**: página de Configuración con el estado de los tres servicios y las preferencias del navegador.

**Independent Test**: abrir Configuración con los servicios en marcha y con uno detenido; cambiar las tres preferencias, recargar y recorrer las otras páginas.

### Tests de la historia

- [X] T047 [P] [US4] Test de diagnóstico en `services/web/tests/integration/test_diagnostics.py`: con los tres servicios sanos devuelve `live`, `ready`, `latency_ms` y `checks`; con uno caído o con tiempo agotado ese servicio sale `live=false`, `ready=false`, `latency_ms=null` y los demás no se ven afectados; la respuesta total tarda menos que el tiempo máximo más un margen; no aparece ninguna URL interna ni clave; `public_url` es null si no está configurada; `ready` nunca es verdadero con `live` falso, según `data-model.md` «Estado de servicio»

### Implementación

- [X] T048 [US4] Implementar `services/web/app/diagnostics.py` y la ruta `GET /api/diagnostics` en `services/web/app/routers/api.py`: `/health` y `/health/ready` de cada servicio en paralelo con `asyncio.gather`, tiempo medido, `checks` tomados de `ready`, campos de `data-model.md` Estado de servicio.name, Estado de servicio.public_url, Estado de servicio.live, Estado de servicio.ready, Estado de servicio.latency_ms y Estado de servicio.checks; ninguna excepción de un servicio se propaga
- [X] T049 [P] [US4] Crear `services/web/static/pages/config.html` y `services/web/static/js/config.js`: tarjeta por servicio con estado, tiempo de respuesta y dirección pública, botón «Actualizar», sin campos para editar direcciones ni claves (FR-012)
- [X] T050 [US4] Añadir a `services/web/static/js/config.js` los controles de preferencias (tamaño de página, formato de fecha, tema) que escriben con `prefs.js`, aplican el tema al instante y avisan si `localStorage` no está disponible; no toca las páginas de las otras historias (ya leen `pageSize` y `dateFormat` desde T029–T031), lo que permite hacerla en paralelo con US2 y US3
- [X] T051 [US4] Validar US4 siguiendo los pasos 6 y 7 de `specs/004-web-ui/quickstart.md`

**Checkpoint**: las cuatro historias funcionan.

---

## Phase 7: Polish & Cross-Cutting Concerns

- [X] T052 [P] Escribir `services/web/README.md` (propósito, puerto 8003, variables de entorno, rutas, reenvío y lista cerrada, pruebas, riesgos aceptados de `research.md` §6 y §10), con el mismo formato que `services/orders/README.md`
- [X] T053 [P] Ampliar `docs/despliegue.md` con `web` (variables, `docker run -p 8003:8000`, se despliega después de los otros tres) y el `README.md` de la raíz con la fila de `web`
- [X] T054 [P] Ampliar `tools/smoke_deployed.py` con una comprobación de solo lectura de `web` (`/health`, las cuatro páginas y `/api/diagnostics`) mediante un argumento opcional `--web`
- [X] T055 Ampliar `tools/e2e/run_e2e.py` para levantar `web` contra los tres servicios reales y comprobar por la API de `web`: lectura de las tres tablas, alta y edición con `If-Match` y 412, creación de un pedido, `/api/diagnostics` con un servicio detenido y que ninguna respuesta de `web` contiene la clave de escritura
- [X] T056 Ejecutar `ruff check .`, `pytest` (cobertura ≥ 80 %) y `node --test tests/js` en `services/web/`, y `python tools/check_shared_modules.py` y `python tools/e2e/run_e2e.py` en la raíz; corregir lo que falle
- [X] T057 Revisar con el agente `security-reviewer` el reenvío (`app/proxy.py`, `app/allowlist.py`), las cabeceras de seguridad y la ausencia de `innerHTML`; corregir los hallazgos CRÍTICOS y ALTOS
- [X] T059 [P] Crear `services/web/tests/performance/check_latency.py` (como `services/orders/tests/performance/check_latency.py`): mide contra los servicios reales el percentil 95 de las pantallas de consulta a través de `web` (objetivo < 2 s, SC-002), el tiempo hasta el mensaje de fallo con un servicio detenido (< 5 s, SC-006) y el de `/api/diagnostics` (< 5 s, SC-009); documentar cómo ejecutarlo en `services/web/README.md`
- [X] T058 Recorrer completo `specs/004-web-ui/quickstart.md` en un navegador, incluido el paso 8 (claves no visibles en la pestaña Red) y comprobar los criterios SC-001 a SC-010 (los tiempos de SC-002, SC-006 y SC-009 con el resultado de T059; se hace al final, después de T059)

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: sin dependencias; T001 puede hacerse en cualquier momento antes de integrar.
- **Foundational (Phase 2)**: depende de T002–T004; **bloquea** todas las historias. T008–T014 (tests) antes de T015–T025.
- **US1 (P1)**: depende de la fase 2. Es el MVP.
- **US2 (P2)**: depende de la fase 2 y amplía los archivos de US1 (`catalog.js`, `customers.js`), por lo que va después de US1.
- **US3 (P3)**: depende de la fase 2 y amplía `orders.js` de US1; usa `names.js` (T028).
- **US4 (P4)**: depende de la fase 2 (`prefs.js` ya existe) y no toca archivos de otras historias; es independiente de US2 y US3 y puede hacerse en paralelo con ellas.
- **Polish**: depende de las historias que se vayan a entregar. T001 (enmienda de la constitución) se aprueba y aplica antes de cualquier otra tarea. T058 se hace la última, después de T059.

### Dentro de cada historia

Tests primero y comprobar que fallan → módulos puros → páginas → validación con el quickstart.

### Parallel Opportunities

- Fase 1: T003, T004 y T006 en paralelo.
- Fase 2: los tests T008–T014 en paralelo; T016, T017 y T021–T025 en paralelo entre sí (archivos distintos).
- US1: T029, T030 y T031 (tres páginas distintas) y T026, T027 en paralelo.
- US2: T034 y T035 en paralelo; US2, US3 y US4 pueden repartirse entre personas tras terminar US1 (US4 solo exige la fase 2).

### Parallel Example: User Story 1

```text
T026 tests de lecturas        T027 tests de nombres
T028 names.js
T029 catalog.html + catalog.js   T030 customers.html + customers.js   T031 orders.html + orders.js
```

## Implementation Strategy

### MVP First (solo US1)

1. Fase 1 y fase 2 completas.
2. Fase 3 (US1): panel de lectura de los tres servicios.
3. **Parar y validar** con el quickstart (pasos 1, 2 y 6) antes de seguir.

### Entrega incremental

1. Setup + Foundational → servidor y reenvío seguros.
2. US1 → consulta (MVP). 3. US2 → altas y ediciones. 4. US3 → pedidos. 5. US4 → configuración.
6. Polish → documentación, despliegue, prueba de punta a punta y revisión de seguridad.
Cada historia añade valor sin romper las anteriores.

## Notes

- `[P]` = archivos distintos y sin dependencias pendientes.
- Los datos de los servicios se muestran siempre con `textContent` (`dom.js`); nada de `innerHTML`.
- Confirmar que los tests fallan antes de implementar.
- Hacer commit tras cada tarea o grupo lógico, sin incluir secretos.
