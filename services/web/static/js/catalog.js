import { loadAll } from "./common/api.js";
import { clear, el } from "./common/dom.js";
import { showError } from "./common/errors.js";
import { formatMoney, formatText } from "./common/format.js";
import { renderNav } from "./common/nav.js";
import { currentPrefs } from "./common/prefs.js";
import { createResourceView } from "./common/resource.js";

const lookups = { categories: [], suppliers: [] };
const nameOf = (list, idField, nameField, id) => list.find((item) => item[idField] === id)?.[nameField] ?? String(id);
const options = (list, idField, nameField) => list.map((item) => ({ value: item[idField], label: item[nameField] }));

async function loadLookups() {
  const [categories, suppliers] = await Promise.all([
    loadAll("catalog", "/categories"),
    loadAll("catalog", "/suppliers"),
  ]);
  lookups.categories = categories;
  lookups.suppliers = suppliers;
}

const ctx = { prefs: currentPrefs };

const text = (name, label, maxlength, extra = {}) => ({ name, label, type: "text", maxlength, ...extra });
const count = (name, label) => ({ name, label, type: "number", integer: true, min: 0, max: 32767, step: 1 });

const products = {
  key: "products", singular: "producto", createdNotice: "Producto creado.", plural: "productos", service: "catalog", path: "/products", idField: "product_id",
  detailTitle: (item) => item.product_name,
  defaults: { unit_price: 0, units_in_stock: 0, units_on_order: 0, reorder_level: 0, discontinued: false },
  filters: [
    { name: "category_id", label: "Categoría", type: "select", options: () => options(lookups.categories, "category_id", "category_name") },
    { name: "supplier_id", label: "Proveedor", type: "select", options: () => options(lookups.suppliers, "supplier_id", "company_name") },
    { name: "discontinued", label: "Estado", type: "select", options: () => [{ value: "false", label: "Activos" }, { value: "true", label: "Descontinuados" }] },
  ],
  columns: [
    { label: "Producto", cell: (p) => p.product_name },
    { label: "Categoría", cell: (p) => nameOf(lookups.categories, "category_id", "category_name", p.category_id) },
    { label: "Proveedor", cell: (p) => nameOf(lookups.suppliers, "supplier_id", "company_name", p.supplier_id) },
    { label: "Precio", numeric: true, cell: (p) => formatMoney(p.unit_price) },
    { label: "Existencias", numeric: true, cell: (p) => String(p.units_in_stock) },
    { label: "Estado", cell: (p) => el("span", { class: p.discontinued ? "badge badge-warn" : "badge badge-ok" }, p.discontinued ? "Descontinuado" : "Activo") },
  ],
  detailRows: (p) => [
    ["Producto", p.product_name],
    ["Categoría", p.category ? p.category.category_name : nameOf(lookups.categories, "category_id", "category_name", p.category_id)],
    ["Proveedor", p.supplier ? p.supplier.company_name : nameOf(lookups.suppliers, "supplier_id", "company_name", p.supplier_id)],
    ["Cantidad por unidad", formatText(p.quantity_per_unit)],
    ["Precio unitario", formatMoney(p.unit_price)],
    ["Existencias", String(p.units_in_stock)],
    ["En pedido", String(p.units_on_order)],
    ["Nivel de reposición", String(p.reorder_level)],
    ["Estado", p.discontinued ? "Descontinuado" : "Activo"],
  ],
  fields: () => [
    text("product_name", "Nombre", 40, { required: true }),
    { name: "category_id", label: "Categoría", type: "select", numeric: true, required: true, options: options(lookups.categories, "category_id", "category_name") },
    { name: "supplier_id", label: "Proveedor", type: "select", numeric: true, required: true, options: options(lookups.suppliers, "supplier_id", "company_name") },
    text("quantity_per_unit", "Cantidad por unidad", 20),
    { name: "unit_price", label: "Precio unitario", type: "number", min: 0, step: 0.01 },
    count("units_in_stock", "Existencias"),
    count("units_on_order", "En pedido"),
    count("reorder_level", "Nivel de reposición"),
    { name: "discontinued", label: "Descontinuado", type: "checkbox" },
  ],
};

const categories = {
  key: "categories", singular: "categoría", createdNotice: "Categoría creada.", plural: "categorías", service: "catalog", path: "/categories", idField: "category_id",
  detailTitle: (item) => item.category_name,
  columns: [{ label: "Nombre", cell: (c) => c.category_name }, { label: "Descripción", cell: (c) => formatText(c.description) }],
  detailRows: (c) => [["Nombre", c.category_name], ["Descripción", formatText(c.description)]],
  fields: () => [text("category_name", "Nombre", 15, { required: true }), { name: "description", label: "Descripción", type: "textarea" }],
  onChanged: loadLookups,
};

const supplierFields = () => [
  text("company_name", "Empresa", 40, { required: true }),
  text("contact_name", "Contacto", 30), text("contact_title", "Cargo", 30), text("address", "Dirección", 60),
  text("city", "Ciudad", 15), text("region", "Región", 15), text("postal_code", "Código postal", 10),
  text("country", "País", 15), text("phone", "Teléfono", 24),
];

const suppliers = {
  key: "suppliers", singular: "proveedor", createdNotice: "Proveedor creado.", plural: "proveedores", service: "catalog", path: "/suppliers", idField: "supplier_id",
  detailTitle: (item) => item.company_name,
  columns: [
    { label: "Empresa", cell: (s) => s.company_name }, { label: "Contacto", cell: (s) => formatText(s.contact_name) },
    { label: "Ciudad", cell: (s) => formatText(s.city) }, { label: "País", cell: (s) => formatText(s.country) },
  ],
  detailRows: (s) => [
    ["Empresa", s.company_name], ["Contacto", formatText(s.contact_name)], ["Cargo", formatText(s.contact_title)],
    ["Dirección", formatText(s.address)], ["Ciudad", formatText(s.city)], ["Región", formatText(s.region)],
    ["Código postal", formatText(s.postal_code)], ["País", formatText(s.country)], ["Teléfono", formatText(s.phone)],
  ],
  fields: supplierFields,
  onChanged: loadLookups,
};

const TABS = [["products", "Productos", products], ["categories", "Categorías", categories], ["suppliers", "Proveedores", suppliers]];

function mount() {
  const app = document.getElementById("app");
  renderNav(document.getElementById("nav"), "catalog");
  const tablist = el("div", { class: "tabs", role: "tablist" });
  const body = el("div", {});
  const views = new Map();

  function select(key) {
    for (const button of tablist.children) button.setAttribute("aria-selected", String(button.dataset.tab === key));
    clear(body);
    if (!views.has(key)) {
      const definition = TABS.find(([id]) => id === key)[2];
      views.set(key, createResourceView(definition, ctx));
    }
    const view = views.get(key);
    body.append(view.element);
    view.load();
  }

  for (const [key, label] of TABS) {
    tablist.append(el("button", { type: "button", class: "tab", role: "tab", "data-tab": key, on: { click: () => select(key) } }, label));
  }
  app.append(el("h1", {}, "Catálogo"), tablist, body);

  async function start() {
    try {
      await loadLookups();
      select("products");
    } catch (error) {
      showError(body, error, start);
    }
  }
  start();
}

mount();
