"""Azure Blob Storage client for reading contract files."""
from __future__ import annotations

import asyncio

from azure.core.exceptions import ResourceNotFoundError
from azure.storage.blob import BlobServiceClient


class StorageService:
    """Reads contract files from Azure Blob Storage (or Azurite emulator)."""

    CONTAINER = "contracts"

    def __init__(self, connection_string: str) -> None:
        self.connection_string = connection_string
        self._service_client = BlobServiceClient.from_connection_string(connection_string)

    def contract_blob_path(self, client_id: str, filename: str) -> str:
        """Return the logical blob path for a contract file."""
        return f"contracts/{client_id}/{filename}"

    def _get_blob_client(self, client_id: str, filename: str):
        """Return a BlobClient for the given contract."""
        # Use contract_blob_path for consistent path construction, then strip container prefix
        full_path = self.contract_blob_path(client_id, filename)
        blob_key = full_path.removeprefix(f"{self.CONTAINER}/")
        container = self._service_client.get_container_client(self.CONTAINER)
        return container.get_blob_client(blob_key)

    async def read_contract(self, client_id: str, filename: str) -> str:
        """Download and return contract text from blob storage.

        Raises:
            FileNotFoundError: when the blob does not exist.
            ValueError: when blob content cannot be decoded as UTF-8.
        """
        blob_client = self._get_blob_client(client_id, filename)
        try:
            download = await asyncio.to_thread(blob_client.download_blob)
            data = download.readall()
            try:
                return data.decode("utf-8")
            except UnicodeDecodeError as exc:
                raise ValueError(
                    f"Contract blob for '{client_id}/{filename}' is not valid UTF-8: {exc}"
                ) from exc
        except ResourceNotFoundError as exc:
            raise FileNotFoundError(
                f"Contract not found for client '{client_id}': {filename}"
            ) from exc
