from __future__ import annotations

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class DistrictConfig(BaseModel):
    """Krisha region alias + names used for text matching."""

    alias: str
    names: list[str] = Field(default_factory=list)


class FiltersConfig(BaseModel):
    rooms: list[int] = Field(default_factory=lambda: [2, 3])
    price_from: int | None = None
    price_to: int | None = 45_000_000
    area_from: float | None = 45
    area_to: float | None = None
    # Secondary market only (exclude developer/primary; ЖК resale is OK)
    secondary_only: bool = True
    # Hard: floor must not be first or last; missing floor → reject
    exclude_first_last_floor: bool = True
    require_floor_info: bool = True
    owners_only: bool = False
    districts: list[DistrictConfig] = Field(default_factory=list)
    district_keywords: list[str] = Field(default_factory=list)
    include_keywords: list[str] = Field(default_factory=list)
    exclude_keywords: list[str] = Field(
        default_factory=lambda: [
            "доля",
            "комната в",
            "койко",
            "хостел",
            "общежити",
            "таунхаус",
            "участок",
            "свободного назначения",
            "офис",
            "магазин",
        ]
    )
    # Flag suspiciously cheap offers (still kept if hard filters pass)
    suspicious_price_per_m2_below: int = 350_000
    suspicious_absolute_below: int = 12_000_000


class ScheduleConfig(BaseModel):
    timezone: str = "Asia/Almaty"
    times: list[str] = Field(default_factory=lambda: ["09:30", "19:00"])


class TelegramConfig(BaseModel):
    bot_token: str = ""
    chat_id: str = ""
    dry_run: bool = False


class StorageConfig(BaseModel):
    path: str = "data/seen.db"


class AppConfig(BaseModel):
    city: str = "almaty"
    deal: Literal["sale", "rent"] = "sale"
    filters: FiltersConfig = Field(default_factory=FiltersConfig)
    # Pages per district alias
    max_pages: int = 2
    # Cap per digest; prefer freshest matches
    max_notify: int = 15
    schedule: ScheduleConfig = Field(default_factory=ScheduleConfig)
    telegram: TelegramConfig = Field(default_factory=TelegramConfig)
    storage: StorageConfig = Field(default_factory=StorageConfig)


class EnvSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    telegram_bot_token: str = ""
    telegram_chat_id: str = ""


DEFAULT_DISTRICTS = [
    DistrictConfig(
        alias="almaty-aujezovskij",
        names=["Ауэзовский", "Ауэзовский р-н", "Ауэзовский район"],
    ),
    DistrictConfig(
        alias="almaty-bostandykskij",
        names=["Бостандыкский", "Бостандыкский р-н", "Бостандыкский район"],
    ),
    DistrictConfig(
        alias="almaty-nauryzbajskiy",
        names=["Наурызбайский", "Наурызбайский р-н", "Наурызбайский район"],
    ),
    DistrictConfig(
        alias="almaty-almalinskij",
        names=["Алмалинский", "Алмалинский р-н", "Алмалинский район"],
    ),
]


def load_config(path: Path | str | None = None) -> AppConfig:
    config_path = Path(path) if path else Path("config.yaml")
    if not config_path.exists():
        example = Path("config.example.yaml")
        if example.exists():
            data = yaml.safe_load(example.read_text(encoding="utf-8")) or {}
        else:
            data = {}
    else:
        data = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}

    # Drop obsolete scoring keys from older configs without failing.
    filters = data.get("filters")
    if isinstance(filters, dict):
        for key in (
            "score_living",
            "score_balcony",
            "score_not_corner",
        ):
            filters.pop(key, None)
    data.pop("max_review_notify", None)

    cfg = AppConfig.model_validate(data)
    if not cfg.filters.districts:
        cfg.filters.districts = list(DEFAULT_DISTRICTS)

    env = EnvSettings()
    if env.telegram_bot_token:
        cfg.telegram.bot_token = env.telegram_bot_token
    if env.telegram_chat_id:
        cfg.telegram.chat_id = env.telegram_chat_id
    return cfg
