import asyncio
import logging

from aiogram import Bot, Dispatcher

from app.bot.handlers import router
from app.bot.middlewares import DbSessionMiddleware, ErrorHandlingMiddleware
from app.config import get_settings
from app.db.session import dispose_engine, init_db
from app.logging_config import setup_logging

logger = logging.getLogger(__name__)


async def run_bot() -> None:
    settings = get_settings()
    setup_logging(settings.log_level)

    if not settings.is_telegram_configured:
        logger.warning(
            "TELEGRAM_BOT_TOKEN is not set. Bot polling is skipped (demo dashboard/API mode). "
            "Set TELEGRAM_BOT_TOKEN in .env to enable live Telegram support."
        )
        return

    await init_db()

    bot = Bot(token=settings.telegram_bot_token)
    dp = Dispatcher()

    dp.message.middleware(ErrorHandlingMiddleware())
    dp.message.middleware(DbSessionMiddleware())
    dp.include_router(router)

    logger.info(
        "Starting %s Telegram bot (LLM provider: %s)...",
        settings.store_name,
        settings.effective_llm_provider,
    )
    try:
        await dp.start_polling(bot)
    finally:
        await bot.session.close()
        await dispose_engine()


if __name__ == "__main__":
    asyncio.run(run_bot())
