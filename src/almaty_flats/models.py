from __future__ import annotations

from dataclasses import dataclass, field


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
    owner: str = ""
    photo_url: str = ""
    source: str = "krisha"
    raw_text: str = ""
    extras: dict = field(default_factory=dict)

    @property
    def price_display(self) -> str:
        if self.price is None:
            return "цена не указана"
        return f"{self.price:,}".replace(",", " ") + f" {self.currency}"

    def matches_text(self) -> str:
        return " ".join(
            part
            for part in (self.title, self.address, self.district, self.raw_text, self.owner)
            if part
        )
