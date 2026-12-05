'use strict';
var W = (key, values) => window.MonitAIText.t('web.' + key, values);

// No external resources, HTML interpolation, credentials or Docker access.
const $ = id => document.getElementById(id);
const rows = new Map();
const VERSION_PATTERN = /^[0-9]+\.[0-9]+\.[0-9]+(?:[a-zA-Z0-9.+-]+)?$/;
const UI_VERSION = document.querySelector('meta[name="monit-ui-version"]')?.content;
const labels = () => ({start: W('start'), stop: W('stop'), restart: W('restart'), 'restart-reset': W('rearm_auto_restarts'), 'maintenance-15m': W('maintenance_15_min'), 'maintenance-1h': W('maintenance_1_h'), 'maintenance-off': W('resume_auto_actions')});
const HEALTH_LABELS = () => ({
  healthy: W('health_healthy'), unhealthy: W('health_unhealthy'),
  starting: W('health_starting'), none: W('no_healthcheck'), unknown: W('health_unknown')
});
const reasons = () => ({
  busy: W('another_action_is_queued_or_running'), not_ready: W('fresh_data_is_required'),
  not_selected: W('the_container_is_no_longer_selected'), state_changed: W('the_container_state_changed'),
  container_protected: W('manual_actions_are_blocked_for_this_container_automatic_rules_remain_active'),
  cooldown: W('the_manual_action_cooldown_has_not_elapsed'), expired: W('the_queued_request_expired'),
  no_restart_attempts: W('there_are_no_automatic_restart_attempts_to_reset'),
  execution_failed: W('execution_failed_inspect_the_agent_logs'),
  forbidden: W('the_proxy_action_secret_was_rejected'), origin_rejected: W('the_browser_origin_was_rejected'),
  invalid_request: W('the_action_request_was_invalid'), request_id_conflict: W('the_request_id_was_already_used')
});
let data = null;
let connected = false;
let loading = false;
let posting = false;
let selected = null;
let unresolved = null;
let timer = null;
let message = () => '';
let receivedAt = 0;

function node(tag, className, text) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (text !== undefined) element.textContent = text;
  return element;
}
function number(value) { return Number.isFinite(value) ? value.toLocaleString(window.MonitAIText.language) : '—'; }
function percent(value) { return Number.isFinite(value) ? `${value.toLocaleString(window.MonitAIText.language, {minimumFractionDigits: 1, maximumFractionDigits: 1})}%` : '—'; }
function bytes(value) {
  if (!Number.isFinite(value)) return '—';
  const units = ['B', 'KiB', 'MiB', 'GiB', 'TiB'];
  let unit = 0;
  while (value >= 1024 && unit < units.length - 1) { value /= 1024; unit++; }
  return `${value.toLocaleString(window.MonitAIText.language, {minimumFractionDigits: unit ? 1 : 0, maximumFractionDigits: unit ? 1 : 0})} ${units[unit]}`;
}
function date(value) {
  return Number.isFinite(value) ? new Date(value * 1000).toLocaleTimeString(window.MonitAIText.language, {hour: '2-digit', minute: '2-digit', second: '2-digit'}) : '—';
}
function actions() { return data?.manual_actions || {enabled: false}; }
function busy() { return (actions().recent || []).some(item => ['queued', 'running'].includes(item.status)); }
function canAct(container, action) {
  return connected && performance.now() - receivedAt <= 10000 && data?.ready
    && actions().enabled && !container.manual_actions_protected && !posting && !unresolved && !busy()
    && (action !== 'maintenance-off' || container.maintenance_active)
    && (action !== 'restart-reset' || hasRestartBudget(container))
    && (actions().allowed_states?.[action] || []).includes(container.status);
}
function hasRestartBudget(container) {
  return Number.isInteger(container.restart_limit) && container.restart_limit > 0
    && Number.isInteger(container.restart_attempts) && container.restart_attempts > 0;
}
function runtimeSummary(container) {
  const parts = [];
  if (container.maintenance_active) parts.push(W('maintenance_until', {time: date(container.maintenance_until)}));
  if (Number.isFinite(container.pids_current)) {
    parts.push(W('pids', {current: number(container.pids_current), limit: Number.isFinite(container.pids_limit) ? number(container.pids_limit) : W('no_limit'), percent: percent(container.pids_percent)}));
  }
  if (Number.isFinite(container.event_window_seconds)) {
    parts.push(container.event_history_complete === 0 ? W('event_history_incomplete') :
      W('recent_events', {seconds: number(container.event_window_seconds), oom: number(container.oom_events), starts: number(container.starts_recent)}));
  }
  return parts.join(' | ');
}
function newRow(container) {
  const article = node('article', 'container-row');
  const identity = node('div', 'identity');
  const name = node('h3');
  const id = node('span', 'identifier');
  identity.append(name, id);
  const statusCell = node('div', 'status-cell');
  const status = node('span', 'badge');
  const health = node('span', 'metric-detail health-state');
  const restarts = node('span', 'metric-detail restart-budget');
  const runtime = node('span', 'metric-detail runtime-checks');
  const protection = node('span', 'protection');
  const lock = node('span', 'protection-lock');
  lock.setAttribute('aria-hidden', 'true');
  protection.append(lock, node('span', '', W('protected')));
  protection.title = reasons().container_protected;
  statusCell.append(status, protection, health, restarts, runtime);
  const cpu = node('div', 'metric');
  const cpuValue = node('span', 'metric-value');
  cpu.append(node('span', 'cell-label', W('cpu')), cpuValue, node('span', 'metric-detail', W('100_one_cpu_core')));
  const memory = node('div', 'metric');
  const memoryValue = node('span', 'metric-value');
  const memoryDetail = node('span', 'metric-detail');
  memory.append(node('span', 'cell-label', W('memory')), memoryValue, memoryDetail);
  const controls = node('div', 'controls');
  const buttons = {};
  for (const action of Object.keys(labels())) {
    const button = node('button', '', labels()[action]);
    button.type = 'button'; button.dataset.action = action;
    button.addEventListener('click', () => confirmAction(container.id, action));
    buttons[action] = button; controls.append(button);
  }
  const readonly = node('span', 'read-only', W('read_only'));
  const explain = node('button', '', W('explain_incident'));
  explain.type = 'button'; explain.className = 'ai-open';
  explain.addEventListener('click', () => openIncident(container.id));
  controls.append(readonly, explain);
  article.append(identity, statusCell, cpu, memory, controls);
  $('containers').append(article);
  const row = {article, name, id, status, health, restarts, runtime, protection, cpuValue, memoryValue, memoryDetail, buttons, readonly, explain};
  rows.set(container.id, row);
  return row;
}
function renderContainers() {
  const history = connected && !data.ready && data.last_complete_snapshot;
  const items = history ? history.containers : connected && data.ready ? data.containers : [];
  $('snapshot-caption').textContent = history
    ? W('historical', {time: new Date(history.collected_at * 1000).toLocaleString(window.MonitAIText.language)})
    : W('latest_completed_collection');
  const ids = new Set(items.map(item => item.id));
  for (const [id, row] of rows) {
    if (!ids.has(id)) { row.article.remove(); rows.delete(id); }
  }
  const query = $('search').value.trim().toLowerCase();
  let shown = 0;
  for (const container of items) {
    const row = rows.get(container.id) || newRow(container);
    row.name.textContent = container.name;
    row.id.textContent = container.id.slice(0, 12);
    row.id.title = container.id;
    row.status.textContent = window.MonitAIText.t('states.' + container.status, {defaultValue: container.status});
    row.status.dataset.state = container.status;
    row.health.textContent = HEALTH_LABELS()[container.health] || HEALTH_LABELS().unknown;
    row.health.dataset.health = Object.hasOwn(HEALTH_LABELS(), container.health) ? container.health : 'unknown';
    row.restarts.hidden = !Number.isInteger(container.restart_limit);
    row.restarts.textContent = row.restarts.hidden ? '' :
      W('restart_budget', {attempts: number(container.restart_attempts), limit: number(container.restart_limit), state: W(container.restart_attempts >= container.restart_limit ? 'blocked' : 'available')});
    row.runtime.textContent = runtimeSummary(container);
    row.runtime.hidden = !row.runtime.textContent;
    row.runtime.title = W('pids_include_threads_starts_include_the_initial_start_manual_actions_and_docker_restart_policies_event_history_is_limited_to_the_current_docker_daemon_buffer');
    row.protection.hidden = !container.manual_actions_protected;
    row.cpuValue.textContent = percent(container.cpu_percent);
    row.memoryValue.textContent = bytes(container.mem_usage);
    row.memoryDetail.textContent = W('memory_limit', {percent: percent(container.mem_percent), limit: bytes(container.mem_limit)});
    row.explain.hidden = !data?.ai_enabled;
    row.explain.disabled = !connected || !window.MonitAIText?.available;
    if (window.MonitAIText?.available) row.explain.textContent = window.MonitAIText.t('open');
    row.explain.setAttribute('aria-label', W('explain_for', {name: container.name}));
    row.readonly.hidden = actions().enabled && !history;
    for (const [action, button] of Object.entries(row.buttons)) {
      button.hidden = Boolean(history) || !actions().enabled || !(actions().allowed_states?.[action] || []).includes(container.status)
        || (action === 'maintenance-off' && !container.maintenance_active)
        || (action === 'restart-reset' && !hasRestartBudget(container));
      button.disabled = !canAct(container, action);
      button.title = container.manual_actions_protected ? reasons().container_protected : '';
      button.setAttribute('aria-label', W('action_target', {action: labels()[action], name: container.name}));
    }
    row.article.hidden = !`${container.name} ${container.id} ${container.status} ${row.status.textContent}`.toLowerCase().includes(query);
    if (!row.article.hidden) shown++;
  }
  $('shown').textContent = String(shown);
  $('empty').hidden = shown > 0;
  $('empty').textContent = !connected ? W('measurements_unavailable_until_the_connection_returns')
    : !data.ready && !history ? W('no_fresh_measurements_waiting_for_a_successful_collection')
    : items.length ? W('no_containers_match_your_filter') : W('no_containers_in_the_latest_snapshot');
}
function validVersion(value) {
  return typeof value === 'string' && value.length <= 64 && !/[\r\n]/.test(value) && VERSION_PATTERN.test(value);
}
function renderVersion() {
  const badge = $('agent-version');
  const version = connected && data?.agent_version;
  badge.hidden = !validVersion(version);
  badge.textContent = badge.hidden ? '' : `v${version}`;
  badge.title = '';
  badge.removeAttribute('aria-label');
  if (!badge.hidden && window.MonitAIText?.available) {
    badge.title = window.MonitAIText.t(validVersion(UI_VERSION) ? 'version.details' : 'version.agent',
      {agent: version, ui: UI_VERSION});
    badge.setAttribute('aria-label', badge.title);
  }
}
function render() {
  renderVersion();
  renderStorage();
  $('journal-link').hidden = !connected || !data?.audit_enabled;
  const ready = connected && data?.ready;
  const items = ready ? data.containers : [];
  $('connection').textContent = !connected ? W('disconnected') : ready ? W('agent_connected') : W('agent_not_ready');
  $('connection').dataset.state = !connected ? 'offline' : ready ? 'live' : 'waiting';
  $('total').textContent = ready ? number(items.length) : '—';
  $('container-summary').textContent = ready ? W('container_summary', {running: number(items.filter(item => item.status === 'running').length), other: number(items.filter(item => item.status !== 'running').length)}) : W('fresh_measurements_unavailable');
  $('collection').textContent = !connected ? W('offline') : data.running ? W('collecting') : ready ? W('healthy') : W('not_ready');
  $('collected-at').textContent = data?.last_success_at ? W('last_success', {time: date(data.last_success_at)}) : W('no_successful_collection_yet');
  $('cycles').textContent = connected ? number(data.cycles_total) : '—';
  $('errors').textContent = connected ? W('failures', {count: data.errors_total}) : W('agent_unavailable');
  $('executed').textContent = connected ? number(data.actions?.executed) : '—';
  $('rule-summary').textContent = connected ? W('rule_summary', {pending: number(data.actions?.pending), cooldown: number(data.actions?.cooldown), maintenance: number(data.actions?.maintenance ?? 0), limit: number(data.actions?.['restart-limit']), dry: number(data.actions?.['dry-run'])}) : W('counters_unavailable');
  $('mode').textContent = actions().enabled ? W('manual_controls_enabled_one_request_at_a_time_automatic_actions_pause_during_maintenance') : W('read_only_access_no_action_can_be_triggered_from_this_page');
  let notice = message();
  if (!connected) notice = W('connection_lost_measurements_and_controls_are_unavailable_reconnecting_does_not_repeat_an_action');
  else if (!ready && data.last_error_code != null) {
    const failure = data.failed_action;
    const cause = failure ? W('action_failed', {action: labels()[failure.action] || failure.action, name: failure.container_name}) : W('collection_failed');
    notice = W('failure_at', {cause, time: date(data.last_cycle_finished_at), code: data.last_error_code});
  } else if (!ready) notice = W('waiting_for_fresh_data_the_agent_may_be_starting_collecting_or_refreshing_after_an_action');
  if (unresolved) notice = W('action_receipt_is_unconfirmed_controls_are_paused_refresh_to_check_recent_requests_before_trying_anything_else');
  $('notice').textContent = notice;
  $('notice').hidden = !notice;
  $('notice').dataset.tone = connected && ready && !unresolved ? 'good' : 'warning';
  renderContainers();
  document.querySelector('.activity').hidden = !actions().enabled;
  const recent = actions().recent || [];
  const list = $('activity'); list.replaceChildren();
  for (const request of [...recent].reverse()) {
    const item = node('li'); item.dataset.state = request.status;
    const container = (data?.containers || []).find(c => c.id === request.container_id);
    item.append(node('span', '', `${labels()[request.action] || request.action} · ${container?.name || request.container_id.slice(0, 12)}`),
      node('span', '', `${window.MonitAIText.t('states.' + request.status, {defaultValue: request.status})} · ${date(request.finished_at || request.submitted_at)}${request.error ? ' · ' + (reasons()[request.error] || request.error) : ''}${request.error_code ? ' (code ' + request.error_code + ')' : ''}`));
    list.append(item);
  }
  $('no-activity').hidden = recent.length > 0;
  if (selected) {
    const current = (data?.containers || []).find(item => item.id === selected.container.id);
    if (!current || !canAct(current, selected.action)) $('confirm-action').disabled = true;
  }
}
async function request(url, options = {}, timeoutMs = 8000) {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const response = await (window.MonitAuth ? window.MonitAuth.fetch : fetch)(url, {...options, credentials: 'same-origin', cache: 'no-store', signal: controller.signal});
    if (!response.ok) {
      const body = await response.json().catch(() => ({}));
      const error = new Error(body.error || `HTTP ${response.status}`);
      error.rejected = [400, 401, 403, 404, 405, 409, 413, 415].includes(response.status);
      throw error;
    }
    return await response.json();
  } finally { clearTimeout(timeout); }
}
function schedule() {
  clearTimeout(timer);
  if ($('auto').checked && !document.hidden) timer = setTimeout(refresh, 5000);
}
async function refresh() {
  if (loading) return;
  loading = true; $('refresh').disabled = true;
  try {
    const next = await request('/v1/status');
    if (next.api_version !== 1 || !Array.isArray(next.containers)) throw new Error('Unsupported API');
    data = next; connected = true; receivedAt = performance.now();
    if (unresolved && (actions().recent || []).some(item => item.request_id === unresolved)) unresolved = null;
  } catch (_) { connected = false; }
  finally { loading = false; $('refresh').disabled = false; render(); schedule(); }
}
function confirmAction(id, action) {
  const container = data?.containers.find(item => item.id === id);
  if (!container || !canAct(container, action)) return;
  selected = {container, action};
  renderConfirmation();
  $('confirm').returnValue = 'cancel'; $('confirm').showModal();
}
function renderConfirmation() {
  if (!selected) return;
  const {container, action} = selected;
  const rearm = action === 'restart-reset';
  $('confirm-title').textContent = rearm ? W('rearm_automatic_restarts') : W('confirm_container', {action: labels()[action]});
  $('confirm-description').textContent = `${container.name} (${container.id.slice(0, 12)})`;
  $('confirm-note').textContent = action.startsWith('maintenance-')
    ? (action === 'maintenance-off' ? W('resume_automatic_rule_actions_on_the_next_cycle_subject_to_existing_cooldowns_and_restart_limits')
      : W('pause_this_agent_s_automatic_rule_actions_for_this_container_monitoring_manual_controls_and_external_notifications_continue_docker_restart_policies_and_other_agents_are_unaffected_the_pause_expires_automatically'))
    : rearm
    ? W('reset_attempts', {count: container.restart_attempts})
    : W('stopping_or_restarting_interrupts_the_service_configured_monitoring_rules_may_subsequently_change_its_state_again');
  $('confirm-action').textContent = labels()[action]; $('confirm-action').disabled = !canAct(container, action);
}
$('confirm').addEventListener('close', async () => {
  const target = selected; selected = null;
  if ($('confirm').returnValue !== 'confirm' || !target) return;
  const current = data?.containers.find(item => item.id === target.container.id);
  if (!current || !canAct(current, target.action)) return;
  const requestId = Array.from(crypto.getRandomValues(new Uint8Array(16)), b => b.toString(16).padStart(2, '0')).join('');
  posting = true; message = () => ''; render();
  try {
    await request('/v1/actions', {method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({request_id: requestId, container_id: current.id, action: target.action})});
    // Keep controls disabled until the accepted record is observed in status.
    unresolved = requestId;
    message = () => W('request_accepted', {action: labels()[target.action]});
  } catch (error) {
    if (!error.rejected) unresolved = requestId;
    message = () => reasons()[error.message] || W('request_rejected', {reason: error.message});
  } finally { posting = false; render(); await refresh(); }
});
$('search').addEventListener('input', renderContainers);
$('refresh').addEventListener('click', refresh);
$('auto').addEventListener('change', () => { schedule(); if ($('auto').checked) refresh(); });
document.addEventListener('visibilitychange', () => {
  clearTimeout(timer);
  if (!document.hidden) { connected = false; render(); refresh(); }
});
// Even a paused refresh or suspended request must not leave old controls live.
setInterval(() => {
  if (connected && performance.now() - receivedAt > 10000) {
    connected = false; render();
  }
}, 1000);
window.MonitAIText.ready.then(refresh);


// AI is explicit and separate from action admission. No key or provider URL is
// stored in the browser; model strings are always rendered through textContent.
const AIText = window.MonitAIText;
let incidentTarget = null;
let incidentPreview = null;
let incidentPending = false;
let incidentGeneration = 0;
function incidentBusy(value) {
  incidentPending = value;
  document.querySelectorAll('#web-language, .auth-language select').forEach(select => { select.disabled = value; });
  $('ai-preview').disabled = value;
  $('ai-language').disabled = value;
  $('ai-explain').disabled = value || !incidentPreview;
}
function incidentFailure(error) {
  $('ai-state').textContent = AIText.t(['errors.' + error.message, 'errors.unknown']);
}
async function openIncident(id) {
  if (incidentPending || !await AIText.ready) return;
  incidentTarget = id;
  $('ai-dialog').showModal();
  await previewIncident();
}
async function previewIncident() {
  if (incidentPending) return;
  const generation = ++incidentGeneration;
  incidentPreview = null; incidentBusy(true);
  $('ai-results').replaceChildren(); $('ai-context').textContent = '';
  $('ai-state').textContent = AIText.t('preparing');
  try {
    const result = await request('/v1/ai/preview', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({container_id: incidentTarget, language: AIText.language})});
    if (generation !== incidentGeneration) return;
    incidentPreview = result;
    $('ai-context').textContent = JSON.stringify(result.context, null, 2);
    $('ai-evidence').open = true;
    $('ai-state').textContent = AIText.t('preview', {freshness: AIText.t(result.context.freshness === 'current' ? 'current' : 'historical'), language: AIText.t('languages.' + result.language), count: result.expires_in});
  } catch (error) { if (generation === incidentGeneration) incidentFailure(error); }
  finally { incidentBusy(false); }
}
async function explainIncident() {
  if (incidentPending || !incidentPreview) return;
  const generation = incidentGeneration;
  const preview = incidentPreview;
  incidentPreview = null; incidentBusy(true);
  $('ai-state').textContent = AIText.t('requesting');
  try {
    const result = await request('/v1/ai/explain', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({container_id: incidentTarget, preview_id: preview.preview_id, language: preview.language})}, 130000);
    if (generation !== incidentGeneration) return;
    $('ai-evidence').open = false;
    $('ai-state').textContent = AIText.t('completed', {elapsed: AIText.number(result.elapsed_ms), input: AIText.number(result.usage?.prompt_tokens), output: AIText.number(result.usage?.completion_tokens)});
    $('ai-results').lang = result.language || preview.language;
    const sections = ['hypotheses', 'missing_evidence', 'suggested_checks'];
    for (const key of sections) {
      const section = node('section'); section.append(node('h3', '', AIText.t('sections.' + key)));
      const list = node('ul');
      for (const item of result.analysis[key]) {
        list.append(node('li', '', typeof item === 'string' ? item : `${item.text}${item.evidence.length ? ' [' + item.evidence.join(', ') + ']' : ''}`));
      }
      if (!list.children.length) section.append(node('p', '', AIText.t('none')));
      else section.append(list);
      $('ai-results').append(section);
    }
  } catch (error) { if (generation === incidentGeneration) incidentFailure(error); }
  finally { incidentBusy(false); }
}
$('ai-preview').addEventListener('click', previewIncident);
$('ai-explain').addEventListener('click', explainIncident);
$('ai-close').addEventListener('click', () => $('ai-dialog').close());
$('ai-dialog').addEventListener('close', () => {
  incidentGeneration++;
  incidentPreview = null;
  // Closing does not cancel or repeat a potentially billed server request.
});

function translateIncident() {
  if (!AIText.available) return;
  for (const row of rows.values()) row.article.remove();
  rows.clear();
  render();
  renderConfirmation();
  renderVersion();
  $('ai-dialog').lang = AIText.language;
  $('ai-language').value = AIText.language;
  document.querySelectorAll('[data-ai-text]').forEach(element => { element.textContent = AIText.t(element.dataset.aiText); });
  renderContainers();
}
AIText.ready.then(translateIncident);
$('ai-language').addEventListener('change', async event => {
  if (incidentPending) { event.target.value = AIText.language; return; }
  await AIText.select(event.target.value);
});
document.addEventListener('monit-language', () => {
  // Consent belongs to the previous language. A new preview never calls a model.
  incidentGeneration++;
  incidentPreview = null;
  translateIncident();
  if ($('ai-dialog').open && !incidentPending) previewIncident();
});


const STORAGE_CATEGORIES = ['images', 'containers', 'volumes', 'build_cache'];
const STORAGE_DISPLAY_FIELDS = [
  ['total_bytes','total'], ['active_bytes','active'], ['unused_bytes','unused'],
  ['unique_active_bytes','unique_active'], ['unique_unused_bytes','unique_unused'],
  ['shared_bytes','shared'], ['reclaimable_bytes','reclaimable']
];
function renderStorage() {
  const panel = $('storage-panel'), sample = data?.storage;
  panel.hidden = !sample?.enabled;
  if (panel.hidden) return;
  const S = (key, values) => window.MonitAIText.t('storage.' + key, values);
  const state = connected ? sample.state : 'unavailable';
  const fresh = connected && ['ok','partial'].includes(state);
  const measured = value => Number.isFinite(value) ? (value < 0 ? '−' : '') + bytes(Math.abs(value)) : S('unknown');
  $('storage-state').textContent = S('states.' + state);
  $('storage-age').textContent = S('collected', {time: date(sample.collected_at), age: number(sample.age_seconds)});
  const alerts = $('storage-alerts'); alerts.replaceChildren();
  for (const alert of fresh ? sample.alerts || [] : []) {
    const item = node('li', '', S('alert', {severity:S(alert.severity), name:alert.filesystem,
      resource:S('resources.' + alert.resource), value:percent(alert.value)}));
    item.dataset.severity = alert.severity; alerts.append(item);
  }
  const filesystems = $('storage-filesystems'); filesystems.replaceChildren();
  for (const row of fresh ? sample.filesystems : []) {
    const card = node('article'); card.append(node('h3', '', row.name), node('p', '', S('states.' + row.state)));
    const list = node('dl');
    for (const [label, value] of [['disk',percent(row.disk_percent)],['inodes',percent(row.inode_percent)],
      ['total',measured(row.disk_total)],['available',measured(row.disk_available)]]) {
      list.append(node('dt','',S(label)), node('dd','', row.state === 'ok' ? value : S('unknown')));
    }
    card.append(list); filesystems.append(card);
  }
  const host = $('storage-host'); host.replaceChildren();
  if (fresh && sample.host && sample.host.state !== 'disabled') {
    host.append(node('h3','',S('host')), node('p','',S('states.'+sample.host.state)), node('p','',S('host_note')));
    const list = node('dl');
    for (const [label, value] of [['cpu',sample.host.cpu_percent], ['memory',sample.host.memory_percent]]) {
      list.append(node('dt','',S(label)), node('dd','', Number.isFinite(value) ? percent(value) : S('unknown')));
    }
    host.append(list);
  }
  $('storage-docker-state').textContent = S('states.' + (fresh ? sample.docker.state : state));
  const categories = $('storage-categories'); categories.replaceChildren();
  for (const name of fresh ? STORAGE_CATEGORIES : []) {
    const row = sample.docker.categories[name]; if (!row) continue;
    const card = node('article'); card.dataset.category = name;
    card.append(node('h3','',S('categories.'+name)), node('p','',S('states.'+row.state)));
    const list = node('dl');
    for (const [field,label] of STORAGE_DISPLAY_FIELDS) {
      if (!(field in row)) continue;
      list.append(node('dt','',S(label)),node('dd','',measured(row[field])));
    }
    for (const [field,label] of [['active_count','active'],['unused_count','unused']]) {
      list.append(node('dt','',S(label)),node('dd','',row[field] == null ? S('unknown') : S('category_count',{count:row[field]})));
    }
    card.append(list);
    if (row.unsupported_driver_count) card.append(node('p', '', S('unsupported_volumes', {count:row.unsupported_driver_count})));
    const trend = sample.trends?.[name];
    if (trend) card.append(node('p','',S('growth',{bytes:measured(trend.delta_bytes),seconds:number(trend.elapsed_seconds)})));
    categories.append(card);
  }
  const details = $('storage-containers'); details.replaceChildren();
  const containers = fresh ? sample.docker.containers || [] : [];
  $('storage-container-details').hidden = containers.length === 0;
  for (const row of [...containers].sort((a,b)=>(b.writable_bytes??-1)-(a.writable_bytes??-1)).slice(0,50)) {
    const item = node('p','');
    item.append(node('code','',row.id), node('span','', ' · ' + measured(row.writable_bytes)),
      node('span','', ' · ' + window.MonitAIText.t('states.' + row.state, {defaultValue:row.state})),
      node('span','', ' · ' + S('created',{time:row.created_at == null ? S('unknown') : new Date(row.created_at*1000).toLocaleString(window.MonitAIText.language)})));
    details.append(item);
  }
}
