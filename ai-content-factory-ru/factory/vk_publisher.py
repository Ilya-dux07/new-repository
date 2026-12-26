"""Fail-closed VK wall publisher for scheduled text posts.

Required environment:
  VK_GROUP_TOKEN, VK_GROUP_ID
Optional:
  VK_USER_TOKEN only when an item explicitly includes a cover (legacy upload path).
Input: publish/vk-queue.json
State: publish/vk-published-state.json
"""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path

API = "https://api.vk.com/method/"
API_VERSION = "5.199"
ROOT = Path(__file__).resolve().parents[1]
QUEUE = ROOT / "publish" / "vk-queue.json"
STATE = ROOT / "publish" / "vk-published-state.json"


class VKError(RuntimeError):
    pass


def api(method: str, params: dict, token: str) -> dict:
    body = dict(params, access_token=token, v=API_VERSION)
    request = urllib.request.Request(
        API + method,
        data=urllib.parse.urlencode(body).encode(),
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except Exception as exc:
        raise VKError(f"{method}: network/HTTP failure ({type(exc).__name__})") from exc
    if "error" in payload:
        error = payload["error"]
        raise VKError(f"{method}: VK API {error.get('error_code')}: {error.get('error_msg', 'unknown error')}")
    if "response" not in payload:
        raise VKError(f"{method}: malformed VK response")
    return payload["response"]


def upload_cover(path: Path, group_id: int, user_token: str) -> str:
    if not path.is_file():
        raise VKError(f"Cover file does not exist: {path}")
    suffix = path.suffix.lower()
    if suffix == ".svg":
        try:
            import cairosvg
            data = cairosvg.svg2png(url=str(path), output_width=1200, output_height=675)
        except Exception as exc:
            raise VKError(f"SVG cover conversion failed ({type(exc).__name__})") from exc
        filename = path.stem + ".png"
        mime = "image/png"
    elif suffix in {".jpg", ".jpeg", ".png"}:
        data = path.read_bytes()
        filename = path.name
        mime = "image/png" if suffix == ".png" else "image/jpeg"
    else:
        raise VKError("Cover must be SVG, JPG or PNG")
    server = api("photos.getWallUploadServer", {"group_id": group_id}, user_token)
    upload_url = server.get("upload_url")
    if not upload_url:
        raise VKError("VK did not return photo upload URL")
    boundary = "----acf-" + uuid.uuid4().hex
    filename = filename.replace('"', "")
    body = (
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"photo\"; filename=\"{filename}\"\r\n"
        f"Content-Type: {mime}\r\n\r\n"
    ).encode() + data + f"\r\n--{boundary}--\r\n".encode()
    request = urllib.request.Request(
        upload_url, data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            uploaded = json.loads(response.read().decode("utf-8"))
    except Exception as exc:
        raise VKError(f"Photo upload failed ({type(exc).__name__})") from exc
    if uploaded.get("error"):
        raise VKError("VK photo upload endpoint returned an error")
    saved = api("photos.saveWallPhoto", {
        "group_id": group_id,
        "photo": uploaded.get("photo", ""),
        "server": uploaded.get("server", ""),
        "hash": uploaded.get("hash", ""),
    }, user_token)
    if not isinstance(saved, list) or not saved or not saved[0].get("id") or not saved[0].get("owner_id"):
        raise VKError("VK did not return a saved photo identifier")
    photo = saved[0]
    return f"photo{photo['owner_id']}_{photo['id']}"


def load_json(path: Path, default):
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def parse_schedule(item: dict) -> datetime:
    raw = str(item.get("scheduled_at", "")).strip()
    if not raw:
        raise VKError("Queue item has no scheduled_at timestamp")
    try:
        scheduled = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError as exc:
        raise VKError("scheduled_at must be an ISO-8601 timestamp") from exc
    if scheduled.tzinfo is None:
        raise VKError("scheduled_at must include an explicit timezone offset")
    return scheduled.astimezone(timezone.utc)


def publish() -> int:
    queue = load_json(QUEUE, {"items": []})
    state = load_json(STATE, {"published": {}})
    items = queue.get("items", [])
    if not isinstance(items, list):
        raise VKError("vk-queue.json: items must be a list")
    if not items:
        print("NO_APPROVED_ITEMS: queue is empty; nothing published.")
        return 0
    group_token = os.environ.get("VK_GROUP_TOKEN", "")
    group_id_raw = os.environ.get("VK_GROUP_ID", "")
    if not group_token:
        print("BLOCKED: VK_GROUP_TOKEN is required; no API call made.")
        return 2
    if not group_id_raw.isdigit() or int(group_id_raw) <= 0:
        print("BLOCKED: VK_GROUP_ID must be a positive numeric community ID.")
        return 2
    group_id = int(group_id_raw)
    now = datetime.now(timezone.utc)
    published = state.setdefault("published", {})
    count = 0
    for item in items:
        item_id = str(item.get("id", "")).strip()
        if not item_id:
            raise VKError("Queue item has no stable id")
        if item_id in published:
            print(f"SKIP_DUPLICATE: {item_id}")
            continue
        if item.get("status") != "approved" or item.get("approved_by_owner") is not True:
            print(f"BLOCKED_UNAPPROVED: {item_id}; no publication.")
            continue
        if item.get("quality_gate_passed") is not True:
            print(f"BLOCKED_QUALITY_GATE: {item_id}; no publication.")
            continue
        text = str(item.get("text", "")).strip()
        if not text:
            print(f"BLOCKED_EMPTY_TEXT: {item_id}; no publication.")
            continue
        sources = item.get("sources", [])
        if not isinstance(sources, list) or not sources or any(
            not isinstance(url, str) or not url.startswith("https://") for url in sources
        ):
            print(f"BLOCKED_SOURCES: {item_id}; HTTPS sources are required.")
            continue
        try:
            scheduled_at = parse_schedule(item)
        except VKError as exc:
            print(f"BLOCKED_SCHEDULE: {item_id}; {exc}")
            continue
        if scheduled_at > now:
            print(f"NOT_DUE: {item_id} scheduled for {scheduled_at.isoformat()}")
            continue
        params = {
            "owner_id": -group_id,
            "from_group": 1,
            "message": text,
        }
        cover = str(item.get("cover", "")).strip()
        if cover:
            user_token = os.environ.get("VK_USER_TOKEN", "")
            if not user_token:
                print(f"BLOCKED_COVER_TOKEN: {item_id}; add preview manually in VK; no post created.")
                continue
            cover_path = (ROOT / cover).resolve()
            if ROOT.resolve() not in cover_path.parents:
                raise VKError("Cover path must stay inside the project directory")
            params["attachments"] = upload_cover(cover_path, group_id, user_token)
        result = api("wall.post", params, group_token)
        post_id = result.get("post_id")
        if not post_id:
            raise VKError("wall.post returned no post_id")
        verify = api("wall.getById", {"posts": f"-{group_id}_{post_id}"}, group_token)
        if not isinstance(verify, list) or not verify or int(verify[0].get("id", 0)) != int(post_id):
            raise VKError(f"Post {post_id} was created but VK read-back verification failed; inspect wall before retrying")
        published[item_id] = {
            "post_id": int(post_id),
            "url": f"https://vk.ru/wall{-group_id}_{post_id}",
            "published_at_unix": int(time.time()),
            "scheduled_at": item["scheduled_at"],
            "attachment": params.get("attachments"),
        }
        STATE.parent.mkdir(parents=True, exist_ok=True)
        STATE.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        count += 1
        print(f"PUBLISHED_VERIFIED: {item_id} {published[item_id]['url']}")
    print(f"SUMMARY: {count} newly published; {len(published)} total recorded.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(publish())
    except VKError as exc:
        print(f"BLOCKED: {exc}")
        sys.exit(1)
