// Preferencias del navegador (data-model.md, Preferencias). Funciones puras salvo browserStorage.

export const STORAGE_KEY = "northwind.prefs";
export const PAGE_SIZES = [10, 20, 50, 100];
export const DATE_FORMATS = ["dd/mm/aaaa", "aaaa-mm-dd", "largo"];
export const THEMES = ["claro", "oscuro"];
export const DEFAULTS = Object.freeze({ pageSize: 20, dateFormat: "dd/mm/aaaa", theme: "claro" });

function pick(value, allowed, fallback) {
  return allowed.includes(value) ? value : fallback;
}

export function parsePrefs(raw) {
  let data = null;
  try {
    data = raw ? JSON.parse(raw) : null;
  } catch {
    data = null;
  }
  if (data === null || typeof data !== "object" || Array.isArray(data)) return { ...DEFAULTS };
  return {
    pageSize: pick(data.pageSize, PAGE_SIZES, DEFAULTS.pageSize),
    dateFormat: pick(data.dateFormat, DATE_FORMATS, DEFAULTS.dateFormat),
    theme: pick(data.theme, THEMES, DEFAULTS.theme),
  };
}

export function loadPrefs(storage) {
  try {
    return parsePrefs(storage ? storage.getItem(STORAGE_KEY) : null);
  } catch {
    return { ...DEFAULTS };
  }
}

export function savePrefs(storage, prefs) {
  if (!storage) return false;
  try {
    storage.setItem(STORAGE_KEY, JSON.stringify(parsePrefs(JSON.stringify(prefs))));
    return true;
  } catch {
    return false;
  }
}

export function browserStorage() {
  try {
    return globalThis.localStorage;
  } catch {
    return undefined;
  }
}

export function currentPrefs() {
  return loadPrefs(browserStorage());
}

export function applyTheme(doc, theme) {
  doc.documentElement.dataset.theme = pick(theme, THEMES, DEFAULTS.theme);
}

// Aplica el tema en esta pestaña cuando otra pestaña lo cambia (evento `storage`).
export function watchTheme(doc) {
  globalThis.addEventListener?.("storage", (event) => {
    if (event.key === STORAGE_KEY) applyTheme(doc, parsePrefs(event.newValue).theme);
  });
}
