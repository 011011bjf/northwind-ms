// Mensajes de error en español. Nunca se muestran trazas ni direcciones internas.
import { append, clear, el } from "./dom.js";

const BY_CODE = {
  network: "No se pudo conectar con el servidor. Compruebe su conexión e inténtelo de nuevo.",
  version_mismatch:
    "El dato cambió mientras lo editaba. Recargue para ver la versión actual y vuelva a aplicar sus cambios.",
  precondition_required: "Recargue el dato antes de guardarlo.",
  not_found: "No se encontró el registro solicitado.",
  validation_error: "Revise los campos marcados.",
  unauthorized: "El servicio rechazó la escritura. Avise a quien administra el sistema.",
  payload_too_large: "Los datos enviados son demasiado grandes.",
  unsupported_media_type: "El formato de los datos enviados no es válido.",
};
const UNAVAILABLE = new Set(["service_unavailable", "database_unavailable", "dependency_unavailable"]);

const DETAIL_PATTERNS = [
  [/^Field required$/i, () => "Este campo es obligatorio."],
  [/^String should have at most (\d+) characters?/i, (m) => `Máximo ${m[1]} caracteres.`],
  [/^String should have at least (\d+) characters?/i, (m) => `Mínimo ${m[1]} caracteres.`],
  [/^Input should be a valid integer/i, () => "Debe ser un número entero."],
  [/^Input should be a valid number/i, () => "Debe ser un número."],
  [/^Input should be greater than or equal to (.+)$/i, (m) => `Debe ser como mínimo ${m[1]}.`],
  [/^Input should be less than or equal to (.+)$/i, (m) => `Debe ser como máximo ${m[1]}.`],
  [/^Input should be a valid date/i, () => "Debe ser una fecha válida."],
  [/^List should have at least (\d+) item/i, () => "Añada al menos una línea."],
  [/^List should have at most (\d+) items?/i, (m) => `Máximo ${m[1]} líneas.`],
];

export function translateDetail(message) {
  const text = String(message ?? "");
  for (const [pattern, build] of DETAIL_PATTERNS) {
    const match = pattern.exec(text);
    if (match) return build(match);
  }
  return text;
}

export function errorMessage(error) {
  if (!error) return "Ocurrió un error inesperado.";
  if (error.code === "conflict" && error.message) return error.message;
  if (BY_CODE[error.code]) return BY_CODE[error.code];
  if (UNAVAILABLE.has(error.code) && error.message) return error.message;
  return error.message || "Ocurrió un error inesperado.";
}

export function isRetryable(error) {
  return Boolean(error) && (error.code === "network" || error.status === 503 || error.status === 0);
}

// Convierte los `details` de un error en {campo: mensaje}. Los de líneas ("lines.2.product_id") se conservan.
export function fieldErrors(error) {
  const result = {};
  for (const detail of (error && error.details) || []) {
    if (detail && detail.field && !(detail.field in result)) result[detail.field] = translateDetail(detail.message);
  }
  return result;
}

export function errorBox(error, onRetry) {
  const box = el("div", { class: "alert alert-error", role: "alert" }, el("p", {}, errorMessage(error)));
  if (onRetry && isRetryable(error)) {
    append(box, el("button", { type: "button", class: "btn", on: { click: onRetry } }, "Reintentar"));
  }
  return box;
}

export function showError(container, error, onRetry) {
  clear(container);
  container.append(errorBox(error, onRetry));
}

export const loadingBox = () => el("p", { class: "muted", "aria-busy": "true" }, "Cargando…");
export const emptyBox = (message = "No hay resultados.") => el("p", { class: "muted empty" }, message);
