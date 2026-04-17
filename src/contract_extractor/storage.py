"""Azure Blob Storage service for reading contract files."""
from __future__ import annotations

import os
from contextlib import asynccontextmanager
from typing import AsyncIterator

from azure.core.exceptions import ResourceNotFoundError
from azure.storage.blob import BlobServiceClient


class ContractNotFoundError(Exception):
    """Raised when a requested contract blob does not exist."""


class StorageService:
    """Reads contract files from Azure Blob Storage (Azurite in dev)."""

    CONTAINER = "contracts"

    def __init__(self, connection_string: str | None = None) -> None:
        conn = connection_string or os.environ.get("AZURE_STORAGE_CONNECTION_STRING")
        if not conn:
            raise ValueError(
                "A connection string must be provided or set via "
                "AZURE_STORAGE_CONNECTION_STRING environment variable"
            )
        self._conn = conn

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def read_contract(self, client_id: str, filename: str) -> str:
        """Return the decoded text content of a contract blob."""
        blob_path = self._blob_path(client_id, filename)
        try:
            async with self._get_blob_client(blob_path) as blob:
                data: bytes = blob.readall()
            return data.decode("utf-8")
        except ResourceNotFoundError:
            raise ContractNotFoundError(
                f"Contract not found for client '{client_id}': {filename}"
            )

    async def list_contracts(self, client_id: str) -> list[str]:
        """Return filenames of all contracts stored under contracts/{client_id}/."""
        prefix = f"contracts/{client_id}/"
        items = self._list_blobs(prefix)
        return [item.name[len(prefix):] for item in items if item.name.startswith(prefix)]

    # ------------------------------------------------------------------
    # Internal helpers (split out so tests can patch them cleanly)
    # ------------------------------------------------------------------

    def _blob_path(self, client_id: str, filename: str) -> str:
        return f"contracts/{client_id}/{filename}"

    @asynccontextmanager
    async def _get_blob_client(self, blob_path: str) -> AsyncIterator:
        """Context manager that yields a BlobClient download stream."""
        client = BlobServiceClient.from_connection_string(self._conn)
        container = client.get_container_client(self.CONTAINER)
        blob = container.get_blob_client(blob_path)
        stream = blob.download_blob()
        try:
            yield stream
        finally:
            pass

    def _list_blobs(self, prefix: str) -> list:
        """Return blob items from the container matching prefix."""
        client = BlobServiceClient.from_connection_string(self._conn)
        container = client.get_container_client(self.CONTAINER)
        return list(container.list_blobs(name_starts_with=prefix))
