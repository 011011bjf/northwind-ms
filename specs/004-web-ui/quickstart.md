# Quickstart: validar el servicio `web`

Guía para comprobar de punta a punta que la interfaz cumple la spec. Rutas y operaciones
reenviadas en [contracts/routes.yaml](contracts/routes.yaml); formularios en [data-model.md](data-model.md).

## Requisitos previos

- `catalog` (192.168.254.50:8000), `customers` (:8001) y `orders` (:8002) desplegados y con sus datos cargados (77 productos, 91 clientes, 830 pedidos).
- Docker en 192.168.254.50 para desplegar `web`; se publica en el puerto 8003.
- Las claves de escritura de los tres servicios (cada uno define su `WRITE_API_KEY`; pueden ser distintas).
- Un navegador de escritorio actual.

## Configuración (variables de entorno)

Se define en un archivo `.env` local o en el host de despliegue, nunca en git. El repositorio solo incluye `services/web/.env.example` con valores ficticios.

| Variable | Descripción |
|----------|-------------|
| `CATALOG_BASE_URL` | Dirección de `catalog`. En un contenedor no puede ser `localhost`: usar la del host (`http://192.168.254.50:8000`) |
| `CUSTOMERS_BASE_URL` | Dirección de `customers` (`http://192.168.254.50:8001`) |
| `ORDERS_BASE_URL` | Dirección de `orders` (`http://192.168.254.50:8002`) |
| `CATALOG_WRITE_API_KEY` | Clave de escritura de `catalog` |
| `CUSTOMERS_WRITE_API_KEY` | Clave de escritura de `customers` |
| `ORDERS_WRITE_API_KEY` | Clave de escritura de `orders` |
| `UPSTREAM_TIMEOUT_SECONDS` | Plazo de cada llamada a un servicio (5 por defecto) |

El servicio no arranca si falta alguna de las obligatorias.

## 1. Tests

```bash
cd services/web
pip install --require-hashes -r requirements-dev.txt
pytest
ruff check .
```

Esperado: unitarios, integración y contrato en verde, con cobertura mínima del 80 %. Los tests no necesitan los otros servicios: sus respuestas se simulan y se validan contra sus contratos.

## 2. Prueba de punta a punta con los cuatro servicios reales

```bash
python tools/e2e/run_e2e.py
```

Levanta los cuatro servicios en local y ejerce el reenvío de `web` por HTTP (lectura, alta, edición con `If-Match`, caída de un servicio y ausencia de claves en lo entregado).

## 3. Despliegue

```bash
docker build --build-arg GIT_SHA=$(git rev-parse --short HEAD) -t web:latest services/web
docker run -d --name web --env-file <ruta-del-env-en-el-host> -p 8003:8000 web:latest
```

## 4. Escenarios de validación

Sustituir `$BASE` por `http://192.168.254.50:8003`. Los de navegador se hacen abriendo `$BASE/` y los de `curl` se pueden automatizar.

| # | Acción | Resultado esperado | Spec |
|---|--------|--------------------|------|
| 1 | `curl -i $BASE/health` | 200 `{"status":"ok"}`, sin depender de los servicios | FR-014 |
| 2 | Abrir `$BASE/` | La página carga sin pedir usuario ni contraseña | FR-001 |
| 3 | Productos: filtrar por categoría, proveedor y estado; paginar | Solo los que coinciden | FR-002 |
| 4 | Abrir el detalle de un producto | Su categoría y su proveedor con nombre | FR-002 |
| 5 | Clientes: buscar «futter» y filtrar por país | `ALFKI` aparece; el filtro funciona | FR-003 |
| 6 | Pedidos: filtrar por cliente y por fechas | Listado con el nombre de la empresa | FR-004 |
| 7 | Detalle del pedido 10248 | Empresa «Vins et alcools Chevalier», nombre de cada producto, importes y total 440,00 | FR-004 |
| 8 | Crear una categoría y un proveedor, y luego un producto que los use | Aparece en el listado con su categoría y proveedor | FR-005 |
| 9 | Editar el precio de un producto | El detalle muestra el precio nuevo | FR-005 |
| 10 | Crear un producto con precio negativo o nombre vacío | Error junto al campo; lo escrito se conserva | FR-007, SC-004 |
| 11 | Crear una categoría con un nombre existente | Aviso de nombre repetido | FR-005 |
| 12 | Crear un cliente con un código existente | Aviso de código repetido; el existente no cambia | FR-005 |
| 13 | Editar un cliente | El código aparece sin posibilidad de edición; el resto se guarda | FR-005 |
| 14 | Abrir la misma edición en dos pestañas y guardar en ambas | La segunda avisa de que el dato cambió y no lo pisa | FR-008, SC-007 |
| 15 | Nuevo pedido: elegir cliente y añadir tres productos activos | Precio vigente de cada uno y total estimado antes de enviar | FR-006 |
| 16 | Intentar añadir un producto descontinuado (por ejemplo, el 5) | No se puede elegir | FR-006 |
| 17 | Enviar el pedido | Se crea y se muestra con número, líneas y total definitivo | FR-006 |
| 18 | Enviar con cantidad 0 o sin líneas | Error junto a la línea o el campo; lo escrito se conserva | FR-007 |
| 19 | Pulsar «Crear pedido» varias veces seguidas | El botón se deshabilita y se crea un solo pedido | FR-006 |
| 20 | Detener `customers` y abrir Clientes y Pedidos | Mensaje claro con «reintentar» en menos de 5 s; Productos sigue funcionando | FR-009, SC-006 |
| 21 | Crear un cliente con el nombre `<b>x</b><img src=x>` | Se muestra el texto literal, no se interpreta como etiquetas | FR-013, SC-008 |
| 22 | `curl -i -X POST $BASE/api/catalog/products -H 'Content-Type: text/plain' -d x` | 415; no llega a `catalog` | FR-011 |
| 23 | `curl -i -X DELETE $BASE/api/catalog/products/1` y `curl -i $BASE/api/catalog/docs` | 405 y 404; no llegan a `catalog` | FR-011 |
| 24 | Inspeccionar con las herramientas del navegador el HTML, los archivos, las respuestas y las cabeceras | Ninguna clave de escritura; cabecera `Content-Security-Policy` presente | FR-010, SC-005 |

## 5. Comprobación de humo tras un despliegue

```bash
python tools/smoke_deployed.py --catalog http://<host>:8000 --customers http://<host>:8001 --orders http://<host>:8002 --web http://<host>:8003
```

Solo lecturas: no crea ni modifica nada.
