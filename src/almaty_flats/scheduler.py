from __future__ import annotations

import logging
from datetime import datetime
from zoneinfo import ZoneInfo

from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger

from almaty_flats.config import AppConfig
from almaty_flats.pipeline import run_once

logger = logging.getLogger(__name__)


def _parse_hhmm(value: str) -> tuple[int, int]:
    hour_s, minute_s = value.strip().split(":")
    return int(hour_s), int(minute_s)


def start_scheduler(config: AppConfig) -> None:
    tz = ZoneInfo(config.schedule.timezone)
    scheduler = BlockingScheduler(timezone=tz)

    def job() -> None:
        logger.info("Scheduled run started")
        try:
            notified = run_once(config)
            logger.info("Scheduled run done, notified=%s", len(notified))
        except Exception:
            logger.exception("Scheduled run failed")

    for slot in config.schedule.times:
        hour, minute = _parse_hhmm(slot)
        trigger = CronTrigger(hour=hour, minute=minute, timezone=tz)
        scheduler.add_job(job, trigger=trigger, id=f"digest-{slot}", replace_existing=True)
        logger.info("Job registered at %s %s", slot, config.schedule.timezone)

    now = datetime.now(tz).isoformat()
    logger.info("Scheduler running (now %s). Ctrl+C to stop.", now)
    scheduler.start()
