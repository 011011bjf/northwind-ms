# Northwind Microservices Constitution

## Core Principles

### I. Un servicio por responsabilidad
El sistema se compone de microservicios FastAPI (Python 3.12) sobre el dataset Northwind,
divididos por responsabilidad: `catalog`, `customers` y `orders`. Cada servicio MUST ser
desplegable de forma independiente y MUST poseer un único dominio. Un servicio nuevo MUST
justificarse por una responsabilidad que no encaje en los existentes.

### II. Aislamiento de datos y comunicación
Cada servicio MUST usar su propio esquema de PostgreSQL y su propio usuario de base de datos,
con privilegios limitados a ese esquema. Ningún servicio MAY leer ni escribir tablas de otro
servicio, ni mediante SQL directo ni mediante vistas o claves foráneas entre esquemas. La
comunicación entre servicios MUST hacerse únicamente por REST o por eventos en Redis Streams.
Rationale: evita acoplamiento por base de datos y permite evolucionar cada esquema por separado.

### III. Persistencia y configuración tipadas
El acceso a datos MUST usar SQLAlchemy 2 (estilo 2.0) y todo cambio de esquema MUST hacerse
mediante migraciones Alembic versionadas, propias de cada servicio. La configuración MUST
cargarse con pydantic-settings, validada al arranque; un servicio MUST fallar rápido si falta
una variable obligatoria.

### IV. Configuración y secretos por entorno (NON-NEGOTIABLE)
Toda configuración y todo secreto (credenciales de base de datos, URLs de Redis, claves) MUST
provenir de variables de entorno. Ninguna credencial MAY aparecer en el repositorio git,
incluidos Dockerfiles, compose, tests y migraciones. Los archivos `.env` MUST estar en
`.gitignore`; solo se versiona un `.env.example` con valores ficticios.

### V. Contrato operativo mínimo por servicio
Cada servicio MUST exponer un endpoint `/health`, MUST tener un Dockerfile y MUST tener tests
con pytest. Las rutas nuevas y las migraciones MUST venir acompañadas de pruebas. Los tests
que cubren comunicación entre servicios (REST o eventos) MUST verificar el contrato del
mensaje o la respuesta.

## Infraestructura y Stack

- PostgreSQL: 192.168.254.10.
- Servicios en Docker: 192.168.254.50.
- Redis (Redis Streams): 192.168.254.135.
- Stack obligatorio: Python 3.12, FastAPI, SQLAlchemy 2, Alembic, pydantic-settings, pytest.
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

**Version**: 1.0.0 | **Ratified**: 2026-12-13 | **Last Amended**: 2026-12-13
