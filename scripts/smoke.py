"""Exercise running local services without making a provider request.

Run from the repository root after starting Compose in default fixture mode.
"""
import os
from pathlib import Path
import json

import httpx

api = os.getenv('SMOKE_API_URL', 'http://127.0.0.1:8000')
ui = os.getenv('SMOKE_UI_URL', 'http://127.0.0.1:8501')

with httpx.Client(timeout=20, trust_env=False) as client:
    health = client.get(f'{api}/health')
    health.raise_for_status()
    assert health.json()['llm_mode'] == 'fixture', 'Smoke checks require fixture mode'
    assert health.json()['policy_mode'] == 'local', 'Smoke checks require local policy'
    client.get(f'{api}/docs').raise_for_status()
    client.get(f'{ui}/_stcore/health').raise_for_status()
    for path in sorted(Path('examples').glob('*.json')):
        example = json.loads(path.read_text())
        created = client.post(f'{api}/analyses', json=example['request'])
        assert created.status_code == 201, created.text
        result = created.json()
        assert result['status'] == example['expected']['status']
        assert result['recommended_supplier'] == example['expected']['recommended_supplier']
        retrieved = client.get(f"{api}/analyses/{result['id']}")
        retrieved.raise_for_status()
        assert retrieved.json() == result
        print(f"PASS {path.stem}: {result['status']} ({result['id']})")
    print('PASS API docs, health, UI health, all examples and saved-result retrieval')
