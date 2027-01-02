"""내집컷 청약 캘린더 검증 — 청약홈 분양정보 수집(scripts/fetch_applyhome.py → dist/applyhome.json) + V2-A 전용 화면.

실행: python3 -m unittest discover -s tests -v  (저장소 루트에서)

- 수집 단위(scripts/fetch_applyhome.py): 키 우선순위(APPLYHOME_API_KEY → MOLIT_API_KEY) · 마스킹 ·
  날짜/금액/면적/지역 파서 · 주택형(models) 정리(최대 8개, 84㎡ 대표가 유지) · 분양가 요약(최소/최대/84㎡/계약금 20%) ·
  APT·무순위 공고 매핑 · 상태(접수중/D-N/발표대기/마감)와 정렬(진행 중·접수 임박 → 최근 공고) ·
  페이징 · 실패·키 미설정 시 기존 파일 보존 + 빈 스키마만 생성 + 키 비노출
- 정적: build_site.py가 dist 재빌드 때 dist/applyhome.json 보존 · V2-A 홈 하단 링크 '청약 캘린더'(첫 방문·재방문 두 벌) ·
  #v2aApplyView 전용 화면(달력/목록 토글 · 유형·지역 칩 · v2aApplyBody · 세부 바텀시트 #v2aApplyModal) ·
  body[data-v2a-view="apply"] 상태 머신 CSS · .github/workflows/fetch_applyhome.yml(매일 08:25 KST + workflow_dispatch)
- 런타임(quickjs): 화면 열기 → applyhome.json 로드 → 월간 달력(오늘 표시·이벤트 점) · 날짜 선택 → 그날 목록 ·
  유형·지역 칩 · 목록 보기 · 카드 탭 → 세부 바텀시트(일정 타임라인·주택형 표·내 현금 비교·원문 새 탭) · 닫기 ·
  달 이동/오늘 · 빈 상태 → 부동산 뉴스 청약·공급 탭 · 실패 → 다시 불러오기
- DOM(Playwright 390×844): 실제 브라우저에서 열기·날짜 선택·카드 탭·ESC 닫기·가로 넘침 0 확인
"""
import json
import os
import re
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS_DIR = os.path.join(REPO_ROOT, "scripts")
for _p in (REPO_ROOT, SCRIPTS_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import build_site as bs  # noqa: E402
import fetch_applyhome as fa  # noqa: E402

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
KST = timezone(timedelta(hours=9))
V2A_JS_START = "/* ── V2A 홈(첫 화면 A안)"
BOOT_START = 'var initQ = new URLSearchParams(location.search).get("q");'


def _read_text(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def _sub_block(html):
    i = html.index("<!-- ── V2A 전용 서브 화면")
    j = html.index("<!-- 상단 딥 네이비 리서치 콘솔 -->")
    return html[i:j]


def _v2a_js(app_js):
    s = app_js.index(V2A_JS_START)
    e = app_js.index(BOOT_START, s)
    return app_js[s:e]


# ════════════════════════════════════════════════════════════════════════
# 1) fetch_applyhome.py 단위 — 파서 · 마스킹 · 매핑 · 가격 계산
# ════════════════════════════════════════════════════════════════════════
APT_DETAIL_ROW = {
    "HOUSE_MANAGE_NO": "2026000547", "PBLANC_NO": "2026000547",
    "HOUSE_NM": "서초 롯데캐슬 아트팰리스", "HOUSE_SECD_NM": "APT",
    "SUBSCRPT_AREA_CODE_NM": "서울", "HSSPLY_ADRES": "서울특별시 서초구 서초동 1448번지",
    "TOT_SUPLY_HSHLDCO": "146",
    "RCRIT_PBLANC_DE": "2026-12-03",
    "SPSPLY_RCEPT_BGNDE": "2026-12-14", "SPSPLY_RCEPT_ENDDE": "2026-12-14",
    "RCEPT_BGNDE": "2026-12-15", "RCEPT_ENDDE": "2026-12-17",
    "GNRL_RNK1_CRSPAREA_RCPTDE": "2026-12-15", "GNRL_RNK1_ETC_GG_RCPTDE": "2026-12-16",
    "GNRL_RNK1_ETC_AREA_RCPTDE": "2026-12-17",
    "GNRL_RNK2_CRSPAREA_RCPTDE": "2026-12-16", "GNRL_RNK2_ETC_AREA_RCPTDE": "2026-12-17",
    "PRZWNER_PRESNATN_DE": "2026-12-23",
    "CNTRCT_CNCLS_BGNDE": "2027-01-04", "CNTRCT_CNCLS_ENDDE": "2027-01-06",
    "MVN_PREARNGE_YM": "202702",
    "PBLANC_URL": "https://www.applyhome.co.kr/ai/aia/selectAPTLttotPblancDetail.do?houseManageNo=2026000547&pblancNo=2026000547",
}

MDL_ROWS = [
    {"HOUSE_MANAGE_NO": "2026000547", "PBLANC_NO": "2026000547", "MODEL_NO": "03", "HOUSE_TY": "084.9904A",
     "SUPLY_AR": "112.4532", "SUPLY_HSHLDCO": "60", "SPSPLY_HSHLDCO": "14", "LTTOT_TOP_AMOUNT": "124,500"},
    {"HOUSE_MANAGE_NO": "2026000547", "PBLANC_NO": "2026000547", "MODEL_NO": "01", "HOUSE_TY": "059.9800A",
     "SUPLY_AR": "82.1000", "SUPLY_HSHLDCO": "32", "SPSPLY_HSHLDCO": "8", "LTTOT_TOP_AMOUNT": "88,350"},
    {"HOUSE_MANAGE_NO": "2026000547", "PBLANC_NO": "2026000547", "MODEL_NO": "05", "HOUSE_TY": "114.9000",
     "SUPLY_AR": "150.2000", "SUPLY_HSHLDCO": "20", "SPSPLY_HSHLDCO": "12", "LTTOT_TOP_AMOUNT": "150000"},
]

REMNDR_ROW = {
    "HOUSE_MANAGE_NO": "2026009001", "PBLANC_NO": "2026009002",
    "HOUSE_NM": "래미안 원베일리 무순위", "HOUSE_SECD_NM": "APT 잔여세대",
    "HSSPLY_ADRES": "서울특별시 서초구 반포동 20-2",
    "TOT_SUPLY_HSHLDCO": "3",
    "RCRIT_PBLANC_DE": "2026-12-29",
    "SPSPLY_RCEPT_BGNDE": "", "SPSPLY_RCEPT_ENDDE": "",
    "SUBSCRPT_RCEPT_BGNDE": "2027-01-04", "SUBSCRPT_RCEPT_ENDDE": "2027-01-04",
    "GNRL_RCEPT_BGNDE": "2027-01-04", "GNRL_RCEPT_ENDDE": "2027-01-04",
    "PRZWNER_PRESNATN_DE": "2027-01-09",
    "CNTRCT_CNCLS_BGNDE": "2027-01-20",
    "MVN_PREARNGE_YM": "202711",
    "PBLANC_URL": "https://www.applyhome.co.kr/ai/aia/selectRemndrLttotPblancDetail.do?houseManageNo=2026009001&pblancNo=2026009002",
}


class FetchApplyhomeUnitTest(unittest.TestCase):
    def test_get_api_key_prefers_applyhome_then_falls_back_to_molit(self):
        self.assertEqual(fa.get_api_key({"APPLYHOME_API_KEY": "a-key", "MOLIT_API_KEY": "m-key"}), ("a-key", "APPLYHOME_API_KEY"))
        self.assertEqual(fa.get_api_key({"MOLIT_API_KEY": "m-key"}), ("m-key", "MOLIT_API_KEY"))
        self.assertEqual(fa.get_api_key({"APPLYHOME_API_KEY": "  ", "MOLIT_API_KEY": " m-key "}), ("m-key", "MOLIT_API_KEY"))
        self.assertEqual(fa.get_api_key({}), ("", ""))

    def test_mask_key_hides_raw_and_urlencoded_key(self):
        key = "abcD+ef/ghi=="
        enc = fa.encoded_key(key)
        msg = "GET %s?serviceKey=%s&page=1 failed for %s" % (fa.API_BASE, enc, key)
        masked = fa.mask_key(msg, key)
        self.assertNotIn(key, masked)
        self.assertNotIn(enc, masked)
        self.assertNotIn("abcD", masked)
        self.assertIn("serviceKey=***", masked)
        # 키가 없어도 serviceKey=... 값은 가린다
        self.assertNotIn("SECRET123", fa.mask_key("http://x?serviceKey=SECRET123&page=1", ""))
        # 키 값이 % 포함(이미 인코딩된 키)이면 그대로 쓰고, 아니면 인코딩한다
        self.assertEqual(fa.encoded_key("abc%2Bdef"), "abc%2Bdef")
        self.assertEqual(fa.encoded_key("abc+def"), "abc%2Bdef")

    def test_build_url_keeps_cond_brackets_and_appends_service_key(self):
        url = fa.build_url(fa.OP_APT_DETAIL, {"page": 1, "perPage": 100, "returnType": "JSON", "cond[RCRIT_PBLANC_DE::GTE]": "2026-11-18"}, "k+y")
        self.assertTrue(url.startswith(fa.API_BASE + "/getAPTLttotPblancDetail?"))
        self.assertIn("cond[RCRIT_PBLANC_DE::GTE]=2026-11-18", url)
        self.assertIn("page=1", url)
        self.assertIn("returnType=JSON", url)
        self.assertTrue(url.endswith("serviceKey=k%2By"))

    def test_parse_date_and_ym_accept_api_formats(self):
        self.assertEqual(fa.parse_date("2026-12-03"), "2026-12-03")
        self.assertEqual(fa.parse_date("20261203"), "2026-12-03")
        self.assertEqual(fa.parse_date("2026.12.3 10:00"), "2026-12-03")
        self.assertIsNone(fa.parse_date(""))
        self.assertIsNone(fa.parse_date("-"))
        self.assertIsNone(fa.parse_date("2026-13-01"))
        self.assertEqual(fa.to_ym("202702"), "2027-02")
        self.assertEqual(fa.to_ym("2027-02-01"), "2027-02")
        self.assertIsNone(fa.to_ym(""))

    def test_parse_money_area_region(self):
        self.assertEqual(fa.to_int("98,500"), 98500)
        self.assertEqual(fa.to_int("124500"), 124500)
        self.assertIsNone(fa.to_int("-"))
        self.assertIsNone(fa.to_int(""))
        self.assertEqual(fa.area_from_house_ty("084.9904A"), 84.9904)
        self.assertEqual(fa.area_from_house_ty("059.9800"), 59.98)
        self.assertIsNone(fa.area_from_house_ty(""))
        self.assertEqual(fa.normalize_region("서울특별시"), "서울")
        self.assertEqual(fa.normalize_region("경기도"), "경기")
        self.assertEqual(fa.normalize_region("부산광역시"), "부산")
        self.assertEqual(fa.normalize_region("", "경기도 성남시 분당구 정자동"), "경기")
        self.assertEqual(fa.normalize_region("", "충청북도 청주시"), "충북")
        self.assertEqual(fa.normalize_region("", "어디인지 모를 주소"), "")
        self.assertEqual(fa.safe_url("https://www.applyhome.co.kr/x"), "https://www.applyhome.co.kr/x")
        self.assertEqual(fa.safe_url("javascript:alert(1)"), "")
        self.assertEqual(fa.safe_url(""), "")

    def test_build_models_and_price_summary(self):
        models = fa.build_models(MDL_ROWS)
        self.assertEqual([m["type"] for m in models], ["059.9800A", "084.9904A", "114.9000"])  # 전용면적 오름차순
        m84 = models[1]
        self.assertEqual(m84["area"], 84.9904)
        self.assertEqual(m84["households"], 74)               # 일반 60 + 특별 14
        self.assertEqual(m84["price_man"], 124500)
        self.assertEqual(m84["deposit20_man"], 24900)         # 계약금 20%
        self.assertEqual(m84["supply_area"], 112.45)
        prices = fa.compute_prices(models)
        self.assertEqual(prices["min_price_man"], 88350)
        self.assertEqual(prices["max_price_man"], 150000)
        self.assertEqual(prices["price84_man"], 124500)      # 80~90㎡ 대표가
        self.assertEqual(prices["deposit20_man"], 24900)     # 84㎡ 대표가의 20%
        # 84㎡가 없으면 계약금은 최고가 기준
        p59 = fa.compute_prices([{"area": 59.9, "price_man": 80000}])
        self.assertIsNone(p59["price84_man"])
        self.assertEqual(p59["deposit20_man"], 16000)
        # 가격이 아예 없으면 모두 None
        none_p = fa.compute_prices([])
        self.assertEqual(none_p, {"min_price_man": None, "max_price_man": None, "price84_man": None, "deposit20_man": None})

    def test_build_models_caps_at_8_and_keeps_84_type(self):
        rows = []
        for i, a in enumerate([49.9, 55.0, 59.9, 66.0, 72.0, 79.0, 84.9, 90.0, 101.0, 114.9, 129.0, 145.0]):
            rows.append({"HOUSE_TY": "%06.2fA" % a, "SUPLY_AR": str(a * 1.3), "SUPLY_HSHLDCO": "10", "SPSPLY_HSHLDCO": "0",
                         "LTTOT_TOP_AMOUNT": str(50000 + i * 1000)})
        models = fa.build_models(rows)
        self.assertEqual(len(models), 8)
        self.assertTrue(any(80.0 <= m["area"] < 90.0 for m in models), [m["area"] for m in models])
        self.assertEqual(models[0]["area"], 49.9)
        self.assertTrue(models[-1]["area"] >= 114.9)

    def test_build_apt_item_maps_all_fields(self):
        it = fa.build_apt_item(APT_DETAIL_ROW, MDL_ROWS)
        self.assertEqual(it["id"], "apt-2026000547-2026000547")
        self.assertEqual(it["kind"], "apt")
        self.assertEqual(it["name"], "서초 롯데캐슬 아트팰리스")
        self.assertEqual(it["region"], "서울")
        self.assertEqual(it["address"], "서울특별시 서초구 서초동 1448번지")
        self.assertEqual(it["total_supply"], 146)
        self.assertEqual(it["notice_date"], "2026-12-03")
        self.assertEqual(it["special_date"], "2026-12-14")
        self.assertEqual(it["rank1_date"], "2026-12-15")
        self.assertEqual(it["rank2_date"], "2026-12-16")
        self.assertEqual(it["end_date"], "2026-12-17")
        self.assertEqual(it["winner_date"], "2026-12-23")
        self.assertEqual(it["contract_start"], "2027-01-04")
        self.assertEqual(it["move_in"], "2027-02")
        self.assertEqual(it["min_price_man"], 88350)
        self.assertEqual(it["max_price_man"], 150000)
        self.assertEqual(it["price84_man"], 124500)
        self.assertEqual(it["deposit20_man"], 24900)
        self.assertEqual(it["url"], APT_DETAIL_ROW["PBLANC_URL"])
        self.assertEqual(len(it["models"]), 3)
        # 계약금 20% 필드가 모델별로 들어간다
        self.assertEqual(it["models"][0]["deposit20_man"], int(round(88350 * 0.2)))
        # 주택형 상세가 없으면 가격은 None (가짜 금액 금지)
        no_mdl = fa.build_apt_item(APT_DETAIL_ROW, [])
        self.assertIsNone(no_mdl["min_price_man"])
        self.assertIsNone(no_mdl["deposit20_man"])
        self.assertEqual(no_mdl["models"], [])

    def test_build_remndr_item_uses_general_receipt_dates(self):
        it = fa.build_remndr_item(REMNDR_ROW)
        self.assertEqual(it["id"], "remndr-2026009001-2026009002")
        self.assertEqual(it["kind"], "remndr")
        self.assertEqual(it["region"], "서울")            # SUBSCRPT_AREA_CODE_NM 없으면 주소에서 읽는다
        self.assertEqual(it["total_supply"], 3)
        self.assertEqual(it["notice_date"], "2026-12-29")
        self.assertIsNone(it["special_date"])
        self.assertEqual(it["rank1_date"], "2027-01-04")
        self.assertEqual(it["end_date"], "2027-01-04")
        self.assertEqual(it["winner_date"], "2027-01-09")
        self.assertEqual(it["contract_start"], "2027-01-20")
        self.assertEqual(it["move_in"], "2027-11")
        self.assertIsNone(it["min_price_man"])
        self.assertIsNone(it["deposit20_man"])
        self.assertEqual(it["models"], [])
        # 비어 있는 행은 버린다
        self.assertIsNone(fa.build_remndr_item({}))

    def test_item_status_and_sort_order(self):
        today = "2027-01-02"
        apt_receiving = {"kind": "apt", "special_date": "2026-12-30", "rank1_date": "2027-01-02", "end_date": "2027-01-03", "winner_date": "2027-01-12"}
        apt_d2 = {"kind": "apt", "special_date": "2027-01-04", "rank1_date": "2027-01-05", "end_date": "2027-01-06", "winner_date": "2027-01-15"}
        apt_d9 = {"kind": "apt", "special_date": "2027-01-11", "rank1_date": "2027-01-12", "end_date": "2027-01-13", "winner_date": "2027-01-23"}
        apt_await = {"kind": "apt", "special_date": "2026-12-21", "rank1_date": "2026-12-22", "end_date": "2026-12-23", "winner_date": "2027-01-05"}
        apt_closed = {"kind": "apt", "special_date": "2026-12-14", "rank1_date": "2026-12-15", "end_date": "2026-12-16", "winner_date": "2026-12-22", "notice_date": "2026-12-08"}
        rem_d3 = {"kind": "remndr", "rank1_date": "2027-01-05", "end_date": "2027-01-05", "winner_date": "2027-01-09"}
        self.assertEqual(fa.item_status(apt_receiving, today), "receiving")
        self.assertEqual(fa.item_status(apt_d2, today), "upcoming")
        self.assertEqual(fa.item_status(apt_await, today), "awaiting")
        self.assertEqual(fa.item_status(apt_closed, today), "closed")
        self.assertEqual(fa.item_status(rem_d3, today), "upcoming")
        self.assertEqual(fa.item_status({}, today), "unknown")
        items = [dict(apt_closed, name="closed"), dict(apt_await, name="await"), dict(apt_d9, name="d9"),
                 dict(apt_d2, name="d2"), dict(apt_receiving, name="recv")]
        order = [it["name"] for it in fa.sort_items(items, today)]
        self.assertEqual(order, ["recv", "d2", "d9", "await", "closed"])

    def test_build_payload_schema_and_sorted(self):
        apt = fa.build_apt_item(APT_DETAIL_ROW, MDL_ROWS)
        rem = fa.build_remndr_item(REMNDR_ROW)
        now = datetime(2027, 1, 2, 8, 25, 0, tzinfo=KST)
        p = fa.build_payload([apt], [rem], now=now)
        self.assertEqual(p["updated_at"], "2027-01-02T08:25:00+09:00")
        self.assertEqual(p["updated_at_label"], "2027-01-02 08:25 KST")
        self.assertEqual(p["source"], "ApplyhomeInfoDetailSvc")
        self.assertEqual(len(p["items"]), 2)
        self.assertTrue(all(it["kind"] in ("apt", "remndr") for it in p["items"]))
        need = ["id", "kind", "name", "region", "address", "total_supply", "notice_date", "special_date", "rank1_date",
                "rank2_date", "end_date", "winner_date", "contract_start", "move_in", "min_price_man", "max_price_man",
                "price84_man", "deposit20_man", "url", "models"]
        for it in p["items"]:
            for k in need:
                self.assertIn(k, it)
        # 2027-01-02 기준: 무순위(1/4 접수)가 D-2, APT는 이미 마감(12/17) → 무순위가 먼저
        self.assertEqual([it["kind"] for it in p["items"]], ["remndr", "apt"])


# ════════════════════════════════════════════════════════════════════════
# 2) collect() · main() — 가짜 HTTP로 페이징·실패 처리·키 비노출
# ════════════════════════════════════════════════════════════════════════
def _json_response(rows, match=None):
    return {"page": 1, "perPage": 100, "totalCount": len(rows), "currentCount": len(rows),
            "matchCount": len(rows) if match is None else match, "data": rows}


def _fake_http_factory(calls, fail_ops=None, mdl_fail=None):
    fail_ops = fail_ops or set()
    mdl_fail = mdl_fail or set()

    def http_get(url, timeout=None):
        calls.append(url)
        if "getAPTLttotPblancDetail" in url:
            if "getAPTLttotPblancDetail" in fail_ops:
                raise RuntimeError("HTTP 500 for " + url)
            return _json_response([APT_DETAIL_ROW])
        if "getAPTLttotPblancMdl" in url:
            if "getAPTLttotPblancMdl" in fail_ops or any(h in url for h in mdl_fail):
                raise RuntimeError("HTTP 500 mdl " + url)
            return _json_response(MDL_ROWS)
        if "getRemndrLttotPblancDetail" in url:
            if "getRemndrLttotPblancDetail" in fail_ops:
                raise RuntimeError("HTTP 500 remndr " + url)
            return _json_response([REMNDR_ROW])
        raise AssertionError("unexpected url " + url[:80])

    return http_get


class FetchApplyhomeCollectTest(unittest.TestCase):
    def test_collect_calls_three_endpoints_with_date_window_and_builds_payload(self):
        calls = []
        logs = []
        env = {"MOLIT_API_KEY": "test+key"}
        payload, warnings = fa.collect(env=env, now=datetime(2027, 1, 2, 8, 25, tzinfo=KST),
                                       http_get=_fake_http_factory(calls), log=logs.append, sleep=lambda s: None)
        self.assertEqual(warnings, [])
        self.assertEqual(len(payload["items"]), 2)
        # 세 오퍼레이션 모두 호출
        joined = "\n".join(calls)
        self.assertIn("/getAPTLttotPblancDetail?", joined)
        self.assertIn("/getAPTLttotPblancMdl?", joined)
        self.assertIn("/getRemndrLttotPblancDetail?", joined)
        # 최근 45일(APT) · 최근 30일(무순위) 조건
        apt_urls = [u for u in calls if "getAPTLttotPblancDetail" in u]
        rem_urls = [u for u in calls if "getRemndrLttotPblancDetail" in u]
        self.assertIn("cond[RCRIT_PBLANC_DE::GTE]=2026-11-18", apt_urls[0])
        self.assertIn("cond[RCRIT_PBLANC_DE::GTE]=2026-12-03", rem_urls[0])
        # 주택형 상세는 공고별 HOUSE_MANAGE_NO·PBLANC_NO 조건
        mdl_urls = [u for u in calls if "getAPTLttotPblancMdl" in u]
        self.assertIn("cond[HOUSE_MANAGE_NO::EQ]=2026000547", mdl_urls[0])
        self.assertIn("cond[PBLANC_NO::EQ]=2026000547", mdl_urls[0])
        # 키는 쿼리로 전달되지만 로그에는 안 찍힌다
        self.assertIn("serviceKey=test%2Bkey", calls[0])
        self.assertFalse(any("test+key" in l or "test%2Bkey" in l for l in logs))
        # 가격 계산이 payload까지 이어진다
        apt = [it for it in payload["items"] if it["kind"] == "apt"][0]
        self.assertEqual(apt["price84_man"], 124500)
        self.assertEqual(apt["deposit20_man"], 24900)
        self.assertEqual(apt["models"][0]["area"], 59.98)

    def test_collect_raises_when_key_missing(self):
        with self.assertRaises(fa.MissingKeyError):
            fa.collect(env={}, http_get=lambda u, t=None: {})

    def test_collect_raises_when_api_fails_and_sanitizes_key(self):
        calls = []
        logs = []
        with self.assertRaises(fa.ApplyhomeError) as cm:
            fa.collect(env={"APPLYHOME_API_KEY": "sup3r+s3cret"}, now=datetime(2027, 1, 2, 8, 25, tzinfo=KST),
                       http_get=_fake_http_factory(calls, fail_ops={"getAPTLttotPblancDetail"}),
                       log=logs.append, sleep=lambda s: None)
        self.assertNotIn("sup3r+s3cret", str(cm.exception))
        self.assertNotIn("sup3r%2Bs3cret", str(cm.exception))
        self.assertIn("***", str(cm.exception))

    def test_collect_keeps_announcement_when_mdl_fails(self):
        calls = []
        logs = []
        payload, warnings = fa.collect(env={"MOLIT_API_KEY": "k"}, now=datetime(2027, 1, 2, 8, 25, tzinfo=KST),
                                       http_get=_fake_http_factory(calls, mdl_fail={"2026000547"}),
                                       log=logs.append, sleep=lambda s: None)
        apt = [it for it in payload["items"] if it["kind"] == "apt"][0]
        self.assertIsNone(apt["price84_man"])          # 가격만 비고 공고는 남는다(가짜 금액 금지)
        self.assertEqual(len(payload["items"]), 2)
        self.assertEqual(len(warnings), 1)
        self.assertTrue(any("주택형 상세 실패" in l for l in logs))

    def test_fetch_rows_pages_until_match_count(self):
        pages = {1: [{"i": 1}, {"i": 2}], 2: [{"i": 3}]}
        seen = []

        def http_get(url, timeout=None):
            seen.append(url)
            pg = int(re.search(r"[?&]page=(\d+)", url).group(1))
            return {"matchCount": 3, "data": pages.get(pg, [])}

        rows = fa.fetch_rows("opX", {}, "k", http_get=http_get, page_size=2, sleep=lambda s: None)
        self.assertEqual([r["i"] for r in rows], [1, 2, 3])
        self.assertEqual(len(seen), 2)
        self.assertIn("page=2", seen[1])

    def test_rows_from_response_handles_api_error_shapes(self):
        with self.assertRaises(fa.ApplyhomeError):
            fa._rows_from_response({"success": False, "error": "service key is not registered"}, "op")
        with self.assertRaises(fa.ApplyhomeError):
            fa._rows_from_response({"OpenAPI_ServiceResponse": {"cmmMsgHeader": {"errMsg": "no key", "returnReasonCode": "30"}}}, "op")
        self.assertEqual(fa._rows_from_response({"data": []}, "op"), [])
        self.assertEqual(fa._rows_from_response({"matchCount": 0}, "op"), [])


class FetchApplyhomeMainTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out = os.path.join(self.tmp.name, "dist", "applyhome.json")

    def tearDown(self):
        self.tmp.cleanup()

    def _clean_env(self):
        return mock.patch.dict(os.environ, {"APPLYHOME_API_KEY": "", "MOLIT_API_KEY": ""}, clear=False)

    def test_missing_key_keeps_existing_file_and_exits_zero(self):
        os.makedirs(os.path.dirname(self.out), exist_ok=True)
        old = json.dumps({"updated_at": "2026-12-31T08:25:00+09:00", "items": [{"id": "old"}]})
        with open(self.out, "w", encoding="utf-8") as f:
            f.write(old)
        with self._clean_env(), mock.patch("sys.stdout"):
            rc = fa.main(["--out", self.out])
        self.assertEqual(rc, 0)
        self.assertEqual(_read_text(self.out), old)  # 기존 파일 유지

    def test_missing_key_without_file_creates_empty_schema_only(self):
        with self._clean_env(), mock.patch("sys.stdout"):
            rc = fa.main(["--out", self.out])
        self.assertEqual(rc, 0)
        self.assertEqual(json.loads(_read_text(self.out)), {"updated_at": None, "items": []})

    def test_failure_keeps_existing_file_exits_zero_and_hides_key(self):
        os.makedirs(os.path.dirname(self.out), exist_ok=True)
        old = json.dumps({"updated_at": None, "items": [{"id": "keep-me"}]})
        with open(self.out, "w", encoding="utf-8") as f:
            f.write(old)
        err = []

        def boom(url, timeout=None):
            raise RuntimeError("network down for " + url)

        env = {"APPLYHOME_API_KEY": "", "MOLIT_API_KEY": "my+secret+key"}
        out_lines = []
        with mock.patch.dict(os.environ, env, clear=False), mock.patch.object(fa, "_http_get_json", side_effect=boom), \
                mock.patch("sys.stderr.write", side_effect=err.append), mock.patch("sys.stdout.write", side_effect=out_lines.append):
            rc = fa.main(["--out", self.out])
        self.assertEqual(rc, 0)
        self.assertEqual(_read_text(self.out), old)
        msg = "".join(err)
        self.assertNotIn("my+secret+key", msg)
        self.assertNotIn("my%2Bsecret%2Bkey", msg)
        self.assertIn("***", msg)

    def test_success_writes_payload_atomically(self):
        payload = {"version": 1, "updated_at": "2027-01-02T08:25:00+09:00", "updated_at_label": "2027-01-02 08:25 KST",
                   "source": "ApplyhomeInfoDetailSvc", "items": [{"id": "apt-1", "kind": "apt", "name": "샘플"}]}
        with self._clean_env():
            with mock.patch.dict(os.environ, {"MOLIT_API_KEY": "k"}, clear=False), \
                    mock.patch.object(fa, "collect", return_value=(payload, [])), mock.patch("sys.stdout"):
                rc = fa.main(["--out", self.out])
        self.assertEqual(rc, 0)
        got = json.loads(_read_text(self.out))
        self.assertEqual(got, payload)
        self.assertFalse(os.path.exists(self.out + ".tmp"))


# ════════════════════════════════════════════════════════════════════════
# 3) 정적 — build_site.py · dist/index.html · 워크플로
# ════════════════════════════════════════════════════════════════════════
class ApplyhomeStaticTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(DIST, "index.html"), encoding="utf-8") as f:
            cls.html = f.read()
        with open(os.path.join(DIST, "app.js"), encoding="utf-8") as f:
            cls.app = f.read()
        with open(os.path.join(REPO_ROOT, "build_site.py"), encoding="utf-8-sig") as f:
            cls.source = f.read()
        cls.sub = _sub_block(cls.html)
        cls.js = _v2a_js(cls.app)

    def test_app_js_matches_dist_and_syntax(self):
        self.assertEqual(self.app, bs.APP_JS_CODE)
        if esprima is not None:
            esprima.parseScript(self.app)

    def test_dist_applyhome_json_is_valid_schema_no_mock(self):
        path = os.path.join(DIST, "applyhome.json")
        self.assertTrue(os.path.exists(path))
        data = json.loads(_read_text(path))
        self.assertIn("updated_at", data)
        self.assertIsInstance(data["items"], list)
        for it in data["items"]:
            self.assertIn(it["kind"], ("apt", "remndr"))
            self.assertTrue(it["id"] and it["name"])
        # 로컬 검증용 목업(스크린샷용 가짜 공고)이 커밋에 섞이지 않았는지
        raw = _read_text(path)
        for fake in ("반포 센트럴 아이파크", "분당 정자 센트라인", "목업"):
            self.assertNotIn(fake, raw)

    def test_build_site_preserves_applyhome_json_across_rebuild(self):
        src = self.source
        read_at = src.index('_applyhome_json_path = os.path.join("dist", "applyhome.json")')
        rmtree_at = src.index('shutil.rmtree("dist")', read_at)
        restore_at = src.index('if _applyhome_json_raw is not None:', rmtree_at)
        self.assertLess(read_at, rmtree_at)
        self.assertLess(rmtree_at, restore_at)
        chunk = src[restore_at:restore_at + 700]
        self.assertIn('"dist/applyhome.json"', chunk)
        self.assertIn("f.write(_applyhome_json_raw)", chunk)
        # 파일이 없던 빌드에서는 빈 스키마만 만든다(가짜 공고 금지)
        self.assertIn('{"updated_at": None, "items": []}', chunk)

    def test_home_footer_has_applyhome_link_in_both_rows(self):
        # 2027-01-02 디자인 피드백 3): 홈 하단 4아이콘 아래 텍스트 링크 → 4×2(8개) 아이콘 그리드
        home = self.html[self.html.index('id="v2aHome"'):self.html.index('id="v2aSub"')]
        dock = home[home.index('<nav class="v2a-dock"'):home.index('</nav>', home.index('<nav class="v2a-dock"'))]
        # 1행 4개(기존 유지) + 2행 4개(관심 단지·임장 체크·청약 캘린더·부동산 뉴스) = 8아이콘
        self.assertEqual(dock.count('<button type="button" class="v2a-d'), 8)
        self.assertEqual(dock.count('<button type="button" class="v2a-d v2a-d2'), 4)
        order = [dock.index(lb) for lb in ("버틸 수 있는 집", "살 수 있는 집", "내 정보 입력", "성적표 카드", "관심 단지", "임장 체크", "청약 캘린더", "부동산 뉴스")]
        self.assertEqual(order, sorted(order))
        self.assertIn('class="v2a-d v2a-d2" onclick="v2aOpenView(\'watch\')">', dock)
        self.assertIn('class="v2a-d v2a-d2" onclick="v2aLink(\'imjang\')">', dock)
        self.assertIn('class="v2a-d v2a-d2 v2a-d2-apply" onclick="v2aOpenView(\'apply\')">', dock)
        self.assertIn('class="v2a-d v2a-d2 v2a-d2-news" onclick="v2aOpenView(\'news\')">', dock)
        # 기존 건의하기는 그리드 바로 아래 작은 링크 1개로 유지
        foot = home[home.index('<footer class="v2a-links">'):home.index("</footer>")]
        self.assertEqual(foot.count('class="v2a-lk v2a-lk-feedback" onclick="v2aOpenView(\'feedback\')">'), 1)
        for block in (self.html, self.source):
            # 2027-01-02: 8카드 높이·폭·아이콘·글자 기준선 통일 — 1행·2행 같은 카드 규격(grid-auto-rows:1fr + 세로 가운데 정렬), 2행 축소 규격 제거
            self.assertIn(".v2a-dock { flex: 0 0 auto; display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); grid-auto-rows: 1fr; gap: 6px 7px; }", block)
            self.assertIn("justify-content: center; gap: 7px; width: 100%; height: 100%; min-width: 0;", block)
            self.assertNotIn(".v2a-d2 .v2a-ico { width: 30px", block)
            self.assertNotIn(".v2a-d2 { gap: 3px; padding: 5px 2px 4px;", block)
            self.assertIn(".v2a-lk.v2a-lk-feedback { display: inline-flex; align-items: center; justify-content: center;", block)
        t = {"verdict_key": "risk", "verdict_txt": "위험", "sale_short": "5.8억", "net_man": 520,
             "pmt": 199, "mgmt": 60, "remain": 261, "pct": 38, "note": "n", "anchor": None}
        built = bs.build_v2a_home_html(10, t)
        self.assertEqual(built.count('<button type="button" class="v2a-d v2a-d2'), 4)
        self.assertEqual(built.count("class=\"v2a-lk v2a-lk-feedback\" onclick=\"v2aOpenView('feedback')\">"), 1)

    def test_apply_view_markup(self):
        sub = self.sub
        self.assertEqual(sub.count('id="v2aApplyView"'), 1)
        self.assertIn('<section class="v2a-view" id="v2aApplyView" aria-label="청약 캘린더">', sub)
        view = sub[sub.index('id="v2aApplyView"'):sub.index("</section>", sub.index('id="v2aApplyView"'))]
        # 보기 전환 토글(달력 기본 · 목록)
        self.assertIn('<div class="v2a-ap-modes" role="group" aria-label="보기 전환">', view)
        self.assertIn('class="v2a-ap-mode on" id="v2aApplyMode_btn_cal" aria-pressed="true" onclick="v2aApplySetMode(\'cal\')">달력</button>', view)
        self.assertIn('class="v2a-ap-mode" id="v2aApplyMode_btn_list" aria-pressed="false" onclick="v2aApplySetMode(\'list\')">목록</button>', view)
        # 유형 칩 4개 · 지역 칩 4개
        for kind, label in [("all", "전체"), ("apt", "APT 분양"), ("remndr", "무순위(줍줍)"), ("soon", "접수 임박·진행")]:
            self.assertIn('id="v2aApplyKind_%s"' % kind, view)
            self.assertIn("onclick=\"v2aApplySetKind('%s')\">%s</button>" % (kind, label), view)
        for reg, label in [("ALL", "전체"), ("SEOUL", "서울"), ("METRO", "경기·인천"), ("LOCAL", "지방")]:
            self.assertIn('id="v2aApplyRegion_%s"' % reg, view)
            self.assertIn("onclick=\"v2aApplySetRegion('%s')\">%s</button>" % (reg, label), view)
        self.assertIn('id="v2aApplyBody"', view)
        self.assertIn('id="v2aApplyUpdated"', view)
        # 세부 바텀시트 모달
        self.assertEqual(sub.count('id="v2aApplyModal"'), 1)
        modal = sub[sub.index('id="v2aApplyModal"'):sub.index("id=\"v2aApplySheetBody\"")]
        self.assertIn('role="dialog" aria-modal="true" aria-labelledby="v2aApplySheetTitle"', modal)
        self.assertIn('class="v2a-apm-bd" onclick="v2aApplyCloseDetail()"', modal)
        self.assertIn('class="v2a-apm-x" onclick="v2aApplyCloseDetail()" aria-label="닫기"', modal)
        self.assertIn('hidden role="dialog"', modal[:120])
        # 새 마크업 이모지 없음(↗ → ‹ › × 만 사용)
        for bad in ("🔗", "⭐", "⚖️", "🔥", "✨", "💡", "🚀", "📰", "📅", "📆"):
            self.assertNotIn(bad, sub, bad)

    def test_apply_view_state_machine_css(self):
        html = self.html
        self.assertIn('body.v2a-on[data-v2a-view="apply"] #v2aSub { display: block; }', html)
        self.assertIn('body.v2a-on[data-v2a-view="apply"] #v2aHome { display: none !important; }', html)
        self.assertIn('body[data-v2a-view="apply"] #v2aApplyView { display: block; }', html)
        for rule in [".v2a-ap-cal {", ".v2a-ap-day {", ".v2a-ap-day.is-sel {", ".v2a-ap-day.is-today {", ".v2a-ap-dot.is-special { background: #D97706; }",
                     ".v2a-ap-dot.is-rank1 { background: #C2410C; }", ".v2a-ap-dot.is-remndr { background: #15803D; }",
                     ".v2a-ap-dot.is-winner { background: #0F172A; }", ".v2a-ap-card {", ".v2a-ap-btn-orig {", ".v2a-ap-btn-judge {",
                     ".v2a-apm {", ".v2a-apm-sh {", ".v2a-ap-tbl {", ".v2a-ap-tl-i {", ".v2a-apm-cash {",
                     # 2027-01-02 디자인 시각화: 가로 스텝퍼 + 세로 연결 타임라인 카드
                     ".v2a-ap-stpcard {", ".v2a-ap-stp {", ".v2a-ap-stp-i {", ".v2a-ap-stp-dot {", ".v2a-ap-stp-i.is-next .v2a-ap-stp-dot {",
                     ".v2a-ap-stp-i.is-today .v2a-ap-stp-dot {", ".v2a-ap-tl-i.is-next .v2a-ap-tl-dot {", ".v2a-ap-tl-card {", ".v2a-ap-tl-b.is-dd {"]:
            self.assertIn(rule, html)
        # 2027-01-02 디자인 피드백 1): 배지·칩·달력 칸 위아래 정중앙 정렬 교정 규칙
        for rule in [".v2a-ap-badge { flex: 0 0 auto; display: inline-flex; align-items: center; justify-content: center; height: 21px; padding: 2.5px 7px 0;",
                     ".v2a-ap-stat { flex: 0 0 auto; display: inline-flex; align-items: center; justify-content: center; height: 21px; padding: 2.5px 7px 0;",
                     ".v2a-ap-mode { display: inline-flex; align-items: center; justify-content: center; height: 36px;",
                     ".v2a-ap-chip { flex: 0 0 auto; display: inline-flex; align-items: center; justify-content: center; height: 32px;",
                     ".v2a-ap-nav { flex: 0 0 auto; display: inline-flex; align-items: center; justify-content: center; height: 34px;",
                     ".v2a-ap-today { flex: 0 0 auto; display: inline-flex; align-items: center; justify-content: center; height: 34px;",
                     ".v2a-ap-wd span { display: flex; align-items: center; justify-content: center; height: 22px;",
                     ".v2a-ap-day { position: relative; display: flex; flex-direction: column; align-items: center; justify-content: center;",
                     ".v2a-ap-dnum { display: inline-flex; align-items: center; justify-content: center; width: 22px; height: 22px; padding-top: 2px;",
                     ".v2a-ap-dcnt { position: absolute; right: 1px; top: 1px; display: inline-flex; align-items: center; justify-content: center;"]:
            self.assertIn(rule, html)
        # 날짜 칸 최소 높이 44px 이상
        m = re.search(r"\.v2a-ap-day \{[^}]*min-height: (\d+)px", html)
        self.assertIsNotNone(m)
        self.assertGreaterEqual(int(m.group(1)), 44)
        self.assertIn('apply: "청약 캘린더"', self.app)

    def test_js_contract_strings_and_safe_external_links(self):
        js = self.js
        for needle in [
            'var V2A_APPLY_URL = "/applyhome.json";',
            'var V2A_APPLY_MODE = "cal";',
            "function v2aRenderApply()",
            "function v2aApplyReset()",
            "function v2aApplyLoad(force)",
            "function v2aApplyApply(data)",
            "function v2aApplyFail()",
            "function v2aApplyReload()",
            "function v2aApplySetMode(mode)",
            "function v2aApplySetKind(kind)",
            "function v2aApplySetRegion(reg)",
            "function v2aApplySelectDay(date)",
            "function v2aApplyMonthShift(delta)",
            "function v2aApplyGoToday()",
            "function v2aApplyStatus(it, today)",
            "function v2aApplyEvents(it)",
            "function v2aApplyCardHtml(it, today)",
            "function v2aApplyCalHtml(list, today)",
            "function v2aApplyListHtml(list, today)",
            "function v2aApplySheetHtml(it, today)",
            "function v2aApplyOpenDetail(id)",
            "function v2aApplyCloseDetail()",
            "function v2aApplyCashMan()",
            "function v2aApplyCashInfo(it, cashMan)",
            'fetch(V2A_APPLY_URL, { cache: "no-store" })',
            'if (view === "signal" || view === "apply")',
            'else if (view === "apply") v2aRenderApply();',
            'if (view === "apply") { v2aApplyReset(); }',
            "if (view !== \"apply\") v2aApplyCloseDetail();",
            "내 현금 컷 확인하기 →",
            "내 조건 10초 판정",
            "모집공고 원문 ↗",
            "청약 일정이 아직 비어 있어요",
            "청약 일정을 불러오지 못했어요",
            "다시 불러오기",
            "부동산 뉴스 청약·공급 보기 →",
            "특공", "1순위", "무순위", "발표",
            "내 현금 ", "으로 계약금 여유", " 부족",
        ]:
            self.assertIn(needle, js, needle)
        # 원문 링크는 새 탭 + noopener noreferrer, http(s)만
        self.assertIn("target=\\\"_blank\\\" rel=\\\"noopener noreferrer\\\">모집공고 원문 ↗</a>", js.replace('target="_blank" rel="noopener noreferrer">모집공고 원문 ↗</a>', 'target=\\"_blank\\" rel=\\"noopener noreferrer\\">모집공고 원문 ↗</a>'))
        self.assertIn("target=\"_blank\" rel=\"noopener noreferrer\"", js)
        self.assertIn("function v2aApplySafeUrl(u) { u = String(u == null ? \"\" : u); return /^https?:\\/\\//i.test(u) ? u : \"\"; }", js)
        for bad in ("🔗", "⭐", "⚖️", "🔥", "✨", "💡", "🚀", "📰", "📅"):
            self.assertNotIn(bad, js, bad)

    def test_github_workflow_daily_0825_kst_and_dispatch(self):
        wf_path = os.path.join(REPO_ROOT, ".github", "workflows", "fetch_applyhome.yml")
        if not os.path.exists(wf_path):
            # GitHub App 토큰에 workflows 쓰기 권한이 없어 워크플로 파일은 PR에 함께 올리지 못했다(별도 추가 필요).
            # 사용자가 .github/workflows/fetch_applyhome.yml 을 추가하면 이 테스트가 그때부터 내용을 검사한다.
            self.skipTest(".github/workflows/fetch_applyhome.yml 미커밋 — workflows 권한 제한으로 별도 추가 대기")
        with open(wf_path, encoding="utf-8") as f:
            wf = f.read()
        # 매일 08:25 KST = UTC 23:25 → cron '25 23 * * *'
        self.assertIn("cron: '25 23 * * *'", wf)
        self.assertEqual((23 + 9) % 24, 8)
        self.assertIn("workflow_dispatch:", wf)
        self.assertIn("APPLYHOME_API_KEY: ${{ secrets.APPLYHOME_API_KEY }}", wf)
        self.assertIn("MOLIT_API_KEY: ${{ secrets.MOLIT_API_KEY }}", wf)
        self.assertIn("python scripts/fetch_applyhome.py --out dist/applyhome.json", wf)
        self.assertIn("git add dist/applyhome.json", wf)
        self.assertIn("contents: write", wf)
        self.assertNotIn("pip install", wf)  # 표준 라이브러리만
        self.assertNotIn("merge", wf.lower())


# ════════════════════════════════════════════════════════════════════════
# 4) 런타임(quickjs) — 실제 V2A JS로 청약 캘린더 동작 검증
# ════════════════════════════════════════════════════════════════════════
APPLY_HARNESS_HEAD = r'''
var __out = {};
var __fetchCalls = [];
var __fetchMode = "ok";     // ok | http500 | throw
var __applyPayload = null;
var __newsPayload = null;
var __histBacks = 0, __histPushes = 0, __histReplaces = 0;
var __winListeners = [];
var __toasts = [];
var __savedCond = null;
var __cashInputValue = "";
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
  this._cls = cls;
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
function __cashEl(id) { var e = __mk(id); if (id === "cashNum" && e.value === "") e.value = __cashInputValue; return e; }
var __bodyAttr = {};
var __bodyCls = {};
var document = {
  body: {
    classList: { add: function (c) { __bodyCls[c] = true; }, remove: function (c) { __bodyCls[c] = false; }, toggle: function (c, on) { if (on === undefined) on = !__bodyCls[c]; __bodyCls[c] = !!on; return !!__bodyCls[c]; }, contains: function (c) { return !!__bodyCls[c]; } },
    setAttribute: function (k, v) { __bodyAttr[k] = String(v); },
    getAttribute: function (k) { return Object.prototype.hasOwnProperty.call(__bodyAttr, k) ? __bodyAttr[k] : null; }
  },
  getElementById: function (id) { return __cashEl(id); },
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
  DATA_DATE: "2027.01.02", history: __hist, location: { href: "https://x/" },
  radarTrack: function (ev) { __tracked.push(ev); },
  scrollTo: function () {},
  addEventListener: function (ev, fn) { if (ev === "popstate") __winListeners.push(fn); }
};
var __tracked = [];
var ROWS = [], ROW_MAP = new Map();
var isFullLoaded = false, isLiteLoaded = true;
var hasFilterQuery = false, needsOwnConditionLanding = false, initQ = null;
var __ls = {};
var localStorage = {
  getItem: function (k) { return Object.prototype.hasOwnProperty.call(__ls, k) ? __ls[k] : null; },
  setItem: function (k, v) { __ls[k] = String(v); }
};
function sanitizeCond(c) { c = c || {}; return { mode: c.mode === "GAP" ? "GAP" : "LIVE", reg: c.reg || "ALL", cash: Number(c.cash) || 0, houses: c.houses || 1, first: c.first ? 1 : 0, inc: Number(c.inc) || 0, goal: c.goal || "MAX", hh300: c.hh300 !== 0, net: Number(c.net) || 0, sggs: [] }; }
function condKey(c) { c = sanitizeCond(c); return [c.mode, c.reg, c.cash, c.houses, c.first, c.inc, c.goal, c.hh300 ? 1 : 0, c.net].join("|"); }
var curMode = "LIVE", curRegion = "ALL", curCash = 20000, curIncome = 10000, curHouses = 1, curFirstHome = 0, curNetMonthly = 0, curSggs = [];
function currentCond() { return sanitizeCond({ mode: curMode, reg: curRegion, cash: curCash, houses: curHouses, first: curFirstHome, inc: curIncome, goal: "MAX", hh300: true, net: curNetMonthly }); }
function withCond(cond, fn) { return fn(); }
function matchRegion(d, reg) { return true; }
function passCoreFilters(d, cond) { return true; }
function calcRealBurden(d, mode) { return d.req; }
function calcStressInfo(d) { return { hasLoan: true, m4: d.m4 }; }
function estimateNetMonthlyMan(a) { return a ? Math.round(a * 0.78 / 12) : 0; }
function fmtEok(m) { return String(m); }
function fmtHhCount(hh) { return hh + "세대"; }
function cleanStr(s) { return String(s || ""); }
function shortCashText(v) { return v + "만"; }
function shortIncomeText(v) { return "연봉 " + v; }
function filterSggLabel(sggs) { return ""; }
function getSavedCondition() { return __savedCond; }
function compareSavedCondition() { return null; }
function applyCondToCurrent(c) {}
function setFilterCollapsed(v) {}
function renderAll() {}
function renderFlexCard() {}
function saveMyCondition() { return true; }
function collapseFilterPanel() { return true; }
function openSheet(cid) {}
function showAppToast(m) { __toasts.push(m); }
function shareOrCopyLink() {}
function buildConditionLinkForCond(c) { return ""; }
function buildConditionSummaryBase(c) { return ""; }
function clampCashValue(v) { return v; }
function getFavs() { return []; }
function updateFavBadge() {}
function buildFeedbackContext() { return ""; }
function getFeedbackAnon() { return ""; }
function escHtml(s) { return String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;").replace(/'/g, "&#39;"); }
function __FakeP(val, isErr) { this.val = val; this.isErr = !!isErr; }
__FakeP.prototype.then = function (fn) {
  if (this.isErr) return this;
  try { return new __FakeP(fn(this.val), false); } catch (e) { return new __FakeP(e, true); }
};
__FakeP.prototype.catch = function (fn) {
  if (this.isErr) { try { fn(this.val); } catch (e) { __out.catchErr = String(e); } }
  return this;
};
function fetch(url, opts) {
  __fetchCalls.push({ url: url, opts: opts });
  if (__fetchMode === "throw") throw new Error("network down");
  var ok = __fetchMode !== "http500";
  var payload = (String(url).indexOf("news.json") !== -1) ? __newsPayload : __applyPayload;
  return new __FakeP({ ok: ok, json: function () { return payload; } }, false);
}
'''


def _run_apply(body_js, payload=None, fetch_mode="ok", saved_cond=None, cash_value=""):
    if quickjs is None:
        raise unittest.SkipTest("quickjs 패키지가 없어 실행 테스트를 건너뜁니다")
    ctx = quickjs.Context()
    ctx.eval(APPLY_HARNESS_HEAD)
    ctx.eval("var __retryPayload = " + json.dumps(_sample_apply_payload(), ensure_ascii=False) + ";")
    ctx.eval("__applyPayload = " + json.dumps(payload, ensure_ascii=False) + ";")
    ctx.eval("__newsPayload = " + json.dumps({"version": 1, "updatedAt": "2027-01-02T08:20:00+09:00", "items": [], "blog": []}, ensure_ascii=False) + ";")
    ctx.eval("__fetchMode = " + json.dumps(fetch_mode) + ";")
    ctx.eval("__savedCond = " + json.dumps(saved_cond, ensure_ascii=False) + ";")
    ctx.eval("__cashInputValue = " + json.dumps(cash_value) + ";")
    ctx.eval(_v2a_js(bs.APP_JS_CODE))
    ctx.eval("V2A_ON = true; document.body.classList.add('v2a-on'); V2A_VIEW = 'home'; V2A_APPLY_TODAY = '2027-01-02';")
    ctx.eval(body_js)
    return json.loads(ctx.eval("JSON.stringify(__out)"))


def _apt(pid, name, region, dates, total=100, prices=None, models=None, url="https://www.applyhome.co.kr/x"):
    prices = prices or {}
    return {
        "id": "apt-" + pid, "kind": "apt", "name": name, "region": region,
        "address": region + " 어딘가", "total_supply": total,
        "notice_date": dates.get("notice"), "special_date": dates.get("special"), "rank1_date": dates.get("rank1"),
        "rank2_date": dates.get("rank2"), "end_date": dates.get("end"), "winner_date": dates.get("winner"),
        "contract_start": dates.get("contract"), "move_in": dates.get("move_in", "2028-02"),
        "min_price_man": prices.get("min"), "max_price_man": prices.get("max"), "price84_man": prices.get("p84"),
        "deposit20_man": prices.get("dep"), "url": url, "models": models if models is not None else [],
    }


def _sample_apply_payload():
    items = [
        _apt("1001", "테스트 아파트 A", "서울",
             {"notice": "2026-12-28", "special": "2027-01-04", "rank1": "2027-01-05", "rank2": "2027-01-06",
              "end": "2027-01-06", "winner": "2027-01-15", "contract": "2027-01-25"},
             total=250, prices={"min": 178000, "max": 295000, "p84": 245000, "dep": 49000},
             models=[{"type": "059.9800A", "area": 59.98, "supply_area": 82.1, "households": 80, "price_man": 178000, "deposit20_man": 35600},
                     {"type": "084.9900A", "area": 84.99, "supply_area": 112.4, "households": 90, "price_man": 245000, "deposit20_man": 49000}]),
        _apt("1002", "테스트 아파트 B", "경기",
             {"notice": "2026-12-26", "special": "2027-01-04", "rank1": "2027-01-05", "end": "2027-01-05", "winner": "2027-01-16"},
             total=520, prices={"min": 98000, "max": 158000, "p84": 132000, "dep": 26400}),
        {"id": "remndr-1003", "kind": "remndr", "name": "테스트 무순위 C", "region": "서울", "address": "서울 어딘가",
         "total_supply": 3, "notice_date": "2026-12-29", "special_date": None, "rank1_date": "2027-01-04", "rank2_date": None,
         "end_date": "2027-01-04", "winner_date": "2027-01-09", "contract_start": "2027-01-20", "move_in": "2027-11",
         "min_price_man": None, "max_price_man": None, "price84_man": None, "deposit20_man": None,
         "url": "https://www.applyhome.co.kr/y", "models": []},
        _apt("1004", "접수중 아파트 D", "서울",
             {"notice": "2026-12-22", "special": "2026-12-30", "rank1": "2027-01-02", "end": "2027-01-03", "winner": "2027-01-12"},
             total=312, prices={"min": 123000, "max": 189000, "p84": 153000, "dep": 30600}),
        _apt("1005", "발표대기 아파트 E", "부산",
             {"notice": "2026-12-15", "special": "2026-12-21", "rank1": "2026-12-22", "end": "2026-12-23", "winner": "2027-01-05"},
             total=180, prices={"min": 160000, "max": 260000, "p84": 210000, "dep": 42000}),
        _apt("1006", "마감 아파트 F", "대구",
             {"notice": "2026-12-08", "special": "2026-12-14", "rank1": "2026-12-15", "end": "2026-12-16", "winner": "2026-12-22"},
             total=283, prices={"min": 88000, "max": 131000, "p84": 108000, "dep": 21600}),
        _apt("1007", "D-5 아파트 G", "인천",
             {"notice": "2026-12-30", "special": "2027-01-07", "rank1": "2027-01-08", "end": "2027-01-11", "winner": "2027-01-19"},
             total=420, prices={"min": 78000, "max": 142000, "p84": 116000, "dep": 23200}),
    ]
    return {"version": 1, "updated_at": "2027-01-02T08:25:00+09:00", "updated_at_label": "2027-01-02 08:25 KST",
            "source": "ApplyhomeInfoDetailSvc", "items": items}


@unittest.skipIf(quickjs is None, "quickjs 없음")
class ApplyhomeRuntimeTest(unittest.TestCase):
    def test_open_view_loads_json_and_renders_calendar_today_and_selected_day(self):
        out = _run_apply(r'''
          v2aOpenView("apply");
          __out.view = { view: V2A_VIEW, attr: __bodyAttr["data-v2a-view"], title: __mk("v2aSubTitle").textContent,
                         subHidden: __mk("v2aSub").hidden, state: __v2aApply.state, mode: V2A_APPLY_MODE };
          __out.fetch = __fetchCalls.filter(function (c) { return c.url === "/applyhome.json"; });
          __out.updated = __mk("v2aApplyUpdated").textContent;
          var html = __mk("v2aApplyBody").innerHTML;
          __out.html = html.slice(0, 4000);
          __out.has = {
            cal: html.indexOf("v2a-ap-cal") !== -1,
            ym: html.indexOf("2027년 1월") !== -1,
            wd: html.indexOf("v2a-ap-wd") !== -1,
            legend: html.indexOf("v2a-ap-legend") !== -1 && html.indexOf("특공") !== -1 && html.indexOf("발표") !== -1,
            selHead: html.indexOf("1월 2일(토) 청약 <b>1건</b>") !== -1,
            todayCell: html.indexOf('data-date="2027-01-02"') !== -1,
            ev0104: html.indexOf('data-date="2027-01-04"') !== -1,
            noCal: html.indexOf("v2a-ap-grid") === -1
          };
          var gridHtml = html.split('class="v2a-ap-legend"')[0];
          __out.dots = {
            special: (gridHtml.match(/v2a-ap-dot is-special/g) || []).length,
            rank1: (gridHtml.match(/v2a-ap-dot is-rank1/g) || []).length,
            remndr: (gridHtml.match(/v2a-ap-dot is-remndr/g) || []).length,
            winner: (gridHtml.match(/v2a-ap-dot is-winner/g) || []).length
          };
          __out.day01_04 = html.slice(html.indexOf('data-date="2027-01-04"') - 120, html.indexOf('data-date="2027-01-04"') + 260);
          __out.cards = (html.match(/class="v2a-ap-card"/g) || []).length;
          __out.todayCls = html.indexOf('v2a-ap-day is-sat has-ev is-today is-sel" data-date="2027-01-02"') !== -1;
        ''', payload=_sample_apply_payload())
        self.assertEqual(out["view"], {"view": "apply", "attr": "apply", "title": "청약 캘린더", "subHidden": False, "state": "ready", "mode": "cal"})
        self.assertEqual(len(out["fetch"]), 1)
        self.assertEqual(out["fetch"][0]["url"], "/applyhome.json")
        self.assertEqual(out["fetch"][0]["opts"], {"cache": "no-store"})
        self.assertEqual(out["updated"], "1월 2일 08:25 KST 갱신")
        for k in ("cal", "ym", "wd", "legend", "selHead", "todayCell", "ev0104"):
            self.assertTrue(out["has"][k], k)
        self.assertFalse(out["has"]["noCal"])
        self.assertTrue(out["todayCls"], out["html"][:500])
        # 4종 이벤트 점이 모두 그려진다(특공·1순위·무순위·발표) — 범례 제외, 날짜 칸 안의 점만
        self.assertEqual(out["dots"], {"special": 2, "rank1": 3, "remndr": 1, "winner": 6})
        self.assertEqual(out["cards"], 1)  # 오늘(1/2)은 접수중 아파트 D 1건

    def test_select_day_updates_list_to_three_cards(self):
        out = _run_apply(r'''
          v2aOpenView("apply");
          v2aApplySelectDay("2027-01-04");
          var html = __mk("v2aApplyBody").innerHTML;
          __out.sel = V2A_APPLY_SEL;
          __out.head = (html.match(/id="v2aApplySelHead">([^<]*(?:<b>[^<]*<\/b>)?[^<]*)</) || [])[1] || "";
          __out.cards = (html.match(/class="v2a-ap-card"/g) || []).length;
          __out.names = ["테스트 아파트 A", "테스트 아파트 B", "테스트 무순위 C"].filter(function (n) { return html.indexOf(n) !== -1; });
          __out.hasRemndrBadge = html.indexOf("v2a-ap-b-remndr") !== -1;
          __out.hasAptBadge = html.indexOf("v2a-ap-b-apt") !== -1;
          __out.hasDday = html.indexOf(">D-2<") !== -1;
          __out.selPressed = html.indexOf('data-date="2027-01-04"') !== -1 && html.indexOf('aria-pressed="true"') !== -1;
          __out.orig = html.indexOf('target="_blank" rel="noopener noreferrer" onclick="event.stopPropagation()">모집공고 원문 ↗</a>') !== -1;
          __out.judge = html.indexOf('v2aApplyJudge()">내 조건 10초 판정</button>') !== -1;
        ''', payload=_sample_apply_payload())
        self.assertEqual(out["sel"], "2027-01-04")
        self.assertEqual(out["head"], "1월 4일(월) 청약 <b>3건</b>")
        self.assertEqual(out["cards"], 3)
        self.assertEqual(len(out["names"]), 3)
        self.assertTrue(out["hasRemndrBadge"] and out["hasAptBadge"])
        self.assertTrue(out["hasDday"])
        self.assertTrue(out["orig"] and out["judge"])

    def test_kind_and_region_chips_filter_calendar_and_list(self):
        out = _run_apply(r'''
          v2aOpenView("apply");
          __out.calAll = (__mk("v2aApplyBody").innerHTML.match(/has-ev/g) || []).length;
          v2aApplySetKind("remndr");
          var hr = __mk("v2aApplyBody").innerHTML;
          var hrGrid = hr.split('class="v2a-ap-legend"')[0];
          __out.calRemndr = { hasEv: (hr.match(/has-ev/g) || []).length,
                              remndrDots: (hrGrid.match(/v2a-ap-dot is-remndr/g) || []).length,
                              specialDots: (hrGrid.match(/v2a-ap-dot is-special/g) || []).length,
                              chipOn: __mk("v2aApplyKind_remndr")._cls["on"] === true, chipAll: __mk("v2aApplyKind_all")._cls["on"] === true };
          v2aApplySetKind("all");
          v2aApplySetRegion("LOCAL");
          __out.calLocal = (__mk("v2aApplyBody").innerHTML.match(/has-ev/g) || []).length;
          v2aApplySelectDay("2027-01-04");
          var hl = __mk("v2aApplyBody").innerHTML;
          __out.calLocal0104 = { cards: (hl.match(/class="v2a-ap-card"/g) || []).length, empty: hl.indexOf("이 날은 청약 일정이 없어요") !== -1 };
          v2aApplySetRegion("ALL");
          v2aApplySetMode("list");
          __out.listAll = (__mk("v2aApplyBody").innerHTML.match(/class="v2a-ap-card"/g) || []).length;
          __out.remndr = (function () { v2aApplySetKind("remndr"); var h = __mk("v2aApplyBody").innerHTML;
            return { cards: (h.match(/class="v2a-ap-card"/g) || []).length, name: h.indexOf("테스트 무순위 C") !== -1, badge: h.indexOf("v2a-ap-b-remndr") !== -1 }; })();
          __out.apt = (function () { v2aApplySetKind("apt"); return (__mk("v2aApplyBody").innerHTML.match(/class="v2a-ap-card"/g) || []).length; })();
          __out.soon = (function () { v2aApplySetKind("soon"); var h = __mk("v2aApplyBody").innerHTML;
            return { cards: (h.match(/class="v2a-ap-card"/g) || []).length, hasClosed: h.indexOf("마감 아파트 F") !== -1, hasAwait: h.indexOf("발표대기 아파트 E") !== -1,
                     hasRecv: h.indexOf("접수중 아파트 D") !== -1, hasD5: h.indexOf("D-5 아파트 G") !== -1, noCal: h.indexOf("v2a-ap-grid") === -1, mode: V2A_APPLY_MODE }; })();
          __out.regions = (function () {
            v2aApplySetKind("all"); v2aApplySetRegion("SEOUL"); var a = (__mk("v2aApplyBody").innerHTML.match(/class="v2a-ap-card"/g) || []).length;
            v2aApplySetRegion("METRO"); var b = __mk("v2aApplyBody").innerHTML;
            v2aApplySetRegion("LOCAL"); var c = (__mk("v2aApplyBody").innerHTML.match(/class="v2a-ap-card"/g) || []).length;
            v2aApplySetRegion("BOGUS"); var d = V2A_APPLY_REGION;
            return { seoul: a, metro: (b.match(/class="v2a-ap-card"/g) || []).length,
                     metroNames: ["테스트 아파트 B", "D-5 아파트 G"].filter(function (n) { return b.indexOf(n) !== -1; }), local: c, bogus: d };
          })();
          __out.nomatch = (function () {
            v2aApplySetKind("remndr"); v2aApplySetRegion("LOCAL");
            var h = __mk("v2aApplyBody").innerHTML;
            return { cards: (h.match(/class="v2a-ap-card"/g) || []).length, msg: h.indexOf("조건에 맞는 청약이 없어요") !== -1, btn: h.indexOf("v2aApplyClearFilter()") !== -1 };
          })();
          __out.clear = (function () { v2aApplyClearFilter(); return { kind: V2A_APPLY_KIND, region: V2A_APPLY_REGION, cards: (__mk("v2aApplyBody").innerHTML.match(/class="v2a-ap-card"/g) || []).length }; })();
        ''', payload=_sample_apply_payload())
        self.assertEqual(out["calAll"], 10)                  # 1월 이벤트 있는 날 10개
        self.assertEqual(out["calRemndr"]["hasEv"], 2)        # 무순위만 → 1/4(접수) · 1/9(발표)
        self.assertEqual(out["calRemndr"]["remndrDots"], 1)
        self.assertEqual(out["calRemndr"]["specialDots"], 0)
        self.assertTrue(out["calRemndr"]["chipOn"] and not out["calRemndr"]["chipAll"])
        self.assertEqual(out["calLocal"], 1)                   # 지방(부산·대구) → 1/5 발표 1일
        self.assertEqual(out["calLocal0104"], {"cards": 0, "empty": True})
        self.assertEqual(out["listAll"], 7)
        self.assertEqual(out["remndr"], {"cards": 1, "name": True, "badge": True})
        self.assertEqual(out["apt"], 6)
        self.assertEqual(out["soon"]["cards"], 5)             # 접수중 D + D-7 이내 A·B·C(무순위)·G
        self.assertTrue(out["soon"]["noCal"] and out["soon"]["mode"] == "list")
        self.assertTrue(out["soon"]["hasRecv"] and out["soon"]["hasD5"])
        self.assertFalse(out["soon"]["hasClosed"] or out["soon"]["hasAwait"])
        self.assertEqual(out["regions"]["seoul"], 3)
        self.assertEqual(out["regions"]["metro"], 2)
        self.assertEqual(len(out["regions"]["metroNames"]), 2)
        self.assertEqual(out["regions"]["local"], 2)
        self.assertEqual(out["regions"]["bogus"], "ALL")
        self.assertEqual(out["nomatch"]["cards"], 0)
        self.assertTrue(out["nomatch"]["msg"] and out["nomatch"]["btn"])
        self.assertEqual(out["clear"], {"kind": "all", "region": "ALL", "cards": 7})

    def test_list_mode_lists_all_and_shows_statuses(self):
        out = _run_apply(r'''
          v2aOpenView("apply");
          v2aApplySetMode("list");
          var h = __mk("v2aApplyBody").innerHTML;
          __out.mode = V2A_APPLY_MODE;
          __out.cards = (h.match(/class="v2a-ap-card"/g) || []).length;
          __out.statuses = [];
          var re = /v2a-ap-stat (v2a-ap-st-[a-z]+)">([^<]+)</g, m;
          while ((m = re.exec(h))) __out.statuses.push(m[1] + ":" + m[2]);
          __out.meta = (h.match(/class="v2a-ap-listmeta"><b>([^<]+)<\/b>/) || [])[1] || "";
          __out.noCal = h.indexOf("v2a-ap-cal") === -1;
          __out.chipListOn = __mk("v2aApplyMode_btn_list")._cls["on"] === true;
          __out.chipCalOn = __mk("v2aApplyMode_btn_cal")._cls["on"] === true;
        ''', payload=_sample_apply_payload())
        self.assertEqual(out["mode"], "list")
        self.assertEqual(out["cards"], 7)
        self.assertTrue(out["noCal"])
        self.assertEqual(out["meta"], "청약 공고 7건")
        self.assertTrue(out["chipListOn"] and not out["chipCalOn"])
        st = out["statuses"]
        self.assertIn("v2a-ap-st-receiving:접수중", st)
        self.assertIn("v2a-ap-st-upcoming:D-2", st)
        self.assertIn("v2a-ap-st-upcoming:D-5", st)
        self.assertIn("v2a-ap-st-awaiting:발표대기", st)
        self.assertIn("v2a-ap-st-closed:마감", st)

    def test_detail_sheet_opens_with_timeline_table_cash_and_actions(self):
        out = _run_apply(r'''
          v2aOpenView("apply");
          v2aApplySelectDay("2027-01-04");
          __out.before = __mk("v2aApplyModal").hidden;
          v2aApplyOpenDetail("apt-1001");
          __out.after = __mk("v2aApplyModal").hidden;
          __out.detail = V2A_APPLY_DETAIL;
          var h = __mk("v2aApplySheetBody").innerHTML;
          __out.html = h;
          __out.has = {
            badge: h.indexOf("v2a-ap-b-apt") !== -1 && h.indexOf("D-2") !== -1,
            title: h.indexOf('id="v2aApplySheetTitle">테스트 아파트 A</h3>') !== -1,
            meta: h.indexOf("총 공급 250세대") !== -1 && h.indexOf("입주 예정 2028.02") !== -1,
            addr: h.indexOf("서울 어딘가") !== -1,
            tlCount: (h.match(/class="v2a-ap-tl-i/g) || []).length,
            tlSpecial: h.indexOf("특공") !== -1 && h.indexOf("2027.01.04 (월)") !== -1,
            tlWinner: h.indexOf("당첨 발표") !== -1 && h.indexOf("2027.01.15 (금)") !== -1,
            tlContract: h.indexOf("계약 시작") !== -1 && h.indexOf("2027.01.25 (월)") !== -1,
            rows: (h.match(/<tr><td>/g) || []).length,
            model84: h.indexOf("84.99㎡") !== -1 && h.indexOf("245000") === -1,
            cashShort: h.indexOf("계약금") !== -1 && h.indexOf("부족") !== -1,
            noLink: h.indexOf("내 현금 컷 확인하기 →") === -1,
            orig: h.indexOf('target="_blank" rel="noopener noreferrer">모집공고 원문 ↗</a>') !== -1,
            judge: h.indexOf('onclick="v2aApplyJudge()">내 조건 10초 판정</button>') !== -1
          };
          __out.overflow = __bodyCls["v2a-apm-open"] === true;
          v2aApplyCloseDetail();
          __out.closed = __mk("v2aApplyModal").hidden === true && V2A_APPLY_DETAIL === "" && !__bodyCls["v2a-apm-open"];
          // 없는 id 는 아무 일도 일어나지 않는다
          v2aApplyOpenDetail("nope");
          __out.unknown = __mk("v2aApplyModal").hidden === true;
        ''', payload=_sample_apply_payload(), cash_value="20000")
        self.assertFalse(out["after"])
        self.assertEqual(out["detail"], "apt-1001")
        h = out["has"]
        self.assertTrue(h["badge"] and h["title"] and h["meta"] and h["addr"])
        self.assertEqual(h["tlCount"], 7)          # 공고일·특공·1순위·2순위·접수 마감·당첨 발표·계약 시작
        self.assertTrue(h["tlSpecial"] and h["tlWinner"] and h["tlContract"])
        self.assertEqual(h["rows"], 2)             # 주택형 2개
        self.assertTrue(h["model84"])
        self.assertTrue(h["cashShort"])
        self.assertTrue(h["noLink"])   # 현금이 있으면 시트에 '내 현금 컷 확인하기' 링크가 없다
        self.assertTrue(h["orig"] and h["judge"])
        self.assertTrue(out["overflow"])
        self.assertTrue(out["closed"])
        self.assertTrue(out["unknown"])
        # 원문 링크 href 는 http(s)만 — javascript: 는 무시
        self.assertIn('href="https://www.applyhome.co.kr/x"', out["html"])

    def test_cash_compare_ok_when_saved_cash_covers_deposit(self):
        out = _run_apply(r'''
          v2aOpenView("apply");
          v2aApplyOpenDetail("apt-1001");
          var h = __mk("v2aApplySheetBody").innerHTML;
          __out.ok = h.indexOf("으로 계약금 여유") !== -1 && h.indexOf("is-ok") !== -1;
          __out.card = (function () { v2aApplyCloseDetail(); v2aApplySelectDay("2027-01-04"); var c = __mk("v2aApplyBody").innerHTML; return c.indexOf("내 현금 " + "6" + "억으로 계약금 여유") !== -1; })();
          __out.noShort = h.indexOf("부족") === -1;
        ''', payload=_sample_apply_payload(), saved_cond={"cond": {"cash": 60000, "inc": 6000}})
        self.assertTrue(out["ok"])
        self.assertTrue(out["noShort"])
        self.assertTrue(out["card"])

    def test_no_cash_shows_link_to_cash_cut(self):
        out = _run_apply(r'''
          v2aOpenView("apply");
          v2aApplySelectDay("2027-01-04");
          __out.cash = v2aApplyCashMan();
          var c = __mk("v2aApplyBody").innerHTML;
          __out.cardLink = c.indexOf("v2a-ap-cashlink") !== -1 && c.indexOf("내 현금 컷 확인하기 →") !== -1;
          v2aApplyOpenDetail("apt-1001");
          var h = __mk("v2aApplySheetBody").innerHTML;
          __out.sheetLink = h.indexOf("v2aApplyCashCta()") !== -1 && h.indexOf("내 현금 컷 확인하기 →") !== -1;
          // 비어 있는 공고(무순위, 가격 없음)는 '내 현금 컷 확인하기' 링크 + 분양가 안내 문구
          v2aApplyOpenDetail("remndr-1003");
          var r = __mk("v2aApplySheetBody").innerHTML;
          __out.remndrNoPrice = r.indexOf("분양가 정보는 공고문에서 확인해 주세요") !== -1 && r.indexOf("무순위") !== -1;
          __out.remndrSteps = (r.match(/class="v2a-ap-tl-i/g) || []).length;
          __out.remndrNoTable = r.indexOf("v2a-ap-tbl") === -1;
        ''', payload=_sample_apply_payload(), cash_value="")
        self.assertEqual(out["cash"], 0)
        self.assertTrue(out["cardLink"])
        self.assertTrue(out["sheetLink"])
        self.assertTrue(out["remndrNoPrice"])
        self.assertEqual(out["remndrSteps"], 5)   # 공고일·접수 시작·접수 마감·당첨 발표·계약 시작(특공·1·2순위 없음)
        self.assertTrue(out["remndrNoTable"])

    def test_detail_sheet_schedule_stepper_and_timeline_states(self):
        # 2027-01-02 디자인 피드백 2): '일정' 시각화 — 가로 스텝퍼(오늘 기준 완료·다음·예정) + 세로 타임라인 카드(다음/오늘 칩·D-N)
        out = _run_apply(r'''
          v2aOpenView("apply");
          function __plan() {
            var h = __mk("v2aApplySheetBody").innerHTML;
            function all(re) { return (h.match(re) || []).length; }
            return {
              stDone: all(/v2a-ap-stp-i is-done/g),
              stNext: all(/v2a-ap-stp-i is-next/g),
              stToday: all(/v2a-ap-stp-i is-today/g),
              stUpcoming: all(/v2a-ap-stp-i is-upcoming/g),
              stAll: all(/class="v2a-ap-stp-i /g),
              tlDone: all(/v2a-ap-tl-i is-done/g),
              tlNext: all(/v2a-ap-tl-i is-next/g),
              tlToday: all(/v2a-ap-tl-i is-today/g),
              tlUpcoming: all(/v2a-ap-tl-i is-upcoming/g),
              tlDots: all(/v2a-ap-tl-dot/g),
              stpDots: all(/v2a-ap-stp-dot/g),
              nextChip: h.indexOf('v2a-ap-tl-b is-next">다음</span>') !== -1,
              todayChip: h.indexOf('v2a-ap-tl-b is-today">오늘</span>') !== -1,
              ddChip: (h.match(/v2a-ap-tl-b is-dd">D-\d+<\/span>/) || [""])[0],
              nowPill: (h.match(/class="v2a-ap-stp-now (is-[a-z]+)">/) || [])[1] || "",
              nowHtml: (h.match(/class="v2a-ap-stp-now is-[a-z]+">(.*?)<\/span><\/div>/) || [])[1] || "",
              stages: Array.from(h.matchAll(/v2a-ap-stp-k">([^<]+)</g)).map(function (m) { return m[1]; }),
              stpCard: h.indexOf("v2a-ap-stpcard") !== -1,
              checkSvg: h.indexOf('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3.4"') !== -1
            };
          }
          // 1) APT — 오늘(1/2) 기준 공고 완료 · 다음 특공 D-2 · 나머지 예정
          v2aApplyOpenDetail("apt-1001");
          __out.apt = __plan();
          // 2) 무순위 — 4단계 스텝퍼(공고→접수→발표→계약), 5단계 타임라인
          v2aApplyOpenDetail("remndr-1003");
          __out.remndr = __plan();
          // 3) 오늘이 1순위 접수일(1/2)인 공고 — 오늘 노드 + 다음 노드 공존
          v2aApplyOpenDetail("apt-1004");
          __out.today = __plan();
          // 4) 모든 일정이 지난 공고 — 전부 완료
          v2aApplyOpenDetail("apt-1006");
          __out.closed = __plan();
        ''', payload=_sample_apply_payload())
        a = out["apt"]
        self.assertTrue(a["stpCard"] and a["checkSvg"])
        self.assertEqual(a["stages"], ["공고", "특공", "1순위", "발표", "계약"])
        self.assertEqual((a["stDone"], a["stNext"], a["stToday"], a["stUpcoming"], a["stAll"]), (1, 1, 0, 3, 5))
        self.assertEqual((a["tlDone"], a["tlNext"], a["tlToday"], a["tlUpcoming"]), (1, 1, 0, 5))
        self.assertEqual((a["stpDots"], a["tlDots"]), (5, 7))
        self.assertTrue(a["nextChip"] and not a["todayChip"])
        self.assertEqual(a["ddChip"], 'v2a-ap-tl-b is-dd">D-2</span>')
        self.assertEqual(a["nowPill"], "is-next")
        self.assertIn("<b>특공</b>", a["nowHtml"])
        self.assertIn("<i>D-2</i>", a["nowHtml"])
        r = out["remndr"]
        self.assertEqual(r["stages"], ["공고", "접수", "발표", "계약"])
        self.assertEqual((r["stDone"], r["stNext"], r["stAll"]), (1, 1, 4))
        self.assertEqual((r["tlDone"], r["tlNext"], r["tlUpcoming"], r["tlDots"]), (1, 1, 3, 5))
        t = out["today"]
        self.assertEqual(t["stages"], ["공고", "특공", "1순위", "발표"])   # 계약일 없는 공고 → 계약 단계 제외
        self.assertEqual((t["stDone"], t["stToday"], t["stNext"], t["stAll"]), (2, 1, 1, 4))
        self.assertEqual((t["tlDone"], t["tlToday"], t["tlNext"]), (2, 1, 1))
        self.assertTrue(t["todayChip"] and t["nextChip"])
        self.assertEqual(t["nowPill"], "is-today")
        c = out["closed"]
        self.assertEqual((c["stDone"], c["stNext"], c["stAll"]), (4, 0, 4))
        self.assertEqual((c["tlDone"], c["tlNext"], c["tlDots"]), (5, 0, 5))
        self.assertEqual(c["nowPill"], "is-done")
        self.assertIn("모든 일정 지남", c["nowHtml"])

    def test_month_shift_today_button_and_auto_select(self):
        out = _run_apply(r'''
          v2aOpenView("apply");
          __out.start = { ym: V2A_APPLY_YM, sel: V2A_APPLY_SEL };
          v2aApplyMonthShift(1);
          __out.next = { ym: V2A_APPLY_YM, sel: V2A_APPLY_SEL, title: (__mk("v2aApplyBody").innerHTML.match(/id="v2aApplyYm">([^<]+)</) || [])[1] || "" };
          v2aApplyMonthShift(-1);
          __out.back = { ym: V2A_APPLY_YM, sel: V2A_APPLY_SEL };
          // 1월로 돌아왔을 때는 오늘이 있는 달이라 오늘(1/2)이 선택된다
          v2aApplyMonthShift(2);
          v2aApplyGoToday();
          __out.today = { ym: V2A_APPLY_YM, sel: V2A_APPLY_SEL, head: (__mk("v2aApplyBody").innerHTML.match(/id="v2aApplySelHead">([^<]*(?:<b>[^<]*<\/b>)?[^<]*)</) || [])[1] || "" };
        ''', payload=_sample_apply_payload())
        self.assertEqual(out["start"], {"ym": "2027-01", "sel": "2027-01-02"})
        self.assertEqual(out["next"]["ym"], "2027-02")
        self.assertEqual(out["next"]["title"], "2027년 2월")
        self.assertEqual(out["next"]["sel"], "2027-02-01")  # 2월엔 일정이 없어 1일 선택
        self.assertEqual(out["back"]["ym"], "2027-01")
        self.assertEqual(out["today"], {"ym": "2027-01", "sel": "2027-01-02", "head": "1월 2일(토) 청약 <b>1건</b>"})

    def test_empty_state_and_news_supply_button(self):
        out = _run_apply(r'''
          v2aOpenView("apply");
          var h = __mk("v2aApplyBody").innerHTML;
          __out.empty = { msg: h.indexOf("청약 일정이 아직 비어 있어요") !== -1, btn: h.indexOf("v2aApplyOpenNewsSupply()") !== -1,
                          text: h.indexOf("부동산 뉴스 청약·공급 보기 →") !== -1, noCal: h.indexOf("v2a-ap-cal") === -1 };
          __out.updated = __mk("v2aApplyUpdated").textContent;
          v2aApplyOpenNewsSupply();
          __out.news = { view: V2A_VIEW, cat: V2A_NEWS_CAT };
        ''', payload={"updated_at": None, "items": []})
        self.assertTrue(out["empty"]["msg"] and out["empty"]["btn"] and out["empty"]["text"] and out["empty"]["noCal"])
        self.assertEqual(out["updated"], "갱신 시각 없음")
        self.assertEqual(out["news"], {"view": "news", "cat": "supply"})

    def test_network_failure_shows_error_and_reload_retries(self):
        out = _run_apply(r'''
          v2aOpenView("apply");
          __out.err = { state: __v2aApply.state, msg: __mk("v2aApplyBody").innerHTML.indexOf("청약 일정을 불러오지 못했어요") !== -1,
                        retry: __mk("v2aApplyBody").innerHTML.indexOf("v2aApplyReload()") !== -1, upd: __mk("v2aApplyUpdated").textContent };
          __out.calls1 = __fetchCalls.length;
          __fetchMode = "ok"; __applyPayload = __retryPayload;
          v2aApplyReload();
          __out.after = { state: __v2aApply.state, calls: __fetchCalls.length, cal: __mk("v2aApplyBody").innerHTML.indexOf("v2a-ap-cal") !== -1 };
        ''', payload=None, fetch_mode="http500")
        self.assertEqual(out["err"]["state"], "error")
        self.assertTrue(out["err"]["msg"] and out["err"]["retry"])
        self.assertEqual(out["err"]["upd"], "자동 수집 연결 안 됨")
        self.assertEqual(out["calls1"], 1)

    def test_invalid_payload_fails_safely_and_unsafe_url_is_dropped(self):
        out = _run_apply(r'''
          v2aOpenView("apply");
          __out.state1 = __v2aApply.state;
          v2aApplyApply({ items: "not-array" });
          __out.state2 = __v2aApply.state;
          __out.badHtml = __mk("v2aApplyBody").innerHTML.indexOf("청약 일정을 불러오지 못했어요") !== -1;
          // 안전하지 않은 url(javascript:)은 링크를 만들지 않는다
          v2aApplyApply({ updated_at: null, items: [ { id: "x1", kind: "apt", name: "위험 링크 아파트", region: "서울", total_supply: 10,
              notice_date: "2026-12-30", special_date: "2027-01-02", rank1_date: "2027-01-02", end_date: "2027-01-03", winner_date: "2027-01-10",
              move_in: "2028-01", min_price_man: 50000, max_price_man: 50000, price84_man: 50000, deposit20_man: 10000,
              url: "javascript:alert(1)", models: [] } ] });
          v2aApplyOpenDetail("x1");
          var h = __mk("v2aApplySheetBody").innerHTML;
          __out.noBadHref = h.indexOf("javascript:") === -1 && h.indexOf("모집공고 원문 ↗") === -1 && h.indexOf("<a ") === -1;
          __out.hasJudge = h.indexOf("내 조건 10초 판정") !== -1;
          __out.rangeOnly = h.indexOf("분양가 5억") !== -1 && h.indexOf("v2a-ap-tbl") === -1;
        ''', payload={"bogus": True})
        self.assertEqual(out["state1"], "error")
        self.assertEqual(out["state2"], "error")
        self.assertTrue(out["badHtml"])
        self.assertTrue(out["noBadHref"])
        self.assertTrue(out["hasJudge"])
        self.assertTrue(out["rangeOnly"])

    def test_back_to_home_closes_detail_and_reopen_keeps_data(self):
        out = _run_apply(r'''
          v2aOpenView("apply");
          v2aApplyOpenDetail("apt-1001");
          __out.open = __mk("v2aApplyModal").hidden === false;
          v2aGoHome();
          __out.home = { view: V2A_VIEW, attr: __bodyAttr["data-v2a-view"], modalHidden: __mk("v2aApplyModal").hidden === true, subHidden: __mk("v2aSub").hidden === true };
          __out.callsAfterHome = __fetchCalls.filter(function (c) { return c.url === "/applyhome.json"; }).length;
          v2aOpenView("apply");
          __out.reopen = { view: V2A_VIEW, mode: V2A_APPLY_MODE, kind: V2A_APPLY_KIND, region: V2A_APPLY_REGION, sel: V2A_APPLY_SEL,
                           state: __v2aApply.state, calls: __fetchCalls.filter(function (c) { return c.url === "/applyhome.json"; }).length,
                           cal: __mk("v2aApplyBody").innerHTML.indexOf("v2a-ap-cal") !== -1 };
        ''', payload=_sample_apply_payload())
        self.assertTrue(out["open"])
        self.assertEqual(out["home"], {"view": "home", "attr": "home", "modalHidden": True, "subHidden": True})
        self.assertEqual(out["callsAfterHome"], 1)   # 다시 열어도 캐시 재사용(재요청 없음)
        self.assertEqual(out["reopen"]["mode"], "cal")
        self.assertEqual(out["reopen"]["kind"], "all")
        self.assertEqual(out["reopen"]["region"], "ALL")
        self.assertEqual(out["reopen"]["sel"], "2027-01-02")
        self.assertTrue(out["reopen"]["cal"])
        self.assertEqual(out["reopen"]["calls"], 1)

    def test_judge_closes_sheet_and_opens_input_view(self):
        out = _run_apply(r'''
          v2aOpenView("apply");
          v2aApplyOpenDetail("apt-1001");
          v2aApplyJudge();
          __out.view = V2A_VIEW;
          __out.modalHidden = __mk("v2aApplyModal").hidden === true;
          __out.tracked = __tracked.slice(-1)[0] || "";
        ''', payload=_sample_apply_payload())
        self.assertEqual(out["view"], "input")
        self.assertTrue(out["modalHidden"])
        self.assertEqual(out["tracked"], "input_start")


# ════════════════════════════════════════════════════════════════════════
# 5) DOM(Playwright 390×844) — 실제 브라우저에서 열기·날짜 선택·상세·ESC·넘침 0
# ════════════════════════════════════════════════════════════════════════
# ════════════════════════════════════════════════════════════════════════
# 4-2) 오늘의 변동 바에 임박 청약 1건 같이 표시 (applyhome.json D-day)
# ════════════════════════════════════════════════════════════════════════
class ApplyhomeChipStaticTest(unittest.TestCase):
    """홈 '오늘의 변동' 바 — 기존 마크업은 그대로 두고, applyhome.json 이 오면 뒤에 임박 청약 1건을 덧붙인다."""

    @classmethod
    def setUpClass(cls):
        with open(os.path.join(DIST, "index.html"), encoding="utf-8") as f:
            cls.index = f.read()
        with open(os.path.join(REPO_ROOT, "build_site.py"), encoding="utf-8-sig") as f:
            cls.source = f.read()

    def test_chip_markup_unchanged_and_applyhome_is_display_only(self):
        home = self.index
        self.assertIn('class="v2a-tday" id="v2aChgChip" onclick="v2aOpenView(\'changes\')" aria-label="오늘의 변동 보기"', home)
        # 임박 청약은 표시만 — 바 전체 탭은 기존대로 '오늘의 변동' 화면 하나
        self.assertNotIn("event.stopPropagation();v2aOpenView(\'apply\')", home)
        self.assertIn('class="v2a-tday-t v2a-only-first">매일 08:30 시세 갱신</span>', home)
        self.assertIn(".v2a-tday-ap { color: #9A3E24; font-weight: 800; }", home)

    def test_chip_js_contract(self):
        for needle in [
            "function v2aApplyShortName(name)",
            "function v2aApplySoonPick(data, today)",
            "function v2aApplySoonLabel(p, short)",
            "function v2aApplySoonBoot()",
            "function v2aApplySoonFetch()",
            "function v2aChgApplySync()",
            "function v2aChgApplyFit(el, base, apFull, apShort, apCount)",
            'var V2A_APPLY_URL = "/applyhome.json";',
        ]:
            self.assertIn(needle, bs.APP_JS_CODE, needle)
        # 홈 부트에서 조용히 받아 오고, 청약 화면이 이미 받아 둔 데이터는 다시 요청하지 않는다
        self.assertIn("try { v2aApplySoonBoot(); } catch (eSoonBoot) {}", bs.APP_JS_CODE)
        self.assertIn('if (__v2aApply.state === "ready" && __v2aApply.data) { st.data = __v2aApply.data;', bs.APP_JS_CODE)
        self.assertIn('if (__v2aApply.state === "idle") { __v2aApply.data = data; __v2aApply.state = "ready"; }', bs.APP_JS_CODE)


@unittest.skipIf(quickjs is None, "quickjs 없음")
class ApplyhomeChipRuntimeTest(unittest.TestCase):
    def test_nearest_upcoming_and_receiving_and_empty(self):
        out = _run_apply(r'''
          __bodyCls["v2a-returning"] = true;
          __v2aChgBaseRet = "새로 가능 +2";
          v2aApplySoonBoot();          // setTimeout 스텁이라 예약만 된다
          __out.boot = __v2aApplySoon.state;
          v2aApplySoonFetch();         // 가짜 fetch 가 같은 틱에 응답
          v2aChgApplySync();
          __out.state = __v2aApplySoon.state;
          __out.pick = v2aApplySoonPick(__v2aApplySoon.data, "2027-01-02");
          __out.html = __mk("v2aChgRetTxt").innerHTML;
          __out.upcoming = v2aApplySoonLabel(v2aApplySoonPick(__v2aApplySoon.data, "2027-01-02"), false);
          __out.short = v2aApplySoonLabel(v2aApplySoonPick(__v2aApplySoon.data, "2027-01-02"), true);
          __out.name = v2aApplyShortName("디에이치 반포124");
          __out.nameLong = v2aApplyShortName("고양창릉지구 S-2블록 공공분양주택(본청약)");
          // 임박 건이 하나도 없으면 기존 문구 그대로
          __v2aApplySoon.data = { updated_at: null, items: [ { id: "old", kind: "apt", name: "마감 아파트", region: "서울", total_supply: 10,
              notice_date: "2026-12-01", special_date: "2026-12-02", rank1_date: "2026-12-03", end_date: "2026-12-04", winner_date: "2026-12-10", models: [] } ] };
          __v2aApplySoon.state = "ready";
          v2aChgApplySync();
          __out.noneHtml = __mk("v2aChgRetTxt").innerHTML;
          __out.noneText = __mk("v2aChgRetTxt").textContent;
        ''', payload=_sample_apply_payload())
        self.assertEqual(out["boot"], "idle")
        self.assertEqual(out["state"], "ready")
        self.assertEqual(out["pick"]["kind"], "upcoming")
        self.assertEqual(out["pick"]["dday"], 2)
        self.assertIn("청약 D-2", out["upcoming"])
        self.assertEqual(out["short"], "청약 D-2")
        self.assertIn("v2a-tday-ap", out["html"])
        self.assertIn("새로 가능 +2", out["html"])
        self.assertIn("청약 D-2", out["html"])
        self.assertEqual(out["name"], "반포124")
        self.assertLessEqual(len(out["nameLong"]), 8)
        self.assertEqual(out["noneText"], "새로 가능 +2")
        self.assertNotIn("청약", out["noneText"])

    def test_fetch_failure_keeps_old_label(self):
        out = _run_apply(r'''
          __bodyCls["v2a-returning"] = true;
          __v2aChgBaseRet = "새로 가능 +2";
          v2aApplySoonFetch();
          v2aChgApplySync();
          __out.state = __v2aApplySoon.state;
          __out.text = __mk("v2aChgRetTxt").textContent;
          __out.html = __mk("v2aChgRetTxt").innerHTML;
        ''', payload=None, fetch_mode="http500")
        self.assertEqual(out["state"], "error")
        self.assertEqual(out["text"], "새로 가능 +2")
        self.assertNotIn("v2a-tday-ap", out["html"])


@unittest.skipIf(sync_playwright is None, "playwright 없음")
class ApplyhomeDomTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import functools
        import http.server
        import socketserver
        import threading

        class Quiet(http.server.SimpleHTTPRequestHandler):
            def log_message(self, *a):
                pass

        class Server(socketserver.ThreadingMixIn, http.server.HTTPServer):
            allow_reuse_address = True
            daemon_threads = True

        cls.httpd = Server(("127.0.0.1", 0), functools.partial(Quiet, directory=DIST))
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch()
        cls.payload = json.dumps(_sample_apply_payload(), ensure_ascii=False)

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def _open(self):
        ctx = self.browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True, locale="ko-KR")
        page = ctx.new_page()
        errs = []
        page.on("pageerror", lambda e: errs.append(str(e)))
        page.route("**/api/event", lambda r: r.fulfill(status=202, content_type="application/json", body='{"stored":true}'))
        page.route("**/api/auth/providers", lambda r: r.fulfill(status=200, content_type="application/json", body='{"configured":false}'))
        page.route("**/api/me/**", lambda r: r.fulfill(status=401, content_type="application/json", body="{}"))
        page.route("**/applyhome.json", lambda r: r.fulfill(status=200, content_type="application/json", body=self.payload))
        page.goto("http://127.0.0.1:%d/index.html" % self.port, wait_until="load")
        page.wait_for_function("document.body.classList.contains('v2a-on') && typeof ROWS !== 'undefined' && ROWS.length > 0", timeout=30000)
        return ctx, page, errs

    def test_footer_link_opens_calendar_select_day_and_detail_sheet(self):
        ctx, page, errs = self._open()
        # 홈 하단 4×2 아이콘 그리드: 390·360 모두 두 줄(1행 4 + 2행 4) · 라벨 한 줄 · 가로 넘침 0, 그리드 아래 제보 링크
        for w, h in ((390, 844), (360, 800)):
            page.set_viewport_size({"width": w, "height": h})
            page.wait_for_timeout(220)
            info = page.evaluate("""() => {
              const dock = document.querySelector('.v2a-dock');
              const btns = Array.from(dock.querySelectorAll('.v2a-d'));
              const tops = btns.map(b => Math.round(b.getBoundingClientRect().top));
              const rows = Array.from(new Set(tops));
              const labels = btns.map(b => { const l = b.querySelector('.v2a-lb'); const r = l.getBoundingClientRect(); return { t: l.textContent.trim(), h: Math.round(r.height), sw: l.scrollWidth, cw: l.clientWidth }; });
              const geom = btns.map(b => { const br = b.getBoundingClientRect(), ico = b.querySelector('.v2a-ico'), lb = b.querySelector('.v2a-lb');
                const ir = ico.getBoundingClientRect(), lr = lb.getBoundingClientRect();
                return { w: +br.width.toFixed(2), h: +br.height.toFixed(2), icoW: +ir.width.toFixed(2), icoH: +ir.height.toFixed(2),
                  icoTop: +(ir.top - br.top).toFixed(2), lbTop: +(lr.top - br.top).toFixed(2), fs: getComputedStyle(lb).fontSize };
              });
              const badge = btns[3].querySelector('.v2a-unlock');
              const dr = dock.getBoundingClientRect();
              const ask = document.querySelector('.v2a-links .v2a-lk-feedback');
              const ar = ask.getBoundingClientRect();
              // 오늘의 변동 바 — applyhome.json 의 임박 청약 1건이 함께 보이고, 1줄(말줄임·넘침 0)인지
              const bar = document.querySelector('.v2a-tday');
              const tEl = document.querySelector('#v2aChgRetTxt');
              const rr = document.createRange(); rr.selectNodeContents(tEl);
              const trs = Array.from(rr.getClientRects()).filter(x => x.width > 0);
              const textW = trs.length ? (Math.max.apply(null, trs.map(x => x.right)) - Math.min.apply(null, trs.map(x => x.left))) : 0;
              const chip = { txt: bar.innerText.replace(/\\s+/g, ' ').trim(), ap: (bar.querySelector('.v2a-tday-ap') || {}).textContent || null,
                             tW: +textW.toFixed(2), tCw: tEl.clientWidth, barH: Math.round(bar.getBoundingClientRect().height),
                             sw: bar.scrollWidth, cw: bar.clientWidth };
              return { n: btns.length, rows: rows.length, rowCounts: rows.map(t => tops.filter(x => x === t).length),
                       onePerRow: rows.length === 2 && rows.every(t => tops.filter(x => x === t).length === 4), geom,
                       badgePos: badge ? getComputedStyle(badge).position : null,
                       labels, chip, dockBottom: dr.bottom, askTop: ar.top, askBottom: ar.bottom, askText: ask.textContent.trim(),
                       docW: document.documentElement.scrollWidth, vw: innerWidth, vh: innerHeight };
            }""")
            self.assertEqual(info["n"], 8, w)
            self.assertTrue(info["onePerRow"], (w, info))
            # 2027-01-02: 8카드 폭·높이·아이콘 크기·아이콘/라벨 기준선이 전부 같은가(1행 4 + 2행 4)
            g = info["geom"]
            self.assertEqual(max(x["h"] for x in g) - min(x["h"] for x in g), 0, (w, g))
            self.assertEqual(max(x["w"] for x in g) - min(x["w"] for x in g), 0, (w, g))
            self.assertEqual(len(set((x["icoW"], x["icoH"]) for x in g)), 1, (w, g))
            self.assertLessEqual(max(x["icoTop"] for x in g) - min(x["icoTop"] for x in g), 0.05, (w, g))
            self.assertLessEqual(max(x["lbTop"] for x in g) - min(x["lbTop"] for x in g), 0.05, (w, g))
            self.assertEqual(len(set(x["fs"] for x in g)), 1, (w, g))
            self.assertEqual(info["badgePos"], "absolute", w)   # 체크 배지가 높이를 밀지 않음
            for lb in info["labels"]:
                self.assertLessEqual(lb["h"], 16, (w, lb))      # 라벨 한 줄
                self.assertLessEqual(lb["sw"], lb["cw"] + 1, (w, lb))  # 잘림·넘침 없음
            self.assertEqual([x["t"] for x in info["labels"][4:]], ["관심 단지", "임장 체크", "청약 캘린더", "부동산 뉴스"], w)
            self.assertGreaterEqual(info["askTop"], info["dockBottom"] - 0.5, (w, info))
            self.assertLessEqual(info["askBottom"], info["vh"] + 0.5, (w, info))
            # 오늘의 변동 바: 임박 청약 1건이 같이 보이고 1줄 유지(글자 폭 <= 칸 폭, 바 높이 32px, 가로 넘침 0)
            chip = info["chip"]
            self.assertIn("오늘의 변동", chip["txt"], w)
            self.assertIn("청약 D-2", chip["txt"], w)
            self.assertIsNotNone(chip["ap"], w)
            self.assertTrue(chip["ap"].startswith("청약 D-2"), (w, chip))
            self.assertLessEqual(chip["tW"], chip["tCw"] + 0.5, (w, chip))
            self.assertLessEqual(chip["barH"], 32, (w, chip))
            self.assertLessEqual(chip["sw"], chip["cw"] + 1, (w, chip))
            self.assertIn("건의", info["askText"])
            self.assertLessEqual(info["docW"], info["vw"], (w, info))
        page.set_viewport_size({"width": 390, "height": 844})
        page.wait_for_timeout(200)
        # 2행 '청약 캘린더' 아이콘 탭 → 전용 화면
        page.evaluate("() => document.querySelector('.v2a-d2-apply').click()")
        page.wait_for_function("document.body.getAttribute('data-v2a-view') === 'apply' && __v2aApply.state === 'ready'", timeout=10000)
        page.wait_for_timeout(300)
        info = page.evaluate("""() => {
          const cells = Array.from(document.querySelectorAll('#v2aApplyView .v2a-ap-day'));
          const r = cells[0].getBoundingClientRect();
          return { title: document.getElementById('v2aSubTitle').textContent, cells: cells.length,
                   cellH: Math.round(r.height), cellW: Math.round(r.width),
                   today: Array.from(document.querySelectorAll('.v2a-ap-day.is-today')).map(c => c.dataset.date),
                   sel: Array.from(document.querySelectorAll('.v2a-ap-day.is-sel')).map(c => c.dataset.date),
                   head: document.getElementById('v2aApplySelHead').textContent,
                   dots: ['special','rank1','remndr','winner'].map(k => document.querySelectorAll('.v2a-ap-day .v2a-ap-dot.is-' + k).length),
                   docW: document.documentElement.scrollWidth, vw: innerWidth };
        }""")
        self.assertEqual(info["title"], "청약 캘린더")
        self.assertEqual(info["cells"], 31)
        self.assertGreaterEqual(info["cellH"], 44)
        self.assertGreaterEqual(info["cellW"], 44)
        self.assertEqual(info["today"], ["2027-01-02"])      # 샌드박스 오늘(KST)
        self.assertEqual(info["sel"], ["2027-01-02"])
        self.assertEqual(info["head"], "1월 2일(토) 청약 1건")
        self.assertTrue(all(n > 0 for n in info["dots"]), info["dots"])
        self.assertLessEqual(info["docW"], info["vw"])
        # 날짜 선택 → 목록 즉시 갱신
        page.click('.v2a-ap-day[data-date="2027-01-04"]')
        page.wait_for_timeout(200)
        sel = page.evaluate("""() => ({ head: document.getElementById('v2aApplySelHead').textContent,
          cards: document.querySelectorAll('#v2aApplyBody .v2a-ap-card').length,
          sel: Array.from(document.querySelectorAll('.v2a-ap-day.is-sel')).map(c => c.dataset.date),
          pressed: document.querySelector('.v2a-ap-day[data-date="2027-01-04"]').getAttribute('aria-pressed') })""")
        self.assertEqual(sel["head"], "1월 4일(월) 청약 3건")
        self.assertEqual(sel["cards"], 3)
        self.assertEqual(sel["sel"], ["2027-01-04"])
        self.assertEqual(sel["pressed"], "true")
        # 카드 탭 → 세부 바텀시트
        page.click('#v2aApplyBody .v2a-ap-card')
        page.wait_for_timeout(250)
        det = page.evaluate("""() => {
          const m = document.getElementById('v2aApplyModal');
          const acts = document.querySelector('#v2aApplySheetBody .v2a-apm-acts').getBoundingClientRect();
          return { hidden: m.hidden, title: document.getElementById('v2aApplySheetTitle').textContent,
                   steps: document.querySelectorAll('#v2aApplySheetBody .v2a-ap-tl-i').length,
                   stpStages: document.querySelectorAll('#v2aApplySheetBody .v2a-ap-stp-i').length,
                   stpNext: document.querySelectorAll('#v2aApplySheetBody .v2a-ap-stp-i.is-next').length,
                   stpDone: document.querySelectorAll('#v2aApplySheetBody .v2a-ap-stp-i.is-done').length,
                   tlNext: document.querySelectorAll('#v2aApplySheetBody .v2a-ap-tl-i.is-next').length,
                   chips: Array.from(document.querySelectorAll('#v2aApplySheetBody .v2a-ap-tl-b')).map(e => e.textContent),
                   rows: document.querySelectorAll('#v2aApplySheetBody .v2a-ap-tbl tbody tr').length,
                   link: (function () { const a = document.querySelector('#v2aApplySheetBody a.v2a-ap-btn-orig');
                           return a ? { href: a.getAttribute('href'), target: a.getAttribute('target'), rel: a.getAttribute('rel'), text: a.textContent.trim() } : null; })(),
                   cash: document.querySelector('#v2aApplySheetBody .v2a-apm-cash').innerText,
                   judge: (document.querySelector('#v2aApplySheetBody .v2a-ap-btn-judge') || {}).textContent || '',
                   actsTop: acts.top, actsBottom: acts.bottom, vh: innerHeight,
                   docW: document.documentElement.scrollWidth, vw: innerWidth };
        }""")
        self.assertFalse(det["hidden"])
        self.assertEqual(det["title"], "테스트 아파트 A")
        self.assertEqual(det["steps"], 7)
        self.assertEqual(det["stpStages"], 5)          # 가로 스텝퍼: 공고→특공→1순위→발표→계약
        self.assertEqual((det["stpDone"], det["stpNext"], det["tlNext"]), (1, 1, 1))
        self.assertEqual(det["chips"], ["다음", "D-2"])
        self.assertEqual(det["rows"], 2)
        self.assertEqual(det["link"], {"href": "https://www.applyhome.co.kr/x", "target": "_blank", "rel": "noopener noreferrer", "text": "모집공고 원문 ↗"})
        self.assertIn("내 현금 2억", det["cash"])
        self.assertIn("부족", det["cash"])
        self.assertEqual(det["judge"], "내 조건 10초 판정")
        # 390×844 한 화면 안에 버튼 2개가 보인다(스크롤 없이)
        self.assertLessEqual(det["actsBottom"], det["vh"] + 0.5, det)
        self.assertLessEqual(det["docW"], det["vw"])
        # ESC 닫기
        page.keyboard.press("Escape")
        page.wait_for_timeout(150)
        self.assertTrue(page.evaluate("() => document.getElementById('v2aApplyModal').hidden"))
        # 다시 열고 배경 탭으로 닫기
        page.click('#v2aApplyBody .v2a-ap-card')
        page.wait_for_timeout(200)
        self.assertFalse(page.evaluate("() => document.getElementById('v2aApplyModal').hidden"))
        page.click("#v2aApplyModal .v2a-apm-bd", position={"x": 10, "y": 10})
        page.wait_for_timeout(200)
        self.assertTrue(page.evaluate("() => document.getElementById('v2aApplyModal').hidden"))
        # 목록 보기 전환 → 달력 숨김 · 카드 7개
        page.evaluate("() => window.scrollTo(0, 0)")
        page.evaluate("() => v2aApplySetMode('list')")
        page.wait_for_timeout(200)
        lm = page.evaluate("() => ({ cards: document.querySelectorAll('#v2aApplyBody .v2a-ap-card').length, cal: !!document.querySelector('#v2aApplyBody .v2a-ap-cal'), docW: document.documentElement.scrollWidth, vw: innerWidth })")
        self.assertEqual(lm["cards"], 7)
        self.assertFalse(lm["cal"])
        self.assertLessEqual(lm["docW"], lm["vw"])
        self.assertEqual(errs, [])
        ctx.close()


if __name__ == "__main__":
    unittest.main()
