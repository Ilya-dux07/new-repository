# Production pack — week 2 (Dzen + VK)

Date of research: 2026-12-26
Market: Russian Federation
Status: `ready_for_editor_review` — drafts only; no publication approved.
Budget: 0 RUB. No paid services, no external assets, no auto-publishing.

## Product decision

Week 2 focuses on three recurring Android problems with clear everyday value:
1. Reduce notification noise without disabling important alerts.
2. Free phone storage without accidentally deleting app data or personal files.
3. Recognize suspicious login pages and avoid handing over credentials.

The first two topics are platform-neutral Android explainers grounded in Google documentation. The phishing piece combines Bank of Russia guidance and Chrome Safe Browsing documentation. No claims are made about the prevalence of scams, money saved, device speed gains, or guaranteed protection.

## Research brief and claim register

### Topic A2 — Android notifications

**Reader job:** regain control over interruptions while preserving messages and alerts that matter.

**Confirmed claims**
| Claim | Evidence | Scope | Status |
|---|---|---|---|
| Android allows notification controls for individual apps and, where available, categories. | Google Android Help, “Control notifications on Android”: https://support.google.com/android/answer/9079661?hl=en | Android; menu labels vary by device/version | Confirmed |
| On some devices, a notification can be changed to silent or alerting. | Same Google help page | Availability and exact controls vary | Confirmed |
| Some devices provide notification history, but not all. | Same Google help page | Device-dependent | Confirmed |
| Holding a notification can open its settings on supported devices. | Same Google help page | Device-dependent | Confirmed |

**Rejected or bounded claims**
| Claim | Why not use it | Status |
|---|---|---|
| “Turn off all notifications to improve battery life.” | No source here establishes a universal battery benefit; it also harms usability. | Not supported |
| “Every Android phone has notification history and categories.” | Google explicitly notes that features vary and some devices lack history. | Contradicted |
| “The menu is always Settings → Apps → Notifications.” | Paths differ by Android version and manufacturer. | Not supported |

### Topic A4 — Android storage

**Reader job:** identify safe first steps and avoid destructive “cleaning” advice.

**Confirmed claims**
| Claim | Evidence | Scope | Status |
|---|---|---|---|
| Android distinguishes storage (files/data) from memory (running apps/system). | Google Play Help, “Free up storage on your Android device”: https://support.google.com/googleplay/answer/7431795?hl=en | Android help guidance | Confirmed |
| Clearing cache removes temporary data; an app may be slower the next time it opens. | Same Google help page | Exact behavior can vary by app | Confirmed |
| Clearing app storage permanently deletes all app data. | Same Google help page | Consequences depend on app and sync/backup state | Confirmed |
| Unused apps can be archived on supported Google Play configurations while personal data is retained. | Same Google help page | Availability depends on device/Play configuration | Confirmed |
| Storage categories can be inspected in device Settings → Storage. | Same Google help page | Menu names vary | Confirmed |

**Rejected or bounded claims**
| Claim | Why not use it | Status |
|---|---|---|
| “Clear data is the same as clear cache.” | Google describes materially different effects. | Contradicted |
| “Deleting cache always makes a phone faster.” | No universal performance claim is supported. | Not supported |
| “Deleting backed-up photos is always safe.” | Backup status, account, sync state and trash/recovery rules must be checked first. | Not supported |
| “Close every background app to free memory.” | Google says users do not usually need to close apps. | Contradicted |

### Topic A3 — phishing and fake login pages

**Reader job:** pause before entering a password or payment details on a page reached from a message.

**Confirmed claims**
| Claim | Evidence | Scope | Status |
|---|---|---|---|
| Phishing pages imitate legitimate organizations to obtain personal or financial information. | Bank of Russia FAQ: https://www.cbr.ru/faq/information_security/ | Russian financial-safety guidance | Confirmed |
| Suspicious links can arrive by email or SMS; Bank of Russia advises using trusted resources rather than following suspicious links. | Same Bank of Russia FAQ | Guidance page last updated 16.08.2021 | Confirmed |
| Chrome may show a red warning for known phishing/malware or other unsafe sites; Google recommends not visiting a warned site. | Chrome Help: https://support.google.com/chrome/answer/99020 | Chrome warning behavior | Confirmed |
| The absence of a browser warning is not proof that a page is legitimate. | Warning systems only identify known/suspected threats; no guarantee of detection is stated. | General inference, explicitly framed as a limitation | Bounded |
| A padlock/HTTPS indicator alone does not prove that the site belongs to the organization it imitates. | The page identity must be checked independently; TLS protects a connection, not the truth of the site's identity. | Safety caveat; avoid treating lock as proof | Bounded |

**Rejected or bounded claims**
| Claim | Why not use it | Status |
|---|---|---|
| “A padlock means the website is official.” | Encryption does not establish that the operator is the real bank/company. | Contradicted |
| “Chrome will block every phishing page.” | No browser filter guarantees detection of every new or unknown page. | Not supported |
| “A professional design proves the site is genuine.” | Visual similarity is exactly what impersonation attempts exploit. | Contradicted |
| “All links in SMS are fraudulent.” | Overbroad; verify destination through a trusted independent route. | Not supported |

## Dzen article 1 — Android notifications: how to reduce noise without missing important alerts

Your phone can be useful and still interrupt you dozens of times a day. The solution is not necessarily to switch off every notification. It is to decide which apps may interrupt you, which can stay quiet, and what should appear on the lock screen.

Android provides several ways to manage notifications. The exact names and location of settings depend on the phone manufacturer and Android version, so treat the steps below as a route to the right section rather than an identical screenshot guide.

### Start with the apps that interrupt you most

Open Settings and find **Notifications**. Look for a section such as **App notifications** or a list of recently active apps. Choose one app and review its available controls.

You may be able to switch off all notifications from that app or only selected categories. For example, an app might separate direct messages, recommendations and promotional alerts. If those categories are available, you do not have to choose between “everything” and “nothing”.

A useful order is:
1. Keep alerts that require a timely response.
2. Silence categories that are informational rather than urgent.
3. Disable promotional notifications you do not want.
4. Revisit the app's own settings if it offers more detailed controls.

Do not assume that every app exposes the same categories. Some apps provide only one general switch.

### Try silent notifications before turning everything off

On some Android devices, notification types can be set to **Alerting** or **Silent**. A silent notification does not make a sound or vibrate, but can still appear when you open the notification shade.

This can be a practical middle ground for delivery updates, shopping news or routine service messages. Keep calls, security alerts and other time-sensitive notifications configured according to your needs.

You can also sometimes change a notification directly: pull down the notification shade, touch and hold the relevant notification, then open its settings. Google documents this route, but warns that controls vary by device.

### Check what appears on the lock screen

Notifications may reveal message previews or other sensitive details while the phone is locked. In Settings → Notifications, look for **Notifications on lock screen** or a similarly named option.

Choose the level of detail that makes sense for your situation. Hiding sensitive content can reduce what is visible to someone who sees the locked screen, while still allowing you to notice that a notification arrived. Exact choices vary by device.

### Notification history can be useful — if your phone supports it

Some Android devices have notification history. It can show recently dismissed notifications, snoozed notifications and a history of the day's alerts. Google explicitly notes that this feature is not available on every device.

If you do not see it in Settings → Notifications, that does not mean something is broken. Your phone may not support the feature, or the manufacturer may have placed it elsewhere.

### A five-minute notification reset

- Open Settings and search for “Notifications”.
- Review the apps that sent alerts recently.
- Silence or disable only the categories you do not need.
- Check lock-screen visibility.
- If available, find notification history.
- Keep important alerts enabled and test the result for a day.

The goal is not the fewest possible notifications. It is a phone that interrupts you for a reason.

**Sources**
- Google Android Help — Control notifications on Android: https://support.google.com/android/answer/9079661?hl=en

*The article describes general Android capabilities. Menu names and available options differ by manufacturer, Android version and app.*

## Dzen article 2 — Phone storage is full: what to delete first, and what not to touch

When a phone says that storage is almost full, the fastest-looking solution is often the riskiest: tap every “clean” button and hope for the best. A safer approach is to inspect what occupies space and remove items you can identify.

First, one distinction matters. Google describes **storage** as the place where files such as photos and music are kept. **Memory** is used by running apps and the Android system. These are related but not interchangeable problems. Deleting photos may free storage; it does not automatically solve every performance issue.

### 1. See what occupies space

Open Settings and find **Storage**. On many devices you can inspect categories such as apps, images, video, audio and downloads. Names and layout vary, but the category view helps you avoid deleting files blindly.

Start with items you recognize:
- downloaded videos, films or music you no longer need;
- duplicate or unwanted files;
- large downloads from apps that let you remove them safely;
- apps you no longer use, after checking whether their data is needed.

Do not delete unfamiliar folders just because their names look technical.

### 2. Understand cache versus app storage

This is the most important distinction in Android cleanup.

**Clear cache** removes temporary data. Google notes that some apps may load more slowly the next time they are opened.

**Clear storage** permanently deletes all data associated with that app. Depending on the app, that may include local settings, downloaded content, sessions or files that have not been synced elsewhere.

So do not treat “Clear cache” and “Clear storage” as two names for the same harmless action. If an app offers an internal cleanup function, Google recommends trying that first before clearing its full storage.

Before any destructive action, check:
- whether the app account is accessible and you know how to sign in again;
- whether important files are synced or backed up;
- whether drafts, offline downloads or local-only data will be lost;
- whether the app itself provides a safe way to remove selected content.

### 3. Be careful with photos and cloud backups

A photo visible in a gallery is not automatically backed up. Before deleting pictures to free space, open the backup app or service and verify that the upload has completed for the files you want to keep.

Also distinguish between removing a local copy and deleting an item from the cloud library. The exact behavior depends on the app and its settings. Do not rely on a generic instruction such as “delete from gallery — it is already in the cloud”.

### 4. Archive or uninstall apps you do not use

Google Play documents automatic app archiving on supported configurations. The app itself can be removed to free space while personal data is retained and its icon remains. Availability depends on device and Google Play settings.

If archiving is unavailable, consider uninstalling apps you recognize and no longer need. Before doing so, check whether the app stores anything only on the device.

### 5. Do not confuse storage cleanup with RAM cleanup

Google says you do not usually need to close apps just to manage memory. If an app stops responding, force-stopping it may be a troubleshooting step, but repeatedly closing every app is not a general storage-cleaning method.

### Safe order of operations

1. Open Settings → Storage and inspect categories.
2. Remove downloads and media you can identify.
3. Review large apps and their own cleanup options.
4. Clear cache only when there is a reason.
5. Do not tap Clear storage unless you understand what app data will be erased.
6. Verify backups before deleting personal photos or documents.

A good cleanup is not the one that removes the most gigabytes. It is the one that frees space without losing something you meant to keep.

**Sources**
- Google Play Help — Free up storage on your Android device: https://support.google.com/googleplay/answer/7431795?hl=en
- Android Help — Clear up space: https://support.google.com/android/answer/15728899

*Settings and features vary by device, Android version, app and backup configuration. This guide does not guarantee that a particular file is backed up.*

## Dzen article 3 — Fake login pages: five checks before entering a password

A message says that a parcel is waiting, a bank account needs attention or a service subscription is about to expire. There is a link and a familiar logo. The page looks convincing — but that does not make it genuine.

Phishing pages imitate real organizations to obtain passwords, personal details or financial information. The Bank of Russia warns that suspicious links can arrive through messages and recommends using trusted resources rather than following links from suspicious emails or SMS.

### 1. Do not use the message link as your starting point

If a message claims to be from a bank, marketplace or government service, close the message and open the organization's app or website through a route you already trust: a saved bookmark, the official app installed earlier, or an address you enter yourself after checking it.

This does not mean every message link is fraudulent. It means that a message should not be the only reason you trust the page it opens.

### 2. Read the domain, not just the logo

Look carefully at the actual website address. Impersonation pages may use an address that resembles a real brand but adds words, changes characters or uses an unrelated domain.

A logo, familiar colors and polished layout are easy to copy. They are not proof of identity.

If you are unsure, do not try to “test” the page by entering a password. Leave it and navigate independently to the service.

### 3. A padlock is not proof that the organization is genuine

A secure connection and a genuine organization are different things. A browser's connection indicator does not by itself prove that a site belongs to the bank, shop or service it claims to represent.

Treat the full domain and the route by which you arrived as more important than the visual appearance of the page.

### 4. Take browser warnings seriously — but do not treat their absence as a guarantee

Chrome may display a prominent warning when it identifies a site as dangerous, including phishing or malware pages. Google's guidance is clear: if you see the warning, do not proceed to the site.

But no warning system should be treated as a guarantee that every new or unknown fraudulent page will be detected. “The browser did not warn me” is not the same as “the site is definitely official”.

Do not disable Safe Browsing to get past a warning.

### 5. Never hand over one-time codes because a page asks for them

A login form can be designed to look exactly like the real one. Be especially cautious if the page asks for card details, passwords, one-time SMS codes or other information that would let someone access an account or approve an operation.

If the page appeared after an unexpected message, stop and verify through the organization's official app or a contact channel you find independently.

### If you already entered your details

Do not continue interacting with the suspicious page. Contact the relevant bank or service through its official app or a phone number from its official website/card. Change the affected password using the genuine service, and review account activity. If payment details or banking credentials were exposed, contact the bank immediately using its official channel.

### The short rule

Do not trust the logo. Do not trust urgency. Do not treat a padlock or the absence of a browser warning as proof. Verify the domain and open the service independently.

**Sources**
- Bank of Russia — Information security FAQ: https://www.cbr.ru/faq/information_security/
- UK Government — How to spot a fake website (technical caveat about HTTPS/padlock): https://stopthinkfraud.campaign.gov.uk/how-to-spot-fraud/how-to-spot-a-fake-website/
- Google Chrome Help — Manage warnings about unsafe sites: https://support.google.com/chrome/answer/99020

*This is general digital-safety information, not an assessment of a specific website or incident.*

## VK community posts

### Post 1 — notification hygiene

Телефон не обязан пищать из-за каждого лайка и рекламной акции.

Попробуйте не отключать всё подряд, а разобрать уведомления по приложениям:
1. Откройте настройки и найдите «Уведомления».
2. Посмотрите, какие приложения присылали оповещения недавно.
3. Если доступны категории — оставьте важные, а ненужные отключите.
4. Проверьте, что показывается на заблокированном экране.

На некоторых Android можно сделать уведомление без звука, не отключая его полностью. Названия пунктов зависят от модели и версии системы.

### Post 2 — storage cleanup

Перед тем как нажать «Очистить данные», остановитесь на секунду.

- Очистить кэш — удалить временные данные.
- Очистить хранилище приложения — удалить все данные этого приложения.
- Удалить файл — действие может быть необратимым, если копии нет.

Начните с загрузок и файлов, которые точно узнаёте. Резервную копию фотографий проверьте до удаления, а не после.

## VK horizontal video script 1 — Настройка уведомлений Android (3–4 minutes)

**Format:** 16:9; original narration; simple self-made motion graphics or generic labels; no fabricated phone screenshots. Add subtitles. No background music unless rights are cleared.

**0:00–0:20 — Hook**
Narration: «Если телефон отвлекает каждые две минуты, не обязательно отключать все уведомления. Можно оставить важное, а остальное сделать тихим или выключить».

Visual: phone outline; notification cards labelled “важное”, “информация”, “реклама”.

**0:20–0:55 — Where to start**
Narration: «Откройте настройки Android и найдите раздел “Уведомления”. Ищите список приложений или недавно отправленных уведомлений. На разных телефонах названия и расположение могут отличаться».

Visual: generic settings path, clearly labelled “схема, не скриншот интерфейса”.

**0:55–1:45 — Categories**
Narration: «Выберите приложение. Если оно поддерживает категории, можно управлять не только всеми уведомлениями сразу, но и отдельными типами. Например, оставить сообщения, но убрать необязательные рекомендации. Не у каждого приложения есть такой подробный список».

Visual: three abstract category toggles; no brand logos.

**1:45–2:25 — Silent vs alerting**
Narration: «На некоторых устройствах уведомления можно сделать беззвучными. Они не будут сопровождаться звуком или вибрацией, но останутся в шторке. Это удобный компромисс для информации, которую не нужно видеть мгновенно».

Visual: alerting card changes into silent card.

**2:25–3:05 — Lock screen**
Narration: «Отдельно проверьте, какие детали видны на заблокированном экране. Если там появляются тексты сообщений или другая личная информация, измените отображение чувствительного содержимого».

Visual: lock-screen card with blurred message preview.

**3:05–3:35 — Close**
Narration: «Оставьте важные уведомления, уберите лишние категории и проверьте результат в течение дня. Цель — не тишина любой ценой, а контроль над тем, что действительно требует внимания».

Visual: checklist and CTA: «Подписывайтесь — объясняем технику без мифов».

**Source:** https://support.google.com/android/answer/9079661?hl=en

## VK horizontal video script 2 — Как освободить память телефона и не потерять данные (3–4 minutes)

**Format:** 16:9; original narration; abstract storage diagram; no destructive live demo on a real device. Add subtitles.

**0:00–0:20 — Hook**
Narration: «Телефон просит освободить место. Самая опасная кнопка в такой ситуации — та, смысл которой вы не проверили. Разберём, что можно удалить первым, а что лучше не трогать».

Visual: storage bar and a warning label “Сначала проверьте”.

**0:20–0:55 — Storage vs memory**
Narration: «Хранилище — это файлы и данные: фотографии, музыка, приложения. Память используется для работы приложений и системы. Если закончилось место для файлов, закрытие всех приложений проблему не решит».

Visual: two separate blocks: “Хранилище” and “Оперативная память”.

**0:55–1:35 — Inspect categories**
Narration: «Откройте настройки и найдите раздел “Хранилище”. Посмотрите, что занимает место: приложения, видео, загрузки или фотографии. Начните с файлов, которые вы точно узнаёте и больше не используете».

Visual: categories; no fake exact percentages.

**1:35–2:25 — Cache vs clear storage**
Narration: «Кэш — временные данные. Их очистка может привести к более долгой первой загрузке приложения. А “Очистить хранилище” — совсем другое: эта команда удаляет все данные приложения. Можно потерять локальные настройки, файлы или незавершённые данные. Не нажимайте её автоматически».

Visual: two cards with different consequences.

**2:25–3:05 — Backups and archive**
Narration: «Перед удалением фотографий убедитесь, что резервная копия действительно завершена. На некоторых конфигурациях Google Play приложения можно архивировать: само приложение удаляется, а личные данные сохраняются. Но функция доступна не на каждом устройстве».

Visual: cloud-check icon only as illustrative, label “проверьте синхронизацию”.

**3:05–3:35 — Close**
Narration: «Безопасный порядок: изучить категории, удалить знакомые загрузки, проверить резервные копии, и только потом разбираться с данными приложений. Освободить место — хорошо. Потерять нужные файлы — нет».

Visual: final checklist and CTA.

**Sources**
- https://support.google.com/googleplay/answer/7431795?hl=en
- https://support.google.com/android/answer/15728899

## VK vertical clips

### Clip 1 — Уведомления (25–35 sec)
«Не отключайте все уведомления на Android одним махом. Откройте настройки → уведомления → выберите приложение. Если есть категории, можно убрать рекламные и оставить важные сообщения. На некоторых телефонах уведомление можно сделать беззвучным. Меню зависит от производителя и версии Android».

### Clip 2 — Кэш или данные? (25–35 sec)
«Две кнопки, которые нельзя путать: “Очистить кэш” удаляет временные данные. “Очистить хранилище” удаляет все данные приложения. Перед вторым действием проверьте резервные копии, вход в аккаунт и локальные файлы. Источник — справка Google Android».

### Clip 3 — Фишинговая страница (25–35 sec)
«Логотип и красивый дизайн не доказывают, что сайт настоящий. Не переходите к входу по неожиданной ссылке из SMS. Откройте приложение или сайт самостоятельно. Если браузер показывает предупреждение об опасной странице — не обходите его. А отсутствие предупреждения не гарантирует безопасность».

## Original visual assets (created in-repository)

- [Notification settings flow](assets/notifications-flow.svg)
- [Cache vs app storage](assets/cache-vs-storage.svg)
- [Phishing link checklist](assets/phishing-checklist.svg)

All three are original SVG diagrams created for this project. They contain no third-party logos, stock images, screenshots or fonts.

## Visual production plan — rights-safe at 0 RUB

- Create original vector-like diagrams directly in an editor or with CSS/SVG authored by the project; do not use copied screenshots.
- Use no stock music, logos, product images or third-party video clips.
- Use generic phone outlines and text labels; clearly mark diagrams as illustrative, not screenshots of a specific Android build.
- Narration can be recorded by the owner after approval. No voice cloning or synthetic voice provider is assumed.
- Add manually prepared subtitles from the approved script.
- Keep source URLs in the description/caption where the platform allows.

## Final quality gate

| Check | Result |
|---|---|
| Three Dzen drafts present | Pass |
| Two VK community posts present | Pass |
| Two 3–4 minute horizontal scripts present | Pass |
| Three vertical scripts present | Pass |
| Russian Federation audience and scope stated | Pass |
| Primary/platform-owner sources included | Pass |
| Confirmed claims separated from rejected claims | Pass |
| No invented metrics, tests, device screenshots or guarantees | Pass |
| Rights-safe visual plan included | Pass |
| No paid service, account creation or auto-publishing | Pass |
| Owner approval and exact-version release gate | Required |

**Final status:** `ready_for_editor_review`. This pack is not `approved` or `published`. No public post has been made.
