'use strict';
window.MonitOAuth = (() => {
  const text = window.MonitAIText;
  const t = (key, values) => text.t('oauth.' + key, values);
  let dialog, generation = 0, authGeneration = 0;
  const node = (tag, key) => {
    const item = document.createElement(tag);
    if (key) { item.dataset.oauthText = key; item.textContent = t(key); }
    return item;
  };
  function translate() {
    document.querySelectorAll('[data-oauth-text]').forEach(item => { item.textContent = t(item.dataset.oauthText); });
    if (dialog) dialog.lang = text.language;
  }
  document.addEventListener('monit-language', translate);
  function close() { generation++; if (dialog) { dialog.close(); dialog.remove(); dialog = null; } }
  document.addEventListener('monit-auth-lost', () => {
    authGeneration++; close(); const panel = document.getElementById('oauth-consent');
    if (panel) panel.replaceChildren(node('p', 'signIn'));
  });
  async function request(path, data) {
    const response = await window.MonitAuth.fetch('/v1/auth/oauth/' + path, {cache: 'no-store', signal: AbortSignal.timeout(10000),
      ...(data ? {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(data)} : {})});
    if (!response.ok) throw new Error('oauth_failed');
    return response.json();
  }
  async function open() {
    close(); const current = generation;
    dialog = node('dialog'); dialog.id = 'oauth-grants-dialog'; dialog.className = 'api-keys-dialog'; dialog.lang = text.language;
    const title = node('h2', 'connections'); title.id = 'oauth-grants-title'; dialog.setAttribute('aria-labelledby', title.id);
    const list = node('ul'); list.className = 'api-keys-list';
    const error = node('p'); error.setAttribute('role', 'alert');
    const dismiss = node('button', 'close'); dismiss.addEventListener('click', close);
    dialog.append(title, list, error, dismiss); document.body.append(dialog); dialog.showModal();
    dialog.addEventListener('cancel', event => { event.preventDefault(); close(); });
    const fail = () => { if (current === generation) { error.dataset.oauthText = 'error'; error.textContent = t('error'); } };
    async function refresh() {
      const data = await request('grants'); if (current !== generation) return;
      list.replaceChildren(); if (!data.grants.length) list.append(node('li', 'empty'));
      for (const grant of data.grants) {
        const row = node('li'), name = node('strong'), scopes = node('span'), revoke = node('button', 'revoke');
        name.textContent = grant.name; scopes.textContent = grant.scopes.join(', ');
        revoke.addEventListener('click', async () => {
          revoke.disabled = true;
          try { await request('grants', {id: grant.id}); await refresh(); }
          catch (_) { fail(); revoke.disabled = false; }
        });
        row.append(name, scopes, revoke); list.append(row);
      }
    }
    try { await refresh(); } catch (_) { fail(); }
  }
  async function consent() {
    const panel = document.getElementById('oauth-consent'); if (!panel) return;
    await text.ready; await window.MonitAuth.ready; translate();
    const current = authGeneration;
    try {
      const query = location.search.slice(1);
      const data = await request('prepare', {query});
      if (current !== authGeneration) return;
      history.replaceState(null, '', location.pathname);
      const title = node('h1', 'authorize'), name = node('p'), redirect = node('p');
      name.textContent = data.name; redirect.textContent = data.redirect_uri;
      const scopes = node('ul');
      for (const scope of data.scopes) scopes.append(node('li', scope === 'status:read' ? 'status' : 'audit'));
      const allow = node('button', 'allow'), deny = node('button', 'deny'), error = node('p');
      allow.className = 'primary'; error.setAttribute('role', 'alert');
      panel.replaceChildren(title, node('p', 'intro'), name, node('p', 'redirect'), redirect, scopes, node('p', 'readOnly'), allow, deny, error);
      async function finish(approved) {
        allow.disabled = deny.disabled = true;
        try {
          const result = await request('consent', {request_id: data.request_id, approved});
          if (current !== authGeneration) return;
          location.assign(result.redirect_uri);
        } catch (_) { if (current === authGeneration) { error.dataset.oauthText = 'error'; error.textContent = t('error'); } }
      }
      allow.addEventListener('click', () => finish(true)); deny.addEventListener('click', () => finish(false));
    } catch (_) { if (current === authGeneration) panel.replaceChildren(node('p', 'error')); }
  }
  // All scripts are deferred; auth.js is evaluated before this callback runs.
  document.addEventListener('DOMContentLoaded', consent);
  return {open};
})();
