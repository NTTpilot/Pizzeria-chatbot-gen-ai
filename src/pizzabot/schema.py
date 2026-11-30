"""Pydantic models: the shapes of an order, of a final ticket, and of 'what's still missing'."""
from __future__ import annotations

from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


class OrderStatus(str, Enum):
    COLLECTING = "COLLECTING"      # order still empty / just started
    MISSING_INFO = "MISSING_INFO"  # something required is missing (size, quantity, address, phone, minimum)
    RECAP = "RECAP"                # everything is there: show the summary, wait for an explicit yes
    CONFIRMED = "CONFIRMED"        # locked


class OrderItem(BaseModel):
    """One line of the basket. size/quantity may be None while the customer hasn't said yet."""
    model_config = ConfigDict(validate_assignment=True)

    item_id: str
    size: Optional[str] = None
    quantity: Optional[int] = Field(default=None, ge=1)
    removed_ingredients: List[str] = Field(default_factory=list)
    supplements: List[str] = Field(default_factory=list)

    @field_validator("removed_ingredients", "supplements")
    @classmethod
    def _sorted_unique(cls, v: List[str]) -> List[str]:
        return sorted(set(v))


class FreeItem(BaseModel):
    item_id: str
    size: str
    quantity: int


class Pricing(BaseModel):
    subtotal: int
    discount: int
    delivery_fee: int
    total: int


class PricingResult(BaseModel):
    pricing: Pricing
    free_items: List[FreeItem] = Field(default_factory=list)
    minimum_order: int
    minimum_order_met: bool
    shortfall: int = 0


class Customer(BaseModel):
    phone: Optional[str] = None
    address: Optional[str] = None


class Order(BaseModel):
    restaurant: Optional[str] = None
    items: List[OrderItem] = Field(default_factory=list)
    address: Optional[str] = None
    phone: Optional[str] = None
    status: OrderStatus = OrderStatus.COLLECTING


class Ticket(BaseModel):
    """The final (or previewed) order, same shape as `expected.ticket` in tests/orders.json."""
    restaurant: str
    items: List[OrderItem]
    free_items: List[FreeItem]
    customer: Customer
    pricing: Pricing
    status: OrderStatus


class Missing(BaseModel):
    """One thing the bot must still ask for. `line` is the 0-based basket line it concerns."""
    field: str  # restaurant | items | size | quantity | address | phone | minimum_order
    line: Optional[int] = None
    item_id: Optional[str] = None
    info: Dict[str, Any] = Field(default_factory=dict)
