"""Interoperate with the official MCP SDK; synthetic loopback fixture only."""
import asyncio
from datetime import timedelta
from pathlib import Path
import tempfile
from threading import Thread

import httpx
from mcp import ClientSession, McpError
from mcp.client.streamable_http import streamable_http_client
from monit_docker.adapters.local_auth import Accounts
from monit_docker.adapters.auth_http import AuthTransport
from monit_docker.adapters.http import StatusServer
from monit_docker.api_keys import ApiKeys, public_id
from monit_docker.composition import build_mcp
from monit_docker.domain.rules import CycleResult
from monit_docker.service import MonitorService


async def exercise(url, secret):
    async with httpx.AsyncClient(headers={'Authorization': 'Bearer ' + secret}, timeout=10, trust_env=False) as http:
        async with streamable_http_client(url, http_client=http) as (read, write, _):
            async with ClientSession(read, write, read_timeout_seconds=timedelta(seconds=10)) as client:
                initialized = await client.initialize()
                assert initialized.protocolVersion == '2025-11-25'
                tools = await client.list_tools()
                assert {tool.name for tool in tools.tools} == {'get_status', 'list_containers', 'get_container'}
                result = await client.call_tool('get_status', {})
                assert not result.isError and result.structuredContent['ready'] is True
                try:
                    await client.call_tool('restart_container', {})
                except McpError as error:
                    assert error.error.code == -32602
                else:
                    raise AssertionError('Write tool unexpectedly accepted')
                await client.send_ping()


def main():
    with tempfile.TemporaryDirectory() as root:
        accounts = Accounts(Path(root) / 'auth.db', create=True)
        server = thread = None
        try:
            accounts.provision('reader@example.com', 'synthetic-password-for-sdk', 'viewer')
            grant = ApiKeys(accounts).create('reader@example.com', 'SDK fixture', ['status:read'])
            monitor = MonitorService(lambda _: CycleResult((), ()))
            monitor.run_cycle()
            # Bind first, then set the exact public origin to its ephemeral loopback port.
            server = StatusServer(('127.0.0.1', 0), monitor)
            origin = 'http://127.0.0.1:%s' % server.server_address[1]
            server.auth = AuthTransport(accounts, origin)
            server.mcp = build_mcp(True, monitor, server.auth)
            thread = Thread(target=server.serve_forever)
            thread.start()
            asyncio.run(exercise(origin + '/mcp', grant.secret))
            ApiKeys(accounts).revoke('reader@example.com', public_id(grant.credential_id))
            response = httpx.post(origin + '/mcp', headers={'Authorization': 'Bearer ' + grant.secret}, json={}, trust_env=False)
            assert response.status_code == 401
            print('Official MCP SDK: initialization, tools, reads, write refusal, ping and revocation passed')
        finally:
            if server:
                server.shutdown()
                if thread:
                    thread.join(3)
                server.server_close()
            accounts.close()


if __name__ == '__main__':
    main()
