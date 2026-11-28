'use strict';
var W = (key, values) => window.MonitAIText.t('web.' + key, values);
const $ = id => document.getElementById(id);
const notices = new Map();
function translatedError(translate) { return Object.assign(new Error(translate()), {translate}); }
function notice(id, render) { notices.set(id, render); $(id).textContent = render(); }
const ERRORS = () => ({
  400: W('invalid_filters_or_cursor_check_the_filters_or_choose_latest_events'),
  401: W('sign_in_to_view_the_journal'), 403: W('journal_access_was_denied_check_the_authenticated_proxy_configuration'),
  404: W('the_private_journal_is_not_enabled_on_this_agent'), 410: W('this_view_expired_after_rotation_or_a_restart_choose_latest_events'),
  503: W('the_journal_is_busy_or_unavailable_try_again_shortly')
});
const DETAIL_FIELDS = ['category', 'event', 'result', 'source', 'actor', 'host', 'event_id', 'correlation_id', 'container_id', 'command_id', 'rule_id', 'reason', 'error_code', 'exit_code', 'duration_ms', 'channel', 'notification_id', 'alert_name', 'alert_status', 'delivery_status'];
const ACTION_LABELS = () => ({
  start: W('start'), stop: W('stop'), restart: W('restart'), pause: W('pause'), unpause: W('resume'),
  'maintenance-15m': W('maintenance_pause_15_minutes'),
  'maintenance-1h': W('maintenance_pause_1_hour'), 'maintenance-off': W('maintenance_resume'),
  'restart-reset': W('restart_budget_reset')
});
const FILTER_LABELS = () => ({since: W('from'), until: W('to'), container: W('container'), source: W('source'), category: W('category'), result: W('result')});
const RESULT_LABELS = () => ({pending: W('pending_queued_or_in_progress'), succeeded: W('succeeded'), failed: W('failed'), unknown: W('outcome_unknown'), rejected: W('rejected'), skipped: W('skipped'), simulated: W('simulation'), accepted: W('accepted'), received: W('received')});
const ACTION_ERRORS = () => ({...ERRORS(), 400: W('invalid_action_filter_or_cursor_try_refresh_action'), 410: W('this_action_view_expired_choose_refresh_action')});
function eventPresentation(record) {
  const outcome = record.result || record.event;
  const states = {
    unknown: ['warning', W('outcome_unknown'), 'unknown'],
    failed: ['danger', W('failed'), 'failed'], rejected: ['danger', W('rejected'), 'rejected'],
    succeeded: ['success', W('succeeded'), 'completed'], skipped: ['warning', W('skipped'), 'skipped'],
    simulated: ['secondary', W('simulation'), 'simulated'],
    accepted: ['info', W('accepted'), 'accepted'], received: ['info', W('received'), 'received']
  };
  const pending = {
    queued: ['info', W('queued'), 'queued'], started: ['progress', W('in_progress'), 'started']
  };
  const state = (Object.hasOwn(states, outcome) && states[outcome]) || ((outcome === 'pending' || !record.result) && Object.hasOwn(pending, record.event) && pending[record.event])
    || ['secondary', outcome || W('recorded'), record.event || 'recorded'];
  const action = record.category === 'notification' ? W('notification')
    : (Object.hasOwn(ACTION_LABELS(), record.action) && ACTION_LABELS()[record.action]) || record.action || W('action');
  const target = record.container_name || record.container_id
    ? W('target_container', {value: record.container_name || record.container_id})
    : record.alert_name ? W('target_alert', {value: record.alert_name}) : record.channel ? W('target_channel', {value: record.channel}) : null;
  const source = record.source === 'manual' ? W('manual_action')
    : record.source === 'automatic' ? W('automatic_action') : W('event_source', {value: record.source || window.MonitAIText.t('states.unknown')});
  const actor = record.actor ? W('event_actor', {value: record.actor}) : W('actor_unknown');
  const sourceTone = record.source === 'manual' ? 'manual' : record.source === 'automatic' ? 'automatic' : 'neutral';
  return {tone: state[0], status: state[1],
    title: W('event_title', {action, state: window.MonitAIText.t('states.' + state[2], {defaultValue: state[2]})}), target,
    source, sourceTone, actor, host: record.host && W('event_host', {value: record.host})};
}
let filters = new URLSearchParams();
let history = [null];
let pageIndex = 0;
let current = null;
let controller = null;
let generation = 0;
let loading = false;
let exporting = false;
const ACTION_EVENT_LIMIT = 500;
let actionView = null;
let actionController = null;
let actionGeneration = 0;

function node(tag, className, text) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (text !== undefined) element.textContent = text;
  return element;
}
function filterTag(className, text, key, value) {
  const field = $('log-filters').elements.namedItem(key);
  const supported = value && (field.tagName !== 'SELECT' || Array.from(field.options).some(option => option.value === value));
  const tag = node(supported ? 'button' : 'span', className, text);
  if (supported) {
    tag.type = 'button';
    tag.classList.add('log-filter-link');
    tag.title = W('filter_by', {label: FILTER_LABELS()[key].toLowerCase(), value: key === 'result' ? RESULT_LABELS()[value] : value});
    tag.setAttribute('aria-label', tag.title);
    tag.setAttribute('aria-pressed', String(filters.get(key) === value));
    tag.addEventListener('click', () => {
      const next = new URLSearchParams(filters);
      next.set(key, value);
      setFilters(next);
      $('active-log-filters').querySelector(`[data-filter="${key}"]`).focus();
    });
  }
  return tag;
}
function setFilters(next) {
  filters = next;
  renderFilters();
  load(null, 0, true);
}
function renderFilters() {
  const active = $('active-log-filters');
  active.replaceChildren();
  for (const [key, label] of Object.entries(FILTER_LABELS())) {
    const value = filters.get(key) || '';
    const field = $('log-filters').elements.namedItem(key);
    const date = value && (key === 'since' || key === 'until') ? new Date(value) : null;
    field.value = date ? new Date(date.getTime() - date.getTimezoneOffset() * 60000).toISOString().slice(0, 16) : value;
    if (!value) continue;
    const display = date ? date.toLocaleString(window.MonitAIText.language) : key === 'result' ? RESULT_LABELS()[value] || value : value;
    const remove = node('button', 'log-tag', W('filter_chip', {label, value: display}));
    remove.type = 'button';
    remove.dataset.filter = key;
    remove.setAttribute('aria-label', W('remove_filter', {label: label.toLowerCase(), value: display}));
    remove.addEventListener('click', () => {
      const remaining = new URLSearchParams(filters);
      remaining.delete(key);
      setFilters(remaining);
      (active.querySelector('button') || $('log-filters').querySelector('[type="submit"]')).focus();
    });
    active.append(remove);
  }
  active.hidden = filters.size === 0;
}
function controls() {
  $('previous-logs').disabled = loading || exporting || pageIndex === 0;
  $('older-logs').disabled = loading || exporting || !current?.next_cursor;
  for (const id of ['export-jsonl', 'export-csv']) $(id).disabled = loading || exporting || !current?.records.length;
}
function eventRow(record, interactive = true) {
  const presentation = eventPresentation(record);
  const row = node('li', 'log-event');
  row.dataset.tone = presentation.tone;
  const heading = node('div', 'log-event-heading');
  const stamp = node('time', '', new Date(record.timestamp).toLocaleString(window.MonitAIText.language));
  stamp.dateTime = record.timestamp;
  const result = interactive ? filterTag('badge', presentation.status, 'result', record.result) : node('span', 'badge', presentation.status);
  result.dataset.result = record.result || '';
  const title = node('h3', '', presentation.title);
  heading.append(title);
  if (presentation.host) {
    const host = node('span', 'log-heading-part');
    host.append(node('span', 'log-separator', '·'), node('span', 'log-tag log-host', presentation.host));
    heading.append(host);
  }
  const date = node('span', 'log-heading-part log-date');
  date.append(node('span', 'log-separator', '·'), stamp);
  heading.append(date);
  const summary = node('p', 'log-meta');
  const source = interactive ? filterTag('log-tag', presentation.source, 'source', record.source) : node('span', 'log-tag', presentation.source);
  source.dataset.kind = presentation.sourceTone;
  if (presentation.target) summary.append(interactive ? filterTag('log-tag log-target', presentation.target, 'container', record.container_id || record.container_name) : node('span', 'log-tag log-target', presentation.target));
  summary.append(source, node('span', 'log-tag', presentation.actor), result);
  const details = node('details');
  details.append(node('summary', '', W('event_details')));
  const values = node('dl');
  for (const key of DETAIL_FIELDS) {
    if (record[key] === null || record[key] === undefined) continue;
    values.append(node('dt', '', window.MonitAIText.t('fields.' + key)), node('dd', '', String(record[key])));
  }
  details.append(values);
  row.append(heading, summary);
  if (record.reason !== null && record.reason !== undefined && record.reason !== '') {
    const reason = node('p', 'log-reason');
    reason.append(node('strong', '', W('reason')), node('code', '', String(record.reason)));
    row.append(reason);
  }
  if (interactive && record.category === 'action' && typeof record.correlation_id === 'string' && record.correlation_id.length > 0 && record.correlation_id.length <= 256) {
    const view = node('button', 'log-tag log-view-action', W('view_action'));
    view.type = 'button';
    view.addEventListener('click', () => openAction(record.correlation_id));
    summary.append(view);
  }
  if (!interactive && Number.isFinite(record.duration_ms) && record.duration_ms >= 0) {
    row.append(node('p', 'log-reason', W('duration', {value: window.MonitAIText.number(record.duration_ms)})));
  }
  row.append(details);
  return row;
}
function render(updateNotice = true) {
  const fragment = document.createDocumentFragment();
  for (const record of current.records) fragment.append(eventRow(record));
  $('log-events').replaceChildren(fragment);
  $('log-count').textContent = String(current.records.length);
  $('log-empty').hidden = current.records.length !== 0;
  $('log-page').textContent = W('page', {value: window.MonitAIText.number(pageIndex + 1)});
  if (updateNotice) notice('log-notice', () => current.next_cursor
    ? current.records.length ? W('more_history_is_available_choose_older_events_to_continue') : W('no_matches_in_this_part_of_the_journal_choose_older_events_to_continue_searching')
    : current.records.length ? W('end_of_retained_history_for_these_filters') : W('no_matching_events_in_the_remaining_history'));
}
async function load(cursor, index, reset = false) {
  controller?.abort();
  controller = new AbortController();
  const pending = controller;
  const mine = ++generation;
  loading = true; current = null; controls();
  $('log-events').replaceChildren(); $('log-count').textContent = '0'; $('log-empty').hidden = true;
  $('log-notice').dataset.error = 'false';
  notice('log-notice', () => W('loading_events'));
  const params = new URLSearchParams(filters);
  if (cursor) params.set('cursor', cursor);
  const timeout = setTimeout(() => pending.abort(), 10000);
  try {
    const response = await (window.MonitAuth ? window.MonitAuth.fetch : fetch)('/v1/audit?' + params, {cache: 'no-store', credentials: 'same-origin', signal: pending.signal});
    if (!response.ok) throw translatedError(() => ERRORS()[response.status] || W('unable_to_load_events_check_the_filters_and_try_again'));
    const result = await response.json();
    if (mine !== generation) return;
    current = result; pageIndex = index;
    if (reset) history = [result.page_cursor];
    else history[index] = result.page_cursor;
    render();
  } catch (error) {
    if (mine === generation) {
      $('log-notice').dataset.error = 'true';
      notice('log-notice', () => error.name === 'AbortError' ? W('the_request_timed_out_try_again') : error.translate ? error.translate() : error.message);
    }
  } finally {
    clearTimeout(timeout);
    if (mine === generation) { loading = false; controls(); }
  }
}
function applyFilters() {
  const next = new URLSearchParams();
  for (const [key, value] of new FormData($('log-filters'))) {
    if (!value) continue;
    next.set(key, key === 'since' || key === 'until' ? new Date(value).toISOString() : value);
  }
  setFilters(next);
}
function openAction(id) {
  actionView = {id, records: [], next: null, loading: false};
  $('action-correlation').textContent = id;
  $('action-dialog').showModal();
  loadAction(true, current.records.filter(record => record.category === 'action' && record.correlation_id === id));
}
function actionControls() {
  $('refresh-action').disabled = !actionView || actionView.loading;
  $('older-action').disabled = !actionView || actionView.loading || !actionView.next || actionView.records.length >= ACTION_EVENT_LIMIT;
}
async function loadAction(reset = false, preview = []) {
  if (!actionView || (actionView.loading && !reset)) return;
  actionController?.abort();
  actionController = new AbortController();
  const pending = actionController;
  const mine = ++actionGeneration;
  const view = actionView;
  if (reset) {
    view.records = preview.slice(0, ACTION_EVENT_LIMIT);
    view.next = null;
    $('action-events').replaceChildren(...view.records.slice().reverse().map(record => eventRow(record, false)));
  }
  view.loading = true;
  actionControls();
  $('action-notice').dataset.error = 'false';
  notice('action-notice', () => reset && view.records.length
    ? W('loading_action_events_showing_previously_loaded_events_while_checking_retained_history') : W('loading_action_events'));
  const params = new URLSearchParams({category: 'action', correlation_id: view.id});
  if (!reset && view.next) params.set('cursor', view.next);
  const timeout = setTimeout(() => pending.abort(), 10000);
  try {
    const response = await (window.MonitAuth ? window.MonitAuth.fetch : fetch)('/v1/audit?' + params, {cache: 'no-store', credentials: 'same-origin', signal: pending.signal});
    if (!response.ok) throw translatedError(() => ACTION_ERRORS()[response.status] || W('unable_to_load_action_events_try_refresh_action'));
    const result = await response.json();
    if (mine !== actionGeneration) return;
    if (reset) view.records = [];
    const remaining = ACTION_EVENT_LIMIT - view.records.length;
    const truncated = result.records.length > remaining;
    view.records.push(...result.records.slice(0, remaining));
    view.next = result.next_cursor;
    $('action-events').replaceChildren(...view.records.slice().reverse().map(record => eventRow(record, false)));
    notice('action-notice', () => view.next || truncated
      ? view.records.length >= ACTION_EVENT_LIMIT ? W('display_limit_reached_500_events_earlier_events_may_exist') : W('action_more', {count: view.records.length})
      : view.records.length ? W('action_end', {count: view.records.length}) : W('no_matching_action_events_remain_in_retained_history'));
  } catch (error) {
    if (mine === actionGeneration) {
      $('action-notice').dataset.error = 'true';
      notice('action-notice', () => error.name === 'AbortError' ? W('the_request_timed_out_try_refresh_action') : error.translate ? error.translate() : error.message);
      if (reset && view.records.length) { const previous = notices.get('action-notice'); notice('action-notice', () => previous() + W('displayed_events_are_previously_loaded_and_may_be_incomplete_or_outdated')); }
    }
  } finally {
    clearTimeout(timeout);
    if (mine === actionGeneration) { view.loading = false; actionControls(); }
  }
}
$('close-action').addEventListener('click', () => $('action-dialog').close());
$('action-dialog').addEventListener('close', () => {
  if ($('action-dialog').open) return;
  ++actionGeneration;
  actionController?.abort();
  actionView = null;
  $('action-events').replaceChildren();
});
$('refresh-action').addEventListener('click', () => loadAction(true, actionView?.records || []));
$('older-action').addEventListener('click', () => loadAction());
async function download(format) {
  if (!current || loading || exporting) return;
  const params = new URLSearchParams(filters);
  params.set('cursor', current.page_cursor); params.set('format', format);
  exporting = true; controls();
  $('log-notice').dataset.error = 'false';
  notice('log-notice', () => W('preparing_export'));
  const abort = new AbortController();
  const timeout = setTimeout(() => abort.abort(), 10000);
  try {
    const response = await (window.MonitAuth ? window.MonitAuth.fetch : fetch)('/v1/audit/export?' + params, {cache: 'no-store', credentials: 'same-origin', signal: abort.signal});
    if (!response.ok) throw translatedError(() => ERRORS()[response.status] || W('export_failed_refresh_the_journal_and_try_again'));
    const url = URL.createObjectURL(await response.blob());
    const link = node('a'); link.href = url; link.download = `monit-docker-events.${format}`;
    document.body.append(link); link.click(); link.remove();
    notice('log-notice', () => W('export_ready'));
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  } catch (error) { $('log-notice').dataset.error = 'true'; notice('log-notice', () => error.name === 'AbortError' ? W('export_timed_out_try_again') : error.translate ? error.translate() : error.message); }
  finally { clearTimeout(timeout); exporting = false; controls(); }
}
$('log-filters').addEventListener('submit', event => { event.preventDefault(); applyFilters(); });
$('reset-logs').addEventListener('click', () => { $('log-filters').reset(); applyFilters(); });
$('refresh-logs').addEventListener('click', applyFilters);
$('older-logs').addEventListener('click', () => { if (current?.next_cursor) load(current.next_cursor, pageIndex + 1); });
$('previous-logs').addEventListener('click', () => { if (pageIndex) load(history[pageIndex - 1], pageIndex - 1); });
$('export-jsonl').addEventListener('click', () => download('jsonl'));
$('export-csv').addEventListener('click', () => download('csv'));
window.MonitAIText.ready.then(applyFilters);
document.addEventListener('monit-language', () => {
  renderFilters();
  if (current) render(false);
  if (actionView) $('action-events').replaceChildren(...actionView.records.slice().reverse().map(record => eventRow(record, false)));
  for (const [id, renderNotice] of notices) $(id).textContent = renderNotice();
});
