"""Paid end-to-end checks with a real temporary HTTP MCP server and OpenAI."""
import json
import os
import socket
import tempfile
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

import uvicorn
from dotenv import load_dotenv
from fastapi.testclient import TestClient


def main():
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument("--policy-only", action="store_true")
    args=parser.parse_args()
    load_dotenv()
    if not os.getenv('OPENAI_API_KEY'):
        raise SystemExit('OPENAI_API_KEY is required')
    from procurement.api import create_app
    from procurement.extraction import examples
    from procurement.mcp_server import server
    sock=socket.socket()
    sock.bind(('127.0.0.1',0))
    os.environ['MCP_URL']=f'http://127.0.0.1:{sock.getsockname()[1]}/mcp'
    http_server=uvicorn.Server(uvicorn.Config(server.streamable_http_app(),log_level='error'))
    thread=threading.Thread(target=http_server.run,kwargs={'sockets':[sock]},daemon=True)
    thread.start()
    try:
        deadline=time.monotonic()+10
        while not http_server.started and time.monotonic()<deadline:
            time.sleep(.02)
        if not http_server.started:
            raise RuntimeError('MCP server did not start')
        with tempfile.TemporaryDirectory() as directory:
            os.environ['LLM_MODE']='openai'
            os.environ['POLICY_MODE']='mcp_agent'
            os.environ['MARKET_MODE']='mcp_agent'
            with TestClient(create_app(str(Path(directory)/'review.db'))) as client:
                review = None
                if not args.policy_only:
                    entries=client.get('/parts/examples').json()
                    response=client.post('/parts/review',json={'examples':entries})
                    response.raise_for_status()
                    review=response.json()
                    assert [i['status'] for i in review['items']]==['needs_attention']*3+['apparently_ok']*2
                    assert all(i['market']['status']=='available' for i in review['items'] if i['requested_pn']!='ES-10024B-7')
                    assert all(len(i['market']['trace'])==3 for i in review['items'])
                    assert client.get('/parts/reviews/'+review['id']).json()==review
                    print('PASS live aircraft extraction, required model tool calls, real MCP market lookup, rules and persisted review',flush=True)
                request=next(e['request'] for e in examples() if e['name']=='Valid recommendation')
                Path('data').mkdir(exist_ok=True)
                previous=json.loads(Path('data/live-workflow-check.json').read_text()) if Path('data/live-workflow-check.json').exists() else {}
                partial={**previous,'checked_at':datetime.now(timezone.utc).isoformat(),'model':os.getenv('OPENAI_MODEL','gpt-4.1-mini'),'passed':False}
                if review is not None:
                    partial.update(aircraft_passed=True,aircraft_review=review)
                Path('data/live-workflow-check.json').write_text(json.dumps(partial,indent=2)+'\n')
                response=client.post('/analyses',json=request)
                response.raise_for_status()
                analysis=response.json()
                partial['quotation_analysis']=analysis
                partial['expected_recommendation_matched']=analysis['recommended_supplier']=='Supplier B'
                Path('data/live-workflow-check.json').write_text(json.dumps(partial,indent=2)+'\n')
                print('Generic extraction findings:',[(q['supplier'],q['status'],q['pending'],q['reasons']) for q in analysis['quotes']],flush=True)
                assert analysis['recommended_supplier']=='Supplier B'
                assert analysis['policy_source']=='mcp_agent'
                assert len(analysis['tool_trace'])==3
                report={'checked_at':datetime.now(timezone.utc).isoformat(),'model':os.getenv('OPENAI_MODEL','gpt-4.1-mini'),'passed':True,'aircraft_review':review or partial.get('aircraft_review'),'quotation_analysis':analysis}
                Path('data').mkdir(exist_ok=True)
                Path('data/live-workflow-check.json').write_text(json.dumps(report,indent=2)+'\n')
                print('PASS live model-plus-MCP policy consultation and quotation recommendation',flush=True)
    finally:
        http_server.should_exit=True
        thread.join(timeout=5)
        sock.close()


if __name__=='__main__':
    main()
