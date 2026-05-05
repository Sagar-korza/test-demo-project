"""Unit tests for BillingExtractor — LLM-based billing rule extraction."""
from __future__ import annotations

import json
from unittest.mock import MagicMock, patch

import anthropic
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
        # Contract text must appear in the messages payload — inspect directly
        messages = call_kwargs.kwargs.get("messages") or call_kwargs.args[0]
        content = messages[0]["content"]
        assert "Fund Administration" in content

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

    # ---------------------------------------------------------------
    # Cycle 1: Finding 1 — guard response.content[0].text
    # ---------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_extract_raises_value_error_on_empty_content_list(self):
        """Empty content list must raise ValueError, not IndexError (HTTP 500)."""
        extractor = BillingExtractor(api_key="test-key")
        mock_client = MagicMock()
        mock_message = MagicMock()
        mock_message.content = []  # empty — triggers IndexError in buggy code
        mock_client.messages.create.return_value = mock_message

        with patch.object(extractor, "_client", mock_client):
            with pytest.raises(ValueError, match="[Uu]nexpected"):
                await extractor.extract("c1", "contract text")

    # ---------------------------------------------------------------
    # Cycle 2: Findings 2+9 — ValidationError must become ValueError
    # ---------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_extract_raises_value_error_when_llm_json_fails_schema(self):
        """model_validate failure must raise ValueError with a descriptive 'schema validation' message.

        pydantic v2 ValidationError inherits ValueError, but we want an explicit wrapper that
        surfaces 'LLM response failed schema validation' so callers get actionable context.
        """
        extractor = BillingExtractor(api_key="test-key")
        # JSON is valid but fails ExtractionResult schema:
        # rules[] item lacks required `service` field → BillingRule validation fails
        bad_schema_json = json.dumps({
            "client_id": "c1",
            "rules": [{"in_scope": True}],  # missing required `service`
        })
        mock_client = MagicMock()
        mock_message = MagicMock()
        mock_message.content = [MagicMock(text=bad_schema_json)]
        mock_client.messages.create.return_value = mock_message

        with patch.object(extractor, "_client", mock_client):
            with pytest.raises(ValueError, match="[Ss]chema validation"):
                await extractor.extract("c1", "contract text")

    @pytest.mark.asyncio
    async def test_extract_raises_value_error_on_non_text_block(self):
        """Non-TextBlock content (e.g. ToolUseBlock without .text) must raise ValueError."""
        extractor = BillingExtractor(api_key="test-key")
        mock_client = MagicMock()
        mock_message = MagicMock()
        # A block with no `.text` attribute
        non_text = MagicMock(spec=[])  # spec=[] means no attributes at all
        mock_message.content = [non_text]
        mock_client.messages.create.return_value = mock_message

        with patch.object(extractor, "_client", mock_client):
            with pytest.raises(ValueError, match="[Uu]nexpected"):
                await extractor.extract("c1", "contract text")

    # ---------------------------------------------------------------
    # Cycle 2: Findings 15+19 — client_id always from caller
    # ---------------------------------------------------------------

    # ---------------------------------------------------------------
    # Cycle 10: Finding 26 — Anthropic SDK errors caught as ValueError
    # ---------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_extract_maps_api_error_to_value_error(self):
        """anthropic.APIError must be caught and re-raised as ValueError."""
        extractor = BillingExtractor(api_key="test-key")
        mock_client = MagicMock()
        mock_client.messages.create.side_effect = anthropic.APIConnectionError(
            request=MagicMock()
        )

        with patch.object(extractor, "_client", mock_client):
            with pytest.raises(ValueError, match="[Aa][Pp][Ii]|[Cc]onnection|[Ll][Ll][Mm]"):
                await extractor.extract("c1", "contract text")

    @pytest.mark.asyncio
    async def test_extract_maps_rate_limit_error_to_value_error(self):
        """anthropic.RateLimitError must be caught and re-raised as ValueError."""
        extractor = BillingExtractor(api_key="test-key")
        mock_client = MagicMock()
        mock_response = MagicMock()
        mock_response.status_code = 429
        mock_response.headers = {}
        mock_client.messages.create.side_effect = anthropic.RateLimitError(
            message="Rate limit exceeded",
            response=mock_response,
            body=None,
        )

        with patch.object(extractor, "_client", mock_client):
            with pytest.raises(ValueError, match="[Rr]ate.limit|[Ll][Ll][Mm]"):
                await extractor.extract("c1", "contract text")

    # ---------------------------------------------------------------
    # Cycle 3: Findings 9+23 — no asyncio.get_event_loop() in async code
    # ---------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_extract_does_not_call_get_event_loop(self):
        """extract() must not call asyncio.get_event_loop() — deprecated in Python 3.10+."""
        extractor = BillingExtractor(api_key="test-key")
        mock_client = _make_mock_anthropic_client(SIMPLE_EXPECTED_JSON)

        with patch.object(extractor, "_client", mock_client):
            with patch("asyncio.get_event_loop") as mock_get_loop:
                await extractor.extract("jtc-client-001", SIMPLE_CONTRACT)
        mock_get_loop.assert_not_called()

    # ---------------------------------------------------------------
    # Cycle 7: Finding 5 — system prompt must include scope + rate_schedules
    # ---------------------------------------------------------------

    def test_system_prompt_includes_scope_fields(self):
        """Prompt must describe scope fields: included_services, excluded_services."""
        extractor = BillingExtractor(api_key="test-key")
        prompt = extractor._build_system_prompt()
        assert "included_services" in prompt
        assert "excluded_services" in prompt

    def test_system_prompt_includes_rate_schedules(self):
        """Prompt must describe rate_schedules array for tiered pricing."""
        extractor = BillingExtractor(api_key="test-key")
        prompt = extractor._build_system_prompt()
        assert "rate_schedules" in prompt

    def test_system_prompt_includes_billing_frequency(self):
        """Prompt must describe billing_frequency and payment_terms scope fields."""
        extractor = BillingExtractor(api_key="test-key")
        prompt = extractor._build_system_prompt()
        assert "billing_frequency" in prompt
        assert "payment_terms" in prompt

    @pytest.mark.asyncio
    async def test_extract_overrides_llm_client_id_with_caller_value(self):
        """LLM-supplied client_id must be discarded; caller's value always used."""
        extractor = BillingExtractor(api_key="test-key")
        llm_response = {"client_id": "malicious-other-client", "rules": []}
        mock_client = _make_mock_anthropic_client(llm_response)

        with patch.object(extractor, "_client", mock_client):
            result = await extractor.extract("actual-client-id", "contract text")

        assert result.client_id == "actual-client-id"

    @pytest.mark.asyncio
    async def test_extract_uses_caller_client_id_when_llm_omits_it(self):
        """When LLM omits client_id entirely, caller's client_id is used."""
        extractor = BillingExtractor(api_key="test-key")
        llm_response = {"rules": []}  # no client_id key at all
        mock_client = _make_mock_anthropic_client(llm_response)

        with patch.object(extractor, "_client", mock_client):
            result = await extractor.extract("expected-client", "contract text")

        assert result.client_id == "expected-client"
