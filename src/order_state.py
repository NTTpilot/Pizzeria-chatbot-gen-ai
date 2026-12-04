"""The order session: a basket + a state machine.

COLLECTING -> MISSING_INFO -> RECAP -> CONFIRMED

The LLM layer (Step 4) will only ever call the methods below. Every method validates, so an invalid basket
can never exist. The key safety rule: a "yes" is only accepted for the summary the customer actually saw.
Any change after a summary makes that summary stale, so the bot has to show a fresh one.
"""
from __future__ import annotations

import re
from typing import Any, Dict, Iterable, List, Optional

from .data import (get_restaurant, require_item, resolve_ingredient, resolve_size, resolve_supplement)
from .errors import OrderError
from .pricing import check_day, compute_pricing, line_is_complete, line_unit_price
from .schema import (Customer, Missing, Order, OrderItem, OrderStatus, PricingResult, Ticket)

MAX_QUANTITY = 50
_ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")


# Retrieves or resolves phone.
def normalize_phone(raw: str) -> str:
    digits = re.sub(r"[\s\-\.\(\)]", "", str(raw or "").translate(_ARABIC_DIGITS))
    if digits.startswith("+213"):
        digits = "0" + digits[4:]
    elif digits.startswith("00213"):
        digits = "0" + digits[5:]
    elif digits.startswith("213") and len(digits) == 12:
        digits = "0" + digits[3:]

    if not (re.fullmatch(r"0[567]\d{8}", digits) or re.fullmatch(r"0[234]\d{7}", digits)):
        raise OrderError("INVALID_PHONE", f"'{raw}' is not a valid Algerian phone number", requested=raw)
    return digits


# Provides the internal check quantity helper.
def _check_quantity(q: Any) -> int:
    if isinstance(q, bool) or not isinstance(q, int) or q < 1 or q > MAX_QUANTITY:
        raise OrderError("INVALID_QUANTITY", f"Quantity must be a whole number between 1 and {MAX_QUANTITY}", requested=q)
    return q


class OrderSession:
    # Initializes a new OrderSession instance.
    def __init__(self, restaurant: Optional[str] = None, day: str = "samedi"):
        self.order = Order()
        self.day = check_day(day)
        self.revision = 0
        self._recap_revision: Optional[int] = None
        if restaurant:
            self.set_restaurant(restaurant)


    # Handles status.
    @property
    def status(self) -> OrderStatus:
        return self.order.status

    # Provides the internal guard helper.
    def _guard(self) -> None:
        if self.order.status == OrderStatus.CONFIRMED:
            raise OrderError("ORDER_CONFIRMED", "This order is already confirmed and can no longer be changed")

    # Provides the internal merge lines helper.
    def _merge_lines(self) -> None:
        merged: List[OrderItem] = []
        for l in self.order.items:
            key = (l.item_id, l.size, tuple(l.removed_ingredients), tuple(l.supplements))
            for m in merged:
                if (m.item_id, m.size, tuple(m.removed_ingredients), tuple(m.supplements)) == key \
                        and m.quantity is not None and l.quantity is not None:
                    m.quantity += l.quantity
                    break
            else:
                merged.append(l)
        self.order.items = merged

    # Provides the internal touch helper.
    def _touch(self) -> None:
        self._merge_lines()
        self.revision += 1
        if not self.order.items:
            self.order.status = OrderStatus.COLLECTING
        elif self.missing_fields():
            self.order.status = OrderStatus.MISSING_INFO
        else:
            self.order.status = OrderStatus.RECAP

    # What the bot must still ask for, in a sensible asking order.
    def missing_fields(self) -> List[Missing]:
        """What the bot must still ask for, in a sensible asking order."""
        o = self.order
        if o.restaurant is None:
            return [Missing(field="restaurant")]
        out: List[Missing] = []
        if not o.items:
            out.append(Missing(field="items"))
        for i, l in enumerate(o.items):
            if l.size is None:
                out.append(Missing(field="size", line=i, item_id=l.item_id,
                                   info={"valid_sizes": list(require_item(o.restaurant, l.item_id)["prices"])}))
            if l.quantity is None:
                out.append(Missing(field="quantity", line=i, item_id=l.item_id))
        if not o.address:
            out.append(Missing(field="address"))
        if not o.phone:
            out.append(Missing(field="phone"))
        if o.items and all(line_is_complete(l) for l in o.items):
            res = compute_pricing(o, self.day)
            if not res.minimum_order_met:
                out.append(Missing(field="minimum_order", info={
                    "minimum": res.minimum_order, "subtotal": res.pricing.subtotal, "shortfall": res.shortfall}))
        return out

    # Live price of the basket, or None while a size/quantity is still unknown.
    def pricing(self) -> Optional[PricingResult]:
        """Live price of the basket, or None while a size/quantity is still unknown."""
        o = self.order
        if o.restaurant is None or not o.items or not all(line_is_complete(l) for l in o.items):
            return None
        return compute_pricing(o, self.day)


    # Provides the internal resolve line helper.
    def _resolve_line(self, item_id: Optional[str] = None, line: Optional[int] = None) -> int:
        items = self.order.items
        if line is not None:
            if not (0 <= line < len(items)):
                raise OrderError("LINE_NOT_FOUND", f"There is no basket line {line}", line=line)
            return line
        if item_id is not None:
            if self.order.restaurant is None:
                raise OrderError("LINE_NOT_FOUND", "The basket is empty")
            cid = require_item(self.order.restaurant, item_id)["id"]
            hits = [i for i, l in enumerate(items) if l.item_id == cid]
            if not hits:
                raise OrderError("LINE_NOT_FOUND", f"{cid} is not in the basket", item_id=cid)
            if len(hits) > 1:
                raise OrderError("AMBIGUOUS_LINE", f"{cid} appears on several lines - say which one", item_id=cid, lines=hits)
            return hits[0]
        if len(items) == 1:
            return 0
        raise OrderError("AMBIGUOUS_LINE", "Several lines in the basket - say which one", lines=list(range(len(items))))


    # Updates the state by set day.
    def set_day(self, day: str) -> None:
        self._guard()
        self.day = check_day(day)
        self._touch()

    # Updates the state by set restaurant.
    def set_restaurant(self, restaurant: str) -> None:
        self._guard()
        rid = get_restaurant(restaurant)["id"]
        if self.order.items and rid != self.order.restaurant:
            raise OrderError("RESTAURANT_LOCKED", "An order belongs to one restaurant; the basket already has items",
                             current=self.order.restaurant, requested=rid)
        self.order.restaurant = rid
        self._touch()

    # Updates the state by add item.
    def add_item(self, item_id: str, size: Optional[str] = None, quantity: Optional[int] = None,
                 removed_ingredients: Iterable[str] = (), supplements: Iterable[str] = ()) -> None:
        self._guard()
        rid = self.order.restaurant
        if rid is None:
            raise OrderError("NO_RESTAURANT", "Choose a restaurant first")
        item = require_item(rid, item_id)
        line = OrderItem(
            item_id=item["id"],
            size=resolve_size(item, size),
            quantity=None if quantity is None else _check_quantity(quantity),
            removed_ingredients=[resolve_ingredient(item, t) for t in removed_ingredients],
            supplements=[resolve_supplement(rid, item, t) for t in supplements],
        )
        self.order.items.append(line)
        self._touch()

    # Updates the state by set size.
    def set_size(self, size: str, item_id: Optional[str] = None, line: Optional[int] = None) -> None:
        self._guard()
        idx = self._resolve_line(item_id, line)
        l = self.order.items[idx]
        new = resolve_size(require_item(self.order.restaurant, l.item_id), size)
        if new is None:
            raise OrderError("INVALID_SIZE", "A size is required", item_id=l.item_id)
        l.size = new
        self._touch()

    # Updates the state by set quantity.
    def set_quantity(self, quantity: int, item_id: Optional[str] = None, line: Optional[int] = None) -> None:
        self._guard()
        idx = self._resolve_line(item_id, line)
        self.order.items[idx].quantity = _check_quantity(quantity)
        self._touch()

    # Updates the state by remove item.
    def remove_item(self, item_id: Optional[str] = None, line: Optional[int] = None) -> None:
        self._guard()
        self.order.items.pop(self._resolve_line(item_id, line))
        self._touch()

    # Updates the state by remove ingredient.
    def remove_ingredient(self, ingredient: str, item_id: Optional[str] = None, line: Optional[int] = None) -> None:
        self._guard()
        l = self.order.items[self._resolve_line(item_id, line)]
        ing = resolve_ingredient(require_item(self.order.restaurant, l.item_id), ingredient)
        l.removed_ingredients = l.removed_ingredients + [ing]
        self._touch()

    # Updates the state by restore ingredient.
    def restore_ingredient(self, ingredient: str, item_id: Optional[str] = None, line: Optional[int] = None) -> None:
        self._guard()
        l = self.order.items[self._resolve_line(item_id, line)]
        ing = resolve_ingredient(require_item(self.order.restaurant, l.item_id), ingredient)
        if ing not in l.removed_ingredients:
            raise OrderError("INGREDIENT_NOT_REMOVED", f"'{ing}' was not removed", requested=ingredient)
        l.removed_ingredients = [x for x in l.removed_ingredients if x != ing]
        self._touch()

    # Updates the state by add supplement.
    def add_supplement(self, supplement: str, item_id: Optional[str] = None, line: Optional[int] = None) -> None:
        self._guard()
        l = self.order.items[self._resolve_line(item_id, line)]
        sid = resolve_supplement(self.order.restaurant, require_item(self.order.restaurant, l.item_id), supplement)
        l.supplements = l.supplements + [sid]
        self._touch()

    # Updates the state by remove supplement.
    def remove_supplement(self, supplement: str, item_id: Optional[str] = None, line: Optional[int] = None) -> None:
        self._guard()
        l = self.order.items[self._resolve_line(item_id, line)]
        sid = resolve_supplement(self.order.restaurant, require_item(self.order.restaurant, l.item_id), supplement)
        if sid not in l.supplements:
            raise OrderError("SUPPLEMENT_NOT_IN_ORDER", f"'{supplement}' is not on that pizza", requested=supplement)
        l.supplements = [x for x in l.supplements if x != sid]
        self._touch()

    # Updates the state by set address.
    def set_address(self, address: str) -> None:
        self._guard()
        a = re.sub(r"\s+", " ", str(address or "")).strip()
        if len(a) < 5:
            raise OrderError("INVALID_ADDRESS", "The delivery address is too short", requested=address)
        self.order.address = a
        self._touch()

    # Updates the state by set phone.
    def set_phone(self, phone: str) -> None:
        self._guard()
        self.order.phone = normalize_phone(phone)
        self._touch()


    # Provides the internal ticket helper.
    def _ticket(self, status: OrderStatus) -> Ticket:
        res = compute_pricing(self.order, self.day)
        return Ticket(
            restaurant=self.order.restaurant,
            items=[l.model_copy(deep=True) for l in self.order.items],
            free_items=res.free_items,
            customer=Customer(phone=self.order.phone, address=self.order.address),
            pricing=res.pricing,
            status=status,
        )

    # Return the summary to show the customer and remember that THIS version was shown.
    def recap(self) -> Ticket:
        """Return the summary to show the customer and remember that THIS version was shown."""
        if self.order.status != OrderStatus.RECAP:
            raise OrderError("ORDER_NOT_READY", "The order is not complete yet",
                             missing=[m.model_dump() for m in self.missing_fields()])
        self._recap_revision = self.revision
        return self._ticket(OrderStatus.RECAP)

    # Customer said yes. Only valid if they said it to the current summary.
    def confirm(self) -> Ticket:
        """Customer said yes. Only valid if they said it to the current summary."""
        if self.order.status == OrderStatus.CONFIRMED:
            return self._ticket(OrderStatus.CONFIRMED)
        if self.order.status != OrderStatus.RECAP:
            raise OrderError("ORDER_NOT_READY", "The order is not complete yet",
                             missing=[m.model_dump() for m in self.missing_fields()])
        if self._recap_revision != self.revision:
            raise OrderError("NOT_RECAPPED", "The customer has not seen the current summary yet - show it first",
                             stale=self._recap_revision is not None)
        self.order.status = OrderStatus.CONFIRMED
        return self._ticket(OrderStatus.CONFIRMED)


    # Handles snapshot.
    def snapshot(self) -> Dict[str, Any]:
        o = self.order
        lines = []
        for i, l in enumerate(o.items):
            item = require_item(o.restaurant, l.item_id)
            lines.append(dict(line=i, item_id=l.item_id, name=item["name"], size=l.size, quantity=l.quantity,
                              removed_ingredients=l.removed_ingredients, supplements=l.supplements,
                              unit_price=line_unit_price(o.restaurant, l) if l.size else None))
        res = self.pricing()
        return dict(restaurant=o.restaurant, day=self.day, status=o.status.value, lines=lines,
                    address=o.address, phone=o.phone,
                    missing=[m.model_dump() for m in self.missing_fields()],
                    pricing=res.pricing.model_dump() if res else None,
                    free_items=[f.model_dump() for f in res.free_items] if res else [])
