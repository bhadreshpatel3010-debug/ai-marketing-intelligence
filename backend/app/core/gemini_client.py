from functools import lru_cache
from typing import AsyncGenerator, Type, TypeVar

from google import genai
from google.genai import types
from pydantic import BaseModel
from pydantic_settings import BaseSettings, SettingsConfigDict
from tenacity import retry, stop_after_attempt, wait_exponential

T = TypeVar("T", bound=BaseModel)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    APP_NAME: str = "AI Marketing Intelligence Platform"
    GEMINI_API_KEY: str
    DATABASE_URL: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/marketing_ai"
    JWT_SECRET: str = "change-this-in-production-to-a-long-random-secret"
    JWT_ALGORITHM: str = "HS256"
    MQTT_BROKER: str = "localhost"
    MQTT_PORT: int = 1883

    # Free-tier Google Gemini model routing
    REASONING_MODEL: str = "gemini-3.8-flash"
    FAST_MODEL: str = "gemini-3.5-flash-lite"
    EMBEDDING_MODEL: str = "gemini-embedding-2"
    EMBEDDING_DIM: int = 768


@lru_cache
def get_settings() -> Settings:
    return Settings()


class GeminiService:
    """Centralized wrapper around the official google-genai SDK with free-tier safeguards."""

    def __init__(self, settings: Settings | None = None):
        self.settings = settings or get_settings()
        self.client = genai.Client(api_key=self.settings.GEMINI_API_KEY)

    @retry(stop=stop_after_attempt(4), wait=wait_exponential(multiplier=1.5, min=2, max=15))
    async def generate_structured(
        self,
        prompt: str,
        schema: Type[T],
        system_instruction: str = "",
        use_fast_model: bool = False,
        temperature: float = 0.1,
    ) -> T:
        """Generates validated Pydantic JSON output using Gemini Structured Outputs."""
        model = self.settings.FAST_MODEL if use_fast_model else self.settings.REASONING_MODEL
        response = await self.client.aio.models.generate_content(
            model=model,
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=system_instruction,
                response_mime_type="application/json",
                response_schema=schema,
                temperature=temperature,
            ),
        )
        return schema.model_validate_json(response.text)

    @retry(stop=stop_after_attempt(4), wait=wait_exponential(multiplier=1.5, min=2, max=15))
    async def generate_text(
        self,
        prompt: str,
        system_instruction: str = "",
        use_fast_model: bool = False,
        temperature: float = 0.4,
    ) -> str:
        """Generates standard text responses asynchronously."""
        model = self.settings.FAST_MODEL if use_fast_model else self.settings.REASONING_MODEL
        response = await self.client.aio.models.generate_content(
            model=model,
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=system_instruction,
                temperature=temperature,
            ),
        )
        return response.text or ""

    async def stream_text(
        self,
        prompt: str,
        system_instruction: str = "",
    ) -> AsyncGenerator[str, None]:
        """Streams tokens for real-time SSE Copilot responses."""
        stream = await self.client.aio.models.generate_content_stream(
            model=self.settings.REASONING_MODEL,
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=system_instruction,
                temperature=0.3,
            ),
        )
        async for chunk in stream:
            if chunk.text:
                yield chunk.text

    @retry(stop=stop_after_attempt(4), wait=wait_exponential(multiplier=1.5, min=2, max=15))
    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """Generates 768-dim vectors for pgvector storage and retrieval."""
        if not texts:
            return []
        result = await self.client.aio.models.embed_content(
            model=self.settings.EMBEDDING_MODEL,
            contents=texts,
            config=types.EmbedContentConfig(
                output_dimensionality=self.settings.EMBEDDING_DIM
            ),
        )
        return [emb.values for emb in result.embeddings]


@lru_cache
def get_gemini_service() -> GeminiService:
    return GeminiService()
