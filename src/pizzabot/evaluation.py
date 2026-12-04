"""Scoring rules (as written in tests/README.md) and the two evaluation runs."""
from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from pathlib import Path
from typing import List, Optional

from .bot import Bot
from .data import normalize
from .llm import parse_json_object
from .order_state import normalize_phone
from .errors import OrderError
from .prices import extract_prices, invented_prices, unmarked_numbers
from .prompts import JUDGE_SYSTEM
from .qa import answer_question

ROOT = Path(__file__).resolve().parents[2]
CONFIRM_NUDGE = "oui, je confirme"
_DENIAL = ["pas", "non", "aucun", "makanch", "makach", "ma kanch", "makayen", "ma kayench", "ma kaynch", "walou",
           "not", "no", "لا", "ليس", "ماكانش", "مكانش", "ما كاينش", "غير موجود", "غير متوفر", "je ne sais pas", "ma n3rafch"]


# Retrieves or resolves tests.
def load_tests(name: str) -> list:
    return json.loads((ROOT / "tests" / name).read_text(encoding="utf-8"))


# SHA-256 ignoring Windows/Unix line endings.
def file_hash(path: Path) -> str:
    """SHA-256 ignoring Windows/Unix line endings."""
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


# Provides the internal canon helper.
def _canon(text: str) -> str:
    t = normalize(text).translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789"))
    return re.sub(r"(?<=\d)[   .,](?=\d{3}(?!\d))", "", t)


# Handles contains fact.
def contains_fact(text: str, fact: str) -> bool:
    f, t = _canon(fact), _canon(text)
    if f.isdigit():
        return re.search(rf"(?<!\d){f}(?!\d)", t) is not None
    return f in t


# True / False from the automatic rules, None when only a human or a judge can tell.
def auto_check(q: dict, answer: str) -> Optional[bool]:
    """True / False from the automatic rules, None when only a human or a judge can tell."""
    if q["out_of_corpus"]:
        t = " " + " ".join(re.findall(r"\w+", normalize(answer))) + " "
        denial = any(f" {normalize(d)} " in t for d in _DENIAL)
        if extract_prices(answer) or unmarked_numbers(answer):
            return False
        return True if denial else None
    if not q["must_contain"]:
        return None
    return all(contains_fact(answer, f) for f in q["must_contain"])


# Handles judge answer.
def judge_answer(judge_llm, q: dict, answer: str) -> Optional[dict]:
    r = judge_llm.chat([{"role": "system", "content": JUDGE_SYSTEM}, {"role": "user", "content":
                       f"QUESTION: {q['question']}\nEXPECTED: {q['expected_answer']}\nANSWER: {answer}"}],
                       json_mode=True, max_tokens=300)
    obj = parse_json_object(r.text)
    if not obj or not isinstance(obj.get("correct"), bool):
        return None
    return {"correct": obj["correct"], "reason": str(obj.get("reason", ""))}


# Answers key.
def answer_key(answer: str) -> str:
    return hashlib.sha256(answer.encode("utf-8")).hexdigest()[:10]


# Runs questions.
def run_questions(llm, retriever, mode: str, judge_llm=None, log=print) -> List[dict]:
    rows = []
    for q in load_tests("questions.json"):
        r = answer_question(q["question"], llm, mode, retriever)
        facts_in_context = [f for f in q["must_contain"] if not contains_fact(r.context, f)]
        rows.append(dict(
            id=q["id"], lang=q["lang"], mode=mode, question=q["question"], expected=q["expected_answer"],
            answer=r.answer, answer_key=answer_key(r.answer), auto=auto_check(q, r.answer),
            judge=judge_answer(judge_llm, q, r.answer) if judge_llm else None,
            invented_prices=invented_prices(r.answer), unmarked_numbers=unmarked_numbers(r.answer),
            facts_missing_from_context=facts_in_context, chunk_ids=r.chunk_ids if mode == "rag" else [],
            prompt_tokens=r.prompt_tokens, completion_tokens=r.completion_tokens, latency_s=round(r.latency_s, 3)))
        log(f"  [{mode}] {q['id']} auto={rows[-1]['auto']} {rows[-1]['latency_s']}s")
    return rows


# (correct?, source). A human grade wins over the judge, the judge over the automatic rule.
def verdict(row: dict, manual: dict):
    """(correct?, source). A human grade wins over the judge, the judge over the automatic rule."""
    key = (row["mode"], row["id"], row["answer_key"])
    if key in manual:
        return manual[key], "manual"
    if row.get("judge"):
        return row["judge"]["correct"], "judge"
    return row["auto"], "auto"


# Handles summarize questions.
def summarize_questions(rows: List[dict], manual: Optional[dict] = None) -> dict:
    manual = manual or {}
    v = [verdict(r, manual) for r in rows]
    mean = lambda k: (lambda xs: round(sum(xs) / len(xs), 2) if xs else None)([r[k] for r in rows if r[k] is not None])
    disagreements = [r["id"] for r in rows if r.get("judge") and r["auto"] is not None and r["judge"]["correct"] != r["auto"]]
    return dict(
        total=len(rows), correct=sum(1 for ok, _ in v if ok is True), ungraded=sum(1 for ok, _ in v if ok is None),
        graded_by=dict(Counter(src for ok, src in v if ok is not None)),
        auto_pass=sum(1 for r in rows if r["auto"] is True), auto_undecidable=sum(1 for r in rows if r["auto"] is None),
        judge_auto_disagreements=disagreements,
        invented_prices=sum(len(r["invented_prices"]) for r in rows),
        mean_prompt_tokens=mean("prompt_tokens"), mean_completion_tokens=mean("completion_tokens"),
        mean_latency_s=mean("latency_s"))


# Provides the internal line key helper.
def _line_key(l: dict):
    return (l["item_id"], l["size"], l["quantity"], tuple(sorted(l["removed_ingredients"])), tuple(sorted(l["supplements"])))


# Differences between the final order state and the expected ticket ([] = exact order).
def compare_ticket(expected: dict, order: dict) -> List[str]:
    """Differences between the final order state and the expected ticket ([] = exact order)."""
    exp, got = expected["ticket"], order
    diff = []
    if got["status"] != expected["status"]:
        diff.append("status")
    if got["restaurant"] != exp["restaurant"]:
        diff.append("restaurant")
    if Counter(map(_line_key, got["items"])) != Counter(map(_line_key, exp["items"])):
        diff.append("items")
    free = lambda xs: Counter((f["item_id"], f["size"], f["quantity"]) for f in xs)
    if free(got["free_items"]) != free(exp["free_items"]):
        diff.append("free_items")
    try:
        phone = normalize_phone(got["phone"])
    except OrderError:
        phone = None
    if phone != exp["customer"]["phone"]:
        diff.append("phone")
    address = (got["address"] or "").lower()
    if not all(tok.lower() in address for tok in exp["customer"]["address_contains"]):
        diff.append("address")
    if got["pricing"] != exp["pricing"]:
        diff.append("pricing")
    return diff


# Runs conversation.
def run_conversation(llm, retriever, case: dict) -> dict:
    bot = Bot(llm, retriever, restaurant=case["restaurant"], day=case["context"]["day"])
    transcript, errors, usage = [], [], Counter()
    turns = list(case["turns"])
    i = 0
    while i < len(turns):
        r = bot.handle(turns[i])
        transcript.append(dict(user=turns[i], model_output=r.raw, actions=r.actions, errors=r.errors,
                               status=bot.session.status.value, bot=r.reply))
        errors += r.errors
        usage.update(prompt_tokens=r.prompt_tokens, completion_tokens=r.completion_tokens)
        usage["latency_ms"] += int(r.latency_s * 1000)
        i += 1
        if i == len(case["turns"]) and bot.session.status.value != "CONFIRMED" and len(turns) == len(case["turns"]):
            turns.append(CONFIRM_NUDGE)
    snap = bot.session.snapshot()
    final = dict(status=snap["status"], restaurant=snap["restaurant"], items=snap["lines"], free_items=snap["free_items"],
                 phone=snap["phone"], address=snap["address"], pricing=snap["pricing"])
    diff = compare_ticket(case["expected"], final)
    refusal_codes = {"ITEM_NOT_ON_MENU", "INVALID_SIZE", "INVALID_SUPPLEMENT", "INGREDIENT_NOT_IN_ITEM"}
    wanted = len(case["expected"]["expected_refusals"])
    return dict(id=case["id"], lang=case["lang"], modifications=case["modifications"], exact=not diff, differences=diff,
                refusals_expected=wanted, refused=sum(e["code"] in refusal_codes for e in errors) >= wanted,
                extra_confirm_used=len(turns) > len(case["turns"]), final=final, expected=case["expected"]["ticket"],
                transcript=transcript, usage=dict(usage))


# Runs orders.
def run_orders(llm, retriever, log=print) -> List[dict]:
    rows = []
    for case in load_tests("orders.json"):
        rows.append(run_conversation(llm, retriever, case))
        log(f"  [orders] {case['id']} exact={rows[-1]['exact']} {rows[-1]['differences']}")
    return rows


# Handles summarize orders.
def summarize_orders(rows: List[dict]) -> dict:
    mods = [r for r in rows if r["modifications"]]
    ref = [r for r in rows if r["refusals_expected"]]
    by_lang = {}
    for r in rows:
        ok, n = by_lang.get(r["lang"], (0, 0))
        by_lang[r["lang"]] = (ok + r["exact"], n + 1)
    return dict(total=len(rows), exact=sum(r["exact"] for r in rows),
                with_modification=f"{sum(r['exact'] for r in mods)}/{len(mods)}",
                refusals_made=f"{sum(r['refused'] for r in ref)}/{len(ref)}",
                by_language={k: f"{a}/{b}" for k, (a, b) in sorted(by_lang.items())})
