import sqlite3

import pytest
from fastapi.testclient import TestClient

from procurement.api import create_app
from procurement.parts import EmailInput, demo_parts, history, review_parts
from procurement.repository import Repository


def test_five_historical_rows_are_idempotent_and_only_ne_is_accepted(tmp_path):
    path=str(tmp_path/'parts.db')
    repo=Repository(path)
    Repository(path)
    assert len(history(repo))==5
    assert all(r['condition']=='NE' for r in history(repo))
    with repo.connect() as db:
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("UPDATE historical_parts SET condition='OH'")


def test_three_alerts_then_two_apparently_ok_even_with_reversed_input(tmp_path):
    repo=Repository(str(tmp_path/'parts.db'))
    entries=[EmailInput(requested_pn=e['history']['pn'],email=e['email']) for e in reversed(demo_parts())]
    results=review_parts(repo,entries,'fixture')
    assert [r['status'] for r in results]==['needs_attention']*3+['apparently_ok']*2
    by_pn={r['requested_pn']:r for r in results}
    assert by_pn['X61-0030']['price_deviation_percent']=='60.00'
    assert by_pn['11-2200-A-12']['extracted']['condition']=='OTHER'
    assert by_pn['ES-10024B-7']['extracted']['pn']=='DEMO-ALT-10024'
    assert all(r['human_review_required'] for r in results)
    assert all(r['condition']=='NE' for r in history(repo))


def test_parts_endpoints(tmp_path, monkeypatch):
    monkeypatch.setenv('LLM_MODE','fixture')
    monkeypatch.setenv('POLICY_MODE','local')
    with TestClient(create_app(str(tmp_path/'parts.db'))) as client:
        assert len(client.get('/parts/history').json())==5
        emails=client.get('/parts/examples').json()
        result=client.post('/parts/review',json={'examples':emails})
        assert result.status_code==200
        assert [r['status'] for r in result.json()['items']]==['needs_attention']*3+['apparently_ok']*2
        emails[0]['email']='Edited fixture'
        assert client.post('/parts/review',json={'examples':emails}).json()['items'][0]['status']=='needs_attention'


def test_contextual_examples_keep_evidence_for_current_offer():
    from procurement.parts import extract_email
    examples=demo_parts()
    first=examples[0]
    assert '165.85' in first['email'] and '265.36' in first['email']
    extracted=extract_email(EmailInput(requested_pn=first['history']['pn'],email=first['email']),'fixture')
    assert extracted.unit_price=='265.36'
    assert any(e.field=='unit_price' and 'current offer' in e.excerpt for e in extracted.evidence)
    third=examples[2]
    assert 'ES-10024B-7' in third['email'] and 'DEMO-ALT-10024' in third['email']
    extracted=extract_email(EmailInput(requested_pn=third['history']['pn'],email=third['email']),'fixture')
    assert extracted.pn=='DEMO-ALT-10024'
    assert any(e.field=='pn' and 'instead' in e.excerpt for e in extracted.evidence)


def test_alternate_pn_is_flagged_and_not_compared_to_requested_part_history(tmp_path):
    example = demo_parts()[2]
    entry = EmailInput(requested_pn=example['history']['pn'], email=example['email'])
    result = review_parts(Repository(str(tmp_path/'parts.db')), [entry], 'fixture')[0]
    assert result['status'] == 'needs_attention'
    assert result['human_review_required']
    assert result['price_deviation_percent'] is None
    assert any('PN differs' in alert for alert in result['alerts'])
