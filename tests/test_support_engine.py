from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Escalation
from app.schemas.support import IntentType
from app.services.llm import DeterministicMockProvider
from app.services.support_engine import SupportEngine
from tests.conftest import FakeNotifier, ScriptedLLMProvider


async def test_product_inquiry_returns_grounded_price_and_stock(db_session: AsyncSession):
    notifier = FakeNotifier()
    engine = SupportEngine(db_session, DeterministicMockProvider(), notifier)

    reply = await engine.handle_message(
        external_user_id="tg_9001",
        full_name="Test Buyer",
        text="How much is the CloudRunner Pro and is it in stock?",
    )
    assert reply.intent == IntentType.PRODUCT_INQUIRY
    assert "$149.00" in reply.reply
    assert "18" in reply.reply
    assert reply.escalated is False
    assert len(reply.grounded_products) == 1
    assert reply.grounded_products[0].sku == "ACME-RUN-001"


async def test_out_of_stock_product_reports_zero_stock(db_session: AsyncSession):
    engine = SupportEngine(db_session, DeterministicMockProvider(), FakeNotifier())
    reply = await engine.handle_message(
        external_user_id="tg_9002",
        full_name="Test Buyer",
        text="Is TrailBlazer GTX in stock?",
    )
    assert "out of stock" in reply.reply.lower()
    assert "$169.50" in reply.reply
    assert reply.grounded_products[0].stock_quantity == 0


async def test_guardrail_blocks_hallucinated_llm_reply(db_session: AsyncSession):
    hallucinating_llm = ScriptedLLMProvider(
        intent=IntentType.PRODUCT_INQUIRY,
        reply="CloudRunner Pro is only $49.99 and we have 999 pairs in stock!",
    )
    engine = SupportEngine(db_session, hallucinating_llm, FakeNotifier())
    reply = await engine.handle_message(
        external_user_id="tg_9003",
        full_name="Test Buyer",
        text="Price for CloudRunner Pro?",
    )
    assert reply.was_fallback is True
    assert "$49.99" not in reply.reply
    assert "$149.00" in reply.reply
    assert "18" in reply.reply
    assert len(reply.guardrail_notes) >= 1


async def test_faq_question_returns_policy_answer(db_session: AsyncSession):
    engine = SupportEngine(db_session, DeterministicMockProvider(), FakeNotifier())
    reply = await engine.handle_message(
        external_user_id="tg_9004",
        full_name="Test Buyer",
        text="What is your return policy?",
    )
    assert reply.intent == IntentType.FAQ_QUESTION
    assert "30 days" in reply.reply
    assert reply.escalated is False


async def test_unknown_query_escalates_instead_of_hallucinating(db_session: AsyncSession):
    notifier = FakeNotifier()
    engine = SupportEngine(db_session, DeterministicMockProvider(), notifier)
    before = await db_session.scalar(select(func.count(Escalation.id)))

    reply = await engine.handle_message(
        external_user_id="tg_9005",
        full_name="Test Buyer",
        text="Do you sell flux capacitors for DeLoreans?",
    )
    after = await db_session.scalar(select(func.count(Escalation.id)))
    assert reply.escalated is True
    assert reply.escalation_id is not None
    assert (after or 0) == (before or 0) + 1
    assert len(notifier.calls) == 1


async def test_explicit_human_handoff_notifies_manager(db_session: AsyncSession):
    notifier = FakeNotifier()
    engine = SupportEngine(db_session, DeterministicMockProvider(), notifier)
    reply = await engine.handle_message(
        external_user_id="tg_9006",
        full_name="VIP Customer",
        text="Please connect me to a human manager",
    )
    assert reply.intent == IntentType.HUMAN_HANDOFF
    assert reply.escalated is True
    assert len(notifier.calls) == 1
    assert notifier.calls[0]["customer_name"] == "VIP Customer"


async def test_refund_request_escalates_high_priority(db_session: AsyncSession):
    notifier = FakeNotifier()
    engine = SupportEngine(db_session, DeterministicMockProvider(), notifier)
    reply = await engine.handle_message(
        external_user_id="tg_9007",
        full_name="Unhappy Buyer",
        text="I need a refund for my order",
    )
    assert reply.intent == IntentType.REFUND_REQUEST
    assert reply.escalated is True
    assert "30 days" in reply.reply
    assert notifier.calls[0]["priority"] == "high"


async def test_llm_outage_degrades_gracefully_with_db_facts(db_session: AsyncSession):
    failing_llm = ScriptedLLMProvider(raise_on_classify=True, raise_on_reply=True)
    engine = SupportEngine(db_session, failing_llm, FakeNotifier())
    reply = await engine.handle_message(
        external_user_id="tg_9008",
        full_name="Test Buyer",
        text="How much is the UrbanGlide Classic?",
    )
    assert reply.was_fallback is True
    assert "$119.00" in reply.reply
    assert "24" in reply.reply
    assert reply.escalated is False
