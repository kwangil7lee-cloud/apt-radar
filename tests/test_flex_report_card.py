"""1단계 '합법적 플렉스 성적표' 카드 검증 테스트.

실행: python3 -m unittest discover -s tests -v  (저장소 루트에서)

- build_site.py·dist/index.html·dist/app.js에 성적표 카드 DOM·CSS·함수가 들어갔는지
- quickjs로 실제 계산 로직 실행: 등급 경계(S/A/B/C/D), 도달 가격대 백분위,
  전국·지역 선택 가능 %, 하위권 긍정 타이틀 최소 1개 보장, 긍정 신호만 사용
- 기본 프라이버시: 현금·연소득·실부담·월 원리금·구체 단지명이 기본 HTML에 없고
  '금액 보여주기' 토글을 켤 때만 요약 금액이 나타나는지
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
except Exception:  # pragma: no cover - 환경에 따라 없을 수 있음
    quickjs = None

try:
    import esprima  # type: ignore
except Exception:  # pragma: no cover
    esprima = None

DIST = os.path.join(REPO_ROOT, "dist")
FLEX_MARK = "// ── 1단계 내 조건 등급표 카드 ──"
FLEX_END_MARK = "function applyTypeToRow"
GRADE_TITLES = {
    "S": "최상위 컷",
    "A": "상위 티어",
    "B": "탄탄한 선택권",
    "C": "지역 공략형",
    "D": "지금부터 쌓는 구간",
}
FORBIDDEN_WORDS = ["주의", "압박", "위험", "부족", "역전세", "기죽"]
FOOTER = "내집컷 apt-radar-5gh.pages.dev · 매일 08:30 업데이트"
REASON = "내 현금·월급 컷 기준, 실부담 닿는 최고가 단지 가격 위치"


def _extract_flex_block(app_js):
    start = app_js.index(FLEX_MARK)
    end = app_js.index(FLEX_END_MARK, start)
    return app_js[start:end]


def mk_row(cid, group, sgg, sale, hh=500, req=10000, jr=60, gap=10000, score=50,
           sig="", warn="", toheo=0, nm=None, emd="중동"):
    """테스트용 ROWS 행(29개 필드). 인덱스는 build_rows_and_index 스키마와 같다.
    단위 테스트 하네스에서는 d[10]을 실부담(calcRealBurden)으로 쓴다."""
    return [
        cid, group, sgg, emd, nm or ("테스트단지" + str(cid)), hh, sale, 0, jr, gap, req,
        0, 0, score, 0, 0, 0, sig, "", "", "", warn, "", "", 0, 84.9, toheo, "2015.01", [],
    ]


HARNESS_JS = r'''
var __out = {};
var __ids = {};
function __El(id) {
  this.id = id; this.style = {}; this.innerHTML = ""; this.innerText = "";
  this.attrs = {}; this.classes = {};
  var self = this;
  this.classList = {
    toggle: function (c, on) { self.classes[c] = !!on; },
    add: function (c) { self.classes[c] = true; },
    remove: function (c) { self.classes[c] = false; },
    contains: function (c) { return !!self.classes[c]; }
  };
}
__El.prototype.setAttribute = function (k, v) { this.attrs[k] = String(v); };
__El.prototype.getAttribute = function (k) { return Object.prototype.hasOwnProperty.call(this.attrs, k) ? this.attrs[k] : null; };
__ids.flexCard = new __El("flexCard");
var document = {
  getElementById: function (id) { return __ids[id] || null; },
  querySelectorAll: function () { return []; }
};

var ROWS = [];
var __stress = {};
var isFullLoaded = true;
var curView = "FILTER";
var curMode = "LIVE", curRegion = "ALL", curCash = 30000, curHouses = 1, curIncome = 10000;
var curGoal = "MAX", curHh300 = true, curNetMonthly = 0;

function sanitizeCond(c) {
  c = c || {};
  return {
    mode: c.mode === "GAP" ? "GAP" : "LIVE",
    reg: c.reg || "ALL",
    cash: Number(c.cash) || 0,
    houses: parseInt(c.houses, 10) || 1,
    inc: Number(c.inc) || 0,
    goal: c.goal || "MAX",
    hh300: (c.hh300 === undefined || c.hh300 === null) ? true : !!c.hh300,
    net: Number(c.net) || 0
  };
}
function currentCond() {
  return sanitizeCond({ mode: curMode, reg: curRegion, cash: curCash, houses: curHouses, inc: curIncome, goal: curGoal, hh300: curHh300, net: curNetMonthly });
}
function condKey(c) {
  c = sanitizeCond(c);
  return [c.mode, c.reg, c.cash, c.houses, c.inc, c.goal, c.hh300 ? 1 : 0, c.net].join("|");
}
function withCond(cond, fn) {
  var keepMode = curMode, keepHouses = curHouses, keepIncome = curIncome;
  curMode = cond.mode; curHouses = cond.houses; curIncome = cond.inc;
  try { return fn(); }
  finally { curMode = keepMode; curHouses = keepHouses; curIncome = keepIncome; }
}
function matchRegion(d, reg) {
  if (reg === "ALL") return true;
  return d[1] === reg;
}
function passCoreFilters(d, cond) {
  if (!d) return false;
  if (!matchRegion(d, cond.reg)) return false;
  if (cond.hh300 && Number(d[5] || 0) < 300) return false;
  if (cond.mode === "GAP" && Number(d[8] || 0) <= 0) return false;
  return true;
}
function calcRealBurden(d, mode) { return Number(d[10]); }
function calcStressInfo(d) { return __stress[String(d[0])] || null; }
function __comma(n) { return String(n).replace(/\B(?=(\d{3})+(?!\d))/g, ","); }
function fmtEok(m) {
  m = Math.round(Number(m) || 0);
  if (m <= 0) return "데이터 없음";
  var e = Math.floor(m / 10000), r = m % 10000;
  if (e > 0 && r > 0) return e + "억 " + __comma(r) + "만";
  if (e > 0) return e + "억 원";
  return __comma(r) + "만 원";
}
function shortIncomeText(v) {
  v = Number(v) || 0;
  if (v <= 0) return "소득 제한 없음";
  if (v >= 10000) return "연봉 " + (Math.round((v / 10000) * 10) / 10) + "억";
  return "연봉 " + (Math.round((v / 1000) * 10) / 10) + "천만";
}
function filterRegionLabel(r) {
  var m = { ALL: "전국", SEOUL: "서울", METRO: "경기·인천", BUSAN: "부산", DAEGU: "대구", DAEJEON: "대전", GWANGJU: "광주", ULSAN: "울산", LOCAL: "기타 지방", GYEONGGI: "경기" };
  return m[r] || r;
}
function escHtml(s) {
  return String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}
function __resetFx(rows, stress) {
  ROWS = rows || [];
  __stress = stress || {};
  __flexCache = { rowsRef: null, key: "", report: null };
  flexShowAmounts = false;
  curView = "FILTER";
  isFullLoaded = true;
  __ids.flexCard.innerHTML = "";
  __ids.flexCard.style = {};
}
'''


def _run_js(body):
    ctx = quickjs.Context()
    ctx.eval(HARNESS_JS)
    ctx.eval(_extract_flex_block(bs.APP_JS_CODE))
    ctx.eval(body)
    return json.loads(ctx.eval("JSON.stringify(__out)"))


class FlexCardStaticTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(DIST, "index.html"), encoding="utf-8") as f:
            cls.index = f.read()
        with open(os.path.join(DIST, "app.js"), encoding="utf-8") as f:
            cls.app = f.read()
        with open(os.path.join(REPO_ROOT, "build_site.py"), encoding="utf-8-sig") as f:
            cls.source = f.read()
        cls.block = _extract_flex_block(bs.APP_JS_CODE)

    def test_flex_card_dom_sits_at_top_of_results(self):
        for html in (self.index, self.source):
            self.assertIn('<section id="flexCard" class="flex-card" role="region" aria-label="내 조건 등급표"></section>', html)
            # 기획서 내부 용어('합법적 플렉스 성적표')는 사용자 화면·접근성 라벨에 남기지 않는다
            self.assertNotIn("합법적 플렉스 성적표", html)
            sec = html.index('<div class="container" id="listSection">')
            flex = html.index('id="flexCard"')
            rule = html.index('id="ruleBanner"')
            status = html.index('id="statusLine"')
            cards = html.index('id="cardList"')
            self.assertTrue(sec < flex < rule < status < cards)

    def test_app_js_matches_dist_and_flex_logic_present(self):
        self.assertEqual(self.app, bs.APP_JS_CODE)
        for needle in [
            "var flexShowAmounts = false;",
            "var FLEX_GRADE_TITLES = { S: \"최상위 컷\", A: \"상위 티어\", B: \"탄탄한 선택권\", C: \"지역 공략형\", D: \"지금부터 쌓는 구간\" };",
            "NAEJIPCUT · MY TIER REPORT",
            "fc-seal-tier\">TIER</span>",
            "fc-seal-letter",
            "fc-gauge-track",
            "fc-gauge-pin",
            "fc-gauge-fill",
            "TOP <b>",
            "el.setAttribute(\"data-tier\", r.grade);",
            "function flexGradeForPct(pct)",
            "if (pct <= 5) return \"S\";",
            "if (pct <= 15) return \"A\";",
            "if (pct <= 35) return \"B\";",
            "if (pct <= 60) return \"C\";",
            "function computeFlexReport(cond)",
            "function buildFlexCardHtml(r)",
            "function renderFlexCard()",
            "function toggleFlexAmounts()",
            "role=", "switch", "aria-checked",
            "금액 보여주기",
            "금액 숨기기",
            "전국 \" + total.toLocaleString() + \"단지 중 \"",
            "가격대까지 도달",
            "월급으로 버티는 집",
            "% · 하방 지지",
            "곳 발견",
            REASON,
            FOOTER,
            "renderFlexCard();",
        ]:
            self.assertIn(needle, self.app)
        if esprima is not None:
            esprima.parseScript(self.app)

    def test_flex_block_keeps_positive_tone_only(self):
        for word in FORBIDDEN_WORDS:
            self.assertNotIn(word, self.block, "성적표 카드 코드에 불안·감점 표현이 들어가면 안 됩니다: " + word)

    def test_flex_card_css_dark_navy_champagne_gold_and_hierarchy(self):
        for needle in [
            "/* 1단계 내 조건 등급표 카드 — 등급별 메탈릭 티어 테마 · 프리미엄 카드 질감 · 프라이버시 기본 보호 */",
            ".flex-card {{ --fc-hi:",
            "position: relative; display: none; margin: 0 0 14px; padding: 24px 20px 18px;",
            "border-radius: 22px; overflow: hidden;",
            # 실물 카드 질감: 이중 프레임(내측 헤어라인)·대각선 sheen·대형 워터마크 티어 문자
            "inset 0 0 0 4px rgba(0,0,0,0.30), inset 0 0 0 5px var(--fc-line-soft)",
            ".flex-card::before {{ content: attr(data-tier);",
            ".flex-card::after {{ content: \"\"; position: absolute; inset: 0;",
            "linear-gradient(118deg, transparent 10%, var(--fc-sheen) 28%",
            # 등급별 메탈릭 티어 테마
            ".flex-card[data-tier=\"S\"] {{ --fc-hi: #FFF7D1; --fc-mid: #F5CE4E; --fc-lo: #B8861B;",
            "--fc-bg-1: #1A150A; --fc-bg-2: #0C0A06; --fc-bg-3: #020203;",
            ".flex-card[data-tier=\"A\"] {{ --fc-hi: #FBF1D6; --fc-mid: #E4C990; --fc-lo: #A98A4E;",
            "--fc-bg-1: #0D2A33; --fc-bg-2: #0A1B2E; --fc-bg-3: #050E18;",
            ".flex-card[data-tier=\"B\"] {{ --fc-hi: #FFFFFF; --fc-mid: #DCE5F2; --fc-lo: #8FA2BE;",
            "--fc-bg-1: #12295C; --fc-bg-2: #0C1B40; --fc-bg-3: #060D22;",
            ".flex-card[data-tier=\"C\"] {{ --fc-hi: #FFE6D6; --fc-mid: #E0A488; --fc-lo: #9E604A;",
            "--fc-bg-1: #2E2522; --fc-bg-2: #1D1716; --fc-bg-3: #0C0A0A;",
            ".flex-card[data-tier=\"D\"] {{ --fc-hi: #F7FAFF; --fc-mid: #C6D0DC; --fc-lo: #7F8C9E;",
            "--fc-bg-1: #232A35; --fc-bg-2: #161B23; --fc-bg-3: #0A0D12;",
            # 메탈릭 TIER 인장(각진 육각 실드) + 도달 위치 게이지
            ".fc-seal {{ position: relative; flex: 0 0 auto; width: 48px; height: 52px;",
            "clip-path: polygon(50% 0%, 94% 24%, 94% 76%, 50% 100%, 6% 76%, 6% 24%);",
            ".fc-seal-tier {{ position: relative; z-index: 1; font-size: 7px;",
            ".fc-seal-letter {{",
            ".fc-gauge {{ margin: 2px 0 4px; }}",
            ".fc-gauge-track {{",
            ".fc-gauge-fill {{",
            ".fc-gauge-pin {{",
            ".fc-gauge-ends {{",
            ".fc-title {{",
            ".fc-pill {{",
            ".fc-toggle[aria-checked=\"true\"]",
            ".fc-amounts {{ display: grid; grid-template-columns: repeat(2, minmax(0, 1fr));",
        ]:
            self.assertIn(needle, self.source)
        title_px = int(re.search(r"\.fc-title \{\{ margin-top: 2px; font-size: (\d+)px;", self.source).group(1))
        letter_px = int(re.search(r"\.fc-seal-letter \{\{[^}]*font-size: (\d+)px;", self.source).group(1))
        self.assertGreaterEqual(title_px, letter_px * 2, "칭호가 인장 등급 문자보다 확실히 커야 합니다")
        m = re.search(r"@media \(max-width:360px\) \{\{(.*?)\}\}\s*</style>", self.source, re.S)
        self.assertIsNotNone(m)
        self.assertIn(".preset-chip {{ min-height:56px;", m.group(1))
        self.assertIn(".flex-card {{ padding: 20px 16px 15px; }}", m.group(1))
        self.assertIn(".fc-seal {{ width: 42px; height: 46px; }}", m.group(1))


@unittest.skipIf(quickjs is None, "quickjs 없음")
class FlexCardLogicTest(unittest.TestCase):
    def test_grade_boundaries_and_titles(self):
        pts = [0, 1, 5, 5.01, 10, 15, 15.01, 25, 35, 35.01, 50, 60, 60.01, 80, 100]
        body = "var __pts = " + json.dumps(pts) + ";\n" + r'''
        __out.grades = __pts.map(function (p) { return flexGradeForPct(p); });
        __out.titles = __pts.map(function (p) { return flexGradeTitle(flexGradeForPct(p)); });
        '''
        res = _run_js(body)
        expect = ["S", "S", "S", "A", "A", "A", "B", "B", "B", "C", "C", "C", "D", "D", "D"]
        self.assertEqual(res["grades"], expect)
        self.assertEqual(res["titles"], [GRADE_TITLES[g] for g in expect])

    def test_pct_text_rounding(self):
        body = "var __p = [0, 0.01, 0.04, 0.1, 12.34, 12.36, 27.9, 50, 100];\n" + r'''
        __out.t = __p.map(function (p) { return flexPctText(p); });
        '''
        res = _run_js(body)
        self.assertEqual(res["t"], ["0%", "<0.1%", "<0.1%", "0.1%", "12.3%", "12.4%", "27.9%", "50%", "100%"])

    def test_region_labels(self):
        body = r'''
        __out.labels = [
          flexRegionLabel("부천시 원미구", "METRO"),
          flexRegionLabel("구로구", "SEOUL"),
          flexRegionLabel("해운대구", "BUSAN"),
          flexRegionLabel("수원시 영통구", "METRO"),
          flexRegionLabel("부평구", "METRO"),
          flexRegionLabel("중구", "LOCAL"),
          flexRegionLabel("서대문구", "METRO")
        ];
        '''
        res = _run_js(body)
        self.assertEqual(res["labels"], ["경기 부천시", "서울 구로구", "부산 해운대구", "경기 수원시", "인천 부평구", "중구", "서울 서대문구"])

    def test_reach_percentile_selection_rate_and_grade_boundaries_with_real_math(self):
        rows = [mk_row("R%03d" % i, "SEOUL", "구로구", i * 1000, req=i * 1000) for i in range(1, 101)]
        cases = [
            # (cash, expected grade, expected reach em, expected display pct)
            (100000, "S", "1% 이내", 0.0),
            (95000, "S", "5%", 5.0),
            (94000, "A", "6%", 6.0),
            (85000, "A", "15%", 15.0),
            (84000, "B", "16%", 16.0),
            (65000, "B", "35%", 35.0),
            (64000, "C", "36%", 36.0),
            (40000, "C", "60%", 60.0),
            (39000, "D", "61%", 61.0),
        ]
        body = "var __rows = " + json.dumps(rows, ensure_ascii=False) + ";\nvar __cases = " + json.dumps(cases) + ";\n" + r'''
        __out.cases = [];
        __cases.forEach(function (c) {
          __resetFx(__rows, {});
          var r = computeFlexReport({ mode: "LIVE", reg: "ALL", cash: c[0], houses: 1, inc: 0, goal: "MAX", hh300: true });
          __out.cases.push({
            grade: r.grade, title: r.title, reachEm: r.reachEm, reachText: r.reachText,
            topPct: Math.round(r.topPct * 100) / 100,
            nationalPct: Math.round(r.nationalPct * 100) / 100,
            nationalText: r.nationalText,
            eligibleCount: r.eligibleCount, total: r.total,
            positives: r.positives, location: r.location
          });
        });
        '''
        res = _run_js(body)
        for c, got in zip(cases, res["cases"]):
            cash, grade, reach_em, top_pct = c
            self.assertEqual(got["grade"], grade, (cash, got))
            self.assertEqual(got["title"], GRADE_TITLES[grade])
            self.assertEqual(got["reachEm"], reach_em, (cash, got))
            self.assertEqual(got["topPct"], top_pct, (cash, got))
            self.assertEqual(got["reachText"], "상위 " + reach_em + " 가격대까지 도달")
            self.assertEqual(got["eligibleCount"], cash // 1000)
            self.assertEqual(got["total"], 100)
            self.assertAlmostEqual(got["nationalPct"], (cash // 1000) / 100.0 * 100.0, places=2)
            self.assertEqual(got["nationalText"], "전국 100단지 중 " + flex_pct_expect(got["nationalPct"]) + " 선택 가능")
            self.assertEqual(got["location"], "서울 구로구")
            # 하위권(D)에서도 긍정 타이틀은 최소 1개 보장된다
            self.assertGreaterEqual(len(got["positives"]), 1, (cash, got["positives"]))

    def test_national_and_regional_selection_rates_and_region_positive_title(self):
        rows = []
        for i in range(1, 11):
            rows.append(mk_row("S%02d" % i, "SEOUL", "구로구", i * 5000, req=i * 2500, jr=60))
        for i in range(1, 11):
            rows.append(mk_row("M%02d" % i, "METRO", "부천시 원미구", 50000 + i * 5000, req=(50000 + i * 5000) // 2, jr=60))
        body = "var __rows = " + json.dumps(rows, ensure_ascii=False) + ";\n" + r'''
        __resetFx(__rows, {});
        var all = computeFlexReport({ mode: "LIVE", reg: "ALL", cash: 30000, houses: 1, inc: 0, goal: "MAX", hh300: true });
        var metro = computeFlexReport({ mode: "LIVE", reg: "METRO", cash: 30000, houses: 1, inc: 0, goal: "MAX", hh300: true });
        var seoul = computeFlexReport({ mode: "LIVE", reg: "SEOUL", cash: 30000, houses: 1, inc: 0, goal: "MAX", hh300: true });
        __out.all = all;
        __out.metro = metro;
        __out.seoul = seoul;
        '''
        res = _run_js(body)
        # 전국: 20곳 중 서울 10곳(전부 가능) + 경기 2곳(5.5억·6억) = 12곳 선택 가능, 최고가 6억
        self.assertEqual(res["all"]["total"], 20)
        self.assertEqual(res["all"]["eligibleCount"], 12)
        self.assertEqual(res["all"]["nationalPct"], 60)
        self.assertEqual(res["all"]["nationalText"], "전국 20단지 중 60% 선택 가능")
        self.assertEqual(res["all"]["reachEm"], "40%")
        self.assertEqual(res["all"]["grade"], "C")
        self.assertEqual(res["all"]["location"], "경기 부천시")
        # 전국(ALL)일 때는 전국 선택률 문장이 메트릭과 중복되지 않는다 — 다른 긍정 신호가 있으면 그대로 사용
        self.assertTrue(any("하방 지지" in p for p in res["all"]["positives"]))
        self.assertFalse(any("전국 단지 중" in p for p in res["all"]["positives"]))
        # 경기·인천 선택 시: 지역 10곳 중 2곳 선택 가능 (20%), 전국은 60%
        self.assertEqual(res["metro"]["regionTotal"], 10)
        self.assertEqual(res["metro"]["eligibleCount"], 2)
        self.assertEqual(res["metro"]["regionPct"], 20)
        self.assertEqual(res["metro"]["nationalPct"], 10)
        self.assertEqual(res["metro"]["nationalText"], "전국 20단지 중 10% 선택 가능")
        self.assertEqual(res["metro"]["regionText"], "경기·인천 단지 중 20% 선택 가능")
        self.assertEqual(res["metro"]["positives"][0], "경기·인천 단지 중 20% 선택 가능")
        # 서울 선택 시: 서울 10곳 중 10곳 선택 가능 (100%), 전국은 50%
        self.assertEqual(res["seoul"]["regionTotal"], 10)
        self.assertEqual(res["seoul"]["eligibleCount"], 10)
        self.assertEqual(res["seoul"]["regionText"], "서울 단지 중 100% 선택 가능")
        self.assertEqual(res["seoul"]["nationalPct"], 50)
        self.assertEqual(res["seoul"]["location"], "서울 구로구")
        self.assertEqual(res["seoul"]["positives"][0], "서울 단지 중 100% 선택 가능")

    def test_lower_tier_always_gets_positive_title(self):
        # 비싼 단지 19곳 + 간신히 닿는 1곳(전세가율 85%·급매 아님·월 상환 부담) → D등급
        rows = [mk_row("LOW", "LOCAL", "중구", 5000, req=10000, jr=85, score=40, warn="")]
        for i in range(19):
            rows.append(mk_row("HI%02d" % i, "LOCAL", "중구", 100000 + i * 1000, req=90000, jr=85, score=40))
        stress = {"LOW": {"hasLoan": True, "hasNet": True, "m4": 150, "pct": 44, "cls": "pay-risk", "shortTxt": "월 상환 위험", "fullTxt": "무리한 수준"}}
        body = "var __rows = " + json.dumps(rows, ensure_ascii=False) + ";\nvar __stress = " + json.dumps(stress, ensure_ascii=False) + ";\n" + r'''
        __resetFx(__rows, __stress);
        curCash = 10000; curIncome = 10000; curRegion = "ALL"; curMode = "LIVE";
        __out.r = computeFlexReport(currentCond());
        __resetFx(__rows, __stress);
        renderFlexCard();
        __out.html = __ids.flexCard.innerHTML;
        '''
        res = _run_js(body)
        r = res["r"]
        self.assertEqual(r["grade"], "D")
        self.assertEqual(r["title"], "지금부터 쌓는 구간")
        self.assertEqual(r["reachEm"], "95%")
        self.assertGreaterEqual(len(r["positives"]), 1)
        self.assertEqual(r["positives"][0], "전국 단지 중 5% 선택 가능")
        for p in r["positives"]:
            for w in FORBIDDEN_WORDS:
                self.assertNotIn(w, p)
        self.assertIn("지금부터 쌓는 구간", res["html"])
        self.assertIn('<span class="fc-pill">전국 단지 중 5% 선택 가능</span>', res["html"])

    def test_priority_order_includes_monthly_safe_and_rent_support(self):
        rows = [mk_row("T1", "SEOUL", "구로구", 60000, req=28000, jr=65, score=75, sig="DROP")]
        rows.append(mk_row("T2", "SEOUL", "구로구", 20000, req=12000, jr=60, score=50))
        stress = {"T1": {"hasLoan": True, "hasNet": True, "m4": 132, "pct": 18, "cls": "pay-safe", "shortTxt": "월 상환 여유", "fullTxt": ""}}
        body = "var __rows = " + json.dumps(rows, ensure_ascii=False) + ";\nvar __stress = " + json.dumps(stress, ensure_ascii=False) + ";\n" + r'''
        __resetFx(__rows, __stress);
        var r = computeFlexReport({ mode: "LIVE", reg: "SEOUL", cash: 30000, houses: 1, inc: 10000, goal: "MAX", hh300: true });
        __out.r = r;
        '''
        res = _run_js(body)
        self.assertEqual(res["r"]["positives"], [
            "서울 단지 중 100% 선택 가능",
            "월급으로 버티는 집",
            "전세가율 65% · 하방 지지",
        ])
        self.assertEqual(res["r"]["location"], "서울 구로구")

    def test_gap_mode_uses_gap_universe(self):
        rows = [
            mk_row("G1", "SEOUL", "구로구", 90000, req=25000, jr=60, gap=25000),
            mk_row("G2", "SEOUL", "구로구", 120000, req=60000, jr=60, gap=60000),
            mk_row("G3", "SEOUL", "구로구", 30000, req=8000, jr=0, gap=0),      # 전세 데이터 없음 → 갭 불가
            mk_row("G4", "SEOUL", "구로구", 200000, req=50000, jr=60, gap=50000, toheo=1),  # 토허제 → 갭 불가
        ]
        body = "var __rows = " + json.dumps(rows, ensure_ascii=False) + ";\n" + r'''
        __resetFx(__rows, {});
        __out.r = computeFlexReport({ mode: "GAP", reg: "ALL", cash: 30000, houses: 1, inc: 10000, goal: "MAX", hh300: true });
        '''
        res = _run_js(body)
        r = res["r"]
        # 갭 가능 분포(토허제·전세 없음 제외) 2곳 중 1곳 선택 가능, 최고가 9억
        self.assertEqual(r["total"], 2)
        self.assertEqual(r["eligibleCount"], 1)
        self.assertEqual(r["nationalPct"], 50)
        self.assertEqual(r["reachEm"], "50%")  # 12억 단지 1곳이 더 비쌈
        self.assertIn("전세가율 60% · 하방 지지", r["positives"])
        self.assertEqual(r["amounts"]["monthly"], "없음 (전세 낀 갭)")


def flex_pct_expect(pct):
    """flexPctText 규칙을 파이썬에서 재현 (테스트 기대값 계산용)."""
    pct = float(pct)
    if pct <= 0:
        return "0%"
    if pct < 0.1:
        return "<0.1%"
    r = round(pct * 10) / 10
    if r >= 100:
        return "100%"
    return ("%g" % r) + "%"


@unittest.skipIf(quickjs is None, "quickjs 없음")
class FlexCardRenderPrivacyTest(unittest.TestCase):
    ROWS = [
        mk_row("A1", "METRO", "부천시 원미구", 89000, req=29000, jr=62, score=50, nm="테스트플렉스아파트"),
        mk_row("X1", "METRO", "부천시 원미구", 120000, req=100000, jr=55),
        mk_row("X2", "METRO", "부천시 원미구", 130000, req=100000, jr=55),
        mk_row("X3", "METRO", "부천시 원미구", 140000, req=100000, jr=55),
        mk_row("C1", "METRO", "수원시 영통구", 20000, req=12000, jr=50),
        mk_row("C2", "METRO", "수원시 영통구", 21000, req=12000, jr=50),
        mk_row("C3", "METRO", "수원시 영통구", 22000, req=12000, jr=50),
        mk_row("C4", "METRO", "수원시 영통구", 23000, req=12000, jr=50),
        mk_row("C5", "METRO", "수원시 영통구", 24000, req=12000, jr=50),
        mk_row("C6", "METRO", "수원시 영통구", 25000, req=12000, jr=50),
    ]
    STRESS = {"A1": {"hasLoan": True, "hasNet": True, "m4": 132, "pct": 18, "cls": "pay-safe", "shortTxt": "월 상환 여유", "fullTxt": ""}}

    def _render(self, extra=""):
        body = "var __rows = " + json.dumps(self.ROWS, ensure_ascii=False) + ";\nvar __stress = " + json.dumps(self.STRESS, ensure_ascii=False) + ";\n" + r'''
        __resetFx(__rows, __stress);
        curMode = "LIVE"; curRegion = "METRO"; curCash = 30000; curIncome = 10000; curHouses = 1; curHh300 = true; curView = "FILTER";
        renderFlexCard();
        __out.defaultHtml = __ids.flexCard.innerHTML;
        __out.defaultDisplay = __ids.flexCard.style.display;
        __out.defaultGradeAttr = __ids.flexCard.getAttribute("data-flex-grade");
        __out.defaultTierAttr = __ids.flexCard.getAttribute("data-tier");
        __out.report = computeFlexReport(currentCond());
        toggleFlexAmounts();
        __out.onHtml = __ids.flexCard.innerHTML;
        toggleFlexAmounts();
        __out.offAgainHtml = __ids.flexCard.innerHTML;
        curView = "SEARCH";
        renderFlexCard();
        __out.searchDisplay = __ids.flexCard.style.display;
        curView = "FILTER";
        isFullLoaded = false;
        ROWS = __rows.slice(0, 5);
        renderFlexCard();
        __out.loadingDisplay = __ids.flexCard.style.display;
        __out.loadingHtml = __ids.flexCard.innerHTML;
        isFullLoaded = true;
        ROWS = __rows;
        renderFlexCard();
        __out.loadedDisplay = __ids.flexCard.style.display;
        __out.loadedHtml = __ids.flexCard.innerHTML;
        __out.loadedTierAttr = __ids.flexCard.getAttribute("data-tier");
        ''' + extra
        return _run_js(body)

    def test_default_card_shows_report_without_amounts_or_complex_name(self):
        res = self._render()
        html = res["defaultHtml"]
        self.assertEqual(res["defaultDisplay"], "block")
        self.assertEqual(res["defaultGradeAttr"], "B")
        self.assertEqual(res["defaultTierAttr"], "B")
        # 칭호·근거·지표·게이지·긍정 타이틀·지역·주소가 들어간다
        for needle in [
            '<span class="fc-brand">NAEJIPCUT · MY TIER REPORT</span>',
            '<span class="fc-grade fc-seal" aria-label="등급 B"><span class="fc-seal-tier">TIER</span><span class="fc-seal-letter">B</span></span>',
            '<div class="fc-title">탄탄한 선택권</div>',
            REASON,
            '상위 <span class="fc-em">30%</span> 가격대까지 도달',
            # 전국 가격 스펙트럼 게이지 위 내 도달 위치 마커(TOP N%)
            'class="fc-gauge" role="img" aria-label="전국 가격 분포에서 내 도달 위치 상위 30%"',
            '<span class="fc-gauge-top">TOP <b>30%</b></span>',
            '<span class="fc-gauge-fill" style="width:30.0%"></span>',
            '<span class="fc-gauge-pin" style="left:30.0%"></span>',
            '<span>최상위 0%</span><span>하위 100%</span>',
            '전국 10단지 중 <span class="fc-em">70%</span> 선택 가능',
            '<span class="fc-pill">경기·인천 단지 중 70% 선택 가능</span>',
            '<span class="fc-pill">월급으로 버티는 집</span>',
            '<span class="fc-pill">전세가율 62% · 하방 지지</span>',
            '<div class="fc-loc">경기 부천시</div>',
            FOOTER,
            'aria-checked="false"',
            '>금액 보여주기</button>',
            'class="fc-switch"',
        ]:
            self.assertIn(needle, html)
        # 기본 노출 금지: 금액·구체 단지명
        for forbidden in ["테스트플렉스아파트", "3억", "8억 9,000만", "2억 9,000만", "월 132만", "연봉 1억", "fc-amounts", "flexAmounts", "보유 현금"]:
            self.assertNotIn(forbidden, html)
        self.assertEqual(res["report"]["nationalPct"], 70)
        self.assertEqual(res["report"]["regionPct"], 70)
        self.assertEqual(res["report"]["topPct"], 30)

    def test_toggle_shows_amounts_then_hides_them_again(self):
        res = self._render()
        on = res["onHtml"]
        self.assertIn('aria-checked="true"', on)
        self.assertIn('>금액 숨기기</button>', on)
        self.assertIn('id="flexAmounts"', on)
        for needle in [
            "보유 현금", "3억 원",
            "연소득", "연봉 1억",
            "도달 최고가", "8억 9,000만",
            "실부담", "2억 9,000만",
            "월 원리금", "월 132만 원",
            "선택 가능 단지", "7곳",
        ]:
            self.assertIn(needle, on)
        # 금액을 켜도 구체적 단지명은 끝까지 노출하지 않는다
        self.assertNotIn("테스트플렉스아파트", on)
        # 다시 끄면 금액이 사라진다
        off = res["offAgainHtml"]
        self.assertIn('aria-checked="false"', off)
        self.assertNotIn("fc-amounts", off)
        self.assertNotIn("3억 원", off)
        self.assertNotIn("월 132만", off)

    def test_card_hides_in_search_tab_and_shows_loading_skeleton_then_grade_card(self):
        res = self._render()
        self.assertEqual(res["searchDisplay"], "none")
        # 로딩 전에도 빈 자리가 아니라 다크 글래스 로딩 카드(스켈레톤)를 보여 준다
        self.assertEqual(res["loadingDisplay"], "block")
        self.assertIn("fc-skel", res["loadingHtml"])
        self.assertIn("전국 35,000여 단지 기준으로 내 등급을 계산하고 있어요", res["loadingHtml"])
        self.assertIn("fc-skel-gauge", res["loadingHtml"])
        self.assertNotIn("fc-seal-letter", res["loadingHtml"])
        # 데이터 로딩이 끝나면 즉시 실제 등급 카드로 바뀐다
        self.assertEqual(res["loadedDisplay"], "block")
        self.assertEqual(res["loadedTierAttr"], "B")
        self.assertIn('<span class="fc-seal-letter">B</span>', res["loadedHtml"])
        self.assertNotIn("fc-skel", res["loadedHtml"])

    def test_tier_attribute_follows_grade_and_gauge_pin_clamps(self):
        # 1) D등급: 전국 20곳 중 1곳만 선택 가능(하위 95% 지점)
        rows = [mk_row("LOW", "LOCAL", "중구", 20000, req=10000, jr=60)]
        for i in range(19):
            rows.append(mk_row("HI%02d" % i, "LOCAL", "중구", 100000 + i * 1000, req=90000, jr=60))
        body = "var __rows = " + json.dumps(rows, ensure_ascii=False) + ";\n" + r'''
        __resetFx(__rows, {});
        curMode = "LIVE"; curRegion = "ALL"; curCash = 10000; curIncome = 0; curHouses = 1; curHh300 = true; curView = "FILTER";
        renderFlexCard();
        __out.tier = __ids.flexCard.getAttribute("data-tier");
        __out.gradeAttr = __ids.flexCard.getAttribute("data-flex-grade");
        __out.html = __ids.flexCard.innerHTML;
        '''
        res = _run_js(body)
        self.assertEqual(res["tier"], "D")
        self.assertEqual(res["gradeAttr"], "D")
        self.assertIn('<span class="fc-seal-letter">D</span>', res["html"])
        self.assertIn('<span class="fc-gauge-top">TOP <b>95%</b></span>', res["html"])
        self.assertIn('style="left:95.0%"', res["html"])
        self.assertIn('style="width:95.0%"', res["html"])

        # 2) S등급 0% 지점: 마커가 트랙 밖으로 나가지 않게 4%로 고정, 채움은 최소 1.5%
        rows_s = [mk_row("TOP1", "SEOUL", "구로구", 20000, req=10000, jr=60)]
        body_s = "var __rows = " + json.dumps(rows_s, ensure_ascii=False) + ";\n" + r'''
        __resetFx(__rows, {});
        curMode = "LIVE"; curRegion = "ALL"; curCash = 20000; curIncome = 0; curHouses = 1; curHh300 = true; curView = "FILTER";
        renderFlexCard();
        __out.tier = __ids.flexCard.getAttribute("data-tier");
        __out.html = __ids.flexCard.innerHTML;
        '''
        res_s = _run_js(body_s)
        self.assertEqual(res_s["tier"], "S")
        self.assertIn('<span class="fc-seal-letter">S</span>', res_s["html"])
        self.assertIn('<span class="fc-gauge-top">TOP <b>1% 이내</b></span>', res_s["html"])
        self.assertIn('style="left:4.0%"', res_s["html"])
        self.assertIn('style="width:1.5%"', res_s["html"])


if __name__ == "__main__":
    unittest.main()
