# Data Model: Pedidos

Esquema PostgreSQL: `orders`. Dos tablas; la única clave foránea es de las líneas a su pedido,
dentro del mismo esquema. `customer_id` y `product_id` referencian datos de otros servicios y por
eso se guardan como valores, sin clave foránea (Principio II). Los números de pedido de Northwind
se conservan.

## orders

| Campo | Tipo | Reglas |
|-------|------|--------|
| order_id | integer, PK, secuencia | generado al crear; la secuencia continúa tras el máximo cargado (11 077) |
| customer_id | varchar(5) | obligatorio; cinco caracteres alfanuméricos en mayúsculas; el cliente debe existir al crear (consulta a `customers`); sin clave foránea. Restricción de base de datos: `^[A-Z0-9]{5}$` |
| order_date | date | obligatorio; al crear, el día actual en la zona horaria del negocio (`BUSINESS_TIMEZONE`) |
| required_date | date | opcional; no anterior a `order_date` (CHECK) |
| shipped_date | date | opcional; vacía en pedidos nuevos; no anterior a `order_date` (CHECK); solo los pedidos cargados la tienen |
| freight | numeric(10,2) | obligatorio, entre 0 y 99 999 999,99, por defecto 0 |
| ship_name | varchar(40) | opcional |
| ship_address | varchar(60) | opcional |
| ship_city | varchar(15) | opcional |
| ship_region | varchar(15) | opcional |
| ship_postal_code | varchar(10) | opcional |
| ship_country | varchar(15) | opcional |

## order_lines

| Campo | Tipo | Reglas |
|-------|------|--------|
| order_id | integer, FK → orders | parte de la clave primaria |
| product_id | smallint | parte de la clave primaria (un producto una sola vez por pedido); entre 1 y 32 767 (CHECK `> 0`; el máximo lo impone el tipo); el producto debe existir y no estar descontinuado al crear (consulta a `catalog`); sin clave foránea |
| unit_price | numeric(10,2) | obligatorio, entre 0 y 99 999 999,99; copiado del precio vigente en `catalog` al crear; nunca lo envía quien crea el pedido |
| quantity | smallint | obligatorio, entre 1 y 32 767 (CHECK `> 0`) |
| discount | numeric(3,2) | obligatorio, entre 0 y 1 (CHECK), por defecto 0 |

Reglas comunes a los textos del destino:

- Se recortan los espacios de los extremos.
- Un texto opcional vacío o solo con espacios se guarda como `NULL`.
- Un texto que supere su longitud máxima se rechaza (422) antes de llegar a la base de datos.
- Los importes y el descuento con más de dos decimales se rechazan (422); no se redondean en silencio.
- Los campos `employee_id` y `ship_via` de Northwind no se incluyen (spec, Assumptions).

## Valores calculados (no se guardan)

- **Importe de línea** = `round(unit_price × quantity × (1 − discount), 2)`, redondeo half-up.
- **Total del pedido** = suma de los importes de línea. `total_amount` y `line_count` se calculan en cada consulta, en el listado y en el detalle, con la misma fórmula.

## Índices

- Clave primaria de `orders` y clave primaria compuesta `(order_id, product_id)` de `order_lines`.
- `ix_orders_customer_id` y `ix_orders_order_date` para los filtros de FR-001.

## Orden y paginación

- Los listados se devuelven ordenados por `order_id` ascendente, para que la paginación con `limit`/`offset` sea estable.
- Las líneas de un pedido se devuelven ordenadas por `product_id` ascendente.
- Los valores fuera de rango (números de pedido, cantidades, descuentos) se rechazan con 422 antes de llegar a la base de datos; un número de pedido mayor que el máximo representable se trata como inexistente (404).

## Transiciones y reglas de ciclo de vida

- Un pedido nace completo: cabecera y todas sus líneas se guardan en una sola transacción; no existen pedidos sin líneas ni líneas sin pedido (SC-006).
- No hay modificación ni borrado (spec, Assumptions): lo guardado es un registro histórico, con el precio con el que se vendió (FR-009).
- La carga inicial inserta pedidos y líneas históricos sin consultar a otros servicios y sin aplicar la regla de productos descontinuados.
