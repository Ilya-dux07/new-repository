# Telegram control bot (zero-cost command gateway)

## What this first version does

This is a private Telegram control surface for the existing content factory. It uses Cloudflare Workers AI (`@cf/qwen/qwen3.8-27b`) to interpret short Russian natural-language requests, but it is not a copy of this ChatGPT conversation and has no access to ChatGPT's private context.

Commands:
- `/status` — reads the queue and publication state from GitHub.
- `/queue` — shows the next ten unpublished items.
- `/publish` — dispatches the existing VK publisher workflow. The publisher still enforces the scheduled time, approval flags, HTTPS sources, `wall.post` `post_id` acknowledgement (`verification: wall.post_acknowledged`) and duplicate protection. `wall.getById` is not used because it fails with VK API error 27 for the community token.
- `/help` — help.
- Natural-language requests such as «покажи очередь», «что уже опубликовано?» and «опубликуй наступившие одобренные посты» are interpreted by the model.
- Other requests receive a text response or draft in Telegram. The bot does not write drafts into Notion/GitHub yet.

The model can dispatch only three read/action intents: status, queue and publish. It cannot edit the queue, approve posts, change schedules, or bypass publisher checks. A publish request dispatches the existing GitHub workflow; it does not mean a post has already been published.

## Security model

- Cloudflare Worker webhook; no always-on local PC or polling loop.
- Only one configured Telegram numeric user ID is accepted, and only in private chats.
- Telegram webhook secret header is checked.
- GitHub fine-grained token is stored as a Cloudflare Worker secret, never in the repository.
- The bot can read repository contents and dispatch one fixed workflow. It cannot edit the queue or approve posts.
- AI prompts are sent to Telegram and Cloudflare Workers AI. Do not send secrets, personal data or confidential material. Cloudflare states that standard Workers AI inference has zero data retention and customer prompts/outputs are not used to train models; operational metadata may still be retained.
- Cloudflare Workers AI free allocation is 10,000 Neurons per day. On the Free plan, exceeding the quota causes requests to fail rather than authorizing paid overages. The bot must not enable billing or upgrade automatically.
- `/publish` cannot bypass the queue's scheduled time or approval/quality checks.

## Deploy (manual owner setup required)

1. Create a Telegram bot with BotFather and keep its token private.
2. Create a free Cloudflare account and install Wrangler locally.
3. From this directory run `npx wrangler deploy`.
4. The `AI` binding is enabled in `wrangler.toml`; it uses the Workers AI free allocation. Add Worker secrets (Wrangler prompts for each value):
   - `TELEGRAM_BOT_TOKEN`
   - `TELEGRAM_WEBHOOK_SECRET` — random 32-character-or-longer secret using Telegram's allowed characters.
   - `ALLOWED_TELEGRAM_USER_ID` — your numeric Telegram user ID, not username.
   - `GITHUB_TOKEN` — fine-grained GitHub PAT restricted to this repository, with **Contents: Read-only** and **Actions: Read and write**. Do not grant administration or contents write.
5. Set the Telegram webhook. Use the deployed `https://<worker-name>.<account-subdomain>.workers.dev/telegram` URL and the same webhook secret:
   ```bash
   export TG_BOT_TOKEN='...'
   export TG_WEBHOOK_SECRET='...'
   export WORKER_URL='https://<worker-name>.<account-subdomain>.workers.dev/telegram'
   curl -sS -X POST "https://api.telegram.org/bot${TG_BOT_TOKEN}/setWebhook" \
     -H 'Content-Type: application/json' \
     -d "{\"url\":\"$WORKER_URL\",\"secret_token\":\"$TG_WEBHOOK_SECRET\",\"allowed_updates\":[\"message\"]}"
   unset TG_BOT_TOKEN TG_WEBHOOK_SECRET
   ```
6. Open the bot in Telegram and send `/start`.

## Free-tier and operational notes

Cloudflare Workers has a free tier, subject to its current limits and regional availability. GitHub Actions also remains subject to its free quota. No paid upgrade is required or authorized. Do not add billing or enable paid overages.

## Model and terms checked

- Cloudflare Workers AI currently includes 10,000 Neurons/day on Workers Free; usage above this quota is not available on Free and must not trigger a paid upgrade.
- The configured model is Qwen3.8-27B. Its published model license is Apache 2.0. Cloudflare's AI Services policy and the model's own license/terms still apply.
- Cloudflare states that standard inference requests use zero data retention and that Workers AI customer content is not used to train models. This does not remove the need to avoid secrets and personal data.
- Cloudflare warns that Russian ISPs may throttle traffic to Cloudflare-protected sites. The Worker receives Telegram's server-to-server webhook, so the user's browser does not need to open the Worker URL, but actual availability must be tested after deployment.

Sources: [Workers AI pricing](https://developers.cloudflare.com/workers-ai/platform/pricing/), [Workers AI data usage](https://developers.cloudflare.com/workers-ai/platform/data-usage/), [Qwen3.8-27B model card](https://huggingface.co/Qwen/Qwen3.8-27B), [Cloudflare service disruption note for Russia](https://developers.cloudflare.com/support/troubleshooting/general-troubleshooting/service-disruption/).

## Future extension

Later versions may let the bot create draft cards or update existing Notion entries, but those write permissions are intentionally not included in this first release.
