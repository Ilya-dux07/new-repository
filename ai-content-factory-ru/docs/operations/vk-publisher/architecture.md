# VK Publisher — архитектура и эксплуатационная модель

Актуально на: **29.12.2026**. Ревизия `main` на момент описания: `2915942`.
Область: автоматическая публикация одобренных текстовых постов в сообщество VK «ТЕХНОБЫТ» через GitHub Actions.

Связанные документы:
- [Редакторский quality gate](../editorial-quality-gate.md) — требования к материалу до `approved`.
- [VK: ключ приложения, VK ID и публикация изображений](../vk-token-compatibility.md) — ограничения токенов и фото-upload.
- [Telegram control bot](../telegram-control-bot.md) — удалённый триггер `/publish` без права менять очередь.
- [Project memory](../project-memory.md) — хронология решений и фактических запусков.
- [AI-практика: стратегия](../../strategy/ai-practice-content-strategy-2026-12.md) — контентный план и ритм.

## 1. Компоненты и поток данных

```text
Владелец / редактор (Notion, ChatGPT, правки в репозитории)
        │  готовит и одобряет материал
        ▼
ai-content-factory-ru/publish/vk-queue.json   ← единственный источник очереди для паблишера
        │  push в main / workflow_dispatch / Telegram /publish / cron 06:17 UTC
        ▼
.github/workflows/vk-publish-approved.yml
        │  python -m factory.vk_publisher
        ▼
factory/vk_publisher.py
        │  проверки → wall.post (VK API 5.199, токен сообщества)
        ▼
ai-content-factory-ru/publish/vk-published-state.json  ← журнал подтверждённых публикаций
        │  git commit + push от github-actions[bot]
        ▼
История в main; владелец вручную добавляет обложку/превью в редакторе VK
```

| Компонент | Назначение |
|---|---|
| `.github/workflows/vk-publish-approved.yml` | Единственный производственный паблишер: cron, push по очереди, ручной запуск; сохраняет state в git. |
| `factory/vk_publisher.py` | Fail-closed логика проверок, вызов `wall.post`, запись state. |
| `tests/test_vk_publisher.py` | Модульные тесты предохранителей и публикации через mock API. |
| `publish/vk-queue.json` | Очередь материалов и флаги одобрения. Не удалять опубликованные элементы. |
| `publish/vk-published-state.json` | История подтверждённых публикаций и карантин. Ключ дедупликации — `id` материала. |
| `factory/vk_diagnostics.py` | Read-only диагностика очереди/state без вызовов VK API и без вывода секретов. |
| `telegram-control/worker.js` | Cloudflare Worker: `/status`, `/queue`, `/publish`; `/publish` только диспатчит существующий workflow. |
| `factory/quality_gate.py` | Автоматический gate редакционных пакетов (используется Дзен-сборкой); в VK-очереди не вызывается, см. §4. |
| `factory/run.py`, `data/experiment_queue.json` | Генератор шаблонных черновиков и обложек для панели; **не** формирует `vk-queue.json`. |

## 2. Откуда поступают готовые посты

- `vk-queue.json` пополняется вручную/владельцем (в текущем процессе — через ChatGPT или прямые коммиты) на основании контент-плана и карточек Notion «AI-контент — календарь публикаций».
- Код в репозитории **не синхронизирует Notion → очередь** и не переносит черновики из `factory/run.py` или `docs/editorial-packs/` в `vk-queue.json`.
- Материал считается готовым, когда владелец/редактор внёс его в очередь с флагами `status: "approved"`, `approved_by_owner: true`, `quality_gate_passed: true`. Ответственность за фактическое прохождение редакторского gate и достоверность источников лежит на человеке/процессе, который выставил эти флаги.
- Автоматический `factory/quality_gate.py` оценивает markdown-пакеты в `docs/editorial-packs/` (статус, статья ≥ 300 символов, HTTPS-источники, реестр утверждений, чек-лист, запрещённые темы). На 29.12.2026 все 12 пакетов им заблокированы; текущие VK-посты по AI-практике — отдельная очередь.

## 3. Очередь и состояние

### `publish/vk-queue.json`

```json
{
  "items": [
    {
      "id": "ai-practice-example-2027-01-03",
      "title": "Заголовок для Telegram-пульта (необязательно)",
      "status": "approved",
      "approved_by_owner": true,
      "quality_gate_passed": true,
      "scheduled_at": "2027-01-03T09:17:00+03:00",
      "text": "Текст поста…",
      "sources": ["https://example.com/docs"],
      "notion_page_id": "необязательный идентификатор"
    }
  ]
}
```

Обязательные для публикации условия по элементу:
- `id` — стабильная непустая строка, уникальная в истории; она же ключ дедупликации.
- `status == "approved"`;
- `approved_by_owner is True` (именно булево `true`);
- `quality_gate_passed is True` (именно булево `true`);
- `text` — непустая строка после `.strip()`;
- `sources` — непустой список строк, каждая начинается с `https://`;
- `scheduled_at` — ISO-8601 с явным часовым поясом (`+03:00`, `Z` и т.п.).

Необязательное:
- `title` — используется только Telegram-пультом; паблишер его не отправляет.
- `notion_page_id` — метаданные, паблишер игнорирует.
- `cover` — путь внутри `ai-content-factory-ru/` (SVG/JPG/JPEG/PNG). **Сейчас любое непустое значение `cover` блокирует публикацию**: workflow не передаёт `VK_USER_TOKEN`, а `photos.*` с токеном сообщества возвращает ошибку 27. Обложки владелец добавляет вручную в редакторе VK после выхода поста.

Очередь не очищается после публикации: элементы остаются для аудита, а `wall.post` не вызывается повторно благодаря state.

### `publish/vk-published-state.json`

```json
{
  "published": {
    "<id>": {
      "post_id": 6,
      "url": "https://vk.ru/wall-244563382_6",
      "published_at_unix": 1798476616,
      "scheduled_at": "2026-12-28T09:17:00+03:00",
      "attachment": null,
      "verification": "wall.post_acknowledged"
    }
  }
}
```

- Ключ `published` — словарь по `id`; запись означает «не публиковать повторно».
- В state также может быть карантинная запись без `post_id`: `post_id: null`, `url: null`, `submission_status: "… do not retry automatically"`. Она тоже навсегда блокирует повтор для этого `id`.
- State — append-only: записи не удаляются и `id` не переиспользуются. Файл коммитится в `main` workflow-шагом «Persist deduplication state».

## 4. Проверка готовности материала

`publish()` перебирает `items` по порядку и для каждого элемента выполняет:

1. Берёт `id`; если он пуст — выбрасывает `VKError` и завершает весь запуск (fail-closed).
2. Если `id` уже есть в `state.published` → `SKIP_DUPLICATE`, API не вызывается.
3. Проверяет `status == "approved"` и `approved_by_owner is True` → иначе `BLOCKED_UNAPPROVED`.
4. Проверяет `quality_gate_passed is True` → иначе `BLOCKED_QUALITY_GATE`.
5. Проверяет непустой `text` → иначе `BLOCKED_EMPTY_TEXT`.
6. Проверяет `sources`: непустой список, все элементы — строки с `https://` → иначе `BLOCKED_SOURCES`.
7. Разбирает `scheduled_at` (`datetime.fromisoformat`, обязателен `tzinfo`) → иначе `BLOCKED_SCHEDULE`.
8. Сравнивает с `now = datetime.now(timezone.utc)`: если слот в будущем → `NOT_DUE`.
9. Если задан `cover` → требует `VK_USER_TOKEN`; без него `BLOCKED_COVER_TOKEN` до вызова API.
10. Только после всех проверок вызывает `wall.post`.

Блокировки по пунктам 3–9 печатаются и не роняют весь запуск: остальные элементы обрабатываются. Пустая очередь — `NO_APPROVED_ITEMS`, код выхода 0, секреты не требуются. Непустая очередь требует `VK_GROUP_TOKEN` и корректный `VK_GROUP_ID` до любых вызовов API; при их отсутствии — сообщение `BLOCKED: …`, код выхода 2.

## 5. Дата и время выхода

- В очереди время задаётся в `scheduled_at` с часовым поясом; для AI-практики используется `09:17:00+03:00` (Europe/Moscow, UTC+3 круглый год).
- Cron workflow: `17 6 * * *` (06:17 UTC = 09:17 МСК). Комментарий в workflow: GitHub может задерживать плановые запуски.
- `publish()` считает `now` один раз в начале запуска. Всё, у чего `scheduled_at <= now`, считается наступившим и публикуется; верхней границы «просрочки» нет. Пропущенный слот выйдет при следующем успешном запуске.
- **Фактическое наблюдение (26–28.12.2026):** GitHub задержал плановые запуски на часы. Run 4 стартовал 27.12 в 13:27:30 UTC (16:27 МСК) вместо 06:17 UTC; run 5 — 28.12 в 16:50:02 UTC (19:50 МСК). Посты вышли в 16:27 и 19:50 МСК, хотя `scheduled_at` был 09:17 МСК. Аналогично задерживались и плановые запуски `ai-content-factory.yml`. Это поведение планировщика GitHub, а не ошибка кода; оно не приводит к публикации раньше срока.

## 6. Подтверждение владельца

- Постоянное разрешение владельца на автопубликацию после прохождения gate зафиксировано в `project-memory.md` и `editorial-quality-gate.md`.
- Технически одобрение = три поля в элементе очереди: `status: "approved"`, `approved_by_owner: true`, `quality_gate_passed: true`, плюс корректные `sources` и наступивший `scheduled_at`.
- Отдельного рантайм-подтверждения нет. Telegram-пульт не умеет менять очередь или флаги; `/publish` лишь запускает существующий workflow, который всё равно применит все проверки.
- Агент (включая OpenCode) не имеет права выставлять `approved_by_owner: true` / `quality_gate_passed: true` по собственной инициативе — только по явному указанию владельца и после реальной проверки материала.

## 7. Запрос к VK API

- Базовый URL: `https://api.vk.com/method/`; версия `5.199`.
- Авторизация: `VK_GROUP_TOKEN` (токен сообщества, GitHub Secret) + `VK_GROUP_ID` (GitHub Variable). Параметры передаются form-urlencoded POST вместе с `access_token` и `v=5.199`; таймаут 30 с.
- Для текстового поста без `cover` выполняется ровно один вызов:

```text
wall.post
  owner_id   = -<VK_GROUP_ID>
  from_group = 1
  message    = <text>
```

- `attachments` не передаётся; `guid`, `publish_date` не используются.
- Ответ VK: JSON с `response` либо `error`. VK-ошибка → `VKError` с методом, кодом и сообщением; сеть/HTTP/не-JSON → `VKError` без тела ответа (чтобы не утекали детали). Отсутствие `response` → `malformed VK response`.
- Исторический путь с `cover`: `photos.getWallUploadServer` → multipart upload → `photos.saveWallPhoto` → `wall.post(attachments=photo<owner>_<id>)`. Требует legacy user token (`VK_USER_TOKEN`), которого workflow сейчас не передаёт; с токеном сообщества фотометоды дают ошибку 27.
- **`wall.getById` не используется и не должен возвращаться без официального подтверждения решения проблемы ошибки 27 с токеном сообщества.** Проверка успеха — подтверждение `wall.post` (см. §8).

## 8. Проверка успешности публикации

- Успех = `wall.post` вернул непустой `response.post_id`.
- Сразу после этого (до перехода к следующему элементу) в state пишется запись:
  - `post_id` — целое;
  - `url` — `https://vk.ru/wall<owner_id>_<post_id>` (для сообщества `https://vk.ru/wall-244563382_<id>`);
  - `published_at_unix` — `int(time.time())`;
  - `scheduled_at` — исходная строка из очереди;
  - `attachment` — `null` для текста или строка вложения;
  - `verification` — `"wall.post_acknowledged"`.
- Read-back через `wall.getById` удалён 26.12.2026 после ошибки 27: запись `ai-agent-quality-gate-2026-12-26-test` была помечена в state как карантин (`post_id: null`, `submission_status: … do not retry automatically`) и больше не отправляется.
- Если `post_id` отсутствует/пуст — `VKError("wall.post returned no post_id")`, запись в state не создаётся, запуск падает с кодом 1.

## 9. Защита от повторной публикации и история

- Основная защита — `if item_id in state["published"]: SKIP_DUPLICATE` до любых проверок и API-вызовов.
- Запись в state происходит после каждого подтверждённого `post_id`, а не в конце цикла: при падении на следующем элементе ранее подтверждённые записи уже лежат в файле на диске (но см. риск с коммитом в §11).
- Карантинные записи (например, `ai-agent-quality-gate-2026-12-26-test`) блокируют повтор так же, как успешные.
- История на 29.12.2026 содержит 3 записи: карантин тестового поста от 26.12, подтверждённые посты `wall-244563382_5` (27.12, `ai-practice-skills-2026-12-27`) и `wall-244563382_6` (28.12, `ai-practice-token-saving-2026-12-28`). В очереди 8 элементов; неопубликованные — с 29.12 по 02.01.
- Отдельного журнала в Notion код не ведёт; обновление Notion/аналитики — ручной процесс.

## 10. Обработка ошибок и повторные запуски

| Ситуация | Поведение кода | Что происходит в Actions |
|---|---|---|
| Пустая очередь | `NO_APPROVED_ITEMS`, exit 0 | Успех, state не меняется. |
| Нет `VK_GROUP_TOKEN` / плохой `VK_GROUP_ID` при непустой очереди | `BLOCKED: …`, exit 2, API не вызывается | Job падает. |
| Элемент не прошёл guard (3–9) | Сообщение `BLOCKED_*` / `NOT_DUE`, continue | Job успешен, элемент остаётся в очереди. |
| `wall.post` вернул VK-ошибку или сетевой сбой | `VKError`, exit 1 | Публикация шага падает; state-коммит **не выполняется** (`if: success()`). |
| `wall.post` вернул `post_id`, затем следующий элемент упал | state на диске содержит подтверждённые записи | Шаг сохранения state пропускается; коммита нет. |
| Успешный запуск с новыми публикациями | state записан | Шаг «Persist deduplication state» коммитит и пушит `vk-published-state.json` от `github-actions[bot]`. |
| Нет изменений state | `git diff --quiet` → exit 0 | Коммита нет. |

- `concurrency.group: vk-approved-publisher`, `cancel-in-progress: false`: одновременные запуски не пересекаются, новый ждёт завершения текущего.
- Триггеры: `push` только при изменении `ai-content-factory-ru/publish/vk-queue.json`, `workflow_dispatch`, `schedule` (`17 6 * * *`).
- Повторный запуск после ошибки — вручную через `workflow_dispatch` или Telegram `/publish`; также ждёт следующий cron. Перед повтором при сетевой ошибке `wall.post` нужно проверить стену сообщества: возможна неоднозначная ситуация (см. troubleshooting).

## 11. GitHub Secrets, Variables и права

| Имя | Тип | Где используется | Назначение |
|---|---|---|---|
| `VK_GROUP_TOKEN` | GitHub Secret | `vk-publish-approved.yml`, `vk-connection-check.yml`, probe-workflow | Токен сообщества для `wall.post` и проверок. В репозиторий не попадает. |
| `VK_GROUP_ID` | GitHub Variable | те же workflow | Числовой ID сообщества (по публичным URL state — `244563382`; фактическое значение проверять в Settings → Variables). |
| `VK_USER_TOKEN` | GitHub Secret (опционально) | `vk-photo-upload-probe.yml`; **не** передаётся в `vk-publish-approved.yml` | Исторический пользовательский токен для фото; не является client secret. Сейчас не используется для публикации. |
| `GITHUB_TOKEN` | встроенный | `actions/checkout` / push state | Права `contents: write` выданы workflow; коммитит state от бота. |

- Секреты и их значения нельзя выводить в терминал, логи, чаты, документацию, тесты и коммиты.
- Cloudflare Worker использует собственные секреты (`TELEGRAM_BOT_TOKEN`, `TELEGRAM_WEBHOOK_SECRET`, `ALLOWED_TELEGRAM_USER_ID`, `GITHUB_TOKEN` с правами Contents: read-only и Actions: read/write) — они не являются GitHub Secrets репозитория.

## 12. GitHub Actions, связанные с VK

| Workflow | Триггеры | Влияние на VK |
|---|---|---|
| `vk-publish-approved.yml` | cron `17 6 * * *`, push в `publish/vk-queue.json`, `workflow_dispatch` | **Единственный production-паблишер.** `contents: write`, коммитит state. |
| `vk-connection-check.yml` | только `workflow_dispatch` | Read-only проверка токена/ID через `groups.getById`; постов не создаёт. |
| `vk-publish-first-text-post.yml` | push в `publish/first-vk-post.json` (main) | **Legacy одноразовый** публикатор первого поста: `wall.post` напрямую, без state/дедупликации. Не редактировать `first-vk-post.json` и не переиспользовать workflow, иначе можно получить повторную публикацию. |
| `vk-photo-upload-probe.yml` | `workflow_dispatch`, push в `.github/vk-photo-upload-probe.txt` | Проверяет только `photos.getWallUploadServer` с `VK_USER_TOKEN`; постов не создаёт. |
| `vk-draft-preview.yml` | `workflow_dispatch` | Тесты, генерация черновиков, artifact; VK API не вызывает. |
| `vk-public-rss-probe.yml` | `workflow_dispatch`, push в свой файл workflow | Публичный парсинг поста без токена; VK не пишет. |
| `vk-to-dzen-rss-probe.yml` | `workflow_dispatch`, push в свой файл workflow | Read-only чтение `wall.get` с токеном; VK не пишет. |
| `ai-content-factory.yml` | cron `17 6 * * *`, push в `factory/**`, `tests/**`, `docs/**`, `data/**`, и т.д. | Тесты, генерация, Дзен-RSS/Pages; VK-очередь не читает и посты не публикует. |

Фактические результаты VK Actions (проверено по публичной странице Actions 29.12.2026):
- Run 3 (`51934643139`, 26.12.2026 10:27:36 UTC, push `2a84dfb`): **failure** — `wall.post` принял запрос, но read-back `wall.getById` упал (ошибка 27); элемент отправлен в карантин. После этого read-back удалён (коммит `a4e007a`).
- Run 4 (`52115529052`, 27.12.2026 13:27:30 UTC, Scheduled): **success**, 17 с — опубликован пост 5, state закоммичен (`09bdb8b`).
- Run 5 (`52340825051`, 28.12.2026 16:50:02 UTC, Scheduled): **success**, 18 с — опубликован пост 6, state закоммичен (`2915942`).

## 13. Инварианты, которые нельзя нарушать без согласования владельца

1. Не отключать и не менять расписание `vk-publish-approved.yml`; не создавать второе расписание или второй паблишер.
2. Не запускать `python -m factory.vk_publisher` локально с реальными токенами и не делать реальных вызовов `wall.post` в тестах/проверках.
3. Не менять `vk-queue.json` и `vk-published-state.json` без явного намерения опубликовать/исправить состояние; помнить, что push очереди запускает workflow.
4. Не ослаблять проверки `status=approved`, `approved_by_owner=true`, `quality_gate_passed=true`, HTTPS-источники, `scheduled_at`, дедупликацию.
5. Не возвращать `wall.getById` и не обходить ограничения VK API/OAuth.
6. Не печатать и не коммитить секреты; не запрашивать токены в чате.
7. Не трогать `publish/first-vk-post.json` и legacy workflow `vk-publish-first-text-post.yml`.
8. Любое изменение производственной логики, workflow, доступов или расписания — только после обоснования и явного согласования владельца.
