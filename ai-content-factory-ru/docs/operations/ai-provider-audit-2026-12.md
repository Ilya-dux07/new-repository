# AI provider audit — 2026-12-26

Scope: Russian Federation, 0 RUB budget, commercial content production, no new accounts, no paid API, no automatic publishing. This is a terms/access review, not legal advice. Availability was assessed from current official documents plus dated independent Russia-access checks; no account was created and no live login or generation test was performed.

## Executive result

- **No verified free commercial API** is approved for the automated pipeline at 0 RUB.
- **DeepSeek web chat — conditional manual candidate only.** Independent checks reported the web chat available from Russia without VPN and free for ordinary chat; the official terms assign the user whatever rights DeepSeek has in generated outputs and permit a broad range of lawful uses. However, the terms require fact-checking and clear AI disclosure when publishing outputs. Registration is required by the official terms. API is paid. We did not create an account or test access from the owner's device. Do not connect it to automation or send personal/confidential data.
- **Qwen Chat — excluded for commercial production.** The Qwen service agreement is reported as private/non-commercial only; the official usage policy covering commercial and non-commercial users is not itself a grant of commercial rights to the hosted chat service. Open-weight Qwen3 models are Apache 2.0, but self-hosting needs suitable compute and per-model license review; no free inference host is approved.
- **GigaChat API Freemium — excluded.** Official individual agreement limits Freemium use and generated content to personal non-commercial purposes.
- **Alice AI — excluded on free tier.** Current official terms (effective 2026-12-21) allow content use for personal non-commercial purposes; texts/images for other purposes require Alice Plus. 
- **Yandex AI Studio — excluded for 0-RUB automation.** Its quickstart requires an active billing account and bank card; pay-as-you-go pricing applies. A startup grant is not a durable no-payment basis.
- **Local open-weight inference — not approved yet.** Model weights may have permissive licenses (e.g. Qwen3 Apache 2.0), but inference is not cost-free without suitable local hardware and power; review the exact model card/license before deployment.

## Candidate detail: DeepSeek web chat

Official sources:
- Terms of Use (last updated 2026-03-27): https://cdn.deepseek.com/policies/en-US/deepseek-terms-of-use.html
  - §2.2: account registration required.
  - §3.1: before publishing, user must verify accuracy and clearly indicate AI-generated nature.
  - §4.2: DeepSeek assigns to the user any rights it may have in outputs and allows a wide range of lawful uses subject to terms; outputs may not be unique.
  - §4.3: inputs/outputs may be used to operate, develop and improve services; opt-out via “Improve the model for everyone”.
- Privacy Policy (last updated 2026-02-10): https://cdn.deepseek.com/policies/en-US/deepseek-privacy-policy.html
  - §8 / lines 110–113: personal data may be stored outside the user's country; DeepSeek says it directly collects, processes and stores data in the PRC.
  - Inputs, uploaded files and chat history are collected; do not submit personal, sensitive, client or confidential data.
- API pricing: https://api-docs.deepseek.com/quick_start/pricing/ — API is usage-priced, not a zero-cost production API.
- Russia access/free chat: independent reports updated in 2026 state the web/mobile chat is free and available from Russia without VPN; access is not guaranteed by DeepSeek's own terms. Examples:
  - https://lifehacker.ru/deepseek/ (updated 2026; Russia access and free web/mobile chat)
  - https://t-j.ru/how-to-use-deepseek-ai/ (Russia registration/access)
  - https://neuromayak.com/ai/deepseek/ (Russia availability check dated 2026-10-26)

Operational decision: keep DeepSeek as a **manual, optional, unconnected candidate** only. If an existing account is already available to the owner, it may be tested manually on non-personal public-topic prompts. Do not create an account, do not use the paid API, do not automate the web UI, do not publish without approval. Before any published use, comply with DeepSeek's AI disclosure clause and verify every factual claim against primary sources.

## Rejected alternatives

### Qwen Chat
- Hosted chat terms: https://qwen.ai/termsservice
- Usage policy: https://chat.qwen.ai/legal-agreement/usage-policy
- Independent review of the current service agreement reports private/non-commercial use only: https://neuromayak.com/ai/qwen/
- Russia access checks exist (e.g. https://neuromayak.com/ai/qwen/), but access does not override the non-commercial restriction.
- Separate open-weight Qwen3 model license: https://github.com/QwenLM/Qwen3 — Apache 2.0 for Qwen3 open-weight models. This is a different route from Qwen Chat; it still requires compute and exact model license review.

### GigaChat
- Individual API tariffs: https://developers.sber.ru/docs/ru/gigachat/tariffs/individual-tariffs
- Individual agreement: https://developers.sber.ru/docs/ru/policies/gigachat-agreement/individuals
- Freemium is for testing and generated content may be used only for personal non-commercial purposes. Not suitable for this commercial project.

### Alice AI
- Current service terms: https://yandex.ru/legal/alice_chat/ru/
- Published/effective 2026-12-21. §3.1: free content use is personal non-commercial; Alice Plus allows other use for texts and images, not audio. Excluded at 0 RUB.

### Yandex AI Studio
- Quickstart: https://aistudio.yandex.ru/ru/docs/ai-studio/quickstart/
- Requires active billing account and linked bank card; consumption-based calls are billed. Excluded from a strict 0-RUB automated pipeline.

## Pipeline decision

1. Do not change the generator to call any external provider. No approved zero-cost commercial API has been verified.
2. Retain the deterministic template generator as the reproducible baseline.
3. DeepSeek web chat can be evaluated manually by the owner only if an existing account is already available; no account creation or API key.
4. Keep all outputs in draft/review state. Human fact-checking and explicit owner approval remain mandatory.
5. Recheck provider terms, access and price before every integration; free plans and regional access can change.

Last checked: 2026-12-26. Region: Russian Federation.
