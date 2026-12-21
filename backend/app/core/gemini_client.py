from functools import lru_cache
from typing import AsyncGenerator, Type, TypeVar

from google import genai
from google.genai import types
from pydantic import BaseModel
from tenacity import retry, stop_after_attempt, wait_exponential

from app.core.config import Settings, get_settings

T = TypeVar("T", bound=BaseModel)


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
