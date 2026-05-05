"""Unit tests for Pydantic models — type validation and schema enforcement."""
from __future__ import annotations

import pytest
from pydantic import ValidationError

from contract_extractor.models import BillingRule, ExtractionResult, RateSchedule, ScopeDefinition


class TestBillingRuleLiteralTypes:
    # ---------------------------------------------------------------
    # Cycle 6: Finding 12 — Literal types for rate_unit and fee_type
    # ---------------------------------------------------------------

    def test_billing_rule_accepts_valid_rate_unit(self):
        """Valid rate_unit values must be accepted."""
        for unit in ("hourly", "monthly", "quarterly", "annual", "fixed"):
            rule = BillingRule(service="Test", rate_unit=unit)
            assert rule.rate_unit == unit

    def test_billing_rule_accepts_none_rate_unit(self):
        """rate_unit=None must be accepted."""
        rule = BillingRule(service="Test", rate_unit=None)
        assert rule.rate_unit is None

    def test_billing_rule_rejects_invalid_rate_unit(self):
        """Invalid rate_unit values (not in the allowed set) must fail validation."""
        with pytest.raises(ValidationError):
            BillingRule(service="Test", rate_unit="weekly")

    def test_billing_rule_accepts_valid_fee_type(self):
        """Valid fee_type values must be accepted."""
        for ft in ("fixed", "variable", "tiered"):
            rule = BillingRule(service="Test", fee_type=ft)
            assert rule.fee_type == ft

    def test_billing_rule_accepts_none_fee_type(self):
        """fee_type=None must be accepted."""
        rule = BillingRule(service="Test", fee_type=None)
        assert rule.fee_type is None

    def test_billing_rule_rejects_invalid_fee_type(self):
        """Invalid fee_type values must fail validation."""
        with pytest.raises(ValidationError):
            BillingRule(service="Test", fee_type="percentage")


class TestExtractionResultModel:
    def test_extraction_result_defaults(self):
        """ExtractionResult should have sane defaults."""
        result = ExtractionResult(client_id="c1")
        assert result.client_id == "c1"
        assert result.rules == []
        assert result.scope is None
        assert result.rate_schedules == []
