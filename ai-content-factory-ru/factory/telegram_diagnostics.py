"""Read-only diagnostics for Telegram Publisher.

This module never calls the Telegram API and never prints secret values.
It mirrors the publisher's pre-flight checks so an owner or coding agent can
inspect the queue and publication state locally before touching production.

Usage:
    python -m factory.telegram_diagnostics
    python -m factory.telegram_diagnostics --json
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

from .telegram_publisher import (
    QUEUE,
    ROOT,
    STATE,
    TelegramError,
    evaluate_item,
    parse_schedule,
    valid_bot_token,
    valid_channel_id,
    valid_channel_username,
)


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


def _public_item(index: int, evaluated: dict[str, Any]) -> dict[str, Any]:
    result = {key: value for key, value in evaluated.items() if key != "scheduled_dt"}
    result["index"] = index
    return result


def inspect(
    queue_path: Path = QUEUE,
    state_path: Path = STATE,
    now: datetime | None = None,
    env: Mapping[str, str] | None = None,
    root: Path | None = None,
) -> dict[str, Any]:
    """Build a diagnostic report without network calls or secret output."""
    now = now or datetime.now(timezone.utc)
    env = os.environ if env is None else env
    root = ROOT if root is None else Path(root)
    items = _load_queue(queue_path)
    published = _load_state(state_path)

    evaluated = [
        _public_item(index, evaluate_item(item, published, now, root))
        for index, item in enumerate(items)
    ]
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
    for item, evaluated_item in zip(items, evaluated):
        if not isinstance(item, dict):
            continue
        item_id = str(item.get("id", "")).strip()
        if not item_id or item_id in published:
            continue
        if evaluated_item["decision"] not in {"due_ready", "not_due"}:
            continue
        try:
            scheduled = parse_schedule(item)
        except TelegramError:
            continue
        next_candidates.append((scheduled, item_id))
    next_scheduled = None
    if next_candidates:
        nearest, item_id = min(next_candidates, key=lambda pair: pair[0])
        next_scheduled = {"id": item_id, "scheduled_at": nearest.isoformat()}

    token = str(env.get("TELEGRAM_BOT_TOKEN", "") or "").strip()
    channel_id = str(env.get("TELEGRAM_CHANNEL_ID", "") or "").strip()
    channel_username = str(env.get("TELEGRAM_CHANNEL_USERNAME", "") or "").strip()
    return {
        "generated_at": now.isoformat(),
        "queue_path": str(queue_path),
        "state_path": str(state_path),
        "credentials": {
            "telegram_bot_token_present": bool(token),
            "telegram_bot_token_valid": valid_bot_token(token),
            "telegram_channel_id_valid": valid_channel_id(channel_id),
            "telegram_channel_username_present": bool(channel_username),
            "telegram_channel_username_valid": (
                valid_channel_username(channel_username) if channel_username else True
            ),
        },
        "next_scheduled": next_scheduled,
        "summary": summary,
        "items": evaluated,
    }


def format_report(report: dict[str, Any]) -> str:
    credentials = report["credentials"]
    summary = report["summary"]
    token_state = (
        "присутствует, формат корректен"
        if credentials["telegram_bot_token_valid"]
        else ("присутствует, формат некорректен" if credentials["telegram_bot_token_present"] else "отсутствует")
    )
    username_state = ""
    if credentials["telegram_channel_username_present"]:
        username_state = (
            ", TELEGRAM_CHANNEL_USERNAME корректен"
            if credentials["telegram_channel_username_valid"]
            else ", TELEGRAM_CHANNEL_USERNAME некорректен"
        )
    lines = [
        "Telegram Publisher diagnostics (read-only, Telegram API не вызывается)",
        f"Очередь: {report['queue_path']} — материалов: {summary['total_items']}",
        f"Состояние: {report['state_path']} — записей: {summary['state_total']}",
        "Окружение (значения не выводятся): "
        f"TELEGRAM_BOT_TOKEN {token_state}, "
        f"TELEGRAM_CHANNEL_ID {'корректен' if credentials['telegram_channel_id_valid'] else 'отсутствует/некорректен'}"
        f"{username_state}",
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
        fmt = item.get("format") or "—"
        reasons = ", ".join(item["reasons"]) if item["reasons"] else ""
        if decision in {"published", "quarantined"}:
            details = item["post_url"] or "message_id отсутствует"
        else:
            details = reasons
        lines.append(f"[{labels.get(decision, decision)}] {ident}{title}")
        line = f"    scheduled_at: {scheduled}; format: {fmt}"
        if details:
            line += f"; {details}"
        if decision == "blocked" and item.get("details"):
            line += f" ({'; '.join(item['details'])})"
        lines.append(line)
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
    if summary["total_items"] and not credentials["telegram_bot_token_present"]:
        lines.append(
            "Примечание: локально TELEGRAM_BOT_TOKEN обычно отсутствует — это нормально. "
            "В GitHub Actions секрет обязателен только для непустой очереди; бот должен быть администратором канала."
        )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Read-only диагностика Telegram Publisher (без вызовов Telegram API)."
    )
    parser.add_argument("--queue", default=str(QUEUE), help="Путь к telegram-queue.json")
    parser.add_argument("--state", default=str(STATE), help="Путь к telegram-published-state.json")
    parser.add_argument("--root", default=str(ROOT), help="Корень проекта для относительных путей изображений")
    parser.add_argument("--json", action="store_true", help="Вывести отчёт в JSON")
    args = parser.parse_args(argv)
    try:
        report = inspect(
            Path(args.queue),
            Path(args.state),
            root=Path(args.root),
        )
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
