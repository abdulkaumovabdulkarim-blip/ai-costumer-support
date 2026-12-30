import json

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import verify_admin_key
from app.api.errors import NotFoundError
from app.db.models import utc_now
from app.db.session import get_db
from app.repositories.catalog import CatalogRepository
from app.repositories.support import SupportRepository
from app.schemas.conversation import (
    ConversationDetail,
    ConversationStatusUpdate,
    ConversationSummary,
    CustomerSummary,
    ManagerReplyRequest,
    MessageRead,
)
from app.schemas.product import ProductRead

router = APIRouter(prefix="/api/conversations", tags=["Conversations"])


def _parse_id_list(raw: str | None) -> list[int]:
    if not raw:
        return []
    try:
        data = json.loads(raw)
        if isinstance(data, list):
            return [int(x) for x in data]
    except (ValueError, TypeError):
        return []
    return []


@router.get("", response_model=list[ConversationSummary])
async def list_conversations(
    status: str | None = Query(default=None),
    search: str | None = Query(default=None),
    session: AsyncSession = Depends(get_db),
) -> list[ConversationSummary]:
    repo = SupportRepository(session)
    rows = await repo.list_conversations(status=status, search=search)
    results: list[ConversationSummary] = []
    for conv in rows:
        last_preview = conv.messages[-1].content[:100] if conv.messages else ""
        results.append(
            ConversationSummary(
                id=conv.id,
                customer=CustomerSummary.model_validate(conv.customer),
                status=conv.status,
                handler_type=conv.handler_type,
                last_intent=conv.last_intent,
                subject=conv.subject,
                last_message_preview=last_preview,
                message_count=len(conv.messages),
                created_at=conv.created_at,
                updated_at=conv.updated_at,
            )
        )
    return results


@router.get("/{conversation_id}", response_model=ConversationDetail)
async def get_conversation(
    conversation_id: int,
    session: AsyncSession = Depends(get_db),
) -> ConversationDetail:
    support_repo = SupportRepository(session)
    catalog_repo = CatalogRepository(session)

    conv = await support_repo.get_conversation_detail(conversation_id)
    if conv is None:
        raise NotFoundError(f"Conversation {conversation_id} not found")

    all_product_ids: set[int] = set()
    parsed_prod_map: dict[int, list[int]] = {}
    parsed_faq_map: dict[int, list[int]] = {}
    for msg in conv.messages:
        p_ids = _parse_id_list(msg.grounded_product_ids)
        f_ids = _parse_id_list(msg.grounded_faq_ids)
        parsed_prod_map[msg.id] = p_ids
        parsed_faq_map[msg.id] = f_ids
        all_product_ids.update(p_ids)

    products_by_id = {}
    if all_product_ids:
        products = await catalog_repo.get_products_by_ids(list(all_product_ids))
        products_by_id = {p.id: ProductRead.from_orm_model(p) for p in products}

    messages_read = [
        MessageRead(
            id=msg.id,
            conversation_id=msg.conversation_id,
            sender_role=msg.sender_role,
            content=msg.content,
            detected_intent=msg.detected_intent,
            confidence=msg.confidence,
            grounded_product_ids=parsed_prod_map[msg.id],
            grounded_faq_ids=parsed_faq_map[msg.id],
            grounded_products=[
                products_by_id[pid]
                for pid in parsed_prod_map[msg.id]
                if pid in products_by_id
            ],
            was_fallback=msg.was_fallback,
            latency_ms=msg.latency_ms,
            created_at=msg.created_at,
        )
        for msg in conv.messages
    ]

    return ConversationDetail(
        id=conv.id,
        customer=CustomerSummary.model_validate(conv.customer),
        status=conv.status,
        handler_type=conv.handler_type,
        last_intent=conv.last_intent,
        subject=conv.subject,
        created_at=conv.created_at,
        updated_at=conv.updated_at,
        messages=messages_read,
    )


@router.post(
    "/{conversation_id}/reply",
    response_model=MessageRead,
    dependencies=[Depends(verify_admin_key)],
)
async def manager_reply(
    conversation_id: int,
    payload: ManagerReplyRequest,
    session: AsyncSession = Depends(get_db),
) -> MessageRead:
    repo = SupportRepository(session)
    conv = await repo.get_conversation_detail(conversation_id)
    if conv is None:
        raise NotFoundError(f"Conversation {conversation_id} not found")

    conv.handler_type = "human"
    conv.updated_at = utc_now()
    msg = await repo.add_message(
        conversation_id=conv.id,
        sender_role="manager",
        content=payload.content.strip(),
    )
    await session.commit()
    return MessageRead(
        id=msg.id,
        conversation_id=msg.conversation_id,
        sender_role=msg.sender_role,
        content=msg.content,
        detected_intent=msg.detected_intent,
        confidence=msg.confidence,
        was_fallback=msg.was_fallback,
        latency_ms=msg.latency_ms,
        created_at=msg.created_at,
    )


@router.patch(
    "/{conversation_id}/status",
    response_model=ConversationSummary,
    dependencies=[Depends(verify_admin_key)],
)
async def update_conversation_status(
    conversation_id: int,
    payload: ConversationStatusUpdate,
    session: AsyncSession = Depends(get_db),
) -> ConversationSummary:
    repo = SupportRepository(session)
    conv = await repo.get_conversation_detail(conversation_id)
    if conv is None:
        raise NotFoundError(f"Conversation {conversation_id} not found")
    conv.status = payload.status
    conv.updated_at = utc_now()
    await session.commit()
    last_preview = conv.messages[-1].content[:100] if conv.messages else ""
    return ConversationSummary(
        id=conv.id,
        customer=CustomerSummary.model_validate(conv.customer),
        status=conv.status,
        handler_type=conv.handler_type,
        last_intent=conv.last_intent,
        subject=conv.subject,
        last_message_preview=last_preview,
        message_count=len(conv.messages),
        created_at=conv.created_at,
        updated_at=conv.updated_at,
    )
