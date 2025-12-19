# app/api/content.py
from flask import Blueprint, request, jsonify
from app.services.content import generate_caption
from app.services.hashtags import generate_hashtags

bp = Blueprint("content", __name__, url_prefix="/api/v1/content")

@bp.route("/create", methods=["POST"])
def create_content():
    data = request.get_json(silent=True) or {}
    topic = (data.get("topic") or data.get("caption") or "").strip()
    style = (data.get("style") or "friendly").strip()
    platform = (data.get("platform") or "instagram").strip()
    user_id = (data.get("user_id") or "anon").strip()
    want_hashtags = bool(data.get("hashtags", True))

    if not topic:
        return jsonify({"error": "topic (or caption) is required"}), 400

    caption, model, provider = generate_caption(topic, style=style, platform=platform, user_id=user_id)

    tags = []
    if want_hashtags:
        try:
            tags = generate_hashtags(caption, 12)
        except Exception:
            tags = []

    return jsonify({
        "caption": caption,
        "hashtags": tags,
        "model": model,
        "provider": provider
    })
