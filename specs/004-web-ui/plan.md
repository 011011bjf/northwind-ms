# Implementation Plan: Interfaz web sencilla (CRUD)

**Branch**: `004-web` | **Date**: 2026-12-14 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/004-web-ui/spec.md`

## Summary

Servicio `web`: una página HTML estática (HTML, CSS y JavaScript propios, sin frameworks ni paso de
compilación) con un CRUD sencillo sobre productos, categorías, proveedores, clientes y pedidos, sin
login ni registro. Como una página estática no puede llamar directamente a los servicios (no admiten
llamadas desde otros orígenes) ni guardar las claves de escritura, `web` es un servidor muy delgado:
sirve la página y **reenvía** las llamadas a `catalog`, `customers` y `orders` (`/api/<servicio>/…`),
añadiendo él la clave de escritura en las escrituras. No se modifica ningún servicio. No hay base de
datos ni estado: todo el estado vive en la página. Decisiones en [research.md](research.md).

## Technical Context

**Language/Version**: Python 3.12 (servidor); JavaScript del navegador (módulos ES nativos, sin compilación)

**Primary Dependencies**: FastAPI, httpx, pydantic-settings, uvicorn. Sin Jinja2, sin HTMX, sin librerías de JavaScript, sin SQLAlchemy ni Alembic ni Redis.

**Storage**: ninguno. `web` no tiene base de datos, ni sesiones, ni caché en el servidor.

**Testing**: pytest; `httpx.MockTransport` para simular los tres servicios; las respuestas simuladas y la lista de operaciones reenviadas se validan contra los `openapi.yaml` de los servicios; pruebas de los archivos estáticos; prueba de punta a punta con los servicios reales (`tools/e2e`). El comportamiento visual de la página se valida con el quickstart (no hay herramientas de pruebas de navegador).

**Target Platform**: contenedor Docker en Linux, host 192.168.254.50, puerto publicado 8003

**Project Type**: web-service (servidor de archivos estáticos con reenvío a otros servicios)

**Performance Goals**: el 95 % de las pantallas de consulta en menos de 2 s con los datos completos (SC-002); mensaje de fallo en menos de 5 s (SC-006)

**Constraints**: sin secretos en git; toda configuración, incluidas las direcciones y las claves de los servicios, por variables de entorno; las claves de escritura nunca llegan al navegador ni a los registros; sin CDN ni dependencias externas en tiempo de ejecución; no se modifica ningún servicio; sin autenticación (decisión del proyecto)

**Scale/Scope**: una persona o pocas a la vez; 5 secciones de datos (productos, categorías, proveedores, clientes, pedidos); 19 operaciones reenviadas (ver [contracts/routes.yaml](contracts/routes.yaml))

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principio | Cumplimiento | Estado |
|-----------|--------------|--------|
| I. Un servicio por responsabilidad | `web` solo sirve la interfaz y reenvía llamadas; no tiene lógica ni datos de dominio. Las reglas (precio copiado, validaciones, concurrencia) siguen en los servicios | Pasa |
| II. Aislamiento de datos y comunicación | Sin esquema ni usuario de base de datos; no accede a PostgreSQL. Solo reenvía a las operaciones públicas de los tres servicios por REST | Pasa |
| III. Persistencia y configuración tipadas | No persiste datos (SQLAlchemy y Alembic no aplican). `Settings` con pydantic-settings validado al arranque: falla si falta una variable obligatoria | Pasa |
| IV. Configuración y secretos por entorno | Direcciones y claves de escritura (una por servicio) por entorno; solo `.env.example` ficticio. Las claves viven en el servidor y nunca llegan al navegador; tests inspeccionan todo lo entregado | Pasa |
| V. Contrato operativo mínimo | `/health`, Dockerfile y pytest. Los tests de comunicación validan las operaciones reenviadas contra los contratos de los tres servicios | Pasa |
| Stack e infraestructura | Python 3.12, FastAPI, pydantic-settings, pytest; página estática sin framework ni compilación y sin CDN; puerto 8003; direcciones por entorno | Pasa |

Sin violaciones; la sección Complexity Tracking no aplica. Re-evaluación tras el diseño (Fase 1): sigue sin violaciones.

## Project Structure

### Documentation (this feature)

```text
specs/004-web-ui/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   └── routes.yaml          # páginas, health y operaciones reenviadas
├── checklists/
│   └── requirements.md
└── tasks.md                 # lo genera /speckit-tasks
```

### Source Code (repository root)

```text
services/web/
├── Dockerfile
├── .dockerignore
├── .env.example
├── .gitignore
├── pyproject.toml
├── requirements.txt         # dependencias de ejecución, con hashes
├── requirements-dev.txt     # ejecución + desarrollo, con hashes
├── app/
│   ├── main.py              # creación de la app, cabeceras de seguridad, estáticos, /health
│   ├── config.py            # Settings (pydantic-settings)
│   ├── proxy.py             # reenvío a catalog, customers y orders (lista de operaciones permitidas)
│   └── static/
│       ├── index.html       # la página
│       ├── app.css
│       └── js/
│           ├── app.js       # arranque, navegación por # y vistas
│           ├── api.js       # llamadas a /api/<servicio>/… y errores tipados
│           ├── ui.js        # utilidades de DOM (solo texto), tablas, paginación, avisos, formato
│           ├── forms.js     # constructor de formularios con restricciones y errores por campo
│           └── views/
│               ├── products.js
│               ├── catalog.js       # categorías y proveedores
│               ├── customers.js
│               ├── orders.js
│               └── order_form.js
└── tests/
    ├── unit/
    ├── integration/
    ├── contract/
    └── fixtures/
```

**Structure Decision**: un directorio por servicio bajo `services/`, con las mismas herramientas que
los otros (Dockerfile con imagen fijada por digest, archivos de bloqueo con hashes, `ruff`, `pytest`
con cobertura mínima del 80 %). A diferencia de los servicios de dominio, `web` no tiene `db.py`,
`models.py`, `alembic/` ni `seed.py`. La parte de JavaScript se mantiene fina: la lógica de negocio
sigue en los servicios.

## Complexity Tracking

Sin violaciones que justificar.
