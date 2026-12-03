# Procurement Review Assistant

A local prototype that interprets fictional aircraft-part supplier replies, compares prices with purchase history and a simulated market reference, and supports human review.

Inspired by a confidential procurement automation project. The prototype does not reproduce the original email workflow or measure its staffing impact.

## Run locally

Requirements: Docker, Docker Compose and Make.

```bash
make up
```

Open http://localhost:8501 and select one of the five parts. Its example reply is analyzed automatically. Select **Review item** to inspect the reply, extracted facts, evidence and alerts, then record a decision.

```bash
make test  # Run offline tests in Docker
make down  # Stop services; preserve the database volume
```

API documentation: http://localhost:8000/docs.

## How it works

1. An LLM extracts the offered part number, price, currency and condition from supplier text, with literal evidence.
2. Python validates the output and compares it with the last purchase in SQLite.
3. An MCP service returns a separate **simulated** market reference from JSON.
4. Deterministic rules flag discrepancies; a buyer reviews every item and records a decision.

The UI defaults to **fixture mode**, using recorded extractions for the five examples; no OpenAI call is made. MCP market lookup still uses a client-server connection. Market prices and timestamps are fictional snapshots, not live prices. Historical names, PNs and prices were supplied by the project owner and attributed to [Aircraft Spruce](https://www.aircraftspruce.com/); exact purchase dates, NE conditions and supplier replies are fictional.

New analyses use USD. Historical parts accept only condition `NE`. An offered alternate PN is flagged and cannot be approved as the requested part. Comparable prices more than 20% above or below the reference generate an alert. A recorded decision requires a reviewer name and notes; reviewer identity is not authenticated. Every item, including one marked apparently OK, requires human review.

## OpenAI mode

To use live extraction, create `.env` from `.env.example` if you do not already have one, then set:

```dotenv
LLM_MODE=openai
OPENAI_API_KEY=your-key
OPENAI_MODEL=gpt-4.1-mini
MARKET_MODE=mcp
```

Run `make up` again. Live mode sends the fictional supplier text to OpenAI and incurs charges. The model may misinterpret a real excerpt; schema validation and literal evidence checks do not guarantee semantic correctness.

`MARKET_MODE=mcp_agent` adds a model-generated tool call to the MCP lookup. The tool choice is required by the application; Python performs the price comparisons. `MARKET_MODE=disabled` skips the market check and reports that it was not performed.

## Evaluation

The [evaluation set](evals/parts-v1.json) contains 30 synthetic emails and expected extractions. The project owner confirmed the cases and validated the model responses for this sample. The initial comparison was performed before label confirmation and remains **exploratory**: GPT-4.1 mini and GPT-5.4 mini each matched 27/30 complete cases, with different failures. The limited parser baseline and results are described in the [evaluation report](docs/evaluation-results.md).

```bash
make eval  # Parser baseline; no paid calls
make eval EVAL_ARGS="--models parser gpt-4.1-mini gpt-5.4-mini"  # Paid API calls
```

Reports are written locally under `data/evaluations/`. The 30 emails use five part identities; results do not establish production accuracy or a statistically supported model winner. `historical_price` is calculated by Python from internal history; the evaluation runner does not evaluate the MCP market-price alert. See the [evaluation protocol](evals/README.md).

## Scope and contributions

FastAPI provides typed endpoints and OpenAPI documentation; Streamlit provides the UI; SQLite stores history, snapshots and human decisions. The UI shows one bundled example at a time. The batch API supports variable numbers of replies; the original three-supplier comparison remains a legacy API.

Email sending/receiving, PDF/OCR, real marketplace integration, authentication and purchasing execution are outside scope. The owner provided the problem, requirements, reference items and validation; Codex assisted with implementation, tests and documentation.
