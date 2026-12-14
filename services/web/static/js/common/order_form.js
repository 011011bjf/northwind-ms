// Pedido en preparación (data-model.md): validación, total estimado y cuerpo de la petición.
// Lógica pura, sin DOM, para poder probarla con `node --test`. El total definitivo lo calcula `orders`.

export const MAX_LINES = 100;
const MAX_QUANTITY = 32767;
const OPTIONAL_FIELDS = [
  "required_date", "freight", "ship_name", "ship_address", "ship_city", "ship_region", "ship_postal_code", "ship_country",
];

// Importe de una línea en céntimos: precio × cantidad × (1 − descuento).
export function lineCents(unitPriceCents, quantity, discountPct) {
  return Math.round((unitPriceCents * quantity * (100 - discountPct)) / 100);
}

export function estimateTotalCents(lines, pricesCents) {
  let total = 0;
  for (const line of lines) {
    const price = pricesCents.get(line.product_id);
    if (price === undefined || !Number.isFinite(line.quantity) || !Number.isFinite(line.discount_pct)) continue;
    total += lineCents(price, line.quantity, line.discount_pct);
  }
  return total;
}

function lineErrors(line, index, seen) {
  const errors = {};
  if (line.product_id === null || line.product_id === undefined) {
    errors[`lines.${index}.product_id`] = "Elija un producto.";
  } else if (seen.has(line.product_id)) {
    errors[`lines.${index}.product_id`] = "Este producto ya está en el pedido.";
  }
  seen.add(line.product_id);
  const quantity = line.quantity;
  if (!Number.isInteger(quantity) || quantity < 1 || quantity > MAX_QUANTITY) {
    errors[`lines.${index}.quantity`] = "La cantidad debe ser un entero de 1 o más.";
  }
  const discount = line.discount_pct;
  if (!Number.isInteger(discount) || discount < 0 || discount > 100) {
    errors[`lines.${index}.discount`] = "El descuento debe estar entre 0 y 100 %.";
  }
  return errors;
}

export function validateOrder(order) {
  const errors = {};
  if (!order.customer_id) errors.customer_id = "Elija un cliente.";
  if (order.lines.length === 0) errors.lines = "Añada al menos una línea.";
  if (order.lines.length > MAX_LINES) errors.lines = `Máximo ${MAX_LINES} líneas.`;
  const seen = new Set();
  order.lines.forEach((line, index) => Object.assign(errors, lineErrors(line, index, seen)));
  return errors;
}

export function buildPayload(order) {
  const payload = {
    customer_id: order.customer_id,
    lines: order.lines.map((line) => ({
      product_id: line.product_id,
      quantity: line.quantity,
      discount: line.discount_pct / 100,
    })),
  };
  for (const name of OPTIONAL_FIELDS) {
    const value = typeof order[name] === "string" ? order[name].trim() : order[name];
    if (value !== null && value !== undefined && value !== "") payload[name] = value;
  }
  return payload;
}

// Indicador «envío en curso»: mientras hay un envío, otro se ignora (FR-008).
export function createSubmitGuard() {
  let busy = false;
  return {
    busy: () => busy,
    async run(action) {
      if (busy) return undefined;
      busy = true;
      try {
        return await action();
      } finally {
        busy = false;
      }
    },
  };
}

// Qué decirle a la persona cuando falla el envío. Un fallo sin respuesta de `orders` es ambiguo:
// el pedido pudo crearse (no hay clave de idempotencia), así que se pide comprobar el listado.
export function describeSubmitFailure(error) {
  const ambiguous = error.code === "network" || (error.code === "service_unavailable" && error.service === "orders");
  if (ambiguous) {
    return {
      ambiguous: true,
      text: "No se recibió respuesta del servicio de pedidos. Antes de reenviar, compruebe en el listado si el pedido se creó.",
    };
  }
  if (error.status === 503) {
    return { ambiguous: false, text: `${error.message || "Un servicio no responde."} No se creó el pedido: puede reintentar.` };
  }
  return { ambiguous: false, text: "" };
}
