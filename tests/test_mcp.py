"""Read-only MCP protocol, authorization, stale data and resource bounds."""
import contextlib
import io
import json
from unittest.mock import Mock, patch
import unittest

from monit_docker.adapters.mcp_http import McpTransport, PROTOCOL_VERSION, PRINCIPAL_LIMIT, strict_json
from monit_docker.api_keys import ApiKeys, public_id
from monit_docker.mcp_service import MonitoringReader, ReadError
from monit_docker.cli import argv_parse_check
import test_auth_http

ID = 'a' * 64


class McpReaderTests(unittest.TestCase):
    def setUp(self):
        self.snapshot = Mock(return_value={'ready': True, 'age_seconds': 1, 'containers': [
            {'id': ID, 'name': 'demo', 'cpu_percent': 12, 'env': 'private', 'logs': 'private'}]})
        self.reader = MonitoringReader(self.snapshot)

    def call(self, name, args=None):
        return self.reader.call(name, args or {}, 'reader', {'status:read'})

    def test_only_allowlisted_measurements_and_cached_reads(self):
        result = self.call('get_container', {'id': ID})
        self.assertEqual(result['container']['cpu_percent'], 12)
        self.assertNotIn('env', result['container'])
        self.assertNotIn('logs', result['container'])
        self.assertEqual(self.call('list_containers', {'search': 'DEMO'})['total'], 1)
        self.assertEqual(self.call('get_status')['container_count'], 1)

    def test_stale_snapshot_is_never_returned_as_current(self):
        self.snapshot.return_value['ready'] = False
        self.assertEqual(self.call('list_containers')['containers'], [])
        self.assertFalse(self.call('get_status')['ready'])
        with self.assertRaisesRegex(ReadError, 'snapshot_unavailable'):
            self.call('get_container', {'id': ID})

    def test_invalid_queries_fail_before_reading(self):
        for args in ({'limit': 101}, {'limit': True}, {'offset': -1}, {'search': 'x\n'}, {'search': 'a' * 129}, {'filter': 'x'}):
            with self.subTest(args=args), self.assertRaises(ValueError):
                self.call('list_containers', args)
        for value in (ID + '\n', 'é' * 64, ID[:-1], ID.upper(), True):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.call('get_container', {'id': value})
        self.snapshot.assert_not_called()

    def test_pagination_is_bounded_and_stable(self):
        self.snapshot.return_value['containers'] = [{'id': str(n), 'name': 'demo-%03d' % n} for n in reversed(range(105))]
        first = self.call('list_containers')
        self.assertEqual(len(first['containers']), 100)
        self.assertEqual(first['next_offset'], 100)
        last = self.call('list_containers', {'offset': 100})
        self.assertEqual(len(last['containers']), 5)
        self.assertIsNone(last['next_offset'])

    def test_audit_filters_and_actor_are_forwarded_to_existing_reader(self):
        audit = Mock()
        reader = MonitoringReader(self.snapshot, audit)
        reader.call('list_audit_events', {'filters': {'result': 'failed'}}, 'alice', {'audit:read'})
        query, actor = audit.page.call_args.args
        self.assertEqual(query.filters, {'result': 'failed'})
        self.assertEqual(actor, 'alice')
        with self.assertRaises(ReadError):
            reader.call('get_status', {}, 'alice', {'audit:read'})

    def test_rate_limit_has_bounded_window_and_map(self):
        clock = Mock(return_value=1)
        transport = McpTransport(self.reader, Mock(), clock)
        for _ in range(PRINCIPAL_LIMIT):
            self.assertTrue(transport.admit('alice'))
        self.assertFalse(transport.admit('alice'))
        self.assertTrue(transport.admit('bob'))
        clock.return_value = 61
        self.assertTrue(transport.admit('alice'))
        self.assertEqual(len(transport.principals), 1)

    def test_strict_json_rejects_ambiguous_values(self):
        for value in ('{"id":1,"id":2}', '{"x":NaN}', '{"x":Infinity}'):
            with self.assertRaises(ValueError):
                strict_json(value)

    def test_explicit_activation_requires_sqlite_and_yaml_support(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            argv_parse_check(['serve', '--mcp'])
        options = argv_parse_check(['serve', '--mcp', '--auth-db', '/tmp/auth', '--auth-origin', 'https://monitor.example'])
        self.assertTrue(options.mcp)
        from monit_docker.adapters.command_config import validate_command_section
        validate_command_section('serve', {'mcp': True})


class McpHttpTests(unittest.TestCase):
    request = test_auth_http.AuthHttpTests.request
    login = test_auth_http.AuthHttpTests.login
    stop = test_auth_http.AuthHttpTests.stop

    def setUp(self):
        test_auth_http.AuthHttpTests.setUp(self)
        self.server.mcp = McpTransport(MonitoringReader(self.monitor.status), self.server.auth)
        self.grant = self.accounts.service.issue_token('reader@example.com', ['status:read'], 3600)
        self.headers = {'Authorization': 'Bearer ' + self.grant.secret,
                        'Accept': 'application/json, text/event-stream', 'MCP-Protocol-Version': PROTOCOL_VERSION}

    def rpc(self, method, params=None, headers=None):
        return self.request('/mcp', {'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params or {}}, headers or self.headers)

    def test_initialization_and_tools_are_read_only(self):
        code, _, body = self.rpc('initialize', {'protocolVersion': '2099-01-01', 'capabilities': {}, 'clientInfo': {'name': 'fixture', 'version': '1'}})
        self.assertEqual(code, 200)
        self.assertEqual(body['result']['protocolVersion'], PROTOCOL_VERSION)
        tools = self.rpc('tools/list')[2]['result']['tools']
        self.assertEqual([tool['name'] for tool in tools], ['get_status', 'list_containers', 'get_container'])
        self.assertTrue(all(tool['annotations']['readOnlyHint'] for tool in tools))
        result = self.rpc('tools/call', {'name': 'get_status'})[2]['result']
        self.assertFalse(result['isError'])
        self.assertIn('ready', result['structuredContent'])
        self.actions.execute.assert_not_called()

    def test_unauthenticated_session_cookie_and_query_keys_are_refused(self):
        code, headers, _ = self.rpc('ping', headers={'Accept': 'application/json, text/event-stream'})
        self.assertEqual(code, 401)
        self.assertEqual(headers['www-authenticate'], 'Bearer')
        self.assertEqual(self.rpc('ping', headers=self.login())[0], 401)
        self.assertEqual(self.rpc('ping', headers=dict(self.headers, Cookie='other=value'))[0], 401)
        self.assertEqual(self.request('/mcp?key=not-a-real-secret', {'jsonrpc': '2.0', 'id': 1, 'method': 'ping'}, self.headers)[0], 401)

    def test_origin_host_version_accept_and_duplicate_headers_are_checked(self):
        for header, value, code in [('Origin', 'https://foreign.example', 403), ('Host', 'foreign.example', 403),
                                    ('MCP-Protocol-Version', 'unsupported', 400), ('Accept', 'application/json', 406)]:
            with self.subTest(header=header):
                self.assertEqual(self.rpc('ping', headers=dict(self.headers, **{header: value}))[0], code)
        self.assertEqual(self.rpc('ping', headers=dict(self.headers, authorization=self.headers['Authorization']))[0], 401)
        without_version = {key: value for key, value in self.headers.items() if key != 'MCP-Protocol-Version'}
        self.assertEqual(self.rpc('ping', headers=without_version)[0], 400)

    def test_revocation_and_role_change_take_effect_without_restart(self):
        self.assertEqual(self.rpc('ping')[0], 200)
        ApiKeys(self.accounts).revoke('reader@example.com', public_id(self.grant.credential_id))
        self.assertEqual(self.rpc('ping')[0], 401)
        grant = self.accounts.service.issue_token('reader@example.com', ['status:read'], 3600)
        self.headers['Authorization'] = 'Bearer ' + grant.secret
        self.accounts.set_role('reader@example.com', 'operator')
        self.assertEqual(self.rpc('ping')[0], 401)

    def test_scope_filtering_is_enforced_on_calls_even_with_admin_key(self):
        for name in ('list_audit_events', 'restart_container', 'exec', 'create_api_key'):
            with self.subTest(name=name):
                result = self.rpc('tools/call', {'name': name})[2]
                self.assertEqual(result['error']['code'], -32602)
        grant = self.accounts.service.issue_token('admin@example.com', ['status:read', 'actions:write', 'auth:manage'], 3600)
        self.headers['Authorization'] = 'Bearer ' + grant.secret
        self.assertEqual(self.rpc('tools/call', {'name': 'restart_container'})[2]['error']['code'], -32602)
        self.actions.execute.assert_not_called()

    def test_audit_only_key_has_only_audit_tool(self):
        audit = Mock()
        audit.page.return_value = {'records': [], 'next_cursor': None}
        self.server.mcp.reader.audit = audit
        grant = self.accounts.service.issue_token('operator@example.com', ['audit:read'], 3600)
        self.headers['Authorization'] = 'Bearer ' + grant.secret
        names = [tool['name'] for tool in self.rpc('tools/list')[2]['result']['tools']]
        self.assertEqual(names, ['list_audit_events'])
        self.assertEqual(self.rpc('tools/call', {'name': 'get_status'})[2]['error']['code'], -32602)
        self.assertFalse(self.rpc('tools/call', {'name': 'list_audit_events'})[2]['result']['isError'])
        audit.page.assert_called_once()

    def test_protocol_errors_notifications_and_absent_sse(self):
        self.assertEqual(self.rpc('unknown')[2]['error']['code'], -32601)
        self.assertEqual(self.rpc('tools/call', {'name': 'get_status', 'arguments': {'unknown': 1}})[2]['error']['code'], -32602)
        for data in ([], {'jsonrpc': '1.0'}, {'jsonrpc': '2.0', 'id': True, 'method': 'ping'}):
            self.assertEqual(self.request('/mcp', data, self.headers)[2]['error']['code'], -32600)
        code, _, body = self.request('/mcp', {'jsonrpc': '2.0', 'method': 'notifications/initialized'}, self.headers)
        self.assertEqual((code, body), (202, None))
        self.assertEqual(self.request('/mcp', headers=self.headers)[0], 405)

    def test_limits_fail_closed_and_never_serialize_private_errors(self):
        self.server.mcp.reader.snapshot = Mock(side_effect=RuntimeError('PRIVATE'))
        body = self.rpc('tools/call', {'name': 'get_status'})[2]
        self.assertNotIn('PRIVATE', json.dumps(body))
        self.assertTrue(body['result']['isError'])
        self.server.mcp.count = 600
        self.assertEqual(self.rpc('ping')[0], 429)

    def test_disabled_endpoint_and_auth_store_failure(self):
        self.server.mcp = None
        self.assertEqual(self.rpc('ping')[0], 404)
        self.server.mcp = McpTransport(MonitoringReader(self.monitor.status), self.server.auth)
        with patch.object(self.accounts.store, 'transaction', side_effect=OSError('private')):
            self.assertEqual(self.rpc('ping')[0], 503)
