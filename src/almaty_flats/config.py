from __future__ import annotations

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class FiltersConfig(BaseModel):
    rooms: list[int] = Field(default_factory=lambda: [1, 2, 3])
    price_from: int | None = 15_000_000
    price_to: int | None = 55_000_000
    area_from: float | None = None
    area_to: float | None = None
    districts: list[str] = Field(default_factory=list)
    owners_only: bool = False
    include_keywords: list[str] = Field(default_factory=list)
    exclude_keywords: list[str] = Field(default_factory=list)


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
    max_pages: int = 3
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

    cfg = AppConfig.model_validate(data)
    env = EnvSettings()
    if env.telegram_bot_token:
        cfg.telegram.bot_token = env.telegram_bot_token
    if env.telegram_chat_id:
        cfg.telegram.chat_id = env.telegram_chat_id
    return cfg
