"""Unit tests for Pydantic billing rule models."""
import pytest
from pydantic import ValidationError

from contract_extractor.models import (
    BillingRule,
    ExtractionResult,
    RateSchedule,
    ScopeDefinition,
)


class TestBillingRule:
    def test_billing_rule_simple_hourly(self):
        rule = BillingRule(
            service="Fund Administration",
            rate=250.00,
            rate_unit="hourly",
            in_scope=True,
        )
        assert rule.service == "Fund Administration"
        assert rule.rate == 250.00
        assert rule.rate_unit == "hourly"
        assert rule.in_scope is True
        assert rule.annual_cap is None
        assert rule.trigger is None
        assert rule.excluded is False

    def test_billing_rule_out_of_scope_with_trigger(self):
        rule = BillingRule(
            service="Tax Advisory",
            rate=400.00,
            rate_unit="hourly",
            in_scope=False,
            trigger="written client approval required",
        )
        assert rule.in_scope is False
        assert rule.trigger == "written client approval required"

    def test_billing_rule_with_annual_cap(self):
        rule = BillingRule(
            service="Fund Administration",
            rate=250.00,
            rate_unit="hourly",
            in_scope=True,
            annual_cap=50000.00,
        )
        assert rule.annual_cap == 50000.00

    def test_billing_rule_excluded(self):
        rule = BillingRule(
            service="Litigation Support",
            rate=None,
            rate_unit=None,
            in_scope=False,
            excluded=True,
        )
        assert rule.excluded is True
        assert rule.rate is None

    def test_billing_rule_fixed_fee(self):
        rule = BillingRule(
            service="Quarterly Administration",
            rate=15000.00,
            rate_unit="quarterly",
            rate_type="fixed",
            in_scope=True,
        )
        assert rule.rate_type == "fixed"
        assert rule.rate_unit == "quarterly"

    def test_billing_rule_requires_service(self):
        with pytest.raises(ValidationError):
            BillingRule(rate=250.00, rate_unit="hourly", in_scope=True)

    def test_billing_rule_requires_in_scope(self):
        with pytest.raises(ValidationError):
            BillingRule(service="Fund Admin", rate=250.00, rate_unit="hourly")


class TestRateSchedule:
    def test_rate_schedule_simple(self):
        schedule = RateSchedule(
            service="Fund Administration",
            tiers=[
                {"rate": 200.00, "up_to_hours": 100},
                {"rate": 250.00, "up_to_hours": None},
            ],
        )
        assert len(schedule.tiers) == 2
        assert schedule.tiers[0]["rate"] == 200.00
        assert schedule.tiers[1]["up_to_hours"] is None

    def test_rate_schedule_requires_service(self):
        with pytest.raises(ValidationError):
            RateSchedule(tiers=[])


class TestScopeDefinition:
    def test_scope_definition(self):
        scope = ScopeDefinition(
            in_scope_services=["Fund Administration", "Compliance"],
            out_of_scope_services=["Tax Advisory"],
            excluded_services=["Litigation Support"],
        )
        assert "Fund Administration" in scope.in_scope_services
        assert "Tax Advisory" in scope.out_of_scope_services
        assert "Litigation Support" in scope.excluded_services

    def test_scope_definition_defaults_to_empty_lists(self):
        scope = ScopeDefinition()
        assert scope.in_scope_services == []
        assert scope.out_of_scope_services == []
        assert scope.excluded_services == []


class TestExtractionResult:
    def test_extraction_result_structure(self):
        result = ExtractionResult(
            client_id="jtc-client-001",
            rules=[
                BillingRule(
                    service="Fund Administration",
                    rate=250.00,
                    rate_unit="hourly",
                    annual_cap=50000.00,
                    in_scope=True,
                ),
                BillingRule(
                    service="Tax Advisory",
                    rate=400.00,
                    rate_unit="hourly",
                    in_scope=False,
                    trigger="written client approval required",
                ),
            ],
        )
        assert result.client_id == "jtc-client-001"
        assert len(result.rules) == 2
        assert result.low_confidence is False
        assert result.confidence_notes is None

    def test_extraction_result_low_confidence(self):
        result = ExtractionResult(
            client_id="client-002",
            rules=[],
            low_confidence=True,
            confidence_notes="Contract language was ambiguous or malformed",
        )
        assert result.low_confidence is True
        assert "ambiguous" in result.confidence_notes

    def test_extraction_result_serialises_to_dict(self):
        rule = BillingRule(
            service="Fund Administration",
            rate=250.00,
            rate_unit="hourly",
            in_scope=True,
        )
        result = ExtractionResult(client_id="c1", rules=[rule])
        data = result.model_dump()
        assert data["client_id"] == "c1"
        assert isinstance(data["rules"], list)
        assert data["rules"][0]["service"] == "Fund Administration"

    def test_extraction_result_requires_client_id(self):
        with pytest.raises(ValidationError):
            ExtractionResult(rules=[])
