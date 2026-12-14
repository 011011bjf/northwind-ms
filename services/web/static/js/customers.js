import { el } from "./common/dom.js";
import { formatText } from "./common/format.js";
import { renderNav } from "./common/nav.js";
import { currentPrefs } from "./common/prefs.js";
import { createResourceView } from "./common/resource.js";

const text = (name, label, maxlength, extra = {}) => ({ name, label, type: "text", maxlength, ...extra });

const customers = {
  key: "customers", singular: "cliente", createdNotice: "Cliente creado.", plural: "clientes", service: "customers", path: "/customers", idField: "customer_id",
  detailTitle: (c) => c.company_name,
  filters: [
    { name: "search", label: "Empresa", type: "text", maxlength: 40, placeholder: "Nombre de la empresa" },
    { name: "country", label: "País", type: "text", maxlength: 15 },
    { name: "city", label: "Ciudad", type: "text", maxlength: 15 },
  ],
  columns: [
    { label: "Código", cell: (c) => c.customer_id }, { label: "Empresa", cell: (c) => c.company_name },
    { label: "Contacto", cell: (c) => formatText(c.contact_name) }, { label: "Ciudad", cell: (c) => formatText(c.city) },
    { label: "País", cell: (c) => formatText(c.country) },
  ],
  detailRows: (c) => [
    ["Código", c.customer_id], ["Empresa", c.company_name], ["Contacto", formatText(c.contact_name)],
    ["Cargo", formatText(c.contact_title)], ["Dirección", formatText(c.address)], ["Ciudad", formatText(c.city)],
    ["Región", formatText(c.region)], ["Código postal", formatText(c.postal_code)], ["País", formatText(c.country)],
    ["Teléfono", formatText(c.phone)],
  ],
  fields: () => [
    text("customer_id", "Código (5 caracteres)", 5, { required: true, createOnly: true }),
    text("company_name", "Empresa", 40, { required: true }),
    text("contact_name", "Contacto", 30), text("contact_title", "Cargo", 30), text("address", "Dirección", 60),
    text("city", "Ciudad", 15), text("region", "Región", 15), text("postal_code", "Código postal", 10),
    text("country", "País", 15), text("phone", "Teléfono", 24),
  ],
};

renderNav(document.getElementById("nav"), "customers");
const view = createResourceView(customers, { prefs: currentPrefs });
document.getElementById("app").append(el("h1", {}, "Clientes"), view.element);
view.load();
