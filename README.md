# AI Customer Support Platform

A portfolio-grade **AI Customer Support Platform for E-Commerce** built with **Python, FastAPI, Aiogram v3, PostgreSQL, SQLAlchemy (async), Alembic, Docker**, and a clean **Light/Dark SaaS Admin Dashboard**.

Store owners connect their product catalog and FAQ knowledge base. Customers chat through Telegram (or the built-in web simulator), while the AI classifies intent, retrieves live facts from the database, validates every price and stock claim against anti-hallucination guardrails, and escalates anything uncertain to a human manager.

> **Core Engineering Guarantee:** The AI **never invents prices, stock counts, or availability**. Every number in an assistant reply is validated against the retrieved database records. Unverified outputs are discarded and replaced with deterministic DB facts.

---

## Architecture & Message Flow

```mermaid
flowchart LR
    User["Customer (Telegram / Web Sim)"] --> Channel["Aiogram Bot / FastAPI"]
    Channel --> Engine["SupportEngine"]
    Engine -->|"1. Classify Intent"| LLM["LLM Provider\n(OpenAI / Gemini / Mock)"]
    Engine -->|"2. Retrieve Facts"| DB[("PostgreSQL\nProducts & FAQ")]
    Engine -->|"3. Generate Grounded Reply"| LLM
    LLM --> Guard["GuardrailsValidator\n(Price & Stock Check)"]
    Guard -->|"Valid"| Save["Persist History"]
    Guard -->|"Hallucination / LLM Error"| Fallback["Deterministic DB Facts"]
    Fallback --> Save
    Engine -->|"No Match / Refund / Human"| Escalate["Create Escalation +\nTelegram Manager Alert"]
    Save --> Dashboard["SaaS Admin Dashboard\n(Overview · Inbox · Catalog)"]
```

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the full ERD, sequence diagram, and error-handling matrix.

---

## Key Features

- **Telegram Bot (Aiogram v3):** Handles `/start`, `/catalog`, `/human`, `/help`, and natural-language customer questions with typing indicators, persistent reply keyboard, and resilient error middleware.
- **Anti-Hallucination Guardrails:** Live DB-configurable toggles (`strict_price_grounding`, `strict_stock_grounding`, `auto_escalate_low_confidence`, `escalate_refund_requests`, `fallback_on_llm_error`).
- **Multi-Provider LLM Layer:** Supports OpenAI-compatible APIs (OpenAI, Groq, OpenRouter, vLLM), Google Gemini REST API, and a **zero-key Demo Mode** for instant evaluation.
- **Human Escalation Workflow:** Automatic escalations for unmatched queries, high-priority refund requests, order-status lookups, and explicit manager requests, with optional Telegram manager chat alerts.
- **SaaS Admin Dashboard:** Built-in web UI inspired by modern support studios, with **Light & Dark theme toggle**:
  - **Overview:** KPI cards, 7-day SVG volume chart, intent distribution bars, live guardrail toggles, and recent conversations.
  - **Unified Inbox:** Split-pane threads with inline **grounded product cards** (SKU, price, stock status) and human manager replies.
  - **Escalations Queue:** Priority badges, status tracking, manager notes, and inbox deep-links.
  - **Product Catalog & FAQ:** Full CRUD with live search and stock filters.
  - **Test AI Chat Drawer:** Interactive sandbox with one-click prompts and an expandable **AI Grounding Inspector**.
- **Database Migrations & Seeding:** Async SQLAlchemy 2.0 ORM, Alembic migrations, and idempotent **Acme Sneakers** demo seeder.

---

## Tech Stack

| Technology | Role |
| --- | --- |
| **Python 3.12** | Core language |
| **FastAPI** | Async REST API & static dashboard host |
| **Aiogram v3** | Telegram bot framework |
| **PostgreSQL 16** | Production database (SQLite supported for zero-config local demo/tests) |
| **SQLAlchemy 2.0 (async)** | ORM & portable async queries |
| **Alembic** | Schema migrations |
| **LLM API (OpenAI / Gemini)** | Intent classification & grounded answer generation |
| **Docker & Compose** | Containerized deployment (`db`, `api`, `bot`) |
| **Pytest + Ruff** | Automated testing & linting |

---

## Quickstart

### Option 1: Docker Compose (PostgreSQL + API + Bot)

```bash
cp .env.example .env
# Optional: set TELEGRAM_BOT_TOKEN, MANAGER_CHAT_ID, and LLM_API_KEY
docker compose up --build
```

- **Admin Dashboard:** http://localhost:8000
- **Interactive API Docs (Swagger):** http://localhost:8000/docs

### Option 2: Local Zero-Config Demo (SQLite + Mock Grounded LLM)

No API keys or Docker required:

```bash
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt

uvicorn app.main:app --reload
```

On first start with SQLite, the app automatically creates tables and seeds the **Acme Sneakers** demo catalog (8 products including low-stock and out-of-stock SKUs), 8 FAQ policies, 5 guardrails, and sample inbox threads.

---

## REST API Overview

| Method | Endpoint | Description |
| --- | --- | --- |
| `GET` | `/api/health` | DB connectivity, active LLM provider, demo/Telegram status |
| `GET` | `/api/analytics/overview` | KPI metrics, 7-day volume series, intent distribution |
| `GET / PATCH` | `/api/guardrails` · `/{key}` | View and toggle live anti-hallucination policies |
| `GET / POST` | `/api/products` | List/filter or create catalog products (SKU conflict -> 409) |
| `GET / PUT / DELETE` | `/api/products/{id}` | Manage individual product records |
| `GET / POST` | `/api/faq` | List/search or create FAQ entries |
| `PUT / DELETE` | `/api/faq/{id}` | Update or delete FAQ entries |
| `GET` | `/api/conversations` | Filterable list of customer conversations |
| `GET` | `/api/conversations/{id}` | Full thread with resolved grounded product cards |
| `POST` | `/api/conversations/{id}/reply` | Send a human manager reply |
| `PATCH` | `/api/conversations/{id}/status` | Update status (`open`, `escalated`, `resolved`) |
| `GET / PATCH` | `/api/escalations` · `/{id}` | Review and resolve manager escalations |
| `POST` | `/api/chat/simulate` | Run the full grounded AI pipeline from the dashboard |

---

## Tests & Linting

```bash
pytest -v
ruff check app tests
```

Tests run against an in-memory async SQLite database with scripted LLM doubles (no external API keys required) and cover:
- Guardrail price/stock verification & out-of-stock contradiction blocking
- Support engine grounding, hallucination interception, escalation rules, and LLM outage fallback
- Full FastAPI CRUD, error responses (`404`, `409`, `422`), chat simulation, and analytics
- Aiogram bot command handlers and error-handling middleware

---

## License

MIT — see [LICENSE](LICENSE).
