from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from almaty_flats.models import Listing


class SeenStore:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self.path)
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS seen (
                id TEXT PRIMARY KEY,
                url TEXT NOT NULL,
                title TEXT,
                price INTEGER,
                first_seen_at TEXT NOT NULL,
                notified_at TEXT
            )
            """
        )
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()

    def is_seen(self, listing_id: str) -> bool:
        row = self._conn.execute(
            "SELECT 1 FROM seen WHERE id = ?", (listing_id,)
        ).fetchone()
        return row is not None

    def mark_seen(self, listing: Listing, *, notified: bool) -> None:
        now = datetime.now(timezone.utc).isoformat()
        self._conn.execute(
            """
            INSERT INTO seen (id, url, title, price, first_seen_at, notified_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                url = excluded.url,
                title = excluded.title,
                price = excluded.price,
                notified_at = COALESCE(seen.notified_at, excluded.notified_at)
            """,
            (
                listing.id,
                listing.url,
                listing.title,
                listing.price,
                now,
                now if notified else None,
            ),
        )
        self._conn.commit()

    def unseen(self, listings: list[Listing]) -> list[Listing]:
        return [item for item in listings if not self.is_seen(item.id)]
