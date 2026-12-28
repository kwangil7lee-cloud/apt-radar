// 내집컷(apt-radar) 관리자 전용 웹 푸시 구독 현황 — GET /api/push/stats
//
// 필요한 설정: KV 바인딩 RADAR_EVENTS · 환경 변수 RADAR_ADMIN_TOKEN (기존 /api/event·/api/feedback·/api/auth/stats 와 같은 값)
//
// 인증: 헤더 x-radar-admin 에 RADAR_ADMIN_TOKEN 과 같은 값을 넣는다.
//   - RADAR_ADMIN_TOKEN 미설정 → 503 { error: "admin_not_configured" }
//   - 헤더 없음·불일치 → 401 { error: "unauthorized" }
//   - KV 바인딩 없음 → 503 { error: "kv_not_bound" }
//   응답 헤더는 항상 cache-control: no-store.
//
// 응답: { subscribers, listed, counter, truncated, pages, lastSend, generatedAt }
//   - subscribers: KV RADAR_EVENTS 의 push:sub:* 키 수 (키 목록만 세고 값은 읽지 않는다)
//     · KV list() 는 결과 전파가 늦어(실측 6~11초, 문서상 최대 60초) 구독 직후 0으로 보일 수 있다.
//       subscribe.js·send.js 가 함께 갱신하는 즉시 카운터(push:count)와 비교해 큰 쪽을 보고한다.
//     · listed = list() 로 센 개수(정본), counter = push:count 카운터 값
//   - lastSend: 마지막 발송 요약(push:last) 또는 null — { date, ts, count, subscribers, sent, removed, failed, deferred }
// 개인정보 0개 원칙: endpoint·키 값·구독 식별자 등 개별 구독 정보는 어떤 형태로도 반환하지 않는다.

const PREFIX = "push:sub:";
const COUNT_KEY = "push:count";
const MAX_PAGES = 10;
const PAGE_SIZE = 1000;

function json(obj, status) {
  return new Response(JSON.stringify(obj), {
    status: status || 200,
    headers: { "content-type": "application/json; charset=utf-8", "cache-control": "no-store" },
  });
}

async function sha256Bytes(text) {
  return new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text)));
}

// feedback.js·auth/stats.js 와 같은 방식: 길이가 달라도 같은 시간이 걸리도록 둘 다 해시한 뒤 비교한다.
async function timingSafeEqual(a, b) {
  if (typeof a !== "string" || typeof b !== "string") return false;
  const da = await sha256Bytes(a);
  const db = await sha256Bytes(b);
  let diff = 0;
  for (let i = 0; i < da.length; i++) diff |= da[i] ^ db[i];
  return diff === 0;
}

export async function onRequestGet({ request, env }) {
  const token = env && env.RADAR_ADMIN_TOKEN;
  if (!token) return json({ error: "admin_not_configured" }, 503);
  const given = request.headers.get("x-radar-admin") || "";
  if (!given || !(await timingSafeEqual(given, token))) {
    return json({ error: "unauthorized" }, 401);
  }
  const kv = env && env.RADAR_EVENTS;
  if (!kv) return json({ error: "kv_not_bound" }, 503);

  let listed = 0;
  let pages = 0;
  let truncated = false;
  let cursor = "";

  try {
    while (true) {
      if (pages >= MAX_PAGES) {
        truncated = true;
        break;
      }
      const opts = { prefix: PREFIX, limit: PAGE_SIZE };
      if (cursor) opts.cursor = cursor;
      const page = await kv.list(opts);
      pages++;
      const keys = (page && page.keys) || [];
      listed += keys.length;
      if (!page || page.list_complete || !page.cursor) break;
      cursor = page.cursor;
    }
  } catch (e) {
    return json({ error: "kv_error" }, 503);
  }

  // 즉시 카운터(push:count) — list() 전파 지연으로 방금 구독이 0으로 보이지 않게 큰 쪽을 쓴다.
  let counter = 0;
  if (!truncated) {
    try {
      counter = parseInt((await kv.get(COUNT_KEY)) || "0", 10) || 0;
      if (counter < 0) counter = 0;
    } catch (e) {
      counter = 0;
    }
  }
  const subscribers = Math.max(listed, counter);

  let lastSend = null;
  try {
    const raw = await kv.get("push:last");
    if (raw) lastSend = JSON.parse(raw);
  } catch (e) {
    lastSend = null;
  }

  return json({ subscribers, listed, counter, truncated, pages, lastSend, generatedAt: new Date().toISOString() }, 200);
}
