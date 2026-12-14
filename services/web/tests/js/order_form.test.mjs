import test from "node:test";
import assert from "node:assert/strict";
import {
  MAX_LINES, lineCents, estimateTotalCents, validateOrder, buildPayload, createSubmitGuard, describeSubmitFailure,
} from "../../static/js/common/order_form.js";

const line = (extra = {}) => ({ product_id: 1, quantity: 1, discount_pct: 0, ...extra });
const order = (extra = {}) => ({ customer_id: "ALFKI", lines: [line()], ...extra });

test("el importe de una línea se calcula en céntimos enteros", () => {
  assert.equal(lineCents(1840, 3, 10), 4968);
  assert.equal(lineCents(10, 3, 0), 30);
  assert.equal(lineCents(1999, 1, 0), 1999);
  assert.equal(lineCents(1000, 1, 100), 0);
});

test("el total estimado suma las líneas sin errores de coma flotante", () => {
  const prices = new Map([[1, 1840], [2, 10], [3, 20]]);
  const lines = [line({ product_id: 1, quantity: 3, discount_pct: 10 }), line({ product_id: 2, quantity: 3 }), line({ product_id: 3, quantity: 1 })];
  assert.equal(estimateTotalCents(lines, prices), 4968 + 30 + 20);
});

test("las líneas sin producto o sin precio conocido no suman", () => {
  const prices = new Map([[1, 500]]);
  assert.equal(estimateTotalCents([line({ product_id: null }), line({ product_id: 9 }), line({ product_id: 1, quantity: 2 })], prices), 1000);
});

test("un pedido válido no tiene errores", () => {
  assert.deepEqual(validateOrder(order()), {});
  assert.deepEqual(validateOrder(order({ lines: [line({ product_id: 1 }), line({ product_id: 2, quantity: 5, discount_pct: 15 })] })), {});
});

test("exige cliente y de 1 a 100 líneas", () => {
  assert.equal(validateOrder(order({ customer_id: null })).customer_id, "Elija un cliente.");
  assert.equal(validateOrder(order({ lines: [] })).lines, "Añada al menos una línea.");
  const many = Array.from({ length: MAX_LINES + 1 }, (_, i) => line({ product_id: i + 1 }));
  assert.equal(validateOrder(order({ lines: many })).lines, `Máximo ${MAX_LINES} líneas.`);
  const exact = Array.from({ length: MAX_LINES }, (_, i) => line({ product_id: i + 1 }));
  assert.deepEqual(validateOrder(order({ lines: exact })), {});
});

test("cada línea inválida se señala con su propio campo", () => {
  const errors = validateOrder(order({
    lines: [
      line({ product_id: null }),
      line({ product_id: 2, quantity: 0 }),
      line({ product_id: 3, quantity: 1.5 }),
      line({ product_id: 4, discount_pct: 101 }),
      line({ product_id: 5, discount_pct: -1 }),
      line({ product_id: 6, quantity: NaN }),
    ],
  }));
  assert.equal(errors["lines.0.product_id"], "Elija un producto.");
  assert.equal(errors["lines.1.quantity"], "La cantidad debe ser un entero de 1 o más.");
  assert.equal(errors["lines.2.quantity"], "La cantidad debe ser un entero de 1 o más.");
  assert.equal(errors["lines.3.discount"], "El descuento debe estar entre 0 y 100 %.");
  assert.equal(errors["lines.4.discount"], "El descuento debe estar entre 0 y 100 %.");
  assert.equal(errors["lines.5.quantity"], "La cantidad debe ser un entero de 1 o más.");
});

test("no se admiten productos repetidos", () => {
  const errors = validateOrder(order({ lines: [line({ product_id: 7 }), line({ product_id: 8 }), line({ product_id: 7 })] }));
  assert.equal(errors["lines.2.product_id"], "Este producto ya está en el pedido.");
  assert.equal(errors["lines.0.product_id"], undefined);
});

test("el cuerpo convierte el descuento a fracción y omite lo opcional vacío", () => {
  const payload = buildPayload(order({
    lines: [line({ product_id: 3, quantity: 4, discount_pct: 15 })],
    required_date: "2027-01-10", freight: 12.5, ship_name: "  ", ship_city: "Quito",
  }));
  assert.deepEqual(payload, {
    customer_id: "ALFKI",
    lines: [{ product_id: 3, quantity: 4, discount: 0.15 }],
    required_date: "2027-01-10", freight: 12.5, ship_city: "Quito",
  });
});

test("un segundo envío mientras hay uno en curso se ignora; después se puede volver a enviar", async () => {
  const guard = createSubmitGuard();
  let calls = 0;
  let release;
  const first = guard.run(() => { calls += 1; return new Promise((resolve) => { release = resolve; }); });
  assert.equal(guard.busy(), true);
  assert.equal(await guard.run(async () => { calls += 1; }), undefined);
  release("hecho");
  assert.equal(await first, "hecho");
  assert.equal(calls, 1);
  assert.equal(guard.busy(), false);
  await guard.run(async () => { calls += 1; });
  assert.equal(calls, 2);
});

test("el indicador se libera aunque el envío falle", async () => {
  const guard = createSubmitGuard();
  await assert.rejects(guard.run(async () => { throw new Error("falló"); }));
  assert.equal(guard.busy(), false);
});

test("un fallo sin respuesta de pedidos es ambiguo y pide comprobar el listado", () => {
  assert.equal(describeSubmitFailure({ code: "network" }).ambiguous, true);
  assert.equal(describeSubmitFailure({ code: "service_unavailable", service: "orders", status: 503 }).ambiguous, true);
  assert.match(describeSubmitFailure({ code: "network" }).text, /compruebe en el listado/);
});

test("un 503 por una dependencia caída garantiza que no se creó nada", () => {
  const failure = describeSubmitFailure({ code: "dependency_unavailable", status: 503, message: "El servicio de clientes no responde." });
  assert.equal(failure.ambiguous, false);
  assert.match(failure.text, /No se creó el pedido/);
  assert.equal(describeSubmitFailure({ code: "validation_error", status: 422 }).text, "");
});
