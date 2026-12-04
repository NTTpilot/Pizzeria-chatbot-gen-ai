"""Conversation-level behaviour: refusals, modifications, missing info, and the confirmation gate."""
import pytest

from pizzabot import OrderError, OrderSession, OrderStatus
from pizzabot.data import find_menu_items
from pizzabot.order_state import normalize_phone


# Handles finish.
def finish(s, addr="12 rue test Batna", phone="0550123456"):
    s.set_address(addr)
    s.set_phone(phone)
    s.recap()
    return s.confirm()


# Handles code.
def code(exc_info):
    return exc_info.value.code



# Verifies item from another restaurant is refused and says where it exists.
def test_item_from_another_restaurant_is_refused_and_says_where_it_exists():
    s = OrderSession("r2")
    with pytest.raises(OrderError) as e:
        s.add_item("r1_chawarma", size="L", quantity=1)
    assert code(e) == "ITEM_NOT_ON_MENU" and e.value.details["available_at"] == ["r1"]
    with pytest.raises(OrderError) as e:
        s.add_item("chawarma", size="L", quantity=1)
    assert e.value.details["available_at"] == ["r1"]
    assert s.order.items == []


# Verifies item that exists nowhere is refused.
def test_item_that_exists_nowhere_is_refused():
    with pytest.raises(OrderError) as e:
        OrderSession("r1").add_item("tacos", size="L", quantity=1)
    assert code(e) == "ITEM_NOT_ON_MENU" and e.value.details["available_at"] == []


# Verifies invalid size then valid size O15.
def test_invalid_size_then_valid_size_O15():
    s = OrderSession("r2")
    s.add_item("pepperoni", size="L", quantity=1)
    with pytest.raises(OrderError) as e:
        s.add_item("soda", size="2L", quantity=1)
    assert code(e) == "INVALID_SIZE" and "1.5L" in e.value.details["valid_sizes"]
    s.add_item("soda", size="1,5 l", quantity=1)
    t = finish(s, phone="0774567890")
    assert t.pricing.total == 1580


# Verifies cannot remove an ingredient the pizza does not have.
def test_cannot_remove_an_ingredient_the_pizza_does_not_have():
    s = OrderSession("r1")
    s.add_item("margherita", size="M", quantity=1)
    with pytest.raises(OrderError) as e:
        s.remove_ingredient("oignons")
    assert code(e) == "INGREDIENT_NOT_IN_ITEM"


# Verifies supplement rules.
def test_supplement_rules():
    s = OrderSession("r1")
    s.add_item("soda", size="33cl", quantity=1)
    with pytest.raises(OrderError) as e:
        s.add_supplement("olives")
    assert code(e) == "SUPPLEMENT_NOT_ALLOWED"
    s2 = OrderSession("r1")
    s2.add_item("reine", size="M", quantity=1)
    with pytest.raises(OrderError) as e:
        s2.add_supplement("caviar")
    assert code(e) == "INVALID_SUPPLEMENT"


# Verifies bad quantities.
@pytest.mark.parametrize("q", [0, -1, 51, 2.5, "2", True])
def test_bad_quantities(q):
    with pytest.raises(OrderError) as e:
        OrderSession("r1").add_item("reine", size="M", quantity=q)
    assert code(e) == "INVALID_QUANTITY"



# Verifies make it two O4.
def test_make_it_two_O4():
    s = OrderSession("r1")
    s.add_item("thon", size="L", quantity=1)
    s.set_quantity(2)
    assert finish(s).pricing.total == 1850


# Verifies no onions changes no price O5.
def test_no_onions_changes_no_price_O5():
    s = OrderSession("r2")
    s.add_item("vegetarienne", size="L", quantity=1)
    before = s.pricing().pricing.total
    s.remove_ingredient("oignon")
    assert s.order.items[0].removed_ingredients == ["oignons"]
    assert s.pricing().pricing.total == before == 1050
    s.restore_ingredient("oignons")
    assert s.order.items[0].removed_ingredients == []


# Verifies remove the drink O6.
def test_remove_the_drink_O6():
    s = OrderSession("r3")
    s.add_item("burger", size="L", quantity=1)
    s.add_item("soda", size="33cl", quantity=2)
    s.remove_item("r3_soda")
    assert [l.item_id for l in s.order.items] == ["r3_burger"]
    assert finish(s, phone="0662112233").pricing.total == 1250


# Verifies change size O7.
def test_change_size_O7():
    s = OrderSession("r1")
    s.add_item("poulet", size="M", quantity=1)
    s.set_size("L")
    assert finish(s).pricing.total == 1100


# Verifies add supplement later O13.
def test_add_supplement_later_O13():
    s = OrderSession("r3")
    s.add_item("merguez", size="L", quantity=1, supplements=["extra_fromage"])
    s.add_supplement("olives")
    assert s.pricing().pricing.subtotal == 1180
    assert finish(s).pricing.total == 1280


# Verifies several changes in one conversation O14.
def test_several_changes_in_one_conversation_O14():
    s = OrderSession("r1")
    s.add_item("vegetarienne", size="M", quantity=1)
    s.add_item("margherita", size="M", quantity=1)
    s.remove_ingredient("olives", item_id="margherita")
    s.add_item("tiramisu", quantity=1)
    assert s.order.items[2].size == "portion"
    assert finish(s).pricing.total == 1400



# Verifies identical lines merge.
def test_identical_lines_merge():
    s = OrderSession("r1")
    s.add_item("reine", size="L", quantity=1)
    s.add_item("reine", size="L", quantity=1)
    assert len(s.order.items) == 1 and s.order.items[0].quantity == 2


# Verifies changing size can create a duplicate which merges.
def test_changing_size_can_create_a_duplicate_which_merges():
    s = OrderSession("r1")
    s.add_item("reine", size="L", quantity=1)
    s.add_item("reine", size="M", quantity=1)
    s.set_size("L", line=1)
    assert len(s.order.items) == 1 and s.order.items[0].quantity == 2


# Verifies ambiguous line must be disambiguated.
def test_ambiguous_line_must_be_disambiguated():
    s = OrderSession("r1")
    s.add_item("reine", size="L", quantity=1)
    s.add_item("reine", size="M", quantity=1)
    with pytest.raises(OrderError) as e:
        s.set_quantity(3, item_id="reine")
    assert code(e) == "AMBIGUOUS_LINE"
    s.set_quantity(3, line=1)
    assert s.order.items[1].quantity == 3
    with pytest.raises(OrderError) as e:
        s.set_quantity(3, line=9)
    assert code(e) == "LINE_NOT_FOUND"


# Verifies restaurant is locked once the basket has items.
def test_restaurant_is_locked_once_the_basket_has_items():
    s = OrderSession()
    s.set_restaurant("r1")
    s.set_restaurant("r2")
    s.add_item("reine", size="L", quantity=1)
    with pytest.raises(OrderError) as e:
        s.set_restaurant("r3")
    assert code(e) == "RESTAURANT_LOCKED"


# Verifies cannot add items before choosing a restaurant.
def test_cannot_add_items_before_choosing_a_restaurant():
    with pytest.raises(OrderError) as e:
        OrderSession().add_item("reine", size="L", quantity=1)
    assert code(e) == "NO_RESTAURANT"



# Verifies asks for exactly what is missing in order.
def test_asks_for_exactly_what_is_missing_in_order():
    s = OrderSession("r1")
    assert s.status == OrderStatus.COLLECTING and [m.field for m in s.missing_fields()] == ["items", "address", "phone"]
    s.add_item("reine")
    assert s.status == OrderStatus.MISSING_INFO
    assert [m.field for m in s.missing_fields()] == ["size", "quantity", "address", "phone"]
    assert s.missing_fields()[0].info["valid_sizes"] == ["S", "M", "L"]
    s.set_size("L")
    s.set_quantity(1)
    s.set_address("12 rue test")
    assert [m.field for m in s.missing_fields()] == ["phone"]
    s.set_phone("0550 12 34 56")
    assert s.status == OrderStatus.RECAP and s.missing_fields() == []


# Verifies minimum order blocks the recap until reached.
def test_minimum_order_blocks_the_recap_until_reached():
    s = OrderSession("r2")
    s.add_item("margherita", size="S", quantity=1)
    s.set_address("12 rue test")
    s.set_phone("0771203040")
    assert s.status == OrderStatus.MISSING_INFO
    m = s.missing_fields()[0]
    assert m.field == "minimum_order" and m.info == {"minimum": 700, "subtotal": 350, "shortfall": 350}
    with pytest.raises(OrderError) as e:
        s.recap()
    assert code(e) == "ORDER_NOT_READY"
    s.add_item("margherita", size="S", quantity=1)
    assert s.status == OrderStatus.RECAP



# Handles ready session.
def ready_session():
    s = OrderSession("r1")
    s.add_item("reine", size="L", quantity=1)
    s.set_address("12 rue test")
    s.set_phone("0550123456")
    return s


# Verifies cannot confirm without having shown the recap.
def test_cannot_confirm_without_having_shown_the_recap():
    s = ready_session()
    assert s.status == OrderStatus.RECAP
    with pytest.raises(OrderError) as e:
        s.confirm()
    assert code(e) == "NOT_RECAPPED" and e.value.details["stale"] is False
    assert s.status == OrderStatus.RECAP


# Verifies any change after the recap makes the yes invalid.
def test_any_change_after_the_recap_makes_the_yes_invalid():
    s = ready_session()
    s.recap()
    s.set_quantity(2)
    assert s.status == OrderStatus.RECAP
    with pytest.raises(OrderError) as e:
        s.confirm()
    assert code(e) == "NOT_RECAPPED" and e.value.details["stale"] is True
    s.recap()
    t = s.confirm()
    assert t.status == OrderStatus.CONFIRMED and t.items[0].quantity == 2


# Verifies change after recap that removes info goes back to missing info.
def test_change_after_recap_that_removes_info_goes_back_to_missing_info():
    s = ready_session()
    s.recap()
    s.add_item("thon")
    assert s.status == OrderStatus.MISSING_INFO


# Verifies confirmed order is locked but confirm is idempotent.
def test_confirmed_order_is_locked_but_confirm_is_idempotent():
    s = ready_session()
    s.recap()
    t1 = s.confirm()
    with pytest.raises(OrderError) as e:
        s.set_quantity(5)
    assert code(e) == "ORDER_CONFIRMED"
    assert s.confirm().pricing == t1.pricing and s.status == OrderStatus.CONFIRMED


# Verifies changing the day also invalidates the recap.
def test_changing_the_day_also_invalidates_the_recap():
    s = ready_session()
    s.recap()
    s.set_day("mardi")
    with pytest.raises(OrderError):
        s.confirm()



# Verifies phone normalisation.
@pytest.mark.parametrize("raw,expected", [
    ("0550 12 34 56", "0550123456"), ("+213 550 12 34 56", "0550123456"), ("00213550123456", "0550123456"),
    ("٠٥٥٠١٢٣٤٥٦", "0550123456"), ("033 12 34 56", "033123456"), ("05-50-12-34-56", "0550123456"),
])
def test_phone_normalisation(raw, expected):
    assert normalize_phone(raw) == expected


# Verifies bad phone.
@pytest.mark.parametrize("raw", ["", "12345", "0850123456", "055012345", "abcdefghij"])
def test_bad_phone(raw):
    with pytest.raises(OrderError) as e:
        normalize_phone(raw)
    assert e.value.code == "INVALID_PHONE"


# Verifies bad address.
def test_bad_address():
    with pytest.raises(OrderError) as e:
        OrderSession("r1").set_address("  ab ")
    assert code(e) == "INVALID_ADDRESS"


# Verifies bad day.
def test_bad_day():
    with pytest.raises(OrderError) as e:
        OrderSession("r1", day="funday")
    assert code(e) == "INVALID_DAY"


# Verifies find menu items helper.
def test_find_menu_items_helper():
    assert [m["id"] for m in find_menu_items("chawarma")] == ["r1_chawarma"]
    assert find_menu_items("tacos") == []
    assert find_menu_items("pizza reine", "r2")[0]["id"] == "r2_reine"
    assert find_menu_items("poulet", "r1")[0]["id"] == "r1_poulet"


# Verifies snapshot is what the llm will see.
def test_snapshot_is_what_the_llm_will_see():
    s = OrderSession("r1")
    s.add_item("reine", size="L", quantity=2)
    snap = s.snapshot()
    assert snap["status"] == "MISSING_INFO" and snap["lines"][0]["unit_price"] == 900
    assert snap["pricing"]["subtotal"] == 1800 and [m["field"] for m in snap["missing"]] == ["address", "phone"]
