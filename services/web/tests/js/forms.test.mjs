import test from "node:test";
import assert from "node:assert/strict";
import { readValue, readValues, changedFields, createBody, validateValues } from "../../static/js/common/forms.js";
import { fieldErrors, translateDetail, errorMessage } from "../../static/js/common/errors.js";

const FIELDS = [
  { name: "customer_id", type: "text", required: true, createOnly: true },
  { name: "company_name", type: "text", required: true },
  { name: "phone", type: "text" },
  { name: "unit_price", type: "number", min: 0 },
  { name: "units", type: "number", integer: true, min: 0, max: 100 },
  { name: "category_id", type: "select", numeric: true, required: true },
  { name: "discontinued", type: "checkbox" },
];

test("los campos vacíos opcionales pasan a null y los números a Number", () => {
  const values = readValues(FIELDS, {
    customer_id: " ALFKI ", company_name: "Empresa", phone: "   ", unit_price: "18,5", units: "", category_id: "3", discontinued: true,
  });
  assert.deepEqual(values, {
    customer_id: "ALFKI", company_name: "Empresa", phone: null, unit_price: 18.5, units: null, category_id: 3, discontinued: true,
  });
});

test("un número ilegible se marca como NaN para avisar junto al campo", () => {
  assert.ok(Number.isNaN(readValue({ type: "number" }, "abc")));
});

test("el PATCH envía solo los campos cambiados y nunca el código del cliente", () => {
  const initial = { customer_id: "ALFKI", company_name: "Empresa", phone: "123", unit_price: 5, units: 2, category_id: 1, discontinued: false };
  const current = { ...initial, customer_id: "OTRO1", phone: "999", discontinued: true };
  assert.deepEqual(changedFields(FIELDS, initial, current), { phone: "999", discontinued: true });
});

test("vaciar un campo opcional se envía como null; vacío frente a null no cuenta como cambio", () => {
  const initial = { company_name: "E", phone: "123", unit_price: null };
  assert.deepEqual(changedFields(FIELDS, initial, { company_name: "E", phone: null, unit_price: null }), { phone: null });
  assert.deepEqual(changedFields(FIELDS, { phone: "" }, { phone: null }), {});
});

test("el alta omite los campos vacíos para que el servicio aplique sus valores", () => {
  assert.deepEqual(createBody({ a: "x", b: null, c: false, d: 0 }), { a: "x", c: false, d: 0 });
});

test("la validación local avisa de obligatorios, números, enteros y rangos", () => {
  const values = { customer_id: null, company_name: null, phone: null, unit_price: -1, units: 2.5, category_id: null, discontinued: false };
  const errors = validateValues(FIELDS, values, "create");
  assert.equal(errors.customer_id, "Este campo es obligatorio.");
  assert.equal(errors.company_name, "Este campo es obligatorio.");
  assert.equal(errors.category_id, "Este campo es obligatorio.");
  assert.equal(errors.unit_price, "Debe ser como mínimo 0.");
  assert.equal(errors.units, "Debe ser un número entero.");
  assert.equal(validateValues(FIELDS, { ...values, units: 500 }, "create").units, "Debe ser como máximo 100.");
  assert.equal(validateValues(FIELDS, { ...values, units: NaN }, "create").units, "Debe ser un número.");
});

test("al editar no se exige el código del cliente", () => {
  const errors = validateValues(FIELDS, { customer_id: null, company_name: "E", category_id: 1 }, "edit");
  assert.equal(errors.customer_id, undefined);
});

test("los details de un error se asocian a su campo y se traducen", () => {
  const error = {
    code: "validation_error",
    details: [
      { field: "company_name", message: "String should have at most 40 characters" },
      { field: "lines.2.product_id", message: "El producto indicado no existe." },
      { field: "company_name", message: "segundo aviso ignorado" },
    ],
  };
  assert.deepEqual(fieldErrors(error), {
    company_name: "Máximo 40 caracteres.",
    "lines.2.product_id": "El producto indicado no existe.",
  });
  assert.deepEqual(fieldErrors({ details: undefined }), {});
  assert.deepEqual(fieldErrors(null), {});
});

test("los mensajes de pydantic más comunes salen en español y el resto se respeta", () => {
  assert.equal(translateDetail("Field required"), "Este campo es obligatorio.");
  assert.equal(translateDetail("Input should be greater than or equal to 1"), "Debe ser como mínimo 1.");
  assert.equal(translateDetail("List should have at least 1 item after validation, not 0"), "Añada al menos una línea.");
  assert.equal(translateDetail("Ya existe una categoría con ese nombre."), "Ya existe una categoría con ese nombre.");
});

test("el conflicto concurrente y los duplicados tienen un mensaje claro", () => {
  assert.match(errorMessage({ code: "version_mismatch" }), /cambió/);
  assert.equal(errorMessage({ code: "conflict", message: "Ya existe una categoría con ese nombre." }), "Ya existe una categoría con ese nombre.");
  assert.match(errorMessage({ code: "network" }), /conectar/);
  assert.equal(errorMessage({ code: "service_unavailable", message: "El servicio de clientes no responde." }), "El servicio de clientes no responde.");
});
