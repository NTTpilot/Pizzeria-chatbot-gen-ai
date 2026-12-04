"""All the money. Plain integer arithmetic in DA - the LLM never computes a price.

Rules (same as tests/README.md):
- unit price = menu price for the size + supplements priced for that same size; line = unit * quantity
- delivery fee = restaurant fee, except 0 if subtotal >= free_above, or r3 on Thursday
- r2: 10% off the subtotal when subtotal >= 3000 (before delivery)
- r1 on Tuesday: one free Soda 33cl per Large pizza (listed in free_items, price 0)
- minimum order: subtotal >= restaurant minimum (waived for r3 on Thursday)
- total = subtotal - discount + delivery_fee
"""
from __future__ import annotations

from typing import List

from .data import get_restaurant, get_supplement, normalize, require_item
from .errors import OrderError
from .schema import FreeItem, Order, OrderItem, Pricing, PricingResult

DAYS = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")

R2_DISCOUNT_MIN_SUBTOTAL = 3000
R2_DISCOUNT_PERCENT = 10
R1_FREE_DRINK_DAY = "mardi"
R1_FREE_DRINK = ("r1_soda", "33cl")
R3_FREE_DELIVERY_DAY = "jeudi"


# Checks day.
def check_day(day: str) -> str:
    d = normalize(day)
    if d not in DAYS:
        raise OrderError("INVALID_DAY", f"'{day}' is not a day of the week", valid=list(DAYS))
    return d


# Handles line is complete.
def line_is_complete(line: OrderItem) -> bool:
    return line.size is not None and line.quantity is not None


# Handles line unit price.
def line_unit_price(rid: str, line: OrderItem) -> int:
    if line.size is None:
        raise OrderError("INCOMPLETE_ORDER", f"Size missing for {line.item_id}")
    item = require_item(rid, line.item_id)
    price = item["prices"][line.size]
    for sid in line.supplements:
        price += get_supplement(rid, sid)["prices"][line.size]
    return price


# Creates or computes pricing.
def compute_pricing(order: Order, day: str) -> PricingResult:
    day = check_day(day)
    if order.restaurant is None:
        raise OrderError("NO_RESTAURANT", "No restaurant chosen yet")
    if not order.items or not all(line_is_complete(l) for l in order.items):
        raise OrderError("INCOMPLETE_ORDER", "Every line needs a size and a quantity before pricing")
    rid = order.restaurant
    resto = get_restaurant(rid)
    delivery = resto["delivery"]

    subtotal = sum(line_unit_price(rid, l) * l.quantity for l in order.items)

    discount = 0
    if rid == "r2" and subtotal >= R2_DISCOUNT_MIN_SUBTOTAL:
        discount = subtotal * R2_DISCOUNT_PERCENT // 100

    thursday_r3 = rid == "r3" and day == R3_FREE_DELIVERY_DAY
    free_above = delivery["free_above"]
    free_delivery = thursday_r3 or (free_above is not None and subtotal >= free_above)
    fee = 0 if free_delivery else delivery["fee"]

    free_items: List[FreeItem] = []
    if rid == "r1" and day == R1_FREE_DRINK_DAY:
        n_large = sum(
            l.quantity for l in order.items
            if require_item(rid, l.item_id)["category"] == "pizza" and l.size == "L"
        )
        if n_large:
            free_items.append(FreeItem(item_id=R1_FREE_DRINK[0], size=R1_FREE_DRINK[1], quantity=n_large))

    minimum = delivery["min_order"]
    met = thursday_r3 or subtotal >= minimum
    return PricingResult(
        pricing=Pricing(subtotal=subtotal, discount=discount, delivery_fee=fee, total=subtotal - discount + fee),
        free_items=free_items,
        minimum_order=minimum,
        minimum_order_met=met,
        shortfall=0 if met else minimum - subtotal,
    )
