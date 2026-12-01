from __future__ import annotations

import logging
import re
from typing import Any
from urllib.parse import urlencode

import httpx
from bs4 import BeautifulSoup

from almaty_flats.config import AppConfig, FiltersConfig
from almaty_flats.filters import detect_newbuild, parse_posted_label, parse_title_meta
from almaty_flats.models import Listing

logger = logging.getLogger(__name__)

BASE = "https://krisha.kz"
LIST_PATH = "/a/ajax-map-list/map/{deal}/kvartiry/{region}/"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)

DEAL_PATH = {
    "sale": "prodazha",
    "rent": "arenda",
}

_DISTRICT_RE = re.compile(r"в Алматы,\s*([^—,\n]+)", re.IGNORECASE)


class KrishaScraper:
    """Fetches Almaty flat listings via Krisha map AJAX API."""

    def __init__(self, config: AppConfig, client: httpx.Client | None = None) -> None:
        self.config = config
        self._owns_client = client is None
        self.client = client or httpx.Client(
            timeout=30.0,
            follow_redirects=True,
            headers={
                "User-Agent": USER_AGENT,
                "Accept": "application/json, text/javascript, */*; q=0.01",
                "Accept-Language": "ru-RU,ru;q=0.9,en;q=0.8",
                "X-Requested-With": "XMLHttpRequest",
            },
        )

    def close(self) -> None:
        if self._owns_client:
            self.client.close()

    def __enter__(self) -> KrishaScraper:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

    def regions(self) -> list[str]:
        districts = self.config.filters.districts
        if districts:
            return [d.alias for d in districts]
        return [self.config.city]

    def build_params(self, page: int, filters: FiltersConfig) -> list[tuple[str, str]]:
        params: list[tuple[str, str]] = [("page", str(page))]
        for room in filters.rooms:
            params.append(("das[live.rooms]", str(room)))
        if filters.price_from is not None:
            params.append(("das[price][from]", str(filters.price_from)))
        if filters.price_to is not None:
            params.append(("das[price][to]", str(filters.price_to)))
        if filters.area_from is not None:
            params.append(("das[live.square][from]", str(int(filters.area_from))))
        if filters.area_to is not None:
            params.append(("das[live.square][to]", str(int(filters.area_to))))
        if filters.secondary_only:
            # Krisha "не новостройки" tab; client still drops developer sellers.
            params.append(("das[novostroiki]", "0"))
        if filters.owners_only:
            params.append(("das[who]", "1"))
        return params

    def list_url(self, region: str) -> str:
        deal = DEAL_PATH[self.config.deal]
        return BASE + LIST_PATH.format(deal=deal, region=region)

    def fetch_page(self, region: str, page: int = 1) -> dict[str, Any]:
        url = self.list_url(region)
        params = self.build_params(page, self.config.filters)
        referer = f"{BASE}/map/{DEAL_PATH[self.config.deal]}/kvartiry/{region}/"
        logger.info("Krisha %s p%s: %s?%s", region, page, url, urlencode(params))
        response = self.client.get(url, params=params, headers={"Referer": referer})
        response.raise_for_status()
        data = response.json()
        if not isinstance(data, dict) or "html" not in data:
            raise RuntimeError(f"Unexpected Krisha response: {str(data)[:200]}")
        return data

    def fetch_listings(self, max_pages: int | None = None) -> list[Listing]:
        pages = max_pages if max_pages is not None else self.config.max_pages
        found: dict[str, Listing] = {}
        for region in self.regions():
            for page in range(1, pages + 1):
                data = self.fetch_page(region, page)
                batch = self.parse_response(data, region_alias=region)
                if not batch:
                    logger.info("Empty %s page %s, next region", region, page)
                    break
                for item in batch:
                    found[item.id] = item
                pager = data.get("pager") or ""
                if (
                    f'data-page="{page + 1}"' not in pager
                    and f"?page={page + 1}" not in pager
                ):
                    break
        return list(found.values())

    def parse_response(
        self, data: dict[str, Any], *, region_alias: str = ""
    ) -> list[Listing]:
        adverts = data.get("adverts") or {}
        soup = BeautifulSoup(data.get("html") or "", "lxml")
        listings: list[Listing] = []

        for card in soup.select(".a-map-sidebar-item[data-id]"):
            listing_id = str(card.get("data-id") or "").strip()
            if not listing_id:
                continue

            title_el = card.select_one(".a-map-sidebar-item__title")
            title = title_el.get_text(" ", strip=True) if title_el else ""
            address_el = card.select_one(".a-map-sidebar-item__address")
            address = address_el.get_text(" ", strip=True) if address_el else ""
            price_el = card.select_one(".a-map-sidebar-item__price")
            price_text = price_el.get_text(" ", strip=True) if price_el else ""
            owner_el = card.select_one(
                ".a-card__owner-label, .label-user-owner, .a-map-sidebar-item__owner"
            )
            owner = ""
            if owner_el:
                owner = " ".join(owner_el.get_text(" ", strip=True).split())
                for marker in ("Подробнее", "Специалист подтвердил"):
                    if marker in owner:
                        owner = owner.split(marker, 1)[0].strip()
                if owner.startswith("Личность подтверждена"):
                    owner = "Специалист (личность подтверждена)"

            date_el = card.select_one(".a-map-sidebar-item__date")
            posted_label = date_el.get_text(" ", strip=True) if date_el else ""
            posted_at = parse_posted_label(posted_label)

            img = card.select_one("img.a-image__img")
            photo = ""
            district = ""
            alt = ""
            if img:
                photo = img.get("src") or ""
                alt = img.get("alt") or ""
                dm = _DISTRICT_RE.search(alt)
                if dm:
                    district = dm.group(1).strip()

            meta = adverts.get(listing_id) if isinstance(adverts, dict) else None
            if not isinstance(meta, dict):
                meta = {}

            price: int | None = None
            if meta.get("price") is not None:
                try:
                    price = int(meta["price"])
                except (TypeError, ValueError):
                    price = None
            if price is None:
                digits = re.sub(r"[^\d]", "", price_text)
                # "от 43 082 226" still parses; ok for filtering
                price = int(digits) if digits else None

            photo_text_bits: list[str] = []
            if meta.get("photos"):
                photos = meta["photos"]
                if photos and isinstance(photos[0], dict):
                    photo = photos[0].get("src") or photo
                    alt = photos[0].get("alt") or alt
                    dm = _DISTRICT_RE.search(alt)
                    if dm and not district:
                        district = dm.group(1).strip()
                for ph in photos:
                    if isinstance(ph, dict):
                        photo_text_bits.append(str(ph.get("alt") or ""))
                        photo_text_bits.append(str(ph.get("title") or ""))

            if meta.get("addressTitle") and not address:
                address = str(meta["addressTitle"])
            if meta.get("title") and not title:
                title = str(meta["title"])

            rooms, area, floor, floor_num, floors_total = parse_title_meta(title)
            if meta.get("rooms") is not None:
                try:
                    rooms = int(meta["rooms"])
                except (TypeError, ValueError):
                    pass
            if meta.get("square") is not None:
                try:
                    area = float(meta["square"])
                except (TypeError, ValueError):
                    pass

            # Floor often only in HTML title, not JSON title
            if floor_num is None:
                _, _, floor, floor_num, floors_total = parse_title_meta(
                    card.get_text(" ", strip=True)
                )

            href = title_el.get("href") if title_el else None
            if not href:
                link = card.select_one("a[href*='/a/show/']")
                href = link.get("href") if link else f"/a/show/{listing_id}"
            url = href if str(href).startswith("http") else BASE + str(href)

            raw_text = " ".join(
                part
                for part in (
                    card.get_text(" ", strip=True),
                    alt,
                    *photo_text_bits,
                )
                if part
            )
            is_newbuild = detect_newbuild(raw_text, meta)

            listings.append(
                Listing(
                    id=listing_id,
                    url=url,
                    title=title or f"Объявление {listing_id}",
                    price=price,
                    address=address,
                    district=district,
                    rooms=rooms,
                    area=area,
                    floor=floor,
                    floor_num=floor_num,
                    floors_total=floors_total,
                    owner=owner or str(meta.get("ownerName") or ""),
                    photo_url=photo,
                    raw_text=raw_text,
                    posted_at=posted_at,
                    posted_label=posted_label,
                    is_newbuild=is_newbuild,
                    extras={
                        "storage": card.get("data-storage"),
                        "region_alias": region_alias,
                        "userType": meta.get("userType"),
                        "complexName": meta.get("complexName"),
                    },
                )
            )
        return listings
