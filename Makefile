.PHONY: up test down

up:
	docker compose up --build -d

test:
	docker compose build api
	docker compose run --rm --no-deps -e MARKET_MODE=disabled -e LLM_MODE=fixture -e POLICY_MODE=local -e OPENAI_API_KEY= -v "$(CURDIR)/tests:/app/tests:ro" -v "$(CURDIR)/evals:/app/evals:ro" api python -m pytest -q -p no:cacheprovider

down:
	docker compose --profile mcp down

.PHONY: eval
EVAL_ARGS ?= --models parser --allow-draft

eval:
	mkdir -p data/evaluations
	docker compose build api
	docker compose run --rm --no-deps -v "$(CURDIR)/scripts:/app/scripts:ro" -v "$(CURDIR)/evals:/app/evals:ro" -v "$(CURDIR)/data/evaluations:/app/data/evaluations" api python scripts/evaluate.py $(EVAL_ARGS)
