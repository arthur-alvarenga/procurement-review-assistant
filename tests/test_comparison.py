from decimal import Decimal

import pytest

from procurement.comparison import compare_quote, money, select_recommendation
from procurement.extraction import Extractor, examples
from procurement.schemas import AnalysisRequest
from procurement.service import analyze


def evaluate(request_data, extracted, policy, **updates):
    return compare_quote(request_data, 'Supplier B', extracted.model_copy(update=updates), policy)


@pytest.mark.parametrize('example_index', range(3))
def test_bundled_expected_results(example_index, policy):
    example = examples()[example_index]
    result = analyze(AnalysisRequest.model_validate(example['request']), Extractor('fixture'), policy, 'local', [])
    assert result.status == example['expected']['status']
    assert result.recommended_supplier == example['expected']['recommended_supplier']
    if 'totals' in example['expected']:
        assert {q.supplier:q.total_cost for q in result.quotes} == example['expected']['totals']
    if 'provisional_suppliers' in example['expected']:
        assert result.provisional_suppliers == example['expected']['provisional_suppliers']


@pytest.mark.parametrize(('updates', 'status', 'total'), [
    ({'freight_included': True, 'freight_amount': None}, 'eligible', '1000.00'),
    ({'freight_included': False, 'freight_amount': '30.00'}, 'eligible', '1030.00'),
    ({'freight_amount': None}, 'needs_clarification', None),
    ({'freight_included': None}, 'needs_clarification', None),
    ({'taxes_included': False, 'additional_tax_amount': '12.50'}, 'eligible', '1042.50'),
    ({'taxes_included': None}, 'needs_clarification', None),
    ({'taxes_included': False}, 'needs_clarification', None),
    ({'delivery_days': 7}, 'eligible', '1030.00'),
    ({'delivery_days': 8}, 'ineligible', '1030.00'),
    ({'delivery_days': None}, 'needs_clarification', '1030.00'),
    ({'payment_terms': 'advance'}, 'ineligible', '1030.00'),
    ({'payment_terms': 'unknown'}, 'needs_clarification', '1030.00'),
    ({'payment_terms': 'other'}, 'needs_clarification', '1030.00'),
    ({'partial_delivery': True}, 'ineligible', '1030.00'),
    ({'partial_delivery': None}, 'needs_clarification', '1030.00'),
    ({'quantity_available': 9}, 'ineligible', '1030.00'),
    ({'quantity_available': None}, 'needs_clarification', '1030.00'),
    ({'currency': 'BRL'}, 'ineligible', None),
    ({'currency': None}, 'needs_clarification', None),
    ({'unit': 'box'}, 'ineligible', None),
    ({'unit': None}, 'needs_clarification', None),
    ({'unit_price': None}, 'needs_clarification', None),
    ({'issues': ['Delivery depends on an unspecified stock confirmation.']}, 'needs_clarification', '1030.00'),
])
def test_constraints_and_costs(request_data, extracted, policy, updates, status, total):
    result = evaluate(request_data, extracted, policy, **updates)
    assert result.status == status
    assert result.total_cost == total


def test_confirmed_violation_takes_precedence_over_missing_data(request_data, extracted, policy):
    result = evaluate(request_data, extracted, policy, delivery_days=10, freight_amount=None)
    assert result.status == 'ineligible'
    assert result.reasons and result.pending


def test_cost_tie_broken_by_delivery_and_persistent_tie_requires_buyer(request_data, extracted, policy):
    a = evaluate(request_data, extracted, policy)
    b = a.model_copy(update={'supplier':'Other', 'extracted':extracted.model_copy(update={'delivery_days':6})})
    assert select_recommendation([a,b]) == ('recommended','Supplier B',[])
    b.extracted.delivery_days = 5
    assert select_recommendation([a,b]) == ('needs_clarification',None,['Supplier B','Other'])


def test_rounding_happens_after_total_calculation(request_data, extracted, policy):
    result = evaluate(request_data, extracted, policy, unit_price='0.1005', freight_amount='0.00')
    assert result.total_cost == '1.01'
    assert money(Decimal('1.005')) == '1.01'


def test_unknown_freight_retains_known_cost(request_data, extracted, policy):
    result = evaluate(request_data, extracted, policy, freight_amount=None)
    assert result.known_cost == '1000.00'
    assert result.total_cost is None
