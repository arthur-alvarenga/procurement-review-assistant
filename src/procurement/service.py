from datetime import datetime, timezone
from uuid import uuid4

from procurement.comparison import compare_quote, select_recommendation
from procurement.extraction import PROMPT_VERSION
from procurement.llm import ExtractionError
from procurement.report import render_report
from procurement.schemas import AnalysisResponse, QuoteResult


def analyze(request, extractor, policy, policy_mode, trace):
    extractor.check_request(request)
    results, failures = [], []
    for quote in request.quotes:
        try:
            extracted = extractor.extract(request, quote)
            results.append(compare_quote(request, quote.supplier, extracted, policy))
        except ExtractionError as exc:
            failures.append(exc)
            results.append(QuoteResult(supplier=quote.supplier, status="extraction_failed", extracted=None,
                                       known_cost=None, total_cost=None, reasons=[], pending=[str(exc)]))
    if len(failures) == len(request.quotes):
        raise ExtractionError("Extraction failed for all quotations. Check provider configuration or revise the input.", timeout=all(e.timeout for e in failures))
    status, supplier, provisional = select_recommendation(results)
    result = AnalysisResponse(
        id=str(uuid4()), created_at=datetime.now(timezone.utc).isoformat(), request=request,
        status=status, recommended_supplier=supplier, provisional_suppliers=provisional, quotes=results,
        policy=policy, policy_source="local" if policy_mode == "local" else "mcp_agent", tool_trace=trace,
        llm_mode=extractor.mode, model=extractor.model, prompt_version=PROMPT_VERSION, report_markdown="",
    )
    result.report_markdown = render_report(result)
    return result
