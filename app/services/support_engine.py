import logging
import time

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import FAQItem, Product, utc_now
from app.repositories.catalog import CatalogRepository
from app.repositories.support import SupportRepository
from app.schemas.faq import FAQRead
from app.schemas.product import ProductRead
from app.schemas.support import IntentType, SupportReply
from app.services.guardrails import GuardrailsValidator
from app.services.llm import LLMProvider, LLMServiceError, classify_with_rules
from app.services.notifier import ManagerNotifier

logger = logging.getLogger(__name__)


class SupportEngine:
    """Orchestrates intent detection, DB retrieval, LLM generation, guardrails, and escalation."""

    def __init__(
        self,
        session: AsyncSession,
        llm_provider: LLMProvider,
        notifier: ManagerNotifier,
        store_name: str = "Acme Sneakers",
    ) -> None:
        self.session = session
        self.catalog = CatalogRepository(session)
        self.support = SupportRepository(session)
        self.llm = llm_provider
        self.notifier = notifier
        self.guardrails = GuardrailsValidator()
        self.store_name = store_name

    async def handle_message(
        self,
        external_user_id: str,
        full_name: str,
        text: str,
        channel: str = "telegram",
        username: str | None = None,
        conversation_id: int | None = None,
    ) -> SupportReply:
        started_at = time.perf_counter()
        cleaned_text = text.strip()

        # 1. Upsert customer, conversation, and store incoming message
        customer = await self.support.get_or_create_customer(
            external_id=external_user_id,
            full_name=full_name,
            channel=channel,
            username=username,
        )
        conversation = await self.support.get_or_create_conversation(
            customer=customer,
            subject=cleaned_text[:80] or "Support inquiry",
            conversation_id=conversation_id,
        )
        await self.support.add_message(
            conversation_id=conversation.id,
            sender_role="customer",
            content=cleaned_text,
        )

        # 2. Load active guardrail flags and short conversation history
        flags = await self.support.get_guardrail_flags()
        strict_price = flags.get("strict_price_grounding", True)
        strict_stock = flags.get("strict_stock_grounding", True)
        auto_escalate = flags.get("auto_escalate_low_confidence", True)
        escalate_refunds = flags.get("escalate_refund_requests", True)
        fallback_on_llm_error = flags.get("fallback_on_llm_error", True)

        history = await self.support.get_recent_history(conversation.id, limit=6)

        # 3. Classify intent
        guardrail_notes: list[str] = []
        was_fallback = False
        try:
            intent_result = await self.llm.classify_intent(cleaned_text, history)
        except LLMServiceError as exc:
            logger.warning("LLM intent classification failed, using rules: %s", exc)
            intent_result = classify_with_rules(cleaned_text)
            was_fallback = True
            guardrail_notes.append("LLM classification unavailable; used rule-based fallback.")

        intent = intent_result.intent
        confidence = intent_result.confidence

        matched_products: list[Product] = []
        matched_faqs: list[FAQItem] = []
        escalated = False
        escalation_id: int | None = None
        reply_text = ""

        # 4. Route by intent
        if intent == IntentType.HUMAN_HANDOFF:
            esc = await self._escalate(
                conversation=conversation,
                customer=customer,
                reason="Customer requested a human manager",
                trigger_message=cleaned_text,
                priority="normal",
            )
            escalated = True
            escalation_id = esc.id
            reply_text = (
                "I've transferred your conversation to a human support manager. "
                f"Your ticket reference is #{esc.id}, and someone from the {self.store_name} team will reply shortly."
            )

        elif intent == IntentType.ORDER_STATUS:
            esc = await self._escalate(
                conversation=conversation,
                customer=customer,
                reason="Order tracking lookup requires manager access",
                trigger_message=cleaned_text,
                priority="normal",
            )
            escalated = True
            escalation_id = esc.id
            reply_text = (
                f"I don't have direct access to live order tracking yet, so I've notified a manager "
                f"(ticket #{esc.id}) to check this for you. Please share your order number if you haven't already!"
            )

        elif intent == IntentType.REFUND_REQUEST:
            matched_faqs = await self.catalog.search_faqs("return refund policy", limit=2)
            policy_note = f"\n\nFor reference: {matched_faqs[0].answer}" if matched_faqs else ""
            if escalate_refunds:
                esc = await self._escalate(
                    conversation=conversation,
                    customer=customer,
                    reason="High-priority refund request flagged by guardrail policy",
                    trigger_message=cleaned_text,
                    priority="high",
                )
                escalated = True
                escalation_id = esc.id
                guardrail_notes.append("High-priority refund escalation triggered.")
                reply_text = (
                    f"I've escalated your refund request to our support manager as high priority "
                    f"(ticket #{esc.id}).{policy_note}"
                )
            else:
                reply_text = (
                    f"Here is our return & refund policy:{policy_note}"
                    if matched_faqs
                    else "Let me connect you with a manager to review your refund request."
                )

        elif intent == IntentType.GREETING:
            reply_text = (
                f"Hi {customer.full_name}! 👋 Welcome to {self.store_name} AI Support. "
                "I can check real-time product prices and stock from our catalog, answer shipping/returns/sizing questions, "
                "or connect you with a human manager anytime. How can I help you today?"
            )

        else:
            # 5. Retrieve grounded catalog + FAQ records
            matched_products = await self.catalog.search_products(
                cleaned_text, extra_keywords=intent_result.keywords, limit=4
            )
            matched_faqs = await self.catalog.search_faqs(
                cleaned_text, extra_keywords=intent_result.keywords, limit=2
            )

            # Prioritize the stronger domain when user clearly asked one type
            if intent == IntentType.PRODUCT_INQUIRY and matched_products and len(matched_faqs) > 0:
                # Keep FAQ only if query mentions shipping/return/warranty/size cues
                if not any(
                    cue in cleaned_text.lower()
                    for cue in ("ship", "return", "refund", "warranty", "size", "fit", "clean", "pay")
                ):
                    matched_faqs = []

            if not matched_products and not matched_faqs:
                if auto_escalate:
                    esc = await self._escalate(
                        conversation=conversation,
                        customer=customer,
                        reason="No matching catalog product or FAQ found in database",
                        trigger_message=cleaned_text,
                        priority="normal",
                    )
                    escalated = True
                    escalation_id = esc.id
                    guardrail_notes.append("Unmatched query escalated to avoid hallucination.")
                    reply_text = (
                        "I couldn't find verified information matching your question in our store catalog or FAQ, "
                        "and I never guess prices or availability. I've forwarded your message to a human manager "
                        f"(ticket #{esc.id}) who will help you shortly."
                    )
                else:
                    reply_text = (
                        "I don't have verified information for that question right now. "
                        "Try asking about a product name, SKU, shipping, returns, or type 'manager' to reach our team."
                    )
            else:
                # 6. Generate grounded reply via LLM with guardrail verification
                try:
                    candidate = await self.llm.generate_grounded_reply(
                        message=cleaned_text,
                        intent=intent,
                        products=matched_products,
                        faqs=matched_faqs,
                        history=history,
                    )
                except LLMServiceError as exc:
                    logger.warning("LLM generation failed: %s", exc)
                    was_fallback = True
                    if fallback_on_llm_error:
                        guardrail_notes.append("LLM API error; sent deterministic DB facts.")
                        candidate = self.guardrails.build_deterministic_fallback(
                            matched_products, matched_faqs
                        )
                    else:
                        esc = await self._escalate(
                            conversation=conversation,
                            customer=customer,
                            reason="LLM API unavailable during reply generation",
                            trigger_message=cleaned_text,
                            priority="normal",
                        )
                        escalated = True
                        escalation_id = esc.id
                        guardrail_notes.append("LLM API error; escalated to human manager.")
                        candidate = (
                            "Our AI assistant is temporarily unavailable, so I've routed your question "
                            f"to a manager (ticket #{esc.id})."
                        )

                if not escalated:
                    validation = self.guardrails.validate_reply(
                        reply_text=candidate,
                        products=matched_products,
                        faqs=matched_faqs,
                        customer_message=cleaned_text,
                        strict_price=strict_price,
                        strict_stock=strict_stock,
                    )
                    if validation.is_valid:
                        reply_text = candidate
                    else:
                        logger.warning(
                            "Guardrail blocked LLM output: %s", validation.reasons
                        )
                        was_fallback = True
                        guardrail_notes.extend(validation.reasons)
                        reply_text = self.guardrails.build_deterministic_fallback(
                            matched_products, matched_faqs
                        )

        latency_ms = max(1, int((time.perf_counter() - started_at) * 1000))

        # 7. Save assistant response and update conversation metadata
        assistant_msg = await self.support.add_message(
            conversation_id=conversation.id,
            sender_role="assistant",
            content=reply_text,
            detected_intent=intent.value,
            confidence=confidence,
            grounded_product_ids=[p.id for p in matched_products],
            grounded_faq_ids=[f.id for f in matched_faqs],
            was_fallback=was_fallback,
            latency_ms=latency_ms,
        )
        conversation.last_intent = intent.value
        conversation.updated_at = utc_now()
        await self.session.commit()

        return SupportReply(
            conversation_id=conversation.id,
            message_id=assistant_msg.id,
            reply=reply_text,
            intent=intent,
            confidence=confidence,
            grounded_products=[ProductRead.from_orm_model(p) for p in matched_products],
            grounded_faqs=[FAQRead.model_validate(f) for f in matched_faqs],
            was_fallback=was_fallback,
            guardrail_notes=guardrail_notes,
            escalated=escalated,
            escalation_id=escalation_id,
            llm_provider=self.llm.name,
            latency_ms=latency_ms,
        )

    async def _escalate(
        self,
        conversation,
        customer,
        reason: str,
        trigger_message: str,
        priority: str = "normal",
    ):
        escalation = await self.support.create_escalation(
            conversation=conversation,
            customer=customer,
            reason=reason,
            trigger_message=trigger_message,
            priority=priority,
            notified_telegram=False,
        )
        notified = await self.notifier.notify_escalation(
            escalation_id=escalation.id,
            customer_name=customer.full_name,
            channel=customer.channel,
            reason=reason,
            trigger_message=trigger_message,
            priority=priority,
        )
        escalation.notified_telegram = notified
        await self.session.flush()
        return escalation
