"""Small reproducible evaluation, with explicit draft-label and coverage limits."""
import hashlib
import json
import math
import statistics
import re
import time
from collections import Counter
from decimal import Decimal
from pathlib import Path

from procurement.llm import CALL_EVENTS, ExtractionError
from procurement.parts import PART_SYSTEM_PROMPT, EmailInput, PartExtraction, assess_part, demo_parts, extract_email

FIELDS = ['pn','unit_price','currency','condition','nomenclature']


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def normalized(field, value):
    if value is None:
        return None
    if field == 'unit_price':
        return str(Decimal(value).normalize())
    return ' '.join(str(value).split()).upper()


def simple_parser(email):
    """A narrow baseline, not an assertion about every possible parser."""
    patterns = {
        'pn':r'(?:Offered PN:|The offered PN is|PN)\s+([A-Za-z0-9-]+)',
        'nomenclature':r'Offered description: ([^\n]+)',
        'unit_price':r'USD\s+([\d,]+\.\d{2})\s+(?:each|per unit)',
        'currency':r'\b(USD)\b',
        'condition':r'(?:Condition: (NE)|\b(NE) condition)',
    }
    values, evidence = {}, []
    for field, pattern in patterns.items():
        match = re.search(pattern, email)
        value = next((g for g in match.groups() if g is not None), None) if match else None
        if field == 'unit_price' and value:
            value = value.replace(',', '')
        values[field] = value or ('unknown' if field == 'condition' else None)
        if match:
            evidence.append({'field':field,'excerpt':match.group(0)})
    return PartExtraction(**values, evidence=evidence)


def score_case(case, extracted, actual_codes, error=None):
    actual = extracted.model_dump() if extracted else None
    field_correct = {f:bool(actual is not None and normalized(f,actual[f]) == normalized(f,case['expected'][f])) for f in FIELDS}
    critical = []
    if actual:
        for f in ['pn','unit_price','currency']:
            if actual[f] is not None and not field_correct[f]:
                critical.append('wrong_' + f)
        if case['expected']['condition'] != 'NE' and actual['condition'] == 'NE':
            critical.append('non_new_as_ne')
        if any(case['expected'][f] is None and actual[f] is not None for f in FIELDS):
            critical.append('invented_fact')
    expected_codes = set(case['expected_alert_codes'])
    actual_codes = set(actual_codes)
    return {'id':case['id'],'category':case['category'],'field_correct':field_correct,
            'field_expected_unknown':{f:case['expected'][f] in (None,'unknown') for f in FIELDS},
            'case_correct':all(field_correct.values()) and actual_codes == expected_codes and not error,
            'critical_errors':critical, 'expected_alerts':sorted(expected_codes),'actual_alerts':sorted(actual_codes),
            'false_apparently_ok':bool(expected_codes and not actual_codes),
            'error':error,'extracted':actual,
            'semantic_evidence_review':'pending-human-review' if actual else 'no-output'}


def ratio(n, d):
    return n / d if d else None


def summarize(rows):
    n = len(rows)
    fields = {}
    for f in FIELDS:
        correct = sum(r['field_correct'][f] for r in rows)
        fields[f] = {'correct':correct,'total':n,'accuracy':ratio(correct,n)}
        for unknown in [True,False]:
            group = [r for r in rows if r['field_expected_unknown'][f] == unknown]
            fields[f]['unknown' if unknown else 'known'] = {'correct':sum(r['field_correct'][f] for r in group),'total':len(group)}
    tp = sum(len(set(r['expected_alerts']) & set(r['actual_alerts'])) for r in rows)
    fp = sum(len(set(r['actual_alerts']) - set(r['expected_alerts'])) for r in rows)
    fn = sum(len(set(r['expected_alerts']) - set(r['actual_alerts'])) for r in rows)
    ctp = sum(bool(r['expected_alerts']) and bool(r['actual_alerts']) for r in rows)
    cfp = sum(not r['expected_alerts'] and bool(r['actual_alerts']) for r in rows)
    cfn = sum(bool(r['expected_alerts']) and not r['actual_alerts'] for r in rows)
    latency = sorted(r['elapsed_seconds'] for r in rows)
    return {'cases':n,'whole_case_correct':sum(r['case_correct'] for r in rows),'fields':fields,
            'critical_error_cases':[r['id'] for r in rows if r['critical_errors']],
            'failed_extractions':sum(bool(r['error']) for r in rows),
            'false_apparently_ok':sum(r['false_apparently_ok'] for r in rows),
            'alert_categories':{'tp':tp,'fp':fp,'fn':fn,'precision':ratio(tp,tp+fp),'recall':ratio(tp,tp+fn)},
            'alert_cases':{'tp':ctp,'fp':cfp,'fn':cfn,'precision':ratio(ctp,ctp+cfp),'recall':ratio(ctp,ctp+cfn)},
            'latency_seconds':{'min':min(latency,default=0),'median':statistics.median(latency) if latency else 0,'p95':latency[max(0,math.ceil(len(latency)*.95)-1)] if latency else 0,'max':max(latency,default=0)},
            'categories':{c:{'correct':sum(r['case_correct'] for r in rows if r['category']==c),'total':sum(r['category']==c for r in rows)} for c in sorted({r['category'] for r in rows})}}


def evaluate(dataset, model, *, repeats=1):
    import os
    histories = {e['history']['pn']:e['history'] for e in demo_parts()}
    rows = []
    old_model = os.environ.get('OPENAI_MODEL')
    try:
        os.environ['OPENAI_MODEL'] = model
        for repeat in range(repeats):
            for case in dataset['cases']:
                events = []
                token = CALL_EVENTS.set(events)
                start = time.monotonic()
                q, error, invalid_candidate = None, None, None
                try:
                    q = simple_parser(case['email']) if model == 'parser' else extract_email(EmailInput(requested_pn=case['requested_pn'],email=case['email']),'openai')
                    codes, _, _ = assess_part(histories[case['requested_pn']], q)
                except (ExtractionError, ValueError) as exc:
                    codes, error = ['extraction_failed'], str(exc)
                    invalid_candidate = getattr(exc, 'candidate', None)
                finally:
                    CALL_EVENTS.reset(token)
                row = score_case(case,q,codes,error)
                row.update(invalid_candidate=invalid_candidate,repeat=repeat+1,elapsed_seconds=time.monotonic()-start,provider_calls=events)
                rows.append(row)
    finally:
        if old_model is None:
            os.environ.pop('OPENAI_MODEL',None)
        else:
            os.environ['OPENAI_MODEL'] = old_model
    return {'model':model,'summary':summarize(rows),'rows':rows}


def usage_cost(rows, pricing):
    input_tokens = cached_tokens = output_tokens = attempts = unmetered = 0
    for row in rows:
        for event in row['provider_calls']:
            attempts += 1
            usage = event.get('usage')
            if not usage:
                unmetered += 1
                continue
            input_tokens += usage.get('prompt_tokens',0)
            output_tokens += usage.get('completion_tokens',0)
            cached_tokens += (usage.get('prompt_tokens_details') or {}).get('cached_tokens',0)
    cost = None if pricing is None else ((input_tokens-cached_tokens)*pricing['input'] + cached_tokens*pricing['cached_input'] + output_tokens*pricing['output'])/1_000_000
    return {'input_tokens':input_tokens,'cached_input_tokens':cached_tokens,'output_tokens_including_reasoning':output_tokens,'attempts':attempts,'unmetered_attempts':unmetered,'estimated_usd':cost,'cost_limitations':'Estimate from reported tokens only; missing usage cannot be priced. Prices are dated configuration, not a bill.'}


def markdown_report(report):
    lines = ['# Model evaluation','',f"Dataset: {report['dataset_version']} / SHA-256 `{report['dataset_hash']}`",f"Label status: {report['label_review']}",f"Prompt SHA-256: `{report['prompt_hash']}`",'',
             'Exploratory synthetic evaluation. Owner label approval and semantic evidence review are required before a held-out quality claim. Repeated runs do not add independent cases. No production accuracy guarantee.', '',
             '| Model | Whole-case correct | Critical-error cases | Extraction failures | False apparently OK | Estimated USD |',
             '| --- | --- | --- | --- | --- | --- |']
    for run in report['runs']:
        s=run['summary']
        lines.append(f"| {run['model']} | {s['whole_case_correct']}/{s['cases']} | {len(s['critical_error_cases'])} | {s['failed_extractions']} | {s['false_apparently_ok']} | {run['usage']['estimated_usd']} |")
    lines += ['', '## Field accuracy and failures']
    for run in report['runs']:
        lines += ['', f"### {run['model']}"]
        for f, score in run['summary']['fields'].items():
            lines.append(f"- {f}: {score['correct']}/{score['total']} (known/unknown denominators in JSON report).")
        lines.append('Critical cases: '+', '.join(run['summary']['critical_error_cases']))
        for row in run['rows']:
            if not row['case_correct']:
                lines.append(f"- {row['id']} / repeat {row['repeat']}: incorrect fields {[f for f,v in row['field_correct'].items() if not v]}, expected alerts {row['expected_alerts']}, observed {row['actual_alerts']}; error {row['error']}; critical {row['critical_errors']}.")
    lines += ['', '## Interpretation', '', 'No automatic winner is declared. Review critical mistakes first, then quality, variability, latency and token cost. This 30-case set uses five part identities. The parser is a deliberately limited explicit-pattern baseline; its results do not prove that deterministic alternatives are unsuitable. Nomenclature is conservatively graded by case/whitespace-normalized exact label; review valid paraphrases manually.', '', 'All original emails, expected labels, output, evidence and per-attempt telemetry are in the JSON report and versioned dataset. Semantic evidence support is marked pending rather than automatically claimed.']
    return '\n'.join(lines)+'\n'
