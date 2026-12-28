// 내집컷(apt-radar) 관리자 전용 로그인 등록 수 집계 — GET /api/auth/stats
//
// 필요한 설정 (Cloudflare Pages 대시보드, 프로젝트 apt-radar):
//   - KV 바인딩 RADAR_EVENTS (이벤트·로그인 레코드 공용)
//   - 환경 변수 RADAR_ADMIN_TOKEN (기존 /api/event·/api/feedback 관리자 조회와 같은 값)
//
// 인증: 헤더 x-radar-admin 에 RADAR_ADMIN_TOKEN 과 같은 값을 넣는다.
//   - RADAR_ADMIN_TOKEN 미설정 → 503 { error: "admin_not_configured" }
//   - 헤더 없음·불일치 → 401 { error: "unauthorized" }
//   - KV 바인딩 없음 → 503 { error: "kv_not_bound" }
//   응답 헤더는 항상 cache-control: no-store.
//
// 집계 대상: KV RADAR_EVENTS 의 user:* 키 + 계정 통합 키(값 get 없이 키 이름만 센다).
//   - total:   전체 user:* 키 수(계정 통합 후에는 canonical 계정 레코드 수 = 사람 수)
//   - kakao:   user:kakao:* 키 수
//   - google:  user:google:* 키 수
//   - other:   그 외 user:* 키 수
//   - linked / linkedKakao / linkedGoogle: 다른 계정에 통합된 추가 제공자 계정 수(auth:link:<provider>:*)
//   - accounts: { kakao, google, other } — 제공자별 로그인 계정 수 = user:* + auth:link:*
//   - emailIndexed: 인증된 이메일 해시 인덱스 수(auth:email:*)
//   - truncated: KV list 페이지 상한(MAX_PAGES)에 걸려 일부만 셌는지 여부
//   - pages: 실제 kv.list 호출 횟수
//
// 개인정보 0개 원칙: userId·hashId·nickname 값·조건 값 등 개별 사용자 식별 정보는
// 어떤 형태로도 반환하지 않는다. 돌려주는 것은 집계 숫자뿐이다.
//
// 기본 호출(GET /api/auth/stats)은 KV list() 만으로 끝난다(값 get 없음).
// include=details 쿼리를 붙였을 때만 최대 200건까지 레코드를 읽어
// nickname 설정 여부·조건 저장 여부·관심 단지 개수 같은 boolean/숫자만 합산한다.

const MAX_PAGES = 10;
const PAGE_SIZE = 1000;
const DETAIL_MAX_RECORDS = 200;
const DETAIL_CONCURRENCY = 20;

function json(obj, status) {
  return new Response(JSON.stringify(obj), {
    status: status || 200,
    headers: { "content-type": "application/json; charset=utf-8", "cache-control": "no-store" },
  });
}

async function sha256Bytes(text) {
  return new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text)));
}

// feedback.js 와 같은 방식: 길이가 달라도 같은 시간이 걸리도록 둘 다 해시한 뒤 비교한다.
async function timingSafeEqual(a, b) {
  if (typeof a !== "string" || typeof b !== "string") return false;
  const da = await sha256Bytes(a);
  const db = await sha256Bytes(b);
  let diff = 0;
  for (let i = 0; i < da.length; i++) diff |= da[i] ^ db[i];
  return diff === 0;
}

function isNonEmptyString(v) {
  return typeof v === "string" && v.length > 0;
}

// 빈 껍데기({}·[]·공백 문자열)는 "저장됨"으로 세지 않는다.
// null/undefined 만 보면 클라이언트가 보낸 imjang: {} 같은 값이 hasImjang 에 잡힌다.
function hasNonEmptyValue(v) {
  if (v === null || v === undefined) return false;
  if (typeof v === "string") return v.trim().length > 0;
  if (Array.isArray(v)) return v.length > 0;
  if (typeof v === "object") return Object.keys(v).length > 0;
  return true;
}

// 레코드 하나에서 boolean/숫자만 뽑아 합산한다. 문자열 값은 어디에도 담지 않는다.
function summarizeRecord(rec, acc) {
  if (!rec || typeof rec !== "object" || Array.isArray(rec)) return;
  if (isNonEmptyString(rec.nickname)) acc.nicknameSet++;
  if (isNonEmptyString(rec.customNickname)) acc.customNicknameSet++;
  if (hasNonEmptyValue(rec.condition)) acc.hasSavedCondition++;
  if (hasNonEmptyValue(rec.savedSnapshot)) acc.hasSavedSnapshot++;
  if (Array.isArray(rec.watchlist)) {
    acc.watchlistCount += rec.watchlist.length;
    if (rec.watchlist.length > 0) acc.watchlistUsers++;
  }
  if (hasNonEmptyValue(rec.imjang)) acc.hasImjang++;
}

async function getRaw(kv, key) {
  try {
    return await kv.get(key);
  } catch (e) {
    return null;
  }
}

async function collectDetails(kv, keys) {
  const acc = {
    scanned: 0,
    nicknameSet: 0,
    customNicknameSet: 0,
    hasSavedCondition: 0,
    hasSavedSnapshot: 0,
    watchlistCount: 0,
    watchlistUsers: 0,
    hasImjang: 0,
  };
  for (let i = 0; i < keys.length; i += DETAIL_CONCURRENCY) {
    const batch = keys.slice(i, i + DETAIL_CONCURRENCY);
    const raws = await Promise.all(batch.map((k) => getRaw(kv, k)));
    for (let j = 0; j < raws.length; j++) {
      acc.scanned++;
      const raw = raws[j];
      if (!raw) continue;
      let rec = null;
      try {
        rec = JSON.parse(raw);
      } catch (e) {
        rec = null;
      }
      summarizeRecord(rec, acc);
    }
  }
  return acc;
}

async function listPrefix(kv, prefix, onKey) {
  let pages = 0;
  let truncated = false;
  let cursor = "";
  while (true) {
    if (pages >= MAX_PAGES) {
      truncated = true;
      break;
    }
    const opts = { prefix, limit: PAGE_SIZE };
    if (cursor) opts.cursor = cursor;
    const page = await kv.list(opts);
    pages++;
    const keys = (page && page.keys) || [];
    for (let i = 0; i < keys.length; i++) {
      const name = keys[i] && keys[i].name ? String(keys[i].name) : "";
      if (name) onKey(name);
    }
    if (!page || page.list_complete || !page.cursor) break;
    cursor = page.cursor;
  }
  return { pages, truncated };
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

  let includeDetails = false;
  try {
    const url = new URL(request.url);
    includeDetails = url.searchParams.get("include") === "details";
  } catch (e) {
    includeDetails = false;
  }

  const counts = { total: 0, kakao: 0, google: 0, other: 0 };
  const linkedCounts = { kakao: 0, google: 0, other: 0 };
  let emailIndexed = 0;
  const detailKeys = [];
  let pages = 0;
  let truncated = false;

  try {
    const userRes = await listPrefix(kv, "user:", (name) => {
      counts.total++;
      if (name.indexOf("user:kakao:") === 0) counts.kakao++;
      else if (name.indexOf("user:google:") === 0) counts.google++;
      else counts.other++;
      if (includeDetails && detailKeys.length < DETAIL_MAX_RECORDS) detailKeys.push(name);
    });
    pages += userRes.pages;
    if (userRes.truncated) truncated = true;
    const linkRes = await listPrefix(kv, "auth:link:", (name) => {
      if (name.indexOf("auth:link:kakao:") === 0) linkedCounts.kakao++;
      else if (name.indexOf("auth:link:google:") === 0) linkedCounts.google++;
      else linkedCounts.other++;
    });
    pages += linkRes.pages;
    if (linkRes.truncated) truncated = true;
    const emailRes = await listPrefix(kv, "auth:email:", () => {
      emailIndexed++;
    });
    pages += emailRes.pages;
    if (emailRes.truncated) truncated = true;
  } catch (e) {
    return json({ error: "kv_error" }, 503);
  }

  const out = {
    total: counts.total,
    kakao: counts.kakao,
    google: counts.google,
    other: counts.other,
    linked: linkedCounts.kakao + linkedCounts.google + linkedCounts.other,
    linkedKakao: linkedCounts.kakao,
    linkedGoogle: linkedCounts.google,
    accounts: {
      kakao: counts.kakao + linkedCounts.kakao,
      google: counts.google + linkedCounts.google,
      other: counts.other + linkedCounts.other,
    },
    emailIndexed,
    truncated,
    pages,
    generatedAt: new Date().toISOString(),
  };

  if (includeDetails) {
    const d = await collectDetails(kv, detailKeys);
    out.details = {
      limit: DETAIL_MAX_RECORDS,
      capped: counts.total > detailKeys.length,
      scanned: d.scanned,
      nicknameSet: d.nicknameSet,
      customNicknameSet: d.customNicknameSet,
      hasSavedCondition: d.hasSavedCondition,
      hasSavedSnapshot: d.hasSavedSnapshot,
      watchlistCount: d.watchlistCount,
      watchlistUsers: d.watchlistUsers,
      hasImjang: d.hasImjang,
    };
  }

  return json(out, 200);
}
