# Quickstart: Interfaz web de los servicios Northwind

Guía para ejecutar y validar `web`. Contratos: [contracts/routes.yaml](contracts/routes.yaml).
Modelo: [data-model.md](data-model.md).

## Requisitos

- Python 3.12 y Node 20 o superior (solo para los tests de JavaScript; sin `npm install`).
- Los servicios `catalog` (8000), `customers` (8001) y `orders` (8002) en marcha, o la prueba de
  punta a punta, que los levanta en local.

## Configuración

Copiar `services/web/.env.example` a `.env` (no versionado) y completar. Variables obligatorias:
`CATALOG_BASE_URL`, `CUSTOMERS_BASE_URL`, `ORDERS_BASE_URL` y las tres claves
`*_WRITE_API_KEY`. Opcionales: `*_PUBLIC_URL`, `UPSTREAM_TIMEOUT_SECONDS`, `MAX_BODY_BYTES`.
`web` no arranca si falta una obligatoria.

## Pruebas automáticas

```text
cd services/web
pytest                          # servidor, contratos y comprobaciones estáticas (cobertura ≥ 80 %)
node --test tests/js            # lógica pura de JavaScript
ruff check .
cd ../..
python tools/e2e/run_e2e.py     # los tres servicios reales + web, sin infraestructura externa
```

## Ejecución local

```text
cd services/web
uvicorn app.main:create_app --factory --port 8003
```

Abrir `http://localhost:8003/` (redirige a Catálogo).

## Recorrido de validación manual

1. **Navegación** (FR-001): desde cada una de las cuatro páginas, la barra lleva a las otras tres.
2. **Consulta** (US1): en Catálogo filtrar por categoría, proveedor y estado, y abrir un producto
   (muestra los nombres de su categoría y proveedor); en Clientes buscar por empresa, país y
   ciudad; en Pedidos filtrar por cliente y fechas y abrir uno (empresa, productos, importes, total).
3. **Alta y edición** (US2): crear una categoría, un proveedor y un producto que los use; editar su
   precio; marcarlo como descontinuado; crear un cliente y editar su teléfono (el código no es
   editable). Repetir un nombre de categoría o un código de cliente: aviso de repetido.
4. **Concurrencia** (FR-010): abrir el mismo producto en dos pestañas, guardar en la primera y
   luego en la segunda: la segunda avisa de que el dato cambió y no pisa el cambio.
5. **Pedido** (US3): crear un pedido de cinco líneas; comprobar el total estimado, que un producto
   descontinuado no se puede elegir, los errores junto a su línea y que el doble clic crea un solo
   pedido.
6. **Fallos** (FR-011, SC-006): detener `customers`. Clientes muestra el fallo con «Reintentar»;
   Catálogo sigue funcionando; Configuración marca solo a `customers` con fallo en menos de 5 s.
7. **Configuración** (US4): cambiar tamaño de página, formato de fecha y tema; recargar y recorrer
   las otras páginas; borrar `localStorage` y comprobar los valores predeterminados.
8. **Claves** (SC-005): con las herramientas del navegador (pestaña Red y Fuentes) comprobar que
   ninguna respuesta, cabecera ni archivo contiene el valor de ninguna `*_WRITE_API_KEY`.
9. **Texto, no código** (SC-008): crear un cliente con el nombre `<img src=x onerror=alert(1)>`;
   se ve como texto en el listado y el detalle, y no se ejecuta nada.

## Despliegue

Ver `docs/despliegue.md` (se amplía con `web`): `docker run -d --name web --env-file <env-web>
-p 8003:8000 web:latest`, después de `catalog`, `customers` y `orders`. Comprobación:
`GET http://<host>:8003/health` y la página de Configuración.
