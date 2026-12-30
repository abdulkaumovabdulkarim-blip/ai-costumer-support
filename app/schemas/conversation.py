from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.product import ProductRead


class CustomerSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    external_id: str
    channel: str
    username: str | None = None
    full_name: str


class MessageRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    conversation_id: int
    sender_role: str
    content: str
    detected_intent: str | None = None
    confidence: float | None = None
    grounded_product_ids: list[int] = Field(default_factory=list)
    grounded_faq_ids: list[int] = Field(default_factory=list)
    grounded_products: list[ProductRead] = Field(default_factory=list)
    was_fallback: bool = False
    latency_ms: int | None = None
    created_at: datetime


class ConversationSummary(BaseModel):
    id: int
    customer: CustomerSummary
    status: str
    handler_type: str
    last_intent: str | None = None
    subject: str
    last_message_preview: str = ""
    message_count: int = 0
    created_at: datetime
    updated_at: datetime


class ConversationDetail(BaseModel):
    id: int
    customer: CustomerSummary
    status: str
    handler_type: str
    last_intent: str | None = None
    subject: str
    created_at: datetime
    updated_at: datetime
    messages: list[MessageRead] = Field(default_factory=list)


class ManagerReplyRequest(BaseModel):
    content: str = Field(..., min_length=1, max_length=2000)


class ConversationStatusUpdate(BaseModel):
    status: Literal["open", "escalated", "resolved"]
