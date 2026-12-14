# Data Model: Clientes

Esquema PostgreSQL: `customers`. Una sola tabla; no hay claves foráneas ni referencias a otros
esquemas. Los códigos conservan los valores de Northwind.

## customers

| Campo | Tipo | Reglas |
|-------|------|--------|
| customer_id | varchar(5), PK | obligatorio, asignado por quien crea el cliente; cinco caracteres alfanuméricos, se normaliza a mayúsculas; inmutable. Restricción de base de datos: `^[A-Z0-9]{5}$` |
| company_name | varchar(40) | obligatorio, recortado, no vacío |
| contact_name | varchar(30) | opcional |
| contact_title | varchar(30) | opcional |
| address | varchar(60) | opcional |
| city | varchar(15) | opcional |
| region | varchar(15) | opcional |
| postal_code | varchar(10) | opcional |
| country | varchar(15) | opcional |
| phone | varchar(24) | opcional |
| version | integer | obligatorio, inicia en 1, +1 en cada actualización |

Reglas comunes a los textos:

- Se recortan los espacios de los extremos.
- Un texto opcional vacío o solo con espacios se guarda como `NULL`.
- `company_name` vacío o solo con espacios se rechaza (422).
- Un texto que supere su longitud máxima se rechaza (422) antes de llegar a la base de datos.
- El campo `fax` de Northwind no se incluye (spec, Assumptions).

## Índices

- Clave primaria sobre `customer_id` (cubre el detalle y el orden de los listados).
- Restricciones CHECK: `customer_id ~ '^[A-Z0-9]{5}$'` y `company_name <> ''` (la validación de la API ya recorta y rechaza el vacío; el CHECK es la última defensa).
- Índices funcionales `lower(country)` y `lower(city)` para los filtros de FR-001.
- La búsqueda parcial por `company_name` (`ILIKE`) recorre la tabla; con 91 filas no necesita índice.

## Orden de los listados

- Todos los listados se devuelven ordenados por `customer_id` ascendente, para que la paginación con `limit`/`offset` sea estable.

## Transiciones y reglas de ciclo de vida

- No hay borrado (spec, Assumptions).
- Alta: el código no debe existir; si existe, 409 sin modificar el cliente anterior (FR-004). La unicidad la garantiza la clave primaria.
- Actualización: solo con la versión vigente (`If-Match`); si coincide, `version` aumenta en 1; si no, 412 sin cambios. `customer_id` no puede enviarse (422).
- Otros servicios no leen esta tabla: consultan `GET /customers/{customer_id}` (FR-012).
