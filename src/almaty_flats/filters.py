from __future__ import annotations

import re

from almaty_flats.config import FiltersConfig
from almaty_flats.models import Listing, SoftSignals

_ROOMS_RE = re.compile(r"(\d+)\s*[-–]?\s*комн", re.IGNORECASE)
_AREA_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*м²")
_FLOOR_PAIR_RE = re.compile(r"(\d+)\s*/\s*(\d+)\s*этаж", re.IGNORECASE)
_FLOOR_ONLY_RE = re.compile(r"(\d+)\s*этаж", re.IGNORECASE)

_LIVING_POS = (
    "жилое состояние",
    "жилом состоянии",
    "евроремонт",
    "евро ремонт",
    "хороший ремонт",
    "свежий ремонт",
    "отличный ремонт",
    "после ремонта",
    "с ремонтом",
    "чистовая",
    "дизайнерский ремонт",
)
_LIVING_NEG = (
    "под ремонт",
    "требует ремонта",
    "нужен ремонт",
    "черновая",
    "без ремонта",
    "под чистовую",
)
_BALCONY_POS = ("балкон", "лоджи", "лоджия", "лоджии")
_CORNER_NEG_MARKERS = ("не угловая", "неуголов", "неугловая", "не угловой")
_CORNER_POS_MARKERS = ("угловая", "угловой")  # after checking neg
_NEWBUILD_MARKERS = (
    "новостройка",
    "от застройщика",
    "жк «",
    'жк "',
    "жк «",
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


def detect_soft_signals(text: str) -> SoftSignals:
    lowered = text.casefold()
    living: bool | None = None
    if _contains_any(lowered, _LIVING_POS):
        living = True
    elif _contains_any(lowered, _LIVING_NEG):
        living = False

    balcony: bool | None = None
    if _contains_any(lowered, _BALCONY_POS):
        balcony = True

    not_corner: bool | None = None
    if _contains_any(lowered, _CORNER_NEG_MARKERS):
        not_corner = True
    elif "угловая" in lowered or "угловой" in lowered:
        not_corner = False

    return SoftSignals(living_condition=living, has_balcony=balcony, not_corner=not_corner)


def compute_score(soft: SoftSignals, filters: FiltersConfig) -> tuple[int, str]:
    score = 0
    if soft.living_condition is True:
        score += filters.score_living
    if soft.has_balcony is True:
        score += filters.score_balcony
    if soft.not_corner is True:
        score += filters.score_not_corner

    if score >= 80:
        label = "excellent"
    elif score >= 50:
        label = "interesting"
    else:
        label = "needs_check"
    return score, label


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
        reasons.append("новостройка")

    needles = district_needles(filters)
    if needles and not _contains_any(text, needles):
        # If scraped by district alias, district field may already be set from Krisha alt text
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

    return reasons


def evaluate_listing(listing: Listing, filters: FiltersConfig) -> Listing:
    """Apply hard/soft filters, score, and assign bucket in-place."""
    text = listing.matches_text()
    listing.soft = detect_soft_signals(text)
    listing.score, listing.score_label = compute_score(listing.soft, filters)

    if listing.price is not None and listing.area and listing.area > 0:
        per_m2 = listing.price / listing.area
        if (
            listing.price < filters.suspicious_absolute_below
            or per_m2 < filters.suspicious_price_per_m2_below
        ):
            listing.suspicious_price = True

    hard_reasons = is_excluded(listing, filters)

    # Floor hard rule / review bucket
    floor_issue = False
    if filters.exclude_first_last_floor:
        if listing.floor_num is None or listing.floors_total is None:
            floor_issue = True
        elif listing.floor_num <= 1 or listing.floor_num >= listing.floors_total:
            hard_reasons.append("первый/последний этаж")

    listing.reject_reasons = hard_reasons

    if hard_reasons:
        listing.bucket = "rejected"
    elif floor_issue:
        listing.bucket = "needs_review"
        listing.score_label = "needs_check"
    else:
        listing.bucket = "main"

    return listing


def passes_filters(listing: Listing, filters: FiltersConfig) -> bool:
    """Backward-compatible helper: True for main bucket only."""
    evaluate_listing(listing, filters)
    return listing.bucket == "main"


def detect_newbuild(text: str, meta: dict | None = None) -> bool:
    if meta:
        if meta.get("complexId") or meta.get("userType") == "complex":
            return True
        if meta.get("complexName"):
            return True
    return _contains_any(text, _NEWBUILD_MARKERS)
