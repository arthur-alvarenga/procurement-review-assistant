import re


def safe(value):
    # Escape untrusted input before inserting it into generated Markdown.
    return re.sub(r"([\\`*_{}\[\]()<>#+.!|~-])", r"\\\1", str(value)).replace("\n", " ")


def render_report(result):
    lines = ["# Procurement review", "", f"Analysis ID: `{result.id}`", "",
             f"Item: {safe(result.request.item)} | Quantity: {result.request.quantity} {safe(result.request.unit)}",
             f"Maximum full delivery: {result.request.max_delivery_days} calendar days", "",
             f"Policy: {safe(result.policy.version)} | Extraction mode: {result.llm_mode}", ""]
    if result.recommended_supplier:
        lines += [f"Recommended supplier: **{safe(result.recommended_supplier)}**.",
                  "This supplier has the lowest total among eligible quotations, with delivery time used to break cost ties."]
    elif result.status == "no_eligible_quote":
        lines.append("No eligible quotation. Every supplier has at least one confirmed policy or request violation.")
    else:
        lines.append("No conclusive recommendation. Missing information, extraction failures or a persistent tie require buyer review.")
        if result.provisional_suppliers:
            lines.append("Provisional best eligible option(s): " + ", ".join(safe(s) for s in result.provisional_suppliers) + ". This is not a final selection.")
    for quote in result.quotes:
        lines += ["", f"## {safe(quote.supplier)}", f"Status: {quote.status}"]
        if quote.total_cost is not None:
            lines.append(f"Total cost: {result.policy.currency} {quote.total_cost}")
        elif quote.known_cost is not None:
            lines.append(f"Known cost only: {result.policy.currency} {quote.known_cost}; total is unknown.")
        lines.extend(f"- Violation: {safe(reason)}" for reason in quote.reasons)
        lines.extend(f"- Clarification needed: {safe(pending)}" for pending in quote.pending)
        if quote.extracted:
            lines.extend(f"- Condition: {safe(c)}" for c in quote.extracted.conditions)
            lines.append("\nEvidence:")
            lines.extend(f"- {e.field}: {safe(e.excerpt)}" for e in quote.extracted.evidence)
    lines += ["", "All decisions require buyer review. No purchase or supplier approval has been performed."]
    return "\n".join(lines)
