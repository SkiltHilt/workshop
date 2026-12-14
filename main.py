import logging
import sys
from contextlib import asynccontextmanager

import psycopg
import structlog
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from pydantic import BaseModel
from psycopg.conninfo import make_conninfo

from config import settings

structlog.configure(
    processors=[
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.JSONRenderer(),
    ],
    logger_factory=structlog.PrintLoggerFactory(file=sys.stdout),
    cache_logger_on_first_use=True,
)
logger = structlog.get_logger()

HTTP_REQUESTS = Counter(
    "http_requests_total",
    "Total HTTP requests",
    ["method", "path", "status"],
)
HTTP_REQUEST_DURATION = Histogram(
    "http_request_duration_seconds",
    "HTTP request duration in seconds",
    ["method", "path"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10),
)


def connect():
    return psycopg.connect(settings.database_url)


@asynccontextmanager
async def lifespan(app: FastAPI):
    with connect() as conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS messages ("
            "id SERIAL PRIMARY KEY, author TEXT NOT NULL, text TEXT NOT NULL)"
        )
    logger.info("application_started", environment=settings.app_env)
    yield
    logger.info("application_stopped")


app = FastAPI(lifespan=lifespan)


class Message(BaseModel):
    author: str
    text: str


class AlertWebhook(BaseModel):
    status: str
    receiver: str | None = None
    alerts: list[dict] = []
    groupLabels: dict = {}
    commonLabels: dict = {}
    commonAnnotations: dict = {}


@app.middleware("http")
async def observability_middleware(request: Request, call_next):
    import time

    start = time.perf_counter()
    status_code = 500
    try:
        response = await call_next(request)
        status_code = response.status_code
        return response
    except Exception:
        logger.exception("request_failed", method=request.method, path=request.url.path)
        raise
    finally:
        elapsed = time.perf_counter() - start
        route = request.scope.get("route")
        path = getattr(route, "path", request.url.path)
        HTTP_REQUESTS.labels(request.method, path, str(status_code)).inc()
        HTTP_REQUEST_DURATION.labels(request.method, path).observe(elapsed)
        logger.info(
            "http_request",
            method=request.method,
            path=path,
            status_code=status_code,
            duration_seconds=round(elapsed, 6),
        )


@app.get("/")
def index():
    return {"message": settings.greeting}


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/ready")
def ready():
    try:
        conninfo = make_conninfo(settings.database_url, connect_timeout=2)
        with psycopg.connect(conninfo, autocommit=True) as conn:
            conn.execute("SET statement_timeout = '2000ms'")
            conn.execute("SELECT 1")
        return {"status": "ready", "database": "ok"}
    except Exception:
        logger.warning("readiness_failed", dependency="postgresql")
        raise HTTPException(status_code=503, detail="database unavailable")


@app.get("/metrics")
def metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.get("/messages")
def list_messages():
    with connect() as conn:
        rows = conn.execute(
            "SELECT author, text FROM messages ORDER BY id DESC"
        ).fetchall()
    return [{"author": author, "text": text} for author, text in rows]


@app.post("/messages")
def add_message(message: Message):
    with connect() as conn:
        conn.execute(
            "INSERT INTO messages (author, text) VALUES (%s, %s)",
            (message.author, message.text),
        )
    return {"ok": True}


@app.post("/alerts/webhook")
def receive_alert(payload: AlertWebhook):
    logger.warning(
        "alert_received",
        status=payload.status,
        receiver=payload.receiver,
        alerts=payload.alerts,
        common_labels=payload.commonLabels,
        common_annotations=payload.commonAnnotations,
    )
    return {"received": True}
