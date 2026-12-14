// Resuelve nombres de clientes y productos con pocas consultas simultáneas y caché en memoria.
// Si una consulta falla se devuelve el código, y el fallo no se guarda en la caché.

const KINDS = {
  customer: { service: "customers", path: "/customers/", name: (data) => data.company_name },
  product: { service: "catalog", path: "/products/", name: (data) => data.product_name },
};

export function createResolver(fetchJson, { concurrency = 6 } = {}) {
  const cache = new Map();
  let running = 0;
  const waiting = [];

  function release() {
    running -= 1;
    const next = waiting.shift();
    if (next) next();
  }

  async function slot() {
    if (running >= concurrency) await new Promise((resolve) => waiting.push(resolve));
    running += 1;
  }

  async function lookup(kind, id) {
    const spec = KINDS[kind];
    await slot();
    try {
      const data = await fetchJson(spec.service, `${spec.path}${encodeURIComponent(String(id))}`);
      return spec.name(data) || String(id);
    } finally {
      release();
    }
  }

  function resolveOne(kind, id) {
    const key = `${kind}:${id}`;
    if (!cache.has(key)) {
      const promise = lookup(kind, id).catch(() => {
        cache.delete(key);
        return String(id);
      });
      cache.set(key, promise);
    }
    return cache.get(key);
  }

  async function names(kind, ids) {
    const unique = [...new Set(ids.filter((id) => id !== null && id !== undefined && id !== ""))];
    const entries = await Promise.all(unique.map(async (id) => [id, await resolveOne(kind, id)]));
    return new Map(entries);
  }

  return { names };
}
