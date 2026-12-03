"""Simulated external references, exposed through a real MCP connection."""
import asyncio
import json
import os
from datetime import datetime
from decimal import Decimal
from importlib.resources import files
from typing import Literal

from pydantic import Field

from procurement.llm import OpenAIClient
from procurement.schemas import Contract


class MarketReference(Contract):
    pn: str
    currency: Literal['USD']
    condition: Literal['NE']
    unit_price: str = Field(pattern=r'^\d{1,12}\.\d{2}$')
    as_of: datetime
    simulated: Literal[True]
    source: Literal['fictional-market-json']


def reference_from_json(pn):
    records = json.loads(files('procurement').joinpath('market_prices.json').read_text())
    raw = next((r for r in records if r['pn'] == pn), None)
    if raw is None:
        return {'found': False, 'reference': None, 'simulated': True}
    reference = MarketReference.model_validate(raw)
    if Decimal(reference.unit_price) <= 0:
        raise ValueError('Invalid market price')
    return {'found': True, 'reference': reference.model_dump(mode='json'), 'simulated': True}


async def market_tool(pn, agent=False):
    from mcp import ClientSession
    from mcp.client.streamable_http import streamable_http_client
    trace = []
    async with asyncio.timeout(90):
        async with streamable_http_client(os.getenv('MCP_URL', 'http://127.0.0.1:8001/mcp')) as (read, write, _):
            async with ClientSession(read, write) as session:
                await session.initialize()
                tools = await session.list_tools()
                tool = next(t for t in tools.tools if t.name == 'get_part_reference')
                messages, response = [], None
                if agent:
                    client = OpenAIClient()
                    messages = [{'role':'system', 'content':'Retrieve the simulated market reference for the exact offered PN using get_part_reference. Do not change the PN or calculate prices.'}, {'role':'user','content':json.dumps({'offered_pn':pn})}]
                    spec = {'type':'function','function':{'name':tool.name,'description':tool.description or '', 'parameters':tool.inputSchema}}
                    response = await asyncio.to_thread(client.chat, messages, tools=[spec], tool_choice={'type':'function','function':{'name':tool.name}}, parallel_tool_calls=False)
                    calls = response.get('tool_calls', [])
                    if len(calls) != 1 or calls[0]['function']['name'] != tool.name or json.loads(calls[0]['function']['arguments']) != {'pn':pn}:
                        raise ValueError('Unsupported model tool request')
                    trace.append('Model requested get_part_reference with required tool choice for the exact offered PN.')
                result = await session.call_tool(tool.name, {'pn':pn})
                if result.isError:
                    raise ValueError('Market tool failed')
                payload = json.loads(''.join(c.text for c in result.content if c.type == 'text'))
                if payload.get('simulated') is not True:
                    raise ValueError('Expected simulated source')
                reference = None
                if payload.get('found') is True:
                    ref = MarketReference.model_validate(payload['reference'])
                    if ref.pn != pn or Decimal(ref.unit_price) <= 0 or ref.as_of.tzinfo is None:
                        raise ValueError('Market reference is incompatible with the query')
                    reference = ref.model_dump(mode='json')
                elif payload.get('found') is not False or payload.get('reference') is not None:
                    raise ValueError('Invalid missing-reference response')
                trace.append(f'MCP Streamable HTTP executed get_part_reference for {pn}; source is simulated JSON.')
                if agent:
                    call = response['tool_calls'][0]
                    messages += [{'role':'assistant','content':response.get('content'),'tool_calls':response['tool_calls']}, {'role':'tool','tool_call_id':call['id'],'content':json.dumps(payload)}]
                    await asyncio.to_thread(client.chat, messages)
                    trace.append('Tool result returned to the model. Python performs comparisons.')
                return {'status':'available' if reference else 'not_found','reference':reference,'trace':trace,'deviation_percent':None}


def lookup_market(pn, mode):
    try:
        if mode not in {'mcp','mcp_agent'}:
            raise ValueError('Invalid market mode')
        return asyncio.run(market_tool(pn, agent=mode == 'mcp_agent'))
    except Exception:
        return {'status':'unavailable','reference':None,'trace':['Required simulated market lookup failed; no market verification claimed.'],'deviation_percent':None}


def compare_market(h, q, market):
    if market['status'] != 'available':
        return ['market_unavailable'], ['Simulated market reference is unavailable or not found; human clarification required.']
    ref = market['reference']
    if q.pn != h['pn']:
        return [], []  # The caller already flags substitution. Never imply equivalence.
    if q.currency != ref['currency'] or q.condition != ref['condition'] or q.unit_price is None:
        return ['market_incomparable'], ['Offer and simulated market reference are not comparable by price, currency or condition.']
    deviation = (Decimal(q.unit_price) / Decimal(ref['unit_price']) - 1) * 100
    market['deviation_percent'] = f'{deviation:.2f}'
    if abs(deviation) > 20:
        return ['market_price'], [f'Unit price differs by {deviation:+.2f}% from the simulated market reference.']
    return [], []
