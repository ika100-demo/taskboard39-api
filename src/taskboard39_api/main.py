"""FastAPI entry point for taskboard39-api."""

from __future__ import annotations

import contextlib
import os
from collections.abc import AsyncIterator, Mapping
from typing import Annotated

import anyio.to_thread
import structlog
from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse, Response
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from pydantic import BaseModel

from . import __version__
from .logging_config import configure_logging
from .metrics import MetricsMiddleware
from .tasks import (
    PostgresTaskStore,
    StoreUnavailableError,
    TaskRepository,
    UnconfiguredTaskStore,
    get_task_store,
)
from .tasks import router as tasks_router
from .tracing import configure_tracing, tracing_enabled

configure_logging(level=os.environ.get("LOG_LEVEL", "INFO"))
if tracing_enabled():
    configure_tracing()

logger = structlog.get_logger(__name__)


class HealthResponse(BaseModel):
    status: str


@contextlib.asynccontextmanager
async def _lifespan(app: FastAPI) -> AsyncIterator[None]:
    store = app.state.task_store
    if isinstance(store, PostgresTaskStore):
        await anyio.to_thread.run_sync(store.open)
    try:
        yield
    finally:
        if isinstance(store, PostgresTaskStore):
            await anyio.to_thread.run_sync(store.close)


async def _unavailable_handler(request: Request, exc: Exception) -> JSONResponse:
    return JSONResponse(status_code=503, content={"detail": "Database unavailable"})


def create_app(environ: Mapping[str, str] | None = None) -> FastAPI:
    """Build the application; the environment defaults to os.environ."""
    env = os.environ if environ is None else environ
    app = FastAPI(title="taskboard39-api", version=__version__, lifespan=_lifespan)

    url = env.get("DATABASE_URL", "")
    store: TaskRepository
    if url:
        store = PostgresTaskStore(url)
    else:
        logger.error("database_url_missing")
        store = UnconfiguredTaskStore()
    app.state.task_store = store

    app.add_middleware(MetricsMiddleware)
    if tracing_enabled():
        FastAPIInstrumentor.instrument_app(app)
    app.include_router(tasks_router)
    app.add_exception_handler(StoreUnavailableError, _unavailable_handler)

    @app.get("/health", response_model=HealthResponse)
    def health() -> HealthResponse:
        """Liveness probe — returns 200 as long as the process is responding."""
        return HealthResponse(status="ok")

    @app.get("/ready", response_model=HealthResponse)
    def ready(
        store: Annotated[TaskRepository, Depends(get_task_store)],
    ) -> HealthResponse | JSONResponse:
        """Readiness probe — 200 when the database answers, else 503."""
        if store.ping():
            return HealthResponse(status="ready")
        return JSONResponse(status_code=503, content={"status": "not ready"})

    @app.get("/ping")
    def ping() -> dict[str, str]:
        """Simple ping endpoint."""
        return {"pong": "taskboard39-api"}

    @app.get("/metrics")
    def metrics() -> Response:
        """Prometheus scrape endpoint."""
        return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)

    return app


app = create_app()
