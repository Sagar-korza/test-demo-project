"""Unit tests for BillingExtractor — LLM-based billing rule extraction."""
from __future__ import annotations

import json
from unittest.mock import MagicMock, patch

import pytest

from contract_extractor.extractor import BillingExtractor
from contract_extractor.models import BillingRule, ExtractionResult


SIMPLE_CONTRACT = (
    "Fund Administration services shall be billed at $250 per hour, "
    "capped at $50,000 per annum. Tax advisory services are out of scope "
    "and shall be billed separately at $400 per hour upon written client approval."
)

SIMPLE_EXPECTED_JSON = {
    "client_id": "jtc-client-001",
    "rules": [
        {
            "service": "Fund Administration",
            "rate": 250.0,
            "rate_unit": "hourly",
            "annual_cap": 50000.0,
            "in_scope": True,
            "excluded": False,
            "fee_type": None,
            "monthly_cap": None,
            "hour_cap": None,
            "trigger": None,
            "low_confidence": False,
            "confidence_note": None,
        },
        {
            "service": "Tax Advisory",
            "rate": 400.0,
            "rate_unit": "hourly",
            "annual_cap": None,
            "in_scope": False,
            "excluded": False,
            "fee_type": None,
            "monthly_cap": None,
            "hour_cap": None,
            "trigger": "written client approval required",
            "low_confidence": False,
            "confidence_note": None,
        },
    ],
}


def _make_mock_anthropic_client(response_json: dict) -> MagicMock:
    """Create a mock Anthropic client that returns the given JSON as text."""
    mock_client = MagicMock()
    mock_message = MagicMock()
    mock_message.content = [MagicMock(text=json.dumps(response_json))]
    mock_client.messages.create.return_value = mock_message
    return mock_client


class TestBillingExtractor:
    def test_init_with_api_key(self):
        extractor = BillingExtractor(api_key="test-key")
        assert extractor.api_key == "test-key"

    def test_init_with_model(self):
        extractor = BillingExtractor(api_key="test-key", model="claude-opus-4-6")
        assert extractor.model == "claude-opus-4-6"

    def test_default_model_is_sonnet(self):
        extractor = BillingExtractor(api_key="test-key")
        assert "sonnet" in extractor.model or "claude" in extractor.model

    @pytest.mark.asyncio
    async def test_extract_returns_extraction_result(self):
        extractor = BillingExtractor(api_key="test-key")
        mock_client = _make_mock_anthropic_client(SIMPLE_EXPECTED_JSON)

        with patch.object(extractor, "_client", mock_client):
            result = await extractor.extract(
                client_id="jtc-client-001",
                contract_text=SIMPLE_CONTRACT,
            )

        assert isinstance(result, ExtractionResult)
        assert result.client_id == "jtc-client-001"

    @pytest.mark.asyncio
    async def test_extract_simple_hourly_rate(self):
        extractor = BillingExtractor(api_key="test-key")
        mock_client = _make_mock_anthropic_client(SIMPLE_EXPECTED_JSON)

        with patch.object(extractor, "_client", mock_client):
            result = await extractor.extract(
                client_id="jtc-client-001",
                contract_text=SIMPLE_CONTRACT,
            )

        fund_admin = next(r for r in result.rules if r.service == "Fund Administration")
        assert fund_admin.rate == 250.0
        assert fund_admin.rate_unit == "hourly"
        assert fund_admin.in_scope is True

    @pytest.mark.asyncio
    async def test_extract_fee_cap(self):
        extractor = BillingExtractor(api_key="test-key")
        mock_client = _make_mock_anthropic_client(SIMPLE_EXPECTED_JSON)

        with patch.object(extractor, "_client", mock_client):
            result = await extractor.extract(
                client_id="jtc-client-001",
                contract_text=SIMPLE_CONTRACT,
            )

        fund_admin = next(r for r in result.rules if r.service == "Fund Administration")
        assert fund_admin.annual_cap == 50000.0

    @pytest.mark.asyncio
    async def test_extract_out_of_scope_trigger(self):
        extractor = BillingExtractor(api_key="test-key")
        mock_client = _make_mock_anthropic_client(SIMPLE_EXPECTED_JSON)

        with patch.object(extractor, "_client", mock_client):
            result = await extractor.extract(
                client_id="jtc-client-001",
                contract_text=SIMPLE_CONTRACT,
            )

        tax = next(r for r in result.rules if r.service == "Tax Advisory")
        assert tax.in_scope is False
        assert tax.trigger is not None

    @pytest.mark.asyncio
    async def test_extract_calls_claude_with_contract_text(self):
        extractor = BillingExtractor(api_key="test-key")
        mock_client = _make_mock_anthropic_client(SIMPLE_EXPECTED_JSON)

        with patch.object(extractor, "_client", mock_client):
            await extractor.extract(
                client_id="jtc-client-001",
                contract_text=SIMPLE_CONTRACT,
            )

        mock_client.messages.create.assert_called_once()
        call_kwargs = mock_client.messages.create.call_args
        # Contract text must appear somewhere in the messages payload
        messages_str = str(call_kwargs)
        assert "Fund Administration" in messages_str

    @pytest.mark.asyncio
    async def test_extract_handles_malformed_json_gracefully(self):
        """When the LLM returns unparseable JSON, raise a ValueError."""
        extractor = BillingExtractor(api_key="test-key")
        mock_client = MagicMock()
        mock_message = MagicMock()
        mock_message.content = [MagicMock(text="not valid json {{")]
        mock_client.messages.create.return_value = mock_message

        with patch.object(extractor, "_client", mock_client):
            with pytest.raises(ValueError, match="[Ff]ailed to parse"):
                await extractor.extract(
                    client_id="jtc-client-001",
                    contract_text=SIMPLE_CONTRACT,
                )

    @pytest.mark.asyncio
    async def test_extract_builds_system_prompt(self):
        """_build_prompt should include key extraction instructions."""
        extractor = BillingExtractor(api_key="test-key")
        prompt = extractor._build_system_prompt()
        assert "billing" in prompt.lower() or "extract" in prompt.lower()

    def test_extractor_prompt_mentions_json(self):
        extractor = BillingExtractor(api_key="test-key")
        prompt = extractor._build_system_prompt()
        assert "json" in prompt.lower() or "JSON" in prompt
