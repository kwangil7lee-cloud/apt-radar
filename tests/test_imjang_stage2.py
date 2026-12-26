"""내집컷 임장 준비팩 Stage 2(저장·비교·판단) 검증.

실행: python3 -m unittest discover -s tests -v  (저장소 루트에서)

- 규칙 기반 판단 엔진 judgeImjang: 입력 중 / 우선 검토 후보 / 재확인·협상 필요(필수 3개 오버라이드) / 보류 권장
- 현금 맞춤(여유·맞춤·부족), 중립 표현(매수 추천 표현 금지 + 고지 문구)
- Stage 1 localStorage(naejipcut_imjang_v1) 하위 호환·저장/빼기 토글·메모·비교 요약 복사
- 이벤트 3종(imjang_save/imjang_compare_open/imjang_judge_copy) 허용 목록·메모/금액 미전송
- 메인 앱(/) 임장 비교 진입 바(저장·체크 1곳 이상일 때만)·07. 임장 준비팩 저장 토글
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
from datetime import datetime, timezone, timedelta

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

import build_site as bs  # noqa: E402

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
KST = timezone(timedelta(hours=9))
DISCLAIMER = "체크리스트·입력 조건 기준의 참고 분류이며 투자·매수 자문이 아닙니다."


def sample_item(**over):
    item = {
        "cid": "32148", "nm": "헬리오시티", "sgg": "송파구", "emd": "가락동",
        "hh": 9510, "gap_man": 150000, "j_ratio": 48.2, "rc": "0", "group": "SEOUL",
        "ym": "2019.08", "rep": {"sale_avg": 285000, "lease_avg": 137500, "area": 84.9},
        "rt": {"deal_amt": 278000, "deal_date": "2026-12-02", "diff_avg": -2.5, "sig_type": "RT_NORM"},
    }
    item.update(over)
    return item


def busan_item(**over):
    item = sample_item(
        cid="50123", nm="해운대힐스테이트위브", sgg="해운대구", emd="중동", hh=1200,
        gap_man=20000, j_ratio=65.0, group="BUSAN", ym="2015.05",
        rep={"sale_avg": 85000, "lease_avg": 55250, "area": 84.9},
        rt={"deal_amt": 83000, "deal_date": "2026-12-01", "diff_avg": -2.0, "sig_type": "RT_NORM"},
    )
    item.update(over)
    return item


CORE_SHIM = r'''
var __store = {};
var window = {
  localStorage: {
    getItem: function (k) { return Object.prototype.hasOwnProperty.call(__store, k) ? __store[k] : null; },
    setItem: function (k, v) { __store[k] = String(v); }
  }
};
'''


def all_good_ratings(exclude=()):
    return {str(i): "good" for i in range(10) if i not in exclude}


META_A = {
    "name": "헬리오시티", "region": "송파구 가락동", "area": "전용 84.9㎡ · 약 34평형",
    "kbSale": 285000, "needCash": 276400, "monthly": 95, "jeonseRate": 48.2, "gapScore": 82,
    "url": "/apt/32148.html", "updatedAt": 1700000000000,
}
META_B = {
    "name": "해운대힐스테이트위브", "region": "해운대구 중동", "area": "전용 84.9㎡ · 약 34평형",
    "kbSale": 85000, "needCash": 500000, "monthly": 180, "jeonseRate": 82.4, "gapScore": 71,
    "url": "/apt/50123.html", "updatedAt": 1700000000000,
}


@unittest.skipIf(quickjs is None, "quickjs 없음")
class ImjangStage2JudgeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ctx = quickjs.Context()
        cls.ctx.eval(CORE_SHIM)
        cls.ctx.eval(bs.imjang_js_source())
        assert cls.ctx.eval("typeof window.NaejipcutImjangCore") == "object"

    def judge(self, ratings=None, meta=None, cash=None, memo=""):
        item = {"cid": "32148", "ratings": ratings or {}, "meta": meta, "memo": memo}
        cash_expr = "null" if cash is None else json.dumps(cash)
        out = self.ctx.eval("JSON.stringify(window.NaejipcutImjangCore.judgeImjang(%s, %s))" % (
            json.dumps(item, ensure_ascii=False), cash_expr))
        return json.loads(out)

    def test_typing_when_fewer_than_six_checks(self):
        res = self.judge({str(i): "good" for i in range(5)}, META_A, 500000)
        self.assertEqual(res["tier"], "typing")
        self.assertEqual(res["label"], "임장 입력 중 (5/10)")
        self.assertEqual(res["completed"], 5)
        self.assertEqual(res["ratio"], 100)
        self.assertIn("체크 6개 이상 입력하면 판정이 나와요", " ".join(res["notes"]))
        # 체크 5개라도 필수 항목이 나쁨이면 재확인으로 올라간다
        ratings = {str(i): "good" for i in range(4)}
        ratings["5"] = "bad"
        res2 = self.judge(ratings, META_A, 500000)
        self.assertEqual(res2["tier"], "recheck")
        self.assertEqual(res2["label"], "재확인·협상 필요")
        self.assertEqual(res2["criticalBad"], ["누수 흔적"])

    def test_priority_candidate_requires_6_checks_75pct_no_critical_and_budget_ok(self):
        res = self.judge(all_good_ratings(), META_A, 500000)
        self.assertEqual(res["tier"], "priority")
        self.assertEqual(res["label"], "우선 검토 후보")
        self.assertEqual(res["ratio"], 100)
        self.assertEqual(res["completed"], 10)
        self.assertEqual(res["budget"]["state"], "enough")
        self.assertEqual(res["budget"]["label"], "여유")
        for c in res["criticals"]:
            self.assertEqual(c["rating"], "good")

        # 완료 8/10: 좋음 7 + 나쁨 1 = 14/16 = 87.5 → 88% → 우선 검토 후보
        ratings = {"0": "good", "1": "good", "2": "good", "3": "good", "6": "good", "7": "good",
                   "9": "bad", "4": "good"}
        r6 = self.judge(ratings, META_A, 500000)
        self.assertEqual(r6["completed"], 8)
        self.assertEqual(r6["ratio"], 88)
        self.assertEqual(r6["tier"], "priority")
        # 정확히 6개: 좋음 4 + 나쁨 2 (모두 비필수 0,1,2,3,6,7,9 중에서)
        r6b = self.judge({"0": "good", "1": "good", "2": "good", "3": "good", "6": "good", "7": "mid"}, META_A, 500000)
        self.assertEqual(r6b["completed"], 6)
        self.assertEqual(r6b["ratio"], 92)  # (2*5+1)/12 = 91.7 → 92 → priority

    def test_critical_override_even_with_nine_of_ten_good(self):
        ratings = all_good_ratings()
        ratings["5"] = "bad"  # 06 누수 흔적
        res = self.judge(ratings, META_A, 500000)
        self.assertEqual(res["completed"], 10)
        self.assertEqual(res["score"], 18)
        self.assertEqual(res["ratio"], 90)
        self.assertEqual(res["tier"], "recheck")
        self.assertEqual(res["label"], "재확인·협상 필요")
        self.assertEqual(res["criticalBad"], ["누수 흔적"])
        self.assertEqual(res["criticalNote"], "필수 주의: 누수 흔적")
        by_label = {c["label"]: c for c in res["criticals"]}
        self.assertEqual(by_label["누수 흔적"]["short"], "나")
        self.assertEqual(by_label["곰팡이·결로"]["shortLabel"], "결로")
        self.assertEqual([c["shortLabel"] for c in res["criticals"]], ["결로", "누수", "주차"])

        # 9/10만 입력(누수 흔적 미입력)하고 9개 모두 좋음이어도 9개 완료라 우선 검토 후보
        r9 = self.judge(all_good_ratings(exclude=(5,)), META_A, 500000)
        self.assertEqual(r9["completed"], 9)
        self.assertEqual(r9["ratio"], 100)
        self.assertEqual(r9["tier"], "priority")

    def test_hold_when_low_score_or_two_critical_bad(self):
        # 필수 2개 나쁨(곰팡이·결로, 저녁 주차) → 나머지 좋음이어도 보류 권장
        ratings = all_good_ratings()
        ratings["4"] = "bad"
        ratings["8"] = "bad"
        res = self.judge(ratings, META_A, 500000)
        self.assertEqual(res["completed"], 10)
        self.assertEqual(res["ratio"], 80)
        self.assertEqual(res["criticalBad"], ["곰팡이·결로", "저녁 주차"])
        self.assertEqual(res["tier"], "hold")
        self.assertEqual(res["label"], "보류 권장")

        # 비율 50% 미만(6개 중 좋음 2·나쁨 4, 필수 미입력) → 보류 권장
        low = {"0": "good", "1": "good", "2": "bad", "3": "bad", "6": "bad", "7": "bad"}
        res2 = self.judge(low, META_A, 500000)
        self.assertEqual(res2["completed"], 6)
        self.assertEqual(res2["ratio"], 33)
        self.assertEqual(res2["criticalBad"], [])
        self.assertEqual(res2["tier"], "hold")
        self.assertEqual(res2["label"], "보류 권장")

    def test_recheck_when_score_50_to_74_without_critical(self):
        # 8개 입력: 좋음 5(10) + 보통 1(1) + 나쁨 2(0) = 11/16 = 68.75 → 69%
        ratings = {"0": "good", "1": "good", "2": "good", "4": "good", "6": "good", "9": "mid", "3": "bad", "7": "bad"}
        res = self.judge(ratings, META_A, 500000)
        self.assertEqual(res["completed"], 8)
        self.assertEqual(res["ratio"], 69)
        self.assertEqual(res["criticalBad"], [])
        self.assertEqual(res["tier"], "recheck")
        self.assertEqual(res["label"], "재확인·협상 필요")

        # 정확히 50%도 재확인(50~74 구간)
        half = {"0": "good", "1": "good", "2": "bad", "3": "bad", "6": "good", "7": "bad", "9": "bad", "4": "mid"}
        # 좋음 3(6) + 보통 1(1) = 7 / 16 = 43.75 → 44 (<50) 이므로 구성을 조정
        half = {"0": "good", "1": "good", "2": "good", "3": "bad", "4": "good", "6": "bad", "7": "bad", "9": "mid"}
        # 좋음 4(8) + 보통 1(1) = 9 / 16 = 56.25 → 56 (50~74)
        hres = self.judge(half, META_A, 500000)
        self.assertEqual(hres["ratio"], 56)
        self.assertEqual(hres["tier"], "recheck")

    def test_budget_fit_integration(self):
        # needCash 276,400만
        cases = [
            (None, "nocash", "내 현금 미입력"),
            (200000, "short", "부족"),
            (276400, "fit", "맞춤"),
            (280000, "fit", "맞춤"),
            (304040, "enough", "여유"),   # 정확히 1.1배
            (500000, "enough", "여유"),
        ]
        for cash, state, label in cases:
            res = self.judge(all_good_ratings(), META_A, cash)
            self.assertEqual(res["budget"]["state"], state, (cash, res["budget"]))
            self.assertEqual(res["budget"]["label"], label, (cash, res["budget"]))
            if state == "short":
                self.assertEqual(res["tier"], "recheck")
                self.assertIn("부족", " ".join(res["notes"]))
            else:
                self.assertEqual(res["tier"], "priority")

        # 현금 미입력/메타 없음 → 우선 검토 후보지만 '현금 기준 미반영' 안내
        nocash = self.judge(all_good_ratings(), META_A, None)
        self.assertEqual(nocash["tier"], "priority")
        self.assertIn("현금 기준 미반영", nocash["notes"])
        no_need = dict(META_A)
        no_need["needCash"] = None
        unk = self.judge(all_good_ratings(), no_need, 300000)
        self.assertEqual(unk["budget"]["state"], "unknown")
        self.assertEqual(unk["budget"]["label"], "현금 기준 미반영")
        self.assertEqual(unk["tier"], "priority")
        self.assertIn("현금 기준 미반영", unk["notes"])

    def test_neutral_wording_and_disclaimer(self):
        labels = set()
        for ratings in (all_good_ratings(), {"0": "good"}, {**all_good_ratings(), "5": "bad"},
                        all_good_ratings(exclude=(5,)),
                        {"4": "bad", "8": "bad", **all_good_ratings(exclude=(4, 8))}):
            r = self.judge(ratings, META_A, 500000)
            labels.add(r["label"])
            self.assertEqual(r["disclaimer"], DISCLAIMER)
            blob = json.dumps(r, ensure_ascii=False)
            for bad in ("매수 추천", "추천", "사지 마세요", "오른다", "내린다", "수익률", "투자 추천"):
                self.assertNotIn(bad, blob, (bad, r["label"]))
        self.assertEqual(labels, {"우선 검토 후보", "임장 입력 중 (1/10)", "재확인·협상 필요", "보류 권장"})
        src = bs.imjang_js_source()
        self.assertIn(DISCLAIMER, src)
        self.assertNotIn("매수 추천", src)
        self.assertNotIn("투자 추천", src)


@unittest.skipIf(quickjs is None, "quickjs 없음")
class ImjangStage2StoreTest(unittest.TestCase):
    def _ctx(self, pre_store=None, saved_cond=None):
        ctx = quickjs.Context()
        ctx.eval(CORE_SHIM)
        if pre_store is not None:
            ctx.eval("__store['naejipcut_imjang_v1'] = %s;" % json.dumps(json.dumps(pre_store, ensure_ascii=False)))
        if saved_cond is not None:
            ctx.eval("__store['jikno_saved_condition'] = %s;" % json.dumps(json.dumps(saved_cond, ensure_ascii=False)))
        ctx.eval(bs.imjang_js_source())
        return ctx

    def _payload(self):
        return bs.build_imjang_payload(sample_item())

    def _store(self, ctx, key="naejipcut_imjang_v1"):
        return json.loads(ctx.eval("JSON.stringify(JSON.parse(__store[%s]))" % json.dumps(key)))

    def test_payload_has_numeric_compare_fields_matching_detail(self):
        payload = self._payload()
        self.assertEqual(payload["saleMan"], 285000)
        self.assertEqual(payload["liveMan"], 276600)
        self.assertEqual(payload["monthlyMan"], 95)
        self.assertEqual(payload["jRatio"], 48.2)
        self.assertEqual(bs.fmt_eok(payload["liveMan"]), payload["liveTxt"])

    def test_backward_compatible_with_stage1_checks(self):
        stage1 = {"32148": {"ratings": {"0": "good", "4": "good", "5": "bad"}, "checkSent": True, "updatedAt": 1700000000}}
        ctx = self._ctx(pre_store=stage1)
        self.assertEqual(ctx.eval('window.NaejipcutImjangCore.progressLabel(window.NaejipcutImjangCore.getCidState(window.NaejipcutImjangCore.loadStore(), "32148"))'), "3/10 체크")
        self.assertEqual(ctx.eval("window.NaejipcutImjangCore.compareCount()"), 1)

        model = json.loads(ctx.eval("JSON.stringify(window.NaejipcutImjangCore.buildCompareModel(undefined, undefined))"))
        self.assertEqual(model["count"], 1)
        self.assertEqual(model["items"][0]["cid"], "32148")
        self.assertEqual(model["items"][0]["name"], "단지 32148")  # 메타가 아직 없으면 cid 대체 표시
        self.assertEqual(model["items"][0]["judge"]["tier"], "recheck")
        self.assertEqual(model["items"][0]["judge"]["criticalBad"], ["누수 흔적"])

        D = self._payload()
        ctx.eval("var D = " + json.dumps(D, ensure_ascii=False) + ";")
        html = ctx.eval("window.NaejipcutImjangCore.buildSheetHtml(D)")
        self.assertIn("③ 비교·판단 (1)", html)
        self.assertIn("임장 대상으로 담기", html)

        # 시트를 열면 Stage 1 체크에 현재 단지 메타가 붙고, 체크·checkSent는 그대로다
        self.assertTrue(ctx.eval("window.NaejipcutImjangCore.syncMetaIfTracked(D)"))
        store = self._store(ctx)
        self.assertEqual(store["32148"]["ratings"], {"0": "good", "4": "good", "5": "bad"})
        self.assertTrue(store["32148"]["checkSent"])
        self.assertEqual(store["32148"]["meta"]["name"], "헬리오시티")
        self.assertEqual(store["32148"]["meta"]["needCash"], 276600)
        model2 = json.loads(ctx.eval("JSON.stringify(window.NaejipcutImjangCore.buildCompareModel(undefined, undefined))"))
        self.assertEqual(model2["items"][0]["name"], "헬리오시티")
        self.assertEqual(model2["items"][0]["judge"]["criticalBad"], ["누수 흔적"])

    def test_save_toggle_memo_and_remove(self):
        ctx = self._ctx()
        D = self._payload()
        ctx.eval("var D = " + json.dumps(D, ensure_ascii=False) + "; var meta = window.NaejipcutImjangCore.metaFromPayload(D);")
        self.assertEqual(ctx.eval("meta.name"), "헬리오시티")
        self.assertEqual(ctx.eval("meta.needCash"), 276600)

        res = json.loads(ctx.eval('JSON.stringify(window.NaejipcutImjangCore.setSaved("32148", meta))'))
        self.assertTrue(res["saved"])
        self.assertTrue(res["changed"])
        self.assertEqual(res["count"], 1)
        store = self._store(ctx)
        self.assertTrue(store["32148"]["saved"])
        self.assertIsInstance(store["32148"]["savedAt"], int)
        self.assertEqual(store["32148"]["meta"]["name"], "헬리오시티")

        # 다시 누르면 저장 해제, 체크도 없으면 비교 목록에서 빠진다
        res = json.loads(ctx.eval('JSON.stringify(window.NaejipcutImjangCore.setSaved("32148", meta))'))
        self.assertFalse(res["saved"])
        self.assertEqual(res["count"], 0)
        self.assertNotIn("saved", self._store(ctx)["32148"])

        # 현장 체크를 하면 저장하지 않아도 비교 목록에 자동 포함
        res = json.loads(ctx.eval('JSON.stringify(window.NaejipcutImjangCore.applyRating("32148", 4, "good", meta))'))
        self.assertEqual(res["listCount"], 1)
        self.assertEqual(res["count"], 1)

        # 메모 저장·길이 제한·비교표/요약에 반영
        memo = "거실 채광 좋음, 502호 엘리베이터 가까움"
        r = json.loads(ctx.eval('JSON.stringify(window.NaejipcutImjangCore.setMemo("32148", %s))' % json.dumps(memo, ensure_ascii=False)))
        self.assertEqual(r["memo"], memo)
        self.assertEqual(self._store(ctx)["32148"]["memo"], memo)
        long_memo = json.loads(ctx.eval('JSON.stringify(window.NaejipcutImjangCore.setMemo("32148", %s))' % json.dumps("가" * 200, ensure_ascii=False)))
        self.assertEqual(len(long_memo["memo"]), 120)
        ctx.eval('window.NaejipcutImjangCore.setMemo("32148", %s);' % json.dumps(memo, ensure_ascii=False))

        model = json.loads(ctx.eval("JSON.stringify(window.NaejipcutImjangCore.buildCompareModel(undefined, undefined))"))
        self.assertEqual(model["items"][0]["memo"], memo)
        html = ctx.eval("window.NaejipcutImjangCore.buildCompareHtml(JSON.parse(%s), { currentCid: '32148' })" % json.dumps(json.dumps(model, ensure_ascii=False)))
        self.assertIn(memo, html)
        self.assertIn('data-cmp-remove="32148"', html)
        self.assertIn("현재", html)

        # 메모 HTML 이스케이프
        ctx.eval('window.NaejipcutImjangCore.setMemo("32148", "<img src=x onerror=alert(1)>")')
        model_x = json.loads(ctx.eval("JSON.stringify(window.NaejipcutImjangCore.buildCompareModel(undefined, undefined))"))
        html_x = ctx.eval("window.NaejipcutImjangCore.buildCompareHtml(JSON.parse(%s), {})" % json.dumps(json.dumps(model_x, ensure_ascii=False)))
        self.assertNotIn("<img src=x", html_x)
        self.assertIn("&lt;img src=x", html_x)

        # 비교표에서 빼기 → 저장·체크 모두 삭제
        rm = json.loads(ctx.eval('JSON.stringify(window.NaejipcutImjangCore.removeImjang("32148"))'))
        self.assertTrue(rm["removed"])
        self.assertEqual(rm["count"], 0)
        self.assertNotIn("32148", self._store(ctx))

    def test_compare_sorting_tier_score_completion(self):
        pre = {
            "c_hold": {"saved": True, "ratings": {**all_good_ratings(exclude=(4, 8)), "4": "bad", "8": "bad"}, "meta": dict(META_A, name="보류단지")},
            "c_type": {"saved": True, "ratings": {"0": "good", "1": "good", "2": "good"}, "meta": dict(META_A, name="입력중단지")},
            "c_re": {"saved": True, "ratings": {**all_good_ratings(exclude=(5,)), "5": "bad"}, "meta": dict(META_A, name="재확인단지")},
            "c_pr_low": {"saved": True, "ratings": {"0": "good", "1": "good", "2": "good", "3": "good", "6": "good", "7": "good", "9": "good", "4": "mid"}, "meta": dict(META_A, name="우선낮음")},
            "c_pr_high": {"saved": True, "ratings": all_good_ratings(), "meta": dict(META_A, name="우선높음")},
        }
        ctx = self._ctx(pre_store=pre)
        model = json.loads(ctx.eval("JSON.stringify(window.NaejipcutImjangCore.buildCompareModel(undefined, 500000))"))
        self.assertEqual([it["cid"] for it in model["items"]], ["c_pr_high", "c_pr_low", "c_re", "c_hold", "c_type"])
        self.assertEqual([it["judge"]["label"] for it in model["items"]],
                         ["우선 검토 후보", "우선 검토 후보", "재확인·협상 필요", "보류 권장", "임장 입력 중 (3/10)"])

    def test_compare_html_and_text_copy(self):
        pre = {
            "32148": {"saved": True, "ratings": all_good_ratings(), "memo": "거실 채광 좋음", "meta": META_A},
            "50123": {"saved": True, "ratings": {**all_good_ratings(exclude=(5,)), "5": "bad"}, "memo": "누수 냄새, 엘베 멂", "meta": META_B},
        }
        ctx = self._ctx(pre_store=pre)
        model = json.loads(ctx.eval("JSON.stringify(window.NaejipcutImjangCore.buildCompareModel(undefined, 300000))"))
        self.assertEqual(model["count"], 2)
        self.assertEqual(model["userCash"], 300000)
        self.assertEqual(model["items"][0]["cid"], "32148")
        self.assertEqual(model["items"][0]["judge"]["tier"], "priority")
        self.assertEqual(model["items"][1]["judge"]["tier"], "recheck")
        self.assertEqual(model["items"][0]["judge"]["budget"]["label"], "맞춤")
        self.assertEqual(model["items"][1]["judge"]["budget"]["label"], "부족")

        html = ctx.eval("window.NaejipcutImjangCore.buildCompareHtml(JSON.parse(%s), { currentCid: '32148' })" % json.dumps(json.dumps(model, ensure_ascii=False)))
        for needle in ("헬리오시티", "해운대힐스테이트위브", "우선 검토 후보", "재확인·협상 필요",
                       "필수 주의", "누수 흔적", "맞춤", "부족", "48.2%", "82.4%",
                       "거실 채광 좋음", "누수 냄새, 엘베 멂", "비교 요약 복사", "27억 6,400만", "50억",
                       "결로 좋", "누수 나", "주차 좋", "현장 점수", "추정 실부담", "월 원리금", "전세가율",
                       "필수 3개", "판정", "메모", "우선 검토", "곳 비교", "내 현금 30억 기준",
                       DISCLAIMER, 'data-cmp-remove="32148"', 'data-cmp-remove="50123"', 'id="ijCompareCopyBtn"'):
            self.assertIn(needle, html, needle)
        self.assertEqual(html.count('class="ij-badge tone-'), 2)

        text = ctx.eval("window.NaejipcutImjangCore.buildCompareText(JSON.parse(%s))" % json.dumps(json.dumps(model, ensure_ascii=False)))
        self.assertTrue(text.startswith("[내집컷 임장 비교 요약] 2곳"))
        self.assertTrue(text.endswith(DISCLAIMER))
        for needle in ("1. 헬리오시티 · 송파구 가락동 · 전용 84.9㎡ · 약 34평형",
                       "판정: 우선 검토 후보",
                       "현장 점수 100% (10/10 체크) · 필수 3개: 결로 좋 · 누수 좋 · 주차 좋",
                       "추정 실부담 27억 6,400만 · 월 원리금 95만 · 전세가율 48.2%",
                       "현금: 맞춤 (내 현금 30억 · 필요 27억 6,400만)",
                       "메모: 거실 채광 좋음",
                       "2. 해운대힐스테이트위브 · 해운대구 중동",
                       "판정: 재확인·협상 필요",
                       "필수 주의: 누수 흔적",
                       "현금: 부족 (내 현금 30억 · 필요 50억)",
                       "메모: 누수 냄새, 엘베 멂"):
            self.assertIn(needle, text, needle)
        self.assertLess(text.index("1. 헬리오시티"), text.index("2. 해운대힐스테이트위브"))

        # 현금 미입력 상태 요약
        ctx2 = self._ctx(pre_store={"32148": pre["32148"]})
        model0 = json.loads(ctx2.eval("JSON.stringify(window.NaejipcutImjangCore.buildCompareModel(undefined, undefined))"))
        self.assertIsNone(model0["userCash"])
        self.assertEqual(model0["items"][0]["judge"]["budget"]["label"], "내 현금 미입력")
        self.assertIn("현금 기준 미반영", " ".join(model0["items"][0]["judge"]["notes"]))
        text0 = ctx2.eval("window.NaejipcutImjangCore.buildCompareText(JSON.parse(%s))" % json.dumps(json.dumps(model0, ensure_ascii=False)))
        self.assertIn("현금: 내 현금 미입력", text0)

        # 담긴 단지가 없으면 빈 안내
        empty_html = ctx2.eval("window.NaejipcutImjangCore.buildCompareHtml({ count: 0, userCash: null, items: [] }, {})")
        self.assertIn("아직 비교할 임장 단지가 없어요", empty_html)

    def test_read_user_cash_from_saved_condition(self):
        ctx = self._ctx(saved_cond={"v": 2, "cond": {"cash": 50000, "mode": "LIVE"}, "savedAt": "2026-12-23T00:00:00Z", "items": {}})
        self.assertEqual(ctx.eval("window.NaejipcutImjangCore.readUserCash()"), 50000)
        ctx2 = self._ctx(saved_cond={"v": 2, "cond": {"cash": 0}})
        self.assertEqual(ctx2.eval("window.NaejipcutImjangCore.readUserCash()"), 0)
        ctx3 = self._ctx(saved_cond={"v": 2, "cond": {"cash": "not-a-number"}})
        self.assertEqual(ctx3.eval("window.NaejipcutImjangCore.readUserCash()"), None)
        ctx4 = self._ctx()
        self.assertEqual(ctx4.eval("window.NaejipcutImjangCore.readUserCash()"), None)
        ctx5 = self._ctx()
        ctx5.eval("__store['jikno_saved_condition'] = '{broken json';")
        self.assertEqual(ctx5.eval("window.NaejipcutImjangCore.readUserCash()"), None)

    def test_budget_from_saved_condition_flows_into_compare_model(self):
        pre = {"32148": {"saved": True, "ratings": all_good_ratings(), "meta": META_A}}
        ctx = self._ctx(pre_store=pre, saved_cond={"v": 2, "cond": {"cash": 200000}})
        model = json.loads(ctx.eval("JSON.stringify(window.NaejipcutImjangCore.buildCompareModel())"))
        self.assertEqual(model["userCash"], 200000)
        self.assertEqual(model["items"][0]["judge"]["budget"]["label"], "부족")
        self.assertEqual(model["items"][0]["judge"]["tier"], "recheck")


class ImjangStage2StaticTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(DIST, "index.html"), encoding="utf-8") as f:
            cls.index = f.read()
        with open(os.path.join(DIST, "app.js"), encoding="utf-8") as f:
            cls.app = f.read()
        with open(os.path.join(DIST, "imjang.js"), encoding="utf-8") as f:
            cls.imjang_js = f.read()
        with open(os.path.join(DIST, "imjang.css"), encoding="utf-8") as f:
            cls.imjang_css = f.read()
        with open(EVENT_JS, encoding="utf-8") as f:
            cls.event_js = f.read()
        with open(os.path.join(REPO_ROOT, "docs", "analytics-events.md"), encoding="utf-8") as f:
            cls.doc = f.read()

    def test_stage2_ui_tokens_and_privacy_in_assets(self):
        css, js = self.imjang_css, self.imjang_js
        for needle in (".ij-save-btn", ".ij-save-btn.is-saved", ".ij-savebar", ".ij-memo-input",
                       ".ij-cmp-grid", ".ij-cmp-head", ".ij-cmp-chips", ".ij-cmp-remove", ".ij-cmp-note",
                       ".ij-badge.tone-good", ".ij-badge.tone-warn", ".ij-badge.tone-bad", ".ij-badge.tone-idle",
                       ".ij-cmp-chip.r-good", ".ij-cmp-chip.r-mid", ".ij-cmp-chip.r-bad", ".ij-cmp-chip.r-none",
                       ".ij-budget.b-enough", ".ij-budget.b-short", ".ij-disclaimer",
                       ".ij-quick-wrap", ".ij-quick-btn", ".ij-empty"):
            self.assertIn(needle, css, needle)
        for needle in ("function judgeImjang", "function buildCompareText", "function buildCompareHtml",
                       "function metaFromPayload", "function setSaved", "function setMemo", "function removeImjang",
                       "③ 비교·판단 (", "임장 대상으로 담기", "임장 목록에 담김 ✓", "한 줄 메모", "비교 요약 복사",
                       "복사됨!", 'track("imjang_save"', 'track("imjang_compare_open"', 'track("imjang_judge_copy"',
                       DISCLAIMER, "data-cmp-remove", "data-cmp-copy", "ijMemoInput"):
            self.assertIn(needle, js, needle)
        # 이벤트 props에는 action/from/count만 보낸다 (메모·금액·단지명 금지)
        for line in re.findall(r"track\([^\n]+", js):
            for banned in ("memo", "cash", "price", "amount", "needcash", "name"):
                self.assertNotIn(banned, line.lower(), line)
        self.assertIn('track("imjang_save", { action: res.saved ? "add" : "remove", from: "detail" })', js)
        self.assertIn('track("imjang_save", { action: "remove", from: "detail" })', js)
        self.assertIn('track("imjang_save", { action: "remove", from: "main" })', js)
        # 외부 CDN·외부 API 없음
        for bad in ("http://", "https://", "cdn.", "googleapis", "cdnjs"):
            self.assertNotIn(bad, css)
            self.assertNotIn(bad, js)

    def test_main_index_quick_entry_and_sheet_save_toggle(self):
        idx = self.index
        self.assertIn('id="imjangQuickBar" hidden', idx)
        self.assertIn('id="imjangQuickBtn"', idx)
        self.assertIn("임장 비교·판단", idx)
        self.assertIn('id="imjangGlobalMount"', idx)
        self.assertRegex(idx, r'<link rel="stylesheet" href="/imjang\.css\?v=[0-9a-f]{10}">')
        self.assertRegex(idx, r'<script src="/imjang\.js\?v=[0-9a-f]{10}" defer></script>')
        # 진입 바는 첫 화면 입력 퍼널(프리셋)보다 아래, 결과 목록 바로 위에 있고 기본 숨김
        self.assertLess(idx.index('id="presetBox"'), idx.index('id="imjangQuickBar"'))
        self.assertLess(idx.index('id="imjangQuickBar"'), idx.index('id="listSection"'))
        # 07. 임장 준비팩 카드에 저장 토글 버튼
        box_start = idx.index('id="shImjangBox"')
        box_end = idx.index('id="shSaveBtn"')
        box = idx[box_start:box_end]
        self.assertIn('id="shImjangSaveBtn"', box)
        self.assertIn('id="shImjangSaveTxt"', box)
        self.assertIn("임장 대상으로 담기", box)
        self.assertIn("toggleSheetImjang()", box)
        self.assertIn(".sh-imjang-save {", idx)
        self.assertIn(".sh-imjang-save.is-saved {", idx)
        # 메인 앱 스크립트
        for needle in ("function toggleSheetImjang", "function buildImjangMetaFromRow", "function syncSheetImjangBtn",
                       "naejipcut_imjang_v1", "shImjangSaveBtn", 'radarTrack("imjang_save"',
                       'action: nowSaved ? "add" : "remove"', 'from: "main"'):
            self.assertIn(needle, self.app, needle)
        self.assertGreaterEqual(self.app.count("syncSheetImjangBtn();"), 2)  # openSheet + toggle
        # meta 스냅샷 필드는 상세 payload와 같은 공식(4.0%·30년 PMT, 토허제 40% 상한)
        # 메인 시트의 '임장 대상으로 담기' 메타도 SSOT(calcRealCashInfo)로 계산한다 — 예전 round(매매가×0.4/0.7) 별도 계산 제거
        self.assertIn('rcInfo = calcRealCashInfo(d, "LIVE")', self.app)
        self.assertIn("Math.round(calcPMTMan(loan, 4.0, 30))", self.app)
        self.assertNotIn("Math.min(Math.round(sale * 0.40), cap)", self.app)
        self.assertNotIn("loan = Math.round(sale * 0.70)", self.app)

    def test_events_allowlist_docs_and_privacy(self):
        m = re.search(r"const EVENTS = new Set\(\[(.*?)\]\);", self.event_js, re.S)
        self.assertTrue(m)
        events = re.findall(r'"([a-z0-9_]+)"', m.group(1))
        self.assertEqual(len(events), 21)
        self.assertEqual(len(set(events)), 21)
        for ev in ("imjang_save", "imjang_compare_open", "imjang_judge_copy"):
            self.assertIn(ev, events)
            self.assertIn("`%s`" % ev, self.doc)
        self.assertIn("이벤트 21개", self.doc)
        self.assertIn("메모 문구·현금·금액·단지명은 보내지 않는다", self.doc)
        self.assertIn("규칙 기반 참고 분류", self.doc)

    def test_detail_payload_numeric_fields_in_built_page(self):
        with open(os.path.join(DIST, "apt", "32148.html"), encoding="utf-8") as f:
            html = f.read()
        m = re.search(r'<script id="imjangData" type="application/json">(.*?)</script>', html, re.S)
        payload = json.loads(m.group(1))
        for key in ("saleMan", "liveMan", "monthlyMan", "jRatio"):
            self.assertIn(key, payload)
        self.assertEqual(payload["liveMan"], 276600)
        self.assertIn("/imjang.js?v=", html)
        self.assertIn("/imjang.css?v=", html)


EVENT_SHIM_JS = r'''
function Response(body, init) {
  this._body = typeof body === "string" ? body : String(body);
  this.status = (init && init.status) || 200;
  this.headers = (init && init.headers) || {};
}
function URL(u) {
  var m = String(u).match(/^https?:\/\/([^\/]+)/);
  this.host = m ? m[1] : "";
}
function TextEncoder() {}
TextEncoder.prototype.encode = function (str) {
  var out = [];
  for (var i = 0; i < str.length; i++) {
    var c = str.charCodeAt(i);
    if (c < 0x80) out.push(c);
    else if (c < 0x800) out.push(0xC0 | (c >> 6), 0x80 | (c & 63));
    else out.push(0xE0 | (c >> 12), 0x80 | ((c >> 6) & 63), 0x80 | (c & 63));
  }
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
class ImjangStage2EventApiTest(unittest.TestCase):
    def _post(self, payload, origin="https://apt-radar-5gh.pages.dev"):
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
              headers: { get: function (k) { return k === "origin" ? %s : null; } },
              text: function () { return Promise.resolve(JSON.stringify(__payload)); }
            };
            onRequestPost({ request: __req, env: __env }).then(function (res) {
              __out = JSON.stringify({ status: res.status, body: JSON.parse(res._body), store: __env.RADAR_EVENTS._store });
            }).catch(function (e) { __out = JSON.stringify({ error: String(e) }); });
            ''' % json.dumps(origin)
        )
        for _ in range(200):
            if ctx.eval("__out !== null"):
                break
            if not ctx.execute_pending_job():
                break
        out = ctx.eval("__out")
        self.assertTrue(out, "event.js 핸들러가 끝나지 않았습니다")
        return json.loads(out)

    def test_stage2_events_stored_with_minimal_props(self):
        today = datetime.now(KST).strftime("%Y-%m-%d")
        cases = [
            ("imjang_save", {"action": "add", "from": "detail"}, {"action": "add", "from": "detail"}),
            ("imjang_save", {"action": "remove", "from": "main"}, {"action": "remove", "from": "main"}),
            ("imjang_compare_open", {"count": "2"}, {"count": "2"}),
            ("imjang_judge_copy", {"count": 2}, {"count": "2"}),
        ]
        for i, (ev, props, expect) in enumerate(cases):
            res = self._post({"event": ev, "source": "direct", "device": "mobile", "anon": "anon-ij-s2-%d" % i, "props": props})
            self.assertEqual(res["status"], 202, res)
            self.assertTrue(res["body"]["stored"])
            store = res["store"]
            self.assertEqual(store["cnt:%s:%s" % (today, ev)], "1")
            self.assertEqual(store["ucnt:%s:%s" % (today, ev)], "1")
            for k, v in expect.items():
                self.assertEqual(store["cnt:%s:%s:%s:%s" % (today, ev, k, v)], "1")

    def test_memo_and_amount_props_are_dropped(self):
        res = self._post({
            "event": "imjang_save", "source": "direct", "device": "mobile", "anon": "anon-ij-s2-leak",
            "props": {"action": "add", "from": "detail", "memo": "거실 채광 좋음", "cash": "30000",
                      "needCash": "276400", "price": "276400", "name": "헬리오시티"},
        })
        self.assertEqual(res["status"], 202)
        store = res["store"]
        self.assertIn("cnt:%s:imjang_save:action:add" % datetime.now(KST).strftime("%Y-%m-%d"), store)
        for key in store:
            low = key.lower()
            for banned in (":memo", ":cash", ":needcash", ":price", ":name", "276400", "30000", "헬리오"):
                self.assertNotIn(banned, low, key)
        # 허용 목록에 없는 이벤트는 400
        bad = self._post({"event": "imjang_hack", "source": "direct", "device": "mobile", "anon": "a", "props": {}})
        self.assertEqual(bad["status"], 400)
        self.assertEqual(bad["body"]["reason"], "bad_event")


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
class ImjangStage2DomTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.httpd = _ThreadingServer(("127.0.0.1", 0), functools.partial(_DistHandler, directory=DIST))
        cls.port = cls.httpd.server_address[1]
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()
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

    def _new_page(self, init_script=None, width=390, height=844):
        ctx = self.browser.new_context(
            viewport={"width": width, "height": height}, device_scale_factor=1,
            is_mobile=True, service_workers="block",
        )
        if init_script:
            ctx.add_init_script(init_script)
        page = ctx.new_page()
        captured = []

        def _route(route):
            try:
                body = json.loads(route.request.post_data or "{}")
            except Exception:
                body = {}
            captured.append(body)
            route.fulfill(status=202, content_type="application/json", body='{"stored":true}')

        page.route("**/api/event", _route)
        return ctx, page, captured

    def test_detail_save_check_compare_copy_remove(self):
        ctx, page, captured = self._new_page()
        try:
            page.goto(self.base + "/apt/32148.html", wait_until="networkidle")
            # 내 현금(저장 조건) 30억
            page.evaluate("localStorage.setItem('jikno_saved_condition', JSON.stringify({v:2, cond:{cash:300000, mode:'LIVE'}, savedAt:'2026-12-23T00:00:00Z', items:{}}))")
            page.reload(wait_until="networkidle")
            self.assertEqual(page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth"), 0)

            page.click("#imjangCta")
            page.wait_for_selector("#imjangBackdrop.is-open")
            tabs = page.locator(".ij-tabs").inner_text()
            self.assertIn("① 임장 전 준비", tabs)
            self.assertIn("② 현장 체크 10개", tabs)
            self.assertIn("③ 비교·판단 (0)", tabs)
            self.assertEqual(page.locator("#ijSaveBtn").inner_text(), "임장 대상으로 담기")
            self.assertEqual(page.locator("#ijSaveBtn").get_attribute("aria-pressed"), "false")

            # 저장 토글
            page.click("#ijSaveBtn")
            self.assertEqual(page.locator("#ijSaveBtn").inner_text(), "임장 목록에 담김 ✓")
            self.assertEqual(page.locator("#ijSaveBtn").get_attribute("aria-pressed"), "true")
            self.assertIn("③ 비교·판단 (1)", page.locator(".ij-tabs").inner_text())
            ls = json.loads(page.evaluate("localStorage.getItem('naejipcut_imjang_v1')"))
            self.assertTrue(ls["32148"]["saved"])
            self.assertEqual(ls["32148"]["meta"]["name"], "헬리오시티")
            self.assertEqual(ls["32148"]["meta"]["needCash"], 276600)
            self.assertEqual(ls["32148"]["meta"]["monthly"], 95)
            self.assertEqual(ls["32148"]["meta"]["jeonseRate"], 48.2)
            page.wait_for_timeout(80)
            saves = [e for e in captured if e.get("event") == "imjang_save"]
            self.assertEqual(saves[-1]["props"], {"action": "add", "from": "detail"})

            # 현장 체크 10개: 9개 좋음 + 06 누수 흔적 나쁨 + 한 줄 메모
            page.click("#ijTabBtnCheck")
            self.assertTrue(page.locator("#ijPanelCheck").is_visible())
            for i in range(10):
                rating = "bad" if i == 5 else "good"
                page.click('.ij-row[data-idx="%d"] .ij-opt[data-rating="%s"]' % (i, rating))
            self.assertEqual(page.locator("#ijProgress").inner_text(), "10/10 체크")
            memo = "거실 채광 좋음, 502호 엘리베이터 가까움"
            page.fill("#ijMemoInput", memo)
            ls = json.loads(page.evaluate("localStorage.getItem('naejipcut_imjang_v1')"))
            self.assertEqual(ls["32148"]["memo"], memo)
            self.assertEqual(len(ls["32148"]["ratings"]), 10)

            # ③ 비교·판단 탭
            page.click("#ijTabBtnCompare")
            page.wait_for_selector("#ijPanelCompare:not([hidden])")
            body_text = page.locator("#ijCompareBody").inner_text()
            for needle in ("1곳 비교", "내 현금 30억 기준", "헬리오시티", "현재", "재확인·협상 필요",
                           "필수 주의", "누수 흔적", "90%", "10/10", "27억 6,400만", "48.2%",
                           "결로 좋", "누수 나", "주차 좋", "맞춤", memo, "목록에서 빼기", "비교 요약 복사", DISCLAIMER):
                self.assertIn(needle, body_text, needle)
            page.wait_for_timeout(80)
            opens = [e for e in captured if e.get("event") == "imjang_compare_open"]
            self.assertTrue(opens)
            self.assertEqual(opens[-1]["props"], {"count": 1})
            # 가로 넘침 없음
            self.assertEqual(page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth"), 0)

            # 비교 요약 복사
            page.evaluate(
                """() => {
                  window.__copied = null;
                  Object.defineProperty(navigator, 'clipboard', {
                    configurable: true,
                    value: { writeText: function (t) { window.__copied = t; return Promise.resolve(); } }
                  });
                }"""
            )
            page.click("#ijCompareCopyBtn")
            page.wait_for_function("document.getElementById('ijCompareCopyLabel').textContent === '복사됨!'")
            copied = page.evaluate("window.__copied")
            self.assertTrue(copied.startswith("[내집컷 임장 비교 요약] 1곳"))
            self.assertIn("판정: 재확인·협상 필요", copied)
            self.assertIn("필수 주의: 누수 흔적", copied)
            self.assertIn("메모: " + memo, copied)
            self.assertTrue(copied.endswith(DISCLAIMER))
            page.wait_for_timeout(80)
            copies = [e for e in captured if e.get("event") == "imjang_judge_copy"]
            self.assertEqual(copies[-1]["props"], {"count": 1})

            # 비교표에서 빼기 → 저장·체크 삭제, 버튼 원복, 빈 안내
            page.click('[data-cmp-remove="32148"]')
            page.wait_for_function("document.getElementById('ijCompareBody').innerText.indexOf('아직 비교할 임장 단지가 없어요') !== -1")
            self.assertEqual(page.locator("#ijSaveBtn").inner_text(), "임장 대상으로 담기")
            self.assertIn("③ 비교·판단 (0)", page.locator(".ij-tabs").inner_text())
            self.assertEqual(json.loads(page.evaluate("localStorage.getItem('naejipcut_imjang_v1')")), {})
            page.wait_for_timeout(80)
            saves = [e for e in captured if e.get("event") == "imjang_save"]
            self.assertEqual(saves[-1]["props"], {"action": "remove", "from": "detail"})

            page.click("#ijClose")
            page.wait_for_selector("#imjangBackdrop", state="hidden")
        finally:
            ctx.close()

    def test_detail_compare_layout_360_no_overflow(self):
        seed = {
            "32148": {"saved": True, "ratings": all_good_ratings(), "memo": "거실 채광 좋음", "meta": META_A},
            "50123": {"saved": True, "ratings": {**all_good_ratings(exclude=(5,)), "5": "bad"}, "memo": "누수 냄새, 엘베 멂", "meta": META_B},
        }
        script = "try{localStorage.setItem('naejipcut_imjang_v1', %s);localStorage.setItem('jikno_saved_condition', %s);}catch(e){}" % (
            json.dumps(json.dumps(seed, ensure_ascii=False)),
            json.dumps(json.dumps({"v": 2, "cond": {"cash": 300000}, "savedAt": "2026-12-23T00:00:00Z", "items": {}})),
        )
        for width in (390, 360):
            ctx, page, captured = self._new_page(init_script=script, width=width, height=800)
            try:
                page.goto(self.base + "/apt/32148.html", wait_until="networkidle")
                page.click("#imjangCta")
                page.wait_for_selector("#imjangBackdrop.is-open")
                page.click("#ijTabBtnCompare")
                page.wait_for_selector("#ijPanelCompare:not([hidden])")
                self.assertEqual(page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth"), 0)
                # 시트 헤더·탭·저장 버튼이 가로로 넘치지 않는다
                self.assertLessEqual(
                    page.evaluate("document.getElementById('imjangSheet').scrollWidth - document.getElementById('imjangSheet').clientWidth"), 1)
                text = page.locator("#ijCompareBody").inner_text()
                for needle in ("헬리오시티", "해운대힐스테이트위브", "우선 검토 후보", "재확인·협상 필요",
                               "필수 주의", "누수 흔적", "맞춤", "부족", "거실 채광 좋음", "누수 냄새, 엘베 멂"):
                    self.assertIn(needle, text, (width, needle))
                # 비교표가 화면 안에서 옆으로 넘치지 않고 감싸진다(2개 단지 기준)
                self.assertLessEqual(page.evaluate("document.getElementById('ijCompareBody').scrollWidth - document.getElementById('ijCompareBody').clientWidth"), 1)
            finally:
                ctx.close()

    def test_main_quick_bar_hidden_for_first_time_and_shown_with_saved_items(self):
        # 1) 저장·체크 단지가 없으면 진입 바가 보이지 않는다
        ctx0, page0, _ = self._new_page()
        try:
            page0.goto(self.base + "/", wait_until="domcontentloaded")
            page0.wait_for_function("window.NaejipcutImjangCore && typeof window.NaejipcutImjangCore.syncMainEntry === 'function'", timeout=15000)
            self.assertTrue(page0.evaluate("document.getElementById('imjangQuickBar').hidden"))
            self.assertEqual(page0.evaluate("document.getElementById('imjangQuickBar').offsetParent"), None)
        finally:
            ctx0.close()

        # 2) 담은 단지 2곳(1곳 우선 검토 + 1곳 필수 누수 나쁨) → 진입 바 표시, 비교표 열기
        seed = {
            "32148": {"saved": True, "ratings": all_good_ratings(), "memo": "거실 채광 좋음", "meta": META_A},
            "50123": {"saved": True, "ratings": {**all_good_ratings(exclude=(5,)), "5": "bad"}, "memo": "누수 냄새, 엘베 멂", "meta": META_B},
        }
        script = "try{localStorage.setItem('naejipcut_imjang_v1', %s);localStorage.setItem('jikno_saved_condition', %s);}catch(e){}" % (
            json.dumps(json.dumps(seed, ensure_ascii=False)),
            json.dumps(json.dumps({"v": 2, "cond": {"cash": 300000}, "savedAt": "2026-12-23T00:00:00Z", "items": {}})),
        )
        ctx, page, captured = self._new_page(init_script=script)
        try:
            page.goto(self.base + "/", wait_until="domcontentloaded")
            page.wait_for_function("!document.getElementById('imjangQuickBar').hidden", timeout=15000)
            self.assertIn("담은 단지 2곳", page.locator("#imjangQuickSub").inner_text())
            self.assertEqual(page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth"), 0)

            page.click("#imjangQuickBtn")
            page.wait_for_selector("#ijGlobalBackdrop.is-open")
            self.assertTrue(page.locator("#ijGlobalSheet").is_visible())
            body = page.locator("#ijGlobalCompareBody").inner_text()
            for needle in ("2곳 비교", "내 현금 30억 기준", "헬리오시티", "해운대힐스테이트위브",
                           "우선 검토 후보", "재확인·협상 필요", "필수 주의", "누수 흔적",
                           "맞춤", "부족", "거실 채광 좋음", "누수 냄새, 엘베 멂", "비교 요약 복사", DISCLAIMER):
                self.assertIn(needle, body, needle)
            self.assertEqual(page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth"), 0)
            page.wait_for_timeout(80)
            opens = [e for e in captured if e.get("event") == "imjang_compare_open"]
            self.assertEqual(opens[-1]["props"], {"count": 2})

            # 메인 비교표에서 빼기
            page.click('[data-cmp-remove="50123"]')
            page.wait_for_timeout(100)
            self.assertIn("담은 단지 1곳", page.locator("#imjangQuickSub").inner_text())
            ls = json.loads(page.evaluate("localStorage.getItem('naejipcut_imjang_v1')"))
            self.assertNotIn("50123", ls)
            saves = [e for e in captured if e.get("event") == "imjang_save"]
            self.assertEqual(saves[-1]["props"], {"action": "remove", "from": "main"})
            page.click("#ijGlobalClose")
            page.wait_for_selector("#ijGlobalBackdrop", state="hidden")
        finally:
            ctx.close()

    def test_main_detail_sheet_imjang_save_toggle(self):
        ctx, page, captured = self._new_page()
        try:
            page.goto(self.base + "/", wait_until="domcontentloaded")
            page.wait_for_function("() => typeof isFullLoaded !== 'undefined' && isFullLoaded === true", timeout=30000)
            page.locator(".apt-card").first.click()
            page.wait_for_selector("#sheetBackdrop.open")
            btn = page.locator("#shImjangSaveBtn")
            self.assertTrue(btn.is_visible())
            self.assertEqual(btn.inner_text().strip(), "임장 대상으로 담기")
            cid = page.evaluate("String(currentSheetCid)")
            name = page.locator("#shName").inner_text()
            btn.click()
            self.assertEqual(btn.inner_text().strip(), "임장 목록에 담김 ✓")
            self.assertEqual(btn.get_attribute("aria-pressed"), "true")
            ls = json.loads(page.evaluate("localStorage.getItem('naejipcut_imjang_v1')"))
            self.assertTrue(ls[cid]["saved"])
            self.assertEqual(ls[cid]["meta"]["name"], name)
            self.assertIn("/apt/", ls[cid]["meta"]["url"])
            self.assertTrue(ls[cid]["meta"]["needCash"] > 0)
            # 진입 바가 바로 나타난다
            self.assertFalse(page.evaluate("document.getElementById('imjangQuickBar').hidden"))
            page.wait_for_timeout(80)
            saves = [e for e in captured if e.get("event") == "imjang_save"]
            self.assertEqual(saves[-1]["props"], {"action": "add", "from": "main"})

            # 다시 누르면 해제
            btn.click()
            self.assertEqual(btn.inner_text().strip(), "임장 대상으로 담기")
            ls2 = json.loads(page.evaluate("localStorage.getItem('naejipcut_imjang_v1')"))
            self.assertFalse(ls2[cid].get("saved"))
            self.assertTrue(page.evaluate("document.getElementById('imjangQuickBar').hidden"))
            page.wait_for_timeout(80)
            saves = [e for e in captured if e.get("event") == "imjang_save"]
            self.assertEqual(saves[-1]["props"], {"action": "remove", "from": "main"})
        finally:
            ctx.close()


if __name__ == "__main__":
    unittest.main()
