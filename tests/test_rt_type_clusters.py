"""실거래 면적 클러스터(±0.2㎡) 기반 타입 보강·대표 평형 재선정·RT_ONLY 라벨 테스트.

실행: python3 -m unittest discover -s tests -v  (저장소 루트에서)
"""
import json
import os
import re
import sys
import tempfile
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

import build_site as bs  # noqa: E402  (모듈 로드 시 실거래 인덱스를 한 번 적재)


def _rt(area, amt, ymd, pyeong=None):
    return {
        "deal_amt": amt,
        "deal_ymd": ymd,
        "deal_date": f"{ymd[:4]}.{ymd[4:6]}.{ymd[6:8]}",
        "area": round(area, 1),
        "area_exact": area,
        "pyeong": pyeong if pyeong is not None else max(1, int(round(area / 3.3058))),
    }


TARGET_CID = "RT_해운대구_해운대힐스테이트위브"


class ClusterToleranceTest(unittest.TestCase):
    def test_tight_clusters_do_not_collapse(self):
        rows = [
            _rt(80.949, 82300, "20261127"),
            _rt(80.949, 76000, "20260724"),
            _rt(81.3754, 57500, "20260831"),
            _rt(81.3754, 69000, "20260707"),
            _rt(98.1948, 74500, "20261101"),
            _rt(98.1948, 69000, "20260928"),
            _rt(98.1948, 82500, "20260717"),
            _rt(98.1948, 71000, "20260624"),
            _rt(98.5528, 53600, "20260908"),
            _rt(98.5528, 47500, "20260702"),
        ]
        clusters = bs._cluster_rt_rows(rows)
        self.assertEqual([c["area"] for c in clusters], [80.9, 81.4, 98.2, 98.6])
        self.assertEqual([c["count"] for c in clusters], [2, 2, 4, 2])
        self.assertEqual([c["pyeong"] for c in clusters], [24, 25, 30, 30])
        # 중앙값·최고·최저
        by_area = {c["area"]: c for c in clusters}
        self.assertEqual(by_area[98.2]["median"], 72750)
        self.assertEqual(by_area[98.2]["high"], 82500)
        self.assertEqual(by_area[98.2]["low"], 69000)
        self.assertEqual(by_area[98.2]["latest"]["deal_ymd"], "20261101")
        self.assertEqual(by_area[98.6]["median"], 50550)

    def test_zero_point_five_tolerance_would_merge_but_point_two_does_not(self):
        rows = [_rt(80.949, 80000, "20260101"), _rt(81.3754, 90000, "20260102")]
        self.assertEqual(len(bs._cluster_rt_rows(rows, tol=0.5)), 1)
        self.assertEqual(len(bs._cluster_rt_rows(rows, tol=bs.RT_TYPE_AREA_TOL)), 2)

    def test_dedup_types_assigns_existing_and_appends_unmatched_cluster(self):
        existing = [
            {"area": 84.9, "pyeong": 26, "sale_avg": 100000, "lease_avg": 50000},
            {"area": 98.2, "pyeong": 30, "sale_avg": 80000, "lease_avg": 40000},
        ]
        rows = [
            _rt(84.9322, 90000, "20260906"),
            _rt(84.9322, 95000, "20261001"),
            _rt(98.1948, 74500, "20261101"),
            _rt(98.5528, 53600, "20260908"),
        ]
        out = bs._dedup_types(existing, rows)
        self.assertEqual([t[0] for t in out], [84.9, 98.2, 98.6])
        # 기존 타입은 KB 가격 유지 + 최근 실거래만 배정
        self.assertEqual(out[0][2], 100000)
        self.assertEqual(out[0][4], "2026.10.01")
        self.assertEqual(out[0][5], 95000)
        self.assertEqual(out[1][2], 80000)
        self.assertEqual(out[1][5], 74500)
        # 기존 타입에 없던 98.55㎡ 클러스터는 중앙값으로 새 타입 생성 (lease_avg=0)
        self.assertEqual(out[2], [98.6, 30, 53600, 0, "2026.09.08", 53600])

    def test_assign_realtrade_uses_point_two_and_one_to_one(self):
        types = [{"area": 80.9}, {"area": 81.4}]
        rows = [_rt(80.949, 70000, "20260101"), _rt(81.3754, 80000, "20260202")]
        assigned = bs._assign_realtrade_to_types(types, rows)
        self.assertEqual(assigned[0]["deal_amt"], 70000)
        self.assertEqual(assigned[1]["deal_amt"], 80000)
        # 0.3㎡ 이상 차이는 배정하지 않는다
        self.assertEqual(bs._assign_realtrade_to_types([{"area": 84.0}], [_rt(84.5, 1, "20260101")]), {})


class RepSelectionTest(unittest.TestCase):
    def test_pick_rep_most_trades_then_closest_84_then_latest(self):
        clusters = [
            {"area": 60.0, "area_mean": 59.96, "count": 2, "latest_ymd": "20261114"},
            {"area": 102.3, "area_mean": 102.32, "count": 4, "latest_ymd": "20261204"},
            {"area": 98.2, "area_mean": 98.19, "count": 4, "latest_ymd": "20261101"},
        ]
        # 거래 건수 최다(4건) 동률 → 84㎡에 가까운 98.2
        self.assertEqual(bs._pick_rep_cluster(clusters)["area"], 98.2)
        # 건수도 같고 84㎡ 거리도 같으면 최신 거래
        tie = [
            {"area": 80.0, "area_mean": 80.0, "count": 3, "latest_ymd": "20260101"},
            {"area": 88.0, "area_mean": 88.0, "count": 3, "latest_ymd": "20260202"},
        ]
        self.assertEqual(bs._pick_rep_cluster(tie)["area"], 88.0)

    def test_apply_rt_clusters_rebuilds_placeholder_item(self):
        rows = [
            _rt(102.3162, 69500, "20261204"),
            _rt(102.3162, 79000, "20261016"),
            _rt(102.3162, 79000, "20260912"),
            _rt(102.3162, 69500, "20260805"),
            _rt(98.1948, 74500, "20261101"),
            _rt(98.1948, 82500, "20260717"),
            _rt(98.1948, 69000, "20260928"),
            _rt(98.1948, 71000, "20260624"),
            _rt(59.9619, 41000, "20261114"),
            _rt(81.3754, 69000, "20260707"),
        ]
        item = {
            "cid": "RT_테스트구_테스트단지",
            "sgg": "테스트구",
            "emd": "중동",
            "nm": "테스트단지",
            "hh": 0,
            "ym": "신축·실거래",
            "j_ratio": 0.0,
            "gap_man": 0,
            "rc": "0",
            "rep": {"area": 102.3, "pyeong": 31, "sale_avg": 69500, "sale_high": 69500, "sale_low": 69500, "lease_avg": 0},
            "types": [{"area": 102.3, "pyeong": 31, "sale_avg": 69500, "sale_high": 69500, "sale_low": 69500, "lease_avg": 0}],
            "rt_rows": rows,
            "rt": bs._latest_realtrade_rec(rows),
        }
        self.assertTrue(bs._apply_rt_clusters_to_item(item))
        self.assertEqual([t["area"] for t in item["types"]], [60.0, 81.4, 98.2, 102.3])
        # 대표 평형 = 캐시 첫 행(102.3, 69500)이 아니라 최다 거래 클러스터(98.2, 중앙값 72750)
        self.assertEqual(item["rep"]["area"], 98.2)
        self.assertEqual(item["rep"]["pyeong"], 30)
        self.assertEqual(item["rep"]["sale_avg"], 72750)
        self.assertEqual(item["rep"]["sale_high"], 82500)
        self.assertEqual(item["rep"]["sale_low"], 69000)
        self.assertEqual(item["rep"]["lease_avg"], 0)
        # KB 가격이 있으면 건드리지 않는다
        kb = {"cid": "12345", "types": [{"area": 84.9}], "rep": {"sale_avg": 1}}
        self.assertFalse(bs._apply_rt_clusters_to_item(kb))

    def test_hillstate_weve_real_data(self):
        recs = bs._lookup_realtrade_recs("해운대구", bs._dong_key("중동"), bs.normalize_apt_name("해운대힐스테이트위브", "해운대구", "중동"), None)
        self.assertIsNotNone(recs)
        self.assertEqual(len(recs), 29)
        clusters = bs._cluster_rt_rows(recs)
        self.assertEqual(len(clusters), 14)
        self.assertEqual([c["area"] for c in clusters if c["area"] in (80.9, 81.4, 98.2, 98.6)], [80.9, 81.4, 98.2, 98.6])
        rep = bs._pick_rep_cluster(clusters)
        self.assertEqual(rep["area"], 98.2)
        self.assertEqual(rep["median"], 72750)


class RtOnlySignalTest(unittest.TestCase):
    def _rt_item(self):
        rows = [
            _rt(98.1948, 74500, "20261101"),
            _rt(98.1948, 69000, "20260928"),
            _rt(102.3162, 69500, "20261204"),
        ]
        clusters = bs._cluster_rt_rows(rows)
        rep = bs._rt_type_dict_from_cluster(bs._pick_rep_cluster(clusters))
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
            "rep": rep,
            "types": [bs._rt_type_dict_from_cluster(c) for c in clusters],
            "rt_rows": rows,
            "rt": bs._latest_realtrade_rec(rows),
        }

    def test_rt_row_gets_rt_only_not_kb_top(self):
        dm = bs.evaluate_decision_metrics(self._rt_item())
        self.assertEqual(dm["sig_code"], "RT_ONLY")
        self.assertNotEqual(dm["sig_code"], "KB_TOP")
        self.assertIn("KB 시세 없음", dm["tags"])
        self.assertIn("최근 실거래 3건", dm["tags"])
        self.assertIn("KB 시세 없음 · 최근 실거래 3건 기준", dm["reason_line"])
        self.assertNotIn("상한선", dm["reason_line"])
        self.assertEqual(dm["disc_pts"], 0)

    def test_kb_row_with_flat_price_still_kb_top(self):
        kb = {
            "cid": "12345",
            "sgg": "해운대구",
            "emd": "중동",
            "nm": "테스트KB단지",
            "hh": 500,
            "j_ratio": 50.0,
            "gap_man": 0,
            "rc": "0",
            "rep": {"area": 84.9, "pyeong": 26, "sale_avg": 90000, "sale_high": 90000, "sale_low": 90000, "lease_avg": 40000},
            "types": [],
            "rt_rows": [],
            "rt": None,
        }
        dm = bs.evaluate_decision_metrics(kb)
        self.assertEqual(dm["sig_code"], "KB_TOP")


class BuiltDistTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        data_path = os.path.join(REPO_ROOT, "dist", "data.js")
        if not os.path.exists(data_path):
            raise unittest.SkipTest("dist/data.js 없음 — build_site.py를 먼저 실행하세요")
        with open(data_path, encoding="utf-8") as f:
            txt = f.read()
        m = re.match(r"window\.FULL_ROWS=(.*?);if\(window\.onFullRowsLoaded\)", txt, re.S)
        cls.rows = json.loads(m.group(1))
        cls.by_cid = {str(r[0]): r for r in cls.rows}

    def test_hillstate_weve_has_28_struct_types(self):
        row = self.by_cid.get(TARGET_CID)
        self.assertIsNotNone(row, "dist/data.js에 해운대힐스테이트위브 행이 있어야 한다")
        types = row[28]
        # KB 구조(mpriByType 전용면적 28종, 세부 평면 VG/VF/VE 등 병합) + 실거래 배정
        self.assertEqual(len(types), 28)
        self.assertEqual(len({round(float(t[0]), 1) for t in types}), 28)
        # KB 구조에서 세대수·준공연월이 채워진다
        self.assertEqual(row[5], 2369)
        self.assertEqual(row[27], "2015.02")
        self.assertEqual(row[17], "RT_ONLY")
        self.assertEqual(row[18], "KB 시세 없음")
        self.assertEqual(row[19], "최근 실거래 29건")
        self.assertIn("KB 시세 없음 · 최근 실거래 29건 기준", row[20])
        # 대표 평형·기본 표시 가격은 거래가 있는 타입 중 최다 거래 클러스터(98.19㎡ 4건)의 중앙값
        self.assertEqual(row[25], 98.2)
        self.assertEqual(row[6], 72750)
        t982 = [t for t in types if round(float(t[0]), 1) == 98.2][0]
        self.assertEqual(t982[2], 72750)
        t102 = [t for t in types if round(float(t[0]), 1) == 102.3][0]
        self.assertEqual(t102[2], 74250)
        # 최근 실거래가 없는 타입은 sale_avg=0 유지 (대표가로 선정되지 않음)
        t446 = [t for t in types if round(float(t[0]), 1) == 44.6][0]
        self.assertEqual(t446[2], 0)
        self.assertEqual(t446[5], 0)
        priced = [t for t in types if t[2] > 0]
        self.assertEqual(len(priced), 14)

    def test_all_rt_rows_are_rt_only_and_no_kb_top(self):
        rt_rows = [r for r in self.rows if str(r[0]).startswith("RT_")]
        self.assertEqual(len(rt_rows), 1333)
        self.assertTrue(all(r[17] == "RT_ONLY" for r in rt_rows))
        self.assertTrue(all("KB 시세 없음" in str(r[20]) for r in rt_rows))
        self.assertFalse(any(r[17] == "KB_TOP" and str(r[0]).startswith("RT_") for r in self.rows))

    def test_type_cap_raised_from_12_to_30(self):
        self.assertEqual(bs.RT_TYPE_LIMIT, 30)
        self.assertLessEqual(max(len(r[28]) for r in self.rows), 30)
        over12 = [r for r in self.rows if len(r[28]) > 12]
        self.assertGreater(len(over12), 100)
        self.assertTrue(any(len(r[28]) == 30 for r in over12))

    def test_sources_no_longer_cap_types_at_12(self):
        with open(os.path.join(REPO_ROOT, "build_site.py"), encoding="utf-8") as f:
            src = f.read()
        self.assertNotIn("rt_rows_by_complex(x))[:12]", src)
        self.assertIn("rt_rows_by_complex(x))[:RT_TYPE_LIMIT]", src)

    def test_sheet_and_card_labels_for_rt_rows(self):
        with open(os.path.join(REPO_ROOT, "dist", "index.html"), encoding="utf-8") as f:
            html = f.read()
        with open(os.path.join(REPO_ROOT, "dist", "app.js"), encoding="utf-8") as f:
            app = f.read()
        self.assertIn('id="shSaleLbl"', html)
        self.assertIn('id="shJeonseLbl"', html)
        self.assertIn('id="shTypes" class="sh-types"', html)
        self.assertIn("실거래 기준 추정 (최근 거래 중앙값)", app)
        self.assertIn("KB 전세 시세 없음", app)
        self.assertIn(".sh-types {", html)
        self.assertIn("flex-wrap: wrap", html)


class SyncNewComplexTest(unittest.TestCase):
    """sync_daily_new_complexes: 전체 rt_rows 클러스터로 타입·rep 생성, meta 보충, kb_pool 숫자 meta 중복 방지."""

    def setUp(self):
        self._old_cwd = os.getcwd()
        self._tmp = tempfile.TemporaryDirectory()
        os.chdir(self._tmp.name)
        self.rt_rows = [
            {"region_name": "해운대구", "umd_nm": "우동", "apt_nm": "테스트신단지", "deal_ymd": "20261101", "deal_amt": 80000, "area": 84.9211, "pyeong": 26, "trade_key": "APT_26350_x"},
            {"region_name": "해운대구", "umd_nm": "우동", "apt_nm": "테스트신단지", "deal_ymd": "20261001", "deal_amt": 90000, "area": 84.9512, "pyeong": 26, "trade_key": "APT_26350_y"},
            {"region_name": "해운대구", "umd_nm": "우동", "apt_nm": "테스트신단지", "deal_ymd": "20261115", "deal_amt": 70000, "area": 59.9619, "pyeong": 18, "trade_key": "APT_26350_z"},
            {"region_name": "해운대구", "umd_nm": "우동", "apt_nm": "테스트신단지", "deal_ymd": "20261201", "deal_amt": 95000, "area": 101.205, "pyeong": 31, "trade_key": "APT_26350_w"},
            {"region_name": "해운대구", "umd_nm": "우동", "apt_nm": "테스트신단지", "deal_ymd": "20261120", "deal_amt": 96000, "area": 101.289, "pyeong": 31, "trade_key": "APT_26350_v"},
            {"region_name": "해운대구", "umd_nm": "우동", "apt_nm": "테스트신단지", "deal_ymd": "20261125", "deal_amt": 97000, "area": 101.100, "pyeong": 31, "trade_key": "APT_26350_u"},
        ]
        with open("realtrade_weekly_cache.json", "w", encoding="utf-8") as f:
            json.dump(self.rt_rows, f, ensure_ascii=False)

    def tearDown(self):
        os.chdir(self._old_cwd)
        self._tmp.cleanup()

    def test_new_rt_entry_uses_all_clusters_and_most_traded_rep(self):
        pool = {"meta": {}, "nat": [], "busan": []}
        cached = {}
        bs.sync_daily_new_complexes(pool, cached)
        cid = "RT_해운대구_테스트신단지"
        self.assertIn(cid, cached)
        entry = cached[cid]
        self.assertEqual([t["area"] for t in entry["types"]], [60.0, 84.9, 101.2])
        # 101.2㎡ 클러스터 3건이 최다 → 대표 평형 (평균 101.198 → 반올림 101.2, 중앙값 96000)
        self.assertEqual(entry["rep"]["area"], 101.2)
        self.assertEqual(entry["rep"]["sale_avg"], 96000)
        self.assertEqual(len(entry["types"]), 3)
        self.assertIn(cid, pool["meta"])
        self.assertIn(cid, pool["nat"])

    def test_existing_cached_rt_without_meta_gets_meta_added(self):
        pool = {"meta": {}, "nat": [], "busan": []}
        cached = {
            "RT_해운대구_기존단지": {
                "cid": "RT_해운대구_기존단지", "sgg": "해운대구", "emd": "중동", "nm": "기존단지",
                "hh": 0, "ym": "신축·실거래", "rep": {"area": 84.9, "pyeong": 26, "sale_avg": 90000, "sale_high": 90000, "sale_low": 90000, "lease_avg": 0},
                "types": [{"area": 84.9, "pyeong": 26, "sale_avg": 90000, "sale_high": 90000, "sale_low": 90000, "lease_avg": 0}],
            }
        }
        bs.sync_daily_new_complexes(pool, cached)
        self.assertIn("RT_해운대구_기존단지", pool["meta"])
        self.assertEqual(pool["meta"]["RT_해운대구_기존단지"]["nm"], "기존단지")
        self.assertIn("RT_해운대구_기존단지", pool["nat"])

    def test_numeric_kb_pool_meta_blocks_duplicate_rt_creation(self):
        # kb_pool 숫자 meta에 이미 있는 단지(KB 가격 캐시에는 없음)는 RT_로 중복 생성하지 않는다
        pool = {
            "meta": {"43360": {"sgg": "동래구", "emd": "온천동", "nm": "동래래미안아이파크", "hh": 3853, "ym": "2022.06"}},
            "nat": ["43360"], "busan": [],
        }
        cached = {}
        rt_rows = [
            {"region_name": "동래구", "umd_nm": "온천동", "apt_nm": "동래래미안아이파크", "deal_ymd": "20261101", "deal_amt": 90000, "area": 84.9, "pyeong": 26},
            {"region_name": "동래구", "umd_nm": "온천동", "apt_nm": "동래래미안아이파크", "deal_ymd": "20261102", "deal_amt": 91000, "area": 59.9, "pyeong": 18},
        ]
        with open("realtrade_weekly_cache.json", "w", encoding="utf-8") as f:
            json.dump(rt_rows, f, ensure_ascii=False)
        bs.sync_daily_new_complexes(pool, cached)
        self.assertEqual(cached, {})
        self.assertNotIn("RT_동래구_동래래미안아이파크", pool["meta"])


if __name__ == "__main__":
    unittest.main()
