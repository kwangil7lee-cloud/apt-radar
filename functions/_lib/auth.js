// 내집컷(apt-radar) 선택형 로그인(카카오·구글) + 조건 백업 1단계 — Cloudflare Pages Functions 공용 모듈
//
// 필요한 Cloudflare Pages 환경 변수 (대시보드 → 설정 → 환경 변수 · 바인딩, 모두 Secret 권장):
//   - AUTH_SESSION_SECRET   세션 서명용 임의의 긴 문자열(16자 이상, 32자 이상 권장). 없으면 로그인 기능 전체 비활성.
//   - KAKAO_CLIENT_ID       카카오 개발자 앱 REST API 키.
//   - KAKAO_CLIENT_SECRET   카카오 개발자 앱 '클라이언트 시크릿'. 카카오디벨로퍼스 신규 앱은 기본 '활성화 ON'으로 발급되므로
//                           대부분의 경우 설정 권장(미설정이면 토큰 교환 시 client_secret 파라미터를 생략한다).
//   - GOOGLE_CLIENT_ID      Google Cloud OAuth 2.0 '웹 애플리케이션' 클라이언트 ID
//   - GOOGLE_CLIENT_SECRET  같은 웹 클라이언트 시크릿 (토큰 교환에 필요 — 없으면 google:false)
//   - (선택) AUTH_ALLOWED_ORIGINS  쉼표로 구분한 추가 허용 오리진(예: http://localhost:8788).
//                                  기본 허용은 https://naejipcut.kr, 전환 기간 옛 주소 https://apt-radar-5gh.pages.dev,
//                                  그리고 * .apt-radar-5gh.pages.dev 프리뷰다.
// KV: 기존 바인딩 RADAR_EVENTS 재사용.
//   - user:{provider}:{hashId}  로그인 사용자의 조건·저장 스냅샷·관심 단지·임장 기록(64KB 이하, 탈퇴 시 삭제)
// OAuth Redirect URI (제공자 콘솔에 그대로 등록):
//   - https://naejipcut.kr/api/auth/kakao/callback
//   - https://naejipcut.kr/api/auth/google/callback
//   - (전환 기간 유지) https://apt-radar-5gh.pages.dev/api/auth/kakao/callback · /api/auth/google/callback
// 계정 통합(2026-12-28): 카카오·구글에서 "인증된 이메일"이 확인되면 같은 사람의 두 계정을 하나로 묶는다.
//   - Google OIDC: email 존재 + email_verified === true 일 때만
//   - Kakao OAuth: kakao_account.email 존재 + is_email_valid === true && is_email_verified === true 일 때만
//   - 원문 이메일은 어디에도 저장하지 않는다. 정규화(email.trim().toLowerCase())한 값의 SHA-256 해시만
//     KV auth:email:<hash> 인덱스에 쓴다. 미인증·누락 이메일은 절대 다른 계정과 합치지 않는다.
// 원칙: 전화번호는 요청하지도, 저장하지도 않는다. 토큰 원문·시크릿·원문 이메일은 응답·로그에 남기지 않는다.

const PRIMARY_ORIGIN = "https://naejipcut.kr";
// 전환 기간 동안 옛 주소에서 시작하는 OAuth 로그인도 계속 허용한다(제거 금지).
const LEGACY_ORIGINS = ["https://apt-radar-5gh.pages.dev"];
const PREVIEW_ORIGIN_RE = /^https:\/\/[a-z0-9-]+\.apt-radar-5gh\.pages\.dev$/;
const SESSION_COOKIE = "naejipcut_session";
const STATE_COOKIE = "naejipcut_oauth_state";
const SESSION_TTL_SEC = 90 * 86400;
const STATE_TTL_SEC = 600;
const MAX_SYNC_BYTES = 64 * 1024;
const MAX_WATCHLIST = 200;
const MAX_MY_HOMES = 12;
const MAX_NICKNAME_CHARS = 7;
const KAKAO_SCOPE = "profile_nickname,account_email";
const GOOGLE_SCOPE = "openid email";
const HASH_ID_RE = /^[0-9a-f]{32}$/;
const EMAIL_HASH_RE = /^[0-9a-f]{64}$/;
const EMAIL_INDEX_PREFIX = "auth:email:";
const EMAIL_LINK_PREFIX = "auth:link:";
const ACCOUNT_PROVIDERS = ["kakao", "google"];
const PROVIDER_USER_ID_RE = /^[A-Za-z0-9_-]{1,64}$/;

// ── 기본 유틸 ────────────────────────────────────────────────────────────────

function enc(s) {
  return new TextEncoder().encode(String(s));
}

function bytesToHex(buf) {
  const u = new Uint8Array(buf);
  let out = "";
  for (let i = 0; i < u.length; i++) out += u[i].toString(16).padStart(2, "0");
  return out;
}

async function sha256Bytes(text) {
  return new Uint8Array(await crypto.subtle.digest("SHA-256", enc(text)));
}

async function hmacBytes(secret, msg) {
  const key = await crypto.subtle.importKey("raw", enc(secret), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  const sig = await crypto.subtle.sign("HMAC", key, enc(msg));
  return new Uint8Array(sig);
}

function bufToB64url(buf) {
  const u = new Uint8Array(buf);
  let bin = "";
  for (let i = 0; i < u.length; i++) bin += String.fromCharCode(u[i]);
  return btoa(bin).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

function b64urlToBytes(s) {
  let t = String(s || "").replace(/-/g, "+").replace(/_/g, "/");
  while (t.length % 4) t += "=";
  const bin = atob(t);
  const out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
  return out;
}

function b64urlToText(s) {
  const b = b64urlToBytes(s);
  let out = "";
  for (let i = 0; i < b.length; ) {
    const c = b[i++];
    if (c < 0x80) out += String.fromCharCode(c);
    else if (c < 0xE0) out += String.fromCharCode(((c & 0x1f) << 6) | (b[i++] & 0x3f));
    else if (c < 0xF0) out += String.fromCharCode(((c & 0x0f) << 12) | ((b[i++] & 0x3f) << 6) | (b[i++] & 0x3f));
    else {
      const cp = (((c & 0x07) << 18) | ((b[i++] & 0x3f) << 12) | ((b[i++] & 0x3f) << 6) | (b[i++] & 0x3f)) - 0x10000;
      out += String.fromCharCode(0xd800 + (cp >> 10), 0xdc00 + (cp & 0x3ff));
    }
  }
  return out;
}

function randomHex(bytes) {
  const a = new Uint8Array(bytes);
  crypto.getRandomValues(a);
  return bytesToHex(a);
}

// 길이가 달라도 같은 시간이 걸리도록 둘 다 SHA-256 해시한 뒤 한 바이트씩 비교한다.
async function timingSafeEqualStr(a, b) {
  if (typeof a !== "string" || typeof b !== "string") return false;
  const da = await sha256Bytes("cmp:" + a);
  const db = await sha256Bytes("cmp:" + b);
  let diff = 0;
  for (let i = 0; i < da.length; i++) diff |= da[i] ^ db[i];
  return diff === 0;
}

function cleanNickname(v) {
  if (typeof v !== "string") return "";
  let s = v;
  if (typeof s.normalize === "function") {
    try { s = s.normalize("NFC"); } catch (e) {}
  }
  s = s.replace(/[\u0000-\u001F\u007F\u200B-\u200D\uFEFF]/g, "");
  s = s.replace(/[<>"'`]/g, "");
  s = s.replace(/\s+/g, " ").trim();
  if (s.length > 20) s = s.slice(0, 20);
  return s;
}

// 사용자가 직접 정하는 표시용 닉네임(최대 7자).
// HTML 태그·제어문자·따옴표는 지우고 NFC 로 맞춘 뒤, 글자 수(코드 포인트)로 7자를 검사한다.
// 빈 문자열이면 "기본값(카카오 닉네임)으로 되돌리기" 신호로 취급한다.
function sanitizeCustomNickname(v) {
  if (typeof v !== "string") return { error: "bad_nickname" };
  let s = v;
  if (typeof s.normalize === "function") {
    try { s = s.normalize("NFC"); } catch (e) {}
  }
  s = s.replace(/<[^>]*>/g, "");
  s = s.replace(/[\u0000-\u001F\u007F\u200B-\u200D\uFEFF]/g, "");
  s = s.replace(/[<>"'`]/g, "");
  s = s.replace(/\s+/g, " ").trim();
  if (!s) return { value: "" };
  const chars = Array.from(s);
  if (chars.length > MAX_NICKNAME_CHARS) return { error: "too_long" };
  return { value: chars.join("") };
}

function effectiveNickname(customNickname, oauthNickname) {
  return (typeof customNickname === "string" && customNickname) ? customNickname : (oauthNickname || "");
}

async function readUserRecord(kv, provider, hashId) {
  if (!kv) return null;
  try {
    const raw = await kv.get(userKvKey(provider, hashId));
    if (!raw) return null;
    const rec = JSON.parse(raw);
    return rec && typeof rec === "object" && !Array.isArray(rec) ? rec : null;
  } catch (e) {
    return null;
  }
}

function customNicknameFromRecord(rec) {
  if (!rec || typeof rec.customNickname !== "string") return "";
  const c = sanitizeCustomNickname(rec.customNickname);
  return c.error ? "" : c.value;
}

// ── 인증된 이메일 기반 계정 통합 ─────────────────────────────────────────
//
// KV 키 (기존 RADAR_EVENTS 재사용):
//   - auth:email:<sha256hex>         → { v, userId: "<canonical provider:hashId>", linkedProviders: [..], accounts: { provider: hashId }, updatedAt }
//   - auth:link:<provider>:<hashId>  → { v, userId: "<canonical>", linkedAt }   (canonical 이 아닌 연결 계정의 별칭)
//   - user:<provider>:<hashId>       → canonical 계정의 사용자 레코드 (emailHash·emailVerified·createdAt 포함)
//
// 원칙:
//   * 인증된 이메일만 사용한다(호출부에서 emailVerified === true 인 값만 넘긴다).
//   * 정규화는 email.trim().toLowerCase() 뿐. 원문 이메일은 KV·토큰·응답 어디에도 저장하지 않고 SHA-256 해시만 쓴다.
//   * 데이터 손실 0: 두 계정을 합칠 때 관심 단지·임장 기록은 합집합, 비어 있는 필드는 상대 값으로 채운다.
//   * 기록이 더 풍부한 계정을 canonical 로 유지한다(동률이면 기존 canonical 유지).

function normalizeEmail(v) {
  if (typeof v !== "string") return "";
  const s = v.trim().toLowerCase();
  if (!s || s.length > 254) return "";
  if (s.indexOf("@") <= 0) return "";
  if (/\s/.test(s)) return "";
  return s;
}

async function sha256Hex(text) {
  return bytesToHex(await sha256Bytes(text));
}

function emailIndexKey(emailHash) {
  return EMAIL_INDEX_PREFIX + emailHash;
}

function linkKvKey(provider, hashId) {
  return EMAIL_LINK_PREFIX + provider + ":" + hashId;
}

function parseUserId(userId) {
  if (typeof userId !== "string") return null;
  const m = /^(kakao|google):([0-9a-f]{32})$/.exec(userId);
  return m ? { provider: m[1], hashId: m[2] } : null;
}

function hasNonEmptyValue(v) {
  if (v === null || v === undefined) return false;
  if (typeof v === "string") return v.trim().length > 0;
  if (Array.isArray(v)) return v.length > 0;
  if (typeof v === "object") return Object.keys(v).length > 0;
  return true;
}

function orderProviders(list) {
  const set = {};
  const arr = Array.isArray(list) ? list : [];
  for (let i = 0; i < arr.length; i++) {
    if (ACCOUNT_PROVIDERS.indexOf(arr[i]) !== -1) set[arr[i]] = 1;
  }
  const out = [];
  for (let i = 0; i < ACCOUNT_PROVIDERS.length; i++) {
    if (set[ACCOUNT_PROVIDERS[i]]) out.push(ACCOUNT_PROVIDERS[i]);
  }
  return out;
}

async function readJsonKey(kv, key) {
  if (!kv) return null;
  try {
    const raw = await kv.get(key);
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    return parsed && typeof parsed === "object" && !Array.isArray(parsed) ? parsed : null;
  } catch (e) {
    return null;
  }
}

async function writeJsonKey(kv, key, value) {
  await kv.put(key, JSON.stringify(value));
}

// 레코드에 저장된 인증 이메일 해시. 새 형식은 emailHash, 예전/외부 형식은 email + emailVerified === true 를 해시로 바꿔 읽는다.
async function recordEmailHash(rec) {
  if (!rec || typeof rec !== "object" || rec.emailVerified !== true) return "";
  if (typeof rec.emailHash === "string" && EMAIL_HASH_RE.test(rec.emailHash)) return rec.emailHash;
  if (typeof rec.email === "string") {
    const norm = normalizeEmail(rec.email);
    if (norm) return await sha256Hex(norm);
  }
  return "";
}

function cleanCustomNickname(v) {
  if (typeof v !== "string") return "";
  const c = sanitizeCustomNickname(v);
  return !c || c.error ? "" : c.value;
}

function cleanWatchlistValues(list) {
  const out = [];
  const seen = {};
  const arr = Array.isArray(list) ? list : [];
  for (let i = 0; i < arr.length; i++) {
    const v = arr[i];
    if (typeof v !== "string") continue;
    const id = v.replace(/[<>"'`\u0000-\u001F]/g, "").trim().slice(0, 80);
    if (!id || seen[id]) continue;
    seen[id] = 1;
    out.push(id);
    if (out.length >= MAX_WATCHLIST) break;
  }
  return out;
}

function mergeImjangRecords(winIj, loseIj) {
  const wOk = winIj && typeof winIj === "object" && !Array.isArray(winIj);
  const lOk = loseIj && typeof loseIj === "object" && !Array.isArray(loseIj);
  if (!wOk && !lOk) return null;
  if (!wOk) return loseIj;
  if (!lOk) return winIj;
  const out = {};
  const wkeys = Object.keys(winIj);
  for (let i = 0; i < wkeys.length; i++) out[wkeys[i]] = winIj[wkeys[i]];
  const lkeys = Object.keys(loseIj);
  for (let i = 0; i < lkeys.length; i++) {
    if (!Object.prototype.hasOwnProperty.call(out, lkeys[i])) out[lkeys[i]] = loseIj[lkeys[i]];
  }
  return out;
}

function earliestIso(a, b) {
  const va = typeof a === "string" && a ? a : "";
  const vb = typeof b === "string" && b ? b : "";
  if (!va) return vb;
  if (!vb) return va;
  const ta = Date.parse(va), tb = Date.parse(vb);
  if (!isNaN(ta) && !isNaN(tb)) return ta <= tb ? va : vb;
  return va;
}

function cleanMyHomeText(v, max) {
  return String(v == null ? "" : v).replace(/[<>"'`\u0000-\u001F]/g, "").trim().slice(0, max);
}

// 내집 등록·분석(내집 분석) 저장 목록 — 단지 cid·전용면적(평형)과 사용자가 넣은 선택 금액(남은 주담대·매수가·예상 매도가·취득연도).
// 정해진 필드만 남기고, 형식이 깨진 항목이 하나라도 있으면 bad_my_homes 로 거절한다.
function cleanMyHomes(list) {
  const arr = Array.isArray(list) ? list : [];
  const out = [];
  const seen = {};
  const num = (v, max) => { const n = Number(v); return isFinite(n) && n > 0 ? Math.min(Math.round(n), max) : 0; };
  for (let i = 0; i < arr.length && out.length < MAX_MY_HOMES; i++) {
    const h = arr[i];
    if (!h || typeof h !== "object" || Array.isArray(h)) return null;
    const cid = cleanMyHomeText(h.cid, 90);
    const area = Number(h.area);
    if (!cid || !isFinite(area) || area <= 0 || area > 1000) return null;
    const key = cid + "|" + (Math.round(area * 10) / 10).toFixed(1);
    if (seen[key]) continue;
    seen[key] = 1;
    let buyYear = num(h.buyYear, 2100);
    if (buyYear > 0 && (buyYear < 1980 || buyYear > 2100)) buyYear = 0;
    out.push({
      cid,
      area: Math.round(area * 10) / 10,
      name: cleanMyHomeText(h.name, 80),
      sgg: cleanMyHomeText(h.sgg, 40),
      emd: cleanMyHomeText(h.emd, 40),
      sale: num(h.sale, 1000000000),
      loan: num(h.loan, 1000000000),
      ask: num(h.ask, 1000000000),
      buyPrice: num(h.buyPrice, 1000000000),
      buyYear,
      addedAt: cleanMyHomeText(h.addedAt, 40),
    });
  }
  return out;
}

function mergeMyHomes(winList, loseList) {
  const w = Array.isArray(winList) ? winList : [];
  const l = Array.isArray(loseList) ? loseList : [];
  const out = [];
  const seen = {};
  const pushAll = (arr) => {
    for (let i = 0; i < arr.length && out.length < MAX_MY_HOMES; i++) {
      const h = arr[i];
      if (!h || typeof h !== "object" || Array.isArray(h)) continue;
      const cid = String(h.cid == null ? "" : h.cid);
      const area = Number(h.area) || 0;
      if (!cid || !(area > 0)) continue;
      const key = cid + "|" + (Math.round(area * 10) / 10).toFixed(1);
      if (seen[key]) continue;
      seen[key] = 1;
      out.push(h);
    }
  };
  pushAll(w);
  pushAll(l);
  return out;
}

function mergeUserRecords(winRec, loseRec) {
  const w = winRec && typeof winRec === "object" && !Array.isArray(winRec) ? winRec : {};
  const l = loseRec && typeof loseRec === "object" && !Array.isArray(loseRec) ? loseRec : {};
  const out = { v: 1 };
  const strPick = (k) => {
    const a = typeof w[k] === "string" ? w[k] : "";
    if (a) return a;
    return typeof l[k] === "string" ? l[k] : "";
  };
  out.nickname = strPick("nickname");
  out.customNickname = cleanCustomNickname(w.customNickname) || cleanCustomNickname(l.customNickname);
  out.condition = hasNonEmptyValue(w.condition) ? w.condition : hasNonEmptyValue(l.condition) ? l.condition : null;
  out.savedSnapshot = hasNonEmptyValue(w.savedSnapshot) ? w.savedSnapshot : hasNonEmptyValue(l.savedSnapshot) ? l.savedSnapshot : null;
  out.watchlist = cleanWatchlistValues([].concat(Array.isArray(w.watchlist) ? w.watchlist : [], Array.isArray(l.watchlist) ? l.watchlist : []));
  out.imjang = mergeImjangRecords(w.imjang, l.imjang);
  // 내집 목록: myHomesAt(마지막 변경 시각)이 있는 계정 통합이면 더 최근 쪽을 쓴다(삭제가 합집합으로 되살아나지 않게), 없으면 예전처럼 합집합
  const wMhAt = typeof w.myHomesAt === "string" ? w.myHomesAt : "";
  const lMhAt = typeof l.myHomesAt === "string" ? l.myHomesAt : "";
  if (wMhAt && lMhAt && wMhAt !== lMhAt) {
    out.myHomes = wMhAt > lMhAt ? mergeMyHomes(w.myHomes, []) : mergeMyHomes(l.myHomes, []);
    out.myHomesAt = wMhAt > lMhAt ? wMhAt : lMhAt;
  } else if (wMhAt && !lMhAt) {
    out.myHomes = mergeMyHomes(w.myHomes, []);
    out.myHomesAt = wMhAt;
  } else {
    out.myHomes = mergeMyHomes(w.myHomes, l.myHomes);
    if (wMhAt || lMhAt) out.myHomesAt = wMhAt || lMhAt;
  }
  out.createdAt = earliestIso(w.createdAt, l.createdAt);
  return out;
}

function recordRichness(rec) {
  if (!rec || typeof rec !== "object" || Array.isArray(rec)) return 0;
  let score = 0;
  if (cleanCustomNickname(rec.customNickname)) score += 4;
  if (typeof rec.nickname === "string" && rec.nickname.trim()) score += 1;
  if (hasNonEmptyValue(rec.condition)) score += 3;
  if (hasNonEmptyValue(rec.savedSnapshot)) score += 3;
  if (Array.isArray(rec.watchlist)) score += Math.min(rec.watchlist.length, 100) * 2;
  if (hasNonEmptyValue(rec.imjang)) score += 2 + Object.keys(rec.imjang).length * 2;
  if (Array.isArray(rec.myHomes)) score += Math.min(rec.myHomes.length, 10) * 2;
  return score;
}

function normalizeEmailIndex(idx) {
  if (!idx || typeof idx !== "object" || Array.isArray(idx)) return null;
  const parsed = parseUserId(idx.userId);
  if (!parsed) return null;
  const accounts = {};
  if (idx.accounts && typeof idx.accounts === "object" && !Array.isArray(idx.accounts)) {
    for (let i = 0; i < ACCOUNT_PROVIDERS.length; i++) {
      const p = ACCOUNT_PROVIDERS[i];
      if (typeof idx.accounts[p] === "string" && HASH_ID_RE.test(idx.accounts[p])) accounts[p] = idx.accounts[p];
    }
  }
  if (!accounts[parsed.provider]) accounts[parsed.provider] = parsed.hashId;
  let providers = Object.keys(accounts);
  if (Array.isArray(idx.linkedProviders)) providers = providers.concat(idx.linkedProviders);
  return {
    v: 1,
    userId: parsed.provider + ":" + parsed.hashId,
    accounts,
    linkedProviders: orderProviders(providers),
    updatedAt: typeof idx.updatedAt === "string" ? idx.updatedAt : "",
  };
}

// 세션의 로그인 제공자 계정(p:u)이 연결된 canonical userId 를 찾는다. 연결 별칭이 없으면 자기 자신.
async function resolveSessionContext(kv, sess) {
  const loginProvider = sess.p;
  const loginHashId = sess.u;
  const loginUserId = loginProvider + ":" + loginHashId;
  let canonical = loginUserId;
  if (kv) {
    const alias = await readJsonKey(kv, linkKvKey(loginProvider, loginHashId));
    if (alias) {
      const parsed = parseUserId(alias.userId);
      if (parsed && alias.userId !== loginUserId) canonical = alias.userId;
    }
  }
  const parts = parseUserId(canonical) || { provider: loginProvider, hashId: loginHashId };
  return {
    canonical: parts.provider + ":" + parts.hashId,
    provider: parts.provider,
    hashId: parts.hashId,
    loginProvider,
    loginHashId,
  };
}

// 표시용 기본 닉네임: 레코드의 제공자 닉네임이 있으면 그것(통합 계정은 canonical 닉네임 유지), 없으면 세션 닉네임.
function oauthNicknameFor(rec, sess) {
  const fromRec = rec && typeof rec.nickname === "string" ? rec.nickname.trim() : "";
  if (fromRec) return fromRec;
  return sess && typeof sess.n === "string" ? sess.n : "";
}

async function linkedProvidersFor(kv, ctx, rec, sess) {
  const fallback = [ctx.loginProvider];
  if (!kv) return fallback;
  let eh = await recordEmailHash(rec);
  if (!eh && sess && typeof sess.e === "string" && EMAIL_HASH_RE.test(sess.e)) eh = sess.e;
  if (!eh) return fallback;
  const idx = normalizeEmailIndex(await readJsonKey(kv, emailIndexKey(eh)));
  if (!idx || idx.userId !== ctx.canonical) return fallback;
  return idx.linkedProviders.length ? idx.linkedProviders : fallback;
}

// 레코드를 다시 쓰기 전에 이메일 신원을 정리한다: 원문 email 필드는 버리고 인증 해시만 남긴다.
async function applyRecordEmailIdentity(rec, sess) {
  let eh = await recordEmailHash(rec);
  if (!eh && sess && typeof sess.e === "string" && EMAIL_HASH_RE.test(sess.e)) eh = sess.e;
  if (eh) {
    rec.emailHash = eh;
    rec.emailVerified = true;
  }
  if (Object.prototype.hasOwnProperty.call(rec, "email")) delete rec.email;
  return rec;
}

// 인증된 이메일로 로그인한 계정을 인덱스에 등록하고, 이미 다른 제공자 계정이 연결돼 있으면 데이터를 합친다.
// 반환: { userId } (이번 로그인 계정이 속한 canonical userId). KV 오류는 호출부에서 삼킨다(로그인은 계속).
async function linkVerifiedAccount(kv, provider, hashId, oauthNickname, emailHash) {
  const nowIso = new Date().toISOString();
  const selfUserId = provider + ":" + hashId;
  const emailKey = emailIndexKey(emailHash);
  const storedIdx = normalizeEmailIndex(await readJsonKey(kv, emailKey));
  const selfRec = await readUserRecord(kv, provider, hashId);
  const selfAliasRaw = await readJsonKey(kv, linkKvKey(provider, hashId));
  const selfAliasUser = selfAliasRaw && parseUserId(selfAliasRaw.userId) ? selfAliasRaw.userId : "";

  let canonical = selfAliasUser || (storedIdx ? storedIdx.userId : "");
  if (canonical === selfUserId) canonical = "";

  if (!canonical) {
    // 이 계정이 canonical 이 된다(첫 등록이거나 이미 canonical 인 계정의 재로그인).
    const accounts = storedIdx ? Object.assign({}, storedIdx.accounts) : {};
    accounts[provider] = hashId;
    if (selfRec) {
      const next = Object.assign({}, selfRec);
      delete next.email; // 원문 이메일은 저장하지 않는다
      next.emailHash = emailHash;
      next.emailVerified = true;
      if (oauthNickname && next.nickname !== oauthNickname) next.nickname = oauthNickname;
      if (typeof next.createdAt !== "string" || !next.createdAt) next.createdAt = nowIso;
      next.updatedAt = nowIso;
      await writeJsonKey(kv, userKvKey(provider, hashId), next);
    }
    await writeJsonKey(kv, emailKey, {
      v: 1,
      userId: selfUserId,
      linkedProviders: orderProviders(Object.keys(accounts)),
      accounts,
      updatedAt: nowIso,
    });
    if (selfAliasRaw) {
      try { await kv.delete(linkKvKey(provider, hashId)); } catch (e) {}
    }
    return { userId: selfUserId };
  }

  // 이미 canonical 이 있는 상태에서 새 제공자 계정을 연결한다.
  const cparts = parseUserId(canonical);
  const canonRec = await readUserRecord(kv, cparts.provider, cparts.hashId);
  const alreadyLinked = selfAliasUser === canonical;
  const accounts = {};
  if (storedIdx) {
    const akeys = Object.keys(storedIdx.accounts);
    for (let i = 0; i < akeys.length; i++) accounts[akeys[i]] = storedIdx.accounts[akeys[i]];
  }
  accounts[cparts.provider] = cparts.hashId;
  accounts[provider] = hashId;

  // 새로 연결할 때는 기록이 더 풍부한 쪽을 canonical 로 유지한다(동률이면 기존 canonical 유지).
  let newCanonical = canonical;
  let winner = canonRec, loser = selfRec;
  let oldRecordKeyToDelete = "";
  if (!alreadyLinked) {
    if (recordRichness(selfRec) > recordRichness(canonRec)) {
      newCanonical = selfUserId;
      winner = selfRec;
      loser = canonRec;
      oldRecordKeyToDelete = userKvKey(cparts.provider, cparts.hashId);
    } else {
      oldRecordKeyToDelete = userKvKey(provider, hashId);
    }
  }

  const newParts = parseUserId(newCanonical);
  if (winner || loser) {
    const merged = mergeUserRecords(winner, loser);
    merged.v = 1;
    merged.provider = newParts.provider;
    merged.emailHash = emailHash;
    merged.emailVerified = true;
    if (!merged.createdAt) merged.createdAt = nowIso;
    // canonical 제공자로 로그인했으면 그 제공자의 최신 닉네임으로 맞추고, canonical 닉네임이 비어 있으면 이번 로그인 닉네임으로 채운다.
    if (!alreadyLinked && oauthNickname && (!merged.nickname || provider === newParts.provider)) merged.nickname = oauthNickname;
    merged.updatedAt = nowIso;
    await writeJsonKey(kv, userKvKey(newParts.provider, newParts.hashId), merged);
  }
  if (oldRecordKeyToDelete && oldRecordKeyToDelete !== userKvKey(newParts.provider, newParts.hashId)) {
    try { await kv.delete(oldRecordKeyToDelete); } catch (e) {}
  }

  // 통합된 계정들의 별칭: canonical 은 별칭 삭제, 나머지는 새 canonical 을 가리키게 한다.
  const acctKeys = Object.keys(accounts);
  for (let i = 0; i < acctKeys.length; i++) {
    const p = acctKeys[i];
    if (ACCOUNT_PROVIDERS.indexOf(p) === -1 || !HASH_ID_RE.test(accounts[p])) continue;
    const lk = linkKvKey(p, accounts[p]);
    if (p + ":" + accounts[p] === newCanonical) {
      const stale = await readJsonKey(kv, lk);
      if (stale) {
        try { await kv.delete(lk); } catch (e) {}
      }
    } else {
      const prevAlias = await readJsonKey(kv, lk);
      const keepAt = prevAlias && prevAlias.userId === newCanonical && typeof prevAlias.linkedAt === "string" ? prevAlias.linkedAt : nowIso;
      await writeJsonKey(kv, lk, { v: 1, userId: newCanonical, linkedAt: keepAt });
    }
  }
  await writeJsonKey(kv, emailKey, {
    v: 1,
    userId: newCanonical,
    linkedProviders: orderProviders(acctKeys),
    accounts,
    updatedAt: nowIso,
  });
  return { userId: newCanonical };
}

// ── 설정·오리진 ──────────────────────────────────────────────────────────────

function readConfig(env) {
  env = env || {};
  const str = (v) => (typeof v === "string" ? v.trim() : "");
  const secret = str(env.AUTH_SESSION_SECRET);
  const kakaoClientId = str(env.KAKAO_CLIENT_ID);
  const kakaoClientSecret = str(env.KAKAO_CLIENT_SECRET);
  const googleClientId = str(env.GOOGLE_CLIENT_ID);
  const googleClientSecret = str(env.GOOGLE_CLIENT_SECRET);
  const hasSecret = secret.length >= 16;
  return {
    secret: hasSecret ? secret : "",
    kakaoClientId,
    kakaoClientSecret,
    googleClientId,
    googleClientSecret,
    kakao: hasSecret && !!kakaoClientId,
    google: hasSecret && !!googleClientId && !!googleClientSecret,
  };
}

function isAllowedOrigin(origin, env) {
  if (!origin) return false;
  if (origin === PRIMARY_ORIGIN) return true;
  if (LEGACY_ORIGINS.indexOf(origin) !== -1) return true;
  if (PREVIEW_ORIGIN_RE.test(origin)) return true;
  const extra = String((env && env.AUTH_ALLOWED_ORIGINS) || "")
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean);
  return extra.indexOf(origin) !== -1;
}

function requestOrigin(request) {
  try {
    return new URL(request.url).origin;
  } catch (e) {
    return "";
  }
}

// OAuth redirect_uri·로그인 후 복귀 주소의 기준 오리진. 허용 목록 밖이면 항상 운영 도메인으로 고정한다.
function baseOrigin(request, env) {
  const o = requestOrigin(request);
  return isAllowedOrigin(o, env) ? o : PRIMARY_ORIGIN;
}

function callbackUri(origin, provider) {
  return origin + "/api/auth/" + provider + "/callback";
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

// ── 응답·쿠키 ────────────────────────────────────────────────────────────────

function jsonResponse(obj, status, cookies) {
  const headers = new Headers();
  headers.set("content-type", "application/json; charset=utf-8");
  headers.set("cache-control", "no-store");
  headers.set("x-content-type-options", "nosniff");
  const list = cookies || [];
  for (let i = 0; i < list.length; i++) headers.append("set-cookie", list[i]);
  return new Response(JSON.stringify(obj), { status: status || 200, headers });
}

function redirectResponse(location, cookies) {
  const headers = new Headers();
  headers.set("location", location);
  headers.set("cache-control", "no-store");
  headers.set("x-content-type-options", "nosniff");
  const list = cookies || [];
  for (let i = 0; i < list.length; i++) headers.append("set-cookie", list[i]);
  return new Response(null, { status: 302, headers });
}

function parseCookies(header) {
  const out = {};
  const raw = String(header || "");
  if (!raw) return out;
  const parts = raw.split(";");
  for (let i = 0; i < parts.length; i++) {
    const p = parts[i];
    const eq = p.indexOf("=");
    if (eq === -1) continue;
    const k = p.slice(0, eq).trim();
    if (!k) continue;
    let v = p.slice(eq + 1).trim();
    try { v = decodeURIComponent(v); } catch (e) {}
    if (!Object.prototype.hasOwnProperty.call(out, k)) out[k] = v;
  }
  return out;
}

function cookieAttrs(path, maxAgeSec, origin) {
  let s = "; Path=" + path + "; Max-Age=" + maxAgeSec + "; HttpOnly; SameSite=Lax";
  if (/^https:/i.test(origin || "")) s += "; Secure";
  return s;
}

function stateCookie(origin, value) {
  return STATE_COOKIE + "=" + value + cookieAttrs("/api/auth", STATE_TTL_SEC, origin);
}

function clearStateCookie(origin) {
  return STATE_COOKIE + "=" + cookieAttrs("/api/auth", 0, origin);
}

function sessionCookie(origin, token) {
  return SESSION_COOKIE + "=" + token + cookieAttrs("/", SESSION_TTL_SEC, origin);
}

function clearSessionCookie(origin) {
  return SESSION_COOKIE + "=" + cookieAttrs("/", 0, origin);
}

// ── 사용자 해시·세션 ─────────────────────────────────────────────────────────

// 제공자 고유 ID 원문은 저장하지 않고 AUTH_SESSION_SECRET 키의 HMAC 해시 앞 32자만 KV 키에 쓴다.
async function userHashId(cfg, provider, providerUserId) {
  const h = await hmacBytes(cfg.secret, "naejipcut-user.v1:" + provider + ":" + String(providerUserId));
  return bytesToHex(h).slice(0, 32);
}

function userKvKey(provider, hashId) {
  return "user:" + provider + ":" + hashId;
}

async function createSessionToken(cfg, provider, hashId, nickname, emailHash) {
  const now = Math.floor(Date.now() / 1000);
  const payload = { v: 1, p: provider, u: hashId, n: nickname || "", iat: now, exp: now + SESSION_TTL_SEC };
  // 인증된 이메일의 해시(원문 아님)만 선택적으로 담는다 — 레코드에 emailHash 를 채우고 계정 인덱스를 찾는 데 쓴다.
  if (typeof emailHash === "string" && EMAIL_HASH_RE.test(emailHash)) payload.e = emailHash;
  const body = bufToB64url(enc(JSON.stringify(payload)));
  const sig = bufToB64url(await hmacBytes(cfg.secret, "naejipcut-session.v1." + body));
  return "v1." + body + "." + sig;
}

async function verifySessionToken(cfg, token) {
  if (!cfg || !cfg.secret || typeof token !== "string") return null;
  const parts = token.split(".");
  if (parts.length !== 3 || parts[0] !== "v1") return null;
  const body = parts[1];
  const sig = parts[2];
  if (!body || !sig) return null;
  const expected = bufToB64url(await hmacBytes(cfg.secret, "naejipcut-session.v1." + body));
  if (!(await timingSafeEqualStr(sig, expected))) return null;
  let payload = null;
  try {
    payload = JSON.parse(b64urlToText(body));
  } catch (e) {
    return null;
  }
  if (!payload || payload.v !== 1) return null;
  if (payload.p !== "kakao" && payload.p !== "google") return null;
  if (typeof payload.u !== "string" || !HASH_ID_RE.test(payload.u)) return null;
  if (payload.e !== undefined && (typeof payload.e !== "string" || !EMAIL_HASH_RE.test(payload.e))) return null;
  const now = Math.floor(Date.now() / 1000);
  if (!(Number(payload.exp) > now)) return null;
  return payload;
}

async function readSession(request, env) {
  const cfg = readConfig(env);
  if (!cfg.secret) return null;
  const cookies = parseCookies(request.headers.get("cookie"));
  return verifySessionToken(cfg, cookies[SESSION_COOKIE] || "");
}

// ── 제공자 프로필 조회 (최소 항목만) ────────────────────────────────────────

async function fetchKakaoIdentity(cfg, code, redirectUri) {
  const form = new URLSearchParams();
  form.set("grant_type", "authorization_code");
  form.set("client_id", cfg.kakaoClientId);
  form.set("redirect_uri", redirectUri);
  form.set("code", code);
  if (cfg.kakaoClientSecret) form.set("client_secret", cfg.kakaoClientSecret);
  const tokenRes = await fetch("https://kauth.kakao.com/oauth/token", {
    method: "POST",
    headers: { "content-type": "application/x-www-form-urlencoded;charset=utf-8", accept: "application/json" },
    body: form.toString(),
  });
  if (!tokenRes || !tokenRes.ok) return null;
  const tokenJson = await tokenRes.json();
  const accessToken = tokenJson && typeof tokenJson.access_token === "string" ? tokenJson.access_token : "";
  if (!accessToken) return null;
  const meRes = await fetch("https://kapi.kakao.com/v2/user/me", {
    method: "GET",
    headers: { authorization: "Bearer " + accessToken, accept: "application/json" },
  });
  if (!meRes || !meRes.ok) return null;
  const me = await meRes.json();
  const id = me && me.id !== undefined && me.id !== null ? String(me.id) : "";
  if (!PROVIDER_USER_ID_RE.test(id)) return null;
  // 전화번호·프로필 사진은 읽지 않는다. 닉네임과 "인증된 이메일"만 읽는다.
  // 이메일은 카카오가 is_email_valid && is_email_verified 를 모두 true 로 알려 준 경우에만 계정 연결에 쓴다.
  const acct = me && me.kakao_account;
  const prof = acct && acct.profile;
  let email = "";
  let emailVerified = false;
  let emailUnverified = false;
  if (acct && typeof acct.email === "string" && acct.email.trim()) {
    if (acct.is_email_valid === true && acct.is_email_verified === true) {
      email = normalizeEmail(acct.email);
      emailVerified = !!email;
    } else {
      emailUnverified = true;
    }
  }
  return {
    id,
    nickname: prof && typeof prof.nickname === "string" ? prof.nickname : "",
    email,
    emailVerified,
    emailUnverified,
  };
}

function parseJwtPayload(jwt) {
  const parts = String(jwt || "").split(".");
  if (parts.length !== 3) return null;
  try {
    return JSON.parse(b64urlToText(parts[1]));
  } catch (e) {
    return null;
  }
}

async function fetchGoogleIdentity(cfg, code, redirectUri) {
  const form = new URLSearchParams();
  form.set("grant_type", "authorization_code");
  form.set("code", code);
  form.set("client_id", cfg.googleClientId);
  form.set("client_secret", cfg.googleClientSecret);
  form.set("redirect_uri", redirectUri);
  const tokenRes = await fetch("https://oauth2.googleapis.com/token", {
    method: "POST",
    headers: { "content-type": "application/x-www-form-urlencoded", accept: "application/json" },
    body: form.toString(),
  });
  if (!tokenRes || !tokenRes.ok) return null;
  const tokenJson = await tokenRes.json();
  // Google 이 TLS 토큰 엔드포인트에서 바로 준 id_token의 클레임을 확인한다(aud·iss·exp·sub).
  if (tokenJson && typeof tokenJson.id_token === "string") {
    const claims = parseJwtPayload(tokenJson.id_token);
    const now = Math.floor(Date.now() / 1000);
    const iss = claims && claims.iss;
    const aud = claims && claims.aud;
    const audOk = aud === cfg.googleClientId || (Array.isArray(aud) && aud.indexOf(cfg.googleClientId) !== -1);
    const issOk = iss === "https://accounts.google.com" || iss === "accounts.google.com";
    const expOk = !!claims && Number(claims.exp) > now;
    const sub = claims && typeof claims.sub === "string" ? claims.sub : "";
    if (audOk && issOk && expOk && PROVIDER_USER_ID_RE.test(sub)) {
      let email = "";
      let emailVerified = false;
      let emailUnverified = false;
      if (typeof claims.email === "string" && claims.email.trim()) {
        if (claims.email_verified === true) {
          email = normalizeEmail(claims.email);
          emailVerified = !!email;
        } else {
          emailUnverified = true;
        }
      }
      return { id: sub, nickname: typeof claims.name === "string" ? claims.name : "", email, emailVerified, emailUnverified };
    }
  }
  // id_token 이 없을 때만 OpenID userinfo(openid email scope)로 확인.
  const accessToken = tokenJson && typeof tokenJson.access_token === "string" ? tokenJson.access_token : "";
  if (!accessToken) return null;
  const infoRes = await fetch("https://openidconnect.googleapis.com/v1/userinfo", {
    method: "GET",
    headers: { authorization: "Bearer " + accessToken, accept: "application/json" },
  });
  if (!infoRes || !infoRes.ok) return null;
  const info = await infoRes.json();
  const sub = info && typeof info.sub === "string" ? info.sub : "";
  if (!PROVIDER_USER_ID_RE.test(sub)) return null;
  let email = "";
  let emailVerified = false;
  let emailUnverified = false;
  if (info && typeof info.email === "string" && info.email.trim()) {
    if (info.email_verified === true) {
      email = normalizeEmail(info.email);
      emailVerified = !!email;
    } else {
      emailUnverified = true;
    }
  }
  return { id: sub, nickname: typeof info.name === "string" ? info.name : "", email, emailVerified, emailUnverified };
}

// ── 핸들러: GET /api/auth/providers ─────────────────────────────────────────

export function handleProviders(request, env) {
  if (request && request.method && request.method !== "GET" && request.method !== "HEAD") {
    return jsonResponse({ error: "method_not_allowed" }, 405);
  }
  const cfg = readConfig(env);
  return jsonResponse({ kakao: cfg.kakao, google: cfg.google, configured: cfg.kakao || cfg.google }, 200);
}

// ── 핸들러: GET /api/auth/{provider}/start ──────────────────────────────────

export async function handleStart(request, env, provider) {
  if (request && request.method && request.method !== "GET") {
    return jsonResponse({ error: "method_not_allowed" }, 405);
  }
  const cfg = readConfig(env);
  const enabled = provider === "kakao" ? cfg.kakao : provider === "google" ? cfg.google : false;
  if (!enabled) return jsonResponse({ error: "not_configured" }, 503);
  const origin = baseOrigin(request, env);
  const redirectUri = callbackUri(origin, provider);
  const state = randomHex(16);
  const cookie = stateCookie(origin, provider + "." + state);
  let url;
  if (provider === "kakao") {
    url =
      "https://kauth.kakao.com/oauth/authorize?response_type=code" +
      "&client_id=" + encodeURIComponent(cfg.kakaoClientId) +
      "&redirect_uri=" + encodeURIComponent(redirectUri) +
      "&state=" + state +
      "&scope=" + encodeURIComponent(KAKAO_SCOPE);
  } else {
    url =
      "https://accounts.google.com/o/oauth2/v2/auth?response_type=code" +
      "&client_id=" + encodeURIComponent(cfg.googleClientId) +
      "&redirect_uri=" + encodeURIComponent(redirectUri) +
      "&scope=" + encodeURIComponent(GOOGLE_SCOPE) +
      "&state=" + state +
      "&prompt=select_account";
  }
  return redirectResponse(url, [cookie]);
}

// ── 핸들러: GET /api/auth/{provider}/callback ───────────────────────────────

export async function handleCallback(request, env, provider) {
  if (request && request.method && request.method !== "GET") {
    return jsonResponse({ error: "method_not_allowed" }, 405);
  }
  const cfg = readConfig(env);
  const origin = baseOrigin(request, env);
  const enabled = provider === "kakao" ? cfg.kakao : provider === "google" ? cfg.google : false;
  if (!enabled) {
    return redirectResponse(origin + "/?auth_error=unconfigured", [clearStateCookie(origin)]);
  }
  const failUrl = origin + "/?auth_error=" + provider;
  let url;
  try {
    url = new URL(request.url);
  } catch (e) {
    return redirectResponse(failUrl, [clearStateCookie(origin)]);
  }
  const code = url.searchParams.get("code") || "";
  const state = url.searchParams.get("state") || "";
  const oauthError = url.searchParams.get("error") || "";
  const cookies = parseCookies(request.headers.get("cookie"));
  const savedState = cookies[STATE_COOKIE] || "";
  const stateOk = !!state && !!savedState && (await timingSafeEqualStr(savedState, provider + "." + state));
  if (oauthError || !code || !stateOk) {
    return redirectResponse(failUrl, [clearStateCookie(origin)]);
  }
  const redirectUri = callbackUri(origin, provider);
  let identity = null;
  try {
    identity = provider === "kakao"
      ? await fetchKakaoIdentity(cfg, code, redirectUri)
      : await fetchGoogleIdentity(cfg, code, redirectUri);
  } catch (e) {
    identity = null;
  }
  if (!identity || !identity.id) {
    return redirectResponse(failUrl, [clearStateCookie(origin)]);
  }
  const hashId = await userHashId(cfg, provider, identity.id);
  const nickname = cleanNickname(identity.nickname);
  // 인증된 이메일(emailVerified === true)만 정규화해 SHA-256 해시로 만든다. 원문은 저장하지 않는다.
  const emailNorm = identity.emailVerified === true ? normalizeEmail(identity.email) : "";
  let emailHash = "";
  if (emailNorm) emailHash = await sha256Hex(emailNorm);
  const kv = env && env.RADAR_EVENTS;
  // 이메일이 아예 오지 않았을 때만(미인증으로 왔을 때는 절대 안 됨) 이 계정의 기존 레코드에 이미 저장된
  // 인증 이메일 해시로 마이그레이션한다.
  if (!emailHash && kv && identity.emailUnverified !== true) {
    try {
      const selfRec = await readUserRecord(kv, provider, hashId);
      emailHash = await recordEmailHash(selfRec);
    } catch (e) {
      emailHash = "";
    }
  }
  // 이미 다른 제공자 계정이 같은 인증 이메일로 연결돼 있으면 데이터를 합치고 인덱스에 등록한다(실패해도 로그인은 계속).
  if (kv && emailHash) {
    try {
      await linkVerifiedAccount(kv, provider, hashId, nickname, emailHash);
    } catch (e) {}
  }
  const token = await createSessionToken(cfg, provider, hashId, nickname, emailHash);
  return redirectResponse(origin + "/?auth=ok", [clearStateCookie(origin), sessionCookie(origin, token)]);
}

// ── 핸들러: GET /api/auth/me ────────────────────────────────────────────────

export async function handleMe(request, env) {
  if (request && request.method && request.method !== "GET") {
    return jsonResponse({ error: "method_not_allowed" }, 405);
  }
  const cfg = readConfig(env);
  if (!cfg.secret) return jsonResponse({ loggedIn: false }, 200);
  const cookies = parseCookies(request.headers.get("cookie"));
  const sess = await verifySessionToken(cfg, cookies[SESSION_COOKIE] || "");
  if (!sess) return jsonResponse({ loggedIn: false }, 200);
  const kv = env && env.RADAR_EVENTS;
  const ctx = await resolveSessionContext(kv, sess);
  const rec = await readUserRecord(kv, ctx.provider, ctx.hashId);
  const oauthNickname = oauthNicknameFor(rec, sess);
  const customNickname = customNicknameFromRecord(rec);
  const linkedProviders = await linkedProvidersFor(kv, ctx, rec, sess);
  return jsonResponse(
    {
      loggedIn: true,
      provider: ctx.loginProvider,
      userKey: ctx.canonical,
      nickname: effectiveNickname(customNickname, oauthNickname),
      customNickname,
      linkedProviders,
    },
    200
  );
}

// ── 핸들러: POST /api/auth/nickname ─────────────────────────────────────────
// 로그인 사용자가 표시용 닉네임(최대 7자)을 직접 정한다. 빈 문자열이면 customNickname 을 비워
// 기본값(카카오 닉네임, 없으면 "계정" 표시)으로 되돌린다.
export async function handleNickname(request, env) {
  if (request && request.method && request.method !== "POST") {
    return jsonResponse({ ok: false, error: "method_not_allowed" }, 405);
  }
  const cfg = readConfig(env);
  if (!cfg.secret) return jsonResponse({ ok: false, error: "not_configured" }, 503);
  const cookies = parseCookies(request.headers.get("cookie"));
  const sess = await verifySessionToken(cfg, cookies[SESSION_COOKIE] || "");
  if (!sess) return jsonResponse({ ok: false, error: "unauthorized" }, 401);
  if (!sameOrigin(request)) return jsonResponse({ ok: false, error: "bad_origin" }, 403);
  const kv = env && env.RADAR_EVENTS;
  if (!kv) return jsonResponse({ ok: false, error: "kv_not_bound" }, 503);
  let raw = "";
  try {
    raw = await request.text();
  } catch (e) {
    return jsonResponse({ ok: false, error: "bad_body" }, 400);
  }
  if (!raw) return jsonResponse({ ok: false, error: "bad_body" }, 400);
  if (enc(raw).length > 2048) return jsonResponse({ ok: false, error: "too_large" }, 413);
  let body = null;
  try {
    body = JSON.parse(raw);
  } catch (e) {
    return jsonResponse({ ok: false, error: "bad_json" }, 400);
  }
  if (!body || typeof body !== "object" || Array.isArray(body)) {
    return jsonResponse({ ok: false, error: "bad_json" }, 400);
  }
  const cleaned = sanitizeCustomNickname(body.nickname);
  if (cleaned.error) return jsonResponse({ ok: false, error: cleaned.error }, 400);
  const ctx = await resolveSessionContext(kv, sess);
  const key = userKvKey(ctx.provider, ctx.hashId);
  let prevRaw = null;
  try {
    prevRaw = await kv.get(key);
  } catch (e) {
    return jsonResponse({ ok: false, error: "kv_error" }, 503);
  }
  let rec = null;
  if (prevRaw) {
    try {
      const parsed = JSON.parse(prevRaw);
      if (parsed && typeof parsed === "object" && !Array.isArray(parsed)) rec = parsed;
    } catch (e) {
      rec = null;
    }
  }
  const nowIso = new Date().toISOString();
  const oauthNickname = oauthNicknameFor(rec, sess);
  const next = rec || { v: 1, provider: ctx.provider, nickname: oauthNickname };
  next.v = 1;
  next.provider = ctx.provider;
  next.nickname = oauthNickname || (typeof next.nickname === "string" ? next.nickname : "");
  next.customNickname = cleaned.value;
  await applyRecordEmailIdentity(next, sess);
  next.updatedAt = nowIso;
  const serialized = JSON.stringify(next);
  if (enc(serialized).length > MAX_SYNC_BYTES) return jsonResponse({ ok: false, error: "too_large" }, 413);
  try {
    await kv.put(key, serialized);
  } catch (e) {
    return jsonResponse({ ok: false, error: "kv_error" }, 503);
  }
  return jsonResponse(
    {
      ok: true,
      nickname: effectiveNickname(cleaned.value, next.nickname),
      customNickname: cleaned.value,
      updatedAt: nowIso,
    },
    200
  );
}

// ── 핸들러: POST /api/auth/logout ───────────────────────────────────────────

export async function handleLogout(request, env) {
  if (request && request.method && request.method !== "POST") {
    return jsonResponse({ error: "method_not_allowed" }, 405);
  }
  if (!sameOrigin(request)) return jsonResponse({ ok: false, error: "bad_origin" }, 403);
  const origin = baseOrigin(request, env);
  return jsonResponse({ ok: true }, 200, [clearSessionCookie(origin)]);
}

// ── 핸들러: DELETE /api/auth/account (회원 탈퇴 — KV 데이터 + 세션 쿠키 삭제) ──

export async function handleDeleteAccount(request, env) {
  if (request && request.method && request.method !== "DELETE") {
    return jsonResponse({ error: "method_not_allowed" }, 405);
  }
  if (!sameOrigin(request)) return jsonResponse({ ok: false, error: "bad_origin" }, 403);
  const cfg = readConfig(env);
  const origin = baseOrigin(request, env);
  const cookies = parseCookies(request.headers.get("cookie"));
  const sess = await verifySessionToken(cfg, cookies[SESSION_COOKIE] || "");
  if (!sess) return jsonResponse({ ok: false, error: "unauthorized" }, 401, [clearSessionCookie(origin)]);
  const kv = env && env.RADAR_EVENTS;
  if (!kv) return jsonResponse({ ok: false, error: "kv_not_bound" }, 503);
  // 회원 탈퇴: canonical 계정 레코드 + 연결된 다른 제공자 계정 레코드·별칭 + 인증 이메일 인덱스를 함께 지운다.
  const ctx = await resolveSessionContext(kv, sess);
  const targets = [];
  const addTarget = (k) => {
    if (k && targets.indexOf(k) === -1) targets.push(k);
  };
  const canonRec = await readUserRecord(kv, ctx.provider, ctx.hashId);
  let emailHash = await recordEmailHash(canonRec);
  if (!emailHash && typeof sess.e === "string" && EMAIL_HASH_RE.test(sess.e)) emailHash = sess.e;
  let idx = null;
  if (emailHash) idx = normalizeEmailIndex(await readJsonKey(kv, emailIndexKey(emailHash)));
  const accountIds = [];
  const addAccountId = (id) => {
    if (parseUserId(id) && accountIds.indexOf(id) === -1) accountIds.push(id);
  };
  addAccountId(ctx.canonical);
  addAccountId(ctx.loginProvider + ":" + ctx.loginHashId);
  if (idx) {
    const pks = Object.keys(idx.accounts);
    for (let i = 0; i < pks.length; i++) addAccountId(pks[i] + ":" + idx.accounts[pks[i]]);
  }
  for (let i = 0; i < accountIds.length; i++) {
    const parts = parseUserId(accountIds[i]);
    if (accountIds[i] !== ctx.canonical) addTarget(linkKvKey(parts.provider, parts.hashId));
    addTarget(userKvKey(parts.provider, parts.hashId));
  }
  if (emailHash) addTarget(emailIndexKey(emailHash));
  try {
    // 존재하는 키만 지운다(다른 데이터는 건드리지 않는다).
    for (let i = 0; i < targets.length; i++) {
      let existing = null;
      try {
        existing = await kv.get(targets[i]);
      } catch (e) {
        existing = null;
      }
      if (existing !== null && existing !== undefined) await kv.delete(targets[i]);
    }
  } catch (e) {
    return jsonResponse({ ok: false, error: "kv_error" }, 503);
  }
  return jsonResponse({ ok: true, deleted: true }, 200, [clearSessionCookie(origin)]);
}

// ── 핸들러: GET·POST /api/me/sync ───────────────────────────────────────────

function sanitizeSyncPayload(body) {
  if (!body || typeof body !== "object" || Array.isArray(body)) return { error: "bad_json" };
  const out = { condition: null, savedSnapshot: null, watchlist: [], imjang: null, myHomes: null, myHomesAt: null };
  if (body.condition !== undefined && body.condition !== null) {
    if (typeof body.condition !== "object" || Array.isArray(body.condition)) return { error: "bad_condition" };
    out.condition = body.condition;
  }
  if (body.savedSnapshot !== undefined && body.savedSnapshot !== null) {
    const s = body.savedSnapshot;
    if (
      typeof s !== "object" || Array.isArray(s) ||
      !s.cond || typeof s.cond !== "object" ||
      !s.items || typeof s.items !== "object" || Array.isArray(s.items)
    ) {
      return { error: "bad_saved_snapshot" };
    }
    out.savedSnapshot = s;
  }
  if (body.watchlist !== undefined && body.watchlist !== null) {
    if (!Array.isArray(body.watchlist) || body.watchlist.length > MAX_WATCHLIST) return { error: "bad_watchlist" };
    const seen = {};
    for (let i = 0; i < body.watchlist.length; i++) {
      const v = body.watchlist[i];
      if (typeof v !== "string") return { error: "bad_watchlist" };
      const id = v.replace(/[<>"'`\u0000-\u001F]/g, "").trim().slice(0, 80);
      if (!id || seen[id]) continue;
      seen[id] = 1;
      out.watchlist.push(id);
    }
  }
  if (body.imjang !== undefined && body.imjang !== null) {
    if (typeof body.imjang !== "object" || Array.isArray(body.imjang)) return { error: "bad_imjang" };
    out.imjang = body.imjang;
  }
  if (body.myHomes !== undefined && body.myHomes !== null) {
    if (!Array.isArray(body.myHomes) || body.myHomes.length > MAX_MY_HOMES) return { error: "bad_my_homes" };
    const homes = cleanMyHomes(body.myHomes);
    if (!homes) return { error: "bad_my_homes" };
    out.myHomes = homes;
  }
  // 내집 목록이 마지막으로 바뀐 시각(ISO) — 서버 병합·계정 통합 때 "더 최근에 바뀐 쪽"을 가리는 데만 쓴다
  if (typeof body.myHomesAt === "string" && /^\d{4}-\d{2}-\d{2}T[0-9:.+Z-]{10,32}$/.test(body.myHomesAt)) out.myHomesAt = body.myHomesAt;
  return { data: out };
}

export async function handleSync(request, env) {
  const method = (request && request.method) || "GET";
  if (method !== "GET" && method !== "POST") return jsonResponse({ ok: false, error: "method_not_allowed" }, 405);
  const cfg = readConfig(env);
  if (!cfg.secret) return jsonResponse({ ok: false, error: "not_configured" }, 503);
  const cookies = parseCookies(request.headers.get("cookie"));
  const sess = await verifySessionToken(cfg, cookies[SESSION_COOKIE] || "");
  if (!sess) return jsonResponse({ ok: false, error: "unauthorized" }, 401);
  const kv = env && env.RADAR_EVENTS;
  const ctx = kv ? await resolveSessionContext(kv, sess) : { canonical: sess.p + ":" + sess.u, provider: sess.p, hashId: sess.u, loginProvider: sess.p, loginHashId: sess.u };
  const key = userKvKey(ctx.provider, ctx.hashId);
  if (method === "GET") {
    if (!kv) return jsonResponse({ ok: false, error: "kv_not_bound" }, 503);
    let raw = null;
    try {
      raw = await kv.get(key);
    } catch (e) {
      return jsonResponse({ ok: false, error: "kv_error" }, 503);
    }
    if (!raw) return jsonResponse({ ok: true, hasData: false, data: null, updatedAt: null }, 200);
    let rec = null;
    try {
      rec = JSON.parse(raw);
    } catch (e) {
      rec = null;
    }
    if (!rec || typeof rec !== "object") {
      return jsonResponse({ ok: true, hasData: false, data: null, updatedAt: null }, 200);
    }
    const res = sanitizeSyncPayload(rec);
    const data = res.data || { condition: null, savedSnapshot: null, watchlist: [], imjang: null, myHomes: null, myHomesAt: null };
    const customNickname = customNicknameFromRecord(rec);
    const oauthNickname = oauthNicknameFor(rec, sess);
    return jsonResponse(
      {
        ok: true,
        hasData: true,
        provider: sess.p,
        nickname: effectiveNickname(customNickname, oauthNickname),
        customNickname,
        updatedAt: rec.updatedAt || null,
        data,
      },
      200
    );
  }
  // POST
  if (!sameOrigin(request)) return jsonResponse({ ok: false, error: "bad_origin" }, 403);
  if (!kv) return jsonResponse({ ok: false, error: "kv_not_bound" }, 503);
  let raw = "";
  try {
    raw = await request.text();
  } catch (e) {
    return jsonResponse({ ok: false, error: "bad_body" }, 400);
  }
  if (!raw) return jsonResponse({ ok: false, error: "bad_body" }, 400);
  if (enc(raw).length > MAX_SYNC_BYTES) return jsonResponse({ ok: false, error: "too_large" }, 413);
  let body = null;
  try {
    body = JSON.parse(raw);
  } catch (e) {
    return jsonResponse({ ok: false, error: "bad_json" }, 400);
  }
  const parsed = sanitizeSyncPayload(body);
  if (parsed.error) return jsonResponse({ ok: false, error: parsed.error }, 400);
  // 직접 설정한 닉네임(customNickname)·인증 이메일 해시·createdAt 은 백업 저장 때 덮어쓰지 않고 기존 레코드 값을 유지한다.
  const prevRec = await readUserRecord(kv, ctx.provider, ctx.hashId);
  const customNickname = customNicknameFromRecord(prevRec);
  const oauthNickname = oauthNicknameFor(prevRec, sess);
  let emailHash = await recordEmailHash(prevRec);
  if (!emailHash && typeof sess.e === "string" && EMAIL_HASH_RE.test(sess.e)) emailHash = sess.e;
  const nowIso = new Date().toISOString();
  // myHomes 를 보내지 않은 이전 클라이언트의 백업이 기존 내집 목록을 지우지 않도록: 본문에 있으면 그 값, 없으면 기존 레코드 유지
  const hasMyHomesBody = !!(body && typeof body === "object" && !Array.isArray(body) && Object.prototype.hasOwnProperty.call(body, "myHomes"));
  const prevMyHomes = (prevRec && Array.isArray(prevRec.myHomes) && cleanMyHomes(prevRec.myHomes)) || [];
  const prevMyHomesAt = (prevRec && typeof prevRec.myHomesAt === "string" && prevRec.myHomesAt) || null;
  const record = {
    v: 1,
    provider: ctx.provider,
    nickname: oauthNickname,
    customNickname,
    updatedAt: nowIso,
    condition: parsed.data.condition,
    savedSnapshot: parsed.data.savedSnapshot,
    watchlist: parsed.data.watchlist,
    imjang: parsed.data.imjang,
    myHomes: hasMyHomesBody ? (parsed.data.myHomes || []) : prevMyHomes,
    myHomesAt: hasMyHomesBody ? (parsed.data.myHomesAt || prevMyHomesAt) : prevMyHomesAt,
  };
  if (emailHash) {
    record.emailHash = emailHash;
    record.emailVerified = true;
  }
  if (prevRec && typeof prevRec.createdAt === "string" && prevRec.createdAt) record.createdAt = prevRec.createdAt;
  const serialized = JSON.stringify(record);
  const size = enc(serialized).length;
  if (size > MAX_SYNC_BYTES) return jsonResponse({ ok: false, error: "too_large" }, 413);
  try {
    await kv.put(key, serialized);
  } catch (e) {
    return jsonResponse({ ok: false, error: "kv_error" }, 503);
  }
  return jsonResponse({ ok: true, savedAt: nowIso, bytes: size }, 200);
}
