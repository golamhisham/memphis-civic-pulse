"""Configuration management for Memphis Civic Pulse."""

import os
import logging
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

logger = logging.getLogger(__name__)


class Config:
    """Application configuration."""

    # Database Configuration
    DB_HOST = os.getenv("DB_HOST", "localhost")
    DB_PORT = os.getenv("DB_PORT", "5432")
    DB_NAME = os.getenv("DB_NAME", "memphis_civic_pulse")
    DB_USER = os.getenv("DB_USER", "postgres")
    DB_PASSWORD = os.getenv("DB_PASSWORD", "")

    @property
    def database_url(self) -> str:
        """Construct SQLAlchemy database URL."""
        return (
            f"postgresql://{self.DB_USER}:{self.DB_PASSWORD}@"
            f"{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}"
        )

    # Socrata API Configuration
    SOCRATA_DOMAIN = os.getenv("SOCRATA_DOMAIN", "data.memphistn.gov")
    SOCRATA_DATASET_ID = os.getenv("SOCRATA_DATASET_ID", "5r9g-bwpp")
    SOCRATA_APP_TOKEN = os.getenv("SOCRATA_APP_TOKEN", None)

    # Ingestion Settings
    BATCH_SIZE = int(os.getenv("BATCH_SIZE", "1000"))
    MAX_RECORDS = os.getenv("MAX_RECORDS", None)

    # Logging
    LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")

    @classmethod
    def validate(cls) -> bool:
        """Validate required configuration."""
        required = ["DB_USER", "DB_NAME"]
        missing = [key for key in required if not os.getenv(key)]

        if missing:
            logger.warning(f"Missing configuration: {', '.join(missing)}")
            if not os.getenv("DB_PASSWORD"):
                logger.warning("DB_PASSWORD not set; connections may fail")

        return True
