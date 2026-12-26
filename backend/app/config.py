from pathlib import Path
from secrets import token_hex

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url

ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")

    app_env: str = "development"
    instance_id: str = "api-node-1"
    database_url: str = "sqlite+aiosqlite:///./krikbuzz.db"
    database_backend: str = "url"
    mysql_host: str = "127.0.0.1"
    mysql_port: int = 3306
    mysql_user: str = "root"
    mysql_password: str = ""
    mysql_database: str = "krikbuzz"
    postgres_migration_url: str = ""
    redis_url: str = ""
    jwt_secret_key: str = ""
    jwt_expire_minutes: int = 1440
    admin_seed_email: str = ""
    admin_seed_password: str = ""
    demo_match_id: str = "demo"
    simulator_enabled: bool = True
    simulator_interval_seconds: float = 6.0
    simulator_break_seconds: float = 15.0
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    llm_provider: str = "none"
    ask_match_provider: str = ""
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    groq_api_key: str = ""
    groq_model: str = "llama-3.3-70b-versatile"
    ai_timeout_seconds: float = 8.0

    @model_validator(mode="after")
    def validate_settings(self):
        if self.database_backend not in ("url", "mysql"):
            raise ValueError("DATABASE_BACKEND must be url or mysql")
        if self.database_backend == "mysql" and not self.mysql_password:
            raise ValueError("MYSQL_PASSWORD is required for MySQL")
        if not 1 <= self.mysql_port <= 65535:
            raise ValueError("MYSQL_PORT must be a valid port")
        if self.ask_match_provider not in ("", "none", "gemini", "groq"):
            raise ValueError("ASK_MATCH_PROVIDER must be none, gemini or groq")
        if self.app_env != "development" and (
            len(self.jwt_secret_key) < 32 or self.jwt_secret_key.startswith("replace-")
        ):
            raise ValueError("Set a strong JWT_SECRET_KEY outside development")
        if self.app_env.casefold() in ("production", "prod"):
            if self.database_backend != "url":
                raise ValueError("Production requires DATABASE_BACKEND=url")
            try:
                target_database = make_url(self.database_url)
            except Exception as exc:
                raise ValueError("Production requires a valid PostgreSQL DATABASE_URL") from exc
            if target_database.drivername != "postgresql+asyncpg":
                raise ValueError("Production DATABASE_URL must use postgresql+asyncpg")
            if not self.redis_url.startswith(("redis://", "rediss://")):
                raise ValueError("Production requires a Redis URL")
        if not self.jwt_secret_key or self.jwt_secret_key.startswith("replace-"):
            self.jwt_secret_key = token_hex(32)
        if bool(self.admin_seed_email) != bool(self.admin_seed_password):
            raise ValueError("Set both admin seed credentials or neither")
        if self.simulator_interval_seconds <= 0:
            raise ValueError("Simulator interval must be positive")
        if self.simulator_break_seconds < 0:
            raise ValueError("Simulator break must be non-negative")
        return self


settings = Settings()
