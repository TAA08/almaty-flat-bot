from __future__ import annotations

import logging
from datetime import datetime
from zoneinfo import ZoneInfo

from almaty_flats.config import AppConfig
from almaty_flats.filters import passes_filters
from almaty_flats.models import Listing
from almaty_flats.scraper.krisha import KrishaScraper
from almaty_flats.storage import SeenStore
from almaty_flats.telegram_notify import TelegramNotifier

logger = logging.getLogger(__name__)


def run_once(config: AppConfig, *, force_all: bool = False) -> list[Listing]:
    """Scrape, filter, dedupe and notify. Returns listings that were notified."""
    tz = ZoneInfo(config.schedule.timezone)
    now_local = datetime.now(tz).strftime("%d.%m.%Y %H:%M")
    header = f"🏠 Крыша · Алматы · {now_local} ({config.schedule.timezone})"

    with KrishaScraper(config) as scraper:
        scraped = scraper.fetch_listings()

    matched = [item for item in scraped if passes_filters(item, config.filters)]
    logger.info("Scraped %s, matched filters %s", len(scraped), len(matched))

    store = SeenStore(config.storage.path)
    try:
        candidates = matched if force_all else store.unseen(matched)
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
                logger.info("Truncated digest: +%s more not sent (max_notify)", skipped)
            for item in matched:
                store.mark_seen(item, notified=item in to_notify)
        finally:
            notifier.close()
    finally:
        store.close()

    return to_notify
