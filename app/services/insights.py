# app/services/insights.py
from __future__ import annotations
from typing import Dict, List
from datetime import datetime, timezone

from app.services.instagram import _get, list_media, media_insights, IGError


def _is_perm_err(err: Exception) -> bool:
    s = str(err)
    return ("code': 10" in s) or ('"code": 10' in s)  # Meta permission error


def account_insights(ig_user_id: str, metrics: List[str], period: str = "day") -> Dict:
    metrics_str = ",".join(metrics)
    return _get(f"{ig_user_id}/insights", metric=metrics_str, period=period)


def top_posts(limit_posts: int = 10) -> List[Dict]:
    """
    Rank latest posts. If insights are blocked (code 10) or engagement counters
    are missing, fall back to a recency-based heuristic (and any counts we *do* have).
    """
    res = list_media(limit_posts)
    items = res.get("data", [])
    missing_eng = bool(res.get("_missing_engagement"))

    ranked: List[Dict] = []
    insights_blocked = False

    for m in items:
        mid = m["id"]

        # Try to get per-media insights
        vals: Dict[str, float] = {}
        try:
            ins = media_insights(
                mid,
                ["impressions", "reach", "saves", "comments", "likes", "video_views", "plays"],
            )
            vals = {
                d["name"]: (d.get("values", [{}])[0].get("value", 0))
                for d in ins.get("data", [])
            }
        except IGError as e:
            if _is_perm_err(e):
                insights_blocked = True
                vals = {}
            else:
                raise

        like = float(m.get("like_count") or 0)
        com = float(m.get("comments_count") or 0)

        # Recency factor
        try:
            ts = datetime.fromisoformat((m.get("timestamp") or "").replace("Z", "+00:00"))
            age_hours = max(1.0, (datetime.now(timezone.utc) - ts).total_seconds() / 3600.0)
        except Exception:
            age_hours = 24.0
        recency = 1000.0 / age_hours

        score = (
            (vals.get("video_views", 0) or vals.get("plays", 0)) * 1.2
            + vals.get("impressions", 0) * 1.0
            + vals.get("saves", 0) * 5.0
            + vals.get("comments", 0) * 10.0
            + vals.get("likes", 0) * 0.5
            + like * 0.5
            + com * 1.0
            + recency
        )

        ranked.append(
            {
                "id": mid,
                "media_type": m.get("media_type"),
                "caption": m.get("caption"),
                "permalink": m.get("permalink"),
                "timestamp": m.get("timestamp"),
                "metrics": {"likes": like, "comments": com, **vals},
                "score": float(score),
            }
        )

    ranked.sort(key=lambda x: x["score"], reverse=True)

    # (Optional) You can inspect `missing_eng` or `insights_blocked` in your API layer
    return ranked


def extract_topic_candidates(posts: List[Dict]) -> List[str]:
    """
    Lightweight trend signals from recent captions/hashtags (no external APIs).
    Returns top ~20 keywords/hashtags.
    """
    import re
    bag: Dict[str, int] = {}
    for p in posts:
        cap = (p.get("caption") or "").lower()
        tags = re.findall(r"#\w+", cap)
        words = re.findall(r"\b[a-z]{3,}\b", cap)
        for t in tags:
            bag[t] = bag.get(t, 0) + 3  # hashtags weigh more
        for w in words:
            bag[w] = bag.get(w, 0) + 1
    return [k for k, _ in sorted(bag.items(), key=lambda kv: kv[1], reverse=True)[:20]]
