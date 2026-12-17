"""Order bot: python -m paint_bot"""
import asyncio
import logging
import sys

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.types import BotCommand

from paint_bot.config import get_config
from paint_bot.handlers import router
from paint_bot.sheets import GoogleSheets, Sheets
from paint_bot.storage import Storage

log = logging.getLogger("paint_bot")


def build_dispatcher(storage: Storage, sheets: Sheets) -> Dispatcher:
    dp = Dispatcher()
    dp["storage"] = storage
    dp["sheets"] = sheets
    dp.include_router(router)
    return dp


async def main() -> None:
    config = get_config()
    if not config.bot_token or not config.owner_id:
        raise SystemExit("BOT_TOKEN and OWNER_ID must be set. Copy .env.example to .env and fill it in.")
    if not config.group_id:
        log.warning("GROUP_ID is not set: orders will only go to the spreadsheet")

    sheets = GoogleSheets(config.google_credentials)
    log.info("Google service account: %s", sheets.account_email)
    bot = Bot(config.bot_token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = build_dispatcher(Storage(config.settings_path), sheets)
    await bot.set_my_commands([
        BotCommand(command="start", description="Меню"),
        BotCommand(command="new", description="Новый заказ"),
        BotCommand(command="table", description="Google-таблица"),
    ])
    try:
        log.info("bot started")
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        await bot.session.close()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s",
                        handlers=[logging.StreamHandler(sys.stdout)])
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        log.info("bot stopped")
