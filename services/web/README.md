# web

Interfaz de los servicios de Northwind: **cuatro páginas** (Catálogo, Clientes, Pedidos y Configuración) para consultar y mantener los datos de `catalog`, `customers` y `orders`. Es una herramienta **interna de pruebas**: no tiene inicio de sesión, y quien llegue a su dirección puede consultar y modificar los datos.

| | |
|---|---|
| Puerto publicado | `8003` (el contenedor escucha en el 8000) |
| Base de datos | ninguna: `web` no guarda datos ni accede a PostgreSQL ni a Redis |
| Depende de | [`catalog`](../catalog), [`customers`](../customers) y [`orders`](../orders), solo por REST |
| Documentación de diseño | [`specs/004-web-ui`](../../specs/004-web-ui) |
| Contrato de rutas | [`specs/004-web-ui/contracts/routes.yaml`](../../specs/004-web-ui/contracts/routes.yaml) |

## Cómo funciona

El navegador no puede llamar a los servicios (están en otros orígenes y sus escrituras exigen una clave que no debe viajar al navegador). Por eso `web` sirve las páginas y **reenvía** las llamadas: `/api/<servicio>/<ruta>` llega a la misma ruta del servicio. Las claves de escritura viven solo en el entorno de `web`, que las añade al reenviar un `POST` o un `PATCH`; las cabeceras `X-API-Key`, `Cookie` y `Authorization` del navegador se descartan.

| Página | Ruta | Qué hace |
|---|---|---|
| Catálogo | `/catalog` | Productos (filtros por categoría, proveedor y estado, con el nombre de su categoría y proveedor), categorías y proveedores: consultar, crear y editar. Un producto se retira marcándolo como descontinuado |
| Clientes | `/customers` | Búsqueda por empresa, país y ciudad; detalle; crear y editar (el código no se puede cambiar) |
| Pedidos | `/orders` | Listado con filtros por cliente y fechas; detalle con el nombre de la empresa y de cada producto; creación de pedidos de 1 a 100 líneas con el precio vigente y un total estimado |
| Configuración | `/config` | Estado de los tres servicios (en funcionamiento, listo, tiempo de respuesta, dirección pública) y preferencias del navegador (tamaño de página, formato de fecha, tema) |

`/` redirige a `/catalog`. `GET /health` es el liveness de `web` y **no** consulta a los servicios.

### Operaciones reenviadas

Solo las 19 de [`contracts/routes.yaml`](../../specs/004-web-ui/contracts/routes.yaml); cualquier otra recibe 404 (ruta) o 405 (método) sin llegar al servicio. No hay `DELETE`, no se editan pedidos y los `/health` de los servicios no se reenvían (los usa solo el diagnóstico).

- Las escrituras exigen `Content-Type: application/json` (415 si no) y un cuerpo de hasta `MAX_BODY_BYTES` (413).
- Se reenvían `Accept`, `Content-Type` e `If-Match`; de la respuesta se devuelven `Content-Type`, `ETag` y `Location` (reescrita a `/api/<servicio>/…`), siempre con `Cache-Control: no-store`.
- Los errores de los servicios (404, 409, 412, 422…) llegan tal cual. Si un servicio no responde, o responde algo que no es JSON, la respuesta es `503 service_unavailable` con el nombre del servicio y **sin su dirección**.
- Las escrituras **no se reintentan** nunca.

`GET /api/diagnostics` consulta en paralelo `/health` y `/health/ready` de cada servicio (con el tiempo máximo configurado) y devuelve `{services: [{name, public_url, live, ready, latency_ms, checks}]}`. Un servicio caído no afecta a los demás.

## Configuración

Todo por variables de entorno (ver [`.env.example`](.env.example)); `web` no arranca si falta una obligatoria.

| Variable | Obligatoria | Qué es |
|---|---|---|
| `CATALOG_BASE_URL`, `CUSTOMERS_BASE_URL`, `ORDERS_BASE_URL` | sí | Direcciones internas de los servicios. En un contenedor no pueden ser `localhost` |
| `CATALOG_WRITE_API_KEY`, `CUSTOMERS_WRITE_API_KEY`, `ORDERS_WRITE_API_KEY` | sí | La `WRITE_API_KEY` de cada servicio. Nunca llegan al navegador ni a los registros |
| `CATALOG_PUBLIC_URL`, `CUSTOMERS_PUBLIC_URL`, `ORDERS_PUBLIC_URL` | no | Dirección que muestra Configuración; si falta, «no configurada» (así la dirección interna no se filtra) |
| `UPSTREAM_TIMEOUT_SECONDS` | no (2) | Tiempo máximo por llamada a un servicio |
| `MAX_BODY_BYTES` | no (262144) | Tamaño máximo del cuerpo de una escritura |

## Ejecución

```bash
pip install -e ".[dev]"
uvicorn app.main:create_app --factory --port 8003
```

Docker (después de `catalog`, `customers` y `orders`): `docker build --build-arg GIT_SHA=$(git rev-parse --short HEAD) -t web:latest services/web` y `docker run -d --name web --env-file <env-web> -p 8003:8000 web:latest`. Guía completa en [`docs/despliegue.md`](../../docs/despliegue.md).

La imagen parte de `python:3.12-slim` **fijada por digest**, instala las dependencias solo desde `requirements.txt` (`pip --require-hashes`), corre con un usuario sin privilegios (uid 10001) y su `HEALTHCHECK` consulta `/health`. A diferencia de los otros tres servicios, **no lleva migraciones ni necesita PostgreSQL ni Redis**, así que no hay paso de migración al desplegarla.

### Despliegue actual

Desplegada en `http://192.168.254.50:8003` desde la revisión `fe96c60`, con su archivo de entorno solo en el host (permisos 600, nunca en git). Comprobación de humo con los cuatro servicios: 37 de 37; consultas por `web` con p95 de 44 ms (umbral 2 s). Es el primer despliegue de `web`, así que todavía no hay una versión anterior a la que volver; la etiqueta `web:previous` empezará a servir en el siguiente (ver «Volver atrás» en la guía de despliegue).

## Pruebas

```bash
pytest                      # servidor, contratos y comprobaciones de los archivos entregados (cobertura ≥ 80 %)
node --test tests/js/       # lógica de JavaScript (formatos, preferencias, formularios, pedido, nombres); sin dependencias
ruff check .
python tests/performance/check_latency.py --base-url http://<host>:8003   # SC-002 y SC-009, solo lecturas
```

- `tests/contract`: cada operación reenviada existe en el `openapi.yaml` del servicio (specs 001–003) y los cuerpos de ejemplo validan contra sus esquemas.
- `tests/static`: en lo que se entrega al navegador no hay `innerHTML` ni equivalentes, scripts o estilos en línea, recursos externos ni claves.
- La prueba de punta a punta `python tools/e2e/run_e2e.py` levanta también `web` contra los tres servicios reales.

## Seguridad y riesgos aceptados

- Los datos de los servicios se muestran **siempre como texto** (`textContent`) y la política `Content-Security-Policy` solo admite scripts y estilos propios.
- No hay inicio de sesión ni límite de peticiones: es una herramienta interna sobre una red de confianza.
- Los pedidos no tienen clave de idempotencia: si se agota el tiempo **después** de que `orders` creó el pedido, la página lo avisa y pide comprobar el listado antes de reenviar. El botón de envío se deshabilita mientras hay un envío en curso.
- Revisión de seguridad (sin hallazgos críticos ni altos): se corrigieron el registro de direcciones internas por `httpx` y las cabeceras de las respuestas 500. Quedan como riesgos bajos aceptados: no hay tope de tamaño para la respuesta de un servicio ni tiempo límite propio para leer el cuerpo de una petición lenta, y la consulta (`?…`) se reenvía sin validar (cada servicio valida la suya).
- Las preferencias se guardan en `localStorage` del navegador y no se comparten.
