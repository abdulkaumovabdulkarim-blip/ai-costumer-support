from enum import StrEnum

from pydantic import BaseModel, Field

from app.schemas.faq import FAQRead
from app.schemas.product import ProductRead


class IntentType(StrEnum):
    GREETING = "greeting"
    PRODUCT_INQUIRY = "product_inquiry"
    FAQ_QUESTION = "faq_question"
    ORDER_STATUS = "order_status"
    REFUND_REQUEST = "refund_request"
    HUMAN_HANDOFF = "human_handoff"
    UNKNOWN = "unknown"


class IntentResult(BaseModel):
    intent: IntentType
    confidence: float = Field(ge=0.0, le=1.0, default=0.8)
    keywords: list[str] = Field(default_factory=list)


class SimulateChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    conversation_id: int | None = None
    customer_name: str = Field(default="Portfolio Reviewer", min_length=1, max_length=120)
    external_user_id: str = Field(default="web_reviewer_01", min_length=1, max_length=100)


class SupportReply(BaseModel):
    conversation_id: int
    message_id: int
    reply: str
    intent: IntentType
    confidence: float
    grounded_products: list[ProductRead] = Field(default_factory=list)
    grounded_faqs: list[FAQRead] = Field(default_factory=list)
    was_fallback: bool = False
    guardrail_notes: list[str] = Field(default_factory=list)
    escalated: bool = False
    escalation_id: int | None = None
    llm_provider: str = "mock"
    latency_ms: int = 0
