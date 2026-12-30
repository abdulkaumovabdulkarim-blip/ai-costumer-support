from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.conversation import CustomerSummary


class EscalationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    conversation_id: int
    customer: CustomerSummary
    reason: str
    trigger_message: str
    status: str
    priority: str
    manager_notes: str | None = None
    notified_telegram: bool = False
    created_at: datetime
    resolved_at: datetime | None = None


class EscalationUpdate(BaseModel):
    status: Literal["open", "in_progress", "resolved"] | None = None
    priority: Literal["low", "normal", "high"] | None = None
    manager_notes: str | None = Field(default=None, max_length=2000)
    resolve_conversation: bool = False
