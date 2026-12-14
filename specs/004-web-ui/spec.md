# Feature Specification: Interfaz web de los servicios Northwind

**Feature Branch**: `004-web`

**Created**: 2026-12-14

**Status**: Draft

**Input**: User description: "Interfaz web para consultar y mantener los tres servicios (catalog, customers, orders), con cuatro páginas independientes —una por servicio más una de configuración— y navegación común. Sin login, sin modificar los servicios existentes, sin exponer claves de escritura al navegador."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Consultar catálogo, clientes y pedidos (Priority: P1)

Una persona abre la interfaz y, desde una barra de navegación común, entra en la página de Catálogo, de Clientes o de Pedidos para consultar los datos de cada servicio. Los listados son paginados y filtrables; los detalles muestran nombres legibles en lugar de solo códigos (la categoría y el proveedor de un producto; la empresa y los productos de un pedido). No hace falta iniciar sesión.

**Why this priority**: Es la base de todo y entrega valor por sí sola como panel de lectura de los tres servicios.

**Independent Test**: Abrir cada una de las tres páginas, filtrar, paginar, abrir un detalle y comprobar que los datos coinciden con los del servicio correspondiente.

**Acceptance Scenarios**:

1. **Given** la página de Catálogo, **When** consulta productos, **Then** ve un listado paginado filtrable por categoría, proveedor y estado (activo o descontinuado), y también puede consultar categorías y proveedores.
2. **Given** un producto, **When** abre su detalle, **Then** ve sus datos con el nombre de su categoría y de su proveedor.
3. **Given** la página de Clientes, **When** busca por nombre de empresa, país o ciudad, **Then** ve solo los clientes que coinciden y puede abrir el detalle de cada uno.
4. **Given** la página de Pedidos, **When** filtra por cliente o por rango de fechas, **Then** ve los pedidos que coinciden, identificados por el nombre de la empresa.
5. **Given** un pedido, **When** abre su detalle, **Then** ve la empresa, el destino, cada línea con el nombre del producto, precio, cantidad, descuento e importe, y el total.
6. **Given** una lista vacía o un identificador inexistente, **When** lo consulta, **Then** ve un mensaje claro, no una pantalla en blanco ni un error técnico.
7. **Given** cualquier página, **When** usa la navegación común, **Then** pasa a las otras tres páginas sin perder la coherencia visual.

---

### User Story 2 - Crear y editar datos maestros (Priority: P2)

Una persona da de alta y edita productos, categorías, proveedores y clientes desde formularios sencillos dentro de sus páginas. Los productos se vinculan a una categoría y a un proveedor elegidos de una lista; un producto se retira marcándolo como descontinuado. El código de un cliente existente no se puede cambiar.

**Why this priority**: Es el mantenimiento de los datos que el sistema posee; depende de poder consultarlos.

**Independent Test**: Crear una categoría, un proveedor y un producto que los use, editar su precio y ver el cambio; crear un cliente y editar su teléfono.

**Acceptance Scenarios**:

1. **Given** el formulario de producto, **When** lo completa con datos válidos y elige categoría y proveedor, **Then** el producto queda creado y aparece en el listado.
2. **Given** un producto, categoría, proveedor o cliente existente, **When** edita sus datos, **Then** el detalle muestra los valores nuevos.
3. **Given** un producto activo, **When** lo marca como descontinuado, **Then** deja de poder elegirse en pedidos nuevos pero sigue visible en el listado.
4. **Given** datos inválidos, **When** intenta guardar, **Then** ve el error junto al campo y no pierde lo escrito.
5. **Given** un nombre de categoría o un código de cliente que ya existe, **When** intenta crearlo, **Then** se le avisa de que está repetido.
6. **Given** dos personas editando el mismo dato, **When** la segunda guarda después de que la primera ya lo hizo, **Then** se le avisa de que el dato cambió y no se pisa el cambio ajeno.
7. **Given** un cliente existente, **When** abre su edición, **Then** el código aparece sin posibilidad de modificarlo.

---

### User Story 3 - Crear pedidos (Priority: P3)

Una persona registra un pedido: elige el cliente, añade de 1 a 100 líneas con productos activos, cantidad y descuento opcional, ve el precio vigente de cada producto y un total estimado, y confirma. El pedido creado se le muestra enseguida.

**Why this priority**: Completa el mantenimiento de la tercera tabla principal; depende de consultar clientes y productos.

**Independent Test**: Crear un pedido de varias líneas y comprobar que aparece en el listado con sus líneas y su total.

**Acceptance Scenarios**:

1. **Given** el formulario de pedido, **When** elige un cliente y añade tres productos, **Then** ve el precio vigente de cada uno y un total estimado antes de enviar.
2. **Given** un pedido completo, **When** lo confirma, **Then** se crea y se le muestra con su número, sus líneas y el total definitivo.
3. **Given** un producto descontinuado, **When** intenta añadirlo, **Then** no puede elegirlo.
4. **Given** datos inválidos (sin líneas, cantidad cero, descuento fuera de rango, más de 100 líneas), **When** intenta enviar, **Then** ve cada error junto a su campo o línea y conserva lo escrito.
5. **Given** que un servicio necesario para crear el pedido no responde, **When** lo envía, **Then** ve un mensaje claro, no se crea nada y puede reintentar sin volver a escribir el pedido.
6. **Given** que pulsa enviar varias veces, **When** el envío está en curso, **Then** el botón queda deshabilitado y se crea un solo pedido.

---

### User Story 4 - Diagnóstico y preferencias en Configuración (Priority: P4)

En la página de Configuración, una persona ve el estado de cada servicio (en funcionamiento y listo para atender, o con fallo), su tiempo de respuesta y su dirección pública, y puede ajustar sus preferencias personales: tamaño de página de los listados, formato de fecha y tema (claro u oscuro). Las preferencias se recuerdan en ese navegador y se aplican en todas las páginas.

**Why this priority**: Ayuda a operar y a personalizar, pero el resto de la interfaz funciona sin ella.

**Independent Test**: Abrir Configuración con los servicios en marcha y con uno detenido; cambiar las tres preferencias, recargar y recorrer las otras páginas.

**Acceptance Scenarios**:

1. **Given** la página de Configuración, **When** se carga, **Then** muestra por cada servicio su estado, su tiempo de respuesta y su dirección pública.
2. **Given** un servicio detenido, **When** consulta el diagnóstico, **Then** ese servicio aparece con fallo y los demás se muestran con normalidad, en menos de 5 segundos.
3. **Given** el diagnóstico, **When** lo revisa, **Then** no ve claves, credenciales ni direcciones internas de infraestructura (como bases de datos o Redis).
4. **Given** las preferencias, **When** cambia el tamaño de página, **Then** los listados de todas las páginas usan ese tamaño.
5. **Given** las preferencias, **When** cambia el formato de fecha o el tema, **Then** se aplican de inmediato en todas las páginas.
6. **Given** preferencias guardadas, **When** cierra y vuelve a abrir el navegador, **Then** se conservan; si no existen o son inválidas, se usan valores por defecto.
7. **Given** la página de Configuración, **When** la revisa, **Then** no ofrece modificar direcciones ni claves de los servicios.

---

### Edge Cases

- Los servicios no ofrecen borrar: los productos se retiran marcándolos como descontinuados; los clientes y los pedidos no se eliminan; los pedidos tampoco se editan.
- Los datos que llegan de los servicios (nombres, direcciones, descripciones) se muestran siempre como texto, aunque contengan caracteres especiales o etiquetas.
- Las listas largas se muestran siempre paginadas.
- Si un servicio no responde, solo la página que lo necesita muestra el fallo con opción de reintentar; las demás siguen funcionando. En el detalle de un pedido, si falla la consulta de nombres (clientes o productos), se muestran igualmente los códigos.
- Si la página se abre desde una dirección distinta de la de la propia interfaz, no funciona; se usa siempre la dirección de la interfaz.
- Una petición con un formato no permitido recibe un mensaje claro y no llega a los servicios.
- Una preferencia guardada con un valor no válido (por ejemplo, un tamaño de página fuera de rango) se descarta y se usa el valor por defecto.
- Importes y fechas con formato uniforme y legible; textos con acentos bien mostrados.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: La interfaz MUST estar compuesta por cuatro páginas independientes: Catálogo, Clientes, Pedidos y Configuración, con una navegación común visible en todas ellas.
- **FR-002**: La interfaz MUST NOT exigir inicio de sesión ni registro.
- **FR-003**: La página de Catálogo MUST permitir consultar productos con filtros por categoría, proveedor y estado, paginados, y su detalle con el nombre de su categoría y de su proveedor; y consultar categorías y proveedores.
- **FR-004**: La página de Clientes MUST permitir consultar clientes con búsqueda por nombre de empresa, país y ciudad, paginados, y su detalle.
- **FR-005**: La página de Pedidos MUST permitir listar pedidos filtrando por cliente y por fechas, y consultar un pedido con el nombre de la empresa, el nombre de cada producto, el importe de cada línea y el total.
- **FR-006**: La interfaz MUST permitir crear y editar productos, categorías, proveedores y clientes, con la categoría y el proveedor de un producto elegidos de una lista, y MUST NOT permitir cambiar el código de un cliente existente.
- **FR-007**: La interfaz MUST permitir retirar un producto marcándolo como descontinuado, y MUST NOT ofrecer eliminar productos, clientes ni pedidos, ni editar pedidos.
- **FR-008**: La interfaz MUST permitir crear pedidos con un cliente y de 1 a 100 líneas de productos activos (y, de forma opcional, la fecha requerida, el flete y los datos de envío que admite `orders`), mostrando el precio vigente de cada producto y un total estimado antes de enviar, y MUST impedir envíos repetidos mientras uno está en curso.
- **FR-009**: Ante datos inválidos, la interfaz MUST mostrar el error junto al campo o la línea que lo causa y MUST conservar lo escrito.
- **FR-010**: Ante un cambio concurrente del mismo dato, la interfaz MUST avisar de que el dato cambió y MUST NOT sobrescribir el cambio ajeno.
- **FR-011**: Cuando un servicio no responda, la interfaz MUST mostrar un mensaje claro con opción de reintentar, MUST mantener operativas las páginas que no dependen de él y MUST NOT mostrar detalles técnicos ni direcciones internas.
- **FR-012**: La página de Configuración MUST mostrar, de solo lectura, el estado de cada servicio (en funcionamiento y listo para atender), su tiempo de respuesta y su dirección pública, y MUST seguir mostrando los demás servicios si uno falla.
- **FR-013**: La página de Configuración MUST permitir elegir el tamaño de página de los listados, el formato de fecha y el tema (claro u oscuro), MUST recordarlos en el navegador y aplicarlos en todas las páginas, y MUST usar valores por defecto si faltan o son inválidos.
- **FR-014**: Las claves con las que se escribe en los servicios MUST NOT ser visibles para la persona usuaria, enviarse al navegador ni aparecer en registros, en el diagnóstico ni en ningún archivo entregado.
- **FR-015**: La interfaz MUST permitir únicamente las operaciones que sus páginas necesitan (consultar, crear y editar los recursos descritos, y el diagnóstico) y MUST rechazar cualquier otra sin que llegue a los servicios.
- **FR-016**: La interfaz MUST NOT modificar ni ampliar los servicios de catálogo, clientes y pedidos: solo usa sus operaciones públicas existentes.
- **FR-017**: Los datos recibidos de los servicios MUST mostrarse siempre como texto, nunca interpretados como código.
- **FR-018**: La interfaz MUST ofrecer una comprobación de estado propia que no dependa de los servicios de datos.
- **FR-019**: Todos los textos MUST estar en español, con importes y fechas en un formato uniforme.

### Key Entities *(include if feature involves data)*

- **Datos de Northwind**: productos, categorías, proveedores, clientes y pedidos con sus líneas. Los poseen sus servicios; la interfaz solo los muestra y los modifica a través de ellos.
- **Estado de servicio**: resultado del diagnóstico de un servicio (funcionando, listo, tiempo de respuesta, dirección pública). Se calcula al consultarlo; no se guarda.
- **Preferencias**: tamaño de página, formato de fecha y tema de una persona en su navegador. Se guardan localmente y no se comparten.
- **Pedido en preparación**: el pedido que se está armando antes de enviarlo (cliente, líneas, cantidades, descuentos); existe solo en la página mientras se prepara.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Una persona llega a cualquiera de los listados en menos de 10 segundos desde que abre la interfaz.
- **SC-002**: El 95 % de las pantallas de consulta se muestran en menos de 2 segundos con el conjunto completo de datos y los servicios en buen estado.
- **SC-003**: Una persona crea un pedido de cinco líneas en menos de 2 minutos.
- **SC-004**: El 100 % de los envíos inválidos muestra el error junto al campo o la línea responsable y conserva lo escrito.
- **SC-005**: Ninguna clave de escritura es visible en ninguna pantalla, respuesta o archivo entregado, comprobable inspeccionando todo lo que recibe el navegador.
- **SC-006**: Si un servicio deja de responder, el 100 % de las páginas que no dependen de él siguen funcionando y el mensaje de fallo aparece en menos de 5 segundos.
- **SC-007**: Una edición hecha sobre datos desactualizados nunca sobrescribe un cambio ajeno: en el 100 % de los casos se avisa.
- **SC-008**: Ningún dato de los servicios se interpreta como código al mostrarse, aunque contenga caracteres especiales.
- **SC-009**: El diagnóstico muestra el estado de los tres servicios en menos de 5 segundos, aunque alguno no responda.
- **SC-010**: Tras cambiar una preferencia, el 100 % de las páginas la aplica sin repetir el ajuste, también después de cerrar y reabrir el navegador.

## Assumptions

- Es una herramienta **interna de pruebas** sobre una red de confianza: **no hay login, registro, usuarios ni roles**, y quien llegue a la dirección de la interfaz puede consultar y modificar todos los datos. Se acepta por ser un CRUD sencillo; las medidas de seguridad son las mínimas razonables (las claves no salen del servidor, solo se permiten las operaciones necesarias y los datos se muestran como texto).
- La página de Configuración es de diagnóstico de solo lectura y de preferencias personales; no permite cambiar direcciones ni claves de los servicios (hacerlo abriría la puerta a redirigir el tráfico).
- Las preferencias son por navegador, no por persona: no hay cuentas que las sincronicen.
- La «dirección pública» de un servicio es la que usa la propia interfaz para presentarlo, no su dirección interna en la infraestructura.
- Los servicios de catálogo, clientes y pedidos ya existen y no cambian; la interfaz depende de que estén desplegados.
- Se parte de cero: el contenido anterior de `specs/004-web-ui` en el historial git no se reutiliza.
- La constitución (v1.1.0) describe la interfaz como «una página estática»; este spec la plantea como cuatro páginas estáticas, por lo que puede requerir una aclaración menor de esa frase antes del plan.
