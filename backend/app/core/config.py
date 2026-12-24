"""Application settings, loaded from environment variables (.env)."""

from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    # A startup error must not quote the values it read into the logs.
    model_config = SettingsConfigDict(
        env_file=".env", extra="ignore", hide_input_in_errors=True
    )

    app_env: str = "development"
    log_level: str = "INFO"
    api_v1_prefix: str = "/api/v1"
    database_url: str = (
        "postgresql://ventureforge:changeme@127.0.0.1:55433/ventureforge_ai"
    )
    backend_cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    model_dir: str = str(_BACKEND_DIR.parent / "ml" / "models")

    ai_reasoning_mode: str = "hybrid"

    disable_external_ai: bool = False

    # "ollama" keeps every word on this computer. "hosted" is for a public server that cannot run
    # a model: messages go to an OpenAI-compatible API. It must be chosen and given a key.
    ai_provider: Literal["ollama", "hosted"] = "ollama"
    hosted_ai_base_url: str = ""
    hosted_ai_api_key: str = Field(default="", repr=False)
    hosted_ai_model: str = "@cf/google/gemma-4-26b-a4b-it"
    # The daily allowance is shared by everyone, so each account gets a part of it.
    hosted_ai_daily_requests: int = Field(default=40, ge=1)
    # The whole site stops here each UTC day, before the plan's own 10,000 neurons.
    hosted_ai_daily_neurons: int = Field(default=9000, ge=1)

    ollama_enabled: bool = True
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "qwen3:8b"
    ollama_context_size: int = Field(default=8192, ge=512)
    ollama_request_timeout: float = Field(default=150, gt=0)
    ollama_fallback_model: str = ""

    enable_venture_retrieval: bool = False

    # Conversational assistant. One local model serves every request, so turns are queued.
    assistant_max_concurrency: int = Field(default=1, ge=1)
    assistant_queue_timeout: float = Field(default=20, gt=0)
    assistant_turn_timeout: float = Field(default=180, gt=0)
    # Rough token budget (4 characters per token) for the prompt parts that grow over time.
    assistant_history_tokens: int = Field(default=2500, ge=200)
    assistant_memory_tokens: int = Field(default=1200, ge=200)
    assistant_temperature: float = Field(default=0.2, ge=0, le=2)
    assistant_max_tool_rounds: int = Field(default=2, ge=0, le=5)

    # Public map data (OpenStreetMap). Looking up an area sends the place name or coordinates
    # and the map categories asked for to these public services; nothing about the venture or
    # the person is sent. Both services are shared infrastructure, so requests are throttled,
    # cached and bounded. Set GEO_ENABLED=false to use saved results only.
    geo_enabled: bool = True
    geo_nominatim_url: str = "https://nominatim.openstreetmap.org/search"
    # Tried in order when one fails or is busy. Both are community-run public servers with
    # their own fair-use rules; either can be at capacity at any time.
    geo_overpass_urls: str = (
        "https://overpass-api.de/api/interpreter,"
        "https://overpass.private.coffee/api/interpreter"
    )
    # A server that just failed is skipped for this long (in this process).
    geo_mirror_cooldown_seconds: float = Field(default=120, ge=0)
    geo_user_agent: str = "VentureForgeAI/1.0 (local startup planning tool)"
    geo_timeout_seconds: float = Field(default=25, gt=0)
    # Local speech-to-text runs in its own environment so heavy packages stay out of the app's.
    voice_python: str = ""
    voice_model: str = "small"
    voice_max_bytes: int = Field(default=10_000_000, ge=100_000)
    voice_timeout_seconds: float = Field(default=120, gt=0)
    geo_nominatim_interval_seconds: float = Field(default=1.1, ge=0)
    geo_overpass_interval_seconds: float = Field(default=1.0, ge=0)
    geo_geocode_ttl_days: float = Field(default=30, gt=0)
    geo_places_ttl_hours: float = Field(default=24, gt=0)
    geo_max_radius_m: int = Field(default=5000, ge=100)
    geo_max_elements: int = Field(default=400, ge=10)
    # The imported extract has no usage limit; this only bounds the size of one answer.
    geo_local_max_elements: int = Field(default=3000, ge=10)

    # Publication search (OpenAlex, CC0 metadata). Only the search words are sent. Without a
    # key the service allows a small free daily budget shared by everyone on the same network
    # address; a free key (openalex.org/settings/api) raises it. The key is optional and is
    # read from the environment, never stored in the repository.
    # After this many failures in a row a public service is left alone for a while.
    provider_failure_threshold: int = Field(default=3, ge=1)
    provider_pause_seconds: float = Field(default=60, ge=0)
    provider_pause_limit_seconds: float = Field(default=900, ge=0)
    research_enabled: bool = True
    openalex_url: str = "https://api.openalex.org/works"
    openalex_api_key: str = ""
    # Second source, used when OpenAlex cannot answer. No key and no contact address is sent.
    crossref_url: str = "https://api.crossref.org/works"
    # Patent documents. No key and no contact address is sent.
    europepmc_url: str = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"
    research_interval_seconds: float = Field(default=1.0, ge=0)
    research_ttl_hours: float = Field(default=168, gt=0)

    # Evidence files are stored in the database, readable only through an access check.
    evidence_max_bytes: int = Field(default=10_000_000, ge=1_000)
    evidence_max_venture_bytes: int = Field(default=100_000_000, ge=1_000)
    # For a database plan with a hard size limit: past this size new accounts, ventures and files
    # are refused, so there is room left for work already begun; 50 MB later every other change
    # is refused too. 0 means no limit.
    database_limit_mb: int = Field(default=0, ge=0)

    # Authentication. The session token lives in an HttpOnly cookie; the CSRF token is
    # returned in JSON and echoed back in the X-CSRF-Token header.
    auth_cookie_name: str = "vf_session"
    auth_cookie_secure: bool = False
    auth_cookie_samesite: str = "lax"
    auth_session_ttl_hours: float = Field(default=24 * 7, gt=0)
    auth_idle_timeout_hours: float = Field(default=24, gt=0)
    # Set only when a trusted reverse proxy appends the real client address to X-Forwarded-For.
    auth_trust_forwarded_for: bool = False
    # How many proxies append to X-Forwarded-For: the caller is that many entries from the end.
    auth_forwarded_hops: int = Field(default=1, ge=1)
    # SHA-256 of the key the website's own proxy sends in X-Api-Proxy-Key. Only a request with
    # that key has passed one proxy more than `auth_forwarded_hops`.
    api_proxy_key_sha256: str = ""
    # Accounts (by email) allowed to review reported Network listings.
    moderator_emails: list[str] = Field(default_factory=list)
    auth_max_failed_logins: int = Field(default=5, ge=1)
    auth_lockout_minutes: float = Field(default=15, gt=0)
    password_scrypt_n: int = Field(default=2**16, ge=2**10)

    @field_validator("ai_reasoning_mode")
    @classmethod
    def _validate_ai_reasoning_mode(cls, value: str) -> str:
        normalized = value.strip().lower()
        allowed = {"deterministic", "hybrid", "llm"}
        if normalized not in allowed:
            raise ValueError(
                f"AI_REASONING_MODE must be one of {sorted(allowed)}, got {value!r}. "
                "Defaulting to an unrecognized value is refused rather than silently falling back "
                "to a mode that might call an LLM provider unintentionally."
            )
        return normalized

    @field_validator("auth_cookie_samesite")
    @classmethod
    def _validate_samesite(cls, value: str) -> str:
        normalized = value.strip().lower()
        if normalized not in {"lax", "strict", "none"}:
            raise ValueError("AUTH_COOKIE_SAMESITE must be lax, strict or none")
        return normalized

    @model_validator(mode="after")
    def _production_requires_secure_cookies(self) -> "Settings":
        if self.app_env.strip().lower() == "production":
            if not self.auth_cookie_secure:
                raise ValueError("Production requires AUTH_COOKIE_SECURE=true")
            if "changeme" in self.database_url:
                raise ValueError("Production requires a real database password")
        if self.auth_cookie_samesite == "none" and not self.auth_cookie_secure:
            raise ValueError(
                "AUTH_COOKIE_SAMESITE=none requires AUTH_COOKIE_SECURE=true"
            )
        return self

    @property
    def ai_model(self) -> str:
        hosted = self.ai_provider == "hosted"
        return self.hosted_ai_model if hosted else self.ollama_model

    @field_validator("database_url")
    @classmethod
    def _plain_postgres_scheme(cls, value: str) -> str:
        """Hosting providers hand out `postgres://`, which SQLAlchemy does not accept."""
        return value.replace("postgres://", "postgresql://", 1)

    @field_validator("model_dir")
    @classmethod
    def _anchor_model_dir(cls, value: str) -> str:
        """A relative MODEL_DIR (the .env.example default, `../ml/models`) must resolve the same
        way no matter where the process is launched from. Resolving it against the current working
        directory broke the integration suite, which the README documents running from the repo
        root while backend/.env's `../ml/models` assumes a `backend/` cwd. Anchoring to this file's
        own location instead makes the setting cwd-independent."""
        path = Path(value)
        return str(path) if path.is_absolute() else str((_BACKEND_DIR / path).resolve())


settings = Settings()
