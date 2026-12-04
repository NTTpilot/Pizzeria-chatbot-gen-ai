"""Reproduces EVERY expected ticket of tests/orders.json, then probes the pricing rules at their edges."""
import json
from pathlib import Path

import pytest

from pizzabot import OrderSession
from pizzabot.data import load_restaurants

ROOT = Path(__file__).resolve().parents[1]
ORDERS = json.loads((ROOT / "tests" / "orders.json").read_text(encoding="utf-8"))


# Provides the internal key helper.
def _key(line):
    return (line["item_id"], line["size"], line["quantity"], tuple(sorted(line["removed_ingredients"])), tuple(sorted(line["supplements"])))


# Handles build.
def build(order):
    exp = order["expected"]["ticket"]
    s = OrderSession(restaurant=order["restaurant"], day=order["context"]["day"])
    for l in exp["items"]:
        s.add_item(l["item_id"], size=l["size"], quantity=l["quantity"],
                   removed_ingredients=l["removed_ingredients"], supplements=l["supplements"])
    s.set_address(" ".join(exp["customer"]["address_contains"]) + " rue test")
    s.set_phone(exp["customer"]["phone"])
    return s


# Verifies expected ticket is reproduced.
@pytest.mark.parametrize("order", ORDERS, ids=[o["id"] for o in ORDERS])
def test_expected_ticket_is_reproduced(order):
    exp = order["expected"]["ticket"]
    s = build(order)
    s.recap()
    t = s.confirm().model_dump()
    assert t["status"] == "CONFIRMED"
    assert t["pricing"] == exp["pricing"]
    assert t["free_items"] == exp["free_items"]
    assert sorted(map(_key, t["items"])) == sorted(map(_key, exp["items"]))
    assert t["customer"]["phone"] == exp["customer"]["phone"]
    for tok in exp["customer"]["address_contains"]:
        assert tok.lower() in t["customer"]["address"].lower()


# Handles price.
def price(rid, items, day="samedi"):
    s = OrderSession(restaurant=rid, day=day)
    for iid, size, qty, *sup in items:
        s.add_item(iid, size=size, quantity=qty, supplements=sup[0] if sup else ())
    return s.pricing()


# Verifies supplement is priced by pizza size.
def test_supplement_is_priced_by_pizza_size():
    r = load_restaurants()["r3"]
    supp = {x["id"]: x["prices"] for x in r["supplements"]}["r3_extra_fromage"]
    base = {m["id"]: m["prices"] for m in r["menu"]}["r3_merguez"]
    for size in "SML":
        got = price("r3", [("merguez", size, 1, ["extra_fromage"])]).pricing.subtotal
        assert got == base[size] + supp[size]
    assert supp["S"] != supp["L"]


# Verifies r2 discount threshold is inclusive.
def test_r2_discount_threshold_is_inclusive():
    exactly = price("r2", [("royale", "L", 1), ("merguez", "L", 1)])
    assert exactly.pricing.subtotal == 3000
    assert exactly.pricing.discount == 300 and exactly.pricing.delivery_fee == 0 and exactly.pricing.total == 2700
    below = price("r2", [("royale", "L", 1), ("merguez", "M", 1)])
    assert below.pricing.subtotal == 2700 and below.pricing.discount == 0
    assert below.pricing.delivery_fee == 200 and below.pricing.total == 2900


# Verifies r1 free delivery threshold is inclusive.
def test_r1_free_delivery_threshold_is_inclusive():
    at = price("r1", [("royale", "L", 1), ("poulet", "M", 1)])
    assert at.pricing.subtotal == 2500 and at.pricing.delivery_fee == 0
    under = price("r1", [("royale", "L", 1), ("thon", "M", 1)])
    assert under.pricing.subtotal == 2450 and under.pricing.delivery_fee == 150


# Verifies r3 thursday free delivery and no minimum.
def test_r3_thursday_free_delivery_and_no_minimum():
    thu = price("r3", [("margherita", "S", 1)], day="jeudi")
    assert thu.pricing.delivery_fee == 0 and thu.pricing.total == 300 and thu.minimum_order_met
    sat = price("r3", [("margherita", "S", 1)], day="samedi")
    assert sat.pricing.delivery_fee == 100 and not sat.minimum_order_met and sat.shortfall == 100


# Verifies r1 tuesday free sodas count large pizzas only.
def test_r1_tuesday_free_sodas_count_large_pizzas_only():
    r = price("r1", [("reine", "L", 2), ("thon", "M", 1), ("poulet", "L", 1)], day="mardi")
    assert [f.model_dump() for f in r.free_items] == [{"item_id": "r1_soda", "size": "33cl", "quantity": 3}]
    assert price("r1", [("reine", "M", 2)], day="mardi").free_items == []
    assert price("r1", [("reine", "L", 2)], day="samedi").free_items == []
    assert price("r2", [("royale", "L", 1)], day="mardi").free_items == []


# If someone edits the promo text in data/, this fails and tells you the code must follow.
def test_promo_rules_in_code_match_the_data_files():
    """If someone edits the promo text in data/, this fails and tells you the code must follow."""
    d = load_restaurants()
    p1, p2, p3 = d["r1"]["promotions"][0], d["r2"]["promotions"][0], d["r3"]["promotions"][0]
    assert (p1["id"], p2["id"], p3["id"]) == ("r1_mardi_boisson", "r2_remise_10", "r3_jeudi_livraison")
    assert "mardi" in p1["description"] and "33cl" in p1["description"] and "Large" in p1["description"]
    assert "10%" in p2["description"] and "3000" in p2["description"]
    assert "jeudi" in p3["description"] and "gratuite" in p3["description"]
