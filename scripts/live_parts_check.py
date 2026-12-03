"""Explicit, paid live check of the five fictional emails. Never invoked by pytest."""
import json
import os
import sys
import tempfile
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

from dotenv import load_dotenv

from procurement.parts import EmailInput, demo_parts, review_parts
from procurement.repository import Repository


def main():
    load_dotenv()
    if not os.getenv('OPENAI_API_KEY'):
        print('OPENAI_API_KEY is not configured.', file=sys.stderr)
        return 1
    examples=demo_parts()
    entries=[EmailInput(requested_pn=e['history']['pn'],email=e['email']) for e in examples]
    with tempfile.TemporaryDirectory() as directory:
        results=review_parts(Repository(str(Path(directory)/'history.db')),entries,'openai')
    by_pn={r['requested_pn']:r for r in results}
    checks=[]
    for example in examples:
        result=by_pn[example['history']['pn']]
        expected=example['extraction']
        extracted=result['extracted']
        passed=extracted is not None and all(extracted[k]==expected[k] for k in ['pn','condition','currency'])
        passed=passed and extracted['unit_price'] is not None and Decimal(extracted['unit_price'])==Decimal(expected['unit_price'])
        passed=passed and result['status']==example['expected_status']
        checks.append({'pn':result['requested_pn'],'passed':bool(passed),'status':result['status'],
                       'offered_pn':extracted['pn'] if extracted else None,
                       'unit_price':extracted['unit_price'] if extracted else None,
                       'condition':extracted['condition'] if extracted else None})
    passed=all(c['passed'] for c in checks) and [r['status'] for r in results]==['needs_attention']*3+['apparently_ok']*2
    report={'checked_at':datetime.now(timezone.utc).isoformat(),'model':os.getenv('OPENAI_MODEL','gpt-4.1-mini'),
            'mode':'openai','passed':passed,'checks':checks,'items':results}
    path=Path('data/live-parts-check.json')
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps({'passed':passed,'checks':checks,'report_path':str(path)},indent=2))
    return 0 if passed else 1


if __name__=='__main__':
    raise SystemExit(main())
