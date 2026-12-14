<!--
Sync Impact Report (material temporal de revisión; retirar antes del commit)
- Versión: 1.1.0 -> 1.1.1 (PATCH: aclaración de redacción; la interfaz son cuatro páginas estáticas,
  no una; ningún principio cambia). Antes: 1.0.0 -> 1.1.0 (MINOR: se añade un servicio y se amplía
  materialmente la guía).
- Principios modificados (sin renombrar):
  - I. Un servicio por responsabilidad: se añade `web` (sirve la interfaz estática y reenvía las
    llamadas del navegador a los demás servicios), con su límite: sin lógica ni datos de dominio.
  - II. Aislamiento de datos y comunicación: los servicios sin estado persistente no tienen esquema.
  - III. Persistencia y configuración tipadas: SQLAlchemy/Alembic solo donde hay persistencia;
    pydantic-settings para todos.
  - IV. Configuración y secretos por entorno: las claves de escritura no llegan al navegador.
  - V. Contrato operativo mínimo por servicio: explícito que incluye a `web`.
- Secciones modificadas: Infraestructura y Stack (puertos, interfaz estática, stack por tipo).
- Secciones añadidas: ninguna. Secciones eliminadas: ninguna.
- Revisión de esta enmienda (antes de confirmarla): la primera versión pedía una interfaz con
  plantillas Jinja2, HTMX, login y sesiones; se simplifica a una página estática sin acceso con
  contraseña, porque el proyecto es un CRUD interno de pruebas.
- Pendientes: ninguno. Intenciones diferidas: spec, plan e implementación de `web`.
-->

# Northwind Microservices Constitution

## Core Principles

### I. Un servicio por responsabilidad
El sistema se compone de servicios FastAPI (Python 3.12) sobre el dataset Northwind, divididos por
responsabilidad: `catalog`, `customers` y `orders` (servicios de dominio, cada uno dueño de sus
datos) y `web` (interfaz de usuario). `web` MUST limitarse a servir la interfaz estática y a
reenviar a los demás servicios las llamadas del navegador; MUST NOT contener lógica de dominio ni
datos de dominio. Cada servicio MUST ser desplegable de forma independiente y MUST poseer un único
dominio. Un servicio nuevo MUST justificarse por una responsabilidad que no encaje en los
existentes.
Rationale: el navegador no puede llamar directamente a los servicios (están en orígenes distintos y
sus escrituras exigen una clave que no puede viajar al navegador); un servicio delgado resuelve
ambas cosas sin modificar los servicios de dominio.

### II. Aislamiento de datos y comunicación
Cada servicio que persiste datos MUST usar su propio esquema de PostgreSQL y su propio usuario de
base de datos, con privilegios limitados a ese esquema. Un servicio sin estado persistente, como
`web`, no necesita esquema ni usuario de base de datos propios y MUST NOT acceder a PostgreSQL.
Ningún servicio MAY leer ni escribir tablas de otro servicio, ni mediante SQL directo ni mediante
vistas o claves foráneas entre esquemas. La comunicación entre servicios MUST hacerse únicamente
por REST, a través de las operaciones públicas del servicio consultado, o por eventos en Redis
Streams.
Rationale: evita acoplamiento por base de datos y permite evolucionar cada esquema por separado.

### III. Persistencia y configuración tipadas
En los servicios que persisten datos, el acceso MUST usar SQLAlchemy 2 (estilo 2.0) y todo cambio
de esquema MUST hacerse mediante migraciones Alembic versionadas, propias de cada servicio. En
todos los servicios, incluido `web`, la configuración MUST cargarse con pydantic-settings,
validada al arranque; un servicio MUST fallar rápido si falta una variable obligatoria.

### IV. Configuración y secretos por entorno (NON-NEGOTIABLE)
Toda configuración y todo secreto (credenciales de base de datos, URLs de Redis, claves) MUST
provenir de variables de entorno. Ninguna credencial MAY aparecer en el repositorio git,
incluidos Dockerfiles, compose, tests y migraciones. Los archivos `.env` MUST estar en
`.gitignore`; solo se versiona un `.env.example` con valores ficticios.
Las claves de escritura `X-API-Key` de los servicios MUST NOT enviarse al navegador ni aparecer en
HTML, JavaScript, respuestas ni registros: viven solo en el servidor de `web`, que las añade al
reenviar las escrituras.
Rationale: todo lo que llega al navegador lo puede leer cualquier usuario.

### V. Contrato operativo mínimo por servicio
Cada servicio, incluido `web`, MUST exponer un endpoint `/health`, MUST tener un Dockerfile y MUST
tener tests con pytest. Las rutas nuevas y las migraciones MUST venir acompañadas de pruebas. Los
tests que cubren comunicación entre servicios (REST o eventos) MUST verificar el contrato del
mensaje o la respuesta; en `web`, el de las operaciones que reenvía a `catalog`, `customers` y
`orders`.

## Infraestructura y Stack

- PostgreSQL: 192.168.254.10.
- Servicios en Docker: 192.168.254.50 (`catalog` en el puerto 8000, `customers` en el 8001,
  `orders` en el 8002 y `web` en el 8003).
- Redis (Redis Streams): 192.168.254.135.
- Stack obligatorio: Python 3.12, FastAPI, pydantic-settings y pytest en todos los servicios;
  además SQLAlchemy 2 y Alembic en los que persisten datos.
- Interfaz de usuario: páginas estáticas (cuatro: Catálogo, Clientes, Pedidos y Configuración; HTML,
  CSS y JavaScript sin dependencias y sin paso de compilación) que sirve el propio `web`: sin CDN ni otras dependencias externas en tiempo de
  ejecución. No se admite un framework de JavaScript ni un paso de compilación sin una nueva
  enmienda a esta constitución.
- Las direcciones de infraestructura MUST inyectarse por variables de entorno (Principio IV),
  no codificarse en el código fuente.
- Cambiar una pieza del stack o de la topología requiere una enmienda a esta constitución.

## Flujo de Desarrollo y Calidad

- Cada cambio MUST pasar los tests de pytest del servicio afectado antes de fusionarse.
- Los cambios de esquema MUST incluir su migración Alembic y ejecutarse sin afectar a otros
  servicios.
- Las revisiones MUST verificar el cumplimiento de los Principios I–V; cualquier excepción
  MUST documentarse con su justificación en la descripción del cambio.
- Antes de cada commit se MUST comprobar que no se incluyen secretos.

## Governance

Esta constitución prevalece sobre cualquier otra práctica del proyecto. Las enmiendas MUST
documentarse, justificarse y aprobarse, e incluir un plan de migración cuando afecten a código
existente. El versionado sigue SemVer: MAJOR para eliminar o redefinir principios de forma
incompatible, MINOR para añadir principios o ampliar materialmente la guía, PATCH para
aclaraciones y correcciones de redacción. Todas las revisiones de cambios MUST verificar el
cumplimiento; la complejidad adicional MUST justificarse.

**Version**: 1.1.1 | **Ratified**: 2026-12-13 | **Last Amended**: 2026-12-14
