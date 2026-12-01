const LOCALE_STORAGE_KEY = 'deepcloner_saucedemo_locale';
const SUPPORTED_LOCALES = ['en', 'vi', 'zh-CN'];
const DEFAULT_LOCALE = 'en';

let currentLocale = DEFAULT_LOCALE;
const catalogs = new Map();

function normalizeLocale(raw) {
  if (typeof raw !== 'string') return DEFAULT_LOCALE;
  if (SUPPORTED_LOCALES.includes(raw)) return raw;
  const lower = raw.toLowerCase();
  if (lower.startsWith('vi')) return 'vi';
  if (lower.startsWith('zh')) return 'zh-CN';
  if (lower.startsWith('en')) return 'en';
  return DEFAULT_LOCALE;
}

export async function loadLocale(locale) {
  const target = normalizeLocale(locale);
  if (!catalogs.has(target)) {
    const res = await fetch(`/src/locales/${target}.json`);
    if (!res.ok) {
      throw new Error(`Failed to load locale catalog: ${target}`);
    }
    catalogs.set(target, await res.json());
  }
  return target;
}

export async function initI18n() {
  const queryLang = typeof window !== 'undefined'
    ? new URLSearchParams(window.location.search).get('lang')
    : null;
  const saved = typeof localStorage !== 'undefined'
    ? localStorage.getItem(LOCALE_STORAGE_KEY)
    : null;
  const initial = normalizeLocale(queryLang || saved || (typeof navigator !== 'undefined' ? navigator.language : DEFAULT_LOCALE));
  await loadLocale(DEFAULT_LOCALE);
  currentLocale = await loadLocale(initial);
  applyDocumentLocale();
  return currentLocale;
}

export async function setLocale(locale) {
  currentLocale = await loadLocale(locale);
  if (typeof localStorage !== 'undefined') {
    localStorage.setItem(LOCALE_STORAGE_KEY, currentLocale);
  }
  applyDocumentLocale();
  return currentLocale;
}

export function getLocale() {
  return currentLocale;
}

export function getSupportedLocales() {
  return [...SUPPORTED_LOCALES];
}

export function applyDocumentLocale() {
  if (typeof document === 'undefined') return;
  document.documentElement.lang = currentLocale;
  document.documentElement.dir = 'ltr';
  document.title = t('app.pageTitle');
}

export function t(key, params = {}) {
  const active = catalogs.get(currentLocale) || {};
  const fallback = catalogs.get(DEFAULT_LOCALE) || {};
  const template = active[key] ?? fallback[key] ?? key;
  return String(template).replace(/\{(\w+)\}/g, (_, name) =>
    Object.prototype.hasOwnProperty.call(params, name) ? String(params[name]) : `{${name}}`
  );
}

export function formatCurrency(amount) {
  return new Intl.NumberFormat(currentLocale === 'en' ? 'en-US' : currentLocale, {
    style: 'currency',
    currency: 'USD',
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(amount);
}
