# Evaluation protocol

`parts-v1.json` contains 30 synthetic supplier emails, five in each of six categories, using five part identities. The original five UI examples are separate. Expected fields describe what the supplier **offered**, not what the buyer requested. `requested_pn` identifies the requested part; `expected_alert_codes` describes deterministic rule outcomes.

The owner confirmed the 30 expected cases and validated the model responses for this sample. This is owner-reported validation; the project does not contain a per-response approval log. The [original comparison](../docs/evaluation-results.md) ran before label confirmation, so its frozen dataset hash and exploratory status remain unchanged.

Run the free parser baseline:

```bash
make eval
```

Run a paid comparison explicitly:

```bash
make eval EVAL_ARGS="--models parser gpt-4.1-mini gpt-5.4-mini"
```

Use `--repeats 3` for repeatability; repetitions do not add independent cases. The runner freezes the dataset and prompt with hashes, retains failures in scoring, and writes JSON/Markdown reports under ignored `data/evaluations/`. It records field and whole-case matches, alert metrics, critical errors, latency, token usage and estimated costs. Dated prices are in `pricing.json`; unmetered failed attempts cannot be priced.

Nomenclature uses normalized exact matching, which can count an acceptable paraphrase as wrong. Literal evidence presence is checked automatically, but semantic support needs human judgment. The parser is deliberately narrow and does not represent every possible deterministic solution.

`historical_price` is calculated in Python using internal historical data and extracted price. The model does not return it, and the evaluation does not use MCP. The separate simulated `market_price` check is not scored by this runner.

These 30 cases demonstrate evaluation principles, not production accuracy. For future unbiased comparisons, freeze a new representative dataset and labels before tuning. Production sample sizing depends on input diversity, critical-error tolerance and desired uncertainty bounds.
