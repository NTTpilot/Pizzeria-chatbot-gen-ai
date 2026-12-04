"""The menus as text: one chunk per menu item (restaurant + prices + ingredients + allergens), one per
supplement list, one per FAQ entry. RAG retrieves some chunks; the baseline pastes all of them - so both
methods see exactly the same information."""
from __future__ import annotations

from dataclasses import dataclass
from typing import List

from .data import load_restaurants

ALLERGEN_FR = {"milk": "lait", "fish": "poisson", "crustaceans": "crustacés", "molluscs": "mollusques",
               "eggs": "oeufs", "gluten": "gluten", "nuts": "fruits à coque"}


@dataclass(frozen=True)
class Chunk:
    id: str
    restaurant: str
    text: str


# Provides the internal prices helper.
def _prices(prices: dict) -> str:
    return ", ".join(f"{size} {p} DA" for size, p in prices.items())


# Creates or computes chunks.
def build_chunks() -> List[Chunk]:
    out: List[Chunk] = []
    for rid, r in sorted(load_restaurants().items()):
        head = f"Restaurant {r['name']} (quartier {r['neighborhood']})."
        for m in r["menu"]:
            t = f"{head} {m['category'].capitalize()} « {m['name']} ». Prix : {_prices(m['prices'])}."
            if m["ingredients"]:
                t += f" Ingrédients : {', '.join(m['ingredients'])}."
            t += " Allergènes : " + (", ".join(ALLERGEN_FR.get(a, a) for a in m["allergens"]) or "aucun déclaré") + "."
            out.append(Chunk(m["id"], rid, t))
        supp = "; ".join(f"{s['name']} ({_prices(s['prices'])})" for s in r["supplements"])
        out.append(Chunk(f"{rid}_supplements", rid, f"{head} Suppléments pour pizzas, prix selon la taille : {supp}."))
        for i, f in enumerate(r["faq"]):
            out.append(Chunk(f"{rid}_faq{i:02d}", rid, f"{head} FAQ : {f['q']} Réponse : {f['a']}"))
    return out
