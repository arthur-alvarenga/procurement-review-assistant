"""Check running fixture-mode services, actual MCP transport and saved human decision."""
import os

import httpx

api=os.getenv('SMOKE_API_URL','http://127.0.0.1:8000')
with httpx.Client(timeout=90,trust_env=False) as client:
    health=client.get(api+'/health')
    health.raise_for_status()
    assert health.json()['llm_mode']=='fixture', 'This smoke check requires fixture mode to avoid paid calls'
    assert health.json()['market_mode']=='mcp', 'This smoke check requires direct MCP mode'
    emails=client.get(api+'/parts/examples').json()
    response=client.post(api+'/parts/review',json={'examples':emails})
    response.raise_for_status()
    review=response.json()
    assert [i['status'] for i in review['items']]==['needs_attention']*3+['apparently_ok']*2
    assert all(i['market']['status']=='available' for i in review['items'] if i['requested_pn']!='ES-10024B-7')
    assert all(i['market']['trace'] for i in review['items'])
    decision=client.post(api+f"/parts/reviews/{review['id']}/items/11-11645/decision",json={'reviewer':'Smoke check buyer','decision':'approved','notes':'Fictional demo: exact PN, NE and USD references checked.'})
    decision.raise_for_status()
    saved=client.get(api+'/parts/reviews/'+review['id']).json()
    assert saved==decision.json()
    assert not saved['review_complete']
    print('PASS running API, simulated market MCP, 3/2 ordering, saved review and recorded human decision; ID:',review['id'])
