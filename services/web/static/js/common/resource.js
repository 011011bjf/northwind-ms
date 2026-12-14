// Vista genérica de un recurso: listado paginado con filtros, detalle, alta y edición.
import { get, getData, patch, post } from "./api.js";
import { append, clear, el } from "./dom.js";
import { emptyBox, errorBox, loadingBox, showError } from "./errors.js";
import { changedFields, createBody, createForm } from "./forms.js";
import { renderPager } from "./pager.js";

function filterControl(filter, ctx) {
  const id = `flt-${filter.name}`;
  if (filter.type === "select") {
    const select = el("select", { id, name: filter.name }, el("option", { value: "" }, "Todos"));
    for (const option of filter.options(ctx)) select.append(el("option", { value: String(option.value) }, option.label));
    return { id, control: select };
  }
  return { id, control: el("input", { id, name: filter.name, type: "text", maxlength: filter.maxlength, placeholder: filter.placeholder }) };
}

export function createResourceView(def, ctx) {
  const state = { offset: 0, filters: {} };
  const root = el("section", { class: "resource" });
  const toolbar = el("div", { class: "toolbar" });
  const listArea = el("div", { class: "panel" });
  const tableHost = el("div", { class: "table-wrap" });
  const pagerHost = el("div", { class: "pager" });
  const side = el("div", {});
  const detailPath = (id) => `${def.path}/${encodeURIComponent(id)}`;

  append(listArea, [tableHost, pagerHost]);
  append(root, [toolbar, listArea, side]);

  function buildToolbar() {
    clear(toolbar);
    const form = el("form", { class: "toolbar grow", novalidate: true });
    const controls = [];
    for (const filter of def.filters ?? []) {
      const { id, control } = filterControl(filter, ctx);
      controls.push([filter, control]);
      form.append(el("div", {}, el("label", { for: id }, filter.label), control));
    }
    if (controls.length > 0) {
      form.append(
        el("button", { type: "submit", class: "btn" }, "Filtrar"),
        el("button", { type: "button", class: "btn", on: { click: () => { for (const [, c] of controls) c.value = ""; apply(controls); } } }, "Limpiar"),
      );
      form.addEventListener("submit", (event) => { event.preventDefault(); apply(controls); });
    }
    toolbar.append(form);
    if (def.fields) toolbar.append(el("button", { type: "button", class: "btn btn-primary", on: { click: showCreate } }, `Nuevo (${def.singular})`));
  }

  function apply(controls) {
    state.filters = Object.fromEntries(controls.map(([filter, control]) => [filter.name, control.value.trim()]));
    state.offset = 0;
    loadList();
  }

  async function loadList() {
    clear(tableHost).append(loadingBox());
    clear(pagerHost);
    try {
      const limit = ctx.prefs().pageSize;
      const data = await getData(def.service, def.path, { limit, offset: state.offset, ...state.filters });
      renderList(data, limit);
    } catch (error) {
      showError(tableHost, error, loadList);
    }
  }

  function renderList(data, limit) {
    clear(tableHost);
    if (data.items.length === 0) {
      tableHost.append(emptyBox(`No hay ${def.plural} que coincidan.`));
      return;
    }
    const head = el("tr", {}, ...def.columns.map((c) => el("th", { class: c.numeric ? "num" : null, scope: "col" }, c.label)), el("th", { scope: "col" }, ""));
    const rows = data.items.map((item) =>
      el("tr", {},
        ...def.columns.map((c) => el("td", { class: c.numeric ? "num" : null }, c.cell(item, ctx))),
        el("td", {}, el("button", { type: "button", class: "btn-link", on: { click: () => showDetail(item[def.idField]) } }, "Ver")),
      ),
    );
    tableHost.append(el("table", {}, el("thead", {}, head), el("tbody", {}, ...rows)));
    renderPager(pagerHost, { total: data.total, limit, offset: state.offset }, (offset) => { state.offset = offset; loadList(); });
  }

  async function showDetail(id, notice) {
    clear(side).append(el("div", { class: "panel" }, loadingBox()));
    try {
      const { data, etag } = await get(def.service, detailPath(id));
      const facts = el("dl", { class: "facts" });
      for (const [label, value] of def.detailRows(data, ctx)) facts.append(el("dt", {}, label), el("dd", {}, value));
      const actions = el("div", { class: "actions" });
      if (def.fields) actions.append(el("button", { type: "button", class: "btn btn-primary", on: { click: () => showEdit(data, etag) } }, "Editar"));
      actions.append(el("button", { type: "button", class: "btn", on: { click: () => clear(side) } }, "Cerrar"));
      clear(side).append(el("div", { class: "panel" }, el("h2", {}, def.detailTitle(data)), notice ? el("p", { class: "alert alert-ok" }, notice) : null, facts, actions));
    } catch (error) {
      clear(side).append(el("div", { class: "panel" }, errorBox(error, () => showDetail(id))));
    }
  }

  function showForm(title, formHandle) {
    clear(side).append(el("div", { class: "panel" }, el("h2", {}, title), formHandle.element));
  }

  function showCreate() {
    const form = createForm({
      fields: def.fields(ctx),
      initial: def.defaults ?? {},
      mode: "create",
      submitLabel: "Crear",
      onCancel: () => clear(side),
      onSubmit: async (values) => {
        const { data } = await post(def.service, def.path, createBody(values));
        await afterWrite(data[def.idField], def.createdNotice);
      },
    });
    showForm(`Nuevo (${def.singular})`, form);
  }

  function showEdit(item, etag) {
    const id = item[def.idField];
    const fields = def.fields(ctx);
    const form = createForm({
      fields,
      initial: item,
      mode: "edit",
      submitLabel: "Guardar cambios",
      onCancel: () => showDetail(id),
      onReload: () => showDetail(id),
      onSubmit: async (values) => {
        const changes = changedFields(fields, item, values);
        if (Object.keys(changes).length === 0) {
          await showDetail(id, "No había cambios que guardar.");
          return;
        }
        await patch(def.service, detailPath(id), changes, etag);
        await afterWrite(id, "Cambios guardados.");
      },
    });
    showForm(`Editar: ${def.detailTitle(item)}`, form);
  }

  async function afterWrite(id, notice) {
    if (def.onChanged) await def.onChanged();
    loadList();
    await showDetail(id, notice);
  }

  buildToolbar();
  return { element: root, load: loadList };
}
