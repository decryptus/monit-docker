# Read-only MCP and API keys

**Development feature, not included in 2.1.1 or 2.2.0rc1.** Install a release
that explicitly includes MCP before using these options. See the
[French guide](mcp-fr.md) and [account setup](authentication.md).

MCP lets a compatible assistant query Monit-Docker's cached monitoring data.
It neither calls a model provider nor requires an OpenAI/Anthropic API key.
The client supplies a dedicated Monit-Docker API key. Model subscriptions and
provider credentials, if needed by that client, are managed separately.

## Enable the endpoint

MCP is **off by default**. It requires the existing SQLite authentication mode;
legacy proxy passwords and static proxy secrets cannot enable it.

```sh
monit-docker serve --auth-db /var/lib/monit-docker/auth/auth.db \
  --auth-origin https://monitor.example --mcp
```

Equivalent YAML, used with `monit-docker -c config.yml serve`:

```yaml
serve:
  auth_db: /var/lib/monit-docker/auth/auth.db
  auth_origin: https://monitor.example
  mcp: true
```

Use the updated `ui/nginx/sqlite.conf` TLS proxy and keep the agent private.
It forwards `/mcp` to the same agent and preserves Authorization, Host, Origin
and MCP headers. The public URL is `https://monitor.example/mcp`. Requests with
an Origin must match `auth_origin` exactly; Host must match its authority.
Machine clients may omit Origin. There is no CORS endpoint. `--no-mcp` disables
MCP even when YAML enables it. Without activation `/mcp` returns 404.

For journal access also configure an audit file and `serve.auth_audit: true`
(or `--auth-audit` with the global `--audit-file` option).

## Create, list and revoke keys

Sign in to the matching web UI and open **API keys** in the account toolbar.
Choose a name, permissions and validity (1, 7 or 30 days). Copy the new key into
your client's secret store immediately: the secret is shown once, never listed
again and never saved in browser storage. Closing the dialog or losing the
session clears it. The list shows active keys, scopes and expiration. **Revoke**
blocks future requests immediately. Logging out alone does not revoke API keys.

Only an authenticated session can manage its own keys. Even an administrator
cannot use this API to enumerate or revoke another account's keys. API keys
cannot mint other keys. Browser mutations require CSRF; native sessions use the
existing Session + CSRF contract. At most 50 active keys per account, with a
maximum validity of 30 days. Names are limited to 80 printable characters.

Offline administration is also available:

```sh
monit-docker auth token --database /var/lib/monit-docker/auth/auth.db \
  --username reader@example.com --scope status:read --label 'Assistant' \
  --ttl 86400 --output-file /private/assistant.key
monit-docker auth tokens --database /var/lib/monit-docker/auth/auth.db \
  --username reader@example.com
monit-docker auth token-revoke --database /var/lib/monit-docker/auth/auth.db \
  --username reader@example.com --key-id PUBLIC_ID_FROM_LIST
```

The output file must be new; it is created with mode 0600. A write failure
revokes the just-issued key. CLI output contains metadata, never the secret.
Existing unnamed tokens remain visible and revocable. The CLI retains its
existing ability to issue other account scopes for non-MCP integrations; the
web key screen only issues the two read scopes below.

## Permissions and tools

| Scope | MCP tools | Availability |
| --- | --- | --- |
| `status:read` | `get_status`, `list_containers`, `get_container` | Viewer, operator or admin account |
| `audit:read` | `list_audit_events` | Operator/admin and explicitly enabled journal reader |

Scopes must be a subset of the account's rights. Permissions cover the whole
local instance, not individual containers. Prefer a dedicated viewer account
and one key per client. Journal access can disclose operational event details.
Role/password changes and account disabling revoke all existing keys; expiration
and revocation are checked on every HTTP request, without restarting the agent.

Tools/list filters the visible tools, and tools/call independently checks rights.
Even a key with `actions:write` cannot restart, stop, execute commands, change
configuration or manage accounts through MCP. No write tools exist.

- `get_status` returns freshness, readiness and a container count.
- `list_containers` accepts `offset`, `limit` (1–100) and `search` (literal
  case-insensitive name/ID substring, up to 128 characters). `next_offset` is
  null on the last page. Pagination reads the current cache on each call.
- `get_container` requires an exact lowercase 64-hex-character `id` and returns
  allowlisted measurements. It exposes no environment, logs or Docker config.
- `list_audit_events` accepts `filters` and `cursor`, reusing the
  [bounded audit reader](audit.md). Filters are `since`, `until`, `container`,
  `source`, `category`, `result`, `correlation_id`. Cursors expire and are bound
  to the account and filters; continue with the same filters. No export tool.

A stale or failed monitoring cycle never returns old measurements as current:
status reports `ready: false`, the list is empty, and a detail read reports
`snapshot_unavailable`. Container names and journal text are untrusted data,
not instructions for the assistant.

## Client compatibility and limits

The endpoint implements **MCP 2025-11-25 Streamable HTTP**, with stateless JSON
responses. It is tested with the official Python MCP SDK 1.26.0. Use a client
that supports a custom `Authorization: Bearer <key>` header and that protocol.
Do not put the key in the URL or commit client configuration containing it.

This implementation does **not** provide OAuth discovery/authorization,
stdio transport, persistent sessions, SSE notifications, prompts or resources.
Clients requiring OAuth without custom Bearer headers need a future compatible
authorization integration; compatibility with every assistant is not implied.

Each POST advertises `Accept: application/json, text/event-stream`; after
initialization send `MCP-Protocol-Version: 2025-11-25`. Initialization negotiates
this version. Notifications receive 202 without a body; authenticated GET
receives 405 because there is no SSE stream. Cookies, Session credentials,
query credentials, duplicate security headers and batch requests are rejected.

Requests are limited to 32 KiB. Tool payloads over approximately 341 KiB return
`response_too_large`; narrow audit filters when needed. The endpoint permits
60 POSTs per minute per account and 600 globally in a fixed in-memory window;
restart resets that window. All requests share the existing bounded HTTP worker
pool. The TLS proxy also applies its general request limit.

401 means missing, expired or revoked key; 403 means a rejected origin/host or
no available scope; 429 means throttling (Retry-After supplied by the agent);
503 means authentication is unavailable, with no anonymous fallback. Tool
failures use `isError: true`; malformed tool arguments use JSON-RPC -32602.

## Key management API

`GET /v1/auth/tokens` returns `keys` (public ID, name, scopes, created_at,
expires_at) and `available_scopes`. Timestamps are Unix seconds; legacy keys
have a null created_at. `POST` accepts exactly one of:

```json
{"operation":"create","name":"Assistant","scopes":["status:read"],"ttl":86400}
```

```json
{"operation":"revoke","id":"PUBLIC_ID_FROM_LIST"}
```

Creation returns `id`, one-time `secret` and `expires_at`; revocation returns
`revoked: true`. Responses are no-store. Lists never expose credential verifiers.
Existing `/v1/auth/info` now advertises `api_keys` and whether `mcp` is enabled.
