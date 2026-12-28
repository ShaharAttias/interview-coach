"""All configuration, read once from environment variables.

Locally everything has a default. With APP_ENV=production (set in the Dockerfile)
the server refuses to start unless its security settings are complete.
"""
import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import load_dotenv

LOCAL_ORIGINS = "http://localhost:5173,http://127.0.0.1:5173"
MIN_ACCESS_CODE_LENGTH = 12


class SettingsError(ValueError):
    """The configuration is missing or unsafe. Never contains a secret value."""


@dataclass(frozen=True)
class Settings:
    production: bool
    gemini_api_key: str = field(repr=False)
    demo_access_code: str = field(repr=False)
    allowed_origins: tuple[str, ...]
    frontend_dir: Path | None  # The React build. None: Vite serves the frontend.

    # These apply everywhere.
    max_request_bytes: int
    max_sessions: int
    session_ttl_minutes: int
    model_calls_per_day: int
    concurrent_model_calls: int

    # These apply to the public demo only.
    requests_per_minute: int  # Per visitor
    interviews_per_hour: int  # Per visitor
    interviews_per_day: int  # All visitors together


def _read_origins(value: str) -> tuple[str, ...]:
    origins = tuple(
        origin.strip().rstrip("/") for origin in value.split(",") if origin.strip()
    )
    if "*" in origins:
        raise SettingsError("ALLOWED_ORIGINS must list specific origins, not *")
    return origins


def _is_safe_origin(origin: str) -> bool:
    """HTTPS, or this computer (for testing the Docker image)."""
    url = urlsplit(origin)
    return bool(url.hostname) and (
        url.scheme == "https"
        or (url.scheme == "http" and url.hostname in ("localhost", "127.0.0.1"))
    )


def load_settings(env: Mapping[str, str] = os.environ) -> Settings:
    def number(name: str, default: int) -> int:
        try:
            value = int(env.get(name) or default)
        except ValueError:
            value = 0
        if value < 1:
            raise SettingsError(f"{name} must be a whole number above 0")
        return value

    mode = env.get("APP_ENV") or "local"
    if mode not in ("local", "production"):
        raise SettingsError("APP_ENV must be local or production")

    production = mode == "production"
    # Render sets RENDER_EXTERNAL_URL to the public address of the service.
    origins = _read_origins(
        env.get("ALLOWED_ORIGINS")
        or (env.get("RENDER_EXTERNAL_URL", "") if production else LOCAL_ORIGINS)
    )
    frontend_dir = env.get("FRONTEND_DIR")

    settings = Settings(
        production=production,
        gemini_api_key=env.get("GEMINI_API_KEY", "").strip(),
        demo_access_code=env.get("DEMO_ACCESS_CODE", "").strip(),
        allowed_origins=origins,
        frontend_dir=Path(frontend_dir) if frontend_dir else None,
        max_request_bytes=number("MAX_REQUEST_BYTES", 250_000),
        max_sessions=number("MAX_SESSIONS", 50),
        session_ttl_minutes=number("SESSION_TTL_MINUTES", 120),
        model_calls_per_day=number("MODEL_CALLS_PER_DAY", 500),
        concurrent_model_calls=number("CONCURRENT_MODEL_CALLS", 4),
        requests_per_minute=number("REQUESTS_PER_MINUTE", 90),
        interviews_per_hour=number("INTERVIEWS_PER_HOUR", 5),
        interviews_per_day=number("INTERVIEWS_PER_DAY", 30),
    )

    if production:
        _require_secure(settings)
    return settings


def _require_secure(settings: Settings) -> None:
    problems = []
    if not settings.gemini_api_key:
        problems.append("GEMINI_API_KEY is missing")
    if len(settings.demo_access_code) < MIN_ACCESS_CODE_LENGTH:
        problems.append(
            f"DEMO_ACCESS_CODE needs at least {MIN_ACCESS_CODE_LENGTH} characters"
        )
    if not settings.allowed_origins:
        problems.append("ALLOWED_ORIGINS is missing")
    elif not all(map(_is_safe_origin, settings.allowed_origins)):
        problems.append("ALLOWED_ORIGINS must use https")

    if problems:
        raise SettingsError(
            "Refusing to start in production: " + "; ".join(problems)
        )


load_dotenv()  # Reads backend/.env. Existing variables are not replaced.
settings = load_settings()
