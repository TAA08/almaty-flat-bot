from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from almaty_flats.config import load_config
from almaty_flats.pipeline import run_once
from almaty_flats.scheduler import start_scheduler


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="almaty-flats",
        description="Парсер квартир Алматы (Krisha.kz) → Telegram дважды в день",
    )
    parser.add_argument(
        "-c",
        "--config",
        default="config.yaml",
        help="Путь к config.yaml (по умолчанию ./config.yaml или config.example.yaml)",
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Подробные логи",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    once = sub.add_parser("once", help="Один прогон: спарсить и отправить дайджест")
    once.add_argument(
        "--force",
        action="store_true",
        help="Игнорировать already-seen и отправить подходящие снова",
    )
    once.add_argument(
        "--dry-run",
        action="store_true",
        help="Печатать дайджест в консоль, не слать в Telegram",
    )

    sub.add_parser(
        "schedule",
        help="Запустить планировщик (два раза в день по config.schedule)",
    )

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    config_path = Path(args.config)
    config = load_config(config_path if config_path.exists() else None)

    if args.command == "once":
        if args.dry_run:
            config.telegram.dry_run = True
        notified = run_once(config, force_all=args.force)
        print(f"Готово: отправлено {len(notified)} объявлений.")
        return 0

    if args.command == "schedule":
        if not config.telegram.dry_run and (
            not config.telegram.bot_token or not config.telegram.chat_id
        ):
            print(
                "Нужны TELEGRAM_BOT_TOKEN и TELEGRAM_CHAT_ID "
                "(или telegram.* в config.yaml). "
                "Для проверки без бота: telegram.dry_run: true",
                file=sys.stderr,
            )
            return 2
        start_scheduler(config)
        return 0

    parser.error(f"Unknown command: {args.command}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
