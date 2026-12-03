import asyncio
import json
from decimal import Decimal

import pytest

from procurement import market
from procurement.market import compare_market, lookup_market, reference_from_json
from procurement.parts import EmailInput, demo_parts, extract_email, review_parts
from procurement.repository import Repository


def test_market_prices_are_separate_simulated_references():
    ref=reference_from_json('X61-0030')
    assert ref['simulated'] and ref['reference']['simulated']
    assert ref['reference']['unit_price']=='180.00'
    assert reference_from_json('UNKNOWN')['found'] is False


@pytest.mark.parametrize(('change','expected'),[({'currency':'EUR'},'market_incomparable'),({'condition':'OTHER'},'market_incomparable'),({'pn':'ALTERNATE'},None)])
def test_market_comparability(change,expected):
    e=demo_parts()[0]
    q=extract_email(EmailInput(requested_pn=e['history']['pn'],email=e['email']),'fixture').model_copy(update=change)
    m={'status':'available','reference':reference_from_json('X61-0030')['reference'],'deviation_percent':None}
    codes,_=compare_market(e['history'],q,m)
    assert codes==([expected] if expected else [])
    assert m['deviation_percent'] is None


def test_missing_and_failed_market_lookup_keep_historical_results(tmp_path,monkeypatch):
    e=demo_parts()[0]
    monkeypatch.setattr(market,'lookup_market',lambda *a:{'status':'unavailable','reference':None,'trace':[],'deviation_percent':None})
    result=review_parts(Repository(str(tmp_path/'r.db')),[EmailInput(requested_pn=e['history']['pn'],email=e['email'])],'fixture','mcp')[0]
    assert 'market_unavailable' in result['alert_codes']
    assert 'historical_price' in result['alert_codes']
    assert result['price_deviation_percent']=='60.00'


def test_lookup_exception_is_not_silently_replaced_by_history(monkeypatch):
    async def fail(*a,**k):
        raise RuntimeError('unavailable')
    monkeypatch.setattr(market,'market_tool',fail)
    assert lookup_market('X61-0030','mcp')['status']=='unavailable'


def test_market_model_tool_call_over_real_http(monkeypatch):
    import socket
    import threading
    import time
    import uvicorn
    from mcp.server.fastmcp import FastMCP
    from procurement.llm import OpenAIClient
    mcp=FastMCP('Market test',stateless_http=True,json_response=True)
    @mcp.tool()
    def get_part_reference(pn:str)->str:
        return json.dumps(reference_from_json(pn))
    sock=socket.socket()
    sock.bind(('127.0.0.1',0))
    server=uvicorn.Server(uvicorn.Config(mcp.streamable_http_app(),log_level='error'))
    thread=threading.Thread(target=server.run,kwargs={'sockets':[sock]},daemon=True)
    thread.start()
    calls=[]
    def model(self,messages,**kwargs):
        calls.append(messages)
        if len(calls)==1:
            return {'role':'assistant','content':None,'tool_calls':[{'id':'market-call','type':'function','function':{'name':'get_part_reference','arguments':'{"pn":"X61-0030"}'}}]}
        assert json.loads(messages[-1]['content'])['reference']['pn']=='X61-0030'
        return {'role':'assistant','content':'Reference received.'}
    monkeypatch.setattr(OpenAIClient,'chat',model)
    monkeypatch.setenv('MCP_URL',f'http://127.0.0.1:{sock.getsockname()[1]}/mcp')
    try:
        deadline=time.monotonic()+5
        while not server.started and time.monotonic()<deadline:
            time.sleep(.02)
        assert server.started
        result=asyncio.run(market.market_tool('X61-0030',agent=True))
        assert result['status']=='available'
        assert len(calls)==2 and len(result['trace'])==3
    finally:
        server.should_exit=True
        thread.join(timeout=5)
        sock.close()
