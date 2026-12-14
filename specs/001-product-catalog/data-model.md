# Data Model: Catálogo de productos

Esquema PostgreSQL: `catalog`. Las claves foráneas son solo entre tablas de este esquema.
Los identificadores conservan los valores de Northwind.

## categories

| Campo | Tipo | Reglas |
|-------|------|--------|
| category_id | smallint, PK, secuencia | generado al crear |
| category_name | varchar(15) | obligatorio, único, sin espacios en los extremos |
| description | text | opcional |
| version | integer | obligatorio, inicia en 1, +1 en cada actualización |

## suppliers

| Campo | Tipo | Reglas |
|-------|------|--------|
| supplier_id | smallint, PK, secuencia | generado al crear |
| company_name | varchar(40) | obligatorio |
| contact_name | varchar(30) | opcional |
| contact_title | varchar(30) | opcional |
| address | varchar(60) | opcional |
| city | varchar(15) | opcional |
| region | varchar(15) | opcional |
| postal_code | varchar(10) | opcional |
| country | varchar(15) | opcional |
| phone | varchar(24) | opcional |
| version | integer | obligatorio, inicia en 1, +1 en cada actualización |

## products

| Campo | Tipo | Reglas |
|-------|------|--------|
| product_id | smallint, PK, secuencia | generado al crear |
| product_name | varchar(40) | obligatorio, no vacío |
| supplier_id | smallint, FK → suppliers | obligatorio, entre 1 y 32 767, debe existir |
| category_id | smallint, FK → categories | obligatorio, entre 1 y 32 767, debe existir |
| quantity_per_unit | varchar(20) | opcional |
| unit_price | numeric(10,2) | entre 0 y 99 999 999,99, por defecto 0 |
| units_in_stock | smallint | entre 0 y 32 767, por defecto 0 |
| units_on_order | smallint | entre 0 y 32 767, por defecto 0 |
| reorder_level | smallint | entre 0 y 32 767, por defecto 0 |
| discontinued | boolean | por defecto false |
| version | integer | obligatorio, inicia en 1, +1 en cada actualización |

## Relaciones

- Una categoría tiene muchos productos; un producto pertenece a una categoría.
- Un proveedor suministra muchos productos; un producto tiene un proveedor.
- Índices en `products(category_id)`, `products(supplier_id)` y `products(discontinued)` para los filtros de FR-001.

## Orden de los listados

- Todos los listados se devuelven ordenados por su identificador ascendente, para que la paginación con `limit`/`offset` sea estable.
- Valores fuera de los rangos de arriba se rechazan con 422 antes de llegar a la base de datos.

## Transiciones y reglas de ciclo de vida

- No hay borrado (spec, Assumptions): un producto se retira con `discontinued = true`; sigue siendo consultable.
- Actualización: solo con la versión vigente (`If-Match`); si coincide, `version` aumenta en 1; si no, se rechaza sin cambios.
- Las claves foráneas impiden referenciar categorías o proveedores inexistentes (FR-003, FR-008).
- El nombre de categoría duplicado se rechaza con 409 (escenario 3 de la historia 3).
