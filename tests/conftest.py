import copy

import pytest

from procurement.extraction import examples
from procurement.policy import local_policy
from procurement.schemas import AnalysisRequest, ExtractedQuote


@pytest.fixture
def example():
    return copy.deepcopy(next(e for e in examples() if e['name'] == 'Valid recommendation'))


@pytest.fixture
def request_data(example):
    return AnalysisRequest.model_validate(example['request'])


@pytest.fixture
def extracted(example):
    return ExtractedQuote.model_validate(example['extractions']['Supplier B'])


@pytest.fixture
def policy():
    return local_policy()


@pytest.fixture(autouse=True)
def disable_external_market_by_default(monkeypatch):
    monkeypatch.setenv('MARKET_MODE', 'disabled')
