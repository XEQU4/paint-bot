# paint-bot

![paint-bot](docs/preview.png)

**English** | [Русский](README.ru.md)

A Telegram bot for taking orders in a small shop. Staff enter an order step by step: date, customer, phone, product, quantity, colour and a photo. The bot adds a row to a Google Sheet and posts the order card to a work group, where staff mark it as paid or unpaid.

Built with aiogram 3 and gspread (Google service account).

## Features

- **New order:** a step-by-step form with a "today" button for the date, a preview, and confirmation. If Google Sheets is unavailable, the order is kept and can be saved again after the problem is fixed.
- **Google Sheets:** the date, product, quantity and colour go to the spreadsheet. The customer's name and phone stay in Telegram. The spreadsheet and the sheet are picked from the bot; the bot checks access before saving them and adds a header row to an empty sheet.
- **Work group:** each order is posted as a photo with the details and a payment status button (🔴 unpaid / 🟢 paid). Only staff can change the status.
- **Access:** the owner (`OWNER_ID`) adds and removes staff from the bot. Anyone else gets a reply with their Telegram ID to pass on to the owner.

## Screenshots

| Menu | Order form | Preview |
|:-:|:-:|:-:|
| <img src="docs/screenshots/menu.png" width="260"> | <img src="docs/screenshots/form.png" width="260"> | <img src="docs/screenshots/order.png" width="260"> |

| Card in the group | Payment status | Spreadsheet settings |
|:-:|:-:|:-:|
| <img src="docs/screenshots/group.png" width="260"> | <img src="docs/screenshots/status.png" width="260"> | <img src="docs/screenshots/table.png" width="260"> |

## Setup

1. Create a bot with @BotFather and add it to the work group.
2. Create a Google service account:
   - in [Google Cloud Console](https://console.cloud.google.com/), create a project and enable the **Google Sheets API**;
   - under *IAM & Admin → Service Accounts*, create an account and download a JSON key;
   - put it at `data/service-account.json`.
3. In your spreadsheet, click *Share* and add the service account's email (`client_email` in the key) as an editor. The bot also shows this address in its 🗂 Table menu.
4. Fill in `.env`:

| Variable | Purpose |
|---|---|
| `BOT_TOKEN` | Bot token from @BotFather |
| `OWNER_ID` | Owner's Telegram ID |
| `GROUP_ID` | Work group ID (starts with `-`) |
| `GOOGLE_CREDENTIALS` | Path to the service account key, `data/service-account.json` by default |
| `SETTINGS_PATH` | Where the staff list and the chosen spreadsheet are stored, `data/settings.json` by default |
| `TIMEZONE` | Time zone for the "today" button, `Europe/Moscow` by default |

The key and the settings are in `data/`, which is ignored by git.

## Running

```bash
cp .env.example .env
docker compose up -d --build
```

Or without Docker (Python 3.13 and [uv](https://docs.astral.sh/uv/)):

```bash
uv sync
uv run python -m paint_bot
```

Then send `/start` to the bot, open 🗂 Table and paste the spreadsheet link.

## Tests

```bash
uv run pytest
uv run ruff check .
```

The tests run whole scenarios with a fake Telegram and a fake Google Sheets.

## License

[MIT](LICENSE)
