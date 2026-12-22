import asyncio
import contextlib
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1 import analytics, auth, chat, content, documents
from app.core.config import get_settings
from app.db.session import init_db
from app.services.ingestion.industrial_sync import run_mqtt_telemetry_listener

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)
settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initializes PostgreSQL + pgvector and starts the async MQTT industrial bridge."""
    logger.info("Starting %s...", settings.APP_NAME)
    await init_db()
    mqtt_task = asyncio.create_task(run_mqtt_telemetry_listener())
    yield
    mqtt_task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await mqtt_task
    logger.info("Shutdown complete.")


app = FastAPI(
    title=settings.APP_NAME,
    version="0.1.0",
    description="AI Marketing Intelligence Platform with Hybrid RAG, Text-to-SQL, ML Lead Scoring, and Industrial MQTT Telemetry.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount v1 modular routers
API_PREFIX = "/api/v1"
app.include_router(auth.router, prefix=API_PREFIX)
app.include_router(chat.router, prefix=API_PREFIX)
app.include_router(documents.router, prefix=API_PREFIX)
app.include_router(analytics.router, prefix=API_PREFIX)
app.include_router(content.router, prefix=API_PREFIX)


@app.get("/health", tags=["System"])
async def health_check():
    return {
        "status": "healthy",
        "app": settings.APP_NAME,
        "models": {
            "reasoning": settings.REASONING_MODEL,
            "fast": settings.FAST_MODEL,
            "embedding": settings.EMBEDDING_MODEL,
        },
    }
