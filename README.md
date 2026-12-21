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