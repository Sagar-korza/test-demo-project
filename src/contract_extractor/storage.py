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

    def contract_blob_path(self, client_id: str, filename: str) -> str:
        """Return the logical blob path for a contract file."""
        return f"contracts/{client_id}/{filename}"

    def _get_blob_client(self, client_id: str, filename: str):
        """Return a BlobClient for the given contract."""
        service = BlobServiceClient.from_connection_string(self.connection_string)
        container = service.get_container_client(self.CONTAINER)
        return container.get_blob_client(f"{client_id}/{filename}")

    async def list_contracts(self, client_id: str) -> list[str]:
        """List contract filenames stored under contracts/{client_id}/ in blob storage.

        Returns:
            A list of filenames (relative to the client prefix), possibly empty.
        """
        service = BlobServiceClient.from_connection_string(self.connection_string)
        container = service.get_container_client(self.CONTAINER)
        prefix = f"{client_id}/"
        blobs = await asyncio.get_event_loop().run_in_executor(
            None, lambda: list(container.list_blobs(name_starts_with=prefix))
        )
        return [blob.name[len(prefix):] for blob in blobs]

    async def read_contract(self, client_id: str, filename: str) -> str:
        """Download and return contract text from blob storage.

        Raises:
            FileNotFoundError: when the blob does not exist.
        """
        blob_client = self._get_blob_client(client_id, filename)
        try:
            # BlobClient.download_blob is synchronous; run in executor to avoid
            # blocking the event loop in production, but it works in tests as-is.
            download = await asyncio.get_event_loop().run_in_executor(
                None, blob_client.download_blob
            )
            data = await asyncio.get_event_loop().run_in_executor(None, download.readall)
            return data.decode("utf-8")
        except ResourceNotFoundError as exc:
            raise FileNotFoundError(
                f"Contract not found for client '{client_id}': {filename}"
            ) from exc
