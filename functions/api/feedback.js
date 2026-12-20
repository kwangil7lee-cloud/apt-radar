// 내집컷(구 apt-radar) 건의사항 접수 (Cloudflare Pages Functions + KV + 텔레그램 알림)
//
// 필요한 설정 (Cloudflare 대시보드, Pages 프로젝트 apt-radar):
//   1. KV 네임스페이스 바인딩 RADAR_EVENTS (이벤트 집계와 공용). 없으면 저장 없이 202 {stored:false} 로 응답한다.
//   2. 환경 변수 RADAR_ADMIN_TOKEN (GET /api/feedback 목록 조회용, 임의의 긴 문자열)
//   3. 선택 환경 변수 TELEGRAM_BOT_TOKEN · TELEGRAM_CHAT_ID — 새 건의가 들어오면 즉시 텔레그램으로 알린다.
//
// 저장 키: fb:{KST YYYY-MM-DD}:{epoch_ms}_{rand}  (한 건당 1키, 보관 180일)
// 도배 방지 키: fb_rl:{sha256(IP 또는 익명ID) 앞 24자} (60초 쿨다운), fb_cnt:{KST날짜}:{해시} (하루 10건)
// 원문 IP·익명 ID 는 저장하지 않는다. 저장 레코드에는 익명 ID 해시 앞 12자만 남긴다.

const CATEGORIES = {
  feature: "기능 건의",
  data: "데이터 오류",
  other: "기타",
};

const MAX_BODY_BYTES = 8192;
const MAX_CONTENT_CHARS = 500;
const MIN_CONTENT_CHARS = 2;
const MAX_CONTEXT_CHARS = 300;
const COOLDOWN_SEC = 60; // Cloudflare KV expirationTtl 최소값이 60초다.
const DAILY_LIMIT = 10;
const FEEDBACK_TTL_SEC = 180 * 86400;

function json(obj, status) {
  return new Response(JSON.stringify(obj), {
    status: status || 200,
    headers: { "content-type": "application/json; charset=utf-8", "cache-control": "no-store" },
  });
}

function kstDate(ts) {
  return new Date((ts || Date.now()) + 9 * 3600 * 1000).toISOString().slice(0, 10);
}

function kstTimeLabel(ts) {
  return new Date(ts + 9 * 3600 * 1000).toISOString().slice(0, 16).replace("T", " ") + " KST";
}

async function sha256Hex(text) {
  const buf = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return [...new Uint8Array(buf)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

// 길이가 달라도 같은 시간이 걸리도록 둘 다 해시한 뒤 비교한다.
async function timingSafeEqual(a, b) {
  if (typeof a !== "string" || typeof b !== "string") return false;
  const da = new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(a)));
  const db = new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(b)));
  let diff = 0;
  for (let i = 0; i < da.length; i++) diff |= da[i] ^ db[i];
  return diff === 0;
}

// 제어문자·제로폭 문자 제거, HTML 태그/꺾쇠 제거(XSS 원천 차단), 과한 공백 정리.
// 줄바꿈은 살려 두어 텔레그램·JSON 에서 읽기 쉽게 한다.
function cleanText(v) {
  if (typeof v !== "string") return "";
  let s = v;
  if (typeof s.normalize === "function") s = s.normalize("NFC");
  s = s.replace(/[\u0000-\u0008\u000B\u000C\u000E-\u001F\u007F]/g, "");
  s = s.replace(/[\u200B-\u200D\u2060\uFEFF]/g, "");
  s = s.replace(/<[^>]*>/g, " ");
  s = s.replace(/[<>]/g, "");
  s = s.replace(/\r\n?/g, "\n");
  s = s.replace(/[ \t]+/g, " ");
  s = s.replace(/ *\n */g, "\n");
  s = s.replace(/\n{3,}/g, "\n\n");
  return s.trim();
}

function cleanContext(v) {
  return cleanText(v).replace(/\s*\n+\s*/g, " / ").slice(0, MAX_CONTEXT_CHARS);
}

function randomSuffix() {
  try {
    const a = new Uint8Array(2);
    crypto.getRandomValues(a);
    return [...a].map((b) => b.toString(16).padStart(2, "0")).join("");
  } catch (e) {
    return Math.floor(Math.random() * 0xffff).toString(16).padStart(4, "0");
  }
}

function sameOrigin(request) {
  const origin = request.headers.get("origin");
  if (!origin) return true;
  try {
    return new URL(origin).host === new URL(request.url).host;
  } catch (e) {
    return false;
  }
}

function buildTelegramText(record) {
  const lines = [
    "[내집컷 · 새 건의사항]",
    "구분: " + record.categoryLabel,
    "내용: " + record.content,
  ];
  if (record.context) lines.push("참고: " + record.context);
  lines.push("접수: " + kstTimeLabel(record.ts));
  return lines.join("\n").slice(0, 4000);
}

// 텔레그램 전송 실패는 건의 접수 실패로 이어지지 않게 모두 삼킨다.
async function notifyTelegram(env, record) {
  const token = env && env.TELEGRAM_BOT_TOKEN;
  const chatId = env && env.TELEGRAM_CHAT_ID;
  if (!token || !chatId) return false;
  try {
    const payload = {
      chat_id: chatId,
      text: buildTelegramText(record),
      disable_web_page_preview: true,
    };
    const init = {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(payload),
    };
    try {
      if (typeof AbortSignal !== "undefined" && typeof AbortSignal.timeout === "function") {
        init.signal = AbortSignal.timeout(4000);
      }
    } catch (e) {}
    const res = await fetch("https://api.telegram.org/bot" + token + "/sendMessage", init);
    return !!(res && res.ok);
  } catch (e) {
    return false;
  }
}

export async function onRequestPost({ request, env }) {
  if (!sameOrigin(request)) {
    return json({ stored: false, reason: "bad_origin" }, 403);
  }

  let body;
  try {
    const raw = await request.text();
    if (!raw || raw.length > MAX_BODY_BYTES) return json({ stored: false, reason: "bad_size" }, 413);
    body = JSON.parse(raw);
  } catch (e) {
    return json({ stored: false, reason: "bad_json" }, 400);
  }
  if (!body || typeof body !== "object" || Array.isArray(body)) {
    return json({ stored: false, reason: "bad_json" }, 400);
  }

  const category = typeof body.category === "string" ? body.category.trim() : "";
  if (!Object.prototype.hasOwnProperty.call(CATEGORIES, category)) {
    return json({ stored: false, reason: "bad_category" }, 400);
  }

  const content = cleanText(body.content);
  if (content.length < MIN_CONTENT_CHARS || content.length > MAX_CONTENT_CHARS) {
    return json({ stored: false, reason: "bad_content" }, 400);
  }

  const context = cleanContext(body.context || "");
  const anonRaw = typeof body.anon === "string" && /^[A-Za-z0-9_-]{1,80}$/.test(body.anon) ? body.anon : "";
  const now = Date.now();
  const date = kstDate(now);
  const rand = randomSuffix();
  const id = now + "_" + rand;

  const record = {
    id,
    date,
    ts: now,
    category,
    categoryLabel: CATEGORIES[category],
    content,
    context,
    anon: anonRaw ? (await sha256Hex("radar-fb-anon:" + anonRaw)).slice(0, 12) : "",
  };

  const kv = env && env.RADAR_EVENTS;
  if (!kv) {
    const notified = await notifyTelegram(env, record);
    return json({ stored: false, reason: "kv_not_bound", notified }, 202);
  }

  // IP(가능하면) 또는 익명 ID 해시로 60초 쿨다운 + 하루 10건 제한
  const ip = (request.headers.get("cf-connecting-ip") || "").trim();
  const throttleSeed = ip || anonRaw || "unknown";
  const throttleHash = (await sha256Hex("radar-fb-rl:" + throttleSeed)).slice(0, 24);
  const rlKey = "fb_rl:" + throttleHash;
  const dayKey = "fb_cnt:" + date + ":" + throttleHash;

  let stored = false;
  let dayCount = 0;
  try {
    if (await kv.get(rlKey)) {
      return json({ stored: false, reason: "rate_limited" }, 429);
    }
    dayCount = parseInt((await kv.get(dayKey)) || "0", 10) || 0;
    if (dayCount >= DAILY_LIMIT) {
      return json({ stored: false, reason: "rate_limited" }, 429);
    }
    await kv.put("fb:" + date + ":" + id, JSON.stringify(record), { expirationTtl: FEEDBACK_TTL_SEC });
    stored = true;
  } catch (e) {
    // KV 쓰기 한도 초과 등으로 저장이 실패해도 앱에는 실패를 알리지 않는다.
    stored = false;
  }
  if (stored) {
    try {
      await Promise.all([
        kv.put(rlKey, "1", { expirationTtl: COOLDOWN_SEC }),
        kv.put(dayKey, String(dayCount + 1), { expirationTtl: 2 * 86400 }),
      ]);
    } catch (e) { /* 제한 카운터 실패는 접수 결과에 영향을 주지 않는다 */ }
  }

  const notified = await notifyTelegram(env, record);
  return json({ stored, notified, id }, 202);
}

// 관리자 조회: GET /api/feedback?days=14&limit=100
// 헤더 x-radar-admin 에 RADAR_ADMIN_TOKEN 과 같은 값을 넣어야 한다.
export async function onRequestGet({ request, env }) {
  const token = env && env.RADAR_ADMIN_TOKEN;
  const given = request.headers.get("x-radar-admin") || "";
  if (!token || !given || !(await timingSafeEqual(given, token))) {
    return json({ error: "unauthorized" }, 401);
  }
  const kv = env.RADAR_EVENTS;
  if (!kv) return json({ error: "kv_not_bound" }, 503);

  const url = new URL(request.url);
  const daysRaw = parseInt(url.searchParams.get("days") || "14", 10);
  const days = Math.min(90, Math.max(1, isNaN(daysRaw) ? 14 : daysRaw));
  const limitRaw = parseInt(url.searchParams.get("limit") || "100", 10);
  const limit = Math.min(500, Math.max(1, isNaN(limitRaw) ? 100 : limitRaw));

  const now = Date.now();
  const dates = [];
  for (let i = 0; i < days; i++) dates.push(kstDate(now - i * 86400 * 1000));

  const keys = [];
  try {
    for (const d of dates) {
      let cursor;
      do {
        const page = await kv.list({ prefix: "fb:" + d + ":", cursor, limit: 1000 });
        for (const k of page.keys) keys.push(k.name);
        cursor = page.list_complete ? null : page.cursor;
      } while (cursor);
    }
  } catch (e) {
    return json({ error: "kv_error" }, 503);
  }
  // 키에 epoch ms 가 들어가므로 사전 역순 정렬이 곧 최신순이다.
  keys.sort().reverse();

  const items = [];
  for (const name of keys) {
    if (items.length >= limit) break;
    const raw = await kv.get(name);
    if (!raw) continue;
    try {
      items.push(JSON.parse(raw));
    } catch (e) {}
  }
  return json({ days, from: dates[dates.length - 1], to: dates[0], count: items.length, items });
}
