from flask import Blueprint, request, jsonify
from app.services.hashtags import generate_hashtags

bp = Blueprint("hashtags", __name__)

@bp.route("/hashtags/generate", methods=["POST"])
def hashtags_generate():
    data = request.get_json(silent=True) or {}
    caption = (data.get("caption") or data.get("text") or "").strip()
    if not caption:
        return jsonify({"error": "caption/text is required"}), 400
    tags = generate_hashtags(caption, k=12)
    return jsonify({"hashtags": tags})
