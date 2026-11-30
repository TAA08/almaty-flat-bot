from almaty_flats.config import AppConfig
from almaty_flats.scraper.krisha import KrishaScraper


SAMPLE = {
    "adverts": {
        "1017874597": {
            "id": 1017874597,
            "price": 29500000,
            "rooms": 2,
            "square": 36,
            "photos": [
                {
                    "src": "https://example.com/photo.jpg",
                    "alt": "2-комнатная квартира · 36 м² · 8/9 этаж, ул. Тест за 29.5 млн ₸ в Алматы, Медеуский р-н",
                }
            ],
        }
    },
    "html": """
    <div class="a-map-sidebar-item" data-id="1017874597" data-storage="live">
      <div class="a-map-sidebar-item__body">
        <div class="a-map-sidebar-item__price">29 500 000 <span>₸</span></div>
        <a class="a-map-sidebar-item__title" href="/a/show/1017874597">
          2-комн. квартира · 36 м² · 8/9 этаж
        </a>
        <div class="a-map-sidebar-item__address">Жусипбека Аймауытова 25Б</div>
        <div class="a-map-sidebar-item__owner">
          <span class="a-card__owner-label">Хозяин недвижимости</span>
        </div>
      </div>
    </div>
    """,
    "pager": '<a data-page="2" href="?page=2">2</a>',
    "page": 1,
}


def test_parse_response() -> None:
    scraper = KrishaScraper(AppConfig())
    listings = scraper.parse_response(SAMPLE, region_alias="almaty-medeuskij")
    assert len(listings) == 1
    item = listings[0]
    assert item.id == "1017874597"
    assert item.price == 29_500_000
    assert item.rooms == 2
    assert item.area == 36
    assert item.floor_num == 8
    assert item.floors_total == 9
    assert "Медеуский" in item.district
    assert item.url.endswith("/a/show/1017874597")
    assert "Хозяин" in item.owner
    assert item.extras["region_alias"] == "almaty-medeuskij"
