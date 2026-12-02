let currentLocale = "en";
let catalog = {};

export async function initI18n(locale = "en") {
  currentLocale = locale;
  const resp = await fetch(`/src/locales/${locale}.json`);
  if (!resp.ok) {
    throw new Error(`Failed to load locale catalog: ${locale}`);
  }
  catalog = await resp.json();
  document.documentElement.setAttribute("lang", currentLocale);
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
