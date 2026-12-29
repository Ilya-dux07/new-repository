# VK Publisher — устранение ошибок и инцидентов

Перед любыми действиями:
1. Не вставляйте токены/секреты в чат, файлы, логи и команды.
2. Не запускайте `python -m factory.vk_publisher` локально с реальными переменными окружения.
3. Не делайте реальных вызовов `wall.post` для проверки.
4. Не отключайте и не меняйте расписание `vk-publish-approved.yml` без явного решения владельца.
5. После исправления запустите тесты и `python -m factory.vk_diagnostics`.

## 1. Быстрая диагностика по симптому

| Симптом | Где смотреть | Типовая причина |
|---|---|---|
| Пост не вышел в 09:17 МСК | Actions → `vk-publish-approved.yml`, время `createdAt` запуска | GitHub задержал cron (наблюдалось до 10+ часов) или очередь пуста/элемент `NOT_DUE`/заблокирован. |
| В логе `NOT_DUE` | Шаг «Publish due approved posts» | `scheduled_at` в будущем; ждать. |
| В логе `BLOCKED_UNAPPROVED` | Там же | `status != approved` или `approved_by_owner != true`. |
| В логе `BLOCKED_QUALITY_GATE` | Там же | `quality_gate_passed != true`. |
| В логе `BLOCKED_EMPTY_TEXT` | Там же | Пустой `text`. |
| В логе `BLOCKED_SOURCES` | Там же | `sources` пуст/не список/есть не-HTTPS. |
| В логе `BLOCKED_SCHEDULE` | Там же | Нет `scheduled_at`, не ISO-8601 или нет часового пояса. |
| В логе `BLOCKED_COVER_TOKEN` | Там же | У элемента есть `cover`, а workflow не передаёт `VK_USER_TOKEN`. |
| В логе `SKIP_DUPLICATE` | Там же | `id` уже есть в state; штатная защита от дубля. |
| В логе `BLOCKED: VK_GROUP_TOKEN is required` | Там же | Секрет `VK_GROUP_TOKEN` отсутствует/пустой; проверить Settings → Secrets. |
| В логе `BLOCKED: VK_GROUP_ID must be…` | Там же | Variable `VK_GROUP_ID` отсутствует/не число. |
| В логе `BLOCKED: wall.post: VK API …` | Там же | VK отклонил запрос; см. §3. |
| В логе `BLOCKED: wall.post: network/HTTP failure` или `wall.post returned no post_id` | Там же | **Неоднозначная публикация**; см. §2. |
| `DIAGNOSTICS_ERROR` | Локальный `python -m factory.vk_diagnostics` | Битая структура JSON очереди/state; чинить файл. |
| Job упал на шаге «Persist deduplication state» | Лог workflow | Коммит/push state не удался; см. §4. |
| Плановый запуск не появился | Actions workflow | Workflow отключён/сломан, или cron задерживается; не создавать второй cron. |

## 2. Неоднозначная публикация после `wall.post` (сетевая ошибка / нет `post_id`)

Признак: в логе `BLOCKED: wall.post: network/HTTP failure (…)` или `BLOCKED: wall.post returned no post_id`, `state` не содержит записи для этого `id`. Запрос мог дойти до VK и создать пост, а ответ потеряться.

**Запрещено:** сразу перезапускать workflow/`/publish` — возможен дубль.

Порядок действий (владелец):
1. Открыть стену сообщества VK и найти пост по тексту/времени. Не использовать `wall.getById` с токеном сообщества (ошибка 27).
2. **Пост есть:**
   - Если известен `post_id` (из URL `https://vk.ru/wall-244563382_<id>`), добавить в `publish/vk-published-state.json` запись под `published[<id>]`:
     ```json
     {
       "post_id": 123,
       "url": "https://vk.ru/wall-244563382_123",
       "published_at_unix": 1798500000,
       "scheduled_at": "<исходный scheduled_at>",
       "attachment": null,
       "verification": "manual_recovery_after_ambiguous_wall_post"
     }
     ```
   - Если `post_id` надёжно определить нельзя — внести карантинную запись:
     ```json
     {
       "post_id": null,
       "url": null,
       "submission_status": "ambiguous wall.post network result; post found manually; do not retry automatically",
       "published_at_unix": 1798500000,
       "scheduled_at": "<исходный scheduled_at>",
       "attachment": null
     }
     ```
   - Закоммитить state в `main`. Push state сам по себе **не** запускает паблишер (path filter только `vk-queue.json`).
3. **Поста точно нет:** можно повторить запуск через Actions → Run workflow (или Telegram `/publish`) / дождаться cron. Элемент остался `due_ready`.
4. Зафиксировать инцидент в отчёте/памяти (без секретов).

## 3. Ошибки VK API в логе

Формат: `BLOCKED: wall.post: VK API <код>: <сообщение>`.

| Код/сообщение | Вероятная причина | Действия |
|---|---|---|
| `5` User authorization failed | `VK_GROUP_TOKEN` недействителен/отозван/не тот токен | Владелец обновляет GitHub Secret безопасным способом. Не пересылать токен в чат и не хранить в файлах репозитория. |
| `15` Access denied | У токена нет прав администратора/публикации в сообществе | Проверить права токена и роль в сообществе; не подменять токен обходными путями. |
| `27` Group authorization failed / метод недоступен | Метод не поддерживается токеном сообщества (исторически `wall.getById`, `photos.*`) | Не возвращать `wall.getById`; не использовать обходы OAuth/сторонние токены. Для текстовых постов `wall.post` работает. |
| `100` One of the parameters is invalid | Некорректный `owner_id`/текст/параметры | Проверить `VK_GROUP_ID`, текст поста; повторить после исправления. |
| `6`, `9`, `10` (too many requests / flood / internal) | Временная ошибка/лимит | Выждать и повторить запуск, предварительно убедившись, что пост не появился в VK (VK вернул ошибку, но проверка не помешает). |
| `wall.post returned no post_id` | VK ответил без `post_id` | См. §2 как неоднозначную публикацию. |

## 4. State не закоммичен после публикации / job упал на сохранении state

Признак: в логе есть `PUBLISHED_API_ACCEPTED`, но коммита `chore(vk): persist verified publication state` в `origin/main` нет, либо job упал на шаге `Persist deduplication state` / `git push`.

Риск: следующий запуск не увидит запись в state и попытается опубликовать тот же `id` повторно.

Порядок действий:
1. Срочно проверить лог: какие `id` получили `PUBLISHED_API_ACCEPTED` (URL содержит `post_id`).
2. Проверить `origin/main`: есть ли эти записи в `vk-published-state.json`.
3. Если записей нет — владелец вносит их вручную в state (с `verification: "manual_state_recovery"` или фактическим `wall.post_acknowledged`, если публикация подтверждена логом) и коммитит в `main`. До этого момента не запускать новые публикации (в т.ч. не пушьте очередь и не вызывайте `/publish`); при необходимости владелец временно приостанавливает расписание в GitHub Settings как аварийную меру.
4. Выяснить причину сбоя push (конфликт с параллельным коммитом, права, branch protection). Не отключать защиту ветки без согласования.

## 5. Публикация нескольких due-элементов и падение на середине

`publish()` пишет state после каждого успешного элемента, но workflow коммитит state только при успехе всего job (`if: success()`). Если в одном запуске первый элемент опубликован, а второй упал:

1. В логе найти строки `PUBLISHED_API_ACCEPTED` до падения.
2. Проверить `origin/main`: state может не содержать этих записей.
3. Владелец вручную добавляет записи по опубликованным `id` в state и коммитит, **до** следующего запуска; затем разбирается с упавшим элементом по §2/§3.
4. Это известное ограничение текущего workflow; исправление (коммит state при `always()`/частичном успехе) — изменение производственной логики, требует отдельного согласования.

## 6. Ошибки структуры очереди/state

- `BLOCKED: Queue item has no stable id` — элемент без `id`; паблишер абортит весь запуск на этом элементе (элементы до него могли успеть опубликоваться и попасть в state на диске, но не в коммит — см. §5). Исправить JSON очереди; проверить, не было ли частичной публикации.
- `json.decoder.JSONDecodeError` / `DIAGNOSTICS_ERROR` — битый JSON. Fail-closed: ничего не публикуется. Починить локально:
  ```powershell
  cd ai-content-factory-ru
  python -m json.tool publish/vk-queue.json > $null
  python -m json.tool publish/vk-published-state.json > $null
  python -m factory.vk_diagnostics
  ```
- `vk-queue.json: items must be a list` — `items` не массив; исправить по схеме из [queue-management.md](queue-management.md).
- Отсутствующий `vk-queue.json` трактуется как пустая очередь (`NO_APPROVED_ITEMS`) — не удалять файл намеренно.
- Отсутствующий state трактуется как пустой словарь — потеря защиты от дублей; **никогда не удалять state**.

## 7. Проблемы расписания и ручного запуска

- **Плановый запуск задержался на часы** — штатное поведение GitHub Actions (наблюдения в architecture.md §5). Не менять cron, не создавать дублирующий workflow. Посты выйдут при первом успешном запуске после `scheduled_at`; фактические `published_at_unix` могут отличаться от слота.
- **Нужно опубликовать наступившие посты сейчас** — Actions → `vk-publish-approved.yml` → Run workflow (`main`) или Telegram `/publish`. Проверки и дедупликация сохраняются.
- **Нужно проверить подключение VK без публикации** — Actions → `vk-connection-check.yml` → Run workflow. Он вызывает только `groups.getById`.
- **Workflow отключён** — включает владелец в GitHub Settings; не пересоздавать workflow-файл с другим именем и не добавлять второй cron.

## 8. Обложки / изображения

`BLOCKED_COVER_TOKEN` — ожидаемо при нынешней схеме: `vk-publish-approved.yml` не передаёт `VK_USER_TOKEN`, а фото-upload с токеном сообщества возвращает ошибку 27. Решение: убрать `cover` из элемента очереди и добавить превью вручную в редакторе VK после публикации. Не пытаться обойти VK ID/OAuth, не подставлять client secret в `VK_USER_TOKEN`, не использовать сторонние генераторы токенов.

## 9. Случайное изменение legacy-файлов

- `publish/first-vk-post.json` + workflow `vk-publish-first-text-post.yml` — одноразовый legacy-паблишер без state. Любой push изменения `first-vk-post.json` в `main` публикует пост заново. Не редактировать этот файл; при случайном коммите — отменить до push/смержить реверт и проверить стену VK.
- Probe-workflow (`vk-public-rss-probe`, `vk-to-dzen-rss-probe`, `vk-photo-upload-probe`) запускаются только своими файлами/dispatch и не публикуют посты. Не менять их без необходимости.

## 10. Когда останавливаться и звать владельца

Немедленно остановить дальнейшие запуски и запросить решение владельца, если:
- опубликованный пост мог быть создан дважды или state не синхронизирован (§2, §4, §5);
- требуется изменить производственный код, workflow, расписание, права/секреты или `VK_GROUP_ID`;
- VK вернул ошибку, для которой нет однозначного безопасного действия;
- нужно вернуть `wall.getById`, изменить фото-upload или OAuth-схему;
- есть подозрение на утечку токена (тогда владелец отзывает/перевыпускает токен в VK и обновляет GitHub Secret; значения не пересылать).

## 11. Известные остаточные риски (не исправлены, требуют согласования)

1. **Сетевая неоднозначность `wall.post`:** при обрыве после отправки запрос мог создать пост, но `post_id` не получен → автоматическая запись в state не делается → возможен дубль при повторном запуске. Требуется ручная проверка стены (§2) либо изменение production-логики (например, фиксация намерения/карантина до повтора).
2. **Коммит state только при успехе job:** частичный успех или сбой push могут потерять записи опубликованных постов до следующего запуска (§4, §5).
3. **Legacy `vk-publish-first-text-post.yml`:** активен и не использует state.
4. **Задержка cron GitHub:** публикация происходит позже 09:17 МСК; расписание не гарантирует точную минуту.
5. **Флаг `quality_gate_passed`:** паблишер доверяет булеву значению и не запускает `factory/quality_gate.py` для элементов VK-очереди.
6. **Обложки:** автоматический upload недоступен; ручное добавление владельцем.
