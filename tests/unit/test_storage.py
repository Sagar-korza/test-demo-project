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

    # --- list_contracts tests ---

    @pytest.mark.asyncio
    async def test_list_contracts_returns_filenames(self):
        """list_contracts should return a list of blob filenames for a client."""
        svc = StorageService(connection_string="UseDevelopmentStorage=true")

        mock_blob_item_1 = MagicMock()
        mock_blob_item_1.name = "jtc-client-001/contract_2024.md"
        mock_blob_item_2 = MagicMock()
        mock_blob_item_2.name = "jtc-client-001/amendment_2025.md"

        with patch("contract_extractor.storage.BlobServiceClient") as mock_bsc_cls:
            mock_bsc = MagicMock()
            mock_bsc_cls.from_connection_string.return_value = mock_bsc
            mock_container = MagicMock()
            mock_bsc.get_container_client.return_value = mock_container
            mock_container.list_blobs.return_value = iter(
                [mock_blob_item_1, mock_blob_item_2]
            )

            filenames = await svc.list_contracts("jtc-client-001")

        assert filenames == ["contract_2024.md", "amendment_2025.md"]

    @pytest.mark.asyncio
    async def test_list_contracts_uses_correct_prefix(self):
        """list_contracts should query blobs with the contracts/{client_id}/ prefix."""
        svc = StorageService(connection_string="UseDevelopmentStorage=true")

        with patch("contract_extractor.storage.BlobServiceClient") as mock_bsc_cls:
            mock_bsc = MagicMock()
            mock_bsc_cls.from_connection_string.return_value = mock_bsc
            mock_container = MagicMock()
            mock_bsc.get_container_client.return_value = mock_container
            mock_container.list_blobs.return_value = iter([])

            await svc.list_contracts("acme-corp")

        mock_bsc.get_container_client.assert_called_once_with("contracts")
        mock_container.list_blobs.assert_called_once_with(
            name_starts_with="acme-corp/"
        )

    @pytest.mark.asyncio
    async def test_list_contracts_returns_empty_list_when_no_blobs(self):
        """list_contracts should return an empty list when no blobs exist for client."""
        svc = StorageService(connection_string="UseDevelopmentStorage=true")

        with patch("contract_extractor.storage.BlobServiceClient") as mock_bsc_cls:
            mock_bsc = MagicMock()
            mock_bsc_cls.from_connection_string.return_value = mock_bsc
            mock_container = MagicMock()
            mock_bsc.get_container_client.return_value = mock_container
            mock_container.list_blobs.return_value = iter([])

            filenames = await svc.list_contracts("unknown-client")

        assert filenames == []

    @pytest.mark.asyncio
    async def test_list_contracts_strips_client_prefix_from_name(self):
        """list_contracts should return only the filename, not the full blob path."""
        svc = StorageService(connection_string="UseDevelopmentStorage=true")

        mock_blob_item = MagicMock()
        mock_blob_item.name = "jtc-client-001/deeply/nested/contract.md"

        with patch("contract_extractor.storage.BlobServiceClient") as mock_bsc_cls:
            mock_bsc = MagicMock()
            mock_bsc_cls.from_connection_string.return_value = mock_bsc
            mock_container = MagicMock()
            mock_bsc.get_container_client.return_value = mock_container
            mock_container.list_blobs.return_value = iter([mock_blob_item])

            filenames = await svc.list_contracts("jtc-client-001")

        assert filenames == ["deeply/nested/contract.md"]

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
