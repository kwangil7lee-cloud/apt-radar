// 내집컷(apt-radar) '오늘의 변동' 웹 푸시 발송 — POST /api/push/send (관리자 전용)
//
// 필요한 설정 (Cloudflare Pages 대시보드, 프로젝트 apt-radar):
//   - KV 바인딩 RADAR_EVENTS (push:sub:* 구독 · push:last 마지막 발송 요약)
//   - 환경 변수 RADAR_ADMIN_TOKEN (기존 관리자 조회와 같은 값)
//   - VAPID_PUBLIC_KEY · VAPID_PRIVATE_KEY · VAPID_SUBJECT (config.js 와 같은 값, 비밀키는 Secret)
//
// 인증: 헤더 x-radar-admin: <RADAR_ADMIN_TOKEN>
//   - 미설정 503 admin_not_configured · 불일치 401 unauthorized · KV 없음 503 kv_not_bound · VAPID 없음 503 vapid_not_configured
//
// 요청 본문(JSON, 2KB 이하):
//   { count: 12, date: "2026-12-28", skip: 0, max: 45, dryRun: false }
//   - count: 오늘의 변동 단지 수(필수, 정수). 0 이면 아무것도 보내지 않고 skipped:"no_changes" 로 끝난다.
//   - date:  YYYY-MM-DD (선택, 기본 KST 오늘) — 문구·딥링크(utm_content)에 쓴다.
//   - skip:  이어 보내기 시작 위치(선택). max: 한 번에 보낼 최대 인원(1~45, 기본 45).
//   - dryRun: true 면 발송·삭제 없이 대상 수와 문구만 돌려준다.
//
// 문구(서버 고정):
//   제목 "내집컷 · 오늘의 변동" · 본문 "새로 N곳이 갱신됐어요. 내 조건 기준으로 확인해 보세요."
//   클릭 "https://apt-radar-5gh.pages.dev/?utm_source=webpush&utm_campaign=daily_change&utm_content=YYYYMMDD"
//
// 동작:
//   1) KV push:sub:* 목록을 페이지 단위로 읽는다(최대 10페이지 = 1만 구독, 넘으면 truncated:true)
//   2) skip 부터 max 명까지: RFC 8291 aes128gcm 암호화 + VAPID JWT 서명 → 푸시 서비스로 fetch POST
//   3) 응답 404/410(만료·해지된 구독)은 KV 에서 자동 삭제한다(removed)
//   4) 마지막 발송 요약을 push:last 에 남긴다
//   - Cloudflare Workers 무료 요금제는 요청당 외부 fetch(subrequest) 50회 한도라 한 번에 45명까지 보낸다.
//     남은 인원(deferred)이 있으면 응답의 nextSkip 을 넘겨 다시 호출하면 이어서 보낸다(scripts/send_daily_push.py 가 자동 반복).

import { buildPushRequest, isValidVapidPublicKey, isValidVapidPrivateKey } from "../../_lib/webpush.js";

const PREFIX = "push:sub:";
const LAST_KEY = "push:last";
const COUNT_KEY = "push:count";
const SITE_ORIGIN = "https://apt-radar-5gh.pages.dev";
const MAX_PAGES = 10;
const PAGE_SIZE = 1000;
const MAX_SENDS_PER_RUN = 45;
const MAX_SKIP = 5000;
const MAX_COUNT = 99999;
const CONCURRENCY = 10;
const MAX_BODY_BYTES = 2048;
const LAST_TTL_SEC = 90 * 86400;

function json(obj, status) {
  return new Response(JSON.stringify(obj), {
    status: status || 200,
    headers: { "content-type": "application/json; charset=utf-8", "cache-control": "no-store" },
  });
}

function kstDate(ts) {
  return new Date((ts || Date.now()) + 9 * 3600 * 1000).toISOString().slice(0, 10);
}

async function sha256Bytes(text) {
  return new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text)));
}

async function timingSafeEqual(a, b) {
  if (typeof a !== "string" || typeof b !== "string") return false;
  const da = await sha256Bytes(a);
  const db = await sha256Bytes(b);
  let diff = 0;
  for (let i = 0; i < da.length; i++) diff |= da[i] ^ db[i];
  return diff === 0;
}

function readVapid(env) {
  const e = env || {};
  const publicKey = typeof e.VAPID_PUBLIC_KEY === "string" ? e.VAPID_PUBLIC_KEY.trim() : "";
  const privateKey = typeof e.VAPID_PRIVATE_KEY === "string" ? e.VAPID_PRIVATE_KEY.trim() : "";
  const subject = typeof e.VAPID_SUBJECT === "string" ? e.VAPID_SUBJECT.trim() : "";
  if (!isValidVapidPublicKey(publicKey) || !isValidVapidPrivateKey(privateKey)) return null;
  if (!/^(mailto:|https:\/\/)/i.test(subject)) return null;
  return { publicKey, privateKey, subject };
}

function fmtCount(n) {
  return String(Math.floor(Number(n) || 0)).replace(/\B(?=(\d{3})+(?!\d))/g, ",");
}

// 푸시 문구 — 제목·본문·딥링크를 서버에서 고정한다(관리자여도 임의 문구는 보낼 수 없다).
export function buildDailyPushPayload(count, date, siteOrigin) {
  const d = /^\d{4}-\d{2}-\d{2}$/.test(String(date || "")) ? date : kstDate();
  const base = String(siteOrigin || SITE_ORIGIN).replace(/\/+$/, "");
  return {
    title: "내집컷 · 오늘의 변동",
    body: "새로 " + fmtCount(count) + "곳이 갱신됐어요. 내 조건 기준으로 확인해 보세요.",
    url: base + "/?utm_source=webpush&utm_campaign=daily_change&utm_content=" + d.replace(/-/g, ""),
    tag: "naejipcut-daily-change-" + d,
  };
}

async function listSubKeys(kv) {
  const keys = [];
  let pages = 0;
  let truncated = false;
  let cursor = "";
  while (true) {
    if (pages >= MAX_PAGES) {
      truncated = true;
      break;
    }
    const opts = { prefix: PREFIX, limit: PAGE_SIZE };
    if (cursor) opts.cursor = cursor;
    const page = await kv.list(opts);
    pages++;
    const list = (page && page.keys) || [];
    for (let i = 0; i < list.length; i++) {
      if (list[i] && list[i].name) keys.push(list[i].name);
    }
    if (!page || page.list_complete || !page.cursor) break;
    cursor = page.cursor;
  }
  return { keys, pages, truncated };
}

async function sendOne(rec, payload, vapid, jwtCache) {
  let built;
  try {
    built = await buildPushRequest(rec, payload, vapid, { ttl: 86400, jwtCache });
  } catch (e) {
    return { status: 0, invalid: true };
  }
  try {
    const init = built.init;
    try {
      if (typeof AbortSignal !== "undefined" && typeof AbortSignal.timeout === "function") {
        init.signal = AbortSignal.timeout(8000);
      }
    } catch (e) { /* 타임아웃 시그널 미지원 런타임은 그냥 보낸다 */ }
    const res = await fetch(built.url, init);
    return { status: res ? res.status : 0, invalid: false };
  } catch (e) {
    return { status: -1, invalid: false };
  }
}

export async function onRequestPost({ request, env }) {
  const token = env && env.RADAR_ADMIN_TOKEN;
  if (!token) return json({ error: "admin_not_configured" }, 503);
  const given = request.headers.get("x-radar-admin") || "";
  if (!given || !(await timingSafeEqual(given, token))) {
    return json({ error: "unauthorized" }, 401);
  }
  const kv = env && env.RADAR_EVENTS;
  if (!kv) return json({ error: "kv_not_bound" }, 503);
  const vapid = readVapid(env);
  if (!vapid) return json({ error: "vapid_not_configured" }, 503);

  let body = {};
  try {
    const raw = await request.text();
    if (raw && raw.length > MAX_BODY_BYTES) return json({ error: "bad_size" }, 413);
    if (raw) body = JSON.parse(raw);
  } catch (e) {
    return json({ error: "bad_json" }, 400);
  }
  if (!body || typeof body !== "object" || Array.isArray(body)) return json({ error: "bad_json" }, 400);

  const rawCount = body.count;
  const count = typeof rawCount === "number" ? rawCount : parseInt(String(rawCount == null ? "" : rawCount), 10);
  if (typeof count !== "number" || !isFinite(count) || Math.floor(count) !== count || count < 0 || count > MAX_COUNT) {
    return json({ error: "bad_count" }, 400);
  }
  const date = typeof body.date === "string" && /^\d{4}-\d{2}-\d{2}$/.test(body.date) ? body.date : kstDate();
  if (count === 0) {
    return json({ ok: true, date, count: 0, sent: 0, skipped: "no_changes" }, 200);
  }

  const payload = buildDailyPushPayload(count, date, body.siteOrigin && /^https:\/\/[a-z0-9.-]+$/i.test(String(body.siteOrigin)) ? body.siteOrigin : SITE_ORIGIN);
  const dryRun = body.dryRun === true;
  const skipRaw = parseInt(String(body.skip == null ? "0" : body.skip), 10);
  const skip = isNaN(skipRaw) ? 0 : Math.max(0, Math.min(MAX_SKIP, skipRaw));
  const maxRaw = parseInt(String(body.max == null ? String(MAX_SENDS_PER_RUN) : body.max), 10);
  const max = isNaN(maxRaw) ? MAX_SENDS_PER_RUN : Math.max(1, Math.min(MAX_SENDS_PER_RUN, maxRaw));

  let listed;
  try {
    listed = await listSubKeys(kv);
  } catch (e) {
    return json({ error: "kv_error" }, 503);
  }
  const keys = listed.keys;
  const batch = keys.slice(skip, skip + max);
  const deferred = Math.max(0, keys.length - skip - batch.length);

  if (dryRun) {
    return json(
      {
        ok: true,
        dryRun: true,
        date,
        count,
        subscribers: keys.length,
        wouldSend: batch.length,
        deferred,
        truncated: listed.truncated,
        pages: listed.pages,
        payload,
      },
      200
    );
  }

  const summary = {
    ok: true,
    date,
    count,
    subscribers: keys.length,
    processed: 0,
    sent: 0,
    removed: 0,
    failed: 0,
    invalid: 0,
    deferred,
    truncated: listed.truncated,
    pages: listed.pages,
    done: deferred === 0,
  };
  const statuses = {};
  const jwtCache = new Map();
  const delKeys = [];

  for (let i = 0; i < batch.length; i += CONCURRENCY) {
    const chunk = batch.slice(i, i + CONCURRENCY);
    const raws = await Promise.all(
      chunk.map((k) =>
        Promise.resolve(kv.get(k)).catch(() => null)
      )
    );
    const results = await Promise.all(
      chunk.map(async (key, idx) => {
        const raw = raws[idx];
        if (!raw) return null;
        let rec = null;
        try {
          rec = JSON.parse(raw);
        } catch (e) {
          rec = null;
        }
        if (!rec || typeof rec !== "object" || !rec.endpoint || !rec.p256dh || !rec.auth) {
          return { status: 0, invalid: true };
        }
        return sendOne(rec, payload, vapid, jwtCache);
      })
    );
    for (let j = 0; j < results.length; j++) {
      summary.processed++;
      const r = results[j];
      if (!r) continue;
      if (r.invalid) summary.invalid++;
      else if (r.status >= 200 && r.status < 300) summary.sent++;
      else if (r.status === 404 || r.status === 410) {
        summary.removed++;
        delKeys.push(chunk[j]);
      } else summary.failed++;
      const sk = String(r.status);
      statuses[sk] = (statuses[sk] || 0) + 1;
    }
  }

  for (let i = 0; i < delKeys.length; i++) {
    try {
      await kv.delete(delKeys[i]);
    } catch (e) { /* 삭제 실패한 만료 구독은 다음 발송에서 다시 시도한다 */ }
  }
  // 만료 구독을 지운 만큼 즉시 카운터(push:count, subscribe.js 가 함께 갱신)도 줄인다.
  if (delKeys.length > 0) {
    try {
      const curCount = parseInt((await kv.get(COUNT_KEY)) || "0", 10) || 0;
      await kv.put(COUNT_KEY, String(Math.max(0, curCount - delKeys.length)));
    } catch (e) { /* 카운터 실패는 발송 결과에 영향을 주지 않는다 */ }
  }

  summary.nextSkip = skip + batch.length - summary.removed;
  summary.done = summary.deferred === 0;
  summary.statuses = statuses;

  const last = {
    date,
    ts: new Date().toISOString(),
    count,
    subscribers: keys.length,
    sent: summary.sent,
    removed: summary.removed,
    failed: summary.failed,
    deferred: summary.deferred,
  };
  try {
    await kv.put(LAST_KEY, JSON.stringify(last), { expirationTtl: LAST_TTL_SEC });
  } catch (e) { /* 요약 저장 실패는 발송 결과에 영향을 주지 않는다 */ }

  return json(summary, 200);
}
