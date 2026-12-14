# Research: Pedidos

No quedan `NEEDS CLARIFICATION`. Las decisiones comunes con los otros servicios se reutilizan
(ver [catalog](../001-product-catalog/research.md) y [customers](../002-customers/research.md));
aquí se recogen las que cambian o son propias de este servicio.

## 1. Reutilizadas sin cambios

- **Acceso a datos**: SQLAlchemy 2 síncrono con psycopg 3; endpoints `def`.
- **Escritura (FR-010)**: `X-API-Key` contra `WRITE_API_KEY` con `hmac.compare_digest`; solo `POST`; 401 si falta o es inválida; el servicio no arranca sin la variable. Lectura abierta.
- **Fallos de infraestructura propios (FR-012, SC-008)**: PostgreSQL → `503 database_unavailable` con `Retry-After: 5` (`pool_pre_ping`, `DB_CONNECT_TIMEOUT_SECONDS` = 3); Redis con timeouts de 0,5 s y fallo en abierto; error inesperado → `500 internal_error` con identificador; `DataError` → 422; `/health` es liveness y `/health/ready` es readiness (PostgreSQL obligatorio, Redis informa `cache: degraded`).
- **Paginación y errores**: `limit` 1–100 (20 por defecto), `offset`; respuesta `{items, total, limit, offset}`; errores `{"error": {"code", "message", "details"}}`.
- **Esquema y permisos**: el administrador crea el esquema `orders` y el usuario `orders_svc` (`USAGE, CREATE` solo sobre ese esquema); Alembic crea las tablas y guarda `alembic_version` en el esquema.
- **Caché de listados (FR-013)**: solo `GET /orders`; clave `orders:list:orders:g<generación>:<hash>`, generación en `orders:gen:orders`, TTL 30 s; cada alta incrementa la generación; el detalle no se cachea.
- **No hay control de versión ni `ETag`**: los pedidos no se modifican (spec, Assumptions), así que no hay conflictos que detectar.

## 2. Estructura de datos: dos tablas y números de pedido enteros

- **Decision**: `orders` (cabecera) y `order_lines` (líneas, clave `(order_id, product_id)`), con una clave foránea de las líneas a su pedido dentro del mismo esquema. `customer_id` y `product_id` se guardan como valores, sin clave foránea (la constitución prohíbe claves entre esquemas). El número de pedido es `integer` con secuencia; tras la carga inicial la secuencia se reajusta al máximo (11 077), de modo que los pedidos nuevos empiezan en 11 078.
- **Rationale**: Northwind usa `smallint` (máximo 32 767); con 830 pedidos históricos y numeración desde 10 248 quedarían unos 21 000 pedidos nuevos antes de agotar el rango. `integer` elimina ese límite sin coste. La clave compuesta impide repetir un producto en un pedido (FR-007).
- **Alternatives**: `smallint` (límite artificial); una sola tabla con las líneas en JSON (impide consultar y restringir líneas).

## 3. Importes: dos decimales y redondeo único

- **Decision**: `unit_price`, `freight` y los importes en `numeric(10,2)`; `discount` en `numeric(3,2)` entre 0 y 1. El importe de línea es `round(unit_price × cantidad × (1 − descuento), 2)` con redondeo half-up y el total del pedido es la suma de los importes de línea ya redondeados. El cálculo vive en un solo módulo (`pricing.py`, `Decimal`) y en las consultas de listado se usa la misma fórmula en SQL (`round(numeric)` redondea half-up para positivos); un test comprueba que ambas dan el mismo total en todos los pedidos de prueba.
- **Verificado contra el archivo real**: los precios y descuentos de Northwind son `real` (p. ej. `0.150000006`, `9.80000019`), así que al cargar se redondean a dos decimales (`0.15`, `9.80`). Los descuentos reales son 0, 0,01, 0,02, 0,03, 0,04, 0,05, 0,06, 0,10, 0,15, 0,20 y 0,25; las cantidades van de 1 a 130; el flete, de 0,02 a 1 007,64.
- **Rationale**: evita errores de coma flotante y que listado y detalle muestren totales distintos.
- **Alternatives**: guardar el total en la cabecera (se desincroniza); `float` (errores acumulados).

## 4. Fechas

- **Decision**: `order_date` obligatoria; `required_date` y `shipped_date` opcionales. CHECK en base de datos: `required_date >= order_date` y `shipped_date >= order_date` cuando existen. La fecha de pedido al crear es el día actual en la zona horaria del negocio (`BUSINESS_TIMEZONE`, UTC por defecto; en este despliegue `America/Bogota`), de modo que `required_date` de «hoy» sigue siendo válida por la tarde-noche en zonas al oeste de UTC; el cuerpo de creación no admite `order_date` ni `shipped_date` (el formato de fecha es `YYYY-MM-DD`).
- **Verificado contra el archivo real**: las 830 filas tienen `order_date` y `required_date`; 21 no tienen `shipped_date`; ninguna fecha de envío ni requerida es anterior a la de pedido, así que los CHECK admiten todos los datos históricos.
- **Rationale**: simple y suficiente; no hay zona horaria por usuario, así que se usa una única zona del negocio configurable.

## 5. Destino de envío

- **Decision**: seis columnas de texto opcionales con las longitudes de Northwind: `ship_name` 40, `ship_address` 60, `ship_city` 15, `ship_region` 15, `ship_postal_code` 10, `ship_country` 15. Como en `customers`, un texto vacío o solo con espacios se guarda como `NULL`.
- **Verificado contra el archivo real**: 507 pedidos no tienen región y 19 no tienen código postal; las longitudes máximas observadas (46, 34, 15, 13, 9, 11) caben en esas columnas.
- **Sin destino en la petición**: el pedido se guarda sin destino; no se copia desde el cliente (spec: datos opcionales).

## 6. Validación contra `customers` y `catalog` (FR-004 a FR-006)

- **Decision**: al crear, primero se valida el cuerpo (Pydantic) y solo si es válido se llama a los otros servicios: `GET {CUSTOMERS_BASE_URL}/customers/{customer_id}` y, por cada producto distinto, `GET {CATALOG_BASE_URL}/products/{product_id}`. Las llamadas salen desde un pequeño `ThreadPoolExecutor` (máximo 10 hilos) y la fase entera tiene un único plazo total, `UPSTREAM_TIMEOUT_SECONDS`, contado desde que empieza. En cuanto una llamada falla o vence el plazo total, se abandonan las que no han empezado y se responde 503; no se espera a que acaben las demás. Así, con servicios sanos el tiempo es el de unas pocas tandas de llamadas rápidas, y con un servicio lento el 503 llega en poco más del plazo, aunque el pedido tenga 100 productos distintos (10 hilos × 10 tandas de 2 s habrían tardado 20 s). Las respuestas se interpretan así:
  - `200` del cliente → se usa el `customer_id` canónico de la respuesta.
  - `200` del producto → se toma `unit_price` y se rechaza si `discontinued` es verdadero (422 en `lines.<i>.product_id`).
  - `404` → 422 en el campo `customer_id` o `lines.<i>.product_id`.
  - Cualquier otra cosa (error de conexión, plazo agotado, 5xx, otro código, JSON inválido o sin los campos esperados) → `503 dependency_unavailable` con `Retry-After: 5` y un mensaje que nombra el servicio («clientes» o «catálogo») sin URL ni detalle interno.
- **Prioridad entre errores**: si falta cualquier validación por un fallo de servicio (clientes o catálogo), la respuesta es 503 aunque otra validación ya haya dado «no existe»; solo se devuelve 422 por cliente o producto inexistente o descontinuado cuando se pudo comprobar todo. Evita informar de un error de datos que podría ser incompleto y que el usuario corrija algo que quizá estaba bien.
- **Seguridad de las URL**: las bases vienen de la configuración; el identificador de cliente se normaliza y se valida con `^[A-Z0-9]{5}$` y los de producto son enteros 1–32 767 antes de insertarlos en la ruta, de modo que no se puede alterar la ruta de la petición. El cliente HTTP no sigue redirecciones ni lee variables de proxy del entorno.
- **Rationale**: el precio vigente no se puede cachear (FR-006), así que cada creación consulta; con 100 líneas como máximo y llamadas en paralelo cabe en SC-003. Validar primero el cuerpo evita llamadas inútiles ante datos inválidos.
- **Alternatives**: una llamada de listado a `catalog` con filtro por ids (no existe y obligaría a cambiar `catalog`); caché de precios (viola «precio vigente»); llamadas secuenciales (hasta 100 × latencia).

## 7. Plazos, reintentos y fallos en cascada (SC-007)

- **Decision**: `UPSTREAM_TIMEOUT_SECONDS` (2 por defecto, mayor que 0) como plazo de conexión y de lectura de cada llamada y también como plazo total de toda la fase de validación (no por llamada); sin reintentos automáticos. Un servicio caído devuelve un fallo inmediato (conexión rechazada) o, como máximo, al cabo del plazo; con el plazo total y el abandono de las llamadas pendientes la respuesta 503 llega en poco más de 2 s, por debajo de los 5 s exigidos, con cualquier número de líneas. Un registro de nivel WARNING deja constancia del servicio, del código o del tipo de error y del número de líneas, sin cuerpos ni cabeceras.
- **Rationale**: la creación es una operación que el usuario puede repetir; reintentar dentro del servicio alarga las peticiones y multiplica la carga sobre un servicio que ya falla. Las consultas no llaman a nadie, así que no se ven afectadas (FR-011).
- **Alternatives**: reintentos con espera (alargan el 503); circuit breaker (excesivo para este alcance); marcar la readiness como fallida cuando falle un servicio externo (reiniciaría o retiraría el servicio y rompería las lecturas, contra FR-011). `/health/ready` sigue comprobando solo PostgreSQL.

## 8. Pruebas del contrato con los servicios consumidos (Principio V)

- **Decision**: tres capas. (1) Unitarias del cliente con `httpx.MockTransport`: éxito, 404, 5xx, plazo agotado, conexión rechazada, JSON inválido y campos ausentes. (2) Tests de contrato que cargan `specs/001-product-catalog/contracts/openapi.yaml` y `specs/002-customers/contracts/openapi.yaml` y comprueban que los campos que `orders` lee (`unit_price`, `discontinued`, `customer_id`) están declarados con el tipo esperado en la respuesta 200 y que el 404 está declarado; además, las respuestas simuladas que usan los tests se validan contra esos esquemas, de modo que si un contrato cambia el test falla. (3) Los escenarios del quickstart ejercitan los servicios reales desplegados.
- **Hallazgo**: en el contrato de `catalog`, `unit_price` y `discontinued` están declarados pero no figuran como `required` en la respuesta de producto (el servicio siempre los devuelve). Por eso el cliente de `orders` trata su ausencia como fallo del servicio (503) y el test de contrato exige que estén declarados, no que sean obligatorios. Endurecer ese contrato queda como mejora opcional de `catalog`, fuera de esta feature.
- **Rationale**: detecta rupturas de contrato sin depender de que los otros servicios estén levantados durante la integración continua.

## 9. Carga inicial desde `northwind.sql` (FR-014)

- **Decision**: `python -m app.seed --file <ruta>` lee solo las sentencias `INSERT INTO orders VALUES (...);` (14 valores) y `INSERT INTO order_details VALUES (...);` (5 valores) y las inserta en el esquema `orders` en una sola transacción: primero los pedidos y luego las líneas, con `ON CONFLICT DO NOTHING`; después reajusta la secuencia del número de pedido al máximo. No consulta a otros servicios (los datos históricos incluyen productos hoy descontinuados). Ruta por argumento o `NORTHWIND_SQL_PATH`. Nunca se ejecuta el `.sql` completo.
- **Verificado contra el archivo real** (`C:\Users\program\Downloads\northwind.sql`): 830 pedidos, números 10 248 a 11 077, todos únicos y todos con cliente (89 clientes distintos); 2 155 líneas, 830 pedidos con líneas (de 1 a 25 por pedido), sin pares pedido–producto repetidos. Coincide con SC-004.
- **Conversiones**: se descartan `employee_id` y `ship_via`; `freight`, `unit_price` y `discount` pasan de `real` a dos decimales con redondeo half-up; las fechas se leen como `YYYY-MM-DD`. Las sentencias se insertan en bloques para no superar el límite de parámetros del controlador (unos 10 000 parámetros por bloque de líneas completo).
- **Alternatives**: cargar el `.sql` completo en `public` (viola el aislamiento y es destructivo: contiene `DROP TABLE`).

## 10. Despliegue y pruebas

- **Decision**: imagen `python:3.12-slim`, usuario no root, `uvicorn`; en 192.168.254.50 con `docker run --env-file` y puerto `8002:8000`. Como `orders` corre en un contenedor, las bases de `customers` y `catalog` no pueden ser `localhost`: se configuran con la dirección del host (`http://192.168.254.50:8001` y `:8000`) en el archivo de entorno del host, nunca en el código. Tests: unitarios, integración contra PostgreSQL de pruebas y `fakeredis`, y de contrato. El test de paridad compara operaciones, códigos de éxito y de error, y los límites de parámetros del contrato desde el primer día.
- **Seguridad pendiente de decisión**: sin límite de peticiones, `X-API-Key` en claro sin TLS delante y `/docs` público, igual que en los otros servicios; la lectura abierta expone datos de destino de personas (supuesto de la spec). `orders` además llama a servicios con lectura abierta; si se protegen las lecturas más adelante, habrá que añadir una credencial de servicio a servicio. Se decide junto con el resto, no por servicio.
