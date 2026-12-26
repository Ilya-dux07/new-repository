"""Publish only release-approved editorial packs to the official Dzen Telegram relay.

The Dzen Sync Bot (@zen_sync_bot) mirrors posts from a linked public Telegram
channel into the owner's Dzen channel. This module talks only to Telegram's
official Bot API; it never calls private Dzen endpoints.
"""
from __future__ import annotations

import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKS = ROOT / "docs" / "editorial-packs"
STATE_PATH = ROOT / "publish" / "dzen-telegram-state.json"
MAX_TEXT = 3900


def _section(markdown: str, heading: str) -> str:
    lines = markdown.splitlines()
    start = next((i for i, line in enumerate(lines)
                  if line.startswith("#") and heading.casefold() in line.casefold()), None)
    if start is None:
        return ""
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("#")), len(lines))
    return "\n".join(lines[start + 1:end]).strip()


def _status(markdown: str, prefix: str) -> str:
    line = next((x for x in markdown.splitlines() if x.startswith(prefix)), "")
    match = re.search(r"`([^\`]+)`", line)
    return match.group(1).strip().lower() if match else ""


def approved_candidates() -> list[dict]:
    items = []
    for path in sorted(PACKS.glob("*.md")):
        if path.name.lower() == "readme.md":
            continue
        content = path.read_text(encoding="utf-8")
        if _status(content, "- Статус:") != "approved":
            continue
        if _status(content, "**Финальный статус:**") != "approved":
            continue
        checks = re.findall(r"^\s*-\s*\[([ xX])\]", content, re.MULTILINE)
        if not checks or any(x.lower() != "x" for x in checks):
            continue
        post = _section(content, "Короткий пост")
        title = re.search(r"^#\s+(.+)$", content, re.MULTILINE)
        if not post or not title:
            continue
        text = title.group(1).strip() + "\n\n" + post
        if len(text) > MAX_TEXT:
            continue
        if re.search(r"(?:TODO|FIXME|example\.invalid|\[вставить|не проверено)", text, re.I):
            continue
        items.append({"id": path.stem, "title": title.group(1).strip(), "text": text})
    return items


def _api(method: str, token: str, fields: dict, photo: Path | None = None) -> dict:
    url = f"https://api.telegram.org/bot{token}/{method}"
    if photo is None:
        data = urllib.parse.urlencode(fields).encode()
        request = urllib.request.Request(url, data=data)
    else:
        boundary = "----TechnobytBoundary7MA4YWxkTrZu0gW"
        chunks = []
        for key, value in fields.items():
            chunks.extend([
                f"--{boundary}\r\n".encode(),
                f'Content-Disposition: form-data; name="{key}"\r\n\r\n'.encode(),
                str(value).encode("utf-8") + b"\r\n",
            ])
        chunks.extend([
            f"--{boundary}\r\n".encode(),
            f'Content-Disposition: form-data; name="photo"; filename="{photo.stem}.png"\r\n'.encode(),
            b"Content-Type: image/jpeg\r\n\r\n",
            __import__("cairosvg").svg2png(bytestring=photo.read_bytes(), output_width=1200, output_height=675),
            b"\r\n",
            f"--{boundary}--\r\n".encode(),
        ])
        request = urllib.request.Request(
            url, data=b"".join(chunks),
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        )
    try:
        with urllib.request.urlopen(request, timeout=45) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"Telegram HTTP {exc.code}") from None
    except Exception as exc:
        raise RuntimeError(f"Telegram request failed: {type(exc).__name__}") from None
    if not payload.get("ok"):
        description = str(payload.get("description", "unknown error"))[:240]
        raise RuntimeError(f"Telegram API rejected the post: {description}")
    return payload["result"]


def publish_one() -> int:
    candidates = approved_candidates()
    state = json.loads(STATE_PATH.read_text(encoding="utf-8")) if STATE_PATH.exists() else {"published": {}}
    already = state.setdefault("published", {})
    candidate = next((x for x in candidates if x["id"] not in already), None)
    if candidate is None:
        print("NO_APPROVED_UNPUBLISHED_MATERIAL")
        return 0

    token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
    channel = os.environ.get("TELEGRAM_CHANNEL_ID", "")
    if not token or not channel:
        raise RuntimeError("Missing TELEGRAM_BOT_TOKEN or TELEGRAM_CHANNEL_ID GitHub secret/variable.")

    # The Dzen sync bot converts image+text Telegram posts into Dzen articles.
    cover_map = {
        "a02-notification-hygiene": ROOT / "docs" / "channel-launch" / "assets" / "cover-notifications.svg",
        "a04-phone-storage": ROOT / "docs" / "channel-launch" / "assets" / "cover-phone-storage.svg",
        "a03-fake-login-pages": ROOT / "docs" / "channel-launch" / "assets" / "cover-phishing-link.svg",
    }
    cover = cover_map.get(candidate["id"])
    if cover and cover.exists():
        result = _api("sendPhoto", token, {
            "chat_id": channel, "caption": candidate["text"], "parse_mode": "",
        }, cover)
    else:
        result = _api("sendMessage", token, {
            "chat_id": channel, "text": candidate["text"], "disable_web_page_preview": "true",
        })
    message_id = result.get("message_id")
    if not message_id:
        raise RuntimeError("Telegram returned no message_id; delivery is unconfirmed.")
    already[candidate["id"]] = {
        "telegram_message_id": message_id,
        "published_at": result.get("date"),
        "title": candidate["title"],
    }
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    STATE_PATH.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"PUBLISHED_TO_TELEGRAM id={candidate['id']} message_id={message_id}")
    print("DZEN_DELIVERY_PENDING: confirm the mirrored post in Dzen Studio before marking published.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(publish_one())
    except Exception as exc:
        print(f"BLOCKED: {exc}", file=sys.stderr)
        sys.exit(1)
