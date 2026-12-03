"""Structured logging setup for ShadowFix AI services."""

from __future__ import annotations

import json
import logging
import os
import sys
from datetime import datetime, timezone


class JsonLogFormatter(logging.Formatter):
    """Formats log records as single-line JSON compatible with Vector & SuperAdmin."""

    def __init__(self, service_name: str) -> None:
        super().__init__()
        self.service_name = service_name

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "service": getattr(record, "service", None) or self.service_name,
            "level": record.levelname.upper(),
            "logger": record.name,
            "trace_id": getattr(record, "trace_id", "") or "",
            "step": getattr(record, "step", "") or "",
            "repo": getattr(record, "repo", "") or "",
            "latency_ms": getattr(record, "latency_ms", 0) or 0,
            "message": record.getMessage(),
        }
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)


def configure_logging(default_service: str = "shadowfix-api") -> None:
    """Configures root logger with JSON output when LOG_FORMAT=json."""
    log_level = os.getenv("LOG_LEVEL", "INFO").upper()
    log_format = os.getenv("LOG_FORMAT", "").lower()
    service_name = os.getenv("SERVICE_NAME", default_service)

    root = logging.getLogger()
    root.setLevel(getattr(logging, log_level, logging.INFO))

    if not root.handlers:
        handler = logging.StreamHandler(sys.stdout)
        root.addHandler(handler)

    if log_format == "json":
        formatter: logging.Formatter = JsonLogFormatter(service_name)
    else:
        formatter = logging.Formatter(
            "%(asctime)s [%(levelname)s] %(name)s: %(message)s"
        )

    for handler in root.handlers:
        handler.setFormatter(formatter)

    # Align uvicorn loggers when running inside FastAPI container
    for name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        uv_logger = logging.getLogger(name)
        for handler in uv_logger.handlers:
            handler.setFormatter(formatter)
