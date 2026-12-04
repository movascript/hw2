"""Prometheus metrics for the lab queue (Bonus Part 2)."""

from __future__ import annotations

import logging
import os
from typing import Any

try:
    from prometheus_client import (
        CONTENT_TYPE_LATEST,
        Counter,
        Gauge,
        Histogram,
        generate_latest,
    )

    HAS_PROMETHEUS = True
except ImportError:  # Core tests/CI do not install bonus dependencies.
    CONTENT_TYPE_LATEST = "text/plain; charset=utf-8"
    HAS_PROMETHEUS = False

logger = logging.getLogger(__name__)

KNOWN_ROUTES = {"/health", "/join", "/next", "/metrics"}
LATENCY_BUCKETS = (0.001, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5)


def normalize_route(path: str) -> str:
    """Collapse unknown paths to /other so label cardinality stays bounded."""
    clean_path = path.split("?", 1)[0]
    return clean_path if clean_path in KNOWN_ROUTES else "/other"


if HAS_PROMETHEUS:
    HTTP_REQUESTS = Counter(
        "http_requests_total",
        "Total HTTP requests handled by the app",
        ["method", "route", "status"],
    )
    HTTP_ERRORS = Counter(
        "http_errors_total",
        "Total HTTP error responses separated by error type",
        ["route", "status", "error_type"],
    )
    HTTP_DURATION = Histogram(
        "http_request_duration_seconds",
        "HTTP request latency in seconds",
        ["method", "route"],
        buckets=LATENCY_BUCKETS,
    )
    DB_DURATION = Histogram(
        "db_operation_duration_seconds",
        "Database operation latency in seconds from app perspective",
        ["operation"],
        buckets=LATENCY_BUCKETS,
    )
    QUEUE_LENGTH = Gauge(
        "queue_length",
        "Current shared queue length read from database",
        ["instance"],
    )
    _INSTANCE = os.environ.get("HOSTNAME", "app")
else:
    HTTP_REQUESTS = None
    HTTP_ERRORS = None
    HTTP_DURATION = None
    DB_DURATION = None
    QUEUE_LENGTH = None
    _INSTANCE = "app"


def record_request(method: str, route: str, status: int, duration_s: float) -> None:
    if not HAS_PROMETHEUS:
        return
    HTTP_REQUESTS.labels(method=method, route=route, status=str(status)).inc()
    HTTP_DURATION.labels(method=method, route=route).observe(duration_s)


def record_error(route: str, status: int, error_type: str) -> None:
    if not HAS_PROMETHEUS:
        return
    HTTP_ERRORS.labels(route=route, status=str(status), error_type=error_type).inc()


def record_db_op(operation: str, duration_s: float) -> None:
    if not HAS_PROMETHEUS:
        return
    DB_DURATION.labels(operation=operation).observe(duration_s)


def render_metrics(length_fn: Any = None) -> tuple[bytes, str]:
    if not HAS_PROMETHEUS:
        return b"", CONTENT_TYPE_LATEST
    if length_fn is not None:
        try:
            QUEUE_LENGTH.labels(instance=_INSTANCE).set(float(length_fn()))
        except OSError:
            # Keep /metrics responding even when Redis is temporarily down.
            logger.warning("Failed to refresh queue_length metric")
    return generate_latest(), CONTENT_TYPE_LATEST