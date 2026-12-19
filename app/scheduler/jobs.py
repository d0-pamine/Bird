"""Timezone-aware daily scheduler for the 18:00 delivery job."""
from __future__ import annotations

import logging

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from app.config import Settings
from app.services.delivery import DeliveryService

logger = logging.getLogger(__name__)


def build_scheduler(settings: Settings, delivery: DeliveryService, pairs: list[tuple[int, int]]) -> AsyncIOScheduler:
    """Create a scheduler that fires the delivery job at the configured local time.

    The timezone is taken from configuration (default ``Asia/Tehran``) and set
    on both the scheduler and the trigger, so the job runs at the correct wall
    clock time regardless of the server's own timezone.
    """
    scheduler = AsyncIOScheduler(timezone=settings.timezone)
    trigger = CronTrigger(
        hour=settings.delivery_hour,
        minute=settings.delivery_minute,
        timezone=settings.timezone,
    )
    scheduler.add_job(
        delivery.run,
        trigger=trigger,
        args=(pairs,),
        id="daily_delivery",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )
    return scheduler
