import os
from datetime import datetime, timezone, timedelta
import psycopg2
from psycopg2.extras import execute_values

KST = timezone(timedelta(hours=9))

def _parse_built_year(ym_str):
    s = str(ym_str or "").strip()
    if len(s) >= 4 and s[:4].isdigit():
        return int(s[:4])
    return None

def save_results_to_postgres(results, snapshot_date=None):
    """
    build_site.py의 results 리스트를 PostgreSQL
    complex_master + daily_snapshot 테이블에 UPSERT합니다.
    """
    dsn = os.environ.get("PG_DSN", "").strip()
    if not dsn:
        print("ℹ️ PG_DSN 환경변수가 없어 PostgreSQL 적재를 건너뜁니다.")
        return

    if not results:
        print("ℹ️ 적재할 results 데이터가 없습니다.")
        return

    if not snapshot_date:
        snapshot_date = datetime.now(KST).strftime("%Y-%m-%d")

    master_rows = []
    snap_rows = []

    for item in results:
        cid = str(item["cid"])
        rep = item["rep"]

        master_rows.append((
            cid,
            item["sgg"],
            item["nm"],
            int(item["hh"]) if item.get("hh") else None,
            _parse_built_year(item.get("ym")),
            float(rep["area"]) if rep.get("area") else None,
        ))

        snap_rows.append((
            snapshot_date,
            cid,
            int(rep["sale_avg"]) if rep.get("sale_avg") else None,
            int(rep["lease_avg"]) if rep.get("lease_avg") else None,
            None,  # ask_low
            None,  # sale_count
            None,  # jeonse_count
            None,  # recent_deal
            None,  # deal_count_30d
        ))

    conn = psycopg2.connect(dsn)
    try:
        with conn:
            with conn.cursor() as cur:
                # 1. 마스터 테이블 UPSERT
                execute_values(
                    cur,
                    """
                    INSERT INTO complex_master (
                        complex_id, region_code, name, households, built_year, area_m2
                    ) VALUES %s
                    ON CONFLICT (complex_id) DO UPDATE SET
                        region_code = EXCLUDED.region_code,
                        name        = EXCLUDED.name,
                        households  = EXCLUDED.households,
                        built_year  = EXCLUDED.built_year,
                        area_m2     = EXCLUDED.area_m2,
                        updated_at  = NOW()
                    """,
                    master_rows,
                    page_size=500,
                )

                # 2. 일별 스냅샷 테이블 UPSERT (같은 날 두 번 돌려도 중복 방지)
                execute_values(
                    cur,
                    """
                    INSERT INTO daily_snapshot (
                        snapshot_date, complex_id, kb_price, kb_jeonse,
                        ask_low, sale_count, jeonse_count, recent_deal, deal_count_30d
                    ) VALUES %s
                    ON CONFLICT (snapshot_date, complex_id) DO UPDATE SET
                        kb_price       = EXCLUDED.kb_price,
                        kb_jeonse      = EXCLUDED.kb_jeonse,
                        ask_low        = COALESCE(EXCLUDED.ask_low, daily_snapshot.ask_low),
                        sale_count     = COALESCE(EXCLUDED.sale_count, daily_snapshot.sale_count),
                        jeonse_count   = COALESCE(EXCLUDED.jeonse_count, daily_snapshot.jeonse_count),
                        recent_deal    = COALESCE(EXCLUDED.recent_deal, daily_snapshot.recent_deal),
                        deal_count_30d = COALESCE(EXCLUDED.deal_count_30d, daily_snapshot.deal_count_30d)
                    """,
                    snap_rows,
                    page_size=500,
                )

        print(f"✅ PostgreSQL 적재 완료: {snapshot_date} 기준 {len(snap_rows):,}개 단지")
    finally:
        conn.close()