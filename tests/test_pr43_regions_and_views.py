"""내집컷 PR #43 검증 — 검색·관심·건의 전용 화면 분리 + 경기·인천 분리 + 시·군·구 다중 선택 저장 + 반영된 건의 로그.

실행: python3 -m unittest discover -s tests -v  (저장소 루트에서)

- 정적: dist/index.html · dist/app.js · build_site.py
  * 홈 헤더(2027 정미년 배지 옆) 단지 검색 돋보기 버튼(#v2aTopSearch, 44px 터치 타깃·단일 선 SVG) + 1회성 업데이트 칩(#v2aUpdChip, 닫기 localStorage)
  * 홈 하단 보조 줄 = 관심 단지 · 임장 체크 · 건의하기 (단지 수는 data-v2a-rows 동적 바인딩 — 하드코딩 금지)
  * body[data-v2a-view] 전용 화면 search · watch · feedback + #v2aSubBar(← 홈 · 제목 · 보조 액션/돋보기)
  * 지역 선택 UI: 경기(GYEONGGI)·인천(INCHEON) 분리 버튼(구 METRO 버튼 없음) + 시·군·구 다중 선택 칩 박스(#regSggBox)
  * 건의하기 화면 안 반영된 건의 로그(실제 반영 건의만, 내부 ID·연락처 없음) · word-break: keep-all 보정
- 런타임(quickjs): 실제 app.js 코드 조각으로
  * parseRegionCodes/canonicalRegion: METRO → 경기+인천, 경기+인천 → METRO(구 링크 호환), 다중 대분류
  * matchRegion/matchSgg/passCoreFilters: 경기·인천 분리 판정, 시·군·구 다중 선택 필터
  * sanitizeCond/condKey: 구 저장값 METRO·sggs 배열 저장/복원, sggs 문자열 파싱
  * saveFilterState/restoreFilterState: ?reg=METRO / ?reg=GYEONGGI,INCHEON / ?sggs= 파라미터·localStorage 왕복
  * V2A 화면: 홈 돋보기→search, 하단→watch/feedback, 살 수 있는 집·버틸 수 있는 집 돋보기, 물리 뒤로가기(popstate) 홈 복귀
  * search 검색·인기 TOP·빈 결과 / watch 관심 목록·해제·빈 상태 / feedback 유형·글자수·전송 / 업데이트 칩 닫기 기억
  * 저장 조건의 경기·인천 + 시·군·구 필터가 재방문 홈·살 수 있는 집 계산에 반영
"""
import json
import os
import re
import sys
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

DIST = os.path.join(REPO_ROOT, "dist")
V2A_JS_START = "/* ── V2A 홈(첫 화면 A안)"
BOOT_START = 'var initQ = new URLSearchParams(location.search).get("q");'


def _sub_block(html):
    i = html.index('<!-- ── V2A 전용 서브 화면')
    j = html.index('<!-- 상단 딥 네이비 리서치 콘솔 -->')
    return html[i:j]


def _v2a_js(app_js):
    s = app_js.index(V2A_JS_START)
    e = app_js.index(BOOT_START, s)
    return app_js[s:e]


def _slice(text, a, b):
    s = text.index(a)
    return text[s:text.index(b, s)]


class PR43StaticTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(DIST, "index.html"), encoding="utf-8") as f:
            cls.index = f.read()
        with open(os.path.join(DIST, "app.js"), encoding="utf-8") as f:
            cls.app = f.read()
        with open(os.path.join(REPO_ROOT, "build_site.py"), encoding="utf-8-sig") as f:
            cls.source = f.read()
        cls.sub = _sub_block(cls.index)

    def test_app_js_matches_dist_and_syntax(self):
        self.assertEqual(self.app, bs.APP_JS_CODE)
        if esprima is not None:
            esprima.parseScript(self.app)

    def test_home_header_search_icon_next_to_2027_badge(self):
        html = self.index
        home = html[html.index('id="v2aHome"'):html.index('id="v2aSub"')]
        self.assertIn('class="v2a-top-r"', home)
        self.assertIn('id="v2aTopSearch" onclick="v2aOpenView(\'search\')" aria-label="단지 검색"', home)
        # 배지 옆(같은 우측 클러스터)에 온다
        self.assertLess(home.index("id=\"v2aTopSearch\""), home.index('id="v2aHome"') + home[home.index('id="v2aHome"'):].index("v2a-year"))
        top_r = home[home.index('class="v2a-top-r"'):home.index("</header>")]
        self.assertIn("v2aTopSearch", top_r)
        self.assertIn("v2a-year", top_r)
        # 단일 선 돋보기 SVG + 44px 터치 타깃 · 과한 테두리 없음
        btn = home[home.index('id="v2aTopSearch"'):home.index("</button>", home.index('id="v2aTopSearch"'))]
        self.assertIn("<svg", btn)
        self.assertIn("<circle", btn)
        self.assertEqual(btn.count("<path"), 1)
        self.assertIn(".v2a-search-btn { width: 44px; height: 44px;", self.index)
        self.assertIn("border: none; border-radius: 999px; background: transparent;", self.index)

    def test_home_footer_links_and_dynamic_count(self):
        # 2027-01-02 디자인 피드백 3): 관심 단지·임장 체크·청약 캘린더·부동산 뉴스는 4×2 아이콘 그리드 2행으로, 건의하기는 그리드 아래 링크 1개로
        html = self.index
        home = html[html.index('id="v2aHome"'):html.index('id="v2aSub"')]
        dock = home[home.index('<nav class="v2a-dock"'):home.index('</nav>', home.index('<nav class="v2a-dock"'))]
        foot = home[home.index('<footer class="v2a-links">'):home.index("</footer>")]
        self.assertEqual(dock.count('onclick="v2aOpenView(\'watch\')"'), 1)
        self.assertEqual(dock.count('onclick="v2aLink(\'imjang\')"'), 1)
        self.assertIn("onclick=\"v2aOpenView('watch')\"", dock)
        self.assertIn("onclick=\"v2aLink('imjang')\"", dock)
        self.assertIn("onclick=\"v2aOpenView('feedback')\">앱 건의·오류 제보 →</button>", foot)
        # 옛 급매 보기·임장 체크리스트·하드코딩 단지 수는 홈 하단에서 정리됐다
        self.assertNotIn("급매 보기", foot)
        self.assertNotIn("임장 체크리스트", foot)
        # 단지 수는 실데이터 바인딩(data-v2a-rows)으로 검색·건의 화면에 동적 노출
        sec = html[html.index('<!-- ── V2A 홈'):html.index('<!-- 상단 딥 네이비 리서치 콘솔 -->')]
        self.assertGreaterEqual(sec.count("data-v2a-rows"), 2)
        self.assertIn("전국 <span data-v2a-rows>{n_items:,}개 단지</span>", self.source[self.source.index("def build_v2a_home_html("):self.source.index("V2A_CSS = r'''")])
        m = re.search(r"data-v2a-rows>([\d,]+)개 단지<", sec)
        self.assertTrue(m)
        sub_n = re.search(r'class="sub-line">내 현금·월급 컷에 딱 드는 집 · 전국 ([\d,]+)개 단지', html)
        self.assertEqual(m.group(1), sub_n.group(1))

    def test_one_time_update_chip_is_thin_and_dismissible(self):
        html = self.index
        home = html[html.index('id="v2aHome"'):html.index('id="v2aSub"')]
        self.assertIn('id="v2aUpdChip"', home)
        self.assertIn("건의 반영 · 14:40 접수→15:30 개선 · 평형대 필터", home)
        self.assertIn('onclick="v2aOpenView(\'feedback\')"', home)
        self.assertIn('onclick="v2aDismissUpdateChip()" aria-label="업데이트 안내 닫기"', home)
        self.assertIn('localStorage.getItem("naejipcut_upd_43_v3") === "1"', self.app)
        self.assertIn('localStorage.setItem("naejipcut_upd_43_v3", "1")', self.app)
        self.assertIn(".v2a-upd-go { flex: 1 1 auto; min-width: 0; display: flex; align-items: center; gap: 6px; height: 30px;", self.index)

    def test_sub_views_search_watch_feedback_and_state_machine(self):
        sub = self.sub
        for pid, label in [("v2aViewSearch", "단지 검색"), ("v2aViewWatch", "관심 단지"), ("v2aViewFeedback", "건의하기")]:
            self.assertEqual(sub.count('id="%s"' % pid), 1, pid)
            self.assertIn('aria-label="%s"' % label, sub)
        for view in ["search", "watch", "feedback"]:
            self.assertIn('body.v2a-on[data-v2a-view="%s"] #v2aSub' % view, self.index)
            self.assertIn('body.v2a-on[data-v2a-view="%s"] #v2aHome' % view, self.index)
            self.assertIn('body[data-v2a-view="%s"] #v2aView%s' % (view, view.capitalize()), self.index)
        # 공통 상단 바: ← 홈 · 제목 · (살 수 있는 집/버틸 수 있는 집) 돋보기 + 조건 수정
        bar = sub[sub.index('id="v2aSubBar"'):sub.index("</header>", sub.index('id="v2aSubBar"'))]
        self.assertIn('id="v2aSubSearch" onclick="v2aOpenView(\'search\')" aria-label="단지 검색" hidden', bar)
        self.assertIn('id="v2aSubAct" onclick="v2aSubAction()" hidden>조건 수정</button>', bar)
        self.assertIn(".v2a-subsearch { width: 36px; height: 36px;", self.index)
        # 검색 화면: 입력·지우기·빠른 검색어·결과
        self.assertIn('id="v2aSearchInput"', sub)
        self.assertIn('oninput="v2aSearchInput(this.value)"', sub)
        self.assertIn('id="v2aSearchClear" onclick="v2aSearchClear()"', sub)
        self.assertEqual(sub.count("v2a-sq-chip"), 5)
        self.assertIn('id="v2aSearchMeta"', sub)
        self.assertIn('id="v2aSearchResults"', sub)
        # 관심 단지 화면
        self.assertIn('id="v2aWatchBody"', sub)
        # 건의하기 화면: 기존 모달과 별개 전용 폼
        self.assertIn('id="v2aFbContent"', sub)
        self.assertIn('id="v2aFbSubmit" onclick="v2aFbSubmit()">건의 보내기</button>', sub)
        self.assertIn("data-v2a-fb-cat=\"feature\"", sub)
        self.assertIn("data-v2a-fb-cat=\"data\"", sub)
        self.assertIn("data-v2a-fb-cat=\"other\"", sub)

    def test_feedback_view_has_reflected_log_without_internal_ids(self):
        sub = self.sub
        log = sub[sub.index('aria-label="반영된 건의"'):sub.index("</section>", sub.index('aria-label="반영된 건의"'))]
        self.assertIn("<b>반영된 건의</b>", log)
        self.assertIn('<time datetime="2026-12-26">2026-12-26</time>', log)
        self.assertIn("경기·인천 분리 &amp; 시·군·구 다중 선택 저장", log)
        self.assertIn("반영 완료", log)
        self.assertGreaterEqual(log.count("<li>"), 2)
        # 내부 ID·연락처·이모지 없음
        for bad in ["1798274848122", "1797994187989", "d596", "57c2", "@", "010-", "이메일"]:
            self.assertNotIn(bad, log, bad)
        for bad in ["🔗", "⭐", "⚖️", "🔥", "✨", "💡"]:
            self.assertNotIn(bad, sub, bad)

    def test_region_filter_button_split_gyeonggi_incheon_and_sgg_box(self):
        html = self.index
        panel = html[html.index('id="filterPanel"'):html.index('id="viewSearch"')]
        self.assertIn('data-r="GYEONGGI" aria-pressed="false" onclick="toggleRegion(\'GYEONGGI\')">경기</button>', panel)
        self.assertIn('data-r="INCHEON" aria-pressed="false" onclick="toggleRegion(\'INCHEON\')">인천</button>', panel)
        self.assertNotIn('data-r="METRO"', panel)
        self.assertNotIn(">경기·인천</button>", panel)
        # 10개 대분류 = 5열 2줄 (전국·서울·경기·인천·부산 / 대구·대전·광주·울산·기타 지방)
        self.assertEqual(panel.count('class="reg-btn'), 10)
        # 시·군·구 다중 선택 박스
        self.assertIn('id="regSggBox" hidden', panel)
        self.assertIn('id="regSggChips" role="group" aria-label="시·군·구 다중 선택"', panel)
        self.assertIn('id="regSggClear" onclick="clearSggs()"', panel)
        self.assertIn("여러 개 선택 가능", panel)
        self.assertIn(".reg-sgg-chips { display: flex; flex-wrap: wrap; gap: 5px; max-height: 148px;", html)
        self.assertIn("#v2aViewInput #filterPanel .sgg-chip.on { background: linear-gradient(135deg, #F0D9A8 0%, #D8B878 55%, #B78D46 100%);", html)

    def test_keep_all_on_survive_guide_line(self):
        # '버틸 수 있는 집' 안내 문구가 한 글자씩 줄바꿈되지 않도록 keep-all
        self.assertIn(".v2a-detmeta { margin-top: 12px; font-size: 12px; font-weight: 700; color: #6B7684; letter-spacing: -0.15px; word-break: keep-all; line-height: 1.45; text-wrap: balance; }", self.index)

    def test_new_css_classes_do_not_collide_outside_block(self):
        marker = "/* ══ V2A 전용 서브 화면(42행)"
        i = self.index.find(marker)
        j = self.index.find("</style>", i)
        new_css = self.index[i:j]
        old_css = self.index[:i] + self.index[j:]
        new_cls = set(re.findall(r"\.(v2a-[a-z0-9-]+)", new_css))
        old_cls = set(re.findall(r"\.(v2a-[a-z0-9-]+)", old_css))
        allowed = {"v2a-cta", "v2a-ledger", "v2a-on", "v2a-verdict"}
        self.assertEqual(sorted((new_cls & old_cls) - allowed), [])

    def test_js_contract_strings(self):
        js = _v2a_js(self.app)
        for needle in [
            'search: "단지 검색", watch: "관심 단지", feedback: "건의하기"',
            "function v2aSearchRows(q)",
            "function v2aSearchRowHtml(d)",
            "function v2aRenderSearch()",
            "function v2aSearchInput(val)",
            "function v2aSearchTag(word)",
            "function v2aSearchClear()",
            "function v2aWatchRows()",
            "function v2aRenderWatch()",
            "function v2aWatchRemove(cid)",
            "function v2aFbSetCat(cat)",
            "function v2aFbOnInput()",
            "function v2aRenderFeedback()",
            "function v2aFbSubmit()",
            "function v2aInitUpdateChip()",
            "function v2aDismissUpdateChip()",
            'fetch("/api/feedback", { method: "POST"',
            '["buy", "survive", "input", "card", "search", "watch", "feedback", "rank", "myhomes"].indexOf(view)',
            'if (cond && cond.sggs && cond.sggs.length && typeof filterSggLabel === "function") extra = " · " + filterSggLabel(cond.sggs);',
        ]:
            self.assertIn(needle, js, needle)
        # 새 V2A 코드에 이모지 없음
        for bad in ["🔗", "⭐", "⚖️", "🔥", "✨", "💡", "🚀"]:
            self.assertNotIn(bad, js, bad)


# ── 실제 app.js 지역 조각 런타임 하네스 ───────────────────────────────
REGION_HARNESS_JS = r'''
var __out = {};
var __ls = {};
var localStorage = {
  getItem: function (k) { return Object.prototype.hasOwnProperty.call(__ls, k) ? __ls[k] : null; },
  setItem: function (k, v) { __ls[k] = String(v); }
};
function URLSearchParams(q) {
  this._m = {};
  var s = String(q || "").replace(/^\?/, "");
  if (s) s.split("&").forEach(function (kv) {
    if (!kv) return;
    var i = kv.indexOf("=");
    var k = i === -1 ? kv : kv.slice(0, i);
    var v = i === -1 ? "" : kv.slice(i + 1);
    this._m[decodeURIComponent(k.replace(/\+/g, " "))] = decodeURIComponent(v.replace(/\+/g, " "));
  }, this);
}
URLSearchParams.prototype.get = function (k) { return Object.prototype.hasOwnProperty.call(this._m, k) ? this._m[k] : null; };
URLSearchParams.prototype.set = function (k, v) { this._m[k] = String(v); };
URLSearchParams.prototype.delete = function (k) { delete this._m[k]; };
URLSearchParams.prototype.has = function (k) { return Object.prototype.hasOwnProperty.call(this._m, k); };
URLSearchParams.prototype.toString = function () {
  var self = this;
  return Object.keys(this._m).map(function (k) { return encodeURIComponent(k) + "=" + encodeURIComponent(self._m[k]); }).join("&");
};
function __El(data) { this.attrs = data || {}; this.classes = {}; var self = this;
  this.classList = { toggle: function (c, on) { self.classes[c] = !!on; }, add: function (c) { self.classes[c] = true; }, remove: function (c) { self.classes[c] = false; }, contains: function (c) { return !!self.classes[c]; } };
  this.getAttribute = function (k) { return Object.prototype.hasOwnProperty.call(self.attrs, k) ? self.attrs[k] : null; };
  this.setAttribute = function (k, v) { self.attrs[k] = String(v); };
}
var __regBtns = [];
var __ids = {};
function __mk(id) {
  if (!__ids[id]) {
    __ids[id] = { id: id, style: {}, value: "", textContent: "", innerHTML: "", hidden: false, attrs: {},
      classList: { toggle: function (c, on) { this["_" + c] = !!on; }, add: function () {}, remove: function () {}, contains: function (c) { return !!this["_" + c]; } },
      getAttribute: function (k) { return this.attrs[k] == null ? null : this.attrs[k]; },
      setAttribute: function (k, v) { this.attrs[k] = String(v); } };
  }
  return __ids[id];
}
var document = {
  body: { classList: { toggle: function () {}, add: function () {}, remove: function () {}, contains: function () { return false; } } },
  getElementById: function (id) { return __mk(id); },
  querySelectorAll: function (sel) { return sel === ".reg-btn" ? __regBtns : []; }
};
var history = { lastUrl: "", replaceState: function (a, b, url) { history.lastUrl = url; __out.lastUrl = url; } };
var location = { search: "", origin: "https://x", pathname: "/" };
function fmtEok(m) { return String(m); }
function syncFirstHomeBtn() {}
function syncHh300Btn() {}
function clampCashValue(v) { return v; }
function escHtml(s) { return String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;"); }
var curMode = "LIVE", curRegion = "ALL", curCash = 30000, curHouses = 1, curFirstHome = 0, curIncome = 10000;
var curGoal = "MAX", curHh300 = true, curNetMonthly = 0, curSgg = "ALL", curSggs = [], curAreaF = "ALL", curAgeF = "ALL", curHhF = 0, curPriceF = "ALL", curSortF = "DEFAULT";
function showAppToast() {}
function renderAll() { __out.renders = (__out.renders || 0) + 1; }
function updateSggOptions() {}
function loadCompareList() { return []; }
function updateFavBadge() {}
function updateCompareBar() {}
function renderNewOpenBanner() {}
function renderThresholdCard() {}
function renderFlexCard() {}
function saveFilterState() {}
var pristineLanding = false, landingFocusPending = false, needsOwnConditionLanding = false, __cmpCache = {};
'''

SAMPLE_ROWS_JS = r'''
function __row(id, grp, sgg) {
  var a = new Array(29).fill(0);
  a[0] = id; a[1] = grp; a[2] = sgg; a[5] = 500; a[6] = 50000; return a;
}
var ROWS = [
  __row("A", "SEOUL", "강남구"),
  __row("B", "METRO", "성남시 분당구"),
  __row("C", "METRO", "수원시 영통구"),
  __row("D", "METRO", "연수구"),
  __row("E", "METRO", "부평구"),
  __row("F", "BUSAN", "해운대구")
];
var __regData = [["ALL", "ALL"], ["SEOUL", "SEOUL"], ["GYEONGGI", "GYEONGGI"], ["INCHEON", "INCHEON"], ["BUSAN", "BUSAN"], ["LOCAL", "LOCAL"]];
__regBtns = __regData.map(function (p) { return new __El({ "data-r": p[0] }); });
'''


def _run_region(body_js, setup_js=""):
    if quickjs is None:
        raise unittest.SkipTest("quickjs 패키지가 없어 실행 테스트를 건너뜁니다")
    app = bs.APP_JS_CODE
    ctx = quickjs.Context()
    ctx.eval(REGION_HARNESS_JS)
    ctx.eval(_slice(app, "function filterRegionLabel(r) {", "function updateFilterSummary() {"))
    ctx.eval(_slice(app, "var REGION_GYEONGGI_PREFIXES", "function updateSggOptions() {"))
    # 지역 선택 UI(경기/인천 버튼·시·군·구 칩)도 실제 코드 그대로
    ctx.eval(_slice(app, "/* ── 43행: 지역 선택 UI", "function toggleAdvPanel() {"))
    ctx.eval(_slice(app, "function sanitizeCond(c) {", "function eligibleUnder(cond) {"))
    ctx.eval(_slice(app, "function saveFilterState() {", "/* ── 공유용 조건 딥링크"))
    ctx.eval(_slice(app, "function setRegion(r) {", "function setPresetCash(val) {"))
    ctx.eval(SAMPLE_ROWS_JS)
    if setup_js:
        ctx.eval(setup_js)
    ctx.eval(body_js)
    return json.loads(ctx.eval("JSON.stringify(__out)"))


@unittest.skipIf(quickjs is None, "quickjs 없음")
class RegionLogicRuntimeTest(unittest.TestCase):
    def test_metro_compat_and_gyeonggi_incheon_split(self):
        out = _run_region(r'''
          __out.metro = parseRegionCodes("METRO");
          __out.gg = parseRegionCodes("GYEONGGI");
          __out.ic = parseRegionCodes("INCHEON");
          __out.canonBoth = canonicalRegion("GYEONGGI,INCHEON");
          __out.canonRev = canonicalRegion("INCHEON,GYEONGGI");
          __out.canonGg = canonicalRegion("GYEONGGI");
          __out.canonCombo = canonicalRegion("GYEONGGI,SEOUL");
          __out.canonAll = canonicalRegion("ALL");
          var B = ROWS[1], C = ROWS[2], D = ROWS[3], E = ROWS[4], A = ROWS[0];
          __out.m = {
            gg_b: matchRegion(B, "GYEONGGI"), gg_c: matchRegion(C, "GYEONGGI"), gg_d: matchRegion(D, "GYEONGGI"), gg_e: matchRegion(E, "GYEONGGI"), gg_a: matchRegion(A, "GYEONGGI"),
            ic_b: matchRegion(B, "INCHEON"), ic_d: matchRegion(D, "INCHEON"), ic_e: matchRegion(E, "INCHEON"), ic_a: matchRegion(A, "INCHEON"),
            metro_b: matchRegion(B, "METRO"), metro_d: matchRegion(D, "METRO"), metro_a: matchRegion(A, "METRO"),
            combo_b: matchRegion(B, "SEOUL,GYEONGGI"), combo_a: matchRegion(A, "SEOUL,GYEONGGI"), combo_d: matchRegion(D, "SEOUL,GYEONGGI"),
            ggBoth: matchRegion(D, "GYEONGGI,INCHEON")
          };
          __out.lbl = [filterRegionLabel("METRO"), filterRegionLabel("GYEONGGI"), filterRegionLabel("INCHEON"), filterRegionLabel("SEOUL,GYEONGGI"), filterRegionLabel("ALL")];
          __out.sggLbl = [filterSggLabel(["성남시 분당구"]), filterSggLabel(["성남시 분당구", "수원시 영통구"]), filterSggLabel([])];
        ''')
        self.assertEqual(out["metro"], ["GYEONGGI", "INCHEON"])
        self.assertEqual(out["gg"], ["GYEONGGI"])
        self.assertEqual(out["ic"], ["INCHEON"])
        self.assertEqual(out["canonBoth"], "METRO")   # 경기+인천 함께 선택 = 구 METRO 와 호환
        self.assertEqual(out["canonRev"], "METRO")
        self.assertEqual(out["canonGg"], "GYEONGGI")
        self.assertEqual(out["canonCombo"], "SEOUL,GYEONGGI")
        self.assertEqual(out["canonAll"], "ALL")
        m = out["m"]
        self.assertTrue(m["gg_b"] and m["gg_c"] and not m["gg_d"] and not m["gg_e"] and not m["gg_a"])
        self.assertTrue(m["ic_d"] and m["ic_e"] and not m["ic_b"] and not m["ic_a"])
        self.assertTrue(m["metro_b"] and m["metro_d"] and not m["metro_a"])  # 구 METRO 는 경기+인천 둘 다
        self.assertTrue(m["combo_b"] and m["combo_a"] and not m["combo_d"])
        self.assertTrue(m["ggBoth"])
        self.assertEqual(out["lbl"], ["경기·인천", "경기", "인천", "서울·경기", "전국"])
        self.assertEqual(out["sggLbl"], ["성남시 분당구", "성남시 분당구 외 1곳", ""])

    def test_sgg_multiselect_filter_and_saved_condition_roundtrip(self):
        out = _run_region(r'''
          var savedOld = { mode: "LIVE", reg: "METRO", cash: 20000, goal: "MAX", inc: 10000, net: 0, houses: 1, first: 0, hh300: 1 };
          var cOld = sanitizeCond(savedOld);
          __out.old = { reg: cOld.reg, sggs: cOld.sggs,
            passB: passCoreFilters(ROWS[1], cOld), passD: passCoreFilters(ROWS[3], cOld), passA: passCoreFilters(ROWS[0], cOld) };
          var cGg = sanitizeCond({ mode: "LIVE", reg: "GYEONGGI", cash: 20000, sggs: ["성남시 분당구", "수원시 영통구"] });
          __out.gg = { reg: cGg.reg, sggs: cGg.sggs,
            A: passCoreFilters(ROWS[0], cGg), B: passCoreFilters(ROWS[1], cGg), C: passCoreFilters(ROWS[2], cGg), D: passCoreFilters(ROWS[3], cGg) };
          var cOne = sanitizeCond({ mode: "LIVE", reg: "GYEONGGI", cash: 20000, sggs: "성남시 분당구, 수원시 영통구" });
          __out.fromStr = cOne.sggs;
          __out.keyDiff = condKey(cGg) !== condKey(sanitizeCond({ mode: "LIVE", reg: "GYEONGGI", cash: 20000 }));
          __out.keyOrderSame = condKey(cGg) === condKey(sanitizeCond({ mode: "LIVE", reg: "GYEONGGI", cash: 20000, sggs: ["수원시 영통구", "성남시 분당구"] }));
          var cBad = sanitizeCond({ reg: "GYEONGGI,SEOUL;X", sggs: ["<script>x</script>", "", "강남구"] });
          __out.bad = { reg: cBad.reg, sggs: cBad.sggs };
          curRegion = "GYEONGGI"; curSggs = ["성남시 분당구", "수원시 영통구"];
          __out.curCond = currentCond().sggs;
          __out.summary = buildFilterSummary();
        ''')
        o = out["old"]
        self.assertEqual(o["reg"], "METRO")  # 구 저장값은 그대로 경기+인천으로 해석
        self.assertEqual(o["sggs"], [])
        self.assertTrue(o["passB"] and o["passD"] and not o["passA"])
        g = out["gg"]
        self.assertEqual(g["reg"], "GYEONGGI")
        self.assertEqual(g["sggs"], ["성남시 분당구", "수원시 영통구"])
        self.assertFalse(g["A"])   # 서울 강남구
        self.assertTrue(g["B"])    # 경기 성남시 분당구
        self.assertTrue(g["C"])    # 경기 수원시 영통구
        self.assertFalse(g["D"])   # 인천 연수구 (경기 선택이면 제외)
        self.assertEqual(out["fromStr"], ["성남시 분당구", "수원시 영통구"])
        self.assertTrue(out["keyDiff"])
        self.assertTrue(out["keyOrderSame"])
        self.assertEqual(out["bad"]["reg"], "GYEONGGI")
        self.assertIn("강남구", out["bad"]["sggs"])
        self.assertEqual(len(out["bad"]["sggs"]), len(set(out["bad"]["sggs"])))  # 중복 제거
        self.assertFalse(any(("<" in x or ">" in x) for x in out["bad"]["sggs"]))
        self.assertEqual(out["curCond"], ["성남시 분당구", "수원시 영통구"])
        self.assertIn("경기", out["summary"])
        self.assertIn("성남시 분당구 외 1곳", out["summary"])

    def test_restore_and_save_url_and_localstorage_compat(self):
        out = _run_region(r'''
          location.search = "?mode=LIVE&reg=METRO&cash=20000&inc=10000";
          restoreFilterState();
          __out.metro = { reg: curRegion, onGG: __regBtns[2].classes.active, onIC: __regBtns[3].classes.active, onAll: __regBtns[0].classes.active, sggs: curSggs };
        ''')
        self.assertEqual(out["metro"]["reg"], "METRO")
        self.assertTrue(out["metro"]["onGG"] and out["metro"]["onIC"])
        self.assertFalse(out["metro"]["onAll"])
        self.assertEqual(out["metro"]["sggs"], [])

        out2 = _run_region(r'''
          location.search = "?mode=LIVE&reg=GYEONGGI,INCHEON&sggs=" + encodeURIComponent("성남시 분당구,연수구") + "&cash=20000&inc=10000";
          restoreFilterState();
          __out.p = { reg: curRegion, sggs: curSggs, onGG: __regBtns[2].classes.active, onIC: __regBtns[3].classes.active, onS: __regBtns[1].classes.active };
          saveFilterState();
          __out.url = history.lastUrl;
          __out.saved = JSON.parse(localStorage.getItem("jikno_filter_state"));
        ''')
        self.assertEqual(out2["p"]["reg"], "METRO")  # 경기+인천 → 구 METRO 로 정규화
        self.assertEqual(out2["p"]["sggs"], ["성남시 분당구", "연수구"])
        self.assertTrue(out2["p"]["onGG"] and out2["p"]["onIC"] and not out2["p"]["onS"])
        self.assertIn("reg=METRO", out2["url"])
        self.assertIn("sggs=", out2["url"])
        self.assertEqual(out2["saved"]["sggs"], ["성남시 분당구", "연수구"])
        self.assertEqual(out2["saved"]["reg"], "METRO")

        # 저장된 필터 상태(경기 단독 + 시·군·구) → URL 없이 복원
        out3 = _run_region(r'''
          localStorage.setItem("jikno_filter_state", JSON.stringify({ mode: "LIVE", reg: "GYEONGGI", cash: 30000, goal: "MAX", inc: 10000, net: 0, houses: 1, first: 0, hh300: 1, sggs: ["용인시 기흥구", "성남시 분당구"] }));
          location.search = "";
          restoreFilterState();
          __out.ls = { reg: curRegion, sggs: curSggs, onGG: __regBtns[2].classes.active, onIC: __regBtns[3].classes.active };
        ''')
        self.assertEqual(out3["ls"]["reg"], "GYEONGGI")
        self.assertEqual(out3["ls"]["sggs"], ["성남시 분당구", "용인시 기흥구"])
        self.assertTrue(out3["ls"]["onGG"] and not out3["ls"]["onIC"])

        # URL 에 reg 만 명시되면 저장된 sggs 는 이어받지 않는다(공유 링크 오염 방지)
        out4 = _run_region(r'''
          localStorage.setItem("jikno_filter_state", JSON.stringify({ mode: "LIVE", reg: "GYEONGGI", cash: 30000, sggs: ["용인시 기흥구"] }));
          location.search = "?mode=LIVE&reg=SEOUL&cash=30000";
          restoreFilterState();
          __out.share = { reg: curRegion, sggs: curSggs };
        ''')
        self.assertEqual(out4["share"], {"reg": "SEOUL", "sggs": []})

    def test_toggle_region_and_sgg_chips(self):
        out = _run_region(r'''
          location.search = "?mode=LIVE&reg=ALL&cash=30000";
          restoreFilterState();
          toggleRegion("GYEONGGI");
          __out.gg = { reg: curRegion, boxHidden: __mk("regSggBox").hidden, chips: __mk("regSggChips").innerHTML, lbl: __mk("regSggLbl").textContent };
          toggleSgg("성남시 분당구");
          toggleSgg("수원시 영통구");
          __out.sel = { sggs: curSggs.slice(), sum: __mk("regSggSum").textContent, clearHidden: __mk("regSggClear").hidden, onChip: __mk("regSggChips").innerHTML.indexOf("sgg-chip on") !== -1 };
          toggleSgg("성남시 분당구");
          __out.one = curSggs.slice();
          toggleRegion("INCHEON");
          __out.both = { reg: curRegion, sggs: curSggs.slice(), chips: __mk("regSggChips").innerHTML };
          toggleRegion("INCHEON");  // 인천만 빼면 경기 + 기존 시·군·구 유지
          __out.backGg = { reg: curRegion, sggs: curSggs.slice() };
          toggleRegion("BUSAN");    // 경기·부산 함께 → 경기 시·군·구는 유지
          __out.multi = { reg: curRegion, sggs: curSggs.slice() };
          toggleRegion("GYEONGGI"); // 경기 빼면 경기 시·군·구는 정리
          __out.busanOnly = { reg: curRegion, sggs: curSggs.slice() };
          clearSggs();
          __out.cleared = curSggs.slice();
          toggleRegion("ALL");
          __out.all = { reg: curRegion, boxHidden: __mk("regSggBox").hidden };
        ''')
        self.assertEqual(out["gg"]["reg"], "GYEONGGI")
        self.assertFalse(out["gg"]["boxHidden"])
        self.assertIn("성남시 분당구", out["gg"]["chips"])
        self.assertIn("수원시 영통구", out["gg"]["chips"])
        self.assertNotIn("연수구", out["gg"]["chips"])   # 경기 선택 시 인천 구는 안 나온다(경기·인천 분리)
        self.assertIn("경기 시·군·구", out["gg"]["lbl"])
        self.assertEqual(out["sel"]["sggs"], ["성남시 분당구", "수원시 영통구"])
        self.assertIn("2곳 선택", out["sel"]["sum"])
        self.assertFalse(out["sel"]["clearHidden"])
        self.assertTrue(out["sel"]["onChip"])
        self.assertEqual(out["one"], ["수원시 영통구"])
        self.assertEqual(out["both"]["reg"], "METRO")
        self.assertIn("연수구", out["both"]["chips"])     # 인천 선택 시 인천 구 칩
        self.assertEqual(out["both"]["sggs"], ["수원시 영통구"])  # 경기+인천(METRO) 안의 시·군·구는 유지
        self.assertEqual(out["backGg"]["reg"], "GYEONGGI")
        self.assertEqual(out["backGg"]["sggs"], ["수원시 영통구"])
        self.assertEqual(out["multi"]["reg"], "GYEONGGI,BUSAN")
        self.assertEqual(out["multi"]["sggs"], ["수원시 영통구"])
        self.assertEqual(out["busanOnly"]["reg"], "BUSAN")
        self.assertEqual(out["busanOnly"]["sggs"], [])
        self.assertEqual(out["cleared"], [])
        self.assertEqual(out["all"]["reg"], "ALL")
        self.assertTrue(out["all"]["boxHidden"])


# ── V2A 새 화면 런타임 하네스 ─────────────────────────────────────────
V2A_PR43_HEAD = r'''
var __out = {};
var __tracked = [];
var __log = [];
var __toasts = [];
var __fetchCalls = [];
var __histBacks = 0, __histPushes = 0, __histReplaces = 0;
var __winListeners = [];
function setTimeout(fn, ms) { return 0; }
function El(id) {
  this.id = id || ""; this.style = {}; this.attrs = {}; this.textContent = ""; this.innerHTML = "";
  this.hidden = false; this.value = ""; this.children = []; this.parentNode = null; this.className = "";
  var cls = {};
  this.classList = {
    add: function (c) { cls[c] = true; }, remove: function (c) { cls[c] = false; },
    toggle: function (c, on) { if (on === undefined) on = !cls[c]; cls[c] = !!on; return !!cls[c]; },
    contains: function (c) { return !!cls[c]; }
  };
}
El.prototype.setAttribute = function (k, v) { this.attrs[k] = String(v); this[k] = v; };
El.prototype.getAttribute = function (k) { return Object.prototype.hasOwnProperty.call(this.attrs, k) ? this.attrs[k] : null; };
El.prototype.addEventListener = function () {};
El.prototype.appendChild = function (c) { if (c.parentNode) c.parentNode.removeChild(c); this.children.push(c); c.parentNode = this; return c; };
El.prototype.removeChild = function (c) { var i = this.children.indexOf(c); if (i !== -1) this.children.splice(i, 1); c.parentNode = null; return c; };
El.prototype.insertBefore = function (c, ref) { if (c.parentNode) c.parentNode.removeChild(c); var i = this.children.indexOf(ref); if (i === -1) this.children.push(c); else this.children.splice(i, 0, c); c.parentNode = this; return c; };
Object.defineProperty(El.prototype, "nextSibling", { get: function () { if (!this.parentNode) return null; var i = this.parentNode.children.indexOf(this); return this.parentNode.children[i + 1] || null; } });
var __els = {};
var __rowNodes = [];
function __mk(id) { if (!__els[id]) __els[id] = new El(id); return __els[id]; }
var __bodyAttr = {};
var __bodyCls = {};
var document = {
  body: {
    classList: { add: function (c) { __bodyCls[c] = true; }, remove: function (c) { __bodyCls[c] = false; }, toggle: function (c, on) { if (on === undefined) on = !__bodyCls[c]; __bodyCls[c] = !!on; return !!__bodyCls[c]; }, contains: function (c) { return !!__bodyCls[c]; } },
    setAttribute: function (k, v) { __bodyAttr[k] = String(v); },
    getAttribute: function (k) { return Object.prototype.hasOwnProperty.call(__bodyAttr, k) ? __bodyAttr[k] : null; }
  },
  getElementById: function (id) { return __mk(id); },
  querySelectorAll: function (sel) { if (sel === "[data-v2a-rows]") return __rowNodes; return []; },
  createElement: function (tag) { return new El(tag); }
};
var __hist = {
  state: null, stack: [null],
  pushState: function (st) { __histPushes++; this.stack.push(st); this.state = st; },
  replaceState: function (st) { __histReplaces++; this.stack[this.stack.length - 1] = st; this.state = st; },
  back: function () { __histBacks++; if (this.stack.length > 1) this.stack.pop(); this.state = this.stack[this.stack.length - 1] || null; __firePop(this.state); }
};
function __firePop(st) { for (var i = 0; i < __winListeners.length; i++) __winListeners[i]({ state: st }); }
var window = {
  DATA_DATE: "2026.12.26", history: __hist, location: { href: "https://x/" },
  radarTrack: function (ev) { __tracked.push(ev); },
  scrollTo: function () {},
  addEventListener: function (ev, fn) { if (ev === "popstate") __winListeners.push(fn); }
};
var ROWS = [], ROW_MAP = new Map();
var isFullLoaded = false, isLiteLoaded = true;
var hasFilterQuery = false, needsOwnConditionLanding = false, initQ = null;
var __saved = null, __favs = [], __ls = {};
var __flexRenders = 0, __saveOk = true;
var localStorage = {
  getItem: function (k) { return Object.prototype.hasOwnProperty.call(__ls, k) ? __ls[k] : null; },
  setItem: function (k, v) { __ls[k] = String(v); }
};
function sanitizeCond(c) {
  c = c || {};
  var sggs = c.sggs ? (typeof c.sggs === "string" ? c.sggs.split(",") : c.sggs.slice()).sort() : [];
  return { mode: c.mode === "GAP" ? "GAP" : "LIVE", reg: c.reg || "ALL", cash: Number(c.cash) || 0, houses: c.houses || 1,
           first: c.first ? 1 : 0, inc: Number(c.inc) || 0, goal: c.goal || "MAX", hh300: c.hh300 !== 0, net: Number(c.net) || 0, sggs: sggs };
}
function condKey(c) { c = sanitizeCond(c); return [c.mode, c.reg, c.cash, c.houses, c.first, c.inc, c.goal, c.hh300 ? 1 : 0, c.net, c.sggs.join(",")].join("|"); }
var curMode = "LIVE", curRegion = "ALL", curCash = 30000, curIncome = 10000, curHouses = 1, curFirstHome = 0, curNetMonthly = 0, curSggs = [];
function currentCond() { return sanitizeCond({ mode: curMode, reg: curRegion, cash: curCash, houses: curHouses, first: curFirstHome, inc: curIncome, goal: "MAX", hh300: true, net: curNetMonthly, sggs: curSggs }); }
function withCond(cond, fn) {
  var a = curMode, b = curIncome, c = curHouses, d = curFirstHome;
  curMode = cond.mode; curIncome = cond.inc; curHouses = cond.first ? 1 : cond.houses; curFirstHome = cond.first ? 1 : 0;
  try { return fn(); } finally { curMode = a; curIncome = b; curHouses = c; curFirstHome = d; }
}
function matchRegion(d, reg) { if (reg === "ALL") return true; return d.grp === reg; }
function passCoreFilters(d, cond) {
  if (!d || !d.ok) return false;
  if (cond.reg && cond.reg !== "ALL") {
    var codes = cond.reg === "METRO" ? ["GYEONGGI", "INCHEON"] : cond.reg.split(",");
    if (codes.indexOf(d.grp) === -1) return false;
  }
  if (cond.sggs && cond.sggs.length && cond.sggs.indexOf(String(d[2])) === -1) return false;
  return true;
}
function calcRealBurden(d, mode) { return d.req; }
function calcStressInfo(d) { if (curMode !== "LIVE") return null; return { hasLoan: true, m4: d.m4 }; }
function estimateNetMonthlyMan(a) { if (!a || a <= 0) return 0; var r = a <= 4000 ? 0.88 : (a <= 6000 ? 0.84 : (a <= 8000 ? 0.81 : (a <= 10000 ? 0.78 : (a <= 15000 ? 0.73 : 0.68)))); return Math.round(a * r / 12); }
function fmtEok(m) { m = Math.round(m || 0); if (m <= 0) return "데이터 없음"; var e = Math.floor(m / 10000), r = m % 10000; if (e > 0 && r > 0) return e + "억 " + r.toLocaleString() + "만"; if (e > 0) return e + "억 원"; return r.toLocaleString() + "만 원"; }
function fmtHhCount(hh) { hh = Number(hh || 0); return hh > 0 ? hh.toLocaleString() + "세대" : "세대수 확인중"; }
function cleanStr(s) { return String(s || "").toLowerCase().split(" ").join(""); }
function shortCashText(v) { v = Math.round(Number(v) || 0); if (v >= 10000) return (Math.round((v / 10000) * 10) / 10) + "억"; return v.toLocaleString() + "만 원"; }
function shortIncomeText(v) { v = Number(v) || 0; if (v <= 0) return "소득 제한 없음"; if (v >= 10000) return "연봉 " + (Math.round((v / 10000) * 10) / 10) + "억"; return "연봉 " + (Math.round((v / 1000) * 10) / 10) + "천만"; }
function filterSggLabel(sggs) { if (!sggs || !sggs.length) return ""; return sggs.length === 1 ? sggs[0] : (sggs[0] + " 외 " + (sggs.length - 1) + "곳"); }
function getSavedCondition() { return __saved; }
function compareSavedCondition() { return null; }
function applyCondToCurrent(c) {
  __log.push("apply");
  c = sanitizeCond(c);
  curMode = c.mode; curRegion = c.reg; curCash = c.cash; curIncome = c.inc; curHouses = c.houses; curFirstHome = c.first ? 1 : 0; curNetMonthly = c.net; curSggs = c.sggs;
  renderAll();
}
function setFilterCollapsed(v) { __log.push("collapse:" + v); }
function renderAll() { __log.push("render"); }
function renderFlexCard() { __flexRenders++; }
function saveMyCondition() { __log.push("save"); return __saveOk; }
function collapseFilterPanel() { __log.push("collapse:true"); return true; }
function openSheet(cid) { __log.push("sheet:" + cid); }
function showAppToast(m) { __toasts.push(m); __log.push("toast:" + m); }
function shareOrCopyLink(url, title) { __log.push("share:" + url); return url; }
function buildConditionLinkForCond(c) { return "https://x/?" + condKey(c); }
function buildConditionSummaryBase(c) { return "요약"; }
function clampCashValue(v) { return v; }
function getFavs() { try { return JSON.parse(localStorage.getItem("jikno_favs") || "[]"); } catch (e) { return []; } }
function updateFavBadge() { __log.push("favbadge"); }
function buildFeedbackContext() { return "조건: 실거주 · 경기 · 현금 3억 | 화면: 맞춤 찾기"; }
function getFeedbackAnon() { return "anon-test"; }
function fetch(url, opts) {
  __fetchCalls.push({ url: url, opts: opts, body: opts && opts.body ? JSON.parse(opts.body) : null });
  var chain = {
    __isChain: true,
    then: function (fn) { try { fn({ ok: true, json: function () { return { catch: function () { return {}; } }; } }); } catch (e) { __fetchCalls.push({ err: String(e) }); } return chain; },
    catch: function (fn) { return chain; }
  };
  return chain;
}
'''


def _run_v2a(body_js, rows_js="", saved_js=""):
    if quickjs is None:
        raise unittest.SkipTest("quickjs 패키지가 없어 실행 테스트를 건너뜁니다")
    ctx = quickjs.Context()
    ctx.eval(V2A_PR43_HEAD)
    ctx.eval("""
      __mk("filterPanelWrap").appendChild(__mk("filterPanel"));
      var __lsn = __mk("listSection");
      __lsn.appendChild(__mk("flexCard"));
      __lsn.appendChild(__mk("flexShareBar"));
      __lsn.appendChild(__mk("ruleBanner"));
    """)
    ctx.eval(_v2a_js(bs.APP_JS_CODE))
    if rows_js:
        ctx.eval(rows_js)
    if saved_js:
        ctx.eval(saved_js)
    ctx.eval(body_js)
    return json.loads(ctx.eval("JSON.stringify(__out)"))


V2A_ROWS_JS = r'''
function R(id, grp, sgg, emd, nm, sale, req, m4, score, sig, hh, area, ym) {
  var a = new Array(29).fill(0);
  a[0] = id; a[1] = "METRO"; a[2] = sgg; a[3] = emd; a[4] = nm; a[5] = hh || 500; a[6] = sale;
  a[8] = 60; a[13] = score || 0; a[17] = sig || ""; a[25] = area || 84.9; a[27] = ym || "2019.06";
  a.req = req; a.m4 = m4 || 0; a.ok = true; a.grp = grp;
  return a;
}
ROWS = [
  R("A", "SEOUL", "강남구", "대치동", "래미안대치팰리스", 60000, 19000, 201, 80, "DROP", 1200),
  R("B", "GYEONGGI", "성남시 분당구", "정자동", "분당정자한솔", 50000, 15000, 160, 40, "", 800),
  R("C", "GYEONGGI", "수원시 영통구", "영통동", "영통벽적골", 45000, 14000, 150, 30, "", 700),
  R("D", "INCHEON", "연수구", "송도동", "송도더샵퍼스트월드", 55000, 19000, 180, 50, "KB_LOW", 600),
  R("E", "BUSAN", "해운대구", "우동", "해운대센트럴푸르지오", 70000, 25000, 230, 90, "DROP", 900)
];
ROWS.forEach(function (r) { ROW_MAP.set(String(r[0]), r); });
'''

V2A_SAVED_JS = r'''
__saved = { cond: { mode: "LIVE", reg: "ALL", cash: 20000, goal: "MAX", inc: 10000, net: 0, houses: 1, first: 0, hh300: 1, sggs: [] } };
'''


@unittest.skipIf(quickjs is None, "quickjs 없음")
class PR43ViewsRuntimeTest(unittest.TestCase):
    def test_home_search_watch_feedback_open_as_dedicated_views_with_back(self):
        out = _run_v2a(r'''
          v2aHomeBoot();
          __out.boot = { view: V2A_VIEW, searchHidden: __mk("v2aSubSearch").hidden };
          // 홈 돋보기 → search
          v2aOpenView("search");
          __out.search = { view: V2A_VIEW, attr: __bodyAttr["data-v2a-view"], title: __mk("v2aSubTitle").textContent,
                          subHidden: __mk("v2aSub").hidden, actHidden: __mk("v2aSubAct").hidden, sbHidden: __mk("v2aSubSearch").hidden,
                          state: __hist.state, pushes: __histPushes };
          __hist.back();   // 폰 물리 뒤로가기
          __out.back1 = { view: V2A_VIEW, attr: __bodyAttr["data-v2a-view"], subHidden: __mk("v2aSub").hidden };
          // 하단 관심 단지 → watch
          v2aOpenView("watch");
          __out.watch = { view: V2A_VIEW, title: __mk("v2aSubTitle").textContent, actHidden: __mk("v2aSubAct").hidden,
                          act: __mk("v2aSubAct").textContent, sbHidden: __mk("v2aSubSearch").hidden };
          v2aSubAction();  // 단지 검색 → search
          __out.fromWatch = { view: V2A_VIEW, title: __mk("v2aSubTitle").textContent };
          __hist.back();
          // 하단 건의하기 → feedback
          v2aOpenView("feedback");
          __out.fb = { view: V2A_VIEW, title: __mk("v2aSubTitle").textContent, actHidden: __mk("v2aSubAct").hidden,
                       sbHidden: __mk("v2aSubSearch").hidden, ctx: __mk("v2aFbCtx").textContent };
          __hist.back();
          __out.back3 = { view: V2A_VIEW, attr: __bodyAttr["data-v2a-view"] };
          // 살 수 있는 집·버틸 수 있는 집 상단 우측 돋보기
          v2aDock("buy");
          __out.buy = { view: V2A_VIEW, sbHidden: __mk("v2aSubSearch").hidden, actHidden: __mk("v2aSubAct").hidden, act: __mk("v2aSubAct").textContent };
          v2aOpenView("search");   // 상단 우측 돋보기 버튼
          __out.buyToSearch = { view: V2A_VIEW, sbHidden: __mk("v2aSubSearch").hidden };
          __hist.back(); __hist.back();
          v2aDock("survive");
          __out.survive = { view: V2A_VIEW, sbHidden: __mk("v2aSubSearch").hidden, actHidden: __mk("v2aSubAct").hidden };
          v2aOpenView("search");
          __out.surviveToSearch = { view: V2A_VIEW };
        ''', V2A_ROWS_JS, V2A_SAVED_JS)
        self.assertEqual(out["boot"], {"view": "home", "searchHidden": True})
        s = out["search"]
        self.assertEqual(s["view"], "search")
        self.assertEqual(s["attr"], "search")
        self.assertEqual(s["title"], "단지 검색")
        self.assertFalse(s["subHidden"])
        self.assertTrue(s["actHidden"])
        self.assertTrue(s["sbHidden"])
        self.assertEqual(s["state"], {"v2aView": "search"})
        self.assertEqual(s["pushes"], 1)
        self.assertEqual(out["back1"], {"view": "home", "attr": "home", "subHidden": True})
        w = out["watch"]
        self.assertEqual(w["view"], "watch")
        self.assertEqual(w["title"], "관심 단지")
        self.assertFalse(w["actHidden"])
        self.assertEqual(w["act"], "단지 검색")
        self.assertTrue(w["sbHidden"])
        self.assertEqual(out["fromWatch"], {"view": "search", "title": "단지 검색"})
        fb = out["fb"]
        self.assertEqual(fb["view"], "feedback")
        self.assertEqual(fb["title"], "건의하기")
        self.assertTrue(fb["actHidden"])
        self.assertTrue(fb["sbHidden"])
        self.assertIn("조건:", fb["ctx"])
        self.assertEqual(out["back3"], {"view": "home", "attr": "home"})
        self.assertEqual(out["buy"], {"view": "buy", "sbHidden": False, "actHidden": False, "act": "조건 수정"})
        self.assertEqual(out["buyToSearch"], {"view": "search", "sbHidden": True})
        self.assertEqual(out["survive"], {"view": "survive", "sbHidden": False, "actHidden": False})
        self.assertEqual(out["surviveToSearch"], {"view": "search"})

    def test_search_view_query_popular_empty_and_more(self):
        many = V2A_ROWS_JS + r'''
          var extra = [];
          for (var i = 0; i < 25; i++) extra.push(R("H" + i, "SEOUL", "강남구", "역삼동", "래미안역삼" + i, 40000 + i * 100, 10000, 100, 0, "", 500));
          ROWS = ROWS.concat(extra);
          ROWS.forEach(function (r) { ROW_MAP.set(String(r[0]), r); });
        '''
        out = _run_v2a(r'''
          v2aHomeBoot();
          v2aOpenView("search");
          v2aSearchInput("해운대");
          __out.h = { q: __mk("v2aSearchInput").value, meta: __mk("v2aSearchMeta").innerHTML, html: __mk("v2aSearchResults").innerHTML,
                      clearHidden: __mk("v2aSearchClear").hidden, rows: (__mk("v2aSearchResults").innerHTML.match(/class="v2a-row"/g) || []).length };
          v2aSearchTag("분당구");
          __out.tag = { q: __mk("v2aSearchInput").value, html: __mk("v2aSearchResults").innerHTML };
          v2aSearchInput("없는단지명xyz");
          __out.none = { html: __mk("v2aSearchResults").innerHTML, meta: __mk("v2aSearchMeta").innerHTML };
          v2aSearchClear();
          __out.pop = { q: __mk("v2aSearchInput").value, meta: __mk("v2aSearchMeta").innerHTML, rows: (__mk("v2aSearchResults").innerHTML.match(/class="v2a-row"/g) || []).length, clearHidden: __mk("v2aSearchClear").hidden };
          v2aSearchInput("래미안");
          __out.many1 = { rows: (__mk("v2aSearchResults").innerHTML.match(/class="v2a-row"/g) || []).length, more: __mk("v2aSearchResults").innerHTML.indexOf("더 보기 (") !== -1 };
          v2aMore("search");
          __out.many2 = { rows: (__mk("v2aSearchResults").innerHTML.match(/class="v2a-row"/g) || []).length };
        ''', many, V2A_SAVED_JS)
        h = out["h"]
        self.assertEqual(h["q"], "해운대")
        self.assertIn("검색 결과 1곳", h["meta"])
        self.assertEqual(h["rows"], 1)
        self.assertIn("해운대센트럴푸르지오", h["html"])
        self.assertIn('data-v2a-open="E"', h["html"])
        self.assertIn("전세가율 60%", h["html"])
        self.assertFalse(h["clearHidden"])
        self.assertIn("분당정자한솔", out["tag"]["html"])
        self.assertIn("검색 결과가 없어요", out["none"]["html"])
        self.assertEqual(out["none"]["meta"], "<b>검색 결과 0곳</b> · 매매가 높은순 · 단지를 누르면 상세")
        p = out["pop"]
        self.assertEqual(p["q"], "")
        self.assertIn("인기 대단지 TOP", p["meta"])
        self.assertIn("1,000세대 이상", p["meta"])
        self.assertTrue(p["clearHidden"])
        # 인기: 1,000세대 이상만 (A) — 900·800·700·600·500 세대는 제외
        self.assertEqual(p["rows"], 1)
        self.assertLess(out["many1"]["rows"], out["many2"]["rows"])
        self.assertTrue(out["many1"]["more"])
        self.assertEqual(out["many1"]["rows"], 20)
        self.assertEqual(out["many2"]["rows"], 26)

    def test_watch_view_lists_favs_removes_and_empty_state(self):
        out = _run_v2a(r'''
          v2aHomeBoot();
          v2aOpenView("watch");
          __out.empty = { html: __mk("v2aWatchBody").innerHTML };
          localStorage.setItem("jikno_favs", JSON.stringify(["A", "D", "없는ID"]));
          v2aRenderWatch();
          __out.list = { html: __mk("v2aWatchBody").innerHTML };
          v2aWatchRemove("A");
          __out.afterRemove = { favs: localStorage.getItem("jikno_favs"), html: __mk("v2aWatchBody").innerHTML, toasts: __toasts.slice() };
          v2aWatchRemove("D");
          __out.afterAll = { html: __mk("v2aWatchBody").innerHTML };
        ''', V2A_ROWS_JS, V2A_SAVED_JS)
        self.assertIn("아직 관심 단지가 없어요", out["empty"]["html"])
        self.assertIn("단지 검색하기 →", out["empty"]["html"])
        self.assertIn("관심 단지</b> 2곳", out["list"]["html"])
        self.assertIn("래미안대치팰리스", out["list"]["html"])
        self.assertIn("송도더샵퍼스트월드", out["list"]["html"])
        self.assertIn("v2a-wdel", out["list"]["html"])
        self.assertNotIn("없는ID", out["list"]["html"])
        self.assertEqual(out["afterRemove"]["favs"], '["D","없는ID"]')
        self.assertIn("관심 단지</b> 1곳", out["afterRemove"]["html"])
        self.assertIn("관심 단지에서 뺐어요", out["afterRemove"]["toasts"])
        self.assertIn("아직 관심 단지가 없어요", out["afterAll"]["html"])

    def test_feedback_view_categories_count_submit_and_errors(self):
        out = _run_v2a(r'''
          v2aHomeBoot();
          v2aOpenView("feedback");
          var ta = __mk("v2aFbContent");
          ta.value = "가";
          v2aFbOnInput();
          __out.short = { cnt: __mk("v2aFbCount").textContent, clsOver: __mk("v2aFbCount").classList.contains("over") };
          v2aFbSubmit();
          __out.err = { msg: __mk("v2aFbErr").textContent, disp: __mk("v2aFbErr").style.display, calls: __fetchCalls.length };
          v2aFbSetCat("data");
          __out.cat = V2A_FB_CAT;
          ta.value = "시·군·구를 여러 개 골라 저장하고 싶어요";
          v2aFbOnInput();
          __out.cnt2 = __mk("v2aFbCount").textContent;
          v2aFbSubmit();
          __out.sent = { calls: __fetchCalls.length, url: __fetchCalls[0].url, method: __fetchCalls[0].opts.method,
                         body: __fetchCalls[0].body, taValue: ta.value, btnTxt: __mk("v2aFbSubmit").textContent,
                         toast: __toasts.slice(), sending: V2A_FB_SENDING };
        ''', V2A_ROWS_JS, V2A_SAVED_JS)
        self.assertEqual(out["short"]["cnt"], "1 / 500")
        self.assertFalse(out["short"]["clsOver"])
        self.assertEqual(out["err"]["msg"], "건의 내용을 2자 이상 적어 주세요.")
        self.assertEqual(out["err"]["disp"], "block")
        self.assertEqual(out["err"]["calls"], 0)
        self.assertEqual(out["cat"], "data")
        self.assertEqual(out["cnt2"], "23 / 500")
        s = out["sent"]
        self.assertEqual(s["calls"], 1)
        self.assertEqual(s["url"], "/api/feedback")
        self.assertEqual(s["method"], "POST")
        self.assertEqual(s["body"]["category"], "data")
        self.assertEqual(s["body"]["content"], "시·군·구를 여러 개 골라 저장하고 싶어요")
        self.assertEqual(s["body"]["anon"], "anon-test")
        self.assertIn("조건:", s["body"]["context"])
        self.assertEqual(s["taValue"], "")
        self.assertEqual(s["btnTxt"], "건의 보내기")
        self.assertIn("건의가 접수됐어요. 감사합니다", s["toast"])
        self.assertFalse(s["sending"])

    def test_update_chip_dismiss_is_remembered(self):
        out = _run_v2a(r'''
          v2aHomeBoot();
          __out.first = { hidden: __mk("v2aUpdChip").hidden };
          v2aDismissUpdateChip();
          __out.after = { hidden: __mk("v2aUpdChip").hidden, flag: localStorage.getItem("naejipcut_upd_43_v3") };
          __mk("v2aUpdChip").hidden = false;
          v2aHomeBoot();
          __out.secondBoot = { hidden: __mk("v2aUpdChip").hidden };
        ''', V2A_ROWS_JS, V2A_SAVED_JS)
        self.assertEqual(out["first"], {"hidden": False})
        self.assertEqual(out["after"], {"hidden": True, "flag": "1"})
        self.assertEqual(out["secondBoot"], {"hidden": True})

    def test_saved_multi_region_and_sggs_flow_into_home_and_buy_views(self):
        saved = r'''
          __saved = { cond: { mode: "LIVE", reg: "METRO", cash: 20000, goal: "MAX", inc: 10000, net: 0, houses: 1, first: 0, hh300: 1, sggs: ["수원시 영통구", "성남시 분당구"] } };
        '''
        out = _run_v2a(r'''
          v2aHomeBoot();
          __out.ret = { cnt: v2aReturningData(__saved).cnt, topSale: v2aReturningData(__saved).topSale,
                        elig: __mk("v2aElig").textContent, cond: __mk("v2aCondLine").textContent };
          v2aDock("buy");
          __out.buy = { html: __mk("v2aBuySummary").innerHTML };
          v2aGoHome();
          // 같은 저장 조건이지만 시·군·구 없이 경기만 저장된 경우(연수구 포함 대신...)
          __saved = { cond: { mode: "LIVE", reg: "GYEONGGI", cash: 20000, goal: "MAX", inc: 10000, net: 0, houses: 1, first: 0, hh300: 1, sggs: [] } };
          v2aRender();
          __out.ggOnly = { cnt: v2aReturningData(__saved).cnt };
          __saved = { cond: { mode: "LIVE", reg: "INCHEON", cash: 20000, goal: "MAX", inc: 10000, net: 0, houses: 1, first: 0, hh300: 1, sggs: [] } };
          v2aRender();
          __out.icOnly = { cnt: v2aReturningData(__saved).cnt, topSale: v2aReturningData(__saved).topSale };
        ''', V2A_ROWS_JS, saved)
        r = out["ret"]
        # METRO+성남·수원: A(강남)·D(연수)·E(부산) 제외 → B(5억)·C(4.5억) 2곳
        self.assertEqual(r["cnt"], 2)
        self.assertEqual(r["topSale"], 50000)
        self.assertEqual(r["elig"], "2곳")
        self.assertIn("현금 2억 · 월 650만", r["cond"])
        self.assertIn("성남시 분당구 외 1곳", out["buy"]["html"])
        self.assertIn("<b>2</b><span>곳</span>", out["buy"]["html"])
        self.assertIn('<span class="v2a-regname">경기</span><span class="v2a-regcnt">2곳</span>', out["buy"]["html"])
        self.assertNotIn('<span class="v2a-regname">인천</span>', out["buy"]["html"])
        # 경기만(시·군·구 없음): B·C 2곳 / 인천만: D 1곳(5.5억) — 경기·인천이 분리 계산된다
        self.assertEqual(out["ggOnly"]["cnt"], 2)
        self.assertEqual(out["icOnly"]["cnt"], 1)
        self.assertEqual(out["icOnly"]["topSale"], 55000)


if __name__ == "__main__":
    unittest.main()
