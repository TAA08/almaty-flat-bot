from datetime import datetime
from zoneinfo import ZoneInfo

from almaty_flats.config import FiltersConfig, load_config
from almaty_flats.filters import evaluate_listing, parse_posted_label, parse_title_meta
from almaty_flats.models import Listing


def test_parse_title_meta_floor_pair() -> None:
    rooms, area, floor, floor_num, floors_total = parse_title_meta(
        "2-комн. квартира · 48.5 м² · 2/6 этаж"
    )
    assert rooms == 2
    assert area == 48.5
    assert floor == "2/6 этаж"
    assert floor_num == 2
    assert floors_total == 6


def test_parse_posted_label() -> None:
    now = datetime(2026, 11, 30, 15, 0, tzinfo=ZoneInfo("Asia/Almaty"))
    assert parse_posted_label("сегодня", now=now).day == 30
    assert parse_posted_label("вчера", now=now).day == 29
    assert parse_posted_label("30 ноября", now=now) == datetime(
        2026, 11, 30, 12, 0, tzinfo=ZoneInfo("Asia/Almaty")
    )


def test_matching_listing_passes() -> None:
    listing = Listing(
        id="1017000001",
        url="https://krisha.kz/a/show/1",
        title="2-комн. квартира · 50 м² · 3/9 этаж",
        price=30_000_000,
        address="Навои",
        district="Бостандыкский р-н",
        rooms=2,
        area=50,
        floor="3/9 этаж",
        floor_num=3,
        floors_total=9,
        extras={"region_alias": "almaty-bostandykskij"},
    )
    cfg = load_config("config.example.yaml").filters
    evaluate_listing(listing, cfg)
    assert listing.bucket == "main"


def test_first_last_floor_rejected() -> None:
    cfg = FiltersConfig(
        rooms=[2],
        price_to=45_000_000,
        area_from=45,
        secondary_only=True,
        exclude_first_last_floor=True,
        require_floor_info=True,
    )
    listing = Listing(
        id="2",
        url="https://krisha.kz/a/show/2",
        title="2-комн. квартира · 50 м² · 1/9 этаж",
        price=30_000_000,
        district="Алмалинский р-н",
        rooms=2,
        area=50,
        floor="1/9 этаж",
        floor_num=1,
        floors_total=9,
        extras={"region_alias": "almaty-almalinskij"},
    )
    evaluate_listing(listing, cfg)
    assert listing.bucket == "rejected"
    assert "первый/последний этаж" in listing.reject_reasons


def test_missing_floor_rejected() -> None:
    cfg = load_config("config.example.yaml").filters
    listing = Listing(
        id="3",
        url="https://krisha.kz/a/show/3",
        title="2-комн. квартира · 55 м²",
        price=28_000_000,
        district="Ауэзовский р-н",
        rooms=2,
        area=55,
        extras={"region_alias": "almaty-aujezovskij"},
    )
    evaluate_listing(listing, cfg)
    assert listing.bucket == "rejected"
    assert "этаж не указан" in listing.reject_reasons


def test_developer_primary_excluded() -> None:
    cfg = load_config("config.example.yaml").filters
    listing = Listing(
        id="4",
        url="https://krisha.kz/a/show/4",
        title="2-комн. квартира · 50 м² · 4/9 этаж",
        price=35_000_000,
        rooms=2,
        area=50,
        floor_num=4,
        floors_total=9,
        is_newbuild=True,
        raw_text="Продажа от застройщика в ЖК Test",
        extras={"region_alias": "almaty-almalinskij"},
    )
    evaluate_listing(listing, cfg)
    assert listing.bucket == "rejected"
    assert "первичка/застройщик" in listing.reject_reasons


def test_zhk_secondary_resale_allowed() -> None:
    """Квартира во вторичке внутри ЖК — не первичка."""
    from almaty_flats.filters import detect_newbuild

    assert not detect_newbuild(
        "2-комн. квартира в ЖК «Alma City», хозяин",
        {"complexId": 17871381, "complexName": "Alma City", "userType": "owner"},
    )
    assert detect_newbuild(
        "Квартиры в ЖК от застройщика",
        {"userType": "complex", "complexName": "Alma City"},
    )

    cfg = load_config("config.example.yaml").filters
    listing = Listing(
        id="5",
        url="https://krisha.kz/a/show/5",
        title="2-комн. квартира · 50 м² · 4/9 этаж",
        price=35_000_000,
        district="Ауэзовский р-н",
        rooms=2,
        area=50,
        floor_num=4,
        floors_total=9,
        is_newbuild=False,
        raw_text="ЖК «Alma City», вторичка",
        extras={
            "region_alias": "almaty-aujezovskij",
            "complexName": "Alma City",
        },
    )
    evaluate_listing(listing, cfg)
    assert listing.bucket == "main"


def test_freshness_prefers_newer_id() -> None:
    older = Listing(
        id="100",
        url="u",
        title="t",
        price=1,
        posted_at=datetime(2026, 11, 30, 12, tzinfo=ZoneInfo("Asia/Almaty")),
    )
    newer = Listing(
        id="200",
        url="u",
        title="t",
        price=1,
        posted_at=datetime(2026, 11, 30, 12, tzinfo=ZoneInfo("Asia/Almaty")),
    )
    assert newer.freshness_key > older.freshness_key
