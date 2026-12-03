from __future__ import annotations

import logging
import time
from html import escape

import httpx

from almaty_flats.models import Listing

logger = logging.getLogger(__name__)

TELEGRAM_API = "https://api.telegram.org/bot{token}/sendMessage"
MAX_MESSAGE_LEN = 3900
SEND_ATTEMPTS = 4
RETRYABLE = (
    httpx.ConnectError,
    httpx.ConnectTimeout,
    httpx.ReadTimeout,
    httpx.WriteTimeout,
    httpx.RemoteProtocolError,
)


def format_listing(listing: Listing) -> str:
    parts = [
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
    if listing.posted_label:
        parts.append(f"🕒 {escape(listing.posted_label)}")
    if listing.owner:
        parts.append(f"👤 {escape(listing.owner)}")
    parts.append(f'<a href="{escape(listing.url, quote=True)}">Открыть на Крыше</a>')
    return "\n".join(parts)


def format_digest(listings: list[Listing], *, header: str) -> list[str]:
    if not listings:
        return [f"{header}\n\nНовых подходящих объявлений нет."]

    chunks: list[str] = []
    current = f"{header}\nСвежие подходящие: <b>{len(listings)}</b>\n"
    for listing in listings:
        block = "\n\n" + format_listing(listing)
        if len(current) + len(block) > MAX_MESSAGE_LEN:
            chunks.append(current)
            current = header + " (продолжение)\n" + format_listing(listing)
        else:
            current += block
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

    def send_digest(self, listings: list[Listing], *, header: str) -> None:
        messages = format_digest(listings, header=header)
        for message in messages:
            self.send_html(message)

    def send_html(self, text: str) -> None:
        if self.dry_run or not self.bot_token or not self.chat_id:
            logger.info("DRY RUN Telegram message:\n%s", text)
            print(text)
            print("-" * 40)
            return

        url = TELEGRAM_API.format(token=self.bot_token)
        payload = {
            "chat_id": self.chat_id,
            "text": text,
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        }
        last_error: Exception | None = None
        for attempt in range(1, SEND_ATTEMPTS + 1):
            try:
                response = self.client.post(url, json=payload)
                if response.status_code in {408, 429, 500, 502, 503, 504}:
                    raise httpx.HTTPStatusError(
                        f"retryable Telegram status {response.status_code}",
                        request=response.request,
                        response=response,
                    )
                if response.status_code >= 400:
                    logger.error(
                        "Telegram error %s: %s", response.status_code, response.text
                    )
                    response.raise_for_status()
                logger.info("Telegram message sent to %s", self.chat_id)
                return
            except (*RETRYABLE, httpx.HTTPStatusError) as exc:
                last_error = exc
                if attempt >= SEND_ATTEMPTS:
                    break
                delay = min(2 ** (attempt - 1), 8)
                logger.warning(
                    "Telegram send failed (attempt %s/%s): %s; retry in %ss",
                    attempt,
                    SEND_ATTEMPTS,
                    exc,
                    delay,
                )
                time.sleep(delay)
        assert last_error is not None
        raise last_error
