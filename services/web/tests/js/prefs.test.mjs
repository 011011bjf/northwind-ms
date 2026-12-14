import test from "node:test";
import assert from "node:assert/strict";
import { DEFAULTS, PAGE_SIZES, parsePrefs, loadPrefs, savePrefs, STORAGE_KEY } from "../../static/js/common/prefs.js";

const memory = () => {
  const data = new Map();
  return {
    getItem: (k) => (data.has(k) ? data.get(k) : null),
    setItem: (k, v) => void data.set(k, String(v)),
    data,
  };
};

test("los valores predeterminados son los de data-model", () => {
  assert.deepEqual(DEFAULTS, { pageSize: 20, dateFormat: "dd/mm/aaaa", theme: "claro" });
  assert.deepEqual(PAGE_SIZES, [10, 20, 50, 100]);
});

test("un JSON válido se respeta", () => {
  const prefs = parsePrefs(JSON.stringify({ pageSize: 50, dateFormat: "largo", theme: "oscuro" }));
  assert.deepEqual(prefs, { pageSize: 50, dateFormat: "largo", theme: "oscuro" });
});

test("cada campo inválido toma su valor predeterminado sin descartar los demás", () => {
  const prefs = parsePrefs(JSON.stringify({ pageSize: 7, dateFormat: "aaaa-mm-dd", theme: "azul" }));
  assert.deepEqual(prefs, { pageSize: 20, dateFormat: "aaaa-mm-dd", theme: "claro" });
});

test("campos ausentes, tipos erróneos o JSON roto usan los predeterminados", () => {
  assert.deepEqual(parsePrefs("{}"), DEFAULTS);
  assert.deepEqual(parsePrefs("no es json"), DEFAULTS);
  assert.deepEqual(parsePrefs(null), DEFAULTS);
  assert.deepEqual(parsePrefs("[1,2]"), DEFAULTS);
  assert.equal(parsePrefs(JSON.stringify({ pageSize: "50" })).pageSize, 20);
});

test("loadPrefs y savePrefs usan la clave northwind.prefs", () => {
  const storage = memory();
  assert.equal(STORAGE_KEY, "northwind.prefs");
  assert.deepEqual(loadPrefs(storage), DEFAULTS);
  assert.equal(savePrefs(storage, { pageSize: 10, dateFormat: "largo", theme: "oscuro" }), true);
  assert.deepEqual(loadPrefs(storage), { pageSize: 10, dateFormat: "largo", theme: "oscuro" });
});

test("savePrefs descarta valores inválidos antes de guardar", () => {
  const storage = memory();
  savePrefs(storage, { pageSize: 999, dateFormat: "x", theme: "y" });
  assert.deepEqual(JSON.parse(storage.data.get(STORAGE_KEY)), DEFAULTS);
});

test("sin localStorage se usan los predeterminados y se informa que no se guardó", () => {
  const broken = {
    getItem() { throw new Error("bloqueado"); },
    setItem() { throw new Error("bloqueado"); },
  };
  assert.deepEqual(loadPrefs(broken), DEFAULTS);
  assert.deepEqual(loadPrefs(undefined), DEFAULTS);
  assert.equal(savePrefs(broken, DEFAULTS), false);
  assert.equal(savePrefs(undefined, DEFAULTS), false);
});
