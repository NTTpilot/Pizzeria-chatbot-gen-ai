"""'Invented price' metric: every amount quoted in an answer must exist somewhere in the corpus.
Limit: a real price attached to the wrong dish is not caught here (the accuracy metric covers that)."""
from __future__ import annotations

import re
from typing import List, Set

from .data import load_restaurants

_TRANS = str.maketrans("٠١٢٣٤٥٦٧٨٩  ", "0123456789  ")
_NUM = r"\d{1,3}(?:[ .,]\d{3})+(?!\d)|\d+"
_CUR = r"(?:DA\b|DZD\b|dinars?\b|دج|د\.ج|دينار)"
_SEP = r"\s*(?:/|\||,|;|-|–|et|ou|à|a|و)\s*"
_LABEL = r"(?:\b[SML]\b\s*[:=]?\s*)?"
_AFTER = re.compile(rf"((?:(?:{_NUM}){_SEP}{_LABEL})*(?:{_NUM}))\s*{_CUR}", re.I)
_BEFORE = re.compile(rf"(?<![A-Za-z])(?:DA|DZD|دج)\s*:?\s*({_NUM})", re.I)


# Provides the internal to int helper.
def _to_int(s: str) -> int:
    return int(re.sub(r"[ .,]", "", s))


# Retrieves or resolves prices.
def extract_prices(text: str) -> List[int]:
    t = (text or "").translate(_TRANS)
    found, spans = [], []
    for m in _AFTER.finditer(t):
        *chain, last = [_to_int(n) for n in re.findall(_NUM, m.group(1))]
        found += [n for n in chain if n >= 40] + [last]
        spans.append(m.span())
    for m in _BEFORE.finditer(t):
        if not any(a <= m.start() < b for a, b in spans):
            found.append(_to_int(m.group(1)))
    return found


# 3-4 digit numbers without a currency that are not corpus prices: shown for a human to check.
def unmarked_numbers(text: str) -> List[int]:
    """3-4 digit numbers without a currency that are not corpus prices: shown for a human to check."""
    t = (text or "").translate(_TRANS)
    t = _BEFORE.sub(" ", _AFTER.sub(" ", t))
    known = corpus_prices()
    return [int(n) for n in re.findall(r"(?<![\d:])\d{3,4}(?![\d:])", t) if int(n) not in known]


# Handles corpus prices.
def corpus_prices() -> Set[int]:
    out: Set[int] = set()
    for r in load_restaurants().values():
        for m in r["menu"] + r["supplements"]:
            out.update(m["prices"].values())
        out.update(v for v in (r["delivery"]["fee"], r["delivery"]["free_above"], r["delivery"]["min_order"]) if v is not None)
        for p in r["promotions"]:
            out.update(extract_prices(p["description"]))
    return out


# Handles invented prices.
def invented_prices(text: str) -> List[int]:
    known = corpus_prices()

    return [p for p in extract_prices(text) if p not in known and p != 0]
