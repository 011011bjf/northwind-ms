// Formularios: conversión de lo escrito a un cuerpo de petición, PATCH con lo cambiado y errores por campo.
import { append, clear, el } from "./dom.js";
import { errorMessage, fieldErrors } from "./errors.js";

const isBlank = (value) => value === null || value === undefined || value === "";

export function readValue(field, raw) {
  if (field.type === "checkbox") return Boolean(raw);
  const text = typeof raw === "string" ? raw.trim() : raw;
  if (isBlank(text)) return null;
  if (field.type === "number") return Number(String(text).replace(",", "."));
  if (field.type === "select" && field.numeric) return Number(text);
  return text;
}

export function readValues(fields, raws) {
  const values = {};
  for (const field of fields) values[field.name] = readValue(field, raws[field.name]);
  return values;
}

const normalize = (value) => (isBlank(value) ? null : value);

// Solo los campos que cambiaron: el PATCH nunca envía lo que no se tocó ni el código de un cliente.
export function changedFields(fields, initial, current) {
  const changes = {};
  for (const field of fields) {
    if (field.createOnly) continue;
    if (normalize(initial[field.name]) !== normalize(current[field.name])) {
      changes[field.name] = normalize(current[field.name]);
    }
  }
  return changes;
}

// Cuerpo de un alta: se omiten los campos vacíos para que el servicio aplique sus valores predeterminados.
export function createBody(values) {
  return Object.fromEntries(Object.entries(values).filter(([, value]) => value !== null));
}

export function validateValues(fields, values, mode) {
  const errors = {};
  for (const field of fields) {
    if (mode === "edit" && field.createOnly) continue;
    const value = values[field.name];
    if (field.required && isBlank(value) && field.type !== "checkbox") {
      errors[field.name] = "Este campo es obligatorio.";
    } else if (field.type === "number" && value !== null) {
      if (Number.isNaN(value)) errors[field.name] = "Debe ser un número.";
      else if (field.integer && !Number.isInteger(value)) errors[field.name] = "Debe ser un número entero.";
      else if (field.min !== undefined && value < field.min) errors[field.name] = `Debe ser como mínimo ${field.min}.`;
      else if (field.max !== undefined && value > field.max) errors[field.name] = `Debe ser como máximo ${field.max}.`;
    }
  }
  return errors;
}

function buildControl(field, id, value, mode) {
  const locked = mode === "edit" && field.createOnly;
  const base = { id, name: field.name, required: field.required, disabled: locked, "aria-describedby": `${id}-error` };
  if (field.type === "textarea") return el("textarea", { ...base, rows: 3, maxlength: field.maxlength }, value ?? "");
  if (field.type === "checkbox") return el("input", { ...base, type: "checkbox", checked: Boolean(value) });
  if (field.type === "select") {
    const select = el("select", base, el("option", { value: "" }, "— elegir —"));
    for (const option of field.options ?? []) {
      select.append(el("option", { value: String(option.value), selected: String(option.value) === String(value ?? "") }, option.label));
    }
    return select;
  }
  return el("input", {
    ...base,
    type: field.type === "number" ? "number" : field.type === "date" ? "date" : "text",
    step: field.step,
    min: field.min,
    max: field.max,
    maxlength: field.maxlength,
    value: value ?? "",
  });
}

function rawOf(control, field) {
  return field.type === "checkbox" ? control.checked : control.value;
}

/**
 * Crea un formulario. `onSubmit(values)` devuelve una promesa; si falla con un error de la API,
 * el error se muestra junto al campo (o arriba si no es de un campo) y lo escrito se conserva.
 * `onReload` se ofrece cuando el dato cambió en otro sitio (412).
 */
export function createForm({ fields, initial = {}, mode, submitLabel, onSubmit, onCancel, onReload }) {
  const form = el("form", { novalidate: true });
  const alertBox = el("div", { "aria-live": "polite" });
  const grid = el("div", { class: "form-grid" });
  const controls = {};
  const errorNodes = {};

  fields.forEach((field, index) => {
    const id = `f-${field.name}-${index}`;
    controls[field.name] = buildControl(field, id, initial[field.name], mode);
    errorNodes[field.name] = el("p", { class: "field-error", id: `${id}-error`, hidden: true });
    const wrap = field.type === "checkbox"
      ? el("div", { class: "field" }, el("label", { for: id }, controls[field.name], ` ${field.label}`), errorNodes[field.name])
      : el("div", { class: "field" }, el("label", { for: id }, field.required ? `${field.label} *` : field.label), controls[field.name], errorNodes[field.name]);
    grid.append(wrap);
  });

  const submit = el("button", { type: "submit", class: "btn btn-primary" }, submitLabel);
  const actions = el("div", { class: "actions" }, submit);
  if (onCancel) actions.append(el("button", { type: "button", class: "btn", on: { click: onCancel } }, "Cancelar"));
  append(form, [alertBox, grid, actions]);

  function showErrors(errors) {
    for (const field of fields) {
      const message = errors[field.name];
      errorNodes[field.name].hidden = !message;
      errorNodes[field.name].textContent = message ?? "";
      controls[field.name].setAttribute("aria-invalid", message ? "true" : "false");
    }
  }

  function setBusy(busy) {
    submit.disabled = busy;
    form.setAttribute("aria-busy", String(busy));
  }

  function showGeneral(error) {
    clear(alertBox);
    const box = el("div", { class: "alert alert-error", role: "alert" }, el("p", {}, errorMessage(error)));
    if (error.code === "version_mismatch" && onReload) {
      box.append(el("button", { type: "button", class: "btn", on: { click: onReload } }, "Recargar"));
    }
    alertBox.append(box);
  }

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (submit.disabled) return;
    clear(alertBox);
    const raws = Object.fromEntries(fields.map((field) => [field.name, rawOf(controls[field.name], field)]));
    const values = readValues(fields, raws);
    const problems = validateValues(fields, values, mode);
    showErrors(problems);
    if (Object.keys(problems).length > 0) return;
    setBusy(true);
    try {
      await onSubmit(values);
    } catch (error) {
      const mapped = fieldErrors(error);
      showErrors(mapped);
      const onlyFields = Object.keys(mapped).length > 0 && Object.keys(mapped).every((name) => name in controls);
      if (!onlyFields) showGeneral(error);
      else showGeneral({ code: "validation_error" });
    } finally {
      setBusy(false);
    }
  });

  return { element: form, setBusy };
}
