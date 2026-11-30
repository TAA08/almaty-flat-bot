from __future__ import annotations

import re

from almaty_flats.config import FiltersConfig
from almaty_flats.models import Listing


def _contains_any(text: str, needles: list[str]) -> bool:
    lowered = text.casefold()
    return any(n.casefold() in lowered for n in needles if n.strip())


def passes_filters(listing: Listing, filters: FiltersConfig) -> bool:
    if filters.rooms and listing.rooms is not None and listing.rooms not in filters.rooms:
        return False

    if filters.price_from is not None and listing.price is not None:
        if listing.price < filters.price_from:
            return False
    if filters.price_to is not None and listing.price is not None:
        if listing.price > filters.price_to:
            return False

    if filters.area_from is not None and listing.area is not None:
        if listing.area < filters.area_from:
            return False
    if filters.area_to is not None and listing.area is not None:
        if listing.area > filters.area_to:
            return False

    haystack = listing.matches_text()
    if filters.districts:
        if not _contains_any(haystack, filters.districts):
            return False

    if filters.owners_only:
        owner = listing.owner.casefold()
        if "хозяин" not in owner and "собственник" not in owner:
            return False

    if filters.include_keywords and not _contains_any(haystack, filters.include_keywords):
        return False

    if filters.exclude_keywords and _contains_any(haystack, filters.exclude_keywords):
        return False

    return True


_ROOMS_RE = re.compile(r"(\d+)\s*[-–]?\s*комн", re.IGNORECASE)
_AREA_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*м²")
_FLOOR_RE = re.compile(r"(\d+\s*/\s*\d+\s*этаж)", re.IGNORECASE)


def parse_title_meta(title: str) -> tuple[int | None, float | None, str]:
    rooms = None
    area = None
    floor = ""
    m = _ROOMS_RE.search(title)
    if m:
        rooms = int(m.group(1))
    m = _AREA_RE.search(title)
    if m:
        area = float(m.group(1).replace(",", "."))
    m = _FLOOR_RE.search(title)
    if m:
        floor = re.sub(r"\s+", " ", m.group(1)).strip()
    return rooms, area, floor
