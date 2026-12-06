"""Credential lifecycle and session-only ownership boundaries."""
import contextlib
import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from httpdis.authentication import AuthenticationDenied
from monit_docker.api_keys import ApiKeys, public_id, MAX_KEYS
from monit_docker.adapters.local_auth import Accounts
from monit_docker.cli import argv_parse_check, main
import test_auth_http
from test_local_auth import FastPasswords


class ApiKeyTests(unittest.TestCase):
    request = test_auth_http.AuthHttpTests.request
    login = test_auth_http.AuthHttpTests.login
    stop = test_auth_http.AuthHttpTests.stop

    def setUp(self):
        test_auth_http.AuthHttpTests.setUp(self)
        self.keys = ApiKeys(self.accounts)

    def test_create_list_revoke_and_no_verifier_or_secret_in_inventory(self):
        session = self.login()
        code, headers, grant = self.request('/v1/auth/tokens', {'operation': 'create', 'name': 'Assistant', 'scopes': ['status:read'], 'ttl': 3600}, session)
        self.assertEqual(code, 200)
        self.assertEqual(headers['cache-control'], 'no-store')
        keys = self.request('/v1/auth/tokens', headers=session)[2]
        self.assertEqual(keys['available_scopes'], ['status:read'])
        self.assertEqual(keys['keys'][0]['name'], 'Assistant')
        self.assertNotIn(grant['secret'], json.dumps(keys))
        self.assertEqual(keys['keys'][0]['id'], grant['id'])
        bearer = {'Authorization': 'Bearer ' + grant['secret']}
        self.assertEqual(self.request('/v1/status', headers=bearer)[0], 200)
        self.assertEqual(self.request('/v1/auth/tokens', {'operation': 'revoke', 'id': grant['id']}, session)[0], 200)
        self.assertEqual(self.request('/v1/status', headers=bearer)[0], 401)
        self.assertEqual(self.keys.list('reader@example.com')['keys'], [])

    def test_no_scope_escalation_or_bearer_key_management(self):
        session = self.login()
        for scopes in (['actions:write'], ['audit:read'], [], ['status:read', 'status:read']):
            self.assertIn(self.request('/v1/auth/tokens', {'operation': 'create', 'name': 'Test', 'scopes': scopes, 'ttl': 10}, session)[0], (400, 401))
        grant = self.accounts.service.issue_token('admin@example.com', ['auth:manage'], 60)
        bearer = {'Authorization': 'Bearer ' + grant.secret}
        self.assertEqual(self.request('/v1/auth/tokens', headers=bearer)[0], 401)
        self.assertEqual(self.request('/v1/auth/tokens', {'operation': 'create', 'name': 'Test', 'scopes': ['status:read'], 'ttl': 10}, bearer)[0], 401)

    def test_cross_account_revoke_and_missing_csrf_are_refused(self):
        grant = self.keys.create('reader@example.com', 'Owned', ['status:read'])
        body = {'operation': 'revoke', 'id': public_id(grant.credential_id)}
        self.assertEqual(self.request('/v1/auth/tokens', body, self.login('admin@example.com'))[0], 400)
        headers = self.login(); headers.pop('X-CSRF-Token')
        self.assertEqual(self.request('/v1/auth/tokens', body, headers)[0], 401)
        self.assertEqual(self.accounts.service.authenticate_token(grant.secret).principal, 'reader@example.com')

    def test_expiry_restart_and_legacy_key_inventory(self):
        with patch.object(self.accounts.service, 'clock', return_value=100):
            grant = self.keys.create('reader@example.com', 'Short', ['status:read'], 10)
        other = Accounts(Path(self.directory.name) / 'auth.db', passwords=FastPasswords(), clock=lambda: 105)
        try:
            self.assertEqual(ApiKeys(other).list('reader@example.com')['keys'][0]['name'], 'Short')
            self.assertEqual(other.service.authenticate_token(grant.secret).principal, 'reader@example.com')
            other.service.clock = lambda: 111
            with self.assertRaises(AuthenticationDenied):
                other.service.authenticate_token(grant.secret)
            self.assertEqual(ApiKeys(other).list('reader@example.com')['keys'], [])
        finally:
            other.close()
        legacy = self.accounts.service.issue_token('reader@example.com', ['status:read'], 60)
        row = self.keys.list('reader@example.com')['keys'][0]
        self.assertEqual(row['name'], '')
        self.assertNotEqual(row['id'], legacy.credential_id)

    def test_validation_and_capacity_do_not_leave_new_credentials(self):
        for name, ttl, scopes in [('x\n', 10, ['status:read']), ('é' * 81, 10, ['status:read']), (' ', 10, ['status:read']), ('Test', True, ['status:read']), ('Test', 2592001, ['status:read']), ('Test', 10, [{}])]:
            with self.assertRaises(ValueError):
                self.keys.create('reader@example.com', name, scopes, ttl)
        with patch('monit_docker.api_keys.MAX_KEYS', 1):
            self.keys.create('reader@example.com', 'One', ['status:read'])
            with self.assertRaises(ValueError):
                self.keys.create('reader@example.com', 'Two', ['status:read'])
        self.assertEqual(len(self.keys.list('reader@example.com')['keys']), 1)
        for identifier in ('a' * 32 + '\n', 'é' * 32, 'A' * 32):
            with self.assertRaises(ValueError):
                self.keys.revoke('reader@example.com', identifier)

    def test_cli_create_list_revoke_and_private_output_failure_cleanup(self):
        # Reuse the open synthetic store: the CLI still exercises its real service and file path.
        database = str(Path(self.directory.name) / 'auth.db')
        output = Path(self.directory.name) / 'key'
        args = ['auth', 'token', '--database', database, '--username', 'reader@example.com', '--scope', 'status:read', '--label', 'CLI', '--output-file', str(output)]
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            self.assertEqual(main(argv_parse_check(args)), 0)
        secret = output.read_text().strip()
        self.assertNotIn(secret, stdout.getvalue())
        self.assertEqual(output.stat().st_mode & 0o777, 0o600)
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main(argv_parse_check(args)), 119)
        self.assertEqual(len(self.keys.list('reader@example.com')['keys']), 1)
        listing = io.StringIO()
        with contextlib.redirect_stdout(listing):
            self.assertEqual(main(argv_parse_check(['auth', 'tokens', '--database', database, '--username', 'reader@example.com'])), 0)
        key_id = json.loads(listing.getvalue())['keys'][0]['id']
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(argv_parse_check(['auth', 'token-revoke', '--database', database, '--username', 'reader@example.com', '--key-id', key_id])), 0)
        with self.assertRaises(AuthenticationDenied):
            self.accounts.service.authenticate_token(secret)
