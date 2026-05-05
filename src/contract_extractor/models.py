"""Pydantic v2 models for billing rule extraction."""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

RateUnit = Literal["hourly", "monthly", "quarterly", "annual", "fixed"] | None
FeeType = Literal["fixed", "variable", "tiered"] | None


class BillingRule(BaseModel):
    service: str
    rate: float | None = None
    rate_unit: RateUnit = None
    fee_type: FeeType = None
    annual_cap: float | None = None
    monthly_cap: float | None = None
    hour_cap: float | None = None
    in_scope: bool = True
    excluded: bool = False
    trigger: str | None = None    # out-of-scope activation condition
    low_confidence: bool = False
    confidence_note: str | None = None


class RateSchedule(BaseModel):
    service: str
    flat_rate: float | None = None
    rate_unit: str | None = None
    tiers: list[dict[str, Any]] = Field(default_factory=list)


class ScopeDefinition(BaseModel):
    included_services: list[str] = Field(default_factory=list)
    excluded_services: list[str] = Field(default_factory=list)
    out_of_scope_triggers: list[str] = Field(default_factory=list)
    billing_frequency: str | None = None
    payment_terms: str | None = None


class ExtractionResult(BaseModel):
    client_id: str
    rules: list[BillingRule] = Field(default_factory=list)
    scope: ScopeDefinition | None = None
    rate_schedules: list[RateSchedule] = Field(default_factory=list)
