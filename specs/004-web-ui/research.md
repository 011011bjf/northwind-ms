# Research: Interfaz web de los servicios Northwind

Decisiones de la Fase 0. No quedan puntos «NEEDS CLARIFICATION».

## 1. Un servidor delgado que reenvía, no CORS ni llamadas directas
- **Decision**: `web` sirve las páginas y reenvía `/api/<servicio>/<ruta>` a la misma ruta del servicio.
- **Rationale**: los servicios no admiten otros orígenes y sus escrituras exigen `X-API-Key`, que no puede viajar al navegador (Principio IV). Reenviar resuelve ambas cosas sin tocar los servicios (FR-016).
- **Alternatives**: abrir CORS en los servicios (los modifica y deja la clave en el navegador); una pasarela externa (otro componente que desplegar).

## 2. Lista cerrada de operaciones
- **Decision**: una tabla `(servicio, método, patrón de ruta)` con patrones estrictos (`{id}` solo dígitos; `{customer_id}` 5 alfanuméricos). Ruta no listada → 404; método no listado en una ruta conocida → 405; ninguna llega al servicio. `/health` y `/health/ready` de los servicios **no** se reenvían: los usa solo el diagnóstico propio.
- **Rationale**: FR-015. Una lista cerrada es más fácil de revisar y de probar que una lista de bloqueo.
- **Alternatives**: reenviar todo salvo lo peligroso (frágil: un `DELETE` nuevo en un servicio quedaría expuesto).

## 3. Cabeceras
- **Decision**: al servicio solo se envían `Accept`, `Content-Type` (escrituras, obligatorio `application/json`, si no 415) e `If-Match`. Se descartan `X-API-Key`, `Cookie`, `Authorization` y el resto. La clave del servicio se añade solo en POST y PATCH. De la respuesta se devuelven `Content-Type`, `ETag` y `Cache-Control: no-store`; `Location` se reescribe a `/api/<servicio>/…`.
- **Rationale**: FR-014; `If-Match`/`ETag` son el mecanismo de concurrencia de los servicios (FR-010 del spec).

## 4. Claves y configuración
- **Decision**: variables obligatorias `CATALOG_BASE_URL`, `CUSTOMERS_BASE_URL`, `ORDERS_BASE_URL`, `CATALOG_WRITE_API_KEY`, `CUSTOMERS_WRITE_API_KEY`, `ORDERS_WRITE_API_KEY` (`SecretStr`); opcionales `UPSTREAM_TIMEOUT_SECONDS` (2 por defecto), `MAX_BODY_BYTES` (262144) y `<SERVICIO>_PUBLIC_URL` (dirección que se muestra en Configuración).
- **Rationale**: una clave por servicio, porque cada servicio tiene la suya; `web` falla al arrancar si falta alguna (Principio III). Con `<SERVICIO>_PUBLIC_URL` ausente, Configuración muestra «no configurada»: así la dirección interna nunca se filtra por defecto.
- **Alternatives**: una sola clave compartida (obliga a que los tres servicios compartan secreto).

## 5. Diagnóstico
- **Decision**: `GET /api/diagnostics` llama en paralelo a `/health` y `/health/ready` de cada servicio con el tiempo máximo configurado y devuelve, por servicio, `name`, `public_url`, `live`, `ready`, `latency_ms` y `checks` (los campos `database` y `cache` que informa `ready`). Un fallo de un servicio no afecta a los demás; el peor caso total es el tiempo máximo (2 s), por debajo de los 5 s de SC-006/SC-009.
- **Rationale**: FR-012. La respuesta no incluye la URL interna ni el detalle de errores.
- **Alternatives**: que el navegador consulte cada servicio (imposible por origen).

## 6. Sin límite de tasa ni autenticación
- **Decision**: no se añade limitación de tasa ni login; sí un tope de tamaño de cuerpo, tiempo máximo por llamada y no reintentar escrituras.
- **Rationale**: es una herramienta interna de pruebas sobre red de confianza (Assumptions del spec). Se documenta como riesgo aceptado.

## 7. Páginas estáticas y seguridad del navegador
- **Decision**: cuatro HTML en `static/pages/` servidos en `/catalog`, `/customers`, `/orders` y `/config` (`/` redirige a `/catalog`); módulos ES por página y módulos comunes. Todo texto de los servicios entra por `textContent` (un `el()` común); nunca `innerHTML`. Cabeceras: `Content-Security-Policy: default-src 'self'; script-src 'self'; style-src 'self'; frame-ancestors 'none'`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`. Ningún script ni estilo en línea (el tema se aplica con un `theme.js` externo cargado en `<head>`).
- **Rationale**: FR-017, SC-008; la CSP es la segunda barrera si algún día se cuela un `innerHTML`. Un test sobre los archivos entregados prohíbe `innerHTML`, `outerHTML`, `insertAdjacentHTML`, `eval`, scripts en línea y URL `http(s)://` externas.
- **Alternatives**: plantillas en servidor con autoescape (más lógica en `web`, contradice «página estática»); un framework de JS (prohibido por la constitución).

## 8. Resolución de nombres en el navegador
- **Decision**: el detalle de producto ya trae categoría y proveedor (`ProductDetail`). Para pedidos, la página pide el cliente (`GET /customers/{id}`) y los productos distintos de las líneas (`GET /products/{id}`), con un máximo de 6 llamadas simultáneas y una caché en memoria por carga de página. En el listado de pedidos se resuelven solo los clientes distintos de la página. Si una consulta falla, se muestra el código en su lugar (edge case del spec).
- **Rationale**: no se puede ampliar `orders` (FR-016). Un pedido tiene como mucho 100 líneas, y el tamaño de página máximo es 100.
- **Alternatives**: `GET /products?limit=100` paginando todo el catálogo (77 productos hoy, pero crece sin cota); agregar en `web` (lógica de dominio en `web`, contra el Principio I).

## 9. Concurrencia optimista
- **Decision**: al abrir un formulario de edición se guarda el `ETag` de la respuesta de detalle; el `PATCH` lo envía en `If-Match`. Un 412 (`version_mismatch`) muestra «el dato cambió», conserva lo escrito y ofrece recargar.
- **Rationale**: es lo que ya implementan los servicios; FR-010 y SC-007.

## 10. Pedidos: envío único y fallo ambiguo
- **Decision**: la página guarda un indicador «envío en curso» y deshabilita el botón; no hay clave de idempotencia en `orders`, así que `web` no reintenta nunca un POST. Un 503 de `orders` por una dependencia caída garantiza que no se creó nada; si la respuesta no llega (corte o tiempo agotado en `web`), el mensaje pide comprobar el listado antes de reenviar.
- **Rationale**: FR-008; evita duplicados sin cambiar `orders`. Riesgo residual documentado: tiempo agotado tras haber creado el pedido.

## 11. Total estimado
- **Decision**: la página multiplica precio vigente × cantidad × (1 − descuento) con aritmética en céntimos (enteros) y lo marca «estimado»; el total definitivo es el que devuelve `orders` (que fija el precio en el servidor).
- **Rationale**: FR-008; evita errores de coma flotante; la fuente de verdad es el servicio.

## 12. Preferencias
- **Decision**: clave `northwind.prefs` en `localStorage` con `{pageSize, dateFormat, theme}`. Valores permitidos: tamaño 10, 20, 50 o 100 (por defecto 20); formato `dd/mm/aaaa`, `aaaa-mm-dd` o `largo` (por defecto `dd/mm/aaaa`); tema `claro` u `oscuro` (por defecto `claro`). Se validan al leer; un valor inválido, o `localStorage` no disponible, usa el predeterminado. Un evento `storage` aplica el cambio en otras pestañas abiertas.
- **Rationale**: FR-013, SC-010. El tope 100 coincide con el máximo de `limit` de los servicios.

## 13. Pruebas
- **Decision**: pytest para el servidor (cobertura mínima 80 %); `node --test` (integrado, sin dependencias) para la lógica pura de JavaScript; contratos contra `specs/001-…/contracts/openapi.yaml`, `002-…` y `003-…` (cada operación de la lista cerrada existe y su cuerpo de ejemplo valida); prueba de punta a punta que levanta los tres servicios reales y `web` (`tools/e2e`).
- **Rationale**: Principio V y la convención del repositorio. Un navegador automatizado (Playwright) añadiría una dependencia pesada; la lógica de UI se mantiene en módulos puros para poder probarla sin navegador, y el recorrido de pantallas se valida con los pasos manuales de `quickstart.md`.
- **Alternatives**: Playwright en CI (más fiel, pero dependencias de navegador y mantenimiento desproporcionados para una herramienta interna).

## 14. Despliegue
- **Decision**: misma imagen base fijada por digest, usuario sin privilegios, `HEALTHCHECK` sobre `/health`, publicado en 8003. `web` se despliega el último (depende de los tres en tiempo de uso, pero arranca sin ellos: su `/health` no los consulta).
