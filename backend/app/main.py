import logging
import math
import traceback
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import OperationalError

from app.api.v1.router import api_router
from app.assistant.chat import reconcile_interrupted_runs
from app.core.config import settings
from app.core.windows_accept import keep_listening
from app.database.session import get_session_factory
from app.services.analysis_service import reconcile_stale_running_analyses
from app.services.documents import NewerVersion

logging.basicConfig(
    level=settings.log_level.upper(),
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
# It logs whole addresses, and the hosted model's contains the account id.
logging.getLogger("httpx").setLevel(logging.WARNING)
logger = logging.getLogger(__name__)
keep_listening()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifespan."""
    try:
        session_factory = app.dependency_overrides.get(
            get_session_factory, get_session_factory
        )()
        db = session_factory()
        try:
            reconciled = reconcile_stale_running_analyses(db)
            if reconciled:
                logger.warning(
                    "Reconciled %d stale RUNNING analysis row(s) at startup", reconciled
                )
            interrupted = reconcile_interrupted_runs(db)
            if interrupted:
                logger.warning(
                    "Marked %d interrupted assistant run(s) at startup", interrupted
                )
        finally:
            db.close()
    except Exception:
        logger.exception("Failed to reconcile interrupted work at startup")
    yield


def parse_cors_origins(raw: str) -> list[str]:
    """Parse cors origins."""
    return [origin.strip() for origin in raw.split(",") if origin.strip()]


_public = settings.app_env.strip().lower() == "production"
app = FastAPI(
    title="VentureForgeAI",
    lifespan=lifespan,
    # The interactive API pages are a development tool.
    docs_url=None if _public else "/docs",
    redoc_url=None if _public else "/redoc",
    openapi_url=None if _public else "/openapi.json",
)


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "same-origin")
    if _public:
        response.headers.setdefault(
            "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
        )
    return response


@app.middleware("http")
async def handle_unexpected_errors(request: Request, call_next):
    try:
        return await call_next(request)
    except Exception as exc:
        frames = traceback.extract_tb(exc.__traceback__)
        # Omit exception text, request bodies/query strings and frame locals: they
        # may contain credentials or user data. Frame locations remain actionable.
        locations = [f"{frame.name}:{frame.lineno}" for frame in frames[-5:]]
        logger.error(
            "Unhandled %s on %s %s at %s",
            type(exc).__name__,
            request.method,
            request.url.path,
            ", ".join(locations),
        )
        return JSONResponse(
            status_code=500,
            content={
                "detail": "An unexpected server error occurred. Please try again."
            },
        )


app.add_middleware(
    CORSMiddleware,
    allow_origins=parse_cors_origins(settings.backend_cors_origins),
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Content-Type", "X-CSRF-Token", "X-Filename", "X-Base-Version"],
)

app.include_router(api_router)


@app.exception_handler(NewerVersion)
async def newer_version_handler(request: Request, exc: NewerVersion) -> JSONResponse:
    return JSONResponse(
        status_code=409,
        content={
            "detail": "A newer version was saved after you opened this page, so yours "
            "was not saved over it. Your changes are still here.",
            # Naming this one is how a person who still wants their own saves it on top.
            "version": exc.version,
        },
    )


def _sanitize_non_json_floats(value: object) -> object:
    """Sanitize non json floats."""
    if isinstance(value, float) and not math.isfinite(value):
        return str(value)
    if isinstance(value, dict):
        return {k: _sanitize_non_json_floats(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_sanitize_non_json_floats(v) for v in value]
    return value


@app.exception_handler(RequestValidationError)
async def validation_error_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    encoded = jsonable_encoder(exc.errors())
    return JSONResponse(status_code=422, content=_sanitize_non_json_floats(encoded))


@app.exception_handler(OperationalError)
async def database_unavailable_handler(
    request: Request, exc: OperationalError
) -> JSONResponse:
    """Turn a raw driver connection error into a clear, actionable response instead of a bare 500.

    Never includes the raw driver exception (which can contain the connection string) in the
    response body — only a fixed, safe message pointing at DATABASE_URL and the setup docs.
    """
    return JSONResponse(
        status_code=503,
        content={
            "detail": (
                "Database unavailable. Check that PostgreSQL is running and DATABASE_URL is "
                "correct (see README.md, 'Local setup')."
            )
        },
    )
