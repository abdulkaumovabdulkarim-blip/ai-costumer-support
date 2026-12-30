import logging
from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import Message, TelegramObject

from app.db.session import get_session_factory

logger = logging.getLogger(__name__)


class DbSessionMiddleware(BaseMiddleware):
    """Provides an async SQLAlchemy session for each incoming Telegram update."""

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        session_factory = get_session_factory()
        async with session_factory() as session:
            data["session"] = session
            try:
                return await handler(event, data)
            except Exception:
                await session.rollback()
                raise


class ErrorHandlingMiddleware(BaseMiddleware):
    """Catches unexpected handler exceptions so the bot never fails silently."""

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        try:
            return await handler(event, data)
        except Exception as exc:
            logger.exception("Telegram handler error: %s", exc)
            if isinstance(event, Message):
                try:
                    await event.answer(
                        "Sorry, something went wrong while processing your message. "
                        "Please try again in a moment or type /human to reach our support manager."
                    )
                except Exception:
                    logger.warning("Failed to send error fallback message to user.")
            return None
