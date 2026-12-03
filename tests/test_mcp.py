import json

import pytest

from procurement import policy as policy_module
from procurement.llm import ExtractionError
from procurement.mcp_server import server
from procurement.policy import load_policy, local_policy


def test_mcp_tool_returns_same_versioned_policy():
    import asyncio
    async def call():
        _, structured = await server.call_tool('get_purchase_policy', {})
        return structured
    structured = asyncio.run(call())
    # FastMCP wraps primitive return values in a result object.
    assert json.loads(structured['result']) == local_policy().model_dump()


def test_mcp_failure_does_not_fall_back_to_local_policy(monkeypatch):
    async def fail():
        raise RuntimeError('server unavailable')
    monkeypatch.setattr(policy_module, 'agent_policy', fail)
    with pytest.raises(ExtractionError, match='no recommendation'):
        load_policy('mcp_agent')


def test_real_mcp_http_transport_with_simulated_model(monkeypatch):
    import asyncio
    import socket
    import threading
    import time

    import uvicorn
    from mcp.server.fastmcp import FastMCP
    from procurement.llm import OpenAIClient

    mcp = FastMCP('Test policy', stateless_http=True, json_response=True)

    @mcp.tool()
    def get_purchase_policy() -> str:
        """Read the fictional purchase policy."""
        return local_policy().model_dump_json()

    sock = socket.socket()
    sock.bind(('127.0.0.1', 0))
    port = sock.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(mcp.streamable_http_app(), log_level='error'))
    thread = threading.Thread(target=server.run, kwargs={'sockets':[sock]}, daemon=True)
    thread.start()
    calls = []

    def simulated_chat(self, messages, **kwargs):
        calls.append((list(messages), kwargs))
        if len(calls) == 1:
            assert kwargs['tools'][0]['function']['name'] == 'get_purchase_policy'
            return {'role':'assistant', 'content':None, 'tool_calls':[{
                'id':'test-call-1', 'type':'function',
                'function':{'name':'get_purchase_policy', 'arguments':'{}'},
            }]}
        assert json.loads(messages[-1]['content']) == local_policy().model_dump()
        return {'role':'assistant','content':'Policy received.'}

    monkeypatch.setattr(OpenAIClient, 'chat', simulated_chat)
    monkeypatch.setenv('MCP_URL', f'http://127.0.0.1:{port}/mcp')
    try:
        deadline = time.monotonic() + 5
        while not server.started and time.monotonic() < deadline:
            time.sleep(0.02)
        assert server.started
        policy, trace = asyncio.run(policy_module.agent_policy())
        assert policy == local_policy()
        assert len(calls) == 2
        assert len(trace) == 3
        assert 'Streamable HTTP' in trace[1]
    finally:
        server.should_exit = True
        thread.join(timeout=5)
        sock.close()
