"""Application configuration."""

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

_PROJECT_ROOT = Path(__file__).resolve().parents[2]
_BACKEND_ROOT = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(
            str(_PROJECT_ROOT / ".env"),
            str(_BACKEND_ROOT / ".env"),
            ".env",
        ),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    database_url: str = "sqlite:///./data/armoriq.db"
    backend_host: str = "0.0.0.0"
    backend_port: int = 8000
    approval_ttl_seconds: int = 300
    default_token_budget: int = 50000
    policy_default_effect: str = "deny"
    api_token: str = ""
    allow_stdio_registration: bool = False
    mcp_tool_timeout_seconds: float = 30.0
    mcp_reconnect_max_attempts: int = 3
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"


settings = Settings()
