"""2027-01-02 내집컷 전환 누수 2차 — 결과 순간 공유 CTA + 맥락형 CPA 검증.

배경: PR #80 이후에도 share_click 0명 · cpa_click 1명(본인 테스트)이었다.
- V2-A 개편 뒤 공유 UI가 '성적표 카드' 화면에만 있어, 입력 완료 직후 홈 대시보드와
  [버틸 수 있는 집] 결과 화면에는 공유 버튼이 없었다.
- 조건 링크(`buildConditionLinkForCond`)와 내집 순위 링크(`v2aRankShareUrl`)에 utm_source=share 가 없어
  공유 유입이 direct 로 잡혔다. 공유 문구에도 브랜드 한 줄이 없었다.
- CPA 배너는 단지 상세 시트 맨 아래와 내집 분석(2명)에만 있어, 결과를 본 93명은 한 번도 보지 못했다.

검증:
- 홈 재방문 대시보드 #v2aHomeShareBtn(home_verdict) · 버틸 수 있는 집 #v2aSvShareBtn(survive_verdict) ·
  내집 분석 #mhShareRankBtn(myhome_rank) 공유 CTA 와 문구(실계산값 + 브랜드 한 줄 + utm_source=share)
- 공유 링크 utm: 조건 링크 condition_link · 내집 순위 rank_card · 성적표 max_card
- 맥락형 CPA: 버틸 수 있는 집 요약 아래 survive_below · 청약 상세 아래 apply_below ·
  내집 분석 갈아타기 아래 myhome_tradeup_below — 링크·문구·공정위 표시는 원본 배너 그대로
- event.js 가 share_click / cpa_click 새 slot 을 202 로 저장
- Playwright 390x844 실브라우저: 버튼 노출 · 클릭 시 share_click/cpa_click 전송 · 가로 넘침 0

실행: python3 -m unittest tests.test_share_cpa_funnel_270102 -v  (저장소 루트에서)
"""
import functools
import http.server
import json
import os
import re
import socketserver
import sys
import threading
import unittest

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

try:
    from playwright.sync_api import sync_playwright  # type: ignore
except Exception:  # pragma: no cover
    sync_playwright = None

DIST = os.path.join(REPO_ROOT, "dist")
EVENT_JS = os.path.join(REPO_ROOT, "functions", "api", "event.js")
DOC = os.path.join(REPO_ROOT, "docs", "analytics-events.md")
BUILD_SRC = os.path.join(REPO_ROOT, "build_site.py")
CPA_URL = "https://dbdbdeep.com/ma/link.php?lncd=S00280362TC06187025T"
TAGLINE = "대출이 되는 집보다, 매달 마음이 편한 집."


class ShareCpaFunnelStaticTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(DIST, "index.html"), encoding="utf-8") as f:
            cls.index = f.read()
        with open(os.path.join(DIST, "app.js"), encoding="utf-8") as f:
            cls.app = f.read()
        with open(BUILD_SRC, encoding="utf-8-sig") as f:
            cls.src = f.read()
        with open(DOC, encoding="utf-8") as f:
            cls.doc = f.read()
        with open(EVENT_JS, encoding="utf-8") as f:
            cls.event_js = f.read()

    def test_app_js_matches_build_and_parses(self):
        self.assertEqual(self.app, bs.APP_JS_CODE)
        if esprima is not None:
            esprima.parseScript(self.app)

    def test_home_and_survive_share_cta_present(self):
        # 입력 완료 직후 홈 대시보드(재방문 히어로) 안, CTA 바로 아래 공유 버튼
        hero = self.index[self.index.index('class="v2a-hero v2a-hero-return"'):self.index.index("<!-- [내집 순위] 전용 입구")]
        self.assertIn('id="v2aHomeShareBtn"', hero)
        self.assertIn("onclick=\"v2aShareVerdict('home_verdict')\"", hero)
        self.assertIn('aria-label="내 생존 등급 공유"', hero)
        self.assertLess(hero.index('id="v2aHomeShareBtn"'), hero.index('class="v2a-kick"'))
        # 홈 한 화면 높이를 키우지 않도록 절대 배치 칩(흐름 높이 0)
        self.assertIn(".v2a-hero-share { position: absolute; top: 13px; right: 16px;", self.src)
        # 첫 방문 히어로(.v2a-hero-first)에는 공유 버튼이 없다(예시 데이터 공유 금지)
        first = self.index[self.index.index('class="v2a-hero v2a-hero-first"'):self.index.index('class="v2a-hero v2a-hero-return"')]
        self.assertNotIn("v2aHomeShareBtn", first)
        # 버틸 수 있는 집 결과 요약 카드 안에 같은 버튼
        self.assertIn('out.push(v2aShareBtnHtml("v2aSvShareBtn", "survive_verdict", "내 생존 등급 공유"));', self.app)
        # 내집 분석 히어로에 우리집 등수 카드 공유
        self.assertIn('id="mhShareRankBtn" onclick="v2aMhShareRank()"', self.app)
        self.assertIn("우리집 등수 카드 공유", self.app)
        # 스타일
        self.assertIn(".v2a-share-btn { display: flex; align-items: center; justify-content: center; gap: 6px; width: 100%; height: 40px; margin-top: 8px;", self.src)
        self.assertIn(".v2a-share-btn svg { width: 15px; height: 15px;", self.src)

    def test_verdict_share_text_and_url(self):
        self.assertIn('var V2A_VERDICT_SHARE_URL = "https://apt-radar-5gh.pages.dev/?utm_source=share&utm_campaign=verdict";', self.app)
        self.assertIn("function v2aVerdictSharePayload()", self.app)
        self.assertIn("function v2aShareVerdict(slot)", self.app)
        block = self.app[self.app.index("function v2aVerdictSharePayload() {"):self.app.index("function v2aShareVerdict(slot) {")]
        for needle in ("내집컷 · 지금 내 월급으로 버틸 수 있는 집", "진짜 남는 돈 ", "월급 부담률 ", "가능 단지 ", "v2aShareTagline()"):
            self.assertIn(needle, block)
        # 공유 문구에 현금·연봉 금액(사용자 입력값)을 넣지 않는다
        for banned in ("cond.cash", "cond.inc", "cond.net"):
            self.assertNotIn(banned, block)
        # 공유 클릭은 slot·kind 만 보낸다
        self.assertIn('trackShareClick(slot || "home_verdict", useNative ? "native" : "copy_link")', self.app)
        # 슬롯 값은 서버 허용 형식
        for slot in ("home_verdict", "survive_verdict", "myhome_rank"):
            self.assertRegex(slot, r"^[a-z0-9_]{1,32}$")

    def test_share_links_carry_utm_source_share(self):
        # 조건 링크 공유
        start = self.app.index("function buildConditionLinkForCond(cond, opts) {")
        block = self.app[start:self.app.index("\n}\n", start) + 3]
        self.assertIn('params.set("utm_source", "share");', block)
        self.assertIn('params.set("utm_campaign", (opts && opts.campaign) ? String(opts.campaign) : "condition_link");', block)
        # 내집 순위 링크 공유
        self.assertIn('&utm_source=share&utm_campaign=rank_card', self.app)
        rstart = self.app.index("function v2aRankShareText(R, link) {")
        rblock = self.app[rstart:self.app.index("\n}\n", rstart) + 3]
        self.assertIn("FLEX_CARD_TAGLINE", rblock)
        # 성적표 공유 문구에도 브랜드 한 줄
        fstart = self.app.index("function buildFlexShareText(r) {")
        fblock = self.app[fstart:self.app.index("function flexShareTaglineLine()", fstart)]
        self.assertEqual(fblock.count("flexShareTaglineLine()"), 2)
        self.assertIn('var FLEX_SHARE_URL = "https://apt-radar-5gh.pages.dev/?utm_source=share&utm_campaign=max_card";', self.app)
        # 성적표 이미지 네이티브 공유에는 링크까지 붙인 문구를 보낸다
        self.assertIn('navigator.share({ files: [file], title: "내집컷 · 내 조건 등급표", text: buildFlexSharePayload(r, true) })', self.app)

    def test_contextual_cpa_placements(self):
        # 원본 배너(상세 시트 맨 아래)의 고정 링크·문구는 그대로 1개만 존재
        self.assertEqual(self.index.count("dbdbdeep.com/ma/link.php"), 1)
        self.assertIn('href="%s"' % CPA_URL, self.index)
        self.assertEqual(self.index.count('id="shCpaBox"'), 1)
        # 버틸 수 있는 집 결과 요약 아래
        self.assertIn("function v2aCpaInject(hostId, slot, title)", self.app)
        self.assertIn("v2aCpaInject(\"v2aSvCpaHost\", \"survive_below\", \"후보 집 골랐다면, 계약 전 이사 견적 미리 확인 →\")", self.app)
        self.assertIn('id="v2aSvCpaHost"', self.app)
        # 청약 캘린더 상세 아래
        self.assertIn('id="v2aApplyCpaHost"', self.app)
        self.assertIn("v2aCpaInject(\"v2aApplyCpaHost\", \"apply_below\", \"청약 당첨 후 입주 준비, 이사 견적 미리 확인 →\")", self.app)
        # 내집 분석 갈아타기 아래 — 복제 배너 제목만 맥락에 맞춘다
        self.assertIn("trackCpaClick('myhome_tradeup_below')", self.app)
        self.assertIn("갈아탈 집 정했다면, 계약 전 이사 견적 미리 확인 →", self.app)
        # v2aCpaInject 는 원본 배너를 ids 없이 복제하고 링크·공정위·미전달 문구를 건드리지 않는다
        start = self.app.index("function v2aCpaInject(hostId, slot, title) {")
        block = self.app[start:self.app.index("\n}\n", start) + 3]
        for needle in ('clone.removeAttribute("id")', 'clone.querySelector("a.sh-cpa-banner")', 'lnk.setAttribute("onclick", "trackCpaClick(\'" + slot + "\')")', 'tt.textContent = title'):
            self.assertIn(needle, block)
        self.assertNotIn("href", block)
        self.assertNotIn("sh-cpa-disc", block)
        # trackCpaClick 허용 자리
        tstart = self.app.index("function trackCpaClick(slot) {")
        tblock = self.app[tstart:self.app.index("\n}\n", tstart) + 3]
        self.assertIn("var known = { myhome_tradeup_below: 1, survive_below: 1, apply_below: 1 };", tblock)
        self.assertIn('slot: s, campaign: "naejipcut_cpa_2wk"', tblock)
        self.assertIn('"imjang_below"', tblock)

    def test_docs_cover_new_slots(self):
        self.assertIn("이벤트 31개", self.doc)
        for slot in ("home_verdict", "survive_verdict", "myhome_rank", "survive_below", "apply_below"):
            self.assertIn(slot, self.doc)
        self.assertIn("utm_source=share&utm_campaign=verdict", self.doc)
        self.assertIn("대출이 되는 집보다, 매달 마음이 편한 집.", self.doc)


@unittest.skipIf(quickjs is None, "quickjs 없음")
class ShareCpaFunnelRuntimeTest(unittest.TestCase):
    def test_track_cpa_click_whitelists_slots(self):
        ctx = quickjs.Context()
        ctx.eval('var __sent = []; var window = { radarTrack: function (ev, props) { __sent.push([ev, props]); } };')
        js = bs.APP_JS_CODE
        start = js.index("function trackCpaClick(slot) {")
        ctx.eval(js[start:js.index("\n}\n", start) + 3])
        ctx.eval("trackCpaClick(); trackCpaClick('myhome_tradeup_below'); trackCpaClick('survive_below'); trackCpaClick('apply_below'); trackCpaClick('myhome_tradeup_below'); trackCpaClick('bogus_slot');")
        sent = json.loads(ctx.eval("JSON.stringify(__sent)"))
        slots = [p[1]["slot"] for p in sent]
        self.assertEqual(slots, ["imjang_below", "myhome_tradeup_below", "survive_below", "apply_below", "myhome_tradeup_below", "imjang_below"])
        for ev, props in sent:
            self.assertEqual(ev, "cpa_click")
            self.assertEqual(sorted(props.keys()), ["campaign", "partner", "slot"])
            self.assertEqual(props["partner"], "modooisa")
            self.assertEqual(props["campaign"], "naejipcut_cpa_2wk")

    def test_verdict_share_payload_and_click_kinds(self):
        ctx = quickjs.Context()
        ctx.eval(r'''
        var FLEX_CARD_TAGLINE = "대출이 되는 집보다, 매달 마음이 편한 집.";
        var __sent = [], __copied = [], __toasts = [];
        function trackShareClick(slot, kind) { __sent.push([slot, kind]); }
        function copyTextToClipboard(t) { __copied.push(String(t)); return Promise.resolve(true); }
        function showAppToast(m) { __toasts.push(String(m)); }
        function v2aViewCond() { return { mode: "LIVE" }; }
        function v2aReturningData() { return { netMan: 420, cnt: 8355, topRow: [1], remain: 188, pct: 41, verdict: { key: "warn", txt: "주의" } }; }
        function fmtEok() { return "5억 5,000만"; }
        var navigator = {};
        ''')
        js = bs.APP_JS_CODE
        start = js.index("var V2A_VERDICT_SHARE_URL")
        end = js.index("function v2aShareBtnHtml(id, slot, label)")
        ctx.eval(js[start:end])
        ctx.eval("var __p = v2aVerdictSharePayload();")
        payload = json.loads(ctx.eval("JSON.stringify(__p)"))
        self.assertEqual(payload["url"], "https://apt-radar-5gh.pages.dev/?utm_source=share&utm_campaign=verdict")
        self.assertIn("utm_source=share", payload["url"])
        self.assertEqual(payload["text"].replace("8355곳", "8,355곳"), "내집컷 · 지금 내 월급으로 버틸 수 있는 집\n진짜 남는 돈 188만 원/월 · 월급 부담률 41%(주의) · 가능 단지 8,355곳\n" + TAGLINE)
        for banned in ("420", "2억", "현금", "연봉"):
            self.assertNotIn(banned, payload["text"])
        # Web Share API 없음 → 복사 경로(copy_link)
        ctx.eval("v2aShareVerdict('home_verdict');")
        for _ in range(20):
            if not ctx.execute_pending_job():
                break
        self.assertEqual(json.loads(ctx.eval("JSON.stringify(__sent)")), [["home_verdict", "copy_link"]])
        copied = json.loads(ctx.eval("JSON.stringify(__copied)"))
        self.assertEqual(copied[0], payload["text"] + "\n" + payload["url"])
        # Web Share API 있음 → 네이티브 공유(native)
        ctx.eval(r'''
        var __shared = null;
        navigator.share = function (d) { __shared = d; return Promise.resolve(); };
        v2aShareVerdict('survive_verdict');
        ''')
        for _ in range(20):
            if not ctx.execute_pending_job():
                break
        self.assertEqual(json.loads(ctx.eval("JSON.stringify(__sent)"))[-1], ["survive_verdict", "native"])
        shared = json.loads(ctx.eval("JSON.stringify(__shared)"))
        self.assertEqual(shared["url"], payload["url"])
        self.assertEqual(shared["text"], payload["text"])
        self.assertIn(TAGLINE, shared["text"])

    def _post(self, payload):
        with open(EVENT_JS, encoding="utf-8") as f:
            src = re.sub(r"^\s*export\s+", "", f.read(), flags=re.M)
        shim = r'''
        function Response(body, init) { this._body = typeof body === "string" ? body : String(body); this.status = (init && init.status) || 200; this.headers = (init && init.headers) || {}; }
        function URL(u) { this.host = ""; this.searchParams = { get: function () { return null; } }; }
        function TextEncoder() {}
        TextEncoder.prototype.encode = function (str) { var out = []; for (var i = 0; i < str.length; i++) out.push(str.charCodeAt(i) & 0x7f); return new Uint8Array(out); };
        var crypto = { subtle: { digest: function () { return Promise.resolve(new Uint8Array(12).fill(7)); } } };
        function makeKV() { var store = {}; return { get: function (k) { return Promise.resolve(Object.prototype.hasOwnProperty.call(store, k) ? store[k] : null); }, put: function (k, v) { store[k] = String(v); return Promise.resolve(); }, _store: store }; }
        var __env = { RADAR_EVENTS: makeKV() };
        var __out = null;
        '''
        ctx = quickjs.Context()
        ctx.eval(shim)
        ctx.eval(src)
        ctx.eval("var __payload = " + json.dumps(payload, ensure_ascii=False) + ";")
        ctx.eval(r'''
        var __req = {
          url: "https://apt-radar-5gh.pages.dev/api/event",
          headers: { get: function (k) { return k === "origin" ? "https://apt-radar-5gh.pages.dev" : null; } },
          text: function () { return Promise.resolve(JSON.stringify(__payload)); }
        };
        onRequestPost({ request: __req, env: __env }).then(function (res) {
          __out = JSON.stringify({ status: res.status, body: JSON.parse(res._body), store: __env.RADAR_EVENTS._store });
        }).catch(function (e) { __out = JSON.stringify({ error: String(e) }); });
        ''')
        for _ in range(200):
            if ctx.eval("__out !== null"):
                break
            if not ctx.execute_pending_job():
                break
        out = ctx.eval("__out")
        self.assertTrue(out)
        return json.loads(out)

    def test_event_api_accepts_new_share_and_cpa_slots(self):
        res = self._post({
            "event": "share_click", "source": "share", "device": "mobile", "anon": "anon-share-1",
            "props": {"slot": "home_verdict", "kind": "native"},
        })
        self.assertEqual(res["status"], 202, res)
        self.assertTrue(res["body"]["stored"])
        self.assertTrue(any(":share_click:slot:home_verdict" in k for k in res["store"]))
        self.assertTrue(any(":share_click:kind:native" in k for k in res["store"]))

        res2 = self._post({
            "event": "cpa_click", "source": "direct", "device": "mobile", "anon": "anon-cpa-2",
            "props": {"partner": "modooisa", "slot": "survive_below", "campaign": "naejipcut_cpa_2wk"},
        })
        self.assertEqual(res2["status"], 202, res2)
        self.assertTrue(any(":cpa_click:slot:survive_below" in k for k in res2["store"]))

        res3 = self._post({
            "event": "cpa_click", "source": "direct", "device": "mobile", "anon": "anon-cpa-3",
            "props": {"partner": "modooisa", "slot": "apply_below", "campaign": "naejipcut_cpa_2wk"},
        })
        self.assertEqual(res3["status"], 202, res3)
        self.assertTrue(any(":cpa_click:slot:apply_below" in k for k in res3["store"]))


class _DistHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        ln = int(self.headers.get("content-length") or 0)
        body = self.rfile.read(ln).decode("utf-8", "replace")
        try:
            self.server.events.append(json.loads(body))
        except Exception:
            pass
        self.send_response(202)
        self.send_header("content-type", "application/json")
        self.end_headers()
        self.wfile.write(b'{"stored":true}')


@unittest.skipIf(sync_playwright is None, "playwright 없음")
class ShareCpaFunnelPlaywrightTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        handler = functools.partial(_DistHandler, directory=DIST)
        socketserver.TCPServer.allow_reuse_address = True
        cls.srv = socketserver.ThreadingTCPServer(("127.0.0.1", 0), handler)
        cls.srv.daemon_threads = True
        cls.srv.events = []
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.base = "http://127.0.0.1:%d/" % cls.srv.server_address[1]

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def test_result_share_cta_and_contextual_cpa_on_mobile(self):
        with sync_playwright() as p:
            browser = p.chromium.launch()
            ctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
            pg = ctx.new_page()
            errs = []
            pg.on("pageerror", lambda e: errs.append(str(e)))
            pg.add_init_script("""
              window.__copied = [];
              try { Object.defineProperty(navigator, 'clipboard', { value: { writeText: function(t){ window.__copied.push(String(t)); return Promise.resolve(); } }, configurable: true }); } catch(e) {}
            """)
            try:
                self.srv.events.clear()
                events = self.srv.events
                pg.goto(self.base, wait_until="networkidle")
                pg.wait_for_timeout(800)
                # 첫 방문 히어로에는 공유 버튼이 보이지 않는다
                self.assertFalse(pg.locator("#v2aHomeShareBtn").is_visible())
                pg.click("#v2aCtaFirst"); pg.wait_for_timeout(250)
                pg.click("#v2aInputCta"); pg.wait_for_timeout(600)
                # 입력 완료 직후 홈 대시보드에 공유 버튼이 보인다
                btn = pg.locator("#v2aHomeShareBtn")
                self.assertTrue(btn.is_visible())
                self.assertEqual(btn.inner_text().strip(), "공유")
                self.assertEqual(btn.get_attribute("aria-label"), "내 생존 등급 공유")
                box = btn.bounding_box()
                self.assertGreaterEqual(box["width"], 44)
                self.assertGreaterEqual(box["height"], 28)
                self.assertLessEqual(box["y"] + box["height"], 844, "390x844 첫 화면 안에 보여야 한다")
                self.assertLessEqual(box["x"] + box["width"], 390)
                self.assertEqual(pg.evaluate("() => document.documentElement.scrollWidth"), 390)

                n0 = len(events)
                btn.click(); pg.wait_for_timeout(400)
                new_ev = [e for e in events[n0:] if e.get("event") == "share_click"]
                self.assertEqual(len(new_ev), 1, new_ev)
                self.assertEqual(new_ev[0]["props"], {"slot": "home_verdict", "kind": "copy_link"})
                copied = pg.evaluate("() => window.__copied")
                self.assertEqual(len(copied), 1)
                self.assertIn("진짜 남는 돈 ", copied[0])
                self.assertIn(TAGLINE, copied[0])
                self.assertIn("https://apt-radar-5gh.pages.dev/?utm_source=share&utm_campaign=verdict", copied[0])
                self.assertNotIn("현금", copied[0])
                self.assertNotIn("연봉", copied[0])

                # 버틸 수 있는 집 결과
                pg.click("#v2aCtaReturn"); pg.wait_for_timeout(500)
                sv_btn = pg.locator("#v2aSvShareBtn")
                self.assertTrue(sv_btn.is_visible())
                sv_cpa = pg.locator("#v2aSvCpaHost a.sh-cpa-banner")
                self.assertTrue(sv_cpa.is_visible())
                self.assertEqual(sv_cpa.get_attribute("href"), CPA_URL)
                self.assertEqual(sv_cpa.get_attribute("onclick"), "trackCpaClick('survive_below')")
                self.assertEqual(pg.locator("#v2aSvCpaHost .sh-cpa-btitle").inner_text(), "후보 집 골랐다면, 계약 전 이사 견적 미리 확인 →")
                self.assertEqual(pg.locator("#v2aSvCpaHost .sh-cpa-tag").inner_text(), "광고 · 제휴 링크")
                self.assertEqual(pg.locator("#v2aSvCpaHost .sh-cpa-disc").inner_text(), "이 링크로 상담을 신청하면 내집컷이 수수료를 받아요. (마케팅이즈 이벤트 참여)")
                self.assertEqual(pg.evaluate("() => document.documentElement.scrollWidth"), 390)

                n1 = len(events)
                sv_btn.click(); pg.wait_for_timeout(350)
                self.assertTrue(any(e.get("event") == "share_click" and e["props"].get("slot") == "survive_verdict" for e in events[n1:]))
                n2 = len(events)
                pg.evaluate("() => { var a=document.querySelector('#v2aSvCpaHost a.sh-cpa-banner'); a.addEventListener('click', function(ev){ ev.preventDefault(); }); }")
                sv_cpa.click(); pg.wait_for_timeout(350)
                cpa_ev = [e for e in events[n2:] if e.get("event") == "cpa_click"]
                self.assertEqual(len(cpa_ev), 1, cpa_ev)
                self.assertEqual(cpa_ev[0]["props"], {"partner": "modooisa", "slot": "survive_below", "campaign": "naejipcut_cpa_2wk"})

                # 청약 캘린더 상세
                pg.evaluate("() => { v2aOpenView('apply'); }"); pg.wait_for_timeout(900)
                ok = pg.evaluate("""() => {
                  var items = (__v2aApply && __v2aApply.data && __v2aApply.data.items) || [];
                  if (!items.length) return false;
                  v2aApplyOpenDetail(items[0].id);
                  return true;
                }""")
                if ok:
                    pg.wait_for_timeout(300)
                    ap_cpa = pg.locator("#v2aApplyCpaHost a.sh-cpa-banner")
                    self.assertTrue(ap_cpa.is_visible())
                    self.assertEqual(ap_cpa.get_attribute("href"), CPA_URL)
                    self.assertEqual(ap_cpa.get_attribute("onclick"), "trackCpaClick('apply_below')")
                    self.assertEqual(pg.locator("#v2aApplyCpaHost .sh-cpa-btitle").inner_text(), "청약 당첨 후 입주 준비, 이사 견적 미리 확인 →")
                self.assertEqual(errs, [])
            finally:
                ctx.close()
                browser.close()


if __name__ == "__main__":
    unittest.main()
