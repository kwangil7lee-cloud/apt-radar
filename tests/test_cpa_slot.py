"""내집컷 결과 화면(단지 상세 시트) 하이브리드 개편 — 상단 저장·공유 2버튼 바 + 모두이사 컴팩트 제휴 배너 검증.

실행: python3 -m unittest tests.test_cpa_slot -v  (저장소 루트에서)

- 01. 실부담금 내역(진짜 필요 현금 .sec-box) 바로 아래 · [리서치 카드 저장 · 공유] 44px 2버튼 바(기존 함수 연결)
- 그 밑에 웜 크림 컴팩트 제휴 배너 1칸(하단 07 임장 준비팩 아래 기존 #shCpaBox는 중복 제거)
- 고정 제휴 링크(target=_blank, rel=noopener noreferrer sponsored) · 광고 · 제휴 링크 라벨 첫머리
- 공정위 경제적 이해관계 문구·마케팅이즈 안내(12px 이상)·개인정보 미전달 한 줄을 같은 배너 안에 표시
- 연봉·현금·지역·단지명 등 입력 정보를 제휴사로 넘기지 않음(URL·요청 본문·이벤트 props)
- 클릭 시 cpa_click 이벤트(partner/slot=top_banner/campaign 태그만) 기록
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
from datetime import datetime, timedelta, timezone

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

try:
    import quickjs  # type: ignore
except Exception:  # pragma: no cover
    quickjs = None

try:
    from playwright.sync_api import sync_playwright  # type: ignore
except Exception:  # pragma: no cover
    sync_playwright = None

DIST = os.path.join(REPO_ROOT, "dist")
EVENT_JS = os.path.join(REPO_ROOT, "functions", "api", "event.js")
DOC = os.path.join(REPO_ROOT, "docs", "analytics-events.md")
BUILD_SRC = os.path.join(REPO_ROOT, "build_site.py")
KST = timezone(timedelta(hours=9))
CPA_URL = "https://dbdbdeep.com/ma/link.php?lncd=S00280362TC06187025T"


def _card_html(index_html):
    """제휴 배너(#shCpaBox 래퍼: 링크 배너 + 개인정보 미전달 한 줄)만 떼어낸다."""
    start = index_html.index('id="shCpaBox"')
    start = index_html.rindex("<div", 0, start)
    end = index_html.index("</div>", index_html.index("sh-cpa-note", start))
    return index_html[start:end + len("</div>")]


class CpaSlotStaticTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(DIST, "index.html"), encoding="utf-8") as f:
            cls.index = f.read()
        with open(os.path.join(DIST, "app.js"), encoding="utf-8") as f:
            cls.app = f.read()
        with open(os.path.join(DIST, "privacy.html"), encoding="utf-8") as f:
            cls.privacy = f.read()
        with open(EVENT_JS, encoding="utf-8") as f:
            cls.event_js = f.read()
        with open(DOC, encoding="utf-8") as f:
            cls.doc = f.read()
        with open(BUILD_SRC, encoding="utf-8") as f:
            cls.build_src = f.read()
        cls.card = _card_html(cls.index)

    def test_single_slot_right_below_01_box_with_action_bar(self):
        idx = self.index
        self.assertEqual(idx.count('id="shCpaBox"'), 1)
        self.assertEqual(idx.count("dbdbdeep.com/ma/link.php"), 1)
        self.assertEqual(idx.count("trackCpaClick()"), 1)
        # 결과 시트 01. 실부담금 내역(.sec-box) 바로 다음에 [리서치 카드 저장 · 공유] 2버튼 바 → 제휴 배너, 02. 급매 점수 앞
        sheet_start = idx.index('id="sheetBackdrop"')
        bar = idx.index('id="shTopActions"')
        self.assertEqual(idx[sheet_start:bar].count('class="sec-box'), 1)  # 앞에 .sec-box는 01뿐
        between = idx[idx.index("shRealNote"):bar]
        self.assertEqual(between.count("</div>"), 3)  # real-cash-note · real-cash-box · 01 sec-box 닫힘
        self.assertLess(bar, idx.index('id="shCpaBox"'))
        self.assertLess(idx.index('id="shCpaBox"'), idx.index("02. 급매 점수"))
        # 2버튼 바: 골드 리서치 카드 저장 + 다크 공유, 기존 저장·공유 함수 그대로 연결 · 높이 44px
        bar_html = idx[bar:idx.index('id="shCpaBox"')]
        self.assertIn("id=\"shTopSaveBtn\" onclick=\"downloadCardImage()\"", bar_html)
        self.assertIn("리서치 카드 저장</button>", bar_html)
        self.assertIn("id=\"shTopShareBtn\" onclick=\"shareSheetLink()\"", bar_html)
        self.assertIn(">공유</button>", bar_html)
        self.assertEqual(bar_html.count("<button"), 2)
        self.assertNotIn("<a ", bar_html)
        self.assertRegex(self.build_src, r"\.sh-top-btn\s*\{\{[^}]*height:\s*44px")
        self.assertRegex(self.build_src, r"\.sh-top-save\s*\{\{[^}]*linear-gradient\(135deg, #FBBF24, #38BDF8\)")
        self.assertRegex(self.build_src, r"\.sh-top-share\s*\{\{[^}]*background:\s*#1E293B")
        # 짧은 버튼 바는 100px 상단 공유 칸 + 나머지 골드 저장 버튼
        self.assertRegex(self.build_src, r"\.sh-top-actions\s*\{\{[^}]*grid-template-columns:\s*1fr 100px")
        # 하단(07. 임장 준비팩 아래)에는 제휴 칸이 없다 — 중복 제거
        below_imjang = idx[idx.index("shImjangSaveTxt"):idx.index('id="shSaveBtn"')]
        self.assertNotIn("shCpaBox", below_imjang)
        self.assertNotIn("dbdbdeep.com", below_imjang)
        self.assertNotIn("trackCpaClick()", below_imjang)
        # 상세 페이지에는 넣지 않는다(단 1칸)
        with open(os.path.join(DIST, "apt", "32148.html"), encoding="utf-8") as f:
            self.assertNotIn("shCpaBox", f.read())

    def test_link_fixed_attrs_no_pii(self):
        card = self.card
        self.assertIn('href="%s"' % CPA_URL, card)
        self.assertIn('target="_blank"', card)
        self.assertIn('rel="noopener noreferrer sponsored"', card)
        self.assertIn('onclick="trackCpaClick()"', card)
        # 고정 링크 그대로 — 사용자 조건이 붙는 파라미터가 없다
        href = re.search(r'id="shCpaLink"\s+href="([^"]+)"', card).group(1)
        self.assertEqual(href, CPA_URL)
        self.assertNotIn("{", card)  # 템플릿 자리표시자 미치환 없음
        # 카드 안에 이미지·스크립트·외부 리소스 없음 (심형탁 배우 이미지 사용 금지 포함)
        for bad in ("<img", "<script", "<iframe", "http://", "https://"):
            if bad == "https://":
                self.assertEqual(card.count("https://"), 1)  # 링크 href 하나뿐
            else:
                self.assertNotIn(bad, card)
        self.assertNotIn("심형탁", self.index)
        self.assertNotIn("심형탁", self.build_src)

    def test_disclosure_and_copy_visible_in_same_card(self):
        card = self.card
        for needle in (
            "광고 · 제휴 링크",
            "모두이사 무료 견적 →",
            "이 링크로 상담을 신청하면 내집컷이 수수료를 받아요. (마케팅이즈 이벤트 참여)",
            "연봉·현금·지역·단지명 전달 없음 · 이름·연락처는 모두이사에서 직접 입력",
        ):
            self.assertIn(needle, card, needle)
        # 광고 라벨은 배너 글의 첫머리에 눈에 띄게(2026-12-30 직노님 결정 · PR #64 기준 유지)
        plain = re.sub(r"<[^>]+>", " ", card)
        plain = re.sub(r"\s+", " ", plain).strip()
        self.assertTrue(plain.startswith("광고 · 제휴 링크"), plain[:40])
        tag = re.search(r'<span class="sh-cpa-tag">([^<]*)</span>', card)
        self.assertTrue(tag)
        self.assertEqual(tag.group(1), "광고 · 제휴 링크")
        disc = re.search(r'<span class="sh-cpa-disc">([^<]*)</span>', card)
        self.assertTrue(disc)
        self.assertEqual(disc.group(1), "이 링크로 상담을 신청하면 내집컷이 수수료를 받아요. (마케팅이즈 이벤트 참여)")
        self.assertLess(card.index("sh-cpa-tag"), card.index("sh-cpa-btitle"))
        self.assertLess(card.index("sh-cpa-btitle"), card.index("sh-cpa-disc"))
        self.assertNotIn("제휴 안내", card)
        # 금지 표기(AD·PR)·숨김 처리 없음
        self.assertIsNone(re.search(r">\s*(AD|PR)\s*<", card))
        for bad in ("display:none", "display: none", "visibility:hidden", "opacity:0", "sr-only", "aria-hidden=\"true\">제휴"):
            self.assertNotIn(bad, card)
        # 과한 광고 느낌의 애니메이션·깜빡임 없음
        cpa_css = "\n".join(re.findall(r"^\s*\.(?:sec-box\.)?sh-(?:cpa|top)[^\n]*$", self.build_src, re.M))
        self.assertTrue(cpa_css)
        for bad in ("animation", "keyframes", "blink", "transition"):
            self.assertNotIn(bad, cpa_css.lower())
        # 공시 문구 크기: 12px 이상(잘 보이는 크기)
        size = re.search(r"\.sh-cpa-disc\s*\{\{[^}]*font-size:\s*([0-9.]+)px", self.build_src)
        self.assertTrue(size)
        self.assertGreaterEqual(float(size.group(1)), 12.0)

    def test_tracking_event_only_tags(self):
        js = self.app
        self.assertIn('function trackCpaClick()', js)
        line = re.search(r'window\.radarTrack\("cpa_click", \{[^}]*\}\)', js)
        self.assertTrue(line)
        call = line.group(0)
        self.assertIn('partner: "modooisa"', call)
        self.assertIn('slot: "top_banner"', call)
        self.assertIn('campaign: "naejipcut_cpa_2wk"', call)
        self.assertNotIn('slot: "imjang_below"', self.app)
        props = re.findall(r'(\w+):\s*"([^"]*)"', call)
        self.assertEqual([k for k, _ in props], ["partner", "slot", "campaign"])
        for k, v in props:
            self.assertRegex(v, r"^[a-z0-9_-]{1,32}$", v)
            for banned in ("cash", "inc", "name", "price", "amount", "region", "sgg"):
                self.assertNotIn(banned, k.lower())
        # 허용 목록 · 문서(자리 구분 slot top_banner · 이전 자리 imjang_below 도 기록)
        m = re.search(r"const EVENTS = new Set\(\[(.*?)\]\);", self.event_js, re.S)
        events = re.findall(r'"([a-z0-9_]+)"', m.group(1))
        self.assertIn("cpa_click", events)
        self.assertIn("이벤트 22개", self.doc)
        self.assertIn("`cpa_click`", self.doc)
        self.assertIn("modooisa", self.doc)
        self.assertIn("`top_banner`", self.doc)
        self.assertIn("`imjang_below`", self.doc)
        self.assertIn("`01. 실부담금 내역` 바로 아래", self.doc)
        self.assertIn("리서치 카드 저장", self.doc)

    def test_privacy_partner_link_notice(self):
        pv = self.privacy
        self.assertIn("제휴 링크", pv)
        self.assertIn("모두이사", pv)
        self.assertIn("제휴사 사이트로 이동", pv)
        self.assertIn("연봉·현금·지역·단지명은 제휴사에 전달되지 않으며", pv)
        self.assertIn("제휴사 화면에서 직접 동의하고 입력합니다", pv)
        self.assertIn("광고·추적 쿠키는 쓰지 않습니다", pv)
        self.assertNotIn("일까요", pv)


EVENT_SHIM_JS = r'''
function Response(body, init) {
  this._body = typeof body === "string" ? body : String(body);
  this.status = (init && init.status) || 200;
  this.headers = (init && init.headers) || {};
}
function URL(u) { this.host = ""; this.searchParams = { get: function () { return null; } }; }
function TextEncoder() {}
TextEncoder.prototype.encode = function (str) {
  var out = [];
  for (var i = 0; i < str.length; i++) { out.push(str.charCodeAt(i) & 0x7f); }
  return new Uint8Array(out);
};
var crypto = { subtle: { digest: function () { return Promise.resolve(new Uint8Array(12).fill(7)); } } };
function makeKV() {
  var store = {};
  return {
    get: function (k) { return Promise.resolve(Object.prototype.hasOwnProperty.call(store, k) ? store[k] : null); },
    put: function (k, v) { store[k] = String(v); return Promise.resolve(); },
    _store: store
  };
}
var __env = { RADAR_EVENTS: makeKV() };
var __out = null;
'''


@unittest.skipIf(quickjs is None, "quickjs 없음")
class CpaClickEventApiTest(unittest.TestCase):
    def _post(self, payload):
        with open(EVENT_JS, encoding="utf-8") as f:
            src = re.sub(r"^\s*export\s+", "", f.read(), flags=re.M)
        ctx = quickjs.Context()
        ctx.eval(EVENT_SHIM_JS)
        ctx.eval(src)
        ctx.eval("var __payload = " + json.dumps(payload, ensure_ascii=False) + ";")
        ctx.eval(
            r'''
            var __req = {
              url: "https://apt-radar-5gh.pages.dev/api/event",
              headers: { get: function (k) { return k === "origin" ? "https://apt-radar-5gh.pages.dev" : null; } },
              text: function () { return Promise.resolve(JSON.stringify(__payload)); }
            };
            onRequestPost({ request: __req, env: __env }).then(function (res) {
              __out = JSON.stringify({ status: res.status, body: JSON.parse(res._body), store: __env.RADAR_EVENTS._store });
            }).catch(function (e) { __out = JSON.stringify({ error: String(e) }); });
            '''
        )
        for _ in range(200):
            if ctx.eval("__out !== null"):
                break
            if not ctx.execute_pending_job():
                break
        out = ctx.eval("__out")
        self.assertTrue(out, "event.js 핸들러가 끝나지 않았습니다")
        return json.loads(out)

    def test_cpa_click_stored_with_tags_only(self):
        today = datetime.now(KST).strftime("%Y-%m-%d")
        res = self._post({
            "event": "cpa_click", "source": "threads", "device": "mobile", "anon": "anon-cpa-1",
            "props": {"partner": "modooisa", "slot": "top_banner", "campaign": "naejipcut_cpa_2wk"},
        })
        self.assertEqual(res["status"], 202, res)
        self.assertTrue(res["body"]["stored"])
        store = res["store"]
        self.assertEqual(store["cnt:%s:cpa_click" % today], "1")
        self.assertEqual(store["ucnt:%s:cpa_click" % today], "1")
        self.assertEqual(store["cnt:%s:cpa_click:partner:modooisa" % today], "1")
        self.assertEqual(store["cnt:%s:cpa_click:slot:top_banner" % today], "1")
        self.assertEqual(store["cnt:%s:cpa_click:campaign:naejipcut_cpa_2wk" % today], "1")
        self.assertEqual(store["cnt:%s:cpa_click:src:threads" % today], "1")

    def test_amount_and_complex_props_are_dropped(self):
        today = datetime.now(KST).strftime("%Y-%m-%d")
        res = self._post({
            "event": "cpa_click", "source": "direct", "device": "mobile", "anon": "anon-cpa-leak",
            "props": {"partner": "modooisa", "cash": "50000", "inc": "15000", "name": "헬리오시티"},
        })
        self.assertEqual(res["status"], 202)
        store = res["store"]
        self.assertIn("cnt:%s:cpa_click:partner:modooisa" % today, store)
        # 4자리 이상 숫자 금액과 한글 단지명은 저장되지 않는다
        for key in store:
            low = key.lower()
            for banned in (":cash", ":inc", ":name", "50000", "15000", "헬리오"):
                self.assertNotIn(banned, low, key)


class _DistHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        path = self.translate_path(self.path.split("?")[0])
        if os.path.isdir(path):
            path = os.path.join(path, "index.html")
        if not os.path.exists(path):
            self.send_error(404)
            return
        ext = os.path.splitext(path)[1].lower()
        ctype = {".html": "text/html; charset=utf-8", ".js": "application/javascript; charset=utf-8",
                 ".css": "text/css; charset=utf-8", ".json": "application/json; charset=utf-8",
                 ".png": "image/png", ".webp": "image/webp", ".xml": "application/xml",
                 ".webmanifest": "application/manifest+json"}.get(ext, "application/octet-stream")
        with open(path, "rb") as f:
            data = f.read()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        if length:
            self.rfile.read(length)
        self.send_response(202)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(b'{"stored":true}')


class _ThreadingServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    allow_reuse_address = True
    daemon_threads = True


@unittest.skipIf(sync_playwright is None, "playwright 없음")
class CpaSlotDomTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        handler = functools.partial(_DistHandler, directory=DIST)
        cls.httpd = _ThreadingServer(("127.0.0.1", 0), handler)
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch()

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def _open_sheet(self, width=390):
        ctx = self.browser.new_context(viewport={"width": width, "height": 844}, is_mobile=True, has_touch=True)
        page = ctx.new_page()
        events = []
        page.route("**/api/event", lambda route: (events.append(route.request.post_data), route.fulfill(status=202, content_type="application/json", body='{"stored":true}')))
        page.route("https://dbdbdeep.com/**", lambda route: route.fulfill(status=200, content_type="text/html", body="ok"))
        page.goto("http://127.0.0.1:%d/index.html" % self.port, wait_until="load")
        page.wait_for_timeout(800)
        cid = page.evaluate("""() => {
          const rows = window.ROWS || [];
          for (const r of rows) { if (r && r.length > 4 && Number(r[6]) > 0) return String(r[0]); }
          return rows.length ? String(rows[0][0]) : null;
        }""")
        page.evaluate("(cid) => openSheet(cid)", cid)
        page.wait_for_timeout(500)
        page.evaluate("() => { const b = document.getElementById('shCpaBox'); b.scrollIntoView({block: 'center'}); }")
        page.wait_for_timeout(200)
        return ctx, page, events

    def test_card_visible_below_01_box_with_action_bar_no_overflow(self):
        for width in (390, 360):
            ctx, page, _ = self._open_sheet(width)
            info = page.evaluate("""() => {
              const box = document.getElementById('shCpaBox');
              const link = document.getElementById('shCpaLink');
              const disc = box.querySelector('.sh-cpa-disc');
              const sheet = document.querySelector('#sheetBackdrop .sheet');
              const b = box.getBoundingClientRect(), s = sheet.getBoundingClientRect();
              const firstBox = sheet.querySelector(':scope > .sec-box').getBoundingClientRect();
              const bar = document.getElementById('shTopActions').getBoundingClientRect();
              const save = document.getElementById('shTopSaveBtn').getBoundingClientRect();
              const share = document.getElementById('shTopShareBtn').getBoundingClientRect();
              const discR = disc.getBoundingClientRect();
              return {
                visible: !!(box.offsetWidth && box.offsetHeight),
                overflowX: box.scrollWidth > box.clientWidth + 1,
                docW: document.documentElement.scrollWidth, vw: window.innerWidth,
                inSheet: b.left >= s.left - 0.5 && b.right <= s.right + 0.5,
                barInSheet: bar.left >= s.left - 0.5 && bar.right <= s.right + 0.5,
                barBelow01: bar.top >= firstBox.bottom - 0.5,
                boxBelowBar: b.top >= bar.bottom - 0.5,
                barH: Math.round(bar.height),
                saveH: Math.round(save.height), shareH: Math.round(share.height),
                shareW: Math.round(share.width),
                discInBanner: discR.left >= b.left - 0.5 && discR.right <= b.right + 0.5,
                linkH: Math.round(link.getBoundingClientRect().height),
                discFont: parseFloat(getComputedStyle(disc).fontSize),
                href: link.href, target: link.target, rel: link.rel,
                bottomHasCpa: !!document.querySelector('#shImjangBox ~ #shCpaBox')
              };
            }""")
            self.assertTrue(info["visible"], width)
            self.assertFalse(info["overflowX"], width)
            self.assertEqual(info["docW"], info["vw"], width)
            self.assertTrue(info["inSheet"], width)
            self.assertTrue(info["barInSheet"], width)
            self.assertTrue(info["barBelow01"], width)
            self.assertTrue(info["boxBelowBar"], width)
            self.assertEqual(info["barH"], 44, width)
            self.assertEqual(info["saveH"], 44, width)
            self.assertEqual(info["shareH"], 44, width)
            self.assertEqual(info["shareW"], 100, width)
            self.assertTrue(info["discInBanner"], width)
            self.assertGreaterEqual(info["linkH"], 44, width)
            self.assertGreaterEqual(info["discFont"], 12.0, width)
            self.assertEqual(info["href"], CPA_URL)
            self.assertEqual(info["target"], "_blank")
            self.assertEqual(info["rel"], "noopener noreferrer sponsored")
            self.assertFalse(info["bottomHasCpa"], width)
            ctx.close()

    def test_top_action_bar_calls_existing_save_and_share(self):
        ctx, page, events = self._open_sheet(390)
        page.click("#shTopShareBtn")
        page.wait_for_timeout(400)
        evs = [json.loads(e) for e in events if e]
        self.assertTrue(any(e["event"] == "share_link" for e in evs), evs)
        self.assertTrue(page.evaluate("document.getElementById('shTopSaveBtn').getAttribute('onclick')") == "downloadCardImage()")
        page.click("#shTopSaveBtn")
        page.wait_for_timeout(600)
        evs = [json.loads(e) for e in events if e]
        self.assertTrue(any(e["event"] == "save_card" for e in evs), evs)
        ctx.close()

    def test_click_sends_cpa_click_without_personal_data(self):
        ctx, page, events = self._open_sheet(390)
        with ctx.expect_page() as newp:
            page.click("#shCpaLink")
        page.wait_for_timeout(500)
        self.assertTrue(newp.value.url.startswith("https://dbdbdeep.com/"))
        cpa = [json.loads(e) for e in events if e and '"cpa_click"' in e]
        self.assertEqual(len(cpa), 1)
        ev = cpa[0]
        self.assertEqual(ev["event"], "cpa_click")
        self.assertEqual(ev["props"], {"partner": "modooisa", "slot": "top_banner", "campaign": "naejipcut_cpa_2wk"})
        raw = json.dumps(ev, ensure_ascii=False).lower()
        for banned in ("cash", "inc", "price", "amount", "name", "region", "sgg", "단지", "연봉", "현금"):
            self.assertNotIn(banned, raw)
        ctx.close()


if __name__ == "__main__":
    unittest.main()
