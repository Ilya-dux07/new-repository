# Telegram Publisher — управление очередью

Очередь публикаций: `ai-content-factory-ru/publish/telegram-queue.json`.
История публикаций и карантина: `ai-content-factory-ru/publish/telegram-published-state.json`.
Production-паблишер GitHub Actions: `.github/workflows/telegram-publish-approved.yml`.

> Это очередь Telegram-канала, а не VK. Файлы `publish/vk-queue.json` и `publish/vk-published-state.json` относятся к отдельному VK-контуру и не изменяются.

## 1. Кто и что может менять

- **Владелец** (напрямую или через агента по своему указанию) настраивает контур, добавляет материалы в очередь, правит текст/расписание и флаги.
- **Агент (OpenCode)** готовит, проверяет через `factory.telegram_content` и хуманайзер и ставит в расписание штатный контент после прохождения редакторского контроля, без отдельного запроса одобрения на каждый материал. Флаги `approved_by_owner` и `quality_gate_passed` — техническая отметка готовности после проверок. Тестовые материалы (`test_only`) в production-очередь не добавляются, пока владелец прямо не попросит перевести их в рабочий план.
- **Telegram control bot** (приватный пульт VK) эту очередь не читает и не редактирует.
- **State** (`telegram-published-state.json`) — append-only журнал паблишера. Вручную править только в аварийной процедуре (см. [troubleshooting.md](troubleshooting.md)), с явного согласия владельца.
- **До подтверждения канала, бота-администратора и GitHub Secrets/Variables** реальные `approved`-элементы в очередь не добавляются: сначала безопасный запуск на пустой очереди (см. [setup.md](setup.md)).

## 2. Общие поля элемента очереди

```json
{
  "id": "tg-ai-practice-example-2027-01-03",
  "title": "Короткий заголовок для диагностики",
  "status": "approved",
  "approved_by_owner": true,
  "quality_gate_passed": true,
  "scheduled_at": "2027-01-03T09:27:00+03:00",
  "format": "telegram_post",
  "text": "Полный текст поста…",
  "sources": [
    "https://example.com/official-doc"
  ],
  "notion_page_id": "опционально"
}
```

| Поле | Обязательно | Требование |
|---|---|---|
| `id` | да | Непустая стабильная строка, уникальна навсегда. Формат проекта: `tg-<тема>-<YYYY-MM-DD>`. |
| `status` | да | Строго `"approved"` для публикации; иное значение (включая `"test_only"`) блокирует элемент. |
| `approved_by_owner` | да | Строго булево `true` (не `"true"`). Техническая отметка готовности после проверок, не запрос одобрения. |
| `quality_gate_passed` | да | Строго булево `true` (не `"true"`). Техническая отметка пройденных проверок. |
| `scheduled_at` | да | ISO-8601 с явным поясом, например `2027-01-03T09:27:00+03:00`. Без пояса — `BLOCKED_SCHEDULE`. |
| `format` | да (рекомендуется указывать явно) | `telegram_post` или `telegram_poll`; при отсутствии трактуется как `telegram_post`. |
| `text` | да | Строка. Для `telegram_post` — текст/подпись; для `telegram_poll` — описание опроса (может быть пустым технически, но редакторский gate требует 300–1024 символа). |
| `sources` | да | Непустой массив строк; каждая начинается с `https://` и длиннее 10 символов. В сообщение не отправляется. |
| `title` | нет | Только для диагностики; в Telegram не отправляется. |
| `publication_mode` | нет | Не должен быть из `test_only`, `draft_test_only`, `draft`, `draft_preparation`, `owner_review`, `test`. |
| `test_only` | нет | Должен отсутствовать или быть `false`; иначе `BLOCKED_TEST_ONLY`. |
| `notion_page_id` | нет | Метаданные, паблишер не использует. |

Общие необязательные флаги (только булевы `true`/`false`, иначе `BLOCKED_OPTIONS`):

- `parse_mode` — только `"HTML"` или отсутствие/`null`/`"none"`. MarkdownV2 и прочие режимы блокируются (`BLOCKED_PARSE_MODE`).
- `disable_notification`, `protect_content` — передаются в поддерживающие методы.
- `disable_web_page_preview` — для текстового поста превращается в `link_preview_options: {"is_disabled": true}`.

## 3. Формат `telegram_post`

### 3.1. Только текст

```json
{
  "id": "tg-post-2027-01-05-example",
  "title": "Заголовок",
  "status": "approved",
  "approved_by_owner": true,
  "quality_gate_passed": true,
  "scheduled_at": "2027-01-05T09:27:00+03:00",
  "format": "telegram_post",
  "text": "Текст поста…",
  "sources": ["https://example.com/doc"]
}
```

- Метод: `sendMessage`.
- Технический лимит Telegram: 1–4096 символов (UTF-16 code units). Редакторский gate проекта: 300–2200 символов.
- `images` отсутствует или пустой список.

### 3.2. Одно изображение

```json
{
  "id": "tg-photo-2027-01-06-example",
  "title": "Пост с одной картинкой",
  "status": "approved",
  "approved_by_owner": true,
  "quality_gate_passed": true,
  "scheduled_at": "2027-01-06T09:27:00+03:00",
  "format": "telegram_post",
  "text": "Подпись к изображению…",
  "images": ["data/telegram-plans/media/example.png"],
  "sources": ["https://example.com/doc"]
}
```

- Метод: `sendPhoto` (multipart/form-data).
- `text` уходит как `caption`, лимит 0–1024 символа.

### 3.3. Альбом (2–10 изображений)

```json
{
  "id": "tg-album-2027-01-07-example",
  "title": "Пост-альбом",
  "status": "approved",
  "approved_by_owner": true,
  "quality_gate_passed": true,
  "scheduled_at": "2027-01-07T09:27:00+03:00",
  "format": "telegram_post",
  "text": "Подпись к альбому…",
  "images": [
    "data/telegram-plans/media/slide1.png",
    "data/telegram-plans/media/slide2.png"
  ],
  "sources": ["https://example.com/doc"]
}
```

- Метод: `sendMediaGroup`; подпись (`text`) и `parse_mode` передаются только у первого элемента.
- В state сохраняются `message_id` первого сообщения, `url` на него и `message_ids` всех сообщений.
- Технический лимит Bot API — 10 изображений; **редакционный стандарт проекта — до 3 изображений** (карусель), gate блокирует больше 3.

Требования к `images` (проверяются и паблишером, и gate):

- массив относительных путей внутри `ai-content-factory-ru/` (абсолютные пути и выход за пределы каталога запрещены);
- форматы JPG/JPEG, PNG, WEBP;
- файл существует, не пустой, не больше 10 MB;
- сигнатура и размеры читаются без внешних зависимостей;
- сумма ширины и высоты ≤ 10000 px; соотношение сторон ≤ 20:1;
- для `telegram_post` до 10 файлов, для `telegram_poll` изображения запрещены.

## 4. Формат `telegram_poll`

```json
{
  "id": "tg-poll-2027-01-06-example",
  "title": "Опрос про запросы к ИИ",
  "status": "approved",
  "approved_by_owner": true,
  "quality_gate_passed": true,
  "scheduled_at": "2027-01-06T09:27:00+03:00",
  "format": "telegram_poll",
  "text": "Описание опроса: зачем он нужен и как участвовать…",
  "poll": {
    "question": "Что чаще всего забываете указать в запросе к ИИ?",
    "options": ["Тон", "Формат ответа", "Аудиторию", "Ограничения"],
    "type": "regular",
    "is_anonymous": true,
    "allows_multiple_answers": false,
    "allows_revoting": false,
    "shuffle_options": false,
    "open_period": 86400
  },
  "sources": ["https://example.com/doc"]
}
```

- Метод: `sendPoll`, нативный опрос Telegram.
- Описание берётся из верхнеуровневого `text`: 0–1024 символа (редакторский gate: 300–1024).
- `poll` — объект; неизвестные поля блокируются (`BLOCKED_POLL`).
- `poll.question`: 1–300 символов.
- `poll.options`: 1–12 вариантов; каждый строка или `{"text": "..."}`; 1–100 символов.
- `poll.type`: `regular` (по умолчанию) или `quiz`.
- Для `quiz`: `poll.correct_option_ids` — непустой строго возрастающий список 0-based индексов вариантов; `poll.explanation` — только для quiz, до 200 символов и не более 2 переносов строк.
- `poll.open_period`: целое 5–2628000 секунд. `poll.close_date`: Unix-время на 5–2628000 секунд в будущем относительно запуска. Одновременно задавать оба нельзя.
- Булевы настройки: `is_anonymous`, `allows_multiple_answers`, `allows_revoting`, `shuffle_options`, `members_only` — только `true`/`false`.
- Изображения к опросу не поддерживаются; `images` должен отсутствовать или быть пустым.
- `parse_mode` (только `HTML`) применяется к `description` и `explanation` (`description_parse_mode`, `explanation_parse_mode`); к `question` разметка не применяется.

## 5. Предполётная проверка перед изменением очереди

1. Материал прошёл редакторский контроль по [editorial-quality-gate.md](../editorial-quality-gate.md) и [factory/telegram_content.py](../../../factory/telegram_content.py): рубрика, карточка публикации, HTTPS-источники, хуманайзер, лимиты Telegram, запрет видео.
2. `id` новый и не встречается ни в очереди, ни в state (проверьте диагностикой).
3. `scheduled_at` содержит явный пояс; стандартный слот — `09:27:00+03:00` (вторник/четверг/суббота для VK-ритма; для Telegram-канала допустим свой согласованный ритм).
4. `sources` — непустой список HTTPS-ссылок.
5. Для изображений: файлы лежат в репозитории, проходят проверки размеров/формата.
6. `python -m factory.telegram_diagnostics` показывает для нового элемента `not_due` (или `due_ready`, если публикация должна случиться при ближайшем запуске) и не показывает неожиданных `due_ready` у других элементов.
7. `python -m factory.telegram_content data\telegram-plans\<план>.json` возвращает `[OK]` для тестового плана.

## 6. Добавление нового материала

1. Сначала подготовьте черновик в `data/telegram-plans/` (или отдельном временном файле) и прогоните редакторский gate:

```powershell
cd ai-content-factory-ru
C:\PashokAI\.venv\Scripts\python.exe -X utf8 -m factory.telegram_content data\telegram-plans\2026-12-30_test.json
```

Для текстов дополнительно:

```powershell
C:\PashokAI\.venv\Scripts\python.exe -X utf8 C:\Users\ADMIN\vk_agent\humanizer_check.py <файл-с-текстом> --quiet
```

2. Внесите готовый элемент в массив `items` файла `publish/telegram-queue.json` (UTF-8, отступы 2 пробела, без комментариев и висячих запятых). Уберите тестовые маркеры (`test_only`, `publication_mode: test_only`), поставьте `status: "approved"`, `approved_by_owner: true`, `quality_gate_passed: true` только после прохождения всех проверок.
3. Проверьте JSON и диагностику:

```powershell
cd ai-content-factory-ru
C:\PashokAI\.venv\Scripts\python.exe -X utf8 -m json.tool publish\telegram-queue.json > $null
C:\PashokAI\.venv\Scripts\python.exe -X utf8 -m factory.telegram_diagnostics
C:\PashokAI\.venv\Scripts\python.exe -X utf8 -m unittest discover -s tests -p "test_telegram_*.py" -v
```

4. Закоммитьте только нужные файлы:

```powershell
git add ai-content-factory-ru/publish/telegram-queue.json
git commit -m "content(telegram): queue <id>"
```

5. **Перед push проверьте, нет ли уже наступивших неопубликованных approved-элементов.** Push в `main`, затрагивающий `telegram-queue.json`, автоматически запускает `telegram-publish-approved.yml`: все `due_ready` элементы будут опубликованы немедленно (это штатное поведение). Если публиковать их сейчас нельзя или канал/секреты не настроены — не пушьте очередь.
6. После push откройте Actions и убедитесь, что запуск по коммиту завершился успешно; для нового будущего поста в логе будет `NOT_DUE`.
7. Материал с `scheduled_at` в будущем НЕ выйдет сразу; он выйдет в ближайший успешный запуск после наступления времени (cron или ручной dispatch).

## 7. Изменение, перенос или отмена запланированного материала

- **Перенести будущий материал:** измените `scheduled_at` на новый слот с поясом. Push запустит workflow, но при будущем времени элемент получит `NOT_DUE`.
- **Снять с публикации:** поменяйте `status` на `"draft"`/`"hold"` и/или `approved_by_owner` на `false`. Элемент останется в очереди и будет блокироваться `BLOCKED_UNAPPROVED`. **Не удаляйте элемент и не меняйте его `id`**, если он уже мог быть опубликован.
- **Срочно остановить уже наступивший, но ещё не опубликованный материал:** до следующего запуска измените флаги/расписание в очереди; помните, что сам push тоже запускает workflow — правка должна быть сделана до push. Если `id` уже в state — он не будет отправлен повторно; редактирование очереди этого не отменит.
- **Опубликованный материал:** не трогать его `id`; текст в очереди можно не менять (он уже не отправляется). Для нового текста создавайте новый `id`.
- **Исправить опечатку в опубликованном посте/опросе:** автоматического редактирования и удаления нет; правка вручную в Telegram или новый материал с новым `id`. Опрос, уже запущенный в канале, отредактировать нельзя.

## 8. Изображения и обложки

- `telegram_post` поддерживает текст, одно фото или альбом 2–10 фото (проектный стандарт — до 3).
- Файлы должны лежать внутри `ai-content-factory-ru/` и быть добавлены в git до push очереди: workflow клонирует репозиторий и читает изображения из рабочей копии. Если файл не закоммичен, элемент получит `BLOCKED_MEDIA` (`does not exist`).
- Для одного изображения используйте `images` длиной 1; для альбома — 2–10 путей. Подпись общая (`text`), не более 1024 символов.
- Нативный опрос изображений не поддерживает; попытка добавить `images` или `cover_required: true`/`carousel_slides` в карточку опроса блокируется.
- Видео, клипы, GIF-анимации и видеосценарии в Telegram-контур не входят.

## 9. Что делать после публикации

1. Проверить в `origin/main` коммит state `chore(telegram): persist verified publication state` и запись с `message_id`, `url`, `verification: "telegram_api_acknowledged"`, `method`, `format`, `media`.
2. Владелец открывает канал и визуально подтверждает пост/альбом/опрос.
3. Не удалять элемент из очереди и запись из state — это история и защита от дублей.
4. Если в логе `BLOCKED_API`, карантин или ошибка — см. [troubleshooting.md](troubleshooting.md).

## 10. Частые ошибки при ручной правке очереди

- `quality_gate_passed: "true"` / `approved_by_owner: "true"` (строки вместо булева) → блокировка (`BLOCKED_QUALITY_GATE` / `BLOCKED_UNAPPROVED`).
- `scheduled_at` без `+03:00` → `BLOCKED_SCHEDULE`.
- `sources: ["http://..."]` → `BLOCKED_SOURCES`.
- Дублирующийся `id` (скопировали старый элемент) → новый материал молча пропустится как `SKIP_DUPLICATE`.
- Остались `test_only: true` или `publication_mode: "test_only"` → `BLOCKED_TEST_ONLY`.
- Забыли `test_only: false` при копировании тестового плана → `BLOCKED_TEST_ONLY`.
- Для опроса указали `images` или `cover_required: true` → `BLOCKED_MEDIA` / ошибка gate.
- В `poll` лишнее поле (например, `parse_mode` внутри `poll`) → `BLOCKED_POLL` (неизвестное поле).
- Текст поста/опроса с `—`, `ё`, markdown или ссылкой `[текст](url)` → блокирует редакторский gate/хуманайзер.
- Удаление/переименование state-файла → потеря защиты от дублей; не делать.
