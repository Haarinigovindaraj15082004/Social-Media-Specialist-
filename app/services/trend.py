# app/services/trend.py
from __future__ import annotations
import os
from typing import List, Dict, Any

from groq import Groq

_MODEL = os.getenv("LLM_MODEL", "openai/gpt-oss-20b")
_API_KEY = os.getenv("GROQ_API_KEY") or os.getenv("OPENAI_API_KEY")
_CLIENT = Groq(api_key=_API_KEY) if _API_KEY else None

def _fallback_topic_ideas(topic: str, k: int = 6) -> Dict[str, Any]:
    topic = topic.strip()
    templates = [
        ("Launch teaser reel introducing {t}",
         "Create anticipation with motion and captions."),
        ("Carousel of {t} varieties with tasting notes",
         "Informational posts earn saves/shares."),
        ("Behind-the-scenes: how you make/serve {t}",
         "Authenticity builds trust and engagement."),
        ("Story poll: favorite {t} style (hot/cold/strong/sweet)",
         "Native engagement boosts reach and comments."),
        ("UGC challenge: first experience with {t}",
         "User content expands organic reach and social proof."),
        ("Limited-time offer: {t} tasting flight",
         "Scarcity and bundles drive visits/conversions."),
    ]
    ideas = [{"idea": a.format(t=topic), "why": b} for a, b in templates][:k]
    return {"topics": ideas, "notes": "topic-fallback"}

def suggest_trends(
    candidates: List[str],
    posts_ranked: List[Dict[str, Any]],
    *,
    seed: str | None = None,
    top_k: int = 6,
    strict: bool = False,
) -> Dict[str, Any]:
    """
    If seed or strict=True -> generate for the topic only.
    Otherwise -> blend account candidates with LLM.
    """
    topic = (seed or "").strip()

    # If user gave a topic or strict mode, prefer topic-only suggestions
    if topic:
        # Try LLM first
        if _CLIENT:
            try:
                prompt = (
                    "You are a social content strategist. "
                    f"Generate {top_k} Instagram post ideas ONLY about '{topic}'. "
                    "Return JSON with key 'topics' = array of objects {idea, why}. "
                    "Be concise; no markdown."
                )
                rsp = _CLIENT.chat.completions.create(
                    model=_MODEL,
                    messages=[{"role": "user", "content": prompt}],
                    temperature=0.6,
                )
                txt = rsp.choices[0].message.content.strip()
                # be permissive: attempt to extract JSON
                import json, re
                jtxt = re.search(r"\{.*\}", txt, flags=re.S).group(0) if "{" in txt else txt
                data = json.loads(jtxt)
                # ensure structure
                ts = data.get("topics") or data.get("ideas") or []
                items = ts[:top_k]
                if items:
                    return {"topics": items}
            except Exception:
                pass  # fall through to topic fallback

        # Fallback still uses the topic (not generic)
        return _fallback_topic_ideas(topic, k=top_k)

    # No topic specified and not strict -> try account-aware ideas
    if _CLIENT:
        try:
            short_caps = []
            for p in posts_ranked[:8]:
                cap = (p.get("caption") or "").replace("\n", " ")
                short_caps.append(cap[:160])
            caps = "\n".join(f"- {c}" for c in short_caps if c)
            seeds = ", ".join(candidates[:12])

            prompt = (
                "You are a social content strategist. Using the account context below, "
                f"generate {top_k} fresh Instagram post ideas that fit the audience. "
                "Return JSON with key 'topics' = array of objects {idea, why}. "
                "Context captions:\n"
                f"{caps}\n\nKeywords/hashtags:\n{seeds}\n"
            )
            rsp = _CLIENT.chat.completions.create(
                model=_MODEL,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.7,
            )
            import json, re
            txt = rsp.choices[0].message.content.strip()
            jtxt = re.search(r"\{.*\}", txt, flags=re.S).group(0) if "{" in txt else txt
            data = json.loads(jtxt)
            ts = data.get("topics") or data.get("ideas") or []
            return {"topics": ts[:top_k]}
        except Exception:
            pass

    # last-resort generic (no topic, no LLM)
    return {
        "topics": [
            {"idea": "How-to tips carousel", "why": "Saves & shares boost reach."},
            {"idea": "BTS reel: a day at the brand", "why": "Humanizes the team."},
            {"idea": "Customer story clip", "why": "Social proof increases trust."},
            {"idea": "Poll about preferences", "why": "Native engagement signals."},
            {"idea": "UGC challenge", "why": "Creates community involvement."},
            {"idea": "Limited-time bundle", "why": "Drives urgency & visits."},
        ][:top_k],
        "notes": "generic-fallback",
    }
