"""관리자 전용 로그인 등록 수 집계 API (`GET /api/auth/stats`) 테스트.

실행: python3 -m unittest tests.test_auth_stats -v  (저장소 루트에서)

- functions/api/auth/stats.js 핸들러는 quickjs(PyPI)로 실행한다(없으면 핸들러 실행 테스트만 건너뜀).
  * 인증: RADAR_ADMIN_TOKEN 미설정 503 · 헤더 없음/불일치 401 · 정상 200 · cache-control: no-store
  * KV 미바인딩 503 · KV list 오류 503
  * 집계: user:* 만 세고 total/kakao/google/other 구분 · 다른 접두사 키 제외
  * KV list 페이지네이션(커서) 완주 · 페이지 상한(10페이지)에서 truncated:true
  * 개인정보 0개: 응답 원문에 hashId·nickname 값·조건 값이 절대 없음 · 허용된 키만 존재
  * 기본 GET 은 kv.get 을 한 번도 부르지 않음(목록만)
  * include=details: 최대 200건까지 읽어 boolean/숫자만 합산 · 200건 상한(capped)
- 정적: docs/auth-login.md 에 엔드포인트가 문서화돼 있고 개인정보 0개 원칙이 적혀 있다.
"""
import hashlib
import json
import os
import random
import re
import sys
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

try:
    import quickjs  # type: ignore
except Exception:  # pragma: no cover
    quickjs = None

STATS_JS = os.path.join(REPO_ROOT, "functions", "api", "auth", "stats.js")
PRIMARY = "https://apt-radar-5gh.pages.dev"
ADMIN_TOKEN = "admin-secret-stats-token"
BASE_URL = PRIMARY + "/api/auth/stats"

BASE_KEYS = {
    "total", "kakao", "google", "other", "linked", "linkedKakao", "linkedGoogle",
    "accounts", "emailIndexed", "truncated", "pages", "generatedAt",
}
DETAIL_KEYS = {
    "limit", "capped", "scanned", "nicknameSet", "customNicknameSet",
    "hasSavedCondition", "hasSavedSnapshot", "watchlistCount", "watchlistUsers", "hasImjang",
}

SHIM_JS = r'''
var __done = null;
function Response(body, init) {
  this._body = (typeof body === "string") ? body : String(body);
  this.status = (init && init.status) || 200;
  this.ok = this.status >= 200 && this.status < 300;
  this.headers = (init && init.headers) || {};
}
Response.prototype.text = function () { return Promise.resolve(String(this._body)); };
Response.prototype.json = function () { return Promise.resolve(JSON.parse(this._body)); };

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
function __hexToBuf(hex) {
  var arr = new Uint8Array(hex.length / 2);
  for (var i = 0; i < arr.length; i++) arr[i] = parseInt(hex.substr(i * 2, 2), 16);
  return arr.buffer;
}
var crypto = {
  subtle: {
    digest: function (alg, data) {
      var s = Array.prototype.slice.call(new Uint8Array(data)).join(",");
      return Promise.resolve(__hexToBuf(host_sha256(s)));
    }
  }
};
function URL(input) {
  var m = String(input).match(/^([a-zA-Z][a-zA-Z0-9+.-]*):\/\/([^\/?#]+)([^?#]*)(\?[^#]*)?/);
  this.protocol = m ? m[1] + ":" : "";
  this.host = m ? m[2] : "";
  this.pathname = m && m[3] ? m[3] : "/";
  var q = (m && m[4]) ? m[4].slice(1) : "";
  this.searchParams = { get: function (k) {
    var parts = q.split("&");
    for (var i = 0; i < parts.length; i++) {
      var kv = parts[i].split("=");
      if (decodeURIComponent(kv[0] || "") === k) return decodeURIComponent((kv.slice(1).join("=") || "").replace(/\+/g, " "));
    }
    return null;
  } };
}
function makeKV(seed, options) {
  options = options || {};
  var store = {};
  var keys = Object.keys(seed || {});
  for (var i = 0; i < keys.length; i++) store[keys[i]] = seed[keys[i]];
  var pageSize = options.pageSize || 1000;
  var failList = !!options.failList;
  var calls = { list: 0, get: 0, put: 0, cursors: [], prefixes: [] };
  return {
    get: function (k) { calls.get++; return Promise.resolve(Object.prototype.hasOwnProperty.call(store, k) ? store[k] : null); },
    put: function (k, v) { calls.put++; store[k] = String(v); return Promise.resolve(); },
    delete: function (k) { delete store[k]; return Promise.resolve(); },
    list: function (opts) {
      calls.list++;
      var prefix = (opts && opts.prefix) || "";
      calls.prefixes.push(prefix);
      var cursor = (opts && opts.cursor) || "";
      var start = cursor ? (parseInt(String(cursor).replace(/^c:/, ""), 10) || 0) : 0;
      calls.cursors.push(start);
      if (failList) return Promise.reject(new Error("kv list failed"));
      var names = Object.keys(store).filter(function (k) { return k.indexOf(prefix) === 0; }).sort();
      var limit = (opts && opts.limit) ? opts.limit : pageSize;
      if (limit > pageSize) limit = pageSize;
      var slice = names.slice(start, start + limit);
      var next = start + slice.length;
      var complete = next >= names.length;
      return Promise.resolve({
        keys: slice.map(function (n) { return { name: n }; }),
        list_complete: complete,
        cursor: complete ? undefined : "c:" + next
      });
    },
    _calls: calls,
    _store: store
  };
}
'''

DRIVER_JS = r'''
var __env = {};
if (__cfg.hasAdminToken !== false) __env.RADAR_ADMIN_TOKEN = __cfg.token;
if (__cfg.hasKv !== false) __env.RADAR_EVENTS = makeKV(__seed, __cfg.kvOpts || {});
var __h = {};
Object.keys(__headers || {}).forEach(function (k) { __h[k.toLowerCase()] = __headers[k]; });
var __request = {
  method: "GET",
  url: __cfg.url,
  headers: { get: function (k) { var v = __h[String(k).toLowerCase()]; return v === undefined ? null : v; } }
};
var __p = onRequestGet({ request: __request, env: __env });
__p.then(function (res) {
  var out = { status: res.status, headers: res.headers, raw: res._body };
  try { out.body = JSON.parse(res._body); } catch (e) { out.body = res._body; }
  if (__env.RADAR_EVENTS) { out.calls = __env.RADAR_EVENTS._calls; }
  __done = JSON.stringify(out);
}).catch(function (e) {
  __done = JSON.stringify({ error: String((e && e.stack) || e) });
});
'''


def _load_stats_js():
    with open(STATS_JS, encoding="utf-8") as f:
        return re.sub(r"^\s*export\s+", "", f.read(), flags=re.M)


def run_stats(headers=None, seed=None, cfg=None):
    if quickjs is None:
        raise unittest.SkipTest("quickjs 패키지가 없어 JS 핸들러 실행 테스트를 건너뜁니다")
    cfg = dict(cfg or {})
    cfg.setdefault("url", BASE_URL)
    cfg.setdefault("token", ADMIN_TOKEN)
    cfg.setdefault("hasAdminToken", True)
    cfg.setdefault("hasKv", True)
    ctx = quickjs.Context()
    ctx.add_callable("host_sha256", lambda s: hashlib.sha256(bytes(int(x) for x in s.split(",") if x != "")).hexdigest())
    ctx.eval(SHIM_JS)
    ctx.eval(_load_stats_js())
    ctx.eval("var __seed = " + json.dumps(seed or {}, ensure_ascii=False) + ";")
    ctx.eval("var __cfg = " + json.dumps(cfg, ensure_ascii=False) + ";")
    ctx.eval("var __headers = " + json.dumps(headers or {}, ensure_ascii=False) + ";")
    ctx.eval(DRIVER_JS)
    for _ in range(2000):
        if ctx.eval("__done !== null"):
            break
        if not ctx.execute_pending_job():
            if ctx.eval("__done !== null"):
                break
            break
    res = ctx.eval("__done")
    if not res:
        raise AssertionError("stats.js 핸들러가 끝나지 않았습니다")
    return json.loads(res)


def hx(n):
    return ("%032x" % n)


def rec(**kw):
    base = {
        "v": 1, "provider": "kakao", "nickname": "", "customNickname": "", "updatedAt": "2026-12-27T00:00:00.000Z",
        "condition": None, "savedSnapshot": None, "watchlist": [], "imjang": None,
    }
    base.update(kw)
    return json.dumps(base, ensure_ascii=False)


def seed_basic():
    return {
        "user:kakao:" + hx(1): rec(provider="kakao", nickname="카카오닉A"),
        "user:kakao:" + hx(2): rec(provider="kakao", nickname="카카오닉B"),
        "user:kakao:" + hx(3): rec(provider="kakao", nickname="카카오닉C"),
        "user:google:" + hx(4): rec(provider="google", nickname="구글닉A"),
        "user:google:" + hx(5): rec(provider="google", nickname="구글닉B"),
        "user:naver:" + hx(6): rec(provider="naver"),
        # user: 가 아닌 키들은 집계에서 빠져야 한다
        "cnt:2026-12-27:visit": "10",
        "ucnt:2026-12-27:visit": "5",
        "fb:2026-12-27:123_ab": "{}",
        "fb_rl:" + hx(7): "1",
    }


VALID_HEADERS = {"x-radar-admin": ADMIN_TOKEN}


@unittest.skipIf(quickjs is None, "quickjs 없음")
class AuthStatsAuthTest(unittest.TestCase):
    def test_missing_admin_token_config_returns_503(self):
        res = run_stats(headers=VALID_HEADERS, seed=seed_basic(), cfg={"hasAdminToken": False})
        self.assertEqual(res["status"], 503)
        self.assertEqual(res["body"], {"error": "admin_not_configured"})
        self.assertEqual(res["calls"]["list"], 0)
        self.assertEqual(res["calls"]["get"], 0)

    def test_missing_or_wrong_header_returns_401(self):
        for headers in [
            {},
            {"x-radar-admin": ""},
            {"x-radar-admin": "wrong"},
            {"x-radar-admin": ADMIN_TOKEN + "x"},
            {"x-radar-admin": ADMIN_TOKEN[:-1]},
            {"authorization": "Bearer " + ADMIN_TOKEN},
        ]:
            res = run_stats(headers=headers, seed=seed_basic())
            self.assertEqual(res["status"], 401, msg=str(headers))
            self.assertEqual(res["body"], {"error": "unauthorized"})
            self.assertEqual(res["calls"]["list"], 0, msg="인증 실패 시 KV 를 읽지 않는다")
            self.assertEqual(res["calls"]["get"], 0)

    def test_success_sets_no_store_cache_header(self):
        res = run_stats(headers=VALID_HEADERS, seed=seed_basic())
        self.assertEqual(res["status"], 200)
        self.assertEqual(res["headers"].get("cache-control"), "no-store")
        self.assertIn("application/json", res["headers"].get("content-type"))

    def test_kv_not_bound_returns_503(self):
        res = run_stats(headers=VALID_HEADERS, seed=seed_basic(), cfg={"hasKv": False})
        self.assertEqual(res["status"], 503)
        self.assertEqual(res["body"], {"error": "kv_not_bound"})

    def test_kv_list_error_returns_503(self):
        res = run_stats(headers=VALID_HEADERS, seed=seed_basic(), cfg={"kvOpts": {"failList": True}})
        self.assertEqual(res["status"], 503)
        self.assertEqual(res["body"], {"error": "kv_error"})


@unittest.skipIf(quickjs is None, "quickjs 없음")
class AuthStatsAggregateTest(unittest.TestCase):
    def test_counts_provider_keys_and_ignores_other_prefixes(self):
        res = run_stats(headers=VALID_HEADERS, seed=seed_basic())
        self.assertEqual(res["status"], 200)
        body = res["body"]
        self.assertEqual(body["total"], 6)
        self.assertEqual(body["kakao"], 3)
        self.assertEqual(body["google"], 2)
        self.assertEqual(body["other"], 1)
        self.assertEqual(body["truncated"], False)
        self.assertEqual(body["pages"], 3)
        self.assertEqual(set(body.keys()), BASE_KEYS)
        self.assertEqual(body["linked"], 0)
        self.assertEqual(body["linkedKakao"], 0)
        self.assertEqual(body["linkedGoogle"], 0)
        self.assertEqual(body["accounts"], {"kakao": 3, "google": 2, "other": 1})
        self.assertEqual(body["emailIndexed"], 0)
        # 목록은 user: + 계정 통합 키 접두사(auth:link:, auth:email:)만 본다
        self.assertEqual(res["calls"]["prefixes"], ["user:", "auth:link:", "auth:email:"])
        self.assertEqual(body["pages"], 3)

    def test_counts_linked_accounts_and_email_index(self):
        kh = hx(70)
        gh = hx(71)
        eh = "ab" * 32
        seed = {
            "user:kakao:" + kh: rec(provider="kakao", nickname="카카오닉"),
            "auth:link:google:" + gh: json.dumps({"v": 1, "userId": "kakao:" + kh, "linkedAt": "2026-12-28T00:00:00.000Z"}),
            "auth:email:" + eh: json.dumps({"v": 1, "userId": "kakao:" + kh, "linkedProviders": ["kakao", "google"], "accounts": {"kakao": kh, "google": gh}}),
        }
        res = run_stats(headers=VALID_HEADERS, seed=seed)
        self.assertEqual(res["status"], 200)
        body = res["body"]
        # 통합된 1명: canonical 레코드는 user:kakao 하나, 제공자 계정은 kakao 1 + google 1
        self.assertEqual(body["total"], 1)
        self.assertEqual(body["kakao"], 1)
        self.assertEqual(body["google"], 0)
        self.assertEqual(body["linked"], 1)
        self.assertEqual(body["linkedKakao"], 0)
        self.assertEqual(body["linkedGoogle"], 1)
        self.assertEqual(body["accounts"], {"kakao": 1, "google": 1, "other": 0})
        self.assertEqual(body["emailIndexed"], 1)
        self.assertEqual(res["calls"]["get"], 0)
        # 응답 어디에도 hashId·이메일 해시가 없다
        for needle in [kh, gh, eh]:
            self.assertNotIn(needle, res["raw"])

    def test_default_call_uses_list_only_no_value_get(self):
        res = run_stats(headers=VALID_HEADERS, seed=seed_basic())
        self.assertEqual(res["calls"]["get"], 0)
        self.assertEqual(res["calls"]["put"], 0)
        self.assertEqual(res["calls"]["list"], 3)  # user: + auth:link: + auth:email:

    def test_empty_kv_returns_zero_counts(self):
        res = run_stats(headers=VALID_HEADERS, seed={})
        self.assertEqual(res["status"], 200)
        self.assertEqual(res["body"]["total"], 0)
        self.assertEqual(res["body"]["kakao"], 0)
        self.assertEqual(res["body"]["google"], 0)
        self.assertEqual(res["body"]["other"], 0)
        self.assertEqual(res["body"]["linked"], 0)
        self.assertEqual(res["body"]["emailIndexed"], 0)
        self.assertEqual(res["body"]["accounts"], {"kakao": 0, "google": 0, "other": 0})
        self.assertFalse(res["body"]["truncated"])

    def test_list_pagination_follows_cursor_to_the_end(self):
        seed = {}
        for i in range(1, 8):
            provider = "kakao" if i % 2 else "google"
            seed["user:%s:%s" % (provider, hx(100 + i))] = rec(provider=provider, nickname="닉%d" % i)
        res = run_stats(headers=VALID_HEADERS, seed=seed, cfg={"kvOpts": {"pageSize": 3}})
        self.assertEqual(res["status"], 200)
        body = res["body"]
        self.assertEqual(body["total"], 7)
        self.assertEqual(body["kakao"], 4)
        self.assertEqual(body["google"], 3)
        self.assertEqual(body["other"], 0)
        self.assertEqual(body["truncated"], False)
        self.assertEqual(body["pages"], 5)  # user: 3페이지 + auth:link: 1 + auth:email: 1
        self.assertEqual(res["calls"]["list"], 5)
        self.assertEqual(res["calls"]["cursors"], [0, 3, 6, 0, 0])
        self.assertEqual(res["calls"]["get"], 0)

    def test_page_cap_sets_truncated_true(self):
        seed = {}
        for i in range(1, 34):  # 33 keys, 페이지당 3건 → 11페이지 필요
            seed["user:kakao:" + hx(1000 + i)] = rec(nickname="닉%d" % i)
        res = run_stats(headers=VALID_HEADERS, seed=seed, cfg={"kvOpts": {"pageSize": 3}})
        self.assertEqual(res["status"], 200)
        body = res["body"]
        self.assertEqual(res["calls"]["list"], 12)  # user: 상한 10페이지 + auth:link: 1 + auth:email: 1
        self.assertEqual(body["pages"], 12)
        self.assertEqual(body["total"], 30)
        self.assertEqual(body["kakao"], 30)
        self.assertTrue(body["truncated"])

    def test_exactly_full_last_page_is_not_truncated(self):
        seed = {}
        for i in range(1, 31):  # 30 keys = 10페이지 * 3건, 딱 맞게 끝남
            seed["user:google:" + hx(2000 + i)] = rec(provider="google")
        res = run_stats(headers=VALID_HEADERS, seed=seed, cfg={"kvOpts": {"pageSize": 3}})
        self.assertEqual(res["status"], 200)
        self.assertEqual(res["calls"]["list"], 12)  # user: 10페이지(딱 맞음) + auth:link: 1 + auth:email: 1
        self.assertEqual(res["body"]["total"], 30)
        self.assertFalse(res["body"]["truncated"])

    def test_non_user_other_key_counts_as_other(self):
        seed = {
            "user:apple:" + hx(9): rec(provider="apple"),
            "user:naver:" + hx(8): rec(provider="naver"),
            "user:kakao:" + hx(7): rec(provider="kakao"),
        }
        res = run_stats(headers=VALID_HEADERS, seed=seed)
        self.assertEqual(res["body"]["total"], 3)
        self.assertEqual(res["body"]["kakao"], 1)
        self.assertEqual(res["body"]["google"], 0)
        self.assertEqual(res["body"]["other"], 2)


@unittest.skipIf(quickjs is None, "quickjs 없음")
class AuthStatsPrivacyTest(unittest.TestCase):
    def test_response_never_contains_identifiers_or_values(self):
        seed = {
            "user:kakao:" + hx(0xABCDEF1234567890ABCDEF1234567890): rec(
                provider="kakao", nickname="비밀닉네임광일", customNickname="광일커스텀",
                condition={"cash": 987654321, "region": "비밀지역"}, watchlist=["비밀단지"],
            ),
            "user:google:" + hx(0x11112222333344445555666677778888): rec(
                provider="google", nickname="구글비밀닉", condition={"inc": 12345678},
            ),
            "auth:email:" + ("cd" * 32): json.dumps({"v": 1, "userId": "kakao:" + hx(0xABCDEF1234567890ABCDEF1234567890)}),
            "auth:link:google:" + hx(0x11112222333344445555666677778888): json.dumps({"v": 1, "userId": "kakao:" + hx(0xABCDEF1234567890ABCDEF1234567890)}),
        }
        res = run_stats(headers=VALID_HEADERS, seed=seed)
        raw = res["raw"]
        for needle in [
            hx(0xABCDEF1234567890ABCDEF1234567890), hx(0x11112222333344445555666677778888),
            "ABCDEF1234567890", "1111222233334444", "cd" * 32,
            "비밀닉네임광일", "광일커스텀", "구글비밀닉", "비밀지역", "비밀단지",
            "987654321", "12345678",
        ]:
            self.assertNotIn(needle, raw)
        self.assertNotIn("user:", raw)
        self.assertEqual(set(res["body"].keys()), BASE_KEYS)

    def test_details_response_is_numbers_and_booleans_only(self):
        seed = {
            "user:kakao:" + hx(11): rec(
                provider="kakao", nickname="비밀닉1", customNickname="비밀커스텀",
                condition={"cash": 987654321}, watchlist=["비밀단지1", "비밀단지2"],
            ),
            "user:google:" + hx(12): rec(
                provider="google", savedSnapshot={"cond": {"x": 1}, "items": {}}, imjang={"note": "비밀메모"},
            ),
        }
        res = run_stats(headers=VALID_HEADERS, seed=seed, cfg={"url": BASE_URL + "?include=details"})
        self.assertEqual(res["status"], 200)
        raw = res["raw"]
        for needle in [hx(11), hx(12), "비밀닉1", "비밀커스텀", "비밀단지1", "비밀메모", "987654321"]:
            self.assertNotIn(needle, raw)
        self.assertEqual(set(res["body"].keys()), BASE_KEYS | {"details"})
        self.assertEqual(set(res["body"]["details"].keys()), DETAIL_KEYS)
        for k, v in res["body"]["details"].items():
            self.assertIn(type(v), (int, bool), msg="details.%s 는 숫자/불리언만" % k)


@unittest.skipIf(quickjs is None, "quickjs 없음")
class AuthStatsDetailsTest(unittest.TestCase):
    def test_include_details_sums_flags_without_leaking(self):
        seed = {
            "user:kakao:" + hx(21): rec(
                provider="kakao", nickname="카카오닉", customNickname="광일",
                condition={"cash": 300000000}, watchlist=["a", "b"], imjang=None,
            ),
            "user:google:" + hx(22): rec(
                provider="google", nickname="", customNickname="",
                savedSnapshot={"cond": {}, "items": {}}, watchlist=[], imjang={"x": 1},
            ),
            "user:kakao:" + hx(23): rec(provider="kakao", nickname="닉2", condition={"cash": 1}, watchlist=["c"]),
            "user:kakao:" + hx(24): "not-json-at-all",
            "user:google:" + hx(25): "[1,2,3]",
        }
        res = run_stats(headers=VALID_HEADERS, seed=seed, cfg={"url": BASE_URL + "?include=details"})
        self.assertEqual(res["status"], 200)
        body = res["body"]
        self.assertEqual(body["total"], 5)
        self.assertEqual(body["kakao"], 3)
        self.assertEqual(body["google"], 2)
        d = body["details"]
        self.assertEqual(d["limit"], 200)
        self.assertFalse(d["capped"])
        self.assertEqual(d["scanned"], 5)
        self.assertEqual(d["nicknameSet"], 2)       # 21, 23 (22는 빈 값)
        self.assertEqual(d["customNicknameSet"], 1)  # 21만
        self.assertEqual(d["hasSavedCondition"], 2)  # 21, 23
        self.assertEqual(d["hasSavedSnapshot"], 1)   # 22
        self.assertEqual(d["watchlistCount"], 3)     # 2 + 0 + 1
        self.assertEqual(d["watchlistUsers"], 2)     # 21, 23
        self.assertEqual(d["hasImjang"], 1)          # 22
        self.assertNotIn("details", run_stats(headers=VALID_HEADERS, seed=seed)["body"])

    def test_empty_imjang_object_is_not_counted(self):
        seed = {
            "user:kakao:" + hx(41): rec(provider="kakao", imjang={}),
            "user:kakao:" + hx(42): rec(provider="kakao", imjang=[]),
            "user:kakao:" + hx(43): rec(provider="kakao", imjang=None),
            "user:google:" + hx(44): rec(provider="google", imjang={"note": "재방문", "checked": [1]}),
        }
        res = run_stats(headers=VALID_HEADERS, seed=seed, cfg={"url": BASE_URL + "?include=details"})
        self.assertEqual(res["status"], 200)
        d = res["body"]["details"]
        self.assertEqual(d["scanned"], 4)
        self.assertEqual(d["hasImjang"], 1)  # 44만 실제 기록 있음 — 빈 {}\/[]/null 은 제외

    def test_empty_condition_and_snapshot_are_not_counted(self):
        seed = {
            "user:kakao:" + hx(45): rec(provider="kakao", condition={}, savedSnapshot={}),
            "user:kakao:" + hx(46): rec(provider="kakao", condition="  ", savedSnapshot=""),
            "user:google:" + hx(47): rec(provider="google", condition=[], savedSnapshot=[]),
            "user:google:" + hx(48): rec(
                provider="google", condition={"cash": 300000000}, savedSnapshot={"cond": {}, "items": {}},
            ),
        }
        res = run_stats(headers=VALID_HEADERS, seed=seed, cfg={"url": BASE_URL + "?include=details"})
        self.assertEqual(res["status"], 200)
        d = res["body"]["details"]
        self.assertEqual(d["scanned"], 4)
        self.assertEqual(d["hasSavedCondition"], 1)  # 48만
        self.assertEqual(d["hasSavedSnapshot"], 1)   # 48만

    def test_details_stops_reading_at_200_records(self):
        seed = {}
        for i in range(1, 206):
            seed["user:kakao:" + hx(3000 + i)] = rec(nickname="닉%d" % i)
        res = run_stats(headers=VALID_HEADERS, seed=seed, cfg={"url": BASE_URL + "?include=details"})
        self.assertEqual(res["status"], 200)
        body = res["body"]
        self.assertEqual(body["total"], 205)
        self.assertEqual(res["calls"]["get"], 200)
        d = body["details"]
        self.assertEqual(d["scanned"], 200)
        self.assertEqual(d["nicknameSet"], 200)
        self.assertTrue(d["capped"])

    def test_details_query_value_must_be_exact(self):
        seed = {"user:kakao:" + hx(31): rec(nickname="닉")}
        for q in ["include=detail", "include=DETAILS", "include=", "include=detailsx"]:
            res = run_stats(headers=VALID_HEADERS, seed=seed, cfg={"url": BASE_URL + "?" + q})
            self.assertNotIn("details", res["body"], msg=q)
            self.assertEqual(res["calls"]["get"], 0, msg=q)

    def test_details_truncated_list_marks_capped(self):
        seed = {}
        for i in range(1, 34):
            seed["user:kakao:" + hx(4000 + i)] = rec(nickname="닉%d" % i)
        res = run_stats(
            headers=VALID_HEADERS, seed=seed,
            cfg={"url": BASE_URL + "?include=details", "kvOpts": {"pageSize": 3}},
        )
        body = res["body"]
        self.assertTrue(body["truncated"])
        self.assertEqual(body["total"], 30)
        self.assertEqual(res["calls"]["get"], 30)
        self.assertEqual(body["details"]["scanned"], 30)
        self.assertFalse(body["details"]["capped"])


class AuthStatsStaticTest(unittest.TestCase):
    def test_route_exports_only_on_request_get(self):
        with open(STATS_JS, encoding="utf-8") as f:
            src = f.read()
        self.assertRegex(src, r"export\s+async\s+function\s+onRequestGet\b")
        self.assertNotRegex(src, r"export\s+(async\s+)?function\s+onRequest(Post|Put|Delete|Patch)\b")
        self.assertIn("cache-control", src)
        self.assertIn("no-store", src)
        self.assertIn("RADAR_ADMIN_TOKEN", src)
        self.assertIn('"x-radar-admin"', src)  # 큰따옴표든 소문자든 헤더 이름이 그대로 있어야 한다
        self.assertIn('listPrefix(kv, "user:"', src)
        self.assertIn('"auth:link:"', src)
        self.assertIn('"auth:email:"', src)
        self.assertNotIn("console.log", src)

    def test_docs_describe_stats_endpoint_and_privacy_rule(self):
        with open(os.path.join(REPO_ROOT, "docs", "auth-login.md"), encoding="utf-8") as f:
            doc = f.read()
        self.assertIn("/api/auth/stats", doc)
        self.assertIn("x-radar-admin", doc)
        self.assertIn("개인정보 0개", doc)


if __name__ == "__main__":
    unittest.main()
