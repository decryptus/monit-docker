'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const i18next = require('../static/vendor/i18next.min.js');
const ROOT = path.resolve(__dirname, '../static');
const catalogs = Object.fromEntries(fs.readdirSync(path.join(ROOT, 'locales'))
  .filter(name => /^ai-[a-zA-Z-]+\.json$/.test(name))
  .map(name => [name.slice(3, -5), JSON.parse(fs.readFileSync(path.join(ROOT, 'locales', name), 'utf8'))]));

function flatten(value, prefix = '') {
  assert(value && typeof value === 'object' && !Array.isArray(value), `Invalid catalog: ${prefix}`);
  assert(Object.keys(value).length, `Empty catalog: ${prefix}`);
  const result = {};
  for (const [key, item] of Object.entries(value)) {
    const name = prefix + key;
    if (typeof item === 'string') {
      assert(item.trim(), `Empty translation: ${name}`);
      result[name] = item;
    } else Object.assign(result, flatten(item, name + '.'));
  }
  return result;
}
function check(resources) {
  const english = flatten(resources.en);
  const parameters = text => [...text.matchAll(/{{\s*([^}]+?)\s*}}/g)].map(match => match[1]).sort();
  for (const [locale, catalog] of Object.entries(resources)) {
    const translated = flatten(catalog);
    assert.deepEqual(Object.keys(translated).sort(), Object.keys(english).sort(), `${locale}: English source keys`);
    for (const key of Object.keys(english)) assert.deepEqual(parameters(translated[key]), parameters(english[key]), `${locale}: ${key}`);
  }
}

test('raw locale catalogs are complete and nonempty against English', () => check(catalogs));

test('translation gate rejects missing, unknown, blank and malformed translations', () => {
  const en = { greeting: 'Hello {{name}}', nested: { title: 'Title' } };
  for (const fr of [{ greeting: 'Bonjour {{name}}' }, { greeting: 'Bonjour', nested: { title: 'Titre' } },
    { greeting: 'Bonjour {{name}}', nested: { title: ' ' } }, { greeting: 'Bonjour {{name}}', nested: null },
    { ...en, extra: 'Extra' }]) assert.throws(() => check({ en, fr }));
});

test('actual browser initializer uses English fallback and registers every catalog', async () => {
  const resources = structuredClone(catalogs);
  delete resources.fr.auth.language;
  const requested = [];
  const document = { addEventListener() {}, documentElement: {}, querySelectorAll: () => [],
    getElementById: () => null, querySelector: () => ({ append() {} }),
    createElement: () => ({ dataset: {}, append() {}, addEventListener() {} }) };
  const context = { document, navigator: { languages: ['fr-FR'] }, localStorage: { getItem: () => null },
    AbortSignal, Intl, fetch: async url => {
      const locale = url.match(/ai-(.+)\.json$/)[1];
      requested.push(locale);
      return { ok: true, json: async () => resources[locale] };
    }, i18next };
  context.window = context;
  vm.runInNewContext(fs.readFileSync(path.join(ROOT, 'ai-i18n.js'), 'utf8'), context);
  assert.equal(await context.MonitAIText.ready, true);
  assert.equal(context.MonitAIText.language, 'fr');
  assert.equal(context.MonitAIText.t('auth.language'), catalogs.en.auth.language);
  assert.equal(context.MonitAIText.t('languages.fr'), catalogs.fr.languages.fr);
  assert.deepEqual(requested.sort(), Object.keys(catalogs).sort());
  assert.throws(() => check(resources), 'Fallback cannot hide a missing raw translation');
});

test('literal UI bindings exist in the English source', () => {
  const english = flatten(catalogs.en);
  let checked = 0;
  for (const name of fs.readdirSync(ROOT).filter(name => /\.(js|html)$/.test(name))) {
    const source = fs.readFileSync(path.join(ROOT, name), 'utf8');
    const bindings = [...source.matchAll(/data-ui-(?:text|aria-label|placeholder)="([^"]+)"/g),
      ...source.matchAll(/\.t\(\s*['"]([^'"]+)['"]/g)];
    for (const [, key] of bindings) {
      if (key.endsWith('.')) continue; // Dynamic namespaces are exercised by browser acceptance.
      assert(key in english || Object.keys(english).some(item => item.startsWith(key + '_')), `${name}: unknown English key ${key}`);
      checked++;
    }
  }
  assert(checked, 'No interface bindings checked');
});
