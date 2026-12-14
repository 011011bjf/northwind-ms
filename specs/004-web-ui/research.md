# Research: Interfaz web sencilla (CRUD)

No quedan `NEEDS CLARIFICATION`. Se reutilizan las convenciones de los otros servicios
(configuración por entorno, imagen fijada por digest, archivos de bloqueo con hashes, `ruff`,
cobertura mínima del 80 %, cliente HTTP sin redirecciones ni proxies del entorno).

## 1. Por qué `web` no puede ser solo un archivo HTML

- **Decision**: `web` es un servidor delgado que sirve la página estática y reenvía las llamadas a los servicios.
- **Rationale**: una página estática que llamara directamente a los servicios chocaría con dos hechos comprobados: (1) ninguno de los tres admite llamadas desde otro origen (sin CORS: una petición `OPTIONS` con `Origin` recibe 405 y ninguna respuesta lleva cabeceras `Access-Control-*`), y están en tres puertos distintos; (2) `POST` y `PATCH` exigen la cabecera `X-API-Key`, y sin login esa clave tendría que ir en el HTML o en el JavaScript, visible para cualquiera. Servir la página desde el mismo origen que el reenvío resuelve ambas cosas **sin tocar los servicios**, que es la restricción del proyecto.
- **Alternatives**: añadir CORS a los tres servicios (descartado: pide cambiar los servicios y la clave seguiría en la página); abrir el HTML con `file://` (el origen es `null` y se bloquea igual); un proxy inverso genérico como nginx (otra tecnología y otro tipo de pruebas fuera del stack Python; el reenvío aquí es una docena de reglas).

## 2. El reenvío (`proxy.py`)

- **Decision**: rutas `/api/<servicio>/<ruta>` con `<servicio>` en `catalog`, `customers` y `orders`. Solo se reenvía una **lista cerrada de 19 operaciones** (método y patrón de ruta, con identificadores validados): consultar, crear y editar los recursos que usa la interfaz; cualquier otra combinación recibe 404 o 405 con el sobre de error de los servicios, sin llegar a ellos. Reglas:
  - Métodos: `GET`, `POST` y `PATCH`. Sin `DELETE` ni `PUT` (los servicios no los ofrecen).
  - Cabeceras de la petición que se reenvían: `Content-Type`, `If-Match` y `Accept`. Todo lo demás se descarta, incluido cualquier `X-API-Key`, `Cookie` o `Authorization` que llegue del navegador.
  - En `POST` y `PATCH`, `web` añade la clave de escritura **del servicio de destino** (`CATALOG_WRITE_API_KEY`, `CUSTOMERS_WRITE_API_KEY`, `ORDERS_WRITE_API_KEY`: cada servicio define la suya y pueden diferir). Las lecturas no llevan clave.
  - Las escrituras exigen `Content-Type: application/json` (si no, 415) y un cuerpo de hasta 256 KB (si no, 413). Si la petición trae `Origin` y no coincide con el `Host` de `web`, 403.
  - Cabeceras de la respuesta que se devuelven: `Content-Type`, `ETag`, `Location` y `Retry-After`; además `Cache-Control: no-store`. El estado y el cuerpo se devuelven tal cual (incluidos los errores 404, 409, 412, 422 y 428 de los servicios).
  - Plazo `UPSTREAM_TIMEOUT_SECONDS` (5 s por defecto), sin reintentos, sin redirecciones, sin proxies del entorno. Si el servicio no responde (conexión, plazo agotado), la respuesta es 503 con `{"error": {"code": "service_unavailable", "message": "El servicio de <nombre> no responde. Inténtelo de nuevo en unos segundos."}}` y `Retry-After: 5`. Un 401 de un servicio (clave de `web` mal configurada) se convierte en 502 con un mensaje genérico, sin mencionar la clave.
  - Los registros contienen método, ruta, estado y duración; nunca cuerpos, cabeceras ni claves.
- **Rationale**: una lista cerrada impide que `web` sea un proxy abierto que cualquiera use para llegar a rutas no previstas (por ejemplo, `/docs` de un servicio o sus `/health`); descartar cabeceras impide que el navegador inyecte una clave propia o que una cookie viaje a los servicios; exigir JSON y comprobar el `Origin` frena el envío de peticiones desde otros sitios sin necesidad de sesiones ni tokens.

## 3. La página: JavaScript sin dependencias ni compilación

- **Decision**: una sola página (`index.html`) con módulos ES nativos (`<script type="module">`), navegación por el fragmento de la dirección (`#/products`, `#/products/3`, `#/products/3/edit`, …) y una vista por recurso. El DOM se construye con `createElement` y `textContent`; **nunca** `innerHTML` con datos recibidos (FR-013, SC-008): como cualquiera puede escribir datos, un nombre con etiquetas no debe ejecutarse. Sin estilos ni scripts en línea ni recursos externos, lo que permite una `Content-Security-Policy` estricta (`default-src 'self'`; `script-src 'self'`; `style-src 'self'`; `connect-src 'self'`; `frame-ancestors 'none'`; `base-uri 'none'`; `form-action 'self'`), además de `X-Content-Type-Options: nosniff` y `Referrer-Policy: same-origin`.
- **Rationale**: es lo más simple que cumple la constitución (sin framework ni compilación) y deja una superficie pequeña. Los módulos nativos se sirven tal cual desde `web`.
- **Alternatives**: plantillas Jinja2 y HTMX (descartadas: más piezas para un CRUD sencillo); un framework de JavaScript (prohibido sin enmienda).

## 4. Formularios, validación y concurrencia

- **Decision**: un constructor de formularios (`forms.js`) crea cada formulario a partir de una descripción de sus campos con las restricciones HTML5 de [data-model.md](data-model.md) (`required`, `maxlength`, `min`, `max`, `step`, `pattern`), que son las mismas que aplican los servicios. Los errores `422` de un servicio se muestran junto al campo (`details[].field`), sin perder lo escrito; los textos genéricos que los servicios devuelven en inglés se muestran tal cual (spec, Assumptions). Un `409` (nombre de categoría o código de cliente repetido) se muestra en el campo. En la edición, la página guarda el `ETag` recibido al cargar el recurso y lo envía como `If-Match`; un `412` muestra «este dato cambió mientras lo editabas» con un botón para recargar el valor vigente, nunca reintenta solo. El código de un cliente existente se muestra sin posibilidad de edición.
- **Rationale**: aprovecha el control de versión y las validaciones que ya tienen los servicios sin duplicar lógica de negocio en `web`.

## 5. Relaciones y nombres

- **Decision**: al abrir una sección, la página carga las listas que necesita (hasta 20 páginas de 100 elementos por tipo) y las guarda en memoria **mientras la página está abierta**, con recarga tras crear o editar ese tipo de dato: clientes y productos para mostrar nombres en los pedidos, categorías y proveedores para los selectores del producto, productos activos para el selector del pedido. Los **precios nunca salen de estas listas**: al añadir una línea a un pedido se consulta ese producto en ese momento (`GET /api/catalog/products/{id}`), que da el precio y el estado vigentes. Si una lista no se puede cargar, se muestran los códigos con «nombre no disponible».
- **Rationale**: los servicios no tienen consulta por lote, así que evitar una llamada por fila exige cargar listas; con 91 clientes y 77 productos son una o dos llamadas por tipo.
- **Limitación**: más de 2 000 elementos de un tipo no se cargarían completos.

## 6. Crear un pedido

- **Decision**: el pedido en preparación vive solo en la página (cliente, líneas, cantidades, descuentos, destino). Al añadir una línea se consulta el producto y se rechaza si está descontinuado o ya está en el pedido. El total mostrado antes de enviar es una **estimación** calculada con aritmética de enteros en céntimos y redondeo half-up (la misma fórmula que `orders`); al confirmar, el precio **lo fija `orders`** y la pantalla muestra el pedido tal como quedó, avisando si difiere. Mientras un envío está en curso, el botón queda deshabilitado y el estado de «enviando» impide un segundo envío. Si el envío falla (503, plazo agotado), el borrador se conserva y se puede reintentar.
- **Limitación**: `orders` no tiene idempotencia; recargar la página justo tras un envío correcto pierde el borrador y no reenvía nada, pero dos pestañas distintas pueden crear dos pedidos. Se acepta en una herramienta interna sin usuarios.
- **Alternatives**: un token de envío único en el servidor (estado y complejidad que el proyecto no necesita).

## 7. Postura de seguridad (decisión del proyecto)

- **Decision**: sin login, sesiones ni CSRF con tokens. Quien llegue a la dirección de `web` puede leer y escribir todo. Se mantienen las medidas baratas que sí tienen sentido: las claves no salen del servidor ni de los registros; lista cerrada de operaciones; descarte de cabeceras del navegador; escrituras solo en JSON y con comprobación de `Origin`; CSP estricta; datos mostrados como texto; límite de tamaño de cuerpo.
- **Riesgos aceptados**: sin TLS, todo viaja en claro; no hay auditoría de quién cambia qué; no hay límite de peticiones; cualquiera en la red puede modificar datos. Son decisiones pendientes comunes a los demás servicios y se asumen por tratarse de un CRUD interno de pruebas.

## 8. Pruebas

- **Decision**: (1) unitarias e integración del servidor con `TestClient` y servicios simulados (`httpx.MockTransport`): lista cerrada de operaciones, inyección de la clave correcta por servicio, descarte de cabeceras, JSON y `Origin`, errores 503 y 502, límite de tamaño, estáticos y cabeceras de seguridad, `/health`. (2) de contrato: las operaciones reenviadas existen en los `openapi.yaml` de los tres servicios (método y ruta) y las respuestas simuladas validan contra sus esquemas; las rutas de la app coinciden con `contracts/routes.yaml`. (3) de archivos estáticos: la página referencia archivos que existen, no hay scripts ni estilos en línea ni direcciones externas, ningún módulo usa `innerHTML`, y toda ruta `/api/…` que usa el JavaScript está en la lista permitida. (4) de ausencia de secretos: ninguna clave aparece en respuestas, archivos estáticos ni registros. (5) de punta a punta: `tools/e2e/run_e2e.py` arranca `web` como cuarto proceso y ejerce el reenvío con los servicios reales (lectura, creación, edición con `If-Match`, caída de un servicio, claves ausentes en lo entregado). (6) el comportamiento visual (formularios, navegación, errores junto al campo) se valida con el quickstart.
- **Limitación honesta**: no se añade un navegador automatizado; la lógica de JavaScript (por ejemplo, la estimación del total) no tiene pruebas automáticas y se mantiene pequeña, con el resultado definitivo siempre calculado por `orders`.

## 9. Despliegue y herramientas

- **Decision**: imagen `python:3.12-slim` fijada por digest, dependencias desde `requirements.txt` con `--require-hashes`, usuario sin privilegios, `HEALTHCHECK` sobre `/health`, `docker run --env-file … -p 8003:8000`. `tools/update_locks.py` y el CI incorporan `web`; `tools/check_shared_modules.py` vigila el `Dockerfile` y el `.dockerignore` y excluye los módulos que `web` no tiene. `tools/smoke_deployed.py` gana una comprobación de `web` (solo lecturas). La guía `docs/despliegue.md` y los README se actualizan.

## 10. Riesgos y decisiones pendientes

- **TLS y autenticación**: sin ellos, no exponer `web` fuera de una red interna de confianza.
- **Una instancia o varias**: `web` no guarda estado, así que puede escalar sin problema; la única limitación (envío doble de pedidos desde dos pestañas) está en `orders`.
- **Sin borrado**: un CRUD completo exigiría `DELETE` en los servicios, fuera del alcance.
- **JavaScript sin pruebas automáticas**: asumido y acotado (apartado 8).
