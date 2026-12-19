"""Application entrypoint: wires the bot, database, scheduler and delivery."""
from __future__ import annotations

import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage

from app.bot.handlers.menu import register, router
from app.bot.keyboards import main_menu
from app.bot.text_style import it
from app.config import Settings, get_settings
from app.database.repository import MessageRepository
from app.database.session import Database
from app.scheduler import build_scheduler
from app.services.delivery import DeliveryService

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("bird")


def build_send_fn(bot: Bot):
    async def send(chat_id: int, text: str) -> None:
        await bot.send_message(chat_id=chat_id, text=text)

    return send


async def main() -> None:
    settings: Settings = get_settings()

    db = Database(settings.database_url)
    await db.create_all()

    repo = MessageRepository(db)
    # Clear stale claims left over from any previous run so messages held
    # mid-delivery at shutdown become available again after a restart.
    await repo.release_all_claims()

    bot = Bot(
        token=settings.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )

    delivery = DeliveryService(repo=repo, send_fn=build_send_fn(bot))
    pairs = [
        (settings.user_x_id, settings.user_y_id),
        (settings.user_y_id, settings.user_x_id),
    ]

    dp = Dispatcher(storage=MemoryStorage())
    # Register handlers with dependencies, then attach the router.
    register(router, settings, repo)
    dp.include_router(router)

    scheduler = build_scheduler(settings, delivery, pairs)

    logger.info("Bird bot starting up")
    scheduler.start()
    logger.info(
        "Scheduler started: daily delivery at %02d:%02d %s",
        settings.delivery_hour,
        settings.delivery_minute,
        settings.timezone,
    )

    # Ping each authorized user so the reply keyboard is ready.
    for uid in (settings.user_x_id, settings.user_y_id):
        try:
            await bot.send_message(
                uid, it("Bird is running. Choose an option below."), reply_markup=main_menu()
            )
        except Exception as exc:  # noqa: BLE001 - user may have blocked the bot
            logger.warning("Could not ping user %s on startup: %s", uid, exc)

    try:
        await dp.start_polling(bot)
    finally:
        scheduler.shutdown(wait=False)
        await bot.session.close()
        await db.dispose()


if __name__ == "__main__":
    from app.config import ConfigError, ENV_FILE

    try:
        get_settings()
    except ConfigError as err:
        # Fail fast with a clear message; never print the bot token.
        logger.error("Configuration error: %s", err)
        logger.error(
            "Create a .env file at %s with BOT_TOKEN, USER_X_ID, USER_Y_ID "
            "(see .env.example).",
            ENV_FILE,
        )
        raise SystemExit(1)
    asyncio.run(main())
