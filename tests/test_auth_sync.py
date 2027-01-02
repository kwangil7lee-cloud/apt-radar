"""내집컷 선택형 카카오·구글 로그인 + 조건 백업 1단계 테스트.

실행: python3 -m unittest tests.test_auth_sync -v  (저장소 루트에서)

- functions/_lib/auth.js 핸들러는 quickjs(PyPI)로 실행한다(없으면 핸들러 실행 테스트만 건너뜀).
  * providers 미설정/부분설정/설정 응답 — 시크릿·클라이언트 ID 미노출
  * OAuth start: state 생성·HttpOnly 쿠키, 최소 scope(카카오 profile_nickname / 구글 openid), redirect_uri 화이트리스트 고정
  * OAuth callback: state 불일치·거부·code 없음 차단 / 카카오·구글 성공 → 서명된 HttpOnly 세션 쿠키 → /?auth=ok
  * 세션 HMAC 서명 검증 · 변조 거부 · 만료 거부 · /api/auth/me
  * /api/me/sync: 401·저장·조회·64KB 제한·형식 검증·교차 출처 차단·KV 미바인딩
  * 로그아웃(POST) · 회원 탈퇴(DELETE: KV 삭제 + 쿠키 삭제)
- 정적: dist/index.html · dist/app.js · dist/privacy.html · build_site.py
  * 첫 화면(#v2aHome) 상단 헤더 우측에 작은 계정 아이콘(#v2aAuthTop) 하나만 hidden으로 — configured:true 일 때만 노출 · 클릭 시 #v2aAuthModal
  * input 하단/ changes·watch 상단 얇은 바 · 모두 hidden(미설정 시 비노출)
  * 바텀시트: 카카오 #FEE500 · Google 화이트 · 인증 이메일 계정 연결 1줄 안내 · /privacy.html 링크
  * 프런트 feature-flag: providers configured:false면 끝까지 숨김, true일 때만 노출 · 로그인 시 api 경로
  * 개인정보처리방침 초안(최소 수집·탈퇴 즉시 삭제·운영자 직노20퍼센트)
- 런타임(quickjs): 프런트 feature-flag 숨김/노출 · 상단 계정 아이콘(configured 노출·클릭 시 모달·로그인 시 카카오/구글 점) · 모달 열기·닫기 · 로그인 후 병합·자동 업로드 · 탈퇴 호출
- 닉네임(최대 7자): POST /api/auth/nickname(401·403·7자 정상·8자 이상 400·HTML/제어문자 제거·빈 값 초기화·KV 기록 유지) · GET /api/auth/me 반영 · 프런트 상단 알약·재방문 홈 '{닉네임}님 기준' 표시·저장 피드백
"""
import base64
import hashlib
import hmac as hmac_lib
import json
import os
import random
import re
import sys
import unittest
import urllib.parse

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

import build_site as bs  # noqa: E402

try:
    import quickjs  # type: ignore
except Exception:  # pragma: no cover
    quickjs = None

try:
    import esprima  # type: ignore
except Exception:  # pragma: no cover
    esprima = None

DIST = os.path.join(REPO_ROOT, "dist")
AUTH_LIB = os.path.join(REPO_ROOT, "functions", "_lib", "auth.js")
PRIMARY = "https://naejipcut.kr"
LEGACY = "https://apt-radar-5gh.pages.dev"
SECRET = "test-session-secret-0123456789abcdef0123456789"
KAKAO_ID = "kakao-rest-api-key-1234"
KAKAO_SECRET = "kakao-client-secret-5678"
GOOGLE_ID = "google-web-client-1234.apps.googleusercontent.com"
GOOGLE_SECRET = "google-client-secret-9012"
RAW_KAKAO_UID = "99887766"

FULL_ENV = {
    "AUTH_SESSION_SECRET": SECRET,
    "KAKAO_CLIENT_ID": KAKAO_ID,
    "KAKAO_CLIENT_SECRET": KAKAO_SECRET,
    "GOOGLE_CLIENT_ID": GOOGLE_ID,
    "GOOGLE_CLIENT_SECRET": GOOGLE_SECRET,
}

ROUTES = {
    "kakao": [
        ("functions/api/auth/kakao/start.js", "handleStart(request, env, \"kakao\")"),
        ("functions/api/auth/kakao/callback.js", "handleCallback(request, env, \"kakao\")"),
    ],
    "google": [
        ("functions/api/auth/google/start.js", "handleStart(request, env, \"google\")"),
        ("functions/api/auth/google/callback.js", "handleCallback(request, env, \"google\")"),
    ],
    "providers": [("functions/api/auth/providers.js", "handleProviders(request, env)")],
    "me": [("functions/api/auth/me.js", "handleMe(request, env)")],
    "nickname": [("functions/api/auth/nickname.js", "handleNickname(request, env)")],
    "logout": [("functions/api/auth/logout.js", "handleLogout(request, env)")],
    "account": [("functions/api/auth/account.js", "handleDeleteAccount(request, env)")],
    "sync": [("functions/api/me/sync.js", "handleSync(request, env)")],
}


def _load_auth_lib():
    with open(AUTH_LIB, encoding="utf-8") as f:
        return re.sub(r"^\s*export\s+", "", f.read(), flags=re.M)


def _b64url(b):
    return base64.urlsafe_b64encode(b).decode("ascii").rstrip("=")


def _b64url_json(obj):
    return _b64url(json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))


def expected_hash_id(provider, raw_id, secret=SECRET):
    msg = ("naejipcut-user.v1:" + provider + ":" + str(raw_id)).encode("utf-8")
    return hmac_lib.new(secret.encode("utf-8"), msg, hashlib.sha256).hexdigest()[:32]


def parse_cookie(set_cookie_list, name):
    for line in set_cookie_list or []:
        first = line.split(";", 1)[0]
        if first.startswith(name + "="):
            return first[len(name) + 1:], line
    return None, None


def session_payload(token):
    body = token.split(".")[1]
    pad = "=" * (-len(body) % 4)
    return json.loads(base64.urlsafe_b64decode(body + pad).decode("utf-8"))


def make_id_token(claims, header=None):
    h = _b64url_json(header or {"alg": "RS256", "typ": "JWT"})
    p = _b64url_json(claims)
    return h + "." + p + "." + _b64url(b"fake-signature")


# ── quickjs 하네스 (Cloudflare Pages Functions 런타임 최소 대역) ──────────────

BACKEND_SHIM = r'''
var __done = null;
var __fetchCalls = [];
var __routes = {};
function TextEncoder() {}
TextEncoder.prototype.encode = function (str) {
  var out = [];
  for (var i = 0; i < str.length; i++) {
    var c = str.charCodeAt(i);
    if (c >= 0xD800 && c <= 0xDBFF) {
      var c2 = str.charCodeAt(++i);
      c = 0x10000 + ((c - 0xD800) << 10) + (c2 - 0xDC00);
    }
    if (c < 0x80) out.push(c);
    else if (c < 0x800) out.push(0xC0 | (c >> 6), 0x80 | (c & 63));
    else if (c < 0x10000) out.push(0xE0 | (c >> 12), 0x80 | ((c >> 6) & 63), 0x80 | (c & 63));
    else out.push(0xF0 | (c >> 18), 0x80 | ((c >> 12) & 63), 0x80 | ((c >> 6) & 63), 0x80 | (c & 63));
  }
  return new Uint8Array(out);
};
function __bytesCsv(buf) {
  var u = (buf && buf.byteLength !== undefined) ? new Uint8Array(buf) : new Uint8Array(buf);
  return Array.prototype.slice.call(u).join(",");
}
function __hexToBuf(hex) {
  var arr = new Uint8Array(hex.length / 2);
  for (var i = 0; i < arr.length; i++) arr[i] = parseInt(hex.substr(i * 2, 2), 16);
  return arr.buffer;
}
var crypto = {
  getRandomValues: function (arr) { for (var i = 0; i < arr.length; i++) arr[i] = host_rand() & 255; return arr; },
  subtle: {
    digest: function (alg, data) { return Promise.resolve(__hexToBuf(host_sha256(__bytesCsv(data)))); },
    importKey: function (fmt, keyData, alg, ext, usages) { return Promise.resolve({ __key: __bytesCsv(keyData) }); },
    sign: function (alg, key, data) { return Promise.resolve(__hexToBuf(host_hmac_sha256(key.__key, __bytesCsv(data)))); }
  }
};
var __B64 = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
function btoa(bin) {
  var out = "", i = 0;
  while (i < bin.length) {
    var c1 = bin.charCodeAt(i++);
    var c2 = i < bin.length ? bin.charCodeAt(i++) : NaN;
    var c3 = i < bin.length ? bin.charCodeAt(i++) : NaN;
    var e1 = c1 >> 2;
    var e2 = ((c1 & 3) << 4) | (isNaN(c2) ? 0 : c2 >> 4);
    var e3 = isNaN(c2) ? 64 : (((c2 & 15) << 2) | (isNaN(c3) ? 0 : c3 >> 6));
    var e4 = isNaN(c3) ? 64 : (c3 & 63);
    out += __B64.charAt(e1) + __B64.charAt(e2) + (e3 === 64 ? "=" : __B64.charAt(e3)) + (e4 === 64 ? "=" : __B64.charAt(e4));
  }
  return out;
}
function atob(s) {
  var t = String(s).replace(/=+$/, "");
  var out = "", bits = 0, acc = 0;
  for (var i = 0; i < t.length; i++) {
    var v = __B64.indexOf(t.charAt(i));
    if (v < 0) continue;
    acc = (acc << 6) | v; bits += 6;
    if (bits >= 8) { bits -= 8; out += String.fromCharCode((acc >> bits) & 255); }
  }
  return out;
}
function URLSearchParams(init) {
  this._p = [];
  if (typeof init === "string" && init) {
    var parts = init.split("&");
    for (var i = 0; i < parts.length; i++) {
      if (!parts[i]) continue;
      var kv = parts[i].split("=");
      var k = kv[0] || ""; var v = kv.slice(1).join("=") || "";
      try { k = decodeURIComponent(k.replace(/\+/g, " ")); } catch (e) {}
      try { v = decodeURIComponent(v.replace(/\+/g, " ")); } catch (e2) {}
      this._p.push([k, v]);
    }
  }
}
URLSearchParams.prototype.set = function (k, v) {
  for (var i = 0; i < this._p.length; i++) { if (this._p[i][0] === k) { this._p[i][1] = String(v); return; } }
  this._p.push([k, String(v)]);
};
URLSearchParams.prototype.get = function (k) {
  for (var i = 0; i < this._p.length; i++) { if (this._p[i][0] === k) return this._p[i][1]; }
  return null;
};
URLSearchParams.prototype.toString = function () {
  var out = [];
  for (var i = 0; i < this._p.length; i++) out.push(encodeURIComponent(this._p[i][0]) + "=" + encodeURIComponent(this._p[i][1]));
  return out.join("&");
};
function URL(input) {
  var m = String(input).match(/^([a-zA-Z][a-zA-Z0-9+.-]*):\/\/([^\/?#]*)([^?#]*)(\?[^#]*)?/);
  this.protocol = m ? m[1].toLowerCase() + ":" : "";
  this.host = m ? m[2] : "";
  this.origin = this.protocol + "//" + this.host;
  this.pathname = m && m[3] ? m[3] : "/";
  var q = (m && m[4]) ? m[4].slice(1) : "";
  this.searchParams = new URLSearchParams(q);
}
function Headers(init) { this._m = {}; if (init) { for (var k in init) this.set(k, init[k]); } }
Headers.prototype.set = function (k, v) { this._m[String(k).toLowerCase()] = [String(v)]; };
Headers.prototype.append = function (k, v) { k = String(k).toLowerCase(); if (!this._m[k]) this._m[k] = []; this._m[k].push(String(v)); };
Headers.prototype.get = function (k) { var a = this._m[String(k).toLowerCase()]; return a ? a[0] : null; };
Headers.prototype.getAll = function (k) { return (this._m[String(k).toLowerCase()] || []).slice(); };
function Response(body, init) {
  this._body = (body === null || body === undefined) ? null : String(body);
  this.status = (init && init.status) || 200;
  this.ok = this.status >= 200 && this.status < 300;
  this.headers = (init && init.headers) || new Headers();
}
Response.prototype.json = function () { return Promise.resolve(JSON.parse(this._body)); };
Response.prototype.text = function () { return Promise.resolve(String(this._body)); };
function fetch(url, opts) {
  __fetchCalls.push({ url: url, method: (opts && opts.method) || "GET", headers: (opts && opts.headers) || {}, body: (opts && opts.body) || "" });
  var cfg = __routes[url];
  if (!cfg) return Promise.resolve(new Response("{\"error\":\"not_found\"}", { status: 404 }));
  return Promise.resolve(new Response(JSON.stringify(cfg.body || {}), { status: cfg.status || 200 }));
}
function makeKV(seed, fail) {
  var store = {}, dels = [];
  for (var k in (seed || {})) store[k] = seed[k];
  return {
    get: function (k) { return Promise.resolve(Object.prototype.hasOwnProperty.call(store, k) ? store[k] : null); },
    put: function (k, v) { if (fail === "put") return Promise.reject(new Error("kv write failed")); store[k] = String(v); return Promise.resolve(); },
    delete: function (k) { dels.push(k); delete store[k]; return Promise.resolve(); },
    _store: store,
    _dels: dels
  };
}
'''


def run_auth(handler_expr, **kw):
    if quickjs is None:
        raise unittest.SkipTest("quickjs 패키지가 없어 JS 핸들러 실행 테스트를 건너뜁니다")
    ctx = quickjs.Context()
    ctx.add_callable("host_rand", lambda: random.randint(0, 255))
    ctx.add_callable("host_sha256", lambda s: hashlib.sha256(bytes(int(x) for x in s.split(",") if x != "")).hexdigest())
    ctx.add_callable(
        "host_hmac_sha256",
        lambda k, m: hmac_lib.new(
            bytes(int(x) for x in k.split(",") if x != ""),
            bytes(int(x) for x in m.split(",") if x != ""),
            hashlib.sha256,
        ).hexdigest(),
    )
    ctx.eval(BACKEND_SHIM)
    ctx.eval(_load_auth_lib())
    env = kw.get("env")
    seed = kw.get("seed")
    routes = kw.get("routes")
    spec = {
        "method": kw.get("method", "GET"),
        "url": kw.get("url") or (PRIMARY + "/"),
        "headers": kw.get("headers") or {},
        "body": kw.get("body", ""),
    }
    now_ms = kw.get("now_ms")
    ctx.eval("var __nowMs = " + str(int(now_ms if now_ms is not None else 1798336000000)) + ";")
    ctx.eval("Date.now = function () { return __nowMs; };")
    ctx.eval("var __spec = " + json.dumps(spec, ensure_ascii=False) + ";")
    ctx.eval("var __env = " + json.dumps(env if env is not None else FULL_ENV, ensure_ascii=False) + ";")
    ctx.eval("var __routes = " + json.dumps(routes or {}, ensure_ascii=False) + ";")
    ctx.eval("var __seed = " + json.dumps(seed or {}, ensure_ascii=False) + ";")
    ctx.eval("var __kv = makeKV(__seed, " + json.dumps("put" if kw.get("kv_fail") else "") + ");")
    ctx.eval("if (" + ("false" if kw.get("kv") is False else "true") + ") __env.RADAR_EVENTS = __kv;")
    ctx.eval(
        r'''
var request = {
  method: __spec.method,
  url: __spec.url,
  headers: { get: function (k) {
    for (var key in __spec.headers) { if (key.toLowerCase() === String(k).toLowerCase()) return __spec.headers[key]; }
    return null;
  } },
  text: function () { return Promise.resolve(__spec.body || ""); }
};
var env = __env;
var __expr = ''' + json.dumps(handler_expr) + r''';
Promise.resolve(eval(__expr)).then(function (res) {
  var out = {};
  out.status = res && res.status;
  out.setCookie = (res && res.headers && res.headers.getAll) ? res.headers.getAll("set-cookie") : [];
  out.location = res && res.headers ? res.headers.get("location") : null;
  out.contentType = res && res.headers ? res.headers.get("content-type") : null;
  out.cacheControl = res && res.headers ? res.headers.get("cache-control") : null;
  out.raw = res && res._body;
  try { out.body = JSON.parse(res._body); } catch (e) { out.body = res && res._body; }
  out.store = __kv._store;
  out.dels = __kv._dels;
  out.fetchCalls = __fetchCalls.map(function (c) { return { url: c.url, method: c.method, headers: c.headers, body: c.body }; });
  __done = JSON.stringify(out);
}).catch(function (e) {
  __done = JSON.stringify({ error: String((e && e.stack) || e) });
});
'''
    )
    for _ in range(2000):
        if ctx.eval("__done !== null"):
            break
        if not ctx.execute_pending_job():
            if ctx.eval("__done !== null"):
                break
            break
    res = ctx.eval("__done")
    if not res:
        raise AssertionError("auth.js 핸들러가 끝나지 않았습니다: " + handler_expr)
    return json.loads(res)


def do_login(provider="kakao", env=None, now_ms=None):
    """start → callback 전체 흐름을 돌려 (session_cookie_value, callback_result, hashId) 반환."""
    env = env if env is not None else FULL_ENV
    start = run_auth(ROUTES[provider][0][1], env=env, url=PRIMARY + "/api/auth/" + provider + "/start", now_ms=now_ms)
    loc = start["location"]
    qs = urllib.parse.parse_qs(urllib.parse.urlparse(loc).query)
    state = qs["state"][0]
    state_val, _ = parse_cookie(start["setCookie"], "naejipcut_oauth_state")
    if provider == "kakao":
        routes = {
            "https://kauth.kakao.com/oauth/token": {"status": 200, "body": {"access_token": "kakao-access-token-SECRET"}},
            "https://kapi.kakao.com/v2/user/me": {
                "status": 200,
                "body": {
                    "id": int(RAW_KAKAO_UID),
                    "kakao_account": {
                        "profile": {"nickname": "  광일이  "},
                        "email": "should-never-be-read@example.com",
                        "phone_number": "+82 10-0000-0000",
                    },
                },
            },
        }
        hash_id = expected_hash_id("kakao", RAW_KAKAO_UID, env["AUTH_SESSION_SECRET"])
    else:
        now_sec = int((now_ms if now_ms is not None else 1798336000000) / 1000)
        jwt = make_id_token(
            {"iss": "https://accounts.google.com", "aud": env["GOOGLE_CLIENT_ID"], "sub": "10987654321", "iat": now_sec, "exp": now_sec + 3600}
        )
        routes = {"https://oauth2.googleapis.com/token": {"status": 200, "body": {"id_token": jwt, "access_token": "google-access-token-SECRET"}}}
        hash_id = expected_hash_id("google", "10987654321", env["AUTH_SESSION_SECRET"])
    cb = run_auth(
        ROUTES[provider][1][1],
        env=env,
        url=PRIMARY + "/api/auth/" + provider + "/callback?code=auth-code-123&state=" + state,
        headers={"cookie": "naejipcut_oauth_state=" + state_val},
        routes=routes,
        now_ms=now_ms,
    )
    token, _ = parse_cookie(cb["setCookie"], "naejipcut_session")
    return token, cb, hash_id, routes


# ── 정적·프런트 계약 테스트 ──────────────────────────────────────────────────

class AuthStaticContractTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(DIST, "index.html"), encoding="utf-8") as f:
            cls.html = f.read()
        with open(os.path.join(DIST, "app.js"), encoding="utf-8") as f:
            cls.app = f.read()
        with open(os.path.join(DIST, "privacy.html"), encoding="utf-8") as f:
            cls.privacy = f.read()
        cls.home = cls.html[cls.html.index('id="v2aHome"'):cls.html.index('id="v2aSub"')]
        cls.sub = cls.html[cls.html.index('<!-- ── V2A 전용 서브 화면'):cls.html.index('<!-- 상단 딥 네이비 리서치 콘솔 -->')]

    def test_route_files_wire_handlers(self):
        for prov, items in ROUTES.items():
            path, expr = items[0]
            with open(os.path.join(REPO_ROOT, path), encoding="utf-8") as f:
                src = f.read()
            fn = expr.split("(")[0]
            self.assertIn(fn, src, path)
            self.assertIn("export function onRequest({ request, env })", src, path)
            self.assertIn("_lib/auth.js", src, path)

    def test_lib_source_has_no_token_or_secret_logging(self):
        with open(AUTH_LIB, encoding="utf-8") as f:
            lib = f.read()
        self.assertNotIn("console.log", lib)
        self.assertNotIn("console.error", lib)
        self.assertNotIn("console.warn", lib)
        # scope: 닉네임 + 인증된 이메일(계정 통합 대조용, 원문 이메일은 저장하지 않음)만 요청한다
        self.assertIn('const KAKAO_SCOPE = "profile_nickname,account_email";', lib)
        self.assertIn('const GOOGLE_SCOPE = "openid email";', lib)
        self.assertNotIn("phone_number", lib)
        self.assertNotIn("user/me?property_keys", lib)
        self.assertIn("httponly", lib.lower())
        self.assertIn("SameSite=Lax", lib)
        self.assertIn("HttpOnly; SameSite=Lax", lib)
        self.assertIn('headers.set("cache-control", "no-store")', lib)

    def test_first_home_has_single_compact_auth_entry_hidden_by_default(self):
        # 첫 화면(#v2aHome)의 로그인 진입은 상단 헤더 우측 작은 계정 아이콘 하나뿐 — 기본 hidden(feature flag)
        home = self.home
        self.assertEqual(home.count('onclick="v2aAuthOpen()"'), 1)
        m = re.search(r'<button[^>]*id="v2aAuthTop"[^>]*>', home)
        self.assertIsNotNone(m)
        tag = m.group(0)
        self.assertIn('onclick="v2aAuthOpen()"', tag)
        self.assertRegex(tag, r'\shidden(\s|>|$)')
        self.assertIn('aria-label="계정 연동"', tag)
        # 헤더 우측 클러스터: 돋보기 옆 · 2027 배지 왼쪽(같은 줄, 헤더 높이 44px 그대로 → 첫 화면 높이 0px 증가)
        top_r = home[home.index('class="v2a-top-r"'):home.index("</header>")]
        self.assertIn('id="v2aTopSearch"', top_r)
        self.assertIn('id="v2aAuthTop"', top_r)
        self.assertIn('v2a-year', top_r)
        self.assertLess(top_r.index('id="v2aTopSearch"'), top_r.index('id="v2aAuthTop"'))
        self.assertLess(top_r.index('id="v2aAuthTop"'), top_r.index('v2a-year'))
        self.assertIn('.v2a-top { display: flex; align-items: center; justify-content: space-between; gap: 6px; height: 44px;', self.html)
        # 깔끔한 사람(계정) 단일 선 SVG + 짧은 라벨 '계정' + 로그인 점 배지(기본 hidden)
        btn = home[home.index('id="v2aAuthTop"'):home.index('</button>', home.index('id="v2aAuthTop"'))]
        self.assertIn('<svg', btn)
        self.assertIn('<circle', btn)
        self.assertEqual(btn.count('<path'), 1)
        self.assertIn('<span class="v2a-auth-lb" id="v2aAuthTopLb">계정</span>', btn)
        self.assertIn('class="v2a-auth-dot" id="v2aAuthTopDot" hidden', btn)
        # 첫 화면에는 계정 아이콘 외의 로그인 UI·API 경로가 없다(로그인 없이 모든 기능)
        self.assertNotIn("/api/auth", home)
        self.assertNotIn("v2aAuthBox", home)
        self.assertNotIn("v2aAuthBar", home)
        self.assertNotIn("id=\"v2aAuthModal\"", home)
        self.assertIn('<div class="v2a-cta-sub">무료<i>·</i>로그인 없음</div>', home)
        # 기본 hidden 강제 · 34px 알약(2027 배지·로고 마크와 높이 동일) · 로그인 시 제공자 색 점(카카오 #FEE500 · 구글 #4285F4)
        css = self.html
        for needle in [
            ".v2a-auth-top { flex: 0 0 auto; display: inline-flex; align-items: center; gap: 4px; height: 34px;",
            ".v2a-auth-top[hidden] { display: none !important; }",
            ".v2a-auth-dot[hidden] { display: none; }",
            ".v2a-auth-top.is-kakao .v2a-auth-dot { background: #FEE500; }",
            ".v2a-auth-top.is-google .v2a-auth-dot { background: #4285F4; }",
            # 2027 배지도 34px(border-box) — 계정 알약·로고 마크와 렌더 높이·중심 y를 똑같이 맞춘다
            ".v2a-year { display: none; position: relative; overflow: hidden; flex: 0 0 auto; align-items: center; gap: 5px;",
            "height: 34px; padding: 0 5px 0 8px; border-radius: 999px; border: 1px solid transparent;",
            # 로그인 점 배지는 아이콘 위 오른쪽 모서리에 두되 첫 글자(닉네임)를 스치지 않도록 top -4px · right -2px
            ".v2a-auth-dot { position: absolute; top: -4px; right: -2px; width: 8px; height: 8px; border-radius: 50%; display: block; background: #9C7B3C;",
            "#v2aAuthTopDot { right: -1px; }",
            # 닉네임이 상단 알약에 들어올 때: 기본 말줍임 폭 + 390px 이하에서 7자 닉네임이 말줍임 없이 들어가는 만큼만 허용
            # (2027 배지는 '정미년'을 접은 컴팩트 '羊 + 2027 + 未' — 닉네임 표시 시 · 모바일 ≤445px)
            ".v2a-auth-lb { display: inline-block; max-width: 7.4em; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;",
            # 한글 닉네임 윗부분 잘림 방지: line-height 1.35 + 상하 여유(위 3px·아래 1px)
            "line-height: 1.35; padding: 3px 0 1px; }",
            "#v2aAuthTop.has-nick + .v2a-year .v2a-year-kr { display: none; }",
            ".v2a-year .v2a-year-kr { display: none; }",
            '<span class="v2a-year-txt"><b>2027</b><span class="v2a-year-kr"> 정미년</span></span>',
            "#v2aAuthTop.has-nick .v2a-auth-lb { max-width: calc(100vw - 310px); }",
            "#v2aAuthTop.has-nick .v2a-auth-lb { max-width: calc(100vw - 292px); }",
            "#v2aAuthTop.has-nick .v2a-auth-lb { max-width: calc(100vw - 283px); }",
            ".v2a-authm-nick-in::placeholder { color: #9AA3B0;",
            ".v2a-authm-nick-fb.is-err { color: #A4452A; }",
            "@media (max-width: 400px)",
            "body.v2a-auth-ready .v2a-sub { display: none; }",
            ".v2a-search-btn { width: 40px; }",
        ]:
            self.assertIn(needle, css, needle)

    def test_auth_ui_hidden_by_default_and_placed_in_views(self):
        sub = self.sub
        box = '<div id="v2aAuthBox" class="v2a-authbox" hidden></div>'
        self.assertEqual(sub.count(box), 1)
        # input 뷰 하단(입력 호스트 뒤·저장 CTA 앞)
        self.assertLess(sub.index('id="v2aViewInput"'), sub.index(box))
        self.assertLess(sub.index('id="v2aInputHost"'), sub.index(box))
        self.assertLess(sub.index(box), sub.index('id="v2aInputCta"'))
        self.assertLess(sub.index(box), sub.index('id="v2aViewCard"'))
        # changes · watch 뷰 상단 얇은 바 — 둘 다 hidden
        bar_chg = '<div class="v2a-authbar" id="v2aAuthBarChanges" hidden>'
        bar_watch = '<div class="v2a-authbar" id="v2aAuthBarWatch" hidden>'
        self.assertEqual(sub.count(bar_chg), 1)
        self.assertEqual(sub.count(bar_watch), 1)
        self.assertLess(sub.index('id="v2aViewChanges"'), sub.index(bar_chg))
        self.assertLess(sub.index(bar_chg), sub.index('id="v2aChangesBody"'))
        self.assertLess(sub.index('id="v2aViewWatch"'), sub.index(bar_watch))
        self.assertLess(sub.index(bar_watch), sub.index('id="v2aWatchBody"'))
        self.assertEqual(sub.count("다른 기기에서도 이어보기 · 백업"), 2)
        self.assertEqual(sub.count('onclick="v2aAuthOpen()"'), 2)

    def test_auth_modal_markup_and_copy(self):
        sub = self.sub
        self.assertIn('<div id="v2aAuthModal" class="v2a-authm" hidden role="dialog" aria-modal="true" aria-labelledby="v2aAuthTitle">', sub)
        self.assertIn('id="v2aAuthKakao" onclick="v2aAuthGo(\'kakao\')">카카오로 1초 시작</button>', sub)
        self.assertIn('id="v2aAuthGoogle" onclick="v2aAuthGo(\'google\')">Google로 계속하기</button>', sub)
        self.assertIn("같은 이메일이면 카카오·구글을 하나로 연결해요 · 이메일 원문은 저장하지 않고 조건·관심 단지만 백업", sub)
        self.assertEqual(sub.count('href="/privacy.html"'), 2)  # 로그인 전·후 두 패널
        for needle in ["지금 백업", "불러오기", "로그아웃", "연결 해제(탈퇴)", "지우고 연결 해제", "서버에 백업된 내 조건", "이 기기에 저장된 조건은 그대로 남아요"]:
            self.assertIn(needle, sub, needle)
        # 모달은 #v2aSub 밖에 있다(서브 화면 상태 머신과 분리)
        self.assertGreater(sub.index('id="v2aAuthModal"'), sub.index('id="v2aViewChanges"'))

    def test_auth_modal_has_nickname_input_in_logged_pane(self):
        # 연결됨 패널(#v2aAuthLoggedPane) 안에 닉네임 입력(최대 7자) + 저장 버튼 + 1줄 피드백 자리
        logged = self.sub[self.sub.index('id="v2aAuthLoggedPane"'):self.sub.index('id="v2aAuthMsg"')]
        self.assertIn('id="v2aAuthNickInput"', logged)
        m = re.search(r'<input[^>]*id="v2aAuthNickInput"[^>]*>', logged)
        self.assertIsNotNone(m)
        inp = m.group(0)
        self.assertIn('maxlength="7"', inp)
        self.assertIn('placeholder="예: 직노"', inp)
        self.assertIn('aria-label="닉네임 (최대 7자)"', inp)
        self.assertIn('닉네임 <span>(최대 7자)</span>', logged)
        self.assertIn('id="v2aAuthNickSave" onclick="v2aAuthNicknameSave()">저장</button>', logged)
        self.assertIn('id="v2aAuthNickMsg" role="status" aria-live="polite"', logged)
        # 로그인 전 패널에는 닉네임 입력칸이 없다
        login_pane = self.sub[self.sub.index('id="v2aAuthLoginPane"'):self.sub.index('id="v2aAuthLoggedPane"')]
        self.assertNotIn("v2aAuthNickInput", login_pane)

    def test_auth_css_tone_and_feature_flag_hidden(self):
        css = self.html
        self.assertIn(".v2a-auth-k {", css)
        self.assertIn("background: #FEE500;", css)
        self.assertIn(".v2a-auth-g {", css)
        self.assertIn("background: #FFFFFF;", css)
        self.assertIn(".v2a-authbox[hidden] { display: none; }", css)
        self.assertIn(".v2a-authbar[hidden] { display: none; }", css)
        self.assertIn(".v2a-authm[hidden] { display: none !important; }", css)
        self.assertEqual(css.count(".v2a-authbar {"), 1)

    def test_front_js_feature_flag_contract_strings(self):
        js = self.app
        for needle in [
            'fetch("/api/auth/providers"',
            'V2A_AUTH.configured = !!(info && info.configured && (V2A_AUTH.kakao || V2A_AUTH.google));',
            'if (!V2A_AUTH.configured) { v2aAuthShow(false); return null; }',
            '.catch(function() { v2aAuthShow(false); });',
            'v2aAuthSetHidden("v2aAuthBox", !on);',
            'v2aAuthSetHidden("v2aAuthBarChanges", !on);',
            'v2aAuthSetHidden("v2aAuthBarWatch", !on);',
            'v2aAuthSetHidden("v2aAuthTop", !on);',
            'document.body.classList.toggle("v2a-auth-ready", !!on);',
            'function v2aAuthRenderTop() {',
            'top.className = "v2a-auth-top" + (on ? " is-on" : "") + (known ? " is-" + prov : "") + (nick ? " has-nick" : "");',
            'top.setAttribute("data-auth", state);',
            'top.setAttribute("aria-label", on ? ((nick ? nick + " · " : "") + (v2aAuthLabel(prov) || "계정") + " 연결됨 · 계정 관리") : "계정 연동 · 카카오·구글 로그인");',
            'if (dot) dot.hidden = !on;',
            'fetch("/api/auth/me"',
            'fetch("/api/me/sync"',
            'fetch("/api/auth/logout", { method: "POST"',
            'fetch("/api/auth/account", { method: "DELETE"',
            'window.location.href = "/api/auth/" + provider + "/start";',
            'var V2A_AUTH_SYNCED_KEY = "naejipcut_auth_synced";',
            "다른 기기에서도 이어보기 · 백업",
            "선택형 로그인으로 백업하기",
            "다른 기기에서 이어서 불러왔어요",
            "이 기기 조건을 백업했어요",
            "로그인에 실패했어요. 잠시 후 다시 시도해 주세요",
            "같은 이메일이면 카카오·구글을 하나로 연결해요 · 조건·관심 단지만 백업",  # v2aAuthBox innerHTML 안내
            # 닉네임(최대 7자): 저장 API · textContent 로만 표시 · 상단 알약/재방문 홈 아이브로우
            'fetch("/api/auth/nickname", {',
            'function v2aAuthNicknameSave() {',
            'function v2aAuthNickPrefix() { var n = v2aAuthNick(); return n ? (n + "님 기준") : "내 조건 기준"; }',
            'if (lb) lb.textContent = nick || "계정";',
            'if (el) { el.textContent = text || ""; el.className = "v2a-authm-nick-fb" + (isErr ? " is-err" : ""); }',
            'if (nickIn) nickIn.value = String(V2A_AUTH.customNickname || "");',
            'if (Array.from(val).length > 7) { v2aAuthNickMsg("7자까지 쓸 수 있어요", true); return Promise.resolve(false); }',
            'v2aAuthNickMsg(V2A_AUTH.customNickname ? "저장했어요" : "기본 닉네임으로 되돌렸어요");',
            'V2A_AUTH.customNickname = String(me.customNickname || "");',
        ]:
            self.assertIn(needle, js, needle)
        # 닉네임 표시는 innerHTML 이 아닌 textContent/value 로만 한다(XSS 방지)
        nick_block = js[js.index("function v2aAuthNicknameSave()"):js.index("function v2aAuthClose()")]
        self.assertNotIn("innerHTML", nick_block)
        self.assertNotIn("insertAdjacentHTML", nick_block)
        self.assertIn('if (typeof v2aAuthNickPrefix === "function") base = v2aAuthNickPrefix();', js)
        # 조건 저장·관심 단지 변경 시 자동 백업 훅
        self.assertIn('if (ok) { try { v2aAuthAutoPush(); } catch (e2) {} v2aOpenView("home"); return; }', js)
        self.assertEqual(js.count("v2aAuthAutoPush()"), 5)  # 정의 1 + 호출 4(v2aSaveInput·v2aWatchRemove·toggleSheetFav·v2aMhAutoPush 내집 저장/변경)
        # 부트에서 다음 틱에 providers 확인(첫 화면 그리기를 막지 않음)
        self.assertIn("try { setTimeout(function() { try { v2aAuthInit(); } catch (e) {} }, 0); } catch (e) {}", js)
        if esprima is not None:
            esprima.parseScript(self.app)

    def test_privacy_page_and_generator(self):
        pv = self.privacy
        self.assertEqual(pv, bs.build_privacy_html())
        for needle in [
            "개인정보처리방침",
            "이메일은 계정 연결에만, 원문은 저장하지 않습니다",
            "이메일 원문, 전화번호, 이름, 위치, 연락처, 결제 정보, 광고 식별자",
            "SHA-256 해시",
            "HMAC 해시",
            "직노20퍼센트",
            "연결 해제(탈퇴)",
            "즉시 서버에서 삭제",
            "naejipcut_session",
            "naejipcut_oauth_state",
            "광고·추적 쿠키는 쓰지 않습니다",
            "법률 검토로 보완",
        ]:
            self.assertIn(needle, pv, needle)
        self.assertNotIn("일까요", pv)
        self.assertIn('href="/"', pv)
        with open(os.path.join(REPO_ROOT, "build_site.py"), encoding="utf-8") as f:
            build_src = f.read()
        self.assertIn('with open("dist/privacy.html", "w", encoding="utf-8") as f:', build_src)
        self.assertIn("f.write(build_privacy_html())", build_src)

    def test_docs_mentions_env_and_kakao_client_secret(self):
        doc_path = os.path.join(REPO_ROOT, "docs", "auth-login.md")
        with open(doc_path, encoding="utf-8") as f:
            doc = f.read()
        for name in ["AUTH_SESSION_SECRET", "KAKAO_CLIENT_ID", "KAKAO_CLIENT_SECRET", "GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "RADAR_EVENTS"]:
            self.assertIn(name, doc, name)
        self.assertIn("기본 '활성화 ON'", doc)
        self.assertIn("/api/auth/kakao/callback", doc)
        self.assertIn("/api/auth/google/callback", doc)


# ── 백엔드 핸들러 테스트 (quickjs) ───────────────────────────────────────────

@unittest.skipIf(quickjs is None, "quickjs 없음")
class AuthProvidersTest(unittest.TestCase):
    def test_unconfigured_returns_all_false(self):
        for env in [{}, {"AUTH_SESSION_SECRET": "x"}, {"KAKAO_CLIENT_ID": KAKAO_ID}, {"AUTH_SESSION_SECRET": "short", "KAKAO_CLIENT_ID": KAKAO_ID}]:
            res = run_auth("handleProviders(request, env)", env=env, url=PRIMARY + "/api/auth/providers")
            self.assertEqual(res["status"], 200)
            self.assertEqual(res["body"], {"kakao": False, "google": False, "configured": False}, env)
            self.assertEqual(res["cacheControl"], "no-store")

    def test_kakao_only_and_google_requires_client_secret(self):
        res = run_auth("handleProviders(request, env)", env={"AUTH_SESSION_SECRET": SECRET, "KAKAO_CLIENT_ID": KAKAO_ID}, url=PRIMARY + "/api/auth/providers")
        self.assertEqual(res["body"], {"kakao": True, "google": False, "configured": True})
        no_secret = {"AUTH_SESSION_SECRET": SECRET, "GOOGLE_CLIENT_ID": GOOGLE_ID}
        res2 = run_auth("handleProviders(request, env)", env=no_secret, url=PRIMARY + "/api/auth/providers")
        self.assertEqual(res2["body"], {"kakao": False, "google": False, "configured": False})
        res3 = run_auth("handleProviders(request, env)", env=FULL_ENV, url=PRIMARY + "/api/auth/providers")
        self.assertEqual(res3["body"], {"kakao": True, "google": True, "configured": True})
        # 시크릿·클라이언트 ID 값은 응답 어디에도 없다
        raw = json.dumps(res3["body"], ensure_ascii=False)
        for secret in [SECRET, KAKAO_ID, KAKAO_SECRET, GOOGLE_ID, GOOGLE_SECRET]:
            self.assertNotIn(secret, raw)
        self.assertEqual(sorted(res3["body"].keys()), ["configured", "google", "kakao"])

    def test_wrong_method_405(self):
        res = run_auth("handleProviders(request, env)", method="POST", env=FULL_ENV, url=PRIMARY + "/api/auth/providers")
        self.assertEqual(res["status"], 405)
        res2 = run_auth("handleProviders(request, env)", env={"AUTH_SESSION_SECRET": SECRET}, url=PRIMARY + "/api/auth/providers")
        self.assertEqual(res2["status"], 200)


@unittest.skipIf(quickjs is None, "quickjs 없음")
class OAuthStartTest(unittest.TestCase):
    def test_kakao_start_minimal_scope_and_state_cookie(self):
        res = run_auth(ROUTES["kakao"][0][1], env=FULL_ENV, url=PRIMARY + "/api/auth/kakao/start")
        self.assertEqual(res["status"], 302)
        loc = res["location"]
        self.assertTrue(loc.startswith("https://kauth.kakao.com/oauth/authorize?"), loc)
        qs = urllib.parse.parse_qs(urllib.parse.urlparse(loc).query)
        self.assertEqual(qs["response_type"], ["code"])
        self.assertEqual(qs["client_id"], [KAKAO_ID])
        self.assertEqual(qs["redirect_uri"], [PRIMARY + "/api/auth/kakao/callback"])
        self.assertEqual(qs["scope"], ["profile_nickname,account_email"])
        self.assertIn("account_email", loc)
        self.assertRegex(qs["state"][0], r"^[0-9a-f]{32}$")
        val, line = parse_cookie(res["setCookie"], "naejipcut_oauth_state")
        self.assertEqual(val, "kakao." + qs["state"][0])
        self.assertIn("HttpOnly", line)
        self.assertIn("Secure", line)
        self.assertIn("SameSite=Lax", line)
        self.assertIn("Path=/api/auth", line)
        self.assertIn("Max-Age=600", line)
        self.assertEqual(res["cacheControl"], "no-store")
        # state 는 매번 달라야 한다
        res2 = run_auth(ROUTES["kakao"][0][1], env=FULL_ENV, url=PRIMARY + "/api/auth/kakao/start")
        self.assertNotEqual(res["location"], res2["location"])

    def test_google_start_scope_openid_only(self):
        res = run_auth(ROUTES["google"][0][1], env=FULL_ENV, url=PRIMARY + "/api/auth/google/start")
        self.assertEqual(res["status"], 302)
        loc = res["location"]
        self.assertTrue(loc.startswith("https://accounts.google.com/o/oauth2/v2/auth?"), loc)
        qs = urllib.parse.parse_qs(urllib.parse.urlparse(loc).query)
        self.assertEqual(qs["scope"], ["openid email"])
        self.assertEqual(qs["redirect_uri"], [PRIMARY + "/api/auth/google/callback"])
        self.assertEqual(qs["response_type"], ["code"])
        self.assertEqual(qs["client_id"], [GOOGLE_ID])
        self.assertEqual(qs["prompt"], ["select_account"])
        self.assertNotIn("profile", qs["scope"][0])
        self.assertRegex(qs["state"][0], r"^[0-9a-f]{32}$")
        val, _ = parse_cookie(res["setCookie"], "naejipcut_oauth_state")
        self.assertEqual(val, "google." + qs["state"][0])

    def test_not_configured_503_and_wrong_method(self):
        res = run_auth(ROUTES["kakao"][0][1], env={"AUTH_SESSION_SECRET": SECRET}, url=PRIMARY + "/api/auth/kakao/start")
        self.assertEqual(res["status"], 503)
        self.assertEqual(res["body"]["error"], "not_configured")
        res2 = run_auth(ROUTES["google"][0][1], env={"AUTH_SESSION_SECRET": SECRET, "GOOGLE_CLIENT_ID": GOOGLE_ID}, url=PRIMARY + "/api/auth/google/start")
        self.assertEqual(res2["status"], 503)
        res3 = run_auth(ROUTES["kakao"][0][1], method="POST", env=FULL_ENV, url=PRIMARY + "/api/auth/kakao/start")
        self.assertEqual(res3["status"], 405)

    def test_redirect_uri_is_whitelisted_fixed_origin(self):
        # 허용 목록 밖 오리진(악의적 Host)으로 와도 redirect_uri·오리진은 운영 도메인으로 고정
        res = run_auth(ROUTES["kakao"][0][1], env=FULL_ENV, url="https://evil.example.com/api/auth/kakao/start")
        qs = urllib.parse.parse_qs(urllib.parse.urlparse(res["location"]).query)
        self.assertEqual(qs["redirect_uri"], [PRIMARY + "/api/auth/kakao/callback"])
        # ?redirect=·?next= 같은 값은 소비하지 않는다
        res2 = run_auth(ROUTES["google"][0][1], env=FULL_ENV, url=PRIMARY + "/api/auth/google/start?redirect=https://evil.example.com&next=//evil.example.com")
        qs2 = urllib.parse.parse_qs(urllib.parse.urlparse(res2["location"]).query)
        self.assertEqual(qs2["redirect_uri"], [PRIMARY + "/api/auth/google/callback"])
        self.assertNotIn("evil", res2["location"])
        # 전환 기간 옛 주소(apt-radar-5gh.pages.dev)도 허용 목록에 남아 그대로 동작한다
        res_legacy = run_auth(ROUTES["kakao"][0][1], env=FULL_ENV, url=LEGACY + "/api/auth/kakao/start")
        qs_legacy = urllib.parse.parse_qs(urllib.parse.urlparse(res_legacy["location"]).query)
        self.assertEqual(qs_legacy["redirect_uri"], [LEGACY + "/api/auth/kakao/callback"])
        # 프리뷰 서브도메인은 그대로 허용, AUTH_ALLOWED_ORIGINS 추가 허용도 동작
        res3 = run_auth(ROUTES["kakao"][0][1], env=FULL_ENV, url="https://abc123.apt-radar-5gh.pages.dev/api/auth/kakao/start")
        qs3 = urllib.parse.parse_qs(urllib.parse.urlparse(res3["location"]).query)
        self.assertEqual(qs3["redirect_uri"], ["https://abc123.apt-radar-5gh.pages.dev/api/auth/kakao/callback"])
        env_local = dict(FULL_ENV, AUTH_ALLOWED_ORIGINS="http://localhost:8788")
        res4 = run_auth(ROUTES["kakao"][0][1], env=env_local, url="http://localhost:8788/api/auth/kakao/start")
        qs4 = urllib.parse.parse_qs(urllib.parse.urlparse(res4["location"]).query)
        self.assertEqual(qs4["redirect_uri"], ["http://localhost:8788/api/auth/kakao/callback"])
        # http 오리진 쿠키에는 Secure 를 붙이지 않는다
        _, line_local = parse_cookie(res4["setCookie"], "naejipcut_oauth_state")
        self.assertNotIn("Secure", line_local)
        # 다른 외부 도메인은 여전히 고정
        res5 = run_auth(ROUTES["kakao"][0][1], env=env_local, url="http://evil.test/api/auth/kakao/start")
        qs5 = urllib.parse.parse_qs(urllib.parse.urlparse(res5["location"]).query)
        self.assertEqual(qs5["redirect_uri"], [PRIMARY + "/api/auth/kakao/callback"])


@unittest.skipIf(quickjs is None, "quickjs 없음")
class OAuthCallbackTest(unittest.TestCase):
    def test_kakao_state_mismatch_and_missing_code_rejected(self):
        start = run_auth(ROUTES["kakao"][0][1], env=FULL_ENV, url=PRIMARY + "/api/auth/kakao/start")
        qs = urllib.parse.parse_qs(urllib.parse.urlparse(start["location"]).query)
        state = qs["state"][0]
        # 쿠키 없음
        r1 = run_auth(ROUTES["kakao"][1][1], env=FULL_ENV, url=PRIMARY + "/api/auth/kakao/callback?code=c&state=" + state)
        self.assertEqual(r1["status"], 302)
        self.assertEqual(r1["location"], PRIMARY + "/?auth_error=kakao")
        self.assertIsNone(parse_cookie(r1["setCookie"], "naejipcut_session")[0])
        # state 불일치
        r2 = run_auth(
            ROUTES["kakao"][1][1],
            env=FULL_ENV,
            url=PRIMARY + "/api/auth/kakao/callback?code=c&state=" + ("0" * 32),
            headers={"cookie": "naejipcut_oauth_state=kakao." + state},
        )
        self.assertEqual(r2["location"], PRIMARY + "/?auth_error=kakao")
        self.assertIsNone(parse_cookie(r2["setCookie"], "naejipcut_session")[0])
        self.assertEqual(r2["fetchCalls"], [])
        # 다른 제공자 쿠키(google.state)로 카카오 콜백 시도 → 거부
        r3 = run_auth(
            ROUTES["kakao"][1][1],
            env=FULL_ENV,
            url=PRIMARY + "/api/auth/kakao/callback?code=c&state=" + state,
            headers={"cookie": "naejipcut_oauth_state=google." + state},
        )
        self.assertEqual(r3["location"], PRIMARY + "/?auth_error=kakao")
        # code 없음
        r4 = run_auth(
            ROUTES["kakao"][1][1],
            env=FULL_ENV,
            url=PRIMARY + "/api/auth/kakao/callback?state=" + state,
            headers={"cookie": "naejipcut_oauth_state=kakao." + state},
        )
        self.assertEqual(r4["location"], PRIMARY + "/?auth_error=kakao")
        # 사용자가 거부(error=access_denied)
        r5 = run_auth(
            ROUTES["kakao"][1][1],
            env=FULL_ENV,
            url=PRIMARY + "/api/auth/kakao/callback?error=access_denied&state=" + state,
            headers={"cookie": "naejipcut_oauth_state=kakao." + state},
        )
        self.assertEqual(r5["location"], PRIMARY + "/?auth_error=kakao")
        self.assertEqual(r5["fetchCalls"], [])
        # state 쿠키는 항상 만료로 지운다
        _, clear_line = parse_cookie(r5["setCookie"], "naejipcut_oauth_state")
        self.assertIn("Max-Age=0", clear_line)

    def test_kakao_callback_success_issues_signed_session_without_raw_id(self):
        token, cb, hash_id, routes = do_login("kakao")
        self.assertEqual(cb["status"], 302)
        self.assertEqual(cb["location"], PRIMARY + "/?auth=ok")
        state_val, clear_line = parse_cookie(cb["setCookie"], "naejipcut_oauth_state")
        self.assertEqual(state_val, "")
        self.assertIn("Max-Age=0", clear_line)
        self.assertIn("Path=/api/auth", clear_line)
        sess_val, sess_line = parse_cookie(cb["setCookie"], "naejipcut_session")
        self.assertEqual(sess_val, token)
        self.assertIn("HttpOnly", sess_line)
        self.assertIn("Secure", sess_line)
        self.assertIn("SameSite=Lax", sess_line)
        self.assertIn("Path=/;", sess_line)
        self.assertIn("Max-Age=7776000", sess_line)
        # 토큰 교환: client_secret 포함 + redirect_uri 일치 + 최소 정보만 요청
        tok_call = [c for c in cb["fetchCalls"] if c["url"] == "https://kauth.kakao.com/oauth/token"][0]
        form = urllib.parse.parse_qs(tok_call["body"])
        self.assertEqual(form["grant_type"], ["authorization_code"])
        self.assertEqual(form["code"], ["auth-code-123"])
        self.assertEqual(form["client_secret"], [KAKAO_SECRET])
        self.assertEqual(form["redirect_uri"], [PRIMARY + "/api/auth/kakao/callback"])
        me_call = [c for c in cb["fetchCalls"] if c["url"] == "https://kapi.kakao.com/v2/user/me"][0]
        self.assertEqual(me_call["headers"]["authorization"], "Bearer kakao-access-token-SECRET")
        # KV 에는 아직 아무것도 쓰지 않는다(로그인만으로 저장하지 않음)
        self.assertEqual(cb["store"], {})
        # 세션 토큰: 서명 검증 + 원문 ID·이메일·토큰 원문이 들어 있지 않다
        self.assertRegex(token, r"^v1\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+$")
        body, sig = token.split(".")[1], token.split(".")[2]
        expect_sig = _b64url(hmac_lib.new(SECRET.encode(), ("naejipcut-session.v1." + body).encode(), hashlib.sha256).digest())
        self.assertEqual(sig, expect_sig)
        payload = session_payload(token)
        self.assertEqual(payload["v"], 1)
        self.assertEqual(payload["p"], "kakao")
        self.assertEqual(payload["u"], hash_id)
        self.assertEqual(payload["n"], "광일이")
        self.assertEqual(payload["exp"] - payload["iat"], 90 * 86400)
        for leaked in [RAW_KAKAO_UID, "should-never-be-read@example.com", "+82", "kakao-access-token-SECRET"]:
            self.assertNotIn(leaked, token)
            self.assertNotIn(leaked, json.dumps(cb["body"] or {}, ensure_ascii=False))
        # 응답 헤더·본문에 토큰 원문·시크릿이 없다
        raw_resp = json.dumps({"loc": cb["location"], "cookies": cb["setCookie"], "body": cb["body"]})
        for leaked in ["kakao-access-token-SECRET", KAKAO_SECRET, SECRET]:
            self.assertNotIn(leaked, raw_resp)

    def test_kakao_callback_without_client_secret_omits_param(self):
        # 신규 카카오 앱은 클라이언트 시크릿 기본 ON → 보통은 설정하지만, 미설정이면 파라미터를 생략한다
        env = dict(FULL_ENV)
        env.pop("KAKAO_CLIENT_SECRET")
        token, cb, hash_id, _ = do_login("kakao", env=env)
        self.assertEqual(cb["location"], PRIMARY + "/?auth=ok")
        tok_call = [c for c in cb["fetchCalls"] if c["url"] == "https://kauth.kakao.com/oauth/token"][0]
        form = urllib.parse.parse_qs(tok_call["body"])
        self.assertNotIn("client_secret", form)
        # 해시는 시크릿과 함께 바뀌지 않는다(같은 사용자 = 같은 키)
        self.assertEqual(hash_id, expected_hash_id("kakao", RAW_KAKAO_UID))

    def test_kakao_token_exchange_failure_redirects_error(self):
        start = run_auth(ROUTES["kakao"][0][1], env=FULL_ENV, url=PRIMARY + "/api/auth/kakao/start")
        qs = urllib.parse.parse_qs(urllib.parse.urlparse(start["location"]).query)
        val, _ = parse_cookie(start["setCookie"], "naejipcut_oauth_state")
        res = run_auth(
            ROUTES["kakao"][1][1],
            env=FULL_ENV,
            url=PRIMARY + "/api/auth/kakao/callback?code=c&state=" + qs["state"][0],
            headers={"cookie": "naejipcut_oauth_state=" + val},
            routes={"https://kauth.kakao.com/oauth/token": {"status": 400, "body": {"error": "invalid_grant"}}},
        )
        self.assertEqual(res["location"], PRIMARY + "/?auth_error=kakao")
        self.assertIsNone(parse_cookie(res["setCookie"], "naejipcut_session")[0])

    def test_me_reads_session_and_logout_clears_cookie(self):
        token, cb, hash_id, _ = do_login("kakao")
        me = run_auth("handleMe(request, env)", env=FULL_ENV, url=PRIMARY + "/api/auth/me", headers={"cookie": "naejipcut_session=" + token})
        self.assertEqual(me["status"], 200)
        self.assertEqual(me["body"], {"loggedIn": True, "provider": "kakao", "userKey": "kakao:" + hash_id, "nickname": "광일이", "customNickname": "", "linkedProviders": ["kakao"]})
        anon = run_auth("handleMe(request, env)", env=FULL_ENV, url=PRIMARY + "/api/auth/me")
        self.assertEqual(anon["body"], {"loggedIn": False})
        out = run_auth("handleLogout(request, env)", method="POST", env=FULL_ENV, url=PRIMARY + "/api/auth/logout", headers={"origin": PRIMARY})
        self.assertEqual(out["status"], 200)
        self.assertEqual(out["body"], {"ok": True})
        val, line = parse_cookie(out["setCookie"], "naejipcut_session")
        self.assertEqual(val, "")
        self.assertIn("Max-Age=0", line)
        self.assertIn("HttpOnly", line)
        bad = run_auth("handleLogout(request, env)", method="POST", env=FULL_ENV, url=PRIMARY + "/api/auth/logout", headers={"origin": "https://evil.example.com"})
        self.assertEqual(bad["status"], 403)
        wrong = run_auth("handleLogout(request, env)", method="GET", env=FULL_ENV, url=PRIMARY + "/api/auth/logout")
        self.assertEqual(wrong["status"], 405)

    def test_tampered_and_expired_session_rejected(self):
        token, cb, hash_id, _ = do_login("kakao")
        body, sig = token.split(".")[1], token.split(".")[2]
        # 서명 한 글자 변조
        bad_sig = sig[:-1] + ("A" if sig[-1] != "A" else "B")
        t1 = "v1." + body + "." + bad_sig
        me1 = run_auth("handleMe(request, env)", env=FULL_ENV, url=PRIMARY + "/api/auth/me", headers={"cookie": "naejipcut_session=" + t1})
        self.assertEqual(me1["body"], {"loggedIn": False})
        # 페이로드 변조(다른 사용자 해시로 바꿔도 서명 불일치)
        other = json.dumps({"v": 1, "p": "kakao", "u": "0" * 32, "n": "", "iat": 1, "exp": 9999999999}).encode()
        t2 = "v1." + _b64url(other) + "." + sig
        me2 = run_auth("handleMe(request, env)", env=FULL_ENV, url=PRIMARY + "/api/auth/me", headers={"cookie": "naejipcut_session=" + t2})
        self.assertEqual(me2["body"], {"loggedIn": False})
        # 다른 시크릿으로 서명된 토큰
        other_env = dict(FULL_ENV, AUTH_SESSION_SECRET="another-secret-0123456789abcdef0123456789")
        me3 = run_auth("handleMe(request, env)", env=other_env, url=PRIMARY + "/api/auth/me", headers={"cookie": "naejipcut_session=" + token})
        self.assertEqual(me3["body"], {"loggedIn": False})
        # 형식이 깨진 쿠키
        for junk in ["", "abc", "v1.onlytwo", "v2." + body + "." + sig, "v1.!!!." + sig]:
            me4 = run_auth("handleMe(request, env)", env=FULL_ENV, url=PRIMARY + "/api/auth/me", headers={"cookie": "naejipcut_session=" + junk})
            self.assertEqual(me4["body"], {"loggedIn": False}, junk)
        # 만료(90일 + 1초): 같은 토큰을 시간만 돌려 재사용
        exp_ms = (payload_iat(token) + 90 * 86400 + 5) * 1000
        me5 = run_auth("handleMe(request, env)", env=FULL_ENV, url=PRIMARY + "/api/auth/me", headers={"cookie": "naejipcut_session=" + token}, now_ms=exp_ms)
        self.assertEqual(me5["body"], {"loggedIn": False})
        # 만료 직전은 아직 유효
        me6 = run_auth("handleMe(request, env)", env=FULL_ENV, url=PRIMARY + "/api/auth/me", headers={"cookie": "naejipcut_session=" + token}, now_ms=exp_ms - 10000)
        self.assertTrue(me6["body"]["loggedIn"])

    def test_google_callback_reads_sub_from_id_token_only(self):
        token, cb, hash_id, _ = do_login("google")
        self.assertEqual(cb["location"], PRIMARY + "/?auth=ok")
        self.assertTrue(token.startswith("v1."))
        payload = session_payload(token)
        self.assertEqual(payload["p"], "google")
        self.assertEqual(payload["u"], hash_id)
        self.assertEqual(payload["n"], "")
        # 토큰 교환 1번만 호출(userinfo 호출 없음) — openid scope 로 id_token 의 sub 만 사용
        self.assertEqual([c["url"] for c in cb["fetchCalls"]], ["https://oauth2.googleapis.com/token"])
        form = urllib.parse.parse_qs(cb["fetchCalls"][0]["body"])
        self.assertEqual(form["client_secret"], [GOOGLE_SECRET])
        self.assertEqual(form["redirect_uri"], [PRIMARY + "/api/auth/google/callback"])
        raw = token
        for leaked in ["10987654321", "google-access-token-SECRET", GOOGLE_SECRET]:
            self.assertNotIn(leaked, raw)

    def test_google_wrong_audience_and_userinfo_fallback(self):
        start = run_auth(ROUTES["google"][0][1], env=FULL_ENV, url=PRIMARY + "/api/auth/google/start")
        qs = urllib.parse.parse_qs(urllib.parse.urlparse(start["location"]).query)
        val, _ = parse_cookie(start["setCookie"], "naejipcut_oauth_state")
        now_sec = 1798336000
        bad_jwt = make_id_token({"iss": "https://accounts.google.com", "aud": "someone-elses-client", "sub": "1", "exp": now_sec + 3600})
        r1 = run_auth(
            ROUTES["google"][1][1],
            env=FULL_ENV,
            url=PRIMARY + "/api/auth/google/callback?code=c&state=" + qs["state"][0],
            headers={"cookie": "naejipcut_oauth_state=" + val},
            routes={"https://oauth2.googleapis.com/token": {"status": 200, "body": {"id_token": bad_jwt}}},
        )
        self.assertEqual(r1["location"], PRIMARY + "/?auth_error=google")
        self.assertIsNone(parse_cookie(r1["setCookie"], "naejipcut_session")[0])
        expired_jwt = make_id_token({"iss": "accounts.google.com", "aud": GOOGLE_ID, "sub": "1", "exp": now_sec - 10})
        r2 = run_auth(
            ROUTES["google"][1][1],
            env=FULL_ENV,
            url=PRIMARY + "/api/auth/google/callback?code=c&state=" + qs["state"][0],
            headers={"cookie": "naejipcut_oauth_state=" + val},
            routes={"https://oauth2.googleapis.com/token": {"status": 200, "body": {"id_token": expired_jwt}}},
        )
        self.assertEqual(r2["location"], PRIMARY + "/?auth_error=google")
        # id_token 이 없으면 OpenID userinfo(sub만)로 폴백
        r3 = run_auth(
            ROUTES["google"][1][1],
            env=FULL_ENV,
            url=PRIMARY + "/api/auth/google/callback?code=c&state=" + qs["state"][0],
            headers={"cookie": "naejipcut_oauth_state=" + val},
            routes={
                "https://oauth2.googleapis.com/token": {"status": 200, "body": {"access_token": "g-access"}},
                "https://openidconnect.googleapis.com/v1/userinfo": {"status": 200, "body": {"sub": "555666777"}},
            },
        )
        self.assertEqual(r3["location"], PRIMARY + "/?auth=ok")
        tok3, _ = parse_cookie(r3["setCookie"], "naejipcut_session")
        self.assertEqual(session_payload(tok3)["u"], expected_hash_id("google", "555666777"))


def payload_iat(token):
    return session_payload(token)["iat"]


@unittest.skipIf(quickjs is None, "quickjs 없음")
class NicknameApiTest(unittest.TestCase):
    """POST /api/auth/nickname · GET /api/auth/me · /api/me/sync 의 customNickname 처리."""

    def _login(self, provider="kakao"):
        token, cb, hash_id, _ = do_login(provider)
        return token, "user:" + provider + ":" + hash_id

    def _post(self, token, body, origin=PRIMARY, seed=None, env=FULL_ENV, method="POST", kv=True, kv_fail=False):
        headers = {"origin": origin, "cookie": "naejipcut_session=" + token} if token else {"origin": origin}
        return run_auth(
            "handleNickname(request, env)",
            method=method,
            env=env,
            url=PRIMARY + "/api/auth/nickname",
            headers=headers,
            body=body if isinstance(body, str) else json.dumps(body, ensure_ascii=False),
            seed=seed,
            kv=kv,
            kv_fail=kv_fail,
        )

    def test_nickname_requires_login_origin_and_method(self):
        token, kv_key = self._login()
        # 미로그인 401 (쿠키 없음 · 깨진 세션)
        r1 = self._post(None, {"nickname": "직노"})
        self.assertEqual(r1["status"], 401)
        self.assertEqual(r1["body"], {"ok": False, "error": "unauthorized"})
        r2 = self._post("garbage", {"nickname": "직노"})
        self.assertEqual(r2["status"], 401)
        # 교차 출처 403 · KV 에 쓰지 않는다
        r3 = self._post(token, {"nickname": "직노"}, origin="https://evil.example.com")
        self.assertEqual(r3["status"], 403)
        self.assertEqual(r3["body"]["error"], "bad_origin")
        self.assertEqual(r3["store"], {})
        # 잘못된 메서드 405
        for method in ["GET", "PUT", "DELETE"]:
            r4 = self._post(token, "", method=method)
            self.assertEqual(r4["status"], 405, method)
        # 미설정(시크릿 없음) 503 · KV 미바인딩 503 · 쓰기 실패 503
        r5 = run_auth("handleNickname(request, env)", method="POST", env={"AUTH_SESSION_SECRET": "short"}, url=PRIMARY + "/api/auth/nickname", headers={"origin": PRIMARY, "cookie": "naejipcut_session=" + token}, body="{\"nickname\":\"직노\"}")
        self.assertEqual(r5["status"], 503)
        r6 = self._post(token, {"nickname": "직노"}, kv=False)
        self.assertEqual((r6["status"], r6["body"]["error"]), (503, "kv_not_bound"))
        r7 = self._post(token, {"nickname": "직노"}, kv_fail=True)
        self.assertEqual((r7["status"], r7["body"]["error"]), (503, "kv_error"))

    def test_nickname_saves_7_chars_and_rejects_8(self):
        token, kv_key = self._login()
        # 7자 정상(한글 7자) · 앞뒤 공백 trim · 응답의 nickname 은 effective
        r = self._post(token, {"nickname": "  일이삼사오육칠  "})
        self.assertEqual(r["status"], 200, r)
        self.assertEqual(r["body"]["customNickname"], "일이삼사오육칠")
        self.assertEqual(r["body"]["nickname"], "일이삼사오육칠")
        self.assertTrue(r["body"]["ok"])
        stored = json.loads(r["store"][kv_key])
        self.assertEqual(stored["customNickname"], "일이삼사오육칠")
        self.assertEqual(stored["provider"], "kakao")
        self.assertEqual(stored["nickname"], "광일이")
        self.assertEqual(stored["v"], 1)
        # 8자 이상은 400 too_long · KV 는 그대로
        r2 = self._post(token, {"nickname": "일이삼사오육칠팔"}, seed=r["store"])
        self.assertEqual(r2["status"], 400)
        self.assertEqual(r2["body"], {"ok": False, "error": "too_long"})
        self.assertEqual(r2["store"], r["store"])
        # 영문·숫자 7자, 이모지 7개(코드 포인트 기준 Array.from 길이) 허용
        r3 = self._post(token, {"nickname": "abc1234"})
        self.assertEqual((r3["status"], r3["body"]["customNickname"]), (200, "abc1234"))
        r4 = self._post(token, {"nickname": "😀😀😀😀😀😀😀"})
        self.assertEqual(r4["status"], 200)
        self.assertEqual(len(list(r4["body"]["customNickname"])), 7)
        # 8개 이모지는 400
        r5 = self._post(token, {"nickname": "😀😀😀😀😀😀😀😀"})
        self.assertEqual((r5["status"], r5["body"]["error"]), (400, "too_long"))

    def test_nickname_strips_html_and_control_chars_and_validates_body(self):
        token, kv_key = self._login()
        r = self._post(token, {"nickname": "<b>직노</b>"})
        self.assertEqual(r["status"], 200, r)
        self.assertEqual(r["body"]["customNickname"], "직노")
        # 태그·따옴표·제어문자·제로폭 문자 제거
        r2 = self._post(token, {"nickname": "<img src=x onerror=1>직\u0000노\u200b\"'`"})
        self.assertEqual(r2["status"], 200, r2)
        self.assertEqual(r2["body"]["customNickname"], "직노")
        # 태그를 지우고 남은 글자가 8자 이상이면 400
        r3 = self._post(token, {"nickname": "<b>일이삼사오육칠팔</b>"})
        self.assertEqual((r3["status"], r3["body"]["error"]), (400, "too_long"))
        # 형식 오류
        for body in ["not json", "[]", "", {"nickname": 123}, {"nickname": ["직노"]}, {}]:
            rr = self._post(token, body)
            self.assertEqual(rr["status"], 400, body)
        # 잘못된 요청은 KV 에 쓰지 않는다
        self.assertEqual(self._post(token, {"nickname": "일이삼사오육칠팔"})["store"], {})

    def test_empty_nickname_resets_to_oauth_fallback(self):
        token, kv_key = self._login()
        saved = self._post(token, {"nickname": "직노"})["store"]
        self.assertEqual(json.loads(saved[kv_key])["customNickname"], "직노")
        # 빈 문자열·공백은 초기화 → 카카오 닉네임(광일이) fallback
        for empty in ["", "   ", "<b></b>"]:
            r = self._post(token, {"nickname": empty}, seed=saved)
            self.assertEqual(r["status"], 200, empty)
            self.assertEqual(r["body"]["customNickname"], "")
            self.assertEqual(r["body"]["nickname"], "광일이")
            self.assertEqual(json.loads(r["store"][kv_key])["customNickname"], "")
            self.assertEqual(json.loads(r["store"][kv_key])["nickname"], "광일이")

    def test_me_reflects_custom_nickname_and_sync_preserves_it(self):
        token, kv_key = self._login()
        cookie = "naejipcut_session=" + token
        # 닉네임 저장 전: 카카오 닉네임 fallback, customNickname 빈 문자열
        me0 = run_auth("handleMe(request, env)", env=FULL_ENV, url=PRIMARY + "/api/auth/me", headers={"cookie": cookie})
        self.assertEqual((me0["body"]["nickname"], me0["body"]["customNickname"]), ("광일이", ""))
        # 저장 후: GET /api/auth/me 가 customNickname·effective nickname 반환
        saved = self._post(token, {"nickname": "직노"}, seed={kv_key: json.dumps({"v": 1, "provider": "kakao", "nickname": "광일이", "condition": {"cash": 30000}, "watchlist": ["16117"]})})
        self.assertEqual(saved["status"], 200)
        stored = json.loads(saved["store"][kv_key])
        # 기존 백업 데이터(condition·watchlist)는 그대로 남는다
        self.assertEqual(stored["condition"], {"cash": 30000})
        self.assertEqual(stored["watchlist"], ["16117"])
        me1 = run_auth("handleMe(request, env)", env=FULL_ENV, url=PRIMARY + "/api/auth/me", headers={"cookie": cookie}, seed=saved["store"])
        self.assertEqual(me1["body"]["loggedIn"], True)
        self.assertEqual(me1["body"]["nickname"], "직노")
        self.assertEqual(me1["body"]["customNickname"], "직노")
        # KV 가 없어도(미바인딩) 세션의 카카오 닉네임으로 안전하게 내려간다
        me2 = run_auth("handleMe(request, env)", env=FULL_ENV, url=PRIMARY + "/api/auth/me", headers={"cookie": cookie}, kv=False)
        self.assertEqual((me2["body"]["nickname"], me2["body"]["customNickname"]), ("광일이", ""))
        # 이어서 /api/me/sync POST → customNickname 을 덮어쓰지 않고 유지
        sync = run_auth(
            "handleSync(request, env)",
            method="POST",
            env=FULL_ENV,
            url=PRIMARY + "/api/me/sync",
            headers={"origin": PRIMARY, "cookie": cookie},
            body=json.dumps({"watchlist": ["16117", "22222"], "condition": {"cash": 40000}}, ensure_ascii=False),
            seed=saved["store"],
        )
        self.assertEqual(sync["status"], 200)
        after_sync = json.loads(sync["store"][kv_key])
        self.assertEqual(after_sync["customNickname"], "직노")
        self.assertEqual(after_sync["watchlist"], ["16117", "22222"])
        self.assertEqual(after_sync["condition"], {"cash": 40000})
        # sync GET 도 effective nickname·customNickname 을 돌려준다
        got = run_auth("handleSync(request, env)", method="GET", env=FULL_ENV, url=PRIMARY + "/api/me/sync", headers={"cookie": cookie}, seed=sync["store"])
        self.assertEqual((got["body"]["nickname"], got["body"]["customNickname"]), ("직노", "직노"))
        # sync 레코드에 customNickname 이 없어도(구 데이터) 문제없다
        legacy = {kv_key: json.dumps({"v": 1, "provider": "kakao", "watchlist": ["1"]})}
        me3 = run_auth("handleMe(request, env)", env=FULL_ENV, url=PRIMARY + "/api/auth/me", headers={"cookie": cookie}, seed=legacy)
        self.assertEqual((me3["body"]["nickname"], me3["body"]["customNickname"]), ("광일이", ""))
        sync2 = run_auth(
            "handleSync(request, env)",
            method="POST",
            env=FULL_ENV,
            url=PRIMARY + "/api/me/sync",
            headers={"origin": PRIMARY, "cookie": cookie},
            body=json.dumps({"watchlist": ["1", "2"]}),
            seed=legacy,
        )
        self.assertEqual(sync2["status"], 200)
        self.assertEqual(json.loads(sync2["store"][kv_key])["customNickname"], "")
        # 회원 탈퇴(연결 해제)는 닉네임이 든 KV 레코드를 통째로 지운다
        gone = run_auth("handleDeleteAccount(request, env)", method="DELETE", env=FULL_ENV, url=PRIMARY + "/api/auth/account", headers={"origin": PRIMARY, "cookie": cookie}, seed=saved["store"])
        self.assertEqual(gone["status"], 200)
        self.assertNotIn(kv_key, gone["store"])

    def test_google_user_can_set_nickname_without_oauth_name(self):
        token, kv_key = self._login("google")
        cookie = "naejipcut_session=" + token
        me0 = run_auth("handleMe(request, env)", env=FULL_ENV, url=PRIMARY + "/api/auth/me", headers={"cookie": cookie})
        self.assertEqual((me0["body"]["nickname"], me0["body"]["customNickname"]), ("", ""))
        r = self._post(token, {"nickname": "직노"})
        self.assertEqual(r["status"], 200)
        self.assertEqual(r["body"]["nickname"], "직노")
        stored = json.loads(r["store"][kv_key])
        self.assertEqual(stored["provider"], "google")
        self.assertEqual(stored["nickname"], "")
        self.assertEqual(stored["customNickname"], "직노")
        me1 = run_auth("handleMe(request, env)", env=FULL_ENV, url=PRIMARY + "/api/auth/me", headers={"cookie": cookie}, seed=r["store"])
        self.assertEqual(me1["body"]["provider"], "google")
        self.assertEqual(me1["body"]["nickname"], "직노")
        self.assertEqual(me1["body"]["customNickname"], "직노")


@unittest.skipIf(quickjs is None, "quickjs 없음")
class SyncAndAccountTest(unittest.TestCase):
    def _login_token(self):
        token, cb, hash_id, _ = do_login("kakao")
        return token, "user:kakao:" + hash_id

    def test_sync_requires_login(self):
        r1 = run_auth("handleSync(request, env)", method="GET", env=FULL_ENV, url=PRIMARY + "/api/me/sync")
        self.assertEqual(r1["status"], 401)
        self.assertEqual(r1["body"], {"ok": False, "error": "unauthorized"})
        r2 = run_auth("handleSync(request, env)", method="POST", env=FULL_ENV, url=PRIMARY + "/api/me/sync", body="{}", headers={"origin": PRIMARY})
        self.assertEqual(r2["status"], 401)
        r3 = run_auth("handleSync(request, env)", method="POST", env=FULL_ENV, url=PRIMARY + "/api/me/sync", body="{}", headers={"origin": PRIMARY, "cookie": "naejipcut_session=garbage"})
        self.assertEqual(r3["status"], 401)
        r4 = run_auth("handleSync(request, env)", method="DELETE", env=FULL_ENV, url=PRIMARY + "/api/me/sync")
        self.assertEqual(r4["status"], 405)

    def test_sync_post_get_roundtrip_and_whitelist(self):
        token, kv_key = self._login_token()
        cookie = "naejipcut_session=" + token
        payload = {
            "condition": {"mode": "LIVE", "reg": "BUSAN", "cash": 30000, "inc": 5000, "houses": 1, "first": 0, "hh300": 1, "sggs": ["해운대구"]},
            "savedSnapshot": {"v": 2, "cond": {"mode": "LIVE", "reg": "BUSAN", "cash": 30000}, "savedAt": "2026-12-26T08:45:00.000Z", "items": {"16117": 28500}, "snap": {"16117": [89000, 50000]}},
            "watchlist": ["16117", "RT_부산진구_양정롯데캐슬프론티엘", "16117", "<bad>id", "  16117  ", "", "x" * 120],
            "imjang": {"16117": {"saved": True, "memo": "주차 확인", "checks": {"05": "좋음"}}},
            "email": "leak@example.com",
            "phone": "+821000000000",
        }
        res = run_auth("handleSync(request, env)", method="POST", env=FULL_ENV, url=PRIMARY + "/api/me/sync", headers={"origin": PRIMARY, "cookie": cookie}, body=json.dumps(payload, ensure_ascii=False))
        self.assertEqual(res["status"], 200, res)
        self.assertTrue(res["body"]["ok"])
        self.assertGreater(res["body"]["bytes"], 0)
        self.assertIn(kv_key, res["store"])
        stored = json.loads(res["store"][kv_key])
        self.assertEqual(stored["v"], 1)
        self.assertEqual(stored["provider"], "kakao")
        self.assertEqual(stored["nickname"], "광일이")
        self.assertEqual(stored["condition"], payload["condition"])
        self.assertEqual(stored["savedSnapshot"], payload["savedSnapshot"])
        self.assertEqual(stored["imjang"], payload["imjang"])
        # 관심 단지: 중복 제거·앞뒤 공백 정리·꺾쇠 제거·80자 제한
        self.assertEqual(stored["watchlist"][:4], ["16117", "RT_부산진구_양정롯데캐슬프론티엘", "badid", "x" * 80])
        self.assertEqual(len(stored["watchlist"]), 4)
        # 화이트리스트 외 필드는 저장하지 않는다
        self.assertNotIn("email", stored)
        self.assertNotIn("phone", stored)
        self.assertNotIn("leak@example.com", res["store"][kv_key])
        self.assertNotIn("+821000000000", res["store"][kv_key])

        got = run_auth("handleSync(request, env)", method="GET", env=FULL_ENV, url=PRIMARY + "/api/me/sync", headers={"cookie": cookie}, seed=res["store"])
        self.assertEqual(got["status"], 200)
        self.assertTrue(got["body"]["ok"])
        self.assertTrue(got["body"]["hasData"])
        self.assertEqual(got["body"]["data"]["condition"], payload["condition"])
        self.assertEqual(got["body"]["data"]["savedSnapshot"], payload["savedSnapshot"])
        self.assertEqual(got["body"]["data"]["watchlist"], stored["watchlist"])
        self.assertEqual(got["body"]["data"]["imjang"], payload["imjang"])
        self.assertEqual(got["body"]["provider"], "kakao")
        self.assertEqual(got["body"]["updatedAt"], stored["updatedAt"])

    def test_sync_get_empty_and_not_bound(self):
        token, kv_key = self._login_token()
        cookie = "naejipcut_session=" + token
        got = run_auth("handleSync(request, env)", method="GET", env=FULL_ENV, url=PRIMARY + "/api/me/sync", headers={"cookie": cookie})
        self.assertEqual(got["body"], {"ok": True, "hasData": False, "data": None, "updatedAt": None})
        no_kv = run_auth("handleSync(request, env)", method="GET", env=FULL_ENV, url=PRIMARY + "/api/me/sync", headers={"cookie": cookie}, kv=False)
        self.assertEqual(no_kv["status"], 503)
        self.assertEqual(no_kv["body"]["error"], "kv_not_bound")
        no_kv2 = run_auth("handleSync(request, env)", method="POST", env=FULL_ENV, url=PRIMARY + "/api/me/sync", headers={"cookie": cookie, "origin": PRIMARY}, body="{\"watchlist\":[]}", kv=False)
        self.assertEqual(no_kv2["status"], 503)
        fail_put = run_auth("handleSync(request, env)", method="POST", env=FULL_ENV, url=PRIMARY + "/api/me/sync", headers={"cookie": cookie, "origin": PRIMARY}, body="{\"watchlist\":[]}", kv_fail=True)
        self.assertEqual(fail_put["status"], 503)
        self.assertEqual(fail_put["body"]["error"], "kv_error")

    def test_sync_validation_errors(self):
        token, kv_key = self._login_token()
        headers = {"origin": PRIMARY, "cookie": "naejipcut_session=" + token}
        url = PRIMARY + "/api/me/sync"

        def post(body):
            return run_auth("handleSync(request, env)", method="POST", env=FULL_ENV, url=url, headers=headers, body=body if isinstance(body, str) else json.dumps(body, ensure_ascii=False))

        self.assertEqual(post("not json")["status"], 400)
        self.assertEqual(post("")["status"], 400)
        self.assertEqual(post("[]")["status"], 400)
        r = post({"condition": "x"})
        self.assertEqual((r["status"], r["body"]["error"]), (400, "bad_condition"))
        r = post({"savedSnapshot": {"cond": {}, "items": "no"}})
        self.assertEqual((r["status"], r["body"]["error"]), (400, "bad_saved_snapshot"))
        r = post({"savedSnapshot": {"items": {}}})
        self.assertEqual((r["status"], r["body"]["error"]), (400, "bad_saved_snapshot"))
        r = post({"watchlist": "16117"})
        self.assertEqual((r["status"], r["body"]["error"]), (400, "bad_watchlist"))
        r = post({"watchlist": [1, 2]})
        self.assertEqual((r["status"], r["body"]["error"]), (400, "bad_watchlist"))
        r = post({"watchlist": [str(i) for i in range(201)]})
        self.assertEqual((r["status"], r["body"]["error"]), (400, "bad_watchlist"))
        r = post({"imjang": ["no"]})
        self.assertEqual((r["status"], r["body"]["error"]), (400, "bad_imjang"))
        # 교차 출처 POST 차단
        bad_origin = run_auth("handleSync(request, env)", method="POST", env=FULL_ENV, url=url, headers={"origin": "https://evil.example.com", "cookie": "naejipcut_session=" + token}, body="{\"watchlist\":[]}")
        self.assertEqual(bad_origin["status"], 403)
        self.assertEqual(bad_origin["body"]["error"], "bad_origin")
        # 64KB 제한: 본문은 64KB 이하지만 저장 레코드가 64KB 를 넘으면 413
        base_big = {"imjang": {"16117": {"memo": ""}}}
        overhead = len(json.dumps(base_big, ensure_ascii=False).encode("utf-8"))
        n_chars = (65536 - overhead - 1) // 3
        big = {"imjang": {"16117": {"memo": "가" * n_chars}}}
        raw_big = json.dumps(big, ensure_ascii=False)
        self.assertLess(len(raw_big.encode("utf-8")), 64 * 1024)  # 본문은 통과, 저장 레코드가 초과
        self.assertGreater(len(raw_big.encode("utf-8")) + 120, 64 * 1024)
        r = post(big)
        self.assertEqual((r["status"], r["body"]["error"]), (413, "too_large"))
        # 본문 자체가 64KB 초과
        r = post("{\"watchlist\":[\"" + "a" * (64 * 1024) + "\"]}")
        self.assertEqual((r["status"], r["body"]["error"]), (413, "too_large"))
        # 실패한 요청은 KV 에 쓰지 않는다
        self.assertEqual(r["store"], {})

    def test_delete_account_removes_kv_and_clears_cookie(self):
        token, kv_key = self._login_token()
        cookie = "naejipcut_session=" + token
        seed = {kv_key: json.dumps({"v": 1, "provider": "kakao", "watchlist": ["16117"]}), "fb:2026-12-27:1_aa": "{}"}
        res = run_auth("handleDeleteAccount(request, env)", method="DELETE", env=FULL_ENV, url=PRIMARY + "/api/auth/account", headers={"origin": PRIMARY, "cookie": cookie}, seed=seed)
        self.assertEqual(res["status"], 200)
        self.assertEqual(res["body"], {"ok": True, "deleted": True})
        self.assertEqual(res["dels"], [kv_key])
        self.assertNotIn(kv_key, res["store"])
        self.assertIn("fb:2026-12-27:1_aa", res["store"])  # 다른 데이터는 건드리지 않는다
        val, line = parse_cookie(res["setCookie"], "naejipcut_session")
        self.assertEqual(val, "")
        self.assertIn("Max-Age=0", line)
        self.assertIn("HttpOnly", line)
        # 세션 없는 탈퇴는 401, 교차 출처는 403, 잘못된 메서드는 405
        r1 = run_auth("handleDeleteAccount(request, env)", method="DELETE", env=FULL_ENV, url=PRIMARY + "/api/auth/account", headers={"origin": PRIMARY}, seed=seed)
        self.assertEqual(r1["status"], 401)
        self.assertIn(kv_key, r1["store"])
        r2 = run_auth("handleDeleteAccount(request, env)", method="DELETE", env=FULL_ENV, url=PRIMARY + "/api/auth/account", headers={"origin": "https://evil.example.com", "cookie": cookie}, seed=seed)
        self.assertEqual(r2["status"], 403)
        self.assertIn(kv_key, r2["store"])
        r3 = run_auth("handleDeleteAccount(request, env)", method="GET", env=FULL_ENV, url=PRIMARY + "/api/auth/account", headers={"cookie": cookie}, seed=seed)
        self.assertEqual(r3["status"], 405)
        r4 = run_auth("handleDeleteAccount(request, env)", method="DELETE", env=FULL_ENV, url=PRIMARY + "/api/auth/account", headers={"origin": PRIMARY, "cookie": cookie}, seed=seed, kv=False)
        self.assertEqual(r4["status"], 503)


# ── 프런트엔드 런타임(quickjs) ───────────────────────────────────────────────
FRONT_HEAD = r'''
var __out = {};
var __fetchCalls = [];
var __toasts = [];
var __storage = {};
var __routes = {};
var __listeners = {};
function setTimeout(fn, ms) { return 0; }
var localStorage = {
  getItem: function (k) { return Object.prototype.hasOwnProperty.call(__storage, k) ? __storage[k] : null; },
  setItem: function (k, v) { __storage[k] = String(v); },
  removeItem: function (k) { delete __storage[k]; }
};
function El(id) {
  this.id = id || ""; this.style = {}; this.attrs = {}; this.textContent = ""; this.innerHTML = "";
  this.hidden = false; this.children = []; this.parentNode = null; this.className = ""; this.handlers = {};
  this.value = "";
  var cls = {};
  this.classList = {
    add: function (c) { cls[c] = true; }, remove: function (c) { cls[c] = false; },
    toggle: function (c, on) { if (on === undefined) on = !cls[c]; cls[c] = !!on; return !!cls[c]; },
    contains: function (c) { return !!cls[c]; }
  };
}
El.prototype.setAttribute = function (k, v) { this.attrs[k] = String(v); };
El.prototype.getAttribute = function (k) { return Object.prototype.hasOwnProperty.call(this.attrs, k) ? this.attrs[k] : null; };
El.prototype.addEventListener = function (ev, fn) { this.handlers[ev] = fn; };
El.prototype.appendChild = function (c) { this.children.push(c); c.parentNode = this; return c; };
El.prototype.removeChild = function (c) { var i = this.children.indexOf(c); if (i !== -1) this.children.splice(i, 1); return c; };
El.prototype.insertBefore = function (c, ref) { this.children.push(c); c.parentNode = this; return c; };
var __els = {};
function __mk(id) { if (!__els[id]) __els[id] = new El(id); return __els[id]; }
// 실제 dist/index.html 처럼 인증 UI 요소는 처음에 모두 hidden 이다(feature flag)
["v2aAuthBox", "v2aAuthBarChanges", "v2aAuthBarWatch", "v2aAuthTop", "v2aAuthTopDot", "v2aAuthModal", "v2aAuthLoggedPane", "v2aAuthKakao", "v2aAuthGoogle", "v2aAuthDeleteConfirm"].forEach(function (id) { __mk(id).hidden = true; });
var document = {
  body: { classList: (function () { var c = {}; return { add: function (x) { c[x] = true; }, remove: function (x) { c[x] = false; }, toggle: function (x, on) { if (on === undefined) on = !c[x]; c[x] = !!on; return !!c[x]; }, contains: function (x) { return !!c[x]; } }; })(), setAttribute: function () {}, getAttribute: function () { return null; } },
  getElementById: function (id) { return __mk(id); },
  querySelectorAll: function () { return []; },
  createElement: function (tag) { return new El(tag); }
};
var __loc = { pathname: "/", search: "", hash: "", href: "https://apt-radar-5gh.pages.dev/" };
var location = __loc;
var window = {
  DATA_DATE: "2026.12.27",
  history: { state: null, replaceState: function (st, t, url) { __out.cleanedUrl = url; }, pushState: function () {}, back: function () {} },
  location: __loc,
  addEventListener: function (ev, fn) { __listeners[ev] = fn; },
  scrollTo: function () {}
};
function URLSearchParams(search) {
  var s = String(search || "").replace(/^\?/, "");
  this._p = [];
  if (s) { var parts = s.split("&"); for (var i = 0; i < parts.length; i++) { var kv = parts[i].split("="); this._p.push([decodeURIComponent(kv[0] || ""), decodeURIComponent(kv.slice(1).join("=") || "")]); } }
}
URLSearchParams.prototype.get = function (k) { for (var i = 0; i < this._p.length; i++) if (this._p[i][0] === k) return this._p[i][1]; return null; };
function fetch(url, opts) {
  var o = opts || {};
  __fetchCalls.push({ url: url, method: o.method || "GET", body: o.body ? JSON.parse(o.body) : null });
  var cfg = __routes[(o.method || "GET") + " " + url] || __routes[url];
  if (!cfg) return Promise.resolve({ ok: false, status: 404, json: function () { return Promise.resolve({}); } });
  return Promise.resolve({ ok: (cfg.status || 200) < 400, status: cfg.status || 200, json: function () { return Promise.resolve(cfg.body || {}); } });
}
function escHtml(s) { return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) { return ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]; }); }
function showAppToast(m) { __toasts.push(m); }
function v2aEsc(s) { return escHtml(s); }
function v2aRender() { __out.renderCalls = (__out.renderCalls || 0) + 1; }
function v2aRenderView(v) { __out.renderedView = v; }
function applyCondToCurrent(c) { __out.appliedCond = c; }
function updateFavBadge() { __out.badge = (__out.badge || 0) + 1; }
var V2A_ON = true, V2A_VIEW = "home";
var __savedCondLoaded = true;
var __cmpCache = { savedRef: {}, rowsRef: {}, key: "x", result: {} };
function __waitFor(cond, max) {
  return new Promise(function (resolve) {
    var k = 0;
    (function tick() {
      var ok = false;
      try { ok = !!cond(); } catch (e) {}
      if (ok || k++ > (max || 400)) { resolve(ok); return; }
      Promise.resolve().then(tick);
    })();
  });
}
'''


def _front_auth_js():
    s = bs.APP_JS_CODE.index("/* ── 선택형 로그인(1단계)")
    e = bs.APP_JS_CODE.index("var initQ = new URLSearchParams(location.search)")
    return bs.APP_JS_CODE[s:e]


def _upd_label_js():
    """실제 dist/app.js 의 v2aUpdLabel() 원문(닉네임 접두사 포함)을 그대로 떼어 와 런타임 테스트에서 함께 평가한다."""
    s = bs.APP_JS_CODE.index("function v2aUpdLabel(")
    e = bs.APP_JS_CODE.index("function v2aEsc(", s)
    return bs.APP_JS_CODE[s:e]


def run_front(body_js, routes=None, search="", storage=None, steps=0):
    if quickjs is None:
        raise unittest.SkipTest("quickjs 패키지가 없어 프런트 런타임 테스트를 건너뜁니다")
    ctx = quickjs.Context()
    ctx.eval(FRONT_HEAD)
    ctx.eval(_upd_label_js())
    ctx.eval(_front_auth_js())
    ctx.eval("__routes = " + json.dumps(routes or {}, ensure_ascii=False) + ";")
    ctx.eval("__storage = " + json.dumps(storage or {}, ensure_ascii=False) + ";")
    ctx.eval("__loc.search = " + json.dumps(search) + ";")
    ctx.eval("var __done = false;")
    ctx.eval("Promise.resolve((function(){" + body_js + "})()).then(function(){ __done = true; }, function(e){ __out.error = String(e && e.stack || e); __done = true; });")
    for _ in range(8000):
        pending = ctx.execute_pending_job()
        if not pending and ctx.eval("__done === true"):
            break
        if not pending and not ctx.eval("__done === true"):
            break
    if ctx.eval("__done !== true"):
        raise AssertionError("프런트 런타임 테스트가 끝나지 않았습니다: " + body_js[:200])
    ctx.eval(r'''
      __out.boxHidden = __mk("v2aAuthBox").hidden;
      __out.barChangesHidden = __mk("v2aAuthBarChanges").hidden;
      __out.barWatchHidden = __mk("v2aAuthBarWatch").hidden;
      __out.topAuthHidden = __mk("v2aAuthTop").hidden;
      __out.topAuthClass = __mk("v2aAuthTop").className;
      __out.topAuthState = __mk("v2aAuthTop").attrs["data-auth"] || "";
      __out.topAuthAria = __mk("v2aAuthTop").attrs["aria-label"] || "";
      __out.topDotHidden = __mk("v2aAuthTopDot").hidden;
      __out.topAuthLabel = __mk("v2aAuthTopLb").textContent;
      __out.topAuthLabelHtml = __mk("v2aAuthTopLb").innerHTML;
      __out.nickInputValue = __mk("v2aAuthNickInput").value;
      __out.nickMsg = __mk("v2aAuthNickMsg").textContent;
      __out.nickMsgClass = __mk("v2aAuthNickMsg").className;
      __out.updTxt = __mk("v2aUpdTxt").textContent;
      __out.authReady = document.body.classList.contains("v2a-auth-ready");
      __out.modalHidden = __mk("v2aAuthModal").hidden;
      __out.loginPaneHidden = __mk("v2aAuthLoginPane").hidden;
      __out.loggedPaneHidden = __mk("v2aAuthLoggedPane").hidden;
      __out.kakaoHidden = __mk("v2aAuthKakao").hidden;
      __out.googleHidden = __mk("v2aAuthGoogle").hidden;
      __out.confirmHidden = __mk("v2aAuthDeleteConfirm").hidden;
      __out.boxHtml = __mk("v2aAuthBox").innerHTML;
      __out.who = __mk("v2aAuthWho").textContent;
      __out.msg = __mk("v2aAuthMsg").textContent;
      __out.auth = { configured: V2A_AUTH.configured, kakao: V2A_AUTH.kakao, google: V2A_AUTH.google, loggedIn: V2A_AUTH.loggedIn, provider: V2A_AUTH.provider, userKey: V2A_AUTH.userKey, nickname: V2A_AUTH.nickname, customNickname: V2A_AUTH.customNickname, busy: V2A_AUTH.busy, modal: V2A_AUTH.modal, confirmDelete: V2A_AUTH.confirmDelete };
      __out.storage = __storage;
      __out.fetchCalls = __fetchCalls;
      __out.toasts = __toasts;
      __out.href = __loc.href;
      __out.cleaned = __out.cleanedUrl || null;
      __out.appliedCond = __out.appliedCond || null;
    ''')
    return json.loads(ctx.eval("JSON.stringify(__out)"))


class FrontAuthRuntimeTest(unittest.TestCase):
    def test_feature_flag_hidden_when_unconfigured(self):
        out = run_front("return v2aAuthInit();", routes={"/api/auth/providers": {"status": 200, "body": {"kakao": False, "google": False, "configured": False}}})
        self.assertEqual(out["auth"]["configured"], False)
        self.assertTrue(out["boxHidden"])
        self.assertTrue(out["barChangesHidden"])
        self.assertTrue(out["barWatchHidden"])
        self.assertTrue(out["topAuthHidden"])
        self.assertTrue(out["topDotHidden"])
        self.assertEqual(out["topAuthState"], "off")
        self.assertFalse(out["authReady"])
        self.assertTrue(out["modalHidden"])
        self.assertEqual(out["boxHtml"], "")
        # providers 가 실패(404·오프라인)해도 숨김 유지
        out2 = run_front("return v2aAuthInit();", routes={})
        self.assertFalse(out2["auth"]["configured"])
        self.assertTrue(out2["boxHidden"])
        self.assertTrue(out2["barChangesHidden"])
        self.assertTrue(out2["barWatchHidden"])
        self.assertTrue(out2["topAuthHidden"])
        self.assertTrue(out2["topDotHidden"])
        self.assertFalse(out2["authReady"])
        # v2aAuthOpen 은 미설정 상태에서 무시
        out3 = run_front("v2aAuthOpen();", routes={"/api/auth/providers": {"status": 200, "body": {"kakao": False, "google": False, "configured": False}}})
        self.assertTrue(out3["modalHidden"])
        self.assertEqual(out3["auth"]["modal"], False)
        self.assertTrue(out3["topAuthHidden"])

    def test_feature_flag_shows_only_configured_providers_and_modal_opens(self):
        routes = {
            "/api/auth/providers": {"status": 200, "body": {"kakao": True, "google": False, "configured": True}},
            "/api/auth/me": {"status": 200, "body": {"loggedIn": False}},
        }
        out = run_front("return v2aAuthInit();", routes=routes)
        self.assertTrue(out["auth"]["configured"])
        self.assertFalse(out["boxHidden"])
        self.assertFalse(out["barChangesHidden"])
        self.assertFalse(out["barWatchHidden"])
        # 첫 화면 상단 계정 아이콘: configured:true 일 때만 노출 · 비로그인은 점 없이 사람 아이콘 + '계정' 라벨
        self.assertFalse(out["topAuthHidden"])
        self.assertEqual(out["topAuthClass"], "v2a-auth-top")
        self.assertEqual(out["topAuthState"], "off")
        self.assertEqual(out["topAuthAria"], "계정 연동 · 카카오·구글 로그인")
        self.assertEqual(out["topAuthLabel"], "계정")
        self.assertEqual(out["updTxt"], "내 조건 기준 · 12/27 08:30 갱신")
        self.assertTrue(out["topDotHidden"])
        self.assertTrue(out["authReady"])
        # 설정 직후 모달은 아직 닫혀 있고(첫 화면 강요 없음), 열린 뒤에 로그인 패널
        self.assertTrue(out["modalHidden"])
        self.assertIn("다른 기기에서도 이어보기 · 백업", out["boxHtml"])
        self.assertIn("같은 이메일이면 카카오·구글을 하나로 연결해요 · 조건·관심 단지만 백업", out["boxHtml"])
        self.assertIn("선택형 로그인으로 백업하기", out["boxHtml"])
        # 설정된 제공자만 노출: 카카오만 true → 구글 버튼 숨김
        out_open = run_front("v2aAuthInit(); return __waitFor(function () { return V2A_AUTH.shown; }).then(function () { v2aAuthOpen(); });", routes=routes)
        self.assertFalse(out_open["modalHidden"])
        self.assertTrue(out_open["auth"]["modal"])
        self.assertFalse(out_open["loginPaneHidden"])
        self.assertTrue(out_open["loggedPaneHidden"])
        self.assertFalse(out_open["kakaoHidden"])
        self.assertTrue(out_open["googleHidden"])
        out_close = run_front("v2aAuthInit(); return __waitFor(function () { return V2A_AUTH.shown; }).then(function () { v2aAuthOpen(); v2aAuthClose(); });", routes=routes)
        self.assertTrue(out_close["modalHidden"])
        self.assertEqual(out_close["auth"]["modal"], False)
        self.assertFalse(out_close["topAuthHidden"])

    def test_top_header_auth_icon_states_and_modal_open(self):
        # 설정 + 비로그인: 상단 아이콘 클릭(v2aAuthOpen)으로 로그인 패널 모달이 열린다 · 점 배지 없음
        routes = {
            "/api/auth/providers": {"status": 200, "body": {"kakao": True, "google": True, "configured": True}},
            "/api/auth/me": {"status": 200, "body": {"loggedIn": False}},
        }
        out = run_front("v2aAuthInit(); return __waitFor(function () { return V2A_AUTH.shown; }).then(function () { __out.modalBeforeTopClick = __mk('v2aAuthModal').hidden; v2aAuthOpen(); });", routes=routes)
        self.assertFalse(out["topAuthHidden"])
        self.assertTrue(out["modalBeforeTopClick"])
        self.assertFalse(out["modalHidden"])
        self.assertFalse(out["loginPaneHidden"])
        self.assertTrue(out["loggedPaneHidden"])
        self.assertTrue(out["topDotHidden"])
        # 카카오 로그인: 노란 점(is-kakao) + aria-label · 클릭하면 연결됨 패널
        routes_k = dict(routes)
        routes_k["/api/auth/me"] = {"status": 200, "body": {"loggedIn": True, "provider": "kakao", "userKey": "kakao:" + "e" * 32, "nickname": ""}}
        routes_k["GET /api/me/sync"] = {"status": 200, "body": {"ok": True, "hasData": False, "data": None}}
        out_k = run_front("v2aAuthInit(); return __waitFor(function () { return V2A_AUTH.loggedIn && V2A_AUTH.busy === false; }).then(function () { v2aAuthOpen(); });", routes=routes_k)
        self.assertFalse(out_k["topAuthHidden"])
        self.assertEqual(out_k["topAuthClass"], "v2a-auth-top is-on is-kakao")
        self.assertEqual(out_k["topAuthState"], "kakao")
        self.assertFalse(out_k["topDotHidden"])
        self.assertEqual(out_k["topAuthAria"], "카카오 연결됨 · 계정 관리")
        self.assertFalse(out_k["modalHidden"])
        self.assertTrue(out_k["loginPaneHidden"])
        self.assertFalse(out_k["loggedPaneHidden"])
        # 구글 로그인: 파란 점(is-google) · 로그아웃하면 점이 사라지고 기본(off)로
        routes_g = dict(routes)
        routes_g["/api/auth/me"] = {"status": 200, "body": {"loggedIn": True, "provider": "google", "userKey": "google:" + "f" * 32, "nickname": ""}}
        routes_g["GET /api/me/sync"] = {"status": 200, "body": {"ok": True, "hasData": False, "data": None}}
        routes_g["POST /api/auth/logout"] = {"status": 200, "body": {"ok": True}}
        out_g = run_front("v2aAuthInit(); return __waitFor(function () { return V2A_AUTH.loggedIn && V2A_AUTH.busy === false; }).then(function () { __out.classBeforeLogout = __mk('v2aAuthTop').className; __out.stateBeforeLogout = __mk('v2aAuthTop').attrs['data-auth']; v2aAuthLogout(); return __waitFor(function () { return !V2A_AUTH.loggedIn && V2A_AUTH.busy === false; }); });", routes=routes_g)
        self.assertEqual(out_g["classBeforeLogout"], "v2a-auth-top is-on is-google")
        self.assertEqual(out_g["stateBeforeLogout"], "google")
        self.assertEqual(out_g["topAuthClass"], "v2a-auth-top")
        self.assertEqual(out_g["topAuthState"], "off")
        self.assertTrue(out_g["topDotHidden"])
        self.assertEqual(out_g["topAuthAria"], "계정 연동 · 카카오·구글 로그인")
        self.assertFalse(out_g["topAuthHidden"])
        self.assertTrue(out_g["authReady"])

    def test_google_button_visible_only_when_google_configured_and_go_navigates(self):
        routes_both = {
            "/api/auth/providers": {"status": 200, "body": {"kakao": True, "google": True, "configured": True}},
            "/api/auth/me": {"status": 200, "body": {"loggedIn": False}},
        }
        out = run_front("v2aAuthInit(); return __waitFor(function () { return V2A_AUTH.shown; }).then(function () { v2aAuthGo('google'); });", routes=routes_both)
        self.assertFalse(out["googleHidden"])
        self.assertEqual(out["href"], "/api/auth/google/start")
        out2 = run_front("v2aAuthInit(); return __waitFor(function () { return V2A_AUTH.shown; }).then(function () { v2aAuthGo('kakao'); });", routes=routes_both)
        self.assertEqual(out2["href"], "/api/auth/kakao/start")
        out4 = run_front("v2aAuthInit(); return __waitFor(function () { return V2A_AUTH.shown; }).then(function () { v2aAuthGo('evil'); });", routes=routes_both)
        self.assertEqual(out4["href"], "https://apt-radar-5gh.pages.dev/")
        # 미설정 제공자(카카오만 설정)로는 구글 이동을 막는다
        kakao_only = {
            "/api/auth/providers": {"status": 200, "body": {"kakao": True, "google": False, "configured": True}},
            "/api/auth/me": {"status": 200, "body": {"loggedIn": False}},
        }
        out3 = run_front("v2aAuthInit(); return __waitFor(function () { return V2A_AUTH.shown; }).then(function () { v2aAuthGo('google'); });", routes=kakao_only)
        self.assertEqual(out3["href"], "https://apt-radar-5gh.pages.dev/")
        self.assertTrue(out3["googleHidden"])
        # ?auth_error= → 실패 토스트 + 주소창 정리
        out5 = run_front("return v2aAuthInit();", routes=routes_both, search="?auth_error=kakao")
        self.assertIn("로그인에 실패했어요. 잠시 후 다시 시도해 주세요", out5["toasts"])
        self.assertEqual(out5["cleaned"], "/")

    def test_logged_in_auto_merge_and_upload_on_login(self):
        server_data = {
            "condition": {"mode": "LIVE", "reg": "BUSAN", "cash": 40000, "inc": 6000},
            "savedSnapshot": {"v": 2, "cond": {"mode": "LIVE", "reg": "BUSAN", "cash": 40000}, "savedAt": "2026-12-26T09:00:00.000Z", "items": {"16117": 28000}},
            "watchlist": ["16117", "22222"],
            "imjang": {"16117": {"saved": True, "memo": "서버메모"}, "33333": {"saved": True}},
        }
        routes = {
            "/api/auth/providers": {"status": 200, "body": {"kakao": True, "google": True, "configured": True}},
            "/api/auth/me": {"status": 200, "body": {"loggedIn": True, "provider": "kakao", "userKey": "kakao:" + "a" * 32, "nickname": "광일"}},
            "GET /api/me/sync": {"status": 200, "body": {"ok": True, "hasData": True, "data": server_data, "updatedAt": "2026-12-26T09:00:00.000Z"}},
            "POST /api/me/sync": {"status": 200, "body": {"ok": True, "savedAt": "2026-12-27T01:00:00.000Z", "bytes": 100}},
        }
        storage = {
            "jikno_saved_condition": json.dumps({"v": 2, "cond": {"mode": "LIVE", "reg": "SEOUL", "cash": 20000}, "savedAt": "2026-12-25T09:00:00.000Z", "items": {"111": 9000}}),
            "jikno_filter_state": json.dumps({"mode": "LIVE", "reg": "SEOUL", "cash": 20000}),
            "jikno_favs": json.dumps(["111", "16117"]),
            "naejipcut_imjang_v1": json.dumps({"111": {"saved": True}, "16117": {"saved": True, "memo": "기기메모"}}),
        }
        out = run_front("return v2aAuthInit();", routes=routes, storage=storage, search="?auth=ok")
        self.assertTrue(out["auth"]["loggedIn"])
        self.assertEqual(out["auth"]["provider"], "kakao")
        self.assertEqual(out["auth"]["userKey"], "kakao:" + "a" * 32)
        self.assertFalse(out["boxHidden"])
        self.assertFalse(out["loggedPaneHidden"])
        self.assertTrue(out["loginPaneHidden"])
        self.assertTrue(out["boxHtml"].index("카카오 연결됨") != -1)
        self.assertEqual(out["who"], "(카카오)")
        self.assertEqual(out["topAuthClass"], "v2a-auth-top is-on is-kakao has-nick")
        self.assertEqual(out["topAuthState"], "kakao")
        self.assertFalse(out["topDotHidden"])
        # 카카오 닉네임 '광일'이 effective nickname → 상단 알약은 '계정' 대신 '광일', 홈 아이브로우도 '광일님 기준'
        self.assertEqual(out["topAuthAria"], "광일 · 카카오 연결됨 · 계정 관리")
        self.assertEqual(out["topAuthLabel"], "광일")
        self.assertEqual(out["updTxt"], "광일님 기준 · 12/27 08:30 갱신")
        # 더 최근인 서버 저장 스냅샷(12-26 > 12-25)과 조건을 채택, 관심 단지·임장은 합집합(기기 우선)
        saved = json.loads(out["storage"]["jikno_saved_condition"])
        self.assertEqual(saved["savedAt"], "2026-12-26T09:00:00.000Z")
        self.assertEqual(json.loads(out["storage"]["jikno_filter_state"])["cash"], 40000)
        self.assertEqual(json.loads(out["storage"]["jikno_favs"]), ["111", "16117", "22222"])
        ij = json.loads(out["storage"]["naejipcut_imjang_v1"])
        self.assertEqual(sorted(ij.keys()), ["111", "16117", "33333"])
        self.assertEqual(ij["16117"]["memo"], "기기메모")
        self.assertEqual(out["appliedCond"]["cash"], 40000)
        self.assertEqual(out["storage"]["naejipcut_auth_synced"], "kakao:" + "a" * 32)
        # 병합 결과를 서버에도 다시 올린다
        post_calls = [c for c in out["fetchCalls"] if c["method"] == "POST" and c["url"] == "/api/me/sync"]
        self.assertEqual(len(post_calls), 1)
        self.assertEqual(post_calls[0]["body"]["savedSnapshot"]["savedAt"], "2026-12-26T09:00:00.000Z")
        self.assertEqual(post_calls[0]["body"]["watchlist"], ["111", "16117", "22222"])
        self.assertIn("다른 기기에서 이어서 불러왔어요", out["toasts"])
        self.assertEqual(out["cleaned"], "/")

    def test_login_without_server_data_uploads_local_condition(self):
        routes = {
            "/api/auth/providers": {"status": 200, "body": {"kakao": True, "google": False, "configured": True}},
            "/api/auth/me": {"status": 200, "body": {"loggedIn": True, "provider": "kakao", "userKey": "kakao:" + "b" * 32, "nickname": ""}},
            "GET /api/me/sync": {"status": 200, "body": {"ok": True, "hasData": False, "data": None, "updatedAt": None}},
            "POST /api/me/sync": {"status": 200, "body": {"ok": True, "savedAt": "2026-12-27T01:00:00.000Z", "bytes": 50}},
        }
        storage = {
            "jikno_saved_condition": json.dumps({"v": 2, "cond": {"mode": "LIVE", "reg": "BUSAN", "cash": 30000}, "savedAt": "2026-12-26T09:00:00.000Z", "items": {"1": 100}}),
            "jikno_favs": json.dumps(["1"]),
        }
        out = run_front("return v2aAuthInit();", routes=routes, storage=storage, search="?auth=ok")
        post_calls = [c for c in out["fetchCalls"] if c["method"] == "POST" and c["url"] == "/api/me/sync"]
        self.assertEqual(len(post_calls), 1)
        body = post_calls[0]["body"]
        self.assertEqual(body["savedSnapshot"]["savedAt"], "2026-12-26T09:00:00.000Z")
        self.assertEqual(body["watchlist"], ["1"])
        self.assertIsNone(body["condition"])
        self.assertIsNone(body["imjang"])
        self.assertIn("이 기기 조건을 백업했어요", out["toasts"])
        self.assertEqual(out["storage"]["naejipcut_auth_synced"], "kakao:" + "b" * 32)
        self.assertEqual(out["topAuthState"], "kakao")
        self.assertFalse(out["topDotHidden"])

    def test_merge_rules_and_manual_pull_prefers_remote(self):
        js = r'''
          var local = { condition: { cash: 10000 }, savedSnapshot: { savedAt: "2026-12-27T00:00:00Z", items: { A: 1 } }, watchlist: ["A", "B"], imjang: { A: { memo: "local" } } };
          var remote = { condition: { cash: 20000 }, savedSnapshot: { savedAt: "2026-12-20T00:00:00Z", items: { B: 2 } }, watchlist: ["B", "C"], imjang: { A: { memo: "remote" }, B: { memo: "remote-only" } } };
          var m1 = v2aAuthMerge(local, remote, false);
          __out.m1 = { saved: m1.savedSnapshot.items, cond: m1.condition, watch: m1.watchlist, ij: m1.imjang };
          var m2 = v2aAuthMerge(local, remote, true);
          __out.m2 = { saved: m2.savedSnapshot.items, cond: m2.condition, watch: m2.watchlist, ij: m2.imjang };
          var m3 = v2aAuthMerge(local, { condition: null, savedSnapshot: null, watchlist: [], imjang: null }, true);
          __out.m3 = { saved: m3.savedSnapshot.items, cond: m3.condition, watch: m3.watchlist };
          var r = { savedSnapshot: { savedAt: "2026-12-28T00:00:00Z", items: { Z: 1 } }, condition: { cash: 50000 }, watchlist: ["A"], imjang: null };
          var m4 = v2aAuthMerge(local, r, false);
          __out.m4 = { saved: m4.savedSnapshot.items, cond: m4.condition, watch: m4.watchlist, ij: m4.imjang };
        '''
        out = run_front(js)
        self.assertEqual(out["m1"]["saved"], {"A": 1})
        self.assertEqual(out["m1"]["cond"], {"cash": 10000})
        self.assertEqual(out["m1"]["watch"], ["A", "B", "C"])
        self.assertEqual(out["m1"]["ij"], {"A": {"memo": "local"}, "B": {"memo": "remote-only"}})
        self.assertEqual(out["m2"]["saved"], {"B": 2})
        self.assertEqual(out["m2"]["cond"], {"cash": 20000})
        self.assertEqual(out["m2"]["watch"], ["A", "B", "C"])
        self.assertEqual(out["m3"]["saved"], {"A": 1})
        self.assertEqual(out["m3"]["cond"], {"cash": 10000})
        self.assertEqual(out["m4"]["saved"], {"Z": 1})
        self.assertEqual(out["m4"]["cond"], {"cash": 50000})
        self.assertEqual(out["m4"]["watch"], ["A", "B"])

    def test_logged_in_ui_actions_backup_pull_logout_delete(self):
        server_data = {
            "condition": {"mode": "LIVE", "reg": "SEOUL", "cash": 70000},
            "savedSnapshot": {"v": 2, "cond": {"mode": "LIVE", "reg": "SEOUL", "cash": 70000}, "savedAt": "2026-12-27T05:00:00.000Z", "items": {"9": 1}},
            "watchlist": ["9"],
            "imjang": None,
        }
        routes = {
            "/api/auth/providers": {"status": 200, "body": {"kakao": True, "google": True, "configured": True}},
            "/api/auth/me": {"status": 200, "body": {"loggedIn": True, "provider": "google", "userKey": "google:" + "c" * 32, "nickname": ""}},
            "GET /api/me/sync": {"status": 200, "body": {"ok": True, "hasData": True, "data": server_data, "updatedAt": "2026-12-27T05:00:00.000Z"}},
            "POST /api/me/sync": {"status": 200, "body": {"ok": True, "savedAt": "2026-12-27T06:00:00.000Z", "bytes": 40}},
            "POST /api/auth/logout": {"status": 200, "body": {"ok": True}},
            "DELETE /api/auth/account": {"status": 200, "body": {"ok": True, "deleted": True}},
        }
        out2 = run_front(r'''
          v2aAuthInit();
          return __waitFor(function () { return V2A_AUTH.loggedIn && V2A_AUTH.busy === false && __fetchCalls.length >= 3; })
            .then(function () {
              __out.loggedBefore = V2A_AUTH.loggedIn;
              __out.whoBefore = __mk("v2aAuthWho").textContent;
              v2aAuthPull();
              return __waitFor(function () { return __mk("v2aAuthMsg").textContent === "서버에서 불러왔어요"; });
            })
            .then(function () {
              __out.afterPullSaved = JSON.parse(localStorage.getItem("jikno_saved_condition") || "null");
              v2aAuthPush("manual", null);
              return __waitFor(function () { return __mk("v2aAuthMsg").textContent === "지금 백업했어요"; });
            })
            .then(function () {
              v2aAuthDeleteAsk();
              __out.confirmAfterAsk = V2A_AUTH.confirmDelete;
              v2aAuthDeleteYes();
              return __waitFor(function () { return !V2A_AUTH.loggedIn && __mk("v2aAuthMsg").textContent.indexOf("연결을 해제") !== -1; });
            });
        ''', routes=routes, storage={"jikno_favs": json.dumps(["9"])}, search="?auth=ok")
        self.assertTrue(out2["loggedBefore"])
        self.assertEqual(out2["whoBefore"], "(구글)")
        self.assertEqual(out2["afterPullSaved"]["cond"]["cash"], 70000)
        self.assertTrue(out2["confirmAfterAsk"])
        calls = [(c["method"], c["url"]) for c in out2["fetchCalls"]]
        self.assertIn(("GET", "/api/me/sync"), calls)
        self.assertIn(("POST", "/api/me/sync"), calls)
        self.assertIn(("DELETE", "/api/auth/account"), calls)
        self.assertFalse(out2["auth"]["loggedIn"])
        self.assertEqual(out2["auth"]["provider"], "")
        self.assertEqual(out2["who"], "(연결)")
        self.assertTrue(out2["loggedPaneHidden"])
        self.assertFalse(out2["loginPaneHidden"])
        self.assertNotIn("naejipcut_auth_synced", out2["storage"])
        self.assertIn("연결을 해제하고 서버 백업을 지웠어요", out2["toasts"])
        self.assertIn("서버에 백업된 데이터를 지우고 연결을 해제했어요", out2["msg"])
        self.assertEqual(out2["topAuthClass"], "v2a-auth-top")
        self.assertEqual(out2["topAuthState"], "off")
        self.assertTrue(out2["topDotHidden"])

    def test_logout_clears_state_keeps_local_data(self):
        routes = {
            "/api/auth/providers": {"status": 200, "body": {"kakao": True, "google": False, "configured": True}},
            "/api/auth/me": {"status": 200, "body": {"loggedIn": True, "provider": "kakao", "userKey": "kakao:" + "d" * 32, "nickname": ""}},
            "GET /api/me/sync": {"status": 200, "body": {"ok": True, "hasData": False, "data": None, "updatedAt": None}},
            "POST /api/auth/logout": {"status": 200, "body": {"ok": True}},
        }
        storage = {"jikno_saved_condition": json.dumps({"v": 2, "cond": {"cash": 1}, "items": {}}), "jikno_favs": json.dumps(["1"])}
        out = run_front(r'''
          v2aAuthInit();
          return __waitFor(function () { return V2A_AUTH.loggedIn && V2A_AUTH.busy === false; })
            .then(function () {
              localStorage.setItem("naejipcut_auth_synced", V2A_AUTH.userKey);
              v2aAuthLogout();
              return __waitFor(function () { return V2A_AUTH.busy === false && !V2A_AUTH.loggedIn && __mk("v2aAuthMsg").textContent.indexOf("로그아웃했어요") !== -1; });
            });
        ''', routes=routes, storage=storage, search="?auth=ok")
        self.assertFalse(out["auth"]["loggedIn"])
        self.assertIn(("POST", "/api/auth/logout"), [(c["method"], c["url"]) for c in out["fetchCalls"]])
        self.assertNotIn("naejipcut_auth_synced", out["storage"])
        self.assertEqual(json.loads(out["storage"]["jikno_favs"]), ["1"])
        self.assertTrue(out["storage"]["jikno_saved_condition"])
        self.assertIn("로그아웃했어요. 이 기기에 저장된 조건은 그대로예요", out["msg"])
        self.assertTrue(out["loginPaneHidden"] is False)
        self.assertTrue(out["loggedPaneHidden"])
        self.assertEqual(out["topAuthClass"], "v2a-auth-top")
        self.assertEqual(out["topAuthState"], "off")
        self.assertTrue(out["topDotHidden"])

    def test_custom_nickname_shown_in_top_pill_and_home_eyebrow(self):
        routes = {
            "/api/auth/providers": {"status": 200, "body": {"kakao": True, "google": True, "configured": True}},
            "/api/auth/me": {"status": 200, "body": {"loggedIn": True, "provider": "google", "userKey": "google:" + "a" * 32, "nickname": "직노", "customNickname": "직노"}},
            "GET /api/me/sync": {"status": 200, "body": {"ok": True, "hasData": False, "data": None, "updatedAt": None}},
        }
        out = run_front("v2aAuthInit(); return __waitFor(function () { return V2A_AUTH.loggedIn && V2A_AUTH.busy === false; });", routes=routes)
        # 로그인 + 닉네임이 있으면 상단 알약이 '계정' 대신 닉네임
        self.assertEqual(out["topAuthLabel"], "직노")
        self.assertEqual(out["topAuthLabelHtml"], "")
        self.assertEqual(out["topAuthClass"], "v2a-auth-top is-on is-google has-nick")
        self.assertEqual(out["topAuthAria"], "직노 · 구글 연결됨 · 계정 관리")
        # 재방문 홈 히어로 아이브로우: '내 조건 기준' → '{닉네임}님 기준'
        self.assertEqual(out["updTxt"], "직노님 기준 · 12/27 08:30 갱신")
        self.assertEqual(out["auth"]["nickname"], "직노")
        self.assertEqual(out["auth"]["customNickname"], "직노")
        # 연결됨 모달 입력칸에는 직접 설정한 닉네임이 채워진다
        self.assertEqual(out["nickInputValue"], "직노")
        self.assertEqual(out["who"], "(구글)")
        # 로그아웃하면 알약은 '계정'으로, 홈 아이브로우도 '내 조건 기준'으로 돌아간다
        routes["POST /api/auth/logout"] = {"status": 200, "body": {"ok": True}}
        out2 = run_front(
            "v2aAuthInit(); return __waitFor(function () { return V2A_AUTH.loggedIn && V2A_AUTH.busy === false; }).then(function () { v2aAuthLogout(); return __waitFor(function () { return !V2A_AUTH.loggedIn && V2A_AUTH.busy === false; }); });",
            routes=routes,
        )
        self.assertEqual(out2["topAuthLabel"], "계정")
        self.assertEqual(out2["topAuthClass"], "v2a-auth-top")
        self.assertEqual(out2["updTxt"], "내 조건 기준 · 12/27 08:30 갱신")
        self.assertEqual(out2["auth"]["customNickname"], "")

    def test_nickname_save_ui_flow_and_feedback(self):
        routes = {
            "/api/auth/providers": {"status": 200, "body": {"kakao": True, "google": True, "configured": True}},
            "/api/auth/me": {"status": 200, "body": {"loggedIn": True, "provider": "google", "userKey": "google:" + "b" * 32, "nickname": "", "customNickname": ""}},
            "GET /api/me/sync": {"status": 200, "body": {"ok": True, "hasData": False, "data": None, "updatedAt": None}},
            "POST /api/auth/nickname": {"status": 200, "body": {"ok": True, "nickname": "직노", "customNickname": "직노", "updatedAt": "2026-12-27T03:00:00.000Z"}},
        }
        out = run_front(r'''
          v2aAuthInit();
          return __waitFor(function () { return V2A_AUTH.loggedIn && V2A_AUTH.busy === false; })
            .then(function () {
              __out.beforeLabel = __mk("v2aAuthTopLb").textContent;
              __out.beforeUpd = __mk("v2aUpdTxt").textContent;
              v2aAuthOpen();
              __out.modalOpen = !__mk("v2aAuthModal").hidden;
              __out.loggedPaneHidden = __mk("v2aAuthLoggedPane").hidden;
              __mk("v2aAuthNickInput").value = "  직노  ";
              v2aAuthNicknameSave();
              return __waitFor(function () { return __mk("v2aAuthNickMsg").textContent === "저장했어요"; });
            })
            .then(function () {
              __out.afterLabel = __mk("v2aAuthTopLb").textContent;
              __out.afterUpd = __mk("v2aUpdTxt").textContent;
              __out.inputAfter = __mk("v2aAuthNickInput").value;
              __out.classAfter = __mk("v2aAuthTop").className;
              __out.savedMsgClass = __mk("v2aAuthNickMsg").className;
              // 8자 이상은 보내지 않고 안내
              __mk("v2aAuthNickInput").value = "일이삼사오육칠팔";
              v2aAuthNicknameSave();
              __out.tooLongMsg = __mk("v2aAuthNickMsg").textContent;
              __out.tooLongClass = __mk("v2aAuthNickMsg").className;
            });
        ''', routes=routes)
        self.assertEqual(out["beforeLabel"], "계정")
        self.assertEqual(out["beforeUpd"], "내 조건 기준 · 12/27 08:30 갱신")
        self.assertTrue(out["modalOpen"])
        self.assertFalse(out["loggedPaneHidden"])
        self.assertEqual(out["afterLabel"], "직노")
        self.assertEqual(out["afterUpd"], "직노님 기준 · 12/27 08:30 갱신")
        self.assertEqual(out["inputAfter"], "직노")
        self.assertEqual(out["classAfter"], "v2a-auth-top is-on is-google has-nick")
        self.assertEqual(out["savedMsgClass"], "v2a-authm-nick-fb")
        self.assertEqual(out["auth"]["nickname"], "직노")
        self.assertEqual(out["auth"]["customNickname"], "직노")
        self.assertEqual(out["tooLongMsg"], "7자까지 쓸 수 있어요")
        self.assertEqual(out["tooLongClass"], "v2a-authm-nick-fb is-err")
        # 저장 요청은 앞뒤 공백을 정리해 한 번만 보낸다(8자 입력은 요청 자체를 보내지 않는다)
        calls = [c for c in out["fetchCalls"] if c["url"] == "/api/auth/nickname"]
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0]["method"], "POST")
        self.assertEqual(calls[0]["body"], {"nickname": "직노"})

    def test_nickname_empty_resets_to_oauth_nickname(self):
        routes = {
            "/api/auth/providers": {"status": 200, "body": {"kakao": True, "google": True, "configured": True}},
            "/api/auth/me": {"status": 200, "body": {"loggedIn": True, "provider": "kakao", "userKey": "kakao:" + "c" * 32, "nickname": "직노", "customNickname": "직노"}},
            "GET /api/me/sync": {"status": 200, "body": {"ok": True, "hasData": False, "data": None, "updatedAt": None}},
            "POST /api/auth/nickname": {"status": 200, "body": {"ok": True, "nickname": "광일이", "customNickname": "", "updatedAt": "2026-12-27T03:00:00.000Z"}},
        }
        out = run_front(r'''
          v2aAuthInit();
          return __waitFor(function () { return V2A_AUTH.loggedIn && V2A_AUTH.busy === false; })
            .then(function () {
              __out.beforeLabel = __mk("v2aAuthTopLb").textContent;
              v2aAuthOpen();
              __mk("v2aAuthNickInput").value = "   ";
              v2aAuthNicknameSave();
              return __waitFor(function () { return __mk("v2aAuthNickMsg").textContent === "기본 닉네임으로 되돌렸어요"; });
            });
        ''', routes=routes)
        self.assertEqual(out["beforeLabel"], "직노")
        # 빈 값 저장 → 카카오 닉네임(광일이) fallback으로 복귀
        self.assertEqual(out["topAuthLabel"], "광일이")
        self.assertEqual(out["updTxt"], "광일이님 기준 · 12/27 08:30 갱신")
        self.assertEqual(out["auth"]["customNickname"], "")
        self.assertEqual(out["auth"]["nickname"], "광일이")
        self.assertEqual(out["nickInputValue"], "")
        self.assertEqual(out["nickMsg"], "기본 닉네임으로 되돌렸어요")
        self.assertEqual(out["nickMsgClass"], "v2a-authm-nick-fb")
        calls = [c for c in out["fetchCalls"] if c["url"] == "/api/auth/nickname"]
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0]["body"], {"nickname": ""})

    def test_nickname_server_failure_keeps_state_and_shows_message(self):
        routes = {
            "/api/auth/providers": {"status": 200, "body": {"kakao": True, "google": True, "configured": True}},
            "/api/auth/me": {"status": 200, "body": {"loggedIn": True, "provider": "google", "userKey": "google:" + "d" * 32, "nickname": "직노", "customNickname": "직노"}},
            "GET /api/me/sync": {"status": 200, "body": {"ok": True, "hasData": False, "data": None, "updatedAt": None}},
            "POST /api/auth/nickname": {"status": 503, "body": {"ok": False, "error": "kv_error"}},
        }
        out = run_front(r'''
          v2aAuthInit();
          return __waitFor(function () { return V2A_AUTH.loggedIn && V2A_AUTH.busy === false; })
            .then(function () {
              v2aAuthOpen();
              __mk("v2aAuthNickInput").value = "새닉네임";
              v2aAuthNicknameSave();
              return __waitFor(function () { return __mk("v2aAuthNickMsg").textContent.indexOf("저장하지 못했어요") !== -1; });
            });
        ''', routes=routes)
        # 실패해도 기존 닉네임·표시는 그대로
        self.assertEqual(out["topAuthLabel"], "직노")
        self.assertEqual(out["auth"]["customNickname"], "직노")
        self.assertEqual(out["nickMsg"], "저장하지 못했어요. 잠시 후 다시 시도해 주세요")
        self.assertEqual(out["nickMsgClass"], "v2a-authm-nick-fb is-err")
        self.assertFalse(out["auth"]["busy"])

    def test_nickname_is_rendered_as_text_not_html(self):
        # 서버가 어떤 문자열을 돌려줘도 상단 알약·홈 아이브로우는 textContent 로만 그린다(XSS 방지)
        evil = '<img src=x onerror=alert(1)>'
        routes = {
            "/api/auth/providers": {"status": 200, "body": {"kakao": True, "google": True, "configured": True}},
            "/api/auth/me": {"status": 200, "body": {"loggedIn": True, "provider": "google", "userKey": "google:" + "e" * 32, "nickname": evil, "customNickname": evil}},
            "GET /api/me/sync": {"status": 200, "body": {"ok": True, "hasData": False, "data": None, "updatedAt": None}},
        }
        out = run_front("v2aAuthInit(); return __waitFor(function () { return V2A_AUTH.loggedIn && V2A_AUTH.busy === false; });", routes=routes)
        self.assertEqual(out["topAuthLabel"], evil)  # textContent 그대로
        self.assertEqual(out["topAuthLabelHtml"], "")  # innerHTML 로 들어가지 않음
        self.assertEqual(out["updTxt"], evil + "님 기준 · 12/27 08:30 갱신")


if __name__ == "__main__":
    unittest.main()
