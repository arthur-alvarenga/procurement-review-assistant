from decimal import Decimal, ROUND_HALF_UP

from procurement.schemas import AnalysisRequest, ExtractedQuote, Policy, QuoteResult


def money(value: Decimal) -> str:
    return str(value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def compare_quote(request: AnalysisRequest, supplier: str, q: ExtractedQuote, policy: Policy) -> QuoteResult:
    reasons, pending = [], []
    if q.currency is None:
        pending.append("Currency is unknown.")
    elif q.currency.upper() != policy.currency:
        reasons.append(f"Currency does not match {policy.currency}; conversion is not supported.")
    if q.unit is None:
        pending.append("Unit is unknown.")
    elif q.unit.strip().casefold() != request.unit.strip().casefold():
        reasons.append("Unit does not match the requested unit.")
    if q.quantity_available is None:
        pending.append("Available quantity is unknown.")
    elif q.quantity_available < request.quantity:
        reasons.append("Available quantity does not cover the full request.")
    if q.delivery_days is None:
        pending.append("Full delivery time in calendar days is unknown.")
    elif q.delivery_days > request.max_delivery_days:
        reasons.append("Full delivery exceeds the requested deadline.")
    if q.payment_terms == "advance" and not policy.advance_payment_allowed:
        reasons.append("Advance payment is prohibited by the demo policy.")
    elif q.payment_terms in {"unknown", "other"}:
        pending.append("Payment terms require clarification.")
    if q.partial_delivery is True and not policy.partial_delivery_allowed:
        reasons.append("Partial delivery is prohibited by the demo policy.")
    elif q.partial_delivery is None:
        pending.append("Whether delivery is complete or partial is unknown.")
    pending.extend(q.issues)
    known = Decimal(q.unit_price) * request.quantity if q.unit_price is not None else None
    complete_cost = known is not None
    if known is None:
        pending.append("Unit price is unknown.")
    for label, included, amount in [
        ("Freight", q.freight_included, q.freight_amount),
        ("Taxes", q.taxes_included, q.additional_tax_amount),
    ]:
        if included is True:
            continue
        if included is False and amount is not None:
            if known is not None:
                known += Decimal(amount)
        else:
            complete_cost = False
            pending.append(f"{label} inclusion or additional amount is unknown.")
    # Monetary values from incompatible units/currencies must not be compared as policy-currency totals.
    compatible = q.currency is not None and q.currency.upper() == policy.currency and q.unit is not None and q.unit.casefold().strip() == request.unit.casefold().strip()
    return QuoteResult(
        supplier=supplier,
        status="ineligible" if reasons else "needs_clarification" if pending else "eligible",
        extracted=q,
        known_cost=money(known) if known is not None and compatible else None,
        total_cost=money(known) if complete_cost and compatible else None,
        reasons=reasons, pending=pending,
    )


def select_recommendation(results: list[QuoteResult]):
    eligible = [q for q in results if q.status == "eligible"]
    best = []
    if eligible:
        best_key = min((Decimal(q.total_cost), q.extracted.delivery_days) for q in eligible)
        best = [q.supplier for q in eligible if (Decimal(q.total_cost), q.extracted.delivery_days) == best_key]
    if any(q.status in {"needs_clarification", "extraction_failed"} for q in results):
        return "needs_clarification", None, best
    if not eligible:
        return "no_eligible_quote", None, []
    if len(best) != 1:
        return "needs_clarification", None, best
    return "recommended", best[0], []
