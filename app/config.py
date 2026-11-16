"""Application configuration using environment variables."""
from pydantic_settings import BaseSettings

DEFAULT_SECRET = "CHANGE_THIS_TO_A_LONG_RANDOM_SECRET_KEY_IN_PRODUCTION"


class Settings(BaseSettings):
    DATABASE_URL: str = "sqlite:///./medicare.db"
    JWT_SECRET_KEY: str = DEFAULT_SECRET
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    APP_ENV: str = "development"
    # Fill an EMPTY database with demo doctors/patients/appointments on startup.
    # Demo accounts have public passwords — only for demos, never real clinics.
    SEED_DEMO_DATA: bool = False
    # Live site: set this so the admin account doesn't use the public demo password
    ADMIN_PASSWORD: str = ""

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "extra": "ignore",
    }

    @property
    def db_url(self) -> str:
        """Hosts (Render/Neon/Heroku) give postgres:// — SQLAlchemy + psycopg3 needs postgresql+psycopg://"""
        url = self.DATABASE_URL
        for prefix in ("postgres://", "postgresql://"):
            if url.startswith(prefix):
                return "postgresql+psycopg://" + url[len(prefix):]
        return url


settings = Settings()

# SECURITY: refuse to run in production with the publicly-known default JWT key
if settings.APP_ENV == "production" and settings.JWT_SECRET_KEY == DEFAULT_SECRET:
    raise RuntimeError("Set JWT_SECRET_KEY env var to a long random value before running in production.")
# SECURITY: a live site must not keep the publicly-known demo admin password
if settings.APP_ENV == "production" and len(settings.ADMIN_PASSWORD) < 10:
    raise RuntimeError("Set ADMIN_PASSWORD env var (10+ characters) before running in production.")