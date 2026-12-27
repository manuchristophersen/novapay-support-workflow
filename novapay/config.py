"""Load and validate the LLM provider settings from .env."""

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

PROJECT_DIR = Path(__file__).resolve().parent.parent
REQUIRED = ("LLM_API_KEY", "LLM_ENDPOINT_URL", "LLM_MODEL")


class ConfigError(RuntimeError):
    """A required setting is missing or invalid."""


@dataclass(frozen=True)
class Settings:
    api_key: str = field(repr=False)  # never printed
    endpoint_url: str = field(repr=False)
    model: str
    temperature: float | None = None
    timeout_seconds: float = 120.0


def _number(name: str, default: float | None) -> float | None:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        return float(raw)
    except ValueError:
        raise ConfigError(f"{name} must be a number, got {raw!r}.") from None


def load_settings(env_file: Path | None = PROJECT_DIR / ".env") -> Settings:
    """Read the settings, or raise ConfigError naming every value that is missing."""
    if env_file is not None:
        load_dotenv(env_file)

    values = {name: os.getenv(name, "").strip() for name in REQUIRED}
    # A value still holding its <placeholder> counts as missing.
    missing = [name for name, value in values.items() if not value or value.startswith("<")]
    if missing:
        raise ConfigError(
            f"Missing required value(s) in .env: {', '.join(missing)}. "
            "Copy .env.example to .env and fill them in."
        )
    if not values["LLM_ENDPOINT_URL"].startswith(("http://", "https://")):
        raise ConfigError("LLM_ENDPOINT_URL must be a full URL starting with http:// or https://.")

    return Settings(
        api_key=values["LLM_API_KEY"],
        endpoint_url=values["LLM_ENDPOINT_URL"],
        model=values["LLM_MODEL"],
        temperature=_number("LLM_TEMPERATURE", None),
        timeout_seconds=_number("LLM_TIMEOUT_SECONDS", 120.0),
    )
