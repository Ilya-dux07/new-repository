from datetime import datetime, timezone
import hashlib

FORMATS = ("short_video", "social_post", "article")

def make_brief(niche, topic, fmt):
    item_id = hashlib.sha256(f"{niche}|{topic}|{fmt}".encode()).hexdigest()[:12]
    if fmt == "short_video":
        body = (
            f"ЗАЦЕПКА: Как решить задачу «{topic}» без лишней сложности?\n\n"
            f"КОНТЕКСТ: Объясните, почему тема важна аудитории «{niche}».\n\n"
            "3 ШАГА: 1) Покажите проблему. 2) Дайте конкретный пример. "
            "3) Покажите результат и ограничения.\n\n"
            "ФИНАЛ: Предложите зрителю проверить способ на своём примере.\n"
            "ПРОВЕРКА: подтвердить факты, добавить собственный пример, проверить права на визуал и звук."
        )
    elif fmt == "social_post":
        body = (
            f"ТЕМА: {topic}\n\nДля аудитории «{niche}» подготовьте короткую практическую публикацию.\n"
            "Структура: проблема → полезный совет → пример → вопрос читателю.\n"
            "Добавьте проверенные факты и авторский комментарий."
        )
    else:
        body = (
            f"# {topic}\n\n## Для кого материал\nАудитория направления «{niche}».\n\n"
            "## Что читатель узнает\nСформулируйте 3 конкретных результата.\n\n"
            "## Основная часть\n1. Объясните контекст и терминологию.\n"
            "2. Дайте пошаговую инструкцию или аргументированное объяснение.\n"
            "3. Добавьте проверяемый пример и ограничения.\n\n"
            "## Итог\nКратко повторите выводы и предложите следующий шаг.\n\n"
            "Редакторская проверка: все факты и ссылки должны быть проверены человеком."
        )
    return {
        "id": item_id, "niche": niche, "topic": topic, "format": fmt,
        "status": "draft", "title": topic, "body": body,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "human_approval_required": True,
        "generation_mode": "template_mvp_no_external_ai",
    }

def build_batch(niche):
    topics = [
        f"5 практических способов разобраться в теме: {niche}",
        f"Частые ошибки новичков в направлении «{niche}»",
        f"Пошаговый разбор полезной задачи: {niche}",
    ]
    return [make_brief(niche, topic, FORMATS[i]) for i, topic in enumerate(topics)]
