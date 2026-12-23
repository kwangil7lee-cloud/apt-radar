"""KB 구조 캐시(enrich_kb_struct.py / kb_struct_cache.json) 병합·UI 안전 처리 테스트.

실행: python3 -m unittest discover -s tests -v  (저장소 루트에서)
"""
import json
import os
import sys
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

import build_site as bs  # noqa: E402
import enrich_kb_struct as eks  # noqa: E402


def _rt(area, amt, ymd):
    return {
        "deal_amt": amt,
        "deal_ymd": ymd,
        "deal_date": f"{ymd[:4]}.{ymd[4:6]}.{ymd[6:8]}",
        "area": round(area, 1),
        "area_exact": area,
        "pyeong": max(1, int(round(area / 3.3058))),
    }


TARGET_CID = "RT_해운대구_해운대힐스테이트위브"

# KB mpriByType(22942) 실제 응답 축약본: VG/VF/VE/VI/VH(114.75) 등 세부 평면 포함 33행 → 28면적
SAMPLE_MPRI = [
    {"전용면적": "44.63", "세대수": 15, "주택형타입내용": "VA"},
    {"전용면적": "52.73", "세대수": 7, "주택형타입내용": "VC"},
    {"전용면적": "59.95", "세대수": 42},
    {"전용면적": "59.96", "세대수": 79, "주택형타입내용": "T"},
    {"전용면적": "80.94", "세대수": 264, "주택형타입내용": "A"},
    {"전용면적": "81.37", "세대수": 108, "주택형타입내용": "B"},
    {"전용면적": "84.58", "세대수": 24, "주택형타입내용": "T"},
    {"전용면적": "84.96", "세대수": 6, "주택형타입내용": "VB"},
    {"전용면적": "98.19", "세대수": 306},
    {"전용면적": "98.55", "세대수": 31, "주택형타입내용": "VD"},
    {"전용면적": "101.13", "세대수": 37, "주택형타입내용": "A"},
    {"전용면적": "102.31", "세대수": 189, "주택형타입내용": "B"},
    {"전용면적": "105.88", "세대수": 348},
    {"전용면적": "106.34", "세대수": 68, "주택형타입내용": "A"},
    {"전용면적": "109.27", "세대수": 113, "주택형타입내용": "B"},
    {"전용면적": "114.75", "세대수": 4, "주택형타입내용": "VG"},
    {"전용면적": "114.75", "세대수": 4, "주택형타입내용": "VF"},
    {"전용면적": "114.75", "세대수": 22, "주택형타입내용": "VE"},
    {"전용면적": "114.75", "세대수": 4, "주택형타입내용": "VI"},
    {"전용면적": "114.75", "세대수": 4, "주택형타입내용": "VH"},
    {"전용면적": "115.49", "세대수": 40, "주택형타입내용": "P1"},
    {"전용면적": "116.53", "세대수": 25, "주택형타입내용": "P2"},
    {"전용면적": "125.07", "세대수": 15, "주택형타입내용": "P"},
    {"전용면적": "129.15", "세대수": 60, "주택형타입내용": "B"},
    {"전용면적": "129.87", "세대수": 173, "주택형타입내용": "A"},
    {"전용면적": "132.52", "세대수": 3, "주택형타입내용": "VJ-A"},
    {"전용면적": "132.74", "세대수": 1, "주택형타입내용": "VJ-B"},
    {"전용면적": "134.31", "세대수": 175},
    {"전용면적": "153.01", "세대수": 4, "주택형타입내용": "PA"},
    {"전용면적": "153.57", "세대수": 175},
    {"전용면적": "158.61", "세대수": 14, "주택형타입내용": "PB"},
    {"전용면적": "233.14", "세대수": 5, "주택형타입내용": "PC"},
    {"전용면적": "241.89", "세대수": 4, "주택형타입내용": "PD"},
]
SAMPLE_BRIF = {
    "단지명": "해운대힐스테이트위브", "시군구명": "해운대구", "법정동명": "중동",
    "법정동코드": "2635010600", "총세대수": 2369, "준공년월": "2015.02", "시세여부": "N",
}


class StructEntryTest(unittest.TestCase):
    def test_merges_same_area_detail_plans_by_one_decimal(self):
        e = eks.build_struct_entry(SAMPLE_BRIF, SAMPLE_MPRI)
        self.assertEqual(e["hh"], 2369)
        self.assertEqual(e["ym"], "2015.02")
        self.assertEqual(e["sgg"], "해운대구")
        self.assertEqual(e["emd"], "중동")
        # 33행(전용면적 28종) → 소수 1자리 반올림 병합 28타입
        self.assertEqual(len(e["types"]), 28)
        areas = [t["area"] for t in e["types"]]
        self.assertEqual(areas, sorted(areas))
        self.assertEqual(len(set(areas)), 28)
        by_area = {t["area"]: t for t in e["types"]}
        # 114.75 VG/VF/VE/VI/VH 5개 세부 평면 → 114.8 하나로 합산 (4+4+22+4+4=38)
        self.assertEqual(by_area[114.8]["households"], 38)
        # 59.95 + 59.96 → 60.0 (42+79=121), 98.55 → 98.6 반올림
        self.assertEqual(by_area[60.0]["households"], 121)
        self.assertEqual(by_area[98.6]["households"], 31)
        # 타입별 세대수 합 = 총세대수
        self.assertEqual(sum(t["households"] for t in e["types"]), 2369)

    def test_entry_skips_when_no_structure(self):
        self.assertIsNone(eks.build_struct_entry({"단지명": "x", "총세대수": 0}, []))

    def test_bjd_resolver_uses_kapt_mapping(self):
        r = eks.BjdResolver([{"as2": "부산해운대구", "as3": "중동", "as4": None, "bjdCode": "2635010600"}])
        self.assertEqual(r.resolve("해운대구", "중동"), "2635010600")


class StructAssignmentTest(unittest.TestCase):
    def _types(self):
        return [
            {"area": 44.6, "pyeong": 13, "households": 15},
            {"area": 98.2, "pyeong": 30, "households": 306},
            {"area": 98.6, "pyeong": 30, "households": 31},
            {"area": 102.3, "pyeong": 31, "households": 189},
            {"area": 105.9, "pyeong": 32, "households": 348},
            {"area": 106.3, "pyeong": 32, "households": 68},
            {"area": 120.0, "pyeong": 36, "households": 10},
        ]

    def test_point_two_priority_and_point_five_fallback_only_for_empty_types(self):
        rows = [
            _rt(98.1948, 74500, "20261101"),
            _rt(98.1948, 69000, "20260928"),
            _rt(98.1948, 82500, "20260717"),
            _rt(98.1948, 71000, "20260624"),
            _rt(98.5528, 53600, "20260908"),
            _rt(98.5528, 47500, "20260702"),
            _rt(102.3162, 69500, "20261204"),
            _rt(102.3162, 79000, "20261016"),
            _rt(105.88, 69250, "20261217"),
            _rt(105.88, 70000, "20260824"),
            # ±0.2에 타입이 없는 거래 → ±0.5 보완으로 120.0 타입에 배정
            _rt(120.4, 99000, "20261001"),
        ]
        out = bs._assign_realtrade_to_struct_types(self._types(), rows)
        by_area = {t["area"]: t for t in out}
        self.assertEqual(len(out), 7)
        self.assertEqual(by_area[98.2]["sale_avg"], 72750)
        self.assertEqual(by_area[98.2]["count"], 4)
        self.assertEqual(by_area[98.6]["sale_avg"], 50550)
        self.assertEqual(by_area[98.6]["count"], 2)
        self.assertEqual(by_area[102.3]["sale_avg"], 74250)
        self.assertEqual(by_area[105.9]["sale_avg"], 69625)
        # 105.88 거래는 105.9에 이미 배정 → 106.3(차 0.42 ≤ 0.5)으로 중복 배정하지 않는다
        self.assertEqual(by_area[106.3]["sale_avg"], 0)
        self.assertEqual(by_area[106.3]["count"], 0)
        self.assertEqual(by_area[106.3]["lease_avg"], 0)
        # 거래가 없는 타입은 0 유지
        self.assertEqual(by_area[44.6]["sale_avg"], 0)
        # ±0.2에 없던 120.4는 빈 타입 120.0에 ±0.5 보완 배정
        self.assertEqual(by_area[120.0]["sale_avg"], 99000)
        self.assertEqual(by_area[120.0]["count"], 1)

    def test_rep_comes_only_from_priced_types(self):
        types = [
            {"area": 98.2, "count": 4, "sale_avg": 72750, "latest_ymd": "20261101"},
            {"area": 102.3, "count": 4, "sale_avg": 74250, "latest_ymd": "20261204"},
            {"area": 44.6, "count": 0, "sale_avg": 0, "latest_ymd": ""},
        ]
        # 건수 동률(4) → 84㎡ 근접(98.2) 우선, 거래 없는 타입은 후보에서 제외
        rep = bs._pick_rep_struct_type(types)
        self.assertEqual(rep["area"], 98.2)
        self.assertEqual(rep["sale_avg"], 72750)
        self.assertIsNone(bs._pick_rep_struct_type([types[2]]))


class ApplyKbStructTest(unittest.TestCase):
    def _item(self, rows):
        return {
            "cid": TARGET_CID,
            "sgg": "해운대구",
            "emd": "중동",
            "nm": "해운대힐스테이트위브",
            "hh": 0,
            "ym": "신축·실거래",
            "j_ratio": 0.0,
            "gap_man": 0,
            "rc": "0",
            "rep": {"area": 102.3, "pyeong": 31, "sale_avg": 69500, "sale_high": 69500, "sale_low": 69500, "lease_avg": 0},
            "types": [{"area": 102.3, "pyeong": 31, "sale_avg": 69500, "sale_high": 69500, "sale_low": 69500, "lease_avg": 0}],
            "rt_rows": rows,
        }

    def _cache(self):
        entry = eks.build_struct_entry(SAMPLE_BRIF, SAMPLE_MPRI)
        entry["rt_cids"] = [TARGET_CID]
        return {"22942": entry}

    def test_fills_hh_ym_all_types_and_keeps_priced_rep(self):
        rows = [
            _rt(59.9619, 41000, "20261114"),
            _rt(80.949, 79150, "20261127"),
            _rt(81.3754, 63250, "20260831"),
            _rt(98.1948, 74500, "20261101"),
            _rt(98.1948, 69000, "20260928"),
            _rt(98.1948, 82500, "20260717"),
            _rt(98.1948, 71000, "20260624"),
            _rt(102.3162, 69500, "20261204"),
        ]
        it = self._item(rows)
        bs.apply_kb_struct([it], struct_cache=self._cache())
        self.assertEqual(it["hh"], 2369)
        self.assertEqual(it["ym"], "2015.02")
        self.assertEqual(len(it["types"]), 28)
        self.assertEqual(len({round(float(t["area"]), 1) for t in it["types"]}), 28)
        # 거래 없는 타입 sale_avg=0
        zero_types = [t for t in it["types"] if t["sale_avg"] == 0]
        self.assertGreater(len(zero_types), 0)
        # 대표 평형은 거래 있는 타입 중 최다 거래(98.2, 4건)의 중앙값
        self.assertEqual(it["rep"]["area"], 98.2)
        self.assertEqual(it["rep"]["sale_avg"], 72750)
        self.assertEqual(it["rep"]["sale_high"], 82500)
        self.assertEqual(it["rep"]["sale_low"], 69000)
        self.assertGreater(it["rep"]["sale_avg"], 0)
        self.assertGreater(it["live_cash_man"], 0)
        # _dedup_types 를 거쳐도 타입 28개 그대로 (중복 칩·유령 클러스터 없음)
        out = bs._dedup_types(it["types"], rows)
        self.assertEqual(len(out), 28)
        t982 = [t for t in out if round(float(t[0]), 1) == 98.2][0]
        self.assertEqual(t982[2], 72750)

    def test_never_sets_zero_rep_when_no_trade_matches(self):
        it = self._item([])
        before_rep = dict(it["rep"])
        before_types = [dict(t) for t in it["types"]]
        bs.apply_kb_struct([it], struct_cache=self._cache())
        # 세대수·준공은 채워도, 거래가 없으면 대표가·타입은 0으로 덮어쓰지 않는다
        self.assertEqual(it["hh"], 2369)
        self.assertEqual(it["ym"], "2015.02")
        self.assertEqual(it["rep"], before_rep)
        self.assertEqual(it["types"], before_types)

    def test_does_not_overwrite_existing_hh_ym_or_priced_kb_row(self):
        it = self._item([])
        it["hh"] = 999
        it["ym"] = "2020.01"
        bs.apply_kb_struct([it], struct_cache=self._cache())
        self.assertEqual(it["hh"], 999)
        self.assertEqual(it["ym"], "2020.01")
        kb = {
            "cid": "12345", "sgg": "해운대구", "emd": "중동", "nm": "해운대힐스테이트위브",
            "hh": 500, "ym": "2001.01",
            "rep": {"area": 84.9, "sale_avg": 90000, "lease_avg": 40000},
            "types": [{"area": 84.9, "sale_avg": 90000}],
        }
        bs.apply_kb_struct([kb], struct_cache=self._cache())
        self.assertEqual(kb["hh"], 500)
        self.assertEqual(kb["ym"], "2001.01")
        self.assertEqual(len(kb["types"]), 1)


class KbStructDataAndUiTest(unittest.TestCase):
    def test_committed_cache_has_hillstate_weave_structure(self):
        path = os.path.join(REPO_ROOT, "kb_struct_cache.json")
        self.assertTrue(os.path.exists(path), "kb_struct_cache.json 이 커밋되어 있어야 한다")
        with open(path, encoding="utf-8") as f:
            cache = json.load(f)
        e = cache.get("22942")
        self.assertIsNotNone(e, "해운대힐스테이트위브 KB 단지번호 22942 구조가 캐시에 있어야 한다")
        self.assertEqual(e["nm"], "해운대힐스테이트위브")
        self.assertEqual(e["hh"], 2369)
        self.assertEqual(e["ym"], "2015.02")
        self.assertEqual(len(e["types"]), 28)
        self.assertEqual(sum(int(t.get("households") or 0) for t in e["types"]), 2369)
        self.assertIn(TARGET_CID, e.get("rt_cids") or [])

    def test_ui_shows_no_recent_trade_for_zero_price_type(self):
        app = bs.APP_JS_CODE
        self.assertIn('var hasSale = Number(d[6]) > 0;', app)
        self.assertIn('최근 실거래 없음', app)
        self.assertIn('최근 실거래 없음 · 거래 없는 평형', app)
        # 0원 타입 선택 시 "-데이터 없음" 같은 깨진 표기가 나오지 않도록 가드
        self.assertIn('hasSale ? ("+" + fmtEok(rcInfo.tax.total)', app)
        dist_app = os.path.join(REPO_ROOT, "dist", "app.js")
        if os.path.exists(dist_app):
            with open(dist_app, encoding="utf-8") as f:
                built = f.read()
            self.assertIn('var hasSale = Number(d[6]) > 0;', built)
            self.assertIn('최근 실거래 없음', built)


if __name__ == "__main__":
    unittest.main()
