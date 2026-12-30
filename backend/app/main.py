"""FastAPI application factory with lifespan, CORS, request ID middleware, and routers."""

import uuid
from collections.abc import AsyncGenerator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from redis.asyncio import Redis

from app.api import routes_auth, routes_dlq, routes_health, routes_jobs, routes_ops
from app.config import get_settings
from app.db.session import dispose_engine
from app.logging_config import configure_logging, request_id_var


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Initialize and cleanly tear down shared Redis and SQLAlchemy resources."""
    settings = get_settings()
    configure_logging(settings.LOG_LEVEL)
    app.state.redis = Redis.from_url(settings.REDIS_URL, decode_responses=True)
    try:
        yield
    finally:
        await app.state.redis.aclose()
        await dispose_engine()


def create_app() -> FastAPI:
    """Build and configure the FastAPI application instance."""
    settings = get_settings()
    app = FastAPI(
        title="QueueForge API",
        version="1.0.0",
        description="Distributed Job Scheduler & Reliable Webhook Delivery Engine",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ALLOWED_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-RateLimit-Limit", "X-RateLimit-Remaining", "Retry-After", "X-Request-Id"],
    )

    @app.middleware("http")
    async def request_id_middleware(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        req_id = request.headers.get("X-Request-Id") or str(uuid.uuid4())
        token = request_id_var.set(req_id)
        try:
            response = await call_next(request)
            response.headers["X-Request-Id"] = req_id
            return response
        finally:
            request_id_var.reset(token)

    app.include_router(routes_health.router)
    app.include_router(routes_auth.router)
    app.include_router(routes_jobs.router)
    app.include_router(routes_dlq.router)
    app.include_router(routes_ops.router)

    return app


app = create_app()
