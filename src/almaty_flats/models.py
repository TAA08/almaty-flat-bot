from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal


ScoreLabel = Literal["excellent", "interesting", "needs_check", "unscored"]
Bucket = Literal["main", "needs_review", "rejected"]


@dataclass(slots=True)
class SoftSignals:
    living_condition: bool | None = None  # True=confirmed good, False=bad, None=unknown
    has_balcony: bool | None = None
    not_corner: bool | None = None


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
    is_newbuild: bool = False
    suspicious_price: bool = False
    score: int = 0
    score_label: ScoreLabel = "unscored"
    bucket: Bucket = "rejected"
    reject_reasons: list[str] = field(default_factory=list)
    soft: SoftSignals = field(default_factory=SoftSignals)
    extras: dict = field(default_factory=dict)

    @property
    def price_display(self) -> str:
        if self.price is None:
            return "цена не указана"
        return f"{self.price:,}".replace(",", " ") + f" {self.currency}"

    @property
    def score_badge(self) -> str:
        mapping = {
            "excellent": "Отличное предложение",
            "interesting": "Интересное предложение",
            "needs_check": "Требует проверки",
            "unscored": "Без оценки",
        }
        return mapping[self.score_label]

    def matches_text(self) -> str:
        return " ".join(
            part
            for part in (self.title, self.address, self.district, self.raw_text, self.owner)
            if part
        )
