"""A SCRIPTED stand-in for the language model, used only to check the plumbing (bot, guards, harness).
It replays hand-written correct actions, so its scores say nothing about any real model."""
import json

from pizzabot.llm import LLMResponse


# Handles add.
def add(item, size=None, quantity=1, rm=(), sup=()):
    return dict(type="add_item", item=item, size=size, quantity=quantity, removed_ingredients=list(rm), supplements=list(sup))


# Handles contact.
def contact(address, phone):
    return [dict(type="set_address", address=address), dict(type="set_phone", phone=phone)]


YES = [dict(type="confirm")]

SCRIPT = {
    "o01": [[add("reine", "L")], contact("120 logements, Cité 5 Juillet", "0550 12 34 56"), YES],
    "o02": [[add("margherita", "M", 2), add("soda", "1L")], contact("cité Cub, rue Benzaid n°12", "0661 23 45 67"), YES],
    "o03": [[add("merguez", "L")], contact("حي العرقوب، شارع 8", "0770 11 22 33"), YES],
    "o04": [[add("thon", "L")], [dict(type="set_quantity", line=0, quantity=2)], contact("Cité 5 Juillet, bloc C n°7", "0555 98 76 54"), YES],
    "o05": [[add("vegetarienne", "L")], [dict(type="remove_ingredient", line=0, ingredient="oignons")], contact("15 rue des Martyrs, Al-Argob", "0771 20 30 40"), YES],
    "o06": [[add("burger", "L"), add("soda", "33cl", 2)], [dict(type="remove_item", line=1)], contact("Cub, cité 200 logements", "0662 11 22 33"), YES],
    "o07": [[add("poulet", "M")], [dict(type="set_size", line=0, size="L")], contact("30 rue de la Liberté, 5 Juillet", "0556 44 55 66"), YES],
    "o08": [[add("Chawarma Poulet", "L"), add("royale", "S")], contact("9 avenue de l'Indépendance, Al-Argob", "0772 33 44 55"), YES],
    "o09": [[add("Tacos"), add("margherita", "L")], contact("5 Juillet, cité 1000 logements bloc 3", "0557 66 77 88"), YES],
    "o10": [[add("quatre_fromages", "M", 2)], contact("Cub, 18 rue Boumaaraf", "0663 55 66 77"), YES],
    "o11": [[add("royale", "M", 3), add("soda", "1.5L", 2)], contact("40 rue Hamla, Al-Argob", "0773 12 12 12"), YES],
    "o12": [[add("poulet", "L"), add("reine", "L")], contact("5 جويلية، حي 500 مسكن", "0558 99 00 11"), YES],
    "o13": [[add("merguez", "L", sup=["extra_fromage"])], [dict(type="add_supplement", line=0, supplement="olives")], contact("Cub, rue des Frères Kaci n°5", "0664 78 90 12"), YES],
    "o14": [[add("vegetarienne", "M"), add("margherita", "M")], [dict(type="remove_ingredient", line=1, ingredient="olives")], [add("tiramisu")], contact("12 rue Ibn Khaldoun, 5 Juillet", "0559 10 20 30"), YES],
    "o15": [[add("pepperoni", "L"), add("soda", "2L")], [add("soda", "1.5L")], contact("Al-Argob, rue 11 Décembre n°3", "0774 56 78 90"), YES],
}


class ScriptedLLM:
    backend, model = "scripted", "scripted-oracle"

    # Initializes a new ScriptedLLM instance.
    def __init__(self, replies=()):
        self.replies = list(replies)
        self.calls = []

    # Handles chat.
    def chat(self, messages, json_mode=False, max_tokens=800):
        self.calls.append(messages)
        reply = self.replies.pop(0)
        if not isinstance(reply, str):
            reply = json.dumps({"actions": reply}, ensure_ascii=False)
        return LLMResponse(reply, 10, 5, 0.0)
