import json
from collections import Counter
from datetime import timedelta

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.models import (
    Conversation,
    Customer,
    Escalation,
    FAQItem,
    GuardrailSetting,
    Message,
    Product,
    utc_now,
)
from app.schemas.analytics import (
    DailyVolumePoint,
    IntentCount,
    OverviewAnalytics,
    RecentConversationItem,
)

INTENT_LABELS = {
    "product_inquiry": "Product & Stock",
    "faq_question": "FAQ & Policies",
    "refund_request": "Refunds",
    "order_status": "Order Status",
    "human_handoff": "Human Handoff",
    "greeting": "Greetings",
    "unknown": "Unmatched",
}


class SupportRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_or_create_customer(
        self,
        external_id: str,
        full_name: str,
        channel: str = "telegram",
        username: str | None = None,
    ) -> Customer:
        customer = await self.session.scalar(
            select(Customer).where(Customer.external_id == external_id)
        )
        now = utc_now()
        if customer is None:
            customer = Customer(
                external_id=external_id,
                full_name=full_name,
                channel=channel,
                username=username,
                created_at=now,
                last_seen_at=now,
            )
            self.session.add(customer)
            await self.session.flush()
        else:
            customer.last_seen_at = now
            if full_name:
                customer.full_name = full_name
            if username is not None:
                customer.username = username
            await self.session.flush()
        return customer

    async def get_or_create_conversation(
        self,
        customer: Customer,
        subject: str,
        conversation_id: int | None = None,
    ) -> Conversation:
        if conversation_id is not None:
            existing = await self.session.get(Conversation, conversation_id)
            if existing is not None and existing.customer_id == customer.id:
                return existing

        # Reuse latest non-resolved conversation for the customer
        stmt = (
            select(Conversation)
            .where(
                Conversation.customer_id == customer.id,
                Conversation.status.in_(["open", "escalated"]),
            )
            .order_by(Conversation.updated_at.desc())
            .limit(1)
        )
        conversation = await self.session.scalar(stmt)
        if conversation is None:
            now = utc_now()
            conversation = Conversation(
                customer_id=customer.id,
                status="open",
                handler_type="ai",
                subject=subject[:180],
                created_at=now,
                updated_at=now,
            )
            self.session.add(conversation)
            await self.session.flush()
        return conversation

    async def add_message(
        self,
        conversation_id: int,
        sender_role: str,
        content: str,
        detected_intent: str | None = None,
        confidence: float | None = None,
        grounded_product_ids: list[int] | None = None,
        grounded_faq_ids: list[int] | None = None,
        was_fallback: bool = False,
        latency_ms: int | None = None,
    ) -> Message:
        message = Message(
            conversation_id=conversation_id,
            sender_role=sender_role,
            content=content,
            detected_intent=detected_intent,
            confidence=confidence,
            grounded_product_ids=(
                json.dumps(grounded_product_ids) if grounded_product_ids else None
            ),
            grounded_faq_ids=json.dumps(grounded_faq_ids) if grounded_faq_ids else None,
            was_fallback=was_fallback,
            latency_ms=latency_ms,
            created_at=utc_now(),
        )
        self.session.add(message)
        await self.session.flush()
        return message

    async def get_recent_history(self, conversation_id: int, limit: int = 6) -> list[dict[str, str]]:
        stmt = (
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.created_at.desc(), Message.id.desc())
            .limit(limit)
        )
        rows = list((await self.session.scalars(stmt)).all())
        rows.reverse()
        return [{"role": row.sender_role, "content": row.content} for row in rows]

    async def list_conversations(
        self,
        status: str | None = None,
        search: str | None = None,
    ) -> list[Conversation]:
        stmt = (
            select(Conversation)
            .options(selectinload(Conversation.customer), selectinload(Conversation.messages))
            .join(Customer, Conversation.customer_id == Customer.id)
        )
        if status and status != "all":
            stmt = stmt.where(Conversation.status == status)
        if search:
            term = f"%{search.strip()}%"
            stmt = stmt.where(
                or_(
                    Customer.full_name.ilike(term),
                    Customer.username.ilike(term),
                    Conversation.subject.ilike(term),
                )
            )
        stmt = stmt.order_by(Conversation.updated_at.desc())
        result = await self.session.scalars(stmt)
        return list(result.unique().all())

    async def get_conversation_detail(self, conversation_id: int) -> Conversation | None:
        stmt = (
            select(Conversation)
            .options(selectinload(Conversation.customer), selectinload(Conversation.messages))
            .where(Conversation.id == conversation_id)
        )
        return await self.session.scalar(stmt)

    async def create_escalation(
        self,
        conversation: Conversation,
        customer: Customer,
        reason: str,
        trigger_message: str,
        priority: str = "normal",
        notified_telegram: bool = False,
    ) -> Escalation:
        escalation = Escalation(
            conversation_id=conversation.id,
            customer_id=customer.id,
            reason=reason[:240],
            trigger_message=trigger_message,
            status="open",
            priority=priority,
            notified_telegram=notified_telegram,
            created_at=utc_now(),
        )
        self.session.add(escalation)
        conversation.status = "escalated"
        conversation.handler_type = "human"
        conversation.updated_at = utc_now()
        await self.session.flush()
        return escalation

    async def list_escalations(self, status: str | None = None) -> list[Escalation]:
        stmt = select(Escalation).options(selectinload(Escalation.customer))
        if status and status != "all":
            stmt = stmt.where(Escalation.status == status)
        stmt = stmt.order_by(Escalation.created_at.desc())
        result = await self.session.scalars(stmt)
        return list(result.all())

    async def get_escalation(self, escalation_id: int) -> Escalation | None:
        stmt = (
            select(Escalation)
            .options(selectinload(Escalation.customer))
            .where(Escalation.id == escalation_id)
        )
        return await self.session.scalar(stmt)

    async def get_guardrails(self) -> list[GuardrailSetting]:
        result = await self.session.scalars(
            select(GuardrailSetting).order_by(GuardrailSetting.id.asc())
        )
        return list(result.all())

    async def get_guardrail_flags(self) -> dict[str, bool]:
        settings = await self.get_guardrails()
        return {item.key: item.enabled for item in settings}

    async def update_guardrail(self, key: str, enabled: bool) -> GuardrailSetting | None:
        setting = await self.session.scalar(
            select(GuardrailSetting).where(GuardrailSetting.key == key)
        )
        if setting is None:
            return None
        setting.enabled = enabled
        setting.updated_at = utc_now()
        await self.session.flush()
        await self.session.refresh(setting)
        return setting

    async def get_overview_analytics(self) -> OverviewAnalytics:
        convs = list(
            (
                await self.session.scalars(
                    select(Conversation)
                    .options(selectinload(Conversation.customer))
                    .order_by(Conversation.updated_at.desc())
                )
            ).all()
        )
        open_convs = sum(1 for c in convs if c.status in ("open", "escalated"))
        resolved_convs = sum(1 for c in convs if c.status == "resolved")
        total_convs = len(convs)

        ai_handled = sum(1 for c in convs if c.handler_type == "ai")
        ai_resolution_rate = round((ai_handled / total_convs) * 100, 1) if total_convs else 100.0

        open_escalations = (
            await self.session.scalar(
                select(func.count(Escalation.id)).where(
                    Escalation.status.in_(["open", "in_progress"])
                )
            )
        ) or 0

        avg_latency = await self.session.scalar(
            select(func.avg(Message.latency_ms)).where(
                Message.sender_role == "assistant",
                Message.latency_ms.is_not(None),
            )
        )
        avg_response_ms = int(round(avg_latency)) if avg_latency is not None else 0

        total_products = (await self.session.scalar(select(func.count(Product.id)))) or 0
        out_of_stock = (
            await self.session.scalar(
                select(func.count(Product.id)).where(Product.stock_quantity == 0)
            )
        ) or 0
        total_faqs = (await self.session.scalar(select(func.count(FAQItem.id)))) or 0

        # 7-day daily volume series
        today = utc_now().date()
        days = [today - timedelta(days=offset) for offset in range(6, -1, -1)]
        incoming_by_day: Counter = Counter()
        resolved_by_day: Counter = Counter()

        for conv in convs:
            day = conv.created_at.date()
            incoming_by_day[day] += 1
            if conv.status == "resolved" or conv.handler_type == "ai":
                resolved_by_day[day] += 1

        volume_series = [
            DailyVolumePoint(
                date=day.isoformat(),
                label=day.strftime("%a"),
                incoming=incoming_by_day.get(day, 0),
                resolved=resolved_by_day.get(day, 0),
            )
            for day in days
        ]

        # Intent distribution
        intent_rows = list(
            (
                await self.session.scalars(
                    select(Message.detected_intent).where(Message.detected_intent.is_not(None))
                )
            ).all()
        )
        intent_counter = Counter(intent_rows)
        intent_distribution = [
            IntentCount(
                intent=intent,
                label=INTENT_LABELS.get(intent, intent.replace("_", " ").title()),
                count=count,
            )
            for intent, count in intent_counter.most_common(6)
        ]

        recent_items = [
            RecentConversationItem(
                id=c.id,
                customer_name=c.customer.full_name,
                subject=c.subject,
                channel=c.customer.channel,
                status=c.status,
                handler_type=c.handler_type,
                last_intent=c.last_intent,
                updated_at=c.updated_at,
            )
            for c in convs[:6]
        ]

        return OverviewAnalytics(
            open_conversations=open_convs,
            resolved_conversations=resolved_convs,
            total_conversations=total_convs,
            ai_resolution_rate=ai_resolution_rate,
            open_escalations=open_escalations,
            avg_response_ms=avg_response_ms,
            total_products=total_products,
            out_of_stock_products=out_of_stock,
            total_faqs=total_faqs,
            volume_series=volume_series,
            intent_distribution=intent_distribution,
            recent_conversations=recent_items,
        )
