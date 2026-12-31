"""내집컷 46행 검증 — 부동산 뉴스 전용 화면 + 일일 자동 수집(scripts/fetch_news.py → dist/news.json).

실행: python3 -m unittest discover -s tests -v  (저장소 루트에서)

- 수집 단위(scripts/fetch_news.py): Google/Bing News RSS 파서 · 네이버 블로그 RSS 파서 · 카테고리 분류 · 광고/홍보 필터 ·
  중복 제거(URL·제목·같은 날 유사 제목) · 카테고리 균형 선택 · payload 스키마 · Google 실패 시 Bing 폴백 · 실패 시 기존 파일 보존
- 실제 dist/news.json: 스키마·최신성(8~12건, 전체 카테고리 존재)·블로그 2건(poops85 원본 링크)·더미 기사 없음
- 정적: dist/index.html · dist/app.js · build_site.py · .github/workflows/update_news.yml
  * 홈 하단 보조 줄 = 관심 단지 · 임장 체크 · 부동산 뉴스 · 건의하기 (첫 방문·재방문 두 벌)
  * #v2aViewNews 전용 화면: 갱신 시각(KST) · 카테고리 칩 5개 · 뉴스 목록 · 직노20 심층 분석 · 내 조건 다시 판정하기 → input
  * body[data-v2a-view="news"] 상태 머신 CSS · 새 탭 링크 rel="noopener noreferrer"
  * build_site.py가 dist 재빌드 때 news.json을 보존 · update_news.yml 매일 08:20 KST(20 23 * * *) · workflow_dispatch
- 런타임(quickjs): news.json 로드 → 기사 카드(배지·언론사·시각·제목 새 탭·내 통장 체크 1줄·내부 액션 링크) ·
  카테고리 칩 필터 · 직노20 심층 분석 2건 · 빈 상태/네트워크 실패 폴백/다시 불러오기 · 물리 뒤로가기 홈 복귀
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
import fetch_news as fn  # noqa: E402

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
KST = timezone(timedelta(hours=9))


def _sub_block(html):
    i = html.index("<!-- ── V2A 전용 서브 화면")
    j = html.index("<!-- 상단 딥 네이비 리서치 콘솔 -->")
    return html[i:j]


def _v2a_js(app_js):
    s = app_js.index(V2A_JS_START)
    e = app_js.index(BOOT_START, s)
    return app_js[s:e]


def _news_block(html):
    i = html.index('id="v2aViewNews"')
    j = html.index("</section>", html.index('class="v2a-nws-cta"', i))
    return html[i:j]


# ════════════════════════════════════════════════════════════════════════
# 1) fetch_news.py 단위 테스트 (네트워크 없이 샘플 XML)
# ════════════════════════════════════════════════════════════════════════
GOOGLE_SAMPLE_RSS = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel><title>부동산 금리 주담대 - Google 뉴스</title>
<item>
  <title>주담대 금리 5.5% 전망..내년 전국 집값 0.6% 하락 전망 - 알파경제</title>
  <link>https://news.google.com/rss/articles/CBMiAAA?oc=5</link>
  <pubDate>Wed, 23 Dec 2026 05:44:58 GMT</pubDate>
  <source url="https://www.alphaeconomy.co.kr">알파경제</source>
</item>
<item>
  <title>&lt;b&gt;전세&lt;/b&gt; 매물 늘었지만 절반이 10억 넘어 - 매일경제</title>
  <link>https://news.google.com/rss/articles/CBMiBBB?oc=5</link>
  <pubDate>Sat, 26 Dec 2026 18:34:00 GMT</pubDate>
  <source url="https://www.mk.co.kr">매일경제</source>
</item>
</channel></rss>"""

BING_SAMPLE_RSS = """<?xml version="1.0" encoding="utf-8" ?>
<rss version="2.0" xmlns:News="https://www.bing.com/news/search?q=x">
<channel><title>전세 월세 실거래가 - Bing뉴스</title>
<item>
  <title>서울 전세 매물 늘었지만…절반이 10억 넘어</title>
  <link>http://www.bing.com/news/apiclick.aspx?ref=FexRss&amp;tid=abc&amp;url=https%3a%2f%2fwww.mk.co.kr%2fnews%2frealestate%2f12243626&amp;c=1</link>
  <description>서울 아파트 전세 물건이 7개월 새 30% 넘게 늘었지만...</description>
  <pubDate>Sat, 26 Dec 2026 18:34:00 GMT</pubDate>
  <News:Source>매일경제</News:Source>
</item>
<item>
  <title>깨진 링크 기사</title>
  <link>http://www.bing.com/news/apiclick.aspx?ref=FexRss&amp;tid=abc&amp;c=1</link>
  <pubDate>Sat, 26 Dec 2026 18:00:00 GMT</pubDate>
  <News:Source>테스트언론</News:Source>
</item>
</channel></rss>"""

BLOG_SAMPLE_RSS = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel><title>직장인 투자자 · AI 리서치</title>
<item>
  <title>현금 2억, 연봉 6천이면 5.5억 집 살 수 있을까요? 월급이 편한 안전 컷은 3.2억입니다</title>
  <link>https://blog.naver.com/pois85/224532604787?fromRss=true&amp;trackingCode=rss</link>
  <category>내집컷 단지 분석</category>
  <pubDate>Sun, 27 Dec 2026 17:30:00 +0900</pubDate>
  <description>내 집 마련을 알아보다 보면 ...</description>
</item>
<item>
  <title>연말정산 월세 세액공제 계산법 2026, 월세 50만원·80만원이면 얼마 돌려받을까요</title>
  <link>https://blog.naver.com/pois85/224532559277?fromRss=true&amp;trackingCode=rss</link>
  <category>Insight</category>
  <pubDate>Sun, 27 Dec 2026 15:15:14 +0900</pubDate>
  <description>월세 세액공제 ...</description>
</item>
<item>
  <title>현금 1억·연봉 2,000만 더 벌었는데 월 남는 돈은 -7만 원? 3구간 실거래 계산 결과</title>
  <link>https://blog.naver.com/pois85/224532339452?fromRss=true&amp;trackingCode=rss</link>
  <category>내집컷 단지 분석</category>
  <pubDate>Sun, 27 Dec 2026 14:30:00 +0900</pubDate>
  <description>3구간 실거래 ...</description>
</item>
<item>
  <title>부동산 폭락론 유튜브만 보면서 호언장담하던 직장인 성장 스토리 23화</title>
  <link>https://blog.naver.com/pois85/224532337369?fromRss=true&amp;trackingCode=rss</link>
  <category>대기업 직장인 성장 스토리</category>
  <pubDate>Sun, 27 Dec 2026 11:33:17 +0900</pubDate>
  <description>성장 스토리 ...</description>
</item>
</channel></rss>"""


class FetchNewsUnitTest(unittest.TestCase):
    def test_google_rss_parse_strips_press_suffix_and_converts_kst(self):
        items = fn.parse_google_rss(GOOGLE_SAMPLE_RSS)
        self.assertEqual(len(items), 2)
        a = items[0]
        self.assertEqual(a["title"], "주담대 금리 5.5% 전망..내년 전국 집값 0.6% 하락 전망")
        self.assertEqual(a["source"], "알파경제")
        self.assertEqual(a["url"], "https://news.google.com/rss/articles/CBMiAAA?oc=5")
        self.assertEqual(fn.iso_kst(a["published"]), "2026-12-23T14:44:58+09:00")
        b = items[1]
        self.assertEqual(b["title"], "전세 매물 늘었지만 절반이 10억 넘어")
        self.assertEqual(b["source"], "매일경제")
        self.assertEqual(fn.iso_kst(b["published"]), "2026-12-27T03:34:00+09:00")

    def test_bing_rss_restores_original_url_and_skips_broken_link(self):
        items = fn.parse_bing_rss(BING_SAMPLE_RSS)
        self.assertEqual(len(items), 1)  # url 파라미터 없는 항목은 버린다
        it = items[0]
        self.assertEqual(it["url"], "https://www.mk.co.kr/news/realestate/12243626")
        self.assertEqual(it["source"], "매일경제")
        self.assertEqual(it["title"], "서울 전세 매물 늘었지만…절반이 10억 넘어")
        self.assertEqual(fn.iso_kst(it["published"]), "2026-12-27T03:34:00+09:00")

    def test_classify_news_four_categories_and_irrelevant(self):
        cases = [
            ("주담대 금리 5.5% 전망..내년 전국 집값 0.6% 하락 전망", "rate"),
            ("은행권 대출 여력 2.2조 남았다…새해 주담대 금리 인하 경쟁", "rate"),
            ("전세난도 서러운데…주담대 금리 육박하는 전세대출 금리", "rate"),
            ("[2027 경제정책] 서울 전역·경기 12곳 토허구역 재지정 유지…장기고정금리 주담대 활성화", "policy"),
            ("[2026년 부동산·건설 10대 뉴스] 규제·금리에 흔들린 집값…건설은 양극화", "policy"),
            ("신축 아파트 잡는다…'검단 서해그랑블 라비에' 내일 청약 시작", "supply"),
            ("‘국민평형’ 84㎡ 제친 59㎡⋯분양시장 소형 아파트의 반란", "supply"),
            ("아파트 전세 피해 왔더니 ‘깡통전세’ 주의보…서울 오피스텔 전세가율 90% 육박", "price"),
            ("보증금 12.5억 그대로인데…월세로 '연 1680만원' 더 낸다 [이송렬의 부동산한입]", "price"),
            ("[기획] 서울 넘어 경기까지…월세 상승세 확산", "price"),
        ]
        for title, want in cases:
            self.assertEqual(fn.classify_news(title), want, title)
        self.assertIsNone(fn.classify_news("근로자 데리러 캄보디아 간 경주시 공무원, 인신매매 혐의 구금(종합)"))
        self.assertIsNone(fn.classify_news("대구시, 올해 취약계층 주거 지원 806건·상담 8천933건"))
        self.assertIsNone(fn.classify_news(""))
        # '시세·전세' → 전세가율·갭 / '금리·대출' → 대출 한도·월 원리금 / '청약·공급' → 자금 계획·중도금 / '정책·규제' → LTV·DSR·취득세
        check_keys = set(fn.CHECK_LINES.keys())
        self.assertEqual(check_keys, {"rate", "policy", "supply", "price"})

    def test_promotional_and_foreign_market_filter(self):
        for title in [
            "청약홈 분양정보 청약 공고 8건 ‘내가 넣을 수 있는 곳’ 찾기｜2026년 12월 27일 일정·세대수 정리",
            "서대문포레스트힐 중앙하이츠 청약 (’27. 1/4~7)",
            "분양 문의 010-1234-5678",
            "무료 상담 환영합니다",
            "강남분양 특별 할인 프로모션",
            "단지명 조회 방법",
        ]:
            self.assertTrue(fn.is_promotional(title), title)
        for title in [
            "보증금 12.5억 그대로인데…월세로 '연 1680만원' 더 낸다 [이송렬의 부동산한입]",
            "변동형 주담대 고정형보다 비싸졌나… 5대 은행 최고 6.75%와 대환 조건",
            "신축 아파트 잡는다…'검단 서해그랑블 라비에' 내일 청약 시작",
        ]:
            self.assertFalse(fn.is_promotional(title), title)
        # 해외 시장 기사 · 개인 블로그 재유통 · 광고성은 카드에서 뺀다
        pub = datetime(2026, 12, 27, 10, 0, tzinfo=KST)
        for raw in [
            {"title": "고금리에 세계 집값 16분기 연속 하락…통계 작성 이후 최장", "url": "https://a.kr/1", "source": "헤럴드경제", "published": pub},
            {"title": "주산연 내년 서울 집값 전망", "url": "https://blog.naver.com/x/1", "source": "Naver Blog", "published": pub},
            {"title": "분양 문의 010-1234-5678", "url": "https://a.kr/2", "source": "홍보", "published": pub},
            {"title": "근로자 데리러 캄보디아 간 경주시 공무원", "url": "https://a.kr/3", "source": "연합뉴스", "published": pub},
        ]:
            self.assertIsNone(fn.make_news_item(raw), raw["title"])

    def test_normalize_source_domain_names(self):
        self.assertEqual(fn.normalize_source("www.ebn.co.kr"), "EBN")
        self.assertEqual(fn.normalize_source("https://www.diarypoint.com/"), "다이어리포인트")
        self.assertEqual(fn.normalize_source("www.dt.co.kr"), "디지털타임스")
        self.assertEqual(fn.normalize_source("한국경제"), "한국경제")
        self.assertEqual(fn.normalize_source(""), "")

    def test_dedupe_by_url_title_and_same_day_near_duplicate(self):
        p = datetime(2026, 12, 27, 13, 0, tzinfo=KST)
        items = [
            {"title": "보증금 12.5억 그대로인데…월세로 '연 1680만원' 더 낸다", "url": "https://a.kr/news/1", "source": "한국경제", "publishedAt": "2026-12-27T13:00:00+09:00", "category": "price"},
            # 같은 URL(추적 파라미터만 다름)
            {"title": "완전히 다른 제목", "url": "https://a.kr/news/1?utm_source=x", "source": "한국경제", "publishedAt": "2026-12-27T13:00:00+09:00", "category": "price"},
            # 같은 제목([단독] 앞 태그만 다름)
            {"title": "[단독] 보증금 12.5억 그대로인데…월세로 '연 1680만원' 더 낸다", "url": "https://b.kr/news/2", "source": "다른언론", "publishedAt": "2026-12-27T12:00:00+09:00", "category": "price"},
            # 같은 날 사실상 같은 기사(단어 겹침)
            {"title": "물가 때문에…글로벌 집값 4년째 내리막", "url": "https://c.kr/1", "source": "한국경제", "publishedAt": "2026-12-27T17:33:00+09:00", "category": "price"},
            {"title": "물가 빼니 '역대 최장' 내리막…세계 집값에 무슨 일이", "url": "https://d.kr/2", "source": "한국경제TV", "publishedAt": "2026-12-27T12:54:00+09:00", "category": "price"},
            # 다른 날 다른 기사는 유지
            {"title": "신축 아파트 잡는다…'검단 서해그랑블 라비에' 내일 청약 시작", "url": "https://e.kr/3", "source": "위키트리", "publishedAt": "2026-12-27T10:29:00+09:00", "category": "supply"},
            {"title": "10대 건설사 올해 분양 목표 65% 달성 그쳐…내년 공급도 ‘불투명’", "url": "https://f.kr/4", "source": "핀포인트뉴스", "publishedAt": "2026-12-27T10:15:00+09:00", "category": "supply"},
        ]
        out = fn.dedupe_news(items)
        urls = [x["url"] for x in out]
        titles = [x["title"] for x in out]
        self.assertEqual(len(out), 4)  # 7건 → 같은 URL·같은 제목·같은 날 유사 기사 3건 제거
        self.assertIn("https://a.kr/news/1", urls)
        self.assertNotIn("https://a.kr/news/1?utm_source=x", urls)
        self.assertEqual(sum(1 for t in titles if "보증금 12.5억" in t), 1)
        self.assertEqual(sum(1 for t in titles if "집값" in t or "집값에" in t), 1)  # 같은 날 유사 기사 중 하나만
        self.assertIn("물가 때문에…글로벌 집값 4년째 내리막", titles)  # 먼저 들어온(최신) 쪽 유지
        self.assertIn("위키트리", [x["source"] for x in out])
        self.assertIn("핀포인트뉴스", [x["source"] for x in out])

    def test_select_news_items_balances_categories_and_sorts_newest(self):
        base = datetime(2026, 12, 27, 9, 0, tzinfo=KST)
        raws = []
        samples = {
            "rate": ["주담대 금리 인하 경쟁 시작", "은행권 대출 여력 2.2조 남았다", "변동형 주담대 금리 역전…대환 조건"],
            "policy": ["토허구역 재지정 유지…대책 발표", "대출 규제 1년…규제 변화", "재건축 안전진단 완화 정책"],
            "supply": ["검단 신축 아파트 내일 청약 시작", "올해 마지막 분양시장…청약 일정", "10대 건설사 분양 목표 달성"],
            "price": ["보증금 12.5억 그대로인데 월세 더 낸다", "서울 아파트 전세 매물 감소", "서울 넘어 경기까지 월세 상승세"],
        }
        n = 0
        for cat, titles in samples.items():
            for t in titles:
                n += 1
                raws.append({"title": t, "url": "https://news.example/%d" % n, "source": "테스트언론",
                             "published": base - timedelta(hours=n)})
        # price를 아주 최신으로 몰아도 카테고리 균형(12건 → 3/3/3/3)이 지켜진다
        raws[9]["published"] = base + timedelta(hours=5)
        raws.append({"title": "분양 문의 010-1234-5678 프로모션", "url": "https://news.example/ad", "source": "광고", "published": base})
        raws.append({"title": "근로자 데리러 캄보디아 간 공무원 구금", "url": "https://news.example/no", "source": "연합뉴스", "published": base})
        picked = fn.select_news_items(raws, max_items=12)
        self.assertEqual(len(picked), 12)
        counts = {}
        for it in picked:
            counts[it["category"]] = counts.get(it["category"], 0) + 1
        self.assertEqual(counts, {"rate": 3, "policy": 3, "supply": 3, "price": 3})
        # 최신순 정렬
        dates = [it["publishedAt"] for it in picked]
        self.assertEqual(dates, sorted(dates, reverse=True))
        # 카드에 '내 통장 체크 1줄'과 내부 화면 링크가 붙는다
        for it in picked:
            self.assertEqual(it["check"], fn.CHECK_LINES[it["category"]])
            self.assertIn(it["actionView"], fn.ACTION_VIEWS)
            self.assertTrue(it["actionLabel"].endswith("→"))
            self.assertEqual(len(it["id"]), 10)
        # 8건만 요청하면 카테고리당 2건
        picked8 = fn.select_news_items(raws, max_items=8)
        c8 = {}
        for it in picked8:
            c8[it["category"]] = c8.get(it["category"], 0) + 1
        self.assertEqual(c8, {"rate": 2, "policy": 2, "supply": 2, "price": 2})

    def test_blog_rss_selection_and_clean_url(self):
        posts = fn.parse_blog_rss(BLOG_SAMPLE_RSS)
        self.assertEqual(len(posts), 4)
        picked = fn.select_blog_posts(posts, max_items=2)
        self.assertEqual(len(picked), 2)
        self.assertIn("현금 2억, 연봉 6천이면 5.5억", picked[0]["title"])
        self.assertIn("3구간 실거래", picked[1]["title"])
        # fromRss·trackingCode 추적 파라미터 제거, 원본 블로그 링크 유지
        for b in picked:
            self.assertEqual(b["url"], fn.clean_blog_url(b["url"]))
            self.assertTrue(b["url"].startswith("https://blog.naver.com/pois85/"))
            self.assertNotIn("?", b["url"])
            self.assertEqual(b["publishedAt"][-6:], "+09:00")
        # 연말정산 세액공제(월세만 있는 Insight 글)·성장 스토리는 제외
        self.assertFalse(any("세액공제" in b["title"] for b in picked))
        self.assertFalse(any("성장 스토리" in b["title"] for b in picked))

    def test_build_payload_schema(self):
        now = datetime(2026, 12, 27, 18, 5, 44, tzinfo=KST)
        payload = fn.build_payload([], [], updated_at=now)
        self.assertEqual(payload["version"], 1)
        self.assertEqual(payload["updatedAt"], "2026-12-27T18:05:44+09:00")
        self.assertEqual(payload["updatedAtLabel"], "2026-12-27 18:05 KST")
        self.assertEqual([c["key"] for c in payload["categories"]], ["all", "rate", "policy", "supply", "price"])
        self.assertEqual([c["label"] for c in payload["categories"]], ["전체", "금리·대출", "정책·규제", "청약·공급", "시세·전세"])
        self.assertEqual(payload["items"], [])
        self.assertEqual(payload["blog"], [])

    def test_collect_falls_back_to_bing_when_google_fails(self):
        pub = datetime(2026, 12, 27, 10, 0, tzinfo=KST)
        bing_raw = [
            {"title": "신축 아파트 잡는다…검단 청약 시작", "url": "https://mk.co.kr/1", "source": "매일경제", "published": pub},
            {"title": "주담대 금리 인하 경쟁…은행권 대출 여력", "url": "https://mk.co.kr/2", "source": "매일경제", "published": pub - timedelta(hours=1)},
            {"title": "보증금 그대로인데 월세는 오른다", "url": "https://mk.co.kr/3", "source": "매일경제", "published": pub - timedelta(hours=2)},
            {"title": "토허구역 재지정 유지…부동산 대책", "url": "https://mk.co.kr/4", "source": "매일경제", "published": pub - timedelta(hours=3)},
        ]
        with mock.patch.object(fn, "fetch_google_news", side_effect=RuntimeError("HTTP 503")), \
             mock.patch.object(fn, "fetch_bing_news", return_value=bing_raw), \
             mock.patch.object(fn, "fetch_blog_posts", return_value=[]):
            payload, source, warnings = fn.collect(timeout=1, log=lambda *_: None)
        self.assertEqual(source, "bing_news_rss")
        self.assertEqual(len(payload["items"]), 4)
        self.assertEqual(payload["newsSource"], "bing_news_rss")
        self.assertTrue(any("Google News RSS 실패" in w for w in warnings))
        self.assertEqual({it["category"] for it in payload["items"]}, {"rate", "policy", "supply", "price"})
        self.assertEqual(payload["blog"], [])

    def test_collect_raises_when_no_news_at_all(self):
        with mock.patch.object(fn, "fetch_google_news", side_effect=RuntimeError("HTTP 503")), \
             mock.patch.object(fn, "fetch_bing_news", side_effect=RuntimeError("timeout")), \
             mock.patch.object(fn, "fetch_blog_posts", return_value=[]):
            with self.assertRaises(RuntimeError):
                fn.collect(timeout=1, log=lambda *_: None)

    def test_main_keeps_existing_file_when_collect_fails(self):
        with tempfile.TemporaryDirectory() as td:
            out = os.path.join(td, "news.json")
            with open(out, "w", encoding="utf-8") as f:
                f.write('{"keep": true}')
            with mock.patch.object(fn, "collect", side_effect=RuntimeError("수집 실패")):
                rc = fn.main(["--out", out])
            self.assertEqual(rc, 1)
            with open(out, encoding="utf-8") as f:
                self.assertEqual(f.read(), '{"keep": true}')

    def test_queries_and_endpoints_match_brief(self):
        self.assertEqual(fn.NEWS_QUERIES, ["부동산 금리 주담대", "아파트 청약 분양 규제", "전세 월세 실거래가"])
        self.assertIn("https://news.google.com/rss/search?q={q}&hl=ko&gl=KR&ceid=KR:ko", fn.GOOGLE_NEWS_RSS)
        self.assertEqual(fn.BLOG_RSS_URL, "https://rss.blog.naver.com/pois85.xml")
        self.assertIn("when:14d", fn.NEWS_QUERY_WINDOW)


# ════════════════════════════════════════════════════════════════════════
# 2) 실제 dist/news.json 검증 — 진짜 최신 기사인지
# ════════════════════════════════════════════════════════════════════════
class DistNewsJsonTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = os.path.join(DIST, "news.json")
        with open(path, encoding="utf-8") as f:
            cls.raw = f.read()
        cls.data = json.loads(cls.raw)

    def _dt(self, s):
        self.assertIsInstance(s, str, s)
        self.assertTrue(s.endswith("+09:00"), s)
        return datetime.fromisoformat(s)

    def test_top_level_schema_and_categories(self):
        d = self.data
        self.assertEqual(d["version"], 1)
        upd = self._dt(d["updatedAt"])
        self.assertGreaterEqual(upd.year, 2026)
        self.assertRegex(d["updatedAtLabel"], r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2} KST$")
        self.assertIn(d["newsSource"], ("google_news_rss", "bing_news_rss", "google_news_rss+bing_news_rss"))
        self.assertEqual([c["key"] for c in d["categories"]], ["all", "rate", "policy", "supply", "price"])
        self.assertEqual([c["label"] for c in d["categories"]], ["전체", "금리·대출", "정책·규제", "청약·공급", "시세·전세"])

    def test_items_are_real_latest_news_8_to_12(self):
        d = self.data
        items = d["items"]
        self.assertGreaterEqual(len(items), 8)
        self.assertLessEqual(len(items), 12)
        upd = datetime.fromisoformat(d["updatedAt"])
        ids, titles, urls, cats = set(), set(), set(), {}
        for it in items:
            for key in ("id", "title", "url", "source", "publishedAt", "category", "categoryLabel", "check", "actionLabel", "actionView"):
                self.assertIn(key, it, it.get("title"))
                self.assertTrue(str(it[key]).strip(), key)
            self.assertEqual(len(it["id"]), 10)
            self.assertNotIn(it["id"], ids)
            ids.add(it["id"])
            self.assertNotIn(it["title"], titles)
            titles.add(it["title"])
            self.assertNotIn(it["url"], urls)
            urls.add(it["url"])
            self.assertTrue(re.match(r"^https?://", it["url"]), it["url"])
            self.assertGreaterEqual(len(it["title"]), 8, it["title"])
            self.assertNotIn(it["source"], ("뉴스", ""), it["title"])
            self.assertFalse(re.match(r"^https?://|^www\.", it["source"]), it["source"])
            cat = it["category"]
            self.assertIn(cat, fn.CATEGORY_KEYS, it["title"])
            self.assertEqual(it["categoryLabel"], fn.CATEGORY_LABELS[cat])
            self.assertEqual(it["check"], fn.CHECK_LINES[cat])
            self.assertIn(it["actionView"], fn.ACTION_VIEWS)
            self.assertTrue(it["actionLabel"].endswith("→"))
            pub = self._dt(it["publishedAt"])
            # 실제 최신 기사 — 갱신 시각보다 미래일 수 없고, 45일 넘게 묵은 기사는 섞이지 않는다
            self.assertLessEqual(pub, upd + timedelta(minutes=5), it["title"])
            self.assertGreaterEqual(pub, upd - timedelta(days=45), it["title"])
            cats[cat] = cats.get(cat, 0) + 1
            for bad in ("테스트", "더미", "dummy", "example.com", "샘플", "lorem"):
                self.assertNotIn(bad, it["title"].lower(), it["title"])
        # 카테고리 필터 칩 4개가 모두 살아 있다
        self.assertEqual(set(cats.keys()), {"rate", "policy", "supply", "price"}, cats)
        # 최신순
        pub_list = [it["publishedAt"] for it in items]
        self.assertEqual(pub_list, sorted(pub_list, reverse=True))

    def test_blog_section_two_recent_pois85_posts(self):
        blog = self.data["blog"]
        self.assertEqual(len(blog), 2)
        for b in blog:
            self.assertTrue(b["url"].startswith("https://blog.naver.com/pois85/"), b["url"])
            self.assertNotIn("?", b["url"])
            self.assertNotIn("fromRss", b["url"])
            self.assertGreaterEqual(len(b["title"]), 8)
            self._dt(b["publishedAt"])
            self.assertTrue(b["category"])
        pub = [b["publishedAt"] for b in blog]
        self.assertEqual(pub, sorted(pub, reverse=True))
        self.assertNotEqual(blog[0]["url"], blog[1]["url"])


# ════════════════════════════════════════════════════════════════════════
# 3) 정적 검사 — HTML · CSS · JS · build_site.py · 워크플로
# ════════════════════════════════════════════════════════════════════════
class RealEstateNewsStaticTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(DIST, "index.html"), encoding="utf-8") as f:
            cls.index = f.read()
        with open(os.path.join(DIST, "app.js"), encoding="utf-8") as f:
            cls.app = f.read()
        with open(os.path.join(REPO_ROOT, "build_site.py"), encoding="utf-8-sig") as f:
            cls.source = f.read()
        cls.sub = _sub_block(cls.index)
        cls.news = _news_block(cls.index)

    def test_app_js_matches_dist_and_syntax(self):
        self.assertEqual(self.app, bs.APP_JS_CODE)
        if esprima is not None:
            esprima.parseScript(self.app)

    def test_home_footer_secondary_row_has_news_button_in_both_rows(self):
        html = self.index
        home = html[html.index('id="v2aHome"'):html.index('id="v2aSub"')]
        foot = home[home.index('<footer class="v2a-links">'):home.index("</footer>")]
        self.assertEqual(foot.count(">관심 단지</button>"), 2)
        self.assertEqual(foot.count(">임장 체크</button>"), 2)
        self.assertEqual(foot.count(">부동산 뉴스</button>"), 2)
        self.assertEqual(foot.count(">건의하기</button>"), 2)
        self.assertEqual(foot.count("onclick=\"v2aOpenView('news')\">부동산 뉴스</button>"), 2)
        for row_cls in ("v2a-foot-first", "v2a-foot-return"):
            row = foot[foot.index(row_cls):foot.index("</div>", foot.index(row_cls))]
            order = [row.index("관심 단지"), row.index("임장 체크"), row.index("부동산 뉴스"), row.index("건의하기")]
            self.assertEqual(order, sorted(order), row_cls)
        # 360~390px 한 줄: nowrap 유지 + 부동산 뉴스가 들어가도 줄바꿈/넘침 없도록 줄바꿈 금지 스타일 유지
        self.assertIn(".v2a-l1 { display: flex; align-items: center; justify-content: center; gap: 6px; height: 18px; white-space: nowrap;", self.index)

    def test_home_footer_news_button_highlighted_terracotta_with_dot(self):
        """하단 보조 줄 '부동산 뉴스'만 테라코타 글자 + 5px 점으로 강조, 나머지 3개 버튼은 그대로."""
        html = self.index
        home = html[html.index('id="v2aHome"'):html.index('id="v2aSub"')]
        foot = home[home.index('<footer class="v2a-links">'):home.index("</footer>")]
        # 첫 방문·재방문 두 벌 모두 '부동산 뉴스' 버튼에만 v2a-lk-news 클래스
        self.assertEqual(foot.count("class=\"v2a-lk v2a-lk-news\" onclick=\"v2aOpenView('news')\">부동산 뉴스</button>"), 2)
        self.assertEqual(foot.count("v2a-lk-news"), 2)
        self.assertEqual(foot.count('class="v2a-lk"'), 6)  # 관심 단지·임장 체크·건의하기 × 2벌
        for label, handler in (("관심 단지", "v2aOpenView('watch')"), ("임장 체크", "v2aLink('imjang')"), ("건의하기", "v2aOpenView('feedback')")):
            self.assertEqual(foot.count('class="v2a-lk" onclick="%s">%s</button>' % (handler, label)), 2)
        # 전용 CSS(테라코타 #C85D37 + 700 + 5px 원형 점) — build_site.py 원본과 dist/index.html 모두 동일, 줄 높이 18px 유지
        for block in (html, self.source):
            self.assertIn(".v2a-lk.v2a-lk-news { display: inline-flex; align-items: center; gap: 4px; color: #C85D37; font-weight: 700; }", block)
            self.assertIn('.v2a-lk.v2a-lk-news::before { content: ""; width: 5px; height: 5px; border-radius: 50%; background: #C85D37; flex: 0 0 auto; }', block)
            self.assertIn(".v2a-l1 { display: flex; align-items: center; justify-content: center; gap: 6px; height: 18px; white-space: nowrap;", block)
        # 빌더 원본 출력(build_v2a_home_html)도 같은 마크업
        t = {"verdict_key": "risk", "verdict_txt": "위험", "sale_short": "5.8억", "net_man": 520,
             "pmt": 199, "mgmt": 60, "remain": 261, "pct": 38, "note": "n", "anchor": None}
        built = bs.build_v2a_home_html(10, t)
        self.assertEqual(built.count("class=\"v2a-lk v2a-lk-news\" onclick=\"v2aOpenView('news')\">부동산 뉴스</button>"), 2)
        self.assertEqual(built.count("v2a-lk-news"), 2)

    def test_news_view_markup(self):
        sub = self.sub
        self.assertEqual(sub.count('id="v2aViewNews"'), 1)
        self.assertIn('<section class="v2a-view" id="v2aViewNews" aria-label="부동산 뉴스">', sub)
        news = self.news
        # 상단: 제목(공통 상단 바가 '부동산 뉴스' 표시) + 실제 갱신 시각(KST) + 카테고리 필터 칩 5개
        self.assertEqual(len(re.findall(r'class="v2a-nws-chip(?: on)?"', news)), 5)
        self.assertEqual(news.count('<div class="v2a-nws-chips" role="group" aria-label="뉴스 카테고리">'), 1)
        for key, label in [("all", "전체"), ("rate", "금리·대출"), ("policy", "정책·규제"), ("supply", "청약·공급"), ("price", "시세·전세")]:
            self.assertIn('id="v2aNewsChip-%s"' % key, news)
            self.assertIn("onclick=\"v2aNewsCat('%s')\">%s</button>" % (key, label), news)
        self.assertIn('id="v2aNewsUpdated"', news)
        self.assertIn('id="v2aNewsList"', news)
        self.assertIn('id="v2aNewsMeta"', news)
        # 직노20 심층 분석 섹션
        self.assertIn('id="v2aNewsBlog" aria-label="직노20 심층 분석" hidden', news)
        # 맨 아래 작은 CTA → 기존 input 뷰
        self.assertIn("onclick=\"v2aOpenView('input')\">내 조건 다시 판정하기 →</button>", news)
        # 새 마크업 이모지 없음
        for bad in ["🔗", "⭐", "⚖️", "🔥", "✨", "💡", "🚀", "📰"]:
            self.assertNotIn(bad, news, bad)

    def test_news_view_state_machine_css_and_title(self):
        html = self.index
        self.assertIn('body.v2a-on[data-v2a-view="news"] #v2aSub { display: block; }', html)
        self.assertIn('body.v2a-on[data-v2a-view="news"] #v2aHome { display: none !important; }', html)
        self.assertIn('body[data-v2a-view="news"] #v2aViewNews { display: block; }', html)
        for rule in [".v2a-nws-chip {", ".v2a-nws-chip.on {", ".v2a-ncard {", ".v2a-nc-badge {", ".v2a-nc-check {",
                     ".v2a-nc-act {", ".v2a-nws-blog {", ".v2a-nws-bcard {", ".v2a-nws-empty {", ".v2a-nws-retry {", ".v2a-nws-ctabtn {"]:
            self.assertIn(rule, html)
        self.assertIn('news: "부동산 뉴스"', self.app)
        # 모든 서브 화면 위 공통 ← 홈 버튼(#v2aSubBar/#v2aBackBtn)을 news 화면도 그대로 쓴다
        bar = self.sub[self.sub.index('id="v2aSubBar"'):self.sub.index("</header>", self.sub.index('id="v2aSubBar"'))]
        self.assertIn('id="v2aBackBtn" onclick="v2aGoHome()" aria-label="홈으로 돌아가기"', bar)
        self.assertIn('<h2 class="v2a-subtitle" id="v2aSubTitle">', bar)

    def test_js_contract_strings_and_safe_external_links(self):
        js = _v2a_js(self.app)
        for needle in [
            "var V2A_NEWS_CATS = [\"all\", \"rate\", \"policy\", \"supply\", \"price\"];",
            "var V2A_NEWS_CAT_LABEL = { all: \"전체\", rate: \"금리·대출\", policy: \"정책·규제\", supply: \"청약·공급\", price: \"시세·전세\" };",
            "function v2aNewsKstLabel(iso)",
            "function v2aNewsRelTime(iso)",
            "function v2aNewsLoad(force)",
            "function v2aNewsApply(data)",
            "function v2aNewsFail()",
            "function v2aNewsReload()",
            "function v2aNewsCat(cat)",
            "function v2aNewsItems(cat)",
            "function v2aNewsCardHtml(it)",
            "function v2aNewsBlogHtml(list)",
            "function v2aRenderNews()",
            'fetch("/news.json", { cache: "no-store" })',
            "if (view !== \"news\" && [\"buy\", \"survive\", \"input\", \"card\", \"search\", \"watch\", \"feedback\", \"rank\", \"myhomes\"].indexOf(view) === -1 && view !== \"changes\") view = \"home\";",
            'else if (view === "news") v2aRenderNews();',
            'if (view === "news") { V2A_NEWS_CAT = "all"; }',
            "내 통장 체크",
            "직노20 심층 분석",
            "뉴스를 불러오지 못했어요",
            "다시 불러오기",
            "오늘 올라온 부동산 뉴스가 아직 없어요",
            "이 카테고리 뉴스가 없어요",
            "내 조건 다시 판정하기 →",
        ]:
            self.assertIn(needle, js, needle)
        # 기사 링크(원문)·블로그 링크 모두 새 탭 + rel="noopener noreferrer"
        self.assertGreaterEqual(js.count('target="_blank" rel="noopener noreferrer"'), 2)
        self.assertIn('function v2aNewsSafeUrl(u) { u = String(u == null ? "" : u); return /^https?:\\/\\//i.test(u) ? u : ""; }', js)
        for bad in ["🔗", "⭐", "⚖️", "🔥", "✨", "💡", "🚀"]:
            self.assertNotIn(bad, js, bad)

    def test_build_site_preserves_news_json_across_rebuild(self):
        src = self.source
        # dist를 비우기(shutil.rmtree) 전에 dist/news.json을 읽어 두고, 빌드 끝에 그대로 복원한다
        read_at = src.index('_news_json_path = os.path.join("dist", "news.json")')
        rmtree_at = src.index('shutil.rmtree("dist")', read_at)
        restore_at = src.index('if _news_json_raw is not None:', rmtree_at)
        self.assertLess(read_at, rmtree_at)
        self.assertLess(rmtree_at, restore_at)
        self.assertIn('"dist/news.json"', src[restore_at:restore_at + 400])
        self.assertIn('f.write(_news_json_raw)', src[restore_at:restore_at + 400])

    def test_github_workflow_daily_0820_kst_and_dispatch(self):
        wf_path = os.path.join(REPO_ROOT, ".github", "workflows", "update_news.yml")
        if not os.path.exists(wf_path):
            # GitHub App 토큰에 workflows 쓰기 권한이 없어 워크플로 파일은 별도 추가 전이다.
            # (사용자가 추가하면 이 테스트가 그때부터 내용을 검사한다)
            self.skipTest(".github/workflows/update_news.yml 미커밋 — workflows 권한 제한으로 별도 추가 대기")
        with open(wf_path, encoding="utf-8") as f:
            wf = f.read()
        # 매일 08:20 KST = UTC 23:20 → cron '20 23 * * *'
        self.assertIn("cron: '20 23 * * *'", wf)
        self.assertEqual((23 + 9) % 24, 8)
        self.assertIn("workflow_dispatch:", wf)
        self.assertIn("python scripts/fetch_news.py --out dist/news.json", wf)
        self.assertIn("git add dist/news.json", wf)
        self.assertIn("contents: write", wf)
        self.assertNotIn("pip install", wf)  # 표준 라이브러리만 — 추가 설치 0
        self.assertNotIn("merge", wf.lower())


# ════════════════════════════════════════════════════════════════════════
# 4) 런타임(quickjs) — 실제 V2A JS로 뉴스 화면 동작 검증
# ════════════════════════════════════════════════════════════════════════
NEWS_HARNESS_HEAD = r'''
var __out = {};
var __fetchCalls = [];
var __fetchMode = "ok";     // ok | http500 | throw
var __newsPayload = null;
var __histBacks = 0, __histPushes = 0, __histReplaces = 0;
var __winListeners = [];
var __toasts = [];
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
  DATA_DATE: "2026.12.27", history: __hist, location: { href: "https://x/" },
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
var curMode = "LIVE", curRegion = "ALL", curCash = 30000, curIncome = 10000, curHouses = 1, curFirstHome = 0, curNetMonthly = 0, curSggs = [];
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
function getSavedCondition() { return null; }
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
  return new __FakeP({ ok: ok, json: function () { return __newsPayload; } }, false);
}
'''


def _run_news(body_js, payload=None, fetch_mode="ok"):
    if quickjs is None:
        raise unittest.SkipTest("quickjs 패키지가 없어 실행 테스트를 건너뜁니다")
    ctx = quickjs.Context()
    ctx.eval(NEWS_HARNESS_HEAD)
    ctx.eval("__newsPayload = " + json.dumps(payload, ensure_ascii=False) + "; __fetchMode = " + json.dumps(fetch_mode) + ";")
    ctx.eval(_v2a_js(bs.APP_JS_CODE))
    ctx.eval("V2A_ON = true; document.body.classList.add('v2a-on'); V2A_VIEW = 'home';")
    ctx.eval(body_js)
    return json.loads(ctx.eval("JSON.stringify(__out)"))


def _sample_payload(now_iso, updated_iso="2026-12-27T18:05:44+09:00"):
    return {
        "version": 1,
        "updatedAt": updated_iso,
        "updatedAtLabel": "2026-12-27 18:05 KST",
        "newsSource": "google_news_rss",
        "categories": [{"key": "all", "label": "전체"}, {"key": "rate", "label": "금리·대출"}, {"key": "policy", "label": "정책·규제"},
                       {"key": "supply", "label": "청약·공급"}, {"key": "price", "label": "시세·전세"}],
        "items": [
            {"id": "aaaaaaaaaa", "title": "보증금 12.5억 그대로인데…월세로 '연 1680만원' 더 낸다", "url": "https://news.google.com/rss/articles/CBMiAAA?oc=5",
             "source": "한국경제", "publishedAt": now_iso, "category": "price", "categoryLabel": "시세·전세",
             "check": "전세가율·갭 변화가 실부담에 바로 반영됩니다", "actionLabel": "내 예산에 드는 집 보기 →", "actionView": "buy"},
            {"id": "bbbbbbbbbb", "title": "은행권 대출 여력 2.2조 남았다…새해 주담대 금리 인하 경쟁", "url": "https://news.google.com/rss/articles/CBMiBBB?oc=5",
             "source": "OBC 뉴스", "publishedAt": "2026-12-27T09:25:24+09:00", "category": "rate", "categoryLabel": "금리·대출",
             "check": "대출 한도·월 원리금 변화 여부를 내 조건에서 다시 확인해 보세요", "actionLabel": "내 조건으로 버틸 수 있는 집 보기 →", "actionView": "survive"},
            {"id": "cccccccccc", "title": "신축 아파트 잡는다…'검단 서해그랑블 라비에' 내일 청약 시작", "url": "https://news.google.com/rss/articles/CBMiCCC?oc=5",
             "source": "위키트리", "publishedAt": "2026-12-27T10:29:00+09:00", "category": "supply", "categoryLabel": "청약·공급",
             "check": "자금 계획·중도금 이자 조건을 먼저 체크해 보세요", "actionLabel": "내 집 마련 자금 계획 보기 →", "actionView": "input"},
            {"id": "dddddddddd", "title": "[2026년 부동산·건설 10대 뉴스] 규제·금리에 흔들린 집값…건설은 양극화", "url": "https://news.google.com/rss/articles/CBMiDDD?oc=5",
             "source": "대한데일리", "publishedAt": "2026-12-21T16:36:30+09:00", "category": "policy", "categoryLabel": "정책·규제",
             "check": "LTV·DSR·취득세 적용 시점을 원문에서 확인하세요", "actionLabel": "내 조건 다시 판정하기 →", "actionView": "input"},
        ],
        "blog": [
            {"title": "현금 2억, 연봉 6천이면 5.5억 집 살 수 있을까요? 월급이 편한 안전 컷은 3.2억입니다",
             "url": "https://blog.naver.com/pois85/224532604787", "publishedAt": "2026-12-27T17:30:00+09:00", "category": "내집컷 단지 분석"},
            {"title": "현금 1억·연봉 2,000만 더 벌었는데 월 남는 돈은 -7만 원? 3구간 실거래 계산 결과",
             "url": "https://blog.naver.com/pois85/224532339452", "publishedAt": "2026-12-27T14:30:00+09:00", "category": "내집컷 단지 분석"},
        ],
    }


@unittest.skipIf(quickjs is None, "quickjs 없음")
class NewsViewRuntimeTest(unittest.TestCase):
    def test_open_news_view_loads_json_and_renders_cards_chips_blog(self):
        now = datetime.now(KST) - timedelta(hours=3, minutes=5)
        payload = _sample_payload(now.replace(microsecond=0).isoformat())
        out = _run_news(r'''
          v2aOpenView("news");
          __out.view = { view: V2A_VIEW, attr: __bodyAttr["data-v2a-view"], title: __mk("v2aSubTitle").textContent,
                         subHidden: __mk("v2aSub").hidden, actHidden: __mk("v2aSubAct").hidden, sbHidden: __mk("v2aSubSearch").hidden };
          __out.fetch = __fetchCalls.map(function (c) { return { url: c.url, cache: c.opts && c.opts.cache }; });
          __out.state = __v2aNews.state;
          __out.updated = __mk("v2aNewsUpdated").textContent;
          __out.meta = __mk("v2aNewsMeta").innerHTML;
          __out.list = __mk("v2aNewsList").innerHTML;
          __out.blog = { html: __mk("v2aNewsBlog").innerHTML, hidden: __mk("v2aNewsBlog").hidden };
          __out.chips = {
            all: __mk("v2aNewsChip-all").classList.contains("on"), rate: __mk("v2aNewsChip-rate").classList.contains("on"),
            price: __mk("v2aNewsChip-price").classList.contains("on"), allPressed: __mk("v2aNewsChip-all").getAttribute("aria-pressed")
          };
          __out.cards = (__mk("v2aNewsList").innerHTML.match(/class="v2a-ncard"/g) || []).length;
          __out.html = __out.list;
        ''', payload)
        self.assertEqual(out["view"]["view"], "news")
        self.assertEqual(out["view"]["attr"], "news")
        self.assertEqual(out["view"]["title"], "부동산 뉴스")
        self.assertFalse(out["view"]["subHidden"])  # ← 홈 고정 상단 바가 있는 #v2aSub 표시
        self.assertTrue(out["view"]["actHidden"])
        self.assertTrue(out["view"]["sbHidden"])
        self.assertEqual(out["fetch"], [{"url": "/news.json", "cache": "no-store"}])
        self.assertEqual(out["state"], "ready")
        self.assertEqual(out["updated"], "12월 27일 18:05 KST 갱신")
        self.assertIn("<b>전체 4건</b>", out["meta"])
        html = out["list"]
        self.assertEqual(out["cards"], 4)
        # 카드 구성: 카테고리 배지 + 언론사 + 게시 시각(상대) + 실제 제목 새 탭 + 내 통장 체크 1줄 + 내부 액션 링크
        self.assertIn('<span class="v2a-nc-badge v2a-nc-b-price">시세·전세</span>', html)
        self.assertIn('<span class="v2a-nc-src">한국경제</span>', html)
        self.assertIn('<span class="v2a-nc-time">3시간 전</span>', html)
        self.assertIn('<a class="v2a-nc-title" href="https://news.google.com/rss/articles/CBMiAAA?oc=5" target="_blank" rel="noopener noreferrer">보증금 12.5억 그대로인데…월세로 &#39;연 1680만원&#39; 더 낸다</a>', html)
        self.assertIn('<span class="v2a-nc-k">내 통장 체크</span>', html)
        self.assertIn('<p class="v2a-nc-c">전세가율·갭 변화가 실부담에 바로 반영됩니다</p>', html)
        self.assertIn('<button type="button" class="v2a-nc-act" onclick="v2aOpenView(\'buy\')">내 예산에 드는 집 보기 →</button>', html)
        self.assertIn("onclick=\"v2aOpenView('survive')\">내 조건으로 버틸 수 있는 집 보기 →</button>", html)
        self.assertIn("onclick=\"v2aOpenView('input')\">내 집 마련 자금 계획 보기 →</button>", html)
        self.assertIn("규제·금리에 흔들린 집값", html)
        self.assertIn("12/21", html)  # 오래된 기사는 날짜로
        # 직노20 심층 분석 2건 (새 탭 + noopener)
        self.assertFalse(out["blog"]["hidden"])
        self.assertIn("직노20 심층 분석", out["blog"]["html"])
        self.assertIn('<a class="v2a-nws-bcard" href="https://blog.naver.com/pois85/224532604787" target="_blank" rel="noopener noreferrer">', out["blog"]["html"])
        self.assertIn("현금 1억·연봉 2,000만", out["blog"]["html"])
        self.assertEqual(out["blog"]["html"].count("v2a-nws-bcard"), 2)
        # 칩 상태: 전체 ON
        self.assertTrue(out["chips"]["all"])
        self.assertFalse(out["chips"]["rate"])
        self.assertEqual(out["chips"]["allPressed"], "true")

    def test_category_chip_filters_and_empty_category_fallback(self):
        now = datetime.now(KST) - timedelta(hours=1)
        payload = _sample_payload(now.replace(microsecond=0).isoformat())
        payload["items"] = [it for it in payload["items"] if it["category"] != "policy"]
        out = _run_news(r'''
          v2aOpenView("news");
          v2aNewsCat("rate");
          __out.rate = { cat: V2A_NEWS_CAT, html: __mk("v2aNewsList").innerHTML, meta: __mk("v2aNewsMeta").innerHTML,
                         on: __mk("v2aNewsChip-rate").classList.contains("on"), allOn: __mk("v2aNewsChip-all").classList.contains("on"),
                         pressed: __mk("v2aNewsChip-rate").getAttribute("aria-pressed") };
          v2aNewsCat("policy");   // 이 카테고리 기사가 없을 때
          __out.policy = { html: __mk("v2aNewsList").innerHTML, meta: __mk("v2aNewsMeta").innerHTML };
          v2aNewsCat("bogus");    // 알 수 없는 값 → 전체
          __out.bogus = { cat: V2A_NEWS_CAT, cards: (__mk("v2aNewsList").innerHTML.match(/class="v2a-ncard"/g) || []).length };
          v2aNewsCat("all");
          __out.allCards = (__mk("v2aNewsList").innerHTML.match(/class="v2a-ncard"/g) || []).length;
        ''', payload)
        self.assertEqual(out["rate"]["cat"], "rate")
        self.assertIn("주담대 금리 인하 경쟁", out["rate"]["html"])
        self.assertNotIn("보증금 12.5억", out["rate"]["html"])
        self.assertEqual(out["rate"]["html"].count('class="v2a-ncard"'), 1)
        self.assertIn("<b>금리·대출 1건</b>", out["rate"]["meta"])
        self.assertTrue(out["rate"]["on"])
        self.assertFalse(out["rate"]["allOn"])
        self.assertEqual(out["rate"]["pressed"], "true")
        self.assertIn("이 카테고리 뉴스가 없어요", out["policy"]["html"])
        self.assertIn("전체 뉴스 보기", out["policy"]["html"])
        self.assertIn("onclick=\"v2aNewsCat('all')\">전체 뉴스 보기</button>", out["policy"]["html"])
        self.assertEqual(out["bogus"]["cat"], "all")
        self.assertEqual(out["bogus"]["cards"], 3)
        self.assertEqual(out["allCards"], 3)

    def test_network_failure_and_empty_state_fallback_then_reload(self):
        now = datetime.now(KST) - timedelta(hours=1)
        payload = _sample_payload(now.replace(microsecond=0).isoformat())
        body = r'''
          v2aOpenView("news");
          __out.err = { state: __v2aNews.state, html: __mk("v2aNewsList").innerHTML, upd: __mk("v2aNewsUpdated").textContent,
                        blogHidden: __mk("v2aNewsBlog").hidden };
          // 다시 불러오기 → 성공
          __fetchMode = "ok";
          v2aNewsReload();
          __out.reloaded = { state: __v2aNews.state, cards: (__mk("v2aNewsList").innerHTML.match(/class="v2a-ncard"/g) || []).length,
                             fetches: __fetchCalls.length };
        '''
        out = _run_news(body, payload, fetch_mode="http500")
        self.assertEqual(out["err"]["state"], "error")
        self.assertIn("뉴스를 불러오지 못했어요", out["err"]["html"])
        self.assertIn("다시 불러오기", out["err"]["html"])
        self.assertIn("onclick=\"v2aNewsReload()\"", out["err"]["html"])
        self.assertTrue(out["err"]["blogHidden"])
        self.assertEqual(out["reloaded"]["state"], "ready")
        self.assertEqual(out["reloaded"]["cards"], 4)
        self.assertEqual(out["reloaded"]["fetches"], 2)

        # fetch 자체가 던져도 깨지지 않는다
        out2 = _run_news(r'''v2aOpenView("news"); __out.err = { state: __v2aNews.state, html: __mk("v2aNewsList").innerHTML };''', payload, fetch_mode="throw")
        self.assertEqual(out2["err"]["state"], "error")
        self.assertIn("뉴스를 불러오지 못했어요", out2["err"]["html"])

        # 빈 목록(자동 수집이 아직 0건) → 안내 문구
        empty = {"version": 1, "updatedAt": "2026-12-27T18:05:44+09:00", "categories": [], "items": [], "blog": []}
        out3 = _run_news(r'''v2aOpenView("news"); __out.empty = { html: __mk("v2aNewsList").innerHTML, blogHidden: __mk("v2aNewsBlog").hidden };''', empty)
        self.assertIn("오늘 올라온 부동산 뉴스가 아직 없어요", out3["empty"]["html"])
        self.assertTrue(out3["empty"]["blogHidden"])

        # items 자체가 없는 잘못된 JSON → 실패 폴백
        out4 = _run_news(r'''v2aOpenView("news"); __out.bad = { state: __v2aNews.state, html: __mk("v2aNewsList").innerHTML };''', {"version": 1})
        self.assertEqual(out4["bad"]["state"], "error")
        self.assertIn("뉴스를 불러오지 못했어요", out4["bad"]["html"])

    def test_invalid_action_view_and_unsafe_url_are_neutralized(self):
        now = datetime.now(KST) - timedelta(hours=2)
        payload = _sample_payload(now.replace(microsecond=0).isoformat())
        payload["items"] = [
            {"id": "eeeeeeeeee", "title": "안전하지 않은 링크 테스트 기사 제목", "url": "javascript:alert(1)", "source": "테스트",
             "publishedAt": "2026-12-27T09:00:00+09:00", "category": "rate", "categoryLabel": "금리·대출",
             "check": "<b>굵게</b> 체크 문구", "actionLabel": "이동 →", "actionView": "evil_view"},
        ]
        payload["blog"] = [{"title": "블로그 글", "url": "javascript:alert(2)", "publishedAt": "2026-12-27T09:00:00+09:00", "category": "c"}]
        out = _run_news(r'''
          v2aOpenView("news");
          __out.html = __mk("v2aNewsList").innerHTML;
          __out.blogHtml = __mk("v2aNewsBlog").innerHTML;
          __out.blogHidden = __mk("v2aNewsBlog").hidden;
          __out.safe = [v2aNewsSafeUrl("javascript:alert(1)"), v2aNewsSafeUrl("https://a.kr/x"), v2aNewsSafeUrl(null)];
        ''', payload)
        html = out["html"]
        self.assertNotIn('href="javascript', html)
        self.assertNotIn("<a class=\"v2a-nc-title\"", html)  # 링크 없는 항목은 제목만
        self.assertIn("안전하지 않은 링크 테스트 기사 제목", html)
        self.assertIn("onclick=\"v2aOpenView('input')\"", html)  # 허용되지 않은 화면은 input으로 강제
        self.assertNotIn("evil_view", html)
        self.assertIn("&lt;b&gt;굵게&lt;/b&gt; 체크 문구", html)  # HTML 이스케이프
        self.assertTrue(out["blogHidden"])  # 안전하지 않은 블로그 링크뿐이면 섹션 숨김
        self.assertEqual(out["safe"], ["", "https://a.kr/x", ""])

    def test_relative_time_and_kst_updated_label(self):
        now = datetime.now(KST)
        iso_3h = (now - timedelta(hours=3, minutes=5)).replace(microsecond=0).isoformat()
        iso_30h = (now - timedelta(hours=30)).replace(microsecond=0).isoformat()
        iso_5d = (now - timedelta(days=5)).replace(microsecond=0).isoformat()
        out = _run_news(r'''
          __out.t = [v2aNewsRelTime(%s), v2aNewsRelTime(%s), v2aNewsRelTime(%s), v2aNewsRelTime("not-a-date")];
          __out.k = [v2aNewsKstLabel("2026-12-27T18:05:44+09:00"), v2aNewsKstLabel("2026-12-27T00:05:00+09:00"), v2aNewsKstLabel("bad")];
        ''' % (json.dumps(iso_3h), json.dumps(iso_30h), json.dumps(iso_5d)))
        self.assertEqual(out["t"][0], "3시간 전")
        self.assertEqual(out["t"][1], "어제")
        k5 = (now - timedelta(days=5)).astimezone(KST)
        self.assertEqual(out["t"][2], "%d/%d" % (k5.month, k5.day))
        self.assertEqual(out["t"][3], "")
        self.assertEqual(out["k"], ["12월 27일 18:05 KST 갱신", "12월 27일 00:05 KST 갱신", ""])

    def test_physical_back_returns_home_and_reopen_reuses_cached_news(self):
        now = datetime.now(KST) - timedelta(hours=1)
        payload = _sample_payload(now.replace(microsecond=0).isoformat())
        out = _run_news(r'''
          v2aOpenView("news");
          __out.open = { view: V2A_VIEW, state: __hist.state, pushes: __histPushes };
          __hist.back();   // 폰 물리 뒤로가기
          __out.back = { view: V2A_VIEW, attr: __bodyAttr["data-v2a-view"], subHidden: __mk("v2aSub").hidden };
          v2aOpenView("news");   // 다시 열면 이미 받아 둔 뉴스로 바로 그린다(재요청 없음)
          __out.reopen = { view: V2A_VIEW, title: __mk("v2aSubTitle").textContent, fetches: __fetchCalls.length,
                           cards: (__mk("v2aNewsList").innerHTML.match(/class="v2a-ncard"/g) || []).length };
        ''', payload)
        self.assertEqual(out["open"]["view"], "news")
        self.assertEqual(out["open"]["state"], {"v2aView": "news"})
        self.assertEqual(out["open"]["pushes"], 1)
        self.assertEqual(out["back"], {"view": "home", "attr": "home", "subHidden": True})
        self.assertEqual(out["reopen"]["view"], "news")
        self.assertEqual(out["reopen"]["title"], "부동산 뉴스")
        self.assertEqual(out["reopen"]["fetches"], 1)
        self.assertEqual(out["reopen"]["cards"], 4)

    def test_cta_targets_existing_input_view(self):
        # 맨 아래 CTA(내 조건 다시 판정하기 →)는 기존 input 뷰로 이동한다
        with open(os.path.join(DIST, "index.html"), encoding="utf-8") as f:
            news = _news_block(f.read())
        with open(os.path.join(DIST, "app.js"), encoding="utf-8") as f:
            app = f.read()
        self.assertIn('class="v2a-nws-ctabtn" onclick="v2aOpenView(\'input\')">내 조건 다시 판정하기 →</button>', news)
        # 카드의 내부 액션 링크들도 모두 허용된 기존 V2A 화면만 가리킨다
        self.assertEqual(set(fn.ACTION_VIEWS) - {"buy", "survive", "input", "card"}, set())
        for cat in fn.CATEGORY_KEYS:
            self.assertIn(fn.ACTIONS[cat][1], fn.ACTION_VIEWS, cat)
        # 실제 dist/news.json의 모든 actionView도 허용 목록 안에 있다
        with open(os.path.join(DIST, "news.json"), encoding="utf-8") as f:
            data = json.load(f)
        for it in data["items"]:
            self.assertIn(it["actionView"], fn.ACTION_VIEWS, it["title"])
        self.assertIn("v2aNewsCardHtml", app)


if __name__ == "__main__":
    unittest.main()
