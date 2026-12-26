# Telegram control bot (zero-cost command gateway)

## What this first version does

This is a private command-only control surface for the existing content factory. It does **not** call an LLM and does not pretend to be a Telegram copy of ChatGPT.

Commands:
- `/status` — reads the queue and publication state from GitHub.
- `/queue` — shows the next ten unpublished items.
- `/publish` — dispatches the existing VK publisher workflow. The publisher still enforces the scheduled time, approval flags, HTTPS sources, VK read-back verification and duplicate protection.
- `/help` — help.

Free-form prompts are intentionally not executed. Processing arbitrary natural-language tasks requires a model endpoint; ChatGPT subscription access is not an API credential, and no paid API is permitted by the project budget.

## Security model

- Cloudflare Worker webhook; no always-on local PC or polling loop.
- Only one configured Telegram numeric user ID is accepted, and only in private chats.
- Telegram webhook secret header is checked.
- GitHub fine-grained token is stored as a Cloudflare Worker secret, never in the repository.
- The bot can read repository contents and dispatch one fixed workflow. It cannot edit the queue or approve posts.
- `/publish` cannot bypass the queue's scheduled time or approval/quality checks.

## Deploy (manual owner setup required)

1. Create a Telegram bot with BotFather and keep its token private.
2. Create a free Cloudflare account and install Wrangler locally.
3. From this directory run `npx wrangler deploy`.
4. Add Worker secrets (Wrangler prompts for each value):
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

## Future extension

A later version may accept a small, explicit set of natural-language aliases for the same commands. Genuine arbitrary prompt understanding needs an LLM runtime/API and must be separately evaluated for zero-cost availability, commercial terms and Russia availability before integration.
