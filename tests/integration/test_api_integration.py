"""Integration tests for the FastAPI HTTP layer.

These tests exercise the full HTTP request/response cycle through TestClient,
mocking only at the lowest infrastructure boundary (StorageService + BillingExtractor).
They verify that:
- Routes are wired correctly (status codes, response shapes)
- Error mapping is correct (404, 422, 200)
- Dependency injection works end-to-end
- Validators fire at the HTTP boundary
"""
from __future__ import annotations

import json
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient

from contract_extractor.api import create_app
from contract_extractor.models import BillingRule, ExtractionResult, ScopeDefinition


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

FULL_RESULT = ExtractionResult(
    client_id="integ-client",
    rules=[
        BillingRule(
            service="Fund Administration",
            rate=250.0,
            rate_unit="hourly",
            annual_cap=50000.0,
            in_scope=True,
        ),
        BillingRule(
            service="Tax Advisory",
            rate=400.0,
            rate_unit="hourly",
            in_scope=False,
            trigger="written client approval required",
        ),
    ],
    scope=ScopeDefinition(
        included_services=["Fund Administration"],
        excluded_services=["Tax Advisory"],
        billing_frequency="monthly",
        payment_terms="net-30",
    ),
)

CONTRACT_TEXT = (
    "Fund Administration services shall be billed at $250 per hour, "
    "capped at $50,000 per annum. Tax advisory services are out of scope."
)


@pytest.fixture()
def mock_storage():
    svc = MagicMock()
    svc.read_contract = AsyncMock(return_value=CONTRACT_TEXT)
    return svc


@pytest.fixture()
def mock_extractor():
    ext = MagicMock()
    ext.extract = AsyncMock(return_value=FULL_RESULT)
    return ext


@pytest.fixture()
def http_client(mock_storage, mock_extractor):
    app = create_app(storage=mock_storage, extractor=mock_extractor)
    return TestClient(app)


# ---------------------------------------------------------------------------
# Health endpoint
# ---------------------------------------------------------------------------

class TestHealthEndpoint:
    def test_get_health_returns_200(self, http_client):
        resp = http_client.get("/health")
        assert resp.status_code == 200

    def test_get_health_body(self, http_client):
        resp = http_client.get("/health")
        assert resp.json() == {"status": "ok"}


# ---------------------------------------------------------------------------
# POST /extract/{client_id} — happy path
# ---------------------------------------------------------------------------

class TestExtractEndpointHappyPath:
    def test_returns_200_on_success(self, http_client):
        resp = http_client.post("/extract/integ-client", json={"filename": "contract.md"})
        assert resp.status_code == 200

    def test_response_contains_client_id(self, http_client):
        resp = http_client.post("/extract/integ-client", json={"filename": "contract.md"})
        assert resp.json()["client_id"] == "integ-client"

    def test_response_contains_rules_array(self, http_client):
        resp = http_client.post("/extract/integ-client", json={"filename": "contract.md"})
        rules = resp.json()["rules"]
        assert len(rules) == 2

    def test_response_rule_fields_populated(self, http_client):
        resp = http_client.post("/extract/integ-client", json={"filename": "contract.md"})
        rules = resp.json()["rules"]
        fund = next(r for r in rules if r["service"] == "Fund Administration")
        assert fund["rate"] == 250.0
        assert fund["rate_unit"] == "hourly"
        assert fund["annual_cap"] == 50000.0
        assert fund["in_scope"] is True

    def test_response_scope_populated(self, http_client):
        resp = http_client.post("/extract/integ-client", json={"filename": "contract.md"})
        scope = resp.json()["scope"]
        assert scope is not None
        assert "Fund Administration" in scope["included_services"]
        assert scope["billing_frequency"] == "monthly"

    def test_storage_called_with_correct_args(self, http_client, mock_storage):
        http_client.post("/extract/integ-client", json={"filename": "contract.md"})
        mock_storage.read_contract.assert_called_once_with("integ-client", "contract.md")

    def test_extractor_called_with_correct_client_id(self, http_client, mock_extractor):
        http_client.post("/extract/integ-client", json={"filename": "contract.md"})
        call_kwargs = mock_extractor.extract.call_args
        assert call_kwargs.kwargs["client_id"] == "integ-client"

    def test_extractor_called_with_contract_text(self, http_client, mock_extractor):
        http_client.post("/extract/integ-client", json={"filename": "contract.md"})
        call_kwargs = mock_extractor.extract.call_args
        assert call_kwargs.kwargs["contract_text"] == CONTRACT_TEXT


# ---------------------------------------------------------------------------
# POST /extract/{client_id} — error cases
# ---------------------------------------------------------------------------

class TestExtractEndpointErrors:
    def test_missing_contract_returns_404(self, mock_extractor):
        storage = MagicMock()
        storage.read_contract = AsyncMock(
            side_effect=FileNotFoundError("Contract not found for client 'ghost': contract.md")
        )
        app = create_app(storage=storage, extractor=mock_extractor)
        c = TestClient(app, raise_server_exceptions=False)
        resp = c.post("/extract/ghost", json={"filename": "contract.md"})
        assert resp.status_code == 404
        assert "ghost" in resp.json()["detail"]

    def test_llm_parse_error_returns_422(self, mock_storage):
        extractor = MagicMock()
        extractor.extract = AsyncMock(
            side_effect=ValueError("Failed to parse LLM response as JSON")
        )
        app = create_app(storage=mock_storage, extractor=extractor)
        c = TestClient(app, raise_server_exceptions=False)
        resp = c.post("/extract/test-client", json={"filename": "contract.md"})
        assert resp.status_code == 422

    def test_llm_schema_validation_error_returns_422(self, mock_storage):
        extractor = MagicMock()
        extractor.extract = AsyncMock(
            side_effect=ValueError("LLM response failed schema validation: ...")
        )
        app = create_app(storage=mock_storage, extractor=extractor)
        c = TestClient(app, raise_server_exceptions=False)
        resp = c.post("/extract/test-client", json={"filename": "contract.md"})
        assert resp.status_code == 422

    def test_llm_api_error_returns_422(self, mock_storage):
        extractor = MagicMock()
        extractor.extract = AsyncMock(
            side_effect=ValueError("LLM API error: Connection error")
        )
        app = create_app(storage=mock_storage, extractor=extractor)
        c = TestClient(app, raise_server_exceptions=False)
        resp = c.post("/extract/test-client", json={"filename": "contract.md"})
        assert resp.status_code == 422


# ---------------------------------------------------------------------------
# Input validation at the HTTP boundary
# ---------------------------------------------------------------------------

class TestInputValidation:
    def test_missing_filename_body_returns_422(self, http_client):
        resp = http_client.post("/extract/test-client", json={})
        assert resp.status_code == 422

    def test_path_traversal_in_filename_returns_422(self, http_client):
        resp = http_client.post("/extract/test-client", json={"filename": "../../etc/passwd"})
        assert resp.status_code == 422

    def test_absolute_path_filename_returns_422(self, http_client):
        resp = http_client.post("/extract/test-client", json={"filename": "/etc/shadow"})
        assert resp.status_code == 422

    def test_pdf_filename_accepted(self, http_client):
        resp = http_client.post("/extract/test-client", json={"filename": "agreement.pdf"})
        assert resp.status_code == 200

    def test_txt_filename_accepted(self, http_client):
        resp = http_client.post("/extract/test-client", json={"filename": "contract.txt"})
        assert resp.status_code == 200
