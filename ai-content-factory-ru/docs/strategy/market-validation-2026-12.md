# Market validation — 26 December 2026

## Decision

Run a 14-day validation sprint before locking the channel into one niche. The first hypothesis is **practical everyday explainers**: simple guides about household routines, digital services, consumer choices and useful skills. Avoid medical, legal, investment, political and breaking-news advice in the MVP.

Why this is the first hypothesis:
- It supports text, short vertical video, carousel/image cards and longer explainers from one research brief.
- It can be produced without filming people or buying equipment.
- It has lower legal and factual risk than medical, financial, political or news commentary when we keep claims modest and cite primary sources.
- It is evergreen enough to accumulate views, but each topic still needs demand validation.

## What current public evidence says

- VK reported that in Q3 2026 its Russian monthly audience was 93.2m for VKontakte, 68m for Dzen and 82.1m for VK Video. These are platform-reported audience figures, not estimates of reachable audience for a new channel. Source: https://vk.company.ru/ru/investors/info/12477/
- VK Video's announced partner-program entry criteria from 1 September 2026: original content, at least 1,000 subscribers and 500 hours of total video watch time over the previous 90 days. Source: https://vk.company.ru/ru/press/releases/12381/
- RUTUBE's official monetization FAQ says a channel needs at least two public videos and 20,000 cumulative views; the applicant must be a Russian resident aged 14+ and have self-employed, individual entrepreneur or legal-entity status. Source: https://rutube.ru/info/monetization/
- A Dzen creator-channel summary of a 4,000-person survey reports strong stated interest in humour, film/series, music, food and travel, and substantial interest in vertical video, long video and text longreads. Treat this as survey preference, not guaranteed reach. Source: https://t.me/s/zenforcreators/1527
- A 2026 sample of Dzen top posts summarized by LiveDune found large groups of emotional-entertainment and spectacle content, with practical content also represented (food, products, useful instructions and personal finance). This is an observed sample, not a platform-wide demand forecast. Source: https://livedune.com/ru/blog/kak-chitayut-i-smotryat-k/
- Brand Analytics' autumn 2026 review describes different platform topic profiles: VK around culture/events, animals, children and music; Dzen around current affairs, sport and business; MAX around city life, education, children, housing and incidents. Source: https://brandanalytics.ru/blog/social-media-russia-figure-trend-2026

## Platform decision for the test

1. **Dzen — primary text test.** Publish original explainers and compare impressions, opens, read depth and subscriptions. Its reported audience is substantial and text is a core format.
2. **VK — secondary distribution.** Adapt the same research into a native post and a short vertical clip. Do not simply duplicate identical assets everywhere; tailor opening and packaging.
3. **VK Video — later monetization track.** The entry threshold is clearer than a vague promise of quick earnings, but 1,000 subscribers and 500 watch-hours are still meaningful hurdles.
4. **RUTUBE — hold for now.** The 20,000-view threshold plus formal status makes it a later channel, not the first zero-budget experiment.
5. **MAX — monitor, don't prioritize yet.** Large reported reach alone does not establish an accessible creator discovery path or reliable direct monetization for this project.

## 14-day experiment

Test three content clusters, four pieces each (12 total):
- A. Everyday digital how-tos: settings, useful features, safe account hygiene, public-service navigation without legal advice.
- B. Home and household explainers: maintenance basics, energy-saving habits, cleaning comparisons, checklists.
- C. Practical consumer literacy: how to compare product specifications, spot misleading claims, and make a checklist before buying (no affiliate links initially).

For each item record:
- platform, cluster, topic, format, publication date;
- impressions/reach, opens/views, average read/watch time if available;
- saves, shares, comments, follows/subscriptions;
- production time and any factual correction required.

Do not pick a winner based on raw views alone. Compare engagement per 1,000 impressions, follows per 1,000 impressions, completion/read depth, and production time. Require at least four posts per cluster before a decision. If analytics are unavailable, mark them as missing rather than inventing them.

## Guardrails

- Budget remains 0 RUB. No paid APIs, ads, subscriptions or cloud services.
- No auto-publishing or account creation. Human approval remains required.
- Use original wording and visuals; no scraped articles, copied videos, unlicensed music or synthetic impersonation.
- Verify platform rules and monetization terms again immediately before applying; policies can change.
- Do not count platform audience size as expected reach or income. No revenue forecast until real channel analytics exist.

## Next engineering step

Add a research queue and per-post metrics fields to the MVP. Keep the current mock generator clearly labelled as a template engine until a lawful, commercially usable provider is verified and explicitly enabled.
