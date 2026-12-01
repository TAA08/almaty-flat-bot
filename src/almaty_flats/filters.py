from __future__ import annotations

import re
from datetime import datetime
from zoneinfo import ZoneInfo

from almaty_flats.config import FiltersConfig
from almaty_flats.models import Listing

_ROOMS_RE = re.compile(r"(\d+)\s*[-–]?\s*комн", re.IGNORECASE)
_AREA_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*м²")
_FLOOR_PAIR_RE = re.compile(r"(\d+)\s*/\s*(\d+)\s*этаж", re.IGNORECASE)
_FLOOR_ONLY_RE = re.compile(r"(\d+)\s*этаж", re.IGNORECASE)

# Primary-market / developer signals only.
# Presence of ЖК / complexId / complexName is NOT enough: secondary resale
# inside a residential complex is allowed.
_PRIMARY_MARKERS = (
    "от застройщика",
    "продажа от застройщика",
    "квартира от застройщика",
    "от строительной компании",
)
_EXCLUSION_EXTRA = (
    "аренда",
    "посуточно",
    "посуточн",
    "доля в квартире",
    "продаю долю",
    "продажу доли",
    "койко-место",
    "койко место",
    "комната в квартире",
    "таунхаус",
    "зем. участок",
    "земельный участок",
)

_MONTHS_RU = {
    "января": 1,
    "февраля": 2,
    "марта": 3,
    "апреля": 4,
    "мая": 5,
    "июня": 6,
    "июля": 7,
    "августа": 8,
    "сентября": 9,
    "октября": 10,
    "ноября": 11,
    "декабря": 12,
}
_DATE_RE = re.compile(
    r"(\d{1,2})\s+(" + "|".join(_MONTHS_RU.keys()) + r")(?:\s+(\d{4}))?",
    re.IGNORECASE,
)


def _contains_any(text: str, needles: tuple[str, ...] | list[str]) -> bool:
    lowered = text.casefold()
    return any(n.casefold() in lowered for n in needles if n and n.strip())


def parse_title_meta(title: str) -> tuple[int | None, float | None, str, int | None, int | None]:
    rooms = None
    area = None
    floor = ""
    floor_num = None
    floors_total = None

    m = _ROOMS_RE.search(title)
    if m:
        rooms = int(m.group(1))
    m = _AREA_RE.search(title)
    if m:
        area = float(m.group(1).replace(",", "."))
    m = _FLOOR_PAIR_RE.search(title)
    if m:
        floor_num = int(m.group(1))
        floors_total = int(m.group(2))
        floor = f"{floor_num}/{floors_total} этаж"
    else:
        m = _FLOOR_ONLY_RE.search(title)
        if m:
            floor_num = int(m.group(1))
            floor = f"{floor_num} этаж"
    return rooms, area, floor, floor_num, floors_total


def parse_posted_label(label: str, *, now: datetime | None = None) -> datetime | None:
    """Parse Krisha card dates like 'сегодня', 'вчера', '30 ноября'."""
    text = " ".join((label or "").casefold().split())
    if not text:
        return None

    tz = ZoneInfo("Asia/Almaty")
    now = now or datetime.now(tz)
    if now.tzinfo is None:
        now = now.replace(tzinfo=tz)

    if text == "сегодня":
        return now.replace(hour=23, minute=59, second=0, microsecond=0)
    if text == "вчера":
        day = now.fromordinal(now.toordinal() - 1)
        return day.replace(hour=12, minute=0, second=0, microsecond=0, tzinfo=tz)

    m = _DATE_RE.search(text)
    if not m:
        return None
    day = int(m.group(1))
    month = _MONTHS_RU[m.group(2).casefold()]
    year = int(m.group(3)) if m.group(3) else now.year
    try:
        dt = datetime(year, month, day, 12, 0, tzinfo=tz)
    except ValueError:
        return None
    # If date is far in the future (year omitted near Jan), roll back a year.
    if dt > now.replace(hour=23, minute=59) and not m.group(3):
        dt = dt.replace(year=year - 1)
    return dt


def district_needles(filters: FiltersConfig) -> list[str]:
    names: list[str] = list(filters.district_keywords)
    for district in filters.districts:
        names.extend(district.names)
    return names


def is_excluded(listing: Listing, filters: FiltersConfig) -> list[str]:
    reasons: list[str] = []
    text = listing.matches_text()

    if listing.price is None:
        reasons.append("нет цены")
    if filters.price_to is not None and listing.price is not None and listing.price > filters.price_to:
        reasons.append("выше бюджета")
    if filters.price_from is not None and listing.price is not None and listing.price < filters.price_from:
        reasons.append("ниже min цены")

    if filters.rooms:
        if listing.rooms is None or listing.rooms not in filters.rooms:
            reasons.append("комнатность")

    if filters.area_from is not None:
        if listing.area is None or listing.area < filters.area_from:
            reasons.append("площадь < min")
    if filters.area_to is not None and listing.area is not None and listing.area > filters.area_to:
        reasons.append("площадь > max")

    if filters.secondary_only and listing.is_newbuild:
        reasons.append("первичка/застройщик")

    needles = district_needles(filters)
    if needles and not _contains_any(text, needles):
        if listing.district and _contains_any(listing.district, needles):
            pass
        elif listing.extras.get("region_alias"):
            aliases = {d.alias for d in filters.districts}
            if listing.extras.get("region_alias") not in aliases:
                reasons.append("район")
        else:
            reasons.append("район")

    if filters.owners_only:
        owner = listing.owner.casefold()
        if "хозяин" not in owner and "собственник" not in owner:
            reasons.append("не хозяин")

    if filters.exclude_keywords and _contains_any(text, filters.exclude_keywords):
        reasons.append("exclude_keywords")
    if _contains_any(text, _EXCLUSION_EXTRA):
        reasons.append("exclusion")

    if filters.include_keywords and not _contains_any(text, filters.include_keywords):
        reasons.append("include_keywords")

    if filters.require_floor_info or filters.exclude_first_last_floor:
        if listing.floor_num is None or listing.floors_total is None:
            reasons.append("этаж не указан")
        elif filters.exclude_first_last_floor and (
            listing.floor_num <= 1 or listing.floor_num >= listing.floors_total
        ):
            reasons.append("первый/последний этаж")

    return reasons


def evaluate_listing(listing: Listing, filters: FiltersConfig) -> Listing:
    """Apply hard filters and assign bucket in-place."""
    if listing.price is not None and listing.area and listing.area > 0:
        per_m2 = listing.price / listing.area
        if (
            listing.price < filters.suspicious_absolute_below
            or per_m2 < filters.suspicious_price_per_m2_below
        ):
            listing.suspicious_price = True

    hard_reasons = is_excluded(listing, filters)
    listing.reject_reasons = hard_reasons
    listing.bucket = "rejected" if hard_reasons else "main"
    return listing


def passes_filters(listing: Listing, filters: FiltersConfig) -> bool:
    evaluate_listing(listing, filters)
    return listing.bucket == "main"


def detect_newbuild(text: str, meta: dict | None = None) -> bool:
    """True for developer/primary sales, not for secondary flats in a ЖК."""
    if meta and meta.get("userType") == "complex":
        return True
    owner = ""
    if meta:
        owner = str(meta.get("ownerName") or "")
    haystack = f"{text} {owner}".strip()
    if _contains_any(haystack, _PRIMARY_MARKERS):
        return True
    if _contains_any(owner, ("застройщик",)):
        return True
    return False
