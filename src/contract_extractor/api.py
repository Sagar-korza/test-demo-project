"""FastAPI application for the contract billing rule extractor."""
from __future__ import annotations

import os
import re

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, field_validator

from contract_extractor.extractor import BillingExtractor
from contract_extractor.models import ExtractionResult
from contract_extractor.storage import StorageService

_SAFE_FILENAME_RE = re.compile(r'^[\w][\w\-. ]*\.(md|pdf|txt)$')


class ExtractRequest(BaseModel):
    filename: str

    @field_validator("filename")
    @classmethod
    def filename_no_traversal(cls, v: str) -> str:
        if "\x00" in v:
            raise ValueError("filename must not contain null bytes")
        if ".." in v or v.startswith("/") or v.startswith("\\"):
            raise ValueError("filename must not contain path traversal sequences")
        if not _SAFE_FILENAME_RE.match(v):
            raise ValueError(
                "filename must be a plain file name with .md, .pdf, or .txt extension "
                "using only word characters, hyphens, dots, and spaces"
            )
        return v


def create_app(
    storage: StorageService | None = None,
    extractor: BillingExtractor | None = None,
) -> FastAPI:
    """Factory that builds the FastAPI app with injected dependencies."""
    if storage is None:
        conn_str = os.environ.get(
            "AZURE_STORAGE_CONNECTION_STRING", "UseDevelopmentStorage=true"
        )
        storage = StorageService(connection_string=conn_str)

    if extractor is None:
        api_key = os.environ.get("ANTHROPIC_API_KEY", "")
        extractor = BillingExtractor(api_key=api_key)

    app = FastAPI(title="Contract Billing Rule Extractor")

    @app.get("/health")
    async def health() -> dict:
        return {"status": "ok"}

    @app.post("/extract/{client_id}", response_model=ExtractionResult)
    async def extract(client_id: str, body: ExtractRequest) -> ExtractionResult:
        try:
            contract_text = await storage.read_contract(client_id, body.filename)
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

        try:
            result = await extractor.extract(
                client_id=client_id,
                contract_text=contract_text,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

        return result

    return app


# Runnable entry point
app = create_app()
