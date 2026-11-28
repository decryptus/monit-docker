'use strict';

// i18next handles catalogs, fallback, interpolation and plural forms locally.
// All web views share this choice; preserve the existing preference key.
window.MonitAIText = (() => {
  const LANGUAGES = ['en', 'fr'];
  const STORAGE_KEY = 'monit.ai.language.v1';
  const FALLBACK = 'en';
  const normalize = value => typeof value === 'string' ? value.toLowerCase().split('-')[0] : '';
  let stored;
  try { stored = localStorage.getItem(STORAGE_KEY); } catch (_) { /* Storage may be blocked. */ }
  const detected = (navigator.languages || [navigator.language]).map(normalize).find(code => LANGUAGES.includes(code));
  let language = LANGUAGES.includes(stored) ? stored : detected || FALLBACK;
  let available = false;
  const engine = window.i18next?.createInstance();
  const ready = (async () => {
    try {
      if (!engine) return false;
      const results = await Promise.allSettled(LANGUAGES.map(async code => {
        const response = await fetch(`/locales/ai-${code}.json`, {credentials: 'same-origin', signal: AbortSignal.timeout(10000)});
        if (!response.ok) throw new Error('catalog_unavailable');
        return [code, {translation: await response.json()}];
      }));
      const catalogs = results.filter(result => result.status === 'fulfilled').map(result => result.value);
      if (!catalogs.some(([code]) => code === FALLBACK)) return false;
      if (!catalogs.some(([code]) => code === language)) language = FALLBACK;
      await engine.init({lng: language, fallbackLng: FALLBACK, supportedLngs: LANGUAGES,
        resources: Object.fromEntries(catalogs), interpolation: {escapeValue: false}});
      available = true;
      return true;
    } catch (_) { return false; } // Monitoring remains available if catalogs fail.
  })();
  return {
    ready,
    get language() { return language; },
    get available() { return available; },
    t: (key, options) => engine?.t(key, options) || options?.defaultValue || '',
    number: value => Number.isFinite(value) ? new Intl.NumberFormat(language).format(value) : '—',
    async select(value) {
      if (!LANGUAGES.includes(value) || !await ready) return false;
      await engine.changeLanguage(value);
      language = value;
      document.dispatchEvent(new CustomEvent("monit-language", {detail: value}));
      try { localStorage.setItem(STORAGE_KEY, value); } catch (_) { /* In-memory choice still works. */ }
      return true;
    }
  };
})();

function translateWeb() {
  const text = window.MonitAIText;
  if (!text.available) return;
  document.documentElement.lang = text.language;
  document.querySelectorAll('[data-ui-text]').forEach(element => {
    element.textContent = text.t(element.dataset.uiText);
  });
  for (const attribute of ['aria-label', 'placeholder']) {
    document.querySelectorAll('[data-ui-' + attribute + ']').forEach(element => {
      element.setAttribute(attribute, text.t(element.getAttribute('data-ui-' + attribute)));
    });
  }
  const select = document.getElementById('web-language');
  if (select) select.value = text.language;
}
window.MonitAIText.ready.then(available => {
  if (!available) return;
  const label = document.createElement('label');
  label.className = 'auth-language';
  const caption = document.createElement('span');
  caption.dataset.uiText = 'auth.language';
  const select = document.createElement('select');
  select.id = 'web-language';
  for (const code of ['en', 'fr']) {
    const option = document.createElement('option');
    option.value = code; option.lang = code;
    option.textContent = window.MonitAIText.t('languages.' + code);
    select.append(option);
  }
  select.addEventListener('change', () => window.MonitAIText.select(select.value));
  label.append(caption, select);
  document.querySelector('.topbar').append(label);
  translateWeb();
});
document.addEventListener('monit-language', translateWeb);
