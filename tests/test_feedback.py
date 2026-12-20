"""건의사항 모달·/api/feedback(KV 저장·텔레그램 알림·관리자 조회) 테스트.

실행: python3 -m unittest discover -s tests -v  (저장소 루트에서)

- functions/api/feedback.js 핸들러는 quickjs(PyPI)로 실행한다.
  quickjs 가 없으면 핸들러 실행 테스트만 건너뛰고, 정적/프런트 검증 테스트는 그대로 돈다.
- 프런트 구문은 esprima 가 있으면 파싱해 검증한다.
"""
import hashlib
import json
import os
import random
import re
import sys
import unittest
from datetime import datetime, timedelta, timezone

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

try:
    import quickjs  # type: ignore
except Exception:  # pragma: no cover - 환경에 따라 없을 수 있음
    quickjs = None

try:
    import esprima  # type: ignore
except Exception:  # pragma: no cover
    esprima = None

KST = timezone(timedelta(hours=9))
FEEDBACK_JS = os.path.join(REPO_ROOT, "functions", "api", "feedback.js")
ADMIN_TOKEN = "admin-secret"


def kst_today():
    return datetime.now(KST).strftime("%Y-%m-%d")


def kst_days_ago(n):
    return (datetime.now(KST) - timedelta(days=n)).strftime("%Y-%m-%d")


def throttle_hash(ip):
    return hashlib.sha256(("radar-fb-rl:" + ip).encode("utf-8")).hexdigest()[:24]


def anon_hash(anon):
    return hashlib.sha256(("radar-fb-anon:" + anon).encode("utf-8")).hexdigest()[:12]


# ── quickjs 하네스: Cloudflare Pages Functions 런타임의 최소 대역 ──
SHIM_JS = r'''
var __doneResult = null;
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
  getRandomValues: function (arr) { for (var i = 0; i < arr.length; i++) arr[i] = host_rand() & 255; return arr; },
  subtle: { digest: function (alg, data) {
    var s = Array.prototype.slice.call(new Uint8Array(data)).join(",");
    return Promise.resolve(__hexToBuf(host_sha256(s)));
  } }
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
      if (decodeURIComponent(kv[0] || "") === k) return decodeURIComponent((kv[1] || "").replace(/\+/g, " "));
    }
    return null;
  } };
}
var __fetchCalls = [];
function fetch(url, opts) {
  __fetchCalls.push({ url: url, opts: opts || {} });
  if (__cfg.fetchFail) return Promise.reject(new Error("network down"));
  return Promise.resolve({ ok: true, status: 200, json: function () { return Promise.resolve({ ok: true }); } });
}
function makeKV(seed, failPut) {
  var store = {};
  var ttls = {};
  var keys = Object.keys(seed || {});
  for (var i = 0; i < keys.length; i++) store[keys[i]] = seed[keys[i]];
  return {
    get: function (k) { return Promise.resolve(Object.prototype.hasOwnProperty.call(store, k) ? store[k] : null); },
    put: function (k, v, opts) {
      if (failPut) return Promise.reject(new Error("kv write failed"));
      store[k] = v; ttls[k] = opts || {}; return Promise.resolve();
    },
    list: function (opts) {
      var prefix = (opts && opts.prefix) || "";
      var names = Object.keys(store).filter(function (k) { return k.indexOf(prefix) === 0; }).sort();
      return Promise.resolve({ keys: names.map(function (n) { return { name: n }; }), list_complete: true, cursor: null });
    },
    _store: store,
    _ttls: ttls
  };
}
function makeRequest(url, headers, raw) {
  var h = {};
  Object.keys(headers || {}).forEach(function (k) { h[k.toLowerCase()] = headers[k]; });
  return {
    url: url,
    headers: { get: function (k) { var v = h[String(k).toLowerCase()]; return v === undefined ? null : v; } },
    text: function () { return Promise.resolve(raw === undefined ? "" : raw); }
  };
}
function __collect(res) {
  var out = {};
  out.status = res && res.status;
  try { out.body = JSON.parse(res._body); } catch (e) { out.body = res && res._body; }
  var kv = __env.RADAR_EVENTS;
  if (kv) { out.store = kv._store; out.ttls = kv._ttls; }
  out.fetchCalls = __fetchCalls.map(function (c) {
    var b = null;
    try { b = c.opts && c.opts.body ? JSON.parse(c.opts.body) : null; } catch (e) {}
    return { url: c.url, body: b };
  });
  return out;
}
'''

DRIVER_JS = r'''
var __cfg = __cfgJson;
var __env = {};
if (__cfg.hasKv !== false) __env.RADAR_EVENTS = makeKV(__seed, !!__cfg.failPut);
if (__cfg.hasTelegram !== false) { __env.TELEGRAM_BOT_TOKEN = "123456:TESTTOKEN"; __env.TELEGRAM_CHAT_ID = "-100123"; }
if (__cfg.hasAdminToken !== false) __env.RADAR_ADMIN_TOKEN = "admin-secret";
var __out = {};
var __p;
if (__cfg.mode === "post") {
  __p = onRequestPost({ request: makeRequest("https://apt-radar-5gh.pages.dev/api/feedback", __headers, __raw), env: __env });
} else if (__cfg.mode === "get") {
  __p = onRequestGet({ request: makeRequest("https://apt-radar-5gh.pages.dev/api/feedback?days=" + __cfg.days + "&limit=" + __cfg.limit, __headers), env: __env });
} else if (__cfg.mode === "spam") {
  __p = (async function () {
    var reqs = [];
    for (var i = 0; i < __cfg.count; i++) {
      var raw = JSON.stringify({ category: "feature", content: "좋은 앱 감사합니다 " + i, context: "조건: 실거주", anon: "anon-1" });
      var res = await onRequestPost({ request: makeRequest("https://apt-radar-5gh.pages.dev/api/feedback", { "cf-connecting-ip": __cfg.ip, "origin": "https://apt-radar-5gh.pages.dev" }, raw), env: __env });
      var o = { status: res.status, body: JSON.parse(res._body) };
      reqs.push(o);
    }
    __out.reqs = reqs;
    return null;
  })();
}
__p.then(function (res) {
  if (res) __out = __collect(res);
  __out.fetchCalls = __fetchCalls.map(function (c) {
    var b = null;
    try { b = c.opts && c.opts.body ? JSON.parse(c.opts.body) : null; } catch (e) {}
    return { url: c.url, body: b };
  });
  if (__env.RADAR_EVENTS) { __out.store = __env.RADAR_EVENTS._store; __out.ttls = __env.RADAR_EVENTS._ttls; }
  __doneResult = JSON.stringify(__out);
}).catch(function (e) {
  __out.error = String((e && e.stack) || e);
  __doneResult = JSON.stringify(__out);
});
'''


def _load_feedback_js():
    with open(FEEDBACK_JS, encoding="utf-8") as f:
        src = f.read()
    return re.sub(r"^\s*export\s+", "", src, flags=re.M)


def run_api(mode="post", raw="", headers=None, seed=None, cfg=None):
    if quickjs is None:
        raise unittest.SkipTest("quickjs 패키지가 없어 JS 핸들러 실행 테스트를 건너뜁니다")
    cfg = dict(cfg or {})
    cfg["mode"] = mode
    cfg.setdefault("days", 14)
    cfg.setdefault("limit", 100)
    ctx = quickjs.Context()
    ctx.add_callable("host_rand", lambda: random.randint(0, 255))
    ctx.add_callable("host_sha256", lambda s: hashlib.sha256(bytes(int(x) for x in s.split(",") if x != "")).hexdigest())
    ctx.eval(SHIM_JS)
    ctx.eval(_load_feedback_js())
    ctx.eval("var __seed = " + json.dumps(seed or {}, ensure_ascii=False) + ";")
    ctx.eval("var __cfgJson = " + json.dumps(cfg, ensure_ascii=False) + ";")
    ctx.eval("var __headers = " + json.dumps(headers or {}, ensure_ascii=False) + ";")
    ctx.eval("var __raw = " + json.dumps(raw, ensure_ascii=False) + ";")
    ctx.eval(DRIVER_JS)
    for _ in range(1000):
        if ctx.eval("__doneResult !== null"):
            break
        if not ctx.execute_pending_job():
            # Promise 체인이 아직 남아 있으면 한 번 더 돌린다
            if ctx.eval("__doneResult !== null"):
                break
            if not ctx.execute_pending_job():
                break
    res = ctx.eval("__doneResult")
    if not res:
        raise AssertionError("feedback.js 핸들러가 끝나지 않았습니다")
    return json.loads(res)


def fb_record(cat, content, context="", anon="", ts=None):
    return json.dumps({"category": cat, "content": content, "context": context, "anon": anon}, ensure_ascii=False)


VALID_HEADERS = {"origin": "https://apt-radar-5gh.pages.dev", "cf-connecting-ip": "1.2.3.4"}


@unittest.skipIf(quickjs is None, "quickjs 없음")
class FeedbackApiTest(unittest.TestCase):
    def test_post_stores_in_kv_and_notifies_telegram(self):
        res = run_api(
            raw=fb_record("feature", "  단지 카드에 최근 거래가 표시되면 좋겠어요  ", "조건: 실거주 · 전국 · 3억 이하", "test-anon-123"),
            headers=VALID_HEADERS,
        )
        self.assertEqual(res["status"], 202)
        self.assertTrue(res["body"]["stored"])
        self.assertTrue(res["body"]["notified"])
        self.assertIn("id", res["body"])
        today = kst_today()
        fb_keys = [k for k in res["store"] if k.startswith("fb:" + today + ":")]
        self.assertEqual(len(fb_keys), 1)
        key = fb_keys[0]
        self.assertRegex(key, r"^fb:\d{4}-\d{2}-\d{2}:\d{13}_[0-9a-f]{4}$")
        rec = json.loads(res["store"][key])
        self.assertEqual(rec["category"], "feature")
        self.assertEqual(rec["categoryLabel"], "기능 건의")
        self.assertEqual(rec["content"], "단지 카드에 최근 거래가 표시되면 좋겠어요")
        self.assertEqual(rec["context"], "조건: 실거주 · 전국 · 3억 이하")
        self.assertEqual(rec["anon"], anon_hash("test-anon-123"))
        self.assertNotIn("test-anon-123", res["store"][key])
        self.assertEqual(res["ttls"][key]["expirationTtl"], 180 * 86400)
        # 도배 방지 키: 60초 쿨다운 + 당일 카운터
        rl_key = "fb_rl:" + throttle_hash("1.2.3.4")
        self.assertIn(rl_key, res["store"])
        self.assertEqual(res["ttls"][rl_key]["expirationTtl"], 60)
        day_key = "fb_cnt:" + today + ":" + throttle_hash("1.2.3.4")
        self.assertEqual(res["store"][day_key], "1")
        # 텔레그램 알림
        self.assertEqual(len(res["fetchCalls"]), 1)
        call = res["fetchCalls"][0]
        self.assertEqual(call["url"], "https://api.telegram.org/bot123456:TESTTOKEN/sendMessage")
        self.assertEqual(call["body"]["chat_id"], "-100123")
        text = call["body"]["text"]
        self.assertIn("기능 건의", text)
        self.assertIn("단지 카드에 최근 거래가 표시되면 좋겠어요", text)
        self.assertIn("조건: 실거주 · 전국 · 3억 이하", text)
        self.assertIn("KST", text)

    def test_post_without_kv_returns_202_and_still_notifies(self):
        res = run_api(raw=fb_record("data", "전세가가 0으로 보여요"), headers=VALID_HEADERS, cfg={"hasKv": False})
        self.assertEqual(res["status"], 202)
        self.assertFalse(res["body"]["stored"])
        self.assertEqual(res["body"]["reason"], "kv_not_bound")
        self.assertTrue(res["body"]["notified"])
        self.assertEqual(len(res["fetchCalls"]), 1)

    def test_post_without_telegram_still_stores(self):
        res = run_api(raw=fb_record("other", "글씨가 조금 작아요"), headers=VALID_HEADERS, cfg={"hasTelegram": False})
        self.assertEqual(res["status"], 202)
        self.assertTrue(res["body"]["stored"])
        self.assertFalse(res["body"]["notified"])
        self.assertEqual(res["fetchCalls"], [])

    def test_telegram_failure_does_not_fail_submission(self):
        res = run_api(raw=fb_record("feature", "텔레그램이 꺼져 있어도 접수돼야 해요"), headers=VALID_HEADERS, cfg={"fetchFail": True})
        self.assertEqual(res["status"], 202)
        self.assertTrue(res["body"]["stored"])
        self.assertFalse(res["body"]["notified"])

    def test_kv_put_failure_still_returns_202(self):
        res = run_api(raw=fb_record("feature", "저장소 쓰기 한도 초과 상황"), headers=VALID_HEADERS, cfg={"failPut": True})
        self.assertEqual(res["status"], 202)
        self.assertFalse(res["body"]["stored"])
        self.assertTrue(res["body"]["notified"])

    def test_bad_origin_rejected(self):
        res = run_api(raw=fb_record("feature", "정상 내용입니다"), headers={"origin": "https://evil.example.com"})
        self.assertEqual(res["status"], 403)
        self.assertEqual(res["body"]["reason"], "bad_origin")

    def test_bad_json_and_oversize_rejected(self):
        res = run_api(raw="{not json", headers=VALID_HEADERS)
        self.assertEqual(res["status"], 400)
        self.assertEqual(res["body"]["reason"], "bad_json")
        res = run_api(raw="[1,2,3]", headers=VALID_HEADERS)
        self.assertEqual(res["status"], 400)
        self.assertEqual(res["body"]["reason"], "bad_json")
        big = json.dumps({"category": "other", "content": "가" * 500, "context": "x" * 9000}, ensure_ascii=False)
        res = run_api(raw=big, headers=VALID_HEADERS)
        self.assertEqual(res["status"], 413)
        self.assertEqual(res["body"]["reason"], "bad_size")

    def test_category_whitelist(self):
        for bad in ["bug", "기능 건의", "", None, "FEATURE"]:
            res = run_api(raw=json.dumps({"category": bad, "content": "카테고리 검사"}, ensure_ascii=False), headers=VALID_HEADERS)
            self.assertEqual(res["status"], 400, msg=str(bad))
            self.assertEqual(res["body"]["reason"], "bad_category")
        for good, label in [("feature", "기능 건의"), ("data", "데이터 오류"), ("other", "기타")]:
            res = run_api(raw=fb_record(good, "카테고리 허용 확인"), headers=dict(VALID_HEADERS, **{"cf-connecting-ip": "9.9.9." + str(len(good))}))
            self.assertEqual(res["status"], 202, msg=good)
            key = [k for k in res["store"] if k.startswith("fb:")][0]
            self.assertEqual(json.loads(res["store"][key])["categoryLabel"], label)

    def test_content_length_bounds(self):
        for bad in ["", " ", "한", "\n\n"]:
            res = run_api(raw=fb_record("other", bad), headers=dict(VALID_HEADERS, **{"cf-connecting-ip": "5.5.5.5"}))
            self.assertEqual(res["status"], 400, msg=repr(bad))
            self.assertEqual(res["body"]["reason"], "bad_content")
        res = run_api(raw=fb_record("other", "가" * 501), headers=dict(VALID_HEADERS, **{"cf-connecting-ip": "5.5.5.6"}))
        self.assertEqual(res["status"], 400)
        self.assertEqual(res["body"]["reason"], "bad_content")
        res = run_api(raw=fb_record("other", "가" * 500), headers=dict(VALID_HEADERS, **{"cf-connecting-ip": "5.5.5.7"}))
        self.assertEqual(res["status"], 202)
        self.assertTrue(res["body"]["stored"])
        res = run_api(raw=fb_record("other", "두자"), headers=dict(VALID_HEADERS, **{"cf-connecting-ip": "5.5.5.8"}))
        self.assertEqual(res["status"], 202)

    def test_xss_and_control_chars_are_cleaned(self):
        raw = json.dumps({
            "category": "data",
            "content": "<script>alert(1)</script>\n\n\n\n\u0007 줄바꿈\u200b테스트 <b>굵게</b>",
            "context": "조건: <img src=x onerror=alert(1)> 실거주\n단지: 테스트",
        }, ensure_ascii=False)
        res = run_api(raw=raw, headers=VALID_HEADERS)
        self.assertEqual(res["status"], 202)
        key = [k for k in res["store"] if k.startswith("fb:")][0]
        rec = json.loads(res["store"][key])
        self.assertNotIn("<", rec["content"])
        self.assertNotIn(">", rec["content"])
        self.assertNotIn("\u0007", rec["content"])
        self.assertNotIn("\u200b", rec["content"])
        self.assertIn("alert(1)", rec["content"])
        self.assertIn("줄바꿈테스트", rec["content"])
        self.assertNotIn("\n\n\n", rec["content"])
        self.assertNotIn("<", rec["context"])
        self.assertIn("단지: 테스트", rec["context"])
        # 텔레그램에도 정리된 평문만 나간다
        self.assertNotIn("<script>", res["fetchCalls"][0]["body"]["text"])

    def test_rate_limit_cooldown_per_ip(self):
        res = run_api(mode="spam", cfg={"count": 3, "ip": "1.2.3.4"})
        self.assertEqual(res["reqs"][0]["status"], 202)
        self.assertTrue(res["reqs"][0]["body"]["stored"])
        self.assertEqual(res["reqs"][1]["status"], 429)
        self.assertEqual(res["reqs"][1]["body"]["reason"], "rate_limited")
        self.assertEqual(res["reqs"][2]["status"], 429)
        fb_keys = [k for k in res["store"] if k.startswith("fb:")]
        self.assertEqual(len(fb_keys), 1)

    def test_daily_limit_and_other_ip_allowed(self):
        today = kst_today()
        seed = {"fb_cnt:" + today + ":" + throttle_hash("7.7.7.7"): "10"}
        res = run_api(raw=fb_record("feature", "하루 열 건을 넘겼습니다"), headers={"origin": "https://apt-radar-5gh.pages.dev", "cf-connecting-ip": "7.7.7.7"}, seed=seed)
        self.assertEqual(res["status"], 429)
        self.assertEqual(res["body"]["reason"], "rate_limited")
        res = run_api(raw=fb_record("feature", "다른 IP는 정상 접수"), headers={"origin": "https://apt-radar-5gh.pages.dev", "cf-connecting-ip": "7.7.7.8"}, seed=seed)
        self.assertEqual(res["status"], 202)
        self.assertTrue(res["body"]["stored"])

    def test_get_requires_admin_token(self):
        for headers in [{}, {"x-radar-admin": "wrong"}, {"x-radar-admin": ""}]:
            res = run_api(mode="get", headers=headers)
            self.assertEqual(res["status"], 401, msg=str(headers))
            self.assertEqual(res["body"]["error"], "unauthorized")
        res = run_api(mode="get", headers={"x-radar-admin": ADMIN_TOKEN}, cfg={"hasAdminToken": False})
        self.assertEqual(res["status"], 401)
        res = run_api(mode="get", headers={"x-radar-admin": "admin-secre"})
        self.assertEqual(res["status"], 401)

    def test_get_lists_newest_first_and_filters_days(self):
        now = int(datetime.now().timestamp() * 1000)
        d0, d1, d20 = kst_today(), kst_days_ago(1), kst_days_ago(20)
        seed = {
            "fb:%s:%013d_aa01" % (d0, now - 5000): json.dumps({"id": "%d_aa01" % (now - 5000), "date": d0, "ts": now - 5000, "category": "feature", "categoryLabel": "기능 건의", "content": "어제보다 최신 1", "context": "", "anon": ""}, ensure_ascii=False),
            "fb:%s:%013d_bb02" % (d0, now - 1000): json.dumps({"id": "%d_bb02" % (now - 1000), "date": d0, "ts": now - 1000, "category": "data", "categoryLabel": "데이터 오류", "content": "가장 최신", "context": "조건: 실거주", "anon": "abc"}, ensure_ascii=False),
            "fb:%s:%013d_cc03" % (d1, now - 86400000): json.dumps({"id": "%d_cc03" % (now - 86400000), "date": d1, "ts": now - 86400000, "category": "other", "categoryLabel": "기타", "content": "어제 건의", "context": "", "anon": ""}, ensure_ascii=False),
            "fb:%s:%013d_dd04" % (d20, now - 20 * 86400000): json.dumps({"id": "%d_dd04" % (now - 20 * 86400000), "date": d20, "ts": now - 20 * 86400000, "category": "other", "categoryLabel": "기타", "content": "20일 전", "context": "", "anon": ""}, ensure_ascii=False),
            "fb_rl:something": "1",
            "fb_cnt:%s:xyz" % d0: "3",
        }
        res = run_api(mode="get", headers={"x-radar-admin": ADMIN_TOKEN}, seed=seed)
        self.assertEqual(res["status"], 200)
        body = res["body"]
        self.assertEqual(body["days"], 14)
        self.assertEqual(body["count"], 3)
        self.assertEqual([it["content"] for it in body["items"]], ["가장 최신", "어제보다 최신 1", "어제 건의"])
        self.assertEqual(body["from"], kst_days_ago(13))
        self.assertEqual(body["to"], d0)
        # days=1 이면 오늘 2건, limit=1 이면 1건
        res = run_api(mode="get", headers={"x-radar-admin": ADMIN_TOKEN}, seed=seed, cfg={"days": 1})
        self.assertEqual([it["content"] for it in res["body"]["items"]], ["가장 최신", "어제보다 최신 1"])
        res = run_api(mode="get", headers={"x-radar-admin": ADMIN_TOKEN}, seed=seed, cfg={"limit": 1})
        self.assertEqual([it["content"] for it in res["body"]["items"]], ["가장 최신"])
        # days 범위는 1~90 으로 잘린다
        res = run_api(mode="get", headers={"x-radar-admin": ADMIN_TOKEN}, seed=seed, cfg={"days": 999})
        self.assertEqual(res["body"]["days"], 90)
        self.assertEqual(res["body"]["count"], 4)

    def test_get_no_kv_returns_503(self):
        res = run_api(mode="get", headers={"x-radar-admin": ADMIN_TOKEN}, cfg={"hasKv": False})
        self.assertEqual(res["status"], 503)
        self.assertEqual(res["body"]["error"], "kv_not_bound")


class FeedbackFrontendTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import build_site as bs
        cls.bs = bs
        with open(os.path.join(REPO_ROOT, "dist", "index.html"), encoding="utf-8") as f:
            cls.html = f.read()
        with open(os.path.join(REPO_ROOT, "dist", "app.js"), encoding="utf-8") as f:
            cls.dist_app = f.read()
        with open(os.path.join(REPO_ROOT, "build_site.py"), encoding="utf-8") as f:
            cls.source = f.read()

    def test_modal_markup_and_fields_in_built_html(self):
        html = self.html
        self.assertIn('id="feedbackBackdrop"', html)
        self.assertIn('id="fbTitle"', html)
        self.assertIn('id="fbContent"', html)
        self.assertIn('maxlength="500"', html)
        self.assertIn('id="fbCount"', html)
        self.assertIn('id="fbContextText"', html)
        self.assertIn('id="fbSubmitBtn"', html)
        self.assertIn('id="fbError"', html)
        self.assertIn('id="tab-FEEDBACK"', html)
        for cat, label in [("feature", "기능 건의"), ("data", "데이터 오류"), ("other", "기타")]:
            self.assertIn('data-fb-cat="%s"' % cat, html)
            self.assertIn(">%s</button>" % label, html)
        self.assertIn("건의하기", html)
        self.assertIn("로그인 없이 바로 보낼 수 있어요", html)
        # 모달 CSS: 3열 카테고리, 딥 네이비 시트, 모바일 360px 보정
        self.assertIn(".fb-cats { display:grid; grid-template-columns:repeat(3,1fr); gap:6px; }", html)
        self.assertIn(".fb-textarea {", html)
        self.assertIn(".fb-submit {", html)
        self.assertIn("@media (max-width:360px)", html)

    def test_modal_markup_lives_in_build_source_too(self):
        # build_site.py 에 있어야 매일 자동 갱신에도 유지된다
        self.assertIn('id="feedbackBackdrop"', self.source)
        self.assertIn('id="tab-FEEDBACK" onclick="openFeedback()"', self.source)
        self.assertIn("function submitFeedback()", self.source)

    def test_app_js_has_modal_logic_and_syntax_is_valid(self):
        app = self.bs.APP_JS_CODE
        for fn in ["function openFeedback()", "function closeFeedback()", "function submitFeedback()",
                   "function setFeedbackCategory(cat)", "function updateFeedbackCount()", "function buildFeedbackContext()"]:
            self.assertIn(fn, app)
        self.assertIn('fetch("/api/feedback"', app)
        self.assertIn("if (fbSending) return;", app)
        self.assertIn('btn.disabled = true; btn.textContent = "보내는 중..."', app)
        self.assertIn("건의가 접수됐어요. 감사합니다", app)
        self.assertIn("showAppToast(", app)
        self.assertIn("건의 내용을 2자 이상 적어 주세요.", app)
        self.assertIn("500자 이내로 줄여 주세요.", app)
        self.assertIn("fbCategory", app)
        self.assertIn("Escape", app)
        # dist/ 에도 같은 번들이 들어가 있어야 한다
        self.assertEqual(self.dist_app, app)
        if esprima is None:
            self.skipTest("esprima 없음: JS 구문 파싱은 건너뜀")
        esprima.parseScript(self.dist_app)

    def test_docs_mention_feedback_and_telegram_env(self):
        with open(os.path.join(REPO_ROOT, "docs", "analytics-events.md"), encoding="utf-8") as f:
            doc = f.read()
        self.assertIn("/api/feedback", doc)
        self.assertIn("TELEGRAM_BOT_TOKEN", doc)
        self.assertIn("TELEGRAM_CHAT_ID", doc)
        self.assertIn("x-radar-admin", doc)


if __name__ == "__main__":
    unittest.main()
