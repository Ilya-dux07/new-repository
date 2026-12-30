# Telegram Publisher — архитектура и эксплуатационная модель

Актуально на: **30.12.2026**.
Область: автоматическая публикация одобренных материалов в Telegram-канал через GitHub Actions и официальный Telegram Bot API.

Связанные документы:
- [Редакторский quality gate](../editorial-quality-gate.md)
- [Telegram control bot](../telegram-control-bot.md) — другой контур (приватный пульт VK), не путать с паблишером канала.
- [VK Publisher](../vk-publisher/architecture.md) — независимый VK-контур.
- [Project memory](../project-memory.md)

## 1. Компоненты и поток данных

```text
Владелец / редактор (Notion, OpenCode, правки в репозитории)
        │  готовит, проверяет и ставит материал в очередь
        ▼
ai-content-factory-ru/publish/telegram-queue.json
        │  push в main / workflow_dispatch / cron 06:27 UTC (09:27 МСК)
        ▼
.github/workflows/telegram-publish-approved.yml
        │  python -m factory.telegram_publisher
        ▼
factory/telegram_publisher.py
        │  fail-closed проверки → Telegram Bot API
        ▼
ai-content-factory-ru/publish/telegram-published-state.json
        │  git commit + push от github-actions[bot] (в том числе при ошибке)
        ▼
История в main; пост виден в Telegram-канале
```

| Компонент | Назначение |
|---|---|
| `.github/workflows/telegram-publish-approved.yml` | Единственный production-паблишер Telegram-канала: cron, push по очереди, ручной запуск; сохраняет state даже при сбое публикации. |
| `factory/telegram_publisher.py` | Fail-closed проверки, вызовы `sendMessage` / `sendPhoto` / `sendMediaGroup` / `sendPoll`, запись state, карантин. |
| `factory/telegram_diagnostics.py` | Read-only диагностика очереди и state: не вызывает Telegram API и не печатает секреты. |
| `factory/telegram_content.py` | Редакторский gate для черновиков Telegram: 6 рубрик, карточка публикации, хуманайзер, источники, форматы и лимиты Telegram. Не публикует и не заменяет технические проверки паблишера. |
| `publish/telegram-queue.json` | Очередь материалов и технические флаги готовности. Не удалять опубликованные элементы. |
| `publish/telegram-published-state.json` | Журнал подтверждённых публикаций и карантина. Ключ дедупликации — `id` материала. |
| `data/telegram-plans/` | Тестовые/черновые планы для редакторского gate. Материалы `test_only` в production-очередь не попадают. |
| `tests/test_telegram_publisher.py` | Модульные тесты предохранителей и публикации через mock HTTP. |
| `tests/test_telegram_diagnostics.py` | Тесты read-only диагностики и отсутствия утечек секретов. |
| `tests/test_telegram_content.py` | Тесты редакторского gate Telegram. |

## 2. Форматы и лимиты Telegram

Паблишер поддерживает два формата элемента очереди.

### `telegram_post`

- Текст без изображений: один вызов `sendMessage`, `text` 1–4096 символов (после entities; длина считается в UTF-16 code units, как в Telegram).
- Одно изображение: `sendPhoto` multipart/form-data, подпись `caption` 0–1024 символа.
- Альбом из 2–10 изображений: `sendMediaGroup`, подпись только у первого элемента, 0–1024 символа.
- Изображения: JPG/JPEG, PNG или WEBP; файл до 10 MB; сумма ширины и высоты до 10000 px; соотношение сторон до 20:1. Предполётно проверяются сигнатура и размеры без внешних зависимостей.
- Изображения задаются относительными путями внутри `ai-content-factory-ru/`; выход за пределы каталога запрещён.
- Редакционный стандарт проекта для обложек/карусели — до 3 изображений (`telegram_content.py`); технический лимит Bot API — 10, и паблишер его не ослабляет в редакторском gate.

### `telegram_poll`

- Нативный опрос через `sendPoll`.
- Описание опроса берётся из верхнеуровневого поля элемента `text` (строка, 0–1024 символа). Поля вопроса, вариантов, типа и настроек — из объекта `poll`.
- `poll.question`: 1–300 символов.
- `poll.options`: 1–12 вариантов, каждый строка или `{"text": "..."}`, 1–100 символов.
- `poll.type`: `regular` (по умолчанию) или `quiz`.
- `poll.correct_option_ids`: только для `quiz`, непустой строго возрастающий список 0-based индексов вариантов.
- `poll.explanation`: только для `quiz`, до 200 символов и не более 2 переносов строк.
- `poll.open_period`: целое 5–2628000 секунд; `poll.close_date`: Unix-время на 5–2628000 секунд в будущем относительно момента запуска. Одновременно `open_period` и `close_date` не задаются.
- Булевы настройки: `is_anonymous`, `allows_multiple_answers`, `allows_revoting`, `shuffle_options`, `members_only` — только `true`/`false`.
- Изображения к `telegram_poll` не поддерживаются; неизвестные поля `poll` блокируются.
- `parse_mode` для опроса применяется к `description` и `explanation` (`description_parse_mode`, `explanation_parse_mode`); к `question` разметка не применяется.

### Общие необязательные поля

- `parse_mode`: только `"HTML"` или отсутствие/`null`/`"none"`. MarkdownV2 и прочие режимы блокируются, чтобы не смешивать разметку с правилами хуманайзера.
- `disable_notification`, `protect_content`: булевы флаги, передаются в поддерживающие методы.
- `disable_web_page_preview`: булев флаг; для текстового поста преобразуется в `link_preview_options: {"is_disabled": true}`.
- `title`: используется только диагностикой и пультом, в Telegram не отправляется.
- `sources`: непустой массив HTTPS-ссылок; проверяется, но в сообщение не добавляется.
- `notion_page_id` и прочие метаданные игнорируются.

## 3. Очередь и состояние

### `publish/telegram-queue.json`

```json
{
  "items": [
    {
      "id": "tg-ai-practice-example-2027-01-03",
      "title": "Заголовок для диагностики и пульта",
      "status": "approved",
      "approved_by_owner": true,
      "quality_gate_passed": true,
      "scheduled_at": "2027-01-03T09:27:00+03:00",
      "format": "telegram_post",
      "text": "Текст поста…",
      "sources": ["https://example.com/docs"]
    }
  ]
}
```

Обязательные условия публикации (fail-closed):
- `id` — стабильная непустая строка, уникальная навсегда; ключ дедупликации.
- `status == "approved"` и `approved_by_owner is True` (именно булево `true`).
- `quality_gate_passed is True` (именно булево `true`).
- `format` — `telegram_post` или `telegram_poll` (при отсутствии трактуется как `telegram_post`, но в очереди указывайте явно).
- `text` — строка; для поста непустая после `.strip()`, для опроса — описание (может быть пустым).
- `images` — отсутствует/пустой список или корректный список файлов по правилам выше.
- `sources` — непустой список строк, каждая начинается с `https://` и длиннее 10 символов.
- `scheduled_at` — ISO-8601 с явным часовым поясом (`+03:00`, `Z` и т.п.).
- Нет признаков тестового материала: `test_only` не должен быть истинным/непустым, `status != "test_only"`, `publication_mode` не из `test_only`, `draft_test_only`, `draft`, `draft_preparation`, `owner_review`, `test`.

Очередь не очищается после публикации: элементы остаются для аудита, повтор блокируется state. Тестовые материалы (`test_only`) в production-очередь не добавляются, пока владелец прямо не попросит перевести их в рабочий план.

### `publish/telegram-published-state.json`

```json
{
  "published": {
    "<id>": {
      "chat_id": "@example_channel",
      "message_id": 123,
      "url": "https://t.me/example_channel/123",
      "published_at_unix": 1798700000,
      "scheduled_at": "2027-01-03T09:27:00+03:00",
      "format": "telegram_post",
      "method": "sendMessage",
      "media": [],
      "verification": "telegram_api_acknowledged"
    }
  }
}
```

- Ключ `published` — словарь по `id`; запись означает «не публиковать повторно».
- Для альбома сохраняются `message_id` первого сообщения, `url` на него и `message_ids` всех сообщений.
- Перед вызовом API паблишер записывает предварительную запись с `verification: "pending_send"` и сохраняет state. Если процесс оборвался, следующий запуск увидит такую запись как карантин и не отправит дубль.
- При неоднозначной ошибке запись остаётся с `message_id: null`, `url: null`, `verification: "quarantined_ambiguous"`, `submission_status` с описанием причины и запретом автоматического повтора. Если в state есть не-словарная запись, она тоже считается карантином.
- State — append-only: записи и `id` не переиспользуются. Файл коммитится в `main` workflow-шагом «Persist deduplication state».

## 4. Проверка готовности и порядок публикации

`publish()` перебирает `items` по порядку:

1. Читает очередь и state; при пустой очереди печатает `NO_APPROVED_ITEMS` и завершается с кодом 0 без проверки секретов и без вызовов API.
2. Для непустой очереди до любых вызовов API проверяет `TELEGRAM_BOT_TOKEN` (формат токена бота), `TELEGRAM_CHANNEL_ID` (`@public_channel` или числовой `-100...`) и необязательный `TELEGRAM_CHANNEL_USERNAME`; при ошибке — `BLOCKED: …`, код 2.
3. Для каждого элемента:
   - структурные ошибки элемента (не объект, нет `id`) приводят к `TelegramError` и остановке запуска;
   - если `id` уже в `state.published` → `SKIP_DUPLICATE`, API не вызывается; карантинные записи — `SKIP_QUARANTINED`;
   - тестовые признаки → `BLOCKED_TEST_ONLY`;
   - флаги готовности → `BLOCKED_UNAPPROVED`, `BLOCKED_QUALITY_GATE`;
   - формат, `parse_mode`, булевы флаги, текст/подпись, изображения, описание и `poll`, HTTPS-источники, `scheduled_at`;
   - если время слота в будущем → `NOT_DUE`;
   - при любой причине блокировки печатается код(ы) `BLOCKED_*` и элемент пропускается, остальные элементы обрабатываются.
4. Только после всех проверок — предварительная запись `pending_send` в state, затем вызов API.
5. При подтверждённом ответе с `message_id` запись обновляется (`verification: "telegram_api_acknowledged"`) и state сохраняется сразу, до перехода к следующему элементу.

`now` берётся один раз в начале запуска (UTC). Всё, у чего `scheduled_at <= now`, считается наступившим; верхней границы «просрочки» нет. Пропущенный слот выйдет при следующем успешном запуске.

## 5. Обработка ошибок и повторные запуски

| Ситуация | Поведение кода | Что происходит в Actions |
|---|---|---|
| Пустая очередь | `NO_APPROVED_ITEMS`, exit 0 | Успех, state не меняется, секреты не нужны. |
| Нет/некорректен `TELEGRAM_BOT_TOKEN` или `TELEGRAM_CHANNEL_ID` при непустой очереди | `BLOCKED: …`, exit 2, API не вызывается | Job падает; state не меняется. |
| Элемент не прошёл guard | `BLOCKED_*` / `NOT_DUE`, continue | Job успешен, элемент остаётся в очереди. |
| Telegram API вернул 4xx / `ok: false` с кодом < 500 | `BLOCKED_API: <id>: …`; предварительная запись удаляется; exit 1 после обработки остальных | Элемент не опубликован, может быть повторён следующим запуском. |
| Сеть, таймаут, 5xx, `ok: false` с кодом ≥ 500, некорректный JSON/ответ без `message_id` | `TelegramAmbiguous`: запись переводится в `quarantined_ambiguous`, state сохраняется, запуск прерывается, exit 1 | Job падает; state-коммит всё равно выполняется (`if: always()`), дубль при следующем запуске исключён. |
| Неожиданное исключение при отправке | `quarantined_ambiguous`, state сохраняется, `TelegramError`, exit 1 | Job падает; state коммитится. |
| Успешный запуск с новыми публикациями | state записан | Шаг «Persist deduplication state» коммитит и пушит `telegram-published-state.json` от `github-actions[bot]`. |
| Публикация завершилась ошибкой после части элементов | подтверждённые записи и/или карантин уже в state | Шаг сохранения state выполняется с `if: always()`; job остаётся failed, но state фиксируется. |
| Нет изменений state | `git diff --quiet` → exit 0 | Коммита нет. |

Особенности:
- `concurrency.group: telegram-approved-publisher`, `cancel-in-progress: false`: одновременные запуски Telegram-паблишера не пересекаются.
- Триггеры: `push` только при изменении `ai-content-factory-ru/publish/telegram-queue.json`, `workflow_dispatch`, `schedule` (`27 6 * * *`).
- Ошибка 4xx (`TelegramRejected`) означает, что Telegram отклонил запрос и сообщение не отправлено; запись снимается с карантина и может быть повторена после исправления причины.
- Ошибка 5xx/сеть (`TelegramAmbiguous`) не позволяет определить, отправлено ли сообщение; автоматический повтор запрещён, нужна ручная проверка канала владельцем (см. [troubleshooting.md](troubleshooting.md)).

## 6. Запросы к Telegram Bot API

- Базовый URL: `https://api.telegram.org/bot<TOKEN>/<METHOD>`; токен передаётся только в URL запроса и никогда не печатается в ошибках/логах (сообщения очищаются, токен и похожие строки заменяются на `<redacted>`).
- Текстовые запросы — JSON UTF-8; загрузка изображений — `multipart/form-data`. Таймаут 30 с (60 с для загрузки файлов).
- Методы: `sendMessage`, `sendPhoto`, `sendMediaGroup`, `sendPoll`. Другие методы запрещены в коде.
- `sendMediaGroup`: `media` — JSON-массив `InputMediaPhoto`, файлы прикрепляются как `attach://photo0`, `attach://photo1`, …; подпись и `parse_mode` только у первого элемента.
- Успех = ответ `ok: true` с корректным `result`: объект `Message` с целым положительным `message_id`, либо для `sendMediaGroup` — непустой массив `Message` с ожидаемым числом элементов.
- `allow_paid_broadcast` не передаётся; платные функции Telegram не используются.

## 7. GitHub Actions, Secrets и Variables

| Имя | Тип | Назначение |
|---|---|---|
| `TELEGRAM_BOT_TOKEN` | GitHub Secret | Токен бота, который является администратором канала и имеет право публикации. |
| `TELEGRAM_CHANNEL_ID` | GitHub Variable (поддерживается Secret как fallback) | `@public_username` канала или числовой id `-100...` (для приватных каналов). |
| `TELEGRAM_CHANNEL_USERNAME` | GitHub Variable, опционально | Публичный username канала без `@` для формирования ссылок `https://t.me/<username>/<message_id>`, если `TELEGRAM_CHANNEL_ID` задан числом. |
| `GITHUB_TOKEN` | встроенный | Права `contents: write` выданы workflow; им коммитится state от `github-actions[bot]`. |

Workflow: `.github/workflows/telegram-publish-approved.yml`.
- `permissions: contents: write`.
- `cron: "27 6 * * *"` UTC = 09:27 МСК; GitHub может задерживать плановые запуски, поэтому `scheduled_at` задаёт «не раньше чем», а не точную минуту.
- `push` только по `ai-content-factory-ru/publish/telegram-queue.json` — помните, что push очереди запускает паблишер и публикует все наступившие готовые элементы.
- Шаг сохранения state выполняется с `if: always()`, чтобы зафиксировать подтверждённые и карантинные записи даже при ошибке публикации.

Секреты и их значения нельзя выводить в терминал, логи, чаты, документацию, тесты и коммиты. Диагностика показывает только наличие и корректность формата.

## 8. Отличия от VK Publisher

- Telegram-контур полностью отдельный: свои workflow, publisher, диагностика, очередь, state, тесты и документация; VK-паблишер, `vk-queue.json`, `vk-published-state.json` и workflow VK не изменяются.
- Telegram поддерживает изображения и альбомы через `sendPhoto`/`sendMediaGroup`, а также нативные опросы через `sendPoll`; VK-контур сейчас работает только с текстом.
- В Telegram подтверждение — `message_id` из ответа Bot API; отдельного read-back нет. При неоднозначности элемент уходит в карантин.
- В Telegram state сохраняется даже при падении job (`if: always()`); в VK-контуре коммит state выполняется только при успехе job.
- Расписание Telegram — 09:27 МСК (`27 6 * * *`), чтобы не пересекаться с VK-паблишером (09:17 МСК).
- Для опроса описание хранится в `text`, а параметры вопроса/вариантов — в `poll`; для VK-опроса схема другая, поэтому материалы и карточки адаптируются отдельно.

## 9. Инварианты, которые нельзя нарушать без согласования владельца

1. Не менять VK production-контур и его секреты/расписание ради Telegram; не создавать второй Telegram-паблишер или второй cron.
2. Не запускать `python -m factory.telegram_publisher` локально с реальными `TELEGRAM_BOT_TOKEN` / `TELEGRAM_CHANNEL_ID`; тесты — только с mock API.
3. Не ослаблять fail-closed проверки: `status=approved`, `approved_by_owner=true`, `quality_gate_passed=true`, `test_only` блокируется, HTTPS-источники, `scheduled_at`, проверки медиа и опроса.
4. Не удалять элементы очереди и записи state, не переиспользовать `id`; не снимать карантин без ручной проверки канала и явного решения владельца.
5. Не печатать, не коммитить и не запрашивать в чате токены и секреты; не использовать платные API/рассылки; бюджет 0 ₽.
6. Любые реальные действия в Telegram (сообщения, настройки канала/бота) — только с разрешением владельца в текущей сессии OpenCode и проверкой кодового слова; сам production-workflow работает только с секретами, настроенными владельцем.
7. Видео, клипы и видеосценарии исключены из контента Telegram-контура так же, как и в VK.
