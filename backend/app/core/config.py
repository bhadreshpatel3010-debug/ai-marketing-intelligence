from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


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
