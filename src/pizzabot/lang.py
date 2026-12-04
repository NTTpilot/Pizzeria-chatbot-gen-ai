"""Pick the language of the bot's template replies: 'fr', 'arabizi' (also used for mixed) or 'ar'."""
import re
from typing import Optional

_ARABIZI = {"nheb", "n7eb", "nhab", "bghit", "wach", "wesh", "wech", "kayen", "kayna", "chhal", "ch7al", "3tini",
            "3andkom", "3and", "bessah", "bsah", "salam", "iyyeh", "iyeh", "nahhi", "na7i", "zouj", "wa7da", "wahda",
            "dirli", "zid", "zidli", "bla", "men", "khouya", "saha", "kifach", "chkoun", "ma7ebch", "n7ebch"}


# Handles detect language.
def detect_language(message: str, previous: Optional[str] = None) -> str:
    if re.search(r"[؀-ۿ]{2,}", message or ""):
        arabic = len(re.findall(r"[؀-ۿ]", message))
        latin = len(re.findall(r"[A-Za-z]", message))
        if arabic >= latin:
            return "ar"
    words = set(re.findall(r"[a-z0-9]+", (message or "").lower()))
    if words & _ARABIZI:
        return "arabizi"
    if re.search(r"\b(je|bonjour|bonsoir|voudrais|oui|adresse|livraison|merci|sans|avec|une?|des|pizzas?)\b", (message or "").lower()):
        return previous if previous == "arabizi" and len(words) <= 4 else "fr"
    return previous or "fr"
