# Telegram Publisher — настройка канала и GitHub

Инструкция для владельца: что нужно подготовить один раз, чтобы scheduled workflow `telegram-publish-approved.yml` мог публиковать материалы в Telegram-канал.

> Это отдельный контур публикации в **канал**. Существующий [Telegram control bot](../telegram-control-bot.md) — приватный пульт для команд по VK-контуру; его секреты и настройки не используются Telegram Publisher.

## 1. Что должно быть готово в Telegram

1. **Канал существует.** Подойдёт публичный канал с username (`@my_channel`) или приватный канал с числовым id (`-100...`). Не создавайте новый аккаунт Telegram ради публикации: используется существующий канал проекта.
2. **Бот создан через `@BotFather`.** Для публикации нужен только токен бота. Токен — секрет: не пересылайте его в чат, не сохраняйте в файлы репозитория, `.env`, заметки или скриншоты.
3. **Бот добавлен администратором канала.** В настройках канала → «Администраторы» → добавить бота и выдать право **«Публикация сообщений»** (`Post messages`). Для штатной работы достаточно права публикации; права на изменение профиля канала, удаление сообщений и управление участниками не нужны. Если бот не администратор, Telegram вернёт ошибку прав (обычно `403`/`400`).
4. **Определён идентификатор канала для `TELEGRAM_CHANNEL_ID`:**
   - для публичного канала удобнее всего `@username` (например, `@ai_training_factory`);
   - для приватного канала — числовой id вида `-1001234567890` (бот должен быть администратором; id можно посмотреть в клиенте Telegram или через доверенный инструмент владельца, не пересылая токен в OpenCode);
   - если используется числовой id, для ссылок в state полезно задать `TELEGRAM_CHANNEL_USERNAME` (публичный username канала без `@`). Без него URL будет приватным `https://t.me/c/...`.

Проверьте формат: `TELEGRAM_CHANNEL_ID` должен быть `@username` (5–32 символа, буквы/цифры/подчёркивание) или числом, начинающимся с `-100`.

## 2. GitHub Secrets и Variables

Репозиторий: `Ilya-dux07/new-repository` (GitHub → Settings → Secrets and variables → Actions).

| Имя | Где хранить | Обязательность | Назначение |
|---|---|---|---|
| `TELEGRAM_BOT_TOKEN` | **Secret** | да | Токен бота-администратора канала. Используется только в workflow и не попадает в репозиторий. |
| `TELEGRAM_CHANNEL_ID` | **Variable** (рекомендуется) или Secret (fallback) | да | `@username` канала или числовой `-100...`. Workflow читает `vars.TELEGRAM_CHANNEL_ID`, при отсутствии — `secrets.TELEGRAM_CHANNEL_ID`. |
| `TELEGRAM_CHANNEL_USERNAME` | **Variable** | нет | Публичный username канала без `@` для формирования ссылок `https://t.me/<username>/<message_id>`, если `TELEGRAM_CHANNEL_ID` задан числом. |
| `GITHUB_TOKEN` | встроенный | — | Не настраивается вручную. Workflow запрашивает `contents: write`, чтобы коммитить `telegram-published-state.json` от `github-actions[bot]`. |

Правила:

- Значения `TELEGRAM_BOT_TOKEN` и `TELEGRAM_CHANNEL_ID` нельзя вставлять в документацию, тесты, логи, отчёты и коммиты.
- Не используйте `TELEGRAM_BOT_TOKEN` из Telegram-пульта VK: у пульта свой бот и свои Cloudflare-секреты. Для публикации в канал нужен бот, который является администратором этого канала.
- Дополнительные Personal Access Tokens, платные API, рассылки `allow_paid_broadcast` и сторонние сервисы не нужны. Бюджет — 0 ₽: Telegram Bot API и GitHub Actions в рамках бесплатного лимита.
- Если GitHub-организация ограничивает права `GITHUB_TOKEN`, владелец разрешает Actions доступ на запись (Settings → Actions → General → Workflow permissions) или эквивалентную политику репозитория. Не выдавайте лишние права.

## 3. Workflow и файлы

После попадания файлов в `main` должны существовать:

- `.github/workflows/telegram-publish-approved.yml` — единственный production-паблишер Telegram-канала;
- `ai-content-factory-ru/publish/telegram-queue.json` — пустая очередь `{"items": []}` до добавления готовых материалов;
- `ai-content-factory-ru/publish/telegram-published-state.json` — начальный state `{"published": {}}`;
- код `factory/telegram_publisher.py`, `factory/telegram_diagnostics.py`, `factory/telegram_content.py` и тесты `tests/test_telegram_*.py`.

Workflow запускается:

- по `schedule`: `27 6 * * *` UTC = **09:27 МСК** (на 10 минут позже VK-паблишера, чтобы не пересекаться);
- по `push` только при изменении `ai-content-factory-ru/publish/telegram-queue.json`;
- вручную через `workflow_dispatch`.

Особенности:

- `concurrency.group: telegram-approved-publisher`, `cancel-in-progress: false` — одновременные запуски не пересекаются.
- Шаг сохранения state выполняется с `if: always()`, чтобы зафиксировать подтверждённые и карантинные записи даже при ошибке публикации.
- Пустая очередь завершается сообщением `NO_APPROVED_ITEMS` и не требует секретов; это безопасный способ проверить, что workflow запускается.
- **Push в `telegram-queue.json` с уже наступившими готовыми элементами сразу запускает публикацию.** Перед push проверьте очередь диагностикой и убедитесь, что публиковать эти элементы сейчас можно.

## 4. Порядок первого включения

1. Владелец создаёт/выбирает канал, добавляет бота-администратора с правом публикации.
2. Владелец добавляет `TELEGRAM_BOT_TOKEN` (Secret), `TELEGRAM_CHANNEL_ID` (Variable), при необходимости `TELEGRAM_CHANNEL_USERNAME` (Variable).
3. Убедиться, что в `publish/telegram-queue.json` нет неожиданных `due_ready` элементов (на старте очередь пуста).
4. Запушить подготовленные файлы Telegram-контура в `main` или запустить workflow вручную на пустой очереди. Ожидаемый результат: `NO_APPROVED_ITEMS`, зелёный job, никаких сообщений в Telegram.
5. Проверить доступность канала и бота можно только реальной публикацией: первым штатным материалом после проверки очереди. Если Telegram вернёт `403`/`400`, исправить права бота/`TELEGRAM_CHANNEL_ID` по [troubleshooting.md](troubleshooting.md), не меняя секреты в чате.
6. Любые реальные действия в Telegram, которые выполняет агент (а не владелец), требуют разрешения владельца в текущей сессии OpenCode с проверкой кодового слова по глобальным правилам. Сам scheduled workflow работает автономно с секретами, которые владелец настроил в GitHub.

## 5. Чего не делать

- Не публиковать `test_only`-материалы в production-очередь: паблишер блокирует их, а тестовые планы должны оставаться в `data/telegram-plans/`.
- Не запускать `python -m factory.telegram_publisher` локально с реальными `TELEGRAM_BOT_TOKEN`/`TELEGRAM_CHANNEL_ID` — реальные отправки должны идти только через GitHub Actions.
- Не создавать второй Telegram-паблишер, второй cron или обходной workflow: расписание и дедупликация должны быть одни.
- Не менять VK workflow, `publish/vk-queue.json`, `publish/vk-published-state.json` и VK-секреты ради Telegram.
- Не передавать токен бота в OpenCode, Notion, Telegram-чат, логи и коммиты.
