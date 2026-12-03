"""ShadowFix AI Background Worker Entrypoint.

Runs Temporal workflows when TEMPORAL_ADDRESS is configured, or maintains a
lightweight health/telemetry worker loop compatible with Kubernetes HPA.
"""

from __future__ import annotations

import asyncio
import logging
import os
import signal
import sys

from logging_config import configure_logging
from services.redis_service import redis_service

configure_logging(default_service="shadowfix-worker")
logger = logging.getLogger("shadowfix_worker")


async def _run_standby_loop(stop_event: asyncio.Event) -> None:
    interval = max(15, int(os.getenv("WORKER_HEARTBEAT_SECONDS", "60")))
    logger.info(
        "ShadowFix worker online (mode=standby, redis_connected=%s, qdrant_url=%s)",
        redis_service.is_connected,
        os.getenv("QDRANT_URL", "local"),
        extra={"step": "worker_startup"},
    )
    while not stop_event.is_set():
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=interval)
        except asyncio.TimeoutError:
            redis_health = redis_service.health_check()
            logger.info(
                "Worker heartbeat ok (redis=%s)",
                redis_health.get("status", "unknown"),
                extra={"step": "worker_heartbeat"},
            )


def main() -> None:
    temporal_address = os.getenv("TEMPORAL_ADDRESS", "").strip()
    if temporal_address:
        logger.info(
            "Starting ShadowFix Temporal worker against %s",
            temporal_address,
            extra={"step": "temporal_worker_start"},
        )
        from temporal_worker import main as temporal_main

        temporal_main()
        return

    stop_event = asyncio.Event()
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

    def _handle_signal(signum: int, _frame: object) -> None:
        logger.info(
            "Received signal %s; shutting down shadowfix-worker cleanly",
            signum,
            extra={"step": "worker_shutdown"},
        )
        loop.call_soon_threadsafe(stop_event.set)

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            signal.signal(sig, _handle_signal)
        except (ValueError, AttributeError):
            pass

    try:
        loop.run_until_complete(_run_standby_loop(stop_event))
    finally:
        loop.close()
        sys.exit(0)


if __name__ == "__main__":
    main()
