"""Unit tests for calculate_billing_total in contract_extractor.utils."""
import pytest

from contract_extractor.utils import calculate_billing_total


class TestCalculateBillingTotal:
    """Tests for the calculate_billing_total utility function."""

    def test_basic_calculation_no_cap(self):
        """Returns rate * hours when no cap is set."""
        result = calculate_billing_total(rate=100.0, hours=8.0)
        assert result == 800.0

    def test_cap_applied_when_exceeded(self):
        """Returns annual_cap when rate * hours exceeds it."""
        result = calculate_billing_total(rate=200.0, hours=10.0, annual_cap=1500.0)
        assert result == 1500.0

    def test_cap_not_triggered_when_below(self):
        """Returns rate * hours when result is below annual_cap."""
        result = calculate_billing_total(rate=50.0, hours=5.0, annual_cap=500.0)
        assert result == 250.0

    def test_cap_not_triggered_when_equal(self):
        """Returns rate * hours (== annual_cap) when result equals the cap."""
        result = calculate_billing_total(rate=100.0, hours=10.0, annual_cap=1000.0)
        assert result == 1000.0

    def test_negative_rate_raises_value_error(self):
        """Raises ValueError when rate is negative."""
        with pytest.raises(ValueError, match="rate"):
            calculate_billing_total(rate=-10.0, hours=5.0)

    def test_negative_hours_raises_value_error(self):
        """Raises ValueError when hours is negative."""
        with pytest.raises(ValueError, match="hours"):
            calculate_billing_total(rate=100.0, hours=-2.0)

    def test_zero_rate_returns_zero(self):
        """Zero rate returns 0.0."""
        result = calculate_billing_total(rate=0.0, hours=40.0)
        assert result == 0.0

    def test_zero_hours_returns_zero(self):
        """Zero hours returns 0.0."""
        result = calculate_billing_total(rate=50.0, hours=0.0)
        assert result == 0.0
