# AGENTS.md — AI Content Factory RU / VK Publisher

Область действия: репозиторий `Ilya-dux07/new-repository` (проект — `ai-content-factory-ru/`).
Язык общения с владельцем — русский, если владелец явно не попросил другой.

## Сначала прочитай

1. `ai-content-factory-ru/docs/operations/vk-publisher/README.md` — навигация по документации VK Publisher.
2. `ai-content-factory-ru/docs/operations/vk-publisher/architecture.md` — архитектура, проверки, поток данных, инварианты.
3. `ai-content-factory-ru/docs/operations/vk-publisher/runbook.md` — безопасные проверки и диагностика.
4. `ai-content-factory-ru/docs/operations/vk-publisher/queue-management.md` и `troubleshooting.md` — перед изменением очереди или разбором инцидента.
5. `ai-content-factory-ru/docs/operations/project-memory.md` — раздел «Актуальное состояние VK Publisher» в начале; хронология ниже может содержать устаревшие утверждения.

Skill `vk-publisher` (`.opencode/skills/vk-publisher/SKILL.md`) — краткий рабочий процесс для задач VK Publisher.

## Архитектурная правда (проверять по коду и main)

- Единственный production-паблишер: `.github/workflows/vk-publish-approved.yml`.
  Триггеры: `push` при изменении `ai-content-factory-ru/publish/vk-queue.json`, `workflow_dispatch`, cron `17 6 * * *` (09:17 Europe/Moscow). Concurrency `vk-approved-publisher`, `cancel-in-progress: false`.
- Логика: `ai-content-factory-ru/factory/vk_publisher.py` (`python -m factory.vk_publisher`).
- Очередь: `ai-content-factory-ru/publish/vk-queue.json`.
- История и дедупликация: `ai-content-factory-ru/publish/vk-published-state.json` (ключ — `id`, файл append-only).
- Read-only диагностика без VK API: `ai-content-factory-ru/factory/vk_diagnostics.py` (`python -m factory.vk_diagnostics` из `ai-content-factory-ru/`).
- Публикуются только наступившие элементы со строгими `status == "approved"`, `approved_by_owner is True`, `quality_gate_passed is True`, непустым `text`, непустым списком HTTPS-`sources` и корректным `scheduled_at` с часовым поясом.
- Успех = `wall.post` вернул непустой `post_id`; state пишется сразу после подтверждения (`verification: "wall.post_acknowledged"`). Workflow коммитит state только при успехе job.
- Режим — только текст. Элемент с непустым `cover` блокируется `BLOCKED_COVER_TOKEN`; владелец добавляет превью вручную в редакторе VK.

## Жёсткие запреты

- **Не запускай реальную публикацию:** не запускай `python -m factory.vk_publisher` локально/в агенте с реальными `VK_GROUP_TOKEN`/`VK_GROUP_ID` или иным доступом к VK API; не вызывай `wall.post` и другие пишущие методы VK. Реальные публикации — только штатный GitHub Actions workflow. Тесты используют только mock API.
- **Не отключай и не меняй** `.github/workflows/vk-publish-approved.yml`, cron, триггеры, права, concurrency, `factory/vk_publisher.py`, `VK_GROUP_TOKEN`, `VK_GROUP_ID`, доступы и секреты без явного одобрения владельца и обоснования. Не создавай второй паблишер, второй cron или обходной workflow.
- **Не возвращай `wall.getById`** в паблишер/проверки с токеном сообщества: VK возвращает ошибку 27. Не обходи OAuth/ограничения VK, не используй сторонние генераторы токенов, client secret как access_token или `VK_USER_TOKEN` без согласованного решения.
- **Секреты:** не выводи, не логируй, не коммить, не запрашивай у владельца и не вставляй в чат/файлы/команды значения токенов, паролей, client secret, webhook secret. Диагностика показывает только наличие/корректность переменных. Бюджет проекта — 0 ₽: не подключай платные API, подписки и платные ресурсы.
- **Очередь и state:** не меняй `vk-queue.json` и `vk-published-state.json` без явного поручения владельца. Не выставляй `approved_by_owner: true` / `quality_gate_passed: true` по собственной инициативе — это делает владелец/редактор после quality gate. Не удаляй элементы из очереди и записи из state, не переиспользуй `id`. Помни: push изменения `vk-queue.json` в `main` немедленно запускает паблишер и публикует все наступившие готовые элементы.
- **Legacy:** не редактируй `ai-content-factory-ru/publish/first-vk-post.json` и не запускай `vk-publish-first-text-post.yml` — он публикует без state/дедупликации.
- **Telegram:** любые действия в Telegram (чтение переписки, отправка, настройки) — только по правилам глобального `AGENTS.md` и только при разрешении владельца в текущей сессии с кодовым словом. Не используй Telegram-пульт для обхода проверок.
- **Карантин и неоднозначность:** запись с `post_id: null` (карантин) и `id`, уже присутствующий в state, повторно не публикуются. При сетевой ошибке `wall.post` без `post_id`, расхождении state или подозрении на дубль — остановись, не перезапускай публикацию вслепую, следуй `troubleshooting.md` и привлеки владельца.

## Что можно делать автономно

- Читать код, workflow, документацию, историю Git и публичные логи GitHub Actions; запускать read-only диагностику `vk_diagnostics`.
- Дополнять документацию, инструкции и тесты, не меняя production-поведение.
- Запускать безопасные проверки из `ai-content-factory-ru/`:

```powershell
cd C:\Users\ADMIN\new-repository\ai-content-factory-ru
python -m py_compile factory/vk_publisher.py factory/vk_diagnostics.py
python -m unittest discover -s tests -p "test_vk_publisher.py" -v
python -m unittest discover -s tests -p "test_vk_diagnostics.py" -v
python -m unittest discover -s tests -v
python -m factory.vk_diagnostics
```

Полный набор тестов требует зависимостей из `requirements.txt` (включая `cairosvg`); в CI используется Python 3.12 и `pip install -r requirements.txt`. Если локально зависимость отсутствует, не меняй проект и не скрывай падение — укажи это в отчёте.

## Правила изменений и Git

- Перед работой: `git status --short`, `git log -5 --oneline`, `git fetch origin` (при необходимости). Не перезаписывай чужие незакоммиченные изменения.
- Не делай `git push --force`, не переписывай `main`, не коммить `.env`, токены, временные файлы.
- Коммить только относящиеся к задаче файлы; сообщения в стиле репозитория (`docs(vk): ...`, `test(vk): ...`, `fix(vk): ...`).
- Изменения в `docs/**`, `tests/**`, `factory/**` могут запустить `ai-content-factory.yml` (тесты и Pages); изменение только `vk-queue.json` запускает production-паблишер. Перед push проверь, какие файлы изменены.
- Изменение production-логики, workflow, расписания, прав, секретов, очереди или state — только после явного согласования с владельцем. До согласования подготовь анализ, риски и план, но не применяй.

## Формат отчёта о работе

Кратко: что изучено/изменено (файлы), результаты проверок (команды и итог), что не менялось в production, остаточные риски/что требует согласования. Не приводи секреты. Если что-то не проверено — скажи прямо.
