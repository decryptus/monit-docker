/* Browser authentication lifecycle with synthetic API responses; no Docker actions. */
'use strict';
const {chromium} = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const assert = require('node:assert/strict');
const http = require('node:http');
const fs = require('node:fs');
const path = require('node:path');
const root = path.resolve(__dirname, '../static');
const server = http.createServer((req, res) => {
  const file = {'/ai-i18n.js': 'ai-i18n.js', '/vendor/i18next.min.js': 'vendor/i18next.min.js', '/locales/ai-en.json': 'locales/ai-en.json', '/locales/ai-fr.json': 'locales/ai-fr.json', '/logo.svg': 'logo.svg', '/': 'index.html', '/api-keys.js': 'api-keys.js', '/oauth.js': 'oauth.js', '/auth.js': 'auth.js', '/app.js': 'app.js', '/app.css': 'app.css'}[req.url];
  if (!file) return res.writeHead(404).end();
  res.setHeader('Content-Type', file.endsWith('.js') ? 'application/javascript' : file.endsWith('.css') ? 'text/css' : file.endsWith('.json') ? 'application/json' : file.endsWith('.svg') ? 'image/svg+xml' : 'text/html');
  res.end(fs.readFileSync(path.join(root, file)));
});
async function main() {
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
  const browser = await chromium.launch({headless: true, ...(process.env.CHROMIUM_EXECUTABLE ? {executablePath: process.env.CHROMIUM_EXECUTABLE} : {})});
  try {
    const page = await browser.newPage({viewport: {width: 390, height: 844}});
    const errors = []; page.on('pageerror', error => errors.push(error.message));
    let signedIn = false, logouts = 0, mutations = 0, failLogout = 503;
    const csrf = 'synthetic-csrf-token';
    await page.route('**/v1/auth/info', route => route.fulfill({json: {enabled: true, api_keys: true, api_version: 1}}));
    await page.route('**/v1/auth/me', route => route.fulfill({status: signedIn ? 200 : 401, json: {username: 'reader', scopes: ['status:read']}}));
    await page.route('**/v1/auth/login', route => {
      const data = route.request().postDataJSON();
      assert.equal(data.username, 'reader'); assert.equal(data.password, 'test-only-password');
      signedIn = true;
      return route.fulfill({json: {username: 'reader', csrf_token: csrf}});
    });
    await page.route('**/v1/auth/logout', route => {
      logouts++;
      assert.equal(route.request().headers()['x-csrf-token'], csrf);
      assert.deepEqual(route.request().postDataJSON(), {});
      if (failLogout) return route.fulfill({status: failLogout, json: {error: 'authentication_unavailable'}});
      signedIn = false;
      return route.fulfill({json: {revoked: true}});
    });
    let keys = [];
    await page.route('**/v1/auth/tokens', route => {
      if (route.request().method() === 'GET') return route.fulfill({json: {keys, available_scopes: ['status:read']}});
      assert.equal(route.request().headers()['x-csrf-token'], csrf);
      const data = route.request().postDataJSON();
      if (data.operation === 'revoke') { keys = []; return route.fulfill({json: {revoked: true}}); }
      assert.deepEqual(data.scopes, ['status:read']); assert.equal(data.ttl, 86400);
      keys.push({id: 'synthetic-key-id', name: data.name, scopes: data.scopes, expires_at: 1893456000});
      return route.fulfill({json: {secret: 'synthetic-key-never-persisted', id: keys[0].id, expires_at: keys[0].expires_at}});
    });
    await page.route('**/v1/status' , route => route.fulfill({status: signedIn ? 200 : 401, json: {
      api_version: 1, ready: true, containers: [], actions: {}, manual_actions: {enabled: false}
    }}));
    await page.route('**/v1/actions', route => { mutations++; return route.abort(); });
    await page.goto(`http://127.0.0.1:${server.address().port}`);
    await page.locator('#auth-dialog').waitFor();
    await page.waitForFunction(() => document.querySelector('#auth-dialog img').naturalWidth > 0);
    assert.equal(await page.locator('#auth-dialog').evaluate(e => e.scrollWidth <= e.clientWidth), true);
    const captures = path.resolve(process.env.UI_SCREENSHOTS || 'ui/test-results');
    fs.mkdirSync(captures, {recursive: true});
    await page.locator('#auth-dialog select').selectOption('fr');
    await page.getByRole('heading', {name: 'Heureux de vous revoir.'}).waitFor();
    await page.screenshot({path: path.join(captures, 'login-fr-mobile.png')});
    await page.setViewportSize({width: 1440, height: 1000});
    await page.screenshot({path: path.join(captures, 'login-fr-desktop.png')});
    await page.reload();
    await page.getByLabel('Identifiant', {exact: true}).waitFor();
    await page.locator('#auth-dialog select').selectOption('en');
    await page.getByLabel('Username', {exact: true}).fill('reader');
    await page.getByLabel('Password', {exact: true}).fill('test-only-password');
    await page.getByRole('button', {name: 'Sign in', exact: true}).click();
    await page.getByRole('button', {name: 'Sign out'}).waitFor();
    assert.equal(await page.evaluate(() => sessionStorage.getItem('monit.csrf.v1')), csrf);
    assert.equal(await page.evaluate(() => JSON.stringify({...localStorage, ...sessionStorage})).then(x => x.includes('test-only-password')), false);
    await page.getByRole('button', {name: 'API keys', exact: true}).click();
    await page.getByText('No active API keys.').waitFor();
    await page.getByLabel('Key name', {exact: true}).fill('Assistant');
    await page.getByRole('button', {name: 'Create key', exact: true}).click();
    await page.getByText('Copy this key now. It will not be shown again.').waitFor();
    assert.equal(await page.getByLabel('New API key', {exact: true}).inputValue(), 'synthetic-key-never-persisted');
    assert.equal(await page.evaluate(() => JSON.stringify({...localStorage, ...sessionStorage})).then(x => x.includes('synthetic-key-never-persisted')), false);
    await page.setViewportSize({width: 390, height: 844});
    assert.equal(await page.locator('#api-keys-dialog').evaluate(e => e.scrollWidth <= e.clientWidth), true);
    await page.evaluate(() => window.MonitAIText.select('fr'));
    await page.getByRole('heading', {name: 'Clés API', exact: true}).waitFor();
    await page.getByRole('button', {name: 'Fermer', exact: true}).click();
    assert.equal(await page.locator('#api-keys-dialog').count(), 0);
    await page.getByRole('button', {name: 'Clés API', exact: true}).click();
    await page.getByRole('button', {name: 'Révoquer', exact: true}).waitFor();
    assert.equal(await page.getByLabel('Nouvelle clé API', {exact: true}).inputValue(), '');
    await page.getByRole('button', {name: 'Révoquer', exact: true}).click();
    await page.getByText('Aucune clé API active.').waitFor();
    await page.getByRole('button', {name: 'Fermer', exact: true}).click();
    await page.evaluate(() => window.MonitAIText.select('en'));
    await page.getByRole('button', {name: 'Sign out'}).click();
    await page.getByText('Sign-out could not be confirmed. Please retry.').waitFor();
    // A stale CSRF token can return 401 while the cookie session is still valid.
    // Do not claim revocation or discard the local token on that response.
    failLogout = 401;
    await page.getByRole('button', {name: 'Sign out'}).click();
    await page.waitForFunction(() => !document.querySelector('#auth-logout').disabled);
    assert.equal(await page.evaluate(() => sessionStorage.getItem('monit.csrf.v1')), csrf);
    failLogout = 0;
    await page.getByRole('button', {name: 'Sign out'}).click();
    await page.getByRole('button', {name: 'Sign in', exact: true}).waitFor();
    assert.equal(await page.evaluate(() => sessionStorage.getItem('monit.csrf.v1')), null);
    assert.equal(logouts, 3); assert.equal(mutations, 0); assert.deepEqual(errors, []);
    console.log('SQLite browser login, failed logout, revocation and mobile layout: OK');
  } finally { await browser.close(); server.close(); }
}
main().catch(error => { console.error(error); process.exitCode = 1; server.close(); });
