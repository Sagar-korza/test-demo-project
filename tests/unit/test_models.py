"""Unit tests for Pydantic billing rule models."""
from __future__ import annotations

import pytest
from pydantic import ValidationError

from contract_extractor.models import (
    BillingRule,
    ExtractionResult,
    RateSchedule,
    ScopeDefinition,
)


class TestBillingRule:
    def test_simple_hourly_rule(self):
        rule = BillingRule(
            service="Fund Administration",
            rate=250.0,
            rate_unit="hourly",
            in_scope=True,
        )
        assert rule.service == "Fund Administration"
        assert rule.rate == 250.0
        assert rule.rate_unit == "hourly"
        assert rule.in_scope is True
        assert rule.annual_cap is None
        assert rule.trigger is None

    def test_rule_with_annual_cap(self):
        rule = BillingRule(
            service="Fund Administration",
            rate=250.0,
            rate_unit="hourly",
            in_scope=True,
            annual_cap=50000.0,
        )
        assert rule.annual_cap == 50000.0

    def test_out_of_scope_rule_with_trigger(self):
        rule = BillingRule(
            service="Tax Advisory",
            rate=400.0,
            rate_unit="hourly",
            in_scope=False,
            trigger="written client approval required",
        )
        assert rule.in_scope is False
        assert rule.trigger == "written client approval required"

    def test_excluded_rule(self):
        rule = BillingRule(
            service="Litigation Support",
            rate=None,
            rate_unit=None,
            in_scope=False,
            excluded=True,
        )
        assert rule.excluded is True
        assert rule.rate is None

    def test_fixed_fee_rule(self):
        rule = BillingRule(
            service="Quarterly Reporting",
            rate=15000.0,
            rate_unit="quarterly",
            fee_type="fixed",
            in_scope=True,
        )
        assert rule.fee_type == "fixed"
        assert rule.rate_unit == "quarterly"

    def test_low_confidence_flag(self):
        rule = BillingRule(
            service="Unknown Service",
            rate=None,
            rate_unit=None,
            in_scope=True,
            low_confidence=True,
            confidence_note="Ambiguous contract language",
        )
        assert rule.low_confidence is True
        assert rule.confidence_note == "Ambiguous contract language"

    def test_required_service_field(self):
        with pytest.raises(ValidationError):
            BillingRule(rate=100.0, rate_unit="hourly", in_scope=True)


class TestRateSchedule:
    def test_tiered_rate_schedule(self):
        schedule = RateSchedule(
            service="Fund Administration",
            tiers=[
                {"threshold_hours": 100, "rate": 200.0},
                {"threshold_hours": None, "rate": 250.0},
            ],
        )
        assert len(schedule.tiers) == 2
        assert schedule.tiers[0]["rate"] == 200.0

    def test_flat_rate_schedule(self):
        schedule = RateSchedule(
            service="Tax Advisory",
            flat_rate=400.0,
            rate_unit="hourly",
        )
        assert schedule.flat_rate == 400.0
        assert schedule.rate_unit == "hourly"


class TestScopeDefinition:
    def test_scope_with_included_services(self):
        scope = ScopeDefinition(
            included_services=["Fund Administration", "Compliance Reporting"],
            excluded_services=["Litigation Support"],
        )
        assert "Fund Administration" in scope.included_services
        assert "Litigation Support" in scope.excluded_services

    def test_empty_scope(self):
        scope = ScopeDefinition()
        assert scope.included_services == []
        assert scope.excluded_services == []


class TestExtractionResult:
    def test_full_extraction_result(self):
        rules = [
            BillingRule(
                service="Fund Administration",
                rate=250.0,
                rate_unit="hourly",
                in_scope=True,
                annual_cap=50000.0,
            ),
            BillingRule(
                service="Tax Advisory",
                rate=400.0,
                rate_unit="hourly",
                in_scope=False,
                trigger="written client approval required",
            ),
        ]
        result = ExtractionResult(client_id="jtc-client-001", rules=rules)
        assert result.client_id == "jtc-client-001"
        assert len(result.rules) == 2

    def test_extraction_result_requires_client_id(self):
        with pytest.raises(ValidationError):
            ExtractionResult(rules=[])

    def test_extraction_result_serialises_to_json(self):
        result = ExtractionResult(
            client_id="test-client",
            rules=[
                BillingRule(
                    service="Fund Administration",
                    rate=250.0,
                    rate_unit="hourly",
                    in_scope=True,
                )
            ],
        )
        data = result.model_dump()
        assert data["client_id"] == "test-client"
        assert data["rules"][0]["service"] == "Fund Administration"
