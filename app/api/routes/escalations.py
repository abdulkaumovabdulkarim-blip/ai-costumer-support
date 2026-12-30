from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import verify_admin_key
from app.api.errors import NotFoundError
from app.db.models import Conversation, utc_now
from app.db.session import get_db
from app.repositories.support import SupportRepository
from app.schemas.conversation import CustomerSummary
from app.schemas.escalation import EscalationRead, EscalationUpdate

router = APIRouter(prefix="/api/escalations", tags=["Escalations"])


@router.get("", response_model=list[EscalationRead])
async def list_escalations(
    status: str | None = Query(default=None),
    session: AsyncSession = Depends(get_db),
) -> list[EscalationRead]:
    repo = SupportRepository(session)
    rows = await repo.list_escalations(status=status)
    return [
        EscalationRead(
            id=row.id,
            conversation_id=row.conversation_id,
            customer=CustomerSummary.model_validate(row.customer),
            reason=row.reason,
            trigger_message=row.trigger_message,
            status=row.status,
            priority=row.priority,
            manager_notes=row.manager_notes,
            notified_telegram=row.notified_telegram,
            created_at=row.created_at,
            resolved_at=row.resolved_at,
        )
        for row in rows
    ]


@router.patch(
    "/{escalation_id}",
    response_model=EscalationRead,
    dependencies=[Depends(verify_admin_key)],
)
async def update_escalation(
    escalation_id: int,
    payload: EscalationUpdate,
    session: AsyncSession = Depends(get_db),
) -> EscalationRead:
    repo = SupportRepository(session)
    esc = await repo.get_escalation(escalation_id)
    if esc is None:
        raise NotFoundError(f"Escalation {escalation_id} not found")

    if payload.status is not None:
        esc.status = payload.status
        if payload.status == "resolved":
            esc.resolved_at = utc_now()
        else:
            esc.resolved_at = None
    if payload.priority is not None:
        esc.priority = payload.priority
    if payload.manager_notes is not None:
        esc.manager_notes = payload.manager_notes

    if payload.resolve_conversation:
        conv = await session.get(Conversation, esc.conversation_id)
        if conv is not None:
            conv.status = "resolved"
            conv.updated_at = utc_now()

    await session.commit()
    await session.refresh(esc)
    return EscalationRead(
        id=esc.id,
        conversation_id=esc.conversation_id,
        customer=CustomerSummary.model_validate(esc.customer),
        reason=esc.reason,
        trigger_message=esc.trigger_message,
        status=esc.status,
        priority=esc.priority,
        manager_notes=esc.manager_notes,
        notified_telegram=esc.notified_telegram,
        created_at=esc.created_at,
        resolved_at=esc.resolved_at,
    )
