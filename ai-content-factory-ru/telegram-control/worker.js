const GH_API = "https://api.github.com";
const REPO = "Ilya-dux07/new-repository";
const QUEUE_PATH = "ai-content-factory-ru/publish/vk-queue.json";
const STATE_PATH = "ai-content-factory-ru/publish/vk-published-state.json";
const WORKFLOW = "vk-publish-approved.yml";

function json(data, status = 200) {
  return new Response(JSON.stringify(data), {
    status,
    headers: { "content-type": "application/json; charset=utf-8" },
  });
}

async function telegram(env, method, payload) {
  const response = await fetch(`https://api.telegram.org/bot${env.TELEGRAM_BOT_TOKEN}/${method}`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(payload),
  });
  const result = await response.json();
  if (!response.ok || result.ok !== true) {
    throw new Error(`Telegram API ${method} failed`);
  }
  return result;
}

async function github(env, path, init = {}) {
  const response = await fetch(`${GH_API}/repos/${REPO}/${path}`, {
    ...init,
    headers: {
      accept: "application/vnd.github+json",
      authorization: `Bearer ${env.GITHUB_TOKEN}`,
      "x-github-api-version": "2022-11-28",
      "user-agent": "technobyt-telegram-control",
      ...(init.headers || {}),
    },
  });
  if (!response.ok) {
    throw new Error(`GitHub API request failed (${response.status})`);
  }
  if (response.status === 204) return null;
  return response.json();
}

async function readRepoJson(env, path, fallback) {
  const file = await github(env, `contents/${path}`);
  const bytes = Uint8Array.from(atob(file.content.replace(/\s/g, "")), c => c.charCodeAt(0));
  return JSON.parse(new TextDecoder().decode(bytes));
}

function moscowDate(iso) {
  return new Intl.DateTimeFormat("ru-RU", {
    timeZone: "Europe/Moscow",
    day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit",
  }).format(new Date(iso));
}

function dueState(item, now) {
  const date = new Date(item.scheduled_at);
  if (!Number.isFinite(date.getTime())) return "ошибка даты";
  return date <= now ? "к публикации" : "запланирован";
}

async function interpretPrompt(env, userText) {
  const result = await env.AI.run("@cf/qwen/qwen3.8-27b", {
    messages: [
      {
        role: "system",
        content: [
          "Ты — ограниченный диспетчер Telegram-пульта проекта ТЕХНОБЫТ. Отвечай по-русски.",
          "Верни только JSON без Markdown: {\"intent\":\"status|queue|publish|answer\",\"reply\":\"короткий ответ\"}.",
          "status = запрос состояния; queue = запрос расписания; publish = ясная прямая команда немедленно запустить публикацию; answer = всё остальное.",
          "Не выбирай publish, если пользователь спрашивает как/можно ли/стоит ли публиковать, обсуждает гипотетический сценарий или запрещает публикацию.",
          "Даже при publish система запустит только существующий GitHub workflow: он сам пропустит будущие посты и заблокирует всё, что не approved, owner-approved и quality-gate-passed.",
          "Ты не можешь менять очередь, одобрять контент, менять расписание, обходить проверки или утверждать, что публикация уже состоялась.",
          "Не проси и не принимай пароли, токены, ключи, коды подтверждения или персональные данные.",
          "Для answer дай краткий ответ или подготовь черновик текста прямо в ответе; не утверждай, что сохранил его или опубликовал.",
        ].join(" "),
      },
      { role: "user", content: userText.slice(0, 3000) },
    ],
    max_tokens: 384,
    temperature: 0.1,
  });
  const raw = result?.response ?? result?.choices?.[0]?.message?.content ?? "";
  const first = raw.indexOf("{");
  const last = raw.lastIndexOf("}");
  if (first < 0 || last <= first) throw new Error("AI response is not structured JSON");
  const parsed = JSON.parse(raw.slice(first, last + 1));
  if (!["status", "queue", "publish", "answer"].includes(parsed.intent)) {
    throw new Error("AI intent is not allowed");
  }
  return { intent: parsed.intent, reply: String(parsed.reply || "").slice(0, 3500) };
}
async function handleCommand(env, message) {
  const chatId = message.chat.id;
  const raw = (message.text || "").trim();
  const command = raw.split(/\s+/, 1)[0].split("@")[0].toLowerCase();

  if (command === "/start" || command === "/help") {
    await telegram(env, "sendMessage", {
      chat_id: chatId,
      text: [
        "ТЕХНОБЫТ — пульт контент-фабрики.",
        "",
        "/status — состояние очереди и публикаций",
        "/queue — ближайшие запланированные посты",
        "/publish — запустить проверку и публикацию уже одобренных и наступивших постов",
        "/help — эта справка",
        "",
        "Можно писать обычным языком: бот понимает запросы через бесплатную дневную квоту Cloudflare Workers AI. Команды /status, /queue, /publish тоже доступны.",
      ].join("\n"),
    });
    return;
  }

  if (command === "/status" || command === "/queue") {
    const [queue, state] = await Promise.all([
      readRepoJson(env, QUEUE_PATH, { items: [] }),
      readRepoJson(env, STATE_PATH, { published: {} }),
    ]);
    const items = Array.isArray(queue.items) ? queue.items : [];
    const published = state.published || {};
    const now = new Date();
    const remaining = items.filter(item => !published[item.id]);
    if (command === "/status") {
      const due = remaining.filter(item => dueState(item, now) === "к публикации").length;
      await telegram(env, "sendMessage", {
        chat_id: chatId,
        text: [
          "Состояние фабрики:",
          `Всего в очереди: ${items.length}`,
          `Опубликовано и записано в state: ${Object.keys(published).length}`,
          `Ожидают публикации: ${remaining.length}`,
          `Наступивших по расписанию: ${due}`,
          "Проверка публикации запускается только для approved + owner-approved + quality-gate-passed материалов.",
        ].join("\n"),
      });
      return;
    }
    const next = remaining
      .sort((a, b) => new Date(a.scheduled_at) - new Date(b.scheduled_at))
      .slice(0, 10);
    const lines = next.map(item =>
      `• ${moscow(item.scheduled_at)} — ${item.title || item.id} (${dueState(item, now)})`
    );
    await telegram(env, "sendMessage", {
      chat_id: chatId,
      text: lines.length ? ["Ближайшие публикации:", ...lines].join("\n") : "Очередь пуста: все записи уже опубликованы или отсутствуют.",
    });
    return;
  }

  if (command === "/publish") {
    await github(env, `actions/workflows/${WORKFLOW}/dispatches`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ ref: "main" }),
    });
    await telegram(env, "sendMessage", {
      chat_id: chatId,
      text: "Запустил GitHub Actions. Будут рассмотрены только наступившие по расписанию записи с approved, owner approval и пройденным quality gate. Будущие посты не выйдут.",
    });
    return;
  }

  if (!raw.startsWith("/")) {
    const interpreted = await interpretPrompt(env, raw);
    if (interpreted.intent === "status") {
      await handleCommand(env, { ...message, text: "/status" });
      return;
    }
    if (interpreted.intent === "queue") {
      await handleCommand(env, { ...message, text: "/queue" });
      return;
    }
    if (interpreted.intent === "publish") {
      await github(env, `actions/workflows/${WORKFLOW}/dispatches`, {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ ref: "main" }),
      });
      await telegram(env, "sendMessage", {
        chat_id: chatId,
        text: "Запустил GitHub Actions по твоей команде. Будут рассмотрены только наступившие по расписанию записи с одобрением владельца и пройденным quality gate. Будущие посты не выйдут.",
      });
      return;
    }
    await telegram(env, "sendMessage", {
      chat_id: chatId,
      text: interpreted.reply || "Понял запрос, но не смог сформировать ответ. Попробуй уточнить.",
    });
    return;
  }

  await telegram(env, "sendMessage", {
    chat_id: chatId,
    text: "Неизвестная команда. Напиши /help.",
  });
}

function moscow(iso) {
  return moscowDate(iso);
}

export default {
  async fetch(request, env) {
    if (request.method === "GET" && new URL(request.url).pathname === "/health") {
      return json({ ok: true, service: "technobyt-telegram-control" });
    }
    const url = new URL(request.url);
    if (request.method !== "POST" || url.pathname !== "/telegram") {
      return new Response("Not found", { status: 404 });
    }
    if (!env.TELEGRAM_WEBHOOK_SECRET ||
        request.headers.get("x-telegram-bot-api-secret-token") !== env.TELEGRAM_WEBHOOK_SECRET) {
      return new Response("Unauthorized", { status: 401 });
    }
    if (!env.TELEGRAM_BOT_TOKEN || !env.GITHUB_TOKEN || !env.ALLOWED_TELEGRAM_USER_ID) {
      return json({ ok: false, error: "Worker secrets are incomplete" }, 503);
    }
    let update;
    try {
      update = await request.json();
    } catch {
      return json({ ok: false }, 400);
    }
    const message = update.message;
    if (!message || message.chat?.type !== "private" ||
        String(message.from?.id) !== String(env.ALLOWED_TELEGRAM_USER_ID)) {
      return json({ ok: true, ignored: true });
    }
    try {
      await handleCommand(env, message);
    } catch {
      try {
        await telegram(env, "sendMessage", {
          chat_id: message.chat.id,
          text: "Не удалось выполнить команду. Проверь доступ GitHub Actions/секреты; публикация не подтверждена.",
        });
      } catch {
        // Do not leak credentials or provider response bodies into logs.
      }
    }
    return json({ ok: true });
  },
};
