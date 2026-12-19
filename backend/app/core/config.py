from pathlib import Path
from urllib.parse import urlsplit

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError

BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="INVESTIQ_",
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        extra="ignore",
        hide_input_in_errors=True,
        frozen=True,
    )

    cors_origins: tuple[str, ...] = ("http://localhost:3000", "http://127.0.0.1:3000")
    database_url: SecretStr | None = None

    @field_validator("cors_origins")
    @classmethod
    def validate_cors_origins(cls, origins: tuple[str, ...]) -> tuple[str, ...]:
        for origin in origins:
            try:
                parsed = urlsplit(origin)
                valid = (
                    parsed.scheme in {"http", "https"}
                    and bool(parsed.hostname)
                    and parsed.username is None
                    and origin == f"{parsed.scheme}://{parsed.netloc}"
                    and (parsed.port is None or parsed.port > 0)
                    and "*" not in origin
                    and not any(char.isspace() for char in origin)
                )
            except ValueError:
                valid = False
            if not valid:
                raise ValueError("Use explicit HTTP(S) origins without paths or wildcards.")
        return origins

    @field_validator("database_url")
    @classmethod
    def validate_database_url(cls, value: SecretStr | None) -> SecretStr | None:
        if value is None:
            return None
        try:
            url = make_url(value.get_secret_value())
        except (ArgumentError, ValueError):
            raise ValueError("Use a valid postgresql+psycopg URL.") from None
        if url.drivername != "postgresql+psycopg" or not url.database:
            raise ValueError("Use a postgresql+psycopg URL with a database name.")
        return value
