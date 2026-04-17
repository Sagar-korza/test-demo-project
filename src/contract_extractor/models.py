"""Pydantic v2 models for billing rule extraction."""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class BillingRule(BaseModel):
    """A single extracted billing rule for a service."""

    service: str
    rate: float | None = None
    rate_unit: str | None = None  # "hourly", "quarterly", "monthly", "annual", "fixed"
    rate_type: str | None = None  # "hourly", "fixed", "tiered"
    annual_cap: float | None = None
    monthly_cap: float | None = None
    hour_cap: float | None = None
    in_scope: bool
    excluded: bool = False
    trigger: str | None = None  # condition for out-of-scope billing


class RateSchedule(BaseModel):
    """Tiered rate schedule for a service."""

    service: str
    tiers: list[dict[str, Any]] = Field(default_factory=list)


class ScopeDefinition(BaseModel):
    """Overall scope of services in a contract."""

    in_scope_services: list[str] = Field(default_factory=list)
    out_of_scope_services: list[str] = Field(default_factory=list)
    excluded_services: list[str] = Field(default_factory=list)


class ExtractionResult(BaseModel):
    """Complete extraction result for a client contract."""

    client_id: str
    rules: list[BillingRule] = Field(default_factory=list)
    rate_schedules: list[RateSchedule] = Field(default_factory=list)
    scope: ScopeDefinition | None = None
    low_confidence: bool = False
    confidence_notes: str | None = None
