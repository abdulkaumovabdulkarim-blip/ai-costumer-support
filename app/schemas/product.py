from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ProductBase(BaseModel):
    sku: str = Field(..., min_length=2, max_length=64)
    name: str = Field(..., min_length=2, max_length=160)
    category: str = Field(..., min_length=2, max_length=80)
    description: str = Field(default="", max_length=2000)
    price: Decimal = Field(..., ge=0, decimal_places=2)
    currency: str = Field(default="USD", min_length=3, max_length=8)
    stock_quantity: int = Field(..., ge=0)
    sizes: str | None = Field(default=None, max_length=160)
    image_url: str | None = Field(default=None, max_length=500)
    is_active: bool = True


class ProductCreate(ProductBase):
    pass


class ProductUpdate(BaseModel):
    sku: str | None = Field(default=None, min_length=2, max_length=64)
    name: str | None = Field(default=None, min_length=2, max_length=160)
    category: str | None = Field(default=None, min_length=2, max_length=80)
    description: str | None = Field(default=None, max_length=2000)
    price: Decimal | None = Field(default=None, ge=0, decimal_places=2)
    currency: str | None = Field(default=None, min_length=3, max_length=8)
    stock_quantity: int | None = Field(default=None, ge=0)
    sizes: str | None = Field(default=None, max_length=160)
    image_url: str | None = Field(default=None, max_length=500)
    is_active: bool | None = None


class ProductRead(ProductBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    stock_status: Literal["in_stock", "low_stock", "out_of_stock"] = "in_stock"
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_orm_model(cls, obj: object) -> "ProductRead":
        qty = getattr(obj, "stock_quantity", 0)
        if qty <= 0:
            status: Literal["in_stock", "low_stock", "out_of_stock"] = "out_of_stock"
        elif qty <= 5:
            status = "low_stock"
        else:
            status = "in_stock"
        return cls(
            id=obj.id,  # type: ignore[attr-defined]
            sku=obj.sku,  # type: ignore[attr-defined]
            name=obj.name,  # type: ignore[attr-defined]
            category=obj.category,  # type: ignore[attr-defined]
            description=obj.description,  # type: ignore[attr-defined]
            price=obj.price,  # type: ignore[attr-defined]
            currency=obj.currency,  # type: ignore[attr-defined]
            stock_quantity=qty,
            sizes=obj.sizes,  # type: ignore[attr-defined]
            image_url=obj.image_url,  # type: ignore[attr-defined]
            is_active=obj.is_active,  # type: ignore[attr-defined]
            stock_status=status,
            created_at=obj.created_at,  # type: ignore[attr-defined]
            updated_at=obj.updated_at,  # type: ignore[attr-defined]
        )
