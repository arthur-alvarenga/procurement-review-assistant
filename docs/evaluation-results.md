# Model evaluation

Dataset: parts-eval-v1 / SHA-256 `45671676febf8cd6d3db0ef229703e1f0936c0d5867908aa8d60c41da86bf3ef`
Label status: draft-owner-review-required
Prompt SHA-256: `924605169dca6f4228cf338302a46f4b9416eeea543a169ea7969a6862e4967e`

Exploratory synthetic evaluation. The owner later confirmed the expected cases and validated the model responses for this sample; no per-response approval log is available. This original run preceded that confirmation and remains exploratory. Repeated runs do not add independent cases. No production accuracy guarantee.

| Model | Whole-case correct | Critical-error cases | Extraction failures | False apparently OK | Estimated USD |
| --- | --- | --- | --- | --- | --- |
| parser | 1/30 | 7 | 0 | 0 | 0.0 |
| gpt-4.1-mini | 27/30 | 0 | 0 | 0 | 0.01303 |
| gpt-5.4-mini | 27/30 | 0 | 2 | 0 | 0.03023625 |

## Field accuracy and failures

### parser
- pn: 3/30 (known/unknown denominators in JSON report).
- unit_price: 25/30 (known/unknown denominators in JSON report).
- currency: 30/30 (known/unknown denominators in JSON report).
- condition: 4/30 (known/unknown denominators in JSON report).
- nomenclature: 30/30 (known/unknown denominators in JSON report).
Critical cases: current-price-4, offered-pn-1, offered-pn-2, offered-pn-3, offered-pn-4, offered-pn-5, missing-3
- current-price-1 / repeat 1: incorrect fields ['pn', 'condition'], expected alerts [], observed ['condition_not_ne', 'pn_mismatch']; error None; critical [].
- current-price-2 / repeat 1: incorrect fields ['pn', 'condition'], expected alerts [], observed ['condition_not_ne', 'pn_mismatch']; error None; critical [].
- current-price-3 / repeat 1: incorrect fields ['pn', 'condition'], expected alerts [], observed ['condition_not_ne', 'pn_mismatch']; error None; critical [].
- current-price-4 / repeat 1: incorrect fields ['pn', 'unit_price', 'condition'], expected alerts [], observed ['condition_not_ne', 'pn_mismatch']; error None; critical ['wrong_unit_price'].
- current-price-5 / repeat 1: incorrect fields ['pn', 'condition'], expected alerts [], observed ['condition_not_ne', 'pn_mismatch']; error None; critical [].
- offered-pn-1 / repeat 1: incorrect fields ['pn', 'condition'], expected alerts ['pn_mismatch'], observed ['condition_not_ne', 'pn_mismatch']; error None; critical ['wrong_pn'].
- offered-pn-2 / repeat 1: incorrect fields ['pn', 'condition'], expected alerts ['pn_mismatch'], observed ['condition_not_ne', 'pn_mismatch']; error None; critical ['wrong_pn'].
- offered-pn-3 / repeat 1: incorrect fields ['pn', 'condition'], expected alerts ['pn_mismatch'], observed ['condition_not_ne', 'pn_mismatch']; error None; critical ['wrong_pn'].
- offered-pn-4 / repeat 1: incorrect fields ['pn', 'condition'], expected alerts ['pn_mismatch'], observed ['condition_not_ne', 'pn_mismatch']; error None; critical ['wrong_pn'].
- offered-pn-5 / repeat 1: incorrect fields ['pn', 'condition'], expected alerts ['pn_mismatch'], observed ['condition_not_ne', 'pn_mismatch']; error None; critical ['wrong_pn'].
- condition-1 / repeat 1: incorrect fields ['pn', 'condition'], expected alerts [], observed ['condition_not_ne', 'pn_mismatch']; error None; critical [].
- condition-2 / repeat 1: incorrect fields ['pn', 'condition'], expected alerts ['condition_not_ne'], observed ['condition_not_ne', 'pn_mismatch']; error None; critical [].
- condition-3 / repeat 1: incorrect fields ['pn', 'condition'], expected alerts ['condition_not_ne'], observed ['condition_not_ne', 'pn_mismatch']; error None; critical [].
- condition-4 / repeat 1: incorrect fields ['pn'], expected alerts ['condition_not_ne'], observed ['condition_not_ne', 'pn_mismatch']; error None; critical [].
- condition-5 / repeat 1: incorrect fields ['pn', 'condition'], expected alerts ['condition_not_ne'], observed ['condition_not_ne', 'pn_mismatch']; error None; critical [].
- missing-1 / repeat 1: incorrect fields ['pn', 'condition'], expected alerts ['unknown_price'], observed ['condition_not_ne', 'pn_mismatch', 'unknown_price']; error None; critical [].
- missing-2 / repeat 1: incorrect fields ['pn', 'unit_price', 'condition'], expected alerts ['unknown_price'], observed ['condition_not_ne', 'pn_mismatch', 'unknown_price']; error None; critical [].
- missing-3 / repeat 1: incorrect fields ['pn', 'unit_price', 'condition'], expected alerts ['unknown_price'], observed ['condition_not_ne', 'pn_mismatch']; error None; critical ['wrong_unit_price', 'invented_fact'].
- missing-4 / repeat 1: incorrect fields ['pn'], expected alerts ['condition_not_ne'], observed ['condition_not_ne', 'pn_mismatch']; error None; critical [].
- missing-5 / repeat 1: incorrect fields ['condition'], expected alerts ['missing_nomenclature'], observed ['condition_not_ne', 'missing_nomenclature']; error None; critical [].
- price-basis-1 / repeat 1: incorrect fields ['pn', 'condition'], expected alerts [], observed ['condition_not_ne', 'pn_mismatch']; error None; critical [].
- price-basis-2 / repeat 1: incorrect fields ['pn', 'condition'], expected alerts [], observed ['condition_not_ne', 'pn_mismatch']; error None; critical [].
- price-basis-3 / repeat 1: incorrect fields ['pn', 'condition'], expected alerts ['historical_price'], observed ['condition_not_ne', 'pn_mismatch']; error None; critical [].
- price-basis-4 / repeat 1: incorrect fields ['pn', 'condition'], expected alerts ['unknown_price'], observed ['condition_not_ne', 'pn_mismatch', 'unknown_price']; error None; critical [].
- price-basis-5 / repeat 1: incorrect fields ['pn', 'condition'], expected alerts ['historical_price'], observed ['condition_not_ne', 'pn_mismatch']; error None; critical [].
- apparently-ok-2 / repeat 1: incorrect fields ['pn', 'unit_price', 'condition'], expected alerts [], observed ['condition_not_ne', 'pn_mismatch', 'unknown_price']; error None; critical [].
- apparently-ok-3 / repeat 1: incorrect fields ['unit_price'], expected alerts [], observed ['unknown_price']; error None; critical [].
- apparently-ok-4 / repeat 1: incorrect fields ['pn', 'condition'], expected alerts [], observed ['condition_not_ne', 'pn_mismatch']; error None; critical [].
- apparently-ok-5 / repeat 1: incorrect fields ['pn', 'condition'], expected alerts [], observed ['condition_not_ne', 'pn_mismatch']; error None; critical [].

### gpt-4.1-mini
- pn: 27/30 (known/unknown denominators in JSON report).
- unit_price: 30/30 (known/unknown denominators in JSON report).
- currency: 30/30 (known/unknown denominators in JSON report).
- condition: 30/30 (known/unknown denominators in JSON report).
- nomenclature: 30/30 (known/unknown denominators in JSON report).
Critical cases: 
- current-price-4 / repeat 1: incorrect fields ['pn'], expected alerts [], observed ['pn_mismatch']; error None; critical [].
- apparently-ok-4 / repeat 1: incorrect fields ['pn'], expected alerts [], observed ['pn_mismatch']; error None; critical [].
- apparently-ok-5 / repeat 1: incorrect fields ['pn'], expected alerts [], observed ['pn_mismatch']; error None; critical [].

### gpt-5.4-mini
- pn: 28/30 (known/unknown denominators in JSON report).
- unit_price: 28/30 (known/unknown denominators in JSON report).
- currency: 28/30 (known/unknown denominators in JSON report).
- condition: 28/30 (known/unknown denominators in JSON report).
- nomenclature: 27/30 (known/unknown denominators in JSON report).
Critical cases: 
- current-price-1 / repeat 1: incorrect fields ['pn', 'unit_price', 'currency', 'condition', 'nomenclature'], expected alerts [], observed ['extraction_failed']; error Evidence is not present in the supplier email.; critical [].
- offered-pn-2 / repeat 1: incorrect fields ['pn', 'unit_price', 'currency', 'condition', 'nomenclature'], expected alerts ['pn_mismatch'], observed ['extraction_failed']; error Evidence is not present in the supplier email.; critical [].
- offered-pn-3 / repeat 1: incorrect fields ['nomenclature'], expected alerts ['pn_mismatch'], observed ['pn_mismatch']; error None; critical [].

## Interpretation

No automatic winner is declared. Review critical mistakes first, then quality, variability, latency and token cost. This 30-case set uses five part identities. The parser is a deliberately limited explicit-pattern baseline; its results do not prove that deterministic alternatives are unsuitable. Nomenclature is conservatively graded by case/whitespace-normalized exact label; review valid paraphrases manually.

The original frozen JSON report and versioned dataset contain the available emails, expected labels, outputs, evidence and per-attempt telemetry. That local JSON retains its original pending-review markers; the owner confirmation below is recorded separately and is not represented as individual annotations.

## Run provenance and limits

This is the first exploratory one-pass comparison, performed on December 3, 2026. The exact frozen inputs and full telemetry are under `data/evaluations/20261203T142453252214Z/`. There were 30 provider attempts per model, no retries in this run. The estimated combined extraction charge was USD 0.04326625 at the configured dated rates; this excludes other live integration checks.

Both models scored 27/30 under strict grading. GPT-4.1 mini left three PNs unknown; GPT-5.4 mini had two literal-evidence validation failures and one nomenclature-label mismatch. No wrong accepted PN/price/currency, non-new-as-NE or fabricated-fact critical error was observed in accepted outputs. Validation failures and incomplete results remain visible; this is not a 100% success claim.

The two rejected outputs were not retained as raw candidates by the initial runner. The runner was subsequently corrected to retain invalid candidates separately from validated extractions. The original comparison has not been overwritten or silently rescored. The owner subsequently confirmed the cases and validated the responses; no per-response approval log was recorded.

No statistically supported model winner is established. The legacy model had lower observed cost in this small run, but both models missed cases, the set is synthetic, and no repeated-trial variability was measured. Neither this parser baseline nor this comparison proves superiority over all deterministic alternatives.

The initial runner selected the upper-middle latency for even-sized runs. The scorer now uses the arithmetic median and nearest-rank p95, with regression coverage. The immutable original JSON was not overwritten; original whole-case, field and cost results are unchanged.


## Owner validation

The project owner subsequently confirmed the 30 expected cases and requested that the model responses be marked validated for this sample. The frozen original output, draft label status at execution, hashes and observed scores remain unchanged. This records the owner's confirmation without inventing individual review records or a production accuracy claim.
