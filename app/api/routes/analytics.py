from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import verify_admin_key
from app.api.errors import NotFoundError
from app.db.session import get_db
from app.repositories.support import SupportRepository
from app.schemas.analytics import GuardrailRead, GuardrailUpdate, OverviewAnalytics

router = APIRouter(tags=["Analytics & Guardrails"])


@router.get("/api/analytics/overview", response_model=OverviewAnalytics)
async def get_overview_analytics(
    session: AsyncSession = Depends(get_db),
) -> OverviewAnalytics:
    repo = SupportRepository(session)
    return await repo.get_overview_analytics()


@router.get("/api/guardrails", response_model=list[GuardrailRead])
async def list_guardrails(
    session: AsyncSession = Depends(get_db),
) -> list[GuardrailRead]:
    repo = SupportRepository(session)
    items = await repo.get_guardrails()
    return [GuardrailRead.model_validate(item) for item in items]


@router.patch(
    "/api/guardrails/{key}",
    response_model=GuardrailRead,
    dependencies=[Depends(verify_admin_key)],
)
async def toggle_guardrail(
    key: str,
    payload: GuardrailUpdate,
    session: AsyncSession = Depends(get_db),
) -> GuardrailRead:
    repo = SupportRepository(session)
    updated = await repo.update_guardrail(key=key, enabled=payload.enabled)
    if updated is None:
        raise NotFoundError(f"Guardrail '{key}' not found")
    await session.commit()
    return GuardrailRead.model_validate(updated)
