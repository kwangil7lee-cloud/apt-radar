// 내집컷(구 apt-radar) 2주 검증 이벤트 수집 (Cloudflare Pages Functions + KV)
//
// 필요한 설정 (Cloudflare 대시보드, Pages 프로젝트 apt-radar):
//   1. KV 네임스페이스 생성 후 바인딩 이름을 RADAR_EVENTS 로 연결 (Production + Preview)
//   2. 환경 변수 RADAR_ADMIN_TOKEN 설정 (집계 조회용, 임의의 긴 문자열)
// 바인딩이 없으면 POST 는 202 {stored:false} 로 응답하고 앱 동작에는 영향이 없다.
//
// 개인정보 원칙: 현금·연소득 금액은 받지 않는다(구간만). 익명 ID 는 해시해서만 저장한다.

const EVENTS = new Set([
  "visit", "input_start", "input_complete", "result_view", "empty_result",
  "card_click", "save_condition", "save_card", "share_link", "share_click",
  "return_visit", "new_homes_view", "preset_click",
  "flex_save", "flex_share", "flex_copy",
  "imjang_open", "imjang_check", "imjang_copy_msg",
  "imjang_save", "imjang_compare_open", "imjang_judge_copy",
  "cpa_click",
  "signal_bar_click", "signal_province_select",
  "rank_view", "rank_card_save", "rank_share_link",
  "myhome_save", "myhome_analysis_view", "myhome_tradeup_click",
]);

function json(obj, status) {
  return new Response(JSON.stringify(obj), {
    status: status || 200,
    headers: { "content-type": "application/json; charset=utf-8", "cache-control": "no-store" },
  });
}

function kstDate() {
  return new Date(Date.now() + 9 * 3600 * 1000).toISOString().slice(0, 10);
}

function clean(v, max) {
  const s = String(v == null ? "" : v).toLowerCase();
  return /^[a-z0-9_-]+$/.test(s) && s.length <= (max || 32) ? s : null;
}

async function sha256Hex(text) {
  const buf = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return [...new Uint8Array(buf)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

async function bump(kv, key) {
  const cur = parseInt((await kv.get(key)) || "0", 10) || 0;
  await kv.put(key, String(cur + 1), { expirationTtl: 180 * 86400 });
}

export async function onRequestPost({ request, env }) {
  const origin = request.headers.get("origin");
  if (origin) {
    let sameHost = false;
    try {
      sameHost = new URL(origin).host === new URL(request.url).host;
    } catch (e) {
      sameHost = false;
    }
    if (!sameHost) {
      return json({ stored: false, reason: "bad_origin" }, 403);
    }
  }
  let body;
  try {
    const raw = await request.text();
    if (!raw || raw.length > 4096) return json({ stored: false, reason: "bad_size" }, 413);
    body = JSON.parse(raw);
  } catch (e) {
    return json({ stored: false, reason: "bad_json" }, 400);
  }
  if (!body || typeof body !== "object" || Array.isArray(body)) return json({ stored: false, reason: "bad_json" }, 400);
  const event = clean(body.event, 32);
  if (!event || !EVENTS.has(event)) return json({ stored: false, reason: "bad_event" }, 400);
  const source = clean(body.source, 24) || "direct";
  const device = clean(body.device, 16) || "unknown";
  const anon = String(body.anon || "");
  if (!anon || anon.length > 80) return json({ stored: false, reason: "bad_anon" }, 400);

  // props 는 구간 값만 허용한다. 숫자 금액이 들어오면 버린다.
  const props = {};
  if (body.props && typeof body.props === "object") {
    for (const [k, v] of Object.entries(body.props)) {
      const ck = clean(k, 32);
      const cv = clean(v, 32);
      if (ck && cv && !/^\d{4,}$/.test(cv)) props[ck] = cv;
    }
  }

  const kv = env.RADAR_EVENTS;
  if (!kv) return json({ stored: false, reason: "kv_not_bound" }, 202);

  const date = kstDate();
  const hash = (await sha256Hex(anon)).slice(0, 24);

  const jobs = [
    bump(kv, `cnt:${date}:${event}`),
    bump(kv, `cnt:${date}:${event}:src:${source}`),
    bump(kv, `cnt:${date}:${event}:device:${device}`),
  ];
  for (const [k, v] of Object.entries(props)) {
    jobs.push(bump(kv, `cnt:${date}:${event}:${k}:${v}`));
  }
  // 일별 고유 사용자 수 (이벤트별)
  const uniqKey = `uniq:${date}:${event}:${hash}`;
  if (!(await kv.get(uniqKey))) {
    jobs.push(kv.put(uniqKey, "1", { expirationTtl: 90 * 86400 }));
    jobs.push(bump(kv, `ucnt:${date}:${event}`));
  }
  await Promise.all(jobs);
  return json({ stored: true }, 202);
}

// 집계 조회: GET /api/event?from=2026-12-20&to=2027-01-02
// 헤더 x-radar-admin 에 RADAR_ADMIN_TOKEN 과 같은 값을 넣어야 한다.
export async function onRequestGet({ request, env }) {
  if (!env.RADAR_ADMIN_TOKEN || request.headers.get("x-radar-admin") !== env.RADAR_ADMIN_TOKEN) {
    return json({ error: "unauthorized" }, 401);
  }
  const kv = env.RADAR_EVENTS;
  if (!kv) return json({ error: "kv_not_bound" }, 503);

  const url = new URL(request.url);
  const from = url.searchParams.get("from") || "0000-00-00";
  const to = url.searchParams.get("to") || "9999-99-99";
  const out = {};
  for (const prefix of ["cnt:", "ucnt:"]) {
    let cursor;
    do {
      const page = await kv.list({ prefix, cursor, limit: 1000 });
      for (const key of page.keys) {
        const date = key.name.split(":")[1] || "";
        if (date < from || date > to) continue;
        out[key.name] = parseInt((await kv.get(key.name)) || "0", 10) || 0;
      }
      cursor = page.list_complete ? null : page.cursor;
    } while (cursor);
  }
  return json({ from, to, counters: out });
}
