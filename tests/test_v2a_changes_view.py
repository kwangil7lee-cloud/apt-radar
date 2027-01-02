"""내집컷 45행 '오늘의 변동' 칩 + 전용 화면(changes) 검증 테스트.

실행: python3 -m unittest tests.test_v2a_changes_view -v  (저장소 루트에서)

- 정적: dist/index.html · dist/app.js · build_site.py
  * #v2aHome 안에 작은 '오늘의 변동' 칩(#v2aChgChip, 높이 32px) — 1회성 업데이트 칩과 다른 줄, 히어로 위
  * 첫 방문 문구 '매일 08:30 시세 갱신' / 재방문 문구는 JS가 저장 스냅샷 비교 결과로 채운다
  * 전용 화면 #v2aViewChanges + body[data-v2a-view="changes"] 상태 머신 CSS · 공통 ← 홈 상단 바(#v2aSubBar) 재사용
  * 새 CSS 클래스 충돌 없음 · 새 코드에 이모지/별표 없음
- 런타임(quickjs): 실제 V2A 코드 + 실제 fmtDeltaMan/reasonForChange 로
  * v2aChangesData(): 저장 items·snap 과 오늘 ROWS 를 비교해 new/drop/up 분류
    - 새로 가능(cmp.newOnes) · 실부담 하락(cmp.dropped) · 스냅샷 대비 시세 하락/상승 · 신규 진입
    - 실부담이 어제보다 오른 단지(스냅샷 없이 items 만 있는 경우)도 상승으로
  * 홈 칩 문구: '새로 가능 +N · 하락 M' / 변동 0건이면 '0건 · 매일 08:30 실거래 확인'
  * 전용 화면: 요약 카드(새로 가능 N곳 · 가격·실부담 하락 M곳 · 가격 상승 K곳) · 필터 칩(전체/새로 가능/하락/상승)
    · reasonForChange 사유 태그(시세 - · 시세 + · 실부담 - · 신규 진입 · 갭축소) · data-v2a-open 상세 연결 · 더 보기
  * 변동 0건: '어제 저장 기준 대비 새로 달라진 단지가 없어요' + 기준 시각 + 전국 변동 요약(실데이터)
  * 첫 방문: 안내 문구 + '내 조건 10초 입력하기' 버튼 + 전국 변동 요약 — 거짓 변동 숫자 없음
  * 칩 → changes 열기(pushState) · ← 홈 · 물리 뒤로가기(popstate) 홈 복귀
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


def _v2a_js(app_js):
    s = app_js.index(V2A_JS_START)
    e = app_js.index(BOOT_START, s)
    return app_js[s:e]


def _slice(text, a, b):
    s = text.index(a)
    return text[s:text.index(b, s)]


def _sub_block(html):
    i = html.index('<!-- ── V2A 전용 서브 화면')
    j = html.index('<!-- 상단 딥 네이비 리서치 콘솔 -->')
    return html[i:j]


class V2AChangesStaticTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(DIST, "index.html"), encoding="utf-8") as f:
            cls.html = f.read()
        with open(os.path.join(DIST, "app.js"), encoding="utf-8") as f:
            cls.app = f.read()
        cls.sub = _sub_block(cls.html)
        cls.home = cls.html[cls.html.index('id="v2aHome"'):cls.html.index('id="v2aSub"')]
        cls.js = _v2a_js(cls.app)

    def test_app_js_matches_dist_and_syntax(self):
        self.assertEqual(self.app, bs.APP_JS_CODE)
        if esprima is not None:
            esprima.parseScript(self.app)

    def test_home_has_compact_today_changes_chip_above_hero(self):
        home = self.home
        self.assertEqual(home.count('id="v2aChgChip"'), 1)
        self.assertIn('class="v2a-tday" id="v2aChgChip" onclick="v2aOpenView(\'changes\')" aria-label="오늘의 변동 보기"', home)
        # 1회성 업데이트 칩과 겹치지 않게 그 다음 줄, 히어로 카드 위에 온다
        self.assertLess(home.index('id="v2aUpdChip"'), home.index('id="v2aChgChip"'))
        self.assertLess(home.index('id="v2aChgChip"'), home.index('class="v2a-hero v2a-hero-first"'))
        self.assertLess(home.index('id="v2aChgChip"'), home.index('class="v2a-hero v2a-hero-return"'))
        # 첫 방문은 정직한 안내 문구(거짓 숫자 없음), 재방문 문구는 JS 가 실제 변동으로 채운다
        self.assertIn('class="v2a-tday-t v2a-only-first">매일 08:30 시세 갱신</span>', home)
        self.assertIn('class="v2a-tday-t v2a-only-return" id="v2aChgRetTxt"', home)
        self.assertIn('<span class="v2a-tday-k">오늘의 변동</span>', home)
        # 컴팩트 32px 한 줄 칩 — 첫 화면 알림 알약은 제거하고 칩이 줄 전체 100% 폭을 쓴다
        # 2027-01-02 세로 리듬 고정: 신호등 바 ↔ 칩 8px(margin-top) · 칩 ↔ 히어로 8px(margin-bottom) — 남는 높이를 나눠 갖던 auto 여백 제거
        self.assertIn(".v2a-tday { flex: 0 0 auto; display: flex; align-items: center; gap: 6px; width: 100%; height: 32px; margin-top: 8px; margin-bottom: 8px; padding: 0 11px;", self.html)
        self.assertIn(".v2a-upd:not([hidden]) + .v2a-tday { margin-top: 4px; }", self.html)
        self.assertNotIn("v2a-tdayrow", self.html)
        self.assertNotIn("v2a-tpush", self.html)
        self.assertNotIn("v2aPushPill", home)
        self.assertIn(".v2a-tday-t { flex: 1 1 auto; min-width: 0; font-size: 11px; font-weight: 700;", self.html)

    def test_changes_view_section_and_state_machine_css(self):
        sub = self.sub
        self.assertEqual(sub.count('id="v2aViewChanges"'), 1)
        self.assertIn('aria-label="오늘의 변동"', sub)
        self.assertIn('id="v2aChangesBody" class="v2a-chg"', sub)
        self.assertIn('body.v2a-on[data-v2a-view="changes"] #v2aSub { display: block; }', self.html)
        self.assertIn('body.v2a-on[data-v2a-view="changes"] #v2aHome { display: none !important; }', self.html)
        self.assertIn('body[data-v2a-view="changes"] #v2aViewChanges { display: block; }', self.html)
        # 공통 ← 홈 상단 바(#v2aSubBar)를 그대로 쓴다
        self.assertIn('id="v2aSubBar"', sub)

    def test_changes_css_classes_do_not_collide(self):
        marker = "/* ══ V2A 전용 서브 화면(42행)"
        i = self.html.find(marker)
        j = self.html.find("</style>", i)
        new_css = self.html[i:j]
        old_css = self.html[:i] + self.html[j:]
        new_cls = set(re.findall(r"\.(v2a-[a-z0-9-]+)", new_css))
        old_cls = set(re.findall(r"\.(v2a-[a-z0-9-]+)", old_css))
        allowed = {"v2a-cta", "v2a-ledger", "v2a-on", "v2a-verdict"}
        self.assertEqual(sorted((new_cls & old_cls) - allowed), [])
        # 칩 클래스는 홈 CSS 쪽(마커 앞)에만 있다
        self.assertIn(".v2a-tday {", old_css)
        self.assertNotIn(".v2a-tday {", new_css)
        self.assertNotIn(".v2a-chg-", old_css)

    def test_js_contract_strings(self):
        js = self.js
        for needle in [
            'feedback: "건의하기", changes: "오늘의 변동"',
            "function v2aChangesData()",
            "function v2aChgChipLabel(ch)",
            "function v2aNationStats()",
            "function v2aChgReasonHtml(why)",
            "function v2aChgRowHtml(it)",
            "function v2aChgNationHtml()",
            "function v2aChgFirstHtml()",
            "function v2aChgFilter(kind)",
            "function v2aRenderChanges()",
            "function v2aSavedAtLabel(iso)",
            "reasonForChange(d, prev, 0, 0, false, cmp.cond.mode)",
            "else if (view === \"changes\") v2aRenderChanges();",
            '&& view !== "changes") view = "home";',
            'if (view === "changes") { V2A_CHG_FILTER = "ALL"; V2A_CHG_LIMIT = 20; }',
            'else if (which === "changes") { V2A_CHG_LIMIT += 20; v2aRenderView("changes"); }',
            'onclick="v2aMore(\\\'changes\\\')"',
            "새로 가능 +",
            "0건 · 매일 08:30 실거래 확인",
            "내 조건을 저장하면 어제와 달라진 단지를 매일 자동으로 표시해 드립니다",
            "어제 저장 기준 대비 새로 달라진 단지가 없어요",
            "전국 변동 요약",
            "최근 7일 실거래 반영",
            "새로 가능", "가격·실부담 하락", "가격 상승",
            "내 조건 10초 입력하기",
            "어제와 달라진 것만",
        ]:
            self.assertIn(needle, js, needle)
        # 실제 변동만: 저장 스냅샷(items·snap)과 compareSavedCondition() 결과를 쓴다(하드코딩 숫자 없음)
        src = js[js.index("function v2aChangesData()"):js.index("function v2aChgChipLabel(ch)")]
        self.assertIn("getSavedCondition()", src)
        self.assertIn("compareSavedCondition()", src)
        self.assertIn("cmp.newOnes", src)
        self.assertIn("cmp.dropped", src)
        self.assertIn("saved.snap", src.replace("cmp.saved.snap", "saved.snap"))
        self.assertIn('why = "신규 진입"', src)
        # 이모지·별표 강조 없음
        for bad in ["🔗", "⭐", "⚖️", "🔥", "✨", "💡", "🚀", "**"]:
            self.assertNotIn(bad, js, bad)
        for bad in ["🔗", "⭐", "⚖️", "🔥", "✨", "💡", "🚀", "**"]:
            self.assertNotIn(bad, self.sub, bad)
            self.assertNotIn(bad, self.home, bad)

    def test_build_functions_include_changes(self):
        t = {"verdict_key": "risk", "verdict_txt": "위험", "sale_short": "5.8억", "net_man": 520, "pmt": 199,
             "mgmt": 60, "remain": 261, "pct": 38, "note": "x"}
        home = bs.build_v2a_home_html(12345, t)
        self.assertIn('id="v2aChgChip"', home)
        self.assertIn("매일 08:30 시세 갱신", home)
        views = bs.build_v2a_views_html(12345)
        self.assertIn('id="v2aViewChanges"', views)
        self.assertIn('id="v2aChangesBody"', views)
        self.assertIn(bs.V2A_CSS, self.html)


V2A_CHG_HEAD = r'''
var __out = {};
var __tracked = [];
var __log = [];
var __histBacks = 0, __histPushes = 0, __histReplaces = 0;
var __winListeners = [];
function setTimeout(fn, ms) { return 0; }
// quickjs 에는 Intl 그룹화가 없어 실제 브라우저처럼 천 단위 콤마를 넣는다
Number.prototype.toLocaleString = function () {
  var n = Math.round(Number(this));
  var neg = n < 0; var t = String(Math.abs(n));
  var out = "", c = 0;
  for (var i = t.length - 1; i >= 0; i--) { out = t.charAt(i) + out; if (++c % 3 === 0 && i > 0) out = "," + out; }
  return (neg ? "-" : "") + out;
};
function El(id) {
  this.id = id || ""; this.style = {}; this.attrs = {}; this.textContent = ""; this.innerHTML = "";
  this.hidden = false; this.children = []; this.parentNode = null; this.className = "";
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
El.prototype.appendChild = function (c) { if (c.parentNode) c.parentNode.removeChild(c); this.children.push(c); c.parentNode = this; return c; };
El.prototype.removeChild = function (c) { var i = this.children.indexOf(c); if (i !== -1) this.children.splice(i, 1); c.parentNode = null; return c; };
El.prototype.insertBefore = function (c, ref) { if (c.parentNode) c.parentNode.removeChild(c); var i = this.children.indexOf(ref); if (i === -1) this.children.push(c); else this.children.splice(i, 0, c); c.parentNode = this; return c; };
Object.defineProperty(El.prototype, "nextSibling", { get: function () { if (!this.parentNode) return null; var i = this.parentNode.children.indexOf(this); return this.parentNode.children[i + 1] || null; } });
var __els = {};
var __rowNodes = [];
function __mk(id) { if (!__els[id]) __els[id] = new El(id); return __els[id]; }
var __bodyAttr = {};
var document = {
  body: {
    classList: (function () { var c = {}; return { add: function (x) { c[x] = true; }, remove: function (x) { c[x] = false; }, toggle: function (x, on) { if (on === undefined) on = !c[x]; c[x] = !!on; return !!c[x]; }, contains: function (x) { return !!c[x]; } }; })(),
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
  scrollTo: function (x, y) {},
  addEventListener: function (ev, fn) { if (ev === "popstate") __winListeners.push(fn); }
};
var ROWS = [];
var isFullLoaded = false, isLiteLoaded = true;
var hasFilterQuery = false, needsOwnConditionLanding = false, initQ = null;
var __saved = null;
function sanitizeCond(c) {
  c = c || {};
  return { mode: c.mode === "GAP" ? "GAP" : "LIVE", reg: c.reg || "ALL", cash: Number(c.cash) || 0, houses: c.houses || 1,
           first: c.first ? 1 : 0, inc: Number(c.inc) || 0, goal: c.goal || "MAX", hh300: c.hh300 !== 0, net: Number(c.net) || 0 };
}
function condKey(c) { return [c.mode, c.reg, c.cash, c.houses, c.first, c.inc, c.goal, c.hh300 ? 1 : 0, c.net].join("|"); }
var curMode = "LIVE", curRegion = "ALL", curCash = 30000, curIncome = 10000, curHouses = 1, curFirstHome = 0, curNetMonthly = 0;
function currentCond() { return sanitizeCond({ mode: curMode, reg: curRegion, cash: curCash, houses: curHouses, first: curFirstHome, inc: curIncome, goal: "MAX", hh300: true, net: curNetMonthly }); }
function withCond(cond, fn) {
  var a = curMode, b = curIncome, c = curHouses, d = curFirstHome;
  curMode = cond.mode; curIncome = cond.inc; curHouses = cond.first ? 1 : cond.houses; curFirstHome = cond.first ? 1 : 0;
  try { return fn(); } finally { curMode = a; curIncome = b; curHouses = c; curFirstHome = d; }
}
function matchRegion(d, reg) { if (reg === "ALL") return true; return d[1] === reg; }
function regionHasPrefix(sgg, prefixes) {
  var s = String(sgg || "");
  for (var i = 0; i < prefixes.length; i++) { var p = prefixes[i]; if (s.indexOf(p) === 0 || s.indexOf(" " + p) !== -1) return true; }
  return false;
}
var REGION_GYEONGGI_PREFIXES = ["성남시", "수원시", "고양시"];
var REGION_INCHEON_PREFIXES = ["연수구", "남동구", "서구"];
function passCoreFilters(d, cond) { return !!(d && d.ok); }
function calcRealBurden(d, mode) { return d.req; }
function calcStressInfo(d) { if (curMode !== "LIVE") return null; return { hasLoan: true, m4: d.m4 }; }
function estimateNetMonthlyMan(a) { if (!a || a <= 0) return 0; var r = a <= 4000 ? 0.88 : (a <= 6000 ? 0.84 : (a <= 8000 ? 0.81 : (a <= 10000 ? 0.78 : (a <= 15000 ? 0.73 : 0.68)))); return Math.round(a * r / 12); }
function fmtEok(m) { m = Math.round(m || 0); if (m <= 0) return "데이터 없음"; var e = Math.floor(m / 10000), r = m % 10000; if (e > 0 && r > 0) return e + "억 " + r.toLocaleString() + "만"; if (e > 0) return e + "억 원"; return r.toLocaleString() + "만 원"; }
function fmtHhCount(hh) { hh = Number(hh || 0); return hh > 0 ? hh.toLocaleString() + "세대" : "세대수 확인중"; }
function shortCashText(v) { v = Math.round(Number(v) || 0); if (v >= 10000) return (Math.round((v / 10000) * 10) / 10) + "억"; return v.toLocaleString() + "만 원"; }
function shortIncomeText(v) { v = Number(v) || 0; if (v <= 0) return "소득 제한 없음"; if (v >= 10000) return "연봉 " + (Math.round((v / 10000) * 10) / 10) + "억"; return "연봉 " + (Math.round((v / 1000) * 10) / 10) + "천만"; }
function getSavedCondition() { return __saved; }
// 실제 앱 compareSavedCondition 과 같은 규칙(저장 items·snap vs 오늘 eligibleUnder)의 최소 미러
function eligibleUnder(cond) {
  cond = sanitizeCond(cond);
  var out = {};
  withCond(cond, function () {
    for (var i = 0; i < ROWS.length; i++) {
      var d = ROWS[i];
      if (!passCoreFilters(d, cond)) continue;
      var req = calcRealBurden(d, cond.mode);
      if (!(req > 0) || req > cond.cash) continue;
      out[d[0]] = req;
    }
  });
  return out;
}
function __saleOf(id) { var d = ROW_MAP.get(id); return d ? (Number(d[6]) || 0) : 0; }
function compareSavedCondition() {
  var saved = getSavedCondition();
  if (!saved) return null;
  var cond = sanitizeCond(saved.cond);
  var today = eligibleUnder(cond);
  var savedItems = (saved.items && typeof saved.items === "object") ? saved.items : {};
  var snap = (saved.snap && typeof saved.snap === "object") ? saved.snap : null;
  var hasOwn = Object.prototype.hasOwnProperty;
  var newOnes = [], dropped = [];
  Object.keys(today).forEach(function (id) {
    if (!hasOwn.call(savedItems, id)) { newOnes.push(id); return; }
    var prev = Number(savedItems[id]);
    if (isFinite(prev) && prev > 0 && today[id] < prev) dropped.push(id);
  });
  newOnes.sort(function (a, b) { return __saleOf(b) - __saleOf(a) || today[a] - today[b]; });
  dropped.sort(function (a, b) { return (Number(savedItems[b]) - today[b]) - (Number(savedItems[a]) - today[a]) || __saleOf(b) - __saleOf(a); });
  var reasons = {};
  newOnes.forEach(function (id) {
    var d = ROW_MAP.get(id); if (!d) return;
    var prev = (snap && hasOwn.call(snap, id)) ? snap[id] : null;
    var tag = reasonForChange(d, prev, 0, today[id], true, cond.mode);
    if (tag) reasons[id] = tag;
  });
  dropped.forEach(function (id) {
    var d = ROW_MAP.get(id); if (!d) return;
    var prev = (snap && hasOwn.call(snap, id)) ? snap[id] : null;
    var tag = reasonForChange(d, prev, Number(savedItems[id]) || 0, today[id], false, cond.mode);
    if (tag) reasons[id] = tag;
  });
  return { saved: saved, cond: cond, savedAt: saved.savedAt || "", today: today, newOnes: newOnes, dropped: dropped, reasons: reasons, threshold: [] };
}
function applyCondToCurrent(c) { c = sanitizeCond(c); curMode = c.mode; curCash = c.cash; curIncome = c.inc; curHouses = c.houses; curFirstHome = c.first ? 1 : 0; curNetMonthly = c.net; renderAll(); }
function setFilterCollapsed(v) {}
function renderAll() {}
function renderFlexCard() {}
function saveMyCondition() { return true; }
function collapseFilterPanel() { return true; }
function openSheet(cid) { __log.push("sheet:" + cid); }
function showAppToast(m) {}
function shareOrCopyLink(url, title) { return url; }
function buildConditionLinkForCond(c) { return "https://x/?" + condKey(c); }
function buildConditionSummaryBase(c) { return "요약"; }
function clampCashValue(v) { return v; }
'''

ROWS_MIN_JS = r'''
// 29칸 행: 0 cid, 1 grp, 2 sgg, 3 emd, 4 nm, 5 hh, 6 sale, 7 jeonse, 8 j_ratio, 13 score, 17 sig, 23 rt date, 24 rt amt, 25 area, 26 toheo, 27 ym
function R(id, grp, sgg, sale, jeonse, req, hh, sig, rtd, rta, score) {
  var a = new Array(29).fill(0);
  a[0] = id; a[1] = grp; a[2] = sgg; a[3] = "동"; a[4] = "단지" + id; a[5] = hh || 500; a[6] = sale; a[7] = jeonse || 0;
  a[8] = jeonse && sale ? Math.round(jeonse / sale * 1000) / 10 : 0;
  a[13] = score || 0; a[17] = sig || ""; a[23] = rtd || ""; a[24] = rta || 0; a[25] = 84.9; a[27] = "2019.06";
  a.req = req; a.m4 = 0; a.ok = true;
  return a;
}
ROWS = [
  R("A", "SEOUL", "강남구", 60000, 30000, 19000, 1200, "DROP", "2026.12.24", 60000, 80),   // 새로 가능(어제 시세 62000 → 오늘 60000)
  R("B", "METRO", "성남시 분당구", 50000, 25000, 15000, 800, "", "2026.12.20", 51000, 40), // 어제와 동일
  R("C", "BUSAN", "해운대구", 70000, 35000, 25000, 900, "SURGE", "2026.12.18", 70000, 90), // 현금 밖 · 7일 밖 실거래
  R("D", "METRO", "연수구", 55000, 0, 19000, 600, "", "", 0, 50),                         // 어제 시세 57000 → 오늘 55000 (하락)
  R("E", "LOCAL", "유성구", 40000, 20000, 18000, 700, "", "2026.12.22", 40000, 30),         // 실부담 하락(어제 20000) + 시세 -2000
  R("F", "SEOUL", "서초구", 80000, 40000, 26000, 1500, "", "2026.12.23", 79000, 60),        // 현금 밖 · LIVE 에서는 전세 변동 사유 없음
  R("G", "SEOUL", "마포구", 45000, 25000, 17000, 900, "", "", 0, 35),                       // 어제 시세 43000 → 오늘 45000 (상승)
  R("H", "SEOUL", "송파구", 52000, 26000, 18500, 1100, "", "", 0, 45),                      // 어제 스냅샷에 없던 신규 진입
  R("I", "SEOUL", "서초구", 90000, 45000, 30000, 2000, "", "", 0, 55),                      // 현금 밖 · 어제 92000 → 오늘 90000 (하락)
  R("J", "SEOUL", "용산구", 110000, 45000, 40000, 3000, "", "", 0, 70)                      // 현금 밖 · 어제 107000 → 오늘 110000 (상승)
];
var ROW_MAP = { get: function (id) { id = String(id); for (var i = 0; i < ROWS.length; i++) { if (String(ROWS[i][0]) === id) return ROWS[i]; } return null; } };
var SNAP_JS = {
  A: [62000, 30000], B: [50000, 25000], C: [70000, 35000], D: [57000, 0], E: [42000, 20000],
  F: [80000, 38000], G: [43000, 25000], I: [92000, 45000], J: [107000, 45000]
};
'''

SAVED_MAIN_JS = ROWS_MIN_JS + r'''
__saved = {
  v: 2, cond: { mode: "LIVE", reg: "ALL", cash: 20000, houses: 1, first: 0, inc: 10000, goal: "MAX", hh300: 1, net: 0 },
  savedAt: "2026-12-26T08:45:00",
  items: { B: 15000, D: 19000, E: 20000, G: 17000 },
  snap: SNAP_JS
};
'''

ZERO_JS = r'''
__saved = {
  v: 2, cond: { mode: "LIVE", reg: "ALL", cash: 20000, houses: 1, first: 0, inc: 10000, goal: "MAX", hh300: 1, net: 0 },
  savedAt: "2026-12-26T09:05:00",
  items: { A: 19000, B: 15000, D: 19000, E: 18000, G: 17000, H: 18500 },
  snap: {
    A: [60000, 30000], B: [50000, 25000], C: [70000, 35000], D: [55000, 0], E: [40000, 20000],
    F: [80000, 40000], G: [45000, 25000], H: [52000, 26000], I: [90000, 45000], J: [110000, 45000]
  }
};
'''


def _run_changes(body_js, setup_js=ROWS_MIN_JS, saved_js=SAVED_MAIN_JS, no_saved=False):
    if quickjs is None:
        raise unittest.SkipTest("quickjs 패키지가 없어 실행 테스트를 건너뜁니다")
    ctx = quickjs.Context()
    ctx.eval(V2A_CHG_HEAD)
    ctx.eval(_slice(bs.APP_JS_CODE, "function fmtDeltaMan(man) {", "function compareSavedCondition() {"))
    ctx.eval(_v2a_js(bs.APP_JS_CODE))
    ctx.eval("""
      __mk("filterPanelWrap").appendChild(__mk("filterPanel"));
      var __ls = __mk("listSection");
      __ls.appendChild(__mk("flexCard")); __ls.appendChild(__mk("flexShareBar")); __ls.appendChild(__mk("ruleBanner"));
    """)
    if setup_js:
        ctx.eval(setup_js)
    if not no_saved:
        ctx.eval(saved_js)
    ctx.eval(body_js)
    return json.loads(ctx.eval("JSON.stringify(__out)"))


@unittest.skipIf(quickjs is None, "quickjs 없음")
class V2AChangesRuntimeTest(unittest.TestCase):
    def test_changes_data_classifies_real_diffs(self):
        out = _run_changes(r"""
          v2aHomeBoot();
          __out.chip = __mk("v2aChgRetTxt").textContent;
          var ch = v2aChangesData();
          __out.counts = ch.counts;
          __out.seq = ch.items.map(function (it) { return [it.cid, it.kind, it.why]; });
          __out.label = v2aChgChipLabel(ch);
        """)
        # 홈 칩: '새로 가능 +2 · 하락 3' (상승은 새로 가능·하락이 있을 땐 생략)
        self.assertEqual(out["chip"], "새로 가능 +2 · 하락 3")
        self.assertEqual(out["label"], "새로 가능 +2 · 하락 3")
        self.assertEqual(out["counts"], {"new": 2, "drop": 3, "up": 2, "total": 7})
        seq = out["seq"]
        self.assertEqual(len(seq), 7)
        by = {cid: [kind, why] for cid, kind, why in seq}
        # 새로 가능: 시세 하락으로 현금 안에 새로 들어온 A · 스냅샷에 없던 신규 진입 H
        self.assertEqual(by["A"], ["new", "시세 -2,000만"])
        self.assertEqual(by["H"], ["new", "신규 진입"])
        # 하락: 실부담 하락 E · 스냅샷 대비 시세 하락 D/I
        self.assertEqual(by["E"], ["drop", "시세 -2,000만"])
        self.assertEqual(by["D"], ["drop", "시세 -2,000만"])
        self.assertEqual(by["I"], ["drop", "시세 -2,000만"])
        # 상승: 스냅샷 대비 시세 상승 G(가능 유지)·J(현금 밖)
        self.assertEqual(by["G"], ["up", "시세 +2,000만"])
        self.assertEqual(by["J"], ["up", "시세 +3,000만"])
        # 변동 없는 B · 사유 없는 F(전세 변동은 LIVE 에서 사유 아님)는 빠진다
        self.assertNotIn("B", by)
        self.assertNotIn("F", by)
        # 새로 가능이 먼저, 그 다음 하락, 마지막 상승
        self.assertEqual([k for _, k, _ in seq], ["new", "new", "drop", "drop", "drop", "up", "up"])

    def test_changes_view_renders_summary_tags_and_filters(self):
        out = _run_changes(r"""
          v2aHomeBoot();
          v2aOpenView("changes");
          __out.open = { view: V2A_VIEW, attr: __bodyAttr["data-v2a-view"], subHidden: __mk("v2aSub").hidden,
                         title: __mk("v2aSubTitle").textContent, actHidden: __mk("v2aSubAct").hidden, searchHidden: __mk("v2aSubSearch").hidden,
                         pushes: __histPushes, state: __hist.state, html: __mk("v2aChangesBody").innerHTML };
          v2aChgFilter("new");
          var nw = __mk("v2aChangesBody").innerHTML;
          __out.newF = { filter: V2A_CHG_FILTER, rows: (nw.match(/v2a-chg-row/g) || []).length, meta: nw.indexOf("<b>새로 가능</b> 2곳") !== -1 };
          v2aChgFilter("drop");
          var dr = __mk("v2aChangesBody").innerHTML;
          __out.dropF = { rows: (dr.match(/v2a-chg-row/g) || []).length, meta: dr.indexOf("<b>하락</b> 3곳") !== -1 };
          v2aChgFilter("up");
          var upv = __mk("v2aChangesBody").innerHTML;
          __out.upF = { rows: (upv.match(/v2a-chg-row/g) || []).length, meta: upv.indexOf("<b>상승</b> 2곳") !== -1 };
          v2aChgFilter("ALL");
          __out.allRows = (__mk("v2aChangesBody").innerHTML.match(/v2a-chg-row/g) || []).length;
          // 다른 화면 갔다가 돌아오면 필터 초기화
          v2aChgFilter("up");
          v2aOpenView("buy");
          v2aOpenView("changes");
          __out.reset = V2A_CHG_FILTER;
        """)
        o = out["open"]
        self.assertEqual(o["view"], "changes")
        self.assertEqual(o["attr"], "changes")
        self.assertFalse(o["subHidden"])
        self.assertEqual(o["title"], "오늘의 변동")
        self.assertTrue(o["actHidden"])
        self.assertTrue(o["searchHidden"])
        self.assertEqual(o["pushes"], 1)
        self.assertEqual(o["state"], {"v2aView": "changes"})
        h = o["html"]
        # 요약 카드: 기준 시각 · 저장 시각 · 새로 가능/하락/상승(실제 계산값만)
        self.assertIn("내 조건 기준 · 12/26 08:30 갱신", h)
        self.assertIn("12/26 08:45 저장한 내 조건과 비교", h)
        self.assertIn('<b>7</b><span>곳 달라졌어요</span>', h)
        self.assertIn('<span>새로 가능</span><b>2곳</b>', h)
        self.assertIn('<span>가격·실부담 하락</span><b>3곳</b>', h)
        self.assertIn('<span>가격 상승</span><b>2곳</b>', h)
        # 필터 칩
        self.assertIn('전체 <b>7</b>', h)
        self.assertIn('새로 가능 <b>2</b>', h)
        self.assertIn('하락 <b>3</b>', h)
        self.assertIn('상승 <b>2</b>', h)
        self.assertIn('onclick="v2aChgFilter(\'new\')"', h)
        # 사유 태그(reasonForChange) 가 강조되어 보인다
        self.assertIn('class="v2a-chg-rs v2a-chg-rs-down">시세 -2,000만</span>', h)
        self.assertIn('class="v2a-chg-rs v2a-chg-rs-up">시세 +3,000만</span>', h)
        self.assertIn('class="v2a-chg-rs v2a-chg-rs-new">신규 진입</span>', h)
        self.assertIn('class="v2a-chg-b v2a-chg-b-new">새로 가능</span>', h)
        self.assertIn('class="v2a-chg-b v2a-chg-b-drop">하락</span>', h)
        self.assertIn('class="v2a-chg-b v2a-chg-b-up">상승</span>', h)
        # 실부담 변화(E: 어제 2억 → 오늘 1억 8,000만)
        self.assertIn("실부담 2억 원 → 1억 8,000만", h)
        # 단지 클릭 → 기존 상세(openSheet)로 연결되는 data-v2a-open
        for cid in ["A", "H", "E", "D", "I", "G", "J"]:
            self.assertIn('data-v2a-open="%s"' % cid, h)
        self.assertNotIn('data-v2a-open="B"', h)
        self.assertEqual(out["allRows"], 7)
        self.assertEqual(out["newF"], {"filter": "new", "rows": 2, "meta": True})
        self.assertEqual(out["dropF"], {"rows": 3, "meta": True})
        self.assertEqual(out["upF"], {"rows": 2, "meta": True})
        self.assertEqual(out["reset"], "ALL")

    def test_changes_view_zero_state_and_nation_stats(self):
        out = _run_changes(r"""
          v2aHomeBoot();
          __out.chip = __mk("v2aChgRetTxt").textContent;
          var ch = v2aChangesData();
          __out.counts = ch.counts;
          v2aOpenView("changes");
          __out.html = __mk("v2aChangesBody").innerHTML;
          var st = v2aNationStats();
          __out.st = { total: st.total, rtWeek: st.rtWeek, drop: st.drop, surge: st.surge, recent: st.recent.map(function (d) { return d[0]; }) };
        """, setup_js=ROWS_MIN_JS, saved_js=ZERO_JS)
        # 변동 0건이면 담백한 문구
        self.assertEqual(out["chip"], "0건 · 매일 08:30 실거래 확인")
        self.assertEqual(out["counts"], {"new": 0, "drop": 0, "up": 0, "total": 0})
        h = out["html"]
        self.assertIn("어제 저장 기준 대비", h)
        self.assertIn("새로 달라진 단지가 없어요", h)
        self.assertIn("기준 · 12/26 09:05 저장한 내 조건", h)
        self.assertIn("내 조건 기준 · 12/26 08:30 갱신", h)
        # 전국 변동 요약: ROWS 실데이터 기반(최근 7일 실거래 4곳 · 급매 실거래 DROP 1곳 · KB 상한 돌파 SURGE 1곳)
        self.assertEqual(out["st"], {"total": 10, "rtWeek": 4, "drop": 1, "surge": 1, "recent": ["A", "F", "E", "B"]})
        self.assertIn("전국 변동 요약", h)
        self.assertIn("<span>전국 단지</span><b>10개</b>", h)
        self.assertIn("<span>최근 7일 실거래 반영</span><b>4곳</b>", h)
        self.assertIn("<span>급매 실거래 (시세 대비 할인)</span><b>1곳</b>", h)
        self.assertIn("<span>KB 상한 돌파</span><b>1곳</b>", h)
        self.assertIn('실거래 12.24', h)
        self.assertIn('data-v2a-open="A"', h)
        self.assertNotIn("곳 달라졌어요", h)

    def test_first_visit_shows_guidance_without_fake_change_numbers(self):
        out = _run_changes(r"""
          v2aHomeBoot();
          __out.isRet = document.body.classList.contains("v2a-returning");
          __out.retTxt = __mk("v2aChgRetTxt").textContent;
          var data = v2aChangesData();
          __out.data = data;
          v2aOpenView("changes");
          __out.html = __mk("v2aChangesBody").innerHTML;
          __out.title = __mk("v2aSubTitle").textContent;
        """, setup_js=ROWS_MIN_JS, no_saved=True)
        self.assertFalse(out["isRet"])
        self.assertIsNone(out["data"])  # 저장 조건이 없으면 비교 자체가 없다
        self.assertEqual(out["retTxt"], "")
        h = out["html"]
        self.assertEqual(out["title"], "오늘의 변동")
        self.assertIn("내 조건을 저장하면 어제와 달라진 단지를 매일 자동으로 표시해 드립니다", h)
        self.assertIn('id="v2aChgInputBtn" onclick="v2aStart()">내 조건 10초 입력하기', h)
        self.assertIn("전국 기준 · 12/26 08:30 갱신", h)
        # 거짓 변동 숫자를 만들지 않는다
        self.assertNotIn("곳 달라졌어요", h)
        self.assertNotIn("새로 가능</span><b>", h)
        self.assertNotIn("가격·실부담 하락</span><b>", h)
        self.assertNotIn("v2a-chg-b-new", h)  # 새로 가능 배지는 없고 최근 실거래 목록만
        self.assertNotIn("v2a-chg-reasons", h)
        # 실제 전국 데이터 요약은 함께 보여 준다
        self.assertIn("전국 변동 요약", h)
        self.assertIn("<span>최근 7일 실거래 반영</span><b>4곳</b>", h)
        # 안내 버튼 → 기존 내 정보 입력 화면(v2aStart)
        self.assertIn('onclick="v2aStart()"', h)

    def test_snapshotless_saved_condition_uses_items_only(self):
        # 저장 공간 부족 폴백처럼 snap 이 없는 저장 조건: items 대비 실부담 오름만 상승으로 센다(추측 금지)
        js = r"""
          __saved = { v: 2, cond: { mode: "LIVE", reg: "ALL", cash: 20000, houses: 1, first: 0, inc: 10000, goal: "MAX", hh300: 1, net: 0 },
                      savedAt: "2026-12-26T08:45:00", items: { B: 15000, D: 18000, E: 20000, G: 17000 } };
          v2aHomeBoot();
          var ch = v2aChangesData();
          __out.counts = ch.counts;
          __out.seq = ch.items.map(function (it) { return [it.cid, it.kind, it.why]; });
          __out.chip = __mk("v2aChgRetTxt").textContent;
        """
        out = _run_changes(js, setup_js=ROWS_MIN_JS, no_saved=True)
        by = {cid: [kind, why] for cid, kind, why in out["seq"]}
        # snap 이 없으니 시세 사유는 없고, 새로 가능은 '신규 진입'으로 표기
        self.assertEqual(by["A"], ["new", "신규 진입"])
        self.assertEqual(by["H"], ["new", "신규 진입"])
        self.assertEqual(by["E"], ["drop", "실부담 -2,000만"])
        self.assertEqual(by["D"], ["up", "실부담 +1,000만"])
        self.assertNotIn("G", by)
        self.assertEqual(out["counts"], {"new": 2, "drop": 1, "up": 1, "total": 4})
        self.assertEqual(out["chip"], "새로 가능 +2 · 하락 1")

    def test_gap_mode_jeonse_reason_tags(self):
        js = r"""
          __saved = { v: 2, cond: { mode: "GAP", reg: "ALL", cash: 20000, houses: 1, first: 0, inc: 10000, goal: "MAX", hh300: 1, net: 0 },
                      savedAt: "2026-12-26T08:45:00",
                      items: { B: 15000, D: 19000, E: 18000, G: 17000, H: 18500 },
                      snap: { A: [60000, 30000], B: [50000, 25000], C: [70000, 34000], D: [55000, 0], E: [40000, 20000],
                              F: [80000, 42000], G: [45000, 25000], H: [52000, 26000], I: [90000, 45000], J: [110000, 45000] } };
          v2aHomeBoot();
          var ch = v2aChangesData();
          __out.seq = ch.items.map(function (it) { return [it.cid, it.kind, it.why]; });
          v2aOpenView("changes");
          __out.html = __mk("v2aChangesBody").innerHTML;
        """
        out = _run_changes(js, setup_js=ROWS_MIN_JS, no_saved=True)
        by = {cid: [kind, why] for cid, kind, why in out["seq"]}
        # 갭투자: 전세가 오르면 갭축소(하락), 내리면 갭확대(상승)
        self.assertEqual(by["C"], ["drop", "전세 +1,000만 갭축소"])
        self.assertEqual(by["F"], ["up", "전세 -2,000만 갭확대"])
        h = out["html"]
        self.assertIn('class="v2a-chg-rs v2a-chg-rs-down">전세 +1,000만 갭축소</span>', h)
        self.assertIn('class="v2a-chg-rs v2a-chg-rs-up">전세 -2,000만 갭확대</span>', h)

    def test_changes_open_back_and_physical_back(self):
        out = _run_changes(r"""
          v2aHomeBoot();
          v2aOpenView("changes");
          __out.open = { view: V2A_VIEW, pushes: __histPushes, state: __hist.state };
          v2aGoHome();
          __out.home = { view: V2A_VIEW, attr: __bodyAttr["data-v2a-view"], subHidden: __mk("v2aSub").hidden, backs: __histBacks };
          v2aOpenView("changes");
          __hist.back();   // 폰 물리 뒤로가기
          __out.popBack = { view: V2A_VIEW, attr: __bodyAttr["data-v2a-view"] };
          __hist.pushState({ v2aView: "changes" });
          __firePop({ v2aView: "changes" });
          __out.forward = { view: V2A_VIEW, title: __mk("v2aSubTitle").textContent };
        """)
        self.assertEqual(out["open"], {"view": "changes", "pushes": 1, "state": {"v2aView": "changes"}})
        self.assertEqual(out["home"], {"view": "home", "attr": "home", "subHidden": True, "backs": 1})
        self.assertEqual(out["popBack"], {"view": "home", "attr": "home"})
        self.assertEqual(out["forward"], {"view": "changes", "title": "오늘의 변동"})

    def test_many_changes_paginate_with_more_button(self):
        out = _run_changes(r"""
          for (var i = 0; i < 25; i++) {
            var nid = "N" + i;
            ROWS.push(R(nid, "SEOUL", "강남구", 95000 + i, 40000, 50000, 900, "", "", 0, 10));
            __saved.snap[nid] = [100000 + i, 40000];
          }
          v2aHomeBoot();
          var ch = v2aChangesData();
          __out.total = ch.counts.total;
          v2aOpenView("changes");
          var h1 = __mk("v2aChangesBody").innerHTML;
          __out.first = { rows: (h1.match(/v2a-chg-row/g) || []).length, more: h1.indexOf("더 보기 (12곳 남음)") !== -1 };
          v2aMore("changes");
          var h2 = __mk("v2aChangesBody").innerHTML;
          __out.second = { rows: (h2.match(/v2a-chg-row/g) || []).length, more: h2.indexOf("더 보기") !== -1 };
        """)
        self.assertEqual(out["total"], 32)
        self.assertEqual(out["first"], {"rows": 20, "more": True})
        self.assertEqual(out["second"], {"rows": 32, "more": False})


if __name__ == "__main__":
    unittest.main()
