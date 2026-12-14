import { getDiagnostics } from "./common/api.js";
import { append, clear, el } from "./common/dom.js";
import { errorBox, loadingBox } from "./common/errors.js";
import { renderNav } from "./common/nav.js";
import {
  DATE_FORMATS, PAGE_SIZES, THEMES, applyTheme, browserStorage, currentPrefs, savePrefs,
} from "./common/prefs.js";

const SERVICE_LABELS = { catalog: "Catálogo", customers: "Clientes", orders: "Pedidos" };
const CHECK_LABELS = { database: "Base de datos", cache: "Caché" };
const CHECK_VALUES = { ok: "correcta", degraded: "degradada" };

const badge = (good, yes, no) => el("span", { class: good ? "badge badge-ok" : "badge badge-bad" }, good ? yes : no);

function checksText(checks) {
  const parts = Object.entries(checks).map(([name, value]) => `${CHECK_LABELS[name] ?? name}: ${CHECK_VALUES[value] ?? value}`);
  return parts.length > 0 ? parts.join(" · ") : "—";
}

function serviceCard(item) {
  return el("div", { class: "panel" },
    el("h2", {}, SERVICE_LABELS[item.name] ?? item.name),
    el("dl", { class: "facts" },
      el("dt", {}, "Estado"), el("dd", {}, badge(item.live, "En funcionamiento", "Sin respuesta")),
      el("dt", {}, "Atención"), el("dd", {}, badge(item.ready, "Listo para atender", "No está listo")),
      el("dt", {}, "Tiempo de respuesta"), el("dd", {}, item.latency_ms === null ? "—" : `${item.latency_ms} ms`),
      el("dt", {}, "Dirección"), el("dd", {}, item.public_url || "no configurada"),
      el("dt", {}, "Comprobaciones"), el("dd", {}, checksText(item.checks)),
    ),
  );
}

function diagnosticsSection() {
  const cards = el("div", { class: "cards" });
  const stamp = el("span", { class: "muted" });
  async function load() {
    clear(cards).append(loadingBox());
    try {
      const data = await getDiagnostics();
      clear(cards);
      for (const item of data.services) cards.append(serviceCard(item));
      stamp.textContent = `Actualizado a las ${new Date().toLocaleTimeString("es")}`;
    } catch (error) {
      clear(cards).append(errorBox({ ...error, code: "network", message: "" }, load));
    }
  }
  const header = el("div", { class: "toolbar" }, el("h2", { class: "grow" }, "Estado de los servicios"), stamp,
    el("button", { type: "button", class: "btn", on: { click: load } }, "Actualizar"));
  load();
  return el("section", {}, header, cards);
}

function select(id, label, values, current, labelOf = String) {
  const control = el("select", { id }, ...values.map((value) => el("option", { value: String(value), selected: value === current }, labelOf(value))));
  return { control, wrap: el("div", { class: "field" }, el("label", { for: id }, label), control) };
}

function preferencesSection() {
  const prefs = currentPrefs();
  const size = select("p-size", "Tamaño de página de los listados", PAGE_SIZES, prefs.pageSize, (n) => `${n} filas`);
  const date = select("p-date", "Formato de fecha", DATE_FORMATS, prefs.dateFormat, (f) => ({ "dd/mm/aaaa": "31/12/2026", "aaaa-mm-dd": "2026-12-31", largo: "31 de diciembre de 2026" })[f]);
  const theme = select("p-theme", "Tema", THEMES, prefs.theme, (t) => (t === "claro" ? "Claro" : "Oscuro"));
  const notice = el("div", { "aria-live": "polite" });

  function save() {
    const next = { pageSize: Number(size.control.value), dateFormat: date.control.value, theme: theme.control.value };
    applyTheme(document, next.theme);
    clear(notice);
    if (savePrefs(browserStorage(), next)) {
      notice.append(el("p", { class: "alert alert-ok" }, "Preferencias guardadas en este navegador."));
    } else {
      notice.append(el("p", { class: "alert alert-warn" }, "Este navegador no permite guardar preferencias: se aplican solo mientras la página esté abierta."));
    }
  }
  for (const part of [size, date, theme]) part.control.addEventListener("change", save);
  return el("section", { class: "panel" }, el("h2", {}, "Preferencias"),
    el("p", { class: "muted" }, "Se guardan solo en este navegador y se aplican en todas las páginas."),
    el("div", { class: "form-grid" }, size.wrap, date.wrap, theme.wrap), notice);
}

renderNav(document.getElementById("nav"), "config");
append(document.getElementById("app"), [el("h1", {}, "Configuración"), diagnosticsSection(), preferencesSection()]);
