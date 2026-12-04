"""The bot around the model: parsing, guards, refusals, the confirmation gate, and the evaluation harness."""
import pytest
from oracle import SCRIPT, YES, ScriptedLLM, add, contact

from pizzabot.bot import Bot
from pizzabot.evaluation import load_tests, run_conversation
from pizzabot.guards import address_in_message, is_affirmation, phone_in_message
from pizzabot.llm import parse_json_object
from pizzabot.prompts import ORDER_SYSTEM

CASES = load_tests("orders.json")


# Verifies correct actions give the exact frozen ticket.
@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_correct_actions_give_the_exact_frozen_ticket(case):
    row = run_conversation(ScriptedLLM(SCRIPT[case["id"]]), None, case)
    assert row["differences"] == [] and row["refused"] and not row["extra_confirm_used"]


# Handles ready.
def ready(extra):
    llm = ScriptedLLM([[add("reine", "L")] + contact("12 rue test", "0550123456"), *extra])
    bot = Bot(llm, restaurant="r1")
    first = bot.handle("une reine L, 12 rue test, 0550123456")
    assert bot.session.status.value == "RECAP" and "1050 DA" in first.reply
    return bot


# Verifies yes in the first message does not confirm before the recap was seen.
def test_yes_in_the_first_message_does_not_confirm_before_the_recap_was_seen():
    bot = Bot(ScriptedLLM([[add("reine", "L")] + contact("12 rue test", "0550123456") + YES]), restaurant="r1")
    bot.handle("oui je confirme une reine L, 12 rue test, 0550123456")
    assert bot.session.status.value == "RECAP"


# Verifies model saying confirm without a yes is ignored.
def test_model_saying_confirm_without_a_yes_is_ignored():
    bot = ready([YES])
    r = bot.handle("c'est combien ?")
    assert bot.session.status.value == "RECAP" and r.errors[-1]["code"] == "NO_EXPLICIT_YES"


# Verifies change plus yes shows a new recap instead of confirming.
def test_change_plus_yes_shows_a_new_recap_instead_of_confirming():
    bot = ready([[dict(type="set_quantity", line=0, quantity=2)] + YES, YES])
    r = bot.handle("oui mais fais-en deux")
    assert bot.session.status.value == "RECAP" and "1950 DA" in r.reply
    bot.handle("oui")
    assert bot.session.status.value == "CONFIRMED"


# Verifies invented phone and address are rejected.
def test_invented_phone_and_address_are_rejected():
    bot = Bot(ScriptedLLM([[add("reine", "L")] + contact("99 rue inventée", "0550000000")]), restaurant="r1")
    bot.handle("une reine L")
    assert bot.session.order.phone is None and bot.session.order.address is None


# Verifies off menu dish is refused in the customers language.
def test_off_menu_dish_is_refused_in_the_customers_language():
    bot = Bot(ScriptedLLM([[add("tacos", "L")]]), restaurant="r1")
    r = bot.handle("نحب تاكوس كبير")
    assert "غير موجود" in r.reply and bot.session.order.items == []


# Verifies bad ingredient is refused but the dish is kept.
def test_bad_ingredient_is_refused_but_the_dish_is_kept():
    bot = Bot(ScriptedLLM([[add("margherita", "M", rm=["ananas"])]]), restaurant="r1")
    r = bot.handle("une margherita M sans ananas")
    assert len(bot.session.order.items) == 1 and "ananas" in r.reply


# Verifies line numbers refer to the basket the model saw.
def test_line_numbers_refer_to_the_basket_the_model_saw():
    bot = Bot(ScriptedLLM([[add("reine", "L"), add("thon", "M")],
                           [dict(type="remove_item", line=0), dict(type="set_quantity", line=1, quantity=3)]]), restaurant="r1")
    bot.handle("x")
    bot.handle("y")
    assert [(l.item_id, l.quantity) for l in bot.session.order.items] == [("r1_thon", 3)]


# Verifies unusable model output is retried then leaves the order alone.
def test_unusable_model_output_is_retried_then_leaves_the_order_alone():
    llm = ScriptedLLM(["bla bla", "still not json"])
    bot = Bot(llm, restaurant="r1")
    r = bot.handle("une reine")
    assert len(llm.calls) == 2 and bot.session.order.items == [] and r.errors[-1]["code"] == "UNPARSEABLE"


# Verifies question is answered through the shared qa function.
def test_question_is_answered_through_the_shared_qa_function():
    bot = Bot(ScriptedLLM([[dict(type="question", question="horaires ?")], "08:00 - 21:00"]), restaurant="r1", qa_mode="full")
    assert "08:00 - 21:00" in bot.handle("horaires ?").reply


# Verifies affirmations.
@pytest.mark.parametrize("text", ["Oui, je confirme la commande.", "iyyeh, confirmi", "إيه، أكد الطلب", "oui c'est bon, confirme", "sah"])
def test_affirmations(text):
    assert is_affirmation(text)


# Verifies not affirmations.
@pytest.mark.parametrize("text", ["non finalement en L", "لا، ما تأكدش", "oui mais attends", "ok non annule", "c'est combien ?", "bessah nahhi les sodas"])
def test_not_affirmations(text):
    assert not is_affirmation(text)


# Verifies contact guards.
def test_contact_guards():
    assert phone_in_message("+213550123456", "mon numéro 0550 12 34 56")
    assert phone_in_message("0550123456", "الهاتف ٠٥٥٠ ١٢ ٣٤ ٥٦")
    assert not address_in_message("14 rue des Lilas", "12 rue des Lilas")


# Verifies json extraction.
def test_json_extraction():
    assert parse_json_object('<think>{"x":1}</think>```json\n{"actions": []}\n```') == {"actions": []}


# Verifies prompt examples do not copy the test conversations.
def test_prompt_examples_do_not_copy_the_test_conversations():
    for case in CASES:
        for turn in case["turns"]:
            assert turn not in ORDER_SYSTEM
