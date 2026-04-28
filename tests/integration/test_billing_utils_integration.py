"""Integration tests for calculate_billing_total.

These tests exercise the function through the package's public import path,
verifying that the module wiring and behaviour hold end-to-end without any
mocking.  Because calculate_billing_total is a pure utility (no HTTP layer
or database), integration here means: real package import + realistic
multi-step billing workflows.
"""
import pytest

import contract_extractor
from contract_extractor.utils import calculate_billing_total


@pytest.mark.integration
class TestBillingTotalIntegration:
    """Integration tests exercising realistic billing workflows."""

    def test_package_exposes_utils_module(self):
        """contract_extractor.utils is importable from the installed package."""
        import importlib
        mod = importlib.import_module("contract_extractor.utils")
        assert hasattr(mod, "calculate_billing_total")

    def test_monthly_billing_accumulation(self):
        """Simulate 12 months of billing, each month capped independently."""
        monthly_cap = 5000.0
        rate = 150.0
        monthly_hours = [35, 40, 42, 38, 45, 30, 50, 40, 36, 44, 38, 41]
        totals = [
            calculate_billing_total(rate=rate, hours=h, annual_cap=monthly_cap)
            for h in monthly_hours
        ]
        # June (30 h * 150 = 4500) < cap → 4500
        assert totals[5] == pytest.approx(4500.0)
        # July (50 h * 150 = 7500) > cap → 5000
        assert totals[6] == pytest.approx(5000.0)
        # all results must be ≤ cap
        assert all(t <= monthly_cap for t in totals)

    def test_no_cap_workflow(self):
        """Without a cap every month bills at full rate * hours."""
        rate = 200.0
        hours_by_month = [10.0, 20.0, 15.5]
        expected = [2000.0, 4000.0, 3100.0]
        results = [calculate_billing_total(rate=rate, hours=h) for h in hours_by_month]
        assert results == pytest.approx(expected)

    def test_zero_rate_across_various_hours(self):
        """A rate of 0 always produces 0 regardless of hours or cap."""
        for hours in [0.0, 1.0, 100.0, 999.99]:
            assert calculate_billing_total(rate=0.0, hours=hours) == 0.0
            assert calculate_billing_total(rate=0.0, hours=hours, annual_cap=500.0) == 0.0

    def test_boundary_cap_equals_computed_total(self):
        """When computed total exactly equals the cap, return the total (not cap-truncated)."""
        result = calculate_billing_total(rate=75.0, hours=8.0, annual_cap=600.0)
        assert result == pytest.approx(600.0)

    def test_raises_on_negative_rate_in_workflow(self):
        """Negative rate raises ValueError when called in a real workflow context."""
        with pytest.raises(ValueError):
            calculate_billing_total(rate=-1.0, hours=10.0)

    def test_raises_on_negative_hours_in_workflow(self):
        """Negative hours raises ValueError when called in a real workflow context."""
        with pytest.raises(ValueError):
            calculate_billing_total(rate=100.0, hours=-5.0)
