/* Browser-only development test. No Node dependency is shipped in the image. */
'use strict';
const {chromium} = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const assert = require('node:assert/strict');
const path = require('node:path');
const fs = require('node:fs');
const http = require('node:http');

const root = path.resolve(__dirname, '../static');
const output = path.resolve(process.env.UI_SCREENSHOTS || 'ui/test-results');
fs.mkdirSync(output, {recursive: true});
const types = {'.json': 'application/json', '.svg': 'image/svg+xml', '.html': 'text/html', '.css': 'text/css', '.js': 'application/javascript'};
const server = http.createServer((request, response) => {
  const filename = {'/ai-i18n.js': 'ai-i18n.js', '/vendor/i18next.min.js': 'vendor/i18next.min.js', '/locales/ai-en.json': 'locales/ai-en.json', '/locales/ai-fr.json': 'locales/ai-fr.json', '/logo.svg': 'logo.svg', '/': 'index.html', '/app.css': 'app.css', '/api-keys.js': 'api-keys.js', '/oauth.js': 'oauth.js', '/auth.js': 'auth.js', '/app.js': 'app.js'}[request.url];
  if (!filename) { response.writeHead(404).end(); return; }
  response.setHeader('Content-Type', types[path.extname(filename)]);
  const content = fs.readFileSync(path.join(root, filename));
  response.end(filename === 'index.html' ? content.toString().replace('name="monit-ui-version" content=""', 'name="monit-ui-version" content="9.8.6"') : content);
});

async function main() {
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
  const base = `http://127.0.0.1:${server.address().port}`;
  const browser = await chromium.launch({headless: true, ...(process.env.CHROMIUM_EXECUTABLE ? {executablePath: process.env.CHROMIUM_EXECUTABLE} : {})});
  try {
    const page = await browser.newPage({viewport: {width: 1440, height: 1100}});
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    const names = ['web-frontend', 'api-service', 'postgres-primary', 'redis-cache', 'nightly-backup'];
    let state = {
      api_version: 1, agent_version: '9.8.7', audit_enabled: true, ready: true, running: false, last_cycle_success: true,
      last_success_at: 1790129400, last_cycle_finished_at: 1790129400, age_seconds: 2,
      last_error_code: null, cycles_total: 2841, errors_total: 0,
      actions: {executed: 3, cooldown: 8, pending: 1, 'dry-run': 0, 'restart-limit': 2},
      containers: names.map((name, i) => ({id: String(i + 1).repeat(64), name,
        status: i === 4 ? 'exited' : 'running', health: ['healthy', 'unhealthy', 'starting', 'none', 'unknown'][i],
        cpu_percent: [4.2, 23.6, 1.8, .4, null][i],
        restart_attempts: i === 1 ? 3 : 0, restart_limit: i === 4 ? null : 3,
        pids_current: i === 0 ? 8 : null, pids_limit: i === 0 ? 10 : null, pids_percent: i === 0 ? 80 : null,
        event_window_seconds: i < 2 ? 300 : null, event_history_complete: i === 0 ? 1 : 0,
        oom_events: i === 0 ? 1 : null, starts_recent: i === 0 ? 3 : null,
        mem_usage: [84, 246, 512, 12, null][i] === null ? null : [84, 246, 512, 12][i] * 1048576,
        mem_limit: 1073741824, mem_percent: [8.2, 24, 50, 1.2, null][i]})),
      manual_actions: {enabled: true, allowed_states: {start: ['created', 'exited'],
        stop: ['running', 'restarting'], restart: ['running'],
        'restart-reset': ['created', 'running', 'paused', 'restarting', 'exited', 'dead']}, recent: []}
    };
    let offline = false, posts = 0, ambiguous = false, expectedAction = 'restart';
    await page.route('**/v1/status', route => offline ? route.abort() : route.fulfill({json: state}));
    await page.route('**/v1/actions', async route => {
      posts++;
      const submitted = route.request().postDataJSON();
      assert.equal(route.request().headers()['content-type'], 'application/json');
      assert.equal(submitted.action, expectedAction);
      assert.match(submitted.request_id, /^[0-9a-f]{32}$/);
      if (ambiguous) return route.fulfill({status: 504, body: 'timeout'});
      const record = {...submitted, status: 'queued', submitted_at: 1790129400, error: null};
      state.manual_actions.recent.push(record);
      await route.fulfill({status: 202, json: record});
    });
    await page.goto(base);
    await page.waitForFunction(() => document.getElementById('collection').textContent === 'Healthy');
    await page.locator('#auto').uncheck();
    await page.waitForFunction(() => document.getElementById('agent-version').title.includes('9.8.6'));
    assert.equal(await page.locator('#agent-version').textContent(), 'v9.8.7');
    assert.equal(await page.locator('#agent-version').getAttribute('title'), 'Agent 9.8.7 · Interface 9.8.6');
    await page.evaluate(() => window.MonitAIText.select('fr'));
    assert.equal(await page.locator('#agent-version').getAttribute('aria-label'), 'Agent 9.8.7 · Interface 9.8.6');
    await page.evaluate(() => window.MonitAIText.select('en'));
    for (const invalid of [undefined, null, '<img src=x onerror=alert(1)>', '2.0.3\n', 'x'.repeat(100)]) {
      state.agent_version = invalid;
      await page.locator('#refresh').click();
      await page.waitForFunction(() => !document.getElementById('refresh').disabled);
      assert.equal(await page.locator('#agent-version').isVisible(), false);
      assert.equal(await page.locator('#agent-version').textContent(), '');
    }
    state.agent_version = '9.8.8';
    await page.locator('#refresh').click();
    await page.waitForFunction(() => document.getElementById('agent-version').textContent === 'v9.8.8');

    assert.equal(await page.locator('#journal-link').isVisible(), true);
    assert.equal(await page.locator('.container-row').count(), 5);
    assert.deepEqual(await page.locator('.health-state').allTextContents(),
      ['Health: healthy', 'Health: unhealthy', 'Health: starting', 'No healthcheck', 'Health: unknown']);
    assert.equal(await page.locator('.restart-budget:visible').count(), 4);
    assert.equal(await page.locator('.restart-budget').nth(1).textContent(), 'Auto restarts: 3/3 · blocked');
    assert.match(await page.locator('#rule-summary').textContent(), /2 restart limit/);
    assert.match(await page.locator('.runtime-checks').nth(0).textContent(), /PIDs: 8.*limit 10.*80.0%.*1 OOM.*3 starts/);
    assert.equal(await page.locator('.runtime-checks').nth(1).textContent(), 'Event history incomplete');
    assert.equal(await page.locator('.runtime-checks:visible').count(), 2);
    assert.equal(await page.locator('.container-row button:visible').count(), 10);
    // Protected containers stay visible, with disabled controls for every state.
    state.containers[2].manual_actions_protected = true;
    state.containers[4].manual_actions_protected = true;
    await page.locator('#refresh').click();
    await page.waitForFunction(() => document.querySelectorAll('.protection:not([hidden])').length === 2);
    assert.equal(await page.locator('.container-row').count(), 5);
    for (const name of ['Stop postgres-primary', 'Restart postgres-primary', 'Start nightly-backup']) {
      assert.equal(await page.getByRole('button', {name, exact: true}).isDisabled(), true);
    }
    assert.equal(await page.getByRole('button', {name: 'Restart api-service', exact: true}).isEnabled(), true);
    await page.screenshot({path: path.join(output, 'ui-desktop.png'), fullPage: true});
    for (const width of [360, 390, 720, 1024]) {
      await page.setViewportSize({width, height: 844});
      assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true, `overflow at ${width}`);
      if (width === 390) await page.screenshot({path: path.join(output, 'ui-mobile.png'), fullPage: true});
    }
    // Literal text, unknown values, >100% CPU, keyboard focus and filtering.
    state.containers[0].name = '<img src=x onerror=alert(1)>-long-container-name-'.repeat(3);
    state.containers[0].cpu_percent = 230;
    await page.locator('#refresh').click();
    await page.waitForFunction(() => document.querySelector('.identity h3').textContent.startsWith('<img'));
    assert.equal(await page.locator('.container-row img').count(), 0);
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
    await page.locator('#search').fill('api-service');
    assert.equal(await page.locator('.container-row:visible').count(), 1);
    await page.getByRole('button', {name: 'Restart api-service', exact: true}).click();
    await page.getByRole('button', {name: 'Cancel', exact: true}).click();
    assert.equal(posts, 0);
    // Protection appearing while confirmation is open invalidates that dialog too.
    await page.getByRole('button', {name: 'Restart api-service', exact: true}).click();
    state.containers[1].manual_actions_protected = true;
    await page.evaluate(() => refresh());
    assert.equal(await page.locator('#confirm-action').isDisabled(), true);
    assert.equal(await page.getByRole('button', {name: 'Rearm auto restarts api-service', exact: true}).isDisabled(), true);
    await page.getByRole('button', {name: 'Cancel', exact: true}).click();
    assert.equal(posts, 0);
    delete state.containers[1].manual_actions_protected;
    await page.locator('#refresh').click();
    await page.waitForFunction(() => !document.querySelector('[aria-label="Restart api-service"]').disabled);
    await page.getByRole('button', {name: 'Restart api-service', exact: true}).click();
    await page.locator('#confirm-action').click();
    await page.waitForFunction(() => document.querySelector('#activity li')?.textContent.includes('queued'));
    assert.equal(posts, 1);
    assert.equal(await page.getByRole('button', {name: 'Restart api-service', exact: true}).isDisabled(), true);
    state.manual_actions.recent[0].status = 'succeeded';
    await page.locator('#refresh').click();
    await page.waitForFunction(() => document.querySelector('#activity li').textContent.includes('succeeded'));
    // A gateway timeout is ambiguous: never retry or enable another mutation.
    ambiguous = true;
    await page.getByRole('button', {name: 'Restart api-service', exact: true}).click();
    await page.locator('#confirm-action').click();
    await page.waitForFunction(() => document.getElementById('notice').textContent.includes('unconfirmed'));
    assert.equal(await page.locator('#journal-link').isVisible(), true);
    assert.equal(posts, 2);
    assert.equal(await page.getByRole('button', {name: 'Restart api-service', exact: true}).isDisabled(), true);
    // A new page clears local display state; API remains authoritative.
    await page.reload();
    await page.waitForFunction(() => document.getElementById('collection').textContent === 'Healthy');
    await page.locator('#auto').uncheck();
    // Rearming is a separate, confirmed request, never a Docker restart request.
    ambiguous = false; expectedAction = 'restart-reset';
    await page.getByRole('button', {name: 'Rearm auto restarts api-service', exact: true}).click();
    assert.equal(await page.locator('#confirm-title').textContent(), 'Rearm automatic restarts?');
    assert.match(await page.locator('#confirm-note').textContent(), /next cycle/);
    await page.getByRole('button', {name: 'Cancel', exact: true}).click();
    assert.equal(posts, 2);
    await page.getByRole('button', {name: 'Rearm auto restarts api-service', exact: true}).click();
    await page.locator('#confirm-action').click();
    await page.waitForFunction(() => document.querySelector('#activity li')?.textContent.includes('Rearm auto restarts'));
    assert.equal(posts, 3);
    state.manual_actions.recent.at(-1).status = 'succeeded';
    state.containers[1].restart_attempts = 0;
    await page.locator('#refresh').click();
    await page.waitForFunction(() => !document.querySelector('[aria-label="Rearm auto restarts api-service"]')?.checkVisibility());
    state.manual_actions.allowed_states['maintenance-15m'] = ['running'];
    state.manual_actions.allowed_states['maintenance-1h'] = ['running'];
    state.manual_actions.allowed_states['maintenance-off'] = ['running'];
    state.containers[1].maintenance_active = true;
    state.containers[1].maintenance_until = 1790133000;
    await page.locator('#refresh').click();
    await page.waitForFunction(() => document.querySelectorAll('.runtime-checks')[1].textContent.includes('Maintenance until'));
    await page.getByRole('button', {name: 'Maintenance 15 min api-service', exact: true}).click();
    assert.match(await page.locator('#confirm-note').textContent(), /Docker restart policies/);
    await page.locator('#confirm button[value="cancel"]').click();
    assert.equal(await page.getByRole('button', {name: 'Resume auto actions api-service', exact: true}).isVisible(), true);
    await page.setViewportSize({width: 390, height: 844});
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
    await page.screenshot({path: path.join(output, 'maintenance-mobile.png'), fullPage: true});
    state.ready = false; state.last_error_code = 170;
    await page.locator('#refresh').click();
    await page.waitForFunction(() => document.getElementById('collection').textContent === 'Not ready');
    assert.equal(await page.locator('.container-row').count(), 0);
    const previous = state.containers;
    state.last_complete_snapshot = {collected_at: state.last_success_at, containers: previous};
    state.containers = [];
    state.failed_action = {action: 'restart', container_name: 'api-service'};
    await page.evaluate(() => refresh());
    assert.match(await page.locator('#notice').textContent(), /Restart failed on api-service/);
    assert.match(await page.locator('#snapshot-caption').textContent(), /Historical snapshot.*read only/);
    assert.equal(await page.locator('.container-row').count(), previous.length);
    assert.equal(await page.locator('.container-row button:visible').count(), 0);
    delete state.last_complete_snapshot;
    state.containers = previous;
    state.ready = true; state.last_error_code = null;
    offline = true;
    await page.locator('#refresh').click();
    await page.waitForFunction(() => document.getElementById('collection').textContent === 'Offline');
    assert.equal(await page.locator('.container-row').count(), 0);
    assert.equal(await page.locator('#agent-version').isVisible(), false);
    offline = false; delete state.manual_actions; delete state.audit_enabled; delete state.agent_version;
    await page.locator('#refresh').click();
    await page.waitForFunction(() => document.getElementById('collection').textContent === 'Healthy');
    assert.equal(await page.locator('.container-row button:visible').count(), 0);
    assert.equal(await page.locator('#journal-link').isVisible(), false);
    assert.equal(posts, 3);
    assert.deepEqual(errors, []);
    assert.equal(await page.locator('#agent-version').isVisible(), false);
    console.log('Browser checks passed: running and build versions, missing/malformed/offline version, protection, mobile/desktop, XSS text, confirmations, queue, stale/offline, old API.');
  } finally { await browser.close(); server.close(); }
}
main().catch(error => { console.error(error); server.close(); process.exitCode = 1; });
