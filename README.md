# Almaty Flats → Telegram

Парсер объявлений о продаже квартир в Алматы с [Krisha.kz](https://krisha.kz) и дайджест в Telegram дважды в день.

Источник — внутренний map AJAX API Крыши (`/a/ajax-map-list/map/...`), который отдаёт карточки без обхода HTML-страниц выдачи (те закрыты SafeLine WAF).

## Что умеет

- Профиль: вторичка, 2–3 комн., до 45 млн ₸, от 45 м², 4 района Алматы
- Жёсткие фильтры + исключения (новостройки, доли, аренда, 1-й/последний этаж…)
- До 15 объявлений за дайджест, сначала самые свежие
- Дедупликация в SQLite, рассылка 2 раза в день (09:30 и 19:00, `Asia/Almaty`)
- Dry-run без Telegram для проверки фильтров

## Быстрый старт

```bash
# Python 3.12+
uv sync

cp config.example.yaml config.yaml
cp .env.example .env
# отредактируйте фильтры в config.yaml
# добавьте TELEGRAM_BOT_TOKEN и TELEGRAM_CHAT_ID в .env
```

### Telegram-бот

1. Создайте бота у [@BotFather](https://t.me/BotFather), скопируйте токен
2. Напишите боту `/start`
3. Узнайте свой `chat_id` у [@userinfobot](https://t.me/userinfobot)
4. Пропишите в `.env`:

```env
TELEGRAM_BOT_TOKEN=123456:ABC...
TELEGRAM_CHAT_ID=123456789
```

### Команды

```bash
# Проверка без Telegram (печать в консоль)
uv run almaty-flats once --dry-run

# Один реальный дайджест
uv run almaty-flats once

# Переслать подходящие ещё раз (игнор seen.db)
uv run almaty-flats once --force --dry-run

# Фоновый режим: два раза в день
uv run almaty-flats schedule
```

На сервере удобно держать `schedule` через systemd, Docker или `tmux`/`screen`.

## GitHub Actions (рекомендуется)

Чтобы рассылка шла **без ноутбука и без cloud-агента**, как постоянный cron на GitHub:

Репозиторий уже создан: https://github.com/TAA08/almaty-flat-bot

1. Secrets уже можно проверить в Settings → Secrets and variables → Actions (должны быть `TELEGRAM_BOT_TOKEN` и `TELEGRAM_CHAT_ID`).
2. Если секретов нет — добавь:
   - `TELEGRAM_BOT_TOKEN`
   - `TELEGRAM_CHAT_ID`
3. Actions → **Almaty flats digest** → Run workflow (ручная проверка).
4. Дальше GitHub сам запускает job:
   - **09:30** Алматы (`cron 30 4 * * *` UTC)
   - **19:00** Алматы (`cron 0 14 * * *` UTC)

Workflow: [`.github/workflows/digest.yml`](.github/workflows/digest.yml).  
База `data/seen.db` сохраняется между запусками через Actions Cache, чтобы не слать одно и то же.

> Cron на GitHub иногда опаздывает на несколько минут — это нормально.

## Конфиг

Смотрите `config.example.yaml`. Важные поля:

| Поле | Смысл |
|------|--------|
| `filters.rooms` | Список комнат, например `[1, 2, 3]` |
| `filters.price_from` / `price_to` | Цена в тенге |
| `filters.districts` | Подстроки района/адреса (`Медеуский`, `Навои`…) |
| `filters.owners_only` | Только «хозяин недвижимости» |
| `max_pages` | Сколько страниц Крыши смотреть (~20 объявлений на страницу) |
| `max_notify` | Лимит объявлений в одном сообщении-дайджесте |
| `schedule.times` | Время рассылки в таймзоне `Asia/Almaty` |

## Как это устроено

1. Запросы к map AJAX по районам (`almaty-aujezovskij`, `bostandykskij`, …)
2. Жёсткие фильтры + исключения (новостройки, доли, 1-й/последний этаж, без этажа `N/M`…)
3. Сортировка по свежести (дата с карточки, затем id Крыши) → до `max_notify` (15)
4. Дедуп в `data/seen.db`

Обычные страницы `/prodazha/...` из датацентров часто отдают капчу SafeLine — парсер ходит через map API.

## Тесты

```bash
uv run pytest
```

## Дисклеймер

Инструмент для личного мониторинга публичных объявлений. Соблюдайте правила Крыши, не долбите API частыми запросами и не используйте для коммерческого парсинга без разрешения площадки.
