import secrets

from fastapi import Depends, Header
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.errors import UnauthorizedError
from app.config import get_settings
from app.db.session import get_db
from app.services.llm import get_llm_provider
from app.services.notifier import ManagerNotifier
from app.services.support_engine import SupportEngine


async def verify_admin_key(x_api_key: str | None = Header(default=None)) -> None:
    """Protect mutating endpoints when ADMIN_API_KEY is configured."""
    expected = get_settings().admin_api_key.strip()
    if not expected:
        return
    if not x_api_key or not secrets.compare_digest(x_api_key, expected):
        raise UnauthorizedError("Invalid or missing X-API-Key header")


async def get_support_engine(session: AsyncSession = Depends(get_db)) -> SupportEngine:
    settings = get_settings()
    llm_provider = get_llm_provider(settings)
    notifier = ManagerNotifier(
        bot_token=settings.telegram_bot_token,
        manager_chat_id=settings.manager_chat_id,
    )
    return SupportEngine(
        session=session,
        llm_provider=llm_provider,
        notifier=notifier,
        store_name=settings.store_name,
    )
