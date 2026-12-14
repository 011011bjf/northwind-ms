# northwind-ms

Microservicios FastAPI (Python 3.12) sobre el dataset **Northwind**, desarrollados con [Spec Kit](https://github.com/github/spec-kit): cada servicio tiene su especificación, plan, contrato OpenAPI y lista de tareas en `specs/`.

## Servicios

| Servicio | Responsabilidad | Puerto | Esquema / usuario | Datos iniciales | Depende de |
|---|---|---|---|---|---|
| [`catalog`](services/catalog) | Productos, categorías y proveedores | 8000 | `catalog` / `catalog_svc` | 77 productos, 8 categorías, 29 proveedores | — |
| [`customers`](services/customers) | Clientes | 8001 | `customers` / `customers_svc` | 91 clientes | — |
| [`orders`](services/orders) | Pedidos y sus líneas | 8002 | `orders` / `orders_svc` | 830 pedidos, 2 155 líneas | `customers`, `catalog` (REST) |
| [`web`](services/web) | Interfaz: cuatro páginas (Catálogo, Clientes, Pedidos y Configuración) que reenvían a los otros tres | 8003 | — (sin base de datos) | — | `catalog`, `customers`, `orders` (REST) |

Cada servicio tiene su propio README con operaciones, configuración, ejecución, despliegue y errores.

`web` es distinto de los otros tres: no tiene datos ni base de datos, sirve las páginas estáticas de la interfaz y **reenvía** las llamadas del navegador a `catalog`, `customers` y `orders` (solo una lista cerrada de 19 operaciones). Las claves de escritura viven únicamente en su entorno y nunca llegan al navegador. Es una herramienta interna de pruebas: no tiene inicio de sesión, así que quien llegue a su dirección puede consultar y modificar los datos.

```
  navegador ───▶ web :8003 ──REST──┐  (añade las claves de escritura; solo una lista cerrada de operaciones)
                                   ▼
                  ┌───────────────────────── 192.168.254.50 (Docker) ──────────────────────────┐
  cliente ──────▶ │  orders :8002 ───REST──▶ customers :8001      catalog :8000                │
  (X-API-Key      │       │  └──────────REST──────────────────────────▶ │                      │
   para escribir) └───────┼────────────────────────┼─────────────────────┼──────────────────────┘
                          ▼                        ▼                     ▼
            ┌──── PostgreSQL 192.168.254.10 ────────────────────────────────────┐   Redis 192.168.254.135
            │  esquema orders   esquema customers   esquema catalog             │   (caché de listados,
            └───────────────────────────────────────────────────────────────────┘    prefijo por servicio)
```

`web` llama a los tres servicios por REST, igual que cualquier otro cliente, y no usa PostgreSQL ni Redis. Redis se comparte entre los tres servicios de datos, cada uno en su propia base (`catalog` la 0, `customers` la 1 y `orders` la 2).

Cada servicio solo ve su propio esquema y su propio usuario de base de datos. **Ningún servicio lee tablas de otro**: `orders` consulta a los demás por su API pública. Por eso `orders` guarda `customer_id` y `product_id` como valores, sin claves foráneas entre esquemas.

## Convenciones comunes

Los tres servicios se comportan igual en esto, así que se documenta una vez:

- **Lectura abierta, escritura con clave.** Cualquier `POST`, `PATCH`, `PUT` o `DELETE` exige la cabecera `X-API-Key` (valor de la variable `WRITE_API_KEY`). Se comprueba **antes** de leer el cuerpo, así que un JSON malformado sin clave da 401, no 422.
- **Errores uniformes**, sin trazas ni credenciales:
  `{"error": {"code": "...", "message": "...", "details": [{"field": "...", "message": "..."}]}}`
- **Paginación**: `limit` 1–100 (20 por defecto) y `offset`; respuesta `{items, total, limit, offset}` con orden estable por identificador.
- **Concurrencia optimista** (`catalog` y `customers`): `version` + `ETag` en las lecturas y `If-Match` obligatorio en `PATCH` (428 sin él, 412 si está desactualizado). `orders` no la necesita porque los pedidos no se modifican.
- **Caché de listados en Redis** con TTL corto (30 s). Falla en abierto: si Redis se cae, el servicio sigue funcionando desde la base de datos. El detalle nunca se cachea.
- **Salud**: `GET /health` (liveness, no toca dependencias) y `GET /health/ready` (readiness: PostgreSQL obligatorio, Redis solo informado).
- **Caída de PostgreSQL**: 503 `database_unavailable` con `Retry-After: 5` y mensaje genérico; el proceso no se cae y se recupera solo.
- **Configuración solo por variables de entorno**; el servicio no arranca si falta una obligatoria. En git solo hay `.env.example` con valores ficticios.
- **Carga inicial idempotente** desde `northwind.sql` con `python -m app.seed --file <ruta>`. Solo se extraen los `INSERT` de las tablas de cada servicio.

> **Nunca ejecutes `northwind.sql` completo.** Contiene `DROP TABLE` de todas las tablas de Northwind.

## Puesta en marcha

Requisitos: Python 3.12, PostgreSQL, Redis y, para desplegar, Docker.

1. **Un administrador prepara la base de datos**, una vez por servicio (esquema, usuario y privilegios solo sobre su esquema). El SQL de ejemplo está en el README de cada servicio.
2. **Cada servicio**, desde su carpeta:
   ```bash
   pip install -e ".[dev]"
   python -m alembic upgrade head
   python -m app.seed --file "$NORTHWIND_SQL_PATH"
   uvicorn app.main:create_app --factory --port <puerto>
   ```
3. **Orden de despliegue**: `catalog` y `customers` primero; `orders` después, con `CUSTOMERS_BASE_URL` y `CATALOG_BASE_URL` apuntando a ellos; `web` al final, con las direcciones de los tres servicios y sus tres claves de escritura. En un contenedor esas direcciones no pueden ser `localhost`: son las del host (`http://<host>:8001`, `http://<host>:8000` y `http://<host>:8002`).

Despliegue con Docker (por servicio, guía completa en [`docs/despliegue.md`](docs/despliegue.md)): `docker build --build-arg GIT_SHA=$(git rev-parse --short HEAD) -t <servicio>:latest services/<servicio>` y `docker run -d --name <servicio> --env-file <env-del-host> -p <puerto>:8000 <servicio>:latest`.

## Calidad

```bash
cd services/<servicio>
pip install --require-hashes -r requirements-dev.txt
pytest          # cobertura mínima exigida: 80 %
ruff check .
```

- Los tests de integración usan un PostgreSQL embebido (`pgserver`) o el que indique `TEST_DATABASE_URL`, **cuyo nombre debe contener `test`** porque los tests recrean el esquema.
- Cada servicio tiene un test de **paridad con su contrato OpenAPI**: las operaciones, los códigos de respuesta, los límites de los parámetros y los cuerpos de la app deben coincidir con `specs/<feature>/contracts/openapi.yaml`.
- `orders` valida las respuestas simuladas de `customers` y `catalog` contra **sus** contratos, de modo que un cambio incompatible en un servicio rompe el test del consumidor.

### Integración continua

[`.github/workflows/ci.yml`](.github/workflows/ci.yml) ejecuta en cada `push` y `pull_request`:

- por cada servicio (`web` incluido): instalación desde el archivo de bloqueo (con hashes), `ruff check`, `pytest` con el umbral de cobertura y `pip-audit` de las dependencias de ejecución; en `web`, además, `node --test tests/js/` (lógica de JavaScript, sin dependencias);
- el chequeo de copias compartidas (apartado siguiente) y sus propios tests;
- la **prueba de punta a punta** de los tres servicios juntos (apartado «Pruebas entre servicios»).

Las acciones de GitHub están fijadas por commit. El repositorio es privado y está en <https://github.com/011011bjf/northwind-ms>; el flujo se ejecutó el 2026-12-14 sobre `main` con los cinco trabajos en verde (los tres servicios, el chequeo de copias y la prueba de punta a punta). La matriz que incluye `web` todavía no se ha ejecutado en GitHub, porque los commits de `web` aún no se han subido (`origin/main` sigue en `a2b9ba2`). GitHub avisa de que las versiones fijadas de `checkout` y `setup-python` usan Node.js 20, que está en desuso: conviene actualizarlas a una versión más reciente, fijada también por commit.

### Pruebas entre servicios

```bash
python tools/e2e/run_e2e.py                                  # datos de muestra
python tools/e2e/run_e2e.py --northwind-sql <ruta>.sql       # con el northwind.sql real (77/91/830)
```

Levanta PostgreSQL embebido, un Redis simulado y los **tres servicios reales** como procesos, aplica las migraciones, carga los datos y recorre los escenarios que cruzan servicios: creación de pedidos con el precio copiado de `catalog`, rechazo de clientes y productos inexistentes o descontinuados, la instantánea de precios cuando `catalog` cambia, la caída de `customers`, de `catalog` y de Redis, y la validación de las respuestas reales contra los contratos OpenAPI. Después levanta también `web` y comprueba, a través de él, las lecturas, las altas y ediciones con `If-Match` (y el 412), la creación de pedidos, el diagnóstico con un servicio detenido y que ninguna respuesta ni archivo entregado contiene la clave de escritura; con `--hold SEGUNDOS` deja todo en marcha para recorrer la interfaz a mano. No toca infraestructura real; tarda unos 60 s. Necesita las dependencias de desarrollo de un servicio (p. ej. `services/orders/requirements-dev.txt`).

Para comprobar los servicios **ya desplegados** (solo lecturas, no crea nada):

```bash
python tools/smoke_deployed.py --catalog http://<host>:8000 --customers http://<host>:8001 --orders http://<host>:8002 [--web http://<host>:8003]
```

Necesita `jsonschema` y `PyYAML` (dependencias de desarrollo de cualquier servicio): si falla con `No module named 'jsonschema'`, ejecútalo con el entorno virtual de uno de ellos. Con `--web` comprueba también las cuatro páginas, el reenvío, una ruta no permitida y el diagnóstico.

### Código copiado entre servicios

El Principio I prohíbe importar código de un servicio en otro, así que `cache.py`, `errors.py`, `security.py`, `db.py`, `concurrency.py`, `routers/health.py`, el analizador de `INSERT` de `seed.py`, los archivos de Alembic y los de contenedor (`Dockerfile`, `.dockerignore`) existen como **copias**. Para que un arreglo aplicado en un servicio y olvidado en otro no pase inadvertido:

```bash
python tools/check_shared_modules.py
```

`web` no entra en este chequeo: no comparte `cache`, `db`, `concurrency` ni Alembic, y su `Dockerfile` difiere (sin migraciones). Compara las copias ignorando el nombre del servicio y los números `FR-nnn`, y falla mostrando el `diff` si alguna se desvía. Las diferencias legítimas (por ejemplo, `dependency_unavailable` en `orders`) están registradas con su motivo en `ALLOWED_EXTRAS`. Si cambias uno de esos archivos, **aplica el mismo cambio en los tres servicios**.

## Actualizar dependencias e imagen base

Lo único que se edita a mano es la sección `dependencies` de cada `pyproject.toml`. Los archivos `requirements.txt` y `requirements-dev.txt` los genera [`uv`](https://docs.astral.sh/uv/) con hashes y son válidos en Windows y Linux:

```bash
python tools/update_locks.py              # vuelve a resolver
python tools/update_locks.py --upgrade    # sube a las últimas versiones permitidas
```

Después: revisa el `diff`, ejecuta `pytest` y `ruff check .` en cada servicio y haz commit de los `.txt`.

La **imagen base** está fijada por digest en cada `Dockerfile` (`python:3.12-slim@sha256:…`). Para actualizarla, consulta el digest actual de la etiqueta en Docker Hub (`docker buildx imagetools inspect python:3.12-slim`), cámbialo **en los cuatro Dockerfile a la vez** (el chequeo de copias lo exige para los tres servicios de datos; el de `web` hay que cambiarlo a mano) y reconstruye las imágenes.

## Documentación y proceso

| Dónde | Qué |
|---|---|
| [`docs/despliegue.md`](docs/despliegue.md) | Cómo construir, desplegar, verificar y volver atrás en el host de Docker |
| [`.specify/memory/constitution.md`](.specify/memory/constitution.md) | Principios del proyecto (un servicio por responsabilidad, aislamiento de datos, configuración por entorno, contrato operativo mínimo) |
| [`specs/001-product-catalog`](specs/001-product-catalog) | `catalog` |
| [`specs/002-customers`](specs/002-customers) | `customers` |
| [`specs/003-orders`](specs/003-orders) | `orders` |
| [`specs/004-web-ui`](specs/004-web-ui) | `web` (interfaz) |

Cada carpeta de `specs/` contiene `spec.md` (qué y por qué), `plan.md` y `research.md` (decisiones), `data-model.md`, `contracts/openapi.yaml`, `quickstart.md` (escenarios de validación), `tasks.md` (tareas con su estado) y `checklists/`.

El flujo de trabajo es el de Spec Kit: `/speckit-constitution` → `/speckit-specify` → `/speckit-clarify` → `/speckit-plan` → `/speckit-tasks` → `/speckit-analyze` → `/speckit-implement`.

## Estado

Los cuatro servicios están implementados, probados y desplegados en 192.168.254.50 (puertos 8000 a 8003), y la comprobación de humo de los cuatro da 37 de 37 (2026-12-14).

| Servicio | Estado | Revisión desplegada |
|---|---|---|
| `catalog`, `customers`, `orders` | Desplegados | `a2b9ba2` |
| `web` | Desplegado, con p95 de 44 ms en las consultas | `fe96c60` |

El código de los cuatro está en `main` (la rama `004-web` se fusionó en `main` por avance rápido; el commit que añade esta documentación solo cambia archivos `.md`, así que las imágenes desplegadas coinciden con el código de `main`). Cada `tasks.md` recoge los resultados de la validación en el despliegue, incluidas las pruebas de caída de PostgreSQL, Redis y de los servicios consumidos.

## Decisiones pendientes (comunes a todos los servicios)

No bloquean el uso en una red interna de pruebas, pero hay que resolverlas antes de exponer los servicios:

- **Sin límite de peticiones.**
- **`web` sin inicio de sesión**: quien llegue a `http://<host>:8003` puede consultar y modificar los datos, porque `web` añade las claves de escritura por él.
- **Sin TLS**: la `X-API-Key` viaja en claro si no hay un proxy con TLS delante.
- **`/docs` y `/openapi.json` públicos.**
- **Lectura abierta de datos personales**: `customers` y los datos de destino de `orders` exponen nombres, direcciones y teléfonos.
- **Sin credencial entre servicios**: `orders` consulta a `customers` y `catalog` sin autenticarse.
