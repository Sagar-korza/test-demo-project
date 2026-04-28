"""FastAPI application for the contract billing rule extractor."""
from __future__ import annotations

import os

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from contract_extractor.extractor import BillingExtractor
from contract_extractor.models import ExtractionResult
from contract_extractor.storage import StorageService


class ExtractRequest(BaseModel):
    filename: str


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

    @app.get("/contracts/{client_id}", response_model=list[str])
    async def list_contracts(client_id: str) -> list[str]:
        return await storage.list_contracts(client_id)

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
