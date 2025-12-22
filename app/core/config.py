"""
Core configuration module for GLPI-Teams Integration.
Uses pydantic-settings for environment variable management.
"""

from functools import lru_cache
from typing import List, Optional
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field, field_validator


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore"
    )

    # Application
    app_name: str = "glpi-teams-integration"
    app_env: str = "development"
    debug: bool = False
    log_level: str = "INFO"

    # Server
    host: str = "0.0.0.0"
    port: int = 8000
    workers: int = 4

    # GLPI Configuration
    glpi_url: str = Field(default="", description="GLPI instance URL")
    glpi_base_url: Optional[str] = Field(default=None, description="GLPI instance URL (alias)")
    glpi_app_token: str = Field(..., description="GLPI App Token")
    glpi_user_token: Optional[str] = Field(None, description="GLPI User Token")
    glpi_username: Optional[str] = None
    glpi_password: Optional[str] = None

    @property
    def glpi_api_url(self) -> str:
        """Get GLPI URL (supports both GLPI_URL and GLPI_BASE_URL)."""
        return self.glpi_base_url or self.glpi_url

    # Azure Bot Service (optional for GLPI-only testing)
    microsoft_app_id: str = Field(default="", description="Microsoft App ID")
    microsoft_app_password: str = Field(default="", description="Microsoft App Password")
    microsoft_tenant_id: str = Field(default="", description="Azure Tenant ID")
    bot_endpoint: str = Field(default="", description="Bot messaging endpoint URL")

    # Microsoft Graph API
    graph_client_id: Optional[str] = None
    graph_client_secret: Optional[str] = None
    graph_tenant_id: Optional[str] = None

    # Database
    database_url: str = Field(
        "postgresql+asyncpg://postgres:postgres@localhost:5432/glpi_teams",
        description="Async database URL"
    )
    database_url_sync: str = Field(
        "postgresql://postgres:postgres@localhost:5432/glpi_teams",
        description="Sync database URL for migrations"
    )

    # Redis
    redis_url: str = "redis://localhost:6379/0"

    # n8n Integration
    n8n_enabled: bool = False
    n8n_webhook_url: Optional[str] = None
    n8n_api_key: Optional[str] = None

    # Security
    secret_key: str = Field(default="change-this-in-production", description="Secret key for JWT")
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    cors_origins: str = "https://teams.microsoft.com"

    # Polling
    glpi_poll_interval_seconds: int = 60
    enable_glpi_polling: bool = True

    # Feature Flags
    enable_attachments: bool = True
    enable_proactive_notifications: bool = True
    enable_agent_dashboard: bool = True

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, v: str) -> str:
        return v

    @property
    def cors_origins_list(self) -> List[str]:
        """Return CORS origins as a list."""
        return [origin.strip() for origin in self.cors_origins.split(",")]

    @property
    def is_production(self) -> bool:
        """Check if running in production."""
        return self.app_env.lower() == "production"


@lru_cache()
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()


# Global settings instance
settings = get_settings()
