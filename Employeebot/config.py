import logging
from pydantic_settings import BaseSettings, SettingsConfigDict

logger = logging.getLogger(__name__)


class Settings(BaseSettings):
    """
    Application settings loaded from environment variables or .env file.
    Raises a ValidationError at startup if any required variable is missing.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    neo4j_uri: str
    neo4j_username: str
    neo4j_password: str
    azure_openai_api_key: str
    azure_openai_endpoint: str
    azure_openai_deployment: str


def _load_settings() -> Settings:
    try:
        s = Settings()
        logger.info("Configuration loaded successfully")
        return s
    except Exception as e:
        logger.critical("Failed to load configuration — check your .env file: %s", e)
        raise


settings = _load_settings()
