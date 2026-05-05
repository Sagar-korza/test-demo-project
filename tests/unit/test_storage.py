"""Unit tests for StorageService — reading contracts from blob storage."""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from contract_extractor.storage import StorageService
from azure.storage.blob import BlobServiceClient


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
        mock_bsc = MagicMock()
        mock_container = MagicMock()
        mock_blob = MagicMock()
        mock_bsc.get_container_client.return_value = mock_container
        mock_container.get_blob_client.return_value = mock_blob

        with patch(
            "contract_extractor.storage.BlobServiceClient"
        ) as mock_bsc_cls:
            mock_bsc_cls.from_connection_string.return_value = mock_bsc
            svc = StorageService(connection_string="UseDevelopmentStorage=true")

        client = svc._get_blob_client("jtc-client-001", "contract.md")

        mock_bsc.get_container_client.assert_called_once_with("contracts")
        mock_container.get_blob_client.assert_called_once_with(
            "jtc-client-001/contract.md"
        )
        assert client is mock_blob

    # ---------------------------------------------------------------
    # Cycle 4: Findings 3+11 — BlobServiceClient created once in __init__
    # ---------------------------------------------------------------

    # ---------------------------------------------------------------
    # Cycle 9: Finding 14 — _get_blob_client routes through contract_blob_path
    # ---------------------------------------------------------------

    def test_get_blob_client_blob_key_consistent_with_contract_blob_path(self):
        """_get_blob_client blob key must match the client_id/filename portion of
        contract_blob_path() — so path construction is never duplicated."""
        mock_bsc = MagicMock()
        mock_container = MagicMock()
        mock_bsc.get_container_client.return_value = mock_container
        mock_container.get_blob_client.return_value = MagicMock()

        with patch("contract_extractor.storage.BlobServiceClient") as mock_bsc_cls:
            mock_bsc_cls.from_connection_string.return_value = mock_bsc
            svc = StorageService(connection_string="UseDevelopmentStorage=true")

        svc._get_blob_client("my-client", "contract.md")
        # contract_blob_path → "contracts/my-client/contract.md"
        # blob key inside container → strip "contracts/" prefix
        full_path = svc.contract_blob_path("my-client", "contract.md")
        expected_blob_key = full_path.removeprefix(f"{StorageService.CONTAINER}/")
        mock_container.get_blob_client.assert_called_once_with(expected_blob_key)

    def test_get_blob_client_delegates_to_contract_blob_path(self):
        """_get_blob_client must call contract_blob_path internally."""
        mock_bsc = MagicMock()
        mock_container = MagicMock()
        mock_bsc.get_container_client.return_value = mock_container
        mock_container.get_blob_client.return_value = MagicMock()

        with patch("contract_extractor.storage.BlobServiceClient") as mock_bsc_cls:
            mock_bsc_cls.from_connection_string.return_value = mock_bsc
            svc = StorageService(connection_string="UseDevelopmentStorage=true")

        with patch.object(svc, "contract_blob_path", wraps=svc.contract_blob_path) as mock_path:
            svc._get_blob_client("my-client", "contract.md")
        mock_path.assert_called_once_with("my-client", "contract.md")

    def test_blob_service_client_created_once_in_init(self):
        """BlobServiceClient must be instantiated in __init__, not per-call."""
        with patch(
            "contract_extractor.storage.BlobServiceClient"
        ) as mock_bsc_cls:
            mock_bsc_cls.from_connection_string.return_value = MagicMock()
            svc = StorageService(connection_string="UseDevelopmentStorage=true")
            # Call _get_blob_client multiple times
            svc._get_blob_client("c1", "f1.md")
            svc._get_blob_client("c2", "f2.md")

        # from_connection_string should have been called exactly once (in __init__)
        assert mock_bsc_cls.from_connection_string.call_count == 1

    # ---------------------------------------------------------------
    # Cycle 4: Findings 4+10 — asyncio.to_thread in storage.read_contract
    # ---------------------------------------------------------------

    # ---------------------------------------------------------------
    # Cycle 5: Findings 20+25 — non-UTF-8 bytes raise descriptive ValueError
    # ---------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_read_contract_raises_value_error_on_non_utf8_bytes(self):
        """Non-UTF-8 blob content must raise ValueError with a descriptive message
        that names the blob, not a bare UnicodeDecodeError without context."""
        svc = StorageService(connection_string="UseDevelopmentStorage=true")
        mock_blob_client = MagicMock()
        mock_download = MagicMock()
        # Latin-1 byte that is invalid UTF-8
        mock_download.readall.return_value = b"\xff\xfe invalid utf-8"
        mock_blob_client.download_blob.return_value = mock_download

        with patch.object(svc, "_get_blob_client", return_value=mock_blob_client):
            with pytest.raises(ValueError, match="not valid UTF-8|cannot be decoded"):
                await svc.read_contract("c1", "bad.pdf")

    @pytest.mark.asyncio
    async def test_read_contract_does_not_call_get_event_loop(self):
        """read_contract must use asyncio.to_thread, not get_event_loop().run_in_executor()."""
        svc = StorageService(connection_string="UseDevelopmentStorage=true")
        mock_blob_client = MagicMock()
        mock_download = MagicMock()
        mock_download.readall.return_value = b"contract content"
        mock_blob_client.download_blob.return_value = mock_download

        with patch.object(svc, "_get_blob_client", return_value=mock_blob_client):
            with patch("asyncio.get_event_loop") as mock_get_loop:
                await svc.read_contract("c1", "contract.md")
        mock_get_loop.assert_not_called()
