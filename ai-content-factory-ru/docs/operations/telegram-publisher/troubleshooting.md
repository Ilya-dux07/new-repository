# Telegram Publisher — устранение ошибок и инцидентов

Перед любыми действиями:

1. Не вставляйте токены/секреты в чат, файлы, логи и команды.
2. Не запускайте `python -m factory.telegram_publisher` локально с реальными переменными окружения.
3. Не делайте реальных вызовов Telegram Bot API (включая `getMe`, `getChat`, пробную отправку) без разрешения владельца в текущей сессии OpenCode с проверкой кодового слова по глобальным правилам.
4. Не отключайте и не меняйте расписание `telegram-publish-approved.yml` без явного решения владельца.
5. После исправления запустите тесты и `python -m factory.telegram_diagnostics`.

## 1. Быстрая диагностика по симптому

| Симптом | Где смотреть | Типовая причина |
|---|---|---|
| Пост не вышел в 09:27 МСК | Actions → `telegram-publish-approved.yml`, время `createdAt` запуска | GitHub задержал cron (наблюдалось до 10+ часов) или очередь пуста/элемент `NOT_DUE`/заблокирован. |
| В логе `NO_APPROVED_ITEMS: queue is empty` | Шаг «Publish due approved posts» | Очередь пуста; штатно, секреты не проверялись. |
| В логе `NOT_DUE` | Там же | `scheduled_at` в будущем; ждать. |
| В логе `SKIP_DUPLICATE` | Там же | `id` уже есть в state как подтверждённый; штатная защита от дубля. |
| В логе `SKIP_QUARANTINED` | Там же | `id` в карантине (или `pending_send`); нужна ручная проверка канала, см. §2. |
| В логе `BLOCKED_TEST_ONLY` | Там же | У элемента `test_only: true` или `publication_mode`/`status` из тестовых; тестовый материал не должен быть в production-очереди. |
| В логе `BLOCKED_UNAPPROVED` | Там же | `status != approved` или `approved_by_owner != true` (не булево). |
| В логе `BLOCKED_QUALITY_GATE` | Там же | `quality_gate_passed != true` (не булево). |
| В логе `BLOCKED_FORMAT` | Там же | `format` не `telegram_post`/`telegram_poll`. |
| В логе `BLOCKED_PARSE_MODE` | Там же | `parse_mode` не `HTML` и не пустой/`none`. |
| В логе `BLOCKED_OPTIONS` | Там же | Булев флаг (`disable_notification`, `protect_content`, `disable_web_page_preview`) задан не `true`/`false`. |
| В логе `BLOCKED_EMPTY_TEXT` / `BLOCKED_TEXT_TYPE` | Там же | Пустой/нестроковый `text` у `telegram_post`. |
| В логе `BLOCKED_TEXT_TOO_LONG` | Там же | Текст поста > 4096 UTF-16 единиц или описание опроса > 1024. |
| В логе `BLOCKED_CAPTION_TOO_LONG` | Там же | Подпись к фото/альбому > 1024 символов. |
| В логе `BLOCKED_MEDIA` | Там же | Изображения: путь, формат, размер, сигнатура, пропорции или `images` у опроса. Подробности — в `details` диагностики. |
| В логе `BLOCKED_POLL` | Там же | Ошибка в объекте `poll`: вопрос, варианты, тип, quiz-поля, длительность, лишние поля. |
| В логе `BLOCKED_SOURCES` | Там же | `sources` пуст/не список/есть не-HTTPS или короткая ссылка. |
| В логе `BLOCKED_SCHEDULE` | Там же | Нет `scheduled_at`, не ISO-8601 или нет часового пояса. |
| В логе `BLOCKED: TELEGRAM_BOT_TOKEN is required` / `format is invalid` | Там же | Секрет отсутствует/пустой/неверный формат; проверить Settings → Secrets. |
| В логе `BLOCKED: TELEGRAM_CHANNEL_ID must be…` | Там же | Variable/Secret `TELEGRAM_CHANNEL_ID` отсутствует или не `@username`/`-100...`. |
| В логе `BLOCKED: TELEGRAM_CHANNEL_USERNAME format is invalid` | Там же | Необязательная переменная задана с недопустимыми символами/длиной. |
| В логе `BLOCKED_API: <id>: send…: Telegram API <код>: …` | Там же | Telegram отклонил запрос (4xx/`ok:false` с кодом < 500); см. §3. |
| В логе `BLOCKED: <id>: … quarantined, do not retry automatically` | Там же | **Неоднозначная отправка** (сеть/5xx/сломанный ответ); см. §2. |
| В логе `BLOCKED: Queue item has no stable id` / `Queue item must be an object` / JSON ошибка | Там же | Битая структура очереди; см. §6. |
| `DIAGNOSTICS_ERROR` | Локальный `python -m factory.telegram_diagnostics` | Битая структура JSON очереди/state; чинить файл. |
| `CONTENT_GATE_ERROR` | Локальный `python -m factory.telegram_content` | Нет файла/каталога, битый JSON, неверный путь; код выхода 2. |
| Job упал на шаге «Persist deduplication state» | Лог workflow | Коммит/push state не удался; см. §4. |
| Плановый запуск не появился | Actions workflow | Workflow отключён/сломан, или cron задерживается; не создавать второй cron. |

## 2. Неоднозначная отправка и карантин

Признак: в логе `BLOCKED: <id>: …; quarantined, do not retry automatically`, в state у `id` запись с `message_id: null`, `url: null` и `verification` `quarantined_ambiguous` либо `pending_send`. Запрос мог дойти до Telegram и создать сообщение, а ответ потеряться.

**Запрещено:** сразу перезапускать workflow или удалять запись из state — возможен дубль. Правило паблишера: любой `id`, присутствующий в state (включая карантин и `pending_send`), повторно не отправляется.

Порядок действий (владелец):

1. Открыть канал в Telegram и найти сообщение/альбом/опрос по тексту/вопросу и времени. Для альбома проверить все сообщения группы.
2. **Сообщение есть:**
   - Если удалось надёжно определить `message_id` (в публичном канале — из ссылки `https://t.me/<username>/<id>` или контекстного меню; для альбома — id первого сообщения и список id остальных):
     обновить запись `published[<id>]` в `publish/telegram-published-state.json`:
     ```json
     {
       "chat_id": "@example_channel",
       "message_id": 123,
       "url": "https://t.me/example_channel/123",
       "published_at_unix": 1798700000,
       "scheduled_at": "<исходный scheduled_at>",
       "format": "telegram_post",
       "method": "sendMessage",
       "media": [],
       "verification": "manual_recovery_after_ambiguous_send"
     }
     ```
     Для альбома добавить `"message_ids": [123, 124]`, `"method": "sendMediaGroup"`, `"media": [...]`.
   - Если `message_id` надёжно определить нельзя — оставить/внести карантинную запись с `message_id: null`, `url: null` и `verification: "quarantined_manual_verified"` (префикс `quarantined` сохраняет запрет автоповтора), чтобы `id` никогда не отправлялся повторно. Подтвердить публикацию вручную в отчёте.
   - Закоммитить state в `main`. Push state сам по себе **не** запускает паблишер (path filter только `telegram-queue.json`).
3. **Сообщения точно нет** (проверено в канале):
   - Убедиться, что в `origin/main` нет записи этого `id` в state (workflow мог сохранить карантин через `if: always()`). Если запись есть, владелец **вручную удаляет только эту запись** из `published` (исключительная аварийная мера после проверки канала; причина фиксируется в отчёте), коммитит state и только затем запускает workflow (Actions → Run workflow). После успешной отправки запись появится снова уже подтверждённой.
   - Не удалять другие записи и не переиспользовать чужие `id`.
4. Зафиксировать инцидент в отчёте/памяти (без секретов).

Особый случай: `verification: "pending_send"` без `quarantined_ambiguous` означает, что процесс оборвался между записью намерения и ответом API. Порядок тот же: сначала проверить канал, затем исправить/удалить запись только по результату проверки.

## 3. Ошибки Telegram Bot API в логе

Формат: `BLOCKED_API: <id>: <method>: Telegram API <код>: <описание>; no publication.`
Такие ошибки относятся к `TelegramRejected`: Telegram явно отклонил запрос, сообщение не отправлено; предварительная запись `pending_send` удаляется, элемент можно повторить после исправления причины. Токен в тексте ошибки заменяется на `<redacted>`.

| Код/сообщение | Вероятная причина | Действия |
|---|---|---|
| `401 Unauthorized` | `TELEGRAM_BOT_TOKEN` недействителен/отозван/не тот бот | Владелец перевыпускает токен через `@BotFather` и обновляет GitHub Secret безопасным способом. Не пересылать токен в чат/файлы. |
| `403 Forbidden: not enough rights…` / `chat_write_forbidden` | Бот не администратор канала или у него нет права публикации | Добавить бота в администраторы канала с правом «Публикация сообщений». |
| `400 Bad Request: chat not found` | Неверный `TELEGRAM_CHANNEL_ID` или бот не видит канал (не админ/приватный канал) | Проверить `@username`/числовой `-100...` и членство бота; не печатать секреты. |
| `400 Bad Request: message too long` | Текст длиннее лимита (обычно из-за entities/разметки) | Сократить текст; gate проекта ограничивает 2200 символами. |
| `400 Bad Request: can't parse entities` | Некорректный HTML при `parse_mode: HTML` | Исправить HTML или убрать `parse_mode`. |
| `400 Bad Request: wrong file identifier/HTTP URL specified` / `failed to get HTTP URL content` | Повреждённый файл, неподдерживаемый формат, превышение лимита | Проверить изображение локально: формат JPG/PNG/WEBP, ≤ 10 MB, сигнатура, пропорции; gate/диагностика покажут `BLOCKED_MEDIA`. |
| `400 Bad Request: poll…` (варианты/вопрос/тип/длительность) | Нарушение лимитов `sendPoll` | Исправить `poll` по [queue-management.md](queue-management.md) §4; локально проверить `factory.telegram_content`. |
| `400 Bad Request: not enough rights to send polls` (или аналог) | У бота/канала ограничены опросы | Проверить права администратора и настройки канала; при необходимости владелец публикует опрос вручную, а элемент переводится в текст. |
| `409 Conflict` | Конфликт состояния бота/канала | Не повторять вслепую; проверить канал и логи, при сомнении — §2. |
| `429 Too Many Requests` (`retry_after`) | Слишком много запросов к Bot API | Выждать `retry_after` (обычно указан в описании) и повторить запуск. Не обходить лимиты и не включать платную рассылку. |
| `5xx` / `ok:false` с кодом ≥ 500, сеть, таймаут, некорректный JSON, ответ без `message_id` | Неоднозначный результат | Это `TelegramAmbiguous` → карантин; см. §2. |

Паблишер не использует `allow_paid_broadcast` и платные методы. Не добавлять платные обходы лимитов.

## 4. State не закоммичен после публикации / job упал на сохранении state

Признак: в логе есть `PUBLISHED_API_ACCEPTED: <id> <url>`, но коммита `chore(telegram): persist verified publication state` в `origin/main` нет, либо job упал на шаге «Persist deduplication state» / `git push`.

В Telegram-контуре шаг сохранения state выполняется с `if: always()`, поэтому state сохраняется даже при падении job из-за карантина или `BLOCKED_API`. Но push может не пройти (конкурентный коммит, права, branch protection), и тогда записи останутся только в рабочей копии раннера.

Порядок действий:

1. Срочно проверить лог: какие `id` получили `PUBLISHED_API_ACCEPTED` (URL и/или `message_id`) и какие ушли в карантин.
2. Проверить `origin/main`: есть ли эти записи в `telegram-published-state.json`.
3. Если записей нет — владелец вносит их вручную в state (с `verification: "manual_state_recovery"` для подтверждённых или фактическим `verification` из лога) и коммитит в `main`. До этого момента не запускать новые публикации (не пушить очередь и не вызывать `workflow_dispatch`); при необходимости владелец временно приостанавливает расписание в GitHub Settings как аварийную меру.
4. Выяснить причину сбоя push (конфликт с параллельным коммитом, права, branch protection). Не отключать защиту ветки без согласования.

## 5. Публикация нескольких due-элементов и падение на середине

`publish()` обрабатывает элементы по порядку и сохраняет state на диск после каждого шага (предварительная запись, подтверждение или карантин). При падении на элементе N:

1. В логе найти строки `PUBLISHED_API_ACCEPTED` для элементов до N и строку `BLOCKED: N-й… quarantined`/`BLOCKED_API`.
2. Проверить `origin/main`: если шаг «Persist deduplication state» с `if: always()` отработал, подтверждённые записи и карантин уже в state. Если push не удался — вручную внести их по §4.
3. Разобраться с упавшим элементом по §2/§3. Остальные due-элементы после него выйдут при следующем успешном запуске.
4. Проверить, что в канале не появилось дублей.

## 6. Ошибки структуры очереди/state

- `BLOCKED: Queue item has no stable id` — элемент без `id`; паблишер абортит весь запуск на этом элементе. Исправить JSON очереди; проверить, не было ли частичной публикации (§5).
- `BLOCKED: Queue item must be an object` — элемент массива `items` не объект; исправить.
- `json.decoder.JSONDecodeError` / `BLOCKED: <file>: cannot read valid JSON` / `DIAGNOSTICS_ERROR` — битый JSON. Fail-closed: ничего не публикуется. Починить локально:

```powershell
cd ai-content-factory-ru
C:\PashokAI\.venv\Scripts\python.exe -X utf8 -m json.tool publish\telegram-queue.json > $null
C:\PashokAI\.venv\Scripts\python.exe -X utf8 -m json.tool publish\telegram-published-state.json > $null
C:\PashokAI\.venv\Scripts\python.exe -X utf8 -m factory.telegram_diagnostics
```

- `telegram-queue.json: items must be a list` — `items` не массив; исправить по схеме из [queue-management.md](queue-management.md).
- `telegram-queue.json: expected a JSON object` / `telegram-published-state.json: expected a JSON object` — верхний уровень не объект; исправить.
- `telegram-published-state.json: published must be an object` — `published` не словарь; исправить (записи — словарь по `id`).
- Отсутствующий `telegram-queue.json` трактуется как пустая очередь (`NO_APPROVED_ITEMS`) — не удалять файл намеренно.
- Отсутствующий state трактуется как пустой словарь — **потеря защиты от дублей**; никогда не удалять state.
- Запись state не-словарного типа считается карантином и не отправляется; разобрать вручную по §2.

## 7. Проблемы расписания и ручного запуска

- **Плановый запуск задержался на часы** — штатное поведение GitHub Actions (см. architecture.md §7). Не менять cron, не создавать дублирующий workflow. Посты выйдут при первом успешном запуске после `scheduled_at`; фактические `published_at_unix` могут отличаться от слота.
- **Нужно опубликовать наступившие посты сейчас** — Actions → `telegram-publish-approved.yml` → Run workflow (`main`). Проверки и дедупликация сохраняются. Помните: при непустой очереди и наступивших слотах это реально публикует сообщения в канал; агент делает это только с разрешения владельца в текущей сессии.
- **Нужно проверить, что workflow работает без публикации** — запустить на пустой очереди (`items: []`): ожидается `NO_APPROVED_ITEMS`, зелёный job. Не добавлять фиктивный approved-элемент ради проверки.
- **Workflow отключён** — включает владелец в GitHub Settings; не пересоздавать workflow-файл с другим именем и не добавлять второй cron.
- **Cron пересекается с VK** — не должен: VK `17 6 * * *` (09:17 МСК), Telegram `27 6 * * *` (09:27 МСК). Не менять VK-расписание ради Telegram.

## 8. Изображения и альбомы

- `BLOCKED_MEDIA` с `does not exist` — файл не закоммичен в репозиторий или путь указан от другого корня. Пути в `images` — относительно `ai-content-factory-ru/`; файл должен быть в `origin/main` до push очереди.
- `path must stay inside the project directory` — абсолютный путь или `..`; исправить на относительный внутри проекта.
- `must be JPG, PNG or WEBP` — неподдерживаемый формат (GIF/видео/HEIC); пересохранить в JPG/PNG/WEBP.
- `exceeds 10 MB` / `width + height exceeds 10000` / `aspect ratio exceeds 20:1` / `unreadable or invalid dimensions` — привести файл к лимитам Bot API. Локальный gate `factory.telegram_content` показывает те же причины до push.
- `telegram_poll does not support images` — убрать `images`/cover у опроса; нативный опрос не поддерживает изображения.
- `sendMediaGroup` вернул неожиданное число сообщений/без `message_id` — неоднозначная отправка; см. §2.
- Изображения в редакторском gate: не более 3 (карусель проекта), даже если Bot API допускает 10.

## 9. Опросы (`telegram_poll`)

- `BLOCKED_POLL` — смотрите `details` в `telegram_diagnostics`: вопрос 1–300, вариантов 1–12 по 1–100 символов, `type` `regular`/`quiz`, для quiz — `correct_option_ids` и `explanation` ≤ 200 символов и ≤ 2 переносов, `open_period` 5–2628000 секунд, `close_date` в будущем на 5–2628000 секунд, нельзя оба одновременно, неизвестные поля запрещены.
- `description` берётся из `text`; если `text` > 1024 — `BLOCKED_TEXT_TOO_LONG`. Не дублировать описание в `poll`.
- `explanation` и `description` при `parse_mode: HTML` требуют корректной разметки; `question` разметку не поддерживает.
- Если опрос уже опубликован, отредактировать его или добавить изображения нельзя — только новый опрос с новым `id`.

## 10. Секреты и утечки

- Признаки: токен или `TELEGRAM_CHANNEL_ID` попал в лог, файл, коммит, чат или отчёт.
- Действия владельца: немедленно перевыпустить токен у `@BotFather` (старый станет недействительным), обновить GitHub Secret `TELEGRAM_BOT_TOKEN`, проверить историю коммитов/Actions на наличие значений и при необходимости очистить. Не пересылать сам токен в OpenCode/чат.
- Паблишер санитизирует ошибки: токен и строки вида `<bot_id>:<token>` заменяются на `<redacted>`. Это дополнительная защита, а не разрешение печатать секреты.

## 11. Случайное изменение VK-файлов

Telegram-контур не должен менять `.github/workflows/vk-publish-approved.yml`, `factory/vk_publisher.py`, `publish/vk-queue.json`, `publish/vk-published-state.json`. Если такие изменения попали в коммит — остановиться, не пушить дальше, согласовать с владельцем откат только этих файлов. Не переиспользовать `vk-queue.json` для Telegram-материалов.

## 12. Когда останавливаться и звать владельца

Немедленно остановить дальнейшие запуски и запросить решение владельца, если:

- сообщение могло быть отправлено дважды или state не синхронизирован (§2, §4, §5);
- требуется изменить production-код, workflow, расписание, права/секреты или `TELEGRAM_CHANNEL_ID`;
- Telegram вернул ошибку, для которой нет однозначного безопасного действия;
- нужно провести реальную проверку канала/бота через API или отправить тестовое сообщение (требуется разрешение владельца с кодовым словом в текущей сессии);
- есть подозрение на утечку токена (владелец отзывает/перевыпускает токен и обновляет Secret; значения не пересылать);
- нужно ослабить fail-closed проверки или добавить платный обход лимитов.

## 13. Известные остаточные риски (не исправлены, требуют согласования)

1. **Задержка cron GitHub:** публикация происходит позже 09:27 МСК; расписание не гарантирует точную минуту.
2. **Нет read-back подтверждения:** подтверждение — только `message_id` из ответа Bot API; при неоднозначности элемент уходит в карантин и требует ручной проверки владельцем (§2).
3. **Сбой push state:** даже с `if: always()` push может не пройти из-за конкурентного коммита/прав; тогда нужна ручная синхронизация state (§4).
4. **Флаг `quality_gate_passed`:** паблишер доверяет булеву значению и не запускает `factory/telegram_content.py` для элементов очереди. Редакторский gate нужно прогонять до постановки в очередь.
5. **Права бота и канала:** паблишер не проверяет членство/права до отправки; первая ошибка прав проявится как `BLOCKED_API` при реальной публикации.
6. **Изображения в репозитории:** файлы должны быть закоммичены до push очереди; workflow не скачивает внешние URL и не генерирует изображения.
