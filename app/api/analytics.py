# app/api/analytics.py
from __future__ import annotations
from flask import Blueprint, request, jsonify
from app.services.insights import top_posts, extract_topic_candidates
from app.services.trend import suggest_trends

bp = Blueprint("analytics", __name__)

@bp.post("/analytics/trends")
def trends():
    data = request.get_json(silent=True) or {}
    limit_posts = int(data.get("limit_posts", 10))
    top_k      = int(data.get("top_k", 6))
    seed       = (data.get("seed") or "").strip() or None
    strict     = bool(data.get("strict", False))  # 👈 NEW

    posts = top_posts(limit_posts)
    candidates = extract_topic_candidates(posts)

    ideas = suggest_trends(candidates, posts, seed=seed, top_k=top_k, strict=strict)
    bullets = [f"• {t['idea']} — {t['why']}" for t in ideas.get("topics", [])]

    return jsonify({
        "ok": True,
        "candidates": candidates[:20],
        "ideas": ideas,
        "render": "\n".join(bullets),
    })
