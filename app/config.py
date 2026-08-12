from pathlib import Path
from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    # App
    app_env: str = "development"
    debug: bool = True
    app_host: str = "0.0.0.0"
    app_port: int = 8000

    # Database
    database_url: str = "sqlite+aiosqlite:///./data/tutor_bot.db"

    # WhatsApp
    whatsapp_verify_token: str = "dev_verify_token"
    whatsapp_access_token: str = ""
    whatsapp_phone_number_id: str = ""
    whatsapp_api_version: str = "v20.0"
    whatsapp_app_secret: str = ""

    # OpenRouter
    openrouter_api_key: str = ""
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    classifier_model: str = "nvidia/nemotron-3-ultra-550b-a55b:free"

    # Redis
    redis_url: str = "redis://localhost:6379/0"

    # Admin
    admin_api_key: str = "dev_admin_key"

    # Webhook
    webhook_base_url: str = "http://localhost:8000"

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = False


@lru_cache()
def get_settings() -> Settings:
    return Settings()


settings = get_settings()

# Ensure data directory exists
Path("./data").mkdir(exist_ok=True)