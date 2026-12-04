"""Menu access + validation of anything that points INTO the menu (items, sizes, ingredients, supplements).
Every check that can refuse a customer request lives here or in order_state.py - never in the LLM."""
from __future__ import annotations

import json
import os
import re
import unicodedata
from functools import lru_cache
from pathlib import Path
from typing import Dict, List, Optional

from .errors import OrderError


# Provides the internal data dir helper.
def _data_dir() -> Path:
    env = os.environ.get("PIZZABOT_DATA_DIR")
    return Path(env) if env else Path(__file__).resolve().parents[2] / "data"


# Provides the internal load helper.
@lru_cache(maxsize=None)
def _load(path: str) -> Dict[str, dict]:
    out: Dict[str, dict] = {}
    for fn in sorted(Path(path).glob("r*.json")):
        d = json.loads(fn.read_text(encoding="utf-8"))
        out[d["id"]] = d
    if not out:
        raise FileNotFoundError(f"No restaurant files found in {path}")
    return out


# Retrieves or resolves restaurants.
def load_restaurants() -> Dict[str, dict]:
    return _load(str(_data_dir()))


# lowercase, no accents, apostrophes -> spaces, single spaces.
def normalize(text: str) -> str:
    """lowercase, no accents, apostrophes -> spaces, single spaces."""
    t = unicodedata.normalize("NFKD", text or "")
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = t.lower().replace("'", " ").replace("\u2019", " ")
    return re.sub(r"\s+", " ", t).strip()


# Retrieves or resolves restaurant.
def get_restaurant(rid: Optional[str]) -> dict:
    data = load_restaurants()
    key = (rid or "").strip().lower()
    if key not in data:
        raise OrderError("UNKNOWN_RESTAURANT", f"Unknown restaurant '{rid}'", valid=sorted(data))
    return data[key]


# Provides the internal menu index helper.
def _menu_index(rid: str) -> Dict[str, dict]:
    return {m["id"]: m for m in get_restaurant(rid)["menu"]}


# Retrieves or resolves menu item.
def get_menu_item(rid: str, item_id: str) -> Optional[dict]:
    return _menu_index(rid).get(item_id)


# Return the menu entry of THIS restaurant or raise ITEM_NOT_ON_MENU. Accepts the full id ('r1_reine') or the short key...
def require_item(rid: str, item_id: str) -> dict:
    """Return the menu entry of THIS restaurant or raise ITEM_NOT_ON_MENU.
    Accepts the full id ('r1_reine') or the short key ('reine')."""
    resto = get_restaurant(rid)
    rid = resto["id"]
    idx = _menu_index(rid)
    cand = (item_id or "").strip()
    if cand in idx:
        return idx[cand]
    if f"{rid}_{cand}" in idx:
        return idx[f"{rid}_{cand}"]
    key = cand.split("_", 1)[1] if re.match(r"^r\d+_", cand) else cand
    elsewhere = [r for r in load_restaurants() if r != rid and f"{r}_{key}" in _menu_index(r)]
    raise OrderError(
        "ITEM_NOT_ON_MENU",
        f"'{item_id}' is not on the menu of {resto['name']}",
        item_id=item_id, restaurant=rid, available_at=elsewhere,
    )


_SIZE_ALIASES = {"small": "S", "petite": "S", "medium": "M", "moyenne": "M", "large": "L", "grande": "L"}


# Canonical size key, or None if not given and the item has several sizes. Single-size items (desserts: 'portion') are...
def resolve_size(item: dict, size: Optional[str]) -> Optional[str]:
    """Canonical size key, or None if not given and the item has several sizes.
    Single-size items (desserts: 'portion') are filled in automatically."""
    prices = item["prices"]
    if size is None or str(size).strip() == "":
        return next(iter(prices)) if len(prices) == 1 else None
    wanted = str(size).strip().lower().replace(" ", "").replace(",", ".")
    wanted = _SIZE_ALIASES.get(wanted, wanted).lower()
    for key in prices:
        if key.lower() == wanted:
            return key
    raise OrderError("INVALID_SIZE", f"'{size}' is not available for {item['name']}",
                     item_id=item["id"], requested=size, valid_sizes=list(prices))


# Provides the internal stem helper.
def _stem(word: str) -> str:
    return re.sub(r"[sx]$", "", word)


# Retrieves or resolves ingredient.
def resolve_ingredient(item: dict, text: str) -> str:
    t = _stem(normalize(text))
    for ing in item["ingredients"]:
        if _stem(normalize(ing)) == t:
            return ing
    raise OrderError("INGREDIENT_NOT_IN_ITEM", f"{item['name']} has no '{text}' to remove",
                     item_id=item["id"], requested=text, available=item["ingredients"])


_SUPP_ALIASES = {"fromage": "extra_fromage", "extra fromage": "extra_fromage"}


# Retrieves or resolves supplement.
def get_supplement(rid: str, supp_id: str) -> dict:
    for s in get_restaurant(rid)["supplements"]:
        if s["id"] == supp_id:
            return s
    raise OrderError("INVALID_SUPPLEMENT", f"Unknown supplement '{supp_id}'", requested=supp_id)


# Retrieves or resolves supplement.
def resolve_supplement(rid: str, item: dict, text: str) -> str:
    if item["category"] != "pizza":
        raise OrderError("SUPPLEMENT_NOT_ALLOWED", f"Supplements only apply to pizzas, not {item['name']}", item_id=item["id"])
    supps = {s["id"] for s in get_restaurant(rid)["supplements"]}
    cand = (text or "").strip()
    for c in (cand, f"{rid}_{cand}", f"{rid}_{_SUPP_ALIASES.get(normalize(cand), cand)}"):
        if c in supps:
            return c
    raise OrderError("INVALID_SUPPLEMENT", f"'{text}' is not an available supplement",
                     requested=text, available=sorted(s.split("_", 1)[1] for s in supps))


_STOP = {"pizza", "la", "le", "les", "une", "un", "de", "du", "des", "en", "taille", "d", "l"}


# Helper for the LLM layer (Step 4): free text -> candidate menu entries, exact name first.
def find_menu_items(query: str, restaurant: Optional[str] = None) -> List[dict]:
    """Helper for the LLM layer (Step 4): free text -> candidate menu entries, exact name first."""
    q = [w for w in normalize(query).split() if w not in _STOP]
    if not q:
        return []
    rids = [get_restaurant(restaurant)["id"]] if restaurant else list(load_restaurants())
    hits = []
    for rid in rids:
        for m in get_restaurant(rid)["menu"]:
            words = normalize(m["name"]).split()
            if all(any(w.startswith(t) for w in words) for t in q):
                exact = " ".join(q) == " ".join(w for w in words if w not in _STOP)
                hits.append((not exact, rid, m))
    hits.sort(key=lambda h: (h[0], h[1]))
    return [h[2] for h in hits]
