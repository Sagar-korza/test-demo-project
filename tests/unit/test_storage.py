"""Unit tests for Azure Blob Storage service."""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from contract_extractor.storage import StorageService, ContractNotFoundError


class TestStorageService:
    def test_storage_service_constructs_with_connection_string(self):
        svc = StorageService(connection_string="UseDevelopmentStorage=true")
        assert svc is not None

    def test_storage_service_uses_env_var_by_default(self, monkeypatch):
        monkeypatch.setenv(
            "AZURE_STORAGE_CONNECTION_STRING", "UseDevelopmentStorage=true"
        )
        svc = StorageService()
        assert svc is not None

    def test_storage_service_raises_if_no_connection_string(self, monkeypatch):
        monkeypatch.delenv("AZURE_STORAGE_CONNECTION_STRING", raising=False)
        with pytest.raises(ValueError, match="connection string"):
            StorageService()

    @pytest.mark.asyncio
    async def test_read_contract_returns_text(self):
        svc = StorageService(connection_string="UseDevelopmentStorage=true")

        mock_blob = MagicMock()
        mock_blob.readall.return_value = b"# Contract\n$250/hr for Fund Admin"

        mock_client = MagicMock()
        mock_client.__aenter__ = AsyncMock(return_value=mock_blob)
        mock_client.__aexit__ = AsyncMock(return_value=None)

        with patch.object(svc, "_get_blob_client", return_value=mock_client):
            content = await svc.read_contract("client-001", "contract.md")

        assert content == "# Contract\n$250/hr for Fund Admin"

    @pytest.mark.asyncio
    async def test_read_contract_raises_on_missing_blob(self):
        from azure.core.exceptions import ResourceNotFoundError

        svc = StorageService(connection_string="UseDevelopmentStorage=true")

        mock_client = MagicMock()
        mock_client.__aenter__ = AsyncMock(
            side_effect=ResourceNotFoundError("blob not found")
        )
        mock_client.__aexit__ = AsyncMock(return_value=None)

        with patch.object(svc, "_get_blob_client", return_value=mock_client):
            with pytest.raises(ContractNotFoundError, match="client-001"):
                await svc.read_contract("client-001", "missing.md")

    @pytest.mark.asyncio
    async def test_list_contracts_returns_filenames(self):
        svc = StorageService(connection_string="UseDevelopmentStorage=true")

        mock_blob_items = [
            MagicMock(name="contracts/client-001/contract.md"),
            MagicMock(name="contracts/client-001/addendum.md"),
        ]
        mock_blob_items[0].name = "contracts/client-001/contract.md"
        mock_blob_items[1].name = "contracts/client-001/addendum.md"

        with patch.object(
            svc, "_list_blobs", return_value=mock_blob_items
        ):
            filenames = await svc.list_contracts("client-001")

        assert "contract.md" in filenames
        assert "addendum.md" in filenames

    @pytest.mark.asyncio
    async def test_list_contracts_returns_empty_for_unknown_client(self):
        svc = StorageService(connection_string="UseDevelopmentStorage=true")

        with patch.object(svc, "_list_blobs", return_value=[]):
            filenames = await svc.list_contracts("unknown-client")

        assert filenames == []

    def test_blob_path_uses_client_id_prefix(self):
        svc = StorageService(connection_string="UseDevelopmentStorage=true")
        path = svc._blob_path("client-001", "contract.md")
        assert path == "contracts/client-001/contract.md"
