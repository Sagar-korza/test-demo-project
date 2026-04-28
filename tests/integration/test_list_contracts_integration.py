"""Integration tests for GET /contracts/{client_id}.

These tests exercise the full request→response path through the real FastAPI app
with a real StorageService instance.  The Azure Blob SDK is mocked only at the
lowest boundary — BlobServiceClient.from_connection_string — so all internal
wiring, prefix routing, filename stripping, and serialisation are exercised.
"""
from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from contract_extractor.api import create_app
from contract_extractor.extractor import BillingExtractor
from contract_extractor.storage import StorageService


def _make_blob_item(name: str) -> MagicMock:
    item = MagicMock()
    item.name = name
    return item


def _make_real_app():
    """Build the app with real StorageService; extractor is not exercised here."""
    storage = StorageService(connection_string="UseDevelopmentStorage=true")
    extractor = BillingExtractor(api_key="test-key")
    return create_app(storage=storage, extractor=extractor), storage


class TestListContractsIntegration:
    """Full-stack integration: HTTP → FastAPI → StorageService (Azure SDK stubbed)."""

    def test_happy_path_returns_filenames(self):
        """GET /contracts/{client_id} returns the list of filenames from blob storage."""
        app, storage = _make_real_app()

        mock_bsc = MagicMock()
        mock_container = MagicMock()
        mock_bsc.get_container_client.return_value = mock_container
        mock_container.list_blobs.return_value = iter([
            _make_blob_item("jtc-client-001/contract_2024.md"),
            _make_blob_item("jtc-client-001/amendment_2025.md"),
        ])

        with patch(
            "contract_extractor.storage.BlobServiceClient.from_connection_string",
            return_value=mock_bsc,
        ):
            c = TestClient(app)
            resp = c.get("/contracts/jtc-client-001")

        assert resp.status_code == 200
        assert resp.json() == ["contract_2024.md", "amendment_2025.md"]

    def test_correct_prefix_passed_to_sdk(self):
        """StorageService.list_contracts passes {client_id}/ as the blob prefix."""
        app, storage = _make_real_app()

        mock_bsc = MagicMock()
        mock_container = MagicMock()
        mock_bsc.get_container_client.return_value = mock_container
        mock_container.list_blobs.return_value = iter([])

        with patch(
            "contract_extractor.storage.BlobServiceClient.from_connection_string",
            return_value=mock_bsc,
        ):
            c = TestClient(app)
            c.get("/contracts/acme-corp")

        mock_bsc.get_container_client.assert_called_once_with("contracts")
        mock_container.list_blobs.assert_called_once_with(name_starts_with="acme-corp/")

    def test_empty_prefix_returns_empty_list(self):
        """GET /contracts/{client_id} returns [] when no blobs exist for the client."""
        app, storage = _make_real_app()

        mock_bsc = MagicMock()
        mock_container = MagicMock()
        mock_bsc.get_container_client.return_value = mock_container
        mock_container.list_blobs.return_value = iter([])

        with patch(
            "contract_extractor.storage.BlobServiceClient.from_connection_string",
            return_value=mock_bsc,
        ):
            c = TestClient(app)
            resp = c.get("/contracts/unknown-client")

        assert resp.status_code == 200
        assert resp.json() == []

    def test_client_id_from_url_reaches_storage(self):
        """The client_id path segment is forwarded correctly to StorageService."""
        app, storage = _make_real_app()

        mock_bsc = MagicMock()
        mock_container = MagicMock()
        mock_bsc.get_container_client.return_value = mock_container

        captured_prefix: list[str] = []

        def capture_list_blobs(**kwargs):
            captured_prefix.append(kwargs.get("name_starts_with", ""))
            return iter([])

        mock_container.list_blobs.side_effect = capture_list_blobs

        with patch(
            "contract_extractor.storage.BlobServiceClient.from_connection_string",
            return_value=mock_bsc,
        ):
            c = TestClient(app)
            c.get("/contracts/specific-client-xyz")

        assert captured_prefix == ["specific-client-xyz/"]

    def test_filename_prefix_is_stripped_in_response(self):
        """Blob names with the client prefix are returned as bare filenames."""
        app, storage = _make_real_app()

        mock_bsc = MagicMock()
        mock_container = MagicMock()
        mock_bsc.get_container_client.return_value = mock_container
        mock_container.list_blobs.return_value = iter([
            _make_blob_item("my-client/file_a.md"),
            _make_blob_item("my-client/file_b.md"),
        ])

        with patch(
            "contract_extractor.storage.BlobServiceClient.from_connection_string",
            return_value=mock_bsc,
        ):
            c = TestClient(app)
            resp = c.get("/contracts/my-client")

        filenames = resp.json()
        assert "my-client/file_a.md" not in filenames
        assert "file_a.md" in filenames
        assert "file_b.md" in filenames
