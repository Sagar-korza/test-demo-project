"""LLM-based billing rule extractor using the Anthropic Claude API."""
from __future__ import annotations

import asyncio
import json

import anthropic

from contract_extractor.models import ExtractionResult

_SYSTEM_PROMPT = """\
You are a billing-rule extraction engine for professional services contracts.

Your job: read a contract excerpt and return a JSON object that exactly matches
the following schema (all fields shown; use null for absent values):

{
  "client_id": "<string — pass through the client_id you are given>",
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
  ]
}

Rules:
- Extract every distinct service mentioned, even if it is out-of-scope or excluded.
- Set `in_scope: false` for services described as out-of-scope, excluded, or requiring
  separate approval.
- Set `excluded: true` for services described as "expressly excluded" or equivalent.
- Set `low_confidence: true` and populate `confidence_note` when contract language is
  ambiguous, contradictory, or does not clearly specify a value.
- For tiered pricing, emit one rule per tier; include threshold info in `confidence_note`.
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

        response = await asyncio.get_event_loop().run_in_executor(
            None,
            lambda: self._client.messages.create(
                model=self.model,
                max_tokens=4096,
                system=self._build_system_prompt(),
                messages=[{"role": "user", "content": user_message}],
            ),
        )

        raw_text: str = response.content[0].text.strip()

        try:
            data = json.loads(raw_text)
        except json.JSONDecodeError as exc:
            raise ValueError(
                f"Failed to parse LLM response as JSON: {exc}\nRaw response: {raw_text!r}"
            ) from exc

        # Ensure client_id is carried through even if the LLM omits it
        data.setdefault("client_id", client_id)
        return ExtractionResult.model_validate(data)
