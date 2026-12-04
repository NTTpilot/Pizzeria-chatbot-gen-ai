"""Deterministic checks on what the LLM extracted: a 'yes' must really be in the message, and a phone
number or address must come from the customer's words, not from the model's imagination."""
from __future__ import annotations

import re

from .data import normalize

_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")


# Provides the internal words helper.
def _words(text: str) -> str:
    return " " + " ".join(re.findall(r"\w+", normalize(text))) + " "


_YES = ["oui", "yes", "ok", "okay", "d accord", "confirme", "confirmer", "confirmé", "confirmi", "nconfirmi",
        "valide", "validé", "c est bon", "parfait", "sah", "sa7", "ih", "ihh", "eyh", "iyeh", "iyyeh", "wah", "wakha",
        "نعم", "إيه", "ايوه", "اه", "واه", "أكد", "اكدلي", "أؤكد", "موافق", "صح", "صحيح", "تمام", "مليح"]
_NO = ["non", "no", "pas", "annule", "annuler", "attends", "attendez", "machi", "mazal", "لا", "ماشي", "مازال", "الغي", "استنى"]


# Checks whether is affirmation applies.
def is_affirmation(message: str) -> bool:
    w = _words(message)
    has = lambda lst: any(f" {_words(x).strip()} " in w for x in lst)
    return has(_YES) and not has(_NO)


# Handles phone in message.
def phone_in_message(phone: str, message: str) -> bool:
    digits = lambda s: re.sub(r"\D", "", str(s or "").translate(_DIGITS))
    p, m = digits(phone), digits(message)
    return len(p) >= 8 and p[-8:] in m


# At least 70% of the address words (and every number) must appear in what the customer wrote.
def address_in_message(address: str, message: str, previous: str = "") -> bool:
    """At least 70% of the address words (and every number) must appear in what the customer wrote."""
    tokens = _words((address or "").translate(_DIGITS)).split()
    if not tokens:
        return False
    source = _words((message + " " + (previous or "")).translate(_DIGITS))
    found = [t for t in tokens if t in source]
    numbers_ok = all(t in source for t in tokens if any(c.isdigit() for c in t))
    return numbers_ok and len(found) / len(tokens) >= 0.7
