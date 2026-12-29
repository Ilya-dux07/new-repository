---
name: VK Publisher Operations
description: Безопасное сопровождение VK Publisher (AI Content Factory RU / ТЕХНОБЫТ) в OpenCode — диагностика очереди и state, чтение логов GitHub Actions, проверка тестов и инцидентов без реальных вызовов VK API. Используй при любых вопросах о VK-публикации, очереди vk-queue.json, расписании 09:17 МСК, ошибках публикации, дублях, обложках, Telegram /publish или передаче сопровождения из ChatGPT в OpenCode.
---

# VK Publisher Operations

Рабочий процесс для безопасного сопровождения автоматической VK-публикации. Пути указаны от корня репозитория `new-repository`, если не сказано иное.

## 1. Обязательное чтение перед действиями

Прочитай (или обнови из `origin/main`):

- `ai-content-factory-ru/docs/operations/vk-publisher/README.md` — навигация;
- `architecture.md` — поток данных, проверки, API, дедупликация, инварианты;
- `runbook.md` — команды проверки и чтения логов;
- `queue-management.md` — только если задача про очередь;
- `troubleshooting.md` — только если задача про ошибку/инцидент;
- `ai-content-factory-ru/docs/operations/vk-publisher/switchover-checklist.md` — если задача про передачу из ChatGPT;
- раздел «Актуальное состояние VK Publisher» в начале `ai-content-factory-ru/docs/operations/project-memory.md`.

Код — источник истины: `.github/workflows/vk-publish-approved.yml` и `ai-content-factory-ru/factory/vk_publisher.py`. Если документация расходится с кодом/`main`, зафиксируй расхождение и опирайся на код; при необходимости предложи правку docs.

## 2. Жёсткие предохранители

- **Никогда не выполняй реальный `wall.post`** и не запускай `python -m factory.vk_publisher` с реальными `VK_GROUP_TOKEN` / `VK_GROUP_ID`; реальная публикация — только через production workflow GitHub Actions. Тесты — только с mock API.
- **Не отключай/не меняй** `vk-publish-approved.yml`, cron `17 6 * * *`, триггеры, `concurrency`, права, доступы, секреты, `factory/vk_publisher.py` без явного одобрения владельца. Не создавай второй cron/паблишер.
- **Не возвращай `wall.getById`** с токеном сообщества (ошибка VK API 27). Не обходи OAuth/ограничения VK, не используй сторонние генераторы токенов и client secret как access token.
- **Не выводи и не запрашивай секреты.** `vk_diagnostics` показывает только факт наличия/корректности переменных.
- **Очередь/state:** без явного поручения владельца не меняй `publish/vk-queue.json` и `publish/vk-published-state.json`; не выставляй `approved_by_owner: true` / `quality_gate_passed: true` сам; не удаляй элементы очереди и записи state; не переиспользуй `id`. Push в `vk-queue.json` запускает паблишер и публикует все наступившие готовые элементы.
- **Карантин** (`post_id: null`) и любой `id` в state повторно не отправляются.
- **Legacy:** не трогай `publish/first-vk-post.json` и `vk-publish-first-text-post.yml` — публикуют без state.
- **Telegram:** действуй только по правилам глобального `AGENTS.md` (разрешение владельца в текущей сессии + кодовое слово). Не используй Telegram-пульт для обхода проверок.
- Бюджет 0 ₽; никаких платных API/подписок. Не меняй production-файлы, если владелец не одобрил изменение после твоего анализа.

## 3. Стандартный цикл

1. `git status --short`, `git log -5 --oneline`, при необходимости `git fetch origin`; рабочая ветка — `main`, не переписывай чужие изменения.
2. Запусти read-only диагностику из `ai-content-factory-ru/`:
   ```powershell
   python -m factory.vk_diagnostics
   ```
   Смотри `due_ready` (наступил срок, будет опубликован), `not_due` (будущий слот), `blocked` (причина в `reasons`), `published`, `quarantined`. Секреты локально обычно отсутствуют — это нормально.
3. Для изменений кода/тестов/документации:
   ```powershell
   python -m py_compile factory/vk_publisher.py factory/vk_diagnostics.py
   python -m unittest discover -s tests -p "test_vk_publisher.py" -v
   python -m unittest discover -s tests -p "test_vk_diagnostics.py" -v
   python -m unittest discover -s tests -v
   ```
   Полный набор требует `requirements.txt` (включая `cairosvg`, Python 3.12 в CI). Если локально зависимости нет — не скрывай ошибку, укажи в отчёте.
4. Проверь `git diff` и `git status`: никаких секретов/`.env`/временных файлов; production-файлы не изменены без согласования. Push в `docs/**`/`tests/**`/`factory/**` запускает `ai-content-factory.yml`; VK-паблишер — только при изменении `vk-queue.json`.

## 4. Типовые задачи

### «Пост не вышел / что с публикацией?»

1. Проверь `git fetch origin` и `publish/vk-published-state.json` в `origin/main` (есть ли `id`, `post_id`, `url`).
2. Открой публичную страницу Actions: `https://github.com/Ilya-dux07/new-repository/actions/workflows/vk-publish-approved.yml` (история и логи доступны без токена) либо локально `git log origin/main -- ai-content-factory-ru/publish/vk-published-state.json`.
3. Сопоставь время: cron `17 6 * * *` UTC = 09:17 МСК; GitHub может задержать плановый запуск на часы — это не ошибка кода. `scheduled_at` задаёт «не раньше», а не точную минуту.
4. Найди строку лога шага «Publish due approved posts»: `NOT_DUE`, `SKIP_DUPLICATE`, `BLOCKED_*`, `PUBLISHED_API_ACCEPTED`, `SUMMARY`. Расшифровка — в `runbook.md`.
5. Если нужен ручной запуск — только существующий workflow: GitHub Actions → «Run workflow» (`main`) или Telegram `/publish`. Не запускай локальный паблишер.

### «Добавить / перенести / снять пост в очереди»

Только по явному поручению владельца и после проверки, что материал прошёл редакторский quality gate и владелец подтвердил флаги. Следуй `queue-management.md`:
- `id` новый и стабильный; `scheduled_at` ISO-8601 с явным поясом (обычно `09:17:00+03:00`); `sources` — непустой массив HTTPS; `cover` не задавать;
- проверь JSON, `vk_diagnostics`, тесты VK;
- **до push** предупреди владельца: изменение `vk-queue.json` запустит паблишер, и все `due_ready` элементы выйдут; если среди них есть неожиданные — остановись.

### «Ошибка / инцидент»

- `BLOCKED_UNAPPROVED` / `BLOCKED_QUALITY_GATE` / `BLOCKED_EMPTY_TEXT` / `BLOCKED_SOURCES` / `BLOCKED_SCHEDULE` / `BLOCKED_COVER_TOKEN` — элемент не прошёл guard, API не вызывался; исправление только по согласованию с владельцем (кроме явного поручения поправить очередь).
- `BLOCKED_COVER_TOKEN` — ожидаемо для элементов с `cover`: текстовый режим, обложку владелец добавляет вручную в VK.
- `BLOCKED: wall.post: network/HTTP failure` или `wall.post returned no post_id` — **неоднозначная публикация**: не перезапускай автоматически. Владелец проверяет стену сообщества вручную (не через `wall.getById`), затем по `troubleshooting.md` вносит state/карантин или разрешает повтор.
- Нет коммита state после `PUBLISHED_API_ACCEPTED` / падение job — сверь лог и `origin/main`; до синхронизации state не запускай новые публикации; действуй по `troubleshooting.md` §4–5.
- Ошибки VK API (5, 15, 27, 100, 6/9/10) — см. `troubleshooting.md` §3. Не обходи ограничения и не подменяй токены.

### «Изменить расписание / паблишер / доступы»

Это изменение production-поведения. Сначала объясни владельцу риск и предложи минимальный план, дождись явного согласования. Сохраняй инварианты из `architecture.md` §13: один паблишер, cron и триггеры без дублей, fail-closed проверки, дедупликация, подтверждение по `post_id`, никаких секретов в репозитории.

## 5. Итоговый отчёт

Укажи: что проверено (команды/результаты), какие файлы изменены, что осталось без изменений в production, какие риски/вопросы требуют решения владельца. Значения секретов не приводить.
