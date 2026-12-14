// Construcción de nodos del DOM. Todo texto entra como nodo de texto: nunca se interpreta como marcado.

const PLAIN_ATTRS = new Set([
  "class", "id", "type", "for", "name", "placeholder", "min", "max", "step", "maxlength", "title",
  "colspan", "role", "autocomplete", "rows", "scope", "novalidate", "aria-label", "aria-live",
  "aria-current", "aria-selected", "aria-busy", "aria-describedby", "aria-invalid", "inputmode",
]);
const BOOLEAN_PROPS = new Set(["disabled", "checked", "selected", "required", "readOnly", "hidden", "multiple"]);

function safeHref(value) {
  return typeof value === "string" && value.startsWith("/") && !value.startsWith("//");
}

export function append(node, children) {
  for (const child of [children].flat(Infinity)) {
    if (child === null || child === undefined || child === false) continue;
    node.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  return node;
}

export function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(attrs ?? {})) {
    if (value === null || value === undefined || value === false) continue;
    if (name === "on") {
      for (const [eventName, handler] of Object.entries(value)) node.addEventListener(eventName, handler);
    } else if (name === "value") {
      node.value = String(value);
    } else if (name === "href") {
      if (safeHref(value)) node.setAttribute("href", value);
    } else if (BOOLEAN_PROPS.has(name)) {
      node[name] = Boolean(value);
    } else if (PLAIN_ATTRS.has(name) || name.startsWith("data-")) {
      node.setAttribute(name, value === true ? "" : String(value));
    }
  }
  return append(node, children);
}

export function clear(node) {
  node.replaceChildren();
  return node;
}
