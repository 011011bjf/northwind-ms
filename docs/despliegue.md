# Despliegue y verificación

Guía para construir y desplegar los servicios (`catalog`, `customers`, `orders` y la interfaz `web`) en el host de Docker (192.168.254.50) y comprobar que quedaron bien. Los detalles de cada servicio están en su README; aquí está el procedimiento completo, en orden.

## Antes de empezar

- Código en el host de despliegue en la revisión que quieres desplegar (`git rev-parse --short HEAD`).
- Un archivo de entorno por servicio **en el host** (nunca en git), basado en el `.env.example` de cada uno. Los de `orders` deben llevar `CUSTOMERS_BASE_URL` y `CATALOG_BASE_URL` con la dirección del host (`http://<host>:8001` y `http://<host>:8000`), **no `localhost`**. El de `web` lleva `CATALOG_BASE_URL`, `CUSTOMERS_BASE_URL` y `ORDERS_BASE_URL` (también con la dirección del host) y las tres claves de escritura `CATALOG_WRITE_API_KEY`, `CUSTOMERS_WRITE_API_KEY` y `ORDERS_WRITE_API_KEY`, que son las mismas `WRITE_API_KEY` de cada servicio y **nunca llegan al navegador**.
- Los esquemas y usuarios de PostgreSQL ya creados (SQL de ejemplo en el README de cada servicio).
- Los cambios de esquema salen como migraciones de Alembic; si el despliegue incluye alguna, se aplica **antes de arrancar** la versión nueva (paso 3).

## 1. Comprobar el estado actual

Desde cualquier máquina con acceso a la red, antes de tocar nada:

```bash
python tools/smoke_deployed.py --catalog http://<host>:8000 --customers http://<host>:8001 --orders http://<host>:8002 [--web http://<host>:8003]
```

Si ya falla ahora, arréglalo antes de desplegar: así sabrás que lo que falle después es del cambio.

## 2. Construir las imágenes (en el host)

Guardando antes la imagen actual para poder volver atrás:

```bash
REV=$(git rev-parse --short HEAD)
for s in catalog customers orders web; do
  docker tag $s:latest $s:previous 2>/dev/null || true      # copia de seguridad de la versión en marcha
  docker build --build-arg GIT_SHA=$REV -t $s:latest services/$s
done
```

El primer build con el Dockerfile actual descarga la imagen base fijada por digest e instala las dependencias con `--require-hashes`; si pip rechaza un hash, no continúes: el archivo de bloqueo y las dependencias no coinciden.

## 3. Migrar (solo si hay migraciones nuevas)

```bash
docker run --rm --env-file <env-del-servicio> <servicio>:latest python -m alembic upgrade head
```

`web` no tiene base de datos ni migraciones: este paso no le aplica.

## 4. Sustituir los contenedores, en este orden

`catalog` y `customers` primero; `orders` después, porque depende de ambos; `web` al final (arranca sin ellos, pero no sirve de nada sin los tres).

```bash
docker rm -f catalog   && docker run -d --name catalog   --env-file <env-catalog>   -p 8000:8000 catalog:latest
docker rm -f customers && docker run -d --name customers --env-file <env-customers> -p 8001:8000 customers:latest
docker rm -f orders    && docker run -d --name orders    --env-file <env-orders>    -p 8002:8000 orders:latest
docker rm -f web       && docker run -d --name web       --env-file <env-web>       -p 8003:8000 web:latest
```

Cada servicio tarda unos segundos en pasar a `healthy` (`docker ps`). Mientras `orders` se reinicia, sus lecturas fallan; las altas de pedidos de otros clientes recibirían 503, que es lo esperado.

## 5. Verificar

```bash
docker inspect orders --format '{{ index .Config.Labels "org.opencontainers.image.revision" }}'   # debe ser $REV
python tools/smoke_deployed.py --catalog http://<host>:8000 --customers http://<host>:8001 --orders http://<host>:8002 --web http://<host>:8003
```

Para medir la latencia de la interfaz (SC-002 y SC-009, solo lecturas): `python services/web/tests/performance/check_latency.py --base-url http://<host>:8003`. Con un servicio detenido a propósito, `--expect-down customers` comprueba que su ruta falla en menos de 5 s y que las demás siguen.

La primera vez que se despliega `web`, comprueba además que ninguna respuesta suya contiene las claves de escritura (buscándolas en las páginas, en los archivos de `/static` y en `/api/diagnostics`) y que una operación fuera de la lista cerrada no llega a los servicios (la prueba de punta a punta lo comprueba automáticamente; el humo lo cubre con una ruta no permitida).

Si `smoke_deployed.py` falla con `No module named 'jsonschema'`, ejecútalo con el intérprete del entorno virtual de cualquier servicio (por ejemplo, `services/orders/.venv`), que ya trae las dependencias de desarrollo.

La comprobación de humo solo lee: no crea ni modifica datos. Para medir además la creación de pedidos (SC-003) usa el script de latencia de `orders` con `--creations`; **cada creación deja un pedido de prueba que el servicio no puede borrar** (se elimina por SQL, ver `tasks.md` de `003-orders`).

## 6. Volver atrás

Si algo falla y hay que recuperar la versión anterior:

```bash
docker rm -f <servicio> && docker run -d --name <servicio> --env-file <env> -p <puerto>:8000 <servicio>:previous
```

Una migración ya aplicada no se deshace sola: si el cambio incluía una, revisa su `downgrade` antes de volver atrás.

## Qué no cubre esta guía

TLS, límite de peticiones, copias de seguridad de PostgreSQL, gestión de secretos y el inicio de sesión de `web` son decisiones pendientes comunes a los servicios (ver el README de la raíz).
