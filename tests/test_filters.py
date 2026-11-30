from almaty_flats.config import FiltersConfig
from almaty_flats.filters import parse_title_meta, passes_filters
from almaty_flats.models import Listing


def test_parse_title_meta() -> None:
    rooms, area, floor = parse_title_meta("2-комн. квартира · 48.5 м² · 2/6 этаж")
    assert rooms == 2
    assert area == 48.5
    assert floor == "2/6 этаж"


def test_district_and_price_filters() -> None:
    listing = Listing(
        id="1",
        url="https://krisha.kz/a/show/1",
        title="2-комн. квартира · 50 м² · 3/5 этаж",
        price=30_000_000,
        address="Навои",
        district="Бостандыкский р-н",
        rooms=2,
        area=50,
        owner="Хозяин недвижимости",
    )
    assert passes_filters(
        listing,
        FiltersConfig(
            rooms=[2],
            price_from=20_000_000,
            price_to=40_000_000,
            districts=["Бостандыкский"],
            owners_only=True,
        ),
    )
    assert not passes_filters(
        listing,
        FiltersConfig(districts=["Медеуский"]),
    )


def test_exclude_keywords() -> None:
    listing = Listing(
        id="2",
        url="https://krisha.kz/a/show/2",
        title="Продаю долю в квартире",
        price=10_000_000,
        rooms=1,
    )
    assert not passes_filters(
        listing,
        FiltersConfig(rooms=[1], exclude_keywords=["доля"]),
    )
