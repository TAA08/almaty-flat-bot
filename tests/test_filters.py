from almaty_flats.config import FiltersConfig, load_config
from almaty_flats.filters import detect_soft_signals, evaluate_listing, parse_title_meta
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


def test_soft_signals_and_score() -> None:
    text = "Жилое состояние, есть балкон, квартира не угловая"
    soft = detect_soft_signals(text)
    assert soft.living_condition is True
    assert soft.has_balcony is True
    assert soft.not_corner is True

    listing = Listing(
        id="1",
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
        raw_text=text,
        extras={"region_alias": "almaty-bostandykskij"},
    )
    cfg = load_config("config.example.yaml").filters
    evaluate_listing(listing, cfg)
    assert listing.bucket == "main"
    assert listing.score == 100
    assert listing.score_label == "excellent"


def test_first_last_floor_rejected() -> None:
    cfg = FiltersConfig(
        rooms=[2],
        price_to=45_000_000,
        area_from=45,
        secondary_only=True,
        exclude_first_last_floor=True,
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


def test_missing_floor_goes_to_review() -> None:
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
    assert listing.bucket == "needs_review"


def test_newbuild_excluded() -> None:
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
        raw_text="Новостройка ЖК Test",
        extras={"region_alias": "almaty-almalinskij"},
    )
    evaluate_listing(listing, cfg)
    assert listing.bucket == "rejected"
    assert "новостройка" in listing.reject_reasons


def test_exclude_share() -> None:
    cfg = load_config("config.example.yaml").filters
    listing = Listing(
        id="5",
        url="https://krisha.kz/a/show/5",
        title="2-комн. квартира · 50 м² · 3/5 этаж",
        price=20_000_000,
        rooms=2,
        area=50,
        floor_num=3,
        floors_total=5,
        raw_text="Продаю долю в квартире",
        extras={"region_alias": "almaty-almalinskij"},
    )
    evaluate_listing(listing, cfg)
    assert listing.bucket == "rejected"
