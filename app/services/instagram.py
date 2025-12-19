# app/services/instagram.py
from __future__ import annotations

import os
import time
import requests
from typing import Dict, List, Optional, Any

GRAPH_VERSION = os.getenv("GRAPH_VERSION", "v23.0")
IG_USER_ID = os.getenv("IG_USER_ID")
ACCESS_TOKEN = os.getenv("META_USER_TOKEN")  # long-lived user token
API_BASE = f"https://graph.facebook.com/{GRAPH_VERSION}"

REQUEST_TIMEOUT = 45
PUBLISH_STATUS_POLL_MAX = 15
PUBLISH_STATUS_POLL_SLEEP = 1.0


class IGError(RuntimeError):
    pass


def _request(
    method: str,
    path: str,
    *,
    params: Dict[str, Any] | None = None,
    data: Dict[str, Any] | None = None,
    timeout: int = REQUEST_TIMEOUT,
) -> Dict[str, Any]:
    if not ACCESS_TOKEN:
        raise IGError("META_USER_TOKEN missing in environment")

    url = f"{API_BASE}/{path.lstrip('/')}"
    params = dict(params or {})
    params["access_token"] = ACCESS_TOKEN

    r = requests.request(method, url, params=params, data=data, timeout=timeout)
    try:
        j = r.json()
    except Exception:
        j = {"raw": r.text}

    if r.status_code >= 400:
        # Keep the payload so callers can detect permission errors (code 10)
        raise IGError(f"IG API error {r.status_code}: {j!r}")
    return j


def _get(path: str, **params) -> Dict[str, Any]:
    return _request("GET", path, params=params)


def _post(path: str, **data) -> Dict[str, Any]:
    return _request("POST", path, data=data)


# ----------------------- Publishing & Media ----------------------- #
def post_image(image_url: str, caption: str = "") -> Dict[str, Any]:
    if not IG_USER_ID:
        raise IGError("IG_USER_ID missing in environment")

    created = _post(f"{IG_USER_ID}/media", image_url=image_url, caption=caption)
    creation_id = created.get("id")
    if not creation_id:
        raise IGError(f"Failed to create media container: {created}")

    # optional, but reduces publish failures:
    for _ in range(PUBLISH_STATUS_POLL_MAX):
        status = _get(creation_id, fields="status_code")
        if status.get("status_code") in ("FINISHED", "ERROR"):
            break
        time.sleep(PUBLISH_STATUS_POLL_SLEEP)
    if status.get("status_code") == "ERROR":
        raise IGError(f"Container status ERROR: {status}")

    publish = _post(f"{IG_USER_ID}/media_publish", creation_id=creation_id)
    return {"creation_id": creation_id, "post_id": publish.get("id"), "publish": publish}


def _is_perm_err(err: Exception) -> bool:
    s = str(err)
    return ("code': 10" in s) or ('"code": 10' in s)  # Meta permission error


def list_media(limit: int = 10) -> Dict[str, Any]:
    """
    Try to fetch with engagement (like_count, comments_count). If Meta blocks
    that (code 10), retry with minimal fields so callers can still work.
    """
    if not IG_USER_ID:
        raise IGError("IG_USER_ID missing in environment")

    fields_full = (
        "id,caption,media_type,media_url,permalink,timestamp,like_count,comments_count"
    )
    try:
        return _get(f"{IG_USER_ID}/media", fields=fields_full, limit=limit)
    except IGError as e:
        if _is_perm_err(e):
            fields_min = "id,caption,media_type,media_url,permalink,timestamp"
            j = _get(f"{IG_USER_ID}/media", fields=fields_min, limit=limit)
            j["_missing_engagement"] = True
            return j
        raise


def get_media(media_id: str) -> Dict[str, Any]:
    fields = "id,caption,media_type,media_url,thumbnail_url,permalink,owner,timestamp"
    return _get(media_id, fields=fields)


# ----------------------- Comments (list/reply/moderate) ----------------------- #
def list_comments(media_id: str) -> Dict[str, Any]:
    fields = "id,text,username,timestamp,like_count"
    return _get(f"{media_id}/comments", fields=fields)


def reply_comment(media_id: str, message: str) -> Dict[str, Any]:
    return _post(f"{media_id}/comments", message=message)


def reply_to_comment(comment_id: str, message: str) -> Dict[str, Any]:
    return _post(f"{comment_id}/replies", message=message)


def list_comment_replies(comment_id: str) -> Dict[str, Any]:
    fields = "id,text,username,timestamp,like_count"
    return _get(f"{comment_id}/replies", fields=fields)


def hide_comment(comment_id: str, hide: bool = True) -> Dict[str, Any]:
    return _post(comment_id, hide=str(hide).lower())


def delete_comment(comment_id: str) -> Dict[str, Any]:
    return _request("DELETE", comment_id)


# ----------------------- Insights (media/account) ----------------------- #
def media_insights(media_id: str, metrics: List[str]) -> Dict[str, Any]:
    """
    Requires 'instagram_manage_insights'. When blocked, callers should catch IGError
    (code 10) and degrade gracefully.
    """
    return _get(f"{media_id}/insights", metric=",".join(metrics))


def account_insights(
    ig_user_id: Optional[str] = None,
    metrics: Optional[List[str]] = None,
    period: str = "day",
) -> Dict[str, Any]:
    igid = ig_user_id or IG_USER_ID
    if not igid:
        raise IGError("IG_USER_ID missing in environment")
    metrics = metrics or ["impressions", "reach", "profile_views", "follower_count"]
    return _get(f"{igid}/insights", metric=",".join(metrics), period=period)
