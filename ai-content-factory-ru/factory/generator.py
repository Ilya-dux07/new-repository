from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json

FORMATS = ("short_video", "social_post", "article")
ROOT = Path(__file__).resolve().parents[1]
QUEUE_PATH = ROOT / "data" / "experiment_queue.json"

def make_brief(niche, topic, fmt, cluster_id=None, cluster_name=None, research_status="needs_sources"):
    item_id = hashlib.sha256(f"{niche}|{topic}|{fmt}".encode()).hexdigest()[:12]
    if fmt == "short_video":
        body = (
            f"ЗАЦЕПКА: {topic} — что важно проверить в первую очередь?\n\n"
            f"КОНТЕКСТ: Объясните задачу простыми словами для аудитории «{niche}».\n\n"
            "СЦЕНАРИЙ (45–60 секунд):\n"
            "1. Первые 3 секунды: сформулируйте узнаваемую проблему.\n"
            "2. Покажите три последовательных шага решения.\n"
            "3. Добавьте конкретный пример и оговорите ограничения.\n"
            "4. Завершите коротким выводом и вопросом зрителю.\n\n"
            "ВИЗУАЛ: собственная запись экрана/съёмка или лицензированный материал. "
            "Не использовать чужие ролики и музыку без разрешения.\n"
            "ПРОВЕРКА: подтвердить каждое фактическое утверждение первичным источником."
        )
    elif fmt == "social_post":
        body = (
            f"{topic}\n\n"
            f"Для кого: аудитория «{niche}».\n\n"
            "Структура публикации:\n"
            "• Проблема: опишите знакомую ситуацию в 1–2 предложениях.\n"
            "• Решение: дайте 3–5 конкретных шагов.\n"
            "• Пример: покажите, как применить совет на практике.\n"
            "• Ограничения: укажите, когда совет не подходит.\n"
            "• Вовлечение: задайте один предметный вопрос читателю.\n\n"
            "Редактор: добавьте проверенные ссылки и собственный комментарий."
        )
    else:
        body = (
            f"# {topic}\n\n"
            f"**Для кого:** читатели направления «{niche}».\n\n"
            "## Короткий ответ\n"
            "В 2–3 предложениях объясните главный практический вывод.\n\n"
            "## Что понадобится\n"
            "Перечислите условия, инструменты и ограничения. Не придумывайте характеристики.\n\n"
            "## Пошаговая инструкция\n"
            "1. Первый шаг: что сделать и как проверить результат.\n"
            "2. Второй шаг: конкретные действия и типичная ошибка.\n"
            "3. Третий шаг: как убедиться, что всё сработало.\n\n"
            "## Пример\n"
            "Добавьте реалистичный пример с проверяемыми деталями.\n\n"
            "## Когда это не сработает\n"
            "Укажите исключения, риски и альтернативы.\n\n"
            "## Источники для редактора\n"
            "Добавьте первичные источники, дату проверки и ссылки до публикации.\n\n"
            "## Итог\n"
            "Кратко повторите вывод и предложите читателю следующий шаг."
        )
    return {
        "id": item_id, "niche": niche, "cluster_id": cluster_id,
        "cluster_name": cluster_name, "topic": topic, "format": fmt,
        "status": "draft", "title": topic, "body": body,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "human_approval_required": True,
        "generation_mode": "structured_editorial_template_no_external_ai",
        "metrics": {
            "platform": "", "published_at": None, "impressions": None,
            "opens_or_views": None, "average_read_or_watch_seconds": None,
            "saves": None, "shares": None, "comments": None,
            "new_followers": None, "production_minutes": None
        },
        "research_status": research_status,
        "editorial_status": "needs_fact_check_and_human_approval"
    }

def load_experiment_queue(path=QUEUE_PATH):
    if not path.exists():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    return data.get("clusters", [])

def build_batch(niche, queue_path=QUEUE_PATH):
    clusters = load_experiment_queue(queue_path)
    drafts = []
    if clusters:
        for cluster in clusters:
            topic_statuses = cluster.get("topic_status", [])
            for topic_index, topic in enumerate(cluster.get("topics", [])):
                fmt = FORMATS[len(drafts) % len(FORMATS)]
                research_status = topic_statuses[topic_index] if topic_index < len(topic_statuses) else "needs_sources"
                drafts.append(make_brief(
                    niche, topic, fmt,
                    cluster_id=cluster.get("id"),
                    cluster_name=cluster.get("name"),
                    research_status=research_status
                ))
        return drafts

    topics = [
        f"5 практических способов разобраться в теме: {niche}",
        f"Частые ошибки новичков в направлении «{niche}»",
        f"Пошаговый разбор полезной задачи: {niche}",
    ]
    return [make_brief(niche, topic, FORMATS[i]) for i, topic in enumerate(topics)]
