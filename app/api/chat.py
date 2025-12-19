# app/api/chat.py
from __future__ import annotations

import json
import time
from flask import Blueprint, request, jsonify, current_app
from sqlalchemy import text
from app.db.models import ChatSession, ChatMessage

# Services
from app.services.nlu import parse_intent
from app.services.content import generate_caption
from app.services.hashtags import generate_hashtags
from app.services.insights import top_posts as _top_posts, extract_topic_candidates
from app.services.trend import suggest_trends
from app.services.instagram import (
    post_image,
    list_media,
    list_comments,
    reply_comment,
    reply_to_comment,
    hide_comment,
    delete_comment,
    IGError,
)

bp = Blueprint("chat", __name__)  # app registers this with url_prefix="/api/v1"

# ---- tiny per-user memory so people can say "first" and "c2" ----
_SESSION: dict[str, dict] = {}


def _sid() -> str:
    return request.headers.get("X-User") or request.remote_addr or "anon"


def _cache_media(media_ids: list[str]) -> None:
    k = _sid()
    _SESSION.setdefault(k, {})["media"] = media_ids
    _SESSION[k]["_t"] = time.time()


def _media_ids() -> list[str]:
    return _SESSION.get(_sid(), {}).get("media", [])


def _cache_comments(media_id: str, comment_ids: list[str]) -> None:
    k = _sid()
    _SESSION.setdefault(k, {}).setdefault("comments", {})[media_id] = comment_ids


def _comment_ids(media_id: str) -> list[str]:
    return _SESSION.get(_sid(), {}).get("comments", {}).get(media_id, [])


HELP = (
    "Say things like:\n"
    "• post this image https://.../pic.jpg \"Your caption\"\n"
    "• list 5 recent posts\n"
    "• show comments on the first post (or: latest / second)\n"
    "• reply on the first post \"Thanks!\"\n"
    "• reply to comment c2 \"Appreciate it!\"\n"
    "• hide comment c2 / unhide comment c2 / delete comment c2\n"
    "• generate caption about beach sunset\n"
    "• give 6 trending ideas about coffee (strict)\n"
)

# -------- DB logger (best-effort; it never breaks the request) --------
# at top of file (if not present)



def _ensure_session_id(db, sid_hint: str | None) -> int:
    """
    Return an integer chat_sessions.id. We ALWAYS provide user_id because DB requires it.
    You can later enhance this to 'find or create' by user_id if you want sticky sessions.
    """
    user_id = (sid_hint or request.remote_addr or "anon")[:120]
    s = ChatSession(user_id=user_id)
    db.add(s)
    db.flush()  # assigns s.id
    return s.id


def _log_chat(text_in, intent, args, result) -> None:
    try:
        SessionLocal = current_app.extensions["SessionLocal"]
    except Exception:
        print("[CHATLOG] SessionLocal missing")
        return

    try:
        assistant_content = json.dumps({"intent": intent, "args": args, "result": result}, ensure_ascii=False)
    except Exception:
        assistant_content = str(result)

    db = SessionLocal()
    try:
        # we accept a numeric or string hint; but we always create a row and use its int id
        sid_hint = request.headers.get("X-User")
        session_id = _ensure_session_id(db, sid_hint)

        db.add(ChatMessage(session_id=session_id, role="user",      content=text_in or ""))
        db.add(ChatMessage(session_id=session_id, role="assistant", content=assistant_content))
        db.commit()
        print("[CHATLOG] ORM insert OK (session_id=", session_id, ")")
    except Exception as e:
        db.rollback()
        print("[CHATLOG] ORM insert failed ->", e.__class__.__name__, e)
    finally:
        db.close()

# -------- helpers to resolve "first", "c2", etc. --------
def _resolve_post_ref(ref: str | None) -> str | None:
    if not ref:
        return None
    ref = ref.lower().strip()
    ids = _media_ids()
    if ref in {"first", "1"} and ids:
        return ids[0]
    if ref in {"second", "2"} and len(ids) >= 2:
        return ids[1]
    if ref == "latest" and ids:
        return ids[0]
    if ref and ref not in {"first", "second", "latest"}:
        return ref  # raw id passthrough
    return None


def _resolve_comment_ref(token: str | None, media_id_hint: str | None = None) -> str | None:
    if not token:
        return None
    token = token.strip().lower()
    if token.startswith("c") and token[1:].isdigit():
        idx = int(token[1:]) - 1
        mid = media_id_hint or (_media_ids()[0] if _media_ids() else None)
        if not mid:
            return None
        cids = _comment_ids(mid)
        if 0 <= idx < len(cids):
            return cids[idx]
        return None
    return token  # raw id


@bp.post("/chat/command")
def chat_command():
    body = request.get_json(silent=True) or {}
    text = (body.get("text") or "").strip()
    if not text:
        payload = {"ok": False, "error": "text is required", "help": HELP}
        _log_chat("", "error", {}, payload)
        return jsonify(payload), 400

    try:
        inten = parse_intent(text)
        intent = inten.get("intent", "unknown")
        args = inten.get("args", {})

        # ----- POST IMAGE -----
        if intent == "post_image":
            url = args.get("image_url")
            cap = args.get("caption") or ""
            if not url:
                payload = {"ok": False, "error": "image_url required"}
                _log_chat(text, intent, args, payload)
                return jsonify(payload), 400
            result = post_image(url, cap)
            payload = {"ok": True, "result": result}
            _log_chat(text, intent, args, payload)
            return jsonify(payload), 200

        # ----- LIST MEDIA -----
        if intent == "list_media":
            limit = int(args.get("limit", 0))
            if limit <= 0:
                payload = {"ok": False, "error": "limit must be > 0"}
                _log_chat(text, intent, args, payload)
                return jsonify(payload), 400
            res = list_media(limit)
            items = res.get("data", [])
            _cache_media([x.get("id") for x in items])
            lines: list[str] = []
            for i, x in enumerate(items, 1):
                cap = (x.get("caption") or "").replace("\n", " ")
                if len(cap) > 60:
                    cap = cap[:60] + "…"
                lines.append(f"{i}) {x.get('timestamp','')}  “{cap}”\n   {x.get('permalink','')}")
            payload = {"ok": True, "items": items, "render": "\n".join(lines)}
            _log_chat(text, intent, args, payload)
            return jsonify(payload), 200

        # ----- LIST COMMENTS -----
        if intent == "list_comments":
            post_ref = args.get("post_ref")
            mid = _resolve_post_ref(post_ref)
            if not mid:
                payload = {"ok": False, "error": "Unknown post. Run 'list N recent posts' first."}
                _log_chat(text, intent, args, payload)
                return jsonify(payload), 400
            res = list_comments(mid)
            comments = res.get("data", [])
            _cache_comments(mid, [c.get("id") for c in comments])
            lines: list[str] = []
            for i, c in enumerate(comments, 1):
                t = (c.get("text") or "").replace("\n", " ")
                if len(t) > 80:
                    t = t[:80] + "…"
                lines.append(f" c{i}) @{c.get('username','')}  “{t}”  ({c.get('id')})")
            payload = {"ok": True, "comments": comments, "render": "\n".join(lines)}
            _log_chat(text, intent, args, payload)
            return jsonify(payload), 200

        # ----- REPLY ON POST (top-level comment) -----
        if intent == "reply_top":
            mid = _resolve_post_ref(args.get("post_ref"))
            msg = args.get("message") or ""
            if not mid or not msg:
                payload = {"ok": False, "error": "post_ref and message required"}
                _log_chat(text, intent, args, payload)
                return jsonify(payload), 400
            result = reply_comment(mid, msg)
            payload = {"ok": True, "result": result}
            _log_chat(text, intent, args, payload)
            return jsonify(payload), 200

        # ----- REPLY TO COMMENT (threaded) -----
        if intent == "reply_comment":
            mid = _media_ids()[0] if _media_ids() else None
            cid = _resolve_comment_ref(args.get("comment_ref"), media_id_hint=mid)
            msg = args.get("message") or ""
            if not cid or not msg:
                payload = {"ok": False, "error": "comment_ref and message required"}
                _log_chat(text, intent, args, payload)
                return jsonify(payload), 400
            result = reply_to_comment(cid, msg)
            payload = {"ok": True, "result": result}
            _log_chat(text, intent, args, payload)
            return jsonify(payload), 200

        # ----- HIDE / UNHIDE COMMENT -----
        if intent == "hide_comment":
            mid = _media_ids()[0] if _media_ids() else None
            cid = _resolve_comment_ref(args.get("comment_ref"), media_id_hint=mid)
            if not cid:
                payload = {"ok": False, "error": "comment_ref required"}
                _log_chat(text, intent, args, payload)
                return jsonify(payload), 400
            result = hide_comment(cid, True)
            payload = {"ok": True, "result": result}
            _log_chat(text, intent, args, payload)
            return jsonify(payload), 200

        if intent == "unhide_comment":
            mid = _media_ids()[0] if _media_ids() else None
            cid = _resolve_comment_ref(args.get("comment_ref"), media_id_hint=mid)
            if not cid:
                payload = {"ok": False, "error": "comment_ref required"}
                _log_chat(text, intent, args, payload)
                return jsonify(payload), 400
            result = hide_comment(cid, False)
            payload = {"ok": True, "result": result}
            _log_chat(text, intent, args, payload)
            return jsonify(payload), 200

        # ----- DELETE COMMENT -----
        if intent == "delete_comment":
            mid = _media_ids()[0] if _media_ids() else None
            cid = _resolve_comment_ref(args.get("comment_ref"), media_id_hint=mid)
            if not cid:
                payload = {"ok": False, "error": "comment_ref required"}
                _log_chat(text, intent, args, payload)
                return jsonify(payload), 400
            result = delete_comment(cid)
            payload = {"ok": True, "result": result}
            _log_chat(text, intent, args, payload)
            return jsonify(payload), 200

        # ----- GENERATE CAPTION + HASHTAGS -----
        if intent == "gen_caption":
            topic = (args.get("topic") or "").strip()
            if not topic:
                payload = {"ok": False, "error": "topic required"}
                _log_chat(text, intent, args, payload)
                return jsonify(payload), 400
            cap, model, provider = generate_caption(topic, style="friendly", platform="instagram")
            tags = generate_hashtags(cap, k=12)
            payload = {"ok": True, "caption": cap, "hashtags": tags, "model": model, "provider": provider}
            _log_chat(text, intent, args, payload)
            return jsonify(payload), 200

        # ----- ANALYTICS (TOP POSTS) -----
        if intent == "analytics_top_posts":
            lp = int(args.get("limit_posts", 10))
            k = int(args.get("top_k", 3))
            ranked = _top_posts(lp)[:k]
            lines = [f"{i+1}) score≈{int(it['score'])} — {it['permalink']}" for i, it in enumerate(ranked)]
            payload = {"ok": True, "items": ranked, "render": "\n".join(lines)}
            _log_chat(text, intent, args, payload)
            return jsonify(payload), 200

        # ----- TREND SUGGESTIONS (seed/strict supported) -----
        if intent == "trends_suggest":
            lp = int(args.get("limit_posts", 10))
            top_k = int(args.get("top_k", 6))
            seed = (args.get("seed") or "").strip() or None
            strict = bool(args.get("strict")) or bool(seed)

            ranked = [] if strict else _top_posts(lp)
            cand = [] if strict else extract_topic_candidates(ranked)
            ideas = suggest_trends(cand, ranked, seed=seed, top_k=top_k, strict=strict)

            bullets = [f"• {t['idea']} — {t['why']}" for t in ideas.get("topics", [])]
            payload = {"ok": True, "seed": seed, "strict": strict, "ideas": ideas, "render": "\n".join(bullets)}
            _log_chat(text, intent, args, payload)
            return jsonify(payload), 200

        # ----- UNKNOWN -----
        payload = {"ok": False, "error": "Sorry, I couldn't parse that.", "help": HELP, "raw": inten}
        _log_chat(text, intent, args, payload)
        return jsonify(payload), 400

    except IGError as e:
        payload = {"ok": False, "error": str(e)}
        _log_chat(text, "ig_error", {}, payload)
        return jsonify(payload), 400
    except Exception as e:
        payload = {"ok": False, "error": f"Unexpected: {e}"}
        _log_chat(text, "error", {}, payload)
        return jsonify(payload), 500
# --- TEMP DEBUG ENDPOINTS (remove after verifying) ---

@bp.get("/chat/debug")
def chat_debug():
    has_sessionlocal = bool(current_app.extensions.get("SessionLocal"))
    return jsonify({
        "ok": True,
        "has_sessionlocal": has_sessionlocal
    })

@bp.post("/chat/test-log")
def chat_test_log():
    try:
        SessionLocal = current_app.extensions["SessionLocal"]
    except Exception:
        return jsonify({"ok": False, "error": "SessionLocal missing on app.extensions"}), 500

    sid = request.headers.get("X-User") or request.remote_addr or "anon"
    db = SessionLocal()
    try:
        db.add(ChatMessage(session_id=sid, role="user",       content="debug: hello from tester", model=None, provider=None, tokens=None))
        db.add(ChatMessage(session_id=sid, role="assistant",  content="debug: this is the bot payload",       model=None, provider=None, tokens=None))
        db.commit()
        return jsonify({"ok": True, "wrote": 2})
    except Exception as e:
        db.rollback()
        return jsonify({"ok": False, "error": f"{e.__class__.__name__}: {e}"}), 500
    finally:
        db.close()
