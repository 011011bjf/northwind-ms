import { clear, el } from "./dom.js";
import { watchTheme } from "./prefs.js";

export const PAGES = [
  { id: "catalog", label: "Catálogo", href: "/catalog" },
  { id: "customers", label: "Clientes", href: "/customers" },
  { id: "orders", label: "Pedidos", href: "/orders" },
  { id: "config", label: "Configuración", href: "/config" },
];

export function renderNav(container, currentId) {
  watchTheme(document);
  clear(container);
  for (const page of PAGES) {
    const current = page.id === currentId;
    container.append(el("a", { href: page.href, class: current ? "nav-link current" : "nav-link", "aria-current": current ? "page" : null }, page.label));
  }
}
