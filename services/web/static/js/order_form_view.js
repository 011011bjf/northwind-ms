// Formulario de pedido: cliente, de 1 a 100 líneas con precio vigente, total estimado y envío único.
import { loadAll, post } from "./common/api.js";
import { append, clear, el } from "./common/dom.js";
import { errorBox, errorMessage, fieldErrors, loadingBox } from "./common/errors.js";
import { formatMoney, fromCents, toCents } from "./common/format.js";
import {
  MAX_LINES, buildPayload, createSubmitGuard, describeSubmitFailure, estimateTotalCents, lineCents, validateOrder,
} from "./common/order_form.js";

const OPTIONAL = [
  ["required_date", "Fecha requerida", "date", null], ["freight", "Flete", "number", null],
  ["ship_name", "Nombre de envío", "text", 40], ["ship_address", "Dirección de envío", "text", 60],
  ["ship_city", "Ciudad", "text", 15], ["ship_region", "Región", "text", 15],
  ["ship_postal_code", "Código postal", "text", 10], ["ship_country", "País", "text", 15],
];

function field(label, control, errorNode, id) {
  return el("div", { class: "field" }, el("label", { for: id }, label), control, errorNode);
}

function buildRow(products, onChange, onRemove) {
  const select = el("select", { "aria-label": "Producto" }, el("option", { value: "" }, "— elegir producto —"));
  for (const p of products) select.append(el("option", { value: String(p.product_id) }, `${p.product_name} — ${formatMoney(p.unit_price)}`));
  const quantity = el("input", { type: "number", min: 1, max: 32767, step: 1, value: 1, "aria-label": "Cantidad" });
  const discount = el("input", { type: "number", min: 0, max: 100, step: 1, value: 0, "aria-label": "Descuento (%)" });
  const amount = el("span", { class: "muted" }, "—");
  const errors = { product_id: el("p", { class: "field-error", hidden: true }), quantity: el("p", { class: "field-error", hidden: true }), discount: el("p", { class: "field-error", hidden: true }) };
  const remove = el("button", { type: "button", class: "btn", on: { click: () => onRemove(row) } }, "Quitar");
  const node = el("div", { class: "line-row" },
    el("div", {}, select, errors.product_id),
    el("div", {}, quantity, errors.quantity),
    el("div", {}, discount, errors.discount),
    el("div", {}, remove, amount));
  for (const control of [select, quantity, discount]) control.addEventListener("input", onChange);
  const row = { node, select, quantity, discount, amount, errors };
  return row;
}

function readLine(row) {
  return {
    product_id: row.select.value ? Number(row.select.value) : null,
    quantity: row.quantity.value === "" ? Number.NaN : Number(row.quantity.value),
    discount_pct: row.discount.value === "" ? 0 : Number(row.discount.value),
  };
}

export async function openOrderForm({ host, customers, onCreated, onCancel }) {
  clear(host).append(el("div", { class: "panel" }, loadingBox()));
  let products;
  try {
    products = await loadAll("catalog", "/products", { discontinued: "false" });
  } catch (error) {
    clear(host).append(el("div", { class: "panel" }, errorBox(error, () => openOrderForm({ host, customers, onCreated, onCancel }))));
    return;
  }
  const prices = new Map(products.map((p) => [p.product_id, toCents(p.unit_price)]));
  const rows = [];
  const guard = createSubmitGuard();

  const customer = customers.length > 0
    ? el("select", { id: "o-customer" }, el("option", { value: "" }, "— elegir cliente —"), ...customers.map((c) => el("option", { value: c.customer_id }, `${c.company_name} (${c.customer_id})`)))
    : el("input", { id: "o-customer", type: "text", maxlength: 5, placeholder: "Código del cliente" });
  const customerError = el("p", { class: "field-error", hidden: true });
  const linesHost = el("div", {});
  const linesError = el("p", { class: "field-error", hidden: true });
  const total = el("p", { class: "total" }, "Total estimado: 0,00");
  const alertBox = el("div", { "aria-live": "polite" });
  const optionalControls = {};
  const optionalErrors = {};
  const submit = el("button", { type: "submit", class: "btn btn-primary" }, "Crear pedido");
  const addButton = el("button", { type: "button", class: "btn" }, "Añadir línea");

  function readOrder() {
    const order = { customer_id: customer.value.trim().toUpperCase() || null, lines: rows.map(readLine) };
    for (const [name, , type] of OPTIONAL) {
      const raw = optionalControls[name].value.trim();
      order[name] = raw === "" ? null : type === "number" ? Number(raw.replace(",", ".")) : raw;
    }
    return order;
  }

  function refresh() {
    const order = readOrder();
    rows.forEach((row, index) => {
      const price = prices.get(order.lines[index].product_id);
      const line = order.lines[index];
      row.amount.textContent = price === undefined || !Number.isFinite(line.quantity) ? "—" : formatMoney(fromCents(lineCents(price, line.quantity, line.discount_pct)));
    });
    total.textContent = `Total estimado: ${formatMoney(fromCents(estimateTotalCents(order.lines, prices)))}`;
    addButton.disabled = rows.length >= MAX_LINES;
  }

  function setError(node, message) {
    node.hidden = !message;
    node.textContent = message ?? "";
  }

  function showErrors(map) {
    setError(customerError, map.customer_id);
    setError(linesError, map.lines);
    rows.forEach((row, index) => {
      for (const name of Object.keys(row.errors)) setError(row.errors[name], map[`lines.${index}.${name}`]);
    });
    for (const [name] of OPTIONAL) setError(optionalErrors[name], map[name]);
  }

  function addRow() {
    if (rows.length >= MAX_LINES) return;
    const row = buildRow(products, refresh, (target) => {
      rows.splice(rows.indexOf(target), 1);
      target.node.remove();
      showErrors({});
      refresh();
    });
    rows.push(row);
    linesHost.append(row.node);
    refresh();
  }

  async function send(order) {
    try {
      const { data } = await post("orders", "/orders", buildPayload(order));
      onCreated(data);
    } catch (error) {
      const mapped = fieldErrors(error);
      showErrors(mapped);
      const failure = describeSubmitFailure(error);
      const text = failure.text || (Object.keys(mapped).length > 0 ? "Revise los campos marcados." : errorMessage(error));
      alertBox.append(el("div", { class: failure.ambiguous ? "alert alert-warn" : "alert alert-error", role: "alert" }, el("p", {}, text)));
    }
  }

  const form = el("form", { novalidate: true });
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (guard.busy()) return;
    clear(alertBox);
    const order = readOrder();
    const problems = validateOrder(order);
    showErrors(problems);
    if (Object.keys(problems).length > 0) return;
    submit.disabled = true;
    try {
      await guard.run(() => send(order));
    } finally {
      submit.disabled = false;
    }
  });
  addButton.addEventListener("click", addRow);

  const details = el("details", {}, el("summary", {}, "Fecha requerida, flete y datos de envío (opcionales)"));
  const optionalGrid = el("div", { class: "form-grid" });
  for (const [name, label, type, maxlength] of OPTIONAL) {
    optionalControls[name] = el("input", { id: `o-${name}`, type: type === "number" ? "number" : type, step: type === "number" ? 0.01 : null, min: type === "number" ? 0 : null, maxlength });
    optionalErrors[name] = el("p", { class: "field-error", hidden: true });
    optionalGrid.append(field(label, optionalControls[name], optionalErrors[name], `o-${name}`));
  }
  details.append(optionalGrid);

  append(form, [
    alertBox,
    field("Cliente *", customer, customerError, "o-customer"),
    el("h3", {}, "Líneas"), linesHost, linesError, addButton,
    details, total,
    el("div", { class: "actions" }, submit, el("button", { type: "button", class: "btn", on: { click: onCancel } }, "Cancelar")),
  ]);
  form.addEventListener("input", refresh);
  clear(host).append(el("div", { class: "panel" }, el("h2", {}, "Nuevo pedido"), form));
  addRow();
}
