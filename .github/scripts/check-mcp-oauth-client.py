"""Official MCP OAuth client discovery -> browser consent -> code -> read.

Synthetic HTTPS origin mapped to a real private HTTPdis loopback server by a
test-only httpx transport. Real TLS/proxy acceptance lives in check-sqlite-proxy.
"""
import asyncio
from datetime import timedelta
from pathlib import Path
import tempfile
from threading import Thread
from urllib.parse import urlsplit, parse_qs

import httpx
from mcp import ClientSession
from mcp.client.auth import OAuthClientProvider
from mcp.client.streamable_http import streamable_http_client
from mcp.shared.auth import OAuthClientMetadata, OAuthClientInformationFull

from monit_docker.adapters.local_auth import Accounts
from monit_docker.adapters.auth_http import AuthTransport
from monit_docker.adapters.http import StatusServer
from monit_docker.adapters.oauth_http import OAuthTransport
from monit_docker.composition import build_mcp
from monit_docker.domain.rules import CycleResult
from monit_docker.service import MonitorService

ORIGIN = 'https://monitor.example'
CALLBACK = 'https://assistant.example/callback'
PASSWORD = 'synthetic-oauth-sdk-password'


class Storage:
    def __init__(self, metadata):
        self.tokens = None
        self.client = OAuthClientInformationFull(client_id='sdk-fixture', **metadata.model_dump())

    async def get_tokens(self):
        return self.tokens

    async def set_tokens(self, tokens):
        self.tokens = tokens

    async def get_client_info(self):
        return self.client

    async def set_client_info(self, client):
        raise AssertionError('Pre-registered client must not register dynamically')


class LoopbackTransport(httpx.AsyncBaseTransport):
    def __init__(self, port):
        self.port = port
        self.http = httpx.AsyncHTTPTransport()

    async def handle_async_request(self, request):
        assert request.url.host == 'monitor.example', 'Unexpected external network request'
        url = request.url.copy_with(scheme='http', host='127.0.0.1', port=self.port)
        return await self.http.handle_async_request(httpx.Request(request.method, url,
            headers=request.headers, content=await request.aread(), extensions=request.extensions))

    async def aclose(self):
        await self.http.aclose()


async def exercise(server):
    metadata = OAuthClientMetadata(redirect_uris=[CALLBACK], token_endpoint_auth_method='none',
        grant_types=['authorization_code', 'refresh_token'], response_types=['code'], scope='status:read')
    storage = Storage(metadata)
    result = {}
    async with httpx.AsyncClient(transport=LoopbackTransport(server.server_address[1]), trust_env=False) as browser:
        login = await browser.post(ORIGIN + '/v1/auth/login', headers={'Origin': ORIGIN},
            json={'username': 'reader@example.com', 'password': PASSWORD})
        assert login.status_code == 200
        browser.headers.update({'Origin': ORIGIN, 'X-CSRF-Token': login.json()['csrf_token']})

        async def redirect(uri):
            values = parse_qs(urlsplit(uri).query)
            assert values['scope'] == ['status:read'], 'Viewer must not be asked for audit rights'
            prepared = await browser.post(ORIGIN + '/v1/auth/oauth/prepare', json={'query': urlsplit(uri).query})
            assert prepared.status_code == 200, prepared.text
            consent = await browser.post(ORIGIN + '/v1/auth/oauth/consent',
                json={'request_id': prepared.json()['request_id'], 'approved': True})
            assert consent.status_code == 200
            result.update(parse_qs(urlsplit(consent.json()['redirect_uri']).query))

        async def callback():
            return result['code'][0], result['state'][0]

        provider = OAuthClientProvider(ORIGIN + '/mcp', metadata, storage,
            redirect_handler=redirect, callback_handler=callback)
        async with httpx.AsyncClient(auth=provider, transport=LoopbackTransport(server.server_address[1]),
                                     timeout=10, trust_env=False) as http:
            async with streamable_http_client(ORIGIN + '/mcp', http_client=http) as (read, write, _):
                async with ClientSession(read, write, read_timeout_seconds=timedelta(seconds=10)) as client:
                    initialized = await client.initialize()
                    assert initialized.protocolVersion == '2025-11-25'
                    tools = await client.list_tools()
                    assert {tool.name for tool in tools.tools} == {'get_status', 'list_containers', 'get_container'}
                    status = await client.call_tool('get_status', {})
                    assert not status.isError and status.structuredContent['ready'] is True
                    assert storage.tokens and storage.tokens.refresh_token
        grants = (await browser.get(ORIGIN + '/v1/auth/oauth/grants')).json()['grants']
        await browser.post(ORIGIN + '/v1/auth/oauth/grants', json={'id': grants[0]['id']})
        async with httpx.AsyncClient(transport=LoopbackTransport(server.server_address[1]), trust_env=False) as http:
            denied = await http.post(ORIGIN + '/mcp', headers={'Authorization': 'Bearer ' + storage.tokens.access_token}, json={})
            assert denied.status_code == 401
    print('Official MCP OAuth SDK: discovery, viewer PKCE consent, code exchange, tools, reads and revocation passed')


def main():
    with tempfile.TemporaryDirectory() as root:
        accounts = Accounts(Path(root) / 'auth.db', create=True)
        server = thread = None
        try:
            accounts.provision('reader@example.com', PASSWORD, 'viewer')
            monitor = MonitorService(lambda _: CycleResult((), ()))
            monitor.run_cycle()
            auth = AuthTransport(accounts, ORIGIN)
            server = StatusServer(('127.0.0.1', 0), monitor, auth=auth)
            server.mcp = build_mcp(True, monitor, auth)
            auth.oauth = OAuthTransport(auth, [{'client_id': 'sdk-fixture', 'name': 'SDK fixture',
                'redirect_uris': [CALLBACK], 'scopes': ['status:read']}])
            thread = Thread(target=server.serve_forever)
            thread.start()
            asyncio.run(exercise(server))
        finally:
            if server:
                server.shutdown()
                if thread:
                    thread.join(3)
                server.server_close()
            accounts.close()


if __name__ == '__main__':
    main()
