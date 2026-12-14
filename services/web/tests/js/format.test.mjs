import test from "node:test";
import assert from "node:assert/strict";
import { formatMoney, formatDate, toCents, fromCents } from "../../static/js/common/format.js";

test("formatMoney usa dos decimales, coma decimal y punto de millares", () => {
  assert.equal(formatMoney(0), "0,00");
  assert.equal(formatMoney(18), "18,00");
  assert.equal(formatMoney(1234.5), "1.234,50");
  assert.equal(formatMoney(1234567.891), "1.234.567,89");
  assert.equal(formatMoney(-12.3), "-12,30");
});

test("formatMoney muestra un guion cuando no hay valor", () => {
  assert.equal(formatMoney(null), "—");
  assert.equal(formatMoney(undefined), "—");
  assert.equal(formatMoney("abc"), "—");
});

test("formatDate respeta los tres formatos", () => {
  assert.equal(formatDate("2026-12-05", "dd/mm/aaaa"), "05/12/2026");
  assert.equal(formatDate("2026-12-05", "aaaa-mm-dd"), "2026-12-05");
  assert.equal(formatDate("2026-12-05", "largo"), "5 de diciembre de 2026");
});

test("formatDate tolera fechas con hora y valores vacíos o inválidos", () => {
  assert.equal(formatDate("2026-01-31T10:00:00", "dd/mm/aaaa"), "31/01/2026");
  assert.equal(formatDate(null, "dd/mm/aaaa"), "—");
  assert.equal(formatDate("no es fecha", "dd/mm/aaaa"), "—");
  assert.equal(formatDate("2026-13-40", "dd/mm/aaaa"), "—");
});

test("formatDate usa el formato predeterminado si el formato es desconocido", () => {
  assert.equal(formatDate("2026-12-05", "raro"), "05/12/2026");
});

test("toCents y fromCents no pierden céntimos", () => {
  assert.equal(toCents(0.1 + 0.2), 30);
  assert.equal(toCents("18.40"), 1840);
  assert.equal(toCents(19.999), 2000);
  assert.equal(fromCents(1840), 18.4);
});
