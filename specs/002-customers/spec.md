# Feature Specification: Clientes

**Feature Branch**: `002-customers`

**Created**: 2026-12-14

**Status**: Draft

**Input**: User description: "Clientes: listar, consultar, crear y actualizar clientes de Northwind"

## Clarifications

### Session 2026-12-14

- Q: ¿La lectura de clientes (listado y detalle) debe exigir credencial? → A: No, lectura abierta como en `catalog`; solo la escritura exige la clave.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Consultar clientes (Priority: P1)

Un usuario del negocio explora la cartera de clientes de Northwind: lista los clientes, filtra por país o ciudad, busca por nombre de empresa y abre el detalle de un cliente para ver sus datos de contacto (empresa, persona de contacto y cargo, dirección, ciudad, región, código postal, país y teléfono).

**Why this priority**: Es la función de lectura base; otros servicios (por ejemplo, pedidos) necesitan saber que un cliente existe y quién es. Entrega valor por sí sola.

**Independent Test**: Con los clientes de Northwind cargados, listar, filtrar por país y consultar un cliente por su código devuelve la información esperada.

**Acceptance Scenarios**:

1. **Given** una cartera con clientes, **When** el usuario solicita el listado, **Then** recibe los clientes de forma paginada, en orden estable por código, con sus datos principales.
2. **Given** clientes de varios países, **When** filtra por país o ciudad, **Then** solo ve los clientes que coinciden.
3. **Given** un cliente existente, **When** busca parte de su nombre de empresa, **Then** el cliente aparece en los resultados sin distinguir mayúsculas de minúsculas.
4. **Given** un cliente existente, **When** consulta su detalle por código, **Then** ve todos sus datos de contacto.
5. **Given** un código inexistente, **When** lo consulta, **Then** recibe un mensaje claro de que el cliente no existe.

---

### User Story 2 - Registrar clientes (Priority: P2)

Un usuario autorizado da de alta un cliente nuevo indicando su código (cinco caracteres alfanuméricos, como en Northwind, por ejemplo `ALFKI`), el nombre de la empresa y, opcionalmente, el resto de los datos de contacto.

**Why this priority**: Sin altas, la cartera no puede crecer; depende de que la consulta ya exista para verificar el resultado.

**Independent Test**: Crear un cliente con código y empresa válidos y consultarlo después; aparece con los datos enviados.

**Acceptance Scenarios**:

1. **Given** un código libre y una empresa, **When** un usuario autorizado crea el cliente, **Then** queda disponible en la consulta posterior con los mismos datos.
2. **Given** un código que ya pertenece a otro cliente, **When** se intenta crear, **Then** se rechaza indicando que el código ya existe y no se modifica el cliente anterior.
3. **Given** datos inválidos (código que no tiene cinco caracteres alfanuméricos, empresa vacía, texto que excede la longitud permitida), **When** se intenta crear, **Then** se rechaza con un mensaje que indica cada error.
4. **Given** una petición sin credencial de escritura válida, **When** se intenta crear, **Then** se rechaza y no se crea nada.

---

### User Story 3 - Actualizar clientes (Priority: P3)

Un usuario autorizado corrige o completa los datos de contacto de un cliente existente (persona de contacto, dirección, teléfono, etc.). El código del cliente no cambia nunca.

**Why this priority**: Mantener los datos al día es útil, pero la cartera ya es consultable y ampliable sin esta función.

**Independent Test**: Actualizar el teléfono de un cliente y verificar que la consulta posterior lo muestra; intentar la misma actualización con una versión desactualizada se rechaza.

**Acceptance Scenarios**:

1. **Given** un cliente existente, **When** un usuario autorizado actualiza algunos de sus datos, **Then** la consulta posterior muestra los nuevos valores y conserva el resto.
2. **Given** dos usuarios que partieron de la misma versión del cliente, **When** el segundo intenta guardar después de que el primero ya guardó, **Then** se rechaza al segundo indicando que sus datos están desactualizados, y el cambio del primero se conserva.
3. **Given** una actualización sin indicar sobre qué versión se basa, **When** se envía, **Then** se rechaza pidiendo esa información.
4. **Given** datos inválidos o una petición sin credencial de escritura válida, **When** se intenta actualizar, **Then** se rechaza sin modificar el cliente.
5. **Given** un código inexistente, **When** se intenta actualizar, **Then** recibe un mensaje claro de que el cliente no existe.

---

### Edge Cases

- Código de cliente con minúsculas (`alfki`): se normaliza a mayúsculas, de modo que `alfki` y `ALFKI` son el mismo cliente.
- Intento de cambiar el código de un cliente existente: se rechaza; el código es inmutable.
- Campos opcionales enviados vacíos o solo con espacios: se tratan como ausentes. En un alta el campo queda sin valor; en una actualización el valor existente se borra. Un campo que no se envía en la actualización no se toca.
- Paginación fuera de rango (tamaño de página cero, negativo o excesivo): se rechaza con un mensaje claro.
- Un filtro sin coincidencias devuelve una lista vacía, no un error.
- Base de datos o caché de listados no disponibles: sin base de datos el usuario recibe un mensaje de servicio no disponible y puede reintentar; sin caché los listados se siguen sirviendo, solo más lentos. En ningún caso se muestran trazas ni credenciales.
- Los clientes no se pueden eliminar en esta versión.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: El servicio MUST listar clientes de forma paginada, en orden estable por código, con filtros opcionales por país y por ciudad y búsqueda parcial por nombre de empresa sin distinguir mayúsculas.
- **FR-002**: El servicio MUST devolver el detalle completo de un cliente a partir de su código, o un mensaje claro si no existe.
- **FR-003**: El servicio MUST permitir crear un cliente con código de cinco caracteres alfanuméricos y nombre de empresa obligatorios, y datos de contacto opcionales, normalizando el código a mayúsculas.
- **FR-004**: El servicio MUST rechazar la creación de un cliente cuyo código ya exista, sin modificar el existente.
- **FR-005**: El servicio MUST permitir actualizar parcialmente los datos de un cliente existente, sin permitir cambiar su código.
- **FR-006**: El servicio MUST validar los datos de entrada (longitudes máximas de cada campo, obligatoriedad y formato del código) y responder con un mensaje por cada campo inválido.
- **FR-007**: El servicio MUST proteger la creación y la actualización con una clave de escritura configurada fuera del código; sin clave válida MUST rechazar la operación sin efectos.
- **FR-008**: El servicio MUST evitar que una actualización sobrescriba cambios hechos por otro usuario: cada cliente tiene una versión que aumenta con cada cambio, y una actualización solo se acepta si indica la versión vigente.
- **FR-009**: El servicio MUST mantener los listados consistentes tras un cambio: lo creado o actualizado debe verse en el listado de inmediato o, como máximo, en pocos segundos.
- **FR-010**: El servicio MUST responder con un mensaje claro y sin detalles internos cuando la base de datos no esté disponible, y MUST seguir funcionando cuando la caché de listados falle.
- **FR-011**: El servicio MUST ofrecer una comprobación de estado para operación y una carga inicial de los 91 clientes de Northwind, repetible sin duplicar datos.
- **FR-012**: El servicio MUST ser el único que accede a los datos de clientes; los demás servicios los consultan a través de sus operaciones públicas, nunca leyendo sus tablas.
- **FR-013**: El servicio MUST permitir el listado y la consulta de clientes sin credencial, igual que `catalog`; solo la creación y la actualización exigen la clave de escritura (FR-007).

### Key Entities *(include if feature involves data)*

- **Cliente**: empresa a la que Northwind vende. Se identifica por un código de cinco caracteres alfanuméricos que asigna quien lo crea y que nunca cambia. Tiene nombre de empresa (obligatorio) y datos de contacto opcionales: persona de contacto, cargo, dirección, ciudad, región, código postal, país y teléfono. Lleva una versión que aumenta con cada cambio.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Un usuario encuentra un cliente concreto (por código, país o parte del nombre) y ve su ficha completa en menos de 30 segundos.
- **SC-002**: El 95 % de las consultas de listado y de detalle responden en menos de 1 segundo con la cartera completa cargada.
- **SC-003**: Tras la carga inicial, los 91 clientes de Northwind están disponibles y repetir la carga no crea duplicados.
- **SC-004**: El 100 % de las altas y actualizaciones con datos inválidos se rechazan con un mensaje que identifica cada campo erróneo, sin alterar los datos existentes.
- **SC-005**: Ninguna actualización concurrente sobrescribe silenciosamente un cambio ajeno: de dos guardados partiendo de la misma versión, exactamente uno se acepta.
- **SC-006**: Si la base de datos deja de estar disponible, el 100 % de las peticiones reciben una respuesta de servicio no disponible en menos de 5 segundos y el servicio se recupera solo al volver la base de datos.

## Assumptions

- Es un servicio independiente (`customers`) con su propio esquema y usuario de base de datos; no lee tablas de `catalog` ni de `orders` (constitución, Principios I y II).
- Alcance: solo la tabla de clientes de Northwind. Quedan fuera empleados, pedidos, transportistas y el borrado de clientes.
- Se descarta el campo de fax de Northwind por obsoleto, igual que se descartaron imágenes, fax y página web en `catalog`.
- La escritura se protege con una única clave compartida y el control de concurrencia usa versión, igual que en `catalog`, para mantener un comportamiento uniforme entre servicios. No hay roles ni usuarios individuales.
- Paginación, formato de errores, comportamiento ante caída de base de datos o caché y comprobaciones de estado siguen las mismas convenciones que `catalog`.
- Los datos iniciales proceden del archivo `northwind.sql` (no se versiona): solo se extraen las sentencias de inserción de clientes y nunca se ejecuta el archivo completo.
- La lectura abierta incluye datos de contacto de personas; se acepta porque el servicio se despliega en la red interna y el proyecto es de prueba. Si el servicio se expone fuera de esa red, hay que revisar esta decisión.
- Los pedidos (`orders`) validarán la existencia de un cliente consultando este servicio por su código.
