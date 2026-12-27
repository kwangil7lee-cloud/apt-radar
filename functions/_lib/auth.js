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
//                                  기본 허용은 https://apt-radar-5gh.pages.dev 와 * .apt-radar-5gh.pages.dev 프리뷰뿐이다.
// KV: 기존 바인딩 RADAR_EVENTS 재사용.
//   - user:{provider}:{hashId}  로그인 사용자의 조건·저장 스냅샷·관심 단지·임장 기록(64KB 이하, 탈퇴 시 삭제)
// OAuth Redirect URI (제공자 콘솔에 그대로 등록):
//   - https://apt-radar-5gh.pages.dev/api/auth/kakao/callback
//   - https://apt-radar-5gh.pages.dev/api/auth/google/callback
// 원칙: 이메일·전화번호는 요청하지도, 저장하지도 않는다. 토큰 원문·시크릿은 응답·로그에 남기지 않는다.

const PRIMARY_ORIGIN = "https://apt-radar-5gh.pages.dev";
const PREVIEW_ORIGIN_RE = /^https:\/\/[a-z0-9-]+\.apt-radar-5gh\.pages\.dev$/;
const SESSION_COOKIE = "naejipcut_session";
const STATE_COOKIE = "naejipcut_oauth_state";
const SESSION_TTL_SEC = 90 * 86400;
const STATE_TTL_SEC = 600;
const MAX_SYNC_BYTES = 64 * 1024;
const MAX_WATCHLIST = 200;
const MAX_NICKNAME_CHARS = 7;
const KAKAO_SCOPE = "profile_nickname";
const GOOGLE_SCOPE = "openid";
const HASH_ID_RE = /^[0-9a-f]{32}$/;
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

async function createSessionToken(cfg, provider, hashId, nickname) {
  const now = Math.floor(Date.now() / 1000);
  const payload = { v: 1, p: provider, u: hashId, n: nickname || "", iat: now, exp: now + SESSION_TTL_SEC };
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
  // 이메일·전화번호·프로필 사진은 읽지 않는다. 닉네임만 선택적으로.
  const prof = me && me.kakao_account && me.kakao_account.profile;
  return { id, nickname: prof && typeof prof.nickname === "string" ? prof.nickname : "" };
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
      return { id: sub, nickname: typeof claims.name === "string" ? claims.name : "" };
    }
  }
  // id_token 이 없을 때만 OpenID userinfo(openid scope라 sub만 온다)로 확인.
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
  return { id: sub, nickname: typeof info.name === "string" ? info.name : "" };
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
  const token = await createSessionToken(cfg, provider, hashId, nickname);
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
  const rec = await readUserRecord(env && env.RADAR_EVENTS, sess.p, sess.u);
  const oauthNickname = typeof sess.n === "string" ? sess.n : "";
  const customNickname = customNicknameFromRecord(rec);
  return jsonResponse(
    {
      loggedIn: true,
      provider: sess.p,
      userKey: sess.p + ":" + sess.u,
      nickname: effectiveNickname(customNickname, oauthNickname),
      customNickname,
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
  const key = userKvKey(sess.p, sess.u);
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
  const oauthNickname = typeof sess.n === "string" ? sess.n : "";
  const next = rec || { v: 1, provider: sess.p, nickname: oauthNickname };
  next.v = 1;
  next.provider = sess.p;
  next.nickname = oauthNickname || (typeof next.nickname === "string" ? next.nickname : "");
  next.customNickname = cleaned.value;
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
  try {
    await kv.delete(userKvKey(sess.p, sess.u));
  } catch (e) {
    return jsonResponse({ ok: false, error: "kv_error" }, 503);
  }
  return jsonResponse({ ok: true, deleted: true }, 200, [clearSessionCookie(origin)]);
}

// ── 핸들러: GET·POST /api/me/sync ───────────────────────────────────────────

function sanitizeSyncPayload(body) {
  if (!body || typeof body !== "object" || Array.isArray(body)) return { error: "bad_json" };
  const out = { condition: null, savedSnapshot: null, watchlist: [], imjang: null };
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
  if (method === "GET") {
    if (!kv) return jsonResponse({ ok: false, error: "kv_not_bound" }, 503);
    let raw = null;
    try {
      raw = await kv.get(userKvKey(sess.p, sess.u));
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
    const data = res.data || { condition: null, savedSnapshot: null, watchlist: [], imjang: null };
    const customNickname = customNicknameFromRecord(rec);
    return jsonResponse(
      {
        ok: true,
        hasData: true,
        provider: sess.p,
        nickname: effectiveNickname(customNickname, sess.n || ""),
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
  // 직접 설정한 닉네임(customNickname)은 백업 저장 때 덮어쓰지 않고 기존 레코드 값 그대로 유지한다.
  const prevRec = await readUserRecord(kv, sess.p, sess.u);
  const customNickname = customNicknameFromRecord(prevRec);
  const nowIso = new Date().toISOString();
  const record = {
    v: 1,
    provider: sess.p,
    nickname: sess.n || "",
    customNickname,
    updatedAt: nowIso,
    condition: parsed.data.condition,
    savedSnapshot: parsed.data.savedSnapshot,
    watchlist: parsed.data.watchlist,
    imjang: parsed.data.imjang,
  };
  const serialized = JSON.stringify(record);
  const size = enc(serialized).length;
  if (size > MAX_SYNC_BYTES) return jsonResponse({ ok: false, error: "too_large" }, 413);
  try {
    await kv.put(userKvKey(sess.p, sess.u), serialized);
  } catch (e) {
    return jsonResponse({ ok: false, error: "kv_error" }, 503);
  }
  return jsonResponse({ ok: true, savedAt: nowIso, bytes: size }, 200);
}
