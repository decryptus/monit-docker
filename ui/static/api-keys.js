'use strict';
window.MonitApiKeys = (() => {
  const text = window.MonitAIText;
  const t = (key, values) => text.t('apiKeys.' + key, values);
  let dialog, generation = 0;
  const node = (tag, key) => {
    const item = document.createElement(tag);
    if (key) { item.dataset.keyText = key; item.textContent = t(key); }
    return item;
  };
  function close() {
    generation++;
    if (dialog) { dialog.querySelectorAll('input').forEach(input => { input.value = ''; }); dialog.close(); dialog.remove(); dialog = null; }
  }
  document.addEventListener('monit-auth-lost', close);
  document.addEventListener('monit-language', () => {
    if (!dialog) return;
    dialog.lang = text.language;
    dialog.querySelectorAll('[data-key-text]').forEach(item => { item.textContent = t(item.dataset.keyText); });
    dialog.querySelectorAll('[data-expires]').forEach(item => { item.textContent = expiry(Number(item.dataset.expires)); });
  });
  const expiry = value => t('expires', {date: new Intl.DateTimeFormat(text.language, {dateStyle: 'medium', timeStyle: 'short'}).format(new Date(value * 1000))});
  async function request(data) {
    const response = await window.MonitAuth.fetch('/v1/auth/tokens', {cache: 'no-store', signal: AbortSignal.timeout(10000),
      ...(data ? {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(data)} : {})});
    if (!response.ok) throw new Error('key_operation_failed');
    return response.json();
  }
  async function open() {
    close(); const current = generation;
    dialog = node('dialog'); dialog.id = 'api-keys-dialog'; dialog.className = 'api-keys-dialog'; dialog.lang = text.language;
    const title = node('h2', 'title'); title.id = 'api-keys-title'; dialog.setAttribute('aria-labelledby', title.id);
    const dismiss = node('button', 'close'); dismiss.type = 'button'; dismiss.addEventListener('click', close);
    const error = node('p'); error.className = 'auth-error'; error.setAttribute('role', 'alert');
    const list = node('ul'); list.className = 'api-keys-list';
    const form = node('form'); form.className = 'auth-form';
    const name = node('input'); name.name = 'name'; name.required = true; name.maxLength = 80; name.autocomplete = 'off';
    const nameWrap = node('label'); nameWrap.append(node('span', 'name'), name);
    const ttl = node('select'); ttl.name = 'ttl';
    for (const [value, key] of [[86400, 'day'], [604800, 'week'], [2592000, 'month']]) { const option = node('option', key); option.value = value; ttl.append(option); }
    const ttlWrap = node('label'); ttlWrap.append(node('span', 'ttl'), ttl);
    const scopes = node('fieldset'); scopes.append(node('legend', 'permissions'));
    const create = node('button', 'create'); create.type = 'submit'; create.disabled = true;
    const output = node('section'); output.hidden = true;
    const secret = node('input'); secret.readOnly = true; secret.autocomplete = 'off'; secret.spellcheck = false;
    const secretWrap = node('label'); secretWrap.append(node('span', 'secret'), secret);
    output.append(node('p', 'once'), secretWrap);
    form.append(nameWrap, ttlWrap, scopes, create);
    dialog.append(title, node('p', 'intro'), node('p', 'limit'), list, form, output, error, dismiss);
    dialog.addEventListener('cancel', event => { event.preventDefault(); close(); });
    document.body.append(dialog); dialog.showModal();
    const fail = () => { if (current === generation) { error.dataset.keyText = 'error'; error.textContent = t('error'); } };
    const clearError = () => { error.textContent = ''; delete error.dataset.keyText; };
    async function refresh() {
      const data = await request(); if (current !== generation) return;
      list.replaceChildren();
      if (!data.keys.length) list.append(node('li', 'empty'));
      for (const key of data.keys) {
        const item = node('li'), label = node('strong'); label.textContent = key.name || t('unnamed');
        const permissions = node('span'); permissions.textContent = key.scopes.join(', ');
        const expires = node('span'); expires.dataset.expires = key.expires_at; expires.textContent = expiry(key.expires_at);
        const revoke = node('button', 'revoke'); revoke.type = 'button';
        revoke.addEventListener('click', async () => {
          revoke.disabled = true; clearError();
          try { await request({operation: 'revoke', id: key.id}); if (current !== generation) return; secret.value = ''; output.hidden = true; await refresh(); }
          catch (_) { fail(); revoke.disabled = false; }
        });
        item.append(label, permissions, expires, revoke); list.append(item);
      }
      if (!scopes.querySelector('input')) {
        for (const scope of data.available_scopes) {
          const input = node('input'); input.type = 'checkbox'; input.value = scope; input.checked = scope === 'status:read';
          const label = node('label'); label.append(input, node('span', scope === 'status:read' ? 'status' : 'audit')); scopes.append(label);
        }
      }
      create.disabled = !data.available_scopes.length;
    }
    form.addEventListener('submit', async event => {
      event.preventDefault(); create.disabled = true; clearError(); secret.value = ''; output.hidden = true;
      try {
        const result = await request({operation: 'create', name: name.value.trim(), ttl: Number(ttl.value),
          scopes: [...scopes.querySelectorAll('input:checked')].map(input => input.value)});
        if (current !== generation) return;
        secret.value = result.secret; output.hidden = false; name.value = ''; secret.focus(); secret.select();
        await refresh();
      } catch (_) { fail(); }
      finally { if (current === generation) create.disabled = !scopes.querySelector('input'); }
    });
    try { await refresh(); } catch (_) { fail(); }
  }
  return {open};
})();
