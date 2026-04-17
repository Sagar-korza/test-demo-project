"""Unit tests for StorageService — reading contracts from blob storage."""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from contract_extractor.storage import StorageService


class TestStorageService:
    def test_init_with_connection_string(self):
        svc = StorageService(connection_string="UseDevelopmentStorage=true")
        assert svc.connection_string == "UseDevelopmentStorage=true"

    def test_contract_blob_path(self):
        svc = StorageService(connection_string="UseDevelopmentStorage=true")
        path = svc.contract_blob_path("jtc-client-001", "contract.md")
        assert path == "contracts/jtc-client-001/contract.md"

    @pytest.mark.asyncio
    async def test_read_contract_returns_text(self):
        """read_contract should return the text content of the blob."""
        svc = StorageService(connection_string="UseDevelopmentStorage=true")
        mock_content = b"Fund Admin billed at $250/hr"

        mock_blob_client = MagicMock()
        mock_download = MagicMock()
        mock_download.readall = MagicMock(return_value=mock_content)
        mock_blob_client.download_blob = MagicMock(return_value=mock_download)

        with patch.object(svc, "_get_blob_client", return_value=mock_blob_client):
            text = await svc.read_contract("jtc-client-001", "contract.md")

        assert text == "Fund Admin billed at $250/hr"

    @pytest.mark.asyncio
    async def test_read_contract_not_found_raises(self):
        """read_contract should raise FileNotFoundError when blob is missing."""
        from azure.core.exceptions import ResourceNotFoundError

        svc = StorageService(connection_string="UseDevelopmentStorage=true")

        mock_blob_client = MagicMock()
        mock_blob_client.download_blob.side_effect = ResourceNotFoundError("not found")

        with patch.object(svc, "_get_blob_client", return_value=mock_blob_client):
            with pytest.raises(FileNotFoundError, match="jtc-client-001"):
                await svc.read_contract("jtc-client-001", "contract.md")

    def test_get_blob_client_uses_correct_container(self):
        """_get_blob_client should look in the 'contracts' container."""
        svc = StorageService(connection_string="UseDevelopmentStorage=true")

        with patch(
            "contract_extractor.storage.BlobServiceClient"
        ) as mock_bsc_cls:
            mock_bsc = MagicMock()
            mock_bsc_cls.from_connection_string.return_value = mock_bsc
            mock_container = MagicMock()
            mock_bsc.get_container_client.return_value = mock_container
            mock_blob = MagicMock()
            mock_container.get_blob_client.return_value = mock_blob

            client = svc._get_blob_client("jtc-client-001", "contract.md")

        mock_bsc.get_container_client.assert_called_once_with("contracts")
        mock_container.get_blob_client.assert_called_once_with(
            "jtc-client-001/contract.md"
        )
        assert client is mock_blob
