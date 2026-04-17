"""FastAPI application exposing the contract billing rule extraction endpoint."""
from __future__ import annotations

from fastapi import Depends, FastAPI, HTTPException

from .extractor import Extractor
from .models import ExtractionResult
from .storage import ContractNotFoundError, StorageService

app = FastAPI(
    title="Contract Billing Rule Extractor",
    description="Extracts structured billing rules from client engagement contracts.",
    version="0.1.0",
)


# ---------------------------------------------------------------------------
# Dependency providers — overridable in tests
# ---------------------------------------------------------------------------

def get_storage_service() -> StorageService:
    return StorageService()


def get_extractor() -> Extractor:
    return Extractor()


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@app.get("/health")
async def health_check() -> dict:
    return {"status": "ok"}


@app.post("/extract/{client_id}", response_model=ExtractionResult)
async def extract_billing_rules(
    client_id: str,
    storage: StorageService = Depends(get_storage_service),
    extractor: Extractor = Depends(get_extractor),
) -> ExtractionResult:
    """
    Read the first contract for *client_id* from blob storage,
    extract structured billing rules via Claude, and return the result.
    """
    filenames = await storage.list_contracts(client_id)
    if not filenames:
        raise HTTPException(
            status_code=404,
            detail=f"No contracts found for client '{client_id}'",
        )

    filename = filenames[0]
    try:
        contract_text = await storage.read_contract(client_id, filename)
    except ContractNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    return await extractor.extract(client_id, contract_text)
