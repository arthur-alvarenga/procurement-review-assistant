from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid")


class QuoteInput(Contract):
    supplier: str = Field(min_length=1, max_length=120)
    text: str = Field(min_length=1, max_length=6000)

    @field_validator("supplier", "text")
    @classmethod
    def nonblank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Must not be blank")
        return value.strip()


class AnalysisRequest(Contract):
    item: str = Field(min_length=1, max_length=200)
    quantity: int = Field(gt=0, le=1_000_000, strict=True)
    unit: str = Field(min_length=1, max_length=40)
    max_delivery_days: int = Field(gt=0, le=3650, strict=True)
    quotes: list[QuoteInput] = Field(min_length=3, max_length=3)

    @field_validator("item", "unit")
    @classmethod
    def nonblank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Must not be blank")
        return value.strip()

    @model_validator(mode="after")
    def distinct_suppliers(self):
        if len({q.supplier.casefold() for q in self.quotes}) != 3:
            raise ValueError("Use three distinct suppliers")
        return self


ExtractedField = Literal[
    "currency", "unit", "quantity_available", "unit_price", "freight_amount",
    "additional_tax_amount", "freight_included", "taxes_included", "delivery_days",
    "payment_terms", "partial_delivery", "conditions", "issues"
]


class Evidence(Contract):
    field: ExtractedField
    excerpt: str = Field(min_length=1, max_length=1000)


class ExtractedQuote(Contract):
    # Required nullable fields ensure missing facts are represented explicitly.
    currency: str | None
    unit: str | None
    quantity_available: int | None = Field(ge=0, strict=True)
    unit_price: str | None
    freight_amount: str | None
    additional_tax_amount: str | None
    freight_included: bool | None = Field(strict=True)
    taxes_included: bool | None = Field(strict=True)
    delivery_days: int | None = Field(ge=0, strict=True)
    payment_terms: Literal["advance", "on_delivery", "net_terms", "other", "unknown"]
    partial_delivery: bool | None = Field(strict=True)
    conditions: list[str] = Field(max_length=20)
    issues: list[str] = Field(max_length=20)
    evidence: list[Evidence] = Field(max_length=50)

    @field_validator("unit_price", "freight_amount", "additional_tax_amount")
    @classmethod
    def valid_money(cls, value):
        if value is None:
            return value
        import re
        if not re.fullmatch(r"\d{1,12}(\.\d{1,4})?", value):
            raise ValueError("Use a nonnegative decimal string without currency symbols")
        return value

    @model_validator(mode="after")
    def consistent_charges(self):
        for included, amount in [
            (self.freight_included, self.freight_amount),
            (self.taxes_included, self.additional_tax_amount),
        ]:
            if included is True and amount is not None and Decimal(amount) != 0:
                raise ValueError("Included charges cannot also have an additional amount")
        return self


class Policy(Contract):
    version: str = Field(min_length=1)
    currency: Literal["BRL", "USD"]
    advance_payment_allowed: bool = Field(strict=True)
    partial_delivery_allowed: bool = Field(strict=True)


class QuoteResult(Contract):
    supplier: str
    status: Literal["eligible", "ineligible", "needs_clarification", "extraction_failed"]
    extracted: ExtractedQuote | None
    known_cost: str | None
    total_cost: str | None
    reasons: list[str]
    pending: list[str]


class AnalysisResponse(Contract):
    id: str
    created_at: str
    request: AnalysisRequest
    status: Literal["recommended", "needs_clarification", "no_eligible_quote"]
    recommended_supplier: str | None
    provisional_suppliers: list[str]
    quotes: list[QuoteResult]
    policy: Policy
    policy_source: Literal["local", "mcp_agent"]
    tool_trace: list[str]
    llm_mode: Literal["fixture", "openai"]
    model: str
    prompt_version: str
    report_markdown: str
