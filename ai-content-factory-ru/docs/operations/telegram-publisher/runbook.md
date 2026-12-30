# Telegram Publisher — запуск и диагностика

Инструкция для владельца и coding agents. Команды из раздела 1–3 безопасны: они не вызывают Telegram API и не публикуют сообщения. Реальная публикация идёт только через GitHub Actions workflow `telegram-publish-approved.yml`.

> Любые реальные действия в Telegram (отправка сообщения, проверка канала через API, настройка бота/канала) со стороны агента требуют разрешения владельца в текущей сессии OpenCode с проверкой кодового слова по глобальным правилам. Сам scheduled workflow работает автономно с секретами, настроенными владельцем.

## 1. Локальные проверки без секретов

Рабочий каталог: `ai-content-factory-ru/`.

```powershell
cd C:\Users\ADMIN\new-repository\ai-content-factory-ru

# 1. Синтаксис Python
C:\PashokAI\.venv\Scripts\python.exe -X utf8 -m py_compile `
  factory/telegram_publisher.py `
  factory/telegram_diagnostics.py `
  factory/telegram_content.py

# 2. Тесты паблишера (mock HTTP, реальные вызовы запрещены)
C:\PashokAI\.venv\Scripts\python.exe -X utf8 -m unittest discover -s tests -p "test_telegram_publisher.py" -v

# 3. Тесты read-only диагностики
C:\PashokAI\.venv\Scripts\python.exe -X utf8 -m unittest discover -s tests -p "test_telegram_diagnostics.py" -v

# 4. Тесты редакторского gate Telegram
C:\PashokAI\.venv\Scripts\python.exe -X utf8 -m unittest discover -s tests -p "test_telegram_content.py" -v

# 5. Все Telegram-тесты одним запуском
C:\PashokAI\.venv\Scripts\python.exe -X utf8 -m unittest discover -s tests -p "test_telegram_*.py" -v

# 6. Все тесты проекта (в CI ставится requirements.txt, включая cairosvg)
C:\PashokAI\.venv\Scripts\python.exe -X utf8 -m unittest discover -s tests -v

# 7. Read-only диагностика очереди и состояния
C:\PashokAI\.venv\Scripts\python.exe -X utf8 -m factory.telegram_diagnostics
C:\PashokAI\.venv\Scripts\python.exe -X utf8 -m factory.telegram_diagnostics --json

# 8. Редакторский gate тестового Telegram-плана или отдельной карточки
C:\PashokAI\.venv\Scripts\python.exe -X utf8 -m factory.telegram_content data\telegram-plans\2026-12-30_test.json
C:\PashokAI\.venv\Scripts\python.exe -X utf8 -m factory.telegram_content data\telegram-plans\2026-12-30_test.json --json
```

Локально `TELEGRAM_BOT_TOKEN` и `TELEGRAM_CHANNEL_ID` обычно отсутствуют — это нормально. Диагностика покажет это, но продолжит анализ очереди и state. **Не запускайте** `python -m factory.telegram_publisher` локально: при наличии переменных окружения он выполнит настоящие вызовы Telegram Bot API.

## 2. Что показывает `telegram_diagnostics`

Файл: `factory/telegram_diagnostics.py`. Он повторяет предполётные проверки паблишера, не обращается к сети и не выводит значения секретов.

| Решение | Значение |
|---|---|
| `due_ready` (`ГОТОВ К ПУБЛИКАЦИИ`) | Все проверки пройдены, `scheduled_at <= now`; элемент будет отправлен при следующем запуске workflow, если секреты и права бота корректны. |
| `not_due` (`НЕ НАСТУПИЛ СРОК`) | Элемент валиден, но время ещё не наступило. |
| `blocked` (`ЗАБЛОКИРОВАН`) | Есть причины блокировки: `BLOCKED_TEST_ONLY`, `BLOCKED_UNAPPROVED`, `BLOCKED_QUALITY_GATE`, `BLOCKED_FORMAT`, `BLOCKED_PARSE_MODE`, `BLOCKED_OPTIONS`, `BLOCKED_EMPTY_TEXT`, `BLOCKED_TEXT_TYPE`, `BLOCKED_TEXT_TOO_LONG`, `BLOCKED_CAPTION_TOO_LONG`, `BLOCKED_MEDIA`, `BLOCKED_POLL`, `BLOCKED_SOURCES`, `BLOCKED_SCHEDULE` или структурные `QUEUE_ITEM_NO_ID`/`QUEUE_ITEM_NOT_OBJECT`. |
| `published` (`ОПУБЛИКОВАН`) | `id` есть в `state.published`, запись содержит `message_id`; в выводе — URL или `message_id`. |
| `quarantined` (`КАРАНТИН`) | `id` есть в state, но запись не подтверждена (`message_id: null`, `verification` начинается с `quarantined` или `pending_send`). Повторно не отправляется. |

Дополнительно показываются: наличие/формат `TELEGRAM_BOT_TOKEN` и `TELEGRAM_CHANNEL_ID` без значений, ближайший неопубликованный слот, счётчики и номер записи state. При невалидном JSON диагностика завершается с кодом 2.

## 3. Редакторский gate контента

`python -m factory.telegram_content <путь>` проверяет карточку или план (JSON-объект с массивом `items`) по правилам Telegram-контента:

- формат `telegram_post` или `telegram_poll`, рубрика из шести утверждённых, карточка публикации, HTTPS-источники;
- отсутствие видео/клипов и запрещённых тем;
- хуманайзер: без `—`/`–`, без `ё`/`Ё`, без точек в конце строк, без markdown;
- лимиты Telegram: текст поста 300–2200 символов в редакторском gate, подпись к изображению до 1024, описание опроса 300–1024, вопрос 1–300, варианты 1–12 по 1–100, настройки опроса, изображения до 3 в проектной карусели, запрет изображений в опросе;
- на этапе gate `approved_by_owner` должен быть `false`, статус — черновой/тестовый; `publication_allowed` всегда `false`.

Коды выхода: `0` — все проверенные материалы прошли, `1` — есть заблокированные, `2` — ошибка чтения/структуры. Gate не публикует и не заменяет предполётные проверки паблишера.

## 4. Диагностика GitHub Actions

Публичный репозиторий, история запусков и логи доступны без передачи токенов:

- Общий список Actions: `https://github.com/Ilya-dux07/new-repository/actions`
- Telegram Publisher: `https://github.com/Ilya-dux07/new-repository/actions/workflows/telegram-publish-approved.yml`

Локально через git (без секретов):

```powershell
git fetch origin
git log origin/main --oneline -10 -- ai-content-factory-ru/publish/telegram-published-state.json
git log origin/main --oneline -10 -- ai-content-factory-ru/publish/telegram-queue.json
git diff origin/main -- ai-content-factory-ru/publish/telegram-queue.json ai-content-factory-ru/publish/telegram-published-state.json
```

Если `gh` CLI установлен и авторизован владельцем (не вставлять токен в команды/чат), можно использовать `gh run list --workflow=telegram-publish-approved.yml` и `gh run view <id> --log`.

### Как читать лог шага «Publish due approved posts»

| Строка в логе | Что означает |
|---|---|
| `NO_APPROVED_ITEMS: queue is empty` | Очередь пуста, публикаций нет; успех, секреты не требуются. |
| `BLOCKED: TELEGRAM_BOT_TOKEN is required/format is invalid` | Exit 2, API не вызывался. Проверить GitHub Secret `TELEGRAM_BOT_TOKEN`; значение не выводить. |
| `BLOCKED: TELEGRAM_CHANNEL_ID must be...` | Exit 2, API не вызывался. Проверить Variable/Secret `TELEGRAM_CHANNEL_ID`. |
| `BLOCKED: TELEGRAM_CHANNEL_USERNAME format is invalid` | Exit 2, API не вызывался. Проверить необязательную Variable username. |
| `NOT_DUE: <id> scheduled for <UTC>` | Слот ещё не наступил (`scheduled_at` в будущем). |
| `SKIP_DUPLICATE: <id>` | Уже есть подтверждённая запись в state; повтор не выполняется. |
| `SKIP_QUARANTINED: <id>; do not retry automatically` | Запись в карантине; нужна ручная проверка канала (см. troubleshooting). |
| `BLOCKED_*: <id>; no publication` | Элемент не прошёл guard; API не вызывался. Коды расшифрованы в [`architecture.md`](architecture.md) §4 и [`troubleshooting.md`](troubleshooting.md). |
| `BLOCKED_API: <id>: ...; no publication` | Telegram отклонил запрос (4xx/`ok:false` с кодом < 500); запись снята с pending, элемент можно повторить после исправления причины. |
| `PUBLISHED_API_ACCEPTED: <id> <url>` | Telegram вернул `message_id`; запись добавлена в state (`verification: "telegram_api_acknowledged"`). Для альбома URL ведёт на первое сообщение. |
| `SUMMARY: N newly published; M total recorded.` | Итог запуска. |
| `BLOCKED: <id>: ...; quarantined, do not retry automatically` | Неоднозначная отправка (сеть/5xx/сломанный ответ): элемент в карантине, запуск упал; не перезапускать вслепую. |
| `BLOCKED: <структурная ошибка>` | Ошибка JSON/элемента очереди; запуск остановлен. |

## 5. Проверка расписания

- Cron: `27 6 * * *` = 06:27 UTC = 09:27 Europe/Moscow (UTC+3 круглый год).
- **GitHub может задерживать плановые запуски на минуты и часы.** `scheduled_at` задаёт «не раньше чем», а не точную минуту выхода. Пропущенный слот выйдет при следующем успешном запуске; верхней границы «просрочки» нет.
- Если плановый запуск не появился в течение нескольких часов: проверить, что workflow не отключён, Actions работает и очередь не пуста. Не создавать второй cron и не менять расписание без решения владельца; при необходимости использовать ручной `workflow_dispatch`.
- VK-паблишер работает по своему cron `17 6 * * *` (09:17 МСК) и не затрагивается Telegram-контуром.

## 6. Безопасный ручной запуск публикации

Только через существующий workflow, без второго расписания:

1. GitHub UI → Actions → **Telegram — scheduled approved posts** → **Run workflow** → ветка `main` → Run workflow.
2. Или push изменения `ai-content-factory-ru/publish/telegram-queue.json` (только когда владелец намерен опубликовать наступившие готовые элементы).

**Осторожно:** `workflow_dispatch` и push очереди при непустой очереди и наступивших `scheduled_at` реально публикуют сообщения в Telegram. Перед запуском выполните `python -m factory.telegram_diagnostics` и убедитесь, что среди `due_ready` нет неожиданных элементов. Если запуск инициирует агент, сначала нужно разрешение владельца в текущей сессии OpenCode с проверкой кодового слова по глобальным правилам.

Что нельзя делать:

- запускать `factory.telegram_publisher` локально с реальными `TELEGRAM_BOT_TOKEN` / `TELEGRAM_CHANNEL_ID`;
- вызывать Telegram Bot API из тестов, скриптов-проб или вручную от имени агента без разрешения владельца;
- создавать отдельный workflow/скрипт с расписанием;
- менять очередь ради проверки, если не готовы к публикации;
- вставлять токен в чат, логи, файлы репозитория или команды.

## 7. Как убедиться, что пост вышел

1. В логе запуска есть `PUBLISHED_API_ACCEPTED: <id> <url>` и `SUMMARY: N newly published`.
2. В `origin/main` появился коммит бота `chore(telegram): persist verified publication state` с записью в `publish/telegram-published-state.json` (`message_id`, `url`, `verification: "telegram_api_acknowledged"`, при необходимости `message_ids` для альбома).
3. Владелец открывает канал и визуально подтверждает пост/опрос/альбом. Для числового id без публичного username URL будет `https://t.me/c/...` — он открывается у участников канала; при необходимости используйте `message_id`.
4. Для опроса убедитесь, что Telegram показывает нативный опрос, а не текст: в state `format: "telegram_poll"`, `method: "sendPoll"`.
5. Если в логе `BLOCKED_API` или `quarantined`, см. [`troubleshooting.md`](troubleshooting.md).

## 8. Регламент после любых изменений

1. Запустить `py_compile`, Telegram-тесты и `factory.telegram_diagnostics`.
2. Проверить тестовый Telegram-план через `factory.telegram_content`; при изменении текстов — `humanizer_check.py --quiet` до `OK`.
3. Запустить полный набор тестов (в CI он идёт с `requirements.txt`).
4. Проверить `git diff` и `git status`: в коммит не попали секреты, `.env`, токены, временные файлы и чужие правки; VK production-файлы не изменены.
5. Помнить: push в `docs/**`, `tests/**`, `factory/**`, `data/**` запускает `ai-content-factory.yml`; изменение только `publish/telegram-queue.json` запускает Telegram-паблишер. Изменение state само по себе не запускает паблишер (path filter только очередь).
