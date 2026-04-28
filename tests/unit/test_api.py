"""Unit tests for FastAPI POST /extract/{client_id} endpoint."""
from __future__ import annotations

import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from contract_extractor.api import create_app
from contract_extractor.models import BillingRule, ExtractionResult


SAMPLE_RESULT = ExtractionResult(
    client_id="test-client",
    rules=[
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
    ],
)


@pytest.fixture()
def mock_storage():
    svc = MagicMock()
    svc.read_contract = AsyncMock(
        return_value=(
            "Fund Administration billed at $250/hr capped at $50,000/year. "
            "Tax advisory out of scope billed separately upon approval."
        )
    )
    svc.list_contracts = AsyncMock(return_value=["contract_2024.md", "amendment_2025.md"])
    return svc


@pytest.fixture()
def mock_extractor():
    ext = MagicMock()
    ext.extract = AsyncMock(return_value=SAMPLE_RESULT)
    return ext


@pytest.fixture()
def client(mock_storage, mock_extractor):
    app = create_app(storage=mock_storage, extractor=mock_extractor)
    return TestClient(app)


class TestExtractEndpoint:
    def test_post_extract_returns_200(self, client):
        resp = client.post("/extract/test-client", json={"filename": "contract.md"})
        assert resp.status_code == 200

    def test_post_extract_returns_extraction_result(self, client):
        resp = client.post("/extract/test-client", json={"filename": "contract.md"})
        data = resp.json()
        assert data["client_id"] == "test-client"
        assert len(data["rules"]) == 2

    def test_post_extract_rule_fields(self, client):
        resp = client.post("/extract/test-client", json={"filename": "contract.md"})
        rules = resp.json()["rules"]
        fund_admin = next(r for r in rules if r["service"] == "Fund Administration")
        assert fund_admin["rate"] == 250.0
        assert fund_admin["annual_cap"] == 50000.0
        assert fund_admin["in_scope"] is True

    def test_post_extract_calls_storage_with_client_id(self, client, mock_storage):
        client.post("/extract/test-client", json={"filename": "contract.md"})
        mock_storage.read_contract.assert_called_once_with("test-client", "contract.md")

    def test_post_extract_calls_extractor_with_text(
        self, client, mock_storage, mock_extractor
    ):
        client.post("/extract/test-client", json={"filename": "contract.md"})
        mock_extractor.extract.assert_called_once()
        call_kwargs = mock_extractor.extract.call_args
        assert call_kwargs.kwargs["client_id"] == "test-client" or (
            call_kwargs.args and call_kwargs.args[0] == "test-client"
        )

    def test_post_extract_contract_not_found_returns_404(self, mock_extractor):
        storage = MagicMock()
        storage.read_contract = AsyncMock(
            side_effect=FileNotFoundError("Contract not found for client 'missing-client'")
        )
        app = create_app(storage=storage, extractor=mock_extractor)
        c = TestClient(app, raise_server_exceptions=False)
        resp = c.post("/extract/missing-client", json={"filename": "contract.md"})
        assert resp.status_code == 404

    def test_post_extract_llm_error_returns_422(self, mock_storage):
        extractor = MagicMock()
        extractor.extract = AsyncMock(
            side_effect=ValueError("Failed to parse LLM response as JSON: ...")
        )
        app = create_app(storage=mock_storage, extractor=extractor)
        c = TestClient(app, raise_server_exceptions=False)
        resp = c.post("/extract/test-client", json={"filename": "contract.md"})
        assert resp.status_code == 422

    def test_missing_filename_returns_422(self, client):
        resp = client.post("/extract/test-client", json={})
        assert resp.status_code == 422

    def test_health_check(self, client):
        resp = client.get("/health")
        assert resp.status_code == 200
        assert resp.json()["status"] == "ok"


class TestListContractsEndpoint:
    def test_get_contracts_returns_200(self, client):
        resp = client.get("/contracts/test-client")
        assert resp.status_code == 200

    def test_get_contracts_returns_json_list(self, client):
        resp = client.get("/contracts/test-client")
        data = resp.json()
        assert isinstance(data, list)
        assert data == ["contract_2024.md", "amendment_2025.md"]

    def test_get_contracts_calls_storage_list_contracts(self, client, mock_storage):
        client.get("/contracts/test-client")
        mock_storage.list_contracts.assert_called_once_with("test-client")

    def test_get_contracts_uses_client_id_from_path(self, mock_extractor):
        storage = MagicMock()
        storage.list_contracts = AsyncMock(return_value=["doc.md"])
        app = create_app(storage=storage, extractor=mock_extractor)
        c = TestClient(app)
        c.get("/contracts/acme-corp")
        storage.list_contracts.assert_called_once_with("acme-corp")

    def test_get_contracts_returns_empty_list(self, mock_extractor):
        storage = MagicMock()
        storage.list_contracts = AsyncMock(return_value=[])
        app = create_app(storage=storage, extractor=mock_extractor)
        c = TestClient(app)
        resp = c.get("/contracts/empty-client")
        assert resp.status_code == 200
        assert resp.json() == []
