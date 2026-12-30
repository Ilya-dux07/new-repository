# Telegram Publisher — документация сопровождения

Канонический раздел по автоматической публикации одобренных материалов в Telegram-канал проекта через GitHub Actions и Telegram Bot API.

> Важно: это отдельный контур публикации в **канал**. Существующий [Telegram control bot](../telegram-control-bot.md) — приватный пульт для команд `/status`, `/queue`, `/publish` по VK-контуру; он не является паблишером Telegram-канала и не заменяет этот раздел.

## Документы раздела

1. [architecture.md](architecture.md) — архитектура, форматы, проверки, API, дедупликация, секреты, workflow, инварианты.
2. [setup.md](setup.md) — что владелец должен настроить в Telegram и GitHub до первой публикации.
3. [runbook.md](runbook.md) — локальные проверки, диагностика, чтение логов, безопасный ручной запуск, проверка результата.
4. [queue-management.md](queue-management.md) — схема очереди, примеры постов/фото/опросов, добавление и перенос публикаций.
5. [troubleshooting.md](troubleshooting.md) — каталог ошибок, неоднозначная отправка, карантин и восстановление state.

## Связанные документы

- [Редакторский контроль качества](../editorial-quality-gate.md)
- [Шаблон карточки публикации](../publication-card-template.md)
- [VK Publisher](../vk-publisher/README.md) — независимый production-контур VK; его файлы, cron и секреты не затрагиваются Telegram-контуром.
- [Project memory](../project-memory.md)
- [AI-практика: стратегия и ритм VK](../../strategy/ai-practice-content-strategy-2026-12.md)
- Официальная документация Bot API: <https://core.telegram.org/bots/api>

## Кратко о производстве

- Паблишер: `.github/workflows/telegram-publish-approved.yml` (cron `27 6 * * *` UTC = 09:27 МСК, push при изменении `publish/telegram-queue.json`, `workflow_dispatch`).
- Код: `factory/telegram_publisher.py`; редакторский gate для черновиков: `factory/telegram_content.py`; read-only диагностика: `factory/telegram_diagnostics.py`.
- Очередь: `publish/telegram-queue.json`; история и дедупликация: `publish/telegram-published-state.json`.
- Форматы: `telegram_post` (текст 1–4096 символов или 1–10 фото с подписью 0–1024) и `telegram_poll` (нативный опрос; описание берётся из `text`, 0–1024).
- Секреты: `TELEGRAM_BOT_TOKEN` (GitHub Secret) и `TELEGRAM_CHANNEL_ID` (GitHub Variable; поддерживается также Secret). Значения не выводятся и не коммитятся.
- Бюджет 0 ₽: используется бесплатный Telegram Bot API и GitHub Actions; платные рассылки (`allow_paid_broadcast`) не применяются.

## Текущий статус (30.12.2026)

- Код, тесты, диагностика, workflow и документация подготовлены; production-очередь Telegram пока пустая.
- Реальный Telegram-канал, бот-администратор и GitHub Secrets/Variables ещё должны быть подтверждены и настроены владельцем (см. [setup.md](setup.md)).
- Любые реальные действия в Telegram выполняются только после разрешения владельца в текущей сессии OpenCode с проверкой кодового слова по глобальным правилам.
