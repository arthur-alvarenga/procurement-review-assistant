import os
from datetime import datetime, timezone
from uuid import uuid4
from contextlib import asynccontextmanager
from uuid import UUID

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException

from procurement.extraction import Extractor
from procurement.llm import ExtractionError
from procurement.policy import load_policy
from procurement.repository import Repository
from procurement.schemas import AnalysisRequest, AnalysisResponse
from procurement.service import analyze
from procurement.parts import PartReviewRequest, HumanDecision, EmailInput, demo_parts, history, review_parts
from procurement.schemas import Contract
from pydantic import Field, model_validator

class Reply(Contract):
    requested_pn: str = Field(min_length=1, max_length=100)
    supplier: str = Field(min_length=1, max_length=120)
    email: str = Field(min_length=1, max_length=6000)

    @model_validator(mode="after")
    def nonblank(self):
        if not self.supplier.strip() or not self.email.strip():
            raise ValueError("Supplier and email must not be blank")
        self.supplier = self.supplier.strip()
        return self

class BatchRequest(Contract):
    parts: list[str] = Field(min_length=1, max_length=50)
    replies: list[Reply] = Field(max_length=50)

    @model_validator(mode="after")
    def valid_parts(self):
        if len(set(self.parts)) != len(self.parts) or any(r.requested_pn not in self.parts for r in self.replies):
            raise ValueError("Parts must be unique and replies must belong to selected parts")
        return self


def create_app(database_path=None, extractor=None):
    load_dotenv()
    mode = os.getenv("LLM_MODE", "fixture")
    policy_mode = os.getenv("POLICY_MODE", "local")
    if mode not in {"fixture", "openai"} or policy_mode not in {"local", "mcp_agent"}:
        raise ValueError("Invalid LLM_MODE or POLICY_MODE configuration")
    if policy_mode == "mcp_agent" and mode != "openai":
        raise ValueError("mcp_agent requires LLM_MODE=openai and provider credentials")

    market_mode = os.getenv("MARKET_MODE", "disabled")
    if market_mode not in {"disabled", "mcp", "mcp_agent"}:
        raise ValueError("Invalid MARKET_MODE")
    if market_mode == "mcp_agent" and mode != "openai":
        raise ValueError("mcp_agent market mode requires live OpenAI mode")

    @asynccontextmanager
    async def lifespan(app):
        app.state.repository = Repository(database_path or os.getenv("DATABASE_PATH", "data/analyses.db"))
        yield

    app = FastAPI(title="Procurement Review Assistant", version="0.1.0", lifespan=lifespan)
    app.state.extractor = extractor or Extractor(mode)

    @app.get("/health", tags=["Operations"])
    def health():
        return {"status": "ok", "llm_mode": mode, "policy_mode": policy_mode, "market_mode": market_mode}

    @app.post("/analyses", response_model=AnalysisResponse, status_code=201,
              responses={422: {"description": "Invalid input or unsupported fixture input"},
                         502: {"description": "Provider extraction or policy retrieval failed"},
                         504: {"description": "All extraction requests timed out"}}, tags=["Analyses"])
    def create_analysis(request: AnalysisRequest):
        try:
            app.state.extractor.check_request(request)
        except ExtractionError as exc:
            raise HTTPException(422, str(exc)) from exc
        try:
            policy, trace = load_policy(policy_mode)
            result = analyze(request, app.state.extractor, policy, policy_mode, trace)
        except ExtractionError as exc:
            raise HTTPException(504 if exc.timeout else 502, str(exc)) from exc
        app.state.repository.save(result)
        return result

    @app.get("/analyses/{analysis_id}", response_model=AnalysisResponse,
             responses={404: {"description": "Analysis not found"}}, tags=["Analyses"])
    def get_analysis(analysis_id: UUID):
        result = app.state.repository.get(str(analysis_id))
        if result is None:
            raise HTTPException(404, "Analysis not found")
        return result

    @app.get("/parts/history", tags=["Aircraft part review"])
    def part_history():
        return history(app.state.repository)

    @app.get("/parts/examples", tags=["Aircraft part review"])
    def part_examples():
        return [{"requested_pn":e["history"]["pn"],"email":e["email"]} for e in demo_parts()]

    @app.post("/parts/review", tags=["Aircraft part review"])
    def part_review(request: PartReviewRequest):
        try:
            if len({e.requested_pn for e in request.examples}) != len(request.examples):
                raise ValueError('Each requested PN must appear only once in the legacy review endpoint')
            result = {"id":str(uuid4()), "created_at":datetime.now(timezone.utc).isoformat(),
                      "items":review_parts(app.state.repository, request.examples, mode, market_mode),
                      "llm_mode":mode, "market_mode":market_mode, "human_review_required":True,
                      "review_complete":False, "all_approved":False, "price_alert_percent":20}
            app.state.repository.save_part_review(result)
            return result
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    @app.get("/parts/reviews/{review_id}", tags=["Aircraft part review"])
    def get_part_review(review_id: UUID):
        result = app.state.repository.get_part_review(str(review_id))
        if result is None:
            raise HTTPException(404, "Review not found")
        return result

    @app.post("/parts/reviews/{review_id}/items/{pn}/decision", tags=["Aircraft part review"])
    def decide_part(review_id: UUID, pn: str, decision: HumanDecision):
        try:
            return app.state.repository.record_decision(str(review_id), pn, decision)
        except LookupError as exc:
            raise HTTPException(404, str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    @app.get("/parts/catalog", tags=["Review batches"])
    def catalog():
        return history(app.state.repository)

    @app.get("/review-batches", tags=["Review batches"])
    def batches():
        return app.state.repository.list_part_reviews()

    @app.post("/review-batches", tags=["Review batches"], status_code=201)
    def create_batch(request: BatchRequest):
        catalog_pns = {h['pn'] for h in history(app.state.repository)}
        if any(pn not in catalog_pns for pn in request.parts):
            raise HTTPException(422, "Unknown selected part")
        items = []
        for reply in request.replies:
            item = review_parts(app.state.repository, [EmailInput(requested_pn=reply.requested_pn, email=reply.email)], mode, market_mode)[0]
            item.update(response_id=str(uuid4()), supplier=reply.supplier, review_history=[])
            items.append(item)
        items.sort(key=lambda i: i['status'] != 'needs_attention')
        awaiting = [pn for pn in request.parts if not any(i['requested_pn'] == pn for i in items)]
        result = {'id':str(uuid4()), 'created_at':datetime.now(timezone.utc).isoformat(), 'selected_parts':request.parts,
                  'awaiting_parts':awaiting, 'items':items, 'llm_mode':mode, 'market_mode':market_mode,
                  'human_review_required':True, 'review_complete':False, 'all_approved':False, 'price_alert_percent':20}
        app.state.repository.save_part_review(result)
        return result

    @app.get("/review-batches/{batch_id}", tags=["Review batches"])
    def get_batch(batch_id: UUID):
        result = app.state.repository.get_part_review(str(batch_id))
        if result is None:
            raise HTTPException(404, "Review not found")
        return result

    @app.post("/review-batches/{batch_id}/responses/{response_id}/decision", tags=["Review batches"])
    def decide_response(batch_id: UUID, response_id: UUID, decision: HumanDecision):
        try:
            return app.state.repository.record_decision(str(batch_id), str(response_id), decision, by_response=True)
        except LookupError as exc:
            raise HTTPException(404, str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    return app


app = create_app()
