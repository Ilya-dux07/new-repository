"""Read-only diagnostics for VK Publisher.

This module never calls the VK API and never prints secret values.
It mirrors the publisher's pre-flight checks so an owner or coding agent can
inspect the queue and publication state locally before touching production.

Usage:
    python -m factory.vk_diagnostics
    python -m factory.vk_diagnostics --json
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Mapping

from .vk_publisher import VKError, parse_schedule

ROOT = Path(__file__).resolve().parents[1]
QUEUE = ROOT / "publish" / "vk-queue.json"
STATE = ROOT / "publish" / "vk-published-state.json"
MSK = timezone(timedelta(hours=3))


class DiagnosticsError(RuntimeError):
    """Input file is unreadable or structurally invalid."""


def _load_queue(path: Path) -> list[Any]:
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise DiagnosticsError(f"Не удалось прочитать {path}: {type(exc).__name__}") from None
    if not isinstance(data, dict) or not isinstance(data.get("items"), list):
        raise DiagnosticsError(f"{path}: ожидается объект с массивом items")
    return data["items"]


def _load_state(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise DiagnosticsError(f"Не удалось прочитать {path}: {type(exc).__name__}") from None
    if not isinstance(data, dict):
        raise DiagnosticsError(f"{path}: ожидается JSON-объект")
    published = data.get("published", {})
    if not isinstance(published, dict):
        raise DiagnosticsError(f"{path}: поле published должно быть объектом")
    return published


def _valid_group_id(raw: str) -> bool:
    # Mirrors vk_publisher.publish(): no strip(), digit string, positive value.
    text = str(raw)
    return text.isdigit() and int(text) > 0


def _evaluate_item(
    index: int,
    item: Any,
    published: dict[str, Any],
    now: datetime,
) -> dict[str, Any]:
    result: dict[str, Any] = {
        "index": index,
        "id": None,
        "title": None,
        "scheduled_at": None,
        "decision": "blocked",
        "reasons": [],
        "post_url": None,
        "fatal": False,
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
        # The publisher raises VKError here and aborts the run for this queue.
        result["reasons"].append("QUEUE_ITEM_NO_ID")
        result["fatal"] = True
        return result

    if item_id in published:
        record = published[item_id]
        result["decision"] = "published"
        if isinstance(record, dict):
            result["post_url"] = record.get("url")
            if record.get("post_id") is None:
                result["decision"] = "quarantined"
        return result

    reasons: list[str] = []
    if item.get("status") != "approved" or item.get("approved_by_owner") is not True:
        reasons.append("BLOCKED_UNAPPROVED")
    if item.get("quality_gate_passed") is not True:
        reasons.append("BLOCKED_QUALITY_GATE")
    text = str(item.get("text", "")).strip()
    if not text:
        reasons.append("BLOCKED_EMPTY_TEXT")
    sources = item.get("sources", [])
    if not isinstance(sources, list) or not sources or any(
        not isinstance(url, str) or not url.startswith("https://") for url in sources
    ):
        reasons.append("BLOCKED_SOURCES")

    scheduled_at = None
    try:
        scheduled_at = parse_schedule(item)
    except VKError:
        reasons.append("BLOCKED_SCHEDULE")

    if str(item.get("cover", "")).strip():
        # The production workflow passes only VK_GROUP_TOKEN and VK_GROUP_ID.
        reasons.append("BLOCKED_COVER_TOKEN")

    result["reasons"] = reasons
    if reasons:
        result["decision"] = "blocked"
    elif scheduled_at is not None and scheduled_at > now:
        result["decision"] = "not_due"
    else:
        result["decision"] = "due_ready"
    return result


def inspect(
    queue_path: Path = QUEUE,
    state_path: Path = STATE,
    now: datetime | None = None,
    env: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """Build a diagnostic report without network calls or secret output."""
    now = now or datetime.now(timezone.utc)
    env = os.environ if env is None else env
    items = _load_queue(queue_path)
    published = _load_state(state_path)

    evaluated = [_evaluate_item(i, item, published, now) for i, item in enumerate(items)]
    summary = {
        "total_items": len(items),
        "state_total": len(published),
        "published_in_queue": sum(1 for x in evaluated if x["decision"] == "published"),
        "quarantined_in_queue": sum(1 for x in evaluated if x["decision"] == "quarantined"),
        "due_ready": sum(1 for x in evaluated if x["decision"] == "due_ready"),
        "not_due": sum(1 for x in evaluated if x["decision"] == "not_due"),
        "blocked": sum(1 for x in evaluated if x["decision"] == "blocked"),
        "fatal": sum(1 for x in evaluated if x["fatal"]),
    }

    next_candidates: list[tuple[datetime, str]] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        item_id = str(item.get("id", "")).strip()
        if not item_id or item_id in published:
            continue
        try:
            scheduled = parse_schedule(item)
        except VKError:
            continue
        next_candidates.append((scheduled, item_id))
    next_scheduled = None
    if next_candidates:
        nearest, item_id = min(next_candidates, key=lambda pair: pair[0])
        next_scheduled = {"id": item_id, "scheduled_at": nearest.isoformat()}

    return {
        "generated_at": now.isoformat(),
        "queue_path": str(queue_path),
        "state_path": str(state_path),
        "credentials": {
            "vk_group_token_present": bool(str(env.get("VK_GROUP_TOKEN", ""))),
            "vk_group_id_valid": _valid_group_id(str(env.get("VK_GROUP_ID", ""))),
        },
        "next_scheduled": next_scheduled,
        "summary": summary,
        "items": evaluated,
    }


def format_report(report: dict[str, Any]) -> str:
    credentials = report["credentials"]
    summary = report["summary"]
    lines = [
        "VK Publisher diagnostics (read-only, VK API не вызывается)",
        f"Очередь: {report['queue_path']} — материалов: {summary['total_items']}",
        f"Состояние: {report['state_path']} — записей: {summary['state_total']}",
        "Окружение (значения не выводятся): "
        f"VK_GROUP_TOKEN {'присутствует' if credentials['vk_group_token_present'] else 'отсутствует'}, "
        f"VK_GROUP_ID {'корректен' if credentials['vk_group_id_valid'] else 'отсутствует/некорректен'}",
        "",
    ]
    labels = {
        "due_ready": "ГОТОВ К ПУБЛИКАЦИИ",
        "not_due": "НЕ НАСТУПИЛ СРОК",
        "blocked": "ЗАБЛОКИРОВАН",
        "published": "ОПУБЛИКОВАН",
        "quarantined": "КАРАНТИН (не повторять)",
    }
    for item in report["items"]:
        ident = item["id"] or f"#{item['index']}"
        title = f" — {item['title']}" if item["title"] else ""
        decision = item["decision"]
        scheduled = item["scheduled_at"] or "—"
        details = ", ".join(item["reasons"]) if item["reasons"] else ""
        if decision in {"published", "quarantined"}:
            details = item["post_url"] or "post_id отсутствует"
        lines.append(f"[{labels.get(decision, decision)}] {ident}{title}")
        lines.append(f"    scheduled_at: {scheduled}" + (f"; {details}" if details else ""))
    if not report["items"]:
        lines.append("Очередь пуста.")
    lines.append("")
    lines.append(
        "Итого: "
        f"готовы={summary['due_ready']}, ждут срока={summary['not_due']}, "
        f"заблокированы={summary['blocked']}, опубликованы={summary['published_in_queue']}, "
        f"карантин={summary['quarantined_in_queue']}, ошибок структуры={summary['fatal']}."
    )
    next_scheduled = report.get("next_scheduled")
    if next_scheduled:
        lines.append(
            f"Ближайший неопубликованный слот: {next_scheduled['scheduled_at']} ({next_scheduled['id']})"
        )
    if summary["total_items"] and not credentials["vk_group_token_present"]:
        lines.append(
            "Примечание: локально VK_GROUP_TOKEN обычно отсутствует — это нормально. "
            "В GitHub Actions секрет обязателен только для непустой очереди."
        )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Read-only диагностика VK Publisher (без вызовов VK API)."
    )
    parser.add_argument("--queue", default=str(QUEUE), help="Путь к vk-queue.json")
    parser.add_argument("--state", default=str(STATE), help="Путь к vk-published-state.json")
    parser.add_argument("--json", action="store_true", help="Вывести отчёт в JSON")
    args = parser.parse_args(argv)
    try:
        report = inspect(Path(args.queue), Path(args.state))
    except DiagnosticsError as exc:
        print(f"DIAGNOSTICS_ERROR: {exc}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(format_report(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
