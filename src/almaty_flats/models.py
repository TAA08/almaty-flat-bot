from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal


Bucket = Literal["main", "rejected"]


@dataclass(slots=True)
class Listing:
    id: str
    url: str
    title: str
    price: int | None
    currency: str = "₸"
    address: str = ""
    district: str = ""
    rooms: int | None = None
    area: float | None = None
    floor: str = ""
    floor_num: int | None = None
    floors_total: int | None = None
    owner: str = ""
    photo_url: str = ""
    source: str = "krisha"
    raw_text: str = ""
    posted_at: datetime | None = None
    posted_label: str = ""
    is_newbuild: bool = False
    suspicious_price: bool = False
    bucket: Bucket = "rejected"
    reject_reasons: list[str] = field(default_factory=list)
    extras: dict = field(default_factory=dict)

    @property
    def price_display(self) -> str:
        if self.price is None:
            return "цена не указана"
        return f"{self.price:,}".replace(",", " ") + f" {self.currency}"

    @property
    def freshness_key(self) -> tuple:
        """Newer first: known date, then higher Krisha id."""
        ts = self.posted_at.timestamp() if self.posted_at else 0.0
        try:
            lid = int(self.id)
        except ValueError:
            lid = 0
        return (ts, lid)

    def matches_text(self) -> str:
        return " ".join(
            part
            for part in (self.title, self.address, self.district, self.raw_text, self.owner)
            if part
        )
