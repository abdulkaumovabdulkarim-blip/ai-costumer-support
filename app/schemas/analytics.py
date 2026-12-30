from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class DailyVolumePoint(BaseModel):
    date: str
    label: str
    incoming: int
    resolved: int


class IntentCount(BaseModel):
    intent: str
    label: str
    count: int


class RecentConversationItem(BaseModel):
    id: int
    customer_name: str
    subject: str
    channel: str
    status: str
    handler_type: str
    last_intent: str | None = None
    updated_at: datetime


class OverviewAnalytics(BaseModel):
    open_conversations: int
    resolved_conversations: int
    total_conversations: int
    ai_resolution_rate: float
    open_escalations: int
    avg_response_ms: int
    total_products: int
    out_of_stock_products: int
    total_faqs: int
    volume_series: list[DailyVolumePoint] = Field(default_factory=list)
    intent_distribution: list[IntentCount] = Field(default_factory=list)
    recent_conversations: list[RecentConversationItem] = Field(default_factory=list)


class GuardrailRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    key: str
    label: str
    description: str
    enabled: bool
    updated_at: datetime


class GuardrailUpdate(BaseModel):
    enabled: bool
