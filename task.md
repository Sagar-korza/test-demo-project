## Task: Contract Billing Rule Extractor

### Context

This is the AI extraction piece — the foundation that all downstream tasks depend on. It handles the most interesting part of the POC: getting an LLM to understand messy contract language and produce structured billing rules.

### Objective

Build a service that accepts client engagement contracts (PDF/Markdown), extracts structured billing rules using an LLM (Azure OpenAI / Claude), and stores the results in Azure Blob Storage.

### Inputs

* A contract file (PDF or Markdown) pre-existing in Azurite at `contracts/{client_id}/{filename}`  
* Formats: Markdown

### Outputs

Structured JSON billing rules per client, containing:

- **Services in scope** — named services with descriptions  
- **Rate schedules** — hourly rates, fixed fees, tiered pricing per service  
- **Caps and limits** — annual/monthly fee caps, hour caps  
- **Exclusions** — services explicitly excluded or requiring separate approval  
- **Out-of-scope triggers** — conditions under which additional billing applies  
- **Billing frequency and terms** — monthly/quarterly, payment terms

### Example

**Contract input(Markdown):**

"Fund Administration services shall be billed at $250 per hour, capped at $50,000 per annum. Tax advisory services are out of scope and shall be billed separately at $400 per hour upon written client approval."

**Extracted output:**

```json
{
  "client_id": "jtc-client-001",
  "rules": [
    {
      "service": "Fund Administration",
      "rate": 250.00,
      "rate_unit": "hourly",
      "annual_cap": 50000.00,
      "in_scope": true
    },
    {
      "service": "Tax Advisory",
      "rate": 400.00,
      "rate_unit": "hourly",
      "annual_cap": null,
      "in_scope": false,
      "trigger": "written client approval required"
    }
  ]
}
```

### Technical Approach

- **Storage**: Azure Blob Storage (Azurite emulator in Docker for local dev/test)  
- **LLM**: Claude via API for extraction, with structured output (Pydantic models)  
- **API**: FastAPI endpoint — `POST /extract/{client_id}` triggers extraction, returns structured rules  
- **Models**: Pydantic v2 — `BillingRule`, `RateSchedule`, `ScopeDefinition`, `ExtractionResult`

### Docker Setup

```
services:
  azurite:
    image: mcr.microsoft.com/azure-storage/azurite
    ports:
      - "10000:10000"  # Blob
      - "10001:10001"  # Queue
  app:
    build: .
    depends_on:
      - azurite
    environment:
      - AZURE_STORAGE_CONNECTION_STRING=UseDevelopmentStorage=true
```

### Test Scenarios

| Scenario | Contract says | Expected extraction |
| :---- | :---- | :---- |
| Simple hourly rate | "$250/hr for Fund Admin" | service=Fund Administration, rate=250, unit=hourly |
| Fee cap | "capped at $50,000 per annum" | annual\_cap=50000 |
| Out-of-scope trigger | "Tax advisory billed separately upon approval" | in\_scope=false, trigger="approval required" |
| Tiered pricing | "First 100hrs at $200, thereafter $250" | Two rate entries with tier thresholds |
| Fixed fee | "Quarterly fixed fee of $15,000" | rate=15000, unit=quarterly, type=fixed |
| Exclusion | "Litigation support is expressly excluded" | service=Litigation Support, excluded=true |

### Acceptance Criteria

1. A contract file (PDF or Markdown) already exists in Azurite at `contracts/{client_id}/{filename}`  
2. `POST /extract/{client_id}` reads that file from blob storage and sends its contents to the LLM  
3. The LLM returns structured billing rules as typed Pydantic models  
4. The structured JSON is returned directly as the API response  
5. Handles malformed/ambiguous contract language gracefully (flags low-confidence extractions)

