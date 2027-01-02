# -*- coding: utf-8 -*-
"""[내집 순위] 전용 화면 · 내집 순위 카드 발급기 검증.

실행: python3 -m unittest tests.test_my_home_rank_card -v  (저장소 루트에서)

- 정적: dist/index.html · dist/app.js · functions/api/event.js · docs/analytics-events.md
  * 홈 메인: 기존 '내 조건' CTA와 구분되는 프리미엄 블랙·골드 미니 티켓 카드 1칸(#v2aRankEntry) — 도크 위, 문구 '우리 집, 상위 몇 %?' · '연봉·현금 입력 없이 3초 · 무료' · 골드 `내집` 배지 · 원형 화살표
  * 단지 상세 시트: 하단 버튼 근처 골드 `내집 순위 카드`(#shRankBtn) 1개 — 기존 '리서치 카드 저장'(downloadCardImage)과 다른 버튼·다른 함수, 시트 상단 중복 없음
  * [내집 순위] 전용 화면 #v2aViewRank(body[data-v2a-view="rank"]) — 다크+샴페인 골드 전용 뷰, 기존 내 조건 필터·요약 바 없음
  * 이벤트 rank_view · rank_card_save · rank_share_link — /api/event 허용 목록 + 문서(이벤트 31개)
- 계산(실데이터 dist/data.js): 더샵남천프레스티지(46846) → 전용 평당가(타입 평균) 4,799만 원(유효 타입 9개) · 전국 2,703위/7.7% · 부산 16위/0.4% · 수영구 3위/0.9% · 남천자이 대비 83% · 최근 84㎡ 실거래 12억 8,500만(2026.11.27)
- 순위 기준: 단지별 전용 평당가(타입 평균) = types(r[28]) 중 전용㎡>0·매매시세>0인 유효 타입들의 (매매시세/전용㎡×3.3058) 평균 — 전국·시·도·시군구 모두 이 값 높은 순(동점은 앞 순위)
- 런타임(Playwright, 실제 브라우저·로컬 dist 서빙):
  * ?rank=46846 직행 — body[data-v2a-view="rank"] · Canvas 1080×1350 카드 · v2aRankCompute 값이 계산값과 정확히 일치 · 기존 리서치 카드/내 조건 요약 바 미노출
  * 이미지 저장 → 실제 1080×1350 PNG 다운로드 + rank_card_save · 링크 공유 → rank_share_link(copy/native)
  * 홈 '우리 집, 상위 몇 %?' 카드 클릭 → 랜딩 → 자동완성(최대 8) → 선택 → 카드 · 도크까지 첫 화면(360×800·390×844) · 360/390/412 가로 넘침 0
  * 시트 '내집 순위 카드' → 시트 닫힘 + 순위 화면(from=sheet) · ← 홈 → 홈 복귀 + ?rank 제거 · 티켓 바 → 기존 내 조건 화면(input)
"""
import base64
import functools
import http.server
import io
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
    import esprima  # type: ignore
except Exception:  # pragma: no cover
    esprima = None

try:
    from PIL import Image  # type: ignore
except Exception:  # pragma: no cover
    Image = None

try:
    from playwright.sync_api import sync_playwright  # type: ignore
except Exception:  # pragma: no cover
    sync_playwright = None

DIST = os.path.join(REPO_ROOT, "dist")
EVENT_JS = os.path.join(REPO_ROOT, "functions", "api", "event.js")
DOC = os.path.join(REPO_ROOT, "docs", "analytics-events.md")
BUILD_SRC = os.path.join(REPO_ROOT, "build_site.py")
TARGET_CID = "46846"


def _load_full_rows():
    with open(os.path.join(DIST, "data.js"), encoding="utf-8") as f:
        s = f.read()
    rows = json.loads(s[len("window.FULL_ROWS="):s.rfind(";if(window.onFullRowsLoaded)")])
    return rows


def _rank_in(universe, value, key=lambda r: r[6]):
    n = len(universe)
    higher = sum(1 for r in universe if key(r) > value + 1e-6)
    rank = higher + 1
    return rank, n


def _unit_py(row):
    """v2aRankUnitPyeong(r) 미러 — 유효 타입 전용 평당가 평균(만 원/전용평), 없으면 대표 평형 대체."""
    vals = []
    for t in (row[28] or []):
        try:
            a = float(t[0] or 0); v = float(t[2] or 0)
        except Exception:
            continue
        if a > 0 and v > 0:
            vals.append(v / a * 3.3058)
    if vals:
        avg = sum(vals) / len(vals)
        return (avg, len(vals)) if 0 < avg < 100000 else (0.0, 0)
    try:
        a = float(row[25] or 0); p = float(row[6] or 0)
    except Exception:
        return 0.0, 0
    if a > 0 and p > 0:
        v = p / a * 3.3058
        return (v, 0) if 0 < v < 100000 else (0.0, 0)
    return 0.0, 0


def _expected_for_target():
    """계산 로직과 같은 공식 — dist/data.js 실데이터 기준(순위는 전용 평당가 타입 평균 높은 순)."""
    rows = _load_full_rows()
    ucache = {r[0]: _unit_py(r) for r in rows}
    priced = [r for r in rows if ucache[r[0]][0] > 0]
    target = [r for r in rows if r[0] == TARGET_CID][0]
    assert target[4] == "더샵남천프레스티지" and target[1] == "BUSAN" and target[2] == "수영구"
    price = target[6]
    unit_py, type_count = ucache[TARGET_CID]
    key = lambda r: ucache[r[0]][0]
    nat = _rank_in(priced, unit_py, key)
    grp = _rank_in([r for r in priced if r[1] == "BUSAN"], unit_py, key)
    gu = _rank_in([r for r in priced if r[1] == "BUSAN" and r[2] == "수영구"], unit_py, key)
    area = float(target[25])
    # 같은 평형대(전용 ±5㎡) · 분양권('(분)') 제외 구 대장
    best = (0, "", 0)
    for r in priced:
        if r[1] != "BUSAN" or r[2] != "수영구" or str(r[0]) == TARGET_CID:
            continue
        if "(분" in str(r[4] or ""):
            continue
        for t in (r[28] or []):
            try:
                a = float(t[0]); v = float(t[2] or 0)
            except Exception:
                continue
            if area - 5 <= a <= area + 5 and v > best[0]:
                best = (v, str(r[4]), a)
    # 최근 같은 평형대 실거래
    latest = None
    for t in (target[28] or []):
        try:
            a = float(t[0]); dt = str(t[4] or ""); amt = float(t[5] or 0)
        except Exception:
            continue
        if not (area - 5 <= a <= area + 5) or not dt or amt <= 0:
            continue
        if latest is None or dt > latest[0]:
            latest = (dt, int(amt), a)
    return {
        "price": price, "area": area, "unit_py": int(round(unit_py)), "type_count": type_count,
        "nat": nat, "grp": grp, "gu": gu,
        "leader": {"name": best[1], "sale": int(best[0]), "ratio": round(price / best[0] * 100)},
        "deal": {"date": latest[0], "amt": latest[1]},
        "j_ratio": target[8],
    }


class RankStaticTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(DIST, "index.html"), encoding="utf-8") as f:
            cls.html = f.read()
        with open(os.path.join(DIST, "app.js"), encoding="utf-8") as f:
            cls.app = f.read()
        with open(EVENT_JS, encoding="utf-8") as f:
            cls.event_js = f.read()
        with open(DOC, encoding="utf-8") as f:
            cls.doc = f.read()
        with open(BUILD_SRC, encoding="utf-8-sig") as f:
            cls.src = f.read()
        cls.home = cls.html[cls.html.index('id="v2aHome"'):cls.html.index('id="v2aSub"')]
        cls.sub = cls.html[cls.html.index('id="v2aSub"'):cls.html.index('<!-- ── 선택형 로그인 바텀시트')]
        cls.sheet = cls.html[cls.html.index('id="sheetBackdrop"'):cls.html.index('id="compareBackdrop"')]
        s = cls.app.index("/* ── [내집 순위] 전용 화면(rank)")
        e = cls.app.index('APP_JS_CODE = APP_JS_CODE.replace("/* __V2A_HOME_JS__ */"', s) if 'APP_JS_CODE = APP_JS_CODE.replace("/* __V2A_HOME_JS__ */"' in cls.app[s:] else len(cls.app)
        cls.rjs = cls.app[s:e]

    def test_app_js_matches_dist_and_syntax(self):
        self.assertEqual(self.app, bs.APP_JS_CODE)
        if esprima is not None:
            esprima.parseScript(self.app)

    def test_home_has_distinct_gold_rank_entry_card(self):
        home = self.home
        self.assertEqual(home.count('id="v2aRankEntry"'), 1)
        self.assertIn("class=\"v2a-rank-entry\" id=\"v2aRankEntry\" onclick=\"v2aOpenRank('home')\"", home)
        self.assertIn('<span class="v2a-rank-badge" aria-hidden="true">내집</span>', home)
        self.assertIn("<b>우리 집, 상위 몇 %?</b><small>연봉·현금 입력 없이 3초 · 무료</small>", home)
        # 기존 '내 조건' CTA(테라코타 .v2a-cta)와 다른 카드 — 히어로 밖, 도크 바로 위 1칸
        self.assertLess(home.index('class="v2a-hero v2a-hero-return"'), home.index('id="v2aRankEntry"'))
        self.assertLess(home.index('id="v2aRankEntry"'), home.index('<nav class="v2a-dock"'))
        entry = home[home.index('id="v2aRankEntry"'):home.index('<nav class="v2a-dock"')]
        self.assertNotIn("v2a-cta", entry)
        # 시각 구분: 프리미엄 블랙·골드 미니 티켓 — 옵시디언 그라디언트 + 샴페인 골드 테두리 + 좌/중앙/우 3열 균형 그리드
        # 세로 숨통: margin-top:auto(히어로·도크와 남는 높이 3등분) · margin-bottom:12px(최소 간격) · 높이 68px(390×844에선 66px)
        # 2027-01-02: 히어로 ↔ 티켓 ↔ 도크 간격 8px 고정(margin-top:auto 제거)
        self.assertIn(".v2a-rank-entry { position: relative; overflow: hidden; flex: 0 0 auto; margin-bottom: 8px; display: grid; grid-template-columns: 46px minmax(0, 1fr) 46px; align-items: center; column-gap: 10px; width: 100%; height: 68px; padding: 0 12px; border-radius: 18px;", self.html)
        self.assertIn("border: 1px solid rgba(230, 198, 135, .55);", self.html)
        self.assertIn("linear-gradient(135deg, #141923 0%, #0B0F17 100%);", self.html)
        self.assertIn(".v2a-rank-badge { justify-self: center; display: inline-flex; align-items: center; justify-content: center; width: 44px; height: 40px; padding: 2px 0 0 1px; border-radius: 12px;", self.html)
        self.assertIn("background: linear-gradient(180deg, #FAEBC5 0%, #E7C68A 44%, #CFA765 100%); color: #14100A; font-size: 14px; font-weight: 900;", self.html)
        self.assertIn(".v2a-rank-copy { min-width: 0; display: flex; flex-direction: column; align-items: center; gap: 2px; text-align: center; }", self.html)
        self.assertIn(".v2a-rank-go { justify-self: center; width: 34px; height: 34px; border-radius: 50%;", self.html)

    def test_sheet_has_single_gold_rank_button_bottom_not_top(self):
        sheet = self.sheet
        self.assertEqual(sheet.count('id="shRankBtn"'), 1)
        self.assertIn('class="sheet-rank-btn" id="shRankBtn" onclick="v2aOpenRankFromSheet()"', sheet)
        btn = sheet[sheet.index('class="sheet-rank-btn"'):sheet.index('id="shRankBtn"') + 420]
        self.assertIn('<span class="sh-rank-badge" aria-hidden="true">내집</span><span>내집 순위 카드</span><span class="sh-rank-sub">전국·구 상위 %</span>', btn)
        # 기존 '리서치 카드 저장'(downloadCardImage)과 다른 버튼·다른 함수
        self.assertNotIn("downloadCardImage", btn)
        self.assertEqual(sheet.count("downloadCardImage()"), 1)
        # 하단 버튼 근처(07. 임장 준비팩 아래 · 관심 단지 저장/리서치 카드 저장 바로 위) — 시트 상단에는 없다
        self.assertLess(sheet.index('id="shImjangBox"'), sheet.index('id="shRankBtn"'))
        self.assertLess(sheet.index('id="shRankBtn"'), sheet.index('id="shSaveBtn"'))
        self.assertNotIn("shRankBtn", sheet[:sheet.index("01. 실부담금 내역")])
        self.assertIn(".sheet-rank-btn { display: flex; align-items: center; justify-content: center; gap: 7px; width: 100%; height: 48px;", self.html)
        self.assertIn("border: 1px solid rgba(230,198,135,0.62);", self.html)

    def test_rank_view_is_separate_dark_gold_view(self):
        sub = self.sub
        self.assertEqual(sub.count('id="v2aViewRank"'), 1)
        self.assertIn('aria-label="내집 순위"', sub)
        self.assertIn('<span class="rnk-badge">내집</span>', sub)
        self.assertIn('id="rnkBackBtn"', sub)
        self.assertIn('id="rnkSearchInput"', sub)
        self.assertIn('id="rnkSearchDrop"', sub)
        self.assertIn('id="rnkChips"', sub)
        self.assertIn('id="rnkBody"', sub)
        # 상태 머신: rank 뷰만 보이게 + 다크 배경 + 공통 서브바 숨김
        for needle in [
            'body.v2a-on[data-v2a-view="rank"] #v2aSub { display: block; }',
            'body.v2a-on[data-v2a-view="rank"] #v2aHome { display: none !important; }',
            'body[data-v2a-view="rank"] #v2aViewRank { display: block; }',
            'body[data-v2a-view="rank"] #v2aSub { background: #0B0F17; color: #F4EFE4; }',
            'body[data-v2a-view="rank"] #v2aSubBar { display: none; }',
            '#v2aViewRank.v2a-view { padding: 0; }',
        ]:
            self.assertIn(needle, self.html)
        # 순위 화면에는 기존 내 조건 필터·요약 바를 넣지 않는다
        view = sub[sub.index('id="v2aViewRank"'):]
        for forbid in ["filterSummaryBar", "filterPanel", "flexCard", "flexShareBar", "downloadCardImage", "v2a-cta"]:
            self.assertNotIn(forbid, view)
        # 새 CSS 클래스는 rnk- 접두사 — 기존 스타일과 충돌 없음
        css = self.html[self.html.index("/* ══ [내집 순위] 전용 화면(rank)"):]
        css = css[:css.index("</style>")]
        old = self.html.replace(css, "")
        new_cls = set(re.findall(r"\.(rnk-[a-z0-9-]+)", css))
        old_cls = set(re.findall(r"\.(rnk-[a-z0-9-]+)", old))
        self.assertTrue(new_cls)
        self.assertEqual(sorted(new_cls & old_cls), [])

    def test_js_contract_and_events(self):
        js = self.app
        for needle in [
            "function v2aRankCompute(cid)",
            "function v2aRankUnitPyeong(r)",
            "function v2aRankTypeCount(r)",
            "var unitPy = v2aRankUnitPyeong(d);",
            "var p = v2aRankUnitPyeong(r); if (!(p > 0)) continue;",
            "function v2aRankSuggest(q)",
            "function v2aRankDrawCanvas(cv, R)",
            "function v2aRenderRank()",
            "function v2aRankSearch(val)",
            "function v2aRankPick(cid)",
            "function v2aRankSaveImage()",
            "function v2aRankShareLink()",
            "function v2aOpenRank(from)",
            "function v2aRankOpenCid(cid, from)",
            "function v2aOpenRankFromSheet()",
            "function v2aRankBootFromUrl()",
            'v2aRankTrack("rank_view"',
            'v2aRankTrack("rank_card_save"',
            'v2aRankTrack("rank_share_link"',
            'rank: "내집 순위"',
            'if (view === "rank") v2aRankUrlSync(V2A_RANK_CID);',
            'else if (prev === "rank") v2aRankUrlSync(null);',
            'else if (view === "rank") v2aRenderRank();',
            "try { v2aRankBootFromUrl(); } catch (eRank) {}",
            'u.searchParams.set("rank", String(cid))',
            'u.searchParams.delete("rank")',
            "V2A_RANK_EXAMPLES = [\"더샵남천프레스티지\", \"래미안대치팰리스\", \"반포자이\", \"헬리오시티\"]",
            "return out.slice(0, 8);",
        ]:
            self.assertIn(needle, js, needle)
        # 이미지 저장은 리서치 카드(downloadCardImage)를 재사용하지 않는 별도 캔버스
        save = js[js.index("function v2aRankSaveImage()"):js.index("function v2aRankShareText(")]
        self.assertIn('v2aRankDrawCanvas(cv, R)', save)
        self.assertIn('toDataURL("image/png")', save)
        self.assertNotIn("downloadCardImage", save)
        # 새 코드에 마크다운 별표·이모지 없음
        self.assertNotIn("**", self.rjs)
        self.assertIsNone(re.search(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]", self.rjs))

    def test_ex_pre_toggle_ui_and_contract(self):
        sub = self.sub
        view = sub[sub.index('id="v2aViewRank"'):]
        # 토글 1개 — 검색창 아래 · 예시 칩 위, 기본 OFF(aria-checked=false)
        self.assertEqual(sub.count('id="rnkExPreToggle"'), 1)
        self.assertIn('class="rnk-toggle" id="rnkExPreToggle" role="switch" aria-checked="false" onclick="v2aRankToggleExPre()"', view)
        self.assertIn('<span class="rnk-tg-tx">분양권 제외</span>', view)
        self.assertLess(view.index('id="rnkSearchDrop"'), view.index('id="rnkExPreToggle"'))
        self.assertLess(view.index('id="rnkExPreToggle"'), view.index('id="rnkChips"'))
        # 다크·샴페인 골드 토글 스타일 — 켜면 골드 그라디언트(기존 .rnk-chip.on과 같은 톤)
        for needle in [
            ".rnk-toggle { flex: 0 0 auto; display: inline-flex; align-items: center; gap: 7px; height: 32px;",
            ".rnk-toggle.on { border-color: transparent; background: linear-gradient(180deg, #FAEBC5 0%, #E7C68A 44%, #CFA765 100%); color: #14100A;",
            ".rnk-toggle.on .rnk-tg-sw i { transform: translateX(10px); background: #FAEBC5; }",
            ".rnk-prenote { margin-bottom: 10px;",
        ]:
            self.assertIn(needle, self.html, needle)
        # JS 계약 — 판별 헬퍼·기본값·ex_pre URL·캔버스 문구
        js = self.app
        for needle in [
            "var V2A_RANK_EX_PRE = false;",
            "function v2aRankIsPresale(r)",
            "var exPre = exPreWant && !isPre;",
            "if (exPre && v2aRankIsPresale(r)) { excNat++; continue; }",
            "function v2aRankToggleExPre()",
            "u.searchParams.set(\"ex_pre\", \"1\")",
            "u.searchParams.delete(\"ex_pre\")",
            "(V2A_RANK_EX_PRE ? \"&ex_pre=1\" : \"\")",
            "분양권 제외 기준",
            "분양권 제외",
            "선택한 단지는 분양권이에요",
            "분양권 ' + R.excluded.toLocaleString() + '개 제외",
        ]:
            self.assertIn(needle, js, needle)
        # 기본 OFF에서는 캡션·푸터에 '분양권 제외' 접미가 붙지 않는다(기존 카드와 동일)
        self.assertIn('(R.exPre ? " · 분양권 제외 기준" : "")', js)
        self.assertIn('(R.exPre ? " · 분양권 제외" : "")', js)

    def test_event_allowlist_and_docs(self):
        m = re.search(r"const EVENTS = new Set\(\[(.*?)\]\);", self.event_js, re.S)
        self.assertTrue(m)
        events = re.findall(r'"([a-z0-9_]+)"', m.group(1))
        for ev in ("rank_view", "rank_card_save", "rank_share_link"):
            self.assertIn(ev, events)
            self.assertIn("`%s`" % ev, self.doc)
        self.assertEqual(len(events), len(set(events)))
        self.assertIn("이벤트 31개", self.doc)
        self.assertIn("`home`", self.doc)
        self.assertIn("`sheet`", self.doc)
        self.assertIn("`share`", self.doc)


class RankComputeDataTest(unittest.TestCase):
    """실데이터(dist/data.js) 기준 — 더샵남천프레스티지(46846) 순위가 시안 수치와 정확히 일치."""

    @classmethod
    def setUpClass(cls):
        cls.exp = _expected_for_target()

    def test_pct_text_rule_matches(self):
        # JS v2aRankPctText와 같은 반올림(소수 1자리, 1% 미만은 소수 1자리 유지)
        def pct(rank, n):
            v = round(rank / n * 1000) / 10
            if v >= 100:
                return "100%"
            if v < 1:
                return "%.1f%%" % v
            return ("%d%%" % round(v)) if round(v) == v else ("%.1f%%" % v)
        self.assertEqual(pct(*self.exp["nat"]), "7.7%")
        self.assertEqual(pct(*self.exp["grp"]), "0.4%")
        self.assertEqual(pct(*self.exp["gu"]), "0.9%")

    def test_target_rank_numbers_exact(self):
        e = self.exp
        self.assertEqual(e["unit_py"], 4799)
        self.assertEqual(e["type_count"], 9)
        self.assertEqual((e["nat"][0], e["nat"][1]), (2703, 34998))
        self.assertEqual((e["grp"][0], e["grp"][1]), (16, 4003))
        self.assertEqual((e["gu"][0], e["gu"][1]), (3, 348))
        self.assertEqual(e["leader"]["name"], "남천자이")
        self.assertEqual(e["leader"]["sale"], 155000)
        self.assertEqual(e["leader"]["ratio"], 83)
        self.assertEqual(e["deal"]["date"], "2026.11.27")
        self.assertEqual(e["deal"]["amt"], 128500)
        self.assertEqual(e["j_ratio"], 46.5)


def _is_presale(row):
    """v2aRankIsPresale(r) 미러 — 단지명 끝이 '(분)'인 행만 분양권."""
    nm = row[4] if isinstance(row, (list, tuple)) else row
    return re.search(r"\(분(?:양권?)?\)\s*$", str(nm or "")) is not None


def _expected_ex_pre():
    """[분양권 제외] 토글 OFF/ON 계산 미러 — dist/data.js 실데이터 기준."""
    rows = _load_full_rows()
    ucache = {r[0]: _unit_py(r) for r in rows}
    priced = [r for r in rows if ucache[r[0]][0] > 0]
    kept = [r for r in priced if not _is_presale(r)]

    def ranks(pool, cid):
        d = [r for r in rows if r[0] == cid][0]
        v = ucache[cid][0]
        key = lambda r: ucache[r[0]][0]
        return {
            "nat": _rank_in(pool, v, key),
            "grp": _rank_in([r for r in pool if r[1] == d[1]], v, key),
            "gu": _rank_in([r for r in pool if r[1] == d[1] and r[2] == d[2]], v, key),
        }

    return {
        "priced_total": len(priced),
        "presale_count": len(priced) - len(kept),
        "kept_total": len(kept),
        "45796": {"off": ranks(priced, "45796"), "on": ranks(kept, "45796"), "unit_py": int(round(ucache["45796"][0]))},
        "haeundae": {
            "cid": "RT_해운대구_해운대역푸르지오더원",
            "off": ranks(priced, "RT_해운대구_해운대역푸르지오더원"),
            "on": ranks(kept, "RT_해운대구_해운대역푸르지오더원"),
            "unit_py": int(round(ucache["RT_해운대구_해운대역푸르지오더원"][0])),
        },
    }


class RankExPreDataTest(unittest.TestCase):
    """[분양권 제외] 토글 — 실데이터 OFF/ON 순위·분모·제외 수 실측."""

    @classmethod
    def setUpClass(cls):
        cls.exp = _expected_ex_pre()

    def test_presale_universe_counts(self):
        e = self.exp
        self.assertEqual(e["priced_total"], 34998)
        self.assertEqual(e["presale_count"], 53, "전국 분양권('(분)') 단지 수")
        self.assertEqual(e["kept_total"], 34945)

    def test_busan_donggu_dusan_weave_off_on(self):
        e = self.exp["45796"]
        self.assertEqual(e["unit_py"], 2839)
        # OFF(전체): 동구 2위 / 123개 (상위 1.6%)
        self.assertEqual(e["off"]["gu"], (2, 123))
        self.assertEqual(e["off"]["grp"], (167, 4003))
        self.assertEqual(e["off"]["nat"], (7118, 34998))
        # ON(분양권 제외): 1위로 올라서고 분모 123 → 121
        self.assertEqual(e["on"]["gu"], (1, 121))
        self.assertEqual(e["on"]["grp"], (154, 3972))
        self.assertEqual(e["on"]["nat"], (7083, 34945))

    def test_haeundae_station_prugio_off_on(self):
        e = self.exp["haeundae"]
        # OFF(전체): 해운대구 33위 / 429개 (상위 7.6%)
        self.assertEqual(e["off"]["gu"], (33, 429))
        self.assertEqual(e["off"]["grp"], (77, 4003))
        self.assertEqual(e["off"]["nat"], (4963, 34998))
        # ON(분양권 제외): 31위 / 427개
        self.assertEqual(e["on"]["gu"], (31, 427))
        self.assertEqual(e["on"]["grp"], (70, 3972))
        self.assertEqual(e["on"]["nat"], (4939, 34945))

    def test_presale_matcher_ignores_plain_분_names(self):
        for nm in ("분당두산위브", "아이파크분당", "분수대아파트", "분평주공(7단지)", "분양권아파트"):
            self.assertFalse(_is_presale(nm), nm)
        for nm in ("블랑 써밋 74(분)", "성동자이리버뷰(분)", "더샵 당리센트리체(분)"):
            self.assertTrue(_is_presale(nm), nm)


class _DistHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        if self.path.startswith("/api/"):
            body = b'{"ok":false}'
            self.send_response(404)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        return super().do_GET()

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n:
            self.rfile.read(n)
        self.send_response(202)
        self.end_headers()


class _ThreadingServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    allow_reuse_address = True
    daemon_threads = True


@unittest.skipIf(sync_playwright is None, "playwright 없음")
class RankDomTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.exp = _expected_for_target()
        cls.httpd = _ThreadingServer(("127.0.0.1", 0), functools.partial(_DistHandler, directory=DIST))
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()
        cls.base = "http://127.0.0.1:%d" % cls.port
        cls.pw = sync_playwright().start()
        try:
            cls.browser = cls.pw.chromium.launch(args=["--no-sandbox"])
        except Exception as e:  # 브라우저 미설치 환경
            cls.pw.stop()
            cls.httpd.shutdown()
            cls.httpd.server_close()
            raise unittest.SkipTest("chromium 실행 불가: %s" % e)

    @classmethod
    def tearDownClass(cls):
        try:
            cls.browser.close()
        finally:
            cls.pw.stop()
            cls.httpd.shutdown()
            cls.httpd.server_close()

    def _open(self, path="/", width=390, height=844, downloads=False):
        ctx = self.browser.new_context(viewport={"width": width, "height": height}, device_scale_factor=2,
                                       is_mobile=True, has_touch=True, locale="ko-KR", service_workers="block",
                                       accept_downloads=downloads)
        page = ctx.new_page()
        events = []

        def on_event(route):
            try:
                events.append(json.loads(route.request.post_data))
            except Exception:
                events.append({"event": "?"})
            route.fulfill(status=202, content_type="application/json", body='{"stored":true}')

        page.route("**/api/event", on_event)
        errs = []
        page.on("pageerror", lambda e: errs.append(str(e)))
        page.goto(self.base + path, wait_until="domcontentloaded", timeout=60000)
        page.wait_for_function("window.isFullLoaded === true", timeout=60000)
        page.wait_for_timeout(500)
        return ctx, page, events, errs

    def test_share_url_opens_rank_card_with_exact_numbers(self):
        ctx, page, events, errs = self._open("/?rank=" + TARGET_CID)
        try:
            st = page.evaluate("""() => {
              const q = s => document.querySelector(s);
              const vis = el => { if (!el) return false; const cs = getComputedStyle(el); const b = el.getBoundingClientRect(); return cs.display !== 'none' && cs.visibility !== 'hidden' && b.width > 0 && b.height > 0; };
              const c = q('#rnkCanvas');
              return {
                view: document.body.getAttribute('data-v2a-view'),
                on: document.body.classList.contains('v2a-on'),
                rankVisible: vis(q('#v2aViewRank')),
                homeVisible: vis(q('#v2aHome')),
                subBarVisible: vis(q('#v2aSubBar')),
                filterSummaryVisible: vis(q('#filterSummaryBar')),
                listVisible: vis(q('#listSection')),
                flexVisible: vis(q('#flexCard')),
                canvas: c ? [c.width, c.height] : null,
                canvasBox: c ? [Math.round(c.getBoundingClientRect().width), Math.round(c.getBoundingClientRect().height)] : null,
                aria: c ? c.getAttribute('aria-label') : null,
                from: window.V2A_RANK_FROM,
                R: window.v2aRankCompute('46846'),
                url: location.search,
                saveBtn: !!q('#rnkSaveBtn'), shareBtn: !!q('#rnkShareBtn'), ticket: !!q('#rnkTicketBtn'),
                hasLegacyResearchCardBtn: !!q('#flexCard')
              };
            }""")
            self.assertEqual(st["view"], "rank")
            self.assertTrue(st["on"])
            self.assertTrue(st["rankVisible"])
            self.assertFalse(st["homeVisible"])
            self.assertFalse(st["subBarVisible"])
            self.assertFalse(st["filterSummaryVisible"])
            self.assertFalse(st["listVisible"])
            self.assertFalse(st["flexVisible"])
            self.assertEqual(st["canvas"], [1080, 1350])
            self.assertEqual(st["from"], "share")
            self.assertIn("내집 순위 리포트", st["aria"])
            self.assertTrue(st["saveBtn"] and st["shareBtn"] and st["ticket"])
            self.assertNotIn("filterSummaryBar", json.dumps(st))
            R = st["R"]
            e = self.exp
            self.assertEqual(R["name"], "더샵남천프레스티지")
            self.assertEqual(R["sgg"], "수영구")
            self.assertEqual(R["emd"], "남천동")
            self.assertEqual(R["city"], "부산")
            self.assertEqual(R["grpLabel"], "부산시")
            self.assertEqual([R["nat"]["rank"], R["nat"]["n"]], list(e["nat"]))
            self.assertEqual([R["grp"]["rank"], R["grp"]["n"]], list(e["grp"]))
            self.assertEqual([R["gu"]["rank"], R["gu"]["n"]], list(e["gu"]))
            self.assertEqual(R["unitPyRound"], e["unit_py"])
            self.assertEqual(R["typeCount"], e["type_count"])
            self.assertEqual(R["leader"]["name"], "남천자이")
            self.assertEqual(R["leader"]["sale"], 155000)
            self.assertEqual(R["leader"]["ratio"], 83)
            self.assertFalse(R["leader"]["self"])
            self.assertEqual(R["deal"]["date"], "2026.11.27")
            self.assertEqual(R["deal"]["amt"], 128500)
            self.assertEqual(R["jRatio"], 46.5)
            self.assertTrue(R["full"])
            rv = [x["props"] for x in events if x.get("event") == "rank_view"]
            self.assertEqual(len(rv), 1)
            self.assertEqual(rv[0]["from"], "share")
            self.assertEqual(rv[0]["region"], "busan")
            self.assertEqual(rv[0]["cid"], TARGET_CID)
            self.assertEqual(errs, [])
        finally:
            ctx.close()

    def test_card_canvas_is_painted_and_labeled(self):
        ctx, page, events, errs = self._open("/?rank=" + TARGET_CID)
        try:
            probe = page.evaluate("""() => {
              const c = document.getElementById('rnkCanvas');
              const x = c.getContext('2d');
              const pick = (px, py) => { const d = x.getImageData(px, py, 1, 1).data; return [d[0], d[1], d[2], d[3]]; };
              // 배경(어두움) · 골드 배지(밝은 금색) · 글자 영역이 실제로 칠해져 있다
              let bright = 0, gold = 0, dark = 0, total = 0;
              const img = x.getImageData(0, 0, 1080, 1350).data;
              for (let i = 0; i < img.length; i += 64) {
                const r = img[i], g = img[i+1], b = img[i+2]; total++;
                if (r < 40 && g < 45 && b < 55) dark++;
                if (r > 200 && g > 160 && b < 190) gold++;
                if (r > 230 && g > 225 && b > 210) bright++;
              }
              return { corner: pick(4, 4), darkRatio: dark / total, goldRatio: gold / total, brightRatio: bright / total };
            }""")
            c0 = probe["corner"][:3]
            self.assertLess(c0[0], 30)
            self.assertLess(c0[1], 35)
            self.assertLess(c0[2], 55)
            self.assertGreater(c0[2], c0[0], "배경은 푸른 기가 도는 흑청(#0B0F17 계열)")
            self.assertEqual(probe["corner"][3], 255)
            self.assertGreater(probe["darkRatio"], 0.5)
            self.assertGreater(probe["goldRatio"], 0.005, "골드 배지·숫자가 칠해져야")
            self.assertGreater(probe["brightRatio"], 0.005, "밝은 글자가 칠해져야")
            self.assertEqual(errs, [])
        finally:
            ctx.close()

    def test_save_image_downloads_1080x1350_png_and_tracks(self):
        if Image is None:
            self.skipTest("PIL 없음")
        ctx, page, events, errs = self._open("/?rank=" + TARGET_CID, downloads=True)
        try:
            with page.expect_download(timeout=15000) as dl:
                page.click("#rnkSaveBtn")
            d = dl.value
            self.assertTrue(d.suggested_filename.startswith("내집순위_"))
            self.assertTrue(d.suggested_filename.endswith(".png"))
            path = d.path()
            im = Image.open(path)
            self.assertEqual(im.size, (1080, 1350))
            self.assertEqual(im.format, "PNG")
            # 저장 PNG와 미리보기 캔버스가 같은 그림(단일 소스)
            data_url = page.evaluate("document.getElementById('rnkCanvas').toDataURL('image/png')")
            preview = Image.open(io.BytesIO(base64.b64decode(data_url.split(",", 1)[1]))).convert("RGB")
            self.assertEqual(preview.size, (1080, 1350))
            saved = im.convert("RGB")
            # 완전 동일 픽셀(같은 draw 함수) — 표본 200점 비교
            same = 0
            pts = [(10 + i * 37 % 1060, 10 + i * 91 % 1330) for i in range(200)]
            for x, y in pts:
                if preview.getpixel((x, y)) == saved.getpixel((x, y)):
                    same += 1
            self.assertGreaterEqual(same, 198)
            se = [x["props"] for x in events if x.get("event") == "rank_card_save"]
            self.assertEqual(len(se), 1)
            self.assertEqual(se[0]["from"], "share")
            self.assertEqual(se[0]["cid"], TARGET_CID)
            self.assertEqual(errs, [])
        finally:
            ctx.close()

    def test_share_link_copy_and_native_tracked(self):
        ctx, page, events, errs = self._open("/?rank=" + TARGET_CID)
        try:
            # 1) navigator.share 없음 → 링크 복사 폴백
            page.evaluate("Object.defineProperty(navigator, 'share', { value: undefined, configurable: true })")
            page.click("#rnkShareBtn")
            page.wait_for_timeout(400)
            ev = [x["props"] for x in events if x.get("event") == "rank_share_link"]
            self.assertEqual(len(ev), 1)
            self.assertEqual(ev[0]["mode"], "copy")
            self.assertEqual(ev[0]["from"], "share")
            # 2) navigator.share 있음 → 네이티브 공유
            page.evaluate("""() => { window.__shared = null; Object.defineProperty(navigator, 'share', { value: (o) => { window.__shared = o; return Promise.resolve(); }, configurable: true }); }""")
            page.click("#rnkShareBtn")
            page.wait_for_timeout(400)
            ev = [x["props"] for x in events if x.get("event") == "rank_share_link"]
            self.assertEqual(len(ev), 2)
            self.assertEqual(ev[1]["mode"], "native")
            shared = page.evaluate("window.__shared")
            self.assertIn("?rank=46846", shared["url"])
            self.assertIn("수영구 348개 단지 중 3위", shared["text"])  # PR #75 중복 단지 정리로 수영구 분모 351→348
            # 공유 문구에는 현금·연봉 금액이 없다
            self.assertNotIn("현금", shared["text"])
            self.assertNotIn("연봉", shared["text"])
            self.assertEqual(errs, [])
        finally:
            ctx.close()

    def test_home_entry_autocomplete_pick_and_back(self):
        ctx, page, events, errs = self._open("/", 390, 844)
        try:
            # 홈 첫 화면: 내집 순위 확인 카드가 보이고 도크까지 한 화면에
            home = page.evaluate("""() => {
              const e = document.getElementById('v2aRankEntry');
              const b = e.getBoundingClientRect();
              const d = document.querySelector('.v2a-dock').getBoundingClientRect();
              return { text: e.innerText.replace(/\\s+/g, ' ').trim(), top: b.top, bottom: b.bottom, h: b.height, left: b.left, rightGap: innerWidth - b.right, dockBottom: d.bottom, vh: innerHeight, overflow: e.scrollWidth > e.clientWidth + 1, docW: document.documentElement.scrollWidth, vw: innerWidth };
            }""")
            self.assertIn("우리 집, 상위 몇 %?", home["text"])
            self.assertIn("연봉·현금 입력 없이 3초 · 무료", home["text"])
            self.assertAlmostEqual(home["left"], home["rightGap"], delta=0.5, msg="카드 좌우 여백 대칭")
            self.assertLessEqual(home["dockBottom"], home["vh"] + 0.5, "홈 첫 화면에 도크까지 남아야")
            self.assertFalse(home["overflow"])
            self.assertEqual(home["docW"], home["vw"])
            page.click("#v2aRankEntry")
            page.wait_for_timeout(500)
            self.assertEqual(page.evaluate("document.body.getAttribute('data-v2a-view')"), "rank")
            self.assertEqual(page.evaluate("window.V2A_RANK_FROM"), "home")
            self.assertTrue(page.evaluate("!!document.getElementById('rnkEmpty')"))
            chips = page.evaluate("Array.from(document.querySelectorAll('#rnkChips .rnk-chip')).map(e => e.textContent)")
            self.assertEqual(chips, ["더샵남천프레스티지", "래미안대치팰리스", "반포자이", "헬리오시티"])
            # 자동완성 최대 8개
            page.fill("#rnkSearchInput", "남천")
            page.wait_for_timeout(400)
            sugg = page.evaluate("Array.from(document.querySelectorAll('#rnkSearchDrop .rnk-sitem .rnk-si-name')).map(e => e.textContent)")
            self.assertGreater(len(sugg), 0)
            self.assertLessEqual(len(sugg), 8)
            self.assertEqual(page.evaluate("window.V2A_RANK_SUGG.length"), len(sugg))
            page.click("#rnkSearchDrop .rnk-sitem")
            page.wait_for_timeout(700)
            cid = page.evaluate("window.V2A_RANK_CID")
            self.assertTrue(cid)
            self.assertIn("rank=" + cid, page.evaluate("decodeURIComponent(location.search)"))
            self.assertTrue(page.evaluate("!!document.getElementById('rnkCanvas')"))
            self.assertTrue(page.evaluate("document.getElementById('rnkCanvas').width === 1080 && document.getElementById('rnkCanvas').height === 1350"))
            rv = [x["props"] for x in events if x.get("event") == "rank_view"]
            self.assertEqual(len(rv), 1)
            self.assertEqual(rv[0]["from"], "home")
            # ← 홈 → 홈 복귀 + ?rank 제거
            page.click("#rnkBackBtn")
            page.wait_for_timeout(600)
            self.assertEqual(page.evaluate("document.body.getAttribute('data-v2a-view')"), "home")
            self.assertEqual(page.evaluate("location.search"), "")
            self.assertEqual(errs, [])
        finally:
            ctx.close()

    def test_sheet_rank_button_opens_rank_view_from_sheet(self):
        ctx, page, events, errs = self._open("/", 390, 844)
        try:
            page.evaluate("openSheet('46846')")
            page.wait_for_timeout(500)
            info = page.evaluate("""() => { const b = document.getElementById('shRankBtn'); const r = b.getBoundingClientRect(); return { text: b.innerText.replace(/\\s+/g, ' ').trim(), w: r.width, h: r.height, vis: getComputedStyle(b).display !== 'none' && r.width > 0, count: document.querySelectorAll('.sheet-rank-btn').length, research: !!document.querySelector('#sheetBackdrop button[onclick=\\"downloadCardImage()\\"]') }; }""")
            self.assertTrue(info["vis"])
            self.assertEqual(info["count"], 1)
            self.assertIn("내집 순위 카드", info["text"])
            self.assertTrue(info["research"], "기존 리서치 카드 저장 버튼은 그대로")
            page.click("#shRankBtn")
            page.wait_for_timeout(800)
            self.assertEqual(page.evaluate("document.body.getAttribute('data-v2a-view')"), "rank")
            self.assertEqual(page.evaluate("window.V2A_RANK_CID"), "46846")
            self.assertEqual(page.evaluate("window.V2A_RANK_FROM"), "sheet")
            self.assertIn("rank=46846", page.evaluate("location.search"))
            closed = page.evaluate("(() => { const el = document.getElementById('sheetBackdrop'); const cs = getComputedStyle(el); return cs.display === 'none' || !el.classList.contains('open'); })()")
            self.assertTrue(closed, "시트는 닫혀야")
            rv = [x["props"] for x in events if x.get("event") == "rank_view"]
            self.assertEqual(len(rv), 1)
            self.assertEqual(rv[0]["from"], "sheet")
            # 카드 티켓 바 → 기존 내 조건 화면(input)
            page.click("#rnkTicketBtn")
            page.wait_for_timeout(600)
            self.assertEqual(page.evaluate("document.body.getAttribute('data-v2a-view')"), "input")
            self.assertEqual(page.evaluate("location.search"), "")
            self.assertEqual(errs, [])
        finally:
            ctx.close()

    def test_ex_pre_toggle_recomputes_and_syncs_url(self):
        exp = _expected_ex_pre()["45796"]
        ctx, page, events, errs = self._open("/?rank=45796", 390, 844)
        try:
            st0 = page.evaluate("""() => {
              const tg = document.getElementById('rnkExPreToggle');
              const cv = document.getElementById('rnkCanvas');
              const r = tg.getBoundingClientRect();
              return {
                txt: tg.innerText.replace(/\\s+/g, ' ').trim(), aria: tg.getAttribute('aria-checked'), on: tg.classList.contains('on'),
                box: [Math.round(r.left), Math.round(r.top), Math.round(r.width), Math.round(r.height)],
                search: decodeURIComponent(location.search), R: window.v2aRankCompute('45796'),
                note: (document.querySelector('.rnk-note') || {}).textContent, ariaLabel: cv.getAttribute('aria-label'),
                png: cv.toDataURL('image/png'), preNote: !!document.getElementById('rnkPreNote')
              };
            }""")
            # 기본값 OFF — 토글은 보이고, 예전처럼 전체 포함 순위 그대로
            self.assertGreater(st0["box"][2], 80)
            self.assertGreater(st0["box"][3], 28)
            self.assertIn("분양권 제외", st0["txt"])
            self.assertEqual(st0["aria"], "false")
            self.assertFalse(st0["on"])
            self.assertEqual(st0["search"], "?rank=45796")
            self.assertEqual(st0["R"]["gu"], {"rank": exp["off"]["gu"][0], "n": exp["off"]["gu"][1]})
            self.assertEqual((st0["R"]["gu"]["rank"], st0["R"]["gu"]["n"]), (2, 123))
            self.assertFalse(st0["R"]["exPre"])
            self.assertEqual(st0["note"], "전국 아파트 34,998개 단지 · 타입 평균 전용 평당가 기준 · 상위 %는 해당 지역 단지 수 대비 순위 비율")
            self.assertFalse(st0["preNote"])

            # 토글 ON — 즉시 재계산: 동구 1위 / 121개, URL 에 ex_pre=1
            page.click("#rnkExPreToggle")
            page.wait_for_timeout(350)
            st1 = page.evaluate("""() => {
              const tg = document.getElementById('rnkExPreToggle');
              const cv = document.getElementById('rnkCanvas');
              return {
                aria: tg.getAttribute('aria-checked'), on: tg.classList.contains('on'),
                search: decodeURIComponent(location.search), R: window.v2aRankCompute('45796'),
                note: (document.querySelector('.rnk-note') || {}).textContent, ariaLabel: cv.getAttribute('aria-label'),
                png: cv.toDataURL('image/png'), shareUrl: window.v2aRankShareUrl('45796')
              };
            }""")
            self.assertEqual(st1["aria"], "true")
            self.assertTrue(st1["on"])
            self.assertEqual(st1["search"], "?rank=45796&ex_pre=1")
            R1 = st1["R"]
            self.assertTrue(R1["exPre"])
            self.assertEqual(R1["excluded"], 53)
            self.assertEqual((R1["gu"]["rank"], R1["gu"]["n"]), (1, 121))
            self.assertEqual((R1["grp"]["rank"], R1["grp"]["n"]), tuple(exp["on"]["grp"]))
            self.assertEqual((R1["nat"]["rank"], R1["nat"]["n"]), tuple(exp["on"]["nat"]))
            self.assertEqual((R1["gu"]["rank"], R1["gu"]["n"]), tuple(exp["on"]["gu"]))
            self.assertIn("분양권 53개 제외", st1["note"])
            self.assertIn("분양권 제외", st1["ariaLabel"])
            self.assertEqual(st1["shareUrl"], "https://apt-radar-5gh.pages.dev/?rank=45796&ex_pre=1&utm_source=share&utm_campaign=rank_card")
            self.assertNotEqual(st1["png"], st0["png"], "카드 PNG가 재계산 값으로 다시 그려져야")

            # 다시 OFF — 원래 순위·URL 복귀
            page.click("#rnkExPreToggle")
            page.wait_for_timeout(300)
            st2 = page.evaluate("""() => ({ aria: document.getElementById('rnkExPreToggle').getAttribute('aria-checked'), search: decodeURIComponent(location.search), R: window.v2aRankCompute('45796') })""")
            self.assertEqual(st2["aria"], "false")
            self.assertEqual(st2["search"], "?rank=45796")
            self.assertEqual((st2["R"]["gu"]["rank"], st2["R"]["gu"]["n"]), (2, 123))
            self.assertEqual(errs, [])
        finally:
            ctx.close()

    def test_ex_pre_url_boot_presale_selection_notice_and_360(self):
        exp = _expected_ex_pre()["45796"]
        ctx, page, events, errs = self._open("/?rank=45796&ex_pre=1", 360, 800)
        try:
            st = page.evaluate("""() => {
              const tg = document.getElementById('rnkExPreToggle');
              const out = {
                aria: tg.getAttribute('aria-checked'), on: tg.classList.contains('on'),
                R: window.v2aRankCompute('45796'), search: decodeURIComponent(location.search),
                vw: innerWidth, docW: document.documentElement.scrollWidth, over: []
              };
              document.querySelectorAll('#v2aViewRank *').forEach(el => {
                const b = el.getBoundingClientRect();
                if (!b.width || !b.height) return;
                if (b.right > innerWidth + 0.5 || b.left < -0.5) out.over.push({ cls: String(el.className).slice(0, 30), l: Math.round(b.left), r: Math.round(b.right) });
                const cs = getComputedStyle(el);
                if (el.children.length === 0 && cs.display !== 'inline' && el.clientWidth > 0 && el.scrollWidth > el.clientWidth + 1) out.over.push({ clip: (el.textContent || '').slice(0, 24), sw: el.scrollWidth, cw: el.clientWidth });
              });
              out.presaleEval = ['분당두산위브', '분수대아파트', '분양권아파트', '블랑 써밋 74(분)', '성동자이리버뷰(분)', '두산위브더제니스하버시티'].map(n => window.v2aRankIsPresale({ 4: n }));
              return out;
            }""")
            self.assertEqual(st["aria"], "true")
            self.assertTrue(st["on"])
            self.assertEqual((st["R"]["gu"]["rank"], st["R"]["gu"]["n"]), (1, 121))
            self.assertEqual(st["search"], "?rank=45796&ex_pre=1")
            self.assertEqual(st["docW"], st["vw"])
            self.assertEqual(st["over"], [], "360px 토글 ON 화면 가로 넘침·잘림 0")
            self.assertEqual(st["presaleEval"], [False, False, False, True, True, False])

            # 선택한 단지가 분양권이면 — 안내 문구 + 전체 기준 순위로 폴백
            page.evaluate("window.v2aRankPick('RT_동구_블랑써밋74')")
            page.wait_for_timeout(400)
            st2 = page.evaluate("""() => {
              const n = document.getElementById('rnkPreNote');
              return {
                hasNote: !!n, noteTxt: n ? n.innerText.replace(/\\s+/g, ' ').trim() : '',
                R: window.v2aRankCompute('RT_동구_블랑써밋74'),
                search: decodeURIComponent(location.search),
                footNote: (document.querySelector('.rnk-note') || {}).textContent,
                shareText: window.v2aRankShareText(window.v2aRankCompute('RT_동구_블랑써밋74'), 'LINK')
              };
            }""")
            self.assertTrue(st2["hasNote"])
            self.assertIn("선택한 단지는 분양권이에요", st2["noteTxt"])
            self.assertIn("전체 기준", st2["noteTxt"])
            R2 = st2["R"]
            self.assertTrue(R2["isPresale"])
            self.assertTrue(R2["exPreWant"])
            self.assertFalse(R2["exPre"])
            self.assertEqual((R2["gu"]["rank"], R2["gu"]["n"]), (1, 123), "분양권 본인은 빠지지 않고 전체 기준 123개로")
            self.assertEqual(st2["search"], "?rank=RT_동구_블랑써밋74&ex_pre=1")
            self.assertNotIn("분양권 53개 제외", st2["footNote"])
            self.assertNotIn("분양권 제외", st2["shareText"])

            # 비(非)분양권 단지로 돌아오면 다시 제외 기준
            page.evaluate("window.v2aRankPick('45796')")
            page.wait_for_timeout(400)
            st3 = page.evaluate("() => ({ preNote: !!document.getElementById('rnkPreNote'), R: window.v2aRankCompute('45796'), shareText: window.v2aRankShareText(window.v2aRankCompute('45796'), 'LINK') })")
            self.assertFalse(st3["preNote"])
            self.assertEqual((st3["R"]["gu"]["rank"], st3["R"]["gu"]["n"]), tuple(exp["on"]["gu"]))
            self.assertIn("분양권 제외", st3["shareText"])
            self.assertEqual(errs, [])
        finally:
            ctx.close()

    def test_no_horizontal_overflow_360_390_412(self):
        for w, h in [(360, 800), (390, 844), (412, 915)]:
            ctx, page, events, errs = self._open("/?rank=" + TARGET_CID, w, h)
            try:
                res = page.evaluate("""() => {
                  const out = { vw: innerWidth, docW: document.documentElement.scrollWidth, over: [] };
                  document.querySelectorAll('#v2aViewRank *').forEach(el => {
                    const b = el.getBoundingClientRect();
                    if (!b.width || !b.height) return;
                    if (b.right > innerWidth + 0.5 || b.left < -0.5) out.over.push({ cls: String(el.className).slice(0, 30), l: Math.round(b.left), r: Math.round(b.right) });
                    const cs = getComputedStyle(el);
                    if (el.children.length === 0 && cs.display !== 'inline' && el.clientWidth > 0 && el.scrollWidth > el.clientWidth + 1) out.over.push({ clip: (el.textContent || '').slice(0, 24), sw: el.scrollWidth, cw: el.clientWidth });
                  });
                  return out;
                }""")
                self.assertEqual(res["docW"], res["vw"], "%s px 가로 넘침" % w)
                self.assertEqual(res["over"], [], "%s px 내부 넘침" % w)
                self.assertEqual(errs, [])
            finally:
                ctx.close()

    def test_home_first_screen_keeps_dock_at_small_heights(self):
        for w, h in [(360, 800), (390, 844)]:
            ctx, page, events, errs = self._open("/", w, h)
            try:
                res = page.evaluate("""() => {
                  const q = s => document.querySelector(s);
                  const r = el => { const b = el.getBoundingClientRect(); return { t: b.top, b: b.bottom, h: b.height }; };
                  const hero = q('.v2a-hero-first');
                  return { vw: innerWidth, vh: innerHeight, docW: document.documentElement.scrollWidth,
                    entry: r(q('#v2aRankEntry')), dock: r(q('.v2a-dock')), links: r(q('.v2a-links')),
                    hero: r(hero), heroScroll: hero.scrollHeight, heroClient: hero.clientHeight,
                    proof: r(hero.querySelector('.v2a-proof')), cta: r(hero.querySelector('.v2a-cta-wrap')), tag: r(hero.querySelector('.v2a-tagline')) };
                }""")
                self.assertEqual(res["docW"], res["vw"])
                self.assertLessEqual(res["dock"]["b"], res["vh"] + 0.5, "%s:%s 도크가 첫 화면 안에" % (w, h))
                self.assertLessEqual(res["links"]["b"], res["vh"] + 0.5)
                self.assertEqual(res["heroScroll"], res["heroClient"], "히어로 내용이 잘리지 않아야")
                self.assertLess(res["proof"]["b"], res["cta"]["t"] + 1)
                # 예시 박스 ↔ 주황 CTA 사이 검은 빈칸은 12~16px 로 조인다(과거 60~80px 휑함 제거)
                self.assertGreaterEqual(res["cta"]["t"] - res["proof"]["b"], 11.0, "%s:%s 예시↔CTA 빈칸 최소 12px" % (w, h))
                self.assertLessEqual(res["cta"]["t"] - res["proof"]["b"], 16.0, "%s:%s 예시↔CTA 빈칸 최대 16px" % (w, h))
                self.assertLess(res["cta"]["b"], res["tag"]["t"] + 1)
                self.assertLess(res["tag"]["b"], res["entry"]["t"] + 1)
                self.assertEqual(errs, [])
            finally:
                ctx.close()


if __name__ == "__main__":
    unittest.main()
