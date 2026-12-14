# Data Model: Interfaz web sencilla (CRUD)

`web` **no persiste datos de dominio, no usa base de datos y no guarda estado** (Principio II,
FR-014 de la spec de arquitectura). Este documento recoge (1) la configuración del servidor y (2)
los formularios de la página, cuyas restricciones repiten las de los servicios para avisar antes de
enviar. La fuente de verdad de cada límite sigue siendo el servicio dueño del dato: lo que la página
acepte y el servicio rechace se muestra junto al campo, y un test de contrato detecta las derivas.

## 1. Configuración (`Settings`)

| Campo | Tipo | Reglas |
|-------|------|--------|
| catalog_base_url | URL http(s) | obligatoria; sin barra final |
| customers_base_url | URL http(s) | obligatoria; sin barra final |
| orders_base_url | URL http(s) | obligatoria; sin barra final |
| catalog_write_api_key | secreto | obligatoria, no vacía; solo se envía a `catalog`, solo en `POST` y `PATCH` |
| customers_write_api_key | secreto | obligatoria, no vacía; solo se envía a `customers` |
| orders_write_api_key | secreto | obligatoria, no vacía; solo se envía a `orders` |
| upstream_timeout_seconds | número | mayor que 0; por defecto 5; plazo de cada llamada a un servicio |

El servicio no arranca si falta una variable obligatoria o si una regla no se cumple. Las claves no
aparecen en `repr`, en los registros ni en ninguna respuesta.

## 2. Formularios de la página

Los textos se recortan; un texto opcional vacío se envía vacío (los servicios lo guardan sin valor).
En las ediciones, el formulario conserva el `ETag` del recurso para enviarlo como `If-Match`.

### ProductForm (catalog)

| Campo | Reglas |
|-------|--------|
| product_name | obligatorio, 1 a 40 caracteres |
| supplier_id | obligatorio; se elige de la lista de proveedores (1 a 32 767) |
| category_id | obligatorio; se elige de la lista de categorías (1 a 32 767) |
| quantity_per_unit | opcional, hasta 20 caracteres |
| unit_price | de 0 a 99 999 999,99, dos decimales; 0 por defecto |
| units_in_stock | de 0 a 32 767; 0 por defecto |
| units_on_order | de 0 a 32 767; 0 por defecto |
| reorder_level | de 0 a 32 767; 0 por defecto |
| discontinued | casilla; falso por defecto |

### CategoryForm (catalog)

| Campo | Reglas |
|-------|--------|
| category_name | obligatorio, 1 a 15 caracteres; único (un duplicado lo detecta el servicio, 409) |
| description | opcional |

### SupplierForm (catalog)

| Campo | Reglas |
|-------|--------|
| company_name | obligatorio, 1 a 40 caracteres |
| contact_name | opcional, hasta 30 |
| contact_title | opcional, hasta 30 |
| address | opcional, hasta 60 |
| city | opcional, hasta 15 |
| region | opcional, hasta 15 |
| postal_code | opcional, hasta 10 |
| country | opcional, hasta 15 |
| phone | opcional, hasta 24 |

### CustomerForm (customers)

| Campo | Reglas |
|-------|--------|
| customer_id | solo al crear: 5 caracteres alfanuméricos ASCII, el servicio lo guarda en mayúsculas; en edición se muestra y no se puede cambiar |
| company_name | obligatorio, 1 a 40 caracteres |
| contact_name | opcional, hasta 30 |
| contact_title | opcional, hasta 30 |
| address | opcional, hasta 60 |
| city | opcional, hasta 15 |
| region | opcional, hasta 15 |
| postal_code | opcional, hasta 10 |
| country | opcional, hasta 15 |
| phone | opcional, hasta 24 |

### OrderForm (orders; pedido en preparación, solo existe en la página)

| Campo | Reglas |
|-------|--------|
| customer_id | obligatorio; se elige de la lista de clientes (5 caracteres alfanuméricos ASCII) |
| lines | de 1 a 100 líneas; sin productos repetidos |
| lines[].product_id | de 1 a 32 767; producto activo que existe en el momento de añadirlo |
| lines[].quantity | entero de 1 a 32 767 |
| lines[].discount | de 0 a 1, como máximo dos decimales; 0 por defecto |
| required_date | opcional; no anterior a hoy |
| freight | de 0 a 99 999 999,99, dos decimales; 0 por defecto |
| ship_name | opcional, hasta 40 caracteres |
| ship_address | opcional, hasta 60 caracteres |
| ship_city | opcional, hasta 15 caracteres |
| ship_region | opcional, hasta 15 caracteres |
| ship_postal_code | opcional, hasta 10 caracteres |
| ship_country | opcional, hasta 15 caracteres |

## Reglas de ciclo de vida

- `web` no crea, modifica ni borra datos por sí mismo: cada alta o edición es una llamada reenviada al servicio dueño del dato. Si el servicio rechaza o no responde, no queda nada guardado y el formulario conserva lo escrito.
- No hay borrado desde la interfaz (los servicios no lo ofrecen): los productos se retiran marcándolos como descontinuados y los pedidos no se modifican.
- Todo el estado (listas cargadas, pedido en preparación) vive en la página y se pierde al recargarla; no hay nada que reconstruir en el servidor tras un reinicio.
