// 내집컷(apt-radar) 웹 푸시 구독 등록·해지 — POST · DELETE /api/push/subscribe (공개 호출 가능)
//
// 필요한 설정 (Cloudflare Pages 대시보드, 프로젝트 apt-radar):
//   - KV 바인딩 RADAR_EVENTS (이벤트·로그인 레코드와 공용 — 새 바인딩 없음)
//
// 저장 키: push:sub:{sha256(endpoint 앞 64자리 16진)}  (엔드포인트 원문은 키에 쓰지 않는다)
// 값(JSON): { v:1, endpoint, p256dh, auth, createdAt, updatedAt }
//   - 브라우저 PushSubscription 의 endpoint · keys.p256dh · keys.auth 만 저장한다. IP·UA·계정 정보는 저장하지 않는다.
// 구독자 수 카운터: push:count (정수 문자열) — 새 구독 저장/삭제 때 함께 갱신한다.
//   - Cloudflare KV 의 list() 는 결과 전파가 늦어(실측 6~11초, 문서상 최대 60초) 방금 구독한 사용자가 stats에서 0으로 보인다.
//     stats 는 list() 개수와 이 카운터 중 큰 쪽을 구독자 수로 보고해 '구독 직후 0명' 오표시를 막는다.
//     (동시에 여러 요청이 들어오면 카운터가 조금 어긋날 수 있어 list() 개수를 정본으로 함께 비교한다.)
//   - endpoint 는 https 푸시 서비스 주소만 허용(최대 1024자, 자격증명·기본 포트 외 포트 불가).
//   - p256dh 는 65바이트 비압축 P-256 공개키, auth 는 16바이트 비밀값(base64url)만 허용.
// 도배 방지: 같은 IP 해시로 하루 30건까지만 새 저장을 허용한다(push_cnt:{KST날짜}:{해시}, 2일 보관).
//
// 응답:
//   POST   201 { ok:true, subscribed:true, id }  · 400 bad_json/bad_endpoint/bad_keys · 403 bad_origin
//          · 413 bad_size · 429 rate_limited · 503 kv_not_bound
//   DELETE 200 { ok:true, removed }              · 400 bad_endpoint · 403 bad_origin · 503 kv_not_bound

import { b64urlDecode } from "../../_lib/webpush.js";

const KV_PREFIX = "push:sub:";
const COUNT_KEY = "push:count";
const MAX_BODY_BYTES = 4096;
const MAX_ENDPOINT_CHARS = 1024;
const DAILY_LIMIT = 30;
const COOLDOWN_TTL_SEC = 2 * 86400;

function json(obj, status) {
  return new Response(JSON.stringify(obj), {
    status: status || 200,
    headers: { "content-type": "application/json; charset=utf-8", "cache-control": "no-store" },
  });
}

function kstDate() {
  return new Date(Date.now() + 9 * 3600 * 1000).toISOString().slice(0, 10);
}

async function sha256Hex(text) {
  const buf = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return [...new Uint8Array(buf)].map((b) => b.toString(16).padStart(2, "0")).join("");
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

function validateEndpoint(v) {
  if (typeof v !== "string" || v.length < 12 || v.length > MAX_ENDPOINT_CHARS) return null;
  let u;
  try {
    u = new URL(v);
  } catch (e) {
    return null;
  }
  if (u.protocol !== "https:") return null;
  if (u.username || u.password) return null;
  if (u.port && u.port !== "443") return null;
  if (!u.hostname || u.hostname.indexOf(".") === -1) return null;
  return u.href;
}

function isValidP256dh(v) {
  if (typeof v !== "string" || !/^[A-Za-z0-9_-]{80,120}$/.test(v)) return false;
  try {
    const b = b64urlDecode(v);
    return b.length === 65 && b[0] === 4;
  } catch (e) {
    return false;
  }
}

function isValidAuth(v) {
  if (typeof v !== "string" || !/^[A-Za-z0-9_-]{16,32}$/.test(v)) return false;
  try {
    return b64urlDecode(v).length === 16;
  } catch (e) {
    return false;
  }
}

function subKvKey(hash) {
  return KV_PREFIX + hash;
}

export async function onRequestPost({ request, env }) {
  if (!sameOrigin(request)) return json({ ok: false, error: "bad_origin" }, 403);

  let body = null;
  try {
    const raw = await request.text();
    if (!raw || raw.length > MAX_BODY_BYTES) return json({ ok: false, error: "bad_size" }, 413);
    body = JSON.parse(raw);
  } catch (e) {
    return json({ ok: false, error: "bad_json" }, 400);
  }
  if (!body || typeof body !== "object" || Array.isArray(body)) return json({ ok: false, error: "bad_json" }, 400);

  // PushSubscription.toJSON() 모양({ endpoint, keys }) 을 그대로 받거나 { subscription: {...} } 로 감싸도 받는다.
  const sub = body.subscription && typeof body.subscription === "object" && !Array.isArray(body.subscription) ? body.subscription : body;
  const endpoint = validateEndpoint(sub.endpoint);
  if (!endpoint) return json({ ok: false, error: "bad_endpoint" }, 400);
  const keys = sub.keys && typeof sub.keys === "object" ? sub.keys : {};
  if (!isValidP256dh(keys.p256dh) || !isValidAuth(keys.auth)) return json({ ok: false, error: "bad_keys" }, 400);

  const kv = env && env.RADAR_EVENTS;
  if (!kv) return json({ ok: false, error: "kv_not_bound" }, 503);

  const hash = await sha256Hex(endpoint);
  const key = subKvKey(hash);
  const nowIso = new Date().toISOString();

  // 도배 방지: IP 해시 기준 하루 30건
  const ip = (request.headers.get("cf-connecting-ip") || "").trim() || "unknown";
  const ipHash = (await sha256Hex("push-rl:" + ip)).slice(0, 24);
  const dayKey = "push_cnt:" + kstDate() + ":" + ipHash;
  let dayCount = 0;
  let prevCreatedAt = "";
  try {
    dayCount = parseInt((await kv.get(dayKey)) || "0", 10) || 0;
    if (dayCount >= DAILY_LIMIT) return json({ ok: false, error: "rate_limited" }, 429);
    const prevRaw = await kv.get(key);
    const isNew = !prevRaw;
    if (prevRaw) {
      try {
        const prev = JSON.parse(prevRaw);
        if (prev && typeof prev.createdAt === "string") prevCreatedAt = prev.createdAt;
      } catch (e) { /* 깨진 기존 레코드는 새로 덮어쓴다 */ }
    }
    const record = {
      v: 1,
      endpoint,
      p256dh: keys.p256dh,
      auth: keys.auth,
      createdAt: prevCreatedAt || nowIso,
      updatedAt: nowIso,
    };
    await kv.put(key, JSON.stringify(record));
    // 새 구독일 때만 즉시 카운터(push:count)를 +1 — 같은 endpoint 재등록은 카운트하지 않는다.
    if (isNew) {
      try {
        const curCount = parseInt((await kv.get(COUNT_KEY)) || "0", 10) || 0;
        await kv.put(COUNT_KEY, String(curCount + 1));
      } catch (e) { /* 카운터 실패는 구독 결과에 영향을 주지 않는다 */ }
    }
    try {
      await kv.put(dayKey, String(dayCount + 1), { expirationTtl: COOLDOWN_TTL_SEC });
    } catch (e) { /* 제한 카운터 실패는 구독 결과에 영향을 주지 않는다 */ }
  } catch (e) {
    return json({ ok: false, error: "kv_error" }, 503);
  }

  return json({ ok: true, subscribed: true, id: hash.slice(0, 8) }, 201);
}

export async function onRequestDelete({ request, env }) {
  if (!sameOrigin(request)) return json({ ok: false, error: "bad_origin" }, 403);

  let endpointRaw = "";
  try {
    const raw = await request.text();
    if (raw && raw.length <= MAX_BODY_BYTES) {
      const body = JSON.parse(raw);
      if (body && typeof body === "object" && !Array.isArray(body)) {
        const sub = body.subscription && typeof body.subscription === "object" ? body.subscription : body;
        endpointRaw = typeof sub.endpoint === "string" ? sub.endpoint : "";
      }
    }
  } catch (e) {
    endpointRaw = "";
  }
  if (!endpointRaw) {
    try {
      endpointRaw = new URL(request.url).searchParams.get("endpoint") || "";
    } catch (e) {
      endpointRaw = "";
    }
  }
  const endpoint = validateEndpoint(endpointRaw);
  if (!endpoint) return json({ ok: false, error: "bad_endpoint" }, 400);

  const kv = env && env.RADAR_EVENTS;
  if (!kv) return json({ ok: false, error: "kv_not_bound" }, 503);

  const hash = await sha256Hex(endpoint);
  const key = subKvKey(hash);
  try {
    const existed = !!(await kv.get(key));
    if (existed) {
      await kv.delete(key);
      try {
        const curCount = parseInt((await kv.get(COUNT_KEY)) || "0", 10) || 0;
        await kv.put(COUNT_KEY, String(Math.max(0, curCount - 1)));
      } catch (e) { /* 카운터 실패는 삭제 결과에 영향을 주지 않는다 */ }
    }
    return json({ ok: true, removed: existed }, 200);
  } catch (e) {
    return json({ ok: false, error: "kv_error" }, 503);
  }
}
