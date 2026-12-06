/* Localized consent and connection management; synthetic API, no Docker. */
'use strict';
const {chromium} = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const assert = require('node:assert/strict');
const http = require('node:http');
const fs = require('node:fs');
const path = require('node:path');
const root = path.resolve(__dirname, '../static');
const files = ['/app.css', '/auth.js', '/api-keys.js', '/oauth.js', '/ai-i18n.js',
  '/vendor/i18next.min.js', '/locales/ai-en.json', '/locales/ai-fr.json', '/logo.svg'];
const server = http.createServer((req, res) => {
  const url = new URL(req.url, 'http://localhost');
  const file = url.pathname === '/oauth/authorize' ? '/oauth.html' : files.includes(url.pathname) ? url.pathname : null;
  if (!file) return res.writeHead(404).end();
  res.setHeader('Content-Type', file.endsWith('.js') ? 'application/javascript' : file.endsWith('.css') ? 'text/css' : file.endsWith('.json') ? 'application/json' : 'text/html');
  res.end(fs.readFileSync(path.join(root, file)));
});
async function main() {
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
  const browser = await chromium.launch({headless: true, ...(process.env.CHROMIUM_EXECUTABLE ? {executablePath: process.env.CHROMIUM_EXECUTABLE} : {})});
  try {
    for (const [language, width] of [['en', 1440], ['fr', 390]]) {
      const context = await browser.newContext({locale: language, viewport: {width, height: 900}});
      await context.addInitScript(lang => {
        sessionStorage.setItem('monit.csrf.v1', 'fixture-csrf');
        localStorage.setItem('monit.ai.language.v1', lang);
      }, language);
      const page = await context.newPage(); const errors = []; page.on('pageerror', e => errors.push(e.message));
      let consents = [], grants = [{id: 'grant-id', name: '<img src=x onerror=alert(1)>', scopes: ['status:read']}], revoked = false;
      await page.route('**/v1/auth/info', route => route.fulfill({json: {enabled: true, oauth: true}}));
      await page.route('**/v1/auth/me', route => route.fulfill({json: {username: 'reader', scopes: ['status:read']}}));
      await page.route('**/v1/auth/oauth/prepare', route => {
        assert.equal(route.request().headers()['x-csrf-token'], 'fixture-csrf');
        assert.equal(route.request().postDataJSON().query, 'client_id=fixture');
        return route.fulfill({json: {request_id: 'consent-secret', name: '<img src=x onerror=alert(1)>', redirect_uri: 'https://assistant.example/callback', scopes: ['status:read']}});
      });
      await page.route('**/v1/auth/oauth/consent', route => {
        assert.equal(route.request().headers()['x-csrf-token'], 'fixture-csrf');
        const data = route.request().postDataJSON(); assert.equal(data.request_id, 'consent-secret'); consents.push(data.approved);
        return route.fulfill({json: {redirect_uri: 'https://assistant.example/callback?result=' + data.approved}});
      });
      await page.route('https://assistant.example/**', route => route.fulfill({body: 'Returned to client'}));
      await page.route('**/v1/auth/oauth/grants', route => {
        if (route.request().method() === 'POST') {
          assert.equal(route.request().headers()['x-csrf-token'], 'fixture-csrf');
          assert.deepEqual(route.request().postDataJSON(), {id: 'grant-id'}); grants = []; revoked = true;
        }
        return route.fulfill({json: {grants}});
      });
      const url = `http://127.0.0.1:${server.address().port}/oauth/authorize?client_id=fixture`;
      await page.goto(url);
      await page.getByRole('heading', {name: language === 'fr' ? 'Autoriser l’application' : 'Authorize application'}).waitFor();
      assert.equal(consents.length, 0, 'GET cannot approve');
      assert.equal(await page.locator('#oauth-consent img').count(), 0, 'client name must remain text');
      assert.equal(await page.evaluate(() => location.search), '');
      assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
      assert.equal(await page.evaluate(() => JSON.stringify({...localStorage, ...sessionStorage}).includes('consent-secret')), false);
      await page.locator('#oauth-grants').click();
      await page.getByRole('button', {name: language === 'fr' ? 'Révoquer l’accès' : 'Revoke access'}).click();
      await page.getByText(language === 'fr' ? 'Aucune application connectée.' : 'No connected applications.').waitFor();
      assert(revoked);
      await page.getByRole('button', {name: language === 'fr' ? 'Fermer' : 'Close', exact: true}).click();
      await page.getByRole('button', {name: language === 'fr' ? 'Autoriser' : 'Authorize', exact: true}).click();
      await page.waitForURL('https://assistant.example/callback?result=true');
      await page.goto(url);
      await page.getByRole('button', {name: language === 'fr' ? 'Refuser' : 'Deny', exact: true}).click();
      await page.waitForURL('https://assistant.example/callback?result=false');
      assert.deepEqual(consents, [true, false]); assert.deepEqual(errors, []);
      await context.close();
    }
    console.log('OAuth consent, denial, owner revocation and FR/EN mobile/desktop passed');
  } finally { await browser.close(); await new Promise(resolve => server.close(resolve)); }
}
main().catch(error => { console.error(error); server.close(); process.exitCode = 1; });
