"""Deterministic, fail-closed editorial release gate.

The owner's blanket authorization permits automatic release only after every
mechanical gate passes. This validator does not claim to independently verify
external sources; source accuracy and device-specific checks remain explicit
requirements in each editorial pack.
"""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
PACKS = ROOT / "docs" / "editorial-packs"
BLOCKED_TERMS = (
    "политическая агитация", "военная пропаганда", "оправдание терроризма",
    "призыв к насилию", "разжигание ненависти",
)


def _status(content, prefix):
    line = next((x for x in content.splitlines() if x.startswith(prefix)), "")
    match = re.search(r"`([a-z_]+)`", line)
    return match.group(1).lower() if match else ""


def _section(content, heading):
    lines = content.splitlines()
    start = next((i for i, line in enumerate(lines)
                  if line.startswith("#") and heading.lower() in line.lower()), None)
    if start is None:
        return ""
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("#")), len(lines))
    return "\n".join(lines[start + 1:end]).strip()


def evaluate_pack(path):
    content = path.read_text(encoding="utf-8")
    reasons = []
    status = _status(content, "- Статус:")
    final_status = _status(content, "**Финальный статус:**")
    article = _section(content, "Статья")
    sources_section = _section(content, "Источники")
    checklist = re.findall(r"^\s*-\s*\[([ xX])\]", content, re.MULTILINE)
    rows = [line for line in content.splitlines()
            if line.startswith("|") and not line.startswith("|---") and "Утверждение" not in line]
    confirmed = [line for line in rows if "Подтверждено" in line]
    limited = [line for line in rows if "Отклонено" in line or "Не подтверждено" in line]
    urls = re.findall(r"https://[^\s)]+", sources_section)
    title = re.search(r"^#\s+(.+)$", content, re.MULTILINE)

    if status not in {"ready_for_editor_review", "approved"}:
        reasons.append("Статус материала не допускает автоматический выпуск.")
    if final_status not in {"ready_for_editor_review", "approved"}:
        reasons.append("Финальный статус не допускает автоматический выпуск.")
    if not title:
        reasons.append("Нет заголовка.")
    if len(article) < 300:
        reasons.append("Статья короче 300 символов.")
    if not urls:
        reasons.append("Нет HTTPS-источников в разделе «Источники».")
    if len(confirmed) < 2:
        reasons.append("В реестре меньше двух подтверждённых утверждений.")
    if not limited:
        reasons.append("Не зафиксированы ограничения или отклонённые утверждения.")
    if not checklist or any(mark.lower() != "x" for mark in checklist):
        reasons.append("Редакционный чек-лист заполнен не полностью.")
    lowered = content.lower()
    if any(term in lowered for term in BLOCKED_TERMS):
        reasons.append("Обнаружена запрещённая тематика.")
    if "не означает одобрение" not in lowered:
        reasons.append("Не обозначена граница редакционной проверки.")

    return {
        "id": path.stem, "eligible": not reasons,
        "status": "approved" if not reasons else "blocked",
        "reasons": reasons, "confirmed_claims": len(confirmed),
        "limited_claims": len(limited), "source_count": len(urls),
        "checklist_items": len(checklist),
    }


def evaluate_all(directory=PACKS):
    items = [evaluate_pack(path) for path in sorted(Path(directory).glob("*.md"))
             if path.name.lower() != "readme.md"]
    return {
        "total": len(items),
        "eligible_count": sum(item["eligible"] for item in items),
        "blocked_count": sum(not item["eligible"] for item in items),
        "items": items,
    }
