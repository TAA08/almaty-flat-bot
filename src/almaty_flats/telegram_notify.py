from __future__ import annotations

import logging
from html import escape

import httpx

from almaty_flats.models import Listing

logger = logging.getLogger(__name__)

TELEGRAM_API = "https://api.telegram.org/bot{token}/sendMessage"
MAX_MESSAGE_LEN = 3900


def _soft_flags(listing: Listing) -> str:
    bits: list[str] = []
    soft = listing.soft
    if soft.living_condition is True:
        bits.append("жилое ✓")
    elif soft.living_condition is False:
        bits.append("под ремонт")
    if soft.has_balcony is True:
        bits.append("балкон/лоджия ✓")
    if soft.not_corner is True:
        bits.append("не угловая ✓")
    elif soft.not_corner is False:
        bits.append("угловая")
    return ", ".join(bits)


def format_listing(listing: Listing) -> str:
    parts = [
        f"<b>{escape(listing.score_badge)}</b> · {listing.score}/100",
        f"<b>{escape(listing.title)}</b>",
        f"💰 {escape(listing.price_display)}",
    ]
    if listing.suspicious_price:
        parts.append("⚠️ подозрительно низкая цена — проверьте")
    place = ", ".join(p for p in (listing.district, listing.address) if p)
    if place:
        parts.append(f"📍 {escape(place)}")
    meta = []
    if listing.rooms is not None:
        meta.append(f"{listing.rooms}-комн.")
    if listing.area is not None:
        meta.append(f"{listing.area:g} м²")
    if listing.floor:
        meta.append(listing.floor)
    if meta:
        parts.append(" · ".join(escape(m) for m in meta))
    soft = _soft_flags(listing)
    if soft:
        parts.append(f"✨ {escape(soft)}")
    if listing.bucket == "needs_review":
        parts.append("🔎 этаж не указан — нужна ручная проверка")
    if listing.owner:
        parts.append(f"👤 {escape(listing.owner)}")
    parts.append(f'<a href="{escape(listing.url, quote=True)}">Открыть на Крыше</a>')
    return "\n".join(parts)


def format_digest(
    main: list[Listing],
    *,
    header: str,
    review: list[Listing] | None = None,
) -> list[str]:
    review = review or []
    if not main and not review:
        return [f"{header}\n\nНовых подходящих объявлений нет."]

    chunks: list[str] = []
    current = (
        f"{header}\n"
        f"Топ совпадений: <b>{len(main)}</b>"
        + (f" · на проверку: <b>{len(review)}</b>" if review else "")
        + "\n"
    )

    def append_block(title: str, listings: list[Listing]) -> None:
        nonlocal current
        if not listings:
            return
        section = f"\n<b>{escape(title)}</b>"
        if len(current) + len(section) > MAX_MESSAGE_LEN:
            chunks.append(current)
            current = header + " (продолжение)\n" + section
        else:
            current += section
        for listing in listings:
            block = "\n\n" + format_listing(listing)
            if len(current) + len(block) > MAX_MESSAGE_LEN:
                chunks.append(current)
                current = header + " (продолжение)\n" + format_listing(listing)
            else:
                current += block

    append_block("Основная выдача", main)
    append_block("Требует проверки (этаж)", review)
    chunks.append(current)
    return chunks


class TelegramNotifier:
    def __init__(
        self,
        bot_token: str,
        chat_id: str,
        *,
        dry_run: bool = False,
        client: httpx.Client | None = None,
    ) -> None:
        self.bot_token = bot_token
        self.chat_id = str(chat_id)
        self.dry_run = dry_run
        self._owns_client = client is None
        self.client = client or httpx.Client(timeout=30.0)

    def close(self) -> None:
        if self._owns_client:
            self.client.close()

    def send_digest(
        self,
        main: list[Listing],
        *,
        header: str,
        review: list[Listing] | None = None,
    ) -> None:
        messages = format_digest(main, header=header, review=review)
        for message in messages:
            self.send_html(message)

    def send_html(self, text: str) -> None:
        if self.dry_run or not self.bot_token or not self.chat_id:
            logger.info("DRY RUN Telegram message:\n%s", text)
            print(text)
            print("-" * 40)
            return

        url = TELEGRAM_API.format(token=self.bot_token)
        response = self.client.post(
            url,
            json={
                "chat_id": self.chat_id,
                "text": text,
                "parse_mode": "HTML",
                "disable_web_page_preview": True,
            },
        )
        if response.status_code >= 400:
            logger.error("Telegram error %s: %s", response.status_code, response.text)
            response.raise_for_status()
        logger.info("Telegram message sent to %s", self.chat_id)
