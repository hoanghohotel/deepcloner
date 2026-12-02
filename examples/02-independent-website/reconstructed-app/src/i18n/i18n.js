(function () {
  const state = {
    locale: 'en',
    messages: {}
  };

  async function loadLocale(locale) {
    const target = locale || 'en';
    const resp = await fetch(`./src/locales/${target}.json`);
    if (!resp.ok) {
      throw new Error(`Failed to load locale ${target}`);
    }
    state.locale = target;
    state.messages = await resp.json();
    document.documentElement.lang = target;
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
