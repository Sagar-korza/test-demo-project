"""Integration tests for POST /extract/{client_id}.

These tests exercise the full request→response path through the real FastAPI app
with real StorageService and real BillingExtractor instances.  External infrastructure
(Azure Blob SDK, Anthropic SDK) is mocked only at the lowest boundary — the SDK
method calls themselves — so all internal wiring, error propagation, and serialisation
are exercised without needing live Azurite or a real API key.
"""
from __future__ import annotations

import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from contract_extractor.api import create_app
from contract_extractor.extractor import BillingExtractor
from contract_extractor.storage import StorageService

CONTRACT_TEXT = (
    "Fund Administration services shall be billed at $250 per hour, "
    "capped at $50,000 per annum.  "
    "Tax advisory services are out of scope and shall be billed separately "
    "at $400 per hour upon written client approval."
)

LLM_RESPONSE_PAYLOAD = {
    "client_id": "jtc-client-001",
    "rules": [
        {
            "service": "Fund Administration",
            "rate": 250.0,
            "rate_unit": "hourly",
            "fee_type": None,
            "annual_cap": 50000.0,
            "monthly_cap": None,
            "hour_cap": None,
            "in_scope": True,
            "excluded": False,
            "trigger": None,
            "low_confidence": False,
            "confidence_note": None,
        },
        {
            "service": "Tax Advisory",
            "rate": 400.0,
            "rate_unit": "hourly",
            "fee_type": None,
            "annual_cap": None,
            "monthly_cap": None,
            "hour_cap": None,
            "in_scope": False,
            "excluded": False,
            "trigger": "written client approval required",
            "low_confidence": False,
            "confidence_note": None,
        },
    ],
}


def _make_real_app_with_stubs():
    """Build the app with real service objects; stub only infrastructure calls."""
    storage = StorageService(connection_string="UseDevelopmentStorage=true")
    extractor = BillingExtractor(api_key="test-key-integration")
    app = create_app(storage=storage, extractor=extractor)
    return app, storage, extractor


class TestApiIntegration:
    """Full-stack integration: HTTP → FastAPI → StorageService → BillingExtractor."""

    def test_happy_path_returns_structured_rules(self):
        """End-to-end: blob read + LLM extraction + JSON serialisation."""
        app, storage, extractor = _make_real_app_with_stubs()

        # Stub blob at the SDK boundary
        mock_blob_client = MagicMock()
        mock_download = MagicMock()
        mock_download.readall.return_value = CONTRACT_TEXT.encode()
        mock_blob_client.download_blob.return_value = mock_download

        # Stub LLM at the SDK boundary
        mock_anthropic_msg = MagicMock()
        mock_anthropic_msg.content = [
            MagicMock(text=json.dumps(LLM_RESPONSE_PAYLOAD))
        ]
        extractor._client.messages.create = MagicMock(return_value=mock_anthropic_msg)

        with patch.object(storage, "_get_blob_client", return_value=mock_blob_client):
            c = TestClient(app)
            resp = c.post(
                "/extract/jtc-client-001", json={"filename": "contract.md"}
            )

        assert resp.status_code == 200
        body = resp.json()
        assert body["client_id"] == "jtc-client-001"
        rules = body["rules"]
        assert len(rules) == 2
        services = {r["service"] for r in rules}
        assert "Fund Administration" in services
        assert "Tax Advisory" in services

    def test_storage_passes_correct_client_id_and_filename(self):
        """StorageService._get_blob_client is called with the right path segments."""
        app, storage, extractor = _make_real_app_with_stubs()

        mock_blob_client = MagicMock()
        mock_download = MagicMock()
        mock_download.readall.return_value = b"simple contract text"
        mock_blob_client.download_blob.return_value = mock_download

        mock_anthropic_msg = MagicMock()
        mock_anthropic_msg.content = [
            MagicMock(text=json.dumps({**LLM_RESPONSE_PAYLOAD, "client_id": "acme-corp"}))
        ]
        extractor._client.messages.create = MagicMock(return_value=mock_anthropic_msg)

        captured = {}

        def capture_blob_client(client_id, filename):
            captured["client_id"] = client_id
            captured["filename"] = filename
            return mock_blob_client

        with patch.object(storage, "_get_blob_client", side_effect=capture_blob_client):
            c = TestClient(app)
            c.post("/extract/acme-corp", json={"filename": "engagement.md"})

        assert captured["client_id"] == "acme-corp"
        assert captured["filename"] == "engagement.md"

    def test_missing_blob_propagates_as_404(self):
        """FileNotFoundError from StorageService surfaces as HTTP 404."""
        from azure.core.exceptions import ResourceNotFoundError

        app, storage, extractor = _make_real_app_with_stubs()

        mock_blob_client = MagicMock()
        mock_blob_client.download_blob.side_effect = ResourceNotFoundError("not found")

        with patch.object(storage, "_get_blob_client", return_value=mock_blob_client):
            c = TestClient(app, raise_server_exceptions=False)
            resp = c.post(
                "/extract/missing-client", json={"filename": "contract.md"}
            )

        assert resp.status_code == 404
        assert "missing-client" in resp.json()["detail"]

    def test_malformed_llm_response_propagates_as_422(self):
        """ValueError from BillingExtractor surfaces as HTTP 422."""
        app, storage, extractor = _make_real_app_with_stubs()

        mock_blob_client = MagicMock()
        mock_download = MagicMock()
        mock_download.readall.return_value = CONTRACT_TEXT.encode()
        mock_blob_client.download_blob.return_value = mock_download

        # LLM returns garbage
        mock_anthropic_msg = MagicMock()
        mock_anthropic_msg.content = [MagicMock(text="not {{ valid json")]
        extractor._client.messages.create = MagicMock(return_value=mock_anthropic_msg)

        with patch.object(storage, "_get_blob_client", return_value=mock_blob_client):
            c = TestClient(app, raise_server_exceptions=False)
            resp = c.post(
                "/extract/jtc-client-001", json={"filename": "contract.md"}
            )

        assert resp.status_code == 422

    def test_llm_receives_contract_text(self):
        """The contract text read from storage is forwarded to the LLM."""
        app, storage, extractor = _make_real_app_with_stubs()

        specific_contract = "Unique contract text abc123 for detection in test."
        mock_blob_client = MagicMock()
        mock_download = MagicMock()
        mock_download.readall.return_value = specific_contract.encode()
        mock_blob_client.download_blob.return_value = mock_download

        mock_anthropic_msg = MagicMock()
        mock_anthropic_msg.content = [
            MagicMock(text=json.dumps(LLM_RESPONSE_PAYLOAD))
        ]
        extractor._client.messages.create = MagicMock(return_value=mock_anthropic_msg)

        with patch.object(storage, "_get_blob_client", return_value=mock_blob_client):
            c = TestClient(app)
            c.post("/extract/jtc-client-001", json={"filename": "contract.md"})

        call_args_str = str(extractor._client.messages.create.call_args)
        assert "abc123" in call_args_str
