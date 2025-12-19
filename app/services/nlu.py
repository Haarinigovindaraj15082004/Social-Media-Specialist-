# app/services/nlu.py
from __future__ import annotations
import re
from typing import Dict, Any

def _pick_int(text: str, default: int) -> int:
    m = re.search(r"(\d+)\s*(?:ideas?|trends?|posts?)", text, flags=re.I)
    return max(1, int(m.group(1))) if m else default

def _cleanup(s: str) -> str:
    return s.strip(" .,!?:;\"'()[]{}").strip()

def _pick_topic(text: str) -> str | None:
    tl = text.lower().strip()

    # 1) “ideas about/on/for/around/regarding X”
    m = re.search(r"(?:about|on|for|around|regarding)\s+([a-z0-9&\-\s/._]+)", tl, flags=re.I)
    if m:
        topic = _cleanup(m.group(1))
        if topic:
            return topic[:80]

    # 2) “X ideas” / “X trends”
    m = re.search(r"([a-z0-9&\-\s/._]+)\s+(?:ideas?|trends?)\b", tl, flags=re.I)
    if m:
        topic = _cleanup(m.group(1))
        if topic and topic not in {"give","suggest","some","new","best"}:
            return topic[:80]

    # 3) “ideas: X” / “ideas - X”
    m = re.search(r"ideas?\s*[:\-]\s*([a-z0-9&\-\s/._]+)", tl, flags=re.I)
    if m:
        topic = _cleanup(m.group(1))
        if topic:
            return topic[:80]

    # 4) last chance: anything after the word “ideas”
    m = re.search(r"ideas?\s+(.*)$", tl, flags=re.I)
    if m:
        topic = _cleanup(m.group(1))
        if topic and len(topic) >= 3:
            return topic[:80]

    return None

def parse_intent(text: str) -> Dict[str, Any]:
    t = (text or "").strip()
    tl = t.lower()

    if any(k in tl for k in ["trend", "trending", "idea", "ideas", "content ideas"]):
        top_k = _pick_int(tl, 6)
        seed = _pick_topic(tl)
        # strict if user gave any seed (force topic-only)
        return {
            "intent": "trends_suggest",
            "args": {
                "top_k": top_k,
                "limit_posts": 10,
                "seed": seed,
                "strict": bool(seed) or ("strict" in tl),
            },
        }

    return {"intent": "unknown", "args": {}}
