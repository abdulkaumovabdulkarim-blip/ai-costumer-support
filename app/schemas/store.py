from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class StoreProductInput(BaseModel):
    sku: str = Field(..., min_length=2, max_length=64)
    name: str = Field(..., min_length=2, max_length=160)
    category: str = Field(default="General", min_length=2, max_length=80)
    description: str = Field(default="", max_length=2000)
    price: Decimal = Field(..., ge=0, decimal_places=2)
    stock_quantity: int = Field(default=0, ge=0)
    sizes: str | None = Field(default=None, max_length=160)


class StoreFAQInput(BaseModel):
    category: str = Field(default="General", min_length=2, max_length=80)
    question: str = Field(..., min_length=3, max_length=300)
    answer: str = Field(..., min_length=3, max_length=3000)
    keywords: str = Field(default="", max_length=300)


class StoreProfileRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    industry: str
    currency: str
    welcome_message: str
    updated_at: datetime
    products_count: int = 0
    faqs_count: int = 0


class StoreSetupRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    industry: str = Field(default="E-Commerce", min_length=2, max_length=80)
    currency: str = Field(default="USD", min_length=3, max_length=8)
    welcome_message: str = Field(
        default="Ask about live prices, stock availability, shipping, or returns.",
        min_length=3,
        max_length=500,
    )
    preset: Literal["sneakers", "electronics", "skincare", "custom"] = "custom"
    products: list[StoreProductInput] = Field(default_factory=list)
    faqs: list[StoreFAQInput] = Field(default_factory=list)


class StoreSetupResponse(BaseModel):
    store: StoreProfileRead
    products_count: int
    faqs_count: int
    env_snippet: str
