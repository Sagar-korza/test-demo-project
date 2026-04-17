"""Unit tests for the LLM-based contract extractor."""
import json
import pytest
from unittest.mock import MagicMock, patch

from contract_extractor.extractor import Extractor
from contract_extractor.models import BillingRule, ExtractionResult


SIMPLE_HOURLY_CONTRACT = (
    "Fund Administration services shall be billed at $250 per hour."
)

FULL_CONTRACT = (
    "Fund Administration services shall be billed at $250 per hour, "
    "capped at $50,000 per annum. "
    "Tax advisory services are out of scope and shall be billed separately "
    "at $400 per hour upon written client approval."
)

TIERED_CONTRACT = (
    "Compliance services: first 100 hours at $200/hr, thereafter $250/hr."
)

FIXED_FEE_CONTRACT = (
    "A quarterly fixed fee of $15,000 applies to all fund accounting services."
)

EXCLUSION_CONTRACT = (
    "Litigation support is expressly excluded from this engagement."
)


def _make_tool_response(rules: list[dict]) -> MagicMock:
    """Build a mock Anthropic response that looks like a tool_use block."""
    tool_block = MagicMock()
    tool_block.type = "tool_use"
    tool_block.input = {"rules": rules}

    response = MagicMock()
    response.content = [tool_block]
    response.stop_reason = "tool_use"
    return response


class TestExtractor:
    def test_extractor_constructs_with_api_key(self):
        extractor = Extractor(api_key="sk-test-key")
        assert extractor is not None

    def test_extractor_uses_env_var_by_default(self, monkeypatch):
        monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-key")
        extractor = Extractor()
        assert extractor is not None

    def test_extractor_raises_if_no_api_key(self, monkeypatch):
        monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
        with pytest.raises(ValueError, match="API key"):
            Extractor()

    @pytest.mark.asyncio
    async def test_extract_simple_hourly_rate(self):
        extractor = Extractor(api_key="sk-test-key")

        mock_response = _make_tool_response([
            {
                "service": "Fund Administration",
                "rate": 250.00,
                "rate_unit": "hourly",
                "rate_type": "hourly",
                "annual_cap": None,
                "monthly_cap": None,
                "hour_cap": None,
                "in_scope": True,
                "excluded": False,
                "trigger": None,
            }
        ])

        with patch.object(extractor._client.messages, "create", return_value=mock_response):
            result = await extractor.extract("client-001", SIMPLE_HOURLY_CONTRACT)

        assert isinstance(result, ExtractionResult)
        assert result.client_id == "client-001"
        assert len(result.rules) == 1
        rule = result.rules[0]
        assert rule.service == "Fund Administration"
        assert rule.rate == 250.00
        assert rule.rate_unit == "hourly"
        assert rule.in_scope is True

    @pytest.mark.asyncio
    async def test_extract_with_annual_cap(self):
        extractor = Extractor(api_key="sk-test-key")

        mock_response = _make_tool_response([
            {
                "service": "Fund Administration",
                "rate": 250.00,
                "rate_unit": "hourly",
                "rate_type": "hourly",
                "annual_cap": 50000.00,
                "monthly_cap": None,
                "hour_cap": None,
                "in_scope": True,
                "excluded": False,
                "trigger": None,
            }
        ])

        with patch.object(extractor._client.messages, "create", return_value=mock_response):
            result = await extractor.extract("client-001", FULL_CONTRACT)

        assert result.rules[0].annual_cap == 50000.00

    @pytest.mark.asyncio
    async def test_extract_out_of_scope_with_trigger(self):
        extractor = Extractor(api_key="sk-test-key")

        mock_response = _make_tool_response([
            {
                "service": "Tax Advisory",
                "rate": 400.00,
                "rate_unit": "hourly",
                "rate_type": "hourly",
                "annual_cap": None,
                "monthly_cap": None,
                "hour_cap": None,
                "in_scope": False,
                "excluded": False,
                "trigger": "written client approval required",
            }
        ])

        with patch.object(extractor._client.messages, "create", return_value=mock_response):
            result = await extractor.extract("client-001", FULL_CONTRACT)

        rule = result.rules[0]
        assert rule.in_scope is False
        assert rule.trigger == "written client approval required"

    @pytest.mark.asyncio
    async def test_extract_exclusion(self):
        extractor = Extractor(api_key="sk-test-key")

        mock_response = _make_tool_response([
            {
                "service": "Litigation Support",
                "rate": None,
                "rate_unit": None,
                "rate_type": None,
                "annual_cap": None,
                "monthly_cap": None,
                "hour_cap": None,
                "in_scope": False,
                "excluded": True,
                "trigger": None,
            }
        ])

        with patch.object(extractor._client.messages, "create", return_value=mock_response):
            result = await extractor.extract("client-001", EXCLUSION_CONTRACT)

        rule = result.rules[0]
        assert rule.service == "Litigation Support"
        assert rule.excluded is True
        assert rule.in_scope is False

    @pytest.mark.asyncio
    async def test_extract_fixed_fee(self):
        extractor = Extractor(api_key="sk-test-key")

        mock_response = _make_tool_response([
            {
                "service": "Fund Accounting",
                "rate": 15000.00,
                "rate_unit": "quarterly",
                "rate_type": "fixed",
                "annual_cap": None,
                "monthly_cap": None,
                "hour_cap": None,
                "in_scope": True,
                "excluded": False,
                "trigger": None,
            }
        ])

        with patch.object(extractor._client.messages, "create", return_value=mock_response):
            result = await extractor.extract("client-001", FIXED_FEE_CONTRACT)

        rule = result.rules[0]
        assert rule.rate == 15000.00
        assert rule.rate_unit == "quarterly"
        assert rule.rate_type == "fixed"

    @pytest.mark.asyncio
    async def test_extract_returns_low_confidence_when_no_rules_found(self):
        """When LLM returns empty rules list, result is flagged low_confidence."""
        extractor = Extractor(api_key="sk-test-key")

        mock_response = _make_tool_response([])

        with patch.object(extractor._client.messages, "create", return_value=mock_response):
            result = await extractor.extract("client-001", "Garbled text #$@!")

        assert result.low_confidence is True
        assert result.rules == []

    @pytest.mark.asyncio
    async def test_extract_graceful_on_malformed_llm_response(self):
        """When stop_reason is not tool_use, returns empty low-confidence result."""
        extractor = Extractor(api_key="sk-test-key")

        mock_response = MagicMock()
        mock_response.content = []
        mock_response.stop_reason = "end_turn"

        with patch.object(extractor._client.messages, "create", return_value=mock_response):
            result = await extractor.extract("client-001", "Some contract")

        assert result.low_confidence is True
        assert result.confidence_notes is not None
        assert result.rules == []

    @pytest.mark.asyncio
    async def test_extract_sends_contract_text_to_llm(self):
        """Verifies the contract content is included in the LLM prompt."""
        extractor = Extractor(api_key="sk-test-key")

        mock_response = _make_tool_response([])
        create_mock = MagicMock(return_value=mock_response)

        with patch.object(extractor._client.messages, "create", create_mock):
            await extractor.extract("client-001", SIMPLE_HOURLY_CONTRACT)

        call_kwargs = create_mock.call_args
        messages = call_kwargs[1]["messages"] if call_kwargs[1] else call_kwargs[0][1]
        user_content = next(
            m["content"] for m in messages if m["role"] == "user"
        )
        assert SIMPLE_HOURLY_CONTRACT in user_content
