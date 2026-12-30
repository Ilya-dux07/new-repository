---
name: Telegram Publisher Operations
description: Безопасное сопровождение Telegram Publisher (AI Content Factory RU) в OpenCode — диагностика очереди и state, подготовка и редакторский gate материалов под Telegram (текст, фото, альбомы, нативные опросы), чтение логов GitHub Actions, разбор ошибок Bot API и карантина без реальных вызовов Telegram API. Используй при любых вопросах о публикации в Telegram-канал, очереди telegram-queue.json, расписании 09:27 МСК, лимитах Telegram, опросах/изображениях, ошибках публикации, дублях и восстановлении state.
---

# Telegram Publisher Operations

Рабочий процесс для безопасного сопровождения автоматической публикации в Telegram-канал. Пути указаны от корня репозитория `new-repository`, если не сказано иное.

> Не путать с Telegram control bot (`ai-content-factory-ru/docs/operations/telegram-control-bot.md`) — это приватный пульт для команд `/status`, `/queue`, `/publish` по VK-контуру. Telegram Publisher публикует контент в канал через Bot API и GitHub Actions.

## 1. Обязательное чтение перед действиями

Прочитай (или обнови из `origin/main`):

- `ai-content-factory-ru/docs/operations/telegram-publisher/README.md` — навигация;
- `architecture.md` — поток данных, форматы и лимиты, проверки, API, дедупликация, инварианты;
- `runbook.md` — команды проверки, диагностика, чтение логов, безопасный ручной запуск;
- `queue-management.md` — только если задача про очередь, форматы, изображения или опросы;
- `troubleshooting.md` — только если задача про ошибку/инцидент/карантин;
- `setup.md` — если задача про канал, бота-администратора, GitHub Secrets/Variables;
- `ai-content-factory-ru/docs/operations/editorial-quality-gate.md` и `publication-card-template.md` — для подготовки контента;
- раздел про Telegram в `ai-content-factory-ru/docs/operations/project-memory.md` (если есть).

Код — источник истины: `.github/workflows/telegram-publish-approved.yml`, `ai-content-factory-ru/factory/telegram_publisher.py`, `telegram_diagnostics.py`, `telegram_content.py`. Если документация расходится с кодом/`main`, зафиксируй расхождение и опирайся на код; при необходимости предложи правку docs.

## 2. Жёсткие предохранители

- **Никогда не выполняй реальные вызовы Telegram Bot API вручную**: не запускай `python -m factory.telegram_publisher` с реальными `TELEGRAM_BOT_TOKEN` / `TELEGRAM_CHANNEL_ID`, не вызывай `getMe`, `getChat`, `sendMessage`, `sendPoll` и т.п. Штатные публикации идут только через production workflow GitHub Actions с секретами, которые настроил владелец. Тесты — только с mock HTTP.
- **Любые реальные действия в Telegram** (чтение переписки, отправка, настройка канала/бота/прав, проверка через API) со стороны агента требуют разрешения владельца в текущей сессии OpenCode с проверкой кодового слова через `C:\Users\ADMIN\.config\opencode\verify_code_word.py`. Кодовое слово не сохранять и не выводить.
- **Не отключай/не меняй** `telegram-publish-approved.yml`, cron `27 6 * * *`, триггеры, `concurrency`, права, доступы, секреты, `factory/telegram_publisher.py` без явного одобрения владельца. Не создавай второй Telegram-паблишер или второй cron.
- **VK production-контур не трогать:** `.github/workflows/vk-publish-approved.yml`, `factory/vk_publisher.py`, `publish/vk-queue.json`, `publish/vk-published-state.json`, VK-секреты и VK-расписание. Telegram-контур полностью отдельный.
- **Не выводи и не запрашивай секреты.** `telegram_diagnostics` показывает только факт наличия/корректности переменных. Не вставлять токен в чат, файлы, документацию, тесты, логи, отчёты и коммиты.
- **Очередь/state:** элементы `test_only` в production-очередь не добавлять, пока владелец прямо не попросит перевести их в рабочий план. `status`, `approved_by_owner`, `quality_gate_passed` — технические отметки после проверок; для штатного контента агент выставляет их сам, для тестовых материалов — `false`. Не удалять элементы очереди и записи state; не переиспользовать `id`. Push в `telegram-queue.json` запускает паблишер и публикует все наступившие готовые элементы.
- **Карантин** (`message_id: null`, `verification` `quarantined_*`/`pending_send`) и любой `id` в state повторно не отправляются. Не снимать карантин без ручной проверки канала владельцем и явного решения.
- **Контент:** видео, клипы, видеосценарии, монтаж и озвучка исключены. Бюджет 0 ₽; никаких платных API, рассылок `allow_paid_broadcast`, рекламы и обходов лимитов.
- **До подтверждения канала, бота-администратора и GitHub Secrets/Variables** реальные `approved`-элементы в production-очередь не добавлять; проверять контур на пустой очереди (`NO_APPROVED_ITEMS`).

## 3. Стандартный цикл

1. `git status --short`, `git log -5 --oneline`, при необходимости `git fetch origin`; не переписывай чужие изменения.
2. Запусти read-only диагностику из `ai-content-factory-ru/` (реальные секреты не нужны):

```powershell
C:\PashokAI\.venv\Scripts\python.exe -X utf8 -m factory.telegram_diagnostics
C:\PashokAI\.venv\Scripts\python.exe -X utf8 -m factory.telegram_diagnostics --json
```

Смотри `due_ready` (наступил срок, будет опубликован при запуске), `not_due` (будущий слот), `blocked` (код и причина), `published`, `quarantined`. Секреты локально обычно отсутствуют — это нормально.

3. Для изменений кода/тестов/документации:

```powershell
C:\PashokAI\.venv\Scripts\python.exe -X utf8 -m py_compile factory/telegram_publisher.py factory/telegram_diagnostics.py factory/telegram_content.py
C:\PashokAI\.venv\Scripts\python.exe -X utf8 -m unittest discover -s tests -p "test_telegram_*.py" -v
C:\PashokAI\.venv\Scripts\python.exe -X utf8 -m unittest discover -s tests -v
```

Полный набор требует `requirements.txt` (включая `cairosvg`, Python 3.12 в CI). Если локально зависимости нет — не скрывай ошибку, укажи в отчёте.

4. Для контента:

```powershell
C:\PashokAI\.venv\Scripts\python.exe -X utf8 -m factory.telegram_content data\telegram-plans\2026-12-30_test.json
C:\PashokAI\.venv\Scripts\python.exe -X utf8 -m factory.telegram_content data\telegram-plans\2026-12-30_test.json --json
C:\PashokAI\.venv\Scripts\python.exe -X utf8 C:\Users\ADMIN\vk_agent\humanizer_check.py <файл-с-текстом> --quiet
```

Gate проверяет карточку/план: 6 рубрик, поля карточки, HTTPS-источники, запрет видео и запрещённых тем, хуманайзер (без `—`/`–`, без `ё`/`Ё`, без точек в конце строк, без markdown), лимиты Telegram: пост 300–2200 символов (технический лимит 4096), подпись ≤ 1024, описание опроса 300–1024, вопрос 1–300, варианты 1–12 по 1–100, изображения до 3 (проектная карусель), опрос без изображений. Коды выхода: `0` — OK, `1` — есть блокировки, `2` — ошибка чтения/структуры.

5. Проверь `git diff` и `git status`: никаких секретов/`.env`/временных файлов; VK production-файлы не изменены. Push в `docs/**`/`tests/**`/`factory/**`/`data/**` запускает `ai-content-factory.yml`; Telegram-паблишер — только при изменении `publish/telegram-queue.json`.

## 4. Форматы Telegram (кратко)

- `telegram_post`:
  - без `images`: `sendMessage`, текст 1–4096 UTF-16 единиц;
  - 1 изображение: `sendPhoto`, `text` как `caption` 0–1024;
  - 2–10 изображений: `sendMediaGroup`, подпись у первого, 0–1024; проектный стандарт — до 3.
  - изображения: относительные пути внутри `ai-content-factory-ru/`, JPG/PNG/WEBP, ≤ 10 MB, ширина+высота ≤ 10000, соотношение сторон ≤ 20:1.
- `telegram_poll`: `sendPoll`; описание в верхнеуровневом `text` (0–1024, gate 300–1024), вопрос/варианты/настройки в `poll`; тип `regular`/`quiz`; `quiz` требует `correct_option_ids`, `explanation` ≤ 200 и ≤ 2 переносов; `open_period` 5–2628000 или `close_date`; изображения запрещены; неизвестные поля `poll` блокируются.
- `parse_mode`: только `HTML` или отсутствие/`none`. MarkdownV2 блокируется.
- Обязательные поля очереди: `id`, `status: "approved"`, `approved_by_owner: true`, `quality_gate_passed: true`, `scheduled_at` ISO-8601 с поясом (стандарт `09:27:00+03:00`), `format`, `text`, `sources` (непустой список HTTPS).

## 5. Типовые задачи

### «Пост не вышел / что с публикацией?»

1. Проверь `git fetch origin` и `publish/telegram-published-state.json` в `origin/main` (есть ли `id`, `message_id`, `url`, `verification`).
2. Открой публичную страницу Actions: `https://github.com/Ilya-dux07/new-repository/actions/workflows/telegram-publish-approved.yml` (история и логи доступны без токена) либо локально `git log origin/main -- ai-content-factory-ru/publish/telegram-published-state.json`.
3. Сопоставь время: cron `27 6 * * *` UTC = 09:27 МСК; GitHub может задержать плановый запуск на часы — это не ошибка кода. `scheduled_at` задаёт «не раньше», а не точную минуту.
4. Найди строку лога шага «Publish due approved posts»: `NO_APPROVED_ITEMS`, `NOT_DUE`, `SKIP_DUPLICATE`, `SKIP_QUARANTINED`, `BLOCKED_*`, `BLOCKED_API`, `PUBLISHED_API_ACCEPTED`, `SUMMARY`. Расшифровка — в `runbook.md` и `troubleshooting.md`.
5. Если нужен ручной запуск — только существующий workflow: GitHub Actions → «Run workflow» (`main`). Не запускай локальный паблишер. Перед запуском проверь, что в очереди нет неожиданных `due_ready`; агент инициирует запуск только с разрешения владельца в текущей сессии.

### «Добавить / перенести / снять материал в очереди»

Следуй `queue-management.md`:

- сначала черновик в `data/telegram-plans/`, прогон `factory.telegram_content` и хуманайзера до `OK`;
- `id` новый и стабильный; `scheduled_at` с явным поясом; `sources` — непустой массив HTTPS; изображения закоммичены в репозиторий; `test_only` и тестовые `publication_mode` удалены/сняты;
- для будущего материала — `not_due`, после `scheduled_at` выйдет при ближайшем успешном запуске;
- **до push** проверь диагностикой, нет ли других `due_ready`: push в `telegram-queue.json` запустит паблишер и опубликует все наступившие готовые элементы. Если канал/секреты не настроены или публиковать сейчас нельзя — не пушь очередь.
- для переноса/отмены: меняй `scheduled_at` или `status`/флаги; не удаляй `id` и не переиспользуй его.

### «Ошибка / инцидент»

- `BLOCKED_TEST_ONLY` / `BLOCKED_UNAPPROVED` / `BLOCKED_QUALITY_GATE` / `BLOCKED_FORMAT` / `BLOCKED_PARSE_MODE` / `BLOCKED_OPTIONS` / `BLOCKED_EMPTY_TEXT` / `BLOCKED_TEXT_TYPE` / `BLOCKED_TEXT_TOO_LONG` / `BLOCKED_CAPTION_TOO_LONG` / `BLOCKED_MEDIA` / `BLOCKED_POLL` / `BLOCKED_SOURCES` / `BLOCKED_SCHEDULE` — элемент не прошёл guard, API не вызывался; исправить по `queue-management.md`/`troubleshooting.md` (ручные правки очереди — по поручению владельца).
- `BLOCKED_API` (4xx/`ok:false` с кодом < 500) — Telegram явно отклонил запрос, сообщение не отправлено, запись снята с pending; исправить причину (права бота, `TELEGRAM_CHANNEL_ID`, текст, файл, лимит 429) и повторить запуск. См. `troubleshooting.md` §3.
- `BLOCKED: <id>: … quarantined, do not retry automatically` / `SKIP_QUARANTINED` / `pending_send` — **неоднозначная отправка**: не перезапускай автоматически. Владелец проверяет канал вручную; далее по `troubleshooting.md` §2: найти сообщение и внести/подтвердить state, либо (если сообщения точно нет) вручную удалить карантинную запись и повторить запуск.
- Нет коммита state после `PUBLISHED_API_ACCEPTED` / падение шага «Persist deduplication state» — сверь лог и `origin/main`; до синхронизации state не запускай новые публикации; действуй по `troubleshooting.md` §4–5.
- `DIAGNOSTICS_ERROR` / битый JSON — fail-closed; починить файлы, проверить `python -m json.tool` и диагностику.

### «Изменить расписание / паблишер / доступы / настройки канала»

Это изменение production-поведения или реальных настроек Telegram. Сначала объясни владельцу риск и предложи минимальный план, дождись явного согласования. Сохраняй инварианты из `architecture.md` §9: один паблишер, cron и триггеры без дублей, fail-closed проверки, дедупликация, `pending_send` перед API, карантин при неоднозначности, state сохраняется при `if: always()`, никаких секретов в репозитории, VK не затронут. Настройка канала/бота выполняется владельцем по `setup.md`; агент не добавляет бота в канал и не читает переписку без разрешения с кодовым словом.

## 6. Итоговый отчёт

Укажи: что проверено (команды/результаты), какие файлы изменены, статус тестового Telegram-плана и gate, что осталось без изменений в production (VK и Telegram), какие риски/вопросы требуют решения владельца. Значения секретов не приводить.
