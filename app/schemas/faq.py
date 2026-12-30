from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class FAQBase(BaseModel):
    category: str = Field(..., min_length=2, max_length=80)
    question: str = Field(..., min_length=3, max_length=300)
    answer: str = Field(..., min_length=3, max_length=3000)
    keywords: str = Field(default="", max_length=300)
    is_active: bool = True


class FAQCreate(FAQBase):
    pass


class FAQUpdate(BaseModel):
    category: str | None = Field(default=None, min_length=2, max_length=80)
    question: str | None = Field(default=None, min_length=3, max_length=300)
    answer: str | None = Field(default=None, min_length=3, max_length=3000)
    keywords: str | None = Field(default=None, max_length=300)
    is_active: bool | None = None


class FAQRead(FAQBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime
    updated_at: datetime
