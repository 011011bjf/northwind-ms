# Feature Specification: Interfaz web sencilla (CRUD)

**Feature Branch**: `004-web`

**Created**: 2026-12-14

**Status**: Draft

**Input**: User description: "Un CRUD sencillo sobre las tres tablas principales (productos, clientes y pedidos) y sus relaciones, cada una servida por su servicio, consumido desde una página HTML estática, sin login ni registro y sin añadir nada a los servicios."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Consultar productos, clientes y pedidos (Priority: P1)

Una persona abre la página y consulta los datos: los productos (con su categoría y su proveedor), las categorías y proveedores, los clientes (con búsqueda) y los pedidos (con sus líneas y su total). En el detalle de un pedido ve el nombre de la empresa cliente y el de cada producto, no solo los códigos. No hace falta iniciar sesión.

**Why this priority**: Es la base de todo y entrega valor por sí sola como panel de lectura.

**Independent Test**: Abrir la página, recorrer cada sección, filtrar, abrir un detalle y comprobar que los datos coinciden con los de los servicios.

**Acceptance Scenarios**:

1. **Given** la página abierta, **When** entra en «Productos», **Then** ve el listado paginado y puede filtrar por categoría, proveedor y estado (activo o descontinuado).
2. **Given** un producto, **When** abre su detalle, **Then** ve sus datos con el nombre de su categoría y de su proveedor.
3. **Given** la sección «Clientes», **When** busca por nombre de empresa, país o ciudad, **Then** ve solo los que coinciden.
4. **Given** la sección «Pedidos», **When** filtra por cliente o por fechas, **Then** ve los pedidos que coinciden con el nombre de la empresa.
5. **Given** un pedido, **When** abre su detalle, **Then** ve la empresa, el destino, cada línea con el nombre del producto, precio, cantidad, descuento e importe, y el total.
6. **Given** que un servicio no responde, **When** abre una sección que lo necesita, **Then** ve un mensaje claro con la opción de reintentar y el resto de las secciones siguen funcionando.
7. **Given** una lista vacía o un identificador inexistente, **When** los consulta, **Then** ve un mensaje claro, no una pantalla en blanco ni un error técnico.

---

### User Story 2 - Crear y editar productos, categorías, proveedores y clientes (Priority: P2)

Una persona da de alta y edita productos, categorías, proveedores y clientes desde formularios sencillos. Los productos se vinculan a una categoría y a un proveedor elegidos de una lista. Un producto se retira marcándolo como descontinuado.

**Why this priority**: Es el mantenimiento de los datos maestros que el CRUD pide.

**Independent Test**: Crear una categoría, un proveedor y un producto que los use, editar su precio y ver el cambio; crear un cliente y editar su teléfono.

**Acceptance Scenarios**:

1. **Given** el formulario de producto, **When** lo completa con datos válidos y elige categoría y proveedor, **Then** el producto queda creado y aparece en el listado.
2. **Given** un producto o un cliente existente, **When** edita sus datos, **Then** el detalle muestra los valores nuevos.
3. **Given** datos inválidos, **When** intenta guardar, **Then** ve el error junto al campo y no pierde lo escrito.
4. **Given** un nombre de categoría o un código de cliente que ya existe, **When** intenta crearlo, **Then** se le avisa de que está repetido.
5. **Given** dos personas editando el mismo dato, **When** la segunda guarda después de que la primera ya lo hizo, **Then** se le avisa de que el dato cambió y no se pisa el cambio ajeno.
6. **Given** un cliente existente, **When** lo edita, **Then** el código aparece sin posibilidad de cambiarlo.

---

### User Story 3 - Crear pedidos (Priority: P3)

Una persona registra un pedido: elige el cliente, añade una o más líneas eligiendo productos activos con su cantidad y un descuento opcional, ve el precio vigente de cada producto y un total estimado, y confirma. El pedido creado se le muestra enseguida.

**Why this priority**: Completa el CRUD de la tercera tabla principal; depende de poder consultar clientes y productos.

**Independent Test**: Crear un pedido de varias líneas y comprobar que aparece en el listado con sus líneas y su total.

**Acceptance Scenarios**:

1. **Given** el formulario de pedido, **When** elige un cliente y añade tres productos, **Then** ve el precio vigente de cada uno y un total estimado antes de enviar.
2. **Given** un pedido completo, **When** lo confirma, **Then** se crea y se le muestra con su número, sus líneas y el total definitivo.
3. **Given** un producto descontinuado, **When** intenta añadirlo, **Then** no puede elegirlo.
4. **Given** datos inválidos (sin líneas, cantidad cero, descuento fuera de rango), **When** intenta enviar, **Then** ve cada error junto a su campo o línea y conserva lo escrito.
5. **Given** que el servicio de pedidos o alguno que valida no responde, **When** lo envía, **Then** ve un mensaje claro, no se crea nada y puede reintentar sin volver a escribir el pedido.
6. **Given** que pulsa el botón de enviar varias veces, **When** el envío está en curso, **Then** el botón queda deshabilitado y se crea un solo pedido.

---

### Edge Cases

- No existe la operación de borrar: los servicios no la ofrecen. Los productos se retiran marcándolos como descontinuados; los pedidos y los clientes no se eliminan; los pedidos tampoco se editan.
- Los datos que llegan de los servicios (nombres, direcciones, descripciones) se muestran siempre como texto, aunque contengan caracteres especiales o etiquetas.
- Listas muy largas: siempre paginadas.
- Si la página se abre desde otra dirección distinta a la de `web`, no funciona (los servicios no admiten llamadas desde otros orígenes); se usa siempre la dirección de `web`.
- Una petición con un formato que `web` no permite recibe un mensaje claro y no llega a los servicios.
- Importes y fechas con un formato uniforme y legible; textos con acentos bien mostrados.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: La interfaz MUST ser una página HTML estática, sin inicio de sesión ni registro, servida por `web`.
- **FR-002**: La interfaz MUST permitir consultar productos con filtros por categoría, proveedor y estado, paginados, y su detalle con el nombre de su categoría y de su proveedor.
- **FR-003**: La interfaz MUST permitir consultar categorías y proveedores, y clientes con búsqueda por nombre de empresa, país y ciudad, paginados.
- **FR-004**: La interfaz MUST permitir listar pedidos filtrando por cliente y por fechas y consultar un pedido con el nombre de la empresa, el nombre de cada producto, el importe de cada línea y el total.
- **FR-005**: La interfaz MUST permitir crear y editar productos, categorías, proveedores y clientes, con la categoría y el proveedor de un producto elegidos de una lista, y sin permitir cambiar el código de un cliente existente.
- **FR-006**: La interfaz MUST permitir crear pedidos con un cliente y de 1 a 100 líneas de productos activos, mostrando el precio vigente de cada producto y un total estimado antes de enviar, y MUST impedir los envíos repetidos mientras uno está en curso.
- **FR-007**: Ante datos inválidos, la interfaz MUST mostrar el error junto al campo o la línea que lo causa y MUST conservar lo escrito.
- **FR-008**: Ante un cambio concurrente del mismo dato, la interfaz MUST avisar de que el dato cambió y MUST NOT sobrescribir el cambio ajeno.
- **FR-009**: Cuando un servicio no responda, la interfaz MUST mostrar un mensaje claro con opción de reintentar y MUST mantener operativas las secciones que no dependen de él, sin mostrar detalles técnicos ni direcciones internas.
- **FR-010**: Las claves con las que se escribe en los servicios MUST NOT ser visibles para la persona usuaria ni enviarse al navegador, y MUST NOT aparecer en los registros.
- **FR-011**: `web` MUST reenviar a cada servicio solo las operaciones que la interfaz necesita (consultar, crear y editar sus recursos) y MUST rechazar cualquier otra.
- **FR-012**: La interfaz MUST NOT modificar ni ampliar los servicios `catalog`, `customers` y `orders`: solo usa sus operaciones públicas existentes.
- **FR-013**: Los datos recibidos de los servicios MUST mostrarse siempre como texto, nunca interpretados como código.
- **FR-014**: `web` MUST ofrecer una comprobación de estado para operación que no dependa de los servicios.
- **FR-015**: Todos los textos de la interfaz MUST estar en español, con importes y fechas en un formato uniforme.

### Key Entities *(include if feature involves data)*

- **Datos de Northwind**: productos, categorías, proveedores, clientes y pedidos con sus líneas. Los poseen sus servicios; la interfaz solo los muestra y los modifica a través de ellos.
- **Pedido en preparación**: el pedido que se está armando antes de enviarlo (cliente, líneas, cantidades, descuentos); existe solo en la página mientras la persona lo prepara.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Una persona llega a cualquier listado en menos de 10 segundos desde que abre la página.
- **SC-002**: El 95 % de las pantallas de consulta se muestran en menos de 2 segundos con el conjunto completo de datos y los servicios en buen estado.
- **SC-003**: Una persona crea un pedido de cinco líneas en menos de 2 minutos.
- **SC-004**: El 100 % de los envíos inválidos muestra el error junto al campo o la línea responsable y conserva lo escrito.
- **SC-005**: Ninguna clave de escritura es visible en ninguna pantalla, respuesta o archivo entregado, comprobable inspeccionando todo lo que recibe el navegador.
- **SC-006**: Si un servicio deja de responder, el 100 % de las secciones que no dependen de él siguen funcionando y el mensaje de fallo aparece en menos de 5 segundos.
- **SC-007**: Una edición hecha sobre datos desactualizados nunca sobrescribe un cambio ajeno: en el 100 % de los casos se avisa.
- **SC-008**: Ningún dato de los servicios se interpreta como código al mostrarse, aunque contenga caracteres especiales.

## Assumptions

- Es una herramienta **interna de pruebas** sobre una red de confianza: **no hay login, registro, usuarios ni roles**, y quien llegue a la dirección de `web` puede consultar y modificar todos los datos. Se acepta por ser un CRUD sencillo; las medidas de seguridad son las mínimas razonables (las claves no salen del servidor, solo se reenvían las operaciones necesarias y los datos se muestran como texto).
- La página, por ser estática, no puede llamar directamente a los servicios (están en orígenes distintos y no admiten llamadas desde el navegador de otro origen) ni guardar con seguridad las claves de escritura. Por eso la sirve `web`, que además reenvía las llamadas a los tres servicios y añade las claves de escritura. Esto no requiere ningún cambio en los servicios.
- Alcance: lo que ofrecen los servicios hoy. Quedan fuera el borrado de cualquier dato, la edición y la cancelación de pedidos, el registro del envío, informes, exportaciones, varios idiomas y una versión para móvil.
- La contraseña de acceso no existe; si se expone fuera de una red interna habría que añadir autenticación y TLS, decisión pendiente común a todos los servicios y fuera de esta funcionalidad.
- Los mensajes de error que devuelven los servicios en inglés (los genéricos de validación) pueden mostrarse tal cual junto al campo; los textos propios de la interfaz están en español.
- La interfaz depende de que `catalog`, `customers` y `orders` estén desplegados; sus contratos, validaciones y control de concurrencia son los ya documentados en sus especificaciones.
- La comunicación y la protección de las claves se rigen por la constitución del proyecto (v1.1.0): `web` es un servicio sin datos propios que solo usa las operaciones públicas de los demás.
