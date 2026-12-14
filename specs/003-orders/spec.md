# Feature Specification: Pedidos

**Feature Branch**: `003-orders`

**Created**: 2026-12-14

**Status**: Draft

**Input**: User description: "Pedidos: crear, consultar y listar pedidos de Northwind con sus líneas" (alcance propuesto en la conversación: validar cliente y productos con los otros servicios, copiar el precio vigente al crear, sin empleados ni transportistas)

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Consultar pedidos (Priority: P1)

Un usuario del negocio explora los pedidos de Northwind: lista los pedidos, filtra por cliente o por rango de fechas y abre el detalle de un pedido para ver su cabecera (cliente, fechas de pedido, requerida y de envío, flete y destino de envío) y todas sus líneas (producto, precio unitario, cantidad, descuento e importe de cada línea) junto con el total del pedido.

**Why this priority**: Es la función de lectura base; permite revisar el historial de ventas y entrega valor por sí sola con los datos cargados.

**Independent Test**: Con los pedidos de Northwind cargados, listar, filtrar por cliente y consultar un pedido por su número devuelve la cabecera, las líneas y el total esperados.

**Acceptance Scenarios**:

1. **Given** un historial de pedidos, **When** el usuario solicita el listado, **Then** recibe los pedidos de forma paginada, en orden estable por número, con los datos principales de cada uno.
2. **Given** pedidos de varios clientes, **When** filtra por un cliente, **Then** solo ve los pedidos de ese cliente.
3. **Given** pedidos de varias fechas, **When** filtra por un rango de fechas de pedido, **Then** solo ve los pedidos cuya fecha cae dentro del rango, extremos incluidos.
4. **Given** un pedido existente, **When** consulta su detalle, **Then** ve la cabecera, todas sus líneas con su importe y el total del pedido.
5. **Given** un número inexistente, **When** lo consulta, **Then** recibe un mensaje claro de que el pedido no existe.
6. **Given** que los servicios de clientes y de catálogo no están disponibles, **When** el usuario consulta o lista pedidos, **Then** la consulta funciona con normalidad.

---

### User Story 2 - Crear un pedido (Priority: P2)

Un usuario autorizado registra un pedido nuevo para un cliente existente, con una o más líneas de productos del catálogo. El precio de cada línea no lo escribe el usuario: se toma del precio vigente del producto en el momento de crear el pedido. Si algo no es válido, no se guarda nada.

**Why this priority**: Registrar ventas es el objetivo del servicio, pero depende de poder consultar lo ya registrado para comprobar el resultado.

**Independent Test**: Crear un pedido con un cliente y dos productos válidos y consultarlo después; aparece con sus líneas, los precios vigentes y el total correcto.

**Acceptance Scenarios**:

1. **Given** un cliente y productos existentes, **When** un usuario autorizado crea un pedido con sus líneas, **Then** el pedido queda disponible con un número nuevo, la fecha de hoy como fecha de pedido, el precio vigente de cada producto en sus líneas y el total calculado.
2. **Given** un pedido ya creado, **When** el precio de un producto cambia después en el catálogo, **Then** el pedido conserva el precio con el que se creó.
3. **Given** un cliente que no existe, **When** se intenta crear el pedido, **Then** se rechaza indicando el cliente erróneo y no se guarda nada.
4. **Given** un producto que no existe o está descontinuado en alguna línea, **When** se intenta crear el pedido, **Then** se rechaza indicando qué línea es errónea y no se guarda ni el pedido ni las demás líneas.
5. **Given** datos inválidos (pedido sin líneas, cantidad cero o negativa, descuento fuera de rango, producto repetido, fecha requerida anterior a la fecha de pedido, texto que excede la longitud permitida, precio enviado por el usuario), **When** se intenta crear, **Then** se rechaza con un mensaje por cada error y no se guarda nada.
6. **Given** una petición sin credencial de escritura válida, **When** se intenta crear, **Then** se rechaza y no se crea nada.
7. **Given** que el servicio de clientes o el de catálogo no responden, **When** se intenta crear un pedido, **Then** se rechaza con un mensaje claro de servicio no disponible, sin guardar nada, y se puede reintentar más tarde.

---

### Edge Cases

- Dos peticiones idénticas de creación producen dos pedidos distintos: no hay detección de duplicados en esta versión.
- Un pedido nunca queda a medias: o se guardan la cabecera y todas sus líneas, o no se guarda nada.
- El código de cliente se acepta en minúsculas o mayúsculas, como en el servicio de clientes.
- Un pedido nuevo no puede traer fecha de envío: un pedido recién creado no está enviado.
- Un producto descontinuado puede aparecer en pedidos históricos ya cargados, pero no se acepta en pedidos nuevos.
- Paginación fuera de rango (tamaño de página cero, negativo o excesivo) o fechas con formato inválido: se rechaza con un mensaje claro.
- Un filtro sin coincidencias devuelve una lista vacía, no un error.
- Los pedidos históricos cargados pueden tener fechas o destino vacíos; se muestran tal cual, sin inventar valores.
- Base de datos no disponible: mensaje de servicio no disponible y reintento posible, sin trazas ni credenciales; los listados siguen sirviéndose si solo falla la caché.
- Los pedidos no se pueden modificar ni eliminar en esta versión.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: El servicio MUST listar pedidos de forma paginada, en orden estable por número de pedido, con filtros opcionales por cliente y por rango de fechas de pedido (desde y hasta, ambos inclusive).
- **FR-002**: El servicio MUST devolver el detalle de un pedido a partir de su número: cabecera completa, todas sus líneas con producto, precio unitario, cantidad, descuento e importe de línea, y el total del pedido; o un mensaje claro si no existe.
- **FR-003**: El servicio MUST permitir crear un pedido indicando el cliente y una o más líneas (producto, cantidad y descuento opcional), con fecha requerida, flete y datos de destino opcionales. La fecha de pedido es la del día de la creación.
- **FR-004**: El servicio MUST comprobar que el cliente existe consultando al servicio de clientes, y rechazar el pedido indicando el campo erróneo si no existe.
- **FR-005**: El servicio MUST comprobar que cada producto existe y no está descontinuado consultando al servicio de catálogo, y rechazar el pedido indicando la línea errónea si no es así.
- **FR-006**: El servicio MUST tomar el precio unitario de cada línea del precio vigente del producto en el servicio de catálogo en el momento de crear el pedido, y MUST rechazar cualquier precio enviado por quien crea el pedido.
- **FR-007**: El servicio MUST validar los datos de entrada y responder con un mensaje por cada campo o línea inválidos: al menos una línea y como máximo 100; cantidad entera mayor que cero; descuento entre 0 y 1 (0 por defecto); un mismo producto no puede repetirse en un pedido; fecha requerida no anterior a la fecha de pedido; flete no negativo; importes y descuento con como máximo dos decimales (más se rechazan, no se redondean en silencio); longitudes máximas de los datos de destino; sin fecha de envío.
- **FR-008**: El servicio MUST guardar la cabecera y todas las líneas de un pedido de forma atómica: si algo falla, no queda nada guardado.
- **FR-009**: El servicio MUST conservar en cada pedido los precios y los datos con los que se creó: los cambios posteriores en clientes o en catálogo no alteran pedidos existentes.
- **FR-010**: El servicio MUST proteger la creación de pedidos con una clave de escritura configurada fuera del código; sin clave válida MUST rechazar la operación sin efectos. Las consultas no exigen credencial.
- **FR-011**: El servicio MUST seguir sirviendo las consultas y los listados aunque los servicios de clientes y de catálogo no estén disponibles, y MUST responder a la creación con un mensaje claro de servicio no disponible, sin guardar nada, cuando alguno de ellos no responda.
- **FR-012**: El servicio MUST responder con un mensaje claro y sin detalles internos cuando su base de datos no esté disponible, y MUST seguir funcionando cuando la caché de listados falle.
- **FR-013**: El servicio MUST mantener los listados consistentes tras un cambio: un pedido creado debe verse en el listado de inmediato o, como máximo, en pocos segundos.
- **FR-014**: El servicio MUST ofrecer una comprobación de estado para operación y una carga inicial de los 830 pedidos y 2 155 líneas de Northwind, repetible sin duplicar datos y sin consultar a otros servicios.
- **FR-015**: El servicio MUST ser el único que accede a los datos de pedidos; los demás servicios los consultan a través de sus operaciones públicas. A su vez, MUST obtener los datos de clientes y de productos únicamente a través de las operaciones públicas de esos servicios, nunca leyendo sus tablas.

### Key Entities *(include if feature involves data)*

- **Pedido**: venta registrada para un cliente. Se identifica por un número que asigna el servicio. Tiene el código del cliente, fecha de pedido, fecha requerida (opcional), fecha de envío (vacía en pedidos nuevos), flete y datos de destino opcionales (nombre, dirección, ciudad, región, código postal y país). Contiene una o más líneas.
- **Línea de pedido**: producto pedido dentro de un pedido. Tiene el producto, el precio unitario copiado en el momento de la creación, la cantidad y el descuento. Su importe es precio × cantidad × (1 − descuento). Un producto aparece como máximo una vez por pedido.
- **Total del pedido**: suma de los importes de sus líneas; se calcula al consultar, no se guarda.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Un usuario autorizado registra un pedido de cinco líneas en menos de un minuto y lo ve con su total correcto en la consulta posterior.
- **SC-002**: El 95 % de las consultas de listado y de detalle responde en menos de 1 segundo con el historial completo cargado.
- **SC-003**: El 95 % de las creaciones de pedido, incluida la validación con los otros servicios, responde en menos de 2 segundos.
- **SC-004**: Tras la carga inicial, los 830 pedidos y 2 155 líneas de Northwind están disponibles y repetir la carga no crea duplicados.
- **SC-005**: El 100 % de las creaciones con datos inválidos, cliente inexistente o producto inexistente o descontinuado se rechazan con un mensaje que identifica cada error, y no queda ningún dato guardado.
- **SC-006**: Ningún pedido queda guardado sin líneas ni con líneas incompletas, ni siquiera ante fallos durante la creación.
- **SC-007**: Si el servicio de clientes o el de catálogo dejan de responder, el 100 % de las consultas siguen funcionando y el 100 % de las creaciones reciben una respuesta de servicio no disponible en menos de 5 segundos.
- **SC-008**: Si la base de datos deja de estar disponible, el 100 % de las peticiones reciben una respuesta de servicio no disponible en menos de 5 segundos y el servicio se recupera solo al volver la base de datos.

## Assumptions

- Es un servicio independiente (`orders`) con su propio esquema y usuario de base de datos; no lee tablas de `catalog` ni de `customers` y se comunica con ellos solo por REST (constitución, Principios I y II).
- Alcance: solo pedidos y sus líneas. Quedan fuera empleados, transportistas, la modificación y la cancelación de pedidos, el registro del envío y el descuento de existencias en el catálogo.
- Los campos de empleado y de transportista de Northwind se descartan en la carga, porque ningún servicio del proyecto los gestiona. Los importes se guardan con dos decimales.
- La validación del cliente y de los productos usa los servicios ya desplegados, que tienen lectura abierta; no hay una credencial entre servicios.
- El precio de cada línea es el vigente al crear el pedido; no se admite negociar precios en esta versión.
- La escritura se protege con una única clave compartida, igual que en `catalog` y `customers`; no hay roles ni usuarios individuales.
- La lectura es abierta, como en `catalog` y `customers`, aunque los pedidos incluyen datos de destino de personas. Se acepta porque el proyecto se despliega en la red interna y es de prueba; hay que revisarlo junto con el resto de decisiones de seguridad si se expone fuera de esa red.
- Paginación, formato de errores, comportamiento ante caída de base de datos o caché y comprobaciones de estado siguen las mismas convenciones que `catalog` y `customers`.
- Los datos iniciales proceden del archivo `northwind.sql` (no se versiona): solo se extraen las sentencias de inserción de pedidos y de líneas, y nunca se ejecuta el archivo completo. La carga histórica no valida contra otros servicios, porque son datos ya existentes (incluyen productos hoy descontinuados).
- El número de pedido lo asigna el servicio; los pedidos nuevos continúan a partir del mayor número cargado.
