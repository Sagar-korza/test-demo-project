"""Unit tests for the FastAPI /extract/{client_id} endpoint."""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from fastapi.testclient import TestClient

from contract_extractor.api import app, get_storage_service, get_extractor
from contract_extractor.models import BillingRule, ExtractionResult
from contract_extractor.storage import ContractNotFoundError


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_result(client_id: str = "client-001") -> ExtractionResult:
    return ExtractionResult(
        client_id=client_id,
        rules=[
            BillingRule(
                service="Fund Administration",
                rate=250.00,
                rate_unit="hourly",
                in_scope=True,
                annual_cap=50000.00,
            )
        ],
        low_confidence=False,
    )


def _make_storage(contract_text: str = "# Contract\n$250/hr") -> MagicMock:
    storage = MagicMock()
    storage.list_contracts = AsyncMock(return_value=["contract.md"])
    storage.read_contract = AsyncMock(return_value=contract_text)
    return storage


def _make_extractor(result: ExtractionResult | None = None) -> MagicMock:
    extractor = MagicMock()
    extractor.extract = AsyncMock(return_value=result or _make_result())
    return extractor


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestExtractEndpoint:
    def test_extract_returns_200_with_json(self):
        storage = _make_storage()
        extractor = _make_extractor()

        app.dependency_overrides[get_storage_service] = lambda: storage
        app.dependency_overrides[get_extractor] = lambda: extractor

        try:
            with TestClient(app) as client:
                response = client.post("/extract/client-001")
            assert response.status_code == 200
            data = response.json()
            assert data["client_id"] == "client-001"
            assert len(data["rules"]) == 1
            assert data["rules"][0]["service"] == "Fund Administration"
        finally:
            app.dependency_overrides.clear()

    def test_extract_returns_404_when_no_contracts(self):
        storage = MagicMock()
        storage.list_contracts = AsyncMock(return_value=[])

        app.dependency_overrides[get_storage_service] = lambda: storage
        app.dependency_overrides[get_extractor] = lambda: _make_extractor()

        try:
            with TestClient(app) as client:
                response = client.post("/extract/unknown-client")
            assert response.status_code == 404
            assert "unknown-client" in response.json()["detail"]
        finally:
            app.dependency_overrides.clear()

    def test_extract_returns_404_when_blob_not_found(self):
        storage = MagicMock()
        storage.list_contracts = AsyncMock(return_value=["contract.md"])
        storage.read_contract = AsyncMock(
            side_effect=ContractNotFoundError("client-001")
        )

        app.dependency_overrides[get_storage_service] = lambda: storage
        app.dependency_overrides[get_extractor] = lambda: _make_extractor()

        try:
            with TestClient(app) as client:
                response = client.post("/extract/client-001")
            assert response.status_code == 404
        finally:
            app.dependency_overrides.clear()

    def test_extract_uses_first_listed_contract(self):
        """When multiple contracts exist, picks the first one."""
        storage = MagicMock()
        storage.list_contracts = AsyncMock(
            return_value=["contract_v1.md", "contract_v2.md"]
        )
        storage.read_contract = AsyncMock(return_value="# Contract")
        extractor = _make_extractor()

        app.dependency_overrides[get_storage_service] = lambda: storage
        app.dependency_overrides[get_extractor] = lambda: extractor

        try:
            with TestClient(app) as client:
                client.post("/extract/client-001")

            storage.read_contract.assert_called_once_with(
                "client-001", "contract_v1.md"
            )
        finally:
            app.dependency_overrides.clear()

    def test_extract_passes_client_id_to_extractor(self):
        storage = _make_storage()
        extractor = _make_extractor()

        app.dependency_overrides[get_storage_service] = lambda: storage
        app.dependency_overrides[get_extractor] = lambda: extractor

        try:
            with TestClient(app) as client:
                client.post("/extract/jtc-client-007")

            extractor.extract.assert_called_once()
            call_args = extractor.extract.call_args
            assert call_args[0][0] == "jtc-client-007"
        finally:
            app.dependency_overrides.clear()

    def test_extract_response_includes_low_confidence_flag(self):
        storage = _make_storage()
        low_conf_result = ExtractionResult(
            client_id="client-001",
            rules=[],
            low_confidence=True,
            confidence_notes="Ambiguous language",
        )
        extractor = _make_extractor(result=low_conf_result)

        app.dependency_overrides[get_storage_service] = lambda: storage
        app.dependency_overrides[get_extractor] = lambda: extractor

        try:
            with TestClient(app) as client:
                response = client.post("/extract/client-001")
            data = response.json()
            assert data["low_confidence"] is True
            assert data["confidence_notes"] == "Ambiguous language"
        finally:
            app.dependency_overrides.clear()

    def test_health_check(self):
        with TestClient(app) as client:
            response = client.get("/health")
        assert response.status_code == 200
        assert response.json() == {"status": "ok"}
