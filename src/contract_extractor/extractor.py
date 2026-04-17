"""LLM-based contract billing rule extractor using Claude (Anthropic)."""
from __future__ import annotations

import os
from typing import Any

import anthropic

from .models import BillingRule, ExtractionResult

# ---------------------------------------------------------------------------
# Claude tool definition — structured output via tool use
# ---------------------------------------------------------------------------

_EXTRACT_TOOL: dict[str, Any] = {
    "name": "extract_billing_rules",
    "description": (
        "Extract all billing rules from a client engagement contract. "
        "Return every service mentioned with its rate, unit, caps, scope status, "
        "and any out-of-scope triggers or exclusions."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "rules": {
                "type": "array",
                "description": "List of extracted billing rules",
                "items": {
                    "type": "object",
                    "properties": {
                        "service": {
                            "type": "string",
                            "description": "Name of the service",
                        },
                        "rate": {
                            "type": ["number", "null"],
                            "description": "Numeric rate amount",
                        },
                        "rate_unit": {
                            "type": ["string", "null"],
                            "enum": [
                                "hourly", "daily", "monthly", "quarterly",
                                "annual", "fixed", None,
                            ],
                            "description": "Unit for the rate",
                        },
                        "rate_type": {
                            "type": ["string", "null"],
                            "enum": ["hourly", "fixed", "tiered", None],
                            "description": "Type of rate structure",
                        },
                        "annual_cap": {
                            "type": ["number", "null"],
                            "description": "Annual fee cap in dollars",
                        },
                        "monthly_cap": {
                            "type": ["number", "null"],
                            "description": "Monthly fee cap in dollars",
                        },
                        "hour_cap": {
                            "type": ["number", "null"],
                            "description": "Hour cap per period",
                        },
                        "in_scope": {
                            "type": "boolean",
                            "description": (
                                "True if the service is within scope of this engagement"
                            ),
                        },
                        "excluded": {
                            "type": "boolean",
                            "description": (
                                "True if the service is expressly excluded"
                            ),
                        },
                        "trigger": {
                            "type": ["string", "null"],
                            "description": (
                                "Condition required before out-of-scope billing applies"
                            ),
                        },
                    },
                    "required": ["service", "in_scope", "excluded"],
                },
            }
        },
        "required": ["rules"],
    },
}

_SYSTEM_PROMPT = (
    "You are a specialist in analysing professional services engagement contracts. "
    "Extract every billing rule precisely and completely. "
    "Include all services whether in scope, out of scope, or expressly excluded. "
    "When contract language is ambiguous, extract what you can and note limitations. "
    "Return an empty rules list only when the document contains no billing information."
)


class Extractor:
    """Uses Claude to extract structured billing rules from contract text."""

    MODEL = "claude-sonnet-4-6"

    def __init__(self, api_key: str | None = None) -> None:
        key = api_key or os.environ.get("ANTHROPIC_API_KEY")
        if not key:
            raise ValueError(
                "An API key must be provided or set via ANTHROPIC_API_KEY"
            )
        self._client = anthropic.Anthropic(api_key=key)

    async def extract(self, client_id: str, contract_text: str) -> ExtractionResult:
        """Send contract_text to Claude and return a typed ExtractionResult."""
        response = self._client.messages.create(
            model=self.MODEL,
            max_tokens=4096,
            system=_SYSTEM_PROMPT,
            tools=[_EXTRACT_TOOL],
            tool_choice={"type": "any"},
            messages=[
                {
                    "role": "user",
                    "content": (
                        f"Extract all billing rules from the following contract:\n\n"
                        f"{contract_text}"
                    ),
                }
            ],
        )

        # Expect the model to call the tool
        if response.stop_reason != "tool_use" or not response.content:
            return ExtractionResult(
                client_id=client_id,
                rules=[],
                low_confidence=True,
                confidence_notes=(
                    "LLM did not return a structured tool response. "
                    "Contract language may be unreadable or non-standard."
                ),
            )

        tool_block = next(
            (b for b in response.content if b.type == "tool_use"), None
        )
        if tool_block is None:
            return ExtractionResult(
                client_id=client_id,
                rules=[],
                low_confidence=True,
                confidence_notes="No tool_use block found in LLM response.",
            )

        raw_rules: list[dict] = tool_block.input.get("rules", [])
        rules = [BillingRule(**r) for r in raw_rules]

        low_confidence = len(rules) == 0
        return ExtractionResult(
            client_id=client_id,
            rules=rules,
            low_confidence=low_confidence,
            confidence_notes=(
                "No billing rules could be extracted from the contract text."
                if low_confidence
                else None
            ),
        )
