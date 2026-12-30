from types import SimpleNamespace
from unittest.mock import AsyncMock

from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.handlers import handle_catalog, handle_human, handle_start, handle_text_message
from app.bot.middlewares import ErrorHandlingMiddleware


def _fake_message(text: str = "hi") -> SimpleNamespace:
    return SimpleNamespace(
        text=text,
        from_user=SimpleNamespace(
            id=4242, first_name="Alex", last_name="Dev", username="alex_dev"
        ),
        chat=SimpleNamespace(id=4242),
        bot=SimpleNamespace(send_chat_action=AsyncMock()),
        answer=AsyncMock(),
    )


async def test_bot_start_handler():
    msg = _fake_message("/start")
    await handle_start(msg)
    msg.answer.assert_awaited_once()
    sent_text = msg.answer.call_args.args[0]
    assert "Acme Sneakers" in sent_text
    assert "/catalog" in sent_text


async def test_bot_catalog_handler(db_session: AsyncSession):
    msg = _fake_message("/catalog")
    await handle_catalog(msg, db_session)
    msg.answer.assert_awaited_once()
    sent_text = msg.answer.call_args.args[0]
    assert "CloudRunner Pro" in sent_text
    assert "$149.00" in sent_text


async def test_bot_human_escalation_handler(db_session: AsyncSession):
    msg = _fake_message("/human")
    await handle_human(msg, db_session)
    msg.answer.assert_awaited_once()
    sent_text = msg.answer.call_args.args[0]
    assert "human support manager" in sent_text.lower()


async def test_bot_text_message_handler(db_session: AsyncSession):
    msg = _fake_message("Is TrailBlazer GTX in stock?")
    await handle_text_message(msg, db_session)
    msg.bot.send_chat_action.assert_awaited_once()
    msg.answer.assert_awaited_once()
    sent_text = msg.answer.call_args.args[0]
    assert "$169.50" in sent_text
    assert "out of stock" in sent_text.lower()


async def test_bot_error_middleware_sends_friendly_fallback():
    from aiogram.types import Message

    middleware = ErrorHandlingMiddleware()
    msg = AsyncMock(spec=Message)
    msg.answer = AsyncMock()

    async def boom(_event, _data):
        raise RuntimeError("Database dropped")

    result = await middleware(boom, msg, {})
    assert result is None
    msg.answer.assert_awaited_once()
    assert "/human" in msg.answer.call_args.args[0]
