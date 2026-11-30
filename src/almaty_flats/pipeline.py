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


def _rank_key(item: Listing) -> tuple:
    # Higher score first; among equals prefer cheaper offers.
    price = item.price if item.price is not None else 10**15
    return (item.score, -price)


def run_once(config: AppConfig, *, force_all: bool = False) -> list[Listing]:
    """Scrape, score, dedupe and notify. Returns main listings that were notified."""
    tz = ZoneInfo(config.schedule.timezone)
    now_local = datetime.now(tz).strftime("%d.%m.%Y %H:%M")
    header = f"🏠 Крыша · вторичка Алматы · {now_local}"

    with KrishaScraper(config) as scraper:
        scraped = scraper.fetch_listings()

    evaluated = [evaluate_listing(item, config.filters) for item in scraped]
    main = sorted(
        (item for item in evaluated if item.bucket == "main"),
        key=_rank_key,
        reverse=True,
    )
    review = sorted(
        (item for item in evaluated if item.bucket == "needs_review"),
        key=_rank_key,
        reverse=True,
    )
    rejected = sum(1 for item in evaluated if item.bucket == "rejected")
    logger.info(
        "Scraped %s → main %s, review %s, rejected %s",
        len(scraped),
        len(main),
        len(review),
        rejected,
    )

    store = SeenStore(config.storage.path)
    try:
        main_candidates = main if force_all else store.unseen(main)
        review_candidates = review if force_all else store.unseen(review)
        to_notify_main = main_candidates[: config.max_notify]
        to_notify_review = review_candidates[: config.max_review_notify]

        notifier = TelegramNotifier(
            config.telegram.bot_token,
            config.telegram.chat_id,
            dry_run=config.telegram.dry_run,
        )
        try:
            if to_notify_main or to_notify_review or not force_all:
                notifier.send_digest(
                    to_notify_main,
                    header=header,
                    review=to_notify_review,
                )
            notified_ids = {item.id for item in to_notify_main + to_notify_review}
            for item in main + review:
                store.mark_seen(item, notified=item.id in notified_ids)
        finally:
            notifier.close()
    finally:
        store.close()

    return to_notify_main
