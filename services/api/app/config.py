from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "Crochet Pattern API"
    analysis_provider: str = "codex"  # codex, auto, deterministic
    codex_proxy_url: str = "http://127.0.0.1:8788"
    codex_timeout_seconds: float = 125
    codex_model_id: str = "gpt-5.6-sol"
    codex_reasoning_effort: str = "medium"
    technique_library_enabled: bool = True
    api_cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    max_upload_bytes: int = 15 * 1024 * 1024

    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.api_cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
