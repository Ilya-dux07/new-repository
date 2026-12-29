# VK Publisher — запуск и диагностика

Инструкция для владельца и coding agents (OpenCode и др.). Все команды ниже безопасны: они не вызывают VK API и не публикуют посты. Реальный паблишер запускается только GitHub Actions.

## 1. Локальная проверка без секретов

Рабочий каталог: `ai-content-factory-ru/`.

```powershell
# 1. Синтаксис Python
python -m py_compile factory/vk_publisher.py factory/vk_diagnostics.py

# 2. Тесты VK Publisher (mock API, реальные вызовы запрещены)
python -m unittest discover -s tests -p "test_vk_publisher.py" -v

# 3. Тесты диагностики
python -m unittest discover -s tests -p "test_vk_diagnostics.py" -v

# 4. Все тесты проекта (в CI также ставится cairosvg из requirements.txt)
python -m unittest discover -s tests -v

# 5. Read-only диагностика очереди и состояния
python -m factory.vk_diagnostics
python -m factory.vk_diagnostics --json
```

Локально `VK_GROUP_TOKEN`/`VK_GROUP_ID` обычно отсутствуют — это нормально. Диагностика покажет `VK_GROUP_TOKEN отсутствует`, но продолжит анализ очереди и state. **Не запускайте** `python -m factory.vk_publisher` локально: при наличии переменных окружения он выполнит настоящий `wall.post`.

## 2. Что показывает `vk_diagnostics`

Файл: `factory/vk_diagnostics.py`. Он повторяет предполётные проверки паблишера и помечает каждый элемент очереди:

| Решение | Значение |
|---|---|
| `due_ready` (`ГОТОВ К ПУБЛИКАЦИИ`) | Все проверки пройдены, `scheduled_at <= now`; будет опубликован при следующем запуске workflow (если секреты на месте). |
| `not_due` (`НЕ НАСТУПИЛ СРОК`) | Валиден, но время ещё не наступило. |
| `blocked` (`ЗАБЛОКИРОВАН`) | Один или несколько guard-кодов: `BLOCKED_UNAPPROVED`, `BLOCKED_QUALITY_GATE`, `BLOCKED_EMPTY_TEXT`, `BLOCKED_SOURCES`, `BLOCKED_SCHEDULE`, `BLOCKED_COVER_TOKEN`. |
| `published` (`ОПУБЛИКОВАН`) | `id` есть в `state.published`, запись содержит `post_id`. В выводе — URL. |
| `quarantined` (`КАРАНТИН`) | `id` есть в state, но `post_id: null` (например, неоднозначная публикация). Повторно не отправляется. |

Дополнительно выводятся: наличие `VK_GROUP_TOKEN` (только факт, не значение), корректность `VK_GROUP_ID`, ближайший неопубликованный слот, счётчики, ошибки структуры (`QUEUE_ITEM_NO_ID`, `QUEUE_ITEM_NOT_OBJECT`). При невалидном JSON диагностика возвращает код 2.

## 3. Диагностика production-системы (GitHub Actions)

Публичный репозиторий, поэтому история запусков и логи доступны без передачи токенов:

- Общий список Actions: `https://github.com/Ilya-dux07/new-repository/actions`
- VK Publisher: `https://github.com/Ilya-dux07/new-repository/actions/workflows/vk-publish-approved.yml`
- Проверка соединения: `https://github.com/Ilya-dux07/new-repository/actions/workflows/vk-connection-check.yml`

Локально через git (без секретов):

```powershell
git fetch origin
git log origin/main --oneline -10 -- ai-content-factory-ru/publish/vk-published-state.json
git log origin/main --oneline -10 -- ai-content-factory-ru/publish/vk-queue.json
git diff origin/main -- ai-content-factory-ru/publish/vk-queue.json ai-content-factory-ru/publish/vk-published-state.json
```

Если `gh` CLI установлен и авторизован владельцем (не вставлять токен в команды/чат), можно использовать `gh run list --workflow=vk-publish-approved.yml` и `gh run view <id> --log`, но это необязательно.

### Как читать логи шага «Publish due approved posts»

| Строка в логе | Что означает |
|---|---|
| `NO_APPROVED_ITEMS: queue is empty` | Очередь пуста, публикаций нет; успех. |
| `BLOCKED: VK_GROUP_TOKEN is required` / `VK_GROUP_ID must be positive numeric` | Exit 2, API не вызывался. Проблема в Secrets/Variables; проверяет владелец в настройках репозитория. |
| `NOT_DUE: <id> scheduled for <UTC>` | Слот ещё не наступил (`scheduled_at` в будущем). |
| `SKIP_DUPLICATE: <id>` | Уже есть в state; повтор не выполняется. |
| `BLOCKED_UNAPPROVED` / `BLOCKED_QUALITY_GATE` / `BLOCKED_EMPTY_TEXT` / `BLOCKED_SOURCES` / `BLOCKED_SCHEDULE` / `BLOCKED_COVER_TOKEN` | Элемент не прошёл guard; API не вызывался. |
| `PUBLISHED_API_ACCEPTED: <id> https://vk.ru/wall-…` | `wall.post` вернул `post_id`; запись добавлена в state. |
| `SUMMARY: N newly published; M total recorded.` | Итог запуска. |
| `BLOCKED: wall.post: VK API …` / `network/HTTP failure` | Ошибка VK/сети; запуск упал. Действовать по troubleshooting, не повторять вслепую. |

## 4. Проверка расписания

- Cron: `17 6 * * *` = 06:17 UTC = 09:17 Europe/Moscow.
- В логе/списке запусков смотрите `createdAt` (UTC) и comparing его с 06:17 UTC. **GitHub может задерживать плановые запуски на часы** (наблюдалось 27–28.12.2026: старты в 13:27 и 16:50 UTC, посты вышли в 16:27 и 19:50 МСК).
- Если плановый запуск не появился в течение нескольких часов, проверьте: workflow не отключён (кнопка Disable не нажата), Actions работает, очередь не пуста. Не создавайте второй cron и не меняйте расписание — при необходимости используйте ручной `workflow_dispatch`.
- `scheduled_at` определяет «не раньше чем», а не точную минуту выхода. После задержки GitHub все просроченные элементы с наступившим временем выйдут в одном запуске.

## 5. Безопасный ручной запуск публикации

Только через существующий workflow, без второго расписания:

1. GitHub UI → Actions → **VK — scheduled approved text posts** → **Run workflow** → ветка `main` → Run workflow.
2. Или Telegram-пульт: команда `/publish` (Worker вызывает `workflow_dispatch` для того же workflow; посты от этого не публикуются мгновенно — только запускается проверка).
3. Или push изменения `publish/vk-queue.json`. **Осторожно:** это немедленно запускает workflow; все уже наступившие и прошедшие проверки неопубликованные элементы будут опубликованы. Перед push очереди выполните `python -m factory.vk_diagnostics`.

Что нельзя делать:
- запускать `factory.vk_publisher` локально с реальными `VK_GROUP_TOKEN`/`VK_GROUP_ID`;
- вызывать VK API/`wall.post` из тестов, скриптов-проб или вручную от имени OpenCode;
- создавать отдельный workflow/скрипт с расписанием;
- менять `vk-queue.json` ради проверки, если не готовы к запуску.

## 6. Как убедиться, что пост вышел

1. В логе запуска есть `PUBLISHED_API_ACCEPTED: <id> https://vk.ru/wall-…` и `SUMMARY: 1 newly published`.
2. В `origin/main` появился коммит бота `chore(vk): persist verified publication state` с записью в `publish/vk-published-state.json` (`post_id`, `url`, `verification: "wall.post_acknowledged"`).
3. Владелец открывает URL поста/стену сообщества и визуально подтверждает; при необходимости добавляет обложку вручную в редакторе VK.
4. `wall.getById` с токеном сообщества возвращает ошибку 27 — **не использовать** его для проверки и не добавлять обратно в код без официального решения VK.

## 7. Регламент после любых изменений

1. Запустить `py_compile`, тесты VK Publisher и диагностику.
2. Запустить полный набор тестов (в CI он идёт с установленным `requirements.txt`).
3. Проверить `git diff`: в коммит не попали секреты, `.env`, токены, временные файлы; производственные файлы (`vk_publisher.py`, workflow, очередь, state) не изменены без согласования.
4. После push в `main` убедиться, что workflow `ai-content-factory.yml` (если затронуты docs/tests) прошёл успешно; для изменений только в markdown/AGENTS/skills публикация VK не запускается, так как путь `vk-queue.json` не менялся.
