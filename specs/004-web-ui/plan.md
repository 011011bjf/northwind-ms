# Implementation Plan: Interfaz web de los servicios Northwind

**Branch**: `004-web` | **Date**: 2026-12-14 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/004-web-ui/spec.md`

## Summary

Servicio `web`: cuatro páginas HTML estáticas (Catálogo, Clientes, Pedidos y Configuración), con
CSS y JavaScript propios (módulos ES nativos, sin framework ni compilación), servidas por un
servidor FastAPI muy delgado. Como una página estática no puede llamar directamente a los servicios
(otro origen) ni guardar las claves de escritura, `web` **reenvía** las llamadas del navegador a
`catalog`, `customers` y `orders` bajo `/api/<servicio>/…`, solo para una lista cerrada de
operaciones, y añade él la clave de escritura. Un endpoint propio, `/api/diagnostics`, consulta en
paralelo el `health` y el `ready` de cada servicio para la página de Configuración. Las
preferencias (tamaño de página, formato de fecha, tema) viven en `localStorage` del navegador. No
hay base de datos ni estado en el servidor, y no se modifica ningún servicio. Los nombres de
categoría, proveedor, empresa y producto se resuelven en el navegador con consultas a los servicios
(los servicios de dominio no se tocan). Decisiones en [research.md](research.md).

## Technical Context

**Language/Version**: Python 3.12 (servidor); JavaScript de navegador (módulos ES nativos, sin compilación)

**Primary Dependencies**: FastAPI, uvicorn, httpx (cliente asíncrono hacia los servicios), pydantic-settings. Sin dependencias de JavaScript ni CDN

**Storage**: N/A en el servidor (sin PostgreSQL ni Redis). Preferencias en `localStorage` del navegador

**Testing**: pytest con `TestClient` y `httpx.MockTransport` (proxy, cabeceras, lista cerrada, diagnóstico, errores); contratos de lo que se reenvía verificados contra los `openapi.yaml` de las specs 001–003; comprobaciones estáticas de los archivos entregados (sin scripts en línea, sin recursos externos, sin `innerHTML`, sin claves); lógica pura de JavaScript con `node --test` (sin dependencias); prueba de punta a punta con los tres servicios reales (ampliación de `tools/e2e`)

**Target Platform**: contenedor Docker en Linux, host 192.168.254.50, puerto publicado 8003 (8000 `catalog`, 8001 `customers`, 8002 `orders`)

**Project Type**: web-service (un microservicio que sirve la interfaz y reenvía llamadas)

**Performance Goals**: pantallas de consulta < 2 s en el percentil 95 con los servicios sanos (SC-002); el reenvío añade un sobrecoste despreciable frente al servicio de destino

**Constraints**: sin secretos en git; toda configuración, incluidas las URL de los servicios y sus claves, por variables de entorno (`web` falla al arrancar si falta alguna obligatoria); las claves nunca salen del servidor ni se registran; solo operaciones de una lista cerrada; tiempo máximo por llamada a un servicio de 2 s, de modo que el fallo se muestre en < 5 s (SC-006, SC-009); ningún error expone trazas, claves ni direcciones internas

**Scale/Scope**: 4 páginas, 6 recursos reenviados (19 operaciones permitidas), 1 endpoint propio de diagnóstico y `/health`; dataset Northwind (77 productos, 91 clientes, 830 pedidos)

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principio | Evaluación |
|---|---|
| I. Un servicio por responsabilidad | **Cumple.** `web` solo sirve la interfaz y reenvía llamadas; sin lógica ni datos de dominio. Los cálculos de la página (total estimado) son una ayuda visual; el total definitivo lo calcula `orders`. |
| II. Aislamiento de datos y comunicación | **Cumple.** `web` no accede a PostgreSQL ni a Redis; solo habla REST con las operaciones públicas de los servicios. |
| III. Persistencia y configuración tipadas | **Cumple.** pydantic-settings, validado al arrancar; no hay SQLAlchemy ni Alembic porque no hay persistencia. |
| IV. Configuración y secretos (NON-NEGOTIABLE) | **Cumple.** Claves y URL por variables de entorno; `.env.example` ficticio; `SecretStr`; las cabeceras `X-API-Key`, `Cookie` y `Authorization` del navegador se descartan y la clave se añade solo en el servidor. Se comprueba con un test sobre todo lo entregado (SC-005). |
| V. Contrato operativo mínimo | **Cumple.** `/health`, Dockerfile, pytest y pruebas de contrato de las operaciones reenviadas. |
| Stack: interfaz | **Cumple con una aclaración.** La constitución dice «una página estática»; la interfaz son cuatro páginas estáticas con las mismas restricciones (sin framework, sin compilación, sin CDN). Se registra como enmienda PATCH 1.1.1 (aclaración de redacción) en la primera tarea, sin cambiar ningún principio. |

**Resultado**: sin violaciones; no hace falta Complexity Tracking. Re-evaluado tras el diseño de la
Fase 1: sin cambios (el diseño no añade almacenamiento, dependencias de JavaScript ni
comunicación fuera de REST).

## Project Structure

### Documentation (this feature)

```text
specs/004-web-ui/
├── plan.md              # Este archivo
├── research.md          # Fase 0
├── data-model.md        # Fase 1
├── quickstart.md        # Fase 1
├── contracts/
│   └── routes.yaml      # Páginas, operaciones reenviadas, diagnóstico y errores
├── checklists/
│   └── requirements.md
└── tasks.md             # Lo genera /speckit-tasks
```

### Source Code (repository root)

```text
services/web/
├── app/
│   ├── main.py              # Fábrica de la aplicación, cabeceras de seguridad, rutas de páginas
│   ├── config.py            # Settings (URL, claves SecretStr, tiempos)
│   ├── allowlist.py         # Tabla cerrada de operaciones reenviadas
│   ├── proxy.py             # Reenvío: filtrado de cabeceras, clave, errores, límites
│   ├── diagnostics.py       # /api/diagnostics: health y ready en paralelo
│   ├── errors.py            # Envoltura de error uniforme
│   └── routers/
│       ├── health.py        # /health (liveness propio)
│       ├── pages.py         # /, /catalog, /customers, /orders, /config
│       └── api.py           # /api/{servicio}/… y /api/diagnostics
├── static/
│   ├── css/app.css          # Estilos, tema claro y oscuro con variables CSS
│   ├── pages/               # catalog.html, customers.html, orders.html, config.html
│   └── js/
│       ├── common/          # api.js, dom.js (solo textContent), format.js, prefs.js,
│       │                    # pager.js, errors.js, nav.js, theme.js, names.js,
│       │                    # forms.js, order_form.js, resource.js (vista genérica de listado,
│       │                    # detalle, alta y edición)
│       ├── order_form_view.js  # Formulario de pedido (DOM); la lógica pura está en common/order_form.js
│       ├── catalog.js       # Productos, categorías y proveedores
│       ├── customers.js
│       ├── orders.js        # Listado, detalle y formulario de pedido
│       └── config.js        # Diagnóstico y preferencias
├── tests/
│   ├── unit/                # config, allowlist, filtrado de cabeceras
│   ├── contract/            # lo reenviado vs openapi.yaml de las specs 001–003
│   ├── integration/         # proxy, diagnóstico y errores con MockTransport
│   ├── static/              # comprobaciones sobre los archivos entregados
│   ├── performance/         # check_latency.py (SC-002, SC-006, SC-009)
│   └── js/                  # node --test de la lógica pura (format, prefs, total)
├── Dockerfile
├── .dockerignore
├── .env.example
├── .gitignore
├── pyproject.toml
├── requirements.txt         # con hashes, como los demás servicios
├── requirements-dev.txt
└── README.md

tools/e2e/                   # se amplía: levanta también `web` y recorre las 4 páginas por API
.github/workflows/ci.yml     # se añade `web` a la matriz y un paso con `node --test`
docs/despliegue.md           # se añade `web` (puerto 8003) al despliegue
.specify/memory/constitution.md   # enmienda PATCH 1.1.1 (aclaración «cuatro páginas»)
```

**Structure Decision**: un servicio nuevo `services/web/` con la misma forma que los demás
(`app/`, `tests/`, Dockerfile, bloqueo de dependencias con hashes, README). No se añade a
`tools/check_shared_modules.py`: `web` no comparte `cache`, `db`, `concurrency` ni Alembic, y su
Dockerfile difiere (sin migraciones). La única salvedad es que la envoltura de error de `web`
imita la de los servicios y se vigila con las pruebas de contrato.

## Complexity Tracking

Sin violaciones que justificar.
