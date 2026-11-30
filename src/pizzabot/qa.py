"""Menu questions. ONE entry point, `answer_question(..., mode=...)`, so the evaluation can swap
retrieval ('rag') for the paste-everything baseline ('full') with the same model and the same instructions."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import List, Optional

from .corpus import build_chunks
from .data import get_restaurant, load_restaurants, normalize
from .prompts import QA_SYSTEM

MODES = ("rag", "full")


def names_a_restaurant(question: str) -> bool:
    q = normalize(question)
    return any(normalize(r["name"].replace("Pizza ", "").replace("Le ", "")) in q for r in load_restaurants().values())


@dataclass
class QAResult:
    answer: str
    mode: str
    context: str
    chunk_ids: List[str] = field(default_factory=list)
    prompt_tokens: Optional[int] = None
    completion_tokens: Optional[int] = None
    latency_s: float = 0.0

    def as_dict(self):
        return asdict(self)


def answer_question(question: str, llm, mode: str = "rag", retriever=None, restaurant: Optional[str] = None) -> QAResult:
    if mode not in MODES:
        raise ValueError(f"mode must be one of {MODES}")
    if restaurant and names_a_restaurant(question):
        restaurant = None  # the customer asks about a named place: do not steer towards the current one
    hint = f" (Le client commande chez {get_restaurant(restaurant)['name']}.)" if restaurant else ""
    if mode == "rag":
        if retriever is None:
            raise ValueError("mode 'rag' needs a retriever")
        search = question + (f" {get_restaurant(restaurant)['name']}" if restaurant else "")
        chunks = [c for c, _ in retriever.search(search)]
    else:
        chunks = build_chunks()
    context = "\n".join(f"- {c.text}" for c in chunks)
    r = llm.chat([{"role": "system", "content": QA_SYSTEM},
                  {"role": "user", "content": f"CONTEXT:\n{context}\n\nQUESTION{hint}: {question}"}], max_tokens=400)
    answer = r.text.split("</think>", 1)[-1].strip()
    return QAResult(answer, mode, context, [c.id for c in chunks], r.prompt_tokens, r.completion_tokens, r.latency_s)
