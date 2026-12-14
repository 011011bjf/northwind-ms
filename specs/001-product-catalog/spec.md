# Feature Specification: Catálogo de productos

**Feature Branch**: `001-product-catalog`

**Created**: 2026-12-13

**Status**: Draft

**Input**: User description: "Catálogo de productos: listar, consultar, crear y actualizar productos, categorías y proveedores de Northwind"

## Clarifications

### Session 2026-12-13

- Q: ¿Cómo debe identificar el servicio `catalog` a quien intenta crear o actualizar datos? → A: Clave de escritura compartida enviada por cabecera `X-API-Key` y leída de una variable de entorno; la lectura queda abierta. (Reemplaza la respuesta inicial "sin autenticación": la entrada de `/speckit-plan` pidió la clave.)

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Consultar el catálogo (Priority: P1)

Un usuario del negocio explora el catálogo de Northwind: lista productos, filtra por categoría o proveedor y abre el detalle de un producto para ver su información completa (nombre, categoría, proveedor, precio unitario, unidades en stock, estado de descontinuado).

**Why this priority**: Es la función de lectura base que consumen los demás servicios y usuarios; entrega valor por sí sola.

**Independent Test**: Con datos de Northwind cargados, listar productos, filtrar por categoría y consultar un producto por identificador devuelve la información esperada.

**Acceptance Scenarios**:

1. **Given** un catálogo con productos, **When** el usuario solicita el listado, **Then** recibe los productos de forma paginada con sus datos principales.
2. **Given** productos de varias categorías, **When** filtra por una categoría o proveedor, **Then** solo ve los productos que corresponden.
3. **Given** un producto existente, **When** consulta su detalle, **Then** ve su información completa incluyendo categoría y proveedor.
4. **Given** un identificador inexistente, **When** lo consulta, **Then** recibe un mensaje claro de que no existe.

---

### User Story 2 - Gestionar productos (Priority: P2)

Un usuario crea nuevos productos y actualiza los existentes (precio, stock, descontinuado, categoría, proveedor).

**Why this priority**: Mantener el catálogo al día es el segundo valor principal tras poder consultarlo.

**Independent Test**: Crear un producto con categoría y proveedor válidos y luego actualizar su precio; ambas operaciones se reflejan en la consulta posterior.

**Acceptance Scenarios**:

1. **Given** una categoría y un proveedor existentes, **When** se crea un producto con datos válidos, **Then** el producto queda disponible en el catálogo.
2. **Given** un producto existente, **When** se actualiza su precio o stock, **Then** la consulta posterior muestra los nuevos valores.
3. **Given** datos inválidos (nombre vacío, precio negativo, categoría o proveedor inexistente), **When** se intenta crear o actualizar, **Then** se rechaza con un mensaje que indica cada error.

---

### User Story 3 - Gestionar categorías (Priority: P3)

Un usuario lista, consulta, crea y actualiza categorías (nombre y descripción).

**Why this priority**: Las categorías cambian con menor frecuencia y son prerrequisito de la clasificación de productos.

**Independent Test**: Crear una categoría, modificarla y verificar que aparece actualizada en el listado.

**Acceptance Scenarios**:

1. **Given** el catálogo, **When** el usuario lista categorías, **Then** ve todas con su nombre y descripción.
2. **Given** datos válidos, **When** crea o actualiza una categoría, **Then** el cambio se refleja al consultarla.
3. **Given** un nombre de categoría ya existente, **When** intenta crear otra igual, **Then** se rechaza indicando el duplicado.

---

### User Story 4 - Gestionar proveedores (Priority: P3)

Un usuario lista, consulta, crea y actualiza proveedores (nombre de la empresa, contacto, dirección, país, teléfono).

**Why this priority**: Completa el mantenimiento del catálogo; cambia con poca frecuencia.

**Independent Test**: Crear un proveedor, actualizar su contacto y verificar el cambio en su detalle.

**Acceptance Scenarios**:

1. **Given** el catálogo, **When** el usuario lista proveedores, **Then** ve todos con sus datos de contacto principales.
2. **Given** datos válidos, **When** crea o actualiza un proveedor, **Then** el cambio se refleja al consultarlo.
3. **Given** un proveedor con productos asociados, **When** consulta su detalle, **Then** puede ver o filtrar los productos que suministra.

---

### Edge Cases

- Listado vacío o página fuera de rango: devuelve una lista vacía, no un error.
- Producto que referencia una categoría o proveedor inexistente: se rechaza.
- Escritura sin clave o con clave inválida: se rechaza sin modificar datos (FR-010).
- Actualizaciones concurrentes sobre el mismo recurso: la segunda se rechaza por conflicto de versión (FR-011) y el solicitante debe volver a consultar antes de reintentar.
- Precio o stock negativos, o nombre vacío o excesivamente largo: se rechazan.
- Producto descontinuado: sigue siendo consultable pero queda identificado como descontinuado.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: El sistema MUST permitir listar productos con paginación y filtrar por categoría, proveedor y estado de descontinuado.
- **FR-002**: El sistema MUST permitir consultar un producto por identificador, incluyendo su categoría y proveedor.
- **FR-003**: El sistema MUST permitir crear productos validando datos obligatorios, precio y stock no negativos, y existencia de categoría y proveedor.
- **FR-004**: El sistema MUST permitir actualizar los datos de un producto, con las mismas validaciones que la creación.
- **FR-005**: El sistema MUST permitir listar, consultar, crear y actualizar categorías, con nombre único.
- **FR-006**: El sistema MUST permitir listar, consultar, crear y actualizar proveedores.
- **FR-007**: El sistema MUST devolver mensajes de error claros ante recursos inexistentes o datos inválidos.
- **FR-008**: El sistema MUST mantener la integridad entre productos, categorías y proveedores.
- **FR-009**: El sistema MUST ofrecer un conjunto inicial de datos de catálogo equivalente al dataset Northwind.
- **FR-010**: Las operaciones de creación y actualización MUST exigir una clave de acceso de escritura, entregada por el solicitante y configurada fuera del código del servicio; sin clave o con una clave inválida se rechazan con un mensaje claro. Las operaciones de lectura MUST estar disponibles sin clave.
- **FR-011**: Para evitar que se pierdan cambios por actualizaciones concurrentes, cada producto, categoría y proveedor MUST exponer un indicador de versión al consultarse; una actualización MUST indicar la versión que se modificó y, si el recurso cambió mientras tanto, MUST rechazarse con un mensaje que indique el conflicto, sin sobrescribir el cambio ajeno.

### Key Entities

- **Producto**: artículo vendible; nombre, categoría, proveedor, cantidad por unidad, precio unitario, unidades en stock, unidades en pedido, nivel de reposición y estado de descontinuado.
- **Categoría**: agrupación de productos; nombre único y descripción.
- **Proveedor**: empresa que suministra productos; nombre de la empresa, contacto, dirección, país y teléfono. Un proveedor suministra varios productos.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Un usuario encuentra y abre el detalle de un producto en menos de 30 segundos.
- **SC-002**: El 95 % de las consultas de listado y detalle responden en menos de 1 segundo con el catálogo de Northwind completo.
- **SC-003**: El 100 % de los productos, categorías y proveedores del dataset Northwind están disponibles en el catálogo.
- **SC-004**: El 100 % de los intentos de crear o actualizar con datos inválidos se rechazan con un mensaje que identifica el problema.
- **SC-005**: Un usuario crea un producto nuevo en menos de 2 minutos.

## Assumptions

- Los consumidores principales son usuarios internos del negocio y otros servicios del sistema (por ejemplo, pedidos).
- El borrado de productos, categorías y proveedores queda fuera de alcance; un producto se retira marcándolo como descontinuado.
- Es un proyecto de prueba: no hay gestión de usuarios ni roles; la escritura se protege con una única clave compartida (FR-010). Un esquema de autenticación por usuario queda para una funcionalidad futura.
- El catálogo es propietario de los datos de productos, categorías y proveedores; otros servicios los obtienen por los mecanismos de comunicación del proyecto, no accediendo a sus datos directamente.
- Las imágenes de categorías (presentes en Northwind) quedan fuera de alcance.
- La carga inicial parte del dataset Northwind estándar.
