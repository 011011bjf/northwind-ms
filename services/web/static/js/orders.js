import { get, getData, loadAll } from "./common/api.js";
import { append, clear, el } from "./common/dom.js";
import { emptyBox, errorBox, loadingBox, showError } from "./common/errors.js";
import { formatDate, formatMoney, formatText } from "./common/format.js";
import { createResolver } from "./common/names.js";
import { renderNav } from "./common/nav.js";
import { renderPager } from "./common/pager.js";
import { currentPrefs } from "./common/prefs.js";
import { openOrderForm } from "./order_form_view.js";

const resolver = createResolver(getData);
const state = { offset: 0, filters: {}, customers: [] };

const root = document.getElementById("app");
const toolbar = el("form", { class: "toolbar panel", novalidate: true });
const tableHost = el("div", { class: "table-wrap" });
const pagerHost = el("div", { class: "pager" });
const side = el("div", {});

const percent = (fraction) => `${Math.round(Number(fraction) * 100)} %`;
const dateOf = (value) => formatDate(value, currentPrefs().dateFormat);

function customerControl() {
  if (state.customers.length > 0) {
    const select = el("select", { id: "flt-customer", name: "customer_id" }, el("option", { value: "" }, "Todos"));
    for (const c of state.customers) select.append(el("option", { value: c.customer_id }, `${c.company_name} (${c.customer_id})`));
    return select;
  }
  return el("input", { id: "flt-customer", name: "customer_id", type: "text", maxlength: 5, placeholder: "Código del cliente" });
}

function buildToolbar() {
  clear(toolbar);
  const customer = customerControl();
  const from = el("input", { id: "flt-from", name: "date_from", type: "date" });
  const to = el("input", { id: "flt-to", name: "date_to", type: "date" });
  const controls = [customer, from, to];
  toolbar.append(
    el("div", {}, el("label", { for: "flt-customer" }, "Cliente"), customer),
    el("div", {}, el("label", { for: "flt-from" }, "Desde"), from),
    el("div", {}, el("label", { for: "flt-to" }, "Hasta"), to),
    el("button", { type: "submit", class: "btn" }, "Filtrar"),
    el("button", { type: "button", class: "btn", on: { click: () => { for (const c of controls) c.value = ""; applyFilters(controls); } } }, "Limpiar"),
  );
  toolbar.onsubmit = (event) => { event.preventDefault(); applyFilters(controls); };
}

function applyFilters(controls) {
  state.filters = Object.fromEntries(controls.map((c) => [c.name, c.value.trim()]));
  state.offset = 0;
  loadList();
}

async function loadList() {
  clear(tableHost).append(loadingBox());
  clear(pagerHost);
  try {
    const limit = currentPrefs().pageSize;
    const data = await getData("orders", "/orders", { limit, offset: state.offset, ...state.filters });
    const names = await resolver.names("customer", data.items.map((o) => o.customer_id));
    renderList(data, limit, names);
  } catch (error) {
    showError(tableHost, error, loadList);
  }
}

function renderList(data, limit, names) {
  clear(tableHost);
  if (data.items.length === 0) {
    tableHost.append(emptyBox("No hay pedidos que coincidan."));
    return;
  }
  const head = el("tr", {}, ...["Pedido", "Empresa", "Fecha"].map((t) => el("th", { scope: "col" }, t)),
    el("th", { class: "num", scope: "col" }, "Líneas"), el("th", { class: "num", scope: "col" }, "Total"), el("th", { scope: "col" }, ""));
  const rows = data.items.map((order) => el("tr", {},
    el("td", {}, `#${order.order_id}`),
    el("td", {}, names.get(order.customer_id) ?? order.customer_id),
    el("td", {}, dateOf(order.order_date)),
    el("td", { class: "num" }, String(order.line_count)),
    el("td", { class: "num" }, formatMoney(order.total_amount)),
    el("td", {}, el("button", { type: "button", class: "btn-link", on: { click: () => showDetail(order.order_id) } }, "Ver")),
  ));
  tableHost.append(el("table", {}, el("thead", {}, head), el("tbody", {}, ...rows)));
  renderPager(pagerHost, { total: data.total, limit, offset: state.offset }, (offset) => { state.offset = offset; loadList(); });
}

function destination(order) {
  const parts = [order.ship_name, order.ship_address, order.ship_city, order.ship_region, order.ship_postal_code, order.ship_country];
  const text = parts.filter((part) => part).join(", ");
  return text || formatText(null);
}

function linesTable(order, productNames) {
  const head = el("tr", {}, el("th", { scope: "col" }, "Producto"), ...["Precio", "Cantidad", "Descuento", "Importe"].map((t) => el("th", { class: "num", scope: "col" }, t)));
  const rows = order.lines.map((line) => el("tr", {},
    el("td", {}, productNames.get(line.product_id) ?? String(line.product_id)),
    el("td", { class: "num" }, formatMoney(line.unit_price)),
    el("td", { class: "num" }, String(line.quantity)),
    el("td", { class: "num" }, percent(line.discount)),
    el("td", { class: "num" }, formatMoney(line.line_amount)),
  ));
  return el("div", { class: "table-wrap" }, el("table", {}, el("thead", {}, head), el("tbody", {}, ...rows)));
}

async function showDetail(id, notice) {
  clear(side).append(el("div", { class: "panel" }, loadingBox()));
  try {
    const { data: order } = await get("orders", `/orders/${encodeURIComponent(id)}`);
    const [customers, products] = await Promise.all([
      resolver.names("customer", [order.customer_id]),
      resolver.names("product", order.lines.map((line) => line.product_id)),
    ]);
    const customer = customers.get(order.customer_id) ?? order.customer_id;
    const facts = el("dl", { class: "facts" },
      el("dt", {}, "Empresa"), el("dd", {}, customer === order.customer_id ? customer : `${customer} (${order.customer_id})`),
      el("dt", {}, "Fecha del pedido"), el("dd", {}, dateOf(order.order_date)),
      el("dt", {}, "Fecha requerida"), el("dd", {}, dateOf(order.required_date)),
      el("dt", {}, "Fecha de envío"), el("dd", {}, dateOf(order.shipped_date)),
      el("dt", {}, "Destino"), el("dd", {}, destination(order)),
      el("dt", {}, "Flete"), el("dd", {}, formatMoney(order.freight)),
    );
    clear(side).append(el("div", { class: "panel" },
      el("h2", {}, `Pedido #${order.order_id}`),
      notice ? el("p", { class: "alert alert-ok" }, notice) : null,
      facts, linesTable(order, products),
      el("p", { class: "total" }, `Total: ${formatMoney(order.total_amount)}`),
      el("div", { class: "actions" }, el("button", { type: "button", class: "btn", on: { click: () => clear(side) } }, "Cerrar")),
    ));
  } catch (error) {
    clear(side).append(el("div", { class: "panel" }, errorBox(error, () => showDetail(id))));
  }
}

async function start() {
  try {
    state.customers = await loadAll("customers", "/customers");
  } catch {
    state.customers = []; // sin clientes el filtro pasa a ser un campo de texto; el listado sigue funcionando
  }
  buildToolbar();
  loadList();
}

renderNav(document.getElementById("nav"), "orders");
function newOrder() {
  openOrderForm({
    host: side,
    customers: state.customers,
    onCancel: () => clear(side),
    onCreated: (order) => {
      loadList();
      showDetail(order.order_id, "Pedido creado.");
    },
  });
}

const heading = el("div", { class: "toolbar" }, el("h1", { class: "grow" }, "Pedidos"),
  el("button", { type: "button", class: "btn btn-primary", on: { click: newOrder } }, "Nuevo pedido"));
append(root, [heading, toolbar, el("div", { class: "panel" }, tableHost, pagerHost), side]);
start();
