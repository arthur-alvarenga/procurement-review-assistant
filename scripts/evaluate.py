"""Explicit opt-in evaluation. Models other than parser incur provider charges."""
import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv

from procurement.evaluation import digest, evaluate, markdown_report, usage_cost
from procurement.parts import PART_SYSTEM_PROMPT, PART_PROMPT_VERSION


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--models', nargs='+', default=['parser'])
    parser.add_argument('--dataset', default='evals/parts-v1.json')
    parser.add_argument('--repeats',type=int,choices=[1,2,3],default=1)
    parser.add_argument('--allow-draft',action='store_true',help='Run an explicitly exploratory check before owner label approval')
    parser.add_argument('--output',default='data/evaluations')
    args=parser.parse_args()
    load_dotenv()
    raw=Path(args.dataset).read_text()
    dataset=json.loads(raw)
    if dataset['label_review'] != 'owner-reviewed' and not args.allow_draft:
        parser.error('Dataset labels need owner review. Use --allow-draft only for a documented exploratory run.')
    pricing=json.loads(Path('evals/pricing.json').read_text())
    report={'created_at':datetime.now(timezone.utc).isoformat(),'dataset_version':dataset['version'],'dataset_hash':digest(raw),'label_review':dataset['label_review'],'prompt_version':PART_PROMPT_VERSION,'prompt_hash':digest(PART_SYSTEM_PROMPT),'settings':{'max_completion_tokens':2048,'gpt-5.4_reasoning_effort':'none','other_models_reasoning_effort':'not-sent','max_attempts_per_call':2,'timeout_seconds_per_attempt':30,'repeats':args.repeats},'pricing':pricing,'runs':[]}
    out=Path(args.output)/datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    out.mkdir(parents=True)
    # Freeze exact inputs with the results, without adding labels to provider prompts.
    (out/'dataset.json').write_text(raw)
    (out/'prompt.txt').write_text(PART_SYSTEM_PROMPT)
    for model in args.models:
        print(f'Evaluating {model}: {len(dataset["cases"])*args.repeats} cases',flush=True)
        run=evaluate(dataset,model,repeats=args.repeats)
        run['usage']=usage_cost(run['rows'],pricing['models'].get(model))
        report['runs'].append(run)
        (out/'results.json').write_text(json.dumps(report,indent=2)+'\n')
        (out/'report.md').write_text(markdown_report(report))
        print(json.dumps({'model':model,'whole_case_correct':run['summary']['whole_case_correct'],'critical_error_cases':run['summary']['critical_error_cases'],'usage':run['usage']}),flush=True)
    print(f'Reports: {out}')
    return 0


if __name__=='__main__':
    raise SystemExit(main())
