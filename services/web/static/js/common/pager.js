import { clear, el } from "./dom.js";

export function pageInfo({ total, limit, offset }) {
  const pages = Math.max(1, Math.ceil(total / limit));
  const page = Math.min(pages, Math.floor(offset / limit) + 1);
  return {
    page,
    pages,
    from: total === 0 ? 0 : offset + 1,
    to: Math.min(total, offset + limit),
    hasPrev: offset > 0,
    hasNext: offset + limit < total,
  };
}

export function renderPager(container, state, onChange) {
  clear(container);
  const info = pageInfo(state);
  container.append(
    el("span", { class: "muted" }, `${info.from}–${info.to} de ${state.total}`),
    el("button", { type: "button", class: "btn", disabled: !info.hasPrev, on: { click: () => onChange(Math.max(0, state.offset - state.limit)) } }, "Anterior"),
    el("span", {}, `Página ${info.page} de ${info.pages}`),
    el("button", { type: "button", class: "btn", disabled: !info.hasNext, on: { click: () => onChange(state.offset + state.limit) } }, "Siguiente"),
  );
}
