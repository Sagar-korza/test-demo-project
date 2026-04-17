"""
Integration tests for POST /extract/{client_id}.

These tests use the real FastAPI app with real dependency injection wiring.
External dependencies are mocked only at the lowest SDK boundary:
  - Azure BlobServiceClient (no Azurite required)
  - Anthropic messages.create (no live API key required)

This ensures the routing, DI graph, Pydantic serialisation, and HTTP
response codes are all exercised together, not in isolation.
"""
from __future__ import annotations

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from fastapi.testclient import TestClient

from contract_extractor.api import app


# ---------------------------------------------------------------------------
# Shared fixture: a minimal valid Anthropic tool_use response
# ---------------------------------------------------------------------------

def _anthropic_tool_response(rules: list[dict]) -> MagicMock:
    tool_block = MagicMock()
    tool_block.type = "tool_use"
    tool_block.input = {"rules": rules}

    response = MagicMock()
    response.content = [tool_block]
    response.stop_reason = "tool_use"
    return response


FUND_ADMIN_RULE = {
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

TAX_ADVISORY_RULE = {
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


CONTRACT_TEXT = (
    "Fund Administration services shall be billed at $250 per hour, "
    "capped at $50,000 per annum. "
    "Tax advisory services are out of scope and shall be billed separately "
    "at $400 per hour upon written client approval."
)


# ---------------------------------------------------------------------------
# Integration: full happy path
# ---------------------------------------------------------------------------

class TestExtractIntegration:
    """
    Real FastAPI routing + real DI + real Pydantic serialisation.
    Only the Azure SDK and Anthropic SDK are mocked at their call sites.
    """

    def _setup_azure_mock(self, contract_text: str, filenames: list[str] | None = None):
        """Patch BlobServiceClient at the SDK level."""
        if filenames is None:
            filenames = ["contract.md"]

        # Mock the container client
        mock_blob_props = [MagicMock() for _ in filenames]
        for i, fn in enumerate(filenames):
            mock_blob_props[i].name = f"contracts/client-001/{fn}"

        mock_container = MagicMock()
        mock_container.list_blobs.return_value = mock_blob_props

        mock_download = MagicMock()
        mock_download.readall.return_value = contract_text.encode("utf-8")
        mock_blob_client = MagicMock()
        mock_blob_client.download_blob.return_value = mock_download
        mock_container.get_blob_client.return_value = mock_blob_client

        mock_service = MagicMock()
        mock_service.get_container_client.return_value = mock_container

        return mock_service

    def test_full_extraction_flow_returns_structured_rules(self, monkeypatch):
        """
        Full pipeline: HTTP → FastAPI → StorageService → BlobSDK (mock)
                                      → Extractor → AnthropicSDK (mock)
                                      → ExtractionResult → JSON response
        """
        monkeypatch.setenv("AZURE_STORAGE_CONNECTION_STRING", "UseDevelopmentStorage=true")
        monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-integration")

        mock_service = self._setup_azure_mock(CONTRACT_TEXT)
        anthropic_response = _anthropic_tool_response([FUND_ADMIN_RULE, TAX_ADVISORY_RULE])

        with patch(
            "azure.storage.blob.BlobServiceClient.from_connection_string",
            return_value=mock_service,
        ), patch(
            "anthropic.Anthropic.messages",
            new_callable=lambda: type(
                "Messages", (), {"create": MagicMock(return_value=anthropic_response)}
            ),
        ):
            with TestClient(app) as client:
                response = client.post("/extract/client-001")

        assert response.status_code == 200
        data = response.json()
        assert data["client_id"] == "client-001"
        assert len(data["rules"]) == 2

        fund_rule = next(r for r in data["rules"] if r["service"] == "Fund Administration")
        assert fund_rule["rate"] == 250.0
        assert fund_rule["annual_cap"] == 50000.0
        assert fund_rule["in_scope"] is True

        tax_rule = next(r for r in data["rules"] if r["service"] == "Tax Advisory")
        assert tax_rule["in_scope"] is False
        assert tax_rule["trigger"] == "written client approval required"

    def test_missing_client_returns_404(self, monkeypatch):
        """
        When Azure blob list returns nothing for the client, the endpoint
        returns 404 — tested through real routing + DI, not unit-mocked.
        """
        monkeypatch.setenv("AZURE_STORAGE_CONNECTION_STRING", "UseDevelopmentStorage=true")
        monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-integration")

        mock_container = MagicMock()
        mock_container.list_blobs.return_value = []
        mock_service = MagicMock()
        mock_service.get_container_client.return_value = mock_container

        with patch(
            "azure.storage.blob.BlobServiceClient.from_connection_string",
            return_value=mock_service,
        ):
            with TestClient(app) as client:
                response = client.post("/extract/ghost-client")

        assert response.status_code == 404
        assert "ghost-client" in response.json()["detail"]

    def test_low_confidence_flag_propagates_to_response(self, monkeypatch):
        """
        When the LLM returns an empty rules list, ExtractionResult.low_confidence
        is True — verify this survives serialisation to the JSON response.
        """
        monkeypatch.setenv("AZURE_STORAGE_CONNECTION_STRING", "UseDevelopmentStorage=true")
        monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-integration")

        mock_service = self._setup_azure_mock("Garbled contract #@!")
        # LLM returns empty rules
        anthropic_response = _anthropic_tool_response([])

        with patch(
            "azure.storage.blob.BlobServiceClient.from_connection_string",
            return_value=mock_service,
        ), patch(
            "anthropic.Anthropic.messages",
            new_callable=lambda: type(
                "Messages", (), {"create": MagicMock(return_value=anthropic_response)}
            ),
        ):
            with TestClient(app) as client:
                response = client.post("/extract/client-001")

        assert response.status_code == 200
        data = response.json()
        assert data["low_confidence"] is True
        assert data["rules"] == []

    def test_exclusion_rule_in_response(self, monkeypatch):
        """Expressly-excluded services have excluded=True in the JSON response."""
        monkeypatch.setenv("AZURE_STORAGE_CONNECTION_STRING", "UseDevelopmentStorage=true")
        monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-integration")

        exclusion_rule = {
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

        mock_service = self._setup_azure_mock(
            "Litigation support is expressly excluded from this engagement."
        )
        anthropic_response = _anthropic_tool_response([exclusion_rule])

        with patch(
            "azure.storage.blob.BlobServiceClient.from_connection_string",
            return_value=mock_service,
        ), patch(
            "anthropic.Anthropic.messages",
            new_callable=lambda: type(
                "Messages", (), {"create": MagicMock(return_value=anthropic_response)}
            ),
        ):
            with TestClient(app) as client:
                response = client.post("/extract/client-001")

        assert response.status_code == 200
        rule = response.json()["rules"][0]
        assert rule["service"] == "Litigation Support"
        assert rule["excluded"] is True

    def test_health_endpoint_always_reachable(self):
        """Health check works without any env vars or external deps."""
        with TestClient(app) as client:
            response = client.get("/health")
        assert response.status_code == 200
        assert response.json() == {"status": "ok"}
