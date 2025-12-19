import re

def _fallback_hashtags(text: str, k: int = 12) -> list[str]:
    words = re.findall(r"[A-Za-z][A-Za-z0-9]+", text.lower())
    stop = {"the","and","to","for","of","in","a","an","with","on","is","are","this","that","it","at","from","by","your"}
    uniq = []
    for w in words:
        if w not in stop and w not in uniq:
            uniq.append(w)
    tags = [f"#{w}" for w in uniq[:k]]
    return tags or ["#content", "#post", "#social", "#trending"]

def _normalize_hashtag_list(raw: str, k: int) -> list[str]:
    parts = re.split(r"[,\n ]+", (raw or "").strip())
    tags = []
    for p in parts:
        if not p:
            continue
        p = p.strip()
        if not p:
            continue
        if not p.startswith("#"):
            p = "#" + p
        if 1 < len(p) <= 30:
            tags.append(p)
        if len(tags) >= k:
            break
    return tags

def generate_hashtags(caption: str, k: int = 15) -> list[str]:
    """
    Tries Groq via chat_once; falls back to a deterministic heuristic.
    """
    prompt = (
        f"Give exactly {k} popular, short social-media hashtags for this caption.\n"
        "Return ONLY the hashtags separated by spaces (no bullets, no commas, no explanations).\n\n"
        f"Caption: {caption}"
    )
    try:
        from app.services.llm import chat_once
        raw = chat_once(prompt)
        tags = _normalize_hashtag_list(raw, k)
        if tags:
            return tags
    except Exception:
        pass

    return _fallback_hashtags(caption, k)

