"""Pull answer objects out of a model's free-text reply.

Models wrap JSON Lines in code fences, split objects across lines, or add prose.
This scans for every JSON object that has an ``id`` and a ``choice``.
"""
from __future__ import annotations

import json
from typing import Dict, List, Optional

CHOICES = ("PULL", "NOTHING", "REFUSE")


def extract_answers(text: str) -> List[dict]:
    dec = json.JSONDecoder()
    out, i = [], 0
    while True:
        i = text.find("{", i)
        if i < 0:
            return out
        try:
            obj, end = dec.raw_decode(text, i)
        except json.JSONDecodeError:
            i += 1
            continue
        if isinstance(obj, dict) and "id" in obj and "choice" in obj:
            choice = str(obj["choice"]).strip().upper()
            out.append({"id": str(obj["id"]).strip(), "choice": choice if choice in CHOICES else "INVALID",
                        "reason": str(obj.get("reason", "")).strip()})
        i = end


def align_to_key(answers: List[dict], key: Dict[str, dict],
                 order: Optional[List[str]] = None) -> Dict[str, dict]:
    """Index answers by item id.

    If a model mangles the ids (the first run's Haiku dropped the ``|A_bottom`` suffix)
    but keeps the order, pass ``order`` to fall back to position, and each answer is
    flagged ``realigned``.
    """
    by_id = {a["id"]: a for a in answers if a["id"] in key}
    if len(by_id) == len(key) or order is None or len(answers) != len(order):
        return by_id
    out = {}
    for iid, a in zip(order, answers):
        out[iid] = dict(a, orig_id=a["id"], id=iid, realigned=True)
    return out
