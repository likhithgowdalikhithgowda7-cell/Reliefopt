"""Application configuration settings for ReliefOpt backend."""

from typing import List, Optional
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Central configuration for ReliefOpt FastAPI application."""

    PROJECT_NAME: str = "ReliefOpt API"
    PROJECT_DESCRIPTION: str = (
        "Backend API for ReliefOpt - Smart Emergency Relief Supply Distribution System"
    )
    VERSION: str = "1.0.0"
    STAGE: str = "Operational (v1.0.0)"
    ENVIRONMENT: str = "development"

    # Database configuration (PostgreSQL via psycopg v3)
    DATABASE_URL: str = (
        "postgresql+psycopg://localhost:5432/reliefopt_db"
    )
    TEST_DATABASE_URL: str = (
        "postgresql+psycopg://localhost:5432/reliefopt_test_db"
    )

    # Server configuration
    HOST: str = "127.0.0.1"
    PORT: int = 8000

    # External Weather & Disaster API configuration
    OPEN_METEO_API_URL: str = "https://api.open-meteo.com/v1/forecast"
    NDMA_SACHET_RSS_URL: str = "https://sachet.ndma.gov.in/cap_public_website/rss/rss_india.xml"
    NDMA_SACHET_CA_BUNDLE: Optional[str] = None
    NASA_EONET_API_URL: str = "https://eonet.gsfc.nasa.gov/api/v3/events"
    DISASTER_POLL_INTERVAL_SECONDS: int = 900
    DISASTER_POLL_ENABLED: bool = True
    DISASTER_POLL_SCENARIOS: str = "india_real_world"
    EXTERNAL_API_TIMEOUT_SECONDS: float = 10.0

    @property
    def disaster_poll_scenario_list(self) -> List[str]:
        """Return configured target scenario IDs for automatic disaster polling."""
        items = [s.strip() for s in self.DISASTER_POLL_SCENARIOS.split(",") if s.strip()]
        return items or ["india_real_world"]

    # Cross-Origin Resource Sharing (CORS)
    # Allows React Vite development server (default port 5173) to communicate with FastAPI
    ALLOWED_ORIGINS: str = (
        "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000"
    )

    @property
    def cors_origins(self) -> List[str]:
        """Return allowed origins as a parsed list of clean URLs."""
        return [
            origin.strip()
            for origin in self.ALLOWED_ORIGINS.split(",")
            if origin.strip()
        ]

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )


# Singleton settings instance
settings = Settings()
