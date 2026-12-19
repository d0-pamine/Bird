"""Application configuration loaded from environment variables.

The ``.env`` file is always looked up in the project root (the directory that
contains the ``app`` package), so configuration loads correctly regardless of
the current working directory of the terminal.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field, ValidationError, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Project root = parent of the ``app`` package directory.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
ENV_FILE = PROJECT_ROOT / ".env"


class ConfigError(RuntimeError):
    """Raised with a clear, human-readable message about configuration problems."""


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(ENV_FILE,),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    bot_token: str = Field(alias="BOT_TOKEN")
    user_x_id: int = Field(alias="USER_X_ID")
    user_y_id: int = Field(alias="USER_Y_ID")
    timezone: str = Field(default="Asia/Tehran", alias="TIMEZONE")

    # Hour (24h) and minute for the daily delivery job, in the configured timezone.
    delivery_hour: int = Field(default=18, alias="DELIVERY_HOUR")
    delivery_minute: int = Field(default=0, alias="DELIVERY_MINUTE")

    database_url: str = Field(
        default="sqlite+aiosqlite:///./bird.db", alias="DATABASE_URL"
    )

    @field_validator("bot_token")
    @classmethod
    def _bot_token_not_empty(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("must be a non-empty string")
        return value.strip()

    @field_validator("user_x_id", "user_y_id")
    @classmethod
    def _id_positive(cls, value: int) -> int:
        if value <= 0:
            raise ValueError("must be a positive Telegram user ID")
        return value

    @model_validator(mode="after")
    def _distinct_users(self) -> "Settings":
        if self.user_x_id == self.user_y_id:
            raise ValueError("USER_X_ID and USER_Y_ID must be different users")
        return self

    @property
    def authorized_ids(self) -> frozenset[int]:
        return frozenset({self.user_x_id, self.user_y_id})

    def recipient_of(self, sender_id: int) -> int:
        """Return the other fixed user for the given sender."""
        if sender_id == self.user_x_id:
            return self.user_y_id
        if sender_id == self.user_y_id:
            return self.user_x_id
        raise ValueError(f"{sender_id} is not a configured user")


def _friendly_validation_error(exc: ValidationError) -> ConfigError:
    """Translate a Pydantic ValidationError into clear guidance without values.

    Never echoes the offending input, so secret values such as BOT_TOKEN cannot
    leak into logs or terminal output.
    """
    lines: list[str] = []
    for err in exc.errors():
        loc = err.get("loc", ())
        name = loc[0] if loc else "<unknown>"
        # Map field name back to its env var alias for clarity.
        env_name = {
            "bot_token": "BOT_TOKEN",
            "user_x_id": "USER_X_ID",
            "user_y_id": "USER_Y_ID",
            "timezone": "TIMEZONE",
            "delivery_hour": "DELIVERY_HOUR",
            "delivery_minute": "DELIVERY_MINUTE",
            "database_url": "DATABASE_URL",
        }.get(str(name), str(name).upper())
        msg = err.get("msg", "invalid value")
        # Pydantic prefixes required-field errors with "Field required".
        if err.get("type") == "missing":
            detail = f"{env_name} is missing"
        else:
            detail = f"{env_name}: {msg}"
        lines.append(f"  - {detail}")

    return ConfigError(
        "Invalid or incomplete configuration. Please set these in the .env file "
        f"(expected at: {ENV_FILE}):\n" + "\n".join(lines)
    )


@lru_cache
def get_settings() -> Settings:
    return build_settings()


def build_settings(**overrides) -> Settings:
    """Construct Settings, translating Pydantic errors into a ConfigError.

    Passing ``_env_file=None`` disables ``.env`` lookup (used by tests). Any
    other keyword overrides are applied on top of the environment/file.
    """
    try:
        return Settings(**overrides)  # type: ignore[call-arg]
    except ValidationError as exc:
        raise _friendly_validation_error(exc) from None
