"""Scheduled background polling service for India-wide Disaster Intelligence sources."""

import asyncio
import logging
from typing import Optional

from app.core.config import settings
from app.database.session import SessionLocal
from app.services import disaster_intelligence_service

logger = logging.getLogger(__name__)


async def run_disaster_polling_loop(stop_event: asyncio.Event) -> None:
    """Periodically synchronize external disaster feeds into configured real-world scenarios."""
    interval = max(60, int(settings.DISASTER_POLL_INTERVAL_SECONDS))
    while not stop_event.is_set():
        try:
            db = SessionLocal()
            try:
                disaster_intelligence_service.sync_scheduled_sources(db)
            finally:
                db.close()
        except Exception as exc:  # Never crash the background task on transient errors
            logger.warning("Scheduled disaster intelligence sync error: %s", exc)

        try:
            await asyncio.wait_for(stop_event.wait(), timeout=interval)
        except asyncio.TimeoutError:
            continue
