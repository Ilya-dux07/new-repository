"""Fail-closed Telegram channel publisher for scheduled posts.

Required environment for a non-empty queue:
  TELEGRAM_BOT_TOKEN   - bot token (GitHub Secret), the bot must be a channel admin
  TELEGRAM_CHANNEL_ID  - @public_username or numeric channel id (-100...)
Optional:
  TELEGRAM_CHANNEL_USERNAME - public channel username without @ for post URLs

Input:  publish/telegram-queue.json
State:  publish/telegram-published-state.json

Supported item formats:
  * telegram_post - text 1-4096 chars, or 1-10 images with caption up to 1024 chars
  * telegram_poll - native Telegram poll (question 1-300 chars, 1-12 options).
    The poll description comes from the top-level item field ``text`` (0-1024 chars).

No Telegram API call is made for an item that fails a pre-flight check.
Only the Python standard library is required.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

API_BASE = "https://api.telegram.org"
ROOT = Path(__file__).resolve().parents[1]
QUEUE = ROOT / "publish" / "telegram-queue.json"
STATE = ROOT / "publish" / "telegram-published-state.json"

TELEGRAM_POST_FORMATS = {"telegram_post", "telegram_poll"}
MAX_TEXT_LENGTH = 4096
MAX_CAPTION_LENGTH = 1024
MAX_POLL_QUESTION = 300
MAX_POLL_OPTIONS = 12
MIN_POLL_OPTIONS = 1
MAX_POLL_OPTION_LENGTH = 100
MAX_POLL_DESCRIPTION = 1024
MAX_POLL_EXPLANATION = 200
MAX_POLL_EXPLANATION_LINES = 2
POLL_DURATION_MIN = 5
POLL_DURATION_MAX = 2628000
MAX_MEDIA_ITEMS = 10
MAX_PHOTO_BYTES = 10 * 1024 * 1024
MAX_IMAGE_SIDE_SUM = 10000
MAX_IMAGE_ASPECT_RATIO = 20
ALLOWED_IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp"}
ALLOWED_PARSE_MODES = {None, "HTML"}
ALLOWED_POLL_KEYS = {
    "question", "options", "type", "is_anonymous", "allows_multiple_answers",
    "allows_revoting", "shuffle_options", "members_only", "correct_option_ids",
    "explanation", "open_period", "close_date",
}
POLL_BOOL_KEYS = (
    "is_anonymous", "allows_multiple_answers", "allows_revoting",
    "shuffle_options", "members_only",
)
BOOLEAN_ITEM_FLAGS = (
    "disable_notification", "protect_content", "disable_web_page_preview",
)
TEST_ONLY_MODES = {
    "test_only", "draft_test_only", "draft", "draft_preparation", "owner_review", "test",
}
ALLOWED_METHODS = {"sendMessage", "sendPhoto", "sendMediaGroup", "sendPoll"}
BOT_TOKEN_RE = re.compile(r"^\d{5,}:[A-Za-z0-9_-]{20,}$")
CHANNEL_ID_RE = re.compile(r"^@[A-Za-z0-9_]{5,32}$")
NUMERIC_CHANNEL_RE = re.compile(r"^-100\d{6,}$")
USERNAME_RE = re.compile(r"^[A-Za-z0-9_]{5,32}$")
GENERIC_TOKEN_RE = re.compile(r"\b\d{5,}:[A-Za-z0-9_-]{20,}\b")


class TelegramError(RuntimeError):
    """Base error for a blocked or failed Telegram publication."""


class TelegramRejected(TelegramError):
    """Telegram definitively rejected the request; the message was not sent."""


class TelegramAmbiguous(TelegramError):
    """Delivery cannot be determined (network, 5xx, malformed response)."""


def telegram_length(text: str) -> int:
    """Length in UTF-16 code units, matching Telegram's character accounting."""
    return len(str(text).encode("utf-16-le")) // 2


def valid_bot_token(token: str) -> bool:
    return bool(BOT_TOKEN_RE.fullmatch(str(token or "").strip()))


def valid_channel_id(raw: str) -> bool:
    text = str(raw or "").strip()
    if CHANNEL_ID_RE.fullmatch(text):
        return True
    if NUMERIC_CHANNEL_RE.fullmatch(text) and int(text) != 0:
        return True
    return False


def valid_channel_username(raw: str) -> bool:
    return bool(USERNAME_RE.fullmatch(str(raw or "").strip().lstrip("@")))


def normalize_chat_id(raw: str):
    text = str(raw).strip()
    if text.startswith("@"):
        return text
    return int(text)


def build_post_url(channel_id: str, message_id: int, channel_username: str = "") -> str | None:
    username = str(channel_username or "").strip().lstrip("@")
    if username:
        if not USERNAME_RE.fullmatch(username):
            return None
        return f"https://t.me/{username}/{message_id}"
    channel = str(channel_id or "").strip()
    if channel.startswith("@"):
        return f"https://t.me/{channel[1:]}/{message_id}"
    if NUMERIC_CHANNEL_RE.fullmatch(channel):
        digits = str(abs(int(channel)))
        if len(digits) > 3 and digits.startswith("100"):
            return f"https://t.me/c/{digits[3:]}/{message_id}"
    return None


def load_json(path: Path, default):
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise TelegramError(f"{path.name}: cannot read valid JSON ({type(exc).__name__})") from None


def save_state(state: dict, path: Path | None = None) -> None:
    target = Path(path) if path is not None else STATE
    temp = target.with_name(target.name + ".tmp")
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        temp.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        os.replace(temp, target)
    except OSError as exc:
        try:
            temp.unlink(missing_ok=True)
        except OSError:
            pass
        raise TelegramError(f"cannot write {target.name} ({type(exc).__name__})") from None


def parse_schedule(item: dict) -> datetime:
    raw = item.get("scheduled_at")
    if not isinstance(raw, str) or not raw.strip():
        raise TelegramError("Queue item has no scheduled_at timestamp")
    try:
        scheduled = datetime.fromisoformat(raw.strip().replace("Z", "+00:00"))
    except ValueError as exc:
        raise TelegramError("scheduled_at must be an ISO-8601 timestamp") from exc
    if scheduled.tzinfo is None:
        raise TelegramError("scheduled_at must include an explicit timezone offset")
    return scheduled.astimezone(timezone.utc)


def poll_errors(poll, now: datetime | None = None) -> list[str]:
    """Validate the ``poll`` object. Description is validated from item.text."""
    if not isinstance(poll, dict):
        return ["poll must be an object"]
    errors: list[str] = []
    unknown = sorted(set(poll) - ALLOWED_POLL_KEYS)
    if unknown:
        errors.append("unsupported poll field(s): " + ", ".join(unknown))

    question = poll.get("question")
    if not isinstance(question, str) or not question.strip():
        errors.append("poll question is required")
    elif telegram_length(question.strip()) > MAX_POLL_QUESTION:
        errors.append(f"poll question is longer than {MAX_POLL_QUESTION} characters")

    options = poll.get("options")
    if not isinstance(options, list) or not (MIN_POLL_OPTIONS <= len(options) <= MAX_POLL_OPTIONS):
        errors.append(f"poll options must be a list of {MIN_POLL_OPTIONS}-{MAX_POLL_OPTIONS} items")
    else:
        for index, option in enumerate(options):
            if isinstance(option, str):
                text = option
            elif isinstance(option, dict) and set(option) == {"text"}:
                text = option.get("text")
            else:
                errors.append(f"poll option #{index + 1} must be a string or an object with text")
                continue
            if not isinstance(text, str) or not text.strip():
                errors.append(f"poll option #{index + 1} is empty")
            elif telegram_length(text.strip()) > MAX_POLL_OPTION_LENGTH:
                errors.append(
                    f"poll option #{index + 1} is longer than {MAX_POLL_OPTION_LENGTH} characters"
                )

    poll_type = str(poll.get("type") or "regular").strip().lower()
    if poll_type not in {"regular", "quiz"}:
        errors.append("poll type must be regular or quiz")

    correct = poll.get("correct_option_ids")
    if poll_type == "quiz":
        if not isinstance(correct, list) or not correct:
            errors.append("quiz poll requires correct_option_ids")
        elif not isinstance(options, list) or any(
            not isinstance(index, int) or isinstance(index, bool) or index < 0 or index >= len(options)
            for index in correct
        ):
            errors.append("quiz correct_option_ids must be valid 0-based option indexes")
        elif correct != sorted(set(correct)):
            errors.append("quiz correct_option_ids must be strictly increasing")
    elif correct is not None:
        errors.append("correct_option_ids is only supported for quiz polls")

    explanation = poll.get("explanation")
    if explanation is not None:
        if poll_type != "quiz":
            errors.append("poll explanation is only supported for quiz polls")
        if not isinstance(explanation, str):
            errors.append("poll explanation must be a string")
        else:
            explanation_text = explanation.strip()
            if telegram_length(explanation_text) > MAX_POLL_EXPLANATION:
                errors.append(f"poll explanation is longer than {MAX_POLL_EXPLANATION} characters")
            normalized = explanation_text.replace("\r\n", "\n").replace("\r", "\n")
            if normalized.count("\n") > MAX_POLL_EXPLANATION_LINES:
                errors.append(
                    f"poll explanation must contain at most {MAX_POLL_EXPLANATION_LINES} line feeds"
                )

    open_period = poll.get("open_period")
    if open_period is not None:
        if (
            not isinstance(open_period, int)
            or isinstance(open_period, bool)
            or not (POLL_DURATION_MIN <= open_period <= POLL_DURATION_MAX)
        ):
            errors.append(
                f"poll open_period must be an integer between {POLL_DURATION_MIN} "
                f"and {POLL_DURATION_MAX} seconds"
            )
    close_date = poll.get("close_date")
    if close_date is not None and open_period is not None:
        errors.append("poll open_period and close_date cannot be used together")
    if close_date is not None:
        if not isinstance(close_date, int) or isinstance(close_date, bool) or close_date <= 0:
            errors.append("poll close_date must be a positive Unix timestamp")
        else:
            now_unix = int((now or datetime.now(timezone.utc)).timestamp())
            if not (POLL_DURATION_MIN <= close_date - now_unix <= POLL_DURATION_MAX):
                errors.append(
                    f"poll close_date must be {POLL_DURATION_MIN}-{POLL_DURATION_MAX} seconds in the future"
                )

    for key in POLL_BOOL_KEYS:
        if key in poll and not isinstance(poll[key], bool):
            errors.append(f"poll {key} must be boolean")
    return errors


def _png_dimensions(data: bytes) -> tuple[int, int] | None:
    if len(data) < 24 or data[:8] != b"\x89PNG\r\n\x1a\n" or data[12:16] != b"IHDR":
        return None
    width = int.from_bytes(data[16:20], "big")
    height = int.from_bytes(data[20:24], "big")
    if width <= 0 or height <= 0:
        return None
    return width, height


def _jpeg_dimensions(data: bytes) -> tuple[int, int] | None:
    if len(data) < 4 or data[:2] != b"\xff\xd8":
        return None
    sof_markers = {
        0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7,
        0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF,
    }
    index = 2
    length = len(data)
    while index < length:
        while index < length and data[index] != 0xFF:
            index += 1
        while index < length and data[index] == 0xFF:
            index += 1
        if index >= length:
            return None
        marker = data[index]
        index += 1
        if marker in {0xD9, 0xDA}:
            return None
        if marker == 0x01 or 0xD0 <= marker <= 0xD7:
            continue
        if index + 2 > length:
            return None
        segment_length = int.from_bytes(data[index:index + 2], "big")
        if segment_length < 2 or index + segment_length > length:
            return None
        if marker in sof_markers:
            if segment_length < 7:
                return None
            height = int.from_bytes(data[index + 3:index + 5], "big")
            width = int.from_bytes(data[index + 5:index + 7], "big")
            if width <= 0 or height <= 0:
                return None
            return width, height
        index += segment_length
    return None


def _webp_dimensions(data: bytes) -> tuple[int, int] | None:
    if len(data) < 20 or data[:4] != b"RIFF" or data[8:12] != b"WEBP":
        return None
    index = 12
    length = len(data)
    while index + 8 <= length:
        chunk = data[index:index + 4]
        size = int.from_bytes(data[index + 4:index + 8], "little")
        payload = index + 8
        if payload + size > length:
            return None
        if chunk == b"VP8X" and size >= 10:
            width = 1 + int.from_bytes(data[payload + 4:payload + 7], "little")
            height = 1 + int.from_bytes(data[payload + 7:payload + 10], "little")
            if width > 0 and height > 0:
                return width, height
            return None
        if chunk == b"VP8 " and size >= 10:
            if data[payload + 3:payload + 6] != b"\x9d\x01\x2a":
                return None
            width = int.from_bytes(data[payload + 6:payload + 8], "little") & 0x3FFF
            height = int.from_bytes(data[payload + 8:payload + 10], "little") & 0x3FFF
            if width > 0 and height > 0:
                return width, height
            return None
        if chunk == b"VP8L" and size >= 5:
            if data[payload] != 0x2F:
                return None
            bits = int.from_bytes(data[payload + 1:payload + 5], "little")
            width = (bits & 0x3FFF) + 1
            height = ((bits >> 14) & 0x3FFF) + 1
            if width > 0 and height > 0:
                return width, height
            return None
        index = payload + size + (size & 1)
    return None


def image_dimensions(path: Path) -> tuple[int, int] | None:
    try:
        data = Path(path).read_bytes()
    except OSError:
        return None
    suffix = Path(path).suffix.lower()
    if suffix == ".png":
        return _png_dimensions(data)
    if suffix in {".jpg", ".jpeg"}:
        return _jpeg_dimensions(data)
    if suffix == ".webp":
        return _webp_dimensions(data)
    return None


def image_errors(images, root: Path = ROOT) -> list[str]:
    if images in (None, []):
        return []
    if not isinstance(images, list):
        return ["images must be a list of 1-10 relative paths"]
    if not (1 <= len(images) <= MAX_MEDIA_ITEMS):
        return [f"images must contain 1-{MAX_MEDIA_ITEMS} files"]
    errors: list[str] = []
    root_resolved = Path(root).resolve()
    for index, raw in enumerate(images):
        label = f"image #{index + 1}"
        if not isinstance(raw, str) or not raw.strip():
            errors.append(f"{label} must be a non-empty relative path")
            continue
        candidate = Path(raw.strip())
        label = f"image #{index + 1} ({raw.strip()})"
        if candidate.is_absolute():
            errors.append(f"{label} must be relative to the project root")
            continue
        path = (root_resolved / candidate).resolve()
        if root_resolved not in path.parents:
            errors.append(f"{label} path must stay inside the project directory")
            continue
        if path.suffix.lower() not in ALLOWED_IMAGE_SUFFIXES:
            errors.append(f"{label} must be JPG, PNG or WEBP")
            continue
        try:
            is_file = path.is_file()
            size = path.stat().st_size if is_file else 0
        except OSError:
            errors.append(f"{label} cannot be read")
            continue
        if not is_file:
            errors.append(f"{label} does not exist")
            continue
        if size <= 0:
            errors.append(f"{label} is empty")
            continue
        if size > MAX_PHOTO_BYTES:
            errors.append(f"{label} exceeds 10 MB")
            continue
        dimensions = image_dimensions(path)
        if dimensions is None:
            errors.append(f"{label} has unreadable or invalid dimensions")
            continue
        width, height = dimensions
        if width + height > MAX_IMAGE_SIDE_SUM:
            errors.append(
                f"{label} width + height exceeds {MAX_IMAGE_SIDE_SUM} pixels"
            )
        if max(width, height) > MAX_IMAGE_ASPECT_RATIO * min(width, height):
            errors.append(
                f"{label} aspect ratio exceeds {MAX_IMAGE_ASPECT_RATIO}:1"
            )
    return errors


def _normalized_images(item: dict) -> list[str]:
    images = item.get("images")
    if images in (None, []):
        return []
    if not isinstance(images, list):
        return []
    return [str(x).strip() for x in images if isinstance(x, str) and x.strip()]


def _parse_mode(item: dict) -> str | None:
    raw = item.get("parse_mode")
    if raw is None:
        return None
    text = str(raw).strip()
    if not text or text.lower() == "none":
        return None
    if text.upper() == "HTML":
        return "HTML"
    return str(raw)


def _poll_description(item: dict) -> str:
    raw = item.get("text", "")
    return raw.strip() if isinstance(raw, str) else ""


def evaluate_item(
    item, published: dict, now: datetime, root: Path = ROOT
) -> dict:
    """Mirror publisher guards for diagnostics and publishing decisions."""
    result: dict[str, Any] = {
        "id": None,
        "title": None,
        "scheduled_at": None,
        "format": None,
        "decision": "blocked",
        "reasons": [],
        "details": [],
        "post_url": None,
        "fatal": False,
        "scheduled_dt": None,
    }
    if not isinstance(item, dict):
        result["reasons"].append("QUEUE_ITEM_NOT_OBJECT")
        result["fatal"] = True
        return result

    result["title"] = item.get("title") if isinstance(item.get("title"), str) else None
    raw_id = item.get("id", "")
    item_id = str(raw_id).strip() if raw_id is not None else ""
    result["id"] = item_id or None
    result["scheduled_at"] = item.get("scheduled_at") if isinstance(item.get("scheduled_at"), str) else None
    if not item_id:
        result["reasons"].append("QUEUE_ITEM_NO_ID")
        result["fatal"] = True
        return result

    if item_id in published:
        record = published[item_id]
        if not isinstance(record, dict):
            result["decision"] = "quarantined"
            return result
        result["decision"] = "published"
        result["post_url"] = record.get("url")
        verification = str(record.get("verification") or "")
        if (
            ("message_id" in record and record.get("message_id") is None)
            or (record.get("post_id") is None and "post_id" in record)
            or verification == "pending_send"
            or verification.startswith("quarantined")
        ):
            result["decision"] = "quarantined"
        return result

    reasons: list[str] = []
    details: list[str] = []
    status = str(item.get("status") or "").strip().lower()
    publication_mode = str(item.get("publication_mode") or "").strip().lower()
    test_flag = item.get("test_only")
    if (
        (test_flag is not None and test_flag is not False)
        or status == "test_only"
        or publication_mode in TEST_ONLY_MODES
    ):
        reasons.append("BLOCKED_TEST_ONLY")
    if item.get("status") != "approved" or item.get("approved_by_owner") is not True:
        reasons.append("BLOCKED_UNAPPROVED")
    if item.get("quality_gate_passed") is not True:
        reasons.append("BLOCKED_QUALITY_GATE")

    fmt = str(item.get("format") or "telegram_post").strip().lower()
    result["format"] = fmt
    if fmt not in TELEGRAM_POST_FORMATS:
        reasons.append("BLOCKED_FORMAT")

    parse_mode = _parse_mode(item)
    if parse_mode not in ALLOWED_PARSE_MODES:
        reasons.append("BLOCKED_PARSE_MODE")

    for key in BOOLEAN_ITEM_FLAGS:
        if key in item and not isinstance(item[key], bool):
            reasons.append("BLOCKED_OPTIONS")
            details.append(f"{key} must be boolean")
            break

    text_raw = item.get("text", "")
    text_valid = isinstance(text_raw, str)
    text = text_raw.strip() if text_valid else ""
    raw_images = item.get("images")
    has_images = raw_images not in (None, [])

    if fmt == "telegram_post":
        if not text_valid:
            reasons.append("BLOCKED_TEXT_TYPE")
        elif not text:
            reasons.append("BLOCKED_EMPTY_TEXT")
        elif telegram_length(text) > MAX_TEXT_LENGTH:
            reasons.append("BLOCKED_TEXT_TOO_LONG")
        media_problems = image_errors(raw_images, root)
        if media_problems:
            reasons.append("BLOCKED_MEDIA")
            details.extend(media_problems)
        if has_images and text_valid and telegram_length(text) > MAX_CAPTION_LENGTH:
            reasons.append("BLOCKED_CAPTION_TOO_LONG")
    elif fmt == "telegram_poll":
        poll_problems = poll_errors(item.get("poll"), now)
        if poll_problems:
            reasons.append("BLOCKED_POLL")
            details.extend(poll_problems)
        if has_images:
            reasons.append("BLOCKED_MEDIA")
            details.append("telegram_poll does not support images")
        if not text_valid:
            reasons.append("BLOCKED_TEXT_TYPE")
        else:
            description = _poll_description(item)
            if description and telegram_length(description) > MAX_POLL_DESCRIPTION:
                reasons.append("BLOCKED_TEXT_TOO_LONG")

    sources = item.get("sources", [])
    if not isinstance(sources, list) or not sources or any(
        not isinstance(url, str) or not url.startswith("https://") or len(url) <= 10
        for url in sources
    ):
        reasons.append("BLOCKED_SOURCES")

    scheduled_dt = None
    try:
        scheduled_dt = parse_schedule(item)
    except TelegramError:
        reasons.append("BLOCKED_SCHEDULE")

    result["reasons"] = reasons
    result["details"] = details
    result["scheduled_dt"] = scheduled_dt
    if reasons:
        result["decision"] = "blocked"
    elif scheduled_dt is not None and scheduled_dt > now:
        result["decision"] = "not_due"
    else:
        result["decision"] = "due_ready"
    return result


def _encode_multipart(fields: dict, files: list[tuple[str, Path, str]]) -> tuple[bytes, str]:
    boundary = "----acf-tg-" + uuid.uuid4().hex
    chunks: list[bytes] = []
    for name, value in fields.items():
        chunks.append(
            f"--{boundary}\r\n"
            f"Content-Disposition: form-data; name=\"{name}\"\r\n\r\n"
            f"{value}\r\n".encode("utf-8")
        )
    for field_name, path, mime in files:
        filename = path.name.replace('"', "").replace("\r", "").replace("\n", "")
        chunks.append(
            f"--{boundary}\r\n"
            f"Content-Disposition: form-data; name=\"{field_name}\"; filename=\"{filename}\"\r\n"
            f"Content-Type: {mime}\r\n\r\n".encode("utf-8")
        )
        chunks.append(path.read_bytes())
        chunks.append(b"\r\n")
    chunks.append(f"--{boundary}--\r\n".encode("utf-8"))
    return b"".join(chunks), f"multipart/form-data; boundary={boundary}"


def _sanitize(text: str, token: str) -> str:
    value = str(text or "")
    if token:
        value = value.replace(token, "<redacted>")
    value = GENERIC_TOKEN_RE.sub("<redacted>", value)
    return value[:300]


def _telegram_error_description(payload) -> tuple[object, str]:
    if isinstance(payload, dict):
        code = payload.get("error_code", "unknown")
        description = payload.get("description", "unknown error")
        return code, str(description)[:300]
    return "unknown", "unknown error"


def api(method: str, params: dict, files: list[tuple[str, Path, str]] | None, token: str):
    """Call Telegram Bot API without ever exposing the token in errors/logs."""
    if method not in ALLOWED_METHODS:
        raise TelegramRejected(f"unsupported Telegram method: {method}")
    url = f"{API_BASE}/bot{token}/{method}"
    try:
        if files:
            fields = {}
            for key, value in params.items():
                if value is None:
                    continue
                if isinstance(value, (dict, list)):
                    fields[key] = json.dumps(value, ensure_ascii=False)
                elif isinstance(value, bool):
                    fields[key] = "true" if value else "false"
                else:
                    fields[key] = str(value)
            body, content_type = _encode_multipart(fields, files)
            request = urllib.request.Request(
                url, data=body, headers={"Content-Type": content_type}
            )
        else:
            payload = {k: v for k, v in params.items() if v is not None}
            request = urllib.request.Request(
                url,
                data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                headers={"Content-Type": "application/json; charset=utf-8"},
            )
    except (OSError, TypeError, ValueError) as exc:
        raise TelegramRejected(
            f"{method}: cannot prepare request ({type(exc).__name__}); no request sent"
        ) from None
    try:
        with urllib.request.urlopen(request, timeout=60 if files else 30) as response:
            raw = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        http_status = exc.code if isinstance(exc.code, int) else 0
        code = http_status
        description = ""
        try:
            parsed = json.loads(exc.read().decode("utf-8"))
            if isinstance(parsed, dict):
                code, description = _telegram_error_description(parsed)
        except Exception:
            pass
        finally:
            try:
                exc.close()
            except Exception:
                pass
        message = f"{method}: Telegram API {_sanitize(str(code), token)}"
        description = _sanitize(description, token)
        if description:
            message += f": {description}"
        if http_status >= 500 or (isinstance(code, int) and code >= 500):
            raise TelegramAmbiguous(message) from None
        raise TelegramRejected(message) from None
    except Exception as exc:
        raise TelegramAmbiguous(f"{method}: network/HTTP failure ({type(exc).__name__})") from None
    try:
        payload = json.loads(raw)
    except Exception:
        raise TelegramAmbiguous(f"{method}: malformed Telegram response") from None
    if not isinstance(payload, dict):
        raise TelegramAmbiguous(f"{method}: malformed Telegram response")
    if payload.get("ok") is not True:
        code, description = _telegram_error_description(payload)
        message = f"{method}: Telegram API {_sanitize(str(code), token)}"
        description = _sanitize(description, token)
        if description:
            message += f": {description}"
        if isinstance(code, int) and code >= 500:
            raise TelegramAmbiguous(message)
        raise TelegramRejected(message)
    if "result" not in payload:
        raise TelegramAmbiguous(f"{method}: malformed Telegram response")
    return payload["result"]


def _message_ids(
    result, method: str, expected_count: int | None = None
) -> tuple[int, list[int] | None]:
    if method == "sendMediaGroup":
        if not isinstance(result, list) or not result or not all(
            isinstance(entry, dict) for entry in result
        ):
            raise TelegramAmbiguous(f"{method} returned a malformed result")
        if expected_count is not None and len(result) != expected_count:
            raise TelegramAmbiguous(f"{method} returned an unexpected number of messages")
        ids = [entry.get("message_id") for entry in result]
        if any(not isinstance(value, int) or isinstance(value, bool) or value <= 0 for value in ids):
            raise TelegramAmbiguous(f"{method} returned no message_id")
        return ids[0], ids
    if isinstance(result, list):
        raise TelegramAmbiguous(f"{method} returned a malformed result")
    if isinstance(result, dict):
        message_id = result.get("message_id")
        if not isinstance(message_id, int) or isinstance(message_id, bool) or message_id <= 0:
            raise TelegramAmbiguous(f"{method} returned no message_id")
        return message_id, None
    raise TelegramAmbiguous(f"{method} returned a malformed result")


def _media_entries(item: dict, root: Path = ROOT) -> list[tuple[str, Path, str]]:
    entries: list[tuple[str, Path, str]] = []
    root_resolved = Path(root).resolve()
    for index, raw in enumerate(_normalized_images(item)):
        path = (root_resolved / raw).resolve()
        suffix = path.suffix.lower()
        mime = "image/png" if suffix == ".png" else (
            "image/webp" if suffix == ".webp" else "image/jpeg"
        )
        entries.append((f"photo{index}", path, mime))
    return entries


def _method_for_item(item: dict) -> str:
    fmt = str(item.get("format") or "telegram_post").strip().lower()
    if fmt == "telegram_poll":
        return "sendPoll"
    count = len(_normalized_images(item))
    if count == 0:
        return "sendMessage"
    return "sendPhoto" if count == 1 else "sendMediaGroup"


def send_item(
    item: dict,
    channel_id: str,
    token: str,
    root: Path = ROOT,
) -> tuple[object, str]:
    chat_id = normalize_chat_id(channel_id)
    fmt = str(item.get("format") or "telegram_post").strip().lower()
    parse_mode = _parse_mode(item)
    if parse_mode not in ALLOWED_PARSE_MODES:
        raise TelegramRejected("unsupported parse_mode; no request sent")
    common = {"chat_id": chat_id}
    if item.get("disable_notification") is True:
        common["disable_notification"] = True
    if item.get("protect_content") is True:
        common["protect_content"] = True

    if fmt == "telegram_poll":
        poll = item.get("poll") or {}
        options = []
        for option in poll.get("options", []):
            text = option.get("text") if isinstance(option, dict) else option
            options.append({"text": str(text).strip()})
        params = {
            **common,
            "question": str(poll.get("question", "")).strip(),
            "options": options,
        }
        poll_type = str(poll.get("type") or "regular").strip().lower()
        params["type"] = poll_type
        description = _poll_description(item)
        if description:
            params["description"] = description
            if parse_mode:
                params["description_parse_mode"] = parse_mode
        for key in POLL_BOOL_KEYS:
            if key in poll:
                params[key] = poll[key]
        if poll_type == "quiz":
            params["correct_option_ids"] = poll.get("correct_option_ids")
            explanation = poll.get("explanation")
            if explanation is not None and str(explanation).strip():
                params["explanation"] = str(explanation).strip()
                if parse_mode:
                    params["explanation_parse_mode"] = parse_mode
        for key in ("open_period", "close_date"):
            if key in poll and poll[key] is not None:
                params[key] = poll[key]
        result = api("sendPoll", params, None, token)
        return result, "sendPoll"

    text = str(item.get("text", "")).strip()
    media = _media_entries(item, root)
    if not media:
        params = {**common, "text": text}
        if parse_mode:
            params["parse_mode"] = parse_mode
        if item.get("disable_web_page_preview") is True:
            params["link_preview_options"] = {"is_disabled": True}
        result = api("sendMessage", params, None, token)
        return result, "sendMessage"

    if len(media) == 1:
        params = {**common, "caption": text}
        if parse_mode:
            params["parse_mode"] = parse_mode
        files = [("photo", media[0][1], media[0][2])]
        result = api("sendPhoto", params, files, token)
        return result, "sendPhoto"

    media_json = []
    for index in range(len(media)):
        entry = {"type": "photo", "media": f"attach://photo{index}"}
        if index == 0:
            entry["caption"] = text
            if parse_mode:
                entry["parse_mode"] = parse_mode
        media_json.append(entry)
    params = {**common, "media": media_json}
    files = [(f"photo{index}", path, mime) for index, (_field, path, mime) in enumerate(media)]
    result = api("sendMediaGroup", params, files, token)
    return result, "sendMediaGroup"


def publish(
    queue_path: Path | None = None,
    state_path: Path | None = None,
    root: Path | None = None,
    env: Mapping[str, str] | None = None,
    now: datetime | None = None,
) -> int:
    queue_path = Path(queue_path) if queue_path is not None else QUEUE
    state_path = Path(state_path) if state_path is not None else STATE
    root = Path(root) if root is not None else ROOT
    env = os.environ if env is None else env
    now = now or datetime.now(timezone.utc)

    queue = load_json(queue_path, {"items": []})
    state = load_json(state_path, {"published": {}})
    if not isinstance(queue, dict):
        raise TelegramError("telegram-queue.json: expected a JSON object")
    if not isinstance(state, dict):
        raise TelegramError("telegram-published-state.json: expected a JSON object")
    items = queue.get("items")
    if not isinstance(items, list):
        raise TelegramError("telegram-queue.json: items must be a list")
    if not items:
        print("NO_APPROVED_ITEMS: queue is empty; nothing published.")
        return 0

    token = str(env.get("TELEGRAM_BOT_TOKEN", "") or "").strip()
    channel_id = str(env.get("TELEGRAM_CHANNEL_ID", "") or "").strip()
    if not token:
        print("BLOCKED: TELEGRAM_BOT_TOKEN is required; no API call made.")
        return 2
    if not valid_bot_token(token):
        print("BLOCKED: TELEGRAM_BOT_TOKEN format is invalid; no API call made.")
        return 2
    if not valid_channel_id(channel_id):
        print("BLOCKED: TELEGRAM_CHANNEL_ID must be @public_channel or a numeric -100... channel id.")
        return 2
    channel_username = str(env.get("TELEGRAM_CHANNEL_USERNAME", "") or "").strip()
    if channel_username and not valid_channel_username(channel_username):
        print("BLOCKED: TELEGRAM_CHANNEL_USERNAME format is invalid; no API call made.")
        return 2

    published = state.setdefault("published", {})
    if not isinstance(published, dict):
        raise TelegramError("telegram-published-state.json: published must be an object")
    count = 0
    api_errors = 0
    for item in items:
        if not isinstance(item, dict):
            raise TelegramError("Queue item must be an object")
        item_id = str(item.get("id", "")).strip()
        if not item_id:
            raise TelegramError("Queue item has no stable id")
        evaluation = evaluate_item(item, published, now, root)
        if evaluation["decision"] == "quarantined":
            print(f"SKIP_QUARANTINED: {item_id}; do not retry automatically.")
            continue
        if evaluation["decision"] == "published":
            print(f"SKIP_DUPLICATE: {item_id}")
            continue
        if evaluation["decision"] == "not_due":
            scheduled = evaluation["scheduled_dt"]
            print(f"NOT_DUE: {item_id} scheduled for {scheduled.isoformat() if scheduled else 'unknown'}")
            continue
        if evaluation["decision"] == "blocked":
            for reason in evaluation["reasons"]:
                print(f"{reason}: {item_id}; no publication.")
            continue

        fmt = str(item.get("format") or "telegram_post").strip().lower()
        pending = {
            "message_id": None,
            "url": None,
            "submission_status": "send in flight; if left in state, do not retry automatically",
            "published_at_unix": int(time.time()),
            "scheduled_at": item.get("scheduled_at"),
            "format": fmt,
            "verification": "pending_send",
        }
        published[item_id] = pending
        save_state(state, state_path)

        method = _method_for_item(item)
        try:
            result, method = send_item(item, channel_id, token, root)
            expected_count = None
            if method == "sendMediaGroup":
                expected_count = len(_normalized_images(item))
            message_id, message_ids = _message_ids(result, method, expected_count)
        except TelegramRejected as exc:
            published.pop(item_id, None)
            save_state(state, state_path)
            print(f"BLOCKED_API: {item_id}: {exc}; no publication.")
            api_errors += 1
            continue
        except TelegramAmbiguous as exc:
            pending["submission_status"] = (
                f"{_sanitize(str(exc), token)}; do not retry automatically"
            )
            pending["verification"] = "quarantined_ambiguous"
            published[item_id] = pending
            save_state(state, state_path)
            raise TelegramAmbiguous(
                f"{item_id}: {exc}; quarantined, do not retry automatically"
            ) from None
        except Exception as exc:
            pending["submission_status"] = (
                f"{method}: unexpected error ({type(exc).__name__}); do not retry automatically"
            )
            pending["verification"] = "quarantined_ambiguous"
            published[item_id] = pending
            save_state(state, state_path)
            raise TelegramError(
                f"{item_id}: unexpected send error ({type(exc).__name__}); quarantined"
            ) from None

        record = {
            "chat_id": str(normalize_chat_id(channel_id)),
            "message_id": message_id,
            "url": build_post_url(channel_id, message_id, channel_username),
            "published_at_unix": int(time.time()),
            "scheduled_at": item.get("scheduled_at"),
            "format": fmt,
            "method": method,
            "media": _normalized_images(item),
            "verification": "telegram_api_acknowledged",
        }
        if message_ids:
            record["message_ids"] = message_ids
        published[item_id] = record
        save_state(state, state_path)
        count += 1
        url = record["url"] or f"message_id={message_id}"
        print(f"PUBLISHED_API_ACCEPTED: {item_id} {url}")
    print(f"SUMMARY: {count} newly published; {len(published)} total recorded.")
    return 1 if api_errors else 0


if __name__ == "__main__":
    try:
        sys.exit(publish())
    except TelegramError as exc:
        print(f"BLOCKED: {exc}")
        sys.exit(1)
    except Exception as exc:
        print(f"BLOCKED: unexpected error ({type(exc).__name__})")
        sys.exit(1)
