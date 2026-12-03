from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from procurement.api import create_app
from procurement.extraction import Extractor
from procurement.llm import ExtractionError


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv('LLM_MODE', 'fixture')
    monkeypatch.setenv('POLICY_MODE', 'local')
    return create_app(str(tmp_path / 'analyses.db'))


def test_create_retrieve_and_persist_across_app_restarts(app, example, tmp_path):
    with TestClient(app) as client:
        response = client.post('/analyses', json=example['request'])
        assert response.status_code == 201
        saved = response.json()
        assert saved['recommended_supplier'] == 'Supplier B'
        assert saved['llm_mode'] == 'fixture'
        assert 'Supplier B' in saved['report_markdown']
        assert client.get('/analyses/' + saved['id']).json() == saved
    with TestClient(create_app(str(tmp_path / 'analyses.db'))) as client:
        assert client.get('/analyses/' + saved['id']).json() == saved
        assert client.get('/analyses/' + str(uuid4())).status_code == 404


@pytest.mark.parametrize('change', ['quantity', 'quotes', 'supplier', 'blank', 'float_quantity'])
def test_invalid_request_rejected_before_extraction(app, example, change):
    payload = example['request']
    if change == 'quantity': payload['quantity'] = 0
    if change == 'float_quantity': payload['quantity'] = 1.5
    if change == 'quotes': payload['quotes'].pop()
    if change == 'supplier': payload['quotes'][1]['supplier'] = payload['quotes'][0]['supplier']
    if change == 'blank': payload['quotes'][0]['text'] = '   '
    with TestClient(app) as client:
        assert client.post('/analyses', json=payload).status_code == 422


def test_fixture_mode_rejects_custom_input(app, example):
    example['request']['quotes'][0]['text'] += '\nCustom condition.'
    with TestClient(app) as client:
        response = client.post('/analyses', json=example['request'])
    assert response.status_code == 422
    assert 'unmodified' in response.json()['detail']


@pytest.mark.parametrize(('failed_count','timeout','http_status'), [(1,False,201),(3,False,502),(3,True,504)])
def test_extraction_failures_do_not_create_recommendation(app, example, monkeypatch, failed_count, timeout, http_status):
    real = Extractor('fixture')
    failed = {q['supplier'] for q in example['request']['quotes'][:failed_count]}
    def extract(request, quote):
        if quote.supplier in failed:
            raise ExtractionError('Provider failure', timeout=timeout)
        return real.extract(request, quote)
    monkeypatch.setattr(app.state.extractor, 'extract', extract)
    with TestClient(app) as client:
        response = client.post('/analyses', json=example['request'])
    assert response.status_code == http_status
    if http_status == 201:
        assert response.json()['status'] == 'needs_clarification'
        assert response.json()['recommended_supplier'] is None


def test_health_and_openapi(app):
    with TestClient(app) as client:
        assert client.get('/health').json()['llm_mode'] == 'fixture'
        assert '/analyses' in client.get('/openapi.json').json()['paths']


def test_previous_brl_analysis_remains_retrievable_after_usd_policy_change(app, example):
    from procurement.schemas import AnalysisResponse
    from procurement.report import render_report
    with TestClient(app) as client:
        result = client.post('/analyses', json=example['request']).json()
        result['policy']['currency'] = 'BRL'
        old = AnalysisResponse.model_validate(result)
        old.report_markdown = render_report(old)
        assert 'BRL 1030.00' in old.report_markdown
        with app.state.repository.connect() as db:
            db.execute('UPDATE analyses SET payload = ? WHERE id = ?', (old.model_dump_json(), old.id))
        retrieved = client.get('/analyses/' + old.id)
        assert retrieved.status_code == 200
        assert retrieved.json()['policy']['currency'] == 'BRL'
        assert 'BRL 1030.00' in retrieved.json()['report_markdown']
