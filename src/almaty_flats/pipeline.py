from __future__ import annotations

import logging
from datetime import datetime
from zoneinfo import ZoneInfo

from almaty_flats.config import AppConfig
from almaty_flats.filters import evaluate_listing
from almaty_flats.models import Listing
from almaty_flats.scraper.krisha import KrishaScraper
from almaty_flats.storage import SeenStore
from almaty_flats.telegram_notify import TelegramNotifier

logger = logging.getLogger(__name__)


def run_once(config: AppConfig, *, force_all: bool = False) -> list[Listing]:
    """Scrape, filter, prefer freshest matches, notify. Returns notified listings."""
    tz = ZoneInfo(config.schedule.timezone)
    now_local = datetime.now(tz).strftime("%d.%m.%Y %H:%M")
    header = f"🏠 Крыша · вторичка Алматы · {now_local}"

    with KrishaScraper(config) as scraper:
        scraped = scraper.fetch_listings()

    evaluated = [evaluate_listing(item, config.filters) for item in scraped]
    main = sorted(
        (item for item in evaluated if item.bucket == "main"),
        key=lambda item: item.freshness_key,
        reverse=True,
    )
    rejected = sum(1 for item in evaluated if item.bucket == "rejected")
    logger.info("Scraped %s → matched %s, rejected %s", len(scraped), len(main), rejected)

    store = SeenStore(config.storage.path)
    try:
        candidates = main if force_all else store.unseen(main)
        to_notify = candidates[: config.max_notify]
        skipped = max(0, len(candidates) - len(to_notify))

        notifier = TelegramNotifier(
            config.telegram.bot_token,
            config.telegram.chat_id,
            dry_run=config.telegram.dry_run,
        )
        try:
            if to_notify or not force_all:
                notifier.send_digest(to_notify, header=header)
            if skipped:
                logger.info("Truncated digest: +%s older matches not sent", skipped)
            notified_ids = {item.id for item in to_notify}
            for item in main:
                store.mark_seen(item, notified=item.id in notified_ids)
        finally:
            notifier.close()
    finally:
        store.close()

    return to_notify
