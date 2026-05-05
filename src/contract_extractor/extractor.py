"""LLM-based billing rule extractor using the Anthropic Claude API."""
from __future__ import annotations

import asyncio
import json

import anthropic
from pydantic import ValidationError

from contract_extractor.models import ExtractionResult

_SYSTEM_PROMPT = """\
You are a billing-rule extraction engine for professional services contracts.

Your job: read a contract excerpt and return a JSON object that exactly matches
the following schema (all fields shown; use null for absent values):

{
  "client_id": "<string — pass through the client_id you are given>",
  "scope": {
    "included_services": ["<service name>", ...],
    "excluded_services": ["<service name>", ...],
    "out_of_scope_triggers": ["<condition string>", ...],
    "billing_frequency": "<monthly|quarterly|annual|null>",
    "payment_terms": "<e.g. net-30|null>"
  },
  "rules": [
    {
      "service": "<service name>",
      "rate": <number | null>,
      "rate_unit": "<hourly|monthly|quarterly|annual|fixed|null>",
      "fee_type": "<fixed|variable|tiered|null>",
      "annual_cap": <number | null>,
      "monthly_cap": <number | null>,
      "hour_cap": <number | null>,
      "in_scope": <true | false>,
      "excluded": <true | false>,
      "trigger": "<condition string | null>",
      "low_confidence": <true | false>,
      "confidence_note": "<explanation | null>"
    }
  ],
  "rate_schedules": [
    {
      "service": "<service name>",
      "flat_rate": <number | null>,
      "rate_unit": "<hourly|monthly|quarterly|annual|fixed|null>",
      "tiers": [
        {"from": <number>, "to": <number | null>, "rate": <number>}
      ]
    }
  ]
}

Rules:
- Extract every distinct service mentioned, even if it is out-of-scope or excluded.
- Populate `scope` with services explicitly listed as in-scope or excluded, and any
  conditions (triggers) that activate out-of-scope billing.
- Set `in_scope: false` for services described as out-of-scope, excluded, or requiring
  separate approval.
- Set `excluded: true` for services described as "expressly excluded" or equivalent.
- Set `low_confidence: true` and populate `confidence_note` when contract language is
  ambiguous, contradictory, or does not clearly specify a value.
- For tiered pricing, populate `rate_schedules` with all tiers; also emit a summary rule
  in `rules` with `fee_type: "tiered"`.
- Return ONLY valid JSON — no markdown fences, no commentary.
"""


class BillingExtractor:
    """Extracts structured billing rules from contract text using Claude."""

    DEFAULT_MODEL = "claude-sonnet-4-6"

    def __init__(self, api_key: str, model: str | None = None) -> None:
        self.api_key = api_key
        self.model = model or self.DEFAULT_MODEL
        self._client = anthropic.Anthropic(api_key=api_key)

    def _build_system_prompt(self) -> str:
        return _SYSTEM_PROMPT

    async def extract(self, client_id: str, contract_text: str) -> ExtractionResult:
        """Send contract text to Claude and return structured ExtractionResult.

        Raises:
            ValueError: if the LLM response cannot be parsed as valid JSON.
        """
        user_message = (
            f"client_id: {client_id}\n\nContract text:\n{contract_text}"
        )

        try:
            response = await asyncio.to_thread(
                lambda: self._client.messages.create(
                    model=self.model,
                    max_tokens=4096,
                    system=self._build_system_prompt(),
                    messages=[{"role": "user", "content": user_message}],
                )
            )
        except anthropic.RateLimitError as exc:
            raise ValueError(
                f"LLM rate limit exceeded — retry after back-off: {exc}"
            ) from exc
        except anthropic.APIError as exc:
            raise ValueError(f"LLM API error: {exc}") from exc

        text_blocks = [b for b in response.content if hasattr(b, "text")]
        if not text_blocks:
            raise ValueError(
                f"Unexpected LLM response structure: no text block found in content "
                f"(got {len(response.content)} block(s))"
            )
        raw_text: str = text_blocks[0].text.strip()

        try:
            data = json.loads(raw_text)
        except json.JSONDecodeError as exc:
            raise ValueError(
                f"Failed to parse LLM response as JSON: {exc}\nRaw response: {raw_text!r}"
            ) from exc

        # Always enforce caller's client_id — never trust LLM-supplied value
        data["client_id"] = client_id
        try:
            return ExtractionResult.model_validate(data)
        except ValidationError as exc:
            raise ValueError(
                f"LLM response failed schema validation: {exc}"
            ) from exc
