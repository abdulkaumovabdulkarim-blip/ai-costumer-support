# Architecture & Engineering Design

This document details the internal architecture, database schema, grounding pipeline, and error-handling strategy of the **AI Customer Support Platform**.

---

## Database Schema (ERD)

All SQLAlchemy 2.0 models use portable column types compatible with both **PostgreSQL 16** (production/Docker) and **SQLite** (tests/local demo).

```mermaid
erDiagram
    CUSTOMERS ||--o{ CONVERSATIONS : starts
    CUSTOMERS ||--o{ ESCALATIONS : triggers
    CONVERSATIONS ||--o{ MESSAGES : contains
    CONVERSATIONS ||--o{ ESCALATIONS : generates

    PRODUCTS {
        int id PK
        string sku UK
        string name
        string category
        text description
        numeric price
        string currency
        int stock_quantity
        string sizes
        bool is_active
        datetime created_at
        datetime updated_at
    }

    FAQ_ITEMS {
        int id PK
        string category
        string question
        text answer
        string keywords
        bool is_active
        datetime created_at
        datetime updated_at
    }

    CUSTOMERS {
        int id PK
        string external_id UK
        string channel
        string username
        string full_name
        datetime created_at
        datetime last_seen_at
    }

    CONVERSATIONS {
        int id PK
        int customer_id FK
        string status
        string handler_type
        string last_intent
        string subject
        datetime created_at
        datetime updated_at
    }

    MESSAGES {
        int id PK
        int conversation_id FK
        string sender_role
        text content
        string detected_intent
        float confidence
        text grounded_product_ids
        text grounded_faq_ids
        bool was_fallback
        int latency_ms
        datetime created_at
    }

    ESCALATIONS {
        int id PK
        int conversation_id FK
        int customer_id FK
        string reason
        text trigger_message
        string status
        string priority
        text manager_notes
        bool notified_telegram
        datetime created_at
        datetime resolved_at
    }

    GUARDRAIL_SETTINGS {
        int id PK
        string key UK
        string label
        string description
        bool enabled
        datetime updated_at
    }
```

---

## Grounded AI Pipeline (Sequence)

```mermaid
sequenceDiagram
    participant C as Customer
    participant CH as Telegram Bot / Web Sim
    participant SE as SupportEngine
    participant LLM as LLMProvider
    participant DB as PostgreSQL / SQLite
    participant GV as GuardrailsValidator
    participant MN as ManagerNotifier

    C->>CH: "How much is CloudRunner Pro?"
    CH->>SE: handle_message(...)
    SE->>DB: Upsert customer, conversation & save customer message
    SE->>DB: Load active guardrail flags & last 6 messages
    SE->>LLM: classify_intent(message, history)
    LLM-->>SE: IntentResult(product_inquiry, 0.92)
    SE->>DB: Keyword-ranked search on products & faq_items
    DB-->>SE: [CloudRunner Pro: $149.00, stock=18]
    SE->>LLM: generate_grounded_reply(message, facts)
    LLM-->>SE: Candidate reply text
    SE->>GV: validate_reply(candidate, products, faqs)
    alt Valid & grounded
        GV-->>SE: GuardrailResult(is_valid=True)
    else Unverified price/stock or contradiction
        GV-->>SE: GuardrailResult(is_valid=False, reasons)
        SE->>GV: build_deterministic_fallback(products, faqs)
        GV-->>SE: Exact DB-formatted reply (was_fallback=True)
    end
    SE->>DB: Save assistant message with cited product IDs & latency
    opt Escalation required
        SE->>DB: Insert Escalation & mark conversation escalated
        SE->>MN: notify_escalation(...)
    end
    SE-->>CH: SupportReply
    CH-->>C: Final verified answer
```

---

## Error-Handling & Graceful Degradation Matrix

| Failure Mode | System Response | User Impact |
| --- | --- | --- |
| LLM API timeout / HTTP error during intent classification | Falls back to bilingual EN/RU rule-based classifier (`classify_with_rules`). | Seamless classification; logged as fallback. |
| LLM API timeout / HTTP error during reply generation | If `fallback_on_llm_error` is enabled, sends deterministic DB facts; otherwise creates an escalation ticket. | Zero fabricated facts; accurate prices/stock still delivered. |
| LLM hallucinates a price or stock count | `GuardrailsValidator` rejects candidate reply and replaces it with `build_deterministic_fallback`. | Customer always receives exact database values. |
| LLM claims an out-of-stock item is "in stock" | Contradiction guard detects mismatch (`stock_quantity == 0`) and swaps reply for verified DB facts. | Prevents selling unavailable inventory. |
| No matching product or FAQ in database | `auto_escalate_low_confidence` creates an `Escalation`, notifies manager, and avoids guessing. | Honest handoff to a human support manager. |
| Telegram `MANAGER_CHAT_ID` / token missing or unreachable | `ManagerNotifier` logs warning and returns `False` without raising. | Escalation is still stored in DB and shown in dashboard. |
| `TELEGRAM_BOT_TOKEN` unset on bot startup | `app/bot/main.py` logs setup instructions and exits cleanly (`code 0`). | Docker stack stays healthy in demo mode. |
| Duplicate SKU on `POST /api/products` | Raises `ConflictError` -> uniform JSON `409` payload. | Clean error toast in dashboard & predictable API contract. |
| Invalid request payload (e.g., negative price) | Global `RequestValidationError` handler returns uniform JSON `422`. | Structured error `{error: {code, message, details}}`. |
| Unhandled exception in FastAPI or Aiogram | FastAPI logs stack trace and returns JSON `500`; Aiogram `ErrorHandlingMiddleware` sends a friendly fallback telling users about `/human`. | No silent crashes or leaked tracebacks. |

---

## Folder Structure

```text
app/
├── api/
│   ├── deps.py              # Optional X-API-Key auth & DI factories
│   ├── errors.py            # Uniform JSON error handlers
│   └── routes/              # health, products, faq, conversations, escalations, chat, analytics
├── bot/
│   ├── handlers.py          # Aiogram commands & message routing
│   ├── main.py              # Polling entrypoint
│   └── middlewares.py       # DB session & error-handling middleware
├── db/
│   ├── models.py            # SQLAlchemy 2.0 ORM schema (7 tables)
│   ├── seed.py              # Idempotent Acme Sneakers demo seeder
│   └── session.py           # Portable async engine/session factory
├── repositories/            # Data access & tokenized catalog/FAQ search
├── schemas/                 # Pydantic v2 request/response schemas
├── services/
│   ├── guardrails.py        # Price/stock validator & deterministic fallback
│   ├── llm.py               # OpenAI-compatible, Gemini & Mock providers
│   ├── notifier.py          # Telegram manager escalation alerts
│   └── support_engine.py    # End-to-end orchestration pipeline
├── static/                  # Light/Dark SaaS Admin Dashboard (HTML/CSS/JS)
├── config.py                # Pydantic BaseSettings
├── logging_config.py        # Structured stdout logging
└── main.py                  # FastAPI app factory & lifespan
alembic/                     # Database migrations
docs/ARCHITECTURE.md         # This document
tests/                       # Unit & integration tests (pytest-asyncio)
```
