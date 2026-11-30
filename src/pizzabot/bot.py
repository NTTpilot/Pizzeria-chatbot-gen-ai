"""One conversation turn: LLM parses the message into actions -> Python validates and applies them to the
order engine -> Python writes the reply. Menu questions are delegated to qa.answer_question."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import List, Optional

from .actions import Action, parse_actions
from .data import find_menu_items, get_restaurant, load_restaurants, require_item, resolve_ingredient, resolve_supplement
from .errors import OrderError
from .guards import address_in_message, is_affirmation, phone_in_message
from .lang import detect_language
from .llm import parse_json_object
from .order_state import OrderSession
from .prompts import ORDER_SYSTEM
from .qa import answer_question
from .replies import T, error_line, next_step, ticket_text
from .schema import OrderStatus


@dataclass
class TurnResult:
    reply: str
    raw: str = ""
    actions: List[dict] = field(default_factory=list)
    errors: List[dict] = field(default_factory=list)  # refusals and ignored actions
    answers: List[dict] = field(default_factory=list)
    prompt_tokens: int = 0
    completion_tokens: int = 0
    latency_s: float = 0.0


def menu_for_prompt(rid: Optional[str]) -> str:
    if rid is None:
        names = "; ".join(f"{r} = {d['name']}" for r, d in sorted(load_restaurants().items()))
        return f"No restaurant chosen yet. Restaurants: {names}. Use the dish name the customer says as \"item\"."
    r = get_restaurant(rid)
    lines = [f"Restaurant {rid} = {r['name']}. key | name | sizes | ingredients"]
    for m in r["menu"]:
        lines.append(f"{m['id'].split('_', 1)[1]} | {m['name']} | {'/'.join(m['prices'])} | {', '.join(m['ingredients'])}")
    lines.append("Supplement keys (pizzas only): " + ", ".join(s["id"].split("_", 1)[1] for s in r["supplements"]))
    return "\n".join(lines)


class Bot:
    def __init__(self, llm, retriever=None, restaurant: Optional[str] = None, day: str = "samedi", qa_mode: str = "rag"):
        self.llm, self.retriever, self.qa_mode = llm, retriever, qa_mode
        self.session = OrderSession(restaurant=restaurant, day=day)
        self.language: Optional[str] = None
        self.last_reply = ""

    # ------------------------------------------------------------------ LLM parsing
    def _prompt(self, message: str) -> List[dict]:
        snap = self.session.snapshot()
        basket = [{k: l[k] for k in ("line", "item_id", "size", "quantity", "removed_ingredients", "supplements")}
                  for l in snap["lines"]]
        state = {"status": snap["status"], "BASKET": basket, "address": snap["address"], "phone": snap["phone"]}
        user = (f"MENU:\n{menu_for_prompt(snap['restaurant'])}\n\nORDER STATE: {json.dumps(state, ensure_ascii=False)}\n\n"
                f"LAST BOT MESSAGE:\n{self.last_reply or '(none)'}\n\nNEW MESSAGE: {message}")
        return [{"role": "system", "content": ORDER_SYSTEM}, {"role": "user", "content": user}]

    def _parse(self, message: str, result: TurnResult) -> Optional[List[Action]]:
        messages = self._prompt(message)
        for _ in range(2):  # one retry if the reply is not usable JSON
            r = self.llm.chat(messages, json_mode=True, max_tokens=700)
            result.raw = r.text
            result.prompt_tokens += r.prompt_tokens or 0
            result.completion_tokens += r.completion_tokens or 0
            result.latency_s += r.latency_s
            actions, bad = parse_actions(parse_json_object(r.text))
            if actions is not None:
                result.errors += [{"code": "BAD_ACTION", "detail": b} for b in bad]
                return actions
            messages = messages + [{"role": "assistant", "content": r.text},
                                   {"role": "user", "content": 'Reply with ONLY the JSON object {"actions": [...]}.'}]
        result.errors.append({"code": "UNPARSEABLE", "detail": result.raw[:300]})
        return None

    # ------------------------------------------------------------------ applying actions
    def _item_id(self, text: Optional[str]) -> str:
        rid = self.session.order.restaurant
        if rid is None:
            raise OrderError("NO_RESTAURANT", "Choose a restaurant first")
        try:
            return require_item(rid, text)["id"]
        except OrderError as not_found:
            hits = find_menu_items(text or "", rid)
            exact = [h for h in hits if h["name"].lower() == (text or "").strip().lower()]
            if exact or len(hits) == 1:
                return (exact or hits)[0]["id"]
            if hits:
                raise OrderError("AMBIGUOUS_ITEM", f"'{text}' matches several items", options=[h["name"] for h in hits])
            elsewhere = sorted({h["id"].split("_", 1)[0] for h in find_menu_items(text or "")} - {rid})
            not_found.details.update(requested=text, available_at=not_found.details.get("available_at") or elsewhere)
            raise not_found

    def _add(self, a: Action, fail) -> None:
        item_id = self._item_id(a.item)
        rid = self.session.order.restaurant
        item = require_item(rid, item_id)

        def keep(values, resolve):
            ok = []
            for v in values:
                try:
                    ok.append(resolve(v))
                except OrderError as e:  # refuse the bad option, keep the dish
                    fail(e)
            return ok

        removed = keep(a.removed_ingredients, lambda v: resolve_ingredient(item, v))
        supps = keep(a.supplements, lambda v: resolve_supplement(rid, item, v))
        self.session.add_item(item_id, size=a.size, quantity=a.quantity, removed_ingredients=removed, supplements=supps)

    def _target(self, a: Action, before: list) -> dict:
        """Line numbers refer to the basket the model saw, even if earlier actions shifted it."""
        items = self.session.order.items
        if a.line is not None:
            if 0 <= a.line < len(before):
                for i, l in enumerate(items):
                    if l is before[a.line]:
                        return {"line": i}
                raise OrderError("LINE_NOT_FOUND", "That line no longer exists", line=a.line)
            return {"line": a.line}
        return {"item_id": self._item_id(a.item)} if a.item else {}

    def _apply(self, a: Action, message: str, before: list, fail) -> None:
        s = self.session
        if a.type == "set_restaurant":
            s.set_restaurant(a.restaurant)
        elif a.type == "add_item":
            self._add(a, fail)
        elif a.type == "set_quantity":
            s.set_quantity(a.quantity, **self._target(a, before))
        elif a.type == "set_size":
            s.set_size(a.size, **self._target(a, before))
        elif a.type == "remove_item":
            s.remove_item(**self._target(a, before))
        elif a.type in ("remove_ingredient", "restore_ingredient"):
            getattr(s, a.type)(a.ingredient or (a.removed_ingredients or [""])[0], **self._target(a, before))
        elif a.type in ("add_supplement", "remove_supplement"):
            getattr(s, a.type)(a.supplement or (a.supplements or [""])[0], **self._target(a, before))
        elif a.type == "set_address":
            if not address_in_message(a.address or "", message, s.order.address or ""):
                raise OrderError("ADDRESS_NOT_IN_MESSAGE", "The address was not written by the customer", requested=a.address)
            s.set_address(a.address)
        elif a.type == "set_phone":
            if not phone_in_message(a.phone or "", message):
                raise OrderError("INVALID_PHONE", "The number was not written by the customer", requested=a.phone)
            s.set_phone(a.phone)

    # ------------------------------------------------------------------ one turn
    def handle(self, message: str) -> TurnResult:
        result = TurnResult(reply="")
        self.language = detect_language(message, self.language)
        lang, t = self.language, T[self.language]
        actions = self._parse(message, result)
        if actions is None:
            result.reply = t["unclear"]
            return result
        result.actions = [a.model_dump(exclude_defaults=True) for a in actions]
        said: List[str] = []
        before = list(self.session.order.items)
        revision = self.session.revision

        def fail(e: OrderError) -> None:
            result.errors.append({"code": e.code, "detail": e.message, **{k: v for k, v in e.details.items() if k != "missing"}})
            if e.code in ("ADDRESS_NOT_IN_MESSAGE", "ORDER_NOT_READY", "NOT_RECAPPED"):
                return  # the next-step text below already covers these
            if e.code == "ORDER_CONFIRMED":
                line = t["locked"]
            elif e.code == "NO_RESTAURANT":
                return
            else:
                line = error_line(lang, e, self.session.order.restaurant)
            if line not in said:
                said.append(line)

        # restaurant first, confirmation last, whatever order the model used
        rank = {"set_restaurant": 0, "confirm": 2}
        for a in sorted(actions, key=lambda x: rank.get(x.type, 1)):
            if a.type in ("question", "confirm", "reject", "none"):
                continue
            try:
                self._apply(a, message, before, fail)
            except OrderError as e:
                fail(e)

        for a in actions:
            if a.type == "question":
                q = a.question or message
                qa = answer_question(q, self.llm, self.qa_mode, self.retriever, self.session.order.restaurant)
                result.answers.append(qa.as_dict())
                result.prompt_tokens += qa.prompt_tokens or 0
                result.completion_tokens += qa.completion_tokens or 0
                result.latency_s += qa.latency_s
                said.append(qa.answer)

        types = {a.type for a in actions}
        if "confirm" in types:
            if not is_affirmation(message):
                result.errors.append({"code": "NO_EXPLICIT_YES", "detail": "confirm ignored: no clear yes in the message"})
            else:
                try:
                    already = self.session.status == OrderStatus.CONFIRMED
                    ticket = self.session.confirm()  # refuses if the current summary was not shown
                    minutes = get_restaurant(ticket.restaurant)["delivery"]["estimated_minutes"]
                    said.append(t["locked"] if already else ticket_text(lang, ticket) + "\n" + t["confirmed"].format(minutes=minutes))
                except OrderError as e:
                    fail(e)
        elif "reject" in types and self.session.revision == revision:
            said.append(t["reject"])

        if self.session.status != OrderStatus.CONFIRMED and not ("reject" in types and self.session.revision == revision):
            if self.session.revision != revision and not said:
                said.append(t["ok"])
            said += next_step(lang, self.session)
        result.reply = "\n\n".join(said) or t["unclear"]
        self.last_reply = result.reply
        return result
