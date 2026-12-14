// Formato uniforme de importes y fechas (FR-019). Funciones puras, sin DOM.

const MONTHS = [
  "enero", "febrero", "marzo", "abril", "mayo", "junio",
  "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
];
const NO_VALUE = "—";

export function toCents(value) {
  const number = Number(value);
  return Number.isFinite(number) ? Math.round(number * 100) : NaN;
}

export function fromCents(cents) {
  return cents / 100;
}

export function formatMoney(value) {
  if (value === null || value === undefined || value === "") return NO_VALUE;
  const number = Number(value);
  if (!Number.isFinite(number)) return NO_VALUE;
  const cents = Math.round(Math.abs(number) * 100);
  const whole = Math.floor(cents / 100).toString().replace(/\B(?=(\d{3})+(?!\d))/g, ".");
  const decimals = String(cents % 100).padStart(2, "0");
  return `${number < 0 && cents > 0 ? "-" : ""}${whole},${decimals}`;
}

function parseDate(value) {
  const match = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(value ?? ""));
  if (!match) return null;
  const [year, month, day] = [Number(match[1]), Number(match[2]), Number(match[3])];
  const check = new Date(Date.UTC(year, month - 1, day));
  const valid = check.getUTCFullYear() === year && check.getUTCMonth() === month - 1 && check.getUTCDate() === day;
  return valid ? { year, month, day } : null;
}

export function formatDate(value, format = "dd/mm/aaaa") {
  const date = parseDate(value);
  if (!date) return NO_VALUE;
  const dd = String(date.day).padStart(2, "0");
  const mm = String(date.month).padStart(2, "0");
  if (format === "aaaa-mm-dd") return `${date.year}-${mm}-${dd}`;
  if (format === "largo") return `${date.day} de ${MONTHS[date.month - 1]} de ${date.year}`;
  return `${dd}/${mm}/${date.year}`;
}

export function formatText(value) {
  return value === null || value === undefined || value === "" ? NO_VALUE : String(value);
}
