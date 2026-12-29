# VK Publisher — документация сопровождения

Канонический раздел для OpenCode и других coding agents по автоматической публикации в VK-сообщество «ТЕХНОБЫТ».

## Документы раздела

1. [architecture.md](architecture.md) — архитектура, поток данных, проверки, API, дедупликация, секреты, workflow, фактические результаты запусков и инварианты.
2. [runbook.md](runbook.md) — локальные проверки, диагностика, чтение логов, безопасный ручной запуск, проверка публикации.
3. [queue-management.md](queue-management.md) — схема очереди, добавление/перенос/отмена постов, предостережения при push.
4. [troubleshooting.md](troubleshooting.md) — каталог ошибок, инциденты неоднозначной публикации/сбоя state, остаточные риски.
5. [switchover-checklist.md](switchover-checklist.md) — что уже сделано для передачи из ChatGPT в OpenCode и что осталось согласовать.

## Связанные существующие документы

- [Редакторский контроль качества](../editorial-quality-gate.md)
- [VK: ключ приложения, VK ID и публикация изображений](../vk-token-compatibility.md)
- [Telegram control bot](../telegram-control-bot.md)
- [Project memory](../project-memory.md)
- [AI-практика: стратегия и ритм VK](../../strategy/ai-practice-content-strategy-2026-12.md)

## Инструкции для агентов

- Корневые правила репозитория: [`AGENTS.md`](../../../../AGENTS.md)
- Skill: [`.opencode/skills/vk-publisher/SKILL.md`](../../../../.opencode/skills/vk-publisher/SKILL.md)
- Read-only диагностика: `python -m factory.vk_diagnostics` (из `ai-content-factory-ru/`)

## Кратко о производстве

- Единственный паблишер: `.github/workflows/vk-publish-approved.yml` (cron `17 6 * * *` UTC = 09:17 МСК, push по `publish/vk-queue.json`, `workflow_dispatch`).
- Очередь: `publish/vk-queue.json`; история/дедупликация: `publish/vk-published-state.json`.
- Только текст; обложки владелец добавляет вручную в VK.
- Секреты: `VK_GROUP_TOKEN` (Secret), `VK_GROUP_ID` (Variable). Не выводить значения.
