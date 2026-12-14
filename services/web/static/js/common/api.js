// Llamadas a /api/<servicio>/...: el navegador solo habla con `web`, nunca con los servicios.

const DEFAULT_TIMEOUT_MS = 8000;
const MAX_PAGES = 10;
const PAGE_LIMIT = 100;

export class ApiError extends Error {
  constructor({ status = 0, code = "error", message = "", details = [], service = null } = {}) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = Array.isArray(details) ? details : [];
    this.service = service;
  }
}

export function buildUrl(service, path, query = {}) {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query)) {
    if (value === null || value === undefined || value === "") continue;
    params.set(key, String(value));
  }
  const text = params.toString();
  return `/api/${service}${path}${text ? `?${text}` : ""}`;
}

async function readJson(response) {
  const type = response.headers.get("content-type") || "";
  if (!type.includes("application/json")) return null;
  try {
    return await response.json();
  } catch {
    return null;
  }
}

export async function request(method, service, path, { query, body, etag, timeoutMs = DEFAULT_TIMEOUT_MS } = {}) {
  const headers = { Accept: "application/json" };
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (etag) headers["If-Match"] = etag;
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  let response;
  try {
    response = await fetch(buildUrl(service, path, query), {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
      signal: controller.signal,
      cache: "no-store",
      credentials: "omit",
    });
  } catch {
    throw new ApiError({ code: "network", message: "No se pudo conectar con el servidor." });
  } finally {
    clearTimeout(timer);
  }
  const data = await readJson(response);
  if (!response.ok) {
    const error = (data && data.error) || {};
    throw new ApiError({
      status: response.status,
      code: error.code || "error",
      message: error.message || "",
      details: error.details,
      service: error.service || null,
    });
  }
  return { data, etag: response.headers.get("etag"), status: response.status, location: response.headers.get("location") };
}

export const get = (service, path, query) => request("GET", service, path, { query });
export const post = (service, path, body) => request("POST", service, path, { body });
export const patch = (service, path, body, etag) => request("PATCH", service, path, { body, etag });

export async function getData(service, path, query) {
  return (await get(service, path, query)).data;
}

// Recorre todas las páginas de un listado (máximo MAX_PAGES de PAGE_LIMIT elementos).
export async function loadAll(service, path, query = {}) {
  const items = [];
  for (let page = 0; page < MAX_PAGES; page += 1) {
    const data = await getData(service, path, { ...query, limit: PAGE_LIMIT, offset: page * PAGE_LIMIT });
    items.push(...data.items);
    if (items.length >= data.total || data.items.length === 0) break;
  }
  return items;
}

export async function getDiagnostics() {
  const response = await fetch("/api/diagnostics", { headers: { Accept: "application/json" }, cache: "no-store" });
  if (!response.ok) throw new ApiError({ status: response.status, code: "diagnostics_failed" });
  return response.json();
}
