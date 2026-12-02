(function () {
  const state = {
    locale: 'en',
    messages: {}
  };

  const STORAGE_KEY = 'deepcloner_locale';
  const RTL_LOCALES = new Set(['ar', 'he', 'fa', 'ur']);

  function resolveLocale(explicit) {
    if (explicit) return explicit;
    const params = new URLSearchParams(window.location.search);
    const q = params.get('lang');
    if (q && /^[a-z]{2}(-[A-Z]{2})?$/.test(q)) return q;
    try {
      const saved = window.localStorage.getItem(STORAGE_KEY);
      if (saved && /^[a-z]{2}(-[A-Z]{2})?$/.test(saved)) return saved;
    } catch (_) {}
    return 'en';
  }

  async function loadLocale(locale) {
    let target = resolveLocale(locale);
    let resp = await fetch(`./src/locales/${target}.json`);
    if (!resp.ok && target !== 'en') {
      target = 'en';
      resp = await fetch('./src/locales/en.json');
    }
    if (!resp.ok) {
      throw new Error(`Failed to load locale ${target}`);
    }
    state.locale = target;
    state.messages = await resp.json();
    document.documentElement.lang = target;
    document.documentElement.dir = RTL_LOCALES.has(target.split('-')[0]) ? 'rtl' : 'ltr';
    try {
      window.localStorage.setItem(STORAGE_KEY, target);
    } catch (_) {}
    applyTranslations();
    return state.messages;
  }

  function t(key, vars) {
    let text = state.messages[key];
    if (typeof text !== 'string') {
      return key;
    }
    if (vars) {
      for (const [k, v] of Object.entries(vars)) {
        text = text.replace(new RegExp(`\\{${k}\\}`, 'g'), String(v));
      }
    }
    return text;
  }

  function applyTranslations() {
    document.title = t('app.title');
    document.querySelectorAll('[data-i18n]').forEach((el) => {
      el.textContent = t(el.getAttribute('data-i18n'));
    });
    document.querySelectorAll('[data-i18n-placeholder]').forEach((el) => {
      el.setAttribute('placeholder', t(el.getAttribute('data-i18n-placeholder')));
    });
    document.querySelectorAll('[data-i18n-aria-label]').forEach((el) => {
      el.setAttribute('aria-label', t(el.getAttribute('data-i18n-aria-label')));
    });
    document.querySelectorAll('[data-i18n-alt]').forEach((el) => {
      el.setAttribute('alt', t(el.getAttribute('data-i18n-alt')));
    });
  }

  window.DeepClonerI18n = { loadLocale, t, applyTranslations };
})();
