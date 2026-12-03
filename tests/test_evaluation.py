import json
from pathlib import Path

from procurement.evaluation import evaluate, score_case, summarize, usage_cost
from procurement.parts import PartExtraction, assess_part, demo_parts


def test_dataset_is_new_balanced_and_labels_follow_rules():
    data=json.loads(Path('evals/parts-v1.json').read_text())
    from collections import Counter
    assert len(data['cases'])==30
    assert set(Counter(c['category'] for c in data['cases']).values())=={5}
    old={e['email'] for e in demo_parts()}
    histories={e['history']['pn']:e['history'] for e in demo_parts()}
    for c in data['cases']:
        assert c['email'] not in old
        q=PartExtraction(**c['expected'],evidence=[])
        assert set(assess_part(histories[c['requested_pn']],q)[0])==set(c['expected_alert_codes'])


def test_scoring_does_not_count_failures_as_correct_unknowns():
    c={'id':'missing','category':'missing','expected':{'pn':None,'nomenclature':None,'unit_price':None,'condition':'unknown','currency':None},'expected_alert_codes':['unknown_price']}
    row=score_case(c,None,['extraction_failed'],'invalid schema')
    assert not any(row['field_correct'].values())
    row.update(elapsed_seconds=1,provider_calls=[])
    assert summarize([row])['failed_extractions']==1
    assert summarize([row])['fields']['pn']['unknown']['total']==1


def test_critical_errors_and_alert_misses_are_identified():
    c={'id':'wrong','category':'condition','expected':{'pn':'REQUEST','nomenclature':'A','unit_price':'100.00','condition':'OTHER','currency':'USD'},'expected_alert_codes':['condition_not_ne']}
    q=PartExtraction(pn='OTHER-PN',nomenclature='A',unit_price='100.00',condition='NE',currency='USD',evidence=[])
    row=score_case(c,q,[])
    assert set(row['critical_errors'])=={'wrong_pn','non_new_as_ne'}
    assert row['false_apparently_ok']
    assert not row['case_correct']


def test_token_cost_includes_all_attempts_and_cached_input():
    rows=[{'provider_calls':[{'usage':{'prompt_tokens':1000,'completion_tokens':200,'prompt_tokens_details':{'cached_tokens':100}}},{'usage':None}]}]
    cost=usage_cost(rows,{'input':1,'cached_input':.1,'output':2})
    assert cost['attempts']==2 and cost['unmetered_attempts']==1
    assert abs(cost['estimated_usd']-.00131)<1e-9


def test_parser_runner_never_uses_paid_client(monkeypatch):
    from procurement.llm import OpenAIClient
    monkeypatch.setattr(OpenAIClient,'chat',lambda *a,**k: (_ for _ in ()).throw(AssertionError('Paid call')))
    data=json.loads(Path('evals/parts-v1.json').read_text())
    run=evaluate(data,'parser')
    assert run['summary']['cases']==30
    assert all(not r['provider_calls'] for r in run['rows'])


def test_total_provider_failure_remains_in_denominators(monkeypatch):
    import procurement.evaluation as module
    from procurement.llm import ExtractionError
    def fail(*args, **kwargs):
        raise ExtractionError('Invalid evidence',candidate={'pn':'untrusted-output'})
    monkeypatch.setattr(module,'extract_email',fail)
    data=json.loads(Path('evals/parts-v1.json').read_text())
    data['cases']=data['cases'][:2]
    run=evaluate(data,'test-model')
    assert run['summary']['failed_extractions']==2
    assert run['summary']['whole_case_correct']==0
    assert all(v['total']==2 and v['correct']==0 for v in run['summary']['fields'].values())
    assert all(r['invalid_candidate']=={'pn':'untrusted-output'} for r in run['rows'])


def test_latency_median_uses_both_middle_values():
    c={'id':'latency','category':'missing','expected':{'pn':None,'nomenclature':None,'unit_price':None,'condition':'unknown','currency':None},'expected_alert_codes':[]}
    a=score_case(c,None,['extraction_failed'],'failure')
    a.update(elapsed_seconds=0,provider_calls=[])
    b={**a,'elapsed_seconds':2}
    assert summarize([a,b])['latency_seconds']['median']==1
