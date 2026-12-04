"""The only things the LLM may ask Python to do. Anything that does not fit these shapes is ignored."""
from __future__ import annotations

from typing import List, Literal, Optional, Tuple

from pydantic import BaseModel, ValidationError, field_validator

ActionType = Literal["set_restaurant", "add_item", "set_quantity", "set_size", "remove_item", "remove_ingredient",
                     "restore_ingredient", "add_supplement", "remove_supplement", "set_address", "set_phone",
                     "confirm", "reject", "question", "none"]


class Action(BaseModel):
    type: ActionType
    restaurant: Optional[str] = None
    item: Optional[str] = None
    line: Optional[int] = None
    size: Optional[str] = None
    quantity: Optional[int] = None
    ingredient: Optional[str] = None
    supplement: Optional[str] = None
    removed_ingredients: List[str] = []
    supplements: List[str] = []
    address: Optional[str] = None
    phone: Optional[str] = None
    question: Optional[str] = None

    # Provides the internal text helper.
    @field_validator("size", "item", "ingredient", "supplement", "phone", "restaurant", mode="before")
    @classmethod
    def _text(cls, v):
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            v = str(v)
        if isinstance(v, str) and v.strip().lower() in ("", "null", "none"):
            return None
        return v

    # Provides the internal list helper.
    @field_validator("removed_ingredients", "supplements", mode="before")
    @classmethod
    def _list(cls, v):
        if v is None:
            return []
        return [v] if isinstance(v, str) else v


# -> (actions, rejected). actions is None when the reply is unusable as a whole.
def parse_actions(obj: Optional[dict]) -> Tuple[Optional[List[Action]], List[str]]:
    """-> (actions, rejected). actions is None when the reply is unusable as a whole."""
    if not isinstance(obj, dict) or not isinstance(obj.get("actions"), list):
        return None, ["reply is not {\"actions\": [...]}"]
    good, bad = [], []
    for raw in obj["actions"]:
        try:
            good.append(Action.model_validate(raw))
        except ValidationError as e:
            bad.append(f"{raw!r}: {e.errors()[0]['msg']}")
    return good, bad
