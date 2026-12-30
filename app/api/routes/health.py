from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.db.session import get_db

router = APIRouter(tags=["Health"])


@router.get("/api/health")
async def health_check(session: AsyncSession = Depends(get_db)) -> dict:
    settings = get_settings()
    await session.execute(text("SELECT 1"))
    return {
        "status": "ok",
        "database": "connected",
        "llm_provider": settings.effective_llm_provider,
        "demo_mode": settings.is_demo_mode,
        "telegram_configured": settings.is_telegram_configured,
        "store_name": settings.store_name,
        "version": settings.app_version,
    }
