"""OAuth consent, wire boundaries and MCP-only permissions with real HTTPdis."""
import base64
import contextlib
import io
import hashlib
import http.client
import json
import os
import unittest
from urllib.parse import urlencode, urlsplit, parse_qs

import test_auth_http
from test_local_auth import PASSWORD
from monit_docker.adapters.oauth_http import OAuthTransport
from monit_docker.composition import build_mcp

try:
    import httpdis.oauth
    AVAILABLE = True
except ImportError:
    AVAILABLE = False
    if os.environ.get('MONIT_REQUIRE_OAUTH'):
        raise

ORIGIN = test_auth_http.ORIGIN
REDIRECT = 'https://assistant.example/callback'
VERIFIER = 'a' * 43
CHALLENGE = base64.urlsafe_b64encode(hashlib.sha256(VERIFIER.encode()).digest()).decode().rstrip('=')
CLIENTS = [{'client_id': 'assistant', 'name': 'Assistant', 'redirect_uris': [REDIRECT], 'scopes': ['status:read']}]


@unittest.skipUnless(AVAILABLE, 'HTTPdis OAuth development candidate required')
class OAuthHttpTests(unittest.TestCase):
    request = test_auth_http.AuthHttpTests.request
    stop = test_auth_http.AuthHttpTests.stop
    login = test_auth_http.AuthHttpTests.login

    def setUp(self):
        test_auth_http.AuthHttpTests.setUp(self)
        self.server.mcp = build_mcp(True, self.monitor, self.server.auth)
        self.server.auth.oauth = OAuthTransport(self.server.auth, CLIENTS)

    def browser(self, user='reader@example.com'):
        status, headers, body = self.request('/v1/auth/login', {'username': user, 'password': PASSWORD}, {'Origin': ORIGIN})
        self.assertEqual(status, 200)
        return {'Cookie': headers['set-cookie'].split(';')[0], 'Origin': ORIGIN, 'X-CSRF-Token': body['csrf_token']}

    def form(self, path, values, headers=None):
        conn = http.client.HTTPConnection(*self.server.server_address, timeout=3)
        try:
            conn.request('POST', path, values if isinstance(values, str) else urlencode(values),
                {'Host': 'monitor.example', 'Content-Type': 'application/x-www-form-urlencoded', **(headers or {})})
            response = conn.getresponse()
            return response.status, json.loads(response.read())
        finally:
            conn.close()

    def query(self, **changes):
        return urlencode(dict(client_id='assistant', response_type='code', redirect_uri=REDIRECT,
            scope='status:read', state='state', code_challenge=CHALLENGE, code_challenge_method='S256',
            resource=ORIGIN + '/mcp', **changes))

    def token(self):
        session = self.browser()
        code, _, pending = self.request('/v1/auth/oauth/prepare', {'query': self.query()}, session)
        self.assertEqual(code, 200, pending)
        code, _, result = self.request('/v1/auth/oauth/consent', {'request_id': pending['request_id'], 'approved': True}, session)
        self.assertEqual(code, 200, result)
        auth_code = parse_qs(urlsplit(result['redirect_uri']).query)['code'][0]
        status, token = self.form('/oauth/token', dict(client_id='assistant', grant_type='authorization_code',
            code=auth_code, code_verifier=VERIFIER, redirect_uri=REDIRECT, resource=ORIGIN + '/mcp'))
        self.assertEqual(status, 200, token)
        return token, session

    def test_discovery_consent_exchange_mcp_and_revocation(self):
        self.assertTrue(self.request('/v1/auth/info')[2]['oauth'])
        self.assertEqual(self.request('/.well-known/oauth-authorization-server')[2]['code_challenge_methods_supported'], ['S256'])
        self.assertEqual(self.request('/.well-known/oauth-protected-resource/mcp')[2]['resource'], ORIGIN + '/mcp')
        token, session = self.token()
        machine = {'Authorization': 'Bearer ' + token['access_token'], 'Accept': 'application/json, text/event-stream', 'MCP-Protocol-Version': '2025-11-25'}
        rpc = {'jsonrpc': '2.0', 'id': 1, 'method': 'tools/list'}
        status, _, body = self.request('/mcp', rpc, machine)
        self.assertEqual(status, 200, body)
        self.assertEqual(len(body['result']['tools']), 3)
        # OAuth tokens cannot escape the resource to REST or account APIs.
        self.assertEqual(self.request('/v1/status', headers=machine)[0], 401)
        self.assertEqual(self.request('/v1/auth/oauth/grants', headers=machine)[0], 401)
        grants = self.request('/v1/auth/oauth/grants', headers=session)[2]['grants']
        self.assertEqual(len(grants), 1)
        self.assertEqual(self.request('/v1/auth/oauth/grants', {'id': grants[0]['id']}, session)[0], 200)
        status, headers, _ = self.request('/mcp', rpc, machine)
        self.assertEqual(status, 401)
        self.assertIn('resource_metadata=', headers['www-authenticate'])
        self.assertIn('scope="status:read"', headers['www-authenticate'])
        self.assertNotIn('audit:read', headers['www-authenticate'])
        self.actions.execute.assert_not_called()

    def test_consent_requires_browser_session_origin_and_csrf(self):
        session = self.browser()
        for headers in ({}, self.login(), {k: v for k, v in session.items() if k != 'X-CSRF-Token'},
                        dict(session, Origin='https://evil.example')):
            self.assertEqual(self.request('/v1/auth/oauth/prepare', {'query': self.query()}, headers)[0], 401)
        self.assertEqual(self.request('/v1/auth/oauth/prepare', headers=session)[0], 405)
        pending = self.request('/v1/auth/oauth/prepare', {'query': self.query()}, session)[2]
        self.assertEqual(self.request('/v1/auth/oauth/consent', {'request_id': pending['request_id'], 'approved': True}, self.browser('admin@example.com'))[0], 400)
        self.assertEqual(self.request('/v1/auth/oauth/consent', {'request_id': pending['request_id'], 'approved': False}, session)[0], 200)
        self.assertEqual(self.request('/v1/auth/oauth/grants', headers=session)[2]['grants'], [])

    def test_machine_endpoints_reject_cookies_query_duplicates_and_json(self):
        for headers in ({'Cookie': 'x=y'}, {'Authorization': 'Basic x'}, {'Origin': 'https://evil.example'}, {'Host': 'evil.example'}):
            self.assertEqual(self.form('/oauth/token', {'grant_type': 'password'}, headers)[0], 401)
        self.assertEqual(self.form('/oauth/token?token=x', {'grant_type': 'password'})[0], 401)
        self.assertEqual(self.form('/oauth/token', 'resource=x&resource=x')[0], 400)
        self.assertEqual(self.request('/oauth/token', {'grant_type': 'password'})[0], 415)
        self.assertEqual(self.form('/oauth/token', 'x=' + 'a' * 8192)[0], 413)

    def test_disabled_routes_and_limits(self):
        self.server.auth.oauth.count = 120
        self.assertEqual(self.request('/.well-known/oauth-authorization-server')[0], 429)
        self.server.auth.oauth = None
        self.assertEqual(self.request('/.well-known/oauth-authorization-server')[0], 404)
        self.assertEqual(self.form('/oauth/token', {'grant_type': 'password'})[0], 404)

    def test_refresh_and_rfc_revocation_wire_contract(self):
        token, _ = self.token()
        status, rotated = self.form('/oauth/token', dict(client_id='assistant', grant_type='refresh_token',
            refresh_token=token['refresh_token'], resource=ORIGIN + '/mcp'))
        self.assertEqual(status, 200, rotated)
        self.assertEqual(self.form('/oauth/revoke', dict(client_id='assistant', token=rotated['refresh_token']))[0], 200)
        self.assertEqual(self.form('/oauth/token', dict(client_id='assistant', grant_type='refresh_token',
            refresh_token=rotated['refresh_token'], resource=ORIGIN + '/mcp'))[0], 400)

    def test_explicit_configuration_requires_mcp_sqlite_https_and_valid_clients(self):
        from pathlib import Path
        import yaml
        from monit_docker.cli import argv_parse_check
        from monit_docker.adapters.oauth_http import build_oauth
        from monit_docker.adapters.command_config import validate_command_section
        from monit_docker.domain.errors import MonitoringError
        for args in ([], ['--mcp'], ['--mcp', '--auth-db', '/tmp/auth', '--auth-origin', 'http://127.0.0.1']):
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                argv_parse_check(['serve', '--oauth-clients-file', '/tmp/clients.yaml'] + args)
        validate_command_section('serve', {'oauth_clients_file': '/tmp/clients.yaml'})
        filename = Path(self.directory.name) / 'clients.yaml'
        filename.write_text(yaml.safe_dump({'clients': CLIENTS}))
        self.assertIsInstance(build_oauth(self.server.auth, filename), OAuthTransport)
        for raw in ('clients: []', 'clients: ' + 'x' * 65537, 'unknown: true'):
            filename.write_text(raw)
            with self.assertRaises(MonitoringError):
                build_oauth(self.server.auth, filename)
