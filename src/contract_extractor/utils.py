"""Utility functions for contract_extractor."""


def calculate_billing_total(
    rate: float,
    hours: float,
    annual_cap: float | None = None,
) -> float:
    """Return billable amount: rate * hours, capped at annual_cap if set."""
    if rate < 0:
        raise ValueError("rate must be non-negative")
    if hours < 0:
        raise ValueError("hours must be non-negative")
    total = rate * hours
    if annual_cap is not None and total > annual_cap:
        return annual_cap
    return total
