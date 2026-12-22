# AI Marketing Intelligence

## Project structure

```text
ai-marketing-intelligence/
├── backend/
│   ├── pyproject.toml                 # Managed with `uv` (Python 3.12+)
│   ├── app/
│   │   ├── main.py                    # FastAPI entrypoint, CORS, lifespan events
│   │   ├── core/
│   │   │   ├── config.py              # Pydantic Settings (GEMINI_API_KEY, DB_URL)
│   │   │   ├── security.py            # JWT auth, OAuth2, RBAC role guards
│   │   │   └── gemini_client.py       # google-genai wrapper + 429 retry + model router
│   │   ├── db/
│   │   │   ├── session.py             # Async SQLAlchemy + pgvector setup
│   │   │   └── models.py              # Campaign, Lead, DocumentChunk, Telemetry models
│   │   ├── services/
│   │   │   ├── ingestion/
│   │   │   │   ├── doc_parser.py      # PDF, DOCX, CSV, Excel table-preserving loader
│   │   │   │   └── industrial_sync.py # MQTT / OPC UA bridge -> capacity metrics
│   │   │   ├── rag/
│   │   │   │   └── hybrid_search.py   # pgvector cosine + Postgres FTS (RRF fusion)
│   │   │   ├── analytics/
│   │   │   │   ├── text_to_sql.py     # Safe read-only SQL generator + validator
│   │   │   │   └── ml_scoring.py      # Deterministic LightGBM lead & segment scoring
│   │   │   └── agents/
│   │   │       └── supervisor.py      # LangGraph multi-tool workflow & streaming
│   │   └── api/v1/
│   │       ├── auth.py                # Login & token routes
│   │       ├── chat.py                # SSE streaming Copilot endpoint
│   │       ├── documents.py           # File upload & indexing status
│   │       ├── analytics.py           # KPI cards, lead scores & segment endpoints
│   │       └── content.py             # Brand-safe campaign copy generator
├── frontend/
│   ├── package.json                   # Next.js 16, React 19, Tailwind v4, shadcn/ui
│   └── src/
│       ├── app/
│       │   └── (dashboard)/
│       │       ├── page.tsx           # Executive Command Center (KPIs + Live Charts)
│       │       ├── copilot/page.tsx   # Split-screen AI Analyst + Dynamic Visuals
│       │       ├── leads/page.tsx     # Lead Scoring & Customer Segmentation Matrix
│       │       ├── studio/page.tsx    # Multi-channel AI Content Generator
│       │       └── knowledge/page.tsx # Document Upload + Industrial Telemetry Status
│       ├── components/
│       │   ├── ui/                    # shadcn/ui primitives
│       │   ├── charts/                # Recharts / shadcn chart components
│       │   └── copilot/               # Streaming message & inline chart renderer
│       └── lib/api.ts                 # Typed fetch & SSE stream consumer
├── docker-compose.yml                 # PostgreSQL (pgvector) + Mosquitto MQTT + Backend
├── .env.example                       # Safe template for GitHub
└── README.md                          # Architecture diagram & 1-command setup
```

## Overview

AI Marketing Intelligence is an enterprise analytics and campaign platform that combines conversational AI, retrieval-augmented generation (RAG), machine-learning lead scoring, text-to-SQL analytics, and industrial telemetry.

The backend exposes a FastAPI API and streams responses through server-sent events (SSE). It stores operational data in PostgreSQL with pgvector and listens to industrial capacity metrics over MQTT.

## Architecture

```text
Next.js Dashboard
       |
       | REST / SSE
       v
FastAPI (API v1)
       |
       +--> Gemini client + LangGraph agents
       +--> Hybrid RAG (pgvector + PostgreSQL FTS)
       +--> Text-to-SQL + LightGBM scoring
       +--> Document ingestion
       |
       +--> PostgreSQL / pgvector
       +--> Mosquitto MQTT
                    |
                    v
             Industrial telemetry
```

## Key features

- Executive dashboard with KPIs and live charts
- Streaming AI copilot with dynamic visual output
- Lead scoring and customer segmentation
- Multi-channel brand-safe campaign content generation
- PDF, DOCX, CSV, and Excel document indexing
- Hybrid semantic and full-text document search
- Read-only natural-language SQL analytics
- MQTT industrial telemetry ingestion
- JWT authentication and role-based access controls

## Prerequisites

- Docker and Docker Compose
- Python 3.12+
- `uv` for local backend dependency management
- Node.js 20+ and npm for the frontend
- A Google Gemini API key

## Environment configuration

Copy the example environment file:

```powershell
Copy-Item .env.example .env
```

Set at least these required values in `.env`:

```dotenv
GEMINI_API_KEY=your_google_gemini_api_key_here
JWT_SECRET=replace-with-a-long-random-secret
POSTGRES_USER=postgres
POSTGRES_PASSWORD=postgres
POSTGRES_DB=marketing_ai
```

The other available settings include Gemini model routing, database connection details, JWT configuration, and MQTT connection settings.

## Quick start with Docker

Start PostgreSQL, Mosquitto MQTT, and the FastAPI backend:

```powershell
docker compose up --build
```

The services are available at:

- Backend API: http://localhost:8000
- API documentation: http://localhost:8000/docs
- Health check: http://localhost:8000/health
- PostgreSQL: localhost:5432
- MQTT broker: localhost:1883

Stop all services:

```powershell
docker compose down
```

Remove PostgreSQL data when starting fresh:

```powershell
docker compose down -v
```

## Run the backend locally

```powershell
cd backend
uv sync
uv run uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

Make sure PostgreSQL and Mosquitto are running before starting the backend.

## Run the frontend locally

From the repository root:

```powershell
cd frontend
npm install
npm run dev
```

Open http://localhost:3000. The frontend is configured to communicate with the backend at http://localhost:8000.

## API endpoints

The API is organized under `/api/v1`:

| Area | Routes |
| --- | --- |
| Authentication | `/api/v1/auth` |
| AI copilot | `/api/v1/chat` |
| Documents | `/api/v1/documents` |
| Analytics | `/api/v1/analytics` |
| Campaign content | `/api/v1/content` |

Open `/docs` for interactive request and response documentation.

## Development

Run backend tests:

```powershell
cd backend
uv run pytest
```

Build the frontend:

```powershell
cd frontend
npm run build
```

## Security notes

- Never commit `.env` or real API keys.
- Replace the default JWT secret with a strong random value.
- Keep database and MQTT credentials outside source control.
- Review analytics SQL generation before enabling write operations; the application is designed for read-only Text-to-SQL workflows.



