# Data Model: Interfaz web de los servicios Northwind

`web` no tiene base de datos ni esquema. Los datos de dominio los poseen sus servicios (ver
`specs/001-product-catalog/data-model.md`, `002-customers` y `003-orders`); aquí solo se describen
las estructuras propias de `web` y lo que la página guarda en el navegador.

## Configuración del servidor (`Settings`)

| Campo | Tipo | Obligatorio | Notas |
|---|---|---|---|
| `catalog_base_url`, `customers_base_url`, `orders_base_url` | URL http(s), sin barra final | sí | Direcciones internas; nunca se devuelven al navegador |
| `catalog_write_api_key`, `customers_write_api_key`, `orders_write_api_key` | `SecretStr`, no vacío | sí | Solo se envían al servicio correspondiente en POST y PATCH |
| `catalog_public_url`, `customers_public_url`, `orders_public_url` | URL | no | Dirección que muestra Configuración; ausente → «no configurada» |
| `upstream_timeout_seconds` | float > 0 | no (2) | Tope por llamada a un servicio |
| `max_body_bytes` | int > 0 | no (262144) | Tope del cuerpo de una escritura (413 si se excede) |

Validación: `web` no arranca si falta una variable obligatoria o una URL no es válida.

## Estado de servicio (respuesta de `/api/diagnostics`; no se guarda)

| Campo | Tipo | Significado |
|---|---|---|
| `name` | `catalog` \| `customers` \| `orders` | Servicio consultado |
| `public_url` | string \| null | Dirección pública configurada |
| `live` | bool | `GET /health` respondió 200 dentro del tiempo máximo |
| `ready` | bool | `GET /health/ready` respondió 200 |
| `latency_ms` | int \| null | Tiempo de `/health`; null si no respondió |
| `checks` | `{database?: string, cache?: string}` | Lo que informa `ready` (`ok`, `degraded`) |

Reglas: `ready` no puede ser `true` si `live` es `false`; un servicio caído devuelve `live=false`,
`ready=false`, `latency_ms=null` y no afecta a los otros.

## Preferencias (`localStorage`, clave `northwind.prefs`)

| Campo | Valores permitidos | Predeterminado |
|---|---|---|
| `pageSize` | 10, 20, 50, 100 | 20 |
| `dateFormat` | `dd/mm/aaaa`, `aaaa-mm-dd`, `largo` | `dd/mm/aaaa` |
| `theme` | `claro`, `oscuro` | `claro` |

Reglas: cada campo se valida por separado al leer; un campo inválido toma su predeterminado sin
descartar los demás; si `localStorage` no está disponible se usan los predeterminados y se avisa.

## Pedido en preparación (solo en memoria de la página)

| Campo | Regla |
|---|---|
| `customer_id` | Obligatorio; elegido de la lista de clientes |
| `lines[]` | De 1 a 100; sin productos repetidos; solo productos activos |
| `lines[].product_id` | Producto elegido; su precio vigente se muestra |
| `lines[].quantity` | Entero ≥ 1 |
| `lines[].discount` | Entre 0 y 1 (en la página, 0–100 %), opcional |
| campos de envío (`ship_*`, `required_date`, `freight`) | Opcionales, con los límites de longitud de `orders` |
| `submitting` | Indicador de envío en curso; mientras es verdadero el botón está deshabilitado |

Total estimado = Σ (precio × cantidad × (1 − descuento)), en céntimos enteros, solo orientativo.

## Estado de edición (solo en memoria de la página)

`{recurso, id, etag, valores}`: el `etag` es el de la última lectura; se envía como `If-Match`. Tras
un 412 se conserva `valores` y se ofrece recargar para obtener el `etag` nuevo.
