const STORAGE_KEY = "deepcloner_locale";
const RTL_LOCALES = new Set(["ar", "he", "fa", "ur"]);
let currentLocale = "en";
let catalog = {};

export function resolveInitialLocale(defaultLocale = "en") {
  const params = new URLSearchParams(window.location.search);
  const queryLang = params.get("lang");
  if (queryLang && /^[a-z]{2}(-[A-Z]{2})?$/.test(queryLang)) {
    return queryLang;
  }
  try {
    const saved = window.localStorage.getItem(STORAGE_KEY);
    if (saved && /^[a-z]{2}(-[A-Z]{2})?$/.test(saved)) {
      return saved;
    }
  } catch {
    // ignore storage access restrictions
  }
  return defaultLocale;
}

export async function initI18n(explicitLocale = null) {
  const requested = explicitLocale || resolveInitialLocale("en");
  let loadedLocale = requested;
  let resp = await fetch(`/src/locales/${loadedLocale}.json`);
  if (!resp.ok && loadedLocale !== "en") {
    loadedLocale = "en";
    resp = await fetch("/src/locales/en.json");
  }
  if (!resp.ok) {
    throw new Error(`Failed to load locale catalog: ${requested}`);
  }
  currentLocale = loadedLocale;
  catalog = await resp.json();
  document.documentElement.setAttribute("lang", currentLocale);
  document.documentElement.setAttribute("dir", RTL_LOCALES.has(currentLocale.split("-")[0]) ? "rtl" : "ltr");
  try {
    window.localStorage.setItem(STORAGE_KEY, currentLocale);
  } catch {
    // ignore storage access restrictions
  }
}

export function getLocale() {
  return currentLocale;
}

export function t(key, vars = {}) {
  const template = Object.prototype.hasOwnProperty.call(catalog, key) ? catalog[key] : key;
  return String(template).replace(/\$\{(\w+)\}/g, (_, name) =>
    Object.prototype.hasOwnProperty.call(vars, name) ? String(vars[name]) : ""
  );
}
