"""Editorial quality gate for Telegram materials (cards and draft items).

This gate reuses the project-wide editorial rules (6 rubrics, no video,
humanizer, publication card, HTTPS sources) and adapts them to Telegram
limits and formats: ``telegram_post`` (text or photo album) and
``telegram_poll`` (native poll with optional description in item.text).

Like ``quality_gate.evaluate_vk_material`` it validates a draft before the
technical readiness flags are set and never publishes anything. The Telegram
publisher performs its own fail-closed technical pre-flight checks.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

from .quality_gate import BLOCKED_TERMS

try:
    from .quality_gate import (
        CARD_REQUIRED_FIELDS,
        FORBIDDEN_FORMATS,
        RUBRIC_TARGETS,
        TEXT_MIN_POST,
        TITLE_CLICKBAIT_RE,
        has_video_focus,
        humanizer_violations,
        is_https_url,
    )
except ImportError:  # committed base gate may not expose the VK migration helpers yet
    RUBRIC_TARGETS = {
        "Практическое применение ИИ": {"share_percent": 30, "per_20": 6},
        "Новости и новые инструменты": {"share_percent": 20, "per_20": 4},
        "Заработок и AI-бизнес": {"share_percent": 20, "per_20": 4},
        "Обучение и инструкции": {"share_percent": 15, "per_20": 3},
        "Эксперименты и развлечения": {"share_percent": 10, "per_20": 2},
        "Безопасность и аналитика": {"share_percent": 5, "per_20": 1},
    }
    FORBIDDEN_FORMATS = {"short_video", "video", "clip", "reels", "shorts", "reel"}
    FORBIDDEN_CHARS = ("\u2014", "\u2013", "\u0451", "\u0401")
    VIDEO_FOCUS_RE = re.compile(
        r"(?i)(?:\bвидео\w*|\bклип\w*|\bрилс\w*|\breels?\b|\bshorts?\b|"
        r"\bвидеомонтаж\w*|\bвидеосценари\w*|\bозвучк\w*|\bзапис[ьи]\s+экрана)"
    )
    MARKDOWN_LINK_RE = re.compile(r"\[[^\]]+\]\([^)]+\)")
    TITLE_CLICKBAIT_RE = re.compile(
        r"(?i)(шок!|вы не поверите|срочно!!|100%\s*гарант|секрет,\s*который)"
    )
    CARD_REQUIRED_FIELDS = (
        "rubric", "audience", "problem", "goal", "format",
        "key_idea", "benefit", "cta", "sources",
    )
    TEXT_MIN_POST = 300

    def humanizer_violations(text: str, check_markdown: bool = True) -> list[str]:
        text = str(text or "")
        reasons: list[str] = []
        for ch in FORBIDDEN_CHARS:
            if ch in text:
                label = "длинное тире" if ch in "\u2014\u2013" else "буква ё/Ё"
                if f"Хуманайзер: {label}" not in reasons:
                    reasons.append(f"Хуманайзер: {label}")
        for i, line in enumerate(text.replace("\r\n", "\n").split("\n"), 1):
            if line.rstrip().strip() and line.rstrip().endswith("."):
                reasons.append(f"Хуманайзер: точка в конце строки {i}")
                break
        if check_markdown and ("**" in text or MARKDOWN_LINK_RE.search(text)):
            reasons.append("Хуманайзер/формат: markdown-разметка в VK-тексте")
        return reasons

    def is_https_url(value) -> bool:
        return isinstance(value, str) and value.startswith("https://") and len(value) > 10

    def has_video_focus(text) -> bool:
        return bool(VIDEO_FOCUS_RE.search(str(text or "")))
from .telegram_publisher import (
    ALLOWED_PARSE_MODES,
    MAX_CAPTION_LENGTH,
    MAX_POLL_DESCRIPTION,
    ROOT,
    TELEGRAM_POST_FORMATS,
    image_errors,
    poll_errors,
)

TEXT_MAX_POST = 2200
MAX_CAROUSEL_SLIDES = 3
GATE_BAD_STATUSES = {"approved", "published", "ready_for_publish", "scheduled"}
NESTED_CARD_KEY = "publication_card"


def _merged_card(item: dict) -> dict:
    nested = item.get(NESTED_CARD_KEY) if isinstance(item.get(NESTED_CARD_KEY), dict) else {}
    merged = {**item, **nested}
    if "carousel_slides" not in merged and "cover" in item and isinstance(item["cover"], dict):
        merged["carousel_slides"] = item["cover"].get("carousel_slides")
    return merged


def _humanizer(text: str) -> list[str]:
    return [
        reason.replace("VK-тексте", "Telegram-тексте")
        for reason in humanizer_violations(text)
    ]


def _parse_mode(merged: dict) -> str | None:
    raw = merged.get("parse_mode")
    if raw is None:
        return None
    text = str(raw).strip()
    if not text or text.lower() == "none":
        return None
    if text.upper() == "HTML":
        return "HTML"
    return str(raw)


def _poll_texts(poll: Any) -> list[str]:
    if not isinstance(poll, dict):
        return []
    texts: list[str] = []
    question = poll.get("question")
    if isinstance(question, str):
        texts.append(question)
    options = poll.get("options")
    if isinstance(options, list):
        for option in options:
            if isinstance(option, str):
                texts.append(option)
            elif isinstance(option, dict) and isinstance(option.get("text"), str):
                texts.append(option["text"])
    explanation = poll.get("explanation")
    if isinstance(explanation, str):
        texts.append(explanation)
    return texts


def validate_telegram_card(card: dict, check_text: bool = True, root: Path = ROOT) -> list[str]:
    reasons: list[str] = []
    merged = _merged_card(card) if isinstance(card, dict) else {}
    if not isinstance(card, dict):
        return ["Карточка публикации должна быть JSON-объектом"]

    for field in CARD_REQUIRED_FIELDS:
        value = merged.get(field)
        if value is None or (isinstance(value, (str, list)) and not value):
            reasons.append(f"Карточка публикации: не заполнено поле {field}")

    fmt = str(merged.get("format") or "").strip().lower()
    if fmt in FORBIDDEN_FORMATS or "video" in fmt:
        reasons.append("Запрещённый формат: видео/клипы исключены из стратегии")
    elif fmt not in TELEGRAM_POST_FORMATS:
        reasons.append(f"Недопустимый формат для Telegram: {fmt or 'пусто'}")
    if merged.get("video_allowed") is True or merged.get("video_required") is True:
        reasons.append("Видео запрещено настройками карточки")

    rubric = merged.get("rubric")
    if rubric not in RUBRIC_TARGETS:
        reasons.append(f"Неизвестная рубрика: {rubric!r}")

    sources = merged.get("sources")
    if not isinstance(sources, list):
        sources = [sources] if sources else []
    if not sources or not all(is_https_url(source) for source in sources):
        reasons.append("Нужен непустой список HTTPS-источников в карточке")

    if fmt in TELEGRAM_POST_FORMATS:
        cover = merged.get("cover_required")
        slides = merged.get("carousel_slides")
        if cover is None and slides is None:
            reasons.append("Карточка публикации: не указано, нужна ли обложка/карусель")
        if cover is not None and not isinstance(cover, bool):
            reasons.append("cover_required должен быть true или false")
        if slides is not None:
            if not isinstance(slides, int) or isinstance(slides, bool) or slides < 1:
                reasons.append(f"Число слайдов обложки/карусели должно быть 1-{MAX_CAROUSEL_SLIDES}")
            elif slides > MAX_CAROUSEL_SLIDES:
                reasons.append(
                    f"Карусель Telegram в проекте не может быть больше {MAX_CAROUSEL_SLIDES} слайдов"
                )
            elif slides > 1 and merged.get("cover_required") is False:
                reasons.append("Для карусели из 2-3 слайдов обложка обязательна")
        if fmt == "telegram_poll" and (
            merged.get("cover_required") is True or (isinstance(slides, int) and slides > 0)
        ):
            reasons.append("Нативный опрос Telegram не поддерживает изображения")

    title = str(merged.get("title") or "")
    if title:
        if len(title) > 120:
            reasons.append("Заголовок длиннее 120 символов")
        if TITLE_CLICKBAIT_RE.search(title):
            reasons.append("Заголовок содержит кликбейт")
        if has_video_focus(title):
            reasons.append("Тематика видео/клипов запрещена")

    parse_mode = _parse_mode(merged)
    if parse_mode not in ALLOWED_PARSE_MODES:
        reasons.append("parse_mode Telegram: поддерживается только HTML или отсутствие разметки")

    text = str(merged.get("text") or "")
    images = merged.get("images")
    has_images = isinstance(images, list) and len(images) > 0
    if isinstance(images, list) and len(images) > MAX_CAROUSEL_SLIDES:
        reasons.append(
            f"В проекте Telegram-карусель до {MAX_CAROUSEL_SLIDES} изображений (в API доступно 10)"
        )

    if check_text and fmt in TELEGRAM_POST_FORMATS:
        if not text.strip():
            reasons.append("Пустой текст публикации")
        elif fmt == "telegram_post":
            if len(text.strip()) < TEXT_MIN_POST:
                reasons.append(f"Текст поста короче {TEXT_MIN_POST} символов")
            max_length = MAX_CAPTION_LENGTH if has_images else TEXT_MAX_POST
            if len(text.strip()) > max_length:
                if has_images:
                    reasons.append(
                        f"Подпись к изображению Telegram длиннее {MAX_CAPTION_LENGTH} символов"
                    )
                else:
                    reasons.append(
                        f"Текст поста длиннее {TEXT_MAX_POST} символов (технический лимит Telegram 4096)"
                    )
        elif fmt == "telegram_poll":
            if len(text.strip()) < TEXT_MIN_POST:
                reasons.append(f"Описание опроса короче {TEXT_MIN_POST} символов")
            elif len(text.strip()) > MAX_POLL_DESCRIPTION:
                reasons.append(
                    f"Описание опроса Telegram длиннее {MAX_POLL_DESCRIPTION} символов"
                )
            poll_problems = poll_errors(merged.get("poll"))
            reasons.extend(f"Опрос: {problem}" for problem in poll_problems)
        if has_video_focus(text):
            reasons.append("Текст посвящён видео/клипам: формат исключён")

    if fmt == "telegram_poll" and isinstance(images, list) and images:
        reasons.append("Нативный опрос Telegram не поддерживает изображения")

    if text:
        reasons.extend(_humanizer(text))

    if fmt == "telegram_poll":
        poll = merged.get("poll")
        for poll_text in _poll_texts(poll):
            reasons.extend(_humanizer(poll_text))
            if has_video_focus(poll_text):
                reasons.append("Текст опроса посвящён видео/клипам: формат исключён")

    if fmt == "telegram_post" and has_images:
        reasons.extend(f"Изображение: {problem}" for problem in image_errors(images, root))

    all_text = [title, text, *_poll_texts(merged.get("poll"))]
    lowered = "\n".join(all_text).lower()
    if any(term in lowered for term in BLOCKED_TERMS):
        reasons.append("Обнаружена запрещённая тематика")

    if card.get("approved_by_owner") is True or merged.get("approved_by_owner") is True:
        reasons.append(
            "approved_by_owner должен быть false на этапе gate: техническая отметка готовности ставится после проверок"
        )
    status = str(card.get("status") or "").strip().lower()
    if status in GATE_BAD_STATUSES:
        reasons.append(f"Недопустимый статус до прохождения gate: {status}")
    if str(card.get("publication_mode") or "").strip().lower() in {"production", "published"}:
        reasons.append("publication_mode production допустим только после прохождения gate")

    return list(dict.fromkeys(reasons))


def evaluate_telegram_material(item, check_text: bool = True, root: Path = ROOT) -> dict[str, Any]:
    if isinstance(item, (str, Path)):
        path = Path(item)
        item = json.loads(path.read_text(encoding="utf-8"))
        item_id = path.stem
    elif isinstance(item, dict):
        item_id = str(item.get("id") or "material")
    else:
        item_id = "material"
    reasons = validate_telegram_card(item, check_text=check_text, root=root)
    return {
        "id": item_id,
        "eligible": not reasons,
        "eligible_for_owner_review": not reasons,
        "status": "ready_for_owner_review" if not reasons else "blocked",
        "publication_allowed": False,
        "reasons": reasons,
    }


def evaluate_telegram_plan(plan, check_text: bool = True, root: Path = ROOT) -> dict[str, Any]:
    """Validate a Telegram test/draft plan with a list of items."""
    if isinstance(plan, (str, Path)):
        path = Path(plan)
        plan = json.loads(path.read_text(encoding="utf-8"))
        plan_id = path.stem
    elif isinstance(plan, dict):
        plan_id = str(plan.get("id") or "telegram-plan")
    else:
        plan_id = "telegram-plan"

    reasons: list[str] = []
    item_results: list[dict[str, Any]] = []
    if not isinstance(plan, dict):
        return {
            "id": plan_id,
            "items": [],
            "eligible": False,
            "eligible_for_owner_review": False,
            "status": "blocked",
            "publication_allowed": False,
            "reasons": ["План должен быть JSON-объектом"],
        }

    if plan.get("auto_publish") is True or plan.get("publication_allowed") is True:
        reasons.append(
            "Автопубликация тестового плана запрещена: сначала владелец должен перевести план в рабочий"
        )
    if plan.get("test_only") is True and str(plan.get("status") or "").strip().lower() in {
        "approved", "published", "scheduled",
    }:
        reasons.append("Тестовый план не может иметь статус approved/published/scheduled")

    items = plan.get("items")
    if not isinstance(items, list) or not items:
        reasons.append("План должен содержать непустой массив items")
        items = []

    seen_ids: set[str] = set()
    for index, item in enumerate(items):
        result = evaluate_telegram_material(item, check_text=check_text, root=root)
        result["index"] = index
        item_id = result.get("id") or f"#{index}"
        if item_id in seen_ids:
            result["eligible"] = False
            result["eligible_for_owner_review"] = False
            result["status"] = "blocked"
            result["reasons"].append(f"Дублирующийся id в плане: {item_id}")
        seen_ids.add(item_id)
        item_results.append(result)
        for reason in result["reasons"]:
            reasons.append(f"{item_id}: {reason}")

    eligible = not reasons and all(result["eligible"] for result in item_results)
    return {
        "id": plan_id,
        "items": item_results,
        "eligible": eligible,
        "eligible_for_owner_review": eligible,
        "status": "ready_for_owner_review" if eligible else "blocked",
        "publication_allowed": False,
        "reasons": list(dict.fromkeys(reasons)),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Редакторский gate Telegram-карточек и планов (без публикации и без сети)."
    )
    parser.add_argument("path", help="JSON-карточка, план или каталог с JSON-файлами")
    parser.add_argument("--root", default=str(ROOT), help="Корень проекта для относительных путей изображений")
    parser.add_argument("--json", action="store_true", help="Вывести отчёт в JSON")
    args = parser.parse_args(argv)
    target = Path(args.path)
    root = Path(args.root)
    if not target.exists():
        print(f"CONTENT_GATE_ERROR: путь не найден: {target}", file=sys.stderr)
        return 2
    files = sorted(target.glob("*.json")) if target.is_dir() else [target]
    if not files:
        print(f"CONTENT_GATE_ERROR: в каталоге нет JSON-файлов: {target}", file=sys.stderr)
        return 2
    results = []
    for path in files:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            print(
                f"CONTENT_GATE_ERROR: {path}: {type(exc).__name__}",
                file=sys.stderr,
            )
            return 2
        if isinstance(data, dict) and isinstance(data.get("items"), list):
            result = evaluate_telegram_plan(data, root=root)
            kind = "plan"
        else:
            result = evaluate_telegram_material(data, root=root)
            kind = "material"
        results.append({"path": str(path), "kind": kind, "result": result})

    all_eligible = all(entry["result"]["eligible"] for entry in results)
    if args.json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
    else:
        for entry in results:
            result = entry["result"]
            status = "OK" if result["eligible"] else "BLOCKED"
            print(f"[{status}] {entry['path']} ({entry['kind']}): {result['id']} — {result['status']}")
            for reason in result["reasons"]:
                print(f"  - {reason}")
            for item in result.get("items", []):
                item_status = "OK" if item["eligible"] else "BLOCKED"
                print(f"  [{item_status}] {item['id']}: {', '.join(item['reasons']) or 'ok'}")
    return 0 if all_eligible else 1


if __name__ == "__main__":
    raise SystemExit(main())
