"""Application configuration loaded from environment variables."""

import os
from functools import lru_cache
from dotenv import load_dotenv

load_dotenv()


class Settings:
    """Central settings object for WARROOM AI."""

    def __init__(self) -> None:
        self.demo_mode: bool = os.getenv("WARROOM_DEMO_MODE", "true").lower() == "true"
        self.env: str = os.getenv("WARROOM_ENV", "development")
        self.log_level: str = os.getenv("LOG_LEVEL", "INFO")
        self.backend_host: str = os.getenv("BACKEND_HOST", "127.0.0.1")
        self.backend_port: int = int(os.getenv("BACKEND_PORT", "8000"))
        self.database_url: str = os.getenv("DATABASE_URL", "sqlite:///./warroom.db")
        self.llm_provider: str = os.getenv("LLM_PROVIDER", "none")
        self.llm_api_key: str = os.getenv("LLM_API_KEY", "")
        self.llm_model: str = os.getenv("LLM_MODEL", "")
        self.llm_base_url: str = os.getenv("LLM_BASE_URL", "")
        self.coc_api_token: str = os.getenv("COC_API_TOKEN", "")

    @property
    def llm_configured(self) -> bool:
        return bool(self.llm_api_key and self.llm_provider.lower() != "none")

    @property
    def coc_api_configured(self) -> bool:
        return bool(self.coc_api_token)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
