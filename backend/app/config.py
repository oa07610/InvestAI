from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    supabase_url: str = ""
    supabase_key: str = ""
    anthropic_api_key: str = ""
    openai_api_key: str = ""
    google_api_key: str = ""
    brave_search_api_key: str = ""
    psx_api_url: str = ""
    enable_telegram_bot: bool = False
    persist_recommendations: bool = False
    telegram_bot_token: str = ""
    twilio_account_sid: str = ""
    twilio_auth_token: str = ""
    twilio_whatsapp_number: str = ""
    secret_key: str = "dev-secret"
    groq_api_key: str = ""
    alpha_vantage_api_key: str = ""

    # Deployment
    cors_origins: str = "*"  # comma-separated origins, or * for dev

    # Pipeline tuning
    brave_query_budget: int = 20
    universe_shortlist_size: int = 25
    cache_ttl_universe: int = 43200   # 12 hours
    cache_ttl_news: int = 3600        # 1 hour

    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[1] / ".env",
        extra="ignore",
    )


settings = Settings()
