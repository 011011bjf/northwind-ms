import test from "node:test";
import assert from "node:assert/strict";
import { createResolver } from "../../static/js/common/names.js";

const customer = (id) => ({ customer_id: id, company_name: `Empresa ${id}` });
const product = (id) => ({ product_id: id, product_name: `Producto ${id}` });

function fakeFetch({ fail = [], delay = 1 } = {}) {
  const state = { calls: [], inFlight: 0, maxInFlight: 0 };
  const fetchJson = async (service, path) => {
    state.calls.push(`${service}${path}`);
    state.inFlight += 1;
    state.maxInFlight = Math.max(state.maxInFlight, state.inFlight);
    await new Promise((resolve) => setTimeout(resolve, delay));
    state.inFlight -= 1;
    if (fail.some((item) => path.endsWith(item))) throw new Error("caído");
    const id = path.split("/").pop();
    return service === "customers" ? customer(id) : product(Number(id));
  };
  return { fetchJson, state };
}

test("resuelve nombres de clientes y productos", async () => {
  const { fetchJson } = fakeFetch();
  const resolver = createResolver(fetchJson);
  const customers = await resolver.names("customer", ["ALFKI", "ANATR"]);
  assert.equal(customers.get("ALFKI"), "Empresa ALFKI");
  const products = await resolver.names("product", [1, 2]);
  assert.equal(products.get(2), "Producto 2");
});

test("no repite consultas de un mismo id, ni dentro de una lista ni entre llamadas", async () => {
  const { fetchJson, state } = fakeFetch();
  const resolver = createResolver(fetchJson);
  await resolver.names("product", [1, 1, 2, 1]);
  await resolver.names("product", [2, 3]);
  assert.deepEqual(state.calls.sort(), ["catalog/products/1", "catalog/products/2", "catalog/products/3"]);
});

test("limita a 6 las consultas simultáneas", async () => {
  const { fetchJson, state } = fakeFetch({ delay: 5 });
  const resolver = createResolver(fetchJson);
  await resolver.names("product", Array.from({ length: 40 }, (_, i) => i + 1));
  assert.ok(state.maxInFlight <= 6, `máximo simultáneo ${state.maxInFlight}`);
  assert.equal(state.calls.length, 40);
});

test("si una consulta falla se muestra el código en lugar del nombre", async () => {
  const { fetchJson } = fakeFetch({ fail: ["/ANATR", "/2"] });
  const resolver = createResolver(fetchJson);
  const customers = await resolver.names("customer", ["ALFKI", "ANATR"]);
  assert.equal(customers.get("ANATR"), "ANATR");
  assert.equal(customers.get("ALFKI"), "Empresa ALFKI");
  const products = await resolver.names("product", [1, 2]);
  assert.equal(products.get(2), "2");
});

test("un fallo no se queda en la caché: la siguiente consulta lo reintenta", async () => {
  let attempts = 0;
  const resolver = createResolver(async () => {
    attempts += 1;
    if (attempts === 1) throw new Error("caído");
    return customer("ALFKI");
  });
  assert.equal((await resolver.names("customer", ["ALFKI"])).get("ALFKI"), "ALFKI");
  assert.equal((await resolver.names("customer", ["ALFKI"])).get("ALFKI"), "Empresa ALFKI");
});

test("ignora ids vacíos y codifica el id en la ruta", async () => {
  const { fetchJson, state } = fakeFetch();
  const resolver = createResolver(fetchJson);
  await resolver.names("customer", [null, "", "A B/C"]);
  assert.deepEqual(state.calls, ["customers/customers/A%20B%2FC"]);
});
