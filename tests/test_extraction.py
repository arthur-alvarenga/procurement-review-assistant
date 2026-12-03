import json

import httpx
import pytest
from pydantic import ValidationError

from procurement.extraction import Extractor, validate_evidence
from procurement.llm import ExtractionError, OpenAIClient
from procurement.schemas import ExtractedQuote


@pytest.mark.parametrize('value', ['-1', 'NaN', 'Infinity', '1,000.00', '1e4', '1.00001'])
def test_invalid_money_rejected(extracted, value):
    payload = extracted.model_dump()
    payload['unit_price'] = value
    with pytest.raises(ValidationError):
        ExtractedQuote.model_validate(payload)


def test_included_freight_cannot_be_charged_twice(extracted):
    payload = extracted.model_dump()
    payload['freight_included'] = True
    with pytest.raises(ValidationError):
        ExtractedQuote.model_validate(payload)


def test_invented_evidence_is_rejected(request_data, extracted):
    extracted.evidence[0].excerpt = 'This was never written.'
    with pytest.raises(ExtractionError, match='not found'):
        validate_evidence(extracted, request_data.quotes[1].text)


def test_missing_evidence_is_rejected(request_data, extracted):
    extracted.evidence = [e for e in extracted.evidence if e.field != 'unit_price']
    with pytest.raises(ExtractionError, match='unit_price'):
        validate_evidence(extracted, request_data.quotes[1].text)


def test_custom_request_is_not_processed_as_a_fixture(request_data):
    request_data.item = 'A custom item'
    with pytest.raises(ExtractionError, match='unmodified'):
        Extractor('fixture').check_request(request_data)


@pytest.mark.parametrize('message', [{'content': '{}'}, {'content': 'not json'}, {'content': None}])
def test_malformed_provider_output_fails(request_data, monkeypatch, message):
    extractor = Extractor('openai')
    monkeypatch.setattr(extractor.client, 'chat', lambda *a, **k: message)
    with pytest.raises(ExtractionError):
        extractor.extract(request_data, request_data.quotes[0])


def test_valid_provider_output_preserves_evidence(example, request_data, monkeypatch):
    extractor = Extractor('openai')
    monkeypatch.setattr(extractor.client, 'chat', lambda *a, **k: {'content':json.dumps(example['extractions']['Supplier B'])})
    result = extractor.extract(request_data, request_data.quotes[1])
    assert result.unit_price == '100.00'


def test_provider_timeout_is_bounded_and_classified(monkeypatch):
    calls = []
    def timeout(*a, **k):
        calls.append(1)
        raise httpx.ReadTimeout('timeout')
    monkeypatch.setattr(httpx.Client, 'post', timeout)
    client = OpenAIClient()
    client.key = 'test-key'
    with pytest.raises(ExtractionError) as error:
        client.chat([])
    assert error.value.timeout is True
    assert len(calls) == 2


def test_authentication_failure_is_not_retried(monkeypatch):
    calls = []
    def unauthorized(*a, **k):
        calls.append(1)
        return httpx.Response(401, request=httpx.Request('POST', 'https://api.openai.com/v1/chat/completions'))
    monkeypatch.setattr(httpx.Client, 'post', unauthorized)
    client = OpenAIClient()
    client.key = 'test-key'
    with pytest.raises(ExtractionError):
        client.chat([])
    assert len(calls) == 1


def test_required_evidence_map_is_converted_without_weakening_checks(example, request_data, monkeypatch):
    payload=example['extractions']['Supplier B']
    mapped={field:None for field in ExtractedQuote.model_fields if field!='evidence'}
    for evidence in payload['evidence']:
        mapped[evidence['field']]=evidence['excerpt']
    payload['evidence']=mapped
    extractor=Extractor('openai')
    monkeypatch.setattr(extractor.client,'chat',lambda *a,**k:{'content':json.dumps(payload)})
    q=extractor.extract(request_data,request_data.quotes[1])
    assert q.freight_included is False
    assert any(e.field=='freight_included' for e in q.evidence)
    payload['evidence']['freight_included']=None
    with pytest.raises(ExtractionError,match='freight_included'):
        extractor.extract(request_data,request_data.quotes[1])
