import shutil
import os
import re
import json
import time
import math
import bisect
import hashlib
import html as _html
import zlib as _zlib
import struct as _struct
import urllib.request as _urllib_request
import urllib.error as _urllib_error
from urllib.parse import quote as _url_quote
from xml.sax.saxutils import escape as _xml_escape

from datetime import datetime, timezone, timedelta

KST = timezone(timedelta(hours=9))
NOW_STR = datetime.now(KST).strftime("%Y.%m.%d")
ISO_DATE = datetime.now(KST).strftime("%Y-%m-%d")
YEAR_STR = datetime.now(KST).strftime("%Y")


def asset_version(text):
    """배포 즉시 새 JS를 받도록 내용 해시 기반 캐시 버스터(app.js?v=… / data.js?v=…)를 만든다."""
    return hashlib.sha1(str(text).encode("utf-8")).hexdigest()[:10]

SITE_BASE_URL = "https://apt-radar-5gh.pages.dev"
SITE_NAME = "직노20퍼센트 내집컷"
SITE_TITLE = "내집컷 | 내 예산·월급 컷에 딱 들어오는 집 · 실부담금 판정"
# 브랜드 한 줄(2026-12-27 확정): 첫 화면 히어로 하단 · 공유 성적표 카드 푸터 · 메타 설명 맨 앞에 같은 문구를 조용히 새긴다.
# 앞구절('대출이 되는 집보다, ')은 은은한 웜 아이보리, 뒷구절('매달 마음이 편한 집.')은 히어로 강조색(.v2a-hl em)과 같은 샴페인 골드로 색만 포인트.
BRAND_TAGLINE_LEAD = "대출이 되는 집보다, "
BRAND_TAGLINE_GOLD = "매달 마음이 편한 집."
BRAND_TAGLINE = BRAND_TAGLINE_LEAD + BRAND_TAGLINE_GOLD
BRAND_TAGLINE_HTML = BRAND_TAGLINE_LEAD + '<span class="v2a-tagline-gold">' + BRAND_TAGLINE_GOLD + "</span>"
# 히어로 강조색 — V2A CSS 변수(--v2a-gold)와 .v2a-hl em·.v2a-tagline-gold 가 같은 값을 쓴다
BRAND_TAGLINE_GOLD_HEX = "#EBCB93"
# 공유 성적표 Canvas 푸터 뒷구절 전용 샴페인 골드(alpha .72 위에 얹음)
FLEX_CARD_TAGLINE_GOLD_HEX = "#E2C799"
SITE_DESC = BRAND_TAGLINE + " " + "내집컷 — 내 예산·월급 컷에 딱 들어오는 집. 매수 방식, 지역, 보유 현금, 급매 기준 4단계만 선택하면 실부담금 기준 가능한 단지를 바로 보여줍니다."
OG_IMAGE_PATH = "/og-cover.png"
OG_IMAGE_URL = SITE_BASE_URL + OG_IMAGE_PATH
OG_IMAGE_W = 1200
OG_IMAGE_H = 630
OG_IMAGE_ALT = "내집컷 · 실부담금 역산 · 직노20퍼센트 리서치"
TELEGRAM_URL = "https://t.me/jikno20_radar"
CACHE_FILE = "kb_prices_cache.json"
KB_STRUCT_CACHE_FILE = "kb_struct_cache.json"  # 시세 N 단지의 KB 구조(세대수·준공·전용면적별 세대수)
# Cloudflare Pages 배포 파일 수 한도(20,000개) 안에 들도록 정적 SEO 상세 페이지는
# 세대수가 많은 단지부터 상위 15,000개만 생성한다. (dist/data.js에는 전체 단지 유지)
SEO_PAGE_LIMIT = 15000
CF_PAGES_FILE_LIMIT = 20000

# ── 예산×지역 SEO 랜딩 페이지 (/list/{slug}) ──
# 메인 앱의 실거주 조건(무주택·처분조건부 1주택, 300세대+, 연소득 제한 없음)과
# 완전히 같은 LTV·취득세·중개보수 계산식으로 매칭 단지를 계산한다.
LANDING_UTM_SOURCE = "seo_list"
LANDING_UTM_CAMPAIGN = "budget_region_landing"
LANDING_CTA_TEXT = "내 정확한 등급·성적표 계산하기"
LANDING_BUDGETS = [(10000, "1eok", "1억"), (20000, "2eok", "2억"), (30000, "3eok", "3억"),
                   (50000, "5eok", "5억"), (70000, "7eok", "7억")]
LANDING_BUDGET_LABEL = {b: lbl for b, _s, lbl in LANDING_BUDGETS}
LANDING_BUDGET_SLUG = {b: s for b, s, _l in LANDING_BUDGETS}
LANDING_REGIONS = {
    "seoul": {"label": "서울", "app_reg": "SEOUL"},
    "gyeonggi": {"label": "경기", "app_reg": "GYEONGGI"},
    "incheon": {"label": "인천", "app_reg": "INCHEON"},
    "busan": {"label": "부산", "app_reg": "BUSAN"},
    "daegu": {"label": "대구", "app_reg": "DAEGU"},
    "all": {"label": "전국", "app_reg": "ALL"},
}
# 지역별로 매칭 단지가 실제로 달라지는 예산 구간만 페이지를 만든다(같은 목록이 반복되는 얇은 중복 페이지 방지).
LANDING_MATRIX = {
    "seoul": [10000, 20000, 30000, 50000, 70000],
    "gyeonggi": [10000, 20000, 30000, 50000, 70000],
    "incheon": [10000, 20000, 30000],
    "busan": [10000, 20000, 30000, 50000],
    "daegu": [10000, 20000, 30000],
    "all": [10000, 20000, 30000, 50000, 70000],
}
# 생애최초 우대(LTV 지방 80%·수도권/규제 70%) 대표 조합
LANDING_FIRST_COMBOS = [("seoul", 30000), ("gyeonggi", 30000), ("busan", 20000), ("all", 30000)]
# 메인 index.html 하단 푸터에 노출할 대표 랜딩 링크
LANDING_FOOTER_SLUGS = ["seoul-3eok", "seoul-5eok", "gyeonggi-3eok", "incheon-2eok",
                        "busan-2eok", "daegu-2eok", "all-3eok", "seoul-3eok-first"]
# 메인 앱 matchRegion()의 경기도·인천 판별 접두사(JS와 같은 목록을 공유)
LANDING_GYEONGGI_PREFIXES = (
    "수원시", "용인시", "성남시", "화성시", "하남시", "고양시", "안양시", "안산시", "광명시", "부천시",
    "평택시", "남양주시", "김포시", "파주시", "시흥시", "의정부시", "구리시", "군포시", "의왕시", "광주시",
    "오산시", "이천시", "안성시", "양주시", "포천시", "여주시", "동두천시", "과천시", "가평군", "양평군", "연천군",
)
LANDING_INCHEON_PREFIXES = (
    "연수구", "남동구", "부평구", "계양구", "미추홀구", "강화군", "옹진군", "검단구", "영종구", "제물포구",
    "서해구", "서구", "중구", "동구",
)
LANDING_DAEGU_GU = ("수성구", "달서구", "달성군", "군위군")

# ── 배우자·친구와 조건 비교하기(/compare/{reg}-{mode}[-{grade}]) 공유 미리보기 ──
# Cloudflare Pages 정적 호스팅에서는 /?mode=... 같은 쿼리로 index.html의 OG 태그를 바꿀 수 없다.
# 그래서 조건·등급별 정적 페이지(고유 og:title/og:description)와 등급별 정적 OG 카드 PNG를 만들고,
# 공유 링크는 그 정적 페이지를 가리킨 뒤 브라우저에서만 /?쿼리 로 즉시 이동시킨다.
COMPARE_REGIONS = [("ALL", "전국"), ("SEOUL", "서울"), ("METRO", "경기·인천"), ("BUSAN", "부산"),
                   ("DAEGU", "대구"), ("DAEJEON", "대전"), ("GWANGJU", "광주"), ("ULSAN", "울산"),
                   ("LOCAL", "기타 지방"), ("GYEONGGI", "경기"), ("INCHEON", "인천")]
COMPARE_REGION_LABEL = dict(COMPARE_REGIONS)
COMPARE_MODES = [("LIVE", "실거주"), ("GAP", "갭투자")]
COMPARE_GRADES = [("S", "최상위 컷"), ("A", "상위 티어"), ("B", "탄탄한 선택권"),
                  ("C", "지역 공략형"), ("D", "지금부터 쌓는 구간")]
COMPARE_GRADE_TITLE = dict(COMPARE_GRADES)
OG_COMPARE_DIR = "og"
LIST_OG_IMAGE_PATH = "/og/list-cover.png"

# PWA(홈 화면에 앱처럼 설치) 설정
PWA_THEME_COLOR = "#070B14"
PWA_BACKGROUND_COLOR = "#0B101E"
PWA_MANIFEST_FILE = "manifest.webmanifest"
PWA_SOURCE_DIR = "pwa"  # scripts/generate_pwa_icons.py 로 만든 아이콘 원본
PWA_ICON_FILES = ["icon-192.png", "icon-512.png", "icon-512-maskable.png", "apple-touch-icon.png"]


def _pwa_head_tags():
    """index.html·상세 페이지 <head> 공통 PWA 메타 태그."""
    return (
        '<meta name="mobile-web-app-capable" content="yes">\n'
        '<meta name="apple-mobile-web-app-capable" content="yes">\n'
        '<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">\n'
        '<meta name="apple-mobile-web-app-title" content="내집컷">\n'
        f'<meta name="theme-color" content="{PWA_THEME_COLOR}">\n'
        f'<link rel="manifest" href="/{PWA_MANIFEST_FILE}">\n'
        '<link rel="apple-touch-icon" sizes="180x180" href="/apple-touch-icon.png">\n'
        '<link rel="icon" type="image/png" sizes="192x192" href="/icon-192.png">\n'
    )


def build_pwa_manifest():
    """dist/manifest.webmanifest 내용."""
    return {
        "id": "/",
        "name": "내집컷 | 내 예산·월급 컷에 딱 들어오는 집",
        "short_name": "내집컷",
        "description": SITE_DESC,
        "lang": "ko",
        "dir": "ltr",
        "start_url": "/",
        "scope": "/",
        "display": "standalone",
        "orientation": "portrait",
        "background_color": PWA_BACKGROUND_COLOR,
        "theme_color": PWA_THEME_COLOR,
        "icons": [
            {"src": "/icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any"},
            {"src": "/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any"},
            {"src": "/icon-512-maskable.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"},
        ],
    }


PWA_SW_JS = r'''/* 내집컷(naejipcut · 구 apt-radar) 서비스 워커
 * 원칙
 *  - /api/* (건의사항·이벤트 집계)는 절대 캐시하지 않고 네트워크로 그대로 통과시킨다.
 *  - HTML(/, /index.html, /apt/*.html)은 시세·실거래가 매일 바뀌므로 Network-First.
 *    네트워크가 실패(오프라인)할 때만 캐시로 응답한다.
 *  - 아이콘·매니페스트 같은 정적 파일만 가볍게 캐시한다.
 *  - app.js·data.js 등 나머지 요청은 브라우저 기본 처리(캐시 개입 없음).
 *  - 47행: '오늘의 변동' 웹 푸시 — push 수신(showNotification) · notificationclick(앱 열기)
 */
var APT_RADAR_STATIC_CACHE = "apt-radar-static-v3";
var APT_RADAR_HTML_CACHE = "apt-radar-html-v3";
var APT_RADAR_PRECACHE_PATHS = [
  "/manifest.webmanifest",
  "/icon-192.png",
  "/icon-512.png",
  "/icon-512-maskable.png",
  "/apple-touch-icon.png"
];

self.addEventListener("install", function (event) {
  event.waitUntil(
    caches.open(APT_RADAR_STATIC_CACHE)
      .then(function (cache) {
        return Promise.all(APT_RADAR_PRECACHE_PATHS.map(function (path) {
          return fetch(path, { cache: "reload" })
            .then(function (res) {
              if (res && res.ok) return cache.put(path, res);
            })
            .catch(function () {});
        }));
      })
      .then(function () { return self.skipWaiting(); })
  );
});

self.addEventListener("activate", function (event) {
  event.waitUntil(
    caches.keys()
      .then(function (keys) {
        return Promise.all(keys.map(function (key) {
          if (key !== APT_RADAR_STATIC_CACHE && key !== APT_RADAR_HTML_CACHE) {
            return caches.delete(key);
          }
        }));
      })
      .then(function () { return self.clients.claim(); })
  );
});

self.addEventListener("fetch", function (event) {
  var req = event.request;
  if (!req || req.method !== "GET") return;
  var url = new URL(req.url);
  if (url.origin !== self.location.origin) return;

  // /api/* 는 절대 캐시하지 않고 네트워크로 그대로 통과 (respondWith 자체를 하지 않음)
  if (url.pathname.indexOf("/api/") === 0) return;

  // 정적 아이콘·매니페스트: 캐시 우선, 없으면 네트워크에서 받아 저장
  if (APT_RADAR_PRECACHE_PATHS.indexOf(url.pathname) !== -1) {
    event.respondWith(
      caches.match(req).then(function (cached) {
        if (cached) return cached;
        return fetch(req).then(function (res) {
          if (res && res.ok) {
            var copy = res.clone();
            caches.open(APT_RADAR_STATIC_CACHE).then(function (cache) { cache.put(req, copy); });
          }
          return res;
        });
      })
    );
    return;
  }

  // HTML(내비게이션·/·/index.html·/apt/*.html)만 Network-First로 처리
  var isHtml = req.mode === "navigate" || url.pathname === "/" ||
    url.pathname === "/index.html" || url.pathname.indexOf("/apt/") === 0;
  if (!isHtml) return;

  var cacheKey = url.pathname === "/index.html" ? "/" : url.pathname;
  event.respondWith(
    fetch(req).then(function (res) {
      if (res && res.ok && res.type === "basic") {
        var copy = res.clone();
        caches.open(APT_RADAR_HTML_CACHE).then(function (cache) { cache.put(cacheKey, copy); });
      }
      return res;
    }).catch(function () {
      return caches.match(cacheKey).then(function (cached) {
        if (cached) return cached;
        // 처음 방문한 상세 페이지라도 오프라인이면 캐시된 홈(index)으로 연다
        return caches.match("/").then(function (home) {
          return home || caches.match("/index.html").then(function (alt) {
            return alt || Response.error();
          });
        });
      });
    })
  );
});

// ── 47행: '오늘의 변동' 웹 푸시 알림 — push 수신 · notificationclick 시 앱 열기 ──
// 서버(functions/api/push/send.js)가 { title, body, url, tag } JSON 을 보낸다.
// 문구가 없거나 깨져도 기본 문구로 조용히 표시한다.
self.addEventListener("push", function (event) {
  var data = {
    title: "내집컷 · 오늘의 변동",
    body: "새로 갱신된 단지가 있어요. 내 조건 기준으로 확인해 보세요.",
    url: "/?utm_source=webpush&utm_campaign=daily_change",
    tag: "naejipcut-daily-change"
  };
  try {
    if (event && event.data) {
      var parsed = event.data.json();
      if (parsed && typeof parsed === "object") {
        if (typeof parsed.title === "string" && parsed.title) data.title = parsed.title;
        if (typeof parsed.body === "string" && parsed.body) data.body = parsed.body;
        if (typeof parsed.url === "string" && parsed.url) data.url = parsed.url;
        if (typeof parsed.tag === "string" && parsed.tag) data.tag = parsed.tag;
      }
    }
  } catch (e) {}
  event.waitUntil(
    self.registration.showNotification(data.title, {
      body: data.body,
      icon: "/icon-192.png",
      badge: "/icon-192.png",
      tag: data.tag,
      renotify: false,
      data: { url: data.url }
    })
  );
});

// 알림 클릭: 이미 열린 탭(같은 오리진)이 있으면 그 탭을 열어 딥링크로 이동하고, 없으면 새 창으로 연다.
self.addEventListener("notificationclick", function (event) {
  try { if (event.notification && event.notification.close) event.notification.close(); } catch (e) {}
  var target = "/?utm_source=webpush&utm_campaign=daily_change";
  try {
    if (event.notification && event.notification.data && typeof event.notification.data.url === "string") {
      target = event.notification.data.url;
    }
  } catch (e2) {}
  var url;
  try {
    url = new URL(target, self.location.origin);
    if (url.origin !== self.location.origin) url = new URL("/", self.location.origin);
  } catch (e3) {
    url = new URL("/", self.location.origin);
  }
  event.waitUntil(
    self.clients.matchAll({ type: "window", includeUncontrolled: true }).then(function (list) {
      for (var i = 0; i < list.length; i++) {
        var c = list[i];
        var same = false;
        try { same = !!(c && c.url && new URL(c.url).origin === self.location.origin); } catch (e4) { same = false; }
        if (same && typeof c.focus === "function") {
          return Promise.resolve(c.focus()).then(function (client) {
            if (client && typeof client.navigate === "function") {
              return Promise.resolve(client.navigate(url.href)).catch(function () {});
            }
          }).catch(function () {});
        }
      }
      if (self.clients.openWindow) return self.clients.openWindow(url.href);
    })
  );
});
'''


def _esc_html(s):
    return _html.escape(str(s if s is not None else ""), quote=True)


def _esc_xml(s):
    return _xml_escape(str(s if s is not None else ""), {'"': "&quot;", "'": "&apos;"})


def _apt_page_url(cid):
    return f"{SITE_BASE_URL}/apt/{_url_quote(str(cid), safe='')}.html"

def fmt_eok(man):
    man = int(round(man))
    if man <= 0:
        return "데이터 없음"
    eok = man // 10000
    rem = man % 10000
    if eok > 0 and rem > 0:
        return f"{eok}억 {rem:,}만"
    elif eok > 0:
        return f"{eok}억"
    return f"{rem:,}만"

def to_supply_pyeong(area_m2):
    """전용면적(㎡) → 공급평형(평형) 추정치.
    kb_prices_cache.json / data.js에는 공급면적이 없어 전용률 약 75% 기준
    (전용면적 × 1.33 ÷ 3.3)으로 반올림해 근사한다.
    예: 59㎡ → 24평형, 74~75㎡ → 30평형, 84~85㎡ → 34평형, 102㎡ → 41평형, 114㎡ → 46평형.
    """
    try:
        m2 = float(area_m2 or 0)
    except (TypeError, ValueError):
        return 0
    if m2 <= 0:
        return 0
    return max(1, int(m2 * 1.33 / 3.3 + 0.5))

def check_toheo(sgg, emd, rc="0", grp=""):
    sgg = str(sgg or "").strip()
    if grp == "SEOUL":
        return True
    gyeonggi_toheo = (
        "분당구", "과천시", "광명시", "영통구", "동안구",
        "기흥구", "수지구", "동탄구", "구리시", "하남시", "수정구", "중원구"
    )
    if any(k in sgg for k in gyeonggi_toheo):
        return True
    return False

def calc_acq_and_fee(sale_man):
    if sale_man <= 0:
        return 0, 0
    if sale_man <= 60000:
        tax_rate = 0.011
    elif sale_man <= 90000:
        base_r = ((sale_man / 10000.0) * (2.0 / 3.0) - 3.0) / 100.0
        tax_rate = max(0.011, base_r * 1.1)
    else:
        tax_rate = 0.033

    if sale_man < 20000:
        fee_rate = 0.005
    elif sale_man < 90000:
        fee_rate = 0.004
    elif sale_man < 120000:
        fee_rate = 0.005
    elif sale_man < 150000:
        fee_rate = 0.006
    else:
        fee_rate = 0.007

    return int(round(sale_man * tax_rate)), int(round(sale_man * fee_rate))

def _norm_name(name):
    s = re.sub(r"\(.*?\)", "", str(name or ""))
    s = re.sub(r"[^가-힣a-zA-Z0-9]", "", s)
    return s.lower()


def _dong_key(emd):
    """행정동 비교 키. KB는 emd가 '일광읍'이고 국토부 실거래는 '일광읍 삼성리'처럼
    리를 덧붙이는 경우가 있어 첫 토큰만 사용한다(다른 동·리는 그대로 구분됨)."""
    d = str(emd or "").strip()
    return d.split()[0] if d else ""


def normalize_apt_name(name, sgg="", dong=""):
    """단지명 1차 정규화 키(결정적).
    - 영문 소문자화
    - '(분)' 분양 표기 제거
    - 공백과 (), [], ., ·, -, _, ,, ~ 문자만 제거하고 괄호 안 내용은 유지
      (예: '미성(1차)'→'미성1차', '미성(2차)'→'미성2차' 서로 구분)
    - 브랜드 표기 통일: 이편한세상→e편한세상, the#/the샵/더샾→더샵, 레미안→래미안, skview→sk뷰
    - 끝의 아파트/주상복합/오피스텔 제거
    """
    s = str(name or "").strip().lower()
    s = s.replace("(분)", "")
    s = re.sub(r"[\s()\[\]\.·\-_,~]", "", s)
    s = (s.replace("이편한세상", "e편한세상")
          .replace("the#", "더샵").replace("the샵", "더샵").replace("더샾", "더샵")
          .replace("레미안", "래미안")
          .replace("skview", "sk뷰"))
    s = re.sub(r"(아파트|주상복합|오피스텔)+$", "", s)
    return s


def _strip_region_prefix(k, sgg, dong):
    """단지명 앞에 시·구·동 이름이 붙은 경우를 떼어낸다 (예: 동래구 온천동 '동래럭키'→'럭키')."""
    cands = set()
    sgg = str(sgg or "").strip()
    dong = str(dong or "").strip()
    for tok in sgg.split():
        cands.add(tok)
        cands.add(re.sub(r"(시|군|구)$", "", tok))
        cands.add(re.sub(r"(광역시|특별시|도|시)$", "", tok))
    if dong:
        first = dong.split()[0]
        cands.add(dong)
        cands.add(first)
        cands.add(re.sub(r"(동|가|읍|면)$", "", first))
    cands = sorted((c for c in cands if len(c) >= 2), key=len, reverse=True)
    changed = True
    while changed:
        changed = False
        for c in cands:
            if k.startswith(c) and len(k) - len(c) >= 2:
                k = k[len(c):]
                changed = True
                break
    return k


def normalize_apt_name_secondary(name, sgg="", dong=""):
    """단지명 2차(보조) 정규화 키. 1차 키가 서로 다를 때만, 같은 (구, 동) 안에서
    후보가 정확히 하나일 때만 사용한다.
    - '4차'/'4단지' 표기를 번호만 남겨 통일 ('한양(4차)'↔'한양4', '개금주공1단지'↔'개금주공1')
    - 앞에 붙은 시·구·동 접두사 제거 ('동래럭키'↔'럭키', '해운대롯데4차'↔'롯데4')
    """
    k = normalize_apt_name(name, sgg, dong)
    k = re.sub(r"(\d+)(차|단지)", r"\1", k)
    return _strip_region_prefix(k, sgg, dong)

def classify_region(info, default_grp):
    bjd = str(info.get("bjd") or "").strip()
    sido = str(info.get("sido") or "").strip()
    sgg = str(info.get("sgg") or "").strip()
    emd = str(info.get("emd") or "").strip()
    nm = str(info.get("nm") or "").strip()

    # 1. 명시적 법정동코드 / 시도명 최우선
    if bjd.startswith("11") or "서울" in sido:
        return "SEOUL"
    if bjd.startswith("26") or "부산" in sido:
        return "BUSAN"
    if bjd.startswith(("41", "28")) or "경기" in sido or "인천" in sido:
        return "METRO"

    # 2. 경기도 전 시·군 및 인천 전용 구·군 -> METRO
    metro_prefixes = (
        "수원시","용인시","성남시","화성시","하남시","고양시","안양시","안산시","광명시","부천시",
        "평택시","남양주시","김포시","파주시","시흥시","의정부시","구리시","군포시","의왕시","광주시",
        "오산시","이천시","안성시","양주시","포천시","여주시","동두천시","과천시","가평군","양평군","연천군",
        "연수구","남동구","부평구","계양구","미추홀구","강화군","옹진군","검단구","영종구","제물포구","서해구"
    )
    if any(sgg.startswith(p) or (" " + p) in sgg for p in metro_prefixes):
        return "METRO"
    # 주의: 단지명 키워드(송도·청라·검단·영종)만으로 METRO를 주면 서울 서대문구 '송도그린',
    # 경북 포항시 남구 '송도세잔베르체', 부산 서구 암남동 '송도…' 단지까지 경기·인천으로 섞인다.
    # 인천 옛 공유 구명(서구·중구·동구)일 때만 6단계에서 부산 법정동 화이트리스트와 함께 판정한다.

    # 2.5 대구·대전·광주·울산: 법정동코드/시도 우선, 없으면 도시 고유 구로 분류
    # (중구·동구 등 겹치는 구는 시도 정보 없이는 구분 불가라 LOCAL 유지)
    if bjd.startswith("27") or "대구" in sido:
        return "DAEGU"
    if bjd.startswith("30") or "대전" in sido:
        return "DAEJEON"
    if bjd.startswith("29") or "광주" in sido:
        return "GWANGJU"
    if bjd.startswith("31") or "울산" in sido:
        return "ULSAN"
    city_only_gu = {
        "DAEGU": ("수성구", "달서구", "달성군", "군위군"),
        "DAEJEON": ("유성구", "대덕구"),
        "GWANGJU": ("광산구",),
        "ULSAN": ("울주군",),
    }
    for city_grp, gus in city_only_gu.items():
        if any(g == sgg or sgg.endswith(" " + g) for g in gus):
            return city_grp

    # 3. 타 지역 고유 구 -> default_grp 무관하게 무조건 LOCAL
    local_only_gu = (
        "마산합포구","마산회원구","성산구","의창구","진해구",
        "덕진구","완산구","상당구","서원구","청원구","흥덕구","동남구","서북구"
    )
    if any(g == sgg or sgg.endswith(" " + g) for g in local_only_gu):
        return "LOCAL"

    # 4. 서울 전용 23개 구 -> 무조건 SEOUL
    seoul_only_gu = (
        "강남구","서초구","송파구","강동구","용산구","성동구","광진구","마포구","서대문구","은평구",
        "종로구","성북구","강북구","도봉구","노원구","동대문구","중랑구","영등포구","동작구","관악구",
        "양천구","구로구","금천구"
    )
    if sgg in seoul_only_gu:
        return "SEOUL"

    # 5. 부산 전용 10개 구·군 -> 무조건 BUSAN
    busan_only_gu = ("해운대구","수영구","동래구","연제구","부산진구","사하구","금정구","기장군","사상구","영도구")
    if any(g == sgg or sgg.endswith(" " + g) for g in busan_only_gu):
        return "BUSAN"

    # 6. 타 광역시와 겹치는 6개 구(중구/남구/북구/동구/서구/강서구)는 구별 부산 실제 법정동 화이트리스트로만 BUSAN 허용
    busan_shared_gu_dongs = {
        "남구": ("대연동","용호동","문현동","감만동","우암동","용당동"),
        "북구": ("화명동","덕천동","만덕동","구포동","금곡동"),
        "강서구": ("명지동","대저동","대저1동","대저2동","강동동","신호동","지사동","녹산동","송정동","범방동","미음동","생곡동","구랑동","화전동","가덕도동","천성동","대항동","성북동","동선동","눌차동","죽림동","식만동","봉림동"),
        "동구": ("초량동","수정동","좌천동","범일동"),
        "서구": ("대신동","서대신동","동대신동","부민동","토성동","아미동","초장동","충무동","남부민동","암남동"),
        "중구": ("중앙동","동광동","대청동","보수동","부평동","신창동","창선동","광복동","남포동","영주동")
    }
    for g, valid_dongs in busan_shared_gu_dongs.items():
        if sgg == g or sgg.endswith(" " + g):
            if any(emd.startswith(vd.replace("동", "")) and emd == vd for vd in valid_dongs) or "부산" in nm:
                return "BUSAN"
            if g in ("중구", "강서구") and (
                any(k in nm for k in ("서울역", "마곡", "힐스테이트마스터", "엠밸리", "남산", "회현", "약수", "청구"))
                or any(d in emd for d in ("만리동", "마곡동", "신당동", "황학동", "회현동", "화곡동", "염창동", "가양동", "등촌동", "방화동"))
            ):
                return "SEOUL"
            # 인천의 옛 공유 구명(서구·중구·동구) 중 단지명이 인천 송도·청라·검단·영종이면 METRO
            # (부산 법정동 화이트리스트에 걸린 단지는 위에서 이미 BUSAN으로 빠진다)
            if g in ("서구", "중구", "동구") and any(k in nm for k in ("송도", "청라", "검단", "영종")):
                return "METRO"
            return "LOCAL"

    return "LOCAL"


REALTRADE_AREA_TOL = 0.5  # ㎡ — KB 면적(소수 1자리)과 국토부 전용면적(소수 2~4자리) 오차 허용 범위
RT_TYPE_AREA_TOL = 0.2  # ㎡ — 실거래 전용면적 클러스터링·타입 매칭 허용 오차 (80.95/81.38, 98.19/98.55 분리)
RT_TYPE_LIMIT = 30  # 단지당 타입 칩 상한 (기존 12 → 30: 해운대힐스테이트위브 14개·대단지 20~28개 보존)

def load_realtrade_indexes():
    """realtrade_weekly_cache.json을 (구, 동, 정규화 단지명) 인덱스로 적재한다.
    같은 (구, 동) 안에서만 매칭해 동이 다른 동명 단지끼리 섞이지 않게 한다.
      - primary:   (gu, dong, normalize_apt_name) -> [실거래 rec, ...]
      - secondary: (gu, dong, normalize_apt_name_secondary) -> {primary_key: [rec, ...]}
                   후보 primary_key가 정확히 1개일 때만 보조 키로 사용
    """
    candidates = ["realtrade_weekly_cache.json", r"C:\작업\realtrade_weekly_cache.json"]
    raw_list = []
    for path in candidates:
        if os.path.exists(path):
            try:
                with open(path, "r", encoding="utf-8-sig") as f:
                    data = json.load(f)
                if isinstance(data, list):
                    raw_list = data
                    break
            except Exception:
                pass

    rt_primary = {}
    rt_secondary = {}
    for row in raw_list:
        if not isinstance(row, dict):
            continue
        gu = str(row.get("region_name") or "").strip().split()[-1] if row.get("region_name") else ""
        nm = str(row.get("apt_nm") or "").strip()
        dong = _dong_key(row.get("umd_nm"))
        deal_amt = int(row.get("deal_amt") or 0)
        p = normalize_apt_name(nm, gu, dong)
        if not gu or not p or deal_amt <= 0:
            continue
        ymd = str(row.get("deal_ymd") or "")
        ymd_fmt = f"{ymd[:4]}.{ymd[4:6]}.{ymd[6:8]}" if len(ymd) == 8 else ymd
        diff_avg = round(float(row.get("diff_avg") or 0.0), 1)
        sig_type = str(row.get("sig_type") or "NORMAL")
        if diff_avg <= -4.5:
            sig_type = "DROP"
        elif diff_avg >= 1.5:
            sig_type = "SURGE"

        try:
            area_exact = float(row.get("area") or 84.0)
        except Exception:
            area_exact = 84.0

        rec = {
            "deal_amt": deal_amt,
            "deal_ymd": ymd,
            "deal_date": ymd_fmt,
            "area": round(area_exact, 1),
            "area_exact": area_exact,
            "pyeong": int(row.get("pyeong") or 25),
            "diff_avg": diff_avg,
            "kb_sale": int(row.get("sale_avg") or 0),
            "sig_type": sig_type,
        }
        rt_primary.setdefault((gu, dong, p), []).append(rec)
        s = normalize_apt_name_secondary(nm, gu, dong)
        if s:
            rt_secondary.setdefault((gu, dong, s), {}).setdefault(p, []).append(rec)
    return rt_primary, rt_secondary

REALTRADE_PRIMARY, REALTRADE_SECONDARY = load_realtrade_indexes()

def _lookup_realtrade_recs(gu, dong, p, s):
    """(구, 동, 1차 키) 우선 매칭, 없으면 후보가 정확히 1개인 2차 키로만 매칭."""
    recs = REALTRADE_PRIMARY.get((gu, dong, p))
    if recs:
        return recs
    if s:
        cand = REALTRADE_SECONDARY.get((gu, dong, s))
        if cand and len(cand) == 1:
            return next(iter(cand.values()))
    return None

def _latest_realtrade_rec(recs):
    if not recs:
        return None
    return max(recs, key=lambda r: (str(r.get("deal_ymd") or ""), int(r.get("deal_amt") or 0)))

def _rt_deal_date(rec):
    d = str(rec.get("deal_date") or "")
    if d:
        return d
    ymd = str(rec.get("deal_ymd") or "")
    return f"{ymd[:4]}.{ymd[4:6]}.{ymd[6:8]}" if len(ymd) == 8 else ymd


def _rt_row_area(rec):
    try:
        return float(rec.get("area_exact"))
    except (TypeError, ValueError):
        try:
            return float(rec.get("area") or 0.0)
        except (TypeError, ValueError):
            return 0.0


def _rt_median(vals):
    s = sorted(vals)
    n = len(s)
    if n == 0:
        return 0
    if n % 2:
        return int(s[n // 2])
    return int(round((s[n // 2 - 1] + s[n // 2]) / 2.0))


def _cluster_rt_rows(rt_rows, tol=RT_TYPE_AREA_TOL):
    """단지의 실거래를 전용면적 ±tol㎡ 기준으로 클러스터링한다.
    같은 전용면적(타입) 거래를 하나로 묶어 타입 칩·대표 평형 생성의 기초로 쓴다.
    반환: 면적 오름차순 [{"area": 1자리 반올림, "area_mean": 정확 면적 평균,
      "pyeong": int(round(area/3.3058)), "count", "median", "high", "low",
      "latest": 최신 거래 rec, "latest_ymd": "YYYYMMDD"}]."""
    rows = []
    for r in (rt_rows or []):
        if not isinstance(r, dict):
            continue
        a = _rt_row_area(r)
        try:
            amt = int(r.get("deal_amt") or 0)
        except (TypeError, ValueError):
            amt = 0
        if a <= 0 or amt <= 0:
            continue
        rows.append((a, r))
    rows.sort(key=lambda x: (x[0], str(x[1].get("deal_ymd") or ""), int(x[1].get("deal_amt") or 0)))
    buckets = []
    for a, r in rows:
        if buckets and abs(a - buckets[-1]["area_mean"]) <= tol:
            b = buckets[-1]
            b["rows"].append(r)
            b["area_sum"] += a
            b["n"] += 1
            b["area_mean"] = b["area_sum"] / b["n"]
        else:
            buckets.append({"rows": [r], "area_sum": a, "n": 1, "area_mean": a})
    clusters = []
    for b in buckets:
        recs = b["rows"]
        amts = [int(r.get("deal_amt") or 0) for r in recs]
        area_disp = round(b["area_sum"] / b["n"], 1)
        pyeong = max(1, int(round(area_disp / 3.3058)))
        latest = max(recs, key=lambda r: (str(r.get("deal_ymd") or ""), int(r.get("deal_amt") or 0)))
        clusters.append({
            "area": area_disp,
            "area_mean": round(b["area_mean"], 4),
            "pyeong": pyeong,
            "count": len(recs),
            "median": _rt_median(amts),
            "high": max(amts),
            "low": min(amts),
            "latest": latest,
            "latest_ymd": str(latest.get("deal_ymd") or ""),
        })
    clusters.sort(key=lambda c: c["area"])
    return clusters


def _pick_rep_cluster(clusters):
    """RT_ 행 대표 평형: 거래 건수가 가장 많은 클러스터 → 동률 시 84㎡에 가까운 면적 → 최신 거래."""
    if not clusters:
        return None
    return max(clusters, key=lambda c: (c["count"], -abs(c["area_mean"] - 84.0), c["latest_ymd"]))


def _rt_type_dict_from_cluster(c):
    return {
        "area": c["area"],
        "pyeong": c["pyeong"],
        "sale_avg": c["median"],
        "sale_high": c["high"],
        "sale_low": c["low"],
        "lease_avg": 0,
    }


def _match_rt_clusters_to_types(clusters, types, tol=RT_TYPE_AREA_TOL):
    """실거래 클러스터와 기존 타입을 전용면적 ±tol㎡ 이내에서 가장 가까운 1:1 쌍으로 매칭한다."""
    pairs = []
    for ci, c in enumerate(clusters):
        for ti, t in enumerate(types):
            try:
                ta = float(t.get("area") or 0)
            except (TypeError, ValueError):
                continue
            if ta <= 0:
                continue
            d = abs(ta - float(c["area"]))
            if d <= tol + 1e-9:
                pairs.append((d, ci, ti))
    pairs.sort(key=lambda x: (x[0], x[1], x[2]))
    used_c, used_t, matches = set(), set(), []
    for d, ci, ti in pairs:
        if ci in used_c or ti in used_t:
            continue
        used_c.add(ci)
        used_t.add(ti)
        matches.append((ti, ci))
    return matches


def _assign_realtrade_to_types(types, rt_rows, tol=RT_TYPE_AREA_TOL):
    """단지의 실거래를 전용면적 ±tol㎡ 클러스터로 묶어 가장 가까운 기존 타입 1개에만 배정한다.
    한 건의 실거래가 여러 칩에 중복 표시되지 않도록 1:1로 매칭하고,
    같은 타입 클러스터에 거래가 여러 건이면 가장 최근 거래를 사용한다.
    반환: {type_index: 그 타입의 가장 최근 실거래 rec} (매칭되는 타입이 없는 클러스터는 제외)."""
    clusters = _cluster_rt_rows(rt_rows)
    if not clusters or not types:
        return {}
    matches = _match_rt_clusters_to_types(clusters, types, tol)
    return {ti: clusters[ci]["latest"] for ti, ci in matches if clusters[ci]["latest"]}


def _apply_rt_clusters_to_item(it):
    """RT_ 전용 행(KB 시세 없음)의 타입·대표 평형을 실거래 면적 클러스터로 다시 세운다.
    - 자동 생성된 1타입 자리표시(캐시 첫 거래 1건)는 클러스터 전체로 타입을 재구성한다.
    - 손으로 보강한 다타입 행은 기존 타입을 유지한다(_dedup_types가 모자란 클러스터만 추가).
    - 대표 평형(rep)은 거래 건수가 가장 많은 클러스터(동률 시 84㎡ 근접 → 최신 거래)로 선정한다."""
    if not _is_rt_item(it):
        return False
    clusters = _cluster_rt_rows(it.get("rt_rows"))
    if not clusters:
        return False
    existing_types = [t for t in (it.get("types") or []) if isinstance(t, dict)]
    if len(existing_types) <= 1:
        it["types"] = sorted((_rt_type_dict_from_cluster(c) for c in clusters), key=lambda t: t["area"])
    rep_c = _pick_rep_cluster(clusters)
    it["rep"] = _rt_type_dict_from_cluster(rep_c)
    it["live_cash_man"] = int(round(rep_c["median"] * 0.30))
    it["pp_pyeong"] = int(round(rep_c["median"] / max(1.0, rep_c["area"] / 3.3058)))
    return True

# ============================================================================
# KB 구조 캐시 병합 — 시세는 없지만 구조(총세대수·준공·타입별 전용면적)가 있는 단지
# ----------------------------------------------------------------------------
# kb_struct_cache.json: {kb_cid: {sgg, emd, nm, hh, ym, bjd, rt_cids, types:[{area, pyeong, households}]}}
# RT_ 전용 행 및 hh==0 / ym 플레이스홀더 행에 hh·ym·전 타입(전용면적) 뼈대를 병합하고,
# 각 구조 타입에 실거래(±0.2㎡ 우선, 없으면 ±0.5㎡)를 배정한다.
# 대표 평형(rep)은 반드시 실거래가 있는(세대수가 가장 많은) 타입으로만 선정해 0원 대표가를 막는다.
# ============================================================================
KB_STRUCT_AREA_FALLBACK_TOL = 0.5  # ㎡ — 구조 타입에 ±0.2㎡ 실거래가 없을 때 보조 허용 오차


def _load_kb_struct_cache(path=KB_STRUCT_CACHE_FILE):
    if not os.path.exists(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8-sig") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception as e:
        print(f"⚠️ {path} 읽기 실패: {e}", flush=True)
        return {}


def _build_kb_struct_indexes(struct_cache):
    """kb_struct_cache 를 RT_ cid 링크 + 정규화 단지명 인덱스로 적재한다."""
    by_rt_cid = {}
    exact = {}
    secondary = {}
    for kb_cid, e in (struct_cache or {}).items():
        if not isinstance(e, dict) or e.get("skip"):
            continue
        if not e.get("types") and not e.get("hh"):
            continue
        for rc in (e.get("rt_cids") or []):
            by_rt_cid.setdefault(str(rc), []).append((str(kb_cid), e))
        sgg = str(e.get("sgg") or "").strip()
        emd = str(e.get("emd") or "").strip()
        nm = e.get("nm")
        gu = sgg.split()[-1] if sgg else ""
        dong = _dong_key(emd)
        p = normalize_apt_name(nm, sgg, emd)
        s = normalize_apt_name_secondary(nm, sgg, emd)
        if p:
            exact.setdefault((gu, dong, p), []).append((str(kb_cid), e))
        if s:
            secondary.setdefault((gu, dong, s), []).append((str(kb_cid), e))
    return by_rt_cid, exact, secondary


def _lookup_kb_struct(it, idx):
    """단지 row → kb_struct_cache 엔트리 (RT_ cid 직접 링크 우선, 없으면 정규화명 1:1 매칭)."""
    by_rt_cid, exact, secondary = idx
    cid = str(it.get("cid") or "")
    cands = by_rt_cid.get(cid)
    if cands:
        return max(cands, key=lambda x: (len(x[1].get("types") or []), int(x[1].get("hh") or 0)))[1]
    gu, dong, p, s = _item_match_keys(it)
    recs = exact.get((gu, dong, p))
    if recs and len(recs) == 1:
        return recs[0][1]
    if s:
        cand = secondary.get((gu, dong, s))
        if cand:
            uniq = {kc for kc, _ in cand}
            if len(uniq) == 1:
                return cand[0][1]
    return None


def _assign_realtrade_to_struct_types(struct_types, rt_rows):
    """구조 타입(전용면적)별로 실거래를 배정해 가격 타입 정보를 만든다.
    - 1단계: 각 실거래를 ±RT_TYPE_AREA_TOL(0.2㎡) 이내 가장 가까운 구조 타입 하나에만 배정(1:1)
    - 2단계: 1단계에서 거래가 없는 타입은 남은 실거래 중 ±KB_STRUCT_AREA_FALLBACK_TOL(0.5㎡) 이내로 보완
    - 거래가 없는 타입은 sale_avg=0 으로 유지, 거래가 있으면 클러스터 중앙값·최고·최저·건수·최신일
    반환: [{area, pyeong, sale_avg, sale_high, sale_low, lease_avg, count, latest_ymd}, ...]
    """
    rows = []
    for r in (rt_rows or []):
        if not isinstance(r, dict):
            continue
        a = _rt_row_area(r)
        try:
            amt = int(r.get("deal_amt") or 0)
        except (TypeError, ValueError):
            amt = 0
        if a <= 0 or amt <= 0:
            continue
        rows.append((a, r))
    rows.sort(key=lambda x: (x[0], str(x[1].get("deal_ymd") or ""), int(x[1].get("deal_amt") or 0)))

    n_types = len(struct_types)
    assigned = [[] for _ in range(n_types)]
    used = [False] * len(rows)
    type_areas = []
    for st in struct_types:
        try:
            type_areas.append(float(st.get("area") or 0))
        except (TypeError, ValueError):
            type_areas.append(0.0)

    # 1단계: ±0.2㎡ — 행마다 가장 가까운 타입 하나에만 배정
    for ri, (a, r) in enumerate(rows):
        best = None
        for ti in range(n_types):
            ta = type_areas[ti]
            if ta <= 0:
                continue
            d = abs(a - ta)
            if d <= RT_TYPE_AREA_TOL + 1e-9:
                if best is None or d < best[0] - 1e-12 or (abs(d - best[0]) <= 1e-12 and ti < best[1]):
                    best = (d, ti)
        if best is not None:
            assigned[best[1]].append(r)
            used[ri] = True

    # 2단계: 거래가 아직 없는 타입만 남은 행에서 ±0.5㎡ 보완
    empty_types = [ti for ti in range(n_types) if not assigned[ti] and type_areas[ti] > 0]
    if empty_types:
        pairs = []
        for ri, (a, r) in enumerate(rows):
            if used[ri]:
                continue
            for ti in empty_types:
                d = abs(a - type_areas[ti])
                if d <= KB_STRUCT_AREA_FALLBACK_TOL + 1e-9:
                    pairs.append((d, ti, ri))
        pairs.sort(key=lambda x: (x[0], x[1], x[2]))
        for d, ti, ri in pairs:
            if used[ri] or assigned[ti]:
                continue
            assigned[ti].append(rows[ri][1])
            used[ri] = True

    out = []
    for ti, st in enumerate(struct_types):
        area = _round_area1(type_areas[ti])
        pyeong = st.get("pyeong") or max(1, int(round(area / 3.3058)))
        recs = assigned[ti]
        if recs:
            amts = [int(r.get("deal_amt") or 0) for r in recs]
            latest = max(recs, key=lambda r: (str(r.get("deal_ymd") or ""), int(r.get("deal_amt") or 0)))
            out.append({
                "area": area, "pyeong": pyeong,
                "sale_avg": _rt_median(amts), "sale_high": max(amts), "sale_low": min(amts),
                "lease_avg": 0, "count": len(recs), "latest_ymd": str(latest.get("deal_ymd") or ""),
            })
        else:
            out.append({
                "area": area, "pyeong": pyeong,
                "sale_avg": 0, "sale_high": 0, "sale_low": 0,
                "lease_avg": 0, "count": 0, "latest_ymd": "",
            })
    return out


def _round_area1(v):
    """전용면적 소수 1자리 표시값 (기존 round(area,1)과 동일한 반올림)."""
    try:
        return round(float(v), 1)
    except (TypeError, ValueError):
        return 0.0


def _pick_rep_struct_type(types):
    """구조 타입 중 대표 평형: 반드시 거래가격(sale_avg>0)이 있는 타입만 대상으로
    거래 건수 최다 → 84㎡ 근접 → 최신 거래 순. 없으면 None(기존 rep 유지 → 대표가 0원 방지)."""
    priced = [t for t in (types or []) if int(t.get("sale_avg") or 0) > 0]
    if not priced:
        return None
    return max(priced, key=lambda t: (
        int(t.get("count") or 0),
        -abs(float(t.get("area") or 0) - 84.0),
        str(t.get("latest_ymd") or ""),
    ))


def apply_kb_struct(items, struct_cache=None, path=KB_STRUCT_CACHE_FILE):
    """kb_struct_cache.json 을 RT_ 단지 및 hh==0 / ym 플레이스홀더 단지에 병합.
    - hh: 비어 있을 때만 KB 총세대수로 채움 (기존 보강값 유지)
    - ym: 플레이스홀더('신축·실거래' 등)일 때만 KB 준공년월로 채움
    - types: 구조 전용면적 전체로 교체하고 각 타입에 실거래(±0.2 → ±0.5) 배정,
             거래 없는 타입은 sale_avg=0 유지
    - rep: 거래가격이 있는 타입 중 최다 거래 평형으로 선정 (거래가 하나도 없으면 기존 rep 유지)
    """
    items = items or []
    if struct_cache is None:
        struct_cache = _load_kb_struct_cache(path)
    if not struct_cache:
        return items
    idx = _build_kb_struct_indexes(struct_cache)
    stats = {"hh": 0, "ym": 0, "types": 0, "rep": 0, "no_price": 0}
    for it in items:
        try:
            is_target = (
                _is_rt_item(it)
                or not int(it.get("hh") or 0)
                or _is_placeholder_ym(it.get("ym") or "")
            )
        except (TypeError, ValueError):
            is_target = True
        if not is_target:
            continue
        entry = _lookup_kb_struct(it, idx)
        if not entry:
            continue

        e_hh = 0
        try:
            e_hh = int(entry.get("hh") or 0)
        except (TypeError, ValueError):
            e_hh = 0
        e_ym = str(entry.get("ym") or "").strip()
        if e_hh > 0 and not int(it.get("hh") or 0):
            it["hh"] = e_hh
            stats["hh"] += 1
        if e_ym and _is_placeholder_ym(it.get("ym") or ""):
            it["ym"] = e_ym
            stats["ym"] += 1

        stypes = [t for t in (entry.get("types") or [])
                  if isinstance(t, dict) and float(t.get("area") or 0) > 0]
        if not stypes:
            continue
        new_types = _assign_realtrade_to_struct_types(stypes, it.get("rt_rows") or [])
        rep = _pick_rep_struct_type(new_types)
        if rep is None:
            # 거래가 하나도 없으면 대표가를 0으로 떨어뜨리지 않고 기존 types/rep 유지
            stats["no_price"] += 1
            continue
        it["types"] = [{
            "area": t["area"], "pyeong": t["pyeong"], "sale_avg": t["sale_avg"],
            "sale_high": t["sale_high"], "sale_low": t["sale_low"], "lease_avg": 0,
        } for t in new_types]
        it["rep"] = {
            "area": rep["area"], "pyeong": rep["pyeong"], "sale_avg": rep["sale_avg"],
            "sale_high": rep["sale_high"], "sale_low": rep["sale_low"], "lease_avg": 0,
        }
        it["live_cash_man"] = int(round(rep["sale_avg"] * 0.30))
        it["pp_pyeong"] = int(round(rep["sale_avg"] / max(1.0, rep["area"] / 3.3058)))
        stats["types"] += 1
        stats["rep"] += 1

    print(f"🏗️ KB 구조 병합: 세대수 {stats['hh']:,}건 · 준공 {stats['ym']:,}건 · "
          f"전 타입·대표 평형 {stats['types']:,}건 (거래 없어 유지 {stats['no_price']:,}건)", flush=True)
    return items


def evaluate_decision_metrics(item):
    rep = item["rep"]
    rt = item.get("rt")
    sale_avg = rep["sale_avg"]
    sale_high = rep.get("sale_high") or sale_avg
    sale_low = rep.get("sale_low") or sale_avg
    j_ratio = item["j_ratio"]
    hh = item["hh"]
    gap_man = item["gap_man"]
    is_toheo = check_toheo(item["sgg"], item["emd"], item.get("rc", "0"), item.get("group", ""))

    gap_high = round(((sale_avg - sale_high) / sale_high * 100.0), 1) if sale_high > 0 else 0.0
    band_spread = round(((sale_high - sale_low) / sale_avg * 100.0), 1) if sale_avg > 0 else 0.0
    tax_man, fee_man = calc_acq_and_fee(sale_avg)
    extra_cost_man = tax_man + fee_man

    is_rt_only = str(item.get("cid", "")).startswith("RT_")
    rt_count = len(item.get("rt_rows") or [])

    if is_rt_only:
        # KB 시세가 없는 실거래 대체 행은 KB 상한·밴드 대비 할인율을 계산할 수 없다
        disc_pts = 0
    elif rt and rt["diff_avg"] < 0:
        disc_pts = int(round(min(50.0, abs(rt["diff_avg"]) * 5.5 + 12.0)))
    else:
        disc_pts = int(round(min(45.0, abs(min(0.0, gap_high)) * 3.8)))

    j_pts = int(round(min(30.0, max(0.0, (j_ratio - 40.0) * 0.75)))) if j_ratio > 0 else 0
    hh_pts = int(round(min(20.0, (hh / 1500.0) * 20.0)))
    bargain_score = min(99, max(10, disc_pts + j_pts + hh_pts))

    tags = []
    reason_line = ""
    if is_rt_only:
        # KB 시세가 없는 RT_ 전용 행: KB_TOP("상한선 +0.0%·호가 상향") 대신 실거래 기준임을 정직하게 표시
        sig_code = "RT_ONLY"
        tags.append("KB 시세 없음")
        if rt_count > 0:
            tags.append(f"최근 실거래 {rt_count}건")
            # 타입 칩을 바꿔도 문구가 어긋나지 않도록 특정 평형 가격 대신 추정 기준을 적는다
            reason_line = f"KB 시세 없음 · 최근 실거래 {rt_count}건 기준 (전용면적별 중앙값 추정)"
        else:
            reason_line = "KB 시세 없음 · 실거래 기준 추정가"
    elif rt and rt["sig_type"] == "DROP":
        sig_code = "DROP"
        tags.append(f"시세 대비 {rt['diff_avg']:+.1f}%")
        tags.append("급매 실거래")
        reason_line = f"KB일반가({fmt_eok(sale_avg)}) 대비 {abs(rt['diff_avg']):.1f}% 할인 실거래 체결"
    elif rt and rt["sig_type"] == "SURGE":
        sig_code = "SURGE"
        tags.append(f"시세 대비 {rt['diff_avg']:+.1f}%")
        tags.append("상한돌파" if j_ratio < 65 else f"전세가율 {j_ratio:.0f}% 지지")
        reason_line = f"전세가율 {j_ratio:.0f}% 하방 지지 속 급매 소진되며 상한 돌파" if j_ratio >= 65 else "거래 회전율 상승과 함께 KB 상한선 돌파 체결"
    elif gap_high >= -1.8:
        sig_code = "KB_TOP"
        tags.append(f"상한선 {gap_high:+.1f}%")
        tags.append("급매 소진" if j_ratio >= 65 else "호가 상향")
        reason_line = f"전세가율 {j_ratio:.0f}% 상승 압력이 매매 상한선을 밀어 올리는 구간" if j_ratio >= 65 else "매물 잠김 속 호가 상한선 근접 (실거래 동반 여부 점검)"
    elif gap_high <= -8.5:
        sig_code = "KB_LOW"
        tags.append(f"상한 대비 {gap_high:+.1f}%")
        tags.append("저평가 밴드")
        reason_line = f"KB 상한가({fmt_eok(sale_high)}) 대비 {abs(gap_high):.1f}% 눌린 구간"
    elif rt:
        sig_code = "RT_NORM"
        tags.append(f"실거래 {rt['diff_avg']:+.1f}%")
        tags.append("최근 거래")
        reason_line = f"최근 실거래({fmt_eok(rt['deal_amt'])})가 KB 밴드 내 안착"
    else:
        sig_code = "NORMAL"
        if j_ratio == 0:
            tags.append("전세 데이터 없음")
        elif j_ratio >= 70.0:
            if j_ratio >= 80:
                tags.append(f"전세가율 {j_ratio:.0f}% 역전세·깡통 주의")
            elif 58 <= j_ratio <= 78:
                tags.append(f"전세가율 {j_ratio:.0f}% 탄탄")
        if hh >= 1000:
            tags.append(f"{hh:,}세대" if hh > 0 else "세대수 확인중")

    warn_level = ""
    warn_label = ""
    if j_ratio >= 80.0:
        warn_level = "RED"
        warn_label = f"전세가율 과열 ({j_ratio:.0f}% · 역전세 위험)"
    elif sig_code == "KB_TOP" and not rt and band_spread >= 14.0:
        warn_level = "RED"
        warn_label = "거래 없는 호가 상승 주의"
    elif gap_man >= 100000 or (0 < j_ratio <= 42.0):
        warn_level = "YELLOW"
        warn_label = f"갭 확대 주의 (필요 갭 {fmt_eok(gap_man)})"

    if is_toheo:
        tags = (["토허제·실거주전용"] + tags)[:2]
        if not warn_level:
            warn_level = "YELLOW"
            warn_label = "토지거래허가구역 (실거주 2년 의무 · 갭투자 불가)"
        if reason_line:
            reason_line += " · 토허제 구역(실거주 전용)"

    return {
        "is_toheo": is_toheo,
        "sig_code": sig_code,
        "tags": tags[:2],
        "reason_line": reason_line,
        "bargain_score": bargain_score,
        "disc_pts": disc_pts,
        "j_pts": j_pts,
        "hh_pts": hh_pts,
        "warn_level": warn_level,
        "warn_label": warn_label,
        "tax_man": tax_man,
        "fee_man": fee_man,
        "extra_cost_man": extra_cost_man,
    }

_OG_FONT_5X7 = {
    "A": (".###.", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"),
    "B": ("####.", "#...#", "#...#", "####.", "#...#", "#...#", "####."),
    "C": (".####", "#....", "#....", "#....", "#....", "#....", ".####"),
    "D": ("####.", "#...#", "#...#", "#...#", "#...#", "#...#", "####."),
    "E": ("#####", "#....", "#....", "####.", "#....", "#....", "#####"),
    "F": ("#####", "#....", "#....", "####.", "#....", "#....", "#...."),
    "G": (".####", "#....", "#....", "#.###", "#...#", "#...#", ".###."),
    "H": ("#...#", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"),
    "I": ("#####", "..#..", "..#..", "..#..", "..#..", "..#..", "#####"),
    "J": ("..###", "...#.", "...#.", "...#.", "...#.", "#..#.", ".##.."),
    "K": ("#...#", "#..#.", "#.#..", "##...", "#.#..", "#..#.", "#...#"),
    "L": ("#....", "#....", "#....", "#....", "#....", "#....", "#####"),
    "M": ("#...#", "##.##", "#.#.#", "#.#.#", "#...#", "#...#", "#...#"),
    "N": ("#...#", "##..#", "#.#.#", "#..##", "#...#", "#...#", "#...#"),
    "O": (".###.", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."),
    "P": ("####.", "#...#", "#...#", "####.", "#....", "#....", "#...."),
    "Q": (".###.", "#...#", "#...#", "#...#", "#.#.#", "#..#.", ".##.#"),
    "R": ("####.", "#...#", "#...#", "####.", "#.#..", "#..#.", "#...#"),
    "S": (".####", "#....", "#....", ".###.", "....#", "....#", "####."),
    "T": ("#####", "..#..", "..#..", "..#..", "..#..", "..#..", "..#.."),
    "U": ("#...#", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."),
    "V": ("#...#", "#...#", "#...#", "#...#", "#...#", ".#.#.", "..#.."),
    "W": ("#...#", "#...#", "#...#", "#.#.#", "#.#.#", "#.#.#", ".#.#."),
    "X": ("#...#", "#...#", ".#.#.", "..#..", ".#.#.", "#...#", "#...#"),
    "Y": ("#...#", "#...#", ".#.#.", "..#..", "..#..", "..#..", "..#.."),
    "Z": ("#####", "....#", "...#.", "..#..", ".#...", "#....", "#####"),
    "0": (".###.", "#...#", "#..##", "#.#.#", "##..#", "#...#", ".###."),
    "1": ("..#..", ".##..", "..#..", "..#..", "..#..", "..#..", ".###."),
    "2": (".###.", "#...#", "....#", "...#.", "..#..", ".#...", "#####"),
    "3": ("####.", "....#", "....#", ".###.", "....#", "....#", "####."),
    "4": ("...#.", "..##.", ".#.#.", "#..#.", "#####", "...#.", "...#."),
    "5": ("#####", "#....", "####.", "....#", "....#", "#...#", ".###."),
    "6": (".###.", "#....", "#....", "####.", "#...#", "#...#", ".###."),
    "7": ("#####", "....#", "...#.", "..#..", "..#..", "..#..", "..#.."),
    "8": (".###.", "#...#", "#...#", ".###.", "#...#", "#...#", ".###."),
    "9": (".###.", "#...#", "#...#", ".####", "....#", "....#", ".###."),
    ".": (".....", ".....", ".....", ".....", ".....", ".##..", ".##.."),
    "-": (".....", ".....", ".....", "#####", ".....", ".....", "....."),
    "/": ("....#", "....#", "...#.", "..#..", ".#...", "#....", "#...."),
    ":": (".....", ".##..", ".##..", ".....", ".##..", ".##..", "....."),
    "+": (".....", "..#..", "..#..", "#####", "..#..", "..#..", "....."),
    "·": (".....", ".....", "..#..", "..#..", "..#..", ".....", "....."),
    " ": (".....", ".....", ".....", ".....", ".....", ".....", "....."),
}


def _make_og_cover_png(w=OG_IMAGE_W, h=OG_IMAGE_H):
    """1200x630 OG 공유 카드(og-cover.png)를 표준 라이브러리(zlib/struct)만으로 생성.
    외부 라이브러리(Pillow 등) 없이 CI에서도 동일한 결과를 재현한다."""
    font = _OG_FONT_5X7
    px = bytearray(w * h * 3)

    def blend(x, y, r, g, b, a=1.0):
        if 0 <= x < w and 0 <= y < h:
            i = (y * w + x) * 3
            if a >= 1.0:
                px[i] = r
                px[i + 1] = g
                px[i + 2] = b
            else:
                ia = 1.0 - a
                px[i] = int(px[i] * ia + r * a + 0.5)
                px[i + 1] = int(px[i + 1] * ia + g * a + 0.5)
                px[i + 2] = int(px[i + 2] * ia + b * a + 0.5)

    def fill_rect(x0, y0, x1, y1, r, g, b, a=1.0):
        x0 = max(0, int(x0)); y0 = max(0, int(y0)); x1 = min(w, int(x1)); y1 = min(h, int(y1))
        for yy in range(y0, y1):
            for xx in range(x0, x1):
                blend(xx, yy, r, g, b, a)

    def disc(cx, cy, rad, r, g, b, a=1.0):
        rr = rad * rad
        for yy in range(max(0, int(cy - rad)), min(h, int(cy + rad) + 1)):
            for xx in range(max(0, int(cx - rad)), min(w, int(cx + rad) + 1)):
                if (xx - cx) ** 2 + (yy - cy) ** 2 <= rr:
                    blend(xx, yy, r, g, b, a)

    def ring(cx, cy, rad, thick, r, g, b, a=1.0):
        r_out = rad + thick * 0.5
        r_in = rad - thick * 0.5
        lo = max(0, int(cx - r_out) - 1); hi = min(w, int(cx + r_out) + 2)
        ly = max(0, int(cy - r_out) - 1); hy = min(h, int(cy + r_out) + 2)
        for yy in range(ly, hy):
            for xx in range(lo, hi):
                d2 = (xx - cx) ** 2 + (yy - cy) ** 2
                if r_in * r_in <= d2 <= r_out * r_out:
                    blend(xx, yy, r, g, b, a)

    def line(x0, y0, x1, y1, thick, r, g, b, a=1.0):
        import math
        dist = max(1, int(math.hypot(x1 - x0, y1 - y0) * 1.5))
        rad = thick * 0.5
        for i in range(dist + 1):
            t = i / dist
            cx = x0 + (x1 - x0) * t
            cy = y0 + (y1 - y0) * t
            lo_x = max(0, int(cx - rad) - 1); hi_x = min(w, int(cx + rad) + 2)
            lo_y = max(0, int(cy - rad) - 1); hi_y = min(h, int(cy + rad) + 2)
            for yy in range(lo_y, hi_y):
                for xx in range(lo_x, hi_x):
                    if (xx - cx) ** 2 + (yy - cy) ** 2 <= rad * rad:
                        blend(xx, yy, r, g, b, a)

    def glow(cx, cy, rad, r, g, b, strength):
        for yy in range(max(0, int(cy - rad)), min(h, int(cy + rad) + 1)):
            dy = yy - cy
            for xx in range(max(0, int(cx - rad)), min(w, int(cx + rad) + 1)):
                dx = xx - cx
                d = (dx * dx + dy * dy) ** 0.5
                if d < rad:
                    f = 1.0 - d / rad
                    blend(xx, yy, r, g, b, f * f * strength)

    def draw_text(x, y, text, scale, r, g, b, a=1.0, tracking=1):
        cx = x
        for ch in text.upper():
            glyph = font.get(ch) or font[" "]
            for row_i, row in enumerate(glyph):
                for col_i, c in enumerate(row):
                    if c == "#":
                        fill_rect(cx + col_i * scale, y + row_i * scale,
                                  cx + (col_i + 1) * scale, y + (row_i + 1) * scale, r, g, b, a)
            cx += (5 + tracking) * scale

    # 1) 세로 그라데이션 배경 (딥 네이비)
    for yy in range(h):
        t = yy / float(h - 1)
        rr = int(7 + (16 - 7) * t)
        gg = int(11 + (26 - 11) * t)
        bb = int(20 + (52 - 20) * t)
        px[yy * w * 3:(yy + 1) * w * 3] = bytes((rr, gg, bb)) * w

    # 2) 은은한 글로우 (좌하 시안 · 우상 퍼플)
    glow(150, 520, 420, 56, 189, 248, 0.20)
    glow(1060, 80, 420, 168, 85, 247, 0.20)

    # 3) 미세 그리드
    for gx in range(0, w, 42):
        for yy in range(h):
            blend(gx, yy, 148, 163, 184, 0.045)
    for gy in range(0, h, 42):
        for xx in range(w):
            blend(xx, gy, 148, 163, 184, 0.045)

    # 4) 내집컷 엠블럼 (좌측): 하우스 + 골드 체크·컷 라인
    import math as _math
    glow(286, 330, 280, 99, 102, 241, 0.22)
    # 은은한 수평 컷 기준선
    line(88, 500, 484, 500, 2, 148, 163, 184, 0.16)
    # 브랜드 리듬 링
    ring(286, 330, 232, 2, 56, 189, 248, 0.18)
    ring(286, 330, 190, 2, 168, 85, 247, 0.16)
    # 하우스 라인 (좌측 시안 → 우측 퍼플)
    line(136, 456, 136, 318, 14, 56, 189, 248, 0.96)
    line(136, 318, 286, 172, 14, 96, 165, 250, 0.96)
    line(286, 172, 436, 318, 14, 168, 85, 247, 0.96)
    line(436, 318, 436, 456, 14, 192, 132, 252, 0.96)
    disc(286, 172, 5, 224, 231, 255, 0.95)
    # 샴페인 골드 체크 라인
    line(250, 342, 282, 374, 13, 251, 191, 36, 1.0)
    line(282, 374, 330, 306, 13, 246, 223, 160, 1.0)
    # 골드 컷 라인 브래킷
    line(150, 500, 422, 500, 7, 251, 191, 36, 0.98)
    line(150, 500, 150, 478, 7, 246, 223, 160, 0.98)
    line(422, 500, 422, 478, 7, 246, 223, 160, 0.98)

    # 5) 타이포그래피 (우측 패널)
    tx = 566
    draw_text(tx, 158, "JIKNO20 RESEARCH", 4, 251, 191, 36, 0.95)
    draw_text(tx, 212, "NAEJI", 11, 248, 250, 252, 1.0)
    draw_text(tx + 5 * 66, 212, "CUT", 11, 251, 191, 36, 1.0)
    fill_rect(tx, 306, 1140, 311, 56, 189, 248, 0.9)
    fill_rect(tx, 306, tx + 96, 311, 251, 191, 36, 1.0)
    draw_text(tx, 336, "BUDGET CUT · REAL CASH", 4, 226, 232, 240, 0.95)
    draw_text(tx, 384, "KB PRICE + REAL TRADE", 4, 148, 163, 184, 0.95)
    draw_text(tx, 432, f"{YEAR_STR} · EVERY 08:30 KST", 4, 56, 189, 248, 0.95)

    # 6) 푸터 주소
    draw_text(60, 566, "NAEJIPCUT · APT-RADAR-5GH.PAGES.DEV", 3, 148, 163, 184, 0.85)

    raw = bytearray()
    stride = w * 3
    for yy in range(h):
        raw.append(0)
        raw.extend(px[yy * stride:(yy + 1) * stride])

    def _chunk(tag, data):
        return _struct.pack("!I", len(data)) + tag + data + _struct.pack("!I", _zlib.crc32(tag + data) & 0xffffffff)

    ihdr = _struct.pack("!IIBBBBB", w, h, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", _zlib.compress(bytes(raw), 6)) + _chunk(b"IEND", b"")


class _OgPngCanvas:
    """표준 라이브러리(zlib/struct)만으로 1200x630 OG 카드를 그리는 작은 픽셀 캔버스.
    CI에 Pillow가 없어도 build_site.py가 항상 같은 결과를 만든다."""

    def __init__(self, w=OG_IMAGE_W, h=OG_IMAGE_H):
        self.w = w
        self.h = h
        self.px = bytearray(w * h * 3)

    def blend(self, x, y, r, g, b, a=1.0):
        if 0 <= x < self.w and 0 <= y < self.h:
            i = (y * self.w + x) * 3
            p = self.px
            if a >= 1.0:
                p[i] = r; p[i + 1] = g; p[i + 2] = b
            else:
                ia = 1.0 - a
                p[i] = int(p[i] * ia + r * a + 0.5)
                p[i + 1] = int(p[i + 1] * ia + g * a + 0.5)
                p[i + 2] = int(p[i + 2] * ia + b * a + 0.5)

    def fill_rect(self, x0, y0, x1, y1, r, g, b, a=1.0):
        x0 = max(0, int(x0)); y0 = max(0, int(y0)); x1 = min(self.w, int(x1)); y1 = min(self.h, int(y1))
        for yy in range(y0, y1):
            for xx in range(x0, x1):
                self.blend(xx, yy, r, g, b, a)

    def disc(self, cx, cy, rad, r, g, b, a=1.0):
        rr = rad * rad
        w = self.w; h = self.h
        for yy in range(max(0, int(cy - rad)), min(h, int(cy + rad) + 1)):
            dy = yy - cy
            for xx in range(max(0, int(cx - rad)), min(w, int(cx + rad) + 1)):
                dx = xx - cx
                if dx * dx + dy * dy <= rr:
                    self.blend(xx, yy, r, g, b, a)

    def ring(self, cx, cy, rad, thick, r, g, b, a=1.0):
        r_out = rad + thick * 0.5
        r_in = rad - thick * 0.5
        w = self.w; h = self.h
        lo = max(0, int(cx - r_out) - 1); hi = min(w, int(cx + r_out) + 2)
        ly = max(0, int(cy - r_out) - 1); hy = min(h, int(cy + r_out) + 2)
        for yy in range(ly, hy):
            for xx in range(lo, hi):
                d2 = (xx - cx) ** 2 + (yy - cy) ** 2
                if r_in * r_in <= d2 <= r_out * r_out:
                    self.blend(xx, yy, r, g, b, a)

    def line(self, x0, y0, x1, y1, thick, r, g, b, a=1.0):
        dist = max(1, int(math.hypot(x1 - x0, y1 - y0) * 1.5))
        rad = thick * 0.5
        for i in range(dist + 1):
            t = i / dist
            cx = x0 + (x1 - x0) * t
            cy = y0 + (y1 - y0) * t
            lo_x = max(0, int(cx - rad) - 1); hi_x = min(self.w, int(cx + rad) + 2)
            lo_y = max(0, int(cy - rad) - 1); hi_y = min(self.h, int(cy + rad) + 2)
            for yy in range(lo_y, hi_y):
                for xx in range(lo_x, hi_x):
                    if (xx - cx) ** 2 + (yy - cy) ** 2 <= rad * rad:
                        self.blend(xx, yy, r, g, b, a)

    def glow(self, cx, cy, rad, r, g, b, strength):
        w = self.w; h = self.h
        for yy in range(max(0, int(cy - rad)), min(h, int(cy + rad) + 1)):
            dy = yy - cy
            for xx in range(max(0, int(cx - rad)), min(w, int(cx + rad) + 1)):
                dx = xx - cx
                d = (dx * dx + dy * dy) ** 0.5
                if d < rad:
                    f = 1.0 - d / rad
                    self.blend(xx, yy, r, g, b, f * f * strength)

    def draw_text(self, x, y, text, scale, r, g, b, a=1.0, tracking=1):
        cx = x
        for ch in str(text).upper():
            glyph = _OG_FONT_5X7.get(ch) or _OG_FONT_5X7[" "]
            for row_i, row in enumerate(glyph):
                for col_i, c in enumerate(row):
                    if c == "#":
                        self.fill_rect(cx + col_i * scale, y + row_i * scale,
                                       cx + (col_i + 1) * scale, y + (row_i + 1) * scale, r, g, b, a)
            cx += (5 + tracking) * scale

    def text_width(self, text, scale, tracking=1):
        return len(str(text)) * (5 + tracking) * scale

    def vertical_gradient(self, top_rgb, bottom_rgb):
        w = self.w; h = self.h
        tr, tg, tb = top_rgb
        br, bg_, bb = bottom_rgb
        for yy in range(h):
            t = yy / float(h - 1)
            rr = int(tr + (br - tr) * t)
            gg = int(tg + (bg_ - tg) * t)
            bb2 = int(tb + (bb - tb) * t)
            self.px[yy * w * 3:(yy + 1) * w * 3] = bytes((rr, gg, bb2)) * w

    def grid(self, step=42, alpha=0.045):
        w = self.w; h = self.h
        for gx in range(0, w, step):
            for yy in range(h):
                self.blend(gx, yy, 148, 163, 184, alpha)
        for gy in range(0, h, step):
            for xx in range(w):
                self.blend(xx, gy, 148, 163, 184, alpha)

    def to_png(self):
        raw = bytearray()
        stride = self.w * 3
        for yy in range(self.h):
            raw.append(0)
            raw.extend(self.px[yy * stride:(yy + 1) * stride])

        def _chunk(tag, data):
            return _struct.pack("!I", len(data)) + tag + data + _struct.pack("!I", _zlib.crc32(tag + data) & 0xffffffff)

        ihdr = _struct.pack("!IIBBBBB", self.w, self.h, 8, 2, 0, 0, 0)
        return b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", _zlib.compress(bytes(raw), 6)) + _chunk(b"IEND", b"")


# 등급별 메탈릭 팔레트 — 앱 성적표 카드(FLEX_THEMES)와 같은 색 계열
_OG_COMPARE_THEMES = {
    "S": {"bg1": (26, 21, 10), "bg2": (7, 6, 4), "accent": (245, 206, 78), "soft": (255, 247, 209),
          "glow1": (250, 205, 70, 0.30), "glow2": (255, 222, 140, 0.12), "line": (245, 205, 90)},
    "A": {"bg1": (13, 42, 51), "bg2": (5, 14, 24), "accent": (228, 201, 144), "soft": (251, 241, 214),
          "glow1": (28, 170, 140, 0.30), "glow2": (230, 200, 140, 0.18), "line": (214, 196, 146)},
    "B": {"bg1": (18, 41, 92), "bg2": (6, 13, 34), "accent": (206, 220, 242), "soft": (255, 255, 255),
          "glow1": (78, 130, 240, 0.30), "glow2": (190, 205, 230, 0.12), "line": (190, 206, 230)},
    "C": {"bg1": (46, 37, 34), "bg2": (12, 10, 10), "accent": (224, 164, 136), "soft": (255, 230, 214),
          "glow1": (215, 135, 105, 0.28), "glow2": (160, 100, 80, 0.10), "line": (220, 155, 128)},
    "D": {"bg1": (35, 42, 53), "bg2": (10, 13, 18), "accent": (198, 208, 220), "soft": (247, 250, 255),
          "glow1": (160, 180, 205, 0.24), "glow2": (110, 130, 155, 0.10), "line": (175, 190, 206)},
    "": {"bg1": (16, 26, 62), "bg2": (7, 11, 20), "accent": (56, 189, 248), "soft": (248, 250, 252),
         "glow1": (56, 189, 248, 0.26), "glow2": (168, 85, 247, 0.22), "line": (251, 191, 36)},
}
_OG_COMPARE_TAGLINES = {
    "S": "CAN YOU BEAT S TIER",
    "A": "CAN YOU BEAT A TIER",
    "B": "SOLID B TIER. BEAT IT",
    "C": "C TIER TODAY. NEXT B",
    "D": "D TIER TODAY. CLIMB UP",
    "": "COMPARE YOUR CUT",
}


def _make_compare_og_png(grade=""):
    """compare_link 공유용 등급별 OG 카드(1200x630, 정적 PNG). grade가 ''이면 기본 카드."""
    g = str(grade or "").upper()
    if g not in _OG_COMPARE_THEMES:
        g = ""
    th = _OG_COMPARE_THEMES[g]
    cv = _OgPngCanvas(OG_IMAGE_W, OG_IMAGE_H)
    cv.vertical_gradient(th["bg1"], th["bg2"])
    cv.glow(170, 500, 420, *th["glow1"])
    cv.glow(1040, 90, 420, *th["glow2"])
    cv.grid(42, 0.04)
    # 좌측 등급 인장
    ac = th["accent"]
    soft = th["soft"]
    cx, cy = 286, 315
    cv.glow(cx, cy, 260, ac[0], ac[1], ac[2], 0.18)
    cv.ring(cx, cy, 218, 5, ac[0], ac[1], ac[2], 0.85)
    cv.ring(cx, cy, 198, 2, ac[0], ac[1], ac[2], 0.35)
    cv.ring(cx, cy, 168, 2, 148, 163, 184, 0.22)
    if g:
        sc = 24
        gw = cv.text_width(g, sc) - sc
        cv.draw_text(cx - gw // 2, cy - (7 * sc) // 2 - 14, g, sc, soft[0], soft[1], soft[2], 1.0)
        tw = cv.text_width("TIER", 4) - 4
        cv.draw_text(cx - tw // 2, cy + 118, "TIER", 4, ac[0], ac[1], ac[2], 0.95)
    else:
        sc = 15
        gw = cv.text_width("VS", sc) - sc
        cv.draw_text(cx - gw // 2, cy - (7 * sc) // 2, "VS", sc, soft[0], soft[1], soft[2], 1.0)
        tw = cv.text_width("TIER", 4) - 4
        cv.draw_text(cx - tw // 2, cy + 94, "TIER", 4, ac[0], ac[1], ac[2], 0.95)
    # 우측 패널
    tx = 566
    cv.draw_text(tx, 158, "COMPARE CHALLENGE", 4, ac[0], ac[1], ac[2], 0.95)
    if g:
        cv.draw_text(tx, 200, g, 12, soft[0], soft[1], soft[2], 1.0)
        cv.draw_text(tx + cv.text_width(g, 12) + 16, 200, "TIER", 12, ac[0], ac[1], ac[2], 1.0)
    else:
        cv.draw_text(tx, 200, "YOUR", 11, soft[0], soft[1], soft[2], 1.0)
        cv.draw_text(tx + cv.text_width("YOUR", 11) + 14, 200, "CUT", 11, ac[0], ac[1], ac[2], 1.0)
    cv.fill_rect(tx, 320, 1140, 325, th["line"][0], th["line"][1], th["line"][2], 0.75)
    cv.fill_rect(tx, 320, tx + 120, 325, ac[0], ac[1], ac[2], 1.0)
    cv.draw_text(tx, 348, _OG_COMPARE_TAGLINES[g], 4, 226, 232, 240, 0.95)
    cv.draw_text(tx, 402, "TIER CHECK IN 10 SEC", 4, ac[0], ac[1], ac[2], 0.92)
    cv.draw_text(60, 566, "NAEJIPCUT · APT-RADAR-5GH.PAGES.DEV", 3, 148, 163, 184, 0.85)
    return cv.to_png()


def _make_list_og_png():
    """예산×지역 랜딩 페이지(/list/*) 공유용 정적 OG 카드(1200x630)."""
    cv = _OgPngCanvas(OG_IMAGE_W, OG_IMAGE_H)
    cv.vertical_gradient((7, 11, 20), (16, 26, 52))
    cv.glow(150, 520, 420, 56, 189, 248, 0.20)
    cv.glow(1060, 80, 420, 168, 85, 247, 0.20)
    cv.grid(42, 0.045)
    cv.glow(286, 330, 280, 99, 102, 241, 0.22)
    cv.line(88, 500, 484, 500, 2, 148, 163, 184, 0.16)
    cv.ring(286, 330, 232, 2, 56, 189, 248, 0.18)
    cv.ring(286, 330, 190, 2, 168, 85, 247, 0.16)
    cv.line(136, 456, 136, 318, 14, 56, 189, 248, 0.96)
    cv.line(136, 318, 286, 172, 14, 96, 165, 250, 0.96)
    cv.line(286, 172, 436, 318, 14, 168, 85, 247, 0.96)
    cv.line(436, 318, 436, 456, 14, 192, 132, 252, 0.96)
    cv.disc(286, 172, 5, 224, 231, 255, 0.95)
    cv.line(250, 342, 282, 374, 13, 251, 191, 36, 1.0)
    cv.line(282, 374, 330, 306, 13, 246, 223, 160, 1.0)
    cv.line(150, 500, 422, 500, 7, 251, 191, 36, 0.98)
    cv.line(150, 500, 150, 478, 7, 246, 223, 160, 0.98)
    cv.line(422, 500, 422, 478, 7, 246, 223, 160, 0.98)
    tx = 566
    cv.draw_text(tx, 158, "BUDGET X REGION", 4, 251, 191, 36, 0.95)
    cv.draw_text(tx, 200, "FIND", 9, 248, 250, 252, 1.0)
    cv.draw_text(tx + cv.text_width("FIND", 9) + 14, 200, "MY CUT", 9, 251, 191, 36, 1.0)
    cv.fill_rect(tx, 290, 1140, 295, 56, 189, 248, 0.9)
    cv.fill_rect(tx, 290, tx + 110, 295, 251, 191, 36, 1.0)
    cv.draw_text(tx, 322, "SEOUL · GYEONGGI · INCHEON", 3, 226, 232, 240, 0.95)
    cv.draw_text(tx, 356, "BUSAN · DAEGU · ALL KOREA", 3, 226, 232, 240, 0.95)
    cv.draw_text(tx, 402, "LIVE BUDGET LANDING", 4, 56, 189, 248, 0.95)
    cv.draw_text(60, 566, "NAEJIPCUT · APT-RADAR-5GH.PAGES.DEV", 3, 148, 163, 184, 0.85)
    return cv.to_png()


def write_sitemap_files(out_dir, entries, iso_date):
    """sitemap.xml을 URL 인코딩·XML 이스케이프해 생성한다.
    URL이 50,000개(또는 45MB)를 넘으면 sitemap-index.xml + sitemap-1.xml…로 분할하고
    robots.txt 호환을 위해 sitemap.xml에도 인덱스를 같은 내용으로 기록한다."""
    max_urls = 50000
    max_bytes = 45 * 1024 * 1024
    header = '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
    footer = "</urlset>\n"
    head_b = len(header.encode("utf-8")) + len(footer.encode("utf-8"))
    chunks = []
    cur = []
    cur_bytes = head_b
    for loc, prio, freq in entries:
        line = (f"  <url><loc>{_esc_xml(loc)}</loc><lastmod>{iso_date}</lastmod>"
                f"<changefreq>{_esc_xml(freq)}</changefreq><priority>{prio:.1f}</priority></url>\n")
        lb = len(line.encode("utf-8"))
        if cur and (len(cur) >= max_urls or cur_bytes + lb > max_bytes):
            chunks.append(cur)
            cur = []
            cur_bytes = head_b
        cur.append(line)
        cur_bytes += lb
    if cur:
        chunks.append(cur)
    if not chunks:
        chunks = [[]]
    if len(chunks) == 1:
        with open(os.path.join(out_dir, "sitemap.xml"), "w", encoding="utf-8") as f:
            f.write(header + "".join(chunks[0]) + footer)
        return 1
    idx_lines = ['<?xml version="1.0" encoding="UTF-8"?>\n',
                 '<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n']
    for i, ch in enumerate(chunks, 1):
        name = f"sitemap-{i}.xml"
        with open(os.path.join(out_dir, name), "w", encoding="utf-8") as f:
            f.write(header + "".join(ch) + footer)
        idx_lines.append(f"  <sitemap><loc>{_esc_xml(SITE_BASE_URL + '/' + name)}</loc>"
                         f"<lastmod>{iso_date}</lastmod></sitemap>\n")
    idx_lines.append("</sitemapindex>\n")
    idx_xml = "".join(idx_lines)
    with open(os.path.join(out_dir, "sitemap-index.xml"), "w", encoding="utf-8") as f:
        f.write(idx_xml)
    with open(os.path.join(out_dir, "sitemap.xml"), "w", encoding="utf-8") as f:
        f.write(idx_xml)
    return len(chunks)


DETAIL_CTA_UTM_SOURCE = "apt_detail"
DETAIL_CTA_UTM_CAMPAIGN = "detail_to_tier"
_DETAIL_REG_CODES = ("ALL", "SEOUL", "METRO", "BUSAN", "DAEGU", "DAEJEON", "GWANGJU", "ULSAN", "LOCAL", "GYEONGGI", "INCHEON")


def _calc_pmt_man(loan_man, annual_rate_pct=4.0, years=30):
    """원리금균등 월 상환액(만원) — 앱의 calcPMTMan(4.0%·30년)과 같은 공식."""
    try:
        loan = float(loan_man or 0)
        rate = float(annual_rate_pct)
        yrs = int(years)
    except (TypeError, ValueError):
        return 0
    if loan <= 0 or yrs <= 0:
        return 0
    r = (rate / 100.0) / 12.0
    n = yrs * 12
    if r <= 0:
        return int(round(loan / n))
    pow_v = (1.0 + r) ** n
    return int(round(loan * (r * pow_v) / (pow_v - 1.0)))


# ── 메인 앱(app.js) LTV·취득세·중개보수 공식의 Python 미러 (랜딩 페이지 숫자 일치용) ──
def _js_round(v):
    return int(math.floor(float(v) + 0.5))


def _js_floor(v):
    return int(math.floor(float(v)))


def is_sudogwon_group(group):
    return str(group or "").upper() in ("SEOUL", "METRO", "GYEONGGI")


def loan_price_cap_man(price_man):
    p = float(price_man or 0)
    return 60000 if p <= 150000 else (40000 if p <= 250000 else 20000)


def get_loan_rule(is_toheo, houses, first_home, group, price_man):
    """app.js getLoanRule() 미러 — 2026-12 금융위 기준(생애최초 지방 80%·수도권/규제 70%, 일반 규제지역 40% 등)."""
    h = int(houses or 1)
    price = float(price_man or 0)
    if first_home:
        if not is_sudogwon_group(group) and not is_toheo:
            return {"ltv": 0.8, "cap_kind": "local6", "cap_man": 60000, "ltv_pct": 80}
        return {"ltv": 0.7, "cap_kind": "tier", "cap_man": loan_price_cap_man(price) if price > 0 else 0, "ltv_pct": 70}
    if h == 1:
        if is_toheo:
            return {"ltv": 0.4, "cap_kind": "tier", "cap_man": loan_price_cap_man(price) if price > 0 else 0, "ltv_pct": 40}
        return {"ltv": 0.7, "cap_kind": "none", "cap_man": 0, "ltv_pct": 70}
    if is_toheo:
        return {"ltv": 0.0, "cap_kind": "none", "cap_man": 0, "ltv_pct": 0}
    return {"ltv": 0.6, "cap_kind": "none", "cap_man": 0, "ltv_pct": 60}


def loan_amount_for_rule(price_man, income_man, rule):
    if not rule or not (rule.get("ltv", 0) > 0):
        return 0
    price = float(price_man or 0)
    ltv_cap = _js_floor(price * rule["ltv"])
    reg_cap = 999999
    if rule.get("cap_kind") == "local6":
        reg_cap = 60000
    elif rule.get("cap_kind") == "tier":
        reg_cap = loan_price_cap_man(price)
    inc = float(income_man or 0)
    dsr_cap = _js_floor(inc * 6.0) if inc > 0 else 999999
    return max(0, min(ltv_cap, reg_cap, dsr_cap))


def calc_dynamic_loan_man(price_man, is_toheo, houses, income_man, first_home, group):
    price = float(price_man or 0)
    if not first_home:
        return loan_amount_for_rule(price, income_man, get_loan_rule(is_toheo, houses, 0, group, price))
    general_loan = loan_amount_for_rule(price, income_man, get_loan_rule(is_toheo, 1, 0, group, price))
    first_loan = loan_amount_for_rule(price, income_man, get_loan_rule(is_toheo, 1, 1, group, price))
    return max(general_loan, first_loan)


def get_effective_loan_rule(is_toheo, houses, first_home, group, price_man, income_man):
    price = float(price_man or 0)
    if not first_home:
        return get_loan_rule(is_toheo, houses, 0, group, price)
    fr = get_loan_rule(is_toheo, 1, 1, group, price)
    gr = get_loan_rule(is_toheo, 1, 0, group, price)
    fl = loan_amount_for_rule(price, income_man, fr)
    gl = loan_amount_for_rule(price, income_man, gr)
    if gl >= fl:
        return dict(gr, first_home=True, applied_general=True)
    return dict(fr, first_home=True, applied_general=False)


def calc_acq_tax_detail_man(price_man, area_m2, houses=1, is_toheo=False):
    """app.js calcAcqTaxDetail() 미러 — 취득세 + 지방교육세 + 농어촌특별세 추정."""
    price = float(price_man or 0)
    area = float(area_m2 or 84)  # app.js: Number(d[25] || 84)
    h = int(houses or 1)
    over85 = area > 85
    if h >= 4:
        acq_rate, edu_rate, nong_rate = 0.12, 0.004, (0.006 if over85 else 0.0)
    elif h == 3 or (h == 2 and is_toheo):
        acq_rate, edu_rate, nong_rate = 0.08, 0.004, (0.006 if over85 else 0.0)
    else:
        if price <= 60000:
            base_rate = 0.01
        elif price <= 90000:
            base_rate = ((price / 10000.0) * 2.0 / 3.0 - 3.0) / 100.0
        else:
            base_rate = 0.03
        acq_rate = base_rate
        edu_rate = base_rate * 0.1
        nong_rate = 0.002 if over85 else 0.0
    acq = _js_round(price * acq_rate)
    edu = _js_round(price * edu_rate)
    nong = _js_round(price * nong_rate)
    return {"acq": acq, "edu": edu, "nong": nong, "total": acq + edu + nong,
            "rate": acq_rate + edu_rate + nong_rate}


def calc_brokerage_fee_detail_man(price_man):
    """app.js calcBrokerageFeeDetail() 미러 — 중개보수 상한요율 + 부가세 10%."""
    price = float(price_man or 0)
    if price >= 150000:
        rate = 0.007
    elif price >= 120000:
        rate = 0.006
    elif price >= 90000:
        rate = 0.005
    elif price >= 20000:
        rate = 0.004
    else:
        rate = 0.005
    fee = _js_round(price * rate)
    vat = _js_round(fee * 0.10)
    return {"fee": fee, "vat": vat, "total": fee + vat, "rate": rate}


def calc_real_cash_info_man(sale_man, area_m2, is_toheo, group, houses=1, first_home=0,
                            income_man=0, mode="LIVE", gap_man=0):
    """app.js calcRealCashInfo() 미러 — 실거주 실부담(필요 현금)·갭투자 실부담."""
    sale = float(sale_man or 0)
    area = float(area_m2 or 84)  # app.js: Number(d[25] || 84)
    tax = calc_acq_tax_detail_man(sale, area, houses, is_toheo)
    fee = calc_brokerage_fee_detail_man(sale)
    extra = tax["total"] + fee["total"]
    if mode == "GAP":
        if is_toheo or int(houses or 1) >= 3:
            return {"blocked": True, "nodata": False, "real_cash": -1, "extra": extra, "tax": tax, "fee": fee, "loan": 0}
        gap = float(gap_man or 0)
        if gap <= 0:
            return {"blocked": False, "nodata": True, "real_cash": 0, "extra": extra, "tax": tax, "fee": fee, "loan": 0}
        return {"blocked": False, "nodata": False, "real_cash": gap + extra, "extra": extra, "tax": tax, "fee": fee, "loan": 0}
    loan = calc_dynamic_loan_man(sale, is_toheo, houses, income_man, first_home, group)
    real_cash = (sale - loan) + extra
    return {"blocked": False, "nodata": False, "real_cash": real_cash, "extra": extra, "tax": tax, "fee": fee, "loan": loan}


def calc_real_burden_man(sale_man, area_m2, is_toheo, group, houses=1, first_home=0,
                         income_man=0, mode="LIVE", gap_man=0):
    info = calc_real_cash_info_man(sale_man, area_m2, is_toheo, group, houses, first_home, income_man, mode, gap_man)
    if info["blocked"]:
        return -1
    if info["nodata"]:
        return 0
    return info["real_cash"]


def detail_real_cash_info(item, dm=None):
    """상세 페이지·임장 준비팩·상세 CTA 프리필이 쓰는 '이 집 실거주 필요 현금' — 단일 진실 공급원(SSOT).

    메인 앱(app.js)의 calcRealCashInfo()와 같은 미러(calc_real_cash_info_man)를 그대로 쓴다.
    - 대출: calcDynamicLoan과 같은 규칙(토허제 무주택·처분조건부 1주택 LTV 40%·시가별 상한 / 비규제 70%)
    - 부대비: 취득세+지방교육세(+전용 85㎡ 초과 농어촌특별세 0.2%) + 중개보수(+VAT 10%) — calcAcqTaxDetail·calcBrokerageFeeDetail과 동일
    - 메인 앱 기본 조건(실거주 · 무주택·처분조건부 1주택 · 연소득 제한 없음)과 같은 기준이다.
    예전에는 상세 페이지가 round(매매가×0.4/0.7) + calc_acq_and_fee(농특세·부가세 없음)를 따로 계산해
    메인 앱과 금액이 어긋났다(예: 헬리오시티 실부담 27억 6,400만 vs 27억 6,600만 = 200만 원 차이).
    """
    rep = (item or {}).get("rep") or {}
    try:
        sale = float(rep.get("sale_avg") or 0)
    except (TypeError, ValueError):
        sale = 0.0
    try:
        area = float(rep.get("area") or 0)
    except (TypeError, ValueError):
        area = 0.0
    group = str((item or {}).get("group") or "").upper()
    if isinstance(dm, dict) and "is_toheo" in dm:
        is_toheo = bool(dm["is_toheo"])
    else:
        it = item or {}
        is_toheo = check_toheo(it.get("sgg", ""), it.get("emd", ""), it.get("rc", "0"), group)
    info = calc_real_cash_info_man(sale, area if area > 0 else 84, is_toheo, group,
                                   houses=1, first_home=0, income_man=0, mode="LIVE",
                                   gap_man=(item or {}).get("gap_man") or 0)
    rule = get_effective_loan_rule(is_toheo, 1, 0, group, sale, 0)
    return {
        "is_toheo": is_toheo,
        "loan": int(info["loan"]),
        "extra": info["extra"],
        "tax_total": int(info["tax"]["total"]),
        "fee_total": int(info["fee"]["total"]),
        "real_cash": int(round(info["real_cash"])),
        "ltv_pct": int(rule.get("ltv_pct") or 0),
        "monthly": _calc_pmt_man(info["loan"], 4.0, 30),
    }


# ── 예산×지역 SEO 랜딩 페이지 도우미 ──
def _sgg_has_prefix(sgg, prefixes):
    s = str(sgg or "")
    return any(s.startswith(p) or (" " + p) in s for p in prefixes)


def landing_region_match(group, sgg, region_key):
    """app.js matchRegion(reg)와 같은 지역 판별(경기·인천·대구 포함)."""
    g = str(group or "")
    s = str(sgg or "")
    if region_key == "all":
        return True
    if region_key == "seoul":
        return g == "SEOUL"
    if region_key == "busan":
        return g == "BUSAN"
    if region_key == "daegu":
        return g == "DAEGU" or s in LANDING_DAEGU_GU
    if region_key == "gyeonggi":
        return g == "METRO" and _sgg_has_prefix(s, LANDING_GYEONGGI_PREFIXES)
    if region_key == "incheon":
        return (g == "METRO" and not _sgg_has_prefix(s, LANDING_GYEONGGI_PREFIXES)
                and _sgg_has_prefix(s, LANDING_INCHEON_PREFIXES))
    return False


def landing_slug(region_key, budget_man, first=False):
    base = f"{region_key}-{LANDING_BUDGET_SLUG[budget_man]}"
    return base + "-first" if first else base


def landing_page_url(slug):
    return f"{SITE_BASE_URL}/list/{_url_quote(str(slug), safe='')}"


def build_landing_cta_url(region_key, budget_man, first=False):
    reg = LANDING_REGIONS[region_key]["app_reg"]
    params = [("mode", "LIVE"), ("reg", reg), ("cash", str(int(budget_man))), ("goal", "MAX"),
              ("houses", "1"), ("hh300", "1"), ("inc", "0"), ("first", "1" if first else "0")]
    params.extend([("utm_source", LANDING_UTM_SOURCE), ("utm_campaign", LANDING_UTM_CAMPAIGN)])
    return "/?" + "&".join(f"{k}={_url_quote(str(v), safe='')}" for k, v in params)


def build_landing_combos():
    combos = []
    for rk, budgets in LANDING_MATRIX.items():
        for b in budgets:
            combos.append({"region": rk, "budget": b, "first": False})
    for rk, b in LANDING_FIRST_COMBOS:
        combos.append({"region": rk, "budget": b, "first": True})
    return combos


LANDING_CSS = """
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body { font-family: -apple-system, BlinkMacSystemFont, "Pretendard", "Malgun Gothic", sans-serif; background: #0B101E; color: #F8FAFC; font-size: 16px; line-height: 1.5; background-image: linear-gradient(rgba(255,255,255,0.025) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,0.025) 1px, transparent 1px); background-size: 28px 28px; }
  .nav { background: #070B14; border-bottom: 1px solid #1E293B; padding: 14px 16px; display: flex; justify-content: space-between; align-items: center; }
  .nav a { color: #F8FAFC; text-decoration: none; font-weight: 800; font-size: 14px; }
  .nav .gold { color: #FBBF24; }
  .wrap { max-width: 480px; margin: 16px auto; padding: 0 16px 72px; }
  .card { background: rgba(17, 24, 39, 0.9); border-radius: 18px; padding: 20px; margin-bottom: 12px; border: 1px solid rgba(56,189,248,0.28); }
  .card.gold-b { border-color: rgba(251,191,36,0.4); }
  .eyebrow { font-size: 11.5px; font-weight: 800; color: #FBBF24; letter-spacing: 0.4px; margin-bottom: 4px; }
  h1 { font-size: 22px; font-weight: 900; margin-bottom: 5px; color: #FFFFFF; letter-spacing: -0.4px; line-height: 1.3; word-break: keep-all; }
  .sub { font-size: 12.5px; color: #94A3B8; line-height: 1.5; word-break: keep-all; }
  .stats { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 8px; margin-top: 14px; }
  .stat { padding: 11px 10px; border-radius: 13px; background: rgba(255,255,255,0.045); border: 1px solid rgba(255,255,255,0.08); min-width: 0; }
  .stat span { display: block; font-size: 10.5px; font-weight: 700; color: #94A3B8; margin-bottom: 3px; }
  .stat strong { display: block; font-size: 15.5px; font-weight: 900; color: #FBBF24; line-height: 1.28; word-break: keep-all; }
  .stat.cyan strong { color: #38BDF8; }
  .stat.white strong { color: #F8FAFC; }
  .cta-card { background: linear-gradient(135deg, rgba(251,191,36,0.15) 0%, rgba(17,24,39,0.94) 48%, rgba(11,16,30,0.96) 100%); border: 1px solid rgba(251,191,36,0.45); border-radius: 18px; padding: 16px; margin-bottom: 12px; box-shadow: 0 12px 26px rgba(6,10,20,0.28), inset 0 1px 0 rgba(255,244,214,0.12); }
  .cta-eyebrow { font-size: 11px; font-weight: 900; color: #FBBF24; letter-spacing: 0.7px; margin-bottom: 6px; }
  .cta-copy { font-size: 13px; color: #CBD5E1; line-height: 1.55; margin-bottom: 12px; word-break: keep-all; }
  .cta-copy strong { color: #FBE7AC; font-weight: 900; }
  .btn-cta { display: flex; align-items: center; justify-content: center; gap: 8px; width: 100%; min-height: 52px; text-align: center; background: linear-gradient(135deg, #F8E8BC 0%, #E8CA7C 48%, #D0A651 100%); color: #101A2E; font-weight: 900; font-size: 15px; line-height: 1.35; padding: 13px 12px; border-radius: 14px; text-decoration: none; box-shadow: inset 0 1px 0 rgba(255,255,255,0.55), 0 6px 16px rgba(208,166,81,0.28); word-break: keep-all; }
  .btn-cta .arrow { flex: 0 0 auto; font-size: 16px; line-height: 1; }
  .cta-note { margin-top: 8px; text-align: center; font-size: 10.5px; color: #8A96AA; line-height: 1.4; word-break: keep-all; }
  .sec-head { display: flex; align-items: baseline; justify-content: space-between; gap: 8px; margin-bottom: 4px; }
  .sec-head h2, .sec-title { font-size: 17px; font-weight: 900; color: #FFFFFF; }
  .sec-head span { font-size: 11px; font-weight: 800; color: #FBBF24; letter-spacing: 0.4px; }
  .sec-desc { font-size: 11.5px; color: #8A96AA; line-height: 1.5; margin-bottom: 10px; word-break: keep-all; }
  .apt-list { display: flex; flex-direction: column; gap: 8px; }
  .apt { display: block; padding: 12px 12px 11px; border-radius: 13px; background: rgba(255,255,255,0.04); border: 1px solid rgba(255,255,255,0.08); text-decoration: none; }
  .apt:active { background: rgba(255,255,255,0.08); }
  .apt-top { display: flex; justify-content: space-between; align-items: baseline; gap: 8px; }
  .apt-top strong { font-size: 14.5px; font-weight: 800; color: #F8FAFC; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .apt-price { flex: 0 0 auto; font-size: 14px; font-weight: 900; color: #38BDF8; white-space: nowrap; }
  .apt-meta { margin-top: 4px; font-size: 11.5px; color: #94A3B8; line-height: 1.45; word-break: keep-all; }
  .apt-foot { margin-top: 7px; display: flex; flex-wrap: wrap; align-items: center; gap: 6px; }
  .apt-pill { display: inline-block; padding: 3px 8px; border-radius: 999px; background: rgba(251,191,36,0.14); border: 1px solid rgba(251,191,36,0.38); color: #FBBF24; font-size: 11px; font-weight: 800; white-space: nowrap; }
  .apt-diff { display: inline-block; padding: 3px 8px; border-radius: 999px; background: rgba(56,189,248,0.10); border: 1px solid rgba(56,189,248,0.28); color: #7DD3FC; font-size: 11px; font-weight: 800; white-space: nowrap; }
  .apt-more { margin-left: auto; font-size: 11px; font-weight: 800; color: #94A3B8; white-space: nowrap; }
  .apt-rank { display: inline-block; min-width: 20px; margin-right: 4px; font-size: 11px; font-weight: 900; color: #FBBF24; }
  .more-note { margin-top: 10px; font-size: 11px; color: #8A96AA; line-height: 1.5; text-align: center; word-break: keep-all; }
  .empty { padding: 14px 4px 6px; text-align: center; font-size: 13px; color: #CBD5E1; line-height: 1.55; word-break: keep-all; }
  .criteria { list-style: none; display: flex; flex-direction: column; gap: 8px; margin-top: 10px; }
  .criteria li { position: relative; padding-left: 13px; font-size: 12px; color: #CBD5E1; line-height: 1.55; word-break: keep-all; }
  .criteria li::before { content: ""; position: absolute; left: 2px; top: 7px; width: 4px; height: 4px; border-radius: 50%; background: #FBBF24; }
  .criteria strong { color: #FBE7AC; font-weight: 800; }
  .first-box { background: linear-gradient(135deg, rgba(56,189,248,0.10) 0%, rgba(17,24,39,0.94) 60%); border: 1px solid rgba(56,189,248,0.32); }
  .first-box .sec-title { color: #7DD3FC; }
  .first-num { margin: 8px 0 10px; font-size: 13px; color: #CBD5E1; line-height: 1.55; word-break: keep-all; }
  .first-num strong { color: #FFFFFF; font-weight: 900; font-size: 16px; }
  .link-btn { display: flex; align-items: center; justify-content: center; gap: 6px; width: 100%; min-height: 44px; padding: 10px 12px; border-radius: 12px; border: 1px solid rgba(56,189,248,0.42); background: rgba(56,189,248,0.10); color: #7DD3FC; font-size: 13px; font-weight: 800; text-decoration: none; word-break: keep-all; }
  .link-btn.gold { border-color: rgba(251,191,36,0.42); background: rgba(251,191,36,0.10); color: #FBE7AC; }
  .chip-label { display: block; margin: 10px 0 6px; font-size: 11px; font-weight: 800; color: #94A3B8; }
  .chips { display: flex; flex-wrap: wrap; gap: 6px; }
  .chip { display: inline-block; padding: 7px 11px; border-radius: 999px; background: rgba(255,255,255,0.05); border: 1px solid rgba(255,255,255,0.14); color: #E2E8F0; font-size: 12px; font-weight: 700; text-decoration: none; white-space: nowrap; }
  .chip.on { background: linear-gradient(135deg, #F8E8BC 0%, #E8CA7C 48%, #D0A651 100%); color: #101A2E; border-color: rgba(255,240,205,0.85); }
  .foot { margin-top: 18px; text-align: center; font-size: 11px; color: #64748B; line-height: 1.6; word-break: keep-all; }
  .foot a { color: #94A3B8; }
  @media (max-width: 380px) { .btn-cta { font-size: 14px; padding: 12px 10px; } .cta-card { padding: 14px; } .stat strong { font-size: 14px; } }
"""


def _landing_budget_diff_text(budget_man, burden_man):
    diff = int(round(float(budget_man) - float(burden_man)))
    if diff <= 0:
        return "예산 꽉 맞음"
    return "예산 여유 " + fmt_eok(diff)


def _landing_top_item_html(idx, m, budget_man, first):
    area = float(m.get("area") or 0)
    py = to_supply_pyeong(area)
    py_txt = f" (약 {py}평형)" if py > 0 else ""
    ym = str(m.get("ym") or "")
    ym_txt = f" · {ym[:4]}년 준공" if re.match(r"^\d{4}", ym) else ""
    area_txt = f"전용 {area:g}㎡{py_txt}" if area > 0 else "전용면적 정보 없음"
    burden = m["bf"] if first else m["bg"]
    return (
        f'<a class="apt" href="/apt/{_url_quote(str(m["cid"]), safe="")}.html">'
        f'<div class="apt-top"><strong><span class="apt-rank">{idx}</span>{_esc_html(m["nm"])}</strong>'
        f'<span class="apt-price">{fmt_eok(m["sale"])}</span></div>'
        f'<div class="apt-meta">{_esc_html(m["sgg"])} {_esc_html(m["emd"])} · {m["hh"]:,}세대 · {_esc_html(area_txt + ym_txt)}</div>'
        f'<div class="apt-foot"><span class="apt-pill">필요 현금 {fmt_eok(burden)}</span>'
        f'<span class="apt-diff">{_esc_html(_landing_budget_diff_text(budget_man, burden))}</span>'
        f'<span class="apt-more">상세 분석 →</span></div>'
        f'</a>'
    )


def render_landing_html(p, other_budgets, other_regions, counterpart):
    """예산×지역 랜딩 페이지 1장 HTML. p: build_landing_pages가 만든 페이지 레코드."""
    rk = p["region"]
    budget = p["budget"]
    first = p["first"]
    reg_label = LANDING_REGIONS[rk]["label"]
    budget_label = LANDING_BUDGET_LABEL[budget]
    count = p["count"]
    count_all = p["count_all"]
    count_other = p["count_other"]
    slug = p["slug"]
    canonical = landing_page_url(slug)
    cta_url = build_landing_cta_url(rk, budget, first)
    heading = (f"생애최초 {reg_label} {budget_label} 이하 실거주 가능 아파트" if first
               else f"{reg_label} {budget_label} 이하 실거주 가능 아파트")
    title = (f"생애최초 {reg_label} {budget_label} 이하 실거주 아파트 {count:,}곳 | 내집컷" if first
             else f"{reg_label} {budget_label} 이하 실거주 아파트 {count:,}곳 | 내집컷")
    desc = (f"현금 {budget_label}으로 {reg_label}에서 실거주 가능한 300세대 이상 아파트 {count:,}곳. "
            f"{'생애최초 LTV 우대 적용, ' if first else ''}대출·취득세·중개보수 포함 실부담 기준 대표 단지와 "
            f"내 조건 등급 성적표를 10초 만에 확인하세요.")
    og_title = title
    og_desc = desc
    og_image = SITE_BASE_URL + LIST_OG_IMAGE_PATH
    og_alt = f"내집컷 · {reg_label} {budget_label} 실거주 가능 단지 {count:,}곳"

    # 대표 단지 리스트
    if p["top"]:
        items_html = "\n".join(
            _landing_top_item_html(i + 1, m, budget, first) for i, m in enumerate(p["top"])
        )
        top_sale = max(m["sale"] for m in p["top"])
        list_card = (
            f'  <div class="card">\n'
            f'    <div class="sec-head"><h2>{_esc_html(reg_label)} {_esc_html(budget_label)} 대표 단지</h2><span>TOP {len(p["top"])}</span></div>\n'
            f'    <div class="sec-desc">실거주 필요 현금(매매가 − LTV 대출 + 취득세·중개보수)이 예산 안에 들어오는 300세대 이상 단지를 '
            f'매매가 높은 순으로 보여드려요.</div>\n'
            f'    <div class="apt-list">\n{items_html}\n    </div>\n'
            f'    <div class="more-note">조건에 맞는 단지 {count:,}곳 중 매매가 높은 대표 {len(p["top"])}곳이에요.</div>\n'
            f'  </div>'
        )
    else:
        top_sale = 0
        list_card = (
            f'  <div class="card">\n'
            f'    <div class="sec-head"><h2>{_esc_html(reg_label)} {_esc_html(budget_label)} 대표 단지</h2></div>\n'
            f'    <div class="empty">이 예산·조건에 맞는 300세대 이상 단지가 아직 없어요.<br>예산을 넓히거나 다른 지역을 확인해 보세요.</div>\n'
            f'  </div>'
        )

    max_sale_txt = fmt_eok(top_sale) if top_sale > 0 else "데이터 없음"
    sgg_line = ""
    if p["sgg_top"]:
        sgg_line = " · ".join(f"{_esc_html(g)} {n:,}곳" for g, n in p["sgg_top"])
        sgg_card = (f'    <div class="sec-desc" style="margin:8px 0 0;">매칭 단지가 많은 지역: {sgg_line}</div>\n')
    else:
        sgg_card = ""

    # 생애최초 / 일반 기준 안내 박스
    if first:
        reg_slug = landing_slug(rk, budget, False)
        cp_link = f"/list/{_url_quote(reg_slug, safe='')}" if (counterpart and counterpart["slug"] == reg_slug) else build_landing_cta_url(rk, budget, False)
        first_box = (
            f'  <div class="card first-box">\n'
            f'    <h2 class="sec-title">생애최초 무주택 기준</h2>\n'
            f'    <div class="first-num">생애최초 LTV 우대(지방 비규제 80%·최대 6억, 수도권·규제지역 70%·시가별 6/4/2억, 유리할 때 자동 적용)로 '
            f'<strong>{count:,}곳</strong>이 예산 안에 들어와요. 일반 무주택·처분조건부 1주택 기준으로는 <strong>{count_other:,}곳</strong>이에요.</div>\n'
            f'    <a class="link-btn gold" href="{_esc_html(cp_link)}">일반 무주택·처분조건부 1주택 기준으로 보기 →</a>\n'
            f'  </div>'
        )
    else:
        if counterpart:
            flink = f"/list/{_url_quote(counterpart['slug'], safe='')}"
            flabel = "생애최초 기준 페이지로 보기 →"
        else:
            flink = build_landing_cta_url(rk, budget, True)
            flabel = "생애최초 조건으로 내 등급 확인하기 →"
        first_box = (
            f'  <div class="card first-box">\n'
            f'    <h2 class="sec-title">생애최초 무주택이라면?</h2>\n'
            f'    <div class="first-num">생애최초 LTV 우대(지방 비규제 80%·최대 6억 · 수도권·규제지역 70%·시가별 6/4/2억, 6개월 내 전입 의무)를 적용하면 '
            f'같은 예산 {_esc_html(budget_label)}으로 <strong>{count_other:,}곳</strong>까지 가능해요.</div>\n'
            f'    <a class="link-btn" href="{_esc_html(flink)}">{flabel}</a>\n'
            f'  </div>'
        )

    # 다른 예산·지역 교차 링크
    chip_rows = ""
    if other_budgets:
        chips = "".join(
            f'<a class="chip" href="/list/{_url_quote(ob["slug"], safe="")}">{_esc_html(ob["label"])}</a>'
            for ob in other_budgets
        )
        chip_rows += f'    <span class="chip-label">{_esc_html(reg_label)} 다른 예산</span>\n    <div class="chips">{chips}</div>\n'
    if other_regions:
        chips = "".join(
            f'<a class="chip" href="/list/{_url_quote(or_["slug"], safe="")}">{_esc_html(or_["label"])}</a>'
            for or_ in other_regions
        )
        chip_rows += f'    <span class="chip-label">{_esc_html(budget_label)} 다른 지역</span>\n    <div class="chips">{chips}</div>\n'
    cross_card = ""
    if chip_rows:
        cross_card = f'  <div class="card">\n    <h2 class="sec-title">다른 예산·지역으로 찾기</h2>\n{chip_rows}  </div>'

    criteria_html = (
        '    <li><strong>예산 ' + _esc_html(budget_label) + '</strong> = 매매가에서 LTV 대출을 뺀 자기자본에 취득세·지방교육세·농어촌특별세와 '
        '중개보수(부가세 포함)를 더한 <strong>실거주 필요 현금</strong>이 들어오는 범위예요.</li>\n'
        '    <li><strong>LTV(일반)</strong>: 무주택·처분조건부 1주택 비규제 70% · 규제지역(토허제) 40%(시가별 상한 15억↓ 6억 · 15~25억 4억 · 25억↑ 2억). '
        '2주택 비규제 60% · 규제지역 2주택 이상 0%(대출 제한).</li>\n'
        '    <li><strong>생애최초(무주택)</strong>: 지방 비규제 80%(최대 6억) · 수도권·규제지역 70%(시가별 6/4/2억 · 6개월 내 전입 의무). '
        '생애최초 우대가 유리할 때 자동 적용돼요(불리한 구간은 일반 기준).</li>\n'
        '    <li><strong>연소득 제한 없음</strong>(DSR 미적용) 기준이에요. 연소득을 입력하면 대출한도에 DSR 상한(연소득×6)이 반영돼요.</li>\n'
        '    <li><strong>300세대 이상</strong> 환금성 기준이에요. 300세대 미만까지 포함하면 <strong>' + f"{count_all:,}곳</strong>이에요.</li>\n"
        '    <li>시세는 KB 매매 일반가(또는 실거래 추정) · ' + _esc_html(NOW_STR) + ' 기준이며 실제 매물 호가와 다를 수 있어요.</li>'
    )

    return f"""<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
{_pwa_head_tags()}<title>{_esc_html(title)}</title>
<meta name="description" content="{_esc_html(desc)}">
<meta name="robots" content="index,follow,max-image-preview:large">
<link rel="canonical" href="{_esc_html(canonical)}">
<meta property="og:type" content="website">
<meta property="og:site_name" content="{_esc_html(SITE_NAME)}">
<meta property="og:locale" content="ko_KR">
<meta property="og:title" content="{_esc_html(og_title)}">
<meta property="og:description" content="{_esc_html(og_desc)}">
<meta property="og:url" content="{_esc_html(canonical)}">
<meta property="og:image" content="{_esc_html(og_image)}">
<meta property="og:image:width" content="{OG_IMAGE_W}">
<meta property="og:image:height" content="{OG_IMAGE_H}">
<meta property="og:image:alt" content="{_esc_html(og_alt)}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{_esc_html(og_title)}">
<meta name="twitter:description" content="{_esc_html(og_desc)}">
<meta name="twitter:image" content="{_esc_html(og_image)}">
<style>{LANDING_CSS}</style>
</head>
<body>
<div class="nav">
  <a href="/">← 내집컷</a>
  <a href="{TELEGRAM_URL}" target="_blank" class="gold">08:30 알람 ›</a>
</div>
<div class="wrap">
  <div class="card gold-b">
    <div class="eyebrow">BUDGET × REGION · {'생애최초 ' if first else ''}실거주 가능 단지</div>
    <h1>{_esc_html(heading)}</h1>
    <div class="sub">무주택·처분조건부 1주택 · 300세대 이상 · 연소득 제한 없음 기준 · {NOW_STR} KB시세/실거래</div>
    <div class="stats">
      <div class="stat"><span>매칭 단지</span><strong>{count:,}곳</strong></div>
      <div class="stat cyan"><span>대표 최고 매매가</span><strong>{max_sale_txt}</strong></div>
      <div class="stat white"><span>{'생애최초 ' if first else ''}보유 현금 예산</span><strong>{budget_label}</strong></div>
    </div>
{sgg_card}  </div>
  <div class="cta-card">
    <div class="cta-eyebrow">TIER CHECK · 10초</div>
    <div class="cta-copy">같은 예산이라도 내 연소득·주택 수·생애최초 여부에 따라 <strong>대출한도와 등급</strong>이 달라져요.</div>
    <a class="btn-cta" id="listTierCta" href="{_esc_html(cta_url)}"><span>{LANDING_CTA_TEXT}</span><span class="arrow" aria-hidden="true">→</span></a>
    <div class="cta-note">지역·예산 자동 입력 · 현금·연봉은 기기에만 저장</div>
  </div>
{list_card}
  <div class="card">
    <h2 class="sec-title">예산·소득·LTV 기준 안내</h2>
    <ul class="criteria">
{criteria_html}
    </ul>
  </div>
{first_box}
{cross_card}
  <div class="foot">내집컷 · 직노20퍼센트 리서치 · 매일 08:30 업데이트<br><a href="/">메인 계산기로 가기</a></div>
</div>
<script>if ("serviceWorker" in navigator) {{ navigator.serviceWorker.register("/sw.js").catch(function () {{}}); }}</script>
</body>
</html>"""


def build_landing_pages(rows_data, seo_ids, out_dir="dist"):
    """예산×지역 랜딩 페이지(/list/{slug}.html)를 생성하고 페이지 레코드 목록을 돌려준다."""
    list_dir = os.path.join(out_dir, "list")
    os.makedirs(list_dir, exist_ok=True)
    seo_ids = {str(c) for c in (seo_ids or [])}

    # 1) 단지별 실거주 필요 현금(일반·생애최초)을 메인 앱과 같은 공식으로 한 번만 계산
    metrics = []
    for r in rows_data:
        cid = str(r[0])
        try:
            sale = float(r[6] or 0)
        except (TypeError, ValueError):
            sale = 0.0
        if sale <= 0:
            continue
        grp = str(r[1] or "")
        sgg = str(r[2] or "")
        emd = str(r[3] or "")
        nm = str(r[4] or "")
        try:
            hh = int(r[5] or 0)
        except (TypeError, ValueError):
            hh = 0
        try:
            area = float(r[25] or 0)
        except (TypeError, ValueError):
            area = 0.0
        is_toheo = int(r[26] or 0) == 1
        ym = str(r[27] or "")
        area_arg = area if area > 0 else 84
        bg = calc_real_burden_man(sale, area_arg, is_toheo, grp, houses=1, first_home=0, income_man=0, mode="LIVE")
        bf = calc_real_burden_man(sale, area_arg, is_toheo, grp, houses=1, first_home=1, income_man=0, mode="LIVE")
        metrics.append({"cid": cid, "grp": grp, "sgg": sgg, "emd": emd, "nm": nm, "hh": hh,
                        "sale": sale, "area": area, "ym": ym, "toheo": is_toheo, "bg": bg, "bf": bf})

    reg_metrics = {}
    for rk in LANDING_REGIONS:
        if rk == "all":
            reg_metrics[rk] = metrics
        else:
            reg_metrics[rk] = [m for m in metrics if landing_region_match(m["grp"], m["sgg"], rk)]

    combos = build_landing_combos()
    pages = {}
    for c in combos:
        rk, budget, first = c["region"], c["budget"], c["first"]
        pool = reg_metrics[rk]
        key = "bf" if first else "bg"
        other_key = "bg" if first else "bf"
        matched = [m for m in pool if m["hh"] >= 300 and m[key] > 0 and m[key] <= budget]
        count_all = sum(1 for m in pool if m[key] > 0 and m[key] <= budget)
        count_other = sum(1 for m in pool if m["hh"] >= 300 and m[other_key] > 0 and m[other_key] <= budget)
        top = [m for m in matched if m["cid"] in seo_ids][:20]
        sgg_count = {}
        for m in matched:
            sgg_count[m["sgg"]] = sgg_count.get(m["sgg"], 0) + 1
        sgg_top = sorted(sgg_count.items(), key=lambda kv: (-kv[1], kv[0]))[:3]
        slug = landing_slug(rk, budget, first)
        reg_label = LANDING_REGIONS[rk]["label"]
        budget_label = LANDING_BUDGET_LABEL[budget]
        pages[slug] = {
            "slug": slug, "region": rk, "budget": budget, "first": first,
            "count": len(matched), "count_all": count_all, "count_other": count_other,
            "top": top, "sgg_top": sgg_top,
            "label": f"{reg_label} {budget_label}",
            "short_label": (f"생애최초 {reg_label} {budget_label}" if first else f"{reg_label} {budget_label}"),
        }

    # 2) 교차 링크 계산 후 HTML 생성
    all_pages = list(pages.values())
    for p in all_pages:
        rk, budget, first = p["region"], p["budget"], p["first"]
        other_budgets = []
        if not first:
            for bb in sorted(LANDING_MATRIX[rk]):
                s = landing_slug(rk, bb, False)
                if bb != budget and s in pages:
                    other_budgets.append({"slug": s, "label": LANDING_BUDGET_LABEL[bb]})
        other_regions = []
        for op in all_pages:
            if op["slug"] == p["slug"] or op["first"] != first:
                continue
            if op["budget"] == budget and op["region"] != rk:
                other_regions.append({"slug": op["slug"], "label": LANDING_REGIONS[op["region"]]["label"]})
            elif first and op["region"] != rk and op["budget"] != budget:
                other_regions.append({"slug": op["slug"], "label": op["short_label"]})
        counterpart = None
        cp_slug = landing_slug(rk, budget, not first)
        if cp_slug in pages:
            counterpart = pages[cp_slug]
        html = render_landing_html(p, other_budgets, other_regions, counterpart)
        with open(os.path.join(list_dir, p["slug"] + ".html"), "w", encoding="utf-8") as f:
            f.write(html)
        p["url"] = landing_page_url(p["slug"])
    return all_pages


def landing_footer_links(pages):
    """메인 index.html 하단 푸터에 노출할 대표 랜딩 링크 [(href, label), ...]."""
    by_slug = {p["slug"]: p for p in pages}
    out = []
    for slug in LANDING_FOOTER_SLUGS:
        p = by_slug.get(slug)
        if p:
            out.append((f"/list/{_url_quote(slug, safe='')}", p["short_label"]))
    return out


# 첫 화면(V2A) 아래 스크롤 푸터에 노출할 /list/{지역}-{예산} 내부 링크 20개 —
# 검색 로봇이 지역·예산 랜딩으로 바로 타고 들어오게 한다(서울·경기·인천·부산·대구·전국 + 생애최초).
V2A_SEO_FOOTER_SLUGS = [
    "seoul-1eok", "seoul-2eok", "seoul-3eok", "seoul-5eok", "seoul-7eok",
    "gyeonggi-2eok", "gyeonggi-3eok", "gyeonggi-5eok", "gyeonggi-7eok",
    "incheon-2eok", "incheon-3eok",
    "busan-2eok", "busan-3eok", "busan-5eok",
    "daegu-2eok", "daegu-3eok",
    "all-3eok", "all-5eok",
    "seoul-3eok-first", "gyeonggi-3eok-first",
]


def v2a_seo_footer_links(pages):
    """메인 첫 화면 푸터의 /list/{slug} 내부 링크 [(href, label), ...] — 실제 생성된 랜딩 페이지만."""
    by_slug = {p["slug"]: p for p in pages}
    out = []
    for slug in V2A_SEO_FOOTER_SLUGS:
        p = by_slug.get(slug)
        if p:
            out.append((f"/list/{_url_quote(slug, safe='')}", p["short_label"]))
    return out


# ── 단지 상세 '같은 예산 주변 TOP 3' ──
def build_nearby_index(seo_items):
    """상세 페이지 주변 TOP 3 계산용 인덱스: 시/도(group)·시군구(sgg)별 매매가 정렬 목록."""
    by_group = {}
    by_sgg = {}
    by_all = []
    for it in seo_items:
        try:
            sale = float((it.get("rep") or {}).get("sale_avg") or 0)
        except (TypeError, ValueError):
            sale = 0.0
        if sale <= 0:
            continue
        cid = str(it["cid"])
        grp = str(it.get("group") or "")
        sgg = str(it.get("sgg") or "")
        by_group.setdefault(grp, []).append((sale, cid, it))
        by_sgg.setdefault((grp, sgg), []).append((sale, cid, it))
        by_all.append((sale, cid, it))

    def _pack(entries):
        entries.sort(key=lambda e: (e[0], e[1]))
        return ([e[0] for e in entries], entries)

    return {
        "by_group": {k: _pack(v) for k, v in by_group.items()},
        "by_sgg": {k: _pack(v) for k, v in by_sgg.items()},
        "by_all": _pack(by_all),
    }


def find_nearby_top3(item, index, tol=0.20, limit=3):
    """같은 시/도(같은 구/군 우선)에서 매매가가 비슷한(±20% 우선) 단지 TOP 3. 자신 제외."""
    cid = str(item.get("cid"))
    try:
        sale = float((item.get("rep") or {}).get("sale_avg") or 0)
    except (TypeError, ValueError):
        sale = 0.0
    if sale <= 0 or not index:
        return []
    grp = str(item.get("group") or "")
    sgg = str(item.get("sgg") or "")
    chosen = []
    chosen_ids = {cid}

    def _pick(packed, tol_ratio, cap=limit):
        if not packed or len(chosen) >= cap:
            return
        sales, entries = packed
        lo = bisect.bisect_left(sales, sale * (1.0 - tol_ratio))
        hi = bisect.bisect_right(sales, sale * (1.0 + tol_ratio))
        cand = []
        for k in range(lo, hi):
            sc, kcid, kit = entries[k]
            if kcid in chosen_ids:
                continue
            cand.append((abs(sc - sale) / sale, sc, kcid, kit))
        cand.sort(key=lambda x: (x[0], x[2]))
        for ratio, sc, kcid, kit in cand:
            if len(chosen) >= cap:
                break
            chosen_ids.add(kcid)
            chosen.append({"item": kit, "sale": sc, "diff_ratio": (sc - sale) / sale,
                           "same_sgg": str(kit.get("sgg") or "") == sgg})

    sgg_key = (grp, sgg)
    grp_packed = index["by_group"].get(grp)
    # 1) 같은 구/군에서 ±20% → 2) 같은 시/도에서 ±20% → 3) 같은 시/도 ±35% → 4) 같은 시/도 최근접 → 5) 전국 최근접
    _pick(index["by_sgg"].get(sgg_key), tol)
    _pick(grp_packed, tol)
    _pick(grp_packed, 0.35)
    if len(chosen) < limit and grp_packed:
        sales, entries = grp_packed
        pos = bisect.bisect_left(sales, sale)
        left, right = pos - 1, pos
        while len(chosen) < limit and (left >= 0 or right < len(entries)):
            cands = []
            if left >= 0:
                cands.append(entries[left]); left -= 1
            if right < len(entries):
                cands.append(entries[right]); right += 1
            cands.sort(key=lambda e: (abs(e[0] - sale), e[1]))
            for sc, kcid, kit in cands:
                if len(chosen) >= limit:
                    break
                if kcid in chosen_ids:
                    continue
                chosen_ids.add(kcid)
                chosen.append({"item": kit, "sale": sc, "diff_ratio": (sc - sale) / sale,
                               "same_sgg": str(kit.get("sgg") or "") == sgg})
    if len(chosen) < limit:
        _pick(index["by_all"], 0.20)
    if len(chosen) < limit and index.get("by_all"):
        sales, entries = index["by_all"]
        pos = bisect.bisect_left(sales, sale)
        left, right = pos - 1, pos
        while len(chosen) < limit and (left >= 0 or right < len(entries)):
            cands = []
            if left >= 0:
                cands.append(entries[left]); left -= 1
            if right < len(entries):
                cands.append(entries[right]); right += 1
            cands.sort(key=lambda e: (abs(e[0] - sale), e[1]))
            for sc, kcid, kit in cands:
                if len(chosen) >= limit:
                    break
                if kcid in chosen_ids:
                    continue
                chosen_ids.add(kcid)
                chosen.append({"item": kit, "sale": sc, "diff_ratio": (sc - sale) / sale,
                               "same_sgg": str(kit.get("sgg") or "") == sgg})
    return chosen[:limit]


DETAIL_NEARBY_CSS = """
  .nearby-card { border-color: rgba(56,189,248,0.26); }
  .nb-eyebrow { font-size: 10.5px; font-weight: 900; color: #FBBF24; letter-spacing: 0.6px; margin-bottom: 3px; }
  .nb-head h2 { font-size: 17px; font-weight: 900; color: #FFFFFF; }
  .nb-sub { margin-top: 5px; font-size: 11.5px; color: #8A96AA; line-height: 1.5; word-break: keep-all; }
  .nb-list { margin-top: 10px; display: flex; flex-direction: column; gap: 8px; }
  .nb-item { display: block; padding: 11px 12px; border-radius: 12px; background: rgba(255,255,255,0.04); border: 1px solid rgba(255,255,255,0.08); text-decoration: none; }
  .nb-item:active { background: rgba(255,255,255,0.08); }
  .nb-top { display: flex; justify-content: space-between; align-items: baseline; gap: 8px; }
  .nb-top strong { font-size: 14px; font-weight: 800; color: #F8FAFC; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .nb-diff { flex: 0 0 auto; font-size: 11px; font-weight: 800; color: #38BDF8; white-space: nowrap; }
  .nb-meta { margin-top: 4px; font-size: 11.5px; color: #94A3B8; line-height: 1.45; word-break: keep-all; }
  .nb-tag { display: inline-block; padding: 1px 6px; border-radius: 999px; background: rgba(251,191,36,0.14); border: 1px solid rgba(251,191,36,0.35); color: #FBBF24; font-size: 10px; font-weight: 800; }
"""


def render_nearby_section(item, nearby):
    """상세 페이지 '같은 예산 주변 TOP 3' 카드 HTML. nearby 없으면 빈 문자열."""
    if not nearby:
        return ""
    try:
        self_sale = float((item.get("rep") or {}).get("sale_avg") or 0)
    except (TypeError, ValueError):
        self_sale = 0.0
    target_sgg = str(item.get("sgg") or "")
    rows = []
    for nb in nearby:
        it = nb.get("item") or {}
        sc = float(nb.get("sale") or 0)
        ratio = float(nb.get("diff_ratio") or 0) * 100.0
        if abs(ratio) < 0.05:
            diff_txt = "매매가 비슷"
        elif ratio > 0:
            diff_txt = f"+{ratio:.1f}% · {fmt_eok(sc - self_sale)} 높음"
        else:
            diff_txt = f"{ratio:.1f}% · {fmt_eok(self_sale - sc)} 낮음"
        try:
            area = float((it.get("rep") or {}).get("area") or 0)
        except (TypeError, ValueError):
            area = 0.0
        py = to_supply_pyeong(area)
        area_txt = f"전용 {area:g}㎡" + (f" (약 {py}평형)" if py > 0 else "") if area > 0 else "전용면적 정보 없음"
        same = bool(nb.get("same_sgg")) or (str(it.get("sgg") or "") == target_sgg)
        reg_badge = '<span class="nb-tag">같은 구</span>' if same else '<span class="nb-tag">같은 시·도</span>'
        rows.append(
            f'    <a class="nb-item" href="/apt/{_url_quote(str(it.get("cid", "")), safe="")}.html">\n'
            f'      <div class="nb-top"><strong>{_esc_html(it.get("nm", ""))}</strong><span class="nb-diff">{_esc_html(diff_txt)}</span></div>\n'
            f'      <div class="nb-meta">{_esc_html(it.get("sgg", ""))} {_esc_html(it.get("emd", ""))} · {reg_badge} · '
            f'{_esc_html(area_txt)} · 매매 {fmt_eok(sc)}</div>\n'
            f'    </a>'
        )
    return (
        '  <div class="card nearby-card" id="nearbyTop3">\n'
        '    <div class="nb-head"><div class="nb-eyebrow">NEARBY · SAME BUDGET</div><h2>같은 예산 주변 TOP 3</h2></div>\n'
        '    <div class="nb-sub">이 단지와 같은 시·도(가능하면 같은 구·군)에서 매매가가 비슷한(±20% 우선) 단지예요. '
        '같은 예산으로 함께 비교해 보세요.</div>\n'
        '    <div class="nb-list">\n' + "\n".join(rows) + "\n    </div>\n"
        '  </div>\n'
    )


def detail_region_code(item):
    """상세 페이지 CTA의 메인 필터 지역 코드(reg) — item.group 우선, 없으면 지역 분류로 보완."""
    grp = str((item or {}).get("group") or "").strip().upper()
    if grp not in _DETAIL_REG_CODES:
        try:
            grp = classify_region(item or {}, "NAT")
        except Exception:
            grp = "ALL"
    if grp not in _DETAIL_REG_CODES:
        grp = "ALL"
    return grp


def build_detail_tier_cta_url(item, live_total_man):
    """상세 페이지 '등급 체크' CTA 링크 — 지역(reg)·필요 실부담(cash)을 미리 채운 메인 화면 + UTM."""
    reg = detail_region_code(item)
    try:
        cash = int(round(float(live_total_man or 0)))
    except (TypeError, ValueError):
        cash = 0
    try:
        hh = int((item or {}).get("hh") or 0)
    except (TypeError, ValueError):
        hh = 0
    params = [("mode", "LIVE"), ("reg", reg)]
    if cash > 0:
        params.append(("cash", str(cash)))
    params.extend([
        ("goal", "MAX"),
        ("hh300", "1" if hh >= 300 else "0"),
        ("utm_source", DETAIL_CTA_UTM_SOURCE),
        ("utm_campaign", DETAIL_CTA_UTM_CAMPAIGN),
    ])
    return "/?" + "&".join(f"{k}={_url_quote(str(v), safe='')}" for k, v in params)


# ── 임장 준비팩 (Stage 1 MVP) — 상세 페이지 전용 ──
# 로그인·외부 API·서버 업로드 없이, 기존 단지 데이터로 채운 준비 시트 + 현장 체크(localStorage)를 제공한다.
IMJANG_LS_KEY = "naejipcut_imjang_v1"
IMJANG_ITEMS = [
    "채광·방향",
    "뷰·동간 거리",
    "소음",
    "수압·배수",
    "곰팡이·결로",
    "누수 흔적",
    "창호·바닥",
    "엘리베이터·복도",
    "저녁 주차",
    "실제 도보 동선",
]
IMJANG_REQUIRED_ITEMS = ["곰팡이·결로", "누수 흔적", "저녁 주차"]  # 비용·보수 부담이 큰 항목 — 05·06·09에 `필수` 배지
IMJANG_PHOTO_SPOTS = ["거실 뷰", "베란다 모서리", "화장실 천장", "복도", "저녁 주차장"]
IMJANG_REALTOR_QUESTIONS = [
    "현재 호가와 협의 가능 폭은 어느 정도인가요?",
    "전세 시세와 전세가율은 어떻게 되나요?",
    "입주 시기와 임대차 현황(보증금·만기)은 어떤가요?",
    "관리비·장기수선충당금·최근 수리 내역은요?",
    "누수·결로·소음 이력이 있는 세대인가요?",
    "1세대당 주차 대수와 저녁 주차 상황은요?",
    "취득세·중개보수 포함 실제 필요 자금은 얼마인가요?",
]
IMJANG_RATING_OPTIONS = [("good", "좋음"), ("mid", "보통"), ("bad", "나쁨")]
IMJANG_CONFIG = {
    "lsKey": IMJANG_LS_KEY,
    "items": IMJANG_ITEMS,
    "requiredItems": IMJANG_REQUIRED_ITEMS,
    "ratings": [[k, lbl] for k, lbl in IMJANG_RATING_OPTIONS],
    "photoSpots": IMJANG_PHOTO_SPOTS,
    "questions": IMJANG_REALTOR_QUESTIONS,
    "localNote": "이 기기 브라우저에만 저장돼요",
    "photoNote": "사진은 이 기기에만 저장 · 서버 업로드 없음",
    "signalNote": "채광·소음·주차는 방문 시간대에 따라 달라져요. 누수·결로 흔적, 관리비·장기수선충당금, 입주 시기·잔금 조건은 가격 협의의 근거가 될 수 있어요. 내집컷은 현장에서 확인할 포인트만 정리해요.",
}
IMJANG_CSS = r'''/* 내집컷 임장 준비팩 · 단지 상세 페이지 — 앱의 딥 네이비 + 골드 넘버(01·02…) + 에메랄드/골드/슬레이트 시스템 */
.imjang-cta-bar { position: fixed; left: 0; right: 0; bottom: 0; z-index: 60; padding: 26px 16px calc(12px + env(safe-area-inset-bottom, 0px)); background: linear-gradient(180deg, rgba(7,11,20,0) 0%, rgba(7,11,20,0.9) 48%, #070B14 100%); pointer-events: none; }
.imjang-cta-bar-in { max-width: 480px; margin: 0 auto; pointer-events: auto; }
.imjang-cta { display: flex; align-items: center; gap: 12px; width: 100%; min-height: 58px; padding: 10px 14px; border-radius: 17px; border: 1px solid rgba(251,191,36,0.55); background: linear-gradient(135deg, rgba(251,191,36,0.2) 0%, rgba(17,24,39,0.96) 48%, rgba(11,16,30,0.98) 100%); color: #F8FAFC; text-align: left; cursor: pointer; font-family: inherit; letter-spacing: -0.2px; box-shadow: 0 12px 30px rgba(0,0,0,0.5), inset 0 1px 0 rgba(255,244,214,0.14); -webkit-tap-highlight-color: transparent; }
.imjang-cta:active { transform: translateY(1px); }
.ij-cta-kicker { flex: 0 0 auto; display: inline-flex; align-items: center; justify-content: center; width: 42px; height: 42px; border-radius: 12px; background: linear-gradient(135deg, #F8E8BC 0%, #E8CA7C 48%, #D0A651 100%); color: #101A2E; font-size: 12px; font-weight: 900; letter-spacing: -0.2px; box-shadow: inset 0 1px 0 rgba(255,255,255,0.5); }
.ij-cta-copy { flex: 1 1 auto; min-width: 0; display: flex; flex-direction: column; gap: 2px; }
.ij-cta-copy strong { display: block; font-size: 16px; font-weight: 900; letter-spacing: -0.35px; line-height: 1.25; color: #FBE7AC; word-break: keep-all; }
.ij-cta-copy small { display: block; font-size: 11px; font-weight: 700; color: #94A3B8; letter-spacing: -0.1px; line-height: 1.3; word-break: keep-all; }
.ij-cta-arrow { flex: 0 0 auto; font-size: 18px; font-weight: 900; color: #FBBF24; }
html.ij-lock, html.ij-lock body { overflow: hidden !important; }
.ij-backdrop { position: fixed; inset: 0; z-index: 80; display: none; align-items: flex-end; justify-content: center; background: rgba(4,7,15,0.72); -webkit-backdrop-filter: blur(3px); backdrop-filter: blur(3px); }
.ij-backdrop.is-open { display: flex; }
.ij-backdrop[hidden] { display: none !important; }
.ij-sheet { width: 100%; max-width: 480px; max-height: 90vh; display: flex; flex-direction: column; background-color: #0B101E; background-image: radial-gradient(circle at 85% 0%, rgba(168,85,247,0.16), transparent 45%); color: #F8FAFC; border-radius: 22px 22px 0 0; border-top: 1.5px solid rgba(251,191,36,0.45); box-shadow: 0 -18px 48px rgba(0,0,0,0.55); font-family: -apple-system, BlinkMacSystemFont, "Pretendard", "Apple SD Gothic Neo", "Malgun Gothic", sans-serif; animation: ijUp 0.22s ease-out; }
.ij-sheet:focus { outline: none; }
@keyframes ijUp { from { transform: translateY(28px); opacity: 0.4; } to { transform: translateY(0); opacity: 1; } }
@media (prefers-reduced-motion: reduce) { .ij-sheet { animation: none; } }
.ij-grab { width: 38px; height: 4px; border-radius: 999px; background: #334155; margin: 9px auto 10px; flex: 0 0 auto; }
.ij-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 10px; padding: 0 18px 12px; flex: 0 0 auto; }
.ij-eyebrow { font-size: 11px; font-weight: 900; letter-spacing: 0.7px; color: #FBBF24; margin-bottom: 3px; }
.ij-title { font-size: 21px; font-weight: 900; letter-spacing: -0.4px; color: #FFFFFF; line-height: 1.25; }
.ij-sub { margin-top: 4px; font-size: 12px; color: #94A3B8; font-weight: 600; line-height: 1.4; word-break: keep-all; }
.ij-close { flex: 0 0 auto; width: 34px; height: 34px; border-radius: 50%; border: 1px solid rgba(255,255,255,0.14); background: rgba(255,255,255,0.06); color: #E2E8F0; font-size: 15px; font-weight: 800; line-height: 1; cursor: pointer; font-family: inherit; }
.ij-tabs { flex: 0 0 auto; display: flex; gap: 6px; margin: 0 16px 10px; padding: 4px; border-radius: 14px; background: rgba(17,24,39,0.85); border: 1px solid rgba(56,189,248,0.25); }
.ij-tab { flex: 1 1 0; min-height: 42px; border: 1px solid transparent; border-radius: 11px; background: transparent; color: #94A3B8; font-family: inherit; font-size: 13.5px; font-weight: 800; cursor: pointer; letter-spacing: -0.2px; -webkit-tap-highlight-color: transparent; }
.ij-tab.is-active { background: linear-gradient(135deg, #F8E8BC 0%, #E8CA7C 48%, #D0A651 100%); color: #101A2E; box-shadow: inset 0 1px 0 rgba(255,255,255,0.5), 0 2px 8px rgba(0,0,0,0.3); }
.ij-body { flex: 1 1 auto; overflow-y: auto; -webkit-overflow-scrolling: touch; padding: 2px 16px calc(24px + env(safe-area-inset-bottom, 0px)); }
.ij-panel[hidden] { display: none !important; }
.ij-card { background: rgba(17,24,39,0.85); border: 1px solid rgba(56,189,248,0.25); border-radius: 14px; padding: 14px 16px; margin-bottom: 10px; }
.ij-card.gold-b { border-color: rgba(251,191,36,0.35); }
.ij-card.purple-b { border-color: rgba(192,132,252,0.3); }
.ij-card h3 { font-size: 13.5px; font-weight: 800; margin: 0 0 8px; color: #FBBF24; letter-spacing: -0.2px; line-height: 1.35; }
.ij-facts { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; margin: 0; }
.ij-fact { min-width: 0; padding: 9px 11px; border-radius: 12px; background: rgba(255,255,255,0.04); border: 1px solid rgba(255,255,255,0.075); }
.ij-fact.ij-fact-wide { grid-column: 1 / -1; }
.ij-fact dt { font-size: 10.5px; font-weight: 700; color: #94A3B8; letter-spacing: 0.1px; margin-bottom: 3px; }
.ij-fact dd { margin: 0; font-size: 13.5px; font-weight: 800; color: #F8FAFC; line-height: 1.35; word-break: keep-all; }
.ij-warn { display: inline-block; margin-left: 4px; padding: 1px 6px; border-radius: 999px; background: rgba(244,63,94,0.16); border: 1px solid rgba(244,63,94,0.55); color: #FDA4AF; font-size: 10px; font-weight: 800; vertical-align: middle; white-space: nowrap; }
.ij-money { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; margin-top: 0; }
.ij-money-tile { min-width: 0; padding: 11px 12px; border-radius: 13px; background: rgba(255,255,255,0.04); border: 1px solid rgba(255,255,255,0.08); }
.ij-money-tile.is-main { grid-column: 1 / -1; background: linear-gradient(135deg, rgba(251,191,36,0.16) 0%, rgba(17,24,39,0.92) 48%, rgba(11,16,30,0.96) 100%); border-color: rgba(251,191,36,0.45); }
.ij-money-tile.is-wide { grid-column: 1 / -1; }
.ij-money-tile span { display: block; font-size: 10.5px; font-weight: 700; color: #94A3B8; margin-bottom: 3px; }
.ij-money-tile em { font-style: normal; color: #FBBF24; font-weight: 800; }
.ij-money-tile strong { display: block; font-size: 15px; font-weight: 900; color: #FFFFFF; line-height: 1.3; }
.ij-money-tile.is-main strong { font-size: 21px; color: #FBE7AC; }
.ij-note { margin-top: 8px; font-size: 10.5px; color: #94A3B8; line-height: 1.55; word-break: keep-all; }
.ij-sec { margin-top: 0; }
.ij-sec-title { font-size: 13.5px; font-weight: 800; color: #FBBF24; letter-spacing: -0.2px; margin-bottom: 3px; }
.ij-sec-sub { font-size: 11px; color: #94A3B8; margin-bottom: 8px; line-height: 1.45; word-break: keep-all; }
.ij-checks { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 7px; }
.ij-checks li { display: flex; gap: 10px; align-items: flex-start; padding: 10px 12px; border-radius: 12px; background: rgba(251,191,36,0.06); border: 1px solid rgba(251,191,36,0.18); }
.ij-check-no { flex: 0 0 auto; width: 20px; height: 20px; border-radius: 999px; background: #FBBF24; color: #101A2E; font-size: 11px; font-weight: 900; display: inline-flex; align-items: center; justify-content: center; margin-top: 1px; }
.ij-check-txt { min-width: 0; }
.ij-check-txt strong { display: block; font-size: 13px; font-weight: 800; color: #F8FAFC; line-height: 1.35; word-break: keep-all; }
.ij-check-d { display: block; margin-top: 2px; font-size: 11.5px; color: #94A3B8; line-height: 1.45; word-break: keep-all; }
.ij-sms-card { margin-top: 0; }
.ij-sms { margin: 0; padding: 11px 12px; border-radius: 11px; background: #070B14; border: 1px solid rgba(255,255,255,0.08); color: #D7DEE9; font-family: inherit; font-size: 12px; line-height: 1.6; white-space: pre-wrap; word-break: break-word; max-height: 172px; overflow-y: auto; }
.ij-copy { width: 100%; min-height: 48px; margin-top: 9px; border-radius: 13px; border: 1px solid rgba(251,191,36,0.55); background: linear-gradient(135deg, #F8E8BC 0%, #E8CA7C 48%, #D0A651 100%); color: #101A2E; font-family: inherit; font-size: 14.5px; font-weight: 900; cursor: pointer; -webkit-tap-highlight-color: transparent; box-shadow: inset 0 1px 0 rgba(255,255,255,0.5), 0 6px 16px rgba(208,166,81,0.22); }
.ij-copy:active { transform: translateY(1px); }
.ij-copy.is-done { background: #10B981; border-color: #10B981; color: #052E1E; box-shadow: none; }
.ij-sr { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); white-space: nowrap; }
.ij-questions { margin-top: 10px; border-top: 1px solid rgba(255,255,255,0.07); padding-top: 9px; }
.ij-questions summary { cursor: pointer; font-size: 12.5px; font-weight: 800; color: #CBD5E1; list-style: none; display: flex; justify-content: space-between; align-items: center; }
.ij-questions summary::-webkit-details-marker { display: none; }
.ij-questions summary::after { content: "+"; font-size: 16px; color: #FBBF24; font-weight: 900; }
.ij-questions[open] summary::after { content: "−"; }
.ij-questions ol { margin: 9px 0 0 0; padding-left: 18px; display: flex; flex-direction: column; gap: 5px; }
.ij-questions li { font-size: 11.5px; color: #A9B4C4; line-height: 1.45; word-break: keep-all; }
.ij-progress-row { position: sticky; top: 0; z-index: 3; display: flex; align-items: center; justify-content: space-between; gap: 8px; margin: 0 -16px 10px; padding: 8px 16px; background: rgba(11,16,30,0.97); -webkit-backdrop-filter: blur(4px); backdrop-filter: blur(4px); border-bottom: 1px solid rgba(251,191,36,0.22); }
.ij-progress { display: inline-flex; align-items: center; min-height: 28px; padding: 0 11px; border-radius: 999px; background: rgba(251,191,36,0.14); border: 1px solid rgba(251,191,36,0.45); color: #FBBF24; font-size: 12px; font-weight: 900; }
.ij-localnote { font-size: 10.5px; color: #94A3B8; font-weight: 600; }
.ij-list { display: flex; flex-direction: column; gap: 8px; }
.ij-row { padding: 10px 11px 11px; border-radius: 14px; background: rgba(255,255,255,0.04); border: 1px solid rgba(255,255,255,0.075); }
.ij-row.is-done { border-color: rgba(251,191,36,0.28); }
.ij-row-head { display: flex; align-items: center; gap: 7px; margin-bottom: 8px; }
.ij-idx { font-size: 10px; font-weight: 900; color: #94A3B8; letter-spacing: 0.4px; min-width: 18px; }
.ij-item-label { font-size: 13.5px; font-weight: 800; color: #F1F5F9; letter-spacing: -0.15px; }
.ij-row.is-required { border-color: rgba(251,113,133,0.45); background: linear-gradient(180deg, rgba(251,113,133,0.09), rgba(17,24,39,0.6)); }
.ij-req { display: inline-flex; align-items: center; min-height: 18px; padding: 0 6px; border-radius: 999px; background: rgba(244,63,94,0.22); border: 1px solid #FB7185; color: #FECDD3; font-size: 9.5px; font-weight: 900; letter-spacing: 0.3px; }
.ij-opts { display: grid; grid-template-columns: repeat(3, 1fr); gap: 6px; }
.ij-opt { min-height: 46px; border-radius: 11px; border: 1px solid rgba(255,255,255,0.12); background: rgba(255,255,255,0.045); color: #B9C4D4; font-family: inherit; font-size: 13.5px; font-weight: 800; cursor: pointer; -webkit-tap-highlight-color: transparent; }
.ij-opt:active { transform: translateY(1px); }
.ij-opt[aria-pressed="true"][data-rating="good"], .ij-opt.is-on[data-rating="good"] { background: rgba(16,185,129,0.22); border-color: #34D399; color: #A7F3D0; }
.ij-opt[aria-pressed="true"][data-rating="mid"], .ij-opt.is-on[data-rating="mid"] { background: rgba(251,191,36,0.2); border-color: #FBBF24; color: #FDE68A; }
.ij-opt[aria-pressed="true"][data-rating="bad"], .ij-opt.is-on[data-rating="bad"] { background: rgba(244,63,94,0.2); border-color: #FB7185; color: #FECDD3; }
.ij-photo { margin-top: 0; }
.ij-photo-grid { display: flex; flex-wrap: wrap; gap: 6px; }
.ij-photo-chip { display: inline-flex; align-items: center; gap: 5px; min-height: 32px; padding: 0 10px; border-radius: 999px; background: rgba(255,255,255,0.045); border: 1px solid rgba(255,255,255,0.1); color: #CBD5E1; font-size: 11.5px; font-weight: 700; }
.ij-photo-chip b { color: #FBBF24; font-weight: 900; font-size: 10.5px; }
.ij-signal { margin-top: 0; }
.ij-signal strong { display: block; font-size: 13.5px; font-weight: 800; color: #FBBF24; margin-bottom: 6px; letter-spacing: -0.2px; }
.ij-signal p { font-size: 11.5px; color: #9FB0C4; line-height: 1.55; word-break: keep-all; margin: 0; }
/* ── Stage 2: 저장·비교·판단 ── */
.ij-tabs { gap: 4px; }
.ij-tab { padding: 4px 2px; font-size: 12px; line-height: 1.22; word-break: keep-all; letter-spacing: -0.3px; }
.ij-savebar { flex: 0 0 auto; display: flex; align-items: center; gap: 8px; margin: 0 16px 8px; }
.ij-save-btn { flex: 1 1 auto; min-height: 44px; padding: 0 12px; border-radius: 12px; border: 1px solid rgba(251,191,36,0.55); background: linear-gradient(135deg, rgba(251,191,36,0.2) 0%, rgba(17,24,39,0.95) 55%, rgba(11,16,30,0.98) 100%); color: #FBE7AC; font-family: inherit; font-size: 13.5px; font-weight: 900; letter-spacing: -0.2px; cursor: pointer; -webkit-tap-highlight-color: transparent; box-shadow: inset 0 1px 0 rgba(255,244,214,0.14); }
.ij-save-btn:active { transform: translateY(1px); }
.ij-save-btn.is-saved { background: linear-gradient(135deg, #F8E8BC 0%, #E8CA7C 48%, #D0A651 100%); color: #101A2E; border-color: rgba(255,240,205,0.85); box-shadow: inset 0 1px 0 rgba(255,255,255,0.55), 0 4px 12px rgba(208,166,81,0.2); }
.ij-savehint { flex: 0 0 auto; font-size: 10px; font-weight: 600; color: #94A3B8; }
.ij-memo-input { width: 100%; min-height: 46px; padding: 10px 12px; border-radius: 12px; border: 1px solid rgba(251,191,36,0.35); background: #070B14; color: #F8FAFC; font-family: inherit; font-size: 13px; font-weight: 700; letter-spacing: -0.1px; outline: none; }
.ij-memo-input::placeholder { color: #64748B; font-weight: 600; }
.ij-memo-input:focus { border-color: #FBBF24; }
.ij-cmp-summary { margin: 0 0 8px; padding: 8px 11px; border-radius: 11px; background: rgba(251,191,36,0.08); border: 1px solid rgba(251,191,36,0.25); }
.ij-cmp-sumtitle { font-size: 12px; font-weight: 900; color: #FDE68A; letter-spacing: -0.2px; }
.ij-cmp-sumsub { margin-top: 3px; font-size: 10.5px; color: #94A3B8; font-weight: 600; line-height: 1.4; word-break: keep-all; }
.ij-cmp-copy { margin-top: 0; margin-bottom: 10px; }
.ij-cmp-wrap { overflow-x: auto; -webkit-overflow-scrolling: touch; margin: 0; padding: 0 0 2px; }
.ij-cmp-grid { display: grid; gap: 5px; align-items: stretch; min-width: 0; }
.ij-cmp-lbl { display: flex; align-items: center; padding: 5px 1px; font-size: 9.5px; font-weight: 800; color: #94A3B8; letter-spacing: -0.1px; line-height: 1.25; word-break: keep-all; }
.ij-cmp-cell { min-width: 0; padding: 6px 7px; border-radius: 10px; background: rgba(255,255,255,0.04); border: 1px solid rgba(255,255,255,0.075); font-size: 11px; font-weight: 800; color: #F8FAFC; line-height: 1.3; word-break: keep-all; }
.ij-cmp-head { background: linear-gradient(180deg, rgba(251,191,36,0.14) 0%, rgba(17,24,39,0.92) 100%); border-color: rgba(251,191,36,0.42); }
.ij-cmp-no { display: block; font-size: 9px; font-weight: 900; color: #FBBF24; letter-spacing: 0.4px; margin-bottom: 1px; }
.ij-cmp-name { display: block; font-size: 12px; font-weight: 900; color: #FFFFFF; line-height: 1.25; word-break: keep-all; }
.ij-cmp-cur { display: inline-block; margin-left: 2px; padding: 0 4px; border-radius: 999px; background: rgba(56,189,248,0.16); border: 1px solid rgba(56,189,248,0.5); color: #7DD3FC; font-size: 8px; font-weight: 900; vertical-align: middle; white-space: nowrap; }
.ij-cmp-region { display: block; margin-top: 2px; font-size: 9px; font-weight: 600; color: #94A3B8; line-height: 1.3; }
.ij-badge { display: inline-flex; align-items: center; max-width: 100%; padding: 2px 6px; border-radius: 999px; font-size: 9.5px; font-weight: 900; line-height: 1.3; letter-spacing: -0.2px; }
.ij-badge.tone-good { background: rgba(16,185,129,0.2); border: 1px solid #34D399; color: #A7F3D0; }
.ij-badge.tone-warn { background: rgba(251,191,36,0.18); border: 1px solid #FBBF24; color: #FDE68A; }
.ij-badge.tone-bad { background: rgba(244,63,94,0.2); border: 1px solid #FB7185; color: #FECDD3; }
.ij-badge.tone-idle { background: rgba(148,163,184,0.14); border: 1px solid #64748B; color: #CBD5E1; }
.ij-cmp-num { font-size: 11px; font-weight: 900; font-variant-numeric: tabular-nums; letter-spacing: -0.2px; }
.ij-cmp-num.is-warn { color: #FDA4AF; }
.ij-cmp-ok { font-size: 10px; font-weight: 600; color: #64748B; }
.ij-cmp-crit { display: inline-block; font-size: 10px; font-weight: 900; color: #FDA4AF; line-height: 1.3; }
.ij-cmp-chips { display: flex; flex-wrap: wrap; gap: 3px; }
.ij-cmp-chip { display: inline-flex; align-items: center; padding: 1px 5px; border-radius: 999px; font-size: 8.5px; font-weight: 900; line-height: 1.35; white-space: nowrap; border: 1px solid; }
.ij-cmp-chip.r-good { background: rgba(16,185,129,0.18); border-color: #34D399; color: #A7F3D0; }
.ij-cmp-chip.r-mid { background: rgba(251,191,36,0.16); border-color: #FBBF24; color: #FDE68A; }
.ij-cmp-chip.r-bad { background: rgba(244,63,94,0.18); border-color: #FB7185; color: #FECDD3; }
.ij-cmp-chip.r-none { background: rgba(148,163,184,0.12); border-color: #475569; color: #94A3B8; }
.ij-budget { font-size: 10px; font-weight: 900; line-height: 1.3; }
.ij-budget.b-enough { color: #6EE7B7; }
.ij-budget.b-fit { color: #FDE68A; }
.ij-budget.b-short { color: #FDA4AF; }
.ij-budget.b-nocash, .ij-budget.b-unknown { color: #94A3B8; }
.ij-cmp-memo { font-size: 10px; font-weight: 600; color: #CBD5E1; line-height: 1.4; white-space: pre-wrap; word-break: break-word; }
.ij-cmp-remove { width: 100%; min-height: 32px; padding: 0 4px; border-radius: 9px; border: 1px solid rgba(255,255,255,0.16); background: rgba(255,255,255,0.05); color: #94A3B8; font-family: inherit; font-size: 9.5px; font-weight: 800; cursor: pointer; -webkit-tap-highlight-color: transparent; }
.ij-cmp-notes { margin-top: 8px; display: flex; flex-direction: column; gap: 4px; }
.ij-cmp-note { font-size: 10px; color: #A9B4C4; line-height: 1.45; word-break: keep-all; }
.ij-cmp-note b { color: #E2E8F0; font-weight: 800; }
.ij-disclaimer { margin-top: 10px; padding: 7px 10px; border-radius: 10px; background: rgba(255,255,255,0.035); border: 1px solid rgba(255,255,255,0.07); font-size: 10px; color: #8A96AA; line-height: 1.5; text-align: center; word-break: keep-all; }
.ij-empty { margin-bottom: 0; }
.ij-empty h3 { color: #FDE68A; }
/* 메인 앱(/) 임장 비교 진입 바 — 저장·체크 단지가 있을 때만 보인다 */
.ij-quick-wrap { max-width: 480px; margin: 0 auto; padding: 10px 16px 0; }
.ij-quick-wrap[hidden] { display: none !important; }
.ij-quick-btn { display: flex; align-items: center; gap: 10px; width: 100%; min-height: 52px; padding: 8px 12px; border-radius: 15px; border: 1px solid rgba(251,191,36,0.5); background: linear-gradient(135deg, rgba(251,191,36,0.16) 0%, rgba(17,24,39,0.96) 48%, rgba(11,16,30,0.98) 100%); color: #F8FAFC; font-family: inherit; text-align: left; cursor: pointer; -webkit-tap-highlight-color: transparent; box-shadow: 0 8px 22px rgba(3,7,18,0.22), inset 0 1px 0 rgba(255,244,214,0.14); }
.ij-quick-btn:active { transform: translateY(1px); }
.ij-quick-kicker { flex: 0 0 auto; display: inline-flex; align-items: center; justify-content: center; width: 36px; height: 36px; border-radius: 10px; background: linear-gradient(135deg, #F8E8BC 0%, #E8CA7C 48%, #D0A651 100%); color: #101A2E; font-size: 11px; font-weight: 900; }
.ij-quick-txt { flex: 1 1 auto; min-width: 0; display: flex; flex-direction: column; gap: 1px; }
.ij-quick-txt strong { display: block; font-size: 14px; font-weight: 900; color: #FBE7AC; letter-spacing: -0.3px; line-height: 1.25; }
.ij-quick-txt small { display: block; font-size: 10.5px; font-weight: 700; color: #94A3B8; line-height: 1.3; }
.ij-quick-arrow { flex: 0 0 auto; font-size: 17px; font-weight: 900; color: #FBBF24; }
@media (max-width: 360px) {
  .ij-tab { font-size: 11px; letter-spacing: -0.4px; }
  .ij-cmp-grid { gap: 4px; }
  .ij-cmp-cell { padding: 5px 6px; font-size: 10.5px; }
}
'''
IMJANG_JS_BODY = r'''
(function () {
  "use strict";
  var CFG = IMJANG_CONFIG;
  var DISCLAIMER = "체크리스트·입력 조건 기준의 참고 분류이며 투자·매수 자문이 아닙니다.";

  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }

  var memStore = null;
  function loadStore() {
    try {
      var raw = window.localStorage.getItem(CFG.lsKey);
      if (!raw) return {};
      var o = JSON.parse(raw);
      return (o && typeof o === "object" && !Array.isArray(o)) ? o : {};
    } catch (e) {
      return memStore && typeof memStore === "object" ? memStore : {};
    }
  }
  function saveStore(store) {
    memStore = store;
    try { window.localStorage.setItem(CFG.lsKey, JSON.stringify(store)); } catch (e) {}
  }
  function getCidState(store, cid) {
    var key = String(cid == null ? "" : cid);
    var s = store[key];
    if (!s || typeof s !== "object") s = {};
    if (!s.ratings || typeof s.ratings !== "object") s.ratings = {};
    return s;
  }
  function ratingCount(state) {
    var n = 0, r = state && state.ratings ? state.ratings : {};
    for (var i = 0; i < CFG.items.length; i++) {
      var v = r[String(i)];
      if (v === "good" || v === "mid" || v === "bad") n++;
    }
    return n;
  }
  function progressLabel(state) {
    return ratingCount(state) + "/" + CFG.items.length + " 체크";
  }

  // ── Stage 2: 저장·비교·판단 (순수 함수) ──
  var SCORE = { good: 2, mid: 1, bad: 0 };
  var SHORT = { good: "좋", mid: "보", bad: "나" };
  var CRIT_SHORT = { "곰팡이·결로": "결로", "누수 흔적": "누수", "저녁 주차": "주차" };
  var TIER_RANK = { priority: 0, recheck: 1, hold: 2, typing: 3 };

  function comma(x) {
    return String(x).replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  }
  function fmtMan(n) {
    n = Math.round(Number(n) || 0);
    if (n <= 0) return "데이터 없음";
    var e = Math.floor(n / 10000);
    var r = n % 10000;
    if (e > 0 && r > 0) return e + "억 " + comma(r) + "만";
    if (e > 0) return e + "억";
    return comma(r) + "만";
  }
  function fmtOrDash(n) {
    return (Number(n) || 0) > 0 ? fmtMan(n) : "-";
  }
  function readUserCash() {
    try {
      var raw = window.localStorage.getItem("jikno_saved_condition");
      if (!raw) return null;
      var o = JSON.parse(raw);
      if (!o || typeof o !== "object" || !o.cond || typeof o.cond !== "object") return null;
      var c = Number(o.cond.cash);
      if (!isFinite(c) || c < 0) return null;
      return Math.round(c);
    } catch (e) { return null; }
  }

  function metaFromPayload(D) {
    D = D || {};
    var cid = String(D.cid == null ? "" : D.cid);
    return {
      name: String(D.nm || ""),
      region: String(D.loc || ""),
      area: String(D.area || ""),
      kbSale: (typeof D.saleMan === "number" && D.saleMan > 0) ? D.saleMan : null,
      needCash: (typeof D.liveMan === "number" && D.liveMan > 0) ? D.liveMan : null,
      monthly: (typeof D.monthlyMan === "number" && D.monthlyMan > 0) ? D.monthlyMan : null,
      jeonseRate: (typeof D.jRatio === "number" && D.jRatio > 0) ? D.jRatio : null,
      gapScore: (typeof D.score === "number") ? D.score : null,
      url: "/apt/" + encodeURIComponent(cid) + ".html",
      updatedAt: Date.now()
    };
  }

  function mergeMeta(oldMeta, meta) {
    var out = {};
    var k;
    if (oldMeta && typeof oldMeta === "object") {
      for (k in oldMeta) if (Object.prototype.hasOwnProperty.call(oldMeta, k)) out[k] = oldMeta[k];
    }
    if (meta && typeof meta === "object") {
      for (k in meta) if (Object.prototype.hasOwnProperty.call(meta, k)) out[k] = meta[k];
    }
    return out;
  }

  function judgeImjang(item, userCash) {
    item = item || {};
    var ratings = (item.ratings && typeof item.ratings === "object") ? item.ratings : {};
    var completed = 0, score = 0;
    for (var i = 0; i < CFG.items.length; i++) {
      var v = ratings[String(i)];
      if (v === "good" || v === "mid" || v === "bad") {
        completed++;
        score += SCORE[v];
      }
    }
    var ratio = completed > 0 ? Math.round((score / (2 * completed)) * 100) : null;

    var criticalBad = [], criticals = [];
    for (var r = 0; r < CFG.requiredItems.length; r++) {
      var nm = CFG.requiredItems[r];
      var idx = CFG.items.indexOf(nm);
      var rv = (idx >= 0) ? ratings[String(idx)] : null;
      if (rv !== "good" && rv !== "mid" && rv !== "bad") rv = null;
      criticals.push({ idx: idx, label: nm, shortLabel: CRIT_SHORT[nm] || nm, rating: rv, short: rv ? SHORT[rv] : "–" });
      if (rv === "bad") criticalBad.push(nm);
    }

    var meta = (item.meta && typeof item.meta === "object") ? item.meta : {};
    var needCash = Number(meta.needCash) || 0;
    var hasCash = (typeof userCash === "number" && isFinite(userCash) && userCash >= 0);
    var budget;
    if (!hasCash) {
      budget = { state: "nocash", label: "내 현금 미입력", userCash: null, needCash: needCash > 0 ? needCash : null };
    } else if (!(needCash > 0)) {
      budget = { state: "unknown", label: "현금 기준 미반영", userCash: userCash, needCash: null };
    } else if (userCash < needCash) {
      budget = { state: "short", label: "부족", userCash: userCash, needCash: needCash };
    } else if (userCash >= needCash * 1.1) {
      budget = { state: "enough", label: "여유", userCash: userCash, needCash: needCash };
    } else {
      budget = { state: "fit", label: "맞춤", userCash: userCash, needCash: needCash };
    }

    var tier, label, tone;
    if (completed >= 6 && (criticalBad.length >= 2 || ratio < 50)) {
      tier = "hold"; label = "보류 권장"; tone = "bad";
    } else if (criticalBad.length >= 1) {
      tier = "recheck"; label = "재확인·협상 필요"; tone = "warn";
    } else if (completed < 6) {
      tier = "typing"; label = "임장 입력 중 (" + completed + "/10)"; tone = "idle";
    } else if (budget.state === "short" || ratio < 75) {
      tier = "recheck"; label = "재확인·협상 필요"; tone = "warn";
    } else {
      tier = "priority"; label = "우선 검토 후보"; tone = "good";
    }

    var notes = [];
    if (tier === "typing") notes.push("체크 6개 이상 입력하면 판정이 나와요");
    if (criticalBad.length) notes.push("필수 주의: " + criticalBad.join(" · "));
    if (tier === "hold") {
      if (criticalBad.length >= 2) notes.push("필수 항목 " + criticalBad.length + "개가 나쁨");
      else notes.push("현장 점수 50% 미만");
    } else if (tier === "recheck" && completed >= 6 && !criticalBad.length) {
      if (budget.state === "short") notes.push("내 현금이 필요 현금보다 " + fmtMan(needCash - userCash) + " 부족");
      if (ratio < 75) notes.push("현장 점수 50~74% 구간");
    }
    if (tier === "priority" && (budget.state === "nocash" || budget.state === "unknown")) notes.push("현금 기준 미반영");

    return {
      tier: tier, label: label, tone: tone,
      completed: completed, score: score, ratio: ratio,
      criticalBad: criticalBad, criticals: criticals,
      criticalNote: criticalBad.length ? ("필수 주의: " + criticalBad.join(" · ")) : "",
      budget: budget, notes: notes, disclaimer: DISCLAIMER
    };
  }

  function isEligibleState(state) {
    if (!state || typeof state !== "object") return false;
    if (state.saved) return true;
    return ratingCount(state) > 0;
  }
  function getCompareItems(store) {
    if (!store || typeof store !== "object") store = loadStore();
    var out = [];
    for (var cid in store) {
      if (!Object.prototype.hasOwnProperty.call(store, cid)) continue;
      var st = getCidState(store, cid);
      if (!isEligibleState(st)) continue;
      out.push({ cid: cid, state: st });
    }
    return out;
  }
  function compareCount(store) {
    return getCompareItems(store).length;
  }

  function buildCompareModel(store, userCash) {
    if (store === undefined || store === null || typeof store !== "object") store = loadStore();
    if (userCash === undefined) userCash = readUserCash();
    var raw = getCompareItems(store);
    var rows = [];
    for (var i = 0; i < raw.length; i++) {
      var cid = raw[i].cid, st = raw[i].state;
      var meta = (st.meta && typeof st.meta === "object") ? st.meta : null;
      var memo = (typeof st.memo === "string") ? st.memo : "";
      var j = judgeImjang({ cid: cid, ratings: st.ratings, saved: !!st.saved, memo: memo, meta: meta }, userCash);
      rows.push({
        cid: cid, saved: !!st.saved, memo: memo, meta: meta || {},
        name: (meta && meta.name) ? String(meta.name) : ("단지 " + cid),
        region: (meta && meta.region) ? String(meta.region) : "",
        area: (meta && meta.area) ? String(meta.area) : "",
        url: (meta && meta.url) ? String(meta.url) : ("/apt/" + encodeURIComponent(String(cid)) + ".html"),
        judge: j
      });
    }
    rows.sort(function (a, b) {
      var ra = TIER_RANK[a.judge.tier], rb = TIER_RANK[b.judge.tier];
      if (ra !== rb) return ra - rb;
      if (b.judge.score !== a.judge.score) return b.judge.score - a.judge.score;
      if (b.judge.completed !== a.judge.completed) return b.judge.completed - a.judge.completed;
      return String(a.cid) < String(b.cid) ? -1 : (String(a.cid) > String(b.cid) ? 1 : 0);
    });
    var cashOut = (typeof userCash === "number" && isFinite(userCash) && userCash >= 0) ? userCash : null;
    return { count: rows.length, userCash: cashOut, items: rows, disclaimer: DISCLAIMER };
  }

  function badgeHtml(j) {
    return '<span class="ij-badge tone-' + j.tone + '">' + esc(j.label) + '</span>';
  }
  function critChipsHtml(j) {
    var h = '<div class="ij-cmp-chips">';
    for (var i = 0; i < j.criticals.length; i++) {
      var c = j.criticals[i];
      var cls = c.rating || "none";
      h += '<span class="ij-cmp-chip r-' + cls + '" title="' + esc(c.label + " " + c.short) + '">' + esc(c.shortLabel) + ' ' + esc(c.short) + '</span>';
    }
    return h + '</div>';
  }
  function critText(j) {
    var parts = [];
    for (var i = 0; i < j.criticals.length; i++) {
      var c = j.criticals[i];
      parts.push(c.shortLabel + " " + c.short);
    }
    return parts.join(" · ");
  }
  function budgetText(j) {
    var b = j.budget;
    if (b.state === "nocash") return "내 현금 미입력";
    if (b.state === "unknown") return "현금 기준 미반영";
    return b.label + " (내 현금 " + fmtMan(b.userCash) + " · 필요 " + fmtMan(b.needCash) + ")";
  }

  function buildCompareHtml(model, opts) {
    opts = opts || {};
    var curCid = opts.currentCid != null ? String(opts.currentCid) : "";
    var items = (model && model.items) ? model.items : [];
    if (!items.length) {
      return '<div class="ij-card ij-empty"><h3>아직 비교할 임장 단지가 없어요</h3>' +
        '<div class="ij-sec-sub">임장 대상을 담거나 ② 현장 체크를 하나라도 누르면 여기에 바로 비교표가 생겨요.</div></div>';
    }
    var n = items.length;
    var cols = "60px repeat(" + n + ", minmax(120px, 1fr))";
    var h = "";
    h += '<div class="ij-cmp-summary"><div class="ij-cmp-sumtitle">' + n + '곳 비교 · ' +
      (model.userCash != null ? ('내 현금 ' + esc(fmtMan(model.userCash)) + ' 기준') : '내 현금 미입력') + '</div>';
    if (model.userCash == null) h += '<div class="ij-cmp-sumsub">메인 앱에서 [내 조건 저장하기]를 누르면 예산 맞춤도 함께 보여드려요.</div>';
    h += '</div>';
    h += '<button type="button" class="ij-copy ij-cmp-copy" id="ijCompareCopyBtn" data-cmp-copy="1"><span id="ijCompareCopyLabel">비교 요약 복사</span></button>';
    h += '<div class="ij-sr" id="ijCompareCopyStatus" role="status" aria-live="polite"></div>';
    h += '<div class="ij-cmp-wrap"><div class="ij-cmp-grid" role="table" aria-label="임장 비교표" style="grid-template-columns:' + cols + '">';

    h += '<div class="ij-cmp-lbl" role="rowheader">단지</div>';
    var i;
    for (i = 0; i < n; i++) {
      var it0 = items[i];
      var isCur = curCid && String(it0.cid) === curCid;
      h += '<div class="ij-cmp-cell ij-cmp-head" role="cell">' +
        '<span class="ij-cmp-no">' + (i < 9 ? "0" : "") + (i + 1) + '</span>' +
        '<span class="ij-cmp-name">' + esc(it0.name) + (isCur ? ' <span class="ij-cmp-cur">현재</span>' : '') + '</span>' +
        (it0.region ? '<span class="ij-cmp-region">' + esc(it0.region) + '</span>' : '') +
        (it0.area ? '<span class="ij-cmp-region">' + esc(it0.area) + '</span>' : '') +
        '</div>';
    }

    var badgeCells = [], critCells = [], scoreCells = [], checkCells = [], cashCells = [], monthlyCells = [], jCells = [], reqCells = [], budgetCells = [], memoCells = [], actionCells = [];
    var anyCrit = false;
    for (i = 0; i < n; i++) {
      var it = items[i], j = it.judge, m = it.meta || {};
      badgeCells.push(badgeHtml(j));
      if (j.criticalBad.length) {
        anyCrit = true;
        critCells.push('<span class="ij-cmp-crit">' + esc(j.criticalBad.join(" · ")) + '</span>');
      } else {
        critCells.push('<span class="ij-cmp-ok">이상 없음</span>');
      }
      scoreCells.push(j.ratio !== null ? ('<span class="ij-cmp-num">' + j.ratio + '%</span>') : '<span class="ij-cmp-ok">–</span>');
      checkCells.push('<span class="ij-cmp-num">' + j.completed + '/10</span>');
      cashCells.push(m.needCash ? ('<span class="ij-cmp-num">' + esc(fmtMan(m.needCash)) + '</span>') : '<span class="ij-cmp-ok">–</span>');
      monthlyCells.push(m.monthly ? ('<span class="ij-cmp-num">' + esc(fmtMan(m.monthly)) + '</span>') : '<span class="ij-cmp-ok">–</span>');
      jCells.push((Number(m.jeonseRate) > 0) ? ('<span class="ij-cmp-num' + (Number(m.jeonseRate) >= 80 ? ' is-warn' : '') + '">' + esc(String(m.jeonseRate)) + '%</span>') : '<span class="ij-cmp-ok">–</span>');
      reqCells.push(critChipsHtml(j));
      budgetCells.push('<span class="ij-budget b-' + j.budget.state + '">' + esc(j.budget.label) + '</span>');
      memoCells.push(it.memo ? ('<span class="ij-cmp-memo">' + esc(it.memo) + '</span>') : '<span class="ij-cmp-ok">–</span>');
      actionCells.push('<button type="button" class="ij-cmp-remove" data-cmp-remove="' + esc(it.cid) + '">목록에서 빼기</button>');
    }
    function rowCell(lbl, cells) {
      var s = '<div class="ij-cmp-lbl" role="rowheader">' + esc(lbl) + '</div>';
      for (var k = 0; k < cells.length; k++) s += '<div class="ij-cmp-cell" role="cell">' + cells[k] + '</div>';
      return s;
    }
    h += rowCell("판정", badgeCells);
    if (anyCrit) h += rowCell("필수 주의", critCells);
    h += rowCell("현장 점수", scoreCells);
    h += rowCell("체크", checkCells);
    h += rowCell("추정 실부담", cashCells);
    h += rowCell("월 원리금", monthlyCells);
    h += rowCell("전세가율", jCells);
    h += rowCell("필수 3개", reqCells);
    h += rowCell("현금", budgetCells);
    h += rowCell("메모", memoCells);
    h += rowCell("", actionCells);
    h += '</div></div>';

    var noteLines = [];
    for (i = 0; i < n; i++) {
      var it2 = items[i], j2 = it2.judge;
      var ns = [];
      for (var q = 0; q < j2.notes.length; q++) {
        var nv = j2.notes[q];
        if (j2.criticalBad.length && nv.indexOf("필수 주의") === 0) continue; // 표의 필수 주의 행에 이미 표시
        ns.push(nv);
      }
      if (ns.length) noteLines.push('<div class="ij-cmp-note"><b>' + esc(it2.name) + '</b> · ' + esc(ns.join(" · ")) + '</div>');
    }
    if (noteLines.length) h += '<div class="ij-cmp-notes">' + noteLines.join("") + '</div>';
    h += '<div class="ij-disclaimer">' + esc(DISCLAIMER) + '</div>';
    return h;
  }

  function buildCompareText(model) {
    var items = (model && model.items) ? model.items : [];
    var out = [];
    out.push("[내집컷 임장 비교 요약] " + items.length + "곳");
    for (var i = 0; i < items.length; i++) {
      var it = items[i], j = it.judge, m = it.meta || {};
      var head = (i + 1) + ". " + it.name;
      if (it.region) head += " · " + it.region;
      if (it.area) head += " · " + it.area;
      out.push(head);
      out.push("   판정: " + j.label);
      if (j.criticalBad.length) out.push("   필수 주의: " + j.criticalBad.join(" · "));
      out.push("   현장 점수 " + (j.ratio !== null ? j.ratio + "%" : "-") + " (" + j.completed + "/10 체크) · 필수 3개: " + critText(j));
      if (m.needCash || m.monthly || m.jeonseRate) {
        out.push("   추정 실부담 " + fmtOrDash(m.needCash) + " · 월 원리금 " + fmtOrDash(m.monthly) + " · 전세가율 " + ((Number(m.jeonseRate) > 0) ? (m.jeonseRate + "%") : "-"));
      }
      out.push("   현금: " + budgetText(j));
      out.push("   메모: " + (it.memo ? it.memo : "–"));
    }
    out.push(DISCLAIMER);
    return out.join("\n");
  }

  function setSaved(cid, meta, on) {
    var store = loadStore();
    var key = String(cid == null ? "" : cid);
    var state = getCidState(store, key);
    var cur = !!state.saved;
    var next = (typeof on === "boolean") ? on : !cur;
    if (next) {
      state.saved = true;
      state.savedAt = Date.now();
    } else {
      delete state.saved;
      delete state.savedAt;
    }
    if (meta && typeof meta === "object") state.meta = mergeMeta(state.meta, meta);
    state.updatedAt = Date.now();
    store[key] = state;
    saveStore(store);
    return { saved: next, changed: next !== cur, count: compareCount(store) };
  }

  function setMemo(cid, text) {
    var store = loadStore();
    var key = String(cid == null ? "" : cid);
    var state = getCidState(store, key);
    var v = String(text == null ? "" : text).slice(0, 120);
    if (v) state.memo = v; else delete state.memo;
    state.updatedAt = Date.now();
    store[key] = state;
    saveStore(store);
    return { memo: v, count: compareCount(store) };
  }

  function removeImjang(cid) {
    var store = loadStore();
    var key = String(cid == null ? "" : cid);
    var had = Object.prototype.hasOwnProperty.call(store, key);
    if (had) {
      delete store[key];
      saveStore(store);
    }
    return { removed: had, count: compareCount(store) };
  }

  function applyRating(cid, idx, rating, meta) {
    var store = loadStore();
    var state = getCidState(store, cid);
    var k = String(idx);
    var changed = false;
    var firstCheck = false;
    if (rating !== "good" && rating !== "mid" && rating !== "bad") {
      return { changed: false, firstCheck: false, count: ratingCount(state), state: state };
    }
    if (state.ratings[k] === rating) {
      delete state.ratings[k];
      changed = true;
    } else {
      state.ratings[k] = rating;
      changed = true;
    }
    if (changed) {
      state.updatedAt = Date.now();
      if (state.ratings[k] && !state.checkSent) {
        state.checkSent = true;
        firstCheck = true;
      }
      if (meta && typeof meta === "object") state.meta = mergeMeta(state.meta, meta);
      store[String(cid == null ? "" : cid)] = state;
      saveStore(store);
    }
    return { changed: changed, firstCheck: firstCheck, count: ratingCount(state), state: state, listCount: compareCount(store) };
  }

  function syncMetaIfTracked(D) {
    if (!D || !D.cid) return false;
    var store = loadStore();
    var key = String(D.cid);
    var state = getCidState(store, key);
    if (!isEligibleState(state)) return false;
    state.meta = mergeMeta(state.meta, metaFromPayload(D));
    state.updatedAt = Date.now();
    store[key] = state;
    saveStore(store);
    return true;
  }

  function buildSheetHtml(D) {
    var i, optHtml, rowsHtml = "", spotsHtml = "", qHtml = "";
    var facts = [
      ["단지명", esc(D.nm), true],
      ["지역", esc(D.loc), false],
      ["전용면적", esc(D.area), false],
      ["세대수", esc(D.hh), false],
      ["연식", esc(D.built), false],
      [esc(D.saleLbl || "KB 매매"), esc(D.saleTxt), false],
      ["KB 전세", esc(D.leaseTxt), false],
      ["최근 실거래", esc(D.rtTxt), true],
      ["전세가율", esc(D.jTxt) + (D.jWarn ? ' <span class="ij-warn">역전세 주의</span>' : "") + (D.toheo ? ' <span class="ij-warn">토허제</span>' : ""), false],
      ["급매 점수", esc(D.score) + "점", false]
    ];
    var factsHtml = "";
    for (i = 0; i < facts.length; i++) {
      factsHtml += '<div class="ij-fact' + (facts[i][2] ? " ij-fact-wide" : "") + '"><dt>' + facts[i][0] + '</dt><dd>' + facts[i][1] + '</dd></div>';
    }

    var moneyHtml =
      '<div class="ij-money">' +
        '<div class="ij-money-tile is-main"><span>추정 실부담 · 실거주 필요 현금</span><strong>' + esc(D.liveTxt) + '</strong></div>' +
        '<div class="ij-money-tile"><span>취득세 추정</span><strong>' + esc(D.taxTxt) + '</strong></div>' +
        '<div class="ij-money-tile"><span>중개보수 추정</span><strong>' + esc(D.feeTxt) + '</strong></div>' +
        '<div class="ij-money-tile is-wide"><span>월 원리금 <em>4.0%·30년</em></span><strong>' + esc(D.monthlyTxt) + '</strong></div>' +
      '</div>' +
      '<div class="ij-note">LTV ' + esc(D.ltvPct) + '%·부대비 포함 추정 · 월 원리금은 4.0%·30년 원리금균등 기준 · 실제 세액·요율과 다를 수 있어요.</div>';

    var checks = D.checks || [];
    var checksHtml = '<ol class="ij-checks">';
    for (i = 0; i < checks.length; i++) {
      checksHtml += '<li><span class="ij-check-no">' + (i + 1) + '</span><span class="ij-check-txt"><strong>' + esc(checks[i][0]) + '</strong><span class="ij-check-d">' + esc(checks[i][1]) + '</span></span></li>';
    }
    checksHtml += '</ol>';

    for (i = 0; i < CFG.questions.length; i++) qHtml += '<li>' + esc(CFG.questions[i]) + '</li>';

    for (i = 0; i < CFG.items.length; i++) {
      optHtml = "";
      for (var o = 0; o < CFG.ratings.length; o++) {
        optHtml += '<button type="button" class="ij-opt" data-idx="' + i + '" data-rating="' + CFG.ratings[o][0] + '" aria-pressed="false">' + esc(CFG.ratings[o][1]) + '</button>';
      }
      var isReq = CFG.requiredItems && CFG.requiredItems.indexOf(CFG.items[i]) !== -1;
      rowsHtml += '<div class="ij-row' + (isReq ? " is-required" : "") + '" data-idx="' + i + '" data-req="' + (isReq ? "1" : "0") + '"><div class="ij-row-head"><span class="ij-idx">' + (i < 9 ? "0" : "") + (i + 1) + '</span><span class="ij-item-label">' + esc(CFG.items[i]) + '</span>' + (isReq ? '<span class="ij-req">필수</span>' : '') + '</div><div class="ij-opts" role="group" aria-label="' + esc(CFG.items[i]) + ' 평가">' + optHtml + '</div></div>';
    }
    for (i = 0; i < CFG.photoSpots.length; i++) {
      spotsHtml += '<span class="ij-photo-chip"><b>' + (i + 1) + '</b>' + esc(CFG.photoSpots[i]) + '</span>';
    }

    var store0 = loadStore();
    var initialState = getCidState(store0, D.cid);
    var initialSaved = !!initialState.saved;
    var initialMemo = (typeof initialState.memo === "string") ? initialState.memo : "";
    var initialCount = compareCount(store0);
    return '' +
      '<div class="ij-backdrop" id="imjangBackdrop" hidden>' +
        '<div class="ij-sheet" id="imjangSheet" role="dialog" aria-modal="true" aria-labelledby="ijTitle" aria-describedby="ijSub" tabindex="-1">' +
          '<div class="ij-grab" aria-hidden="true"></div>' +
          '<div class="ij-head">' +
            '<div><div class="ij-eyebrow">FIELD KIT · 임장 준비팩</div>' +
            '<h2 class="ij-title" id="ijTitle">이 집, 임장 준비하기</h2>' +
            '<div class="ij-sub" id="ijSub">' + esc(D.nm) + (D.loc ? ' · ' + esc(D.loc) : '') + (D.area ? ' · ' + esc(D.area) : '') + '</div></div>' +
            '<button type="button" class="ij-close" id="ijClose" aria-label="닫기">✕</button>' +
          '</div>' +
          '<div class="ij-tabs" role="tablist" aria-label="임장 준비팩 단계">' +
            '<button type="button" class="ij-tab is-active" id="ijTabBtnPrep" role="tab" aria-selected="true" aria-controls="ijPanelPrep" data-tab="prep">① 임장 전 준비</button>' +
            '<button type="button" class="ij-tab" id="ijTabBtnCheck" role="tab" aria-selected="false" aria-controls="ijPanelCheck" data-tab="check">② 현장 체크 10개</button>' +
            '<button type="button" class="ij-tab" id="ijTabBtnCompare" role="tab" aria-selected="false" aria-controls="ijPanelCompare" data-tab="compare">③ 비교·판단 (' + initialCount + ')</button>' +
          '</div>' +
          '<div class="ij-savebar">' +
            '<button type="button" class="ij-save-btn' + (initialSaved ? ' is-saved' : '') + '" id="ijSaveBtn" aria-pressed="' + (initialSaved ? 'true' : 'false') + '"><span id="ijSaveTxt">' + (initialSaved ? '임장 목록에 담김 ✓' : '임장 대상으로 담기') + '</span></button>' +
            '<span class="ij-savehint">이 기기에만 저장</span>' +
          '</div>' +
          '<div class="ij-body">' +
            '<section class="ij-panel" id="ijPanelPrep" role="tabpanel" aria-labelledby="ijTabBtnPrep">' +
              '<div class="ij-card gold-b"><h3>01. 이 집 정보</h3><dl class="ij-facts">' + factsHtml + '</dl></div>' +
              '<div class="ij-card gold-b"><h3>02. 필요 현금 · 월 원리금</h3>' + moneyHtml + '</div>' +
              '<div class="ij-card"><h3>03. 이 집에서 꼭 확인할 것 3개</h3><div class="ij-sec-sub">단지 데이터에서 자동으로 뽑은 확인 포인트예요</div>' + checksHtml + '</div>' +
              '<div class="ij-card purple-b ij-sms-card"><h3>04. 중개사에게 보낼 문자</h3><div class="ij-sec-sub">그대로 복사해 문자·카톡으로 보내 보세요</div>' +
                '<pre class="ij-sms" id="ijSmsText">' + esc(D.sms || "") + '</pre>' +
                '<button type="button" class="ij-copy" id="ijCopyBtn"><span id="ijCopyLabel">문자 복사</span></button>' +
                '<div class="ij-sr" id="ijCopyStatus" role="status" aria-live="polite"></div>' +
                '<details class="ij-questions"><summary>중개사에게 물어볼 7가지</summary><ol>' + qHtml + '</ol></details>' +
              '</div>' +
            '</section>' +
            '<section class="ij-panel" id="ijPanelCheck" role="tabpanel" aria-labelledby="ijTabBtnCheck" hidden>' +
              '<div class="ij-progress-row"><span class="ij-progress" id="ijProgress">' + esc(progressLabel(initialState)) + '</span><span class="ij-localnote">' + esc(CFG.localNote) + '</span></div>' +
              '<div class="ij-card gold-b"><h3>05. 현장 체크 10개</h3><div class="ij-list" id="ijList">' + rowsHtml + '</div></div>' +
              '<div class="ij-card gold-b"><h3>한 줄 메모</h3><div class="ij-sec-sub">현장에서 느낀 점을 한 줄로 남겨 두세요</div><input type="text" class="ij-memo-input" id="ijMemoInput" maxlength="120" autocomplete="off" placeholder="예: 거실 채광 좋음, 502호 엘리베이터 가까움" value="' + esc(initialMemo) + '"><div class="ij-note">비교표와 비교 요약에 함께 표시돼요 · 이 기기에만 저장</div></div>' +
              '<div class="ij-card"><h3>06. 사진 찍을 자리 5곳</h3><div class="ij-photo"><div class="ij-photo-grid">' + spotsHtml + '</div><div class="ij-note">' + esc(CFG.photoNote) + '</div></div></div>' +
              '<div class="ij-card ij-signal"><h3>07. 추가 확인·협상 신호</h3><p>' + esc(CFG.signalNote) + '</p></div>' +
            '</section>' +
            '<section class="ij-panel" id="ijPanelCompare" role="tabpanel" aria-labelledby="ijTabBtnCompare" hidden>' +
              '<div id="ijCompareBody"></div>' +
            '</section>' +
          '</div>' +
        '</div>' +
      '</div>';
  }

  function buildGlobalSheetHtml() {
    return '' +
      '<div class="ij-backdrop" id="ijGlobalBackdrop" hidden>' +
        '<div class="ij-sheet" id="ijGlobalSheet" role="dialog" aria-modal="true" aria-labelledby="ijGlobalTitle" tabindex="-1">' +
          '<div class="ij-grab" aria-hidden="true"></div>' +
          '<div class="ij-head">' +
            '<div><div class="ij-eyebrow">FIELD KIT · 임장 준비팩</div>' +
            '<h2 class="ij-title" id="ijGlobalTitle">임장 비교·판단</h2>' +
            '<div class="ij-sub" id="ijGlobalSub">담은 단지 비교</div></div>' +
            '<button type="button" class="ij-close" id="ijGlobalClose" aria-label="닫기">✕</button>' +
          '</div>' +
          '<div class="ij-body"><div id="ijGlobalCompareBody"></div></div>' +
        '</div>' +
      '</div>';
  }

  var Core = {
    esc: esc,
    loadStore: loadStore,
    saveStore: saveStore,
    getCidState: getCidState,
    ratingCount: ratingCount,
    progressLabel: progressLabel,
    applyRating: applyRating,
    buildSheetHtml: buildSheetHtml,
    fmtMan: fmtMan,
    readUserCash: readUserCash,
    metaFromPayload: metaFromPayload,
    judgeImjang: judgeImjang,
    compareCount: compareCount,
    buildCompareModel: buildCompareModel,
    buildCompareHtml: buildCompareHtml,
    buildCompareText: buildCompareText,
    setSaved: setSaved,
    setMemo: setMemo,
    removeImjang: removeImjang,
    syncMetaIfTracked: syncMetaIfTracked,
    buildGlobalSheetHtml: buildGlobalSheetHtml,
    disclaimer: DISCLAIMER
  };
  if (typeof window !== "undefined") window.NaejipcutImjangCore = Core;
  if (typeof document === "undefined") return;

  function getAnon() {
    try {
      var a = window.localStorage.getItem("jikno_radar_anon");
      if (!a) {
        a = (window.crypto && window.crypto.randomUUID)
          ? window.crypto.randomUUID()
          : (Date.now() + "-" + Math.random().toString(16).slice(2));
        window.localStorage.setItem("jikno_radar_anon", a);
      }
      return a;
    } catch (e) {
      return "anon-" + Date.now();
    }
  }
  function track(ev, props) {
    try {
      if (window.radarTrack) { window.radarTrack(ev, props || {}, false); return; }
      try {
        if (window.localStorage && window.localStorage.getItem("jikno_radar_self") === "1") return;
      } catch (e) {}
      var params = new URLSearchParams(location.search);
      var src = (params.get("utm_source") || "direct").toLowerCase();
      if (!/^[a-z0-9_-]{1,24}$/.test(src)) src = "direct";
      var device = /Mobi|Android|iPhone|iPad/i.test(navigator.userAgent) ? "mobile" : "desktop";
      var body = JSON.stringify({ event: ev, source: src, anon: getAnon(), device: device, props: props || {} });
      if (navigator.sendBeacon && navigator.sendBeacon("/api/event", new Blob([body], { type: "application/json" }))) return;
      fetch("/api/event", { method: "POST", headers: { "content-type": "application/json" }, body: body, keepalive: true }).catch(function () {});
    } catch (e) {}
  }

  function fallbackCopy(text) {
    try {
      var ta = document.createElement("textarea");
      ta.value = text;
      ta.setAttribute("readonly", "");
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.select();
      ta.setSelectionRange(0, text.length);
      var ok = !!(document.execCommand && document.execCommand("copy"));
      document.body.removeChild(ta);
      return ok;
    } catch (e) { return false; }
  }
  function copyText(text) {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      return navigator.clipboard.writeText(text).then(function () { return true; }).catch(function () { return fallbackCopy(text); });
    }
    return Promise.resolve(fallbackCopy(text));
  }

  function initDetailPage(D, ctaBtn, mount) {
    var META = metaFromPayload(D);
    var rendered = false, opened = false, closeTimer = null, copyTimer = null, compareCopyTimer = null;
    var activeTab = "prep";
    var backdrop, sheetEl, tabPrep, tabCheck, tabCompare, panelPrep, panelCheck, panelCompare;
    var listEl, progressEl, copyBtn, copyLabel, copyStatus, closeBtn, saveBtn, saveTxt, memoEl;

    function renderSheet() {
      mount.innerHTML = buildSheetHtml(D);
      backdrop = document.getElementById("imjangBackdrop");
      sheetEl = document.getElementById("imjangSheet");
      tabPrep = document.getElementById("ijTabBtnPrep");
      tabCheck = document.getElementById("ijTabBtnCheck");
      tabCompare = document.getElementById("ijTabBtnCompare");
      panelPrep = document.getElementById("ijPanelPrep");
      panelCheck = document.getElementById("ijPanelCheck");
      panelCompare = document.getElementById("ijPanelCompare");
      listEl = document.getElementById("ijList");
      progressEl = document.getElementById("ijProgress");
      copyBtn = document.getElementById("ijCopyBtn");
      copyLabel = document.getElementById("ijCopyLabel");
      copyStatus = document.getElementById("ijCopyStatus");
      closeBtn = document.getElementById("ijClose");
      saveBtn = document.getElementById("ijSaveBtn");
      saveTxt = document.getElementById("ijSaveTxt");
      memoEl = document.getElementById("ijMemoInput");
      if (!backdrop || !sheetEl) return;
      backdrop.addEventListener("click", function (e) { if (e.target === backdrop) closeSheet(); });
      if (closeBtn) closeBtn.addEventListener("click", closeSheet);
      if (tabPrep) tabPrep.addEventListener("click", function () { selectTab("prep"); });
      if (tabCheck) tabCheck.addEventListener("click", function () { selectTab("check"); });
      if (tabCompare) tabCompare.addEventListener("click", function () { selectTab("compare"); });
      if (listEl) listEl.addEventListener("click", onListClick);
      if (copyBtn) copyBtn.addEventListener("click", onCopyClick);
      if (saveBtn) saveBtn.addEventListener("click", onSaveClick);
      if (memoEl) memoEl.addEventListener("input", onMemoInput);
      if (panelCompare) panelCompare.addEventListener("click", onCompareClick);
      document.addEventListener("keydown", function (e) { if (e.key === "Escape" && opened) closeSheet(); });
      rendered = true;
    }

    function updateCompareTabLabel() {
      if (!tabCompare) return;
      tabCompare.textContent = "③ 비교·판단 (" + compareCount(loadStore()) + ")";
    }
    function syncSaveBtn() {
      if (!saveBtn) return;
      var st = getCidState(loadStore(), D.cid);
      var isSaved = !!st.saved;
      saveBtn.className = "ij-save-btn" + (isSaved ? " is-saved" : "");
      saveBtn.setAttribute("aria-pressed", isSaved ? "true" : "false");
      if (saveTxt) saveTxt.textContent = isSaved ? "임장 목록에 담김 ✓" : "임장 대상으로 담기";
    }

    function selectTab(tab) {
      var t = (tab === "check" || tab === "compare") ? tab : "prep";
      var prev = activeTab;
      activeTab = t;
      var tabs = [["prep", tabPrep, panelPrep], ["check", tabCheck, panelCheck], ["compare", tabCompare, panelCompare]];
      for (var i = 0; i < tabs.length; i++) {
        var on = tabs[i][0] === t;
        var b = tabs[i][1], p = tabs[i][2];
        if (b) { b.className = "ij-tab" + (on ? " is-active" : ""); b.setAttribute("aria-selected", on ? "true" : "false"); }
        if (p) p.hidden = !on;
      }
      if (t === "compare") {
        renderComparePanel();
        if (prev !== "compare") track("imjang_compare_open", { count: compareCount(loadStore()) });
      }
    }

    function renderComparePanel() {
      var body = document.getElementById("ijCompareBody");
      if (!body) return;
      var st = getCidState(loadStore(), D.cid);
      if (isEligibleState(st)) syncMetaIfTracked(D);
      var model = buildCompareModel(undefined, undefined);
      body.innerHTML = buildCompareHtml(model, { currentCid: D.cid });
      updateCompareTabLabel();
    }

    function applyStateToDom() {
      if (!listEl) return;
      var state = getCidState(loadStore(), D.cid);
      var rows = listEl.querySelectorAll(".ij-row");
      for (var i = 0; i < rows.length; i++) {
        var row = rows[i];
        var val = state.ratings[String(row.getAttribute("data-idx"))];
        var btns = row.querySelectorAll(".ij-opt");
        var done = false;
        for (var j = 0; j < btns.length; j++) {
          var on = btns[j].getAttribute("data-rating") === val;
          btns[j].setAttribute("aria-pressed", on ? "true" : "false");
          btns[j].className = "ij-opt" + (on ? " is-on" : "");
          if (on) done = true;
        }
        row.className = "ij-row" + (row.getAttribute("data-req") === "1" ? " is-required" : "") + (done ? " is-done" : "");
      }
      if (progressEl) progressEl.textContent = progressLabel(state);
    }

    function onListClick(e) {
      var btn = e.target && e.target.closest ? e.target.closest(".ij-opt") : null;
      if (!btn || !listEl.contains(btn)) return;
      var res = applyRating(D.cid, btn.getAttribute("data-idx"), btn.getAttribute("data-rating"), META);
      if (!res.changed) return;
      applyStateToDom();
      updateCompareTabLabel();
      if (panelCompare && !panelCompare.hidden) renderComparePanel();
      if (res.firstCheck) track("imjang_check", {});
    }

    function onMemoInput() {
      if (!memoEl) return;
      setMemo(D.cid, memoEl.value);
    }

    function onSaveClick() {
      var res = setSaved(D.cid, META);
      syncSaveBtn();
      updateCompareTabLabel();
      if (panelCompare && !panelCompare.hidden) renderComparePanel();
      track("imjang_save", { action: res.saved ? "add" : "remove", from: "detail" });
    }

    function onCompareClick(e) {
      var rm = e.target && e.target.closest ? e.target.closest("[data-cmp-remove]") : null;
      if (rm) {
        var cid = rm.getAttribute("data-cmp-remove");
        var res = removeImjang(cid);
        if (res.removed) track("imjang_save", { action: "remove", from: "detail" });
        if (String(cid) === String(D.cid)) {
          applyStateToDom();
          syncSaveBtn();
          if (memoEl) memoEl.value = "";
        }
        renderComparePanel();
        return;
      }
      var cp = e.target && e.target.closest ? e.target.closest("[data-cmp-copy]") : null;
      if (cp) {
        onCompareCopyClick();
      }
    }

    function onCompareCopyClick() {
      var model = buildCompareModel(undefined, undefined);
      if (!model.count) return;
      var text = buildCompareText(model);
      copyText(text).then(function (ok) {
        if (!ok) {
          var st = document.getElementById("ijCompareCopyStatus");
          if (st) st.textContent = "복사하지 못했어요. 비교표를 길게 눌러 직접 복사해 주세요.";
          return;
        }
        var lbl = document.getElementById("ijCompareCopyLabel");
        var btn = document.getElementById("ijCompareCopyBtn");
        if (lbl) lbl.textContent = "복사됨!";
        if (btn) btn.className = "ij-copy ij-cmp-copy is-done";
        var sts = document.getElementById("ijCompareCopyStatus");
        if (sts) sts.textContent = "비교 요약이 복사됐어요";
        if (compareCopyTimer) clearTimeout(compareCopyTimer);
        compareCopyTimer = setTimeout(function () {
          var l2 = document.getElementById("ijCompareCopyLabel");
          var b2 = document.getElementById("ijCompareCopyBtn");
          if (l2) l2.textContent = "비교 요약 복사";
          if (b2) b2.className = "ij-copy ij-cmp-copy";
          var s2 = document.getElementById("ijCompareCopyStatus");
          if (s2) s2.textContent = "";
        }, 1800);
        track("imjang_judge_copy", { count: model.count });
      });
    }

    function onCopyClick() {
      var text = D.sms || "";
      if (!text) return;
      copyText(text).then(function (ok) {
        if (!ok) {
          if (copyStatus) copyStatus.textContent = "복사하지 못했어요. 문자 내용을 길게 눌러 직접 복사해 주세요.";
          return;
        }
        if (copyLabel) copyLabel.textContent = "복사됨!";
        if (copyBtn) copyBtn.className = "ij-copy is-done";
        if (copyStatus) copyStatus.textContent = "문자 내용이 복사됐어요";
        if (copyTimer) clearTimeout(copyTimer);
        copyTimer = setTimeout(function () {
          if (copyLabel) copyLabel.textContent = "문자 복사";
          if (copyBtn) copyBtn.className = "ij-copy";
          if (copyStatus) copyStatus.textContent = "";
        }, 1800);
        track("imjang_copy_msg", {});
      });
    }

    function openSheet(from) {
      if (!rendered) renderSheet();
      if (!backdrop) return;
      syncMetaIfTracked(D);
      applyStateToDom();
      syncSaveBtn();
      updateCompareTabLabel();
      if (memoEl) {
        var st = getCidState(loadStore(), D.cid);
        memoEl.value = (typeof st.memo === "string") ? st.memo : "";
      }
      if (closeTimer) { clearTimeout(closeTimer); closeTimer = null; }
      backdrop.hidden = false;
      if (backdrop.classList) backdrop.classList.add("is-open");
      document.documentElement.classList.add("ij-lock");
      ctaBtn.setAttribute("aria-expanded", "true");
      opened = true;
      activeTab = "prep";
      selectTab("prep");
      try { sheetEl.focus({ preventScroll: true }); } catch (e) {}
      track("imjang_open", { from: from === "hash" ? "hash" : "cta" });
    }
    function closeSheet() {
      if (!opened || !backdrop) return;
      opened = false;
      if (backdrop.classList) backdrop.classList.remove("is-open");
      document.documentElement.classList.remove("ij-lock");
      ctaBtn.setAttribute("aria-expanded", "false");
      closeTimer = setTimeout(function () { if (!opened) backdrop.hidden = true; }, 180);
      try { ctaBtn.focus({ preventScroll: true }); } catch (e) {}
    }
    function maybeOpenFromHash() {
      var h = String(location.hash || "").toLowerCase();
      if (h === "#imjang") openSheet("hash");
      else if (h === "#imjang-compare") {
        openSheet("hash");
        selectTab("compare");
      }
    }

    ctaBtn.addEventListener("click", function () { openSheet("cta"); });
    window.addEventListener("hashchange", maybeOpenFromHash);
    maybeOpenFromHash();
  }

  function initMainEntry() {
    var quickBar = document.getElementById("imjangQuickBar");
    var quickBtn = document.getElementById("imjangQuickBtn");
    var globalMount = document.getElementById("imjangGlobalMount");
    if (!quickBar || !quickBtn || !globalMount) return;

    var gBackdrop = null, gOpened = false, gCloseTimer = null, gCopyTimer = null;

    function syncMainEntry() {
      var model = buildCompareModel(undefined, undefined);
      if (model.count > 0) {
        quickBar.hidden = false;
        var sub = document.getElementById("imjangQuickSub");
        if (sub) sub.textContent = "담은 단지 " + model.count + "곳 · 비교표 보기";
      } else {
        quickBar.hidden = true;
      }
    }
    Core.syncMainEntry = syncMainEntry;

    function renderGlobalCompare() {
      var model = buildCompareModel(undefined, undefined);
      var sub = document.getElementById("ijGlobalSub");
      if (sub) sub.textContent = model.count ? ("담은 단지 " + model.count + "곳 · 현장 체크 기준 참고 분류") : "아직 담은 임장 단지가 없어요";
      var body = document.getElementById("ijGlobalCompareBody");
      if (body) body.innerHTML = buildCompareHtml(model, { currentCid: "" });
    }
    function closeGlobalCompare() {
      if (!gOpened || !gBackdrop) return;
      gOpened = false;
      if (gBackdrop.classList) gBackdrop.classList.remove("is-open");
      document.documentElement.classList.remove("ij-lock");
      gCloseTimer = setTimeout(function () { if (!gOpened && gBackdrop) gBackdrop.hidden = true; }, 180);
    }
    function onGlobalCompareClick(e) {
      var rm = e.target && e.target.closest ? e.target.closest("[data-cmp-remove]") : null;
      if (rm) {
        var res = removeImjang(rm.getAttribute("data-cmp-remove"));
        if (res.removed) track("imjang_save", { action: "remove", from: "main" });
        renderGlobalCompare();
        syncMainEntry();
        return;
      }
      var cp = e.target && e.target.closest ? e.target.closest("[data-cmp-copy]") : null;
      if (cp) {
        var model = buildCompareModel(undefined, undefined);
        if (!model.count) return;
        copyText(buildCompareText(model)).then(function (ok) {
          if (!ok) {
            var st = document.getElementById("ijCompareCopyStatus");
            if (st) st.textContent = "복사하지 못했어요. 비교표를 길게 눌러 직접 복사해 주세요.";
            return;
          }
          var lbl = document.getElementById("ijCompareCopyLabel");
          var btn = document.getElementById("ijCompareCopyBtn");
          if (lbl) lbl.textContent = "복사됨!";
          if (btn) btn.className = "ij-copy ij-cmp-copy is-done";
          var sts = document.getElementById("ijCompareCopyStatus");
          if (sts) sts.textContent = "비교 요약이 복사됐어요";
          if (gCopyTimer) clearTimeout(gCopyTimer);
          gCopyTimer = setTimeout(function () {
            var l2 = document.getElementById("ijCompareCopyLabel");
            var b2 = document.getElementById("ijCompareCopyBtn");
            if (l2) l2.textContent = "비교 요약 복사";
            if (b2) b2.className = "ij-copy ij-cmp-copy";
            var s2 = document.getElementById("ijCompareCopyStatus");
            if (s2) s2.textContent = "";
          }, 1800);
          track("imjang_judge_copy", { count: model.count });
        });
      }
    }
    function openGlobalCompare() {
      if (!gOpened) {
        globalMount.innerHTML = buildGlobalSheetHtml();
        gBackdrop = document.getElementById("ijGlobalBackdrop");
        var closeBtn = document.getElementById("ijGlobalClose");
        if (gBackdrop) gBackdrop.addEventListener("click", function (e) { if (e.target === gBackdrop) closeGlobalCompare(); });
        if (closeBtn) closeBtn.addEventListener("click", closeGlobalCompare);
        var panel = document.getElementById("ijGlobalCompareBody");
        if (panel) panel.addEventListener("click", onGlobalCompareClick);
        document.addEventListener("keydown", function (e) { if (e.key === "Escape" && gOpened) closeGlobalCompare(); });
      }
      renderGlobalCompare();
      if (gCloseTimer) { clearTimeout(gCloseTimer); gCloseTimer = null; }
      gBackdrop.hidden = false;
      if (gBackdrop.classList) gBackdrop.classList.add("is-open");
      document.documentElement.classList.add("ij-lock");
      gOpened = true;
      var model = buildCompareModel(undefined, undefined);
      track("imjang_compare_open", { count: model.count });
    }

    quickBtn.addEventListener("click", openGlobalCompare);
    window.addEventListener("storage", function (e) { if (e && e.key === CFG.lsKey) syncMainEntry(); });
    syncMainEntry();
  }

  var dataEl = document.getElementById("imjangData");
  var ctaBtn = document.getElementById("imjangCta");
  var mount = document.getElementById("imjangMount");
  if (dataEl && ctaBtn && mount) {
    var D = {};
    try { D = JSON.parse(dataEl.textContent || dataEl.innerText || "{}"); } catch (e) { D = null; }
    if (D && D.cid) {
      initDetailPage(D, ctaBtn, mount);
      return;
    }
  }
  initMainEntry();
})();
'''

_IMJANG_ASSET_CACHE = {}


def imjang_js_source():
    cfg_js = "var IMJANG_CONFIG = " + json.dumps(IMJANG_CONFIG, ensure_ascii=False, separators=(",", ":")) + ";\n"
    return cfg_js + IMJANG_JS_BODY


def imjang_assets():
    if not _IMJANG_ASSET_CACHE:
        js_src = imjang_js_source()
        _IMJANG_ASSET_CACHE["js"] = js_src
        _IMJANG_ASSET_CACHE["js_ver"] = asset_version(js_src)
        _IMJANG_ASSET_CACHE["css"] = IMJANG_CSS
        _IMJANG_ASSET_CACHE["css_ver"] = asset_version(IMJANG_CSS)
    return _IMJANG_ASSET_CACHE


def _imjang_age(item):
    """준공연월(ym)로 연차 계산. (age, 'YYYY년 준공 · N년차') — 없으면 (None, '연식 정보 없음')."""
    ym = str((item or {}).get("ym") or "")
    m = re.match(r"^(\d{4})", ym)
    if not m:
        return None, "연식 정보 없음"
    year = int(m.group(1))
    try:
        cy = int(YEAR_STR)
    except (TypeError, ValueError):
        cy = 2026
    age = cy - year
    if age <= 0:
        return 0, f"{year}년 준공 · 신축"
    return age, f"{year}년 준공 · {age}년차"


def _imjang_rt_stale_days(rt):
    if not rt or not rt.get("deal_date"):
        return None
    try:
        d = datetime.strptime(str(rt["deal_date"])[:10], "%Y-%m-%d")
        now = datetime.strptime(ISO_DATE, "%Y-%m-%d")
        return max(0, (now - d).days)
    except (TypeError, ValueError):
        return None


def _imjang_rt_area(rt):
    try:
        return float((rt or {}).get("area") or 0.0)
    except (TypeError, ValueError):
        return 0.0


def _imjang_rt_area_mismatch(item, rt):
    """최근 실거래 평형이 대표 KB 평형과 다른지. 면적 정보가 없으면 False(기존 표기 유지)."""
    a = _imjang_rt_area(rt)
    if a <= 0:
        return False
    try:
        rep_a = float((item.get("rep") or {}).get("area") or 0.0)
    except (TypeError, ValueError):
        rep_a = 0.0
    if rep_a <= 0:
        return False
    return abs(a - rep_a) > REALTRADE_AREA_TOL


def _imjang_rt_area_txt(rt):
    a = _imjang_rt_area(rt)
    return f"전용 {a:g}㎡" if a > 0 else ""


def build_imjang_checks(item, dm, age=None, is_rt=None, rt=None):
    """'이 집에서 꼭 확인할 것 3개' — 기존 단지 데이터만으로 규칙 계산한다."""
    if is_rt is None:
        is_rt = str(item.get("cid", "")).startswith("RT_")
    if rt is None:
        rt = item.get("rt")
    if age is None:
        age, _ = _imjang_age(item)
    rep = item.get("rep") or {}
    try:
        j = float(item.get("j_ratio") or 0)
    except (TypeError, ValueError):
        j = 0.0
    try:
        hh = int(item.get("hh") or 0)
    except (TypeError, ValueError):
        hh = 0
    ret = []

    def add(title, desc):
        if any(x[0] == title for x in ret):
            return
        ret.append((title, desc))

    if j >= 80.0:
        add("전세 시세 직접 확인", f"전세가율 {j:g}% · 80% 이상 역전세 주의 구간이에요")
    if dm.get("is_toheo"):
        add("실거주 의무·자금조달계획 체크", "토지거래허가구역 — 실거주 의무와 허가 절차를 먼저 확인해요")
    if age is not None and age >= 15:
        yy = str(item.get("ym") or "")[:4]
        add("누수·배관·창호 상태 확인", f"{yy}년 준공 · {age}년차 — 배관·창호·결로 흔적을 봐요")
    rt_amt = 0.0
    try:
        rt_amt = float((rt or {}).get("deal_amt") or 0)
    except (TypeError, ValueError):
        rt_amt = 0.0
    stale_days = _imjang_rt_stale_days(rt)
    if not is_rt:
        if rt_amt <= 0:
            add("최근 거래 공백 이유 확인", "최근 실거래가 없어요 — 호가와 실제 거래 흐름을 물어봐요")
        elif stale_days is not None and stale_days > 180:
            add("최근 거래 공백 이유 확인", f"최근 실거래가 {rt.get('deal_date')} 기준이에요 — 그사이 호가·거래를 확인해요")
    if 70.0 <= j < 80.0:
        add("전세 보증·갭 점검", f"전세가율 {j:g}% — 전세 매물과 보증보험 가능 여부를 확인해요")
    diff = (rt or {}).get("diff_avg")
    if (not is_rt) and rt_amt > 0 and diff is not None:
        try:
            df = float(diff)
        except (TypeError, ValueError):
            df = 0.0
        mismatch = _imjang_rt_area_mismatch(item, rt)
        if mismatch:
            base_lbl = f"해당 면적({_imjang_rt_area_txt(rt)}) KB 대비"
            rt_lbl = f"최근 실거래({_imjang_rt_area_txt(rt)})가"
        else:
            base_lbl = "KB 대비"
            rt_lbl = "최근 실거래가"
        if df <= -5.0:
            add("실거래 할인 폭 확인", f"{rt_lbl} {base_lbl} {df:+.1f}% — 호가와 차이 이유를 물어봐요")
        elif df >= 5.0:
            add("호가 상승 근거 확인", f"{rt_lbl} {base_lbl} {df:+.1f}% — 상한 돌파 거래인지 확인해요")
    if hh >= 1000:
        add("동·호선별 차이 확인", f"{hh:,}세대 대단지 — 동·층·향에 따른 채광·소음을 비교해요")
    try:
        gap = float(item.get("gap_man") or 0)
    except (TypeError, ValueError):
        gap = 0.0
    if not dm.get("is_toheo") and gap >= 100000:
        add("자금 조달 계획 점검", f"필요 갭 {fmt_eok(gap)} — 대출 한도와 현금 계획을 다시 계산해요")

    for t, d in (
        ("실제 도보 동선 확인", "역·버스·학교까지 직접 걸어 걸리는 시간을 재요"),
        ("시간대별 소음·주차 확인", "낮과 저녁, 두 번 방문해 소음과 주차를 비교해요"),
        ("관리비·수리 내역 확인", "관리비·장기수선충당금·최근 수리 내역을 관리사무소에 물어봐요"),
    ):
        if len(ret) >= 3:
            break
        add(t, d)
    return ret[:3]


def build_imjang_sms(item, is_rt=False):
    """중개사에게 보낼 문자 초안 — 단지명·전용면적·KB/최근 실거래가와 고정 질문 7개."""
    rep = item.get("rep") or {}
    try:
        area = float(rep.get("area") or 0)
    except (TypeError, ValueError):
        area = 0.0
    area_txt = f"전용 {area:g}㎡" if area > 0 else "해당 평형"
    sale = rep.get("sale_avg") or 0
    lease = rep.get("lease_avg") or 0
    rt = item.get("rt")
    lines = [f"안녕하세요. {item.get('nm', '')} {area_txt} 매물 문의드려요."]
    if is_rt or sale <= 0:
        lines.append(f"KB 시세는 없고 실거래 기준 추정가 {fmt_eok(sale)}으로 보고 있어요.")
    elif lease > 0:
        lines.append(f"KB 매매 {fmt_eok(sale)} · KB 전세 {fmt_eok(lease)} 기준으로 보고 있어요.")
    else:
        lines.append(f"KB 매매 {fmt_eok(sale)} 기준으로 보고 있어요.")
    if rt and rt.get("deal_amt"):
        extra = ""
        diff = rt.get("diff_avg")
        if (not is_rt) and diff is not None:
            try:
                df = float(diff)
            except (TypeError, ValueError):
                df = None
            if df is not None:
                if _imjang_rt_area_mismatch(item, rt):
                    kb_sale = int(rt.get("kb_sale") or 0)
                    if kb_sale > 0:
                        extra = f" · 해당 면적 KB {fmt_eok(kb_sale)} 대비 {df:+.1f}%"
                else:
                    extra = f" · KB 대비 {df:+.1f}%"
        area_prefix = (_imjang_rt_area_txt(rt) + " ") if ((not is_rt) and _imjang_rt_area_mismatch(item, rt)) else ""
        lines.append(f"최근 실거래는 {area_prefix}{fmt_eok(rt['deal_amt'])} ({rt.get('deal_date', '')}{extra}).")
    else:
        lines.append("최근 실거래는 아직 없어요.")
    for i, q in enumerate(IMJANG_REALTOR_QUESTIONS, 1):
        lines.append(f"{i}. {q}")
    lines.append("임장 가능한 시간대도 알려주세요. 감사합니다.")
    return "\n".join(lines)


def build_imjang_payload(item, dm=None):
    """상세 페이지에 심는 임장 준비팩 데이터(JSON 직렬화용). 기존 상세 페이지 수치와 같은 공식."""
    rep = item.get("rep") or {}
    if dm is None:
        dm = evaluate_decision_metrics(item)
    cid = str(item.get("cid") or "")
    is_rt = cid.startswith("RT_")
    try:
        sale = float(rep.get("sale_avg") or 0)
    except (TypeError, ValueError):
        sale = 0.0
    try:
        lease = float(rep.get("lease_avg") or 0)
    except (TypeError, ValueError):
        lease = 0.0
    try:
        area = float(rep.get("area") or 0)
    except (TypeError, ValueError):
        area = 0.0
    py = to_supply_pyeong(area)
    area_txt = (f"전용 {area:g}㎡" + (f" · 약 {py}평형" if py > 0 else "")) if area > 0 else "전용면적 정보 없음"
    try:
        hh = int(item.get("hh") or 0)
    except (TypeError, ValueError):
        hh = 0
    hh_txt = f"{hh:,}세대" if hh > 0 else "세대수 확인중"
    age, built_txt = _imjang_age(item)
    # 실부담·대출·월 원리금은 메인 앱과 같은 SSOT 공식(농특세·부가세 포함)으로 계산한다
    ssot = detail_real_cash_info(item, dm)
    ltv_amt = ssot["loan"]
    ltv_pct = ssot["ltv_pct"]
    live_total = ssot["real_cash"]
    monthly = ssot["monthly"]
    rt = item.get("rt")
    if rt and rt.get("deal_amt"):
        rt_mismatch = (not is_rt) and _imjang_rt_area_mismatch(item, rt)
        rt_parts = [fmt_eok(rt["deal_amt"])]
        if rt.get("deal_date"):
            rt_parts.append(str(rt["deal_date"]))
        try:
            df = float(rt["diff_avg"]) if rt.get("diff_avg") is not None else None
        except (TypeError, ValueError):
            df = None
        if (not is_rt) and df is not None:
            if rt_mismatch:
                kb_sale = int(rt.get("kb_sale") or 0)
                if kb_sale > 0:
                    rt_parts.append(f"해당 면적 KB {fmt_eok(kb_sale)} 대비 {df:+.1f}%")
                else:
                    rt_parts.append("대표 KB 매매는 다른 면적 기준")
            else:
                rt_parts.append(f"KB 대비 {df:+.1f}%")
        if rt_mismatch:
            rt_parts.insert(0, _imjang_rt_area_txt(rt))
        rt_txt = " · ".join(rt_parts)
    else:
        rt_txt = "최근 실거래 없음"
    try:
        j = float(item.get("j_ratio") or 0)
    except (TypeError, ValueError):
        j = 0.0
    j_txt = f"{item.get('j_ratio')}%" if j > 0 else "데이터 없음"
    checks = build_imjang_checks(item, dm, age=age, is_rt=is_rt, rt=rt)
    return {
        "cid": cid,
        "nm": str(item.get("nm") or ""),
        "loc": f"{item.get('sgg', '')} {item.get('emd', '')}".strip(),
        "area": area_txt,
        "hh": hh_txt,
        "built": built_txt,
        "saleLbl": "실거래 기준 추정" if is_rt else "KB 매매",
        "saleTxt": fmt_eok(sale),
        "leaseTxt": ("KB 전세 시세 없음" if is_rt else fmt_eok(lease)),
        "rtTxt": rt_txt,
        "jTxt": j_txt,
        "jWarn": j >= 80.0,
        "jRatio": float(j),
        "toheo": bool(dm["is_toheo"]),
        "score": int(dm["bargain_score"]),
        "saleMan": int(round(sale)),
        "liveMan": int(round(live_total)),
        "monthlyMan": int(monthly),
        "liveTxt": fmt_eok(live_total),
        "taxTxt": fmt_eok(ssot["tax_total"]),
        "feeTxt": fmt_eok(ssot["fee_total"]),
        "monthlyTxt": fmt_eok(monthly),
        "ltvPct": ltv_pct,
        "checks": [[t, d] for t, d in checks],
        "sms": build_imjang_sms(item, is_rt=is_rt),
    }


def render_imjang_mount_html(payload, css_ver, js_ver):
    """상세 페이지 하단 고정 CTA + 임장 시트 마운트 + 데이터/스크립트 태그."""
    raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    safe_json = raw.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    return (
        '<div class="imjang-cta-bar" id="imjangCtaBar">\n'
        '  <div class="imjang-cta-bar-in">\n'
        '    <button type="button" class="imjang-cta" id="imjangCta" aria-haspopup="dialog" aria-controls="imjangSheet" aria-expanded="false">\n'
        '      <span class="ij-cta-kicker" aria-hidden="true">임장</span>\n'
        '      <span class="ij-cta-copy"><strong>이 집, 임장 준비하기</strong><small>현장 체크 10개 · 중개사 문자 미리 쓰기</small></span>\n'
        '      <span class="ij-cta-arrow" aria-hidden="true">→</span>\n'
        '    </button>\n'
        '  </div>\n'
        '</div>\n'
        '<div id="imjangMount"></div>\n'
        f'<script id="imjangData" type="application/json">{safe_json}</script>\n'
        f'<script src="/imjang.js?v={js_ver}" defer></script>'
    )


def render_detail_html(item, title_extra="", nearby=None):
    """개별 단지 상세 페이지도 딥 네이비 + 골드·시안 프리미엄 리서치 카드 테마 적용"""
    rep = item["rep"]
    rt = item.get("rt")
    dm = evaluate_decision_metrics(item)
    is_rt_item = str(item.get("cid", "")).startswith("RT_")
    rt_area_tag = (" (" + _imjang_rt_area_txt(rt) + ")") if (rt and rt.get("deal_amt") and (not is_rt_item) and _imjang_rt_area_mismatch(item, rt)) else ""
    price_src_txt = "실거래 기준" if is_rt_item else "KB시세"
    jeonse_lbl_txt = "전세가율 (KB 전세 시세 없음)" if is_rt_item else f"전세가율 (KB 전세 {fmt_eok(rep['lease_avg'])})"
    hm_nm = _esc_html(item['nm'])
    hm_sgg = _esc_html(item['sgg'])
    hm_emd = _esc_html(item['emd'])
    hh_txt = f"{item['hh']:,}세대" if item['hh'] > 0 else "세대수 확인중"
    try:
        rep_area = float(rep.get("area") or 0)
    except (TypeError, ValueError):
        rep_area = 0.0
    rep_py = to_supply_pyeong(rep_area)
    area_title = f"전용 {rep_area:g}㎡" if rep_area > 0 else ""
    area_py_txt = (area_title + (f" (약 {rep_py}평형)" if rep_py > 0 else "")) if rep_area > 0 else ""
    if title_extra:
        title_geom = f"{str(title_extra).strip()} "
    elif area_title:
        title_geom = f"{area_title} "
    else:
        title_geom = ""
    # 실부담·대출·월 원리금은 메인 앱과 같은 SSOT 공식(detail_real_cash_info)으로 계산한다
    ssot = detail_real_cash_info(item, dm)
    ltv_amt = ssot["loan"]
    ltv_rate = ssot["ltv_pct"] / 100.0
    live_total = ssot["real_cash"]
    monthly_man = ssot["monthly"]
    monthly_txt = fmt_eok(monthly_man) if monthly_man > 0 else "데이터 없음"
    gap_total_txt = "토허제 · 갭투자 불가" if dm["is_toheo"] else (fmt_eok(item["gap_man"] + ssot["extra"]) if item["gap_man"] else "데이터 없음")
    j_ratio_txt = (f"{item['j_ratio']}%" if item['j_ratio'] > 0 else "데이터 없음")
    raw_title = (f"{item['nm']} ({item['sgg']} {item['emd']}) {title_geom}"
                 f"매매 {fmt_eok(rep['sale_avg'])} · 필요 현금 {fmt_eok(live_total)} · 실부담·대출·월 원리금 | 내집컷")
    title = _esc_html(raw_title)
    raw_desc = (f"{item['nm']} ({item['sgg']} {item['emd']}) {area_title + ' ' if area_title else ''}"
                f"매매 {fmt_eok(rep['sale_avg'])}. LTV {int(ltv_rate*100)}% 대출·취득세 반영 실거주 실부담(필요 현금) {fmt_eok(live_total)}, "
                f"월 원리금 {monthly_txt}(4.0%·30년). 전세가율 {j_ratio_txt} · 급매 {dm['bargain_score']}점. "
                f"내집컷에서 내 현금·연봉으로 이 집 등급을 10초 만에 확인하세요.")
    desc = _esc_html(raw_desc)
    canon_url = _apt_page_url(item['cid'])
    cta_url = _esc_html(build_detail_tier_cta_url(item, live_total))
    og_title = _esc_html(raw_title)
    og_desc = desc
    og_img = _esc_html(OG_IMAGE_URL)
    og_img_alt = _esc_html(f"{item['nm']} {item['sgg']} {item['emd']} 필요 현금·실부담 분석 · 내집컷")
    nearby_html = render_nearby_section(item, nearby) if nearby else ""
    _ij = imjang_assets()
    imjang_payload = build_imjang_payload(item, dm)
    imjang_html = render_imjang_mount_html(imjang_payload, _ij["css_ver"], _ij["js_ver"])

    return f"""<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
{_pwa_head_tags()}<title>{title}</title>
<meta name="description" content="{desc}">
<meta name="robots" content="index,follow,max-image-preview:large">
<link rel="canonical" href="{_esc_html(canon_url)}">
<meta property="og:type" content="article">
<meta property="og:site_name" content="{_esc_html(SITE_NAME)}">
<meta property="og:locale" content="ko_KR">
<meta property="og:title" content="{og_title}">
<meta property="og:description" content="{og_desc}">
<meta property="og:url" content="{_esc_html(canon_url)}">
<meta property="og:image" content="{og_img}">
<meta property="og:image:width" content="{OG_IMAGE_W}">
<meta property="og:image:height" content="{OG_IMAGE_H}">
<meta property="og:image:alt" content="{og_img_alt}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{og_title}">
<meta name="twitter:description" content="{og_desc}">
<meta name="twitter:image" content="{og_img}">
<link rel="stylesheet" href="/imjang.css?v={_ij['css_ver']}">
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Pretendard", "Malgun Gothic", sans-serif; background: #0B101E; color: #F8FAFC; font-size: 16px; line-height: 1.5; background-image: linear-gradient(rgba(255,255,255,0.025) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,0.025) 1px, transparent 1px); background-size: 28px 28px; }}
  .nav {{ background: #070B14; border-bottom: 1px solid #1E293B; padding: 14px 16px; display: flex; justify-content: space-between; align-items: center; }}
  .nav a {{ color: #F8FAFC; text-decoration: none; font-weight: 800; font-size: 14px; }}
  .nav .gold {{ color: #FBBF24; }}
  .wrap {{ max-width: 480px; margin: 16px auto; padding: 0 16px 128px; }}
  .card {{ background: rgba(17, 24, 39, 0.9); border-radius: 18px; padding: 20px; margin-bottom: 12px; border: 1px solid rgba(56,189,248,0.28); }}
  .card.gold-b {{ border-color: rgba(251,191,36,0.4); }}
  .eyebrow {{ font-size: 11.5px; font-weight: 800; color: #FBBF24; letter-spacing: 0.4px; margin-bottom: 4px; }}
  h1 {{ font-size: 23px; font-weight: 900; margin-bottom: 4px; color: #FFFFFF; }}
  .sub {{ font-size: 13px; color: #94A3B8; }}
  .prc {{ font-size: 25px; font-weight: 900; color: #38BDF8; margin: 12px 0 4px; }}
  .row {{ display: flex; justify-content: space-between; align-items: baseline; gap: 10px; padding: 11px 0; border-bottom: 1px solid rgba(255,255,255,0.07); font-size: 14px; color: #CBD5E1; }}
  .row span {{ min-width: 0; line-height: 1.45; word-break: keep-all; }}
  .row strong {{ flex: 0 0 auto; color: #FFFFFF; text-align: right; white-space: nowrap; }}
  .row.hl strong {{ color: #FBBF24; font-size: 16px; }}
  .row:last-child {{ border-bottom: none; }}
  .btn-main {{ display: block; width: 100%; text-align: center; background: rgba(255,255,255,0.04); color: #FBBF24; border: 1px solid rgba(251,191,36,0.38); font-weight: 800; font-size: 14px; padding: 13px; border-radius: 14px; text-decoration: none; margin-top: 14px; }}
  .cta-card {{ background: linear-gradient(135deg, rgba(251,191,36,0.15) 0%, rgba(17,24,39,0.94) 48%, rgba(11,16,30,0.96) 100%); border: 1px solid rgba(251,191,36,0.45); border-radius: 18px; padding: 16px; margin-bottom: 12px; box-shadow: 0 12px 26px rgba(6,10,20,0.28), inset 0 1px 0 rgba(255,244,214,0.12); }}
  .cta-eyebrow {{ font-size: 11px; font-weight: 900; color: #FBBF24; letter-spacing: 0.7px; margin-bottom: 6px; }}
  .cta-copy {{ font-size: 13px; color: #CBD5E1; line-height: 1.55; margin-bottom: 12px; word-break: keep-all; }}
  .cta-copy strong {{ color: #FBE7AC; font-weight: 900; }}
  .btn-cta {{ display: flex; align-items: center; justify-content: center; gap: 8px; width: 100%; min-height: 52px; text-align: center; background: linear-gradient(135deg, #F8E8BC 0%, #E8CA7C 48%, #D0A651 100%); color: #101A2E; font-weight: 900; font-size: 15px; line-height: 1.35; padding: 13px 12px; border-radius: 14px; text-decoration: none; box-shadow: inset 0 1px 0 rgba(255,255,255,0.55), 0 6px 16px rgba(208,166,81,0.28); word-break: keep-all; }}
  .btn-cta .arrow {{ flex: 0 0 auto; font-size: 16px; line-height: 1; }}
  .cta-note {{ margin-top: 8px; text-align: center; font-size: 10.5px; color: #8A96AA; line-height: 1.4; word-break: keep-all; }}
  .ltv-note {{ margin: -2px 2px 12px; font-size: 11px; color: #8A96AA; line-height: 1.55; word-break: keep-all; }}
  @media (max-width: 380px) {{ .btn-cta {{ font-size: 14px; padding: 12px 10px; }} .cta-card {{ padding: 14px; }} }}
{DETAIL_NEARBY_CSS}

</style>
</head>
<body>
<div class="nav">
  <a href="/">← 내집컷</a>
  <a href="{TELEGRAM_URL}" target="_blank" class="gold">08:30 알람 ›</a>
</div>
<div class="wrap">
  <div class="card gold-b">
    <div class="eyebrow">PREMIUM INSIGHT · 직노20퍼센트 RESEARCH</div>
    <h1>{hm_nm}</h1>
    <div class="sub">{hm_sgg} {hm_emd}{(' · ' + area_py_txt) if area_py_txt else ''} · {f"{item['hh']:,}세대" if item['hh'] > 0 else '세대수 확인중'} · {NOW_STR} {price_src_txt}</div>
    <div class="prc">매매 {fmt_eok(rep['sale_avg'])} <span style="font-size:15px;color:#FBBF24;">(급매 {dm['bargain_score']}점)</span></div>
  </div>
  <div class="cta-card">
    <div class="cta-eyebrow">TIER CHECK · 10초</div>
    <div class="cta-copy">이 집 실거주 필요 현금 <strong>{fmt_eok(live_total)}</strong> 기준으로 내 현금·연봉에 몇 등급인지 바로 확인하세요.</div>
    <a class="btn-cta" id="detailTierCta" href="{cta_url}"><span>내 현금·연봉으로 이 집 등급 체크 (10초)</span><span class="arrow" aria-hidden="true">→</span></a>
    <div class="cta-note">지역·필요 실부담 자동 입력 · 현금·연봉은 기기에만 저장</div>
  </div>
  <div class="card">
    <div class="row hl"><span>실거주 총 실부담 (LTV {int(ltv_rate*100)}%+부대비)</span><strong>{fmt_eok(live_total)}</strong></div>
    <div class="row"><span>월 원리금 (4.0%·30년)</span><strong>{monthly_txt}</strong></div>
    <div class="row"><span>갭투자 총 실부담 (갭+부대비)</span><strong>{gap_total_txt}</strong></div>
    <div class="row"><span>{jeonse_lbl_txt}</span><strong>{f"{item['j_ratio']}%" if item['j_ratio'] > 0 else "데이터 없음"}</strong></div>
    <div class="row"><span>최근 실거래{rt_area_tag}</span><strong>{f"{fmt_eok(rt['deal_amt'])} ({rt['deal_date']})" if (rt and rt.get('deal_amt')) else "최근 실거래 없음"}</strong></div>
  </div>
  <div class="ltv-note">LTV는 무주택·처분조건부 1주택 기준(수도권·규제지역 40%, 비규제 70%) 추정이에요. 생애최초는 지방 비규제 80%(최대 6억) · 수도권·규제지역 70%(시가별 6·4·2억 · 6개월 내 전입 의무)이고, 생애최초 우대가 유리할 때 자동 적용돼요(불리한 구간은 일반 기준). 내 조건으로 바꾸면 등급·대출한도가 바로 다시 계산됩니다.</div>
{nearby_html}  <a href="/?q={_esc_html(_url_quote(str(item['nm']), safe=''))}" class="btn-main">내 예산으로 다른 단지와 비교하기</a>
</div>
{imjang_html}
<script>if ("serviceWorker" in navigator) {{ navigator.serviceWorker.register("/sw.js").catch(function () {{}}); }}</script>
</body>
</html>"""

APP_JS_CODE = r'''
var ROWS = window.SEED_ROWS || [];
var ROW_MAP = new Map();
var DATA_DATE = window.DATA_DATE || "";
var isFullLoaded = false;
var isLiteLoaded = false;


if ("serviceWorker" in navigator) {
  navigator.serviceWorker.register("/sw.js").catch(function() {});
}


/* 크리스마스 시즌 테마: KST 2026-12-01 ~ 2026-12-25 23:59:59까지만 켜지고 12/26 00:00부터 자동 해제 */
var XMAS_SEASON_START_YMD = 20261201;
var XMAS_SEASON_END_YMD = 20261225;
function kstYmd(nowMs) {
  var kst = new Date((typeof nowMs === "number" ? nowMs : Date.now()) + 9 * 60 * 60 * 1000);
  return kst.getUTCFullYear() * 10000 + (kst.getUTCMonth() + 1) * 100 + kst.getUTCDate();
}
function isXmasSeason(nowMs) {
  var ymd = kstYmd(nowMs);
  return ymd >= XMAS_SEASON_START_YMD && ymd <= XMAS_SEASON_END_YMD;
}

/* 2027 정미년 새해 스킨: KST 2026-12-26 00:00 ~ 2027-01-07 23:59:59까지만 켜지고 1/8 00:00부터 자동 해제. ?ny2027=1 로 미리보기 강제 */
var NY2027_SEASON_START_YMD = 20261226;
var NY2027_SEASON_END_YMD = 20270107;
function isNY2027Season(nowMs) {
  var ymd = kstYmd(nowMs);
  return ymd >= NY2027_SEASON_START_YMD && ymd <= NY2027_SEASON_END_YMD;
}
function isNY2027Preview(search) {
  return /[?&]ny2027=1(&|$)/.test(String(search == null ? "" : search));
}
/* 시즌 클래스는 한 번만 붙이고 끝내지 않고, 지금 시각 기준으로 매번 다시 판정해 켜고 끈다.
   (12/25에 열어 둔 탭·PWA로 12/26에 돌아와도 크리스마스 배지가 남지 않고, 자정을 넘기면 새 시즌이 바로 켜진다) */
function applySeasonClasses(nowMs, search) {
  try {
    var ms = (typeof nowMs === "number") ? nowMs : Date.now();
    var s = (typeof search === "string") ? search : ((typeof location !== "undefined" && location && location.search) ? location.search : "");
    var body = (typeof document !== "undefined" && document && document.body) ? document.body : null;
    if (!body || !body.classList) return;
    body.classList.toggle("xmas-season", !!isXmasSeason(ms));
    body.classList.toggle("ny2027-season", !!(isNY2027Preview(s) || isNY2027Season(ms)));
  } catch (e) {}
}
(function() {
  applySeasonClasses(Date.now());
  try {
    if (typeof document !== "undefined" && document.addEventListener) {
      document.addEventListener("visibilitychange", function() { if (!document.hidden) applySeasonClasses(Date.now()); });
    }
    if (typeof window !== "undefined" && window.addEventListener) {
      window.addEventListener("pageshow", function() { applySeasonClasses(Date.now()); });
      window.addEventListener("focus", function() { applySeasonClasses(Date.now()); });
    }
  } catch (e) {}
  try { setInterval(function() { applySeasonClasses(Date.now()); }, 60000); } catch (e) {}
})();

var deferredPrompt = null;
var PWA_BANNER_DISMISS_KEY = "apt_pwa_install_dismissed_v1";
var PWA_KAKAO_AUTO_KEY = "apt_pwa_kakao_auto_ext_v1";
var PWA_NON_SAFARI_RE = /CriOS|FxiOS|EdgiOS|OPiOS|KAKAOTALK|Instagram|FBAN|FBAV|NAVER|Threads|Barcelona/i;
var PWA_INAPP_RE = /KAKAOTALK|KAKAOSTORY|Instagram|FBAN|FBAV|FB_IAB|FBIOS|NAVER\(|NAVER|Threads|Barcelona|Line\/|DaumApps|Snapchat|musical_ly/i;
/* 인앱 브라우저 감지 표: 순서대로 첫 매치를 쓰며, Threads(Barcelona)를 Instagram보다 먼저 본다. */
var PWA_INAPP_APPS = [
  { key: "kakaotalk", name: "카카오톡", re: /KAKAOTALK/i },
  { key: "kakaostory", name: "카카오스토리", re: /KAKAOSTORY/i },
  { key: "threads", name: "스레드", re: /Barcelona|Threads/i },
  { key: "instagram", name: "인스타그램", re: /Instagram/i },
  { key: "facebook", name: "페이스북", re: /FBAN|FBAV|FB_IAB|FBIOS/i },
  { key: "naver", name: "네이버", re: /NAVER\(|NAVER/i },
  { key: "line", name: "라인", re: /Line\//i },
  { key: "daum", name: "다음", re: /DaumApps/i },
  { key: "snapchat", name: "스냅챗", re: /Snapchat/i },
  { key: "tiktok", name: "틱톡", re: /musical_ly|TikTok/i }
];

function isStandaloneApp() {
  try {
    if (window.matchMedia && window.matchMedia("(display-mode: standalone)").matches) return true;
  } catch (e) {}
  return window.navigator.standalone === true;
}
function isIosDevice() {
  var ua = navigator.userAgent || "";
  return /iPad|iPhone|iPod/.test(ua) || (/Macintosh/.test(ua) && navigator.maxTouchPoints > 1);
}
function isAndroidDevice() {
  return /Android/i.test(navigator.userAgent || "");
}
function detectInAppBrowser(ua) {
  var s = typeof ua === "string" ? ua : (navigator.userAgent || "");
  for (var i = 0; i < PWA_INAPP_APPS.length; i++) {
    if (PWA_INAPP_APPS[i].re.test(s)) return { key: PWA_INAPP_APPS[i].key, name: PWA_INAPP_APPS[i].name };
  }
  return null;
}
function isInAppBrowser() {
  return !!detectInAppBrowser();
}
function isIosSafariBrowser() {
  var ua = navigator.userAgent || "";
  if (!isIosDevice()) return false;
  return /Safari/.test(ua) && !PWA_NON_SAFARI_RE.test(ua);
}
function pwaSearchHasNoExt() {
  try { return /[?&]no_ext(=1)?(&|$)/.test(location.search || ""); } catch (e) { return false; }
}
function buildKakaoExternalUrl(href) {
  return "kakaotalk://web/openExternal?url=" + encodeURIComponent(href);
}
function buildAndroidChromeIntentUrl(href) {
  var rest = "";
  try {
    var u = new URL(href);
    rest = u.host + u.pathname + u.search;
  } catch (e) {
    rest = String(href || "").replace(/^https?:\/\//i, "").split("#")[0];
  }
  return "intent://" + rest + "#Intent;scheme=https;package=com.android.chrome;end";
}
/* 카카오톡 인앱은 최초 진입 시 1회만 외부 브라우저 자동 전환을 시도한다.
 * - sessionStorage 로 1회 제한(차단·복귀 시 무한 루프 방지), ?no_ext=1 우회 플래그면 건너뛴다.
 * - 그 밖의 인앱(스레드·인스타·네이버 등)은 자동 리다이렉트하지 않고 배너 버튼으로만 연다. */
function maybeAutoOpenKakaoExternal() {
  var info = detectInAppBrowser();
  if (!info || info.key !== "kakaotalk") return false;
  if (isStandaloneApp()) return false;
  if (pwaSearchHasNoExt()) return false;
  var tried = false;
  try { tried = sessionStorage.getItem(PWA_KAKAO_AUTO_KEY) === "1"; } catch (e) {}
  if (tried) return false;
  try { sessionStorage.setItem(PWA_KAKAO_AUTO_KEY, "1"); } catch (e) {}
  try { location.href = buildKakaoExternalUrl(location.href); } catch (e) {}
  return true;
}
function openInAppExternal() {
  var info = detectInAppBrowser();
  if (!info) return;
  if (info.key === "kakaotalk") {
    try { location.href = buildKakaoExternalUrl(location.href); } catch (e) {}
    return;
  }
  if (isAndroidDevice()) {
    try { location.href = buildAndroidChromeIntentUrl(location.href); } catch (e) {}
  }
}
function copyInAppLink(btn) {
  var href = location.href;
  var label = btn ? (btn.getAttribute("data-label") || btn.innerText || "링크 복사") : "링크 복사";
  if (btn) btn.setAttribute("data-label", label);
  var handle = function(ok) {
    try {
      if (typeof showAppToast === "function") {
        showAppToast(ok ? "링크가 복사됐어요. 브라우저 주소창에 붙여넣어 열어 주세요" : "링크를 복사하지 못했어요. 주소창의 주소를 길게 눌러 복사해 주세요");
      }
    } catch (e) {}
    if (btn) {
      btn.innerText = ok ? "복사됨!" : "복사 실패";
      setTimeout(function() { btn.innerText = label; }, 1800);
    }
  };
  try {
    var pr = copyTextToClipboard(href);
    if (pr && typeof pr.then === "function") { pr.then(handle); return; }
    handle(true);
  } catch (e) {
    handle(copyTextFallback(href));
  }
}
function pwaBannerIsDismissed() {
  try { return localStorage.getItem(PWA_BANNER_DISMISS_KEY) === "1"; } catch (e) { return false; }
}
function hidePwaBanner() {
  var el = document.getElementById("pwaInstallBanner");
  if (el) el.classList.remove("show");
}
function hasSavedCondition() {
  try { return !!localStorage.getItem("jikno_saved_condition"); } catch (e) { return false; }
}
/* 인앱 브라우저 전용 배너: 앱 이름·플랫폼별 안내와 버튼(외부 브라우저로 열기 / 크롬으로 열기 / 링크 복사) */
function showInAppBanner() {
  var el = document.getElementById("pwaInstallBanner");
  if (!el) return;
  if (isStandaloneApp() || pwaBannerIsDismissed()) { hidePwaBanner(); return; }
  var info = detectInAppBrowser();
  var appName = info ? info.name : "인앱 브라우저";
  var isKakao = !!(info && info.key === "kakaotalk");
  var isIos = isIosDevice();
  var isAndroid = isAndroidDevice();
  var titleEl = document.getElementById("pwaInAppTitle");
  var subEl = document.getElementById("pwaInAppSub");
  var openBtn = document.getElementById("pwaInAppOpenBtn");
  var copyBtn = document.getElementById("pwaInAppCopyBtn");
  if (titleEl) titleEl.innerText = "지금 " + appName + " 안에서 열려 있어요";
  if (subEl) {
    if (isIos && !isKakao) {
      subEl.innerText = "외부 브라우저(사파리)로 열어야 앱으로 설치돼요. 우측 하단/상단 메뉴(···) → Safari로 열기 → 공유 → 홈 화면에 추가";
    } else if (isIos) {
      subEl.innerText = "외부 브라우저(사파리·크롬)로 열어야 앱으로 설치돼요. 안 열리면 우측 메뉴(···) → Safari로 열기";
    } else {
      subEl.innerText = "외부 브라우저(크롬·삼성 인터넷·사파리)로 열어야 앱으로 설치돼요.";
    }
  }
  if (openBtn) {
    if ((isIos && !isKakao) || (!isIos && !isAndroid)) {
      openBtn.style.display = "none";
    } else {
      openBtn.style.display = "";
      openBtn.innerText = isKakao ? "외부 브라우저로 열기" : "크롬으로 열기";
    }
  }
  if (copyBtn) copyBtn.style.display = "";
  var defBox = document.getElementById("pwaBannerDefault");
  var inBox = document.getElementById("pwaInAppBox");
  if (defBox) defBox.style.display = "none";
  if (inBox) inBox.style.display = "flex";
  el.classList.add("show");
  el.classList.add("is-inapp");
}
function showPwaBanner(kind) {
  var el = document.getElementById("pwaInstallBanner");
  if (!el) return;
  if (kind === "inapp" || isInAppBrowser()) { showInAppBanner(); return; }
  if (isStandaloneApp() || pwaBannerIsDismissed() || !hasSavedCondition()) { hidePwaBanner(); return; }
  var txt = document.getElementById("pwaBannerTxt");
  var btn = document.getElementById("pwaBannerBtn");
  if (kind === "ios") {
    if (txt) txt.innerText = "공유(□↑) → 홈 화면에 추가";
    if (btn) { btn.innerText = "방법 보기"; btn.style.display = ""; }
  } else if (kind === "guide") {
    if (txt) txt.innerText = "홈 화면에 앱처럼 설치";
    if (btn) { btn.innerText = "방법 보기"; btn.style.display = ""; }
  } else {
    if (txt) txt.innerText = "홈 화면에 앱처럼 설치";
    if (btn) { btn.innerText = "설치"; btn.style.display = ""; }
  }
  var defBox = document.getElementById("pwaBannerDefault");
  var inBox = document.getElementById("pwaInAppBox");
  if (defBox) defBox.style.display = "";
  if (inBox) inBox.style.display = "none";
  el.classList.remove("is-inapp");
  el.classList.add("show");
}
function dismissPwaBanner() {
  try { localStorage.setItem(PWA_BANNER_DISMISS_KEY, "1"); } catch (e) {}
  hidePwaBanner();
}
function activatePwaBanner() {
  if (deferredPrompt) {
    triggerInstallPrompt();
  } else {
    openInstallGuide();
  }
}
window.addEventListener("beforeinstallprompt", function(e) {
  e.preventDefault();
  deferredPrompt = e;
  showPwaBanner("prompt");
});
window.addEventListener("appinstalled", function() {
  try { localStorage.setItem(PWA_BANNER_DISMISS_KEY, "1"); } catch (e) {}
  hidePwaBanner();
  closeInstallGuide();
});
if (isStandaloneApp()) {
  document.body.classList.add("is-standalone");
} else if (isInAppBrowser()) {
  showPwaBanner("inapp");
  maybeAutoOpenKakaoExternal();
} else if (isIosSafariBrowser()) {
  showPwaBanner("ios");
} else if (isIosDevice() || isAndroidDevice()) {
  showPwaBanner("guide");
}

var PWA_GUIDE_ICONS = {
  share: '<svg viewBox="0 0 24 24"><path d="M12 15V4"/><path d="M8 8l4-4 4 4"/><path d="M6 11v7a2 2 0 0 0 2 2h8a2 2 0 0 0 2-2v-7"/></svg>',
  plus: '<svg viewBox="0 0 24 24"><path d="M12 5v14"/><path d="M5 12h14"/></svg>',
  dots: '<svg viewBox="0 0 24 24"><circle cx="12" cy="5" r="1.6"/><circle cx="12" cy="12" r="1.6"/><circle cx="12" cy="19" r="1.6"/></svg>',
  safari: '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/><path d="M15.6 8.4l-2.1 5.1-5.1 2.1 2.1-5.1z"/></svg>',
  browser: '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/><path d="M3 12h18"/><path d="M12 3c3 3.2 3 14.8 0 18"/><path d="M12 3c-3 3.2-3 14.8 0 18"/></svg>',
  home: '<svg viewBox="0 0 24 24"><path d="M4 11l8-7 8 7"/><path d="M6 10v9a1 1 0 0 0 1 1h10a1 1 0 0 0 1-1v-9"/></svg>'
};
var PWA_GUIDE_CONTENT = {
  "ios-safari": {
    eyebrow: "SAFARI · HOME SCREEN",
    title: "홈 화면에 앱처럼 추가하기",
    notice: "",
    steps: [
      { ico: "share", title: "화면 하단 공유(□↑) 탭", desc: "Safari 하단 가운데의 공유 버튼을 누르세요." },
      { ico: "plus", title: "홈 화면에 추가 선택", desc: "메뉴를 아래로 내려 [홈 화면에 추가]를 탭하세요." },
      { ico: "home", title: "우측 상단 추가 탭", desc: "오른쪽 위 [추가]를 누르면 홈 화면에 아이콘이 생겨요." }
    ]
  },
  "ios-inapp": {
    eyebrow: "IN-APP BROWSER · SAFARI",
    title: "먼저 Safari로 열어주세요",
    notice: "",
    steps: [
      { ico: "dots", title: "우측 하단/상단 메뉴(···) 탭", desc: "지금 화면의 메뉴(···)나 공유 버튼을 누르세요." },
      { ico: "safari", title: "Safari로 열기 선택", desc: "메뉴에서 [Safari로 열기]를 탭하세요." },
      { ico: "share", title: "공유(□↑) → 홈 화면에 추가", desc: "Safari가 열리면 공유 버튼 → [홈 화면에 추가] 순서로 탭하세요." }
    ]
  },
  "android-inapp": {
    eyebrow: "IN-APP BROWSER · EXTERNAL",
    title: "먼저 외부 브라우저로 열어주세요",
    notice: "",
    steps: [
      { ico: "browser", title: "아래 버튼으로 외부 브라우저 열기", desc: "열리지 않으면 [링크 복사] 후 크롬 주소창에 붙여넣어 열어 주세요." },
      { ico: "dots", title: "우측 상단 메뉴(⋮) 탭", desc: "Chrome은 ⋮, 삼성 인터넷은 ☰ 버튼이에요." },
      { ico: "plus", title: "홈 화면에 추가 선택", desc: "Chrome은 [홈 화면에 추가], 삼성 인터넷은 메뉴(≡) → [현재 페이지 추가] → [홈 화면 / 앱 설치]를 탭하세요." }
    ]
  },
  "android": {
    eyebrow: "CHROME · SAMSUNG INTERNET",
    title: "홈 화면에 앱처럼 추가하기",
    notice: "",
    steps: [
      { ico: "browser", title: "Chrome 또는 삼성 인터넷에서 열기", desc: "크롬·삼성 인터넷·사파리 같은 기본 브라우저에서 열어 주세요." },
      { ico: "dots", title: "우측 상단 메뉴(⋮) 탭", desc: "Chrome은 ⋮, 삼성 인터넷은 ≡ 버튼이에요." },
      { ico: "plus", title: "홈 화면에 추가 선택", desc: "Chrome은 [홈 화면에 추가], 삼성 인터넷은 메뉴(≡) → [현재 페이지 추가] → [홈 화면 / 앱 설치]를 탭하세요." }
    ]
  },
  "desktop": {
    eyebrow: "BROWSER · APP INSTALL",
    title: "앱처럼 설치하기",
    notice: "",
    steps: [
      { ico: "browser", title: "주소창 오른쪽 설치 아이콘 탭", desc: "Chrome·Edge 주소창 오른쪽의 설치 아이콘(모니터↓)을 누르세요." },
      { ico: "plus", title: "설치 선택", desc: "열린 창에서 [설치]를 클릭하세요." },
      { ico: "home", title: "앱처럼 새 창에서 열기", desc: "바탕화면·시작 메뉴에 내집컷 아이콘이 생겨요." }
    ]
  }
};
function pwaGuideMode() {
  var ua = navigator.userAgent || "";
  var inapp = detectInAppBrowser();
  if (isIosDevice()) return inapp ? "ios-inapp" : "ios-safari";
  if (/Android/i.test(ua)) return inapp ? "android-inapp" : "android";
  return "desktop";
}
function renderPwaGuide(mode) {
  var content = PWA_GUIDE_CONTENT[mode] || PWA_GUIDE_CONTENT["desktop"];
  var info = detectInAppBrowser();
  var appName = info ? info.name : "인앱 브라우저";
  var isKakao = !!(info && info.key === "kakaotalk");
  var eyebrowEl = document.getElementById("pwaGuideEyebrow");
  var titleEl = document.getElementById("pwaGuideTitle");
  var noticeEl = document.getElementById("pwaGuideNotice");
  var stepsEl = document.getElementById("pwaGuideSteps");
  var actionsEl = document.getElementById("pwaGuideActions");
  if (eyebrowEl) eyebrowEl.innerText = content.eyebrow;
  if (titleEl) titleEl.innerText = content.title;
  var noticeText = content.notice || "";
  if (mode === "ios-inapp" && info) {
    noticeText = "지금 " + appName + " 안에서 열려 있어요. 외부 브라우저(사파리)로 열어야 앱으로 설치돼요. 우측 하단/상단 메뉴(···) → Safari로 열기 → 공유 → 홈 화면에 추가";
  }
  if (mode === "android-inapp" && info) {
    noticeText = "지금 " + appName + " 안에서 열려 있어요. 외부 브라우저(크롬·삼성 인터넷)로 열어야 앱으로 설치돼요.";
  }
  if (mode === "android" && info) {
    noticeText = "지금은 인앱 브라우저예요. Chrome 또는 삼성 인터넷으로 연 뒤 설치해 주세요.";
  }
  var steps = content.steps;
  if (mode === "android-inapp") {
    if (titleEl) titleEl.innerText = isKakao ? "먼저 외부 브라우저로 열어주세요" : "먼저 크롬으로 열어주세요";
    steps = [
      isKakao
        ? { ico: "browser", title: "외부 브라우저로 열기 버튼 탭", desc: "카카오톡 밖 크롬·기본 브라우저로 바로 열려요." }
        : { ico: "browser", title: "크롬으로 열기 버튼 탭", desc: "열리지 않으면 [링크 복사] 후 크롬 주소창에 붙여넣어 열어 주세요." },
      content.steps[1],
      content.steps[2]
    ];
  }
  if (noticeEl) {
    noticeEl.innerText = noticeText;
    if (noticeText) noticeEl.classList.add("show");
    else noticeEl.classList.remove("show");
  }
  if (stepsEl) {
    var html = "";
    for (var i = 0; i < steps.length; i++) {
      var st = steps[i];
      html += '<li class="pwa-step">' +
        '<span class="pwa-step-num">' + (i + 1) + '</span>' +
        '<span class="pwa-step-body"><span class="pwa-step-title">' + st.title + '</span>' +
        '<span class="pwa-step-desc">' + st.desc + '</span></span>' +
        '<span class="pwa-step-ico">' + (PWA_GUIDE_ICONS[st.ico] || "") + '</span>' +
        '</li>';
    }
    stepsEl.innerHTML = html;
  }
  if (actionsEl) {
    var actHtml = "";
    if (info) {
      if (isKakao || isAndroidDevice()) {
        actHtml += '<button type="button" class="pwa-guide-action" id="pwaGuideOpenBtn" onclick="openInAppExternal()">' +
          (isKakao ? "외부 브라우저로 열기" : "크롬으로 열기") + '</button>';
      }
      actHtml += '<button type="button" class="pwa-guide-action secondary" id="pwaGuideCopyBtn" onclick="copyInAppLink(this)">링크 복사</button>';
    }
    actionsEl.innerHTML = actHtml;
  }
}
function openGuideModal() {
  if (isStandaloneApp()) return;
  renderPwaGuide(pwaGuideMode());
  var modal = document.getElementById("installModal");
  if (modal) {
    modal.classList.add("open");
    modal.scrollTop = 0;
    document.body.classList.add("pwa-guide-open");
  }
}
function openInstallGuide() {
  if (isStandaloneApp()) return;
  if (deferredPrompt) { triggerInstallPrompt(); return; }
  openGuideModal();
}
function closeInstallGuide() {
  var modal = document.getElementById("installModal");
  if (modal) modal.classList.remove("open");
  document.body.classList.remove("pwa-guide-open");
}
function triggerInstallPrompt() {
  if (!deferredPrompt) { openGuideModal(); return; }
  deferredPrompt.prompt();
  deferredPrompt.userChoice.then(function(choice) {
    var accepted = choice && choice.outcome === "accepted";
    deferredPrompt = null;
    if (accepted) {
      try { localStorage.setItem(PWA_BANNER_DISMISS_KEY, "1"); } catch (e) {}
      hidePwaBanner();
    }
    closeInstallGuide();
  }).catch(function() {
    deferredPrompt = null;
    closeInstallGuide();
  });
}
document.addEventListener("keydown", function(e) {
  if (e.key === "Escape" || e.keyCode === 27) {
    var modal = document.getElementById("installModal");
    if (modal && modal.classList.contains("open")) closeInstallGuide();
  }
});

var curView = "FILTER";
var curMode = "LIVE";
var curRegion = "ALL";
var curCash = 20000; // 디폴트 효과: 가장 흔한 조건(현금 2억 · 연봉 6천 · 전국)을 미리 채운 상태로 시작
var curHouses = 1;
var curFirstHome = 0; // 1이면 생애최초 무주택 구입 (houses는 1로 고정)
var curIncome = 6000;
var curNetMonthly = 0;
var curGoal = "MAX";
var showLimit = 25;
var currentSheetCid = null;
var currentSheetRow = null;
var currentSheetTypeIdx = -1;
var curHh300 = true;
var curFilterCollapsed = false;
var landingFocusPending = false; // 쿼리 조건 유입: data-lite 로딩 후 첫 렌더에서 결과로 한 번만 스크롤·포커스
var needsOwnConditionLanding = false; // cash·inc 없는 share·tax 유입: 대표 프리셋 + "내 조건 10초 비교하기" 안내
var pristineLanding = false; // cash·inc 없는 share·tax 유입 첫 화면: 사용자가 조건을 만지기 전에는 기본 조건을 저장·주소창에 써 넣지 않는다
var compareList = [];

function saveV2aAreaBands(curB) {
  // V2A 홈·서브 화면 전용: 평형대 선택만 저장 상태(jikno_filter_state.areaB)와 주소창 ?ar= 에 남긴다.
  // 조건 전체를 쓰지 않는다 — 주소창에 cash·inc 등이 실리면 새로고침 때 첫 화면(V2A)이 결과 화면으로 바뀐다.
  // 바뀐 게 없으면 아무것도 쓰지 않는다 — 첫 방문 V2A 홈에 빈 저장 상태가 생기지 않게.
  try {
    var prev = null;
    try { prev = JSON.parse(localStorage.getItem("jikno_filter_state") || "null"); } catch (e0) { prev = null; }
    if (!prev || typeof prev !== "object" || Object.prototype.toString.call(prev) === "[object Array]") prev = null;
    var prevB = (prev && Object.prototype.toString.call(prev.areaB) === "[object Array]") ? prev.areaB.map(function(x) { return String(x).toUpperCase(); }) : null;
    if (!prevB && !curB.length) return;
    if (prevB && prevB.join(",") === curB.join(",")) return;
    var st = prev || {};
    st.areaB = curB.slice();
    localStorage.setItem("jikno_filter_state", JSON.stringify(st));
    var params = new URLSearchParams(location.search);
    if (curB.length) params.set("ar", curB.join(",")); else params.delete("ar");
    var qs = params.toString();
    history.replaceState(null, "", qs ? ("?" + qs) : (location.pathname + location.hash));
  } catch (e) {}
}
function saveFilterState() {
  try {
    // 무입력 share·tax 랜딩 첫 화면: 사용자가 조건을 건드리기 전에는 저장 조건도 주소창도 기본값으로 채우지 않는다.
    // (주소창이 기본 조건 cash·inc로 덮이면 새로고침·북마크·주소 복사 때 자동 결과 랜딩으로 바뀌고 안내가 사라진다)
    if (typeof pristineLanding !== "undefined" && pristineLanding) return;
    // V2A 홈(첫화면)이 떠 있는 동안에는 기본 조건으로 주소창·저장 조건을 덮어쓰지 않는다 (새로고침해도 홈 유지)
    // 다만 평형대 선택은 결과·검색·관심 단지와 다음 방문에도 이어지도록 areaB·ar 만 따로 남긴다.
    if (typeof v2aHomeActive === "function" && v2aHomeActive()) {
      saveV2aAreaBands((typeof curAreaB !== "undefined" && curAreaB) ? curAreaB.slice() : []);
      return;
    }
    var st = { mode: curMode, reg: curRegion, cash: curCash, goal: curGoal, inc: curIncome, net: curNetMonthly, houses: curHouses, first: curFirstHome ? 1 : 0, hh300: curHh300 ? 1 : 0, sggs: (typeof curSggs !== "undefined" && curSggs) ? curSggs.slice() : [], areaB: (typeof curAreaB !== "undefined" && curAreaB) ? curAreaB.slice() : [] };
    localStorage.setItem("jikno_filter_state", JSON.stringify(st));
    var params = new URLSearchParams(location.search);
    params.set("mode", curMode);
    params.set("reg", curRegion);
    if (typeof curSggs !== "undefined" && curSggs && curSggs.length) params.set("sggs", curSggs.join(","));
    else params.delete("sggs");
    if (typeof curAreaB !== "undefined" && curAreaB && curAreaB.length) params.set("ar", curAreaB.join(","));
    else params.delete("ar");
    params.set("cash", String(curCash));
    params.set("goal", curGoal);
    params.set("houses", String(curHouses));
    if (curFirstHome) params.set("first", "1"); else params.delete("first");
    params.set("hh300", curHh300 ? "1" : "0");
    if (curIncome > 0) params.set("inc", String(curIncome));
    if (curNetMonthly > 0) params.set("net", String(curNetMonthly));
    else params.delete("net");
    var kwVal = document.getElementById("qInput") ? document.getElementById("qInput").value.trim() : "";
    if (kwVal) params.set("q", kwVal);
    else params.delete("q");
    history.replaceState(null, "", "?" + params.toString());
  } catch (e) {}
}

function restoreFilterState() {
  try {
    var params = new URLSearchParams(location.search);
    var saved = JSON.parse(localStorage.getItem("jikno_filter_state") || "{}");
    var rawMode = params.get("mode") || saved.mode || "LIVE";
    curMode = rawMode === "GAP" ? "GAP" : "LIVE";
    var rawReg = params.get("reg") || saved.reg || "ALL";
    if (typeof canonicalRegion === "function") {
      rawReg = canonicalRegion(rawReg);
    } else if (["ALL", "SEOUL", "METRO", "BUSAN", "DAEGU", "DAEJEON", "GWANGJU", "ULSAN", "LOCAL", "GYEONGGI", "INCHEON"].indexOf(rawReg) === -1) {
      rawReg = "ALL";
    }
    curRegion = rawReg;
    // 43행: 시·군·구 다중 선택 복원 — URL 에 reg 만 명시되고 sggs 가 없으면 저장 sggs 는 이어받지 않는다
    var rawSggs = params.get("sggs");
    if (rawSggs === null) rawSggs = (params.get("reg") !== null) ? "" : (saved.sggs || "");
    if (Object.prototype.toString.call(rawSggs) === "[object Array]") rawSggs = rawSggs.join(",");
    var __sggParsed = [];
    String(rawSggs || "").split(",").forEach(function(sg) {
      sg = String(sg || "").replace(/[<>"'`]/g, "").trim().slice(0, 24);
      if (sg && __sggParsed.indexOf(sg) === -1 && __sggParsed.length < 80) __sggParsed.push(sg);
    });
    curSggs = __sggParsed.sort();
    // 평형대 구간(칩) — URL ?ar=S,G 우선, 주소에 조건(mode·reg·cash 등)이 명시돼 있고 ar 가 없으면 저장값을 이어받지 않는다(공유 링크에는 평형대를 담지 않는다)
    var rawAr = params.get("ar");
    if (rawAr === null) rawAr = (params.get("mode") !== null || params.get("reg") !== null || params.get("cash") !== null) ? "" : (saved.areaB || "");
    curAreaB = (typeof parseAreaBands === "function") ? parseAreaBands(rawAr) : [];
    // URL 쿼리가 명시돼 있으면 localStorage 저장 조건보다 우선 적용한다 (cash=0도 그대로 인정)
    var cashRaw = params.get("cash");
    if (cashRaw === null || cashRaw === "") cashRaw = (saved.cash !== undefined && saved.cash !== null) ? String(saved.cash) : "20000";
    var pCash = parseInt(cashRaw, 10);
    curCash = (isNaN(pCash) || pCash < 0) ? 20000 : pCash;
    var rawGoal = params.get("goal") || saved.goal || "MAX";
    curGoal = (["MAX", "REBOUND", "BARGAIN", "SURGE", "SAFE", "NEWBIG"].indexOf(rawGoal) === -1) ? "MAX" : rawGoal;
    var incRaw = params.get("inc");
    if (incRaw === null) incRaw = (saved.inc !== undefined && saved.inc !== null) ? String(saved.inc) : "6000";
    var pInc = parseInt(incRaw, 10);
    if (!isNaN(pInc) && pInc >= 0) curIncome = pInc;
    var pNet = parseInt(params.get("net") || saved.net || "0", 10);
    if (!isNaN(pNet) && pNet >= 0) curNetMonthly = pNet;
    var housesRaw = params.get("houses");
    if (housesRaw === null || housesRaw === "") housesRaw = (saved.houses !== undefined && saved.houses !== null) ? String(saved.houses) : "1";
    var pHouses = parseInt(housesRaw, 10);
    if (isNaN(pHouses) || pHouses < 1 || pHouses > 4) pHouses = 1;
    curHouses = pHouses;
    var pFirst = params.get("first");
    if (pFirst === null || pFirst === undefined) pFirst = saved.first;
    curFirstHome = (pFirst === 1 || pFirst === true || pFirst === "1" || pFirst === "true") ? 1 : 0;
    if (curFirstHome) curHouses = 1;
    var pHh300 = params.get("hh300");
    if (pHh300 === null) pHh300 = saved.hh300;
    curHh300 = (pHh300 === null || pHh300 === undefined || pHh300 === "") ? true : (String(pHh300) !== "0" && String(pHh300) !== "false");

    document.getElementById("m-LIVE").classList.toggle("active", curMode === "LIVE");
    document.getElementById("m-GAP").classList.toggle("active", curMode === "GAP");
    var __regCodes = (typeof parseRegionCodes === "function") ? parseRegionCodes(curRegion) : [];
    var __regOn = __regCodes.length ? __regCodes : ["ALL"];
    document.querySelectorAll(".reg-btn").forEach(function(el) {
      var __r = el.getAttribute("data-r");
      el.classList.toggle("active", (__r === "ALL") ? __regOn.indexOf("ALL") !== -1 : __regOn.indexOf(__r) !== -1);
    });
    document.querySelectorAll(".goal-btn").forEach(function(el) {
      el.classList.toggle("active", el.getAttribute("data-g") === curGoal);
    });
    document.querySelectorAll(".house-btn").forEach(function(el) {
      el.classList.toggle("active", parseInt(el.getAttribute("data-h"), 10) === curHouses);
    });
    syncFirstHomeBtn();
    document.querySelectorAll(".inc-btn").forEach(function(el) {
      el.classList.toggle("active", parseInt(el.getAttribute("data-inc"), 10) === curIncome);
    });
    syncHh300Btn();

    var presets = [10000, 20000, 30000, 50000, 100000];
    if (presets.indexOf(curCash) !== -1) {
      document.querySelectorAll(".bud-btn").forEach(function(el) {
        if (el.getAttribute("data-v") == null) return;
        el.classList.toggle("active", parseInt(el.getAttribute("data-v"), 10) === curCash);
      });
      document.getElementById("btnCustomCash").classList.remove("active");
      document.getElementById("customCashWrap").style.display = "none";
    } else {
      document.querySelectorAll(".bud-btn").forEach(function(el) { if (el.getAttribute("data-v") != null) el.classList.remove("active"); });
      document.getElementById("btnCustomCash").classList.add("active");
      document.getElementById("customCashWrap").style.display = "block";
    }
    document.getElementById("cashNum").value = curCash;
    document.getElementById("cashRange").value = clampCashValue(curCash);
    document.getElementById("customCashLabel").innerText = fmtEok(curCash);
    try { if (typeof renderRegionPicker === "function") renderRegionPicker(); } catch (e3) {}
  } catch (e) {}
}

/* ── 공유용 조건 딥링크 · 클립보드 복사 · Web Share · 토스트 ── */
var appToastTimer = null;
function showAppToast(msg, kind) {
  var el = document.getElementById("appToast");
  if (!el) return;
  el.textContent = msg || "";
  try { if (el.classList) el.classList.toggle("is-err", kind === "err"); } catch (e) {}
  el.classList.add("show");
  if (appToastTimer) clearTimeout(appToastTimer);
  appToastTimer = setTimeout(function() { el.classList.remove("show"); }, 3600);
}

/* ── 건의하기 모달 · /api/feedback 전송 ── */
var fbSending = false;
var fbCategory = "feature";

function setFeedbackCategory(cat) {
  if (cat !== "feature" && cat !== "data" && cat !== "other") return;
  fbCategory = cat;
  syncFeedbackCategory();
}

function syncFeedbackCategory() {
  document.querySelectorAll("[data-fb-cat]").forEach(function(el) {
    var on = el.getAttribute("data-fb-cat") === fbCategory;
    el.classList.toggle("active", on);
    el.setAttribute("aria-pressed", on ? "true" : "false");
  });
}

function updateFeedbackCount() {
  var ta = document.getElementById("fbContent");
  var cnt = document.getElementById("fbCount");
  if (!ta || !cnt) return;
  var n = ta.value.length;
  cnt.textContent = n + " / 500";
  cnt.classList.toggle("over", n > 500);
  cnt.classList.toggle("ok", n >= 2 && n <= 500);
}

function buildFeedbackContext() {
  var parts = [];
  try {
    if (typeof buildFilterSummary === "function") parts.push("조건: " + buildFilterSummary());
  } catch (e) {}
  try {
    var sb = document.getElementById("sheetBackdrop");
    if (currentSheetRow && sb && sb.classList.contains("open")) {
      var nm = String(currentSheetRow[4] || "");
      var loc = [currentSheetRow[2], currentSheetRow[3]].filter(Boolean).join(" ");
      if (nm) parts.push("단지: " + (loc ? loc + " " : "") + nm);
    }
  } catch (e) {}
  try {
    var viewName = curView === "SEARCH" ? "단지 검색" : curView === "FAV" ? "관심 단지" : "맞춤 찾기";
    parts.push("화면: " + viewName);
  } catch (e) {}
  return parts.join(" | ").slice(0, 280);
}

function getFeedbackAnon() {
  try {
    var LS = window.localStorage;
    var a = LS.getItem("jikno_radar_anon") || LS.getItem("jikno_fb_anon");
    if (!a) {
      a = (window.crypto && crypto.randomUUID)
        ? crypto.randomUUID()
        : (Date.now() + "-" + Math.random().toString(16).slice(2));
      LS.setItem("jikno_fb_anon", a);
    }
    return a;
  } catch (e) {
    return "";
  }
}

function showFeedbackError(msg) {
  var el = document.getElementById("fbError");
  if (!el) return;
  el.textContent = msg || "";
  el.style.display = msg ? "block" : "none";
}

function openFeedback() {
  var bd = document.getElementById("feedbackBackdrop");
  if (!bd) return;
  fbCategory = "feature";
  syncFeedbackCategory();
  var ctxEl = document.getElementById("fbContextText");
  if (ctxEl) ctxEl.textContent = buildFeedbackContext();
  showFeedbackError("");
  updateFeedbackCount();
  bd.classList.add("open");
  setTimeout(function() {
    var ta = document.getElementById("fbContent");
    if (ta) { try { ta.focus(); } catch (e) {} }
  }, 60);
}

function closeFeedback() {
  var bd = document.getElementById("feedbackBackdrop");
  if (bd) bd.classList.remove("open");
}

function submitFeedback() {
  if (fbSending) return;
  var ta = document.getElementById("fbContent");
  var btn = document.getElementById("fbSubmitBtn");
  var content = ta ? String(ta.value || "").trim() : "";
  if (content.length < 2) {
    showFeedbackError("건의 내용을 2자 이상 적어 주세요.");
    if (ta) { try { ta.focus(); } catch (e) {} }
    return;
  }
  if (content.length > 500) {
    showFeedbackError("500자 이내로 줄여 주세요.");
    return;
  }
  fbSending = true;
  if (btn) { btn.disabled = true; btn.textContent = "보내는 중..."; }
  showFeedbackError("");
  var payload = {
    category: fbCategory,
    content: content,
    context: buildFeedbackContext(),
    anon: getFeedbackAnon()
  };
  fetch("/api/feedback", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(payload)
  }).then(function(res) {
    if (!res || !res.ok) throw new Error("bad_status");
    return res.json().catch(function() { return {}; });
  }).then(function() {
    fbSending = false;
    if (btn) { btn.disabled = false; btn.textContent = "건의 보내기"; }
    if (ta) ta.value = "";
    updateFeedbackCount();
    closeFeedback();
    showAppToast("건의가 접수됐어요. 감사합니다");
  }).catch(function() {
    fbSending = false;
    if (btn) { btn.disabled = false; btn.textContent = "건의 보내기"; }
    showFeedbackError("전송에 실패했어요. 잠시 후 다시 시도해 주세요.");
  });
}

document.addEventListener("keydown", function(e) {
  if (e && (e.key === "Escape" || e.keyCode === 27)) {
    var bd = document.getElementById("feedbackBackdrop");
    if (bd && bd.classList.contains("open")) closeFeedback();
  }
});

function buildConditionLinkForCond(cond, opts) {
  cond = sanitizeCond(cond);
  var base = "";
  try {
    if (location && location.origin && location.origin !== "null") {
      base = location.origin + (location.pathname || "/");
    }
  } catch (e) {}
  if (!base) base = "https://apt-radar-5gh.pages.dev/";
  var params = new URLSearchParams();
  params.set("mode", cond.mode);
  params.set("reg", cond.reg);
  if (cond.sggs && cond.sggs.length) params.set("sggs", cond.sggs.join(","));
  params.set("cash", String(cond.cash));
  params.set("goal", cond.goal);
  params.set("inc", String(cond.inc));
  params.set("houses", String(cond.houses));
  if (cond.first) params.set("first", "1");
  params.set("hh300", cond.hh300 ? "1" : "0");
  if (cond.net > 0) params.set("net", String(cond.net));
  if (opts && opts.q) params.set("q", String(opts.q));
  return base + "?" + params.toString();
}

function buildConditionLink(opts) {
  return buildConditionLinkForCond(currentCond(), opts);
}

function copyTextFallback(text) {
  try {
    var ta = document.createElement("textarea");
    ta.value = text;
    ta.setAttribute("readonly", "");
    ta.style.position = "fixed";
    ta.style.top = "-1000px";
    ta.style.left = "-1000px";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.focus();
    ta.select();
    if (ta.setSelectionRange) ta.setSelectionRange(0, ta.value.length);
    var ok = false;
    try { ok = document.execCommand("copy"); } catch (e2) { ok = false; }
    document.body.removeChild(ta);
    return !!ok;
  } catch (e) {
    return false;
  }
}

function copyTextToClipboard(text) {
  try {
    if (typeof navigator !== "undefined" && navigator.clipboard && typeof navigator.clipboard.writeText === "function") {
      var p = navigator.clipboard.writeText(text);
      if (p && typeof p.then === "function") {
        return p.then(function() { return true; }).catch(function() { return copyTextFallback(text); });
      }
      return Promise.resolve(true);
    }
  } catch (e) {}
  try {
    return Promise.resolve(copyTextFallback(text));
  } catch (e2) {
    return { then: function(fn) { fn(copyTextFallback(text)); return this; } };
  }
}

function shareOrCopyLink(url, shareTitle, textToCopy) {
  var title = shareTitle || "내집컷";
  // 모바일 등 Web Share API 지원 기기에서는 네이티브 공유 시트(카톡·스레드)도 함께 연다
  try {
    if (typeof navigator !== "undefined" && typeof navigator.share === "function") {
      var sp = navigator.share({ title: title, text: title, url: url });
      if (sp && typeof sp.catch === "function") sp.catch(function() {});
    }
  } catch (e) {}
  var handle = function(ok) {
    if (ok) showAppToast("링크가 복사됐어요! 카톡이나 스레드에 붙여넣어 보세요");
    else showAppToast("링크를 복사하지 못했어요. 주소창의 주소를 복사해 주세요");
  };
  var payload = (typeof textToCopy === "string" && textToCopy) ? textToCopy : url;
  try {
    var pr = copyTextToClipboard(payload);
    if (pr && typeof pr.then === "function") pr.then(handle);
    else handle(true);
  } catch (e2) {
    handle(copyTextFallback(payload));
  }
  return url;
}

function copyConditionLink() {
  return shareOrCopyLink(buildConditionLink(), "내집컷 · " + buildFilterSummary());
}

function shareSheetLink() {
  var nm = (currentSheetRow && currentSheetRow[4]) ? String(currentSheetRow[4]) : "";
  var url = buildConditionLink(nm ? { q: nm } : null);
  return shareOrCopyLink(url, nm ? ("내집컷 · " + nm + " 시세·실부담금") : "내집컷");
}


var curSgg = "ALL";
var curSggs = []; // 43행: 시·군·구 다중 선택(경기·인천 분리) — 저장 조건(jikno_saved_condition.sggs)에 함께 저장
var curAreaF = "ALL"; // (구) 세부 필터 전용면적 — 2026-12-31 평형대 구간 필터(curAreaB)로 대체(값은 항상 ALL)
var curAreaB = []; // 2026-12-31 14:40 건의: 평형대·전용면적 구간 다중 선택(빈 배열 = 전체)
var curAgeF = "ALL";
var curHhF = 0;
var curPriceF = "ALL";
var curSortF = "DEFAULT";

var REGION_GYEONGGI_PREFIXES = ["수원시","용인시","성남시","화성시","하남시","고양시","안양시","안산시","광명시","부천시","평택시","남양주시","김포시","파주시","시흥시","의정부시","구리시","군포시","의왕시","광주시","오산시","이천시","안성시","양주시","포천시","여주시","동두천시","과천시","가평군","양평군","연천군"];
var REGION_INCHEON_PREFIXES = ["연수구","남동구","부평구","계양구","미추홀구","강화군","옹진군","검단구","영종구","제물포구","서해구","서구","중구","동구"];
var REGION_CODES = ["SEOUL", "GYEONGGI", "INCHEON", "BUSAN", "DAEGU", "DAEJEON", "GWANGJU", "ULSAN", "LOCAL"];
function regionHasPrefix(sgg, prefixes) {
  var s = String(sgg || "");
  for (var i = 0; i < prefixes.length; i++) {
    var p = prefixes[i];
    if (s.indexOf(p) === 0 || s.indexOf(" " + p) !== -1) return true;
  }
  return false;
}
// 43행: 지역 다중 선택 — 예전 저장값·기존 링크의 "METRO" 는 경기+인천 둘 다 선택한 것으로 해석하고,
// 경기+인천이 함께 선택된 상태는 다시 "METRO" 로 정규화해 구 링크·구 저장값과 호환한다.
function parseRegionCodes(reg) {
  var s = String(reg == null ? "" : reg).toUpperCase().trim();
  if (!s || s === "ALL") return [];
  var picked = {};
  var parts = s.split(/[+,]/);
  for (var i = 0; i < parts.length; i++) {
    var p = parts[i].replace(/[^A-Z]/g, "");
    if (!p || p === "ALL") continue;
    if (p === "METRO") { picked.GYEONGGI = true; picked.INCHEON = true; }
    else if (p === "ETC") picked.LOCAL = true;
    else if (REGION_CODES.indexOf(p) !== -1) picked[p] = true;
  }
  var out = [];
  for (var c = 0; c < REGION_CODES.length; c++) if (picked[REGION_CODES[c]]) out.push(REGION_CODES[c]);
  if (out.length >= REGION_CODES.length) return [];
  return out;
}
function canonicalRegion(reg) {
  var codes = parseRegionCodes(reg);
  if (!codes.length) return "ALL";
  if (codes.length === 2 && codes.indexOf("GYEONGGI") !== -1 && codes.indexOf("INCHEON") !== -1) return "METRO";
  return codes.join(",");
}
function matchSingleRegion(d, reg) {
  if (reg === "ALL") return true;
  if (reg === "SEOUL" || reg === "BUSAN") return d[1] === reg;
  if (reg === "GYEONGGI") return d[1] === "METRO" && regionHasPrefix(d[2], REGION_GYEONGGI_PREFIXES);
  if (reg === "INCHEON") return d[1] === "METRO" && !regionHasPrefix(d[2], REGION_GYEONGGI_PREFIXES) && regionHasPrefix(d[2], REGION_INCHEON_PREFIXES);
  var g = String(d[2] || "");
  var cityGu = {
    DAEGU: ["수성구", "달서구", "달성군", "군위군"],
    DAEJEON: ["유성구", "대덕구"],
    GWANGJU: ["광산구"],
    ULSAN: ["울주군"]
  };
  if (cityGu[reg]) return d[1] === reg || cityGu[reg].indexOf(g) !== -1;
  if (reg === "ETC" || reg === "LOCAL") {
    if (d[1] !== "LOCAL" && d[1] !== "ETC") return false;
    for (var k in cityGu) if (cityGu[k].indexOf(g) !== -1) return false;
    return true;
  }
  return d[1] === reg;
}
function matchRegion(d, reg) {
  var codes = parseRegionCodes(reg);
  if (!codes.length) return true;
  for (var i = 0; i < codes.length; i++) if (matchSingleRegion(d, codes[i])) return true;
  return false;
}
// 43행: 시·군·구 다중 선택 — 선택이 없으면 모두 통과, 있으면 고른 시·군·구만 통과.
function matchSgg(d, sggs) {
  if (!sggs || !sggs.length) return true;
  var sg = String((d && d[2]) || "").trim();
  for (var i = 0; i < sggs.length; i++) if (String(sggs[i]) === sg) return true;
  return false;
}

function updateSggOptions() {
  var sel = document.getElementById("sggSelect");
  if (!sel || typeof ROWS === "undefined") return;
  var set = {};
  for (var i = 0; i < ROWS.length; i++) {
    if (matchRegion(ROWS[i], curRegion) && ROWS[i][2]) {
      set[ROWS[i][2]] = true;
    }
  }
  var keys = Object.keys(set).sort();
  var html = '<option value="ALL">시·군·구 전체 (' + keys.length + ')</option>';
  for (var j = 0; j < keys.length; j++) {
    html += '<option value="' + keys[j] + '"' + (curSgg === keys[j] ? ' selected' : '') + '>' + keys[j] + '</option>';
  }
  sel.innerHTML = html;
}

/* ── 43행: 지역 선택 UI — 경기/인천 분리 버튼 · 시·군·구 다중 선택 칩(저장 조건 반영) ── */
function regionActiveCodes() {
  var codes = parseRegionCodes(curRegion);
  return codes.length ? codes : ["ALL"];
}
function syncRegionButtons() {
  if (typeof document === "undefined" || !document.querySelectorAll) return;
  var codes = regionActiveCodes();
  var allOn = codes.indexOf("ALL") !== -1;
  var nodes = document.querySelectorAll(".reg-btn");
  for (var i = 0; i < nodes.length; i++) {
    var el = nodes[i];
    var r = el.getAttribute ? el.getAttribute("data-r") : "";
    var on = (r === "ALL") ? allOn : (!allOn && codes.indexOf(r) !== -1);
    if (el.classList) el.classList.toggle("active", on);
    if (el.setAttribute) el.setAttribute("aria-pressed", on ? "true" : "false");
  }
}
function regionSggList() {
  var counts = {}, names = [];
  if (typeof ROWS === "undefined" || !ROWS || !ROWS.length) return [];
  if (!parseRegionCodes(curRegion).length) return [];
  for (var i = 0; i < ROWS.length; i++) {
    var d = ROWS[i];
    if (!d || !d[2]) continue;
    if (!matchRegion(d, curRegion)) continue;
    var sg = String(d[2]);
    if (!counts[sg]) { counts[sg] = 0; names.push(sg); }
    counts[sg]++;
  }
  names.sort(function(a, b) { return (counts[b] - counts[a]) || (a < b ? -1 : (a > b ? 1 : 0)); });
  var out = [];
  for (var j = 0; j < names.length; j++) out.push({ sgg: names[j], count: counts[names[j]] });
  return out;
}
function renderRegionPicker() {
  if (typeof document === "undefined" || !document.getElementById) return;
  syncRegionButtons();
  var box = document.getElementById("regSggBox");
  var chips = document.getElementById("regSggChips");
  if (!box || !chips) return;
  var codes = parseRegionCodes(curRegion);
  if (!codes.length) { box.hidden = true; chips.innerHTML = ""; return; }
  var list = regionSggList();
  var sel = (typeof curSggs !== "undefined" && curSggs && curSggs.length) ? curSggs : [];
  function esc(s) { return (typeof escHtml === "function") ? escHtml(String(s)) : String(s); }
  var html = [];
  for (var i = 0; i < list.length; i++) {
    var sg = list[i].sgg;
    var on = sel.indexOf(sg) !== -1;
    html.push('<button type="button" class="sgg-chip' + (on ? " on" : "") + '" data-sgg="' + esc(sg) + '" aria-pressed="' + (on ? "true" : "false") + '" onclick="toggleSgg(this.getAttribute(\'data-sgg\'))">' + esc(sg) + ' <b>' + list[i].count.toLocaleString() + '</b></button>');
  }
  box.hidden = false;
  chips.innerHTML = html.join("");
  var lbl = document.getElementById("regSggLbl");
  if (lbl) lbl.textContent = (typeof filterRegionLabel === "function" ? filterRegionLabel(curRegion) : "") + " 시·군·구";
  var clr = document.getElementById("regSggClear");
  if (clr) { clr.hidden = !sel.length; clr.textContent = sel.length ? ("선택 해제 (" + sel.length + ")") : "선택 해제"; }
  var sum = document.getElementById("regSggSum");
  if (sum) sum.textContent = sel.length ? (sel.length + "곳 선택 · " + sel.join(", ")) : "";
}
function sggsStillInRegion(sggs, reg) {
  if (!sggs || !sggs.length) return [];
  if (typeof ROWS === "undefined" || !ROWS) return [];
  var keep = [];
  for (var i = 0; i < ROWS.length; i++) {
    var d = ROWS[i];
    if (!d || !d[2]) continue;
    var sg = String(d[2]);
    if (sggs.indexOf(sg) === -1) continue;
    if (matchRegion(d, reg) && keep.indexOf(sg) === -1) keep.push(sg);
  }
  return keep;
}
function toggleRegion(code) {
  code = String(code || "ALL").toUpperCase();
  if (code === "ALL") {
    curRegion = "ALL";
    curSggs = [];
  } else {
    if (code === "METRO") code = "GYEONGGI";
    var cur = parseRegionCodes(curRegion);
    var idx = cur.indexOf(code);
    if (idx !== -1) cur.splice(idx, 1); else cur.push(code);
    curRegion = canonicalRegion(cur.join(","));
    curSggs = sggsStillInRegion(curSggs, curRegion);
  }
  curSgg = "ALL";
  try { updateSggOptions(); } catch (e) {}
  renderRegionPicker();
  showLimit = 25;
  renderAll();
}
function toggleSgg(name) {
  name = String(name || "").trim();
  if (!name) return;
  if (typeof curSggs === "undefined" || !curSggs) curSggs = [];
  var idx = curSggs.indexOf(name);
  if (idx !== -1) curSggs.splice(idx, 1); else curSggs.push(name);
  curSggs = curSggs.slice().sort();
  curSgg = "ALL";
  renderRegionPicker();
  showLimit = 25;
  renderAll();
}
function clearSggs() {
  curSggs = [];
  curSgg = "ALL";
  renderRegionPicker();
  showLimit = 25;
  renderAll();
}

function toggleAdvPanel() {
  var p = document.getElementById("advPanel");
  if (p) p.classList.toggle("open");
}

function syncHh300Btn() {
  var btn = document.getElementById("hh300Toggle");
  if (!btn) return;
  btn.classList.toggle("active", curHh300);
  btn.innerText = (curHh300 ? "✓ " : "") + "300세대+ 환금성 추천";
}

function toggleHh300() {
  curHh300 = !curHh300;
  syncHh300Btn();
  showLimit = 25;
  renderAll();
}

function filterRegionLabel(r) {
  var m = { ALL: "전국", SEOUL: "서울", METRO: "경기·인천", BUSAN: "부산", DAEGU: "대구", DAEJEON: "대전", GWANGJU: "광주", ULSAN: "울산", LOCAL: "기타 지방", ETC: "기타 지방", GYEONGGI: "경기", INCHEON: "인천" };
  var s = String(r == null ? "ALL" : r).toUpperCase().trim();
  if (!s || s === "ALL") return m.ALL;
  if (m[s]) return m[s];
  var out = [];
  var parts = s.split(/[+,]/);
  for (var i = 0; i < parts.length; i++) {
    var p = parts[i].trim();
    if (!p) continue;
    if (p === "METRO") { if (out.indexOf("경기") === -1) out.push("경기"); if (out.indexOf("인천") === -1) out.push("인천"); }
    else if (m[p]) { if (out.indexOf(m[p]) === -1) out.push(m[p]); }
    else if (out.indexOf(p) === -1) out.push(p);
  }
  return out.length ? out.join("·") : s;
}
function filterSggLabel(sggs) {
  if (!sggs || !sggs.length) return "";
  if (typeof sggs === "string") sggs = sggs.split(",");
  var list = [];
  for (var i = 0; i < sggs.length; i++) { var s = String(sggs[i] || "").trim(); if (s) list.push(s); }
  if (!list.length) return "";
  return list.length === 1 ? list[0] : (list[0] + " 외 " + (list.length - 1) + "곳");
}
function filterGoalLabel(g) {
  var m = { MAX: "최대 가능", REBOUND: "알짜반등", BARGAIN: "급매", SURGE: "상한돌파", SAFE: "전세가율 안전", NEWBIG: "신축·대단지" };
  return m[g] || g;
}
function filterHouseLabel(h) {
  if (h === 2) return "2주택";
  if (h === 3) return "3주택";
  if (h >= 4) return "4주택+";
  return "무주택·1주택";
}
function houseCondLabel(h, firstHome) {
  return firstHome ? "생애최초" : filterHouseLabel(h);
}
function filterCashLabel(v) {
  v = Math.round(Number(v) || 0);
  if (v >= 10000) return (Math.round((v / 10000) * 10) / 10) + "억 이하";
  return v.toLocaleString() + "만 이하";
}
function filterIncomeLabel(inc) {
  inc = Number(inc) || 0;
  if (inc <= 0) return "소득 기준 없음";
  if (inc >= 10000) return "연 " + (Math.round((inc / 10000) * 10) / 10) + "억";
  return "연 " + (Math.round((inc / 1000) * 10) / 10) + "천만";
}
function filterSortLabel(s) {
  var m = { SCORE: "급매 점수순", PRICE_DESC: "가격 높은순", PRICE_ASC: "가격 낮은순", BURDEN_ASC: "실부담금 낮은순", J_ASC: "전세가율 낮은순", YEAR_DESC: "최신 연식순" };
  return m[s] || "";
}
function buildFilterSummary() {
  var parts = [];
  parts.push(curMode === "LIVE" ? "실거주" : "전세 낀 갭");
  var regTxt = filterRegionLabel(curRegion);
  if (curSgg && curSgg !== "ALL") regTxt += " " + curSgg;
  else if (typeof curSggs !== "undefined" && curSggs && curSggs.length) regTxt += " " + filterSggLabel(curSggs);
  parts.push(regTxt);
  parts.push(filterCashLabel(curCash));
  parts.push(houseCondLabel(curHouses, curFirstHome));
  parts.push(filterIncomeLabel(curIncome));
  if (curGoal !== "MAX") parts.push(filterGoalLabel(curGoal));
  parts.push(curHh300 ? "300세대+" : "300세대 미만 포함");
  if (typeof curAreaB !== "undefined" && curAreaB && curAreaB.length) parts.push(areaBandSummaryText());
  var advCnt = 0;
  if (curAgeF !== "ALL") advCnt++;
  if (curHhF > 0) advCnt++;
  if (curPriceF !== "ALL") advCnt++;
  if (advCnt > 0) parts.push("세부 필터 " + advCnt + "개");
  if (curSortF !== "DEFAULT") parts.push(filterSortLabel(curSortF));
  return parts.join(" · ");
}
function updateFilterSummary() {
  var el = document.getElementById("filterSummaryText");
  if (el) el.innerText = buildFilterSummary();
  var bar = document.getElementById("filterSummaryBar");
  if (bar) bar.classList.toggle("show", curFilterCollapsed);
  var wrap = document.getElementById("filterPanelWrap");
  if (wrap) wrap.classList.toggle("collapsed", curFilterCollapsed);
}
function setFilterCollapsed(collapsed) {
  curFilterCollapsed = !!collapsed;
  updateFilterSummary();
}
function collapseFilterPanel() {
  if (typeof pristineLanding !== "undefined") pristineLanding = false;
  var wrap = document.getElementById("filterPanelWrap");
  var wasExpanded = !!(wrap && !(wrap.classList && wrap.classList.contains("collapsed")));
  setFilterCollapsed(true);
  var listEl = document.getElementById("listSection");
  if (!listEl) return;
  var scrollToResults = function() {
    try { listEl.scrollIntoView({ behavior: "smooth", block: "start" }); }
    catch (e) { try { listEl.scrollIntoView(true); } catch (e2) {} }
  };
  // 펼쳐진 조건 패널이 max-height(.35s)로 접히며 목록이 위로 올라오므로, 접힘이 끝난 뒤 결과(등급 카드)로 이동한다
  if (wasExpanded) setTimeout(scrollToResults, 380);
  else scrollToResults();
}
function expandFilterPanel() {
  if (typeof pristineLanding !== "undefined") pristineLanding = false;
  setFilterCollapsed(false);
  var vf = document.getElementById("viewFilter");
  if (vf) {
    try { vf.scrollIntoView({ behavior: "smooth", block: "start" }); }
    catch (e) { try { vf.scrollIntoView(true); } catch (e2) {} }
  }
}
// ── share·tax 유입 랜딩 보강 ──
// cash·inc 없는 유입(compare_link·max_card·단순 share·tax): 빈 입력 화면 대신 대표 프리셋과 "내 조건 10초 비교하기" 안내를 먼저 보여 준다.
function showLandingGuide() {
  var g = document.getElementById("landingGuide");
  if (!g) return;
  // 저장 조건이 없는 첫 방문이면 지금 아래 등급표는 입력한 적 없는 기본 조건(현금 2억·연봉 6천) 예시다 — 내 조건을 넣어야 할 이유를 분명히 밝힌다
  var hasSaved = false;
  try { hasSaved = !!(typeof localStorage !== "undefined" && localStorage.getItem("jikno_filter_state")); } catch (e) {}
  var ex = document.getElementById("landingGuideExample");
  if (ex && ex.style) ex.style.display = hasSaved ? "none" : "";
  g.classList.add("show");
}
function openConditionFromGuide() {
  if (typeof pristineLanding !== "undefined") pristineLanding = false;
  setFilterCollapsed(false);
  var panel = document.getElementById("filterPanel");
  if (panel) {
    try { panel.scrollIntoView({ behavior: "smooth", block: "start" }); }
    catch (e) { try { panel.scrollIntoView(true); } catch (e2) {} }
  }
}
// 쿼리 조건(cash·inc·mode·reg…) 유입은 data-lite 로딩 후 첫 렌더에서 한 번만 결과로 스크롤·포커스한다.
// 자동으로 펼쳐 보여 주는 것이지 사용자 입력 완료(input_complete)로 집계하지 않는다 — collapseFilterPanel()을 부르지 않는다.
function focusLandingResult() {
  var card = document.getElementById("flexCard");
  var guide = document.getElementById("landingGuide");
  if (typeof needsOwnConditionLanding !== "undefined" && needsOwnConditionLanding) {
    // 대표 프리셋·안내가 첫 화면에 바로 보이도록 스크롤은 하지 않고 안내 쪽으로 포커스만 옮긴다
    if (guide) {
      guide.setAttribute("tabindex", "-1");
      try { guide.focus({ preventScroll: true }); } catch (e) {}
    }
    return;
  }
  if (card) {
    card.setAttribute("tabindex", "-1");
    try { card.focus({ preventScroll: true }); } catch (e) {}
  }
  // 조건 요약 바(지금 조건 + 조건 변경 버튼)가 등급 카드 바로 위에 있다 — 요약 바가 보이면 거기부터 내려와 요약·조건 변경·등급 카드가 첫 화면에 함께 온다
  var sec = document.getElementById("listSection");
  var bar = document.getElementById("filterSummaryBar");
  if (bar && bar.classList && bar.classList.contains("show")) sec = bar;
  if (sec) {
    try { sec.scrollIntoView({ behavior: "smooth", block: "start" }); }
    catch (e) { try { sec.scrollIntoView(true); } catch (e2) {} }
  }
}

function onSubFilterChange() {
  curSgg = (document.getElementById("sggSelect") || {}).value || "ALL";
  curAgeF = (document.getElementById("ageSelect") || {}).value || "ALL";
  curHhF = parseInt((document.getElementById("hhSelect") || {}).value || "0", 10) || 0;
  curPriceF = (document.getElementById("priceSelect") || {}).value || "ALL";
  curSortF = (document.getElementById("sortSelect") || {}).value || "DEFAULT";

  var activeCnt = 0;
  if (curAgeF !== "ALL") activeCnt++;
  if (curHhF > 0) activeCnt++;
  if (curPriceF !== "ALL") activeCnt++;
  var btn = document.getElementById("advToggleBtn");
  if (btn) btn.innerText = activeCnt > 0 ? ("세부 필터 (" + activeCnt + ") ▾") : "세부 필터 ▾";

  showLimit = 25;
  renderAll();
}

function passAdvFilters(d) {
  if (curSgg !== "ALL" && d[2] !== curSgg) return false;
  if (typeof curSggs !== "undefined" && curSggs && curSggs.length && typeof matchSgg === "function" && !matchSgg(d, curSggs)) return false;
  if (!passAreaBandFilter(d)) return false; // 평형대·전용면적 구간(칩) — 세부 필터의 옛 전용면적 select 를 대체
  var ym = String(d[27] || "");
  var yr = ym.length >= 4 ? parseInt(ym.slice(0, 4), 10) : 0;
  var age = yr > 1900 ? (2026 - yr) : 999;
  if (curAgeF === "5" && age > 5) return false;
  if (curAgeF === "10" && age > 10) return false;
  if (curAgeF === "15" && age > 15) return false;
  if (curAgeF === "20P" && (age === 999 || age < 20)) return false;
  if (curHhF > 0 && Number(d[5] || 0) < curHhF) return false;
  if (curHh300 && Number(d[5] || 0) < 300) return false;
  var pr = Number(d[6] || 0);
  if (curPriceF === "U5" && pr > 50000) return false;
  if (curPriceF === "5T9" && (pr <= 50000 || pr > 90000)) return false;
  if (curPriceF === "9T15" && (pr <= 90000 || pr > 150000)) return false;
  if (curPriceF === "O15" && pr <= 150000) return false;
  return true;
}

/* ── 2026-12-31 14:40 건의 반영: 평형대·전용면적 구간 필터 ──
   단지 상세에 들어가야 보이던 전용면적·평형 정보를 목록에서 바로 고르고 거를 수 있게 한다.
   - 구간은 전용면적(㎡) 기준. 59.9/60.0(24평) · 84.x/85.0(34평) · 114.9/115.0(46평)처럼
     같은 평형이 0.1㎡ 차이로 다른 구간에 갈리지 않도록 경계에 0.05㎡ 여유를 둔다.
   - 판정은 대표 전용면적 1개가 아니라 단지가 가진 전체 타입(d[28], 경량 행은 data-lite 의 평형대 비트마스크)으로 한다.
   - 여러 구간을 함께 고를 수 있고(OR), 아무것도 고르지 않으면 전체다. */
var AREA_BANDS = [
  { k: "S",  bit: 1,  lo: 0,      hi: 60.05,  label: "~59㎡",    name: "소형" },
  { k: "M",  bit: 2,  lo: 60.05,  hi: 84.0,   label: "60~83㎡",  name: "중소형" },
  { k: "G",  bit: 4,  lo: 84.0,   hi: 86.0,   label: "84~85㎡",  name: "국민평형" },
  { k: "L",  bit: 8,  lo: 86.0,   hi: 115.05, label: "86~115㎡", name: "중대형" },
  { k: "XL", bit: 16, lo: 115.05, hi: Infinity, label: "116㎡~",  name: "대형" }
];
function areaBandOf(m2) {
  var a = Number(m2 || 0);
  if (!(a > 0)) return "";
  for (var i = 0; i < AREA_BANDS.length; i++) {
    if (a >= AREA_BANDS[i].lo && a < AREA_BANDS[i].hi) return AREA_BANDS[i].k;
  }
  return "";
}
function areaBandBit(k) {
  for (var i = 0; i < AREA_BANDS.length; i++) if (AREA_BANDS[i].k === k) return AREA_BANDS[i].bit;
  return 0;
}
function areaBandLabel(k) {
  for (var i = 0; i < AREA_BANDS.length; i++) if (AREA_BANDS[i].k === k) return AREA_BANDS[i].label;
  return k;
}
// 단지가 가진 전용면적 구간 비트마스크. 경량 행(__am: data-lite 가 실어 준 값) · 전체 행(d[28] 타입 목록) · 면적 1개뿐인 행(d[25]) 순으로 구한다.
function rowAreaMask(d) {
  if (!d) return 0;
  if (typeof d.__am === "number") return d.__am;
  var mask = 0, i, k;
  var types = d[28];
  if (types && types.length) {
    for (i = 0; i < types.length; i++) {
      k = areaBandOf(types[i] && types[i][0]);
      if (k) mask |= areaBandBit(k);
    }
  }
  if (!mask) { k = areaBandOf(Number(d[25] || 0)); if (k) mask = areaBandBit(k); }
  try { d.__am = mask; } catch (e) {}
  return mask;
}
function passAreaBandFilter(d) {
  if (!curAreaB || !curAreaB.length) return true;
  var mask = rowAreaMask(d);
  if (!mask) return false;
  for (var i = 0; i < curAreaB.length; i++) if (mask & areaBandBit(curAreaB[i])) return true;
  return false;
}
function parseAreaBands(raw) {
  var parts = (Object.prototype.toString.call(raw) === "[object Array]") ? raw : String(raw || "").split(",");
  var picked = {};
  for (var i = 0; i < parts.length; i++) {
    var k = String(parts[i] || "").trim().toUpperCase();
    if (areaBandBit(k)) picked[k] = 1;
  }
  var out = [];
  for (var j = 0; j < AREA_BANDS.length; j++) if (picked[AREA_BANDS[j].k]) out.push(AREA_BANDS[j].k);
  return out;
}
function areaBandSummaryText() {
  if (!curAreaB || !curAreaB.length) return "";
  if (curAreaB.length > 2) return "평형대 " + curAreaB.length + "개 구간";
  var out = [];
  for (var i = 0; i < curAreaB.length; i++) out.push(areaBandLabel(curAreaB[i]));
  return "평형대 " + out.join("·");
}
function areaChipsInnerHtml() {
  var on = curAreaB.length > 0;
  var h = '<button type="button" class="area-chip area-chip-all' + (on ? "" : " on") + '" data-b="ALL" aria-pressed="' + (on ? "false" : "true") + '" onclick="toggleAreaBand(\'ALL\')">전체</button>';
  for (var i = 0; i < AREA_BANDS.length; i++) {
    var b = AREA_BANDS[i];
    var sel = curAreaB.indexOf(b.k) !== -1;
    h += '<button type="button" class="area-chip' + (sel ? " on" : "") + '" data-b="' + b.k + '" aria-pressed="' + (sel ? "true" : "false") + '" onclick="toggleAreaBand(\'' + b.k + '\')"><b>' + b.label + '</b><i>' + b.name + '</i></button>';
  }
  return h;
}
// 목록 상단 평형대 박스(헤드 + 칩). 칩 자체는 areaChipsInnerHtml() — '내 정보 입력' 03 평형대 섹션도 같은 칩을 쓴다.
function areaChipHtml() {
  var on = curAreaB.length > 0;
  var h = '<div class="area-filter-head"><span class="area-filter-lbl">평형대</span><span class="area-filter-hint">전용면적 구간 · 여러 개 선택</span>';
  if (on) h += '<button type="button" class="area-filter-clear" onclick="clearAreaBands()">초기화</button>';
  h += '</div><div class="area-filter-chips">';
  return h + areaChipsInnerHtml() + '</div>';
}
function renderAreaFilterUI() {
  var ids = ["areaFilterBar", "v2aSearchAreaFilter", "v2aWatchAreaFilter"];
  for (var i = 0; i < ids.length; i++) {
    var el = document.getElementById(ids[i]);
    if (el) el.innerHTML = areaChipHtml();
  }
  // '내 정보 입력' 다크 카드 03 평형대 섹션(같은 curAreaB — 결과·검색·관심 단지 칩과 양방향 동기화)
  var inp = document.getElementById("inputAreaChips");
  if (inp) inp.innerHTML = areaChipsInnerHtml();
}
function onAreaBandChange() {
  showLimit = 25;
  try { V2A_SEARCH_LIMIT = 20; } catch (e) {}
  try { __v2aSearchCache = { rowsRef: null, q: null, data: null }; } catch (e2) {}
  renderAreaFilterUI();
  try { if (typeof V2A_ON !== "undefined" && V2A_ON && typeof V2A_VIEW !== "undefined" && (V2A_VIEW === "search" || V2A_VIEW === "watch")) v2aRenderView(V2A_VIEW); } catch (e3) {}
  renderAll();
}
function toggleAreaBand(k) {
  k = String(k || "ALL").toUpperCase();
  if (k === "ALL" || !areaBandBit(k)) {
    curAreaB = [];
  } else {
    var next = parseAreaBands(curAreaB);
    var idx = next.indexOf(k);
    if (idx !== -1) next.splice(idx, 1); else next.push(k);
    curAreaB = parseAreaBands(next);
  }
  onAreaBandChange();
}
function clearAreaBands() { curAreaB = []; onAreaBandChange(); }

// 목록 카드용 전용면적·평형 범위 — 단지 상세에 들어가야 보이던 정보를 카드 한 줄로 올린다.
function fmtAreaNum(v) {
  v = Math.round(Number(v) * 10) / 10;
  if (!(v > 0)) return "";
  return (Math.abs(v - Math.round(v)) < 0.05) ? String(Math.round(v)) : String(v);
}
function rowAreaRange(d) {
  if (!d) return null;
  var types = d[28], mn = 0, mx = 0, i, a;
  if (types && types.length) {
    for (i = 0; i < types.length; i++) {
      a = Number(types[i] && types[i][0]);
      if (!(a > 0)) continue;
      if (!mn || a < mn) mn = a;
      if (a > mx) mx = a;
    }
  }
  if (!mn) { a = Number(d[25] || 0); if (a > 0) { mn = a; mx = a; } }
  if (!mn) return null;
  return { min: mn, max: mx };
}
function areaRangeParts(d) {
  var r = rowAreaRange(d);
  if (!r) return null;
  var py1 = toSupplyPyeong(r.min), py2 = toSupplyPyeong(r.max);
  var a = fmtAreaNum(r.min), b = fmtAreaNum(r.max);
  var same = Math.abs(r.max - r.min) < 0.05;
  return {
    area: same ? ("전용 " + a + "㎡") : ("전용 " + a + "~" + b + "㎡"),
    py: (py1 === py2) ? ("약 " + py1 + "평형") : ("약 " + py1 + "~" + py2 + "평형")
  };
}
function areaRangeText(d) {
  var p = areaRangeParts(d);
  return p ? (p.area + " (" + p.py + ")") : "";
}

function rebuildMap() {
  ROW_MAP = new Map();
  for (var i = 0; i < ROWS.length; i++) {
    ROW_MAP.set(ROWS[i][0], ROWS[i]);
  }
}

window.onFullRowsLoaded = function() {
  if (window.FULL_ROWS && window.FULL_ROWS.length > 0) {
    ROWS = window.FULL_ROWS;
    rebuildMap();
    isFullLoaded = true;
    if (typeof __flexCache !== "undefined") { __flexCache = { rowsRef: null, key: "", report: null }; }
    updateSggOptions();
    try { if (typeof renderRegionPicker === "function") renderRegionPicker(); } catch (e) {}
    renderAll();
    // 등급 카드(로딩 스켈레톤 → 실제 카드)는 데이터 로딩이 끝난 즉시 다시 그린다
    if (typeof renderFlexCard === "function") renderFlexCard();
  }
};

// ── data-lite.js: 첫 화면 등급표·건수·목록 카드용 열 기반 경량 인덱스 ──
// 29칸 ROWS 행과 같은 모양으로 펼쳐서 기존 계산·렌더 함수를 그대로 쓰고,
// data.js(FULL_ROWS)가 도착하면 onFullRowsLoaded가 통째로 교체한다.
function expandLiteRows() {
  var L = window.LITE_DATA;
  if (!L || !L.n || !L.col || !L.dict) return [];
  var C = L.col, D = L.dict, n = L.n, out = new Array(n), i;
  for (i = 0; i < n; i++) {
    out[i] = [
      String(C.cid[i]), D.g[C.g[i]], D.s[C.s[i]], D.e[C.e[i]], C.nm[i], C.hh[i], C.sale[i], C.lease[i], C.j[i], C.gap[i],
      null, null, null, C.score[i], null, null, null, D.sig[C.sig[i]], D.t1[C.t1[i]], D.t2[C.t2[i]], null, D.warn[C.warn[i]], null,
      D.rtd[C.rtd[i]], C.rta[i], C.area[i], C.to[i], D.ym[C.ym[i]], null
    ];
    // 평형대 구간 비트마스크(data-lite 전용) — 행 모양은 29칸 그대로 두고 숨은 속성으로 붙인다(전체 행 로드 후에는 d[28] 타입에서 다시 계산)
    if (C.am) out[i].__am = C.am[i];
  }
  return out;
}
window.onLiteRowsLoaded = function() {
  if (isFullLoaded) return;
  try {
    var lite = expandLiteRows();
    if (!lite || !lite.length) { loadFullDataScript(); return; }
    ROWS = lite;
    isLiteLoaded = true;
    rebuildMap();
    if (typeof __flexCache !== "undefined") { __flexCache = { rowsRef: null, key: "", report: null }; }
    updateSggOptions();
    try { if (typeof renderRegionPicker === "function") renderRegionPicker(); } catch (e) {}
    renderAll();
    if (typeof renderFlexCard === "function") renderFlexCard();
  } catch (e) {}
  // 경량 인덱스로 첫 화면을 그린 뒤 상세 데이터(data.js)를 비동기로 이어 받는다
  loadFullDataScript();
};
window.onLiteRowsFailed = function() { loadFullDataScript(); };
function loadFullDataScript() {
  if (isFullLoaded || window.__fullDataLoading) return;
  var el = document.getElementById("fullDataLazy");
  if (!el) return;
  window.__fullDataLoading = true;
  var s = document.createElement("script");
  s.src = el.getAttribute("src");
  s.async = true;
  s.onerror = function() { window.__fullDataLoading = false; if (window.onFullRowsFailed) window.onFullRowsFailed(); };
  (document.body || document.head || document.documentElement).appendChild(s);
}
setTimeout(function() {
  // data-lite.js 로딩이 비정상적으로 늦거나 실행되지 않은 경우의 최후 폴백
  if (!isFullLoaded && !window.__fullDataLoading) loadFullDataScript();
}, 15000);

function cleanStr(s) {
  return String(s || "").toLowerCase().split(" ").join("");
}

function fmtEok(m) {
  m = Math.round(m || 0);
  if (m <= 0) return "데이터 없음";
  var e = Math.floor(m / 10000);
  var r = m % 10000;
  if (e > 0 && r > 0) return e + "억 " + r.toLocaleString() + "만";
  if (e > 0) return e + "억 원";
  return r.toLocaleString() + "만 원";
}

function fmtBuiltYear(ym) {
  var s = String(ym || "");
  if (/^\d{4}/.test(s)) return s.slice(0, 4) + "년식";
  if (s.indexOf("신축") !== -1) return "신축·실거래";
  return "";
}

function fmtHhCount(hh) {
  hh = Number(hh || 0);
  return hh > 0 ? hh.toLocaleString() + "세대" : "세대수 확인중";
}

// 전용면적(㎡) → 공급평형 추정 (전용률 약 75% 기준: 전용 × 1.33 ÷ 3.3, 반올림)
// 데이터에는 공급면적이 없어 추정치이며, 한국 부동산 관행 공급평형에 맞춘다.
// 예: 59㎡ → 약 24평형, 74~75㎡ → 약 30평형, 84~85㎡ → 약 34평형, 102㎡ → 약 41평형, 114㎡ → 약 46평형
function toSupplyPyeong(areaM2) {
  var m2 = Number(areaM2 || 0);
  if (!(m2 > 0)) return 0;
  return Math.max(1, Math.round(m2 * 1.33 / 3.3));
}
function fmtSupplyPyeong(areaM2) {
  var p = toSupplyPyeong(areaM2);
  return p > 0 ? ("약 " + p + "평형") : "";
}

function getFavs() {
  try { return JSON.parse(localStorage.getItem("jikno_favs") || "[]"); } catch (e) { return []; }
}

function updateFavBadge() {
  var cnt = getFavs().length;
  var el = document.getElementById("favTabTxt");
  if (el) el.innerText = cnt > 0 ? ("관심 (" + cnt + ")") : "관심 단지";
}

function setView(v) {
  curView = v;
  document.getElementById("viewFilter").style.display = (v === "FILTER") ? "block" : "none";
  document.getElementById("viewSearch").style.display = (v === "SEARCH") ? "block" : "none";
  document.getElementById("viewFavHead").style.display = (v === "FAV") ? "block" : "none";

  document.querySelectorAll(".b-tab").forEach(function(el) { el.classList.remove("active"); });
  var tabEl = document.getElementById("tab-" + v);
  if (tabEl) tabEl.classList.add("active");

  showLimit = 25;
  renderAll();
  window.scrollTo(0, 0);
  if (v === "SEARCH") {
    setTimeout(function() {
      var inp = document.getElementById("qInput");
      if (inp) inp.focus();
    }, 60);
  }
}

function setMode(m) {
  curMode = m;
  document.getElementById("m-LIVE").classList.toggle("active", m === "LIVE");
  document.getElementById("m-GAP").classList.toggle("active", m === "GAP");
  showLimit = 25;
  renderAll();
}

function setRegion(r) {
  curRegion = canonicalRegion(r);
  curSgg = "ALL";
  curSggs = [];
  try { updateSggOptions(); } catch (e) {}
  renderRegionPicker();
  showLimit = 25;
  renderAll();
}

function setPresetCash(val) {
  curCash = val;
  document.getElementById("cashNum").value = val;
  document.getElementById("customCashLabel").innerText = fmtEok(val);
  document.getElementById("cashRange").value = clampCashValue(val);
  document.getElementById("customCashWrap").style.display = "none";
  // 현금 프리셋 버튼(.bud-btn[data-v])만 갱신한다 — .bud-btn 을 공유하는 주택 수(.house-btn)·연소득(.inc-btn)·생애최초(.first-home-btn) 선택 표시는 건드리지 않는다
  document.querySelectorAll(".bud-btn[data-v]").forEach(function(el) {
    el.classList.toggle("active", parseInt(el.getAttribute("data-v"), 10) === val);
  });
  document.getElementById("btnCustomCash").classList.remove("active");
  showLimit = 25;
  renderAll();
}

function toggleCustomCash() {
  var wrap = document.getElementById("customCashWrap");
  var isOpen = wrap.style.display === "block";
  wrap.style.display = isOpen ? "none" : "block";
  if (!isOpen) {
    document.querySelectorAll(".bud-btn[data-v]").forEach(function(el) { el.classList.remove("active"); });
    document.getElementById("btnCustomCash").classList.add("active");
    document.getElementById("cashNum").value = curCash;
    document.getElementById("cashRange").value = clampCashValue(curCash);
    document.getElementById("customCashLabel").innerText = curCash > 0 ? fmtEok(curCash) : "0원";
  }
}

// 보유 현금 입력 범위 (만 원) — 숫자 입력칸·슬라이더·프리셋 모두 같은 범위를 쓴다
var CASH_INPUT_MIN = 0;
var CASH_INPUT_MAX = 300000;
function clampCashValue(v) {
  v = Math.round(Number(v));
  if (!isFinite(v)) v = 0;
  return Math.min(CASH_INPUT_MAX, Math.max(CASH_INPUT_MIN, v));
}
function onCustomCashInput() {
  var el = document.getElementById("cashNum");
  var raw = String(el && el.value != null ? el.value : "").trim();
  var parsed = parseInt(raw, 10);
  if (isNaN(parsed)) parsed = 0;
  var v = clampCashValue(parsed);
  if (raw !== "" && parsed !== v && el) {
    // 범위를 벗어난 입력(음수·30억 초과)은 보정하고 바로 알려 준다
    el.value = String(v);
    showAppToast(parsed < 0 ? "보유 현금은 음수로 입력할 수 없어요. 0원으로 맞췄어요." : "보유 현금은 최대 30억 원까지 입력할 수 있어요. 30억 원으로 맞췄어요.");
  }
  curCash = v;
  document.getElementById("cashRange").value = clampCashValue(v);
  document.getElementById("customCashLabel").innerText = v > 0 ? fmtEok(v) : "0원";
  showLimit = 25;
  renderAll();
}

function onCustomRangeInput() {
  var v = parseInt(document.getElementById("cashRange").value, 10) || 20000;
  document.getElementById("cashNum").value = v;
  onCustomCashInput();
}

function setGoal(g) {
  curGoal = g;
  document.querySelectorAll(".goal-btn").forEach(function(el) {
    el.classList.toggle("active", el.getAttribute("data-g") === g);
  });
  showLimit = 25;
  renderAll();
}

function quickSearch(word) {
  document.getElementById("qInput").value = word;
  showLimit = 25;
  renderAll();
}

// ── 주택 보유·구입 조건별 LTV·한도 정책 (2026년 12월 금융위 기준) ──
// 무주택·처분조건부 1주택: 비규제 70% / 규제지역(토허제) 40% · 시가별 상한(15억↓ 6억 · 15~25억 4억 · 25억↑ 2억)
// 2주택 이상: 비규제 60% / 규제지역 0%
// 생애최초(무주택): 지방(수도권 밖 비규제) 80%·최대 6억 / 수도권·규제지역 70%·시가별 상한(6/4/2억) · 6개월 내 전입 의무
function isSudogwonGroup(group) {
  var g = String(group || "").toUpperCase();
  return g === "SEOUL" || g === "METRO" || g === "GYEONGGI";
}
function loanPriceCapMan(priceMan) {
  var p = Number(priceMan) || 0;
  return p <= 150000 ? 60000 : (p <= 250000 ? 40000 : 20000);
}
function getLoanRule(isToheo, houses, firstHome, group, priceMan) {
  var h = Number(houses || 1);
  var price = Number(priceMan) || 0;
  if (firstHome) {
    if (!isSudogwonGroup(group) && !isToheo) {
      return { firstHome: true, local: true, ltvPct: 80, ltv: 0.8, capKind: "local6", capMan: 60000,
        label: "생애최초 · 지방 비규제 LTV 80% (최대 6억)",
        note: "지방(수도권 밖 비규제지역) 생애최초 무주택 구입은 LTV 80% · 최대 6억 원까지 대출 가능해요. 생애최초 우대가 유리할 때 자동 적용 (불리한 구간은 일반 기준)" };
    }
    return { firstHome: true, local: false, ltvPct: 70, ltv: 0.7, capKind: "tier", capMan: price > 0 ? loanPriceCapMan(price) : 0,
      label: "생애최초 · 수도권·규제지역 LTV 70% (시가별 6/4/2억)",
      note: "수도권·규제지역 생애최초는 LTV 70% · 시가별 상한(15억↓ 6억 / 15~25억 4억 / 25억↑ 2억)이며, 취득 후 6개월 내 전입 의무가 있어요. 생애최초 우대가 유리할 때 자동 적용 (불리한 구간은 일반 기준)" };
  }
  if (h === 1) {
    if (isToheo) {
      return { firstHome: false, local: false, ltvPct: 40, ltv: 0.4, capKind: "tier", capMan: price > 0 ? loanPriceCapMan(price) : 0,
        label: "규제지역 무주택·처분조건부 1주택 LTV 40% (시가별 6/4/2억 상한)",
        note: "규제지역(토허제)은 무주택·처분조건부 1주택 LTV 40% · 시가별 상한(15억↓ 6억 / 15~25억 4억 / 25억↑ 2억)이에요. 미처분 1주택·2주택 이상은 LTV 0%예요." };
    }
    return { firstHome: false, local: false, ltvPct: 70, ltv: 0.7, capKind: "none", capMan: 0,
      label: "비규제 무주택·1주택 LTV 70%", note: "" };
  }
  if (isToheo) {
    return { firstHome: false, local: false, ltvPct: 0, ltv: 0, capKind: "none", capMan: 0,
      label: "규제지역 다주택 대출 제한 (LTV 0%)",
      note: "규제지역(토허제)은 2주택 이상 LTV 0%예요. (무주택·처분조건부 1주택만 40%)" };
  }
  return { firstHome: false, local: false, ltvPct: 60, ltv: 0.6, capKind: "none", capMan: 0,
    label: "비규제 " + h + "주택 LTV 60%", note: "" };
}
function getMaxLoanMan(saleMan, isToheo) {
  return calcDynamicLoan(saleMan, isToheo, 1, 0, 0, "SEOUL");
}

// 취득세 + 지방교육세 + 농어촌특별세 추정 (가격 구간·보유 주택 수·전용면적 85㎡ 초과 여부 반영)
function calcAcqTaxDetail(priceMan, areaM2, houses, isToheo) {
  var price = Number(priceMan) || 0;
  var area = Number(areaM2 || 84);
  var h = Number(houses || 1);
  var over85 = area > 85;
  var acqRate = 0.01, eduRate = 0.001, nongRate = 0.0;
  var tag = "1주택 · 6억 이하 1.0%";
  var note = "";
  if (h >= 4) {
    acqRate = 0.12; eduRate = 0.004; nongRate = over85 ? 0.006 : 0.0;
    tag = "4주택+ 중과 " + ((acqRate + eduRate + nongRate) * 100).toFixed(1) + "%";
    note = "취득세 12.0% + 지방교육세 0.4%" + (over85 ? " + 농어촌특별세 0.6%(전용 85㎡ 초과)" : " · 농특세 없음(전용 85㎡ 이하)");
  } else if (h === 3 || (h === 2 && isToheo)) {
    acqRate = 0.08; eduRate = 0.004; nongRate = over85 ? 0.006 : 0.0;
    tag = h + "주택 " + (h === 2 ? "규제지역 " : "") + "중과 " + ((acqRate + eduRate + nongRate) * 100).toFixed(1) + "%";
    note = "취득세 8.0% + 지방교육세 0.4%" + (over85 ? " + 농어촌특별세 0.6%(전용 85㎡ 초과)" : " · 농특세 없음(전용 85㎡ 이하)");
  } else {
    var baseRate;
    if (price <= 60000) { baseRate = 0.01; tag = "6억 이하 1.0%"; }
    else if (price <= 90000) {
      baseRate = ((price / 10000) * 2 / 3 - 3) / 100;
      tag = "6~9억 누진 " + ((baseRate + baseRate * 0.1 + (over85 ? 0.002 : 0)) * 100).toFixed(2) + "%";
    } else { baseRate = 0.03; tag = "9억 초과 3.0%"; }
    acqRate = baseRate;
    eduRate = baseRate * 0.1;
    nongRate = over85 ? 0.002 : 0.0;
    tag = (h === 2 ? "2주택 비규제 일반세율 · " : "1주택 · ") + tag;
    note = "취득세 " + (acqRate * 100).toFixed(2) + "% + 지방교육세 " + (eduRate * 100).toFixed(2) + "%(취득세의 10%)" + (over85 ? " + 농어촌특별세 0.2%(전용 85㎡ 초과)" : " · 농어촌특별세 없음(전용 85㎡ 이하)");
    if (h === 2) note += " · 2주택 조정지역(규제지역)은 8.4%/9.0% 중과";
  }
  var acq = Math.round(price * acqRate);
  var edu = Math.round(price * eduRate);
  var nong = Math.round(price * nongRate);
  return {
    acq: acq, edu: edu, nong: nong, total: acq + edu + nong,
    rate: acqRate + eduRate + nongRate,
    acqRate: acqRate, eduRate: eduRate, nongRate: nongRate,
    over85: over85, tag: tag, note: note
  };
}

function calcDynamicAcqTax(priceMan, areaM2, houses, isToheo) {
  return calcAcqTaxDetail(priceMan, areaM2, houses, isToheo).total;
}

// 중개보수 상한요율 추정 + 부가세 10%
function calcBrokerageFeeDetail(priceMan) {
  var price = Number(priceMan) || 0;
  var rate = 0.005, band = "2억 미만 0.5%";
  if (price >= 150000) { rate = 0.007; band = "15억 이상 0.7%"; }
  else if (price >= 120000) { rate = 0.006; band = "12억~15억 0.6%"; }
  else if (price >= 90000) { rate = 0.005; band = "9억~12억 0.5%"; }
  else if (price >= 20000) { rate = 0.004; band = "2억~9억 0.4%"; }
  var fee = Math.round(price * rate);
  var vat = Math.round(fee * 0.10);
  return {
    fee: fee, vat: vat, total: fee + vat, rate: rate, band: band,
    note: "상한요율 " + band + " + 부가세 10%"
  };
}

function loanAmountForRule(priceMan, incomeMan, rule) {
  if (!rule || !(rule.ltv > 0)) return 0;
  var price = Number(priceMan) || 0;
  var ltvCap = Math.floor(price * rule.ltv);
  var regCap = 999999;
  if (rule.capKind === "local6") regCap = 60000;
  else if (rule.capKind === "tier") regCap = loanPriceCapMan(price);
  var dsrCap = (incomeMan && incomeMan > 0) ? Math.floor(incomeMan * 6.0) : 999999;
  return Math.max(0, Math.min(ltvCap, regCap, dsrCap));
}
function calcDynamicLoan(priceMan, isToheo, houses, incomeMan, firstHome, group) {
  var price = Number(priceMan) || 0;
  if (!firstHome) {
    return loanAmountForRule(price, incomeMan, getLoanRule(isToheo, houses, 0, group, price));
  }
  // 생애최초는 무주택 기준. 생애최초 우대가 유리할 때만 자동 적용하고,
  // 불리한 구간(고가·수도권 비규제 등)은 일반 무주택 70% 한도를 그대로 쓴다 (같은 DSR 상한 적용).
  var generalLoan = loanAmountForRule(price, incomeMan, getLoanRule(isToheo, 1, 0, group, price));
  var firstLoan = loanAmountForRule(price, incomeMan, getLoanRule(isToheo, 1, 1, group, price));
  return Math.max(generalLoan, firstLoan);
}
function getEffectiveLoanRule(isToheo, houses, firstHome, group, priceMan, incomeMan) {
  var price = Number(priceMan) || 0;
  if (!firstHome) return getLoanRule(isToheo, houses, 0, group, price);
  var fr = getLoanRule(isToheo, 1, 1, group, price);
  var gr = getLoanRule(isToheo, 1, 0, group, price);
  var fl = loanAmountForRule(price, incomeMan, fr);
  var gl = loanAmountForRule(price, incomeMan, gr);
  if (gl >= fl) {
    return { firstHome: true, appliedGeneral: true, local: gr.local, ltvPct: gr.ltvPct, ltv: gr.ltv,
      capKind: gr.capKind, capMan: gr.capMan, label: gr.label, note: gr.note || "" };
  }
  return { firstHome: fr.firstHome, appliedGeneral: false, local: fr.local, ltvPct: fr.ltvPct, ltv: fr.ltv,
    capKind: fr.capKind, capMan: fr.capMan, label: fr.label, note: fr.note };
}

function syncFirstHomeBtn() {
  var fb = document.getElementById("firstHomeBtn");
  if (!fb) return;
  fb.classList.toggle("active", !!curFirstHome);
  fb.setAttribute("aria-pressed", curFirstHome ? "true" : "false");
}
function syncLoanRuleHint() {
  var el = document.getElementById("loanRuleHint");
  if (!el) return;
  if (curFirstHome) {
    el.innerText = "생애최초(무주택) LTV · 지방 비규제 80%(최대 6억) / 수도권·규제지역 70%(15억↓ 6억 · 15~25억 4억 · 25억↑ 2억) · 수도권·규제지역은 6개월 내 전입 의무 · 생애최초 우대가 유리할 때 자동 적용 (불리한 구간은 일반 기준)";
  } else if (curHouses === 1) {
    el.innerText = "LTV · 비규제 70% / 규제지역(토허제) 무주택·처분조건부 1주택 40%(시가별 6·4·2억 상한) · 규제지역 2주택 이상 0%";
  } else {
    el.innerText = "LTV · 비규제 " + curHouses + "주택 60% / 규제지역(토허제) " + curHouses + "주택 0%";
  }
}
function setHouses(h) {
  curHouses = h;
  if (h >= 2) curFirstHome = 0;
  document.querySelectorAll(".house-btn").forEach(function(el) {
    el.classList.toggle("active", parseInt(el.getAttribute("data-h"), 10) === h);
  });
  syncFirstHomeBtn();
  showLimit = 25;
  renderAll();
}
function toggleFirstHome() {
  curFirstHome = curFirstHome ? 0 : 1;
  if (curFirstHome) curHouses = 1;
  document.querySelectorAll(".house-btn").forEach(function(el) {
    el.classList.toggle("active", parseInt(el.getAttribute("data-h"), 10) === curHouses);
  });
  syncFirstHomeBtn();
  showLimit = 25;
  renderAll();
}

function setIncome(inc) {
  curIncome = inc;
  document.querySelectorAll(".inc-btn").forEach(function(el) {
    el.classList.toggle("active", parseInt(el.getAttribute("data-inc"), 10) === inc);
  });
  showLimit = 25;
  renderAll();
}

// ── 첫 화면 대표 조건 프리셋 ──
var QUICK_PRESETS = {
  cash1_inc5_first: { cash: 10000, inc: 5000, first: 1 },
  cash2_inc6: { cash: 20000, inc: 6000 },
  cash3_inc8: { cash: 30000, inc: 8000 },
  cash5_inc10: { cash: 50000, inc: 10000 }
};
// 6억~20억 가로 스크롤 칩: 현금만 바꾸고 현재 연소득·주택 수·필터는 그대로 둔다
var QUICK_CASH_STRIP = {
  cash6: 60000, cash8: 80000, cash10: 100000, cash12: 120000,
  cash14: 140000, cash16: 160000, cash18: 180000, cash20: 200000
};
function syncQuickPresets() {
  document.querySelectorAll(".preset-chip").forEach(function(el) {
    var p = QUICK_PRESETS[el.getAttribute("data-preset")];
    var on = !!p && Number(curCash) === p.cash && Number(curIncome) === p.inc && (curFirstHome ? 1 : 0) === (p.first ? 1 : 0);
    el.classList.toggle("active", on);
    el.setAttribute("aria-pressed", on ? "true" : "false");
  });
  document.querySelectorAll(".preset-more-chip").forEach(function(el) {
    var v = QUICK_CASH_STRIP[el.getAttribute("data-more-preset")];
    var on = v != null && Number(curCash) === v;
    el.classList.toggle("active", on);
    el.setAttribute("aria-pressed", on ? "true" : "false");
  });
}
function applyQuickPreset(id) {
  var p = QUICK_PRESETS[id];
  if (!p) return;
  curCash = p.cash;
  curIncome = p.inc;
  curFirstHome = p.first ? 1 : 0;
  if (curFirstHome) curHouses = 1;
  var cashPresets = [10000, 20000, 30000, 50000, 100000];
  var inCashPreset = cashPresets.indexOf(curCash) !== -1;
  document.querySelectorAll(".bud-btn").forEach(function(el) {
    if (el.getAttribute("data-v") == null) return;
    el.classList.toggle("active", parseInt(el.getAttribute("data-v"), 10) === curCash);
  });
  var customBtn = document.getElementById("btnCustomCash");
  if (customBtn) customBtn.classList.toggle("active", !inCashPreset);
  var customWrap = document.getElementById("customCashWrap");
  if (customWrap) customWrap.style.display = inCashPreset ? "none" : "block";
  var cashNum = document.getElementById("cashNum");
  if (cashNum) cashNum.value = curCash;
  var cashRange = document.getElementById("cashRange");
  if (cashRange) cashRange.value = clampCashValue(curCash);
  var cashLbl = document.getElementById("customCashLabel");
  if (cashLbl) cashLbl.innerText = fmtEok(curCash);
  document.querySelectorAll(".house-btn").forEach(function(el) {
    el.classList.toggle("active", parseInt(el.getAttribute("data-h"), 10) === curHouses);
  });
  if (typeof syncFirstHomeBtn === "function") syncFirstHomeBtn();
  document.querySelectorAll(".inc-btn").forEach(function(el) {
    el.classList.toggle("active", parseInt(el.getAttribute("data-inc"), 10) === curIncome);
  });
  showLimit = 25;
  if (typeof pristineLanding !== "undefined") pristineLanding = false;
  renderAll();
  if (window && typeof window.radarTrack === "function") {
    window.radarTrack("input_start", {}, true);
    window.radarTrack("preset_click", { preset: id });
  }
  collapseFilterPanel();
}
function applyCashStripPreset(id) {
  var cash = QUICK_CASH_STRIP[id];
  if (cash == null) return;
  if (!curIncome || Number(curIncome) <= 0) curIncome = 10000;
  curCash = cash;
  var cashPresets = [10000, 20000, 30000, 50000, 100000];
  var inCashPreset = cashPresets.indexOf(curCash) !== -1;
  document.querySelectorAll(".bud-btn").forEach(function(el) {
    if (el.getAttribute("data-v") == null) return;
    el.classList.toggle("active", parseInt(el.getAttribute("data-v"), 10) === curCash);
  });
  var customBtn = document.getElementById("btnCustomCash");
  if (customBtn) customBtn.classList.toggle("active", !inCashPreset);
  var customWrap = document.getElementById("customCashWrap");
  if (customWrap) customWrap.style.display = inCashPreset ? "none" : "block";
  var cashNum = document.getElementById("cashNum");
  if (cashNum) cashNum.value = curCash;
  var cashRange = document.getElementById("cashRange");
  if (cashRange) cashRange.value = clampCashValue(curCash);
  var cashLbl = document.getElementById("customCashLabel");
  if (cashLbl) cashLbl.innerText = fmtEok(curCash);
  document.querySelectorAll(".inc-btn").forEach(function(el) {
    el.classList.toggle("active", parseInt(el.getAttribute("data-inc"), 10) === curIncome);
  });
  showLimit = 25;
  if (typeof pristineLanding !== "undefined") pristineLanding = false;
  renderAll();
  if (window && typeof window.radarTrack === "function") {
    window.radarTrack("input_start", {}, true);
    window.radarTrack("preset_click", { preset: id });
  }
  collapseFilterPanel();
}

// 진짜 필요 현금 = 자기자본(매매가 - 대출한도, 갭투자는 갭) + 취득세·부대비용(취득세+교육세+농특세 + 중개보수+VAT) 추정
function calcRealCashInfo(d, mode) {
  var isToheo = d[26] === 1;
  var sale = Number(d[6]) || 0;
  var area = Number(d[25] || 84);
  var tax = calcAcqTaxDetail(sale, area, curHouses, isToheo);
  var fee = calcBrokerageFeeDetail(sale);
  var extra = tax.total + fee.total;
  var m = mode || curMode;
  var info = {
    mode: m, sale: sale, area: area, isToheo: isToheo,
    tax: tax, fee: fee, extra: extra,
    equity: 0, loan: 0, gap: Number(d[9] || 0),
    blocked: false, nodata: false, realCash: 0
  };
  if (m === "GAP") {
    if (isToheo || curHouses >= 3) { info.blocked = true; return info; }
    if (info.gap <= 0) { info.nodata = true; return info; }
    info.equity = info.gap;
    info.realCash = info.gap + extra;
  } else {
    info.loan = calcDynamicLoan(sale, isToheo, curHouses, curIncome, curFirstHome, d[1]);
    info.equity = sale - info.loan;
    info.realCash = info.equity + extra;
  }
  return info;
}

function calcRealBurden(d, mode) {
  var info = calcRealCashInfo(d, mode);
  if (info.blocked) return -1;
  if (info.nodata) return 0;
  return info.realCash;
}

function addExtraCash(addMan) {
  curCash = clampCashValue(curCash + addMan);
  document.getElementById("cashNum").value = curCash;
  document.getElementById("cashRange").value = clampCashValue(curCash);
  document.getElementById("customCashLabel").innerText = fmtEok(curCash);
  document.getElementById("customCashWrap").style.display = "block";
  document.querySelectorAll(".bud-btn[data-v]").forEach(function(el) { el.classList.remove("active"); });
  document.getElementById("btnCustomCash").classList.add("active");
  showLimit = 25;
  renderAll();
}


// ── 내 조건 저장 · 새로 열린 집 · 문턱 단지 (로그인 없이 브라우저 저장) ──
var THRESHOLD_BAND_MAN = 5000;
var __savedCondCache = null;
var __savedCondLoaded = false;
var __cmpCache = { savedRef: null, rowsRef: null, key: "", result: null };
var __thrCache = { rowsRef: null, key: "", list: [] };

function localDateStr(d) {
  d = d || new Date();
  return d.getFullYear() + "-" + ("0" + (d.getMonth() + 1)).slice(-2) + "-" + ("0" + d.getDate()).slice(-2);
}
function fmtSavedDate(iso) {
  if (!iso) return "";
  var d = new Date(iso);
  if (isNaN(d.getTime())) return String(iso).slice(0, 10);
  return localDateStr(d);
}
function sanitizeCond(c) {
  c = (c && typeof c === "object") ? c : {};
  var mode = (c.mode === "GAP") ? "GAP" : "LIVE";
  var regRaw = String(c.reg == null ? "ALL" : c.reg);
  var reg = (typeof canonicalRegion === "function") ? canonicalRegion(regRaw) : regRaw.replace(/[^A-Za-z0-9_,-]/g, "").slice(0, 80).toUpperCase();
  if (["ALL", "SEOUL", "METRO", "BUSAN", "DAEGU", "DAEJEON", "GWANGJU", "ULSAN", "LOCAL", "GYEONGGI", "INCHEON"].indexOf(reg) === -1) {
    if (reg.indexOf(",") !== -1) {
      var okRegs = ["SEOUL", "GYEONGGI", "INCHEON", "BUSAN", "DAEGU", "DAEJEON", "GWANGJU", "ULSAN", "LOCAL"];
      var validRegs = reg.split(",").filter(function(x) { return okRegs.indexOf(x) !== -1; });
      reg = validRegs.length ? validRegs.join(",") : "ALL";
    } else reg = "ALL";
  }
  var sggs = [];
  var rawSggs = c.sggs;
  if (typeof rawSggs === "string") rawSggs = rawSggs.split(",");
  if (rawSggs && rawSggs.length) {
    for (var si = 0; si < rawSggs.length && sggs.length < 80; si++) {
      var sg = String(rawSggs[si] == null ? "" : rawSggs[si]).replace(/[<>"'`]/g, "").trim().slice(0, 24);
      if (sg && sggs.indexOf(sg) === -1) sggs.push(sg);
    }
    sggs.sort();
  }
  var cash = Number(c.cash);
  if (!isFinite(cash) || cash < 0) cash = 0;
  cash = Math.round(cash);
  var houses = parseInt(c.houses, 10);
  if (!(houses >= 1 && houses <= 4)) houses = 1;
  var first = (c.first === 1 || c.first === true || c.first === "1" || c.first === "true") ? 1 : 0;
  if (first) houses = 1; // 생애최초는 무주택 구입 기준
  var inc = Number(c.inc);
  if (!isFinite(inc) || inc < 0) inc = 0;
  var goal = String(c.goal || "MAX").toUpperCase();
  if (["MAX", "REBOUND", "BARGAIN", "SURGE", "SAFE", "NEWBIG"].indexOf(goal) === -1) goal = "MAX";
  var hh300 = (c.hh300 === undefined || c.hh300 === null) ? true : !(c.hh300 === 0 || c.hh300 === "0" || c.hh300 === false || c.hh300 === "false");
  var net = Number(c.net);
  if (!isFinite(net) || net < 0) net = 0;
  return { mode: mode, reg: reg, sggs: sggs, cash: cash, houses: houses, first: first, inc: inc, goal: goal, hh300: hh300, net: Math.round(net) };
}
function currentCond() {
  return sanitizeCond({ mode: curMode, reg: curRegion, cash: curCash, houses: curHouses, first: curFirstHome, inc: curIncome, goal: curGoal, hh300: curHh300, net: curNetMonthly,
    sggs: (typeof curSggs !== "undefined" && curSggs) ? curSggs : [] });
}
function condKey(c) {
  c = sanitizeCond(c);
  return [c.mode, c.reg, c.cash, c.houses, c.first ? 1 : 0, c.inc, c.goal, c.hh300 ? 1 : 0, c.net, (c.sggs || []).join(",")].join("|");
}
function shortCashText(v) {
  v = Math.round(Number(v) || 0);
  if (v >= 10000) return (Math.round((v / 10000) * 10) / 10) + "억";
  return v.toLocaleString() + "만 원";
}
function shortIncomeText(v) {
  v = Number(v) || 0;
  if (v <= 0) return "소득 제한 없음";
  if (v >= 10000) return "연봉 " + (Math.round((v / 10000) * 10) / 10) + "억";
  return "연봉 " + (Math.round((v / 1000) * 10) / 10) + "천만";
}
function condShortLabel(c) {
  c = sanitizeCond(c);
  var parts = [c.mode === "LIVE" ? "실거주" : "갭투자", filterRegionLabel(c.reg), "현금 " + shortCashText(c.cash), shortIncomeText(c.inc)];
  if (c.first) parts.push("생애최초");
  else if (c.houses >= 2) parts.push(filterHouseLabel(c.houses));
  if (c.goal && c.goal !== "MAX") parts.push(filterGoalLabel(c.goal));
  return parts.join(" · ");
}
function withCond(cond, fn) {
  var keepMode = curMode, keepHouses = curHouses, keepInc = curIncome, keepFirst = curFirstHome;
  curMode = cond.mode; curHouses = cond.first ? 1 : cond.houses; curIncome = cond.inc; curFirstHome = cond.first ? 1 : 0;
  try { return fn(); }
  finally { curMode = keepMode; curHouses = keepHouses; curIncome = keepInc; curFirstHome = keepFirst; }
}
function passGoalFilter(d, goal) {
  if (goal === "BARGAIN" && d[13] < 70 && d[17] !== "DROP" && d[17] !== "KB_LOW") return false;
  if (goal === "SURGE" && d[17] !== "SURGE" && d[17] !== "KB_TOP") return false;
  if (goal === "SAFE" && (d[8] <= 0 || d[8] > 78 || d[21] === "RED")) return false;
  if (goal === "REBOUND") {
    var hasDrop = (d[13] >= 72 || d[17] === "DROP" || d[17] === "KB_LOW");
    var hasSupport = (d[8] >= 58.0 && d[8] <= 78.0 && d[21] !== "RED");
    if (!hasDrop || !hasSupport) return false;
  }
  if (goal === "NEWBIG") {
    var yr = d[27] ? parseInt(String(d[27]).slice(0, 4), 10) : 0;
    if (Number(d[5]) < 1000 || yr < 2016) return false;
  }
  return true;
}
function passCoreFilters(d, cond) {
  if (!d) return false;
  if (!matchRegion(d, cond.reg)) return false;
  if (typeof matchSgg === "function" && !matchSgg(d, cond.sggs)) return false;
  if (cond.hh300 && Number(d[5] || 0) < 300) return false;
  if (cond.mode === "GAP" && Number(d[8] || 0) <= 0) return false;
  if (!passGoalFilter(d, cond.goal)) return false;
  return true;
}
function eligibleUnder(cond) {
  cond = sanitizeCond(cond);
  var out = {};
  withCond(cond, function() {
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
function nearThresholdUnder(cond, band, useAdv) {
  cond = sanitizeCond(cond);
  band = Number(band);
  if (!(band > 0)) band = THRESHOLD_BAND_MAN;
  var list = [];
  withCond(cond, function() {
    for (var i = 0; i < ROWS.length; i++) {
      var d = ROWS[i];
      if (!passCoreFilters(d, cond)) continue;
      if (useAdv && !passAdvFilters(d)) continue;
      var req = calcRealBurden(d, cond.mode);
      if (!(req > 0)) continue;
      var need = req - cond.cash;
      if (need > 0 && need <= band) list.push({ cid: d[0], req: req, need: need, sale: Number(d[6]) || 0 });
    }
  });
  list.sort(function(a, b) { if (a.need !== b.need) return a.need - b.need; return b.sale - a.sale; });
  return list;
}
function thresholdFor(cond) {
  var c = sanitizeCond(cond);
  var key = condKey(c) + "|" + THRESHOLD_BAND_MAN;
  if (__thrCache.rowsRef === ROWS && __thrCache.key === key) return __thrCache.list;
  var list = nearThresholdUnder(c, THRESHOLD_BAND_MAN, false);
  __thrCache = { rowsRef: ROWS, key: key, list: list };
  return list;
}
function thresholdForCurrent() {
  var c = currentCond();
  var advKey = [curSgg, curAgeF, curHhF, curPriceF, (curAreaB || []).join(",")].join("|");
  var key = condKey(c) + "|" + advKey + "|" + THRESHOLD_BAND_MAN;
  if (__thrCache.rowsRef === ROWS && __thrCache.key === key) return __thrCache.list;
  var list = nearThresholdUnder(c, THRESHOLD_BAND_MAN, true);
  __thrCache = { rowsRef: ROWS, key: key, list: list };
  return list;
}
function getSavedCondition() {
  if (__savedCondLoaded) return __savedCondCache;
  __savedCondLoaded = true;
  var saved = null;
  try { saved = JSON.parse(localStorage.getItem("jikno_saved_condition") || "null"); } catch (e) { saved = null; }
  if (!saved || typeof saved !== "object" || !saved.cond || !saved.items || typeof saved.items !== "object") saved = null;
  if (saved) {
    var rawCash = Number(saved.cond.cash);
    if (!isFinite(rawCash) || rawCash < 0) saved = null;
  }
  __savedCondCache = saved;
  return saved;
}
function buildConditionSnapshot(cond) {
  var c = sanitizeCond(cond);
  var snap = {};
  for (var i = 0; i < ROWS.length; i++) {
    var d = ROWS[i];
    if (!d) continue;
    if (!matchRegion(d, c.reg)) continue;
    if (typeof matchSgg === "function" && !matchSgg(d, c.sggs)) continue;
    if (c.hh300 && Number(d[5] || 0) < 300) continue;
    var sale = Number(d[6]) || 0;
    var jeonse = Number(d[7]) || 0;
    if (sale <= 0 && jeonse <= 0) continue;
    snap[d[0]] = [sale, jeonse];
  }
  return snap;
}
function saveMyCondition() {
  if (!isFullLoaded) {
    showAppToast("단지 데이터를 아직 불러오는 중이에요. 잠시 후 다시 저장해 주세요.");
    return false;
  }
  var cond = currentCond();
  var items = eligibleUnder(cond);
  var savedAt = new Date().toISOString();
  try {
    var snap = buildConditionSnapshot(cond);
    localStorage.setItem("jikno_saved_condition", JSON.stringify({ v: 2, cond: cond, savedAt: savedAt, items: items, snap: snap }));
    __savedCondLoaded = false;
    __cmpCache = { savedRef: null, rowsRef: null, key: "", result: null };
    showAppToast("내 조건을 이 브라우저에 저장했어요. 다음에 들어오면 새로 열린 집과 이유를 알려드릴게요.");
    renderNewOpenBanner();
    showPwaBanner(deferredPrompt ? "prompt" : (isIosSafariBrowser() ? "ios" : "guide"));
    return true;
  } catch (e1) {
    try {
      localStorage.setItem("jikno_saved_condition", JSON.stringify({ v: 2, cond: cond, savedAt: savedAt, items: items }));
      __savedCondLoaded = false;
      __cmpCache = { savedRef: null, rowsRef: null, key: "", result: null };
      showAppToast("내 조건을 저장했어요. 저장 공간이 부족해 변화 이유 스냅샷은 생략했어요.");
      renderNewOpenBanner();
      showPwaBanner(deferredPrompt ? "prompt" : (isIosSafariBrowser() ? "ios" : "guide"));
      return true;
    } catch (e2) {
      showAppToast("저장하지 못했어요. 브라우저 저장 공간을 확인해 주세요.");
      return false;
    }
  }
}
function fmtDeltaMan(man) {
  man = Math.round(Math.abs(Number(man) || 0));
  if (man <= 0) return "0만";
  if (man >= 10000) {
    var e = Math.floor(man / 10000);
    var r = man % 10000;
    return e + "억" + (r > 0 ? " " + r.toLocaleString() + "만" : "");
  }
  return man.toLocaleString() + "만";
}
// 이전 저장 스냅샷(시세·전세)과 지금 데이터를 비교해 확인되는 이유만 짧은 태그로 만든다.
// 스냅샷이 없거나 가격·전세가 그대로면 새로 열린 집은 태그를 생략한다(추측 금지).
function reasonForChange(d, prev, prevReq, curReq, isNew, mode) {
  var parts = [];
  var ps = prev ? (Number(prev[0]) || 0) : 0;
  var pj = prev ? (Number(prev[1]) || 0) : 0;
  var cs = Number(d[6]) || 0;
  var cj = Number(d[7]) || 0;
  if (ps > 0 && cs > 0) {
    if (cs < ps) parts.push("시세 -" + fmtDeltaMan(ps - cs));
    else if (cs > ps) parts.push("시세 +" + fmtDeltaMan(cs - ps));
  }
  if (mode === "GAP" && pj > 0 && cj > 0) {
    if (cj > pj) parts.push("전세 +" + fmtDeltaMan(cj - pj) + " 갭축소");
    else if (cj < pj) parts.push("전세 -" + fmtDeltaMan(pj - cj) + " 갭확대");
  }
  if (parts.length === 0 && !isNew && prevReq > 0 && curReq > 0 && curReq !== prevReq) {
    parts.push("실부담 " + (curReq < prevReq ? "-" : "+") + fmtDeltaMan(Math.abs(curReq - prevReq)));
  }
  return parts.slice(0, 2).join(" · ");
}
function compareSavedCondition() {
  var saved = getSavedCondition();
  if (!saved) return null;
  var cond = sanitizeCond(saved.cond);
  var savedAt = typeof saved.savedAt === "string" ? saved.savedAt : "";
  var cacheKey = savedAt + "|" + condKey(cond);
  if (__cmpCache.savedRef === saved && __cmpCache.rowsRef === ROWS && __cmpCache.key === cacheKey) return __cmpCache.result;
  var today = eligibleUnder(cond);
  var savedItems = (saved.items && typeof saved.items === "object") ? saved.items : {};
  var snap = (saved.snap && typeof saved.snap === "object") ? saved.snap : null;
  var hasOwn = Object.prototype.hasOwnProperty;
  var newOnes = [], dropped = [];
  Object.keys(today).forEach(function(id) {
    var cur = today[id];
    if (!hasOwn.call(savedItems, id)) { newOnes.push(id); return; }
    var prev = Number(savedItems[id]);
    if (isFinite(prev) && prev > 0 && cur < prev) dropped.push(id);
  });
  function saleOf(id) { var d = ROW_MAP.get(id); return d ? (Number(d[6]) || 0) : 0; }
  newOnes.sort(function(a, b) { return saleOf(b) - saleOf(a) || today[a] - today[b]; });
  dropped.sort(function(a, b) { return (Number(savedItems[b]) - today[b]) - (Number(savedItems[a]) - today[a]) || saleOf(b) - saleOf(a); });
  var reasons = {};
  newOnes.forEach(function(id) {
    var d = ROW_MAP.get(id); if (!d) return;
    var prev = (snap && hasOwn.call(snap, id)) ? snap[id] : null;
    var tag = reasonForChange(d, prev, 0, today[id], true, cond.mode);
    if (tag) reasons[id] = tag;
  });
  dropped.forEach(function(id) {
    var d = ROW_MAP.get(id); if (!d) return;
    var prev = (snap && hasOwn.call(snap, id)) ? snap[id] : null;
    var tag = reasonForChange(d, prev, Number(savedItems[id]) || 0, today[id], false, cond.mode);
    if (tag) reasons[id] = tag;
  });
  var result = { saved: saved, cond: cond, savedAt: savedAt, today: today, newOnes: newOnes, dropped: dropped, reasons: reasons, threshold: thresholdFor(cond) };
  __cmpCache = { savedRef: saved, rowsRef: ROWS, key: cacheKey, result: result };
  return result;
}
function renderNewOpenItem(kind, d, id, metaHtml) {
  var kindCls = kind === "new" ? "new" : "drop";
  var kindTxt = kind === "new" ? "새로 열림" : "실부담 하락";
  var name = (d[2] || "") + " " + (d[3] || "") + " " + (d[4] || "");
  return '<button type="button" class="no-item" data-open-cid="' + escHtml(id) + '">' +
    '<span class="no-item-top"><span class="no-kind ' + kindCls + '">' + kindTxt + '</span><span class="no-item-name">' + escHtml(name) + '</span></span>' +
    '<span class="no-item-meta">' + metaHtml + '</span></button>';
}
function renderNewOpenBanner() {
  var el = document.getElementById("newOpenBanner");
  if (!el) return;
  if (curView !== "FILTER") { el.style.display = "none"; return; }
  if (!isFullLoaded) { el.style.display = "none"; return; }
  var cmp = null;
  try { cmp = compareSavedCondition(); } catch (e) { cmp = null; }
  if (!cmp) { el.style.display = "none"; el.innerHTML = ""; return; }
  var newOnes = cmp.newOnes, dropped = cmp.dropped;
  var dateTxt = fmtSavedDate(cmp.savedAt) || "저장 시점";
  var condTxt = condShortLabel(cmp.cond);
  var html = '<span class="no-eyebrow">내 조건 알림</span>';
  if (newOnes.length === 0 && dropped.length === 0) {
    html += '<strong class="no-title">저장한 조건으로 새로 열린 집은 아직 없어요.</strong>';
    html += '<span class="no-desc">' + escHtml(dateTxt) + ' 저장 · ' + escHtml(condTxt) + ' 기준으로 오늘 데이터와 비교했어요. 내일 다시 오면 바뀐 단지를 알려드릴게요.</span>';
  } else {
    var titleParts = [];
    if (newOnes.length > 0) titleParts.push("새로 열린 집 " + newOnes.length + "곳");
    if (dropped.length > 0) titleParts.push("실부담이 내려간 단지 " + dropped.length + "곳");
    html += '<strong class="no-title">' + titleParts.join(", ") + '</strong>';
    html += '<span class="no-desc">' + escHtml(dateTxt) + ' 저장 · ' + escHtml(condTxt) + ' 기준으로 오늘 데이터와 비교했어요.</span>';
    html += '<div class="no-list">';
    var shownNew = newOnes.slice(0, 3);
    var shownDrop = dropped.slice(0, 3);
    shownNew.forEach(function(id) {
      var d = ROW_MAP.get(id); if (!d) return;
      var reason = (cmp.reasons && Object.prototype.hasOwnProperty.call(cmp.reasons, id)) ? cmp.reasons[id] : "";
      var meta = "실부담 " + fmtEok(cmp.today[id]) + (reason ? ' <span class="reason-tag">' + escHtml(reason) + '</span>' : "") + (Number(d[8]) >= 80 ? ' <span class="j-warn-badge">⚠ 전세가율 ' + d[8] + '% 역전세 주의</span>' : "");
      html += renderNewOpenItem("new", d, id, meta);
    });
    shownDrop.forEach(function(id) {
      var d = ROW_MAP.get(id); if (!d) return;
      var prevVal = Number(cmp.saved.items[id]);
      var reason = (cmp.reasons && Object.prototype.hasOwnProperty.call(cmp.reasons, id)) ? cmp.reasons[id] : "";
      var meta = "실부담 " + fmtEok(prevVal) + " → " + fmtEok(cmp.today[id]) + (reason ? ' <span class="reason-tag">' + escHtml(reason) + '</span>' : "") + (Number(d[8]) >= 80 ? ' <span class="j-warn-badge">⚠ 전세가율 ' + d[8] + '% 역전세 주의</span>' : "");
      html += renderNewOpenItem("drop", d, id, meta);
    });
    html += '</div>';
    var hidden = (newOnes.length - shownNew.length) + (dropped.length - shownDrop.length);
    if (hidden > 0) html += '<span class="no-more">외 ' + hidden.toLocaleString() + '곳 더 있어요</span>';
  }
  if (condKey(currentCond()) !== condKey(cmp.cond)) {
    html += '<div class="no-note">지금 화면에 선택한 조건과 달라요. <button type="button" class="no-link" onclick="applySavedCondition()">저장한 조건 불러오기</button></div>';
  }
  html += '<div class="no-actions"><button type="button" class="no-btn" onclick="saveMyCondition()">오늘 기준으로 다시 저장</button><button type="button" class="no-btn no-btn-cyan" onclick="copyConditionSummary()">요약 + 링크 복사</button></div>';
  el.innerHTML = html;
  el.style.display = "block";
}
function renderThresholdCard() {
  var el = document.getElementById("thresholdCard");
  if (!el) return;
  if (curView !== "FILTER") { el.style.display = "none"; return; }
  if (!isFullLoaded) { el.style.display = "none"; return; }
  var cond = currentCond();
  var list = thresholdForCurrent();
  if (!list || list.length === 0) { el.style.display = "none"; el.innerHTML = ""; return; }
  var shown = list.slice(0, 3);
  var cashTxt = cond.cash > 0 ? fmtEok(cond.cash) : "0원";
  var html = '<span class="thr-eyebrow">문턱 단지</span>' +
    '<strong class="thr-title">조금만 더 모으면 열리는 집 ' + list.length.toLocaleString() + '곳</strong>' +
    '<span class="thr-desc">보유 현금 ' + escHtml(cashTxt) + ' 기준으로 ' + escHtml(fmtEok(THRESHOLD_BAND_MAN)) + ' 이내만 더 모으면 되는 단지예요. 부족액이 적은 순서로 보여드려요.</span>' +
    '<div class="thr-list">';
  shown.forEach(function(it) {
    var d = ROW_MAP.get(it.cid);
    if (!d) return;
    html += '<button type="button" class="thr-item" data-thr-cid="' + escHtml(it.cid) + '">' +
      '<span class="thr-top"><span class="thr-name">' + escHtml((d[2] || "") + " " + (d[3] || "") + " " + (d[4] || "")) + '</span><span class="thr-need">+' + escHtml(fmtEok(it.need)) + ' 더 필요</span></span>' +
      '<span class="thr-meta">실부담 ' + escHtml(fmtEok(it.req)) + ' · 매매 ' + escHtml(fmtEok(d[6])) + (Number(d[8]) >= 80 ? ' · <span class="thr-warn">⚠ 전세가율 ' + d[8] + '% 역전세 주의</span>' : '') + '</span>' +
      '</button>';
  });
  html += '</div>';
  if (list.length > shown.length) html += '<span class="thr-more">외 ' + (list.length - shown.length).toLocaleString() + '곳 더 있어요</span>';
  el.innerHTML = html;
  el.style.display = "block";
}
function applyCondToCurrent(c) {
  c = sanitizeCond(c);
  curMode = c.mode; curRegion = c.reg; curCash = c.cash; curHouses = c.houses; curFirstHome = c.first ? 1 : 0; curIncome = c.inc; curGoal = c.goal; curNetMonthly = c.net; curHh300 = c.hh300;
  curSggs = (c.sggs && c.sggs.length) ? c.sggs.slice() : [];
  curSgg = "ALL"; curAreaF = "ALL"; curAgeF = "ALL"; curHhF = 0; curPriceF = "ALL"; curSortF = "DEFAULT";
  var elM = document.getElementById("m-LIVE"); if (elM) elM.classList.toggle("active", curMode === "LIVE");
  var elG = document.getElementById("m-GAP"); if (elG) elG.classList.toggle("active", curMode === "GAP");
  syncRegionButtons();
  document.querySelectorAll(".goal-btn").forEach(function(el) { el.classList.toggle("active", el.getAttribute("data-g") === curGoal); });
  document.querySelectorAll(".house-btn").forEach(function(el) { el.classList.toggle("active", parseInt(el.getAttribute("data-h"), 10) === curHouses); });
  syncFirstHomeBtn();
  document.querySelectorAll(".inc-btn").forEach(function(el) { el.classList.toggle("active", parseInt(el.getAttribute("data-inc"), 10) === curIncome); });
  syncHh300Btn();
  var presets = [10000, 20000, 30000, 50000, 100000];
  var inPreset = presets.indexOf(curCash) !== -1;
  document.querySelectorAll(".bud-btn").forEach(function(el) {
    if (el.getAttribute("data-v") == null) return;
    el.classList.toggle("active", inPreset && parseInt(el.getAttribute("data-v"), 10) === curCash);
  });
  var btnCustom = document.getElementById("btnCustomCash"); if (btnCustom) btnCustom.classList.toggle("active", !inPreset);
  var wrap = document.getElementById("customCashWrap"); if (wrap) wrap.style.display = inPreset ? "none" : "block";
  var cashNum = document.getElementById("cashNum"); if (cashNum) cashNum.value = curCash;
  var cashRange = document.getElementById("cashRange"); if (cashRange) cashRange.value = clampCashValue(curCash);
  var ccLbl = document.getElementById("customCashLabel"); if (ccLbl) ccLbl.innerText = fmtEok(curCash);
  ["sggSelect", "areaSelect", "ageSelect", "hhSelect", "priceSelect"].forEach(function(id) { var el = document.getElementById(id); if (el) el.value = (id === "hhSelect") ? "0" : "ALL"; });
  var sortSel = document.getElementById("sortSelect"); if (sortSel) sortSel.value = "DEFAULT";
  var advBtn = document.getElementById("advToggleBtn"); if (advBtn) advBtn.innerText = "세부 필터 ▾";
  updateSggOptions();
  renderRegionPicker();
  showLimit = 25;
  renderAll();
}
function applySavedCondition() {
  var saved = getSavedCondition();
  if (!saved) return;
  applyCondToCurrent(saved.cond);
  showAppToast("저장했던 조건을 화면에 불러왔어요.");
}
function buildConditionSummaryBase(cond) {
  cond = sanitizeCond(cond);
  var head = (cond.mode === "LIVE" ? "실거주" : "갭투자") + " · " + filterRegionLabel(cond.reg) + ((cond.sggs && cond.sggs.length && typeof filterSggLabel === "function") ? " " + filterSggLabel(cond.sggs) : "") + (cond.first ? " · 생애최초" : (cond.houses >= 2 ? " · " + filterHouseLabel(cond.houses) : ""));
  return head + " | 현금 " + shortCashText(cond.cash) + "·" + shortIncomeText(cond.inc) + " 기준";
}
function copyConditionSummary() {
  var saved = getSavedCondition();
  var cond = null, parts = [], thrList = null, hasCmp = false, newCnt = 0, dropCnt = 0;
  if (saved) {
    try {
      var cmp = compareSavedCondition();
      if (cmp) { cond = cmp.cond; newCnt = cmp.newOnes.length; dropCnt = cmp.dropped.length; thrList = cmp.threshold; hasCmp = true; }
    } catch (e) {}
  }
  if (!cond) { cond = currentCond(); thrList = thresholdFor(cond); }
  if (hasCmp) {
    parts.push("새로 열린 집 " + newCnt + "곳");
    parts.push("실부담 하락 " + dropCnt + "곳");
  } else {
    parts.push("가능한 집 " + Object.keys(eligibleUnder(cond)).length.toLocaleString() + "곳");
  }
  if (thrList && thrList.length > 0) parts.push("문턱 단지 " + thrList.length.toLocaleString() + "곳");
  var summary = buildConditionSummaryBase(cond) + ", " + parts.join(" · ");
  var url = buildConditionLinkForCond(cond);
  return shareOrCopyLink(url, "내집컷 · " + summary, summary + "\n" + url);
}
try {
  if (window && window.addEventListener) {
    window.addEventListener("storage", function(e) {
      if (e && e.key === "jikno_saved_condition") {
        __savedCondLoaded = false;
        __cmpCache = { savedRef: null, rowsRef: null, key: "", result: null };
        renderNewOpenBanner();
      }
      if (e && e.key === "jikno_favs") {
        updateFavBadge();
        try { if (typeof V2A_ON !== "undefined" && V2A_ON && typeof V2A_VIEW !== "undefined" && V2A_VIEW === "watch") v2aRenderView("watch"); } catch (e2) {}
      }
    });
  }
} catch (e) {}
function renderAll() {
  saveFilterState();
  updateFilterSummary();
  syncLoanRuleHint();
  syncQuickPresets();
  try { if (typeof renderAreaFilterUI === "function") renderAreaFilterUI(); } catch (eArea) {}
  renderNewOpenBanner();
  renderThresholdCard();
  renderFlexCard();
  // 쿼리 조건 유입: data-lite(또는 data.js) 로딩 후 첫 렌더에서 결과로 자연스럽게 스크롤·포커스
  if (landingFocusPending && (isFullLoaded || (typeof isLiteLoaded !== "undefined" && isLiteLoaded))) {
    landingFocusPending = false;
    setTimeout(focusLandingResult, 80);
  }
  var subWrap = document.getElementById("subFilterWrap");
  if (subWrap) subWrap.style.display = (curView === "FILTER") ? "" : "none";
  updateCompareBar();
  var ruleEl = document.getElementById("ruleBanner");
  if (ruleEl) {
    if (curView === "SEARCH") {
      ruleEl.innerText = "검색 기준: 지역+단지명 조합 지원 · 표기 가격은 KB시세(또는 실거래) 기준 추정치이며 실제 매물 호가와 다를 수 있습니다.";
    } else if (curView === "FAV") {
      ruleEl.innerText = "보관 기준: 브라우저 기기(localStorage) 저장 · 현재 선택한 매수 방식(" + (curMode === "LIVE" ? "실거주" : "갭투자") + ") 실부담금 기준 자동 재계산";
    } else if (curGoal === "BARGAIN") {
      ruleEl.innerText = "급매 판정 기준: 급매점수(시세낙폭 50 + 전세가율 30 + 세대수 20) 70점 이상 또는 KB상한 대비 -8.5% 이하 단지 중 최고가순";
    } else if (curGoal === "SURGE") {
      ruleEl.innerText = "상한돌파 기준: 최근 실거래가 KB일반가 대비 +1.5% 이상 상향 체결되었거나 KB매매상한선 -1.8% 이내 근접한 단지";
    } else if (curGoal === "REBOUND") {
      ruleEl.innerText = "알짜반등 기준: 급매점수 72점↑ 또는 시세낙폭 반영 단지 중 전세가율 58~78%로 하방이 지지되는 반등 후보";
    } else if (curGoal === "NEWBIG") {
      ruleEl.innerText = "신축·대단지 기준: 1,000세대 이상 대단지 + 2016년 이후 준공(10년 이내 신축·준신축) 환금성 우수 단지";
    } else if (curGoal === "SAFE") {
      ruleEl.innerText = "전세가율 안전 기준: 전세가율 1~78% 구간(80% 이상 역전세 위험 빨간띠 제외 · 전세 데이터 미제공 단지 제외)";
    } else {
      ruleEl.innerText = "최대 가능 기준: 보유 현금(" + fmtEok(curCash) + ")으로 실부담금(대출·전세·취득세·중개비·토허제 반영) 감당 가능한 최고가 상급지순";
    }
  }
  var favs = getFavs();
  var kw = cleanStr(document.getElementById("qInput").value);
  var list = [];
  var isPopularDefault = false;

  if (curView === "FAV") {
    list = ROWS.filter(function(d) { return favs.indexOf(d[0]) !== -1 && passAreaBandFilter(d); });
  } else if (curView === "SEARCH") {
    var rawQ = (document.getElementById("qInput").value || "").trim();
    var tokens = rawQ ? rawQ.split(" ").map(cleanStr).filter(Boolean) : [];
    if (tokens.length === 0) {
      // 인기 대단지 TOP 30: 1,000세대 이상 대단지를 세대수순으로 (56세대 등 소형 단지·세대수 미확인 단지 제외)
      list = ROWS.filter(function(d) { return Number(d[5]) >= 1000; }).filter(passAreaBandFilter).sort(function(a, b) {
        if (Number(b[5]) !== Number(a[5])) return Number(b[5]) - Number(a[5]);
        return Number(b[6] || 0) - Number(a[6] || 0);
      }).slice(0, 30);
      isPopularDefault = true;
    } else {
      function isSubseq(q, str) {
        var i = 0, j = 0;
        while (i < q.length && j < str.length) {
          if (q[i] === str[j]) i++;
          j++;
        }
        return i === q.length;
      }
      list = ROWS.filter(function(d) {
        if (!passAreaBandFilter(d)) return false;
        var guShort = d[2].replace("구", "").replace("시", "");
        var hay = cleanStr(d[2] + " " + guShort + " " + d[3] + " " + d[4]);
        return tokens.every(function(tk) {
          if (hay.indexOf(tk) !== -1) return true;
          return tk.length >= 2 && isSubseq(tk, hay);
        });
      });
    }
  } else {
    list = ROWS.filter(function(d) {
      if (!matchRegion(d, curRegion)) return false;
      if (!passAdvFilters(d)) return false;
      if (curMode === "GAP" && d[8] <= 0) return false;
      var req = calcRealBurden(d, curMode);
      if (req <= 0 || req > curCash) return false;
      if (!passGoalFilter(d, curGoal)) return false;
      return true;
    });
  }

  if (!isPopularDefault) {
    list.sort(function(a, b) {
      if (b[6] !== a[6]) return b[6] - a[6];
      return b[13] - a[13] || b[5] - a[5];
    });
  }

  var statText = "";
  var bandStat = (curAreaB && curAreaB.length) ? (" · " + areaBandSummaryText()) : "";
  if (curView === "FAV") {
    statText = "저장한 관심 단지 " + list.length + "개" + bandStat;
  } else if (curView === "SEARCH") {
    statText = kw ? ("검색 결과 " + list.length.toLocaleString() + "개 단지" + bandStat) : ("인기 대단지 TOP 30 (1,000세대+) · 단지명·구·동을 입력하세요" + bandStat);
  } else {
    var modeTxt = (curMode === "LIVE") ? "실거주" : "전세 낀 갭";
    var maxPrcTxt = list.length > 0 ? (" · 최대 " + fmtEok(list[0][6]) + " 가능") : "";
    statText = modeTxt + " " + fmtEok(curCash) + " 이하" + maxPrcTxt + " (" + list.length.toLocaleString() + "개)" + ((isFullLoaded || (typeof isLiteLoaded !== "undefined" && isLiteLoaded)) ? "" : " · 로딩중");
  }
  document.getElementById("statusLine").innerText = statText;
  var applyBtnEl = document.getElementById("filterApplyBtn");
  if (applyBtnEl) {
    applyBtnEl.innerText = (curView === "FILTER" ? ("✓ 조건 적용하고 단지 목록 보기 (" + list.length.toLocaleString() + "개)") : "✓ 조건 적용하고 단지 목록 보기");
  }

  var savedReasonMap = null;
  if (curView === "FILTER") {
    try {
      var savedCmp = compareSavedCondition();
      if (savedCmp && savedCmp.reasons && condKey(currentCond()) === condKey(savedCmp.cond)) savedReasonMap = savedCmp.reasons;
    } catch (e) { savedReasonMap = null; }
  }

  var container = document.getElementById("cardList");
  if (list.length === 0) {
    if (curView === "FAV") {
      if (curAreaB && curAreaB.length && favs.length) {
        container.innerHTML = '<div class="empty-card"><h3>선택한 평형대에 맞는 관심 단지가 없습니다</h3><p>' + areaBandSummaryText() + ' 구간이 저장해 둔 단지에 없어요. 평형대를 「전체」로 바꾸거나 다른 구간을 함께 골라 보세요.</p></div>';
      } else {
        container.innerHTML = '<div class="empty-card"><h3>저장한 관심 단지가 없습니다</h3><p>마음에 드는 단지를 눌러 상세 화면에서 [관심 단지 저장]을 눌러보세요.</p></div>';
      }
    } else if (curView === "SEARCH") {
      if (curAreaB && curAreaB.length && kw) {
        container.innerHTML = '<div class="empty-card"><h3>선택한 평형대에 맞는 단지가 없습니다</h3><p>' + areaBandSummaryText() + ' 구간이 검색 결과에 없어요. 평형대를 「전체」로 바꾸거나 다른 구간을 함께 골라 보세요.</p></div>';
      } else {
        container.innerHTML = '<div class="empty-card"><h3>검색 결과가 없습니다</h3><p>띄어쓰기 없이 단지명이나 구·동 이름으로 다시 검색해 보세요.</p></div>';
      }
    } else {
      var stepAdd = 5000;
      var opened = 0;
      var steps = [3000, 5000, 10000, 20000, 30000];
      for (var sIdx = 0; sIdx < steps.length; sIdx++) {
        var step = steps[sIdx];
        var cnt = ROWS.filter(function(d) {
          if (!matchRegion(d, curRegion)) return false;
          if (!passAdvFilters(d)) return false;
          if (curMode === "GAP" && d[8] <= 0) return false;
          var r2 = calcRealBurden(d, curMode);
          if (r2 <= 0 || r2 > (curCash + step)) return false;
          if (!passGoalFilter(d, curGoal)) return false;
          return true;
        }).length;
        if (cnt > 0) {
          stepAdd = step;
          opened = cnt;
          break;
        }
      }
      container.innerHTML =
        '<div class="empty-card">' +
        '<h3>' + (curMode === 'GAP' && curRegion === 'SEOUL' ? '서울 전역은 토지거래허가구역으로 갭투자가 불가합니다' : '선택한 조건에 맞는 단지가 0개입니다') + '</h3>' +
        '<p>' + (opened > 0 ? ('보유 현금을 <strong>' + fmtEok(stepAdd) + '</strong> 더하면 <strong>' + opened.toLocaleString() + '개 단지</strong>가 열립니다.') : '지역이나 기준 조건을 넓혀서 확인해 보세요.') + '</p>' +
        (opened > 0 ? ('<button class="suggest-btn" onclick="addExtraCash(' + stepAdd + ')">+' + fmtEok(stepAdd) + ' 높여서 ' + opened.toLocaleString() + '개 보기</button>') : '') +
        '</div>';
    }
    document.getElementById("moreBtn").style.display = "none";
    return;
  }

  var htmlArr = [];
  
  if (curSortF !== "DEFAULT" && curView !== "SEARCH") {
    list.sort(function(a, b) {
      if (curSortF === "SCORE") return (b[13] || 0) - (a[13] || 0);
      if (curSortF === "PRICE_DESC") return (b[6] || 0) - (a[6] || 0);
      if (curSortF === "PRICE_ASC") return (a[6] || 0) - (b[6] || 0);
      if (curSortF === "BURDEN_ASC") return calcRealBurden(a, curMode) - calcRealBurden(b, curMode);
      if (curSortF === "J_ASC") return (a[8] > 0 ? a[8] : 999) - (b[8] > 0 ? b[8] : 999);
      if (curSortF === "YEAR_DESC") return Number(b[27] || 0) - Number(a[27] || 0);
      return 0;
    });
  }

  var sliceList = list.slice(0, showLimit);
  for (var idx = 0; idx < sliceList.length; idx++) {
    var d = sliceList[idx];
    var score = d[13];
    var sbCls = score >= 80 ? "sb-green" : (score >= 60 ? "sb-blue" : "sb-gray");
    var sbTxt = score >= 80 ? (score + "점 급매") : (score >= 60 ? (score + "점 관심") : (score + "점 보통"));

    var req = calcRealBurden(d, curMode);
    var canBuy = req > 0 && req <= curCash;
    var okHtml = "";
    if (req === -1) {
      okHtml = '<span class="ok-pill ok-warn">토허제 · 갭불가</span>';
    } else if (req === 0) {
      okHtml = '<span class="ok-pill ok-gray">전세 데이터 없음</span>';
    } else if (canBuy) {
      okHtml = '<span class="ok-pill ok-yes">실부담 ' + fmtEok(req) + ' · 가능</span>';
    } else {
      okHtml = '<span class="ok-pill ok-no">실부담 ' + fmtEok(req) + ' · ' + fmtEok(req - curCash) + ' 부족</span>';
    }

    var warnCls = d[21] ? ("warn-" + d[21]) : "";
    var jTxt = d[8] > 0 ? ("전세가율 " + d[8] + "%") : "전세 데이터 없음";
    var rtTxt = (Number(d[24]) > 0 && d[23]) ? ("거래 " + d[23]) : "최근 실거래 없음";
    var tag1Cls = (d[17] === "SURGE" || d[17] === "KB_TOP") ? "surge" : (d[17] === "DROP" ? "drop" : "");
    var tag1 = d[18] ? ('<span class="r-tag ' + tag1Cls + '">' + d[18] + '</span>') : "";
    var tag2 = d[19] ? ('<span class="r-tag">' + d[19] + '</span>') : "";
    var jWarn = (Number(d[8]) >= 80 && String(d[18] || "").indexOf("역전세") === -1) ? '<span class="j-warn-badge">⚠ 전세가율 ' + d[8] + '% 역전세 주의</span>' : "";
    var jMetaTxt = jWarn ? rtTxt : (jTxt + " · " + rtTxt);
    var reasonTxt = (savedReasonMap && Object.prototype.hasOwnProperty.call(savedReasonMap, d[0])) ? savedReasonMap[d[0]] : "";
    var reasonTag = reasonTxt ? ('<span class="r-tag reason">' + escHtml(reasonTxt) + '</span>') : "";

    var ymStr = fmtBuiltYear(d[27]);
    // 2026-12-31 14:40 건의: 카드 한 줄에 단지 전체 전용면적·평형 범위를 보여 준다(단지 상세에 들어가야 보이던 정보)
    var areaParts = areaRangeParts(d);
    var specTxt = areaParts
      ? ('<b>' + areaParts.area + '</b> (' + areaParts.py + ')' + (ymStr ? (' · ' + ymStr) : ''))
      : (ymStr || '');
    var srcNote = String(d[0]).indexOf("RT_") === 0 ? "실거래 기준 추정 · 호가 아님" : "KB시세 추정 · 실제 호가 아님";
    var payBadge = "";
    if (curMode === "LIVE") {
      var psi = calcStressInfo(d);
      if (psi) {
        if (!psi.hasLoan) {
          payBadge = '<span class="pay-badge pay-none">현금 매수 · 월 원리금 없음</span>';
        } else if (!psi.hasNet) {
          payBadge = '<span class="pay-badge pay-none">월 원리금 ' + psi.m4.toLocaleString() + '만 (소득 미입력)</span>';
        } else {
          payBadge = '<span class="pay-badge ' + psi.cls + '" title="' + psi.fullTxt + '">월 원리금 ' + psi.m4.toLocaleString() + '만 · 실수령액의 ' + psi.pct + '% · ' + psi.shortTxt + '</span>';
        }
      }
    }
    var cmpOn = isInCompare(d[0]);
    htmlArr.push(
      '<div class="apt-card ' + warnCls + (cmpOn ? ' in-cmp' : '') + '" data-cid="' + d[0] + '">' +
        '<div class="c-row1">' +
          '<div class="c-loc"><span class="c-loc-l1">' + d[2] + ' ' + d[3] + ' · ' + fmtHhCount(d[5]) + '</span></div>' +
          '<div class="c-r1-right">' +
            '<span class="score-badge ' + sbCls + '">' + sbTxt + '</span>' +
            '<button type="button" class="cmp-btn' + (cmpOn ? ' on' : '') + '" data-cmp-cid="' + d[0] + '">' + (cmpOn ? '✓ 비교중' : '⚖️ 비교') + '</button>' +
          '</div>' +
        '</div>' +
        '<div class="c-name">' + d[4] + '</div>' +
        (specTxt ? '<div class="c-area">' + specTxt + '</div>' : '') +
        '<div class="c-row2"><span class="c-price">' + fmtEok(d[6]) + '</span>' + okHtml + payBadge + '</div>' +
        '<div class="c-row3"><span class="kb-est-note">' + srcNote + '</span><span>' + jMetaTxt + '</span>' + jWarn + reasonTag + tag1 + tag2 + '</div>' +
      '</div>'
    );
  }
  container.innerHTML = htmlArr.join("");
  document.getElementById("moreBtn").style.display = list.length > showLimit ? "block" : "none";
  updateCompareBar();
  if (typeof v2aRender === "function" && typeof v2aHomeActive === "function" && v2aHomeActive()) v2aRender();
}

function loadMore() {
  showLimit += 25;
  renderAll();
}


function calcPMTMan(loanMan, annualRatePct, years) {
  if (!loanMan || loanMan <= 0) return 0;
  var r = (annualRatePct / 100) / 12;
  var yrs = (years && years > 0) ? years : 30;
  var n = yrs * 12;
  if (r <= 0) return loanMan / n;
  var pow = Math.pow(1 + r, n);
  return loanMan * (r * pow) / (pow - 1);
}

function estimateNetMonthlyMan(annualIncMan) {
  if (!annualIncMan || annualIncMan <= 0) return 0;
  var a = annualIncMan;
  var rate = a <= 4000 ? 0.88 : (a <= 6000 ? 0.84 : (a <= 8000 ? 0.81 : (a <= 10000 ? 0.78 : (a <= 15000 ? 0.73 : 0.68))));
  return Math.round((a * rate) / 12);
}

function judgeStress(pctBase, pctPlus2) {
  if (pctBase <= 0) return { txt: "대출 없음 · 현금흐름 안전", col: "#34D399" };
  if (pctBase <= 25 && pctPlus2 <= 32) return { txt: "월급 대비 여유 · 버틸 수 있는 집", col: "#34D399" };
  if (pctBase <= 35 && pctPlus2 <= 42) return { txt: "살 수는 있지만 금리에 약한 집", col: "#FBBF24" };
  if (pctBase <= 42) return { txt: "생활비 압박 구간 · 보수적 접근 권장", col: "#FB923C" };
  return { txt: "무리한 수준 · 금리 상승 시 위험", col: "#FB7185" };
}

function calcStressInfo(d) {
  if (curMode !== "LIVE") return null;
  var isToheo = d[26] === 1;
  var firstNow = (typeof curFirstHome !== "undefined") ? curFirstHome : 0;
  var rule = getEffectiveLoanRule(isToheo, curHouses, firstNow, d[1], Number(d[6]), curIncome);
  var ltvPct = rule.ltvPct;
  if (ltvPct <= 0) return { hasLoan: false, hasNet: false, m4: 0, pct: 0, cls: "pay-none", shortTxt: "대출 제한", fullTxt: rule.label };
  var loan = calcDynamicLoan(Number(d[6]), isToheo, curHouses, curIncome, firstNow, d[1]);
  var netMan = curNetMonthly > 0 ? curNetMonthly : estimateNetMonthlyMan(curIncome);
  if (!loan || loan <= 0) return { hasLoan: false, hasNet: netMan > 0, m4: 0, pct: 0, cls: "pay-none", shortTxt: "대출 없음", fullTxt: "대출 없음 · 현금 매수" };
  var m4 = Math.round(calcPMTMan(loan, 4.0, 30));
  var m6 = Math.round(calcPMTMan(loan, 6.0, 30));
  if (!netMan || netMan <= 0) return { hasLoan: true, hasNet: false, m4: m4, pct: 0, cls: "pay-none", shortTxt: "소득 미입력", fullTxt: "월 " + m4.toLocaleString() + "만 원 (연소득 미입력)" };
  var p4 = Math.round((m4 / netMan) * 100);
  var p6 = Math.round((m6 / netMan) * 100);
  var jd = judgeStress(p4, p6);
  var cls = "pay-warn", shortTxt = "월 상환 주의";
  if (p4 <= 25 && p6 <= 32) { cls = "pay-safe"; shortTxt = "월 상환 여유"; }
  else if (p4 <= 35 && p6 <= 42) { cls = "pay-warn"; shortTxt = "월 상환 주의"; }
  else if (p4 <= 42) { cls = "pay-press"; shortTxt = "월 상환 압박"; }
  else { cls = "pay-risk"; shortTxt = "월 상환 위험"; }
  return { hasLoan: true, hasNet: true, m4: m4, pct: p4, cls: cls, shortTxt: shortTxt, fullTxt: jd.txt };
}

// ── 1단계 내 조건 등급표 카드 ──
// 내 현금·월급 컷 기준, 실부담이 닿는 최고가 단지가 전체 가격 분포에서 어디쯤인지 보여 주는 등급 카드.
// 기본은 프라이버시 보호(금액·구체 단지명 비노출, 지역까지만 표기)이고
// '금액 보여주기' 토글을 사용자가 직접 켤 때만 요약 금액을 표시한다.
// 2단계(이미지 저장·공유)에서 캡처하기 좋게 모든 내용을 #flexCard 한 덩어리(.fc-inner)로 그린다.
var flexShowAmounts = false;
var __flexCache = { rowsRef: null, key: "", report: null };
var FLEX_GRADE_TITLES = { S: "최상위 컷", A: "상위 티어", B: "탄탄한 선택권", C: "지역 공략형", D: "지금부터 쌓는 구간" };
var FLEX_GYEONGGI_PREFIXES = ["수원시","용인시","성남시","화성시","하남시","고양시","안양시","안산시","광명시","부천시","평택시","남양주시","김포시","파주시","시흥시","의정부시","구리시","군포시","의왕시","광주시","오산시","이천시","안성시","양주시","포천시","여주시","동두천시","과천시","가평군","양평군","연천군"];
var FLEX_INCHEON_PREFIXES = ["연수구","남동구","부평구","계양구","미추홀구","강화군","옹진군","검단구","영종구","제물포구","서해구","서구","중구","동구"];
var FLEX_SEOUL_GU = ["강남구","서초구","송파구","강동구","용산구","성동구","광진구","마포구","서대문구","은평구","종로구","성북구","강북구","도봉구","노원구","동대문구","중랑구","영등포구","동작구","관악구","양천구","구로구","금천구"];

function flexGradeForPct(pct) {
  pct = Number(pct);
  if (!isFinite(pct) || pct < 0) pct = 100;
  if (pct <= 5) return "S";
  if (pct <= 15) return "A";
  if (pct <= 35) return "B";
  if (pct <= 60) return "C";
  return "D";
}
function flexGradeTitle(grade) {
  return FLEX_GRADE_TITLES[grade] || FLEX_GRADE_TITLES.D;
}
function flexPctText(pct) {
  pct = Number(pct);
  if (!isFinite(pct) || pct <= 0) return "0%";
  if (pct < 0.1) return "<0.1%";
  var r = Math.round(pct * 10) / 10;
  if (r >= 100) return "100%";
  return (r % 1 === 0 ? String(r) : r.toFixed(1)) + "%";
}
function flexRegionLabel(sgg, grp) {
  var raw = String(sgg || "").trim();
  var shortNm = raw.split(" ")[0];
  function startsWithAny(list) {
    for (var i = 0; i < list.length; i++) {
      if (raw === list[i] || raw.indexOf(list[i]) === 0) return true;
    }
    return false;
  }
  if (grp === "SEOUL") return "서울 " + shortNm;
  if (grp === "BUSAN") return "부산 " + shortNm;
  if (grp === "DAEGU") return "대구 " + shortNm;
  if (grp === "DAEJEON") return "대전 " + shortNm;
  if (grp === "GWANGJU") return "광주 " + shortNm;
  if (grp === "ULSAN") return "울산 " + shortNm;
  if (grp === "METRO") {
    if (FLEX_SEOUL_GU.indexOf(shortNm) !== -1) return "서울 " + shortNm;
    if (startsWithAny(FLEX_INCHEON_PREFIXES)) return "인천 " + shortNm;
    if (startsWithAny(FLEX_GYEONGGI_PREFIXES)) return "경기 " + shortNm;
    return shortNm;
  }
  return shortNm;
}
function flexUniverseOk(d, cond) {
  if (!d) return false;
  if (!(Number(d[6]) > 0)) return false;
  if (cond.mode === "GAP") {
    if (Number(d[26]) === 1) return false;
    if (cond.houses >= 3) return false;
    if (!(Number(d[9]) > 0)) return false;
    if (!(Number(d[8]) > 0)) return false;
  }
  return true;
}
function computeFlexReport(cond) {
  cond = sanitizeCond(cond);
  var key = condKey(cond);
  if (__flexCache.rowsRef === ROWS && __flexCache.key === key) return __flexCache.report;
  var rows = ROWS || [];
  var mode = cond.mode;
  var report = null;
  withCond(cond, function() {
    var total = 0, regionTotal = 0, i, d;
    var hasSggs = !!(cond.sggs && cond.sggs.length && typeof matchSgg === "function");
    var isAllScope = (cond.reg === "ALL") && !hasSggs;
    for (i = 0; i < rows.length; i++) {
      d = rows[i];
      if (!flexUniverseOk(d, cond)) continue;
      total++;
      if (isAllScope || (matchRegion(d, cond.reg) && (!hasSggs || matchSgg(d, cond.sggs)))) regionTotal++;
    }
    if (total <= 0) return;
    var eligibleCount = 0, maxSale = 0, topRow = null, maxReq = 0, bargainCount = 0;
    for (i = 0; i < rows.length; i++) {
      d = rows[i];
      if (!passCoreFilters(d, cond)) continue;
      var req = calcRealBurden(d, mode);
      if (!(req > 0) || req > cond.cash) continue;
      eligibleCount++;
      var sale = Number(d[6]) || 0;
      if (sale > maxSale) { maxSale = sale; topRow = d; maxReq = req; }
      if (Number(d[13]) >= 70 || d[17] === "DROP" || d[17] === "KB_LOW") bargainCount++;
    }
    if (eligibleCount <= 0 || !topRow) return;
    var higherCount = 0;
    for (i = 0; i < rows.length; i++) {
      d = rows[i];
      if (!flexUniverseOk(d, cond)) continue;
      if ((Number(d[6]) || 0) > maxSale) higherCount++;
    }
    var topPct = (higherCount / total) * 100;
    var grade = flexGradeForPct(topPct);
    var nationalPct = (eligibleCount / total) * 100;
    var regionPct = regionTotal > 0 ? (eligibleCount / regionTotal) * 100 : 0;
    var scopeLabel = isAllScope ? "전국" : (filterRegionLabel(cond.reg) + (hasSggs && typeof filterSggLabel === "function" ? " " + filterSggLabel(cond.sggs) : ""));
    var reachEm = (topPct < 1) ? "1% 이내" : (Math.max(1, Math.round(topPct)) + "%");
    var reachText = "상위 " + reachEm + " 가격대까지 도달";
    var nationalText = "전국 " + total.toLocaleString() + "단지 중 " + flexPctText(nationalPct) + " 선택 가능";
    var regionText = isAllScope ? "" : (scopeLabel + " 단지 중 " + flexPctText(regionPct) + " 선택 가능");
    // 긍정 타이틀: 지역 내 선택권 % → 월 상환 여유 → 전세가율 안전 → 급매 발견. 불안·감점 표현은 넣지 않는다.
    // 지역을 고르면 '지역 단지 중 OO% 선택 가능'을 항상 첫 타이틀로 보장하고,
    // 전국이면 다른 긍정 신호가 하나도 없을 때 선택권 타이틀을 최소 보장으로 넣는다(전국 선택률 문장 중복 방지).
    var positives = [];
    var scopeTitle = isAllScope ? ("전국 단지 중 " + flexPctText(nationalPct) + " 선택 가능") : regionText;
    if (!isAllScope) positives.push(scopeTitle);
    var psi = null;
    if (mode === "LIVE") { try { psi = calcStressInfo(topRow); } catch (e) { psi = null; } }
    if (psi) {
      if (!psi.hasLoan) positives.push("현금 매수 · 월 원리금 없음");
      else if (psi.cls === "pay-safe") positives.push("월급으로 버티는 집");
    }
    var jr = Number(topRow[8] || 0);
    var warnLv = String(topRow[21] || "");
    if (jr > 0 && jr <= 78 && warnLv !== "RED") positives.push("전세가율 " + jr + "% · 하방 지지");
    if (bargainCount > 0) positives.push("급매 " + bargainCount.toLocaleString() + "곳 발견");
    if (positives.length === 0) positives.push(scopeTitle);
    positives = positives.slice(0, 3);
    var monthlyTxt = "–";
    if (mode === "LIVE") {
      if (psi && psi.hasLoan && psi.m4 > 0) monthlyTxt = "월 " + psi.m4.toLocaleString() + "만 원";
      else if (psi && !psi.hasLoan) monthlyTxt = "없음 (현금 매수)";
    } else {
      monthlyTxt = "없음 (전세 낀 갭)";
    }
    report = {
      grade: grade, title: flexGradeTitle(grade),
      topPct: topPct, reachEm: reachEm, reachText: reachText,
      nationalPct: nationalPct, nationalText: nationalText,
      regionPct: regionPct, regionText: regionText, scopeLabel: scopeLabel,
      scopePct: isAllScope ? nationalPct : regionPct,
      positives: positives,
      location: flexRegionLabel(topRow[2], topRow[1]),
      eligibleCount: eligibleCount, total: total, regionTotal: regionTotal,
      amounts: {
        cash: fmtEok(cond.cash),
        income: cond.inc > 0 ? shortIncomeText(cond.inc) : "제한 없음",
        maxSale: fmtEok(maxSale),
        burden: fmtEok(maxReq),
        monthly: monthlyTxt,
        eligible: eligibleCount.toLocaleString() + "곳"
      }
    };
  });
  __flexCache = { rowsRef: ROWS, key: key, report: report };
  return report;
}
// 2027 정미년 새해 스킨: body.ny2027-season 이 붙은 시즌(또는 ?ny2027=1 미리보기)에만 카드 장식·문구를 바꾼다.
// document.body 가 없는 테스트 하네스에서도 안전하게 false를 돌려준다.
function ny2027SeasonOn() {
  try {
    return !!(typeof document !== "undefined" && document.body && document.body.classList && document.body.classList.contains && document.body.classList.contains("ny2027-season"));
  } catch (e) { return false; }
}
var NY2027_RAM_PATHS = __NY2027_RAM_PATHS_JSON__;
function ny2027FlexDecorHtml() {
  // 성적표 카드 2027 에디션 장식: 최상단 테라코타-골드 포일 띠 · 미세 매트 그레인 · 우하단 램 실루엣 워터마크
  var p = NY2027_RAM_PATHS || {};
  var svg = '<svg viewBox="0 0 64 64" fill="none" aria-hidden="true" focusable="false">' +
    '<circle cx="32" cy="32" r="30" stroke="currentColor" stroke-width="1.20" opacity="0.55"/>' +
    '<path d="' + p.hornL + '" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>' +
    '<path d="' + p.hornR + '" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>' +
    '<path d="' + p.face + '" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>' +
    '<circle cx="27.6" cy="28.4" r="1.15" fill="currentColor"/><circle cx="36.4" cy="28.4" r="1.15" fill="currentColor"/>' +
    '</svg>';
  return '<span class="fc-ny-foil" aria-hidden="true"></span>' +
    '<div class="fc-ny-grain" aria-hidden="true"></div>' +
    '<div class="fc-ny-ram" aria-hidden="true">' + svg + '</div>';
}
function buildFlexCardHtml(r) {
  var ny = ny2027SeasonOn();
  var html = ny ? ny2027FlexDecorHtml() : '';
  html += '<div class="fc-inner">';
  if (ny) html += '<div class="fc-ny-top"><span class="fc-ny-badge">2027 · NEW YEAR CUT</span></div>';
  html += '<div class="fc-top"><span class="fc-brand">' + (ny ? '2027 내집컷 성적표' : 'NAEJIPCUT · MY TIER REPORT') + '</span><span class="fc-grade fc-seal" aria-label="등급 ' + escHtml(r.grade) + '"><span class="fc-seal-tier">TIER</span><span class="fc-seal-letter">' + escHtml(r.grade) + '</span></span></div>';
  html += '<div class="fc-title">' + escHtml(r.title) + '</div>';
  html += '<div class="fc-reason">내 현금·월급 컷 기준, 실부담 닿는 최고가 단지 가격 위치</div>';
  html += '<div class="fc-metrics">';
  html += '<div class="fc-metric-main">상위 <span class="fc-em">' + escHtml(r.reachEm) + '</span> 가격대까지 도달</div>';
  var pinPos = Math.max(4, Math.min(96, Number(r.topPct) || 0));
  var fillPct = Math.max(1.5, Math.min(100, Number(r.topPct) || 0));
  html += '<div class="fc-gauge" role="img" aria-label="전국 가격 분포에서 내 도달 위치 상위 ' + escHtml(r.reachEm) + '">' +
    '<div class="fc-gauge-head"><span class="fc-gauge-cap">전국 가격 스펙트럼 · 내 도달 위치</span><span class="fc-gauge-top">TOP <b>' + escHtml(r.reachEm) + '</b></span></div>' +
    '<div class="fc-gauge-track"><span class="fc-gauge-fill" style="width:' + fillPct.toFixed(1) + '%"></span><span class="fc-gauge-pin" style="left:' + pinPos.toFixed(1) + '%"></span></div>' +
    '<div class="fc-gauge-ends"><span>최상위 0%</span><span>하위 100%</span></div>' +
    '</div>';
  html += '<div class="fc-metric-sub">전국 ' + r.total.toLocaleString() + '단지 중 <span class="fc-em">' + escHtml(flexPctText(r.nationalPct)) + '</span> 선택 가능</div>';
  html += '</div>';
  html += '<div class="fc-positives">';
  for (var i = 0; i < r.positives.length; i++) {
    html += '<span class="fc-pill">' + escHtml(r.positives[i]) + '</span>';
  }
  html += '</div>';
  html += '<div class="fc-loc">' + escHtml(r.location) + '</div>';
  var on = !!flexShowAmounts;
  html += '<div class="fc-toggle-row">' +
    '<button type="button" class="fc-toggle" id="flexToggleBtn" role="switch" aria-checked="' + (on ? 'true' : 'false') + '" onclick="toggleFlexAmounts()"><span class="fc-switch" aria-hidden="true"></span>' + (on ? '금액 숨기기' : '금액 보여주기') + '</button>' +
    '<span class="fc-toggle-hint">현금·연소득·실부담은 기본 비공개</span></div>';
  if (on) {
    var a = r.amounts;
    html += '<div class="fc-amounts" id="flexAmounts">' +
      '<div class="fc-amt"><span class="fc-amt-lbl">보유 현금</span><span class="fc-amt-val">' + escHtml(a.cash) + '</span></div>' +
      '<div class="fc-amt"><span class="fc-amt-lbl">연소득</span><span class="fc-amt-val">' + escHtml(a.income) + '</span></div>' +
      '<div class="fc-amt"><span class="fc-amt-lbl">도달 최고가</span><span class="fc-amt-val">' + escHtml(a.maxSale) + '</span></div>' +
      '<div class="fc-amt"><span class="fc-amt-lbl">실부담</span><span class="fc-amt-val">' + escHtml(a.burden) + '</span></div>' +
      '<div class="fc-amt"><span class="fc-amt-lbl">월 원리금</span><span class="fc-amt-val">' + escHtml(a.monthly) + '</span></div>' +
      '<div class="fc-amt"><span class="fc-amt-lbl">선택 가능 단지</span><span class="fc-amt-val">' + escHtml(a.eligible) + '</span></div>' +
      '</div>';
  }
  html += '<div class="fc-foot">내집컷 apt-radar-5gh.pages.dev · 매일 08:30 업데이트</div>';
  html += '</div>';
  return html;
}
var FLEX_SKELETON_HTML = '<div class="fc-inner fc-skel" role="status" aria-live="polite" aria-busy="true">' +
  '<div class="fc-top"><span class="fc-brand">NAEJIPCUT · MY TIER REPORT</span><span class="fc-skel-seal" aria-hidden="true"></span></div>' +
  '<div class="fc-skel-title">전국 35,000여 단지 기준으로 내 등급을 계산하고 있어요…</div>' +
  '<div class="fc-skel-sub">보유 현금·월급 컷에 닿는 단지 데이터를 불러오는 중이에요.</div>' +
  '<div class="fc-skel-gauge" aria-hidden="true"><span class="fc-skel-shimmer"></span></div>' +
  '<div class="fc-skel-pills" aria-hidden="true"><span></span><span></span><span></span></div>' +
  '<div class="fc-skel-foot">잠시만요 · 곧 내 등급 카드가 열려요</div>' +
  '</div>';
function buildFlexSkeletonHtml() {
  var sk = FLEX_SKELETON_HTML;
  if (!ny2027SeasonOn()) return sk;
  return ny2027FlexDecorHtml() + sk.replace("NAEJIPCUT · MY TIER REPORT", "2027 내집컷 성적표");
}
function renderFlexCard() {
  var el = document.getElementById("flexCard");
  if (!el) return;
  if (curView !== "FILTER") { el.style.display = "none"; flexSyncShareBar(false); return; }
  if (!isFullLoaded && !(typeof isLiteLoaded !== "undefined" && isLiteLoaded) && ROWS.length < 1000) {
    // 데이터 로딩 전에도 같은 자리에 다크 글래스 로딩 카드를 먼저 보여 주고,
    // data-lite.js / data.js 로딩 완료 즉시 실제 등급 카드로 바꾼다.
    if (typeof el.removeAttribute === "function") el.removeAttribute("data-tier");
    el.innerHTML = FLEX_SKELETON_HTML;
    if (ny2027SeasonOn()) el.innerHTML = buildFlexSkeletonHtml();
    el.style.display = "block";
    flexSyncShareBar(false);
    return;
  }
  var r = computeFlexReport(currentCond());
  if (!r) { el.style.display = "none"; el.innerHTML = ""; flexSyncShareBar(false); return; }
  if (el.setAttribute) {
    el.setAttribute("data-tier", r.grade);
    el.setAttribute("data-flex-grade", r.grade);
  }
  el.innerHTML = buildFlexCardHtml(r);
  el.style.display = "block";
  flexSyncShareBar(true);
}
if (typeof window !== "undefined") {
  window.onFullRowsFailed = function() {
    if (typeof isLiteLoaded !== "undefined" && isLiteLoaded) {
      // 경량 인덱스(data-lite.js)로 이미 등급표·목록을 보여 주고 있으므로 화면을 유지한다
      try { showAppToast("상세 단지 데이터를 불러오지 못했어요. 요약 정보로 계속 볼 수 있어요"); } catch (e) {}
      return;
    }
    var el = document.getElementById("flexCard");
    if (!el || curView !== "FILTER") return;
    if (typeof el.removeAttribute === "function") el.removeAttribute("data-tier");
    el.innerHTML = '<div class="fc-inner fc-skel" role="alert">' +
      '<div class="fc-top"><span class="fc-brand">NAEJIPCUT · MY TIER REPORT</span></div>' +
      '<div class="fc-skel-title">단지 데이터를 불러오지 못했어요</div>' +
      '<div class="fc-skel-sub">네트워크 상태를 확인한 뒤 다시 불러와 주세요.</div>' +
      '<button type="button" class="fc-skel-retry" onclick="window.location.reload()">다시 불러오기</button>' +
      '</div>';
    el.style.display = "block";
    flexSyncShareBar(false);
  };
}
function toggleFlexAmounts() {
  flexShowAmounts = !flexShowAmounts;
  renderFlexCard();
}

// ── 2단계 성적표 이미지 저장·공유 + 공유 문구 ──
// 외부 라이브러리 없이 클라이언트 Canvas로 1080×1350 메탈릭 등급 카드를 직접 그린다.
// 금액은 '금액 보여주기' 토글을 켰을 때만 그리고, 구체 단지명은 이미지·문구 어디에도 넣지 않는다.
var FLEX_SHARE_URL = "https://apt-radar-5gh.pages.dev/?utm_source=share&utm_campaign=max_card";
var FLEX_COMPARE_URL_BASE = "https://apt-radar-5gh.pages.dev/";
var FLEX_NEXT_TARGET = { D: 60, C: 35, B: 15, A: 5 };
var FLEX_CANVAS_W = 1080;
var FLEX_CANVAS_H = 1350;
var FLEX_CARD_FOOTER = "내집컷 apt-radar-5gh.pages.dev · 매일 08:30 업데이트";
var FLEX_CARD_TAGLINE = __BRAND_TAGLINE_JSON__;
var FLEX_CARD_TAGLINE_LEAD = __BRAND_TAGLINE_LEAD_JSON__;
var FLEX_CARD_TAGLINE_GOLD = __BRAND_TAGLINE_GOLD_JSON__;
var FLEX_CARD_TAGLINE_GOLD_COLOR = __BRAND_TAGLINE_GOLD_HEX_JSON__;
var FLEX_THEMES = {
  S: { hi: "#FFF7D1", mid: "#F5CE4E", lo: "#B8861B", ink: "#1A1304", line: "rgba(245,205,90,0.62)", lineSoft: "rgba(245,205,90,0.26)", glow1: "rgba(250,205,70,0.30)", glow2: "rgba(255,222,140,0.10)", bg1: "#1A150A", bg2: "#0C0A06", bg3: "#020203", sub: "#AB9E80", text2: "#E8DDC2", pillBg: "rgba(245,205,90,0.13)", pillText: "#FCF0CC", pillLine: "rgba(245,205,90,0.50)", sheen: "rgba(255,240,180,0.16)", mark: "rgba(245,205,90,0.075)", track: "rgba(245,205,90,0.16)", pinInk: "#12161F" },
  A: { hi: "#FBF1D6", mid: "#E4C990", lo: "#A98A4E", ink: "#16130A", line: "rgba(214,196,146,0.52)", lineSoft: "rgba(214,196,146,0.22)", glow1: "rgba(28,170,140,0.30)", glow2: "rgba(230,200,140,0.22)", bg1: "#0D2A33", bg2: "#0A1B2E", bg3: "#050E18", sub: "#8DA3AB", text2: "#D3DEE2", pillBg: "rgba(228,201,144,0.11)", pillText: "#F5EBD3", pillLine: "rgba(228,201,144,0.42)", sheen: "rgba(228,240,230,0.13)", mark: "rgba(228,201,144,0.07)", track: "rgba(228,201,144,0.16)", pinInk: "#12161F" },
  B: { hi: "#FFFFFF", mid: "#DCE5F2", lo: "#8FA2BE", ink: "#0D1526", line: "rgba(190,206,230,0.50)", lineSoft: "rgba(190,206,230,0.22)", glow1: "rgba(78,130,240,0.30)", glow2: "rgba(190,205,230,0.14)", bg1: "#12295C", bg2: "#0C1B40", bg3: "#060D22", sub: "#8E9FBC", text2: "#D6DFEF", pillBg: "rgba(206,218,238,0.10)", pillText: "#EFF4FB", pillLine: "rgba(206,218,238,0.40)", sheen: "rgba(220,235,255,0.14)", mark: "rgba(206,218,238,0.07)", track: "rgba(206,218,238,0.16)", pinInk: "#12161F" },
  C: { hi: "#FFE6D6", mid: "#E0A488", lo: "#9E604A", ink: "#1F110B", line: "rgba(220,155,128,0.50)", lineSoft: "rgba(220,155,128,0.22)", glow1: "rgba(215,135,105,0.28)", glow2: "rgba(160,100,80,0.12)", bg1: "#2E2522", bg2: "#1D1716", bg3: "#0C0A0A", sub: "#A89489", text2: "#E6D8D0", pillBg: "rgba(224,164,136,0.12)", pillText: "#FBEAE0", pillLine: "rgba(224,164,136,0.42)", sheen: "rgba(255,225,205,0.13)", mark: "rgba(224,164,136,0.07)", track: "rgba(224,164,136,0.16)", pinInk: "#0B1018" },
  D: { hi: "#F7FAFF", mid: "#C6D0DC", lo: "#7F8C9E", ink: "#0B1018", line: "rgba(175,190,206,0.45)", lineSoft: "rgba(175,190,206,0.20)", glow1: "rgba(160,180,205,0.24)", glow2: "rgba(110,130,155,0.12)", bg1: "#232A35", bg2: "#161B23", bg3: "#0A0D12", sub: "#929BAA", text2: "#D9DFE7", pillBg: "rgba(198,208,220,0.10)", pillText: "#EEF2F7", pillLine: "rgba(198,208,220,0.38)", sheen: "rgba(225,235,250,0.12)", mark: "rgba(198,208,220,0.065)", track: "rgba(198,208,220,0.15)", pinInk: "#0B1018" }
};
function flexThemeFor(grade) {
  return FLEX_THEMES[grade] || FLEX_THEMES.D;
}
function flexTrack(ev, props) {
  try {
    if (typeof window !== "undefined" && typeof window.radarTrack === "function") window.radarTrack(ev, props || {});
  } catch (e) {}
}
function flexSyncShareBar(show) {
  var bar = document.getElementById("flexShareBar");
  if (!bar) return;
  if (bar.classList && typeof bar.classList.toggle === "function") bar.classList.toggle("show", !!show);
  else bar.style.display = show ? "block" : "none";
}
function flexScopePct(r) {
  if (!r) return 0;
  return (r.scopePct === undefined || r.scopePct === null) ? (Number(r.nationalPct) || 0) : (Number(r.scopePct) || 0);
}
function buildFlexShareText(r) {
  if (!r) return "";
  var scopeLine = (r.scopeLabel || "전국") + " 단지 중 " + flexPctText(flexScopePct(r)) + " 선택 가능";
  if (r.grade === "D" || r.grade === "C") {
    var target = FLEX_NEXT_TARGET[r.grade];
    return "지금 내 컷은 " + scopeLine + ".\n다음 목표는 상위 " + target + "% 가격대.";
  }
  return "내집컷 등급 " + r.grade + " · " + r.title + "\n상위 " + r.reachEm + " 가격대까지 도달 · " + scopeLine + ".";
}
function buildFlexSharePayload(r, withLink) {
  var text = buildFlexShareText(r);
  return withLink ? (text + "\n" + FLEX_SHARE_URL) : text;
}
function flexReportFileName(r) {
  return "내집컷_등급표_" + ((r && r.grade) || "card") + ".png";
}
function flexCanvasFont(weight, px) {
  return weight + " " + px + "px -apple-system, BlinkMacSystemFont, 'Apple SD Gothic Neo', 'Noto Sans KR', 'Malgun Gothic', sans-serif";
}
function flexCanvasSpacedText(ctx, text, x, y, spacing) {
  var cur = x;
  for (var i = 0; i < text.length; i++) {
    var ch = text.charAt(i);
    ctx.fillText(ch, cur, y);
    cur += ctx.measureText(ch).width + spacing;
  }
  return cur;
}
function flexGoldGradient(ctx, th, x0, x1) {
  var g = ctx.createLinearGradient(x0, 0, x1, 0);
  g.addColorStop(0, th.hi);
  g.addColorStop(0.46, th.mid);
  g.addColorStop(1, th.lo);
  return g;
}
function flexFitFont(ctx, text, maxW, weight, px, minPx) {
  var size = px;
  ctx.font = flexCanvasFont(weight, size);
  while (size > minPx && ctx.measureText(text).width > maxW) {
    size -= 2;
    ctx.font = flexCanvasFont(weight, size);
  }
  return size;
}
function flexHexPath(ctx, x, y, w, h) {
  ctx.beginPath();
  ctx.moveTo(x + w * 0.5, y);
  ctx.lineTo(x + w * 0.94, y + h * 0.24);
  ctx.lineTo(x + w * 0.94, y + h * 0.76);
  ctx.lineTo(x + w * 0.5, y + h);
  ctx.lineTo(x + w * 0.06, y + h * 0.76);
  ctx.lineTo(x + w * 0.06, y + h * 0.24);
  ctx.closePath();
}
function flexDrawDiamond(ctx, cx, cy, size, fillA, fillB, halo) {
  ctx.save();
  if (halo) {
    ctx.save();
    ctx.translate(cx, cy);
    ctx.rotate(Math.PI / 4);
    ctx.strokeStyle = halo;
    ctx.lineWidth = 3;
    ctx.strokeRect(-size * 0.9, -size * 0.9, size * 1.8, size * 1.8);
    ctx.restore();
  }
  ctx.translate(cx, cy);
  ctx.rotate(Math.PI / 4);
  var g = ctx.createLinearGradient(-size, -size, size, size);
  g.addColorStop(0, fillA);
  g.addColorStop(1, fillB);
  ctx.fillStyle = g;
  ctx.fillRect(-size, -size, size * 2, size * 2);
  ctx.restore();
}
function flexDrawMainMetric(ctx, th, r, PAD, y) {
  var mainSize = 56;
  ctx.font = flexCanvasFont(800, mainSize);
  var mPre = "상위 ";
  var mReach = String(r.reachEm);
  var mPost = " 가격대까지 도달";
  var wPre = ctx.measureText(mPre).width;
  ctx.fillStyle = "#FFFFFF";
  ctx.fillText(mPre, PAD, y);
  ctx.font = flexCanvasFont(900, mainSize + 4);
  ctx.fillStyle = th.hi;
  var wReach = ctx.measureText(mReach).width;
  ctx.fillText(mReach, PAD + wPre, y);
  ctx.font = flexCanvasFont(800, mainSize);
  ctx.fillStyle = "#FFFFFF";
  ctx.fillText(mPost, PAD + wPre + wReach, y);
}
function flexDrawGauge(ctx, th, r, PAD, CW, X2, y) {
  var yHead = y + 26;
  ctx.font = flexCanvasFont(700, 25);
  ctx.fillStyle = th.sub;
  ctx.fillText("전국 가격 스펙트럼 · 내 도달 위치", PAD, yHead);
  var topEm = String(r.reachEm);
  ctx.save();
  ctx.textAlign = "right";
  ctx.font = flexCanvasFont(900, 33);
  var wTopEm = ctx.measureText(topEm).width;
  ctx.fillStyle = th.hi;
  ctx.fillText(topEm, X2, yHead + 2);
  ctx.font = flexCanvasFont(900, 25);
  ctx.fillStyle = th.mid;
  ctx.fillText("TOP", X2 - wTopEm - 16, yHead);
  ctx.restore();

  var trackY = y + 40, trackH = 24;
  roundRectPath(ctx, PAD, trackY, CW, trackH, trackH / 2);
  var trBg = ctx.createLinearGradient(PAD, 0, X2, 0);
  trBg.addColorStop(0, th.lineSoft);
  trBg.addColorStop(0.46, th.track);
  trBg.addColorStop(1, "rgba(255,255,255,0.05)");
  ctx.fillStyle = trBg;
  ctx.fill();
  ctx.strokeStyle = "rgba(255,255,255,0.10)";
  ctx.lineWidth = 2;
  ctx.stroke();

  var topPct = Number(r.topPct) || 0;
  var fillPct = Math.max(1.5, Math.min(100, topPct));
  var pinPct = Math.max(4, Math.min(96, topPct));
  ctx.save();
  roundRectPath(ctx, PAD, trackY, CW, trackH, trackH / 2);
  ctx.clip();
  var fillW = Math.max(trackH, CW * fillPct / 100);
  var fg = ctx.createLinearGradient(PAD, 0, PAD + fillW, 0);
  fg.addColorStop(0, th.lo);
  fg.addColorStop(0.55, th.mid);
  fg.addColorStop(1, th.hi);
  ctx.fillStyle = fg;
  ctx.fillRect(PAD, trackY, fillW, trackH);
  ctx.restore();

  var pinX = PAD + CW * pinPct / 100;
  var pinY = trackY + trackH / 2;
  ctx.save();
  ctx.shadowColor = th.mid;
  ctx.shadowBlur = 18;
  ctx.translate(pinX, pinY);
  ctx.rotate(Math.PI / 4);
  var pg = ctx.createLinearGradient(-14, -14, 14, 14);
  pg.addColorStop(0, th.hi);
  pg.addColorStop(1, th.mid);
  ctx.fillStyle = pg;
  ctx.fillRect(-14, -14, 28, 28);
  ctx.shadowColor = "transparent";
  ctx.lineWidth = 3;
  ctx.strokeStyle = th.pinInk;
  ctx.strokeRect(-14, -14, 28, 28);
  ctx.restore();

  ctx.font = flexCanvasFont(700, 21);
  ctx.fillStyle = th.sub;
  var yEnds = y + 106;
  ctx.fillText("최상위 0%", PAD, yEnds);
  ctx.save();
  ctx.textAlign = "right";
  ctx.fillText("하위 100%", X2, yEnds);
  ctx.restore();
}
function flexDrawSelectionLine(ctx, th, r, PAD, y) {
  var subPre = "전국 " + r.total.toLocaleString() + "단지 중 ";
  var subPct = flexPctText(r.nationalPct);
  var subPost = " 선택 가능";
  ctx.font = flexCanvasFont(700, 37);
  ctx.fillStyle = th.text2;
  ctx.fillText(subPre, PAD, y);
  var wSubPre = ctx.measureText(subPre).width;
  ctx.font = flexCanvasFont(900, 41);
  ctx.fillStyle = th.hi;
  ctx.fillText(subPct, PAD + wSubPre, y);
  var wSubPct = ctx.measureText(subPct).width;
  ctx.font = flexCanvasFont(700, 37);
  ctx.fillStyle = th.text2;
  ctx.fillText(subPost, PAD + wSubPre + wSubPct, y);
}
function flexDrawAmountsGrid(ctx, th, r, PAD, CW, y) {
  var X2 = PAD + CW;
  ctx.strokeStyle = "rgba(255,255,255,0.10)";
  ctx.lineWidth = 2;
  ctx.beginPath();
  ctx.moveTo(PAD, y + 8);
  ctx.lineTo(X2, y + 8);
  ctx.stroke();
  var a = r.amounts || {};
  var cells = [
    ["보유 현금", a.cash], ["연소득", a.income], ["도달 최고가", a.maxSale],
    ["실부담", a.burden], ["월 원리금", a.monthly], ["선택 가능 단지", a.eligible]
  ];
  var gap = 12;
  var cw = (CW - gap) / 2;
  var ch = 92;
  var top = y + 28;
  for (var c = 0; c < cells.length; c++) {
    var col = c % 2, row = Math.floor(c / 2);
    var cx = PAD + col * (cw + gap);
    var cy = top + row * (ch + gap);
    roundRectPath(ctx, cx, cy, cw, ch, 18);
    ctx.fillStyle = "rgba(255,255,255,0.055)";
    ctx.fill();
    ctx.lineWidth = 2;
    ctx.strokeStyle = "rgba(255,255,255,0.09)";
    ctx.stroke();
    ctx.font = flexCanvasFont(700, 21);
    ctx.fillStyle = th.sub;
    ctx.fillText(cells[c][0], cx + 22, cy + 32);
    var vtxt = String(cells[c][1] == null ? "–" : cells[c][1]);
    flexFitFont(ctx, vtxt, cw - 40, 900, 31, 22);
    ctx.fillStyle = th.hi;
    ctx.fillText(vtxt, cx + 22, cy + ch - 20);
  }
}

// ── 2027 정미년 성적표 카드 2027 에디션 장식 (시즌 활성 시에만 그린다) ──
function flexDrawNY2027Stamp(ctx, x, y) {
  // 2027 · NEW YEAR CUT 테라코타 스탬프 배지
  ctx.save();
  var txt = "2027 · NEW YEAR CUT";
  ctx.font = flexCanvasFont(900, 25);
  var tw = 0;
  for (var i = 0; i < txt.length; i++) tw += ctx.measureText(txt.charAt(i)).width + 3.5;
  var bw = Math.ceil(tw + 40), bh = 50;
  roundRectPath(ctx, x, y, bw, bh, 10);
  var g = ctx.createLinearGradient(x, y, x + bw, y + bh);
  g.addColorStop(0, "#BC543A");
  g.addColorStop(0.55, "#A3422A");
  g.addColorStop(1, "#88321D");
  ctx.fillStyle = g;
  ctx.fill();
  ctx.lineWidth = 2;
  ctx.strokeStyle = "rgba(255,222,204,0.34)";
  ctx.stroke();
  ctx.fillStyle = "#FFFFFF";
  flexCanvasSpacedText(ctx, txt, x + 20, y + 33, 3.5);
  ctx.restore();
}
function flexDrawNY2027Foil(ctx, th, W, H) {
  // 카드 최상단 테라코타-골드 포일 띠 (둥근 모서리 프레임 안쪽으로 클립)
  ctx.save();
  roundRectPath(ctx, 12, 12, W - 24, H - 24, 46);
  ctx.clip();
  var g = ctx.createLinearGradient(0, 0, W, 0);
  g.addColorStop(0, "rgba(200,90,63,0)");
  g.addColorStop(0.14, "#C85A3F");
  g.addColorStop(0.42, "#F0B48A");
  g.addColorStop(0.55, th.hi);
  g.addColorStop(0.70, "#D88A62");
  g.addColorStop(0.88, "#C85A3F");
  g.addColorStop(1, "rgba(200,90,63,0)");
  ctx.globalAlpha = 0.9;
  ctx.fillStyle = g;
  ctx.fillRect(0, 8, W, 18);
  ctx.restore();
}
function flexDrawNY2027Grain(ctx, W, H) {
  // 미세 매트 종이 그레인 (결정적 난수 → 매 실행 같은 결과, soft-light 합성)
  try {
    if (typeof document === "undefined" || !document.createElement) return;
    var n = document.createElement("canvas");
    if (!n || !n.getContext) return;
    n.width = 140; n.height = 140;
    var nctx = n.getContext("2d");
    if (!nctx || !nctx.createImageData || !nctx.putImageData) return;
    var img = nctx.createImageData(140, 140);
    var d = img.data;
    var seed = 20270101;
    for (var i = 0; i < d.length; i += 4) {
      seed = (seed * 1664525 + 1013904223) >>> 0;
      var v = 64 + ((seed >>> 24) % 128);
      d[i] = v; d[i + 1] = v; d[i + 2] = v; d[i + 3] = 255;
    }
    nctx.putImageData(img, 0, 0);
    var pat = ctx.createPattern(n, "repeat");
    if (!pat) return;
    ctx.save();
    ctx.globalCompositeOperation = "soft-light";
    ctx.globalAlpha = 0.62;
    ctx.fillStyle = pat;
    ctx.fillRect(0, 0, W, H);
    ctx.restore();
  } catch (e) {}
}
function flexDrawNY2027Ram(ctx, th, x0, y0, size, alpha) {
  // 우하단 은은한 램 실루엣 원형 워터마크 (히어로 배지와 같은 경로 데이터)
  var p = NY2027_RAM_PATHS || {};
  if (typeof Path2D !== "function" || !p.hornL || typeof ctx.scale !== "function" || typeof ctx.arc !== "function") return;
  try {
    var k = size / 64;
    ctx.save();
    ctx.translate(x0, y0);
    ctx.scale(k, k);
    ctx.strokeStyle = th.mid;
    ctx.fillStyle = th.mid;
    ctx.lineCap = "round";
    ctx.lineJoin = "round";
    ctx.globalAlpha = alpha * 0.55;
    ctx.lineWidth = 1.2;
    ctx.beginPath();
    ctx.arc(32, 32, 30, 0, Math.PI * 2);
    ctx.stroke();
    ctx.globalAlpha = alpha;
    ctx.lineWidth = 1.5;
    ctx.stroke(new Path2D(p.hornL));
    ctx.stroke(new Path2D(p.hornR));
    ctx.stroke(new Path2D(p.face));
    ctx.beginPath();
    ctx.arc(27.6, 28.4, 1.15, 0, Math.PI * 2);
    ctx.arc(36.4, 28.4, 1.15, 0, Math.PI * 2);
    ctx.fill();
    ctx.restore();
  } catch (e) {}
}

function drawFlexReportCanvas(r, showAmounts) {
  var W = FLEX_CANVAS_W, H = FLEX_CANVAS_H;
  var cv = document.createElement("canvas");
  cv.width = W; cv.height = H;
  var ctx = cv.getContext("2d");
  var th = flexThemeFor(r.grade);
  var PAD = 68;
  var CW = W - PAD * 2;
  var X2 = W - PAD;
  var nySeason = ny2027SeasonOn();

  // 1) 등급별 딥 메탈릭 배경 + 라디얼 글로우 + 대각선 sheen
  var bg = ctx.createLinearGradient(0, 0, W * 0.35, H);
  bg.addColorStop(0, th.bg1);
  bg.addColorStop(0.52, th.bg2);
  bg.addColorStop(1, th.bg3);
  ctx.fillStyle = bg;
  ctx.fillRect(0, 0, W, H);
  var glow1 = ctx.createRadialGradient(W * 0.88, -H * 0.10, 0, W * 0.88, -H * 0.10, W * 0.82);
  glow1.addColorStop(0, th.glow1);
  glow1.addColorStop(1, "rgba(0,0,0,0)");
  ctx.fillStyle = glow1;
  ctx.fillRect(0, 0, W, H);
  var glow2 = ctx.createRadialGradient(-W * 0.06, H * 1.10, 0, -W * 0.06, H * 1.10, W * 0.66);
  glow2.addColorStop(0, th.glow2);
  glow2.addColorStop(1, "rgba(0,0,0,0)");
  ctx.fillStyle = glow2;
  ctx.fillRect(0, 0, W, H);
  ctx.save();
  ctx.fillStyle = th.sheen;
  ctx.globalAlpha = 0.42;
  ctx.beginPath();
  ctx.moveTo(W * 0.30, 0); ctx.lineTo(W * 0.44, 0); ctx.lineTo(W * 0.06, H); ctx.lineTo(-W * 0.08, H);
  ctx.closePath(); ctx.fill();
  ctx.globalAlpha = 0.16;
  ctx.beginPath();
  ctx.moveTo(W * 0.70, 0); ctx.lineTo(W * 0.78, 0); ctx.lineTo(W * 0.40, H); ctx.lineTo(W * 0.32, H);
  ctx.closePath(); ctx.fill();
  ctx.restore();

  // 1.5) 2027 정미년 새해 스킨: 매트 그레인 + 우하단 램 워터마크 (프레임 안쪽으로 클립 · 본문보다 먼저 깔아 글자가 선명하게)
  if (nySeason) {
    ctx.save();
    roundRectPath(ctx, 12, 12, W - 24, H - 24, 46);
    ctx.clip();
    flexDrawNY2027Grain(ctx, W, H);
    flexDrawNY2027Ram(ctx, th, W - 386, H - 398, 430, 0.15);
    ctx.restore();
  }

  // 2) 대형 워터마크 티어 문자
  ctx.save();
  ctx.font = "900 640px Georgia, 'Times New Roman', serif";
  ctx.textAlign = "right";
  ctx.textBaseline = "alphabetic";
  ctx.fillStyle = th.mark;
  ctx.fillText(r.grade, W - 4, 820);
  ctx.strokeStyle = th.lineSoft;
  ctx.lineWidth = 2;
  ctx.strokeText(r.grade, W - 4, 820);
  ctx.restore();

  // 3) 이중 헤어라인 프레임
  ctx.save();
  roundRectPath(ctx, 12, 12, W - 24, H - 24, 46);
  ctx.lineWidth = 3;
  ctx.strokeStyle = th.line;
  ctx.stroke();
  roundRectPath(ctx, 26, 26, W - 52, H - 52, 38);
  ctx.lineWidth = 2;
  ctx.strokeStyle = th.lineSoft;
  ctx.stroke();
  ctx.restore();

  ctx.textBaseline = "alphabetic";

  // 3.5) 2027 새해 스킨: 테라코타-골드 포일 띠
  if (nySeason) flexDrawNY2027Foil(ctx, th, W, H);

  // 4) 상단 브랜드 + TIER 인장
  var brandText = nySeason ? "2027 내집컷 성적표" : "NAEJIPCUT · MY TIER REPORT";
  var brandY = nySeason ? 152 : 102;
  if (nySeason) flexDrawNY2027Stamp(ctx, PAD, 54);
  flexDrawDiamond(ctx, PAD + 12, brandY - 10, 9, th.hi, th.lo, null);
  ctx.save();
  ctx.font = flexCanvasFont(800, 25);
  ctx.fillStyle = flexGoldGradient(ctx, th, PAD, PAD + 520);
  flexCanvasSpacedText(ctx, brandText, PAD + 36, brandY, nySeason ? 3 : 4);
  ctx.restore();

  var sealX = X2 - 118, sealY = 46, sealW = 118, sealH = 130;
  ctx.save();
  ctx.shadowColor = "rgba(0,0,0,0.45)";
  ctx.shadowBlur = 18;
  ctx.shadowOffsetY = 8;
  flexHexPath(ctx, sealX, sealY, sealW, sealH);
  ctx.fillStyle = flexGoldGradient(ctx, th, sealX, sealX + sealW);
  ctx.fill();
  ctx.restore();
  flexHexPath(ctx, sealX + 7, sealY + 8, sealW - 14, sealH - 16);
  var sealBg = ctx.createLinearGradient(sealX, sealY, sealX + sealW, sealY + sealH);
  sealBg.addColorStop(0, "#14181F");
  sealBg.addColorStop(1, "#07090D");
  ctx.fillStyle = sealBg;
  ctx.fill();
  ctx.save();
  ctx.textAlign = "center";
  ctx.fillStyle = th.mid;
  ctx.font = flexCanvasFont(900, 16);
  ctx.fillText("TIER", sealX + sealW / 2, sealY + 47);
  ctx.font = flexCanvasFont(900, 54);
  ctx.fillStyle = flexGoldGradient(ctx, th, sealX, sealX + sealW);
  ctx.fillText(r.grade, sealX + sealW / 2, sealY + 100);
  ctx.restore();

  // 5) 칭호·근거
  var titleSize = flexFitFont(ctx, r.title, CW - 140, 900, 104, 64);
  ctx.save();
  ctx.font = flexCanvasFont(900, titleSize);
  ctx.fillStyle = flexGoldGradient(ctx, th, PAD, PAD + 620);
  ctx.shadowColor = "rgba(0,0,0,0.35)";
  ctx.shadowBlur = 6;
  ctx.shadowOffsetY = 4;
  ctx.fillText(r.title, PAD, 300);
  ctx.restore();

  ctx.fillStyle = th.sub;
  ctx.font = flexCanvasFont(600, 29);
  ctx.fillText("내 현금·월급 컷 기준, 실부담 닿는 최고가 단지 가격 위치", PAD, 356);

  ctx.strokeStyle = th.lineSoft;
  ctx.lineWidth = 2;
  ctx.beginPath();
  ctx.moveTo(PAD, 398);
  ctx.lineTo(X2, 398);
  ctx.stroke();

  // 6~11) 본문 블록: 가용 높이에 맞춰 블록 사이 간격을 균등 배분한다 (금액 ON/OFF 모두 자연스럽게 채움)
  var pills = (r.positives && r.positives.length) ? r.positives : [];
  var pillFont = 29, pillH = 58, pillPadX = 26, pillGapX = 10, pillGapY = 10;
  ctx.font = flexCanvasFont(800, pillFont);
  var pillRows = [];
  var curRow = [], curW = 0;
  for (var pi = 0; pi < pills.length; pi++) {
    var ptxt = String(pills[pi]);
    var pw = Math.min(CW, ctx.measureText(ptxt).width + pillPadX * 2);
    if (curRow.length && curW + pillGapX + pw > CW) {
      pillRows.push({ items: curRow, w: curW });
      curRow = [];
      curW = 0;
    }
    curRow.push({ text: ptxt, w: pw });
    curW += (curRow.length > 1 ? pillGapX : 0) + pw;
  }
  if (curRow.length) pillRows.push({ items: curRow, w: curW });
  var pillsH = pillRows.length ? (pillRows.length * pillH + (pillRows.length - 1) * pillGapY) : 0;

  var blocks = [];
  blocks.push({
    h: 76,
    draw: function (y) { flexDrawMainMetric(ctx, th, r, PAD, y + 58); }
  });
  blocks.push({
    h: 114,
    draw: function (y) { flexDrawGauge(ctx, th, r, PAD, CW, X2, y); }
  });
  blocks.push({
    h: 54,
    draw: function (y) { flexDrawSelectionLine(ctx, th, r, PAD, y + 42); }
  });
  if (pillsH > 0) {
    blocks.push({
      h: pillsH,
      draw: function (y) {
        for (var ri = 0; ri < pillRows.length; ri++) {
          var row = pillRows[ri];
          var rx = PAD, ry = y + ri * (pillH + pillGapY);
          for (var k = 0; k < row.items.length; k++) {
            var it = row.items[k];
            roundRectPath(ctx, rx, ry, it.w, pillH, pillH / 2);
            ctx.fillStyle = th.pillBg;
            ctx.fill();
            ctx.lineWidth = 2;
            ctx.strokeStyle = th.pillLine;
            ctx.stroke();
            ctx.font = flexCanvasFont(800, pillFont);
            ctx.fillStyle = th.pillText;
            ctx.fillText(it.text, rx + pillPadX, ry + 39);
            rx += it.w + pillGapX;
          }
        }
      }
    });
  }
  blocks.push({
    h: 42,
    draw: function (y) {
      var by = y + 32;
      flexDrawDiamond(ctx, PAD + 10, by - 11, 8, th.hi, th.lo, th.lineSoft);
      ctx.font = flexCanvasFont(800, 33);
      ctx.fillStyle = th.text2;
      ctx.fillText(r.location || "", PAD + 34, by);
    }
  });
  if (showAmounts) {
    blocks.push({
      h: 28 + 92 * 3 + 12 * 2,
      draw: function (y) { flexDrawAmountsGrid(ctx, th, r, PAD, CW, y); }
    });
  }

  var Y0 = 398, BOTTOM = 1240;
  var totalH = 0;
  for (var bi = 0; bi < blocks.length; bi++) totalH += blocks[bi].h;
  var gapY = Math.floor((BOTTOM - Y0 - totalH) / (blocks.length + 1));
  if (gapY < 8) gapY = 8;
  var blockY = Y0 + gapY;
  for (bi = 0; bi < blocks.length; bi++) {
    blocks[bi].draw(blockY);
    blockY += blocks[bi].h + gapY;
  }
  // 12) 구석 작은 주소 — 오른쪽 주소, 왼쪽 끝에는 같은 줄에 조용한 브랜드 한 줄(워터마크)
  //     앞구절은 th.sub(alpha .72) 그대로, 뒷구절만 샴페인 골드로 색만 포인트(굵기·크기·자리는 그대로)
  ctx.save();
  ctx.textAlign = "left";
  ctx.globalAlpha = 0.72;
  ctx.font = flexCanvasFont(600, 21);
  ctx.fillStyle = th.sub;
  ctx.fillText(FLEX_CARD_TAGLINE_LEAD, PAD, H - 52);
  ctx.fillStyle = FLEX_CARD_TAGLINE_GOLD_COLOR;
  ctx.fillText(FLEX_CARD_TAGLINE_GOLD, PAD + ctx.measureText(FLEX_CARD_TAGLINE_LEAD).width, H - 52);
  ctx.restore();
  ctx.save();
  ctx.textAlign = "right";
  ctx.globalAlpha = 0.82;
  ctx.font = flexCanvasFont(600, 22);
  ctx.fillStyle = th.sub;
  ctx.fillText(FLEX_CARD_FOOTER, X2, H - 52);
  ctx.restore();

  return cv;
}
function flexDataUrlToBlob(dataUrl) {
  try {
    var parts = String(dataUrl).split(",");
    if (parts.length < 2) return null;
    var bin = atob(parts[1]);
    var len = bin.length;
    var arr = new Uint8Array(len);
    for (var i = 0; i < len; i++) arr[i] = bin.charCodeAt(i);
    return new Blob([arr], { type: "image/png" });
  } catch (e) {
    return null;
  }
}
function flexDownloadDataUrl(dataUrl, fileName) {
  var link = document.createElement("a");
  link.download = fileName;
  link.href = dataUrl;
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
}
function saveFlexReportImage() {
  try {
    var r = computeFlexReport(currentCond());
    if (!r) { showAppToast("성적표를 준비 중이에요. 잠시 후 다시 눌러 주세요"); return; }
    var cv = drawFlexReportCanvas(r, !!flexShowAmounts);
    var dataUrl = cv.toDataURL("image/png");
    flexDownloadDataUrl(dataUrl, flexReportFileName(r));
    flexTrack("flex_save", { grade: r.grade, amounts: flexShowAmounts ? "on" : "off" });
    showAppToast("성적표 이미지를 저장했어요");
  } catch (err) {
    try { showAppToast("이미지를 저장하지 못했어요. 잠시 후 다시 시도해 주세요"); } catch (e2) {}
  }
}
function shareFlexReport() {
  try {
    var r = computeFlexReport(currentCond());
    if (!r) { showAppToast("성적표를 준비 중이에요. 잠시 후 다시 눌러 주세요"); return; }
    var grade = r.grade;
    var cv = drawFlexReportCanvas(r, !!flexShowAmounts);
    var dataUrl = cv.toDataURL("image/png");
    var fileName = flexReportFileName(r);
    var fallback = function() {
      try { flexDownloadDataUrl(dataUrl, fileName); } catch (e) {}
      flexTrack("flex_share", { grade: grade, mode: "download" });
      showAppToast("공유 시트를 쓸 수 없어 성적표 이미지를 저장했어요");
    };
    if (typeof navigator === "undefined" || typeof navigator.share !== "function" || typeof File !== "function") {
      fallback();
      return;
    }
    var blob = flexDataUrlToBlob(dataUrl);
    var file = blob ? new File([blob], fileName, { type: "image/png" }) : null;
    if (!file || (typeof navigator.canShare === "function" && !navigator.canShare({ files: [file] }))) {
      fallback();
      return;
    }
    var pd;
    try {
      pd = navigator.share({ files: [file], title: "내집컷 · 내 조건 등급표", text: buildFlexShareText(r) });
    } catch (errSync) {
      fallback();
      return;
    }
    if (pd && typeof pd.then === "function") {
      pd.then(function() {
        flexTrack("flex_share", { grade: grade, mode: "native" });
      }).catch(function(err) {
        if (err && (err.name === "AbortError" || err.name === "NotAllowedError")) return;
        fallback();
      });
    } else {
      flexTrack("flex_share", { grade: grade, mode: "native" });
    }
  } catch (err) {
    try { showAppToast("성적표 이미지를 만들지 못했어요. 잠시 후 다시 시도해 주세요"); } catch (e2) {}
  }
}
function copyFlexReportText(withLink) {
  try {
    var r = computeFlexReport(currentCond());
    if (!r) { showAppToast("성적표를 준비 중이에요. 잠시 후 다시 눌러 주세요"); return; }
    var payload = buildFlexSharePayload(r, !!withLink);
    flexTrack("flex_copy", { grade: r.grade, mode: withLink ? "link" : "text" });
    var handle = function(ok) {
      if (ok) showAppToast(withLink ? "공유 문구와 링크를 복사했어요" : "공유 문구를 복사했어요");
      else showAppToast("문구를 복사하지 못했어요. 성적표 이미지를 공유해 보세요");
    };
    var pr = copyTextToClipboard(payload);
    if (pr && typeof pr.then === "function") pr.then(handle);
    else handle(true);
  } catch (err) {
    try { showAppToast("공유 문구를 복사하지 못했어요"); } catch (e2) {}
  }
}
// ── 배우자·친구와 조건 비교하기 — 금액은 절대 넣지 않고 맥락(지역·모드·목표·hh300)만 링크로 ──
function buildFlexCompareLink(cond) {
  var c = sanitizeCond(cond || currentCond());
  var g = (arguments.length > 1 && arguments[1]) ? String(arguments[1]).toUpperCase().replace(/[^SABCD]/g, "") : "";
  var parts = [
    "mode=" + encodeURIComponent(c.mode),
    "reg=" + encodeURIComponent(c.reg),
    "goal=" + encodeURIComponent(c.goal),
    "hh300=" + (c.hh300 ? "1" : "0"),
    "utm_source=share",
    "utm_campaign=compare_link"
  ];
  // 43행: 여러 지역을 함께 고른 경우(쉼표)는 정적 비교 페이지가 없으므로 전국(all) 페이지로 보낸다
  var regSlug = String(c.reg).toLowerCase();
  if (regSlug.indexOf(",") !== -1) regSlug = "all";
  var slug = regSlug + "-" + String(c.mode).toLowerCase() + (g ? "-" + g.toLowerCase() : "");
  return FLEX_COMPARE_URL_BASE + "compare/" + slug + "?" + parts.join("&");
}
function buildFlexCompareText(r, cond, link) {
  if (!r) return "";
  var c = sanitizeCond(cond || currentCond());
  var scope = filterRegionLabel(c.reg);
  var linkTxt = link || buildFlexCompareLink(c);
  return "나 내집컷에서 " + r.grade + "등급(" + r.title + ", 전국 상위 " + r.reachEm + ") 나왔어!\n" +
    scope + " 기준 네 조건(현금·연봉)도 넣어 보고 몇 등급 나오는지 비교해 보자.\n" + linkTxt;
}
function copyFlexCompareLink() {
  try {
    var cond = currentCond();
    var r = computeFlexReport(cond);
    if (!r) { showAppToast("성적표를 준비 중이에요. 잠시 후 다시 눌러 주세요"); return; }
    var payload = buildFlexCompareText(r, cond, buildFlexCompareLink(cond, r.grade));
    flexTrack("flex_copy", { grade: r.grade, mode: "compare" });
    var handle = function(ok) {
      if (ok) showAppToast("비교 링크와 문구를 복사했어요");
      else showAppToast("문구를 복사하지 못했어요. 성적표 이미지를 공유해 보세요");
    };
    var pr = copyTextToClipboard(payload);
    if (pr && typeof pr.then === "function") pr.then(handle);
    else handle(true);
  } catch (err) {
    try { showAppToast("비교 링크를 복사하지 못했어요"); } catch (e2) {}
  }
}

function applyTypeToRow(d, idx) {
  if (!d) return null;
  if (idx === -1 || typeof idx !== "number" || !Array.isArray(d[28]) || !d[28][idx]) return d;
  var t = d[28][idx];
  var clone = d.slice();
  clone[6] = t[2];
  clone[7] = t[3];
  clone[9] = t[3] > 0 ? Math.max(0, t[2] - t[3]) : 0;
  clone[25] = t[0];
  if (t.length >= 6) {
    clone[23] = t[4] || "";
    clone[24] = Number(t[5]) > 0 ? Number(t[5]) : 0;
  }
  return clone;
}

function selectSheetType(cid, idx) {
  var d = ROW_MAP.get(cid);
  if (!d || !Array.isArray(d[28]) || !d[28][idx]) return;
  var clone = applyTypeToRow(d, idx);
  // 이미 비교함에 담긴 단지라면 선택한 평형 타입을 비교에도 반영
  var ce = getCompareEntry(cid);
  if (ce) {
    ce.idx = idx;
    saveCompareList();
    updateCompareBar();
  }
  openSheet(cid, clone, idx);
}

function openSheet(cid, overrideRow, activeTypeIdx) {
  var base = ROW_MAP.get(cid);
  var d = overrideRow || base;
  if (!d) return;
  if (!isFullLoaded && d[28] === null) {
    // data-lite.js 경량 행에는 상세 점수·사유·평형 타입이 아직 없어 data.js 로딩을 기다린다
    try { showAppToast("단지 상세 정보를 불러오는 중이에요. 잠시 후 다시 열어 주세요"); } catch (e) {}
    return;
  }
  currentSheetCid = cid;
  currentSheetRow = d;

  currentSheetTypeIdx = -1;
  var typesWrap = document.getElementById("shTypes");
  if (typesWrap) {
    var tlist = (base && Array.isArray(base[28])) ? base[28] : [];
    if (tlist.length > 1) {
      var curIdx = (typeof activeTypeIdx === "number") ? activeTypeIdx : -1;
      if (curIdx === -1) {
        // 대표 전용면적과 가장 가까운 타입을 고른다 (같은 면적이 있으면 정확히 그 타입·칩이 활성화되도록)
        var bestAreaDiff = Infinity;
        for (var ti = 0; ti < tlist.length; ti++) {
          var areaDiff = Math.abs(Number(tlist[ti][0]) - Number(base[25]));
          if (areaDiff < 0.2 && areaDiff < bestAreaDiff) { bestAreaDiff = areaDiff; curIdx = ti; }
        }
        if (curIdx === -1) curIdx = 0;
      }
      currentSheetTypeIdx = curIdx;
      var chipHtml = "";
      var seenTypeLabels = {};
      for (var ci = 0; ci < tlist.length; ci++) {
        var tp = tlist[ci];
        if (!tp) continue;
        var supplyPyTxt = fmtSupplyPyeong(tp[0]);
        var typeLabel = tp[0] + "㎡" + (supplyPyTxt ? (" (" + supplyPyTxt + ")") : "");
        if (seenTypeLabels[typeLabel]) continue;
        seenTypeLabels[typeLabel] = true;
        var isAct = ci === curIdx;
        var noTrade = !(Number(tp[2]) > 0);
        var st = isAct
          ? "background:#FBBF24;color:#0F172A;border:1px solid #FBBF24;"
          : "background:#1E293B;color:#CBD5E1;border:1px solid #334155;" + (noTrade ? "opacity:0.62;" : "");
        chipHtml += '<button type="button" onclick="selectSheetType(\'' + cid + '\',' + ci + ')" style="padding:4px 9px;border-radius:999px;font-size:12px;font-weight:800;cursor:pointer;' + st + '">' + typeLabel + '</button>';
      }
      typesWrap.innerHTML = chipHtml;
      typesWrap.style.display = "flex";
    } else {
      typesWrap.innerHTML = "";
      typesWrap.style.display = "none";
    }
  }

  var isRtRow = String(d[0]).indexOf("RT_") === 0;
  var hasSale = Number(d[6]) > 0;
  document.getElementById("shLoc").innerText = d[2] + " " + d[3] + " · " + fmtHhCount(d[5]);
  document.getElementById("shName").innerText = d[4];
  var shImjangLink = document.getElementById("shImjangLink");
  if (shImjangLink) shImjangLink.href = "/apt/" + encodeURIComponent(String(cid)) + ".html#imjang";
  document.getElementById("shArea").innerText = d[25];
  var shPyEl = document.getElementById("shPyeong");
  if (shPyEl) shPyEl.innerText = fmtSupplyPyeong(d[25]) || "-";
  document.getElementById("shSale").innerText = hasSale ? fmtEok(d[6]) : "최근 실거래 없음";
  var shSaleLblEl = document.getElementById("shSaleLbl");
  if (shSaleLblEl) shSaleLblEl.innerText = isRtRow ? (hasSale ? "실거래 기준 추정 (최근 거래 중앙값)" : "최근 실거래 없음 · 거래 없는 평형") : ("KB 매매 일반가 (" + DATA_DATE + ")");

  var linkQuery = [d[2], d[3], d[4]].filter(Boolean).join(" ");
  var encLinkQuery = encodeURIComponent(linkQuery);
  var naverLink = document.getElementById("shLinkNaver");
  if (naverLink) naverLink.href = "https://m.land.naver.com/search/result/" + encLinkQuery;
  var hogangLink = document.getElementById("shLinkHogang");
  if (hogangLink) hogangLink.href = "https://hogangnono.com/search?q=" + encLinkQuery;
  var kakaoLink = document.getElementById("shLinkKakao");
  if (kakaoLink) kakaoLink.href = "https://map.kakao.com/?q=" + encLinkQuery;

  var isToheo = d[26] === 1;
  var loanRule = getEffectiveLoanRule(isToheo, curHouses, curFirstHome, d[1], Number(d[6]), curIncome);
  var dynLoan = calcDynamicLoan(Number(d[6]), isToheo, curHouses, curIncome, curFirstHome, d[1]);
  var rcInfo = calcRealCashInfo(d, curMode);
  var ltvPct = loanRule.ltvPct;
  var dsrNote = curIncome > 0 ? (" · DSR " + fmtEok(curIncome)) : "";

  if (curMode === "GAP") {
    var gapBlocked = isToheo || curHouses >= 3;
    document.getElementById("shDeductLbl").innerText = isToheo ? "토지거래허가구역 (갭투자 불가)" : (curHouses >= 3 ? "다주택(3주택+) 갭투자 제한" : (isRtRow ? "전세 보증금 차감 (KB 전세 없음)" : "전세 보증금 차감 (KB 전세)"));
    document.getElementById("shDeduct").innerText = gapBlocked ? "매수 제한" : (d[7] > 0 ? ("-" + fmtEok(d[7])) : "데이터 없음");
  } else if (ltvPct <= 0) {
    document.getElementById("shDeductLbl").innerText = loanRule.label;
    document.getElementById("shDeduct").innerText = "-0만 원";
  } else {
    document.getElementById("shDeductLbl").innerText = loanRule.label + " 대출 추정" + dsrNote;
    document.getElementById("shDeduct").innerText = hasSale ? ("-" + fmtEok(dynLoan)) : "-";
  }
  var shLoanNoteEl = document.getElementById("shLoanNote");
  if (shLoanNoteEl) {
    var loanNoteTxt = (curMode === "GAP") ? "" : (loanRule.note || "");
    if (curMode === "LIVE" && loanRule.appliedGeneral) loanNoteTxt = "생애최초 우대가 유리할 때 자동 적용 (불리한 구간은 일반 기준) — 이 단지·소득에서는 일반 무주택 기준이 더 유리해 일반 기준을 적용했어요.";
    else if (curMode === "LIVE" && loanRule.capKind !== "none" && hasSale) loanNoteTxt = "이 단지 시가 " + fmtEok(Number(d[6])) + " 기준 금액 상한 " + fmtEok(loanRule.capMan) + " · " + loanNoteTxt;
    shLoanNoteEl.innerText = loanNoteTxt;
    shLoanNoteEl.style.display = loanNoteTxt ? "block" : "none";
  }

  // '진짜 필요 현금' = 자기자본(매매가 - 대출한도 / 갭) + 취득세·복비(추정) 상세 분해
  // (기존 바깥쪽 '취득세 추정·중개수수료 추정·필요 총 실부담 현금' 줄은 이 박스와 숫자가 겹쳐 중복이라 제거)
  var rcMain = document.getElementById("shRealCash");
  if (rcMain) {
    if (!hasSale) {
      rcMain.innerText = "최근 실거래 없음";
      document.getElementById("shRealBreak").innerText = "이 평형은 최근 실거래가 없어 시세·자기자본을 추정하지 않습니다";
    } else if (rcInfo.blocked) {
      rcMain.innerText = "갭투자 불가";
      document.getElementById("shRealBreak").innerText = isToheo ? "토지거래허가구역 · 실거주 2년 의무로 전세 승계 갭투자 불가" : "3주택 이상 갭투자 제한";
    } else if (rcInfo.nodata) {
      rcMain.innerText = "전세 데이터 없음";
      document.getElementById("shRealBreak").innerText = "전세 시세가 없어 갭 기준 자기자본을 계산할 수 없습니다";
    } else {
      rcMain.innerText = fmtEok(rcInfo.realCash);
      document.getElementById("shRealBreak").innerText = "자기자본 " + fmtEok(rcInfo.equity) + " + 취득세/복비 약 " + fmtEok(rcInfo.extra);
    }
    var eqLblEl = document.getElementById("shRealEquityLbl");
    if (eqLblEl) eqLblEl.innerText = curMode === "GAP" ? "자기자본 (갭 = 매매가 - 전세보증금)" : "자기자본 (매매가 - 대출한도)";
    var eqEl = document.getElementById("shRealEquity");
    if (eqEl) eqEl.innerText = (rcInfo.blocked || rcInfo.nodata || !hasSale) ? "-" : fmtEok(rcInfo.equity);
    var rtEl = document.getElementById("shRealTax");
    if (rtEl) rtEl.innerText = hasSale ? ("+" + fmtEok(rcInfo.tax.total) + " (" + (rcInfo.tax.rate * 100).toFixed(2) + "%)") : "-";
    var rfEl = document.getElementById("shRealFee");
    if (rfEl) rfEl.innerText = hasSale ? ("+" + fmtEok(rcInfo.fee.total) + " (" + (rcInfo.fee.rate * 100).toFixed(1) + "%+VAT)") : "-";
    var noteEl = document.getElementById("shRealNote");
    if (noteEl) noteEl.innerText = hasSale ? ("추정치 · " + rcInfo.tax.note + " / 중개보수: " + rcInfo.fee.note + " / 실제 세액·요율은 조건과 협의에 따라 달라질 수 있습니다") : "최근 실거래가 없어 취득세·중개보수 추정을 생략했습니다";
  }

  document.getElementById("shScore").innerText = d[13];
  document.getElementById("shPtsDisc").innerText = d[14] + "점";
  if (d[8] <= 0) {
    document.getElementById("shPtsJ").innerText = "0점 (데이터 없음)";
  } else if (d[8] >= 80) {
    document.getElementById("shPtsJ").innerText = Math.min(d[15], 10) + "점 (전세가율 80%+ 주의)";
  } else {
    document.getElementById("shPtsJ").innerText = d[15] + "점";
  }
  document.getElementById("shPtsHh").innerText = d[5] > 0 ? (d[16] + "점") : "세대수 확인중 (미산정)";
  document.getElementById("shReason").innerText = d[20] || (isRtRow ? "KB 시세 없음 · 실거래 기준 추정" : "KB 일반가 밴드 내 안정 흐름");

  var shJeonseLblEl = document.getElementById("shJeonseLbl");
  if (shJeonseLblEl) shJeonseLblEl.innerText = isRtRow ? "전세 · 전세가율 (KB 시세 없음)" : "KB 전세 · 전세가율";
  document.getElementById("shJeonse").innerText = d[8] > 0 ? (fmtEok(d[7]) + " (" + d[8] + "%)") : (isRtRow ? "KB 전세 시세 없음" : "데이터 없음");
  document.getElementById("shRt").innerText = d[24] > 0 ? (fmtEok(d[24]) + (d[23] ? " (" + d[23] + ")" : "")) : "최근 실거래 없음";

  // 05. 월급·금리 스트레스 계산 (표준 PMT, 30년 만기, 기준 4.0% / +1%p / +2%p)
  var netMan = curNetMonthly > 0 ? curNetMonthly : estimateNetMonthlyMan(curIncome);
  var netSrcLbl = curNetMonthly > 0 ? "입력·연동 실수령액" : "연봉 기반 추정치";
  var loanForStress = (curMode === "LIVE" && ltvPct > 0) ? dynLoan : 0;
  var m4 = Math.round(calcPMTMan(loanForStress, 4.0, 30));
  var m5 = Math.round(calcPMTMan(loanForStress, 5.0, 30));
  var m6 = Math.round(calcPMTMan(loanForStress, 6.0, 30));
  var p4 = netMan > 0 ? Math.round((m4 / netMan) * 100) : 0;
  var p5 = netMan > 0 ? Math.round((m5 / netMan) * 100) : 0;
  var p6 = netMan > 0 ? Math.round((m6 / netMan) * 100) : 0;
  var jd = judgeStress(p4, p6);

  var stNetEl = document.getElementById("shStNet");
  if (stNetEl) {
    stNetEl.innerText = netMan > 0 ? ("월 " + netMan.toLocaleString() + "만 원 (" + netSrcLbl + ")") : "연소득 미입력";
    document.getElementById("shStBase").innerText = !hasSale ? "최근 실거래 없음" : (loanForStress > 0 ? ("월 " + m4.toLocaleString() + "만 원 (실수령액의 " + p4 + "%)") : "대출 없음 (갭투자/제한)");
    document.getElementById("shStP1").innerText = loanForStress > 0 ? ("월 " + m5.toLocaleString() + "만 원 (" + p5 + "% · +" + (m5 - m4).toLocaleString() + "만)") : "-";
    document.getElementById("shStP2").innerText = loanForStress > 0 ? ("월 " + m6.toLocaleString() + "만 원 (" + p6 + "% · +" + (m6 - m4).toLocaleString() + "만)") : "-";
    var stVerdict = document.getElementById("shStVerdict");
    stVerdict.innerText = !hasSale ? "최근 실거래 없음 (월 원리금 계산 불가)" : (loanForStress > 0 ? jd.txt : "전세·현금 중심 거래 (월 원리금 없음)");
    stVerdict.style.color = loanForStress > 0 ? jd.col : "#94A3B8";
  }

  var warnBox = document.getElementById("shWarnBox");
  var warnTxt = document.getElementById("shWarnTxt");
  if (d[22]) {
    warnBox.style.borderColor = d[21] === "RED" ? "rgba(244,63,94,0.65)" : "rgba(251,191,36,0.65)";
    warnTxt.style.color = d[21] === "RED" ? "#FB7185" : "#FBBF24";
    warnTxt.innerText = "주의: " + d[22];
  } else {
    warnBox.style.borderColor = "rgba(52,211,153,0.35)";
    warnTxt.style.color = "#34D399";
    warnTxt.innerText = "정상: 전세가율 과열·무거래 호가 급등 등 특이 위험 없음";
  }

  syncSheetFavBtn();
  syncSheetImjangBtn();
  syncSheetCompareBtn();
  document.getElementById("sheetBackdrop").classList.add("open");
}

function closeSheet() {
  document.getElementById("sheetBackdrop").classList.remove("open");
  currentSheetRow = null;
}

function roundRectPath(ctx, x, y, w, h, r) {
  ctx.beginPath();
  ctx.moveTo(x + r, y);
  ctx.lineTo(x + w - r, y);
  ctx.quadraticCurveTo(x + w, y, x + w, y + r);
  ctx.lineTo(x + w, y + h - r);
  ctx.quadraticCurveTo(x + w, y + h, x + w - r, y + h);
  ctx.lineTo(x + r, y + h);
  ctx.quadraticCurveTo(x, y + h, x, y + h - r);
  ctx.lineTo(x, y + r);
  ctx.quadraticCurveTo(x, y, x + r, y);
  ctx.closePath();
}

function drawJiknoEmblem(ctx, x, y, size) {
  ctx.save();
  roundRectPath(ctx, x, y, size, size, Math.round(size * 0.24));
  var bgGrad = ctx.createLinearGradient(x, y, x + size, y + size);
  bgGrad.addColorStop(0, "#1E293B");
  bgGrad.addColorStop(1, "#0F172A");
  ctx.fillStyle = bgGrad;
  ctx.fill();
  ctx.lineWidth = 3;
  var ringGrad = ctx.createLinearGradient(x, y, x + size, y + size);
  ringGrad.addColorStop(0, "#38BDF8");
  ringGrad.addColorStop(0.5, "#A855F7");
  ringGrad.addColorStop(1, "#FBBF24");
  ctx.strokeStyle = ringGrad;
  ctx.stroke();

  ctx.fillStyle = ringGrad;
  ctx.font = "900 " + Math.round(size * 0.44) + "px sans-serif";
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.fillText("J%", x + size / 2, y + size / 2 + 2);
  ctx.restore();
}

function findCurrentAptRow() {
  if (typeof currentSheetRow !== "undefined" && currentSheetRow) return currentSheetRow;
  if (typeof currentSheetCid === "undefined" || !currentSheetCid) return null;
  if (typeof ROWS !== "undefined" && Array.isArray(ROWS)) {
    for (var i = 0; i < ROWS.length; i++) {
      if (ROWS[i][0] === currentSheetCid) return ROWS[i];
    }
  }
  if (typeof DATA !== "undefined" && Array.isArray(DATA)) {
    for (var j = 0; j < DATA.length; j++) {
      if (DATA[j][0] === currentSheetCid) return DATA[j];
    }
  }
  return null;
}

function fmtCardEok(man) {
  if (typeof fmtEok === "function") return fmtEok(man);
  var v = Math.round(Number(man) || 0);
  if (v <= 0) return "0원";
  var eok = Math.floor(v / 10000);
  var rem = v % 10000;
  if (eok > 0 && rem > 0) return eok + "억 " + rem.toLocaleString() + "만";
  if (eok > 0) return eok + "억";
  return rem.toLocaleString() + "만";
}

function downloadCardImage() {
  try {
    var d = findCurrentAptRow();
    if (!d) {
      alert("단지 데이터를 불러오는 중입니다. 잠시 후 다시 눌러주세요.");
      return;
    }

    var canvas = document.createElement("canvas");
    canvas.width = 1080;
    canvas.height = 1380;
    var ctx = canvas.getContext("2d");

    // 1. 배경
    ctx.fillStyle = "#070B14";
    ctx.fillRect(0, 0, 1080, 1350);

    var gradTop = ctx.createLinearGradient(0, 0, 1080, 0);
    gradTop.addColorStop(0, "#38BDF8");
    gradTop.addColorStop(0.5, "#A855F7");
    gradTop.addColorStop(1, "#FBBF24");
    ctx.fillStyle = gradTop;
    ctx.fillRect(0, 0, 1080, 14);

    // 2. 상단 직노20퍼센트 브랜드 헤더 + J% 엠블럼
    drawJiknoEmblem(ctx, 68, 48, 76);

    ctx.fillStyle = "#FFFFFF";
    ctx.font = "900 30px sans-serif";
    ctx.fillText("직노20퍼센트 RESEARCH", 162, 82);

    ctx.fillStyle = "#FBBF24";
    ctx.font = "800 22px sans-serif";
    ctx.fillText("내집컷 · 내 예산·월급 컷에 딱 들어오는 집", 162, 116);

    var todayStr = new Date().toISOString().slice(0, 10).replace(/-/g, ".");
    ctx.save();
    ctx.textAlign = "right";
    ctx.fillStyle = "#94A3B8";
    ctx.font = "600 22px sans-serif";
    ctx.fillText("기준일 " + todayStr, 1012, 82);
    ctx.fillText("KB시세·실거래 추정", 1012, 114);
    ctx.restore();

    ctx.strokeStyle = "#1E293B";
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.moveTo(68, 152);
    ctx.lineTo(1012, 152);
    ctx.stroke();

    // 3. 단지명 & 기본 스펙
    ctx.fillStyle = "#FFFFFF";
    ctx.font = "900 54px sans-serif";
    var rawName = String(d[4] || "");
    var titleTxt = rawName.length > 15 ? rawName.slice(0, 15) + "…" : rawName;
    ctx.fillText(titleTxt, 68, 224);

    var ymTxt = fmtBuiltYear(d[27]);
    ymTxt = ymTxt ? (" · " + ymTxt) : "";
    ctx.fillStyle = "#CBD5E1";
    var cardPyTxt = fmtSupplyPyeong(d[25]);
    var cardSpecTxt = d[2] + " " + d[3] + " · " + fmtHhCount(d[5]) + " · 전용 " + d[25] + "㎡" + (cardPyTxt ? (" (" + cardPyTxt + ")") : "") + ymTxt;
    ctx.font = "700 29px sans-serif";
    if (ctx.measureText(cardSpecTxt).width > 944) ctx.font = "700 24px sans-serif";
    ctx.fillText(cardSpecTxt, 68, 276);

    // 4. 핵심 매매가 & 실부담금 박스 (화면 바텀시트 계산 결과 직접 반영)
    roundRectPath(ctx, 64, 318, 952, 265, 28);
    ctx.fillStyle = "#0F172A";
    ctx.fill();
    ctx.lineWidth = 3;
    ctx.strokeStyle = "#FBBF24";
    ctx.stroke();

    var modeNow = (typeof curMode !== "undefined") ? curMode : "LIVE";
    var hNow = (typeof curHouses !== "undefined") ? curHouses : 1;
    var incNow = (typeof curIncome !== "undefined") ? curIncome : 10000;
    var firstNow = (typeof curFirstHome !== "undefined") ? curFirstHome : 0;
    var isToheo = Number(d[26]) === 1;
    var dynTax = calcAcqTaxDetail(Number(d[6]), Number(d[25] || 84), hNow, isToheo).total;
    var dynBroker = calcBrokerageFeeDetail(Number(d[6])).total;
    var maxLoan = calcDynamicLoan(Number(d[6]), isToheo, hNow, incNow, firstNow, d[1]);
    var reqCash = 0;
    if (modeNow === "GAP") {
      reqCash = (isToheo || hNow >= 3) ? -1 : (Number(d[6]) - Number(d[7]) + dynTax + dynBroker);
    } else {
      reqCash = Number(d[6]) - maxLoan + dynTax + dynBroker;
    }
    var effLoanRule = getEffectiveLoanRule(isToheo, hNow, firstNow, d[1], Number(d[6]), incNow);
    var ltvPct = effLoanRule.ltvPct;
    var houseLabel = firstNow ? (effLoanRule.appliedGeneral ? "생애최초(일반 기준)" : "생애최초") : (hNow + "주택");
    var modeLabel = modeNow === "GAP"
      ? ("갭투자 · " + hNow + "주택")
      : (houseLabel + " · LTV " + ltvPct + "%" + (incNow > 0 ? (" · 연소득 " + fmtCardEok(incNow)) : ""));

    var isRtRowCard = String(d[0]).indexOf("RT_") === 0;
    ctx.fillStyle = "#94A3B8";
    ctx.font = "700 26px sans-serif";
    ctx.fillText(isRtRowCard ? "실거래 기준 추정 (중앙값)" : "KB 매매 일반가 (추정)", 108, 380);
    ctx.fillStyle = "#FFFFFF";
    ctx.font = "900 52px sans-serif";
    ctx.fillText(fmtCardEok(d[6]), 108, 446);

    ctx.fillStyle = "#38BDF8";
    var reqLbl = "필요 실부담 현금 [" + modeLabel + "]";
    var reqFs = 25;
    ctx.font = "700 " + reqFs + "px sans-serif";
    while (reqFs > 19 && ctx.measureText(reqLbl).width > 475) {
      reqFs -= 1;
      ctx.font = "700 " + reqFs + "px sans-serif";
    }
    ctx.fillText(reqLbl, 510, 380, 475);
    ctx.fillStyle = reqCash < 0 ? "#F87171" : "#FBBF24";
    ctx.font = "900 52px sans-serif";
    ctx.fillText(reqCash < 0 ? "갭투자 불가" : fmtCardEok(reqCash), 510, 446);

    var loanMan = modeNow === "GAP" ? Number(d[7]) : maxLoan;
    var loanDesc = modeNow === "GAP" ? ("전세보증금 -" + fmtCardEok(d[7])) : ("대출차감 -" + fmtCardEok(loanMan));
    ctx.fillStyle = "#CBD5E1";
    ctx.font = "600 24px sans-serif";
    ctx.fillText(loanDesc + "  |  취득세·중개보수 +" + fmtCardEok(dynTax + dynBroker) + " 포함", 108, 535);

    // 배경 중앙 은은한 브랜드 워터마크
    ctx.save();
    ctx.globalAlpha = 0.05;
    ctx.fillStyle = "#FFFFFF";
    ctx.font = "900 84px sans-serif";
    ctx.textAlign = "center";
    ctx.fillText("직노20퍼센트", 540, 825);
    ctx.restore();

    // 5. 4대 핵심 지표 그리드 (실거래 날짜 2줄 분리 + 시세진단 박스 내부 자동 맞춤)
    var jeonseTxt = Number(d[8]) > 0 ? (fmtCardEok(d[7]) + " (" + d[8] + "%)") : "데이터 미제공";
    var rtMain = Number(d[24]) > 0 ? fmtCardEok(d[24]) : "최근 실거래 없음";
    var rtSub = Number(d[24]) > 0 && d[23] ? ("(" + d[23] + ")") : "";
    var statusTxt = d[20] ? String(d[20]) : "KB 일반가 밴드 내 안정";
    var metrics = [
      { lbl: "급매 저평가 점수", val: d[13] + "점 / 100점", sub: "", col: Number(d[13]) >= 75 ? "#38BDF8" : "#F8FAFC" },
      { lbl: isRtRowCard ? "전세 · 전세가율 (KB 시세 없음)" : "KB 전세가 · 전세가율", val: jeonseTxt, sub: "", col: (Number(d[8]) >= 58 && Number(d[8]) <= 78) ? "#34D399" : (Number(d[8]) >= 80 ? "#F87171" : "#F8FAFC") },
      { lbl: "최근 국토부 실거래가", val: rtMain, sub: rtSub, col: Number(d[24]) > 0 ? "#FBBF24" : "#94A3B8" },
      { lbl: "시세·위험 진단", val: statusTxt, sub: "", col: "#E2E8F0", wrap: true }
    ];

    for (var i = 0; i < metrics.length; i++) {
      var colIdx = i % 2;
      var rowIdx = Math.floor(i / 2);
      var bx = 64 + colIdx * 488;
      var by = 620 + rowIdx * 206;
      var maxInnerW = 396;
      roundRectPath(ctx, bx, by, 464, 178, 22);
      ctx.fillStyle = "rgba(17, 24, 39, 0.92)";
      ctx.fill();
      ctx.lineWidth = 2;
      ctx.strokeStyle = "#1E293B";
      ctx.stroke();

      ctx.fillStyle = "#94A3B8";
      ctx.font = "700 24px sans-serif";
      ctx.fillText(metrics[i].lbl, bx + 34, by + 56);

      ctx.fillStyle = metrics[i].col;
      if (metrics[i].sub) {
        ctx.font = "900 36px sans-serif";
        ctx.fillText(metrics[i].val, bx + 34, by + 114, maxInnerW);
        ctx.fillStyle = "#D97706";
        ctx.font = "700 23px sans-serif";
        ctx.fillText(metrics[i].sub, bx + 36, by + 148, maxInnerW);
      } else if (metrics[i].wrap) {
        var fSize = 34;
        ctx.font = "900 " + fSize + "px sans-serif";
        while (fSize > 24 && ctx.measureText(metrics[i].val).width > maxInnerW) {
          fSize -= 2;
          ctx.font = "900 " + fSize + "px sans-serif";
        }
        if (ctx.measureText(metrics[i].val).width <= maxInnerW) {
          ctx.fillText(metrics[i].val, bx + 34, by + 124, maxInnerW);
        } else {
          var words = metrics[i].val.split(" ");
          var line1 = "", line2 = "";
          for (var w = 0; w < words.length; w++) {
            var test = line1 ? (line1 + " " + words[w]) : words[w];
            if (ctx.measureText(test).width <= maxInnerW) line1 = test;
            else line2 += (line2 ? " " : "") + words[w];
          }
          ctx.fillText(line1, bx + 34, by + 106, maxInnerW);
          ctx.fillText(line2, bx + 34, by + 144, maxInnerW);
        }
      } else {
        var fs = 38;
        ctx.font = "900 " + fs + "px sans-serif";
        while (fs > 24 && ctx.measureText(metrics[i].val).width > maxInnerW) {
          fs -= 2;
          ctx.font = "900 " + fs + "px sans-serif";
        }
        ctx.fillText(metrics[i].val, bx + 34, by + 126, maxInnerW);
      }
    }

    // 6. 한줄 판정 요약 박스
    roundRectPath(ctx, 64, 1052, 952, 114, 20);
    ctx.fillStyle = "rgba(56, 189, 248, 0.12)";
    ctx.fill();
    ctx.lineWidth = 2;
    ctx.strokeStyle = "rgba(56, 189, 248, 0.45)";
    ctx.stroke();

    var cashNow = (typeof curCash !== "undefined") ? Number(curCash) : 20000;
    var verdict = "내 보유 현금(" + fmtCardEok(cashNow) + ") 기준 ";
    if (reqCash < 0) verdict += "토허제·규제지역으로 전세 승계 매수가 제한됩니다.";
    else if (reqCash <= cashNow) verdict += "실부담금 충족! 예산 내 매수 가능한 단지입니다.";
    else verdict += "현금 " + fmtCardEok(reqCash - cashNow) + " 추가 확보 시 진입 가능합니다.";

    ctx.fillStyle = "#E0F2FE";
    ctx.font = "700 27px sans-serif";
    var cNet = (typeof curNetMonthly !== "undefined" && curNetMonthly > 0) ? curNetMonthly : estimateNetMonthlyMan((typeof curIncome !== "undefined") ? curIncome : 10000);
    var cLoan = (curMode === "LIVE" && typeof dynLoan !== "undefined" && dynLoan > 0) ? dynLoan : 0;
    var cardVerdict = verdict;
    if (cLoan > 0 && cNet > 0) {
      var cm4 = Math.round(calcPMTMan(cLoan, 4.0, 30));
      var cm6 = Math.round(calcPMTMan(cLoan, 6.0, 30));
      var cp4 = Math.round((cm4 / cNet) * 100);
      var cp6 = Math.round((cm6 / cNet) * 100);
      var cjd = judgeStress(cp4, cp6);
      cardVerdict = cjd.txt + " (4% 월" + cm4.toLocaleString() + "만/" + cp4 + "% · +2%p 월" + cm6.toLocaleString() + "만/" + cp6 + "%)";
    }
    ctx.fillText("💡 " + cardVerdict, 96, 1118, 888);

    // 7. 하단 직노20퍼센트 공식 브랜드 푸터
    ctx.fillStyle = "#0B1120";
    ctx.fillRect(0, 1205, 1080, 175);
    ctx.strokeStyle = "#1E293B";
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.moveTo(0, 1205);
    ctx.lineTo(1080, 1205);
    ctx.stroke();

    drawJiknoEmblem(ctx, 64, 1226, 102);

    ctx.fillStyle = "#FFFFFF";
    ctx.font = "900 28px sans-serif";
    ctx.fillText("직노20퍼센트 · AI & AUTOMATION", 188, 1265);

    ctx.fillStyle = "#FBBF24";
    ctx.font = "800 23px sans-serif";
    ctx.fillText("내 현금 역산 조회: apt-radar-5gh.pages.dev", 188, 1301);

    ctx.fillStyle = "#94A3B8";
    ctx.font = "600 20px sans-serif";
    ctx.fillText("매일 08:30 변화 알람 @jikno20_radar  |  표기 가격은 KB·실거래 추정치(실제 호가 아님)", 188, 1331);

    var fileName = "직노20퍼센트_내집컷_" + d[2] + "_" + rawName.replace(/\s+/g, "") + ".png";
    var dataUrl = canvas.toDataURL("image/png");

    // 모바일/PC 모두 즉시 다운로드 실행
    var link = document.createElement("a");
    link.download = fileName;
    link.href = dataUrl;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
  } catch (err) {
    alert("카드 생성 중 오류: " + err.message);
  }
}

function syncSheetFavBtn() {
  var favs = getFavs();
  var btn = document.getElementById("shSaveBtn");
  var isSaved = favs.indexOf(currentSheetCid) !== -1;
  btn.classList.toggle("saved", isSaved);
  btn.innerText = isSaved ? "✓ 관심 저장됨" : "관심 단지 저장";
}

function toggleSheetFav() {
  if (!currentSheetCid) return;
  var favs = getFavs();
  if (favs.indexOf(currentSheetCid) !== -1) {
    favs = favs.filter(function(x) { return x !== currentSheetCid; });
  } else {
    favs.push(currentSheetCid);
  }
  localStorage.setItem("jikno_favs", JSON.stringify(favs));
  updateFavBadge();
  syncSheetFavBtn();
  if (curView === "FAV") renderAll();
  try { if (typeof V2A_ON !== "undefined" && V2A_ON && typeof V2A_VIEW !== "undefined" && V2A_VIEW === "watch") v2aRenderView("watch"); } catch (e) {}
  try { if (typeof v2aAuthAutoPush === "function") v2aAuthAutoPush(); } catch (e) {}
}

// ── 임장 준비팩 Stage 2: 메인 상세 시트에서 임장 대상 저장 + 비교용 메타 스냅샷 ──
// 상세 페이지(/apt/{cid}.html)의 임장 준비팩과 같은 localStorage 키(naejipcut_imjang_v1)를 쓴다.
var IMJANG_LS_KEY = "naejipcut_imjang_v1";
function readImjangStore() {
  try {
    var o = JSON.parse(localStorage.getItem(IMJANG_LS_KEY) || "{}");
    return (o && typeof o === "object" && !Array.isArray(o)) ? o : {};
  } catch (e) { return {}; }
}
function writeImjangStore(store) {
  try { localStorage.setItem(IMJANG_LS_KEY, JSON.stringify(store)); } catch (e) {}
}
function buildImjangMetaFromRow(cid, d) {
  if (!d) return null;
  var sale = Number(d[6]) || 0;
  // 상세 페이지·임장 비교표의 필요 현금·월 원리금은 메인 시트와 같은 SSOT(calcRealCashInfo)로 계산한다.
  // (예전에는 round(매매가×0.4/0.7) + 행의 취득세·중개보수(부가세·농특세 없음)를 따로 계산해
  //  시트의 '진짜 필요 현금'과 금액이 어긋났다)
  var rcInfo = null;
  if (sale > 0) { try { rcInfo = calcRealCashInfo(d, "LIVE"); } catch (e) { rcInfo = null; } }
  var loan = rcInfo ? (Number(rcInfo.loan) || 0) : 0;
  var needCash = (rcInfo && !rcInfo.blocked && !rcInfo.nodata) ? Math.round(rcInfo.realCash) : 0;
  var monthly = loan > 0 ? Math.round(calcPMTMan(loan, 4.0, 30)) : 0;
  var area = Number(d[25]) || 0;
  var areaTxt = area > 0 ? ("전용 " + area + "㎡" + (fmtSupplyPyeong(area) ? " · " + fmtSupplyPyeong(area) : "")) : "";
  return {
    name: String(d[4] || ""),
    region: ((d[2] || "") + " " + (d[3] || "")).trim(),
    area: areaTxt,
    kbSale: sale > 0 ? sale : null,
    needCash: needCash > 0 ? needCash : null,
    monthly: monthly > 0 ? monthly : null,
    jeonseRate: Number(d[8]) > 0 ? Number(d[8]) : null,
    gapScore: (typeof d[13] === "number") ? d[13] : null,
    url: "/apt/" + encodeURIComponent(String(cid)) + ".html",
    updatedAt: Date.now()
  };
}
function isSheetImjangSaved(cid) {
  if (!cid) return false;
  var st = readImjangStore()[String(cid)];
  return !!(st && st.saved);
}
function syncSheetImjangBtn() {
  var btn = document.getElementById("shImjangSaveBtn");
  if (!btn) return;
  var saved = isSheetImjangSaved(currentSheetCid);
  btn.classList.toggle("is-saved", saved);
  btn.setAttribute("aria-pressed", saved ? "true" : "false");
  var txt = document.getElementById("shImjangSaveTxt");
  if (txt) txt.innerText = saved ? "임장 목록에 담김 ✓" : "임장 대상으로 담기";
}
function toggleSheetImjang() {
  if (!currentSheetCid || !currentSheetRow) return;
  var Core = window.NaejipcutImjangCore;
  var meta = buildImjangMetaFromRow(currentSheetCid, currentSheetRow);
  var nowSaved = !isSheetImjangSaved(currentSheetCid);
  if (Core && typeof Core.setSaved === "function") {
    var res = Core.setSaved(currentSheetCid, meta, nowSaved);
    nowSaved = !!res.saved;
  } else {
    var store = readImjangStore();
    var key = String(currentSheetCid);
    var st = (store[key] && typeof store[key] === "object") ? store[key] : {};
    if (nowSaved) { st.saved = true; st.savedAt = Date.now(); }
    else { delete st.saved; delete st.savedAt; }
    st.meta = meta;
    st.updatedAt = Date.now();
    store[key] = st;
    writeImjangStore(store);
  }
  syncSheetImjangBtn();
  if (Core && typeof Core.syncMainEntry === "function") Core.syncMainEntry();
  if (window.radarTrack) window.radarTrack("imjang_save", { action: nowSaved ? "add" : "remove", from: "main" });
}
// 생활 제휴 컴팩트 배너(모두이사 무료 견적 · 결과 시트 하단 07 임장 준비팩 아래) 클릭 기록 — 업체·자리·캠페인 태그만 보낸다(연봉·현금·지역·단지명 금지)
// 2026-12-29~2027-01-03 2주 테스트 때의 자리(07 임장 준비팩 아래) 그대로 slot="imjang_below"로 집계한다(2026-12-30 상단 이동 때만 top_banner였고 2026-12-31 하단으로 되돌림)
function trackCpaClick() {
  try {
    if (window.radarTrack) window.radarTrack("cpa_click", { partner: "modooisa", slot: "imjang_below", campaign: "naejipcut_cpa_2wk" });
  } catch (e) {}
}

// ===== 2개 단지 VS 비교 모드 =====
function getCompareEntry(cid) {
  for (var i = 0; i < compareList.length; i++) {
    if (String(compareList[i].cid) === String(cid)) return compareList[i];
  }
  return null;
}
function isInCompare(cid) { return !!getCompareEntry(cid); }
function saveCompareList() {
  try { localStorage.setItem("jikno_compare", JSON.stringify(compareList)); } catch (e) {}
}
function loadCompareList() {
  try {
    var raw = JSON.parse(localStorage.getItem("jikno_compare") || "[]");
    if (!Array.isArray(raw)) return [];
    var out = [];
    for (var i = 0; i < raw.length && out.length < 2; i++) {
      var it = raw[i];
      if (typeof it === "string") out.push({ cid: it, idx: -1 });
      else if (it && it.cid) out.push({ cid: String(it.cid), idx: (typeof it.idx === "number" ? it.idx : -1) });
    }
    return out;
  } catch (e) { return []; }
}
function toggleCompare(cid, idx) {
  if (!cid) return;
  var cur = getCompareEntry(cid);
  if (cur) {
    compareList = compareList.filter(function(x) { return String(x.cid) !== String(cid); });
  } else {
    if (compareList.length >= 2) {
      alert("최대 2개 단지까지 비교할 수 있습니다.\n비교 바에서 하나를 빼고 다시 담아주세요.");
      return;
    }
    compareList.push({ cid: String(cid), idx: (typeof idx === "number" ? idx : -1) });
  }
  saveCompareList();
  updateCompareBar();
  syncCardCompareBtns();
  if (currentSheetCid === cid) syncSheetCompareBtn();
  var cb = document.getElementById("compareBackdrop");
  if (cb && cb.classList.contains("open")) renderCompare();
}
function removeCompareAt(i) {
  if (i < 0 || i >= compareList.length) return;
  compareList.splice(i, 1);
  saveCompareList();
  updateCompareBar();
  syncCardCompareBtns();
  syncSheetCompareBtn();
  var cb = document.getElementById("compareBackdrop");
  if (cb && cb.classList.contains("open")) renderCompare();
}
function clearCompare() {
  compareList = [];
  saveCompareList();
  updateCompareBar();
  syncCardCompareBtns();
  syncSheetCompareBtn();
  var cb = document.getElementById("compareBackdrop");
  if (cb) cb.classList.remove("open");
}
function updateCompareBar() {
  var bar = document.getElementById("compareBar");
  if (!bar) return;
  if (!compareList.length) {
    bar.classList.remove("show");
    if (document.body) document.body.classList.remove("has-compare");
    return;
  }
  bar.classList.add("show");
  if (document.body) document.body.classList.add("has-compare");
  var names = [];
  for (var i = 0; i < compareList.length; i++) {
    var e = compareList[i];
    var base = ROW_MAP.get(e.cid);
    var row = base ? applyTypeToRow(base, e.idx) : null;
    names.push((i === 0 ? "A " : "B ") + (row ? row[4] : e.cid));
  }
  var titleEl = document.getElementById("cmpBarTitle");
  var namesEl = document.getElementById("cmpBarNames");
  var goEl = document.getElementById("cmpBarGo");
  if (titleEl) titleEl.innerText = compareList.length >= 2 ? "⚖️ VS 비교 준비 완료 (2/2)" : "⚖️ 비교함 1/2 · 하나 더 담아주세요";
  if (namesEl) namesEl.innerText = names.join("  vs  ");
  if (goEl) {
    if (compareList.length >= 2) {
      goEl.disabled = false;
      goEl.classList.add("ready");
      goEl.innerText = "⚖️ 2개 비교하기";
    } else {
      goEl.disabled = true;
      goEl.classList.remove("ready");
      goEl.innerText = "1개 더 담기";
    }
  }
}
function syncCardCompareBtns() {
  var btns = document.querySelectorAll(".cmp-btn");
  for (var i = 0; i < btns.length; i++) {
    var cid = btns[i].getAttribute("data-cmp-cid");
    var on = isInCompare(cid);
    btns[i].classList.toggle("on", on);
    btns[i].innerText = on ? "✓ 비교중" : "⚖️ 비교";
  }
  var cards = document.querySelectorAll(".apt-card");
  for (var j = 0; j < cards.length; j++) {
    cards[j].classList.toggle("in-cmp", isInCompare(cards[j].getAttribute("data-cid")));
  }
}
function syncSheetCompareBtn() {
  var btn = document.getElementById("shCompareBtn");
  if (!btn) return;
  var on = currentSheetCid ? isInCompare(currentSheetCid) : false;
  if (on) {
    btn.innerText = "✓ 비교함에 담김 (누르면 빼기)";
    btn.style.background = "#10B981";
    btn.style.color = "#FFFFFF";
    btn.style.borderColor = "#10B981";
  } else {
    btn.innerText = "⚖️ 이 단지 비교 담기";
    btn.style.background = "#1E293B";
    btn.style.color = "#38BDF8";
    btn.style.borderColor = "rgba(56,189,248,0.45)";
  }
}
function toggleSheetCompare() {
  if (!currentSheetCid) return;
  if (isInCompare(currentSheetCid)) {
    toggleCompare(currentSheetCid);
    return;
  }
  if (compareList.length >= 2) {
    alert("최대 2개 단지까지 비교할 수 있습니다.\n비교 바에서 하나를 빼고 다시 담아주세요.");
    return;
  }
  var idx = (typeof currentSheetTypeIdx === "number" && currentSheetTypeIdx >= 0) ? currentSheetTypeIdx : -1;
  toggleCompare(currentSheetCid, idx);
}
function openCompare() {
  if (compareList.length < 2) {
    alert("비교할 단지를 2개 담아주세요.");
    return;
  }
  renderCompare();
  var cb = document.getElementById("compareBackdrop");
  if (cb) cb.classList.add("open");
}
function closeCompare() {
  var cb = document.getElementById("compareBackdrop");
  if (cb) cb.classList.remove("open");
}
function openCompareDetail(i) {
  var e = compareList[i];
  if (!e) return;
  closeCompare();
  var d = ROW_MAP.get(e.cid);
  if (!d) return;
  if (typeof e.idx === "number" && e.idx >= 0 && Array.isArray(d[28]) && d[28][e.idx]) selectSheetType(e.cid, e.idx);
  else openSheet(e.cid);
}
function escHtml(s) {
  return String(s == null ? "" : s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}
function getCompareRows() {
  var rows = [];
  for (var i = 0; i < compareList.length; i++) {
    var e = compareList[i];
    var base = ROW_MAP.get(e.cid);
    if (!base) continue;
    rows.push(applyTypeToRow(base, e.idx));
  }
  return rows;
}
function compareMetrics(d) {
  var isToheo = d[26] === 1;
  var sale = Number(d[6]) || 0;
  var area = Number(d[25] || 84);
  var rc = calcRealCashInfo(d, curMode);
  var loan = calcDynamicLoan(sale, isToheo, curHouses, curIncome, curFirstHome, d[1]);
  var netMan = curNetMonthly > 0 ? curNetMonthly : estimateNetMonthlyMan(curIncome);
  var m4 = loan > 0 ? Math.round(calcPMTMan(loan, 4.0, 30)) : 0;
  var m6 = loan > 0 ? Math.round(calcPMTMan(loan, 6.0, 30)) : 0;
  var dsr = (netMan > 0 && m4 > 0) ? Math.round(m4 / netMan * 100) : 0;
  var dsr6 = (netMan > 0 && m6 > 0) ? Math.round(m6 / netMan * 100) : 0;
  var ltvPct = getEffectiveLoanRule(isToheo, curHouses, curFirstHome, d[1], sale, curIncome).ltvPct;
  return {
    d: d, isToheo: isToheo, sale: sale, area: area, rc: rc, loan: loan, ltvPct: ltvPct,
    netMan: netMan, m4: m4, m6: m6, dsr: dsr, dsr6: dsr6,
    lease: Number(d[7] || 0), j: Number(d[8] || 0), gap: Number(d[9] || 0),
    score: Number(d[13] || 0), hh: Number(d[5] || 0), rtAmt: Number(d[24] || 0), rtDate: d[23] || ""
  };
}
function renderCompare() {
  var body = document.getElementById("compareBody");
  if (!body) return;
  var rows = getCompareRows();
  if (rows.length < 2) {
    body.innerHTML = '<div class="empty-card"><h3>비교할 단지 2개가 필요합니다</h3><p>단지 카드의 ⚖️ 비교 버튼으로 2개를 담아주세요.</p></div>';
    return;
  }
  var a = compareMetrics(rows[0]);
  var b = compareMetrics(rows[1]);
  var winA = 0, winB = 0;
  function vsRow(lbl, aMain, aSub, bMain, bSub, cmpA, cmpB, dir) {
    var aWin = false, bWin = false;
    if (dir && cmpA != null && cmpB != null && cmpA !== cmpB) {
      if (dir === "lower") { aWin = cmpA < cmpB; bWin = cmpB < cmpA; }
      else if (dir === "higher") { aWin = cmpA > cmpB; bWin = cmpB > cmpA; }
    }
    if (aWin) winA++;
    if (bWin) winB++;
    return '<div class="vs-row">' +
      '<div class="vs-lbl">' + lbl + '</div>' +
      '<div class="vs-val' + (aWin ? ' vs-win' : '') + '"><b>' + aMain + (aWin ? '<span class="vs-win-mark">✓</span>' : '') + '</b>' + (aSub ? '<small>' + aSub + '</small>' : '') + '</div>' +
      '<div class="vs-val' + (bWin ? ' vs-win' : '') + '"><b>' + bMain + (bWin ? '<span class="vs-win-mark">✓</span>' : '') + '</b>' + (bSub ? '<small>' + bSub + '</small>' : '') + '</div>' +
      '</div>';
  }
  function rcMainText(m) { return m.rc.blocked ? "갭투자 불가" : (m.rc.nodata ? "전세 데이터 없음" : fmtEok(m.rc.realCash)); }
  function rcSubText(m) {
    if (m.rc.blocked) return (m.isToheo ? "토허제 · 실거주 전용" : "3주택+ 갭투자 제한");
    if (m.rc.nodata) return "전세 시세 데이터 없음";
    return "자기자본 " + fmtEok(m.rc.equity) + " + 세금·복비 " + fmtEok(m.rc.extra);
  }
  function rcCmp(m) { return (m.rc.blocked || m.rc.nodata) ? null : m.rc.realCash; }
  function loanSub(m) {
    var reg = m.isToheo ? "토허제" : "비규제";
    var inc = curIncome > 0 ? (" · 연소득 " + fmtEok(curIncome)) : " · 소득 제한 없음";
    var houseTxt = curFirstHome ? "생애최초" : (curHouses + "주택");
    return reg + " · " + houseTxt + " LTV " + m.ltvPct + "%" + inc;
  }
  function monthSub(m) {
    var pre = curMode === "GAP" ? "실거주 전환 기준 · " : "";
    if (m.m4 <= 0) return pre + "대출 없음 · 현금 중심";
    return pre + "4% 30년 · +2%p 월 " + m.m6.toLocaleString() + "만";
  }
  function dsrSub(m) {
    if (m.netMan <= 0) return "연소득 미입력";
    if (m.dsr <= 0) return "월 실수령 " + m.netMan.toLocaleString() + "만 · 대출 없음";
    return "월 실수령 " + m.netMan.toLocaleString() + "만 · +2%p " + m.dsr6 + "%";
  }
  function leaseSub(m) {
    if (m.lease <= 0) return "전세 데이터 없음";
    return "전세가율 " + m.j + "% · 갭 " + fmtEok(m.gap);
  }
  var aAreaTxt = "전용 " + a.area + "㎡" + (fmtSupplyPyeong(a.area) ? (" (" + fmtSupplyPyeong(a.area) + ")") : "");
  var bAreaTxt = "전용 " + b.area + "㎡" + (fmtSupplyPyeong(b.area) ? (" (" + fmtSupplyPyeong(b.area) + ")") : "");
  var tableHtml = '<div class="vs-table">' +
    '<div class="vs-row vs-row-head"><div class="vs-lbl">항목</div><div class="vs-val">A</div><div class="vs-val">B</div></div>' +
    vsRow("대표 매매가", fmtEok(a.sale), aAreaTxt, fmtEok(b.sale), bAreaTxt, null, null, null) +
    vsRow("최근 실거래가", a.rtAmt > 0 ? fmtEok(a.rtAmt) : "최근 실거래 없음", a.rtAmt > 0 ? (a.rtDate || "") : "", b.rtAmt > 0 ? fmtEok(b.rtAmt) : "최근 실거래 없음", b.rtAmt > 0 ? (b.rtDate || "") : "", null, null, null) +
    vsRow("예상 대출한도", a.loan > 0 ? fmtEok(a.loan) : "대출 제한", loanSub(a), b.loan > 0 ? fmtEok(b.loan) : "대출 제한", loanSub(b), null, null, null) +
    vsRow("진짜 필요 현금", rcMainText(a), rcSubText(a), rcMainText(b), rcSubText(b), rcCmp(a), rcCmp(b), "lower") +
    vsRow("취득세·복비(추정)", "+" + fmtEok(a.rc.extra), "취득세 " + fmtEok(a.rc.tax.total) + " · 복비 " + fmtEok(a.rc.fee.total), "+" + fmtEok(b.rc.extra), "취득세 " + fmtEok(b.rc.tax.total) + " · 복비 " + fmtEok(b.rc.fee.total), a.rc.extra, b.rc.extra, "lower") +
    vsRow("예상 월 원리금", a.m4 > 0 ? ("월 " + a.m4.toLocaleString() + "만") : "대출 없음", monthSub(a), b.m4 > 0 ? ("월 " + b.m4.toLocaleString() + "만") : "대출 없음", monthSub(b), a.loan > 0 ? a.m4 : null, b.loan > 0 ? b.m4 : null, "lower") +
    vsRow("소득 대비 부담률(DSR)", a.dsr > 0 ? (a.dsr + "%") : "-", dsrSub(a), b.dsr > 0 ? (b.dsr + "%") : "-", dsrSub(b), a.dsr > 0 ? a.dsr : null, b.dsr > 0 ? b.dsr : null, "lower") +
    vsRow("전세가·갭", a.lease > 0 ? fmtEok(a.lease) : "데이터 없음", leaseSub(a), b.lease > 0 ? fmtEok(b.lease) : "데이터 없음", leaseSub(b), a.gap > 0 ? a.gap : null, b.gap > 0 ? b.gap : null, "lower") +
    vsRow("급매 점수", a.score + "점", a.score >= 80 ? "급매" : (a.score >= 60 ? "관심" : "보통"), b.score + "점", b.score >= 80 ? "급매" : (b.score >= 60 ? "관심" : "보통"), a.score, b.score, "higher") +
    '</div>';
  var verdict = "";
  if (rcCmp(a) != null && rcCmp(b) != null) {
    if (a.rc.realCash === b.rc.realCash) verdict = "진짜 필요 현금은 동일";
    else verdict = (a.rc.realCash < b.rc.realCash ? "A" : "B") + "가 진짜 필요 현금 " + fmtEok(Math.abs(a.rc.realCash - b.rc.realCash)) + " 가벼움";
  }
  var headHtml = '<div class="vs-top">' +
    '<div class="vs-card vs-a"><span class="vs-tag">A</span><div class="vs-name">' + escHtml(a.d[4]) + '</div><div class="vs-sub">' + escHtml(a.d[2] + " " + a.d[3]) + '</div><div class="vs-sub">' + fmtHhCount(a.hh) + (fmtBuiltYear(a.d[27]) ? " · " + fmtBuiltYear(a.d[27]) : "") + '</div></div>' +
    '<div class="vs-mid">VS</div>' +
    '<div class="vs-card vs-b"><span class="vs-tag">B</span><div class="vs-name">' + escHtml(b.d[4]) + '</div><div class="vs-sub">' + escHtml(b.d[2] + " " + b.d[3]) + '</div><div class="vs-sub">' + fmtHhCount(b.hh) + (fmtBuiltYear(b.d[27]) ? " · " + fmtBuiltYear(b.d[27]) : "") + '</div></div>' +
    '</div>';
  var sumHtml = '<div class="vs-summary">' +
    '<div>항목 우세: <strong style="color:#38BDF8;">A ' + winA + '개</strong> · <strong style="color:#FBBF24;">B ' + winB + '개</strong></div>' +
    (verdict ? '<div style="margin-top:4px;">' + verdict + '</div>' : '') +
    '<div style="margin-top:4px;font-size:11px;color:#94A3B8;font-weight:600;">현재 조건(' + houseCondLabel(curHouses, curFirstHome) + ' · ' + (curMode === "LIVE" ? "실거주" : "갭투자") + (curIncome > 0 ? " · 연소득 " + fmtEok(curIncome) : "") + ') 기준 추정치이며 실제 세액·대출·요율과 다를 수 있습니다.</div>' +
    '</div>';
  var btnHtml = '<div class="vs-detail-row">' +
    '<button type="button" class="sheet-save-btn" style="margin-top:0;background:#1E293B;color:#38BDF8;border:1px solid rgba(56,189,248,0.5);font-size:13.5px;height:44px;" onclick="openCompareDetail(0)">A 상세 보기</button>' +
    '<button type="button" class="sheet-save-btn" style="margin-top:0;background:#1E293B;color:#FBBF24;border:1px solid rgba(251,191,36,0.5);font-size:13.5px;height:44px;" onclick="openCompareDetail(1)">B 상세 보기</button>' +
    '</div>';
  body.innerHTML = headHtml + tableHtml + sumHtml + btnHtml;
}

document.getElementById("cardList").addEventListener("click", function(e) {
  var cmpBtn = e.target.closest(".cmp-btn");
  if (cmpBtn) {
    e.stopPropagation();
    var ccid = cmpBtn.getAttribute("data-cmp-cid");
    if (ccid) toggleCompare(ccid, -1);
    return;
  }
  var card = e.target.closest(".apt-card");
  if (card) {
    var cid = card.getAttribute("data-cid");
    if (cid) openSheet(cid);
  }
});

var __bannerEl = document.getElementById("newOpenBanner");
if (__bannerEl && __bannerEl.addEventListener) {
  __bannerEl.addEventListener("click", function(e) {
    var target = (e.target && e.target.closest) ? e.target.closest("[data-open-cid]") : null;
    if (!target) return;
    var cid = target.getAttribute("data-open-cid");
    if (cid && ROW_MAP.get(cid)) openSheet(cid);
  });
}
var __thrEl = document.getElementById("thresholdCard");
if (__thrEl && __thrEl.addEventListener) {
  __thrEl.addEventListener("click", function(e) {
    var target = (e.target && e.target.closest) ? e.target.closest("[data-thr-cid]") : null;
    if (!target) return;
    var cid = target.getAttribute("data-thr-cid");
    if (cid && ROW_MAP.get(cid)) openSheet(cid);
  });
}


// ── 2주 검증 이벤트 기록 (익명 집계 전용) ──
// 현금·연소득 정확한 금액은 보내지 않는다. 구간(bucket)만 전송한다.
// 자기 방문 제외: 주소 뒤에 ?radar_self=1 을 붙여 한 번 열면 이 브라우저는 집계에서 빠진다. 해제는 ?radar_self=0
(function () {
  try {
    var LS = window.localStorage;
    var params = new URLSearchParams(location.search);
    if (params.get("radar_self") === "1") LS.setItem("jikno_radar_self", "1");
    if (params.get("radar_self") === "0") LS.removeItem("jikno_radar_self");
    if (LS.getItem("jikno_radar_self") === "1") return;

    var anon = LS.getItem("jikno_radar_anon");
    if (!anon) {
      anon = (window.crypto && crypto.randomUUID)
        ? crypto.randomUUID()
        : (Date.now() + "-" + Math.random().toString(16).slice(2));
      LS.setItem("jikno_radar_anon", anon);
    }
    var src = (params.get("utm_source") || "direct").toLowerCase();
    if (!/^[a-z0-9_-]{1,24}$/.test(src)) src = "direct";
    var camp = (params.get("utm_campaign") || "").toLowerCase();
    if (!/^[a-z0-9_-]{1,32}$/.test(camp)) camp = "";
    var device = /Mobi|Android|iPhone|iPad/i.test(navigator.userAgent) ? "mobile" : "desktop";
    var sentOnce = {};

    function track(ev, props, once) {
      if (once && sentOnce[ev]) return;
      sentOnce[ev] = 1;
      var body = JSON.stringify({ event: ev, source: src, anon: anon, device: device, props: props || {} });
      try {
        if (navigator.sendBeacon && navigator.sendBeacon("/api/event", new Blob([body], { type: "application/json" }))) return;
      } catch (e) {}
      try {
        fetch("/api/event", { method: "POST", headers: { "content-type": "application/json" }, body: body, keepalive: true }).catch(function () {});
      } catch (e) {}
    }
    window.radarTrack = track;

    function todayStr() {
      var d = new Date();
      return d.getFullYear() + "-" + ("0" + (d.getMonth() + 1)).slice(-2) + "-" + ("0" + d.getDate()).slice(-2);
    }
    function cashBucket(v) {
      v = Number(v) || 0; // 만원 단위
      return v < 10000 ? "lt1eok" : v < 30000 ? "1to3eok" : v < 50000 ? "3to5eok" : "gte5eok";
    }
    function incomeBucket(v) {
      v = Number(v) || 0; // 만원 단위
      return v < 5000 ? "lt5000" : v < 10000 ? "5000to10000" : v < 15000 ? "10000to15000" : "gte15000";
    }
    function resultCount() {
      var el = document.getElementById("filterApplyBtn");
      var txt = el ? (el.innerText || el.textContent || "") : "";
      var m = txt.match(/\(([0-9,]+)개\)/);
      return m ? parseInt(m[1].replace(/,/g, ""), 10) : -1;
    }
    function resultBucket(n) {
      return n < 0 ? "unknown" : n === 0 ? "0" : n <= 10 ? "1to10" : "11plus";
    }

    var today = todayStr();
    var lastVisit = LS.getItem("jikno_radar_last_visit");
    var savedCond = getSavedCondition();
    var isReturnDay = !!(savedCond && lastVisit && lastVisit !== today);

    track("visit", camp ? { campaign: camp } : {}, true);

    if (isReturnDay) {
      var baseDate = LS.getItem("jikno_radar_first_complete") || fmtSavedDate(savedCond.savedAt);
      var diffDays = baseDate ? Math.round((new Date(today) - new Date(baseDate)) / 86400000) : NaN;
      var daysBucket = (!isFinite(diffDays) || diffDays < 0) ? "unknown" : diffDays <= 1 ? "d1" : diffDays <= 6 ? "d2to6" : diffDays <= 13 ? "d7to13" : "d14plus";
      track("return_visit", { days_bucket: daysBucket }, true);
    }
    LS.setItem("jikno_radar_last_visit", today);

    var panel = document.getElementById("filterPanel");
    if (panel) {
      var onInputStart = function (e) {
        var id = e.target && e.target.id;
        if (id === "filterApplyBtn" || id === "filterShareBtn" || id === "saveCondBtn") return;
        track("input_start", {}, true);
      };
      panel.addEventListener("click", onInputStart);
      panel.addEventListener("change", onInputStart);
      panel.addEventListener("input", onInputStart);
    }

    var origCollapse = collapseFilterPanel;
    collapseFilterPanel = function () {
      var r = origCollapse.apply(this, arguments);
      if (!LS.getItem("jikno_radar_first_complete")) LS.setItem("jikno_radar_first_complete", today);
      track("input_complete", {
        cash_bucket: cashBucket(typeof curCash !== "undefined" ? curCash : 0),
        income_bucket: incomeBucket(typeof curIncome !== "undefined" ? curIncome : 0),
        houses: String(typeof curHouses !== "undefined" ? curHouses : "")
      });
      var n = resultCount();
      track("result_view", { result_bucket: resultBucket(n) });
      if (n === 0) track("empty_result", {});
      return r;
    };

    var origSaveCondition = saveMyCondition;
    saveMyCondition = function () {
      var r = origSaveCondition.apply(this, arguments);
      try {
        if (r !== false && LS.getItem("jikno_saved_condition")) track("save_condition", {});
      } catch (e) {}
      return r;
    };

    var origDownloadCard = downloadCardImage;
    downloadCardImage = function () {
      track("save_card", {});
      return origDownloadCard.apply(this, arguments);
    };

    var origShare = shareOrCopyLink;
    shareOrCopyLink = function () {
      track("share_link", {});
      return origShare.apply(this, arguments);
    };

    var origBanner = renderNewOpenBanner;
    renderNewOpenBanner = function () {
      var r = origBanner.apply(this, arguments);
      if (isReturnDay) {
        var el = document.getElementById("newOpenBanner");
        if (el && el.style.display !== "none" && el.innerHTML) track("new_homes_view", {}, true);
      }
      return r;
    };

    var cardList = document.getElementById("cardList");
    if (cardList) {
      cardList.addEventListener("click", function (e) {
        if (e.target.closest(".cmp-btn")) return;
        if (e.target.closest(".apt-card")) track("card_click", {});
      });
    }
  } catch (e) { /* 기록 실패가 앱 동작을 막지 않는다 */ }
})();

/* __V2A_HOME_JS__ */
var initQ = new URLSearchParams(location.search).get("q");
var initParams = new URLSearchParams(location.search);
var hasFilterQuery = ["mode", "reg", "cash", "goal", "inc", "net", "houses", "first", "hh300"].some(function(k) { return initParams.has(k); });
var hasBudgetQuery = initParams.has("cash") || initParams.has("inc");
var initUtmSource = String(initParams.get("utm_source") || "").toLowerCase();
var initUtmCampaign = String(initParams.get("utm_campaign") || "").toLowerCase();
var isShareLanding = initUtmSource === "share" || initUtmCampaign === "max_card" || initUtmCampaign === "compare_link";
var isTaxLanding = initUtmSource === "tax" || initUtmCampaign === "salary_to_tier";
// cash·inc 없는 share·tax 유입(compare_link·max_card·단순 share·tax): 대표 프리셋 + "내 조건 10초 비교하기" 안내를 먼저 보여 준다
needsOwnConditionLanding = (isShareLanding || isTaxLanding) && !hasBudgetQuery;
// 무입력 랜딩은 사용자가 조건을 건드리기 전까지 주소창·저장 조건을 기본값으로 덮어쓰지 않는다 (새로고침해도 안내·프리셋 유지)
pristineLanding = needsOwnConditionLanding;
// 조건 쿼리(cash·inc·mode·reg…) 유입: localStorage 저장 조건보다 URL 쿼리를 우선해 패널을 접고 결과·등급 성적표를 바로 펼친다
var autoResultLanding = hasFilterQuery || needsOwnConditionLanding;
landingFocusPending = autoResultLanding;
restoreFilterState();
compareList = loadCompareList();
rebuildMap();
updateSggOptions();
updateFavBadge();
updateCompareBar();
if (initQ) {
  document.getElementById("qInput").value = initQ;
  setView("SEARCH");
} else {
  if (needsOwnConditionLanding) showLandingGuide();
  // 쿼리 조건 랜딩은 펼쳐진 조건 패널이 접히는 애니메이션 없이 바로 접힌 상태로 시작한다
  var __fw = document.getElementById("filterPanelWrap");
  if (autoResultLanding && __fw && __fw.style) __fw.style.transition = "none";
  curFilterCollapsed = autoResultLanding;
  updateFilterSummary();
  if (autoResultLanding && __fw && __fw.style) setTimeout(function() { __fw.style.transition = ""; }, 60);
  // V2A 홈은 첫 renderAll()보다 먼저 켠다 — 기본 조건으로 주소창·저장 조건을 덮어쓰지 않도록(saveFilterState 가드)
  try { v2aHomeBoot(); } catch (e) {}
  renderAll();
}
'''

# ── 2027 정미년(丁未) 새해 스킨 램 헤드 라인아트: 뽐 나선 2개 + 얼굴 윤곽 path d ──
# 히어로 배지(정적 HTML) · 성적표 카드 워터마크(DOM) · 공유 Canvas가 같은 경로를 쓴다.
# ── V2A 홈 JS: app.js 부트 블록 바로 앞에 삽입한다(부트 블록은 테스트에서 따로 잘라 쓰므로 마커는 부트 밖) ──
V2A_JS = r'''
/* ── V2A 홈(첫 화면 A안): 처음 방문 판정 티저 · 저장 후 재방문 대시보드 ──
   37행 3인 합의: ① 담백한 '내 월급 기준 컷' 톤 ② 성적표 카드 닥은 입력·저장 전 맨 뒤 비활성 → 저장 후 골드 활성
   ③ 단지 수는 ROWS.length 실데이터 바인딩(하드코딩 금지). 조건 쿼리·share/tax 무입력 랜딩·검색(q) 유입은 기존 흐름 유지.
   42행: 도크 4개는 body[data-v2a-view] 전용 화면(home | buy | survive | input | card)으로만 열고,
   모든 서브 화면에 ← 홈(#v2aSubBar) 고정 · history.pushState/popstate 로 폰 물리 뒤로가기도 홈 복귀.
   43행: 단지 검색(search) · 관심 단지(watch) · 건의하기(feedback) 전용 화면과 홈 돋보기 · 하단 관심/임장/건의 · 1회성 업데이트 칩.
   45행: 오늘의 변동(changes) — 홈 작은 칩 + 전용 화면. 저장 스냅샷(jikno_saved_condition.items·snap)과 오늘 데이터를 비교해 어제와 달라진 단지만 보여 준다(거짓 숫자 금지).
   앵커링 대비: '은행 최대 한도' vs '월급이 편한 안전 컷' — 첫 방문 예시 카드(빌드 시 계산) · 재방문 홈(#v2aAnchor) · 버틸 수 있는 집 요약에 같은 SSOT 공식으로 채운다. */
var V2A_ON = false;
var V2A_MGMT_MAN = 60; // 관리비 월 가정(만 원) — build_site.py V2A_MGMT_MAN과 같은 값
var __v2aCache = { rowsRef: null, key: "", data: null };
var V2A_VIEW = "home"; // home | buy | survive | input | card | search | watch | feedback — body[data-v2a-view] 단일 뷰 상태 머신
var V2A_VIEW_TITLES = { buy: "살 수 있는 집", survive: "버틸 수 있는 집", input: "내 정보 입력", card: "성적표 카드", search: "단지 검색", watch: "관심 단지", feedback: "건의하기", changes: "오늘의 변동", news: "부동산 뉴스", signal: "전국 시·도 신호등 지도", rank: "내집 순위" };
var V2A_SEARCH_LIMIT = 20;
var __v2aSearchCache = { rowsRef: null, q: null, data: null };
var V2A_FB_CAT = "feature";
var V2A_FB_SENDING = false;
var V2A_BUY_REGION = "ALL";
var V2A_BUY_DETAIL = false;
var V2A_BUY_LIMIT = 20;
var V2A_SURVIVE_BAND = "ALL";
var V2A_SURV_LIMIT = 20;
var __v2aViewCache = { rowsRef: null, key: "", data: null };
var V2A_REGION_ORDER = ["SEOUL", "GYEONGGI", "INCHEON", "BUSAN", "ETC"];
var V2A_REGION_LABEL = { SEOUL: "서울", GYEONGGI: "경기", INCHEON: "인천", BUSAN: "부산", ETC: "기타" };
var V2A_BAND_ORDER = ["safe", "warn", "risk"];
var V2A_BAND_LABEL = { safe: "안정", warn: "주의", risk: "위험" };
var V2A_ICO_CHEV = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M9.5 5.5 16 12l-6.5 6.5"/></svg>';

function v2aHomeActive() { return V2A_ON === true; }
// 2026-12-31 14:40 건의: 평형대·전용면적 구간 필터 — 본문(app.js 앞쪽)의 curAreaB·passAreaBandFilter·areaBandSummaryText 를 안전하게 읽는다
function v2aAreaB() { return (typeof curAreaB !== "undefined" && curAreaB && curAreaB.length) ? curAreaB : []; }
function v2aPassArea(d) { return (typeof passAreaBandFilter === "function") ? passAreaBandFilter(d) : true; }
function v2aAreaBandMeta() { return (typeof areaBandSummaryText === "function") ? areaBandSummaryText() : ""; }
function v2aDataReady() {
  return (typeof isFullLoaded !== "undefined" && isFullLoaded) || (typeof isLiteLoaded !== "undefined" && isLiteLoaded);
}
function v2aShouldShow() {
  if (typeof hasFilterQuery !== "undefined" && hasFilterQuery) return false;
  if (typeof needsOwnConditionLanding !== "undefined" && needsOwnConditionLanding) return false;
  if (typeof initQ !== "undefined" && initQ) return false;
  return true;
}
function v2aVerdictFor(pct) {
  pct = Number(pct) || 0;
  if (pct <= 25) return { key: "safe", txt: "안정" };
  if (pct <= 42) return { key: "warn", txt: "주의" };
  return { key: "risk", txt: "위험" };
}
function v2aVerdictSvg(key) {
  if (key === "safe") return '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4.5 12.5 9.6 17.5 19.5 6.8"/></svg>';
  return '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 4.2 3.2 19.4h17.6L12 4.2Z"/><path d="M12 10v4.2"/><circle cx="12" cy="16.9" r=".6" fill="currentColor"/></svg>';
}
function v2aNetRatePct(a) {
  a = Number(a) || 0;
  return a <= 4000 ? 88 : (a <= 6000 ? 84 : (a <= 8000 ? 81 : (a <= 10000 ? 78 : (a <= 15000 ? 73 : 68))));
}
function v2aUpdLabel() {
  var ds = (typeof window !== "undefined" && window.DATA_DATE) ? String(window.DATA_DATE) : "";
  var m = ds.match(/^(\d{4})\.(\d{1,2})\.(\d{1,2})$/);
  var base = "내 조건 기준";
  try { if (typeof v2aAuthNickPrefix === "function") base = v2aAuthNickPrefix(); } catch (e) {}
  return m ? (base + " · " + parseInt(m[2], 10) + "/" + parseInt(m[3], 10) + " 08:30 갱신") : (base + " · 실데이터 갱신");
}
function v2aEsc(s) {
  if (typeof escHtml === "function") return escHtml(s);
  return String(s == null ? "" : s).replace(/[&<>"']/g, function(c) { return ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]; });
}
/* ── 앵커링 대비: 은행 최대 한도 vs 월급이 편한 안전 컷 (실데이터·SSOT 공식 그대로) ──
   - 은행 최대 한도: 대출(LTV·DSR)·취득세·중개보수를 넣고 보유 현금으로 살 수 있는 최대 매매가
   - 월급이 편한 안전 컷: 월 원리금(4.0%·30년)이 세후 월급의 25%(안정 경계) 이하인 최대 매매가
   가정: 실거주 · 비규제(무주택/1주택 LTV 70% · 다주택 60%) · DSR 40% · 전용 84㎡ · 취득세·중개보수 포함 */
var V2A_ANCHOR_MAX = 600000;
var V2A_ANCHOR_AREA = 84;
var V2A_ANCHOR_GROUP = "SEOUL";
var V2A_ANCHOR_TITLE = "실거주 · 비규제(무주택/1주택 LTV 70% · 다주택 60%) · DSR 40% · 4.0%·30년 · 취득세·중개보수 포함 · 전용 84㎡ 기준";
var __v2aAnchorCache = { key: "", data: null };
function v2aShortEok(man) {
  man = Math.max(0, Math.round(Number(man) || 0));
  if (man >= 10000) {
    var v = Math.round(man / 1000) / 10;
    return (Math.round(v) === v ? String(Math.round(v)) : v.toFixed(1)) + "억";
  }
  return man.toLocaleString() + "만";
}
function v2aAnchorFor(cond, netMan) {
  cond = sanitizeCond(cond);
  if (cond.mode !== "LIVE") return null;
  var net = Number(netMan) > 0 ? Number(netMan) : estimateNetMonthlyMan(cond.inc);
  var key = [cond.cash, cond.inc, cond.houses, cond.first ? 1 : 0, net].join("|");
  if (__v2aAnchorCache.key === key) return __v2aAnchorCache.data;
  var houses = cond.houses || 1;
  var first = cond.first ? 1 : 0;
  function evalPrice(price) {
    var loan = calcDynamicLoan(price, false, houses, cond.inc, first, V2A_ANCHOR_GROUP);
    var tax = calcAcqTaxDetail(price, V2A_ANCHOR_AREA, houses, false).total;
    var fee = calcBrokerageFeeDetail(price).total;
    return { loan: loan, needCash: price - loan + tax + fee };
  }
  function maxBy(test, hi) {
    var lo = 0, top = hi;
    while (lo < top) {
      var mid = Math.floor((lo + top + 1) / 2);
      if (test(mid)) lo = mid; else top = mid - 1;
    }
    return lo;
  }
  var bank = maxBy(function(p) { return evalPrice(p).needCash <= cond.cash; }, V2A_ANCHOR_MAX);
  if (!(bank > 0)) { __v2aAnchorCache = { key: key, data: null }; return null; }
  var out = { ok: true, cash: cond.cash, inc: cond.inc, netMan: net, bankMax: bank, bankLoan: evalPrice(bank).loan,
              safeMax: 0, safeLoan: 0, safePmt: 0, safePct: 0, ratioPct: 0, hasSafe: false };
  if (net > 0) {
    var safe = maxBy(function(p) {
      var pmt = Math.round(calcPMTMan(evalPrice(p).loan, 4.0, 30));
      var pct = Math.round(pmt / net * 100);
      return pct <= 25;
    }, bank);
    if (safe > 0) {
      var safeLoan = evalPrice(safe).loan;
      var safePmt = Math.round(calcPMTMan(safeLoan, 4.0, 30));
      out.safeMax = safe;
      out.safeLoan = safeLoan;
      out.safePmt = safePmt;
      out.safePct = Math.round(safePmt / net * 100);
      out.ratioPct = Math.round(safe / bank * 100);
      out.hasSafe = true;
    }
  }
  __v2aAnchorCache = { key: key, data: out };
  return out;
}
function v2aAnchorInner(a) {
  if (!a || !a.ok || !(a.bankMax > 0)) return "";
  var bankS = v2aShortEok(a.bankMax);
  var out = [];
  out.push('<div class="v2a-arow"><span class="v2a-ak">은행 최대 한도</span><b class="v2a-av v2a-av-bank">' + v2aEsc(bankS) + '</b></div>');
  var cap;
  if (a.hasSafe) {
    var safeS = v2aShortEok(a.safeMax);
    var ratio = Math.max(0, Math.min(100, Math.round(Number(a.ratioPct) || 0)));
    out.push('<div class="v2a-arow v2a-arow-safe"><span class="v2a-ak">월급이 편한 안전 컷</span><b class="v2a-av v2a-av-safe">' + v2aEsc(safeS) + '</b></div>');
    out.push('<div class="v2a-abar" aria-hidden="true"><i style="width:' + ratio + '%"></i></div>');
    cap = ratio >= 100 ? "최대 한도까지 월급 부담률 25% 이내예요"
                       : "더 비싼 집도 대출은 나옵니다 — 월급 25% 안에서 버티는 컷";
  } else {
    cap = "연봉을 넣으면 월급이 편한 안전 컷까지 계산해요";
  }
  out.push('<div class="v2a-acap">' + cap + '</div>');
  return out.join("");
}
function v2aAnchorAria(a) {
  if (!a || !a.ok || !(a.bankMax > 0)) return "은행 최대 한도 대비 월급이 편한 안전 컷";
  var s = "은행 최대 한도 " + v2aShortEok(a.bankMax);
  if (a.hasSafe) s += " 대비 월급이 편한 안전 컷 " + v2aShortEok(a.safeMax);
  return s;
}
// 저장 조건(jikno_saved_condition)으로 지금 버틸 수 있는 최고가 단지·가능 단지 수·급매 수·월 부담 판정을 다시 계산한다.
// 원리금·실부담은 calcRealCashInfo / calcStressInfo(calcPMTMan 4.0%·30년) 단일 공식만 쓴다.
function v2aReturningData(saved) {
  var cond = sanitizeCond(saved.cond);
  var key = condKey(cond) + "|" + ROWS.length;
  if (__v2aCache.rowsRef === ROWS && __v2aCache.key === key && __v2aCache.data) return __v2aCache.data;
  var netMan = cond.net > 0 ? cond.net : estimateNetMonthlyMan(cond.inc);
  var out = { cond: cond, netMan: netMan, cnt: 0, bargain: 0, topRow: null, topSale: 0, topReq: 0, pmt: 0, hasLoan: false, pct: 0, remain: 0, verdict: v2aVerdictFor(0), note: "", newOnes: 0 };
  withCond(cond, function() {
    for (var i = 0; i < ROWS.length; i++) {
      var d = ROWS[i];
      if (!passCoreFilters(d, cond)) continue;
      var req = calcRealBurden(d, cond.mode);
      if (!(req > 0) || req > cond.cash) continue;
      out.cnt++;
      if (Number(d[13]) >= 70 || d[17] === "DROP" || d[17] === "KB_LOW") out.bargain++;
      var sale = Number(d[6]) || 0;
      if (sale > out.topSale) { out.topSale = sale; out.topRow = d; out.topReq = req; }
    }
    if (out.topRow && cond.mode === "LIVE") {
      var psi = calcStressInfo(out.topRow);
      if (psi) { out.hasLoan = !!psi.hasLoan; out.pmt = (psi.hasLoan && psi.m4 > 0) ? psi.m4 : 0; }
    }
  });
  out.remain = netMan > 0 ? (netMan - out.pmt - V2A_MGMT_MAN) : 0;
  out.pct = netMan > 0 ? Math.round((out.pmt / netMan) * 100) : 0;
  out.verdict = cond.mode === "GAP" ? { key: "warn", txt: "갭투자" } : v2aVerdictFor(out.pct);
  if (netMan <= 0) out.note = "연소득 미입력 · 연봉을 넣으면 월 부담 판정이 나와요";
  else if (cond.mode === "GAP") out.note = "전세 낀 갭투자는 월 원리금 0(관리비만 반영) · 관리비 " + V2A_MGMT_MAN + "만 가정";
  else if (cond.net > 0) out.note = "입력한 월 실수령 " + netMan.toLocaleString() + "만 적용 · 관리비 " + V2A_MGMT_MAN + "만 가정";
  else out.note = shortIncomeText(cond.inc) + " × " + v2aNetRatePct(cond.inc) + "% ÷ 12 = 세후 월 " + netMan.toLocaleString() + "만 추정 · 관리비 " + V2A_MGMT_MAN + "만 가정";
  try { var cmp = compareSavedCondition(); if (cmp && cmp.newOnes) out.newOnes = cmp.newOnes.length; } catch (e) {}
  __v2aCache = { rowsRef: ROWS, key: key, data: out };
  return out;
}
function v2aRender() {
  if (!V2A_ON) return;
  v2aRenderHome();
  if (V2A_VIEW !== "home") v2aRenderView(V2A_VIEW);
}
function v2aRenderHome() {
  var sv = null;
  try { sv = getSavedCondition(); } catch (e) { sv = null; }
  var isRet = !!sv;
  try { if (document.body && document.body.classList) document.body.classList.toggle("v2a-returning", isRet); } catch (e) {}
  var rc = document.getElementById("v2aDockRc");
  if (rc) rc.setAttribute("aria-disabled", isRet ? "false" : "true");
  if (!v2aDataReady()) return;
  var nTotal = (typeof ROWS !== "undefined" && ROWS) ? ROWS.length : 0;
  var nodes = document.querySelectorAll ? document.querySelectorAll("[data-v2a-rows]") : [];
  for (var k = 0; k < nodes.length; k++) nodes[k].textContent = nTotal.toLocaleString() + "개 단지";
  // 45행: 오늘의 변동 칩 — 재방문은 저장 스냅샷과 오늘 데이터의 실제 변동만, 첫 방문은 정적 문구(거짓 숫자 금지)
  if (isRet) {
    var chgTxt = document.getElementById("v2aChgRetTxt");
    if (chgTxt) {
      var chg = null;
      try { chg = v2aChangesData(); } catch (eChg) { chg = null; }
      chgTxt.textContent = v2aChgChipLabel(chg);
    }
  }
  if (!isRet) return;
  var d = v2aReturningData(sv);
  function setTxt(id, txt) { var el = document.getElementById(id); if (el) el.textContent = txt; }
  setTxt("v2aUpdTxt", v2aUpdLabel());
  setTxt("v2aCondLine", "현금 " + shortCashText(d.cond.cash) + (d.netMan > 0 ? (" · 월 " + d.netMan.toLocaleString() + "만") : " · 소득 미입력"));
  setTxt("v2aNote", d.note);
  // 앵커링 대비(재방문): 저장한 내 조건의 은행 최대 한도 vs 월급이 편한 안전 컷 — 실제 계산값만
  var ancEl = document.getElementById("v2aAnchor");
  if (ancEl) {
    var anc = null;
    try { anc = v2aAnchorFor(d.cond, d.netMan); } catch (eAnc) { anc = null; }
    if (anc) {
      ancEl.innerHTML = v2aAnchorInner(anc);
      ancEl.setAttribute("aria-label", v2aAnchorAria(anc));
      ancEl.setAttribute("title", V2A_ANCHOR_TITLE);
      ancEl.hidden = false;
    } else { ancEl.innerHTML = ""; ancEl.hidden = true; }
  }
  var proofEl = document.getElementById("v2aProof"), verdictEl = document.getElementById("v2aVerdict");
  var gaugePctEl = document.getElementById("v2aGaugePct"), gaugeFillEl = document.getElementById("v2aGaugeFill");
  var numEl = document.getElementById("v2aRemainNum"), ledgerEl = document.getElementById("v2aLedger");
  var newWrap = document.getElementById("v2aNewWrap");
  if (d.cnt <= 0 || !d.topRow) {
    setTxt("v2aTopSale", "조건에 맞는 단지 없음");
    if (verdictEl) { verdictEl.className = "v2a-verdict v2a-v-warn"; verdictEl.textContent = "—"; }
    if (proofEl) proofEl.className = "v2a-proof";
    if (numEl) { numEl.textContent = "0"; numEl.className = "v2a-num"; }
    if (gaugePctEl) gaugePctEl.textContent = "0%";
    if (gaugeFillEl) gaugeFillEl.style.width = "0%";
    if (ledgerEl) ledgerEl.innerHTML = '<span>조건을 넓히면 다시 계산돼요</span>';
    setTxt("v2aElig", "0곳"); setTxt("v2aBargain", "급매 0곳");
    if (newWrap) newWrap.hidden = true;
    return;
  }
  setTxt("v2aTopSale", "최고 " + fmtEok(d.topSale));
  if (verdictEl) { verdictEl.className = "v2a-verdict v2a-v-" + d.verdict.key; verdictEl.innerHTML = v2aVerdictSvg(d.verdict.key) + d.verdict.txt; }
  if (proofEl) proofEl.className = "v2a-proof v2a-is-" + d.verdict.key;
  var remTxt = (d.remain < 0 ? "−" : "") + Math.abs(d.remain).toLocaleString();
  if (numEl) { numEl.textContent = remTxt; numEl.className = "v2a-num" + (remTxt.length >= 4 ? " is-sm" : ""); }
  var pctClamped = Math.max(0, Math.min(100, d.pct));
  if (gaugePctEl) gaugePctEl.textContent = d.pct + "%";
  if (gaugeFillEl) gaugeFillEl.style.width = pctClamped + "%";
  if (ledgerEl) {
    ledgerEl.innerHTML = '<span>월급 <b>' + d.netMan.toLocaleString() + '</b></span><span class="op">−</span><span>원리금 <b>' + d.pmt.toLocaleString() + '</b></span><span class="op">−</span><span>관리비 <b>' + V2A_MGMT_MAN + '</b></span><span class="op">=</span><span class="res">' + (d.remain < 0 ? "−" : "") + Math.abs(d.remain).toLocaleString() + '만</span>';
  }
  setTxt("v2aElig", d.cnt.toLocaleString() + "곳");
  setTxt("v2aBargain", "급매 " + d.bargain.toLocaleString() + "곳");
  if (newWrap) {
    if (d.newOnes > 0) { newWrap.hidden = false; newWrap.innerHTML = '<span class="v2a-dotsep" aria-hidden="true"></span>새로 열린 집 <b>' + d.newOnes.toLocaleString() + '곳</b>'; }
    else { newWrap.hidden = true; newWrap.innerHTML = ""; }
  }
}

/* ── 42행 전용 화면: 조건·데이터·3단 판정 계산 ── */
function v2aHasSaved() {
  try { return !!getSavedCondition(); } catch (e) { return false; }
}
// 화면에 쓸 조건: 저장 조건이 있으면 저장 조건, 없으면 지금 화면의 조건(처음 방문이면 예시 기본 조건)
function v2aViewCond() {
  var sv = null; try { sv = getSavedCondition(); } catch (e) { sv = null; }
  return sanitizeCond(sv ? sv.cond : currentCond());
}
function v2aCondLabel(cond, netMan) {
  var extra = "";
  if (cond && cond.sggs && cond.sggs.length && typeof filterSggLabel === "function") extra = " · " + filterSggLabel(cond.sggs);
  return "현금 " + shortCashText(cond.cash) + (netMan > 0 ? (" · 월 " + netMan.toLocaleString() + "만") : " · 소득 미입력") + extra;
}
function v2aRegionKey(d) {
  var g = d && d[1];
  if (g === "SEOUL") return "SEOUL";
  if (g === "BUSAN") return "BUSAN";
  if (g === "METRO") {
    var sgg = String(d[2] || "");
    if (typeof regionHasPrefix === "function" && typeof REGION_INCHEON_PREFIXES !== "undefined" && typeof REGION_GYEONGGI_PREFIXES !== "undefined") {
      if (regionHasPrefix(sgg, REGION_INCHEON_PREFIXES) && !regionHasPrefix(sgg, REGION_GYEONGGI_PREFIXES)) return "INCHEON";
    }
    return "GYEONGGI";
  }
  return "ETC";
}
// 살 수 있는 집 = 실부담금(대출·취득세·중개비 반영)이 보유 현금 이하인 단지. 매매가 높은순 → 급매점수순 → 세대수순.
function v2aEligible(cond) {
  var list = [];
  withCond(cond, function() {
    for (var i = 0; i < ROWS.length; i++) {
      var d = ROWS[i];
      if (!d) continue;
      if (!passCoreFilters(d, cond)) continue;
      var req = calcRealBurden(d, cond.mode);
      if (!(req > 0) || req > cond.cash) continue;
      var sale = Number(d[6]) || 0;
      list.push({ d: d, cid: d[0], req: req, sale: sale, pct: 0, pmt: 0, vkey: "", vtxt: "", bargain: (Number(d[13]) >= 70 || d[17] === "DROP" || d[17] === "KB_LOW") });
    }
  });
  list.sort(function(a, b) {
    if (b.sale !== a.sale) return b.sale - a.sale;
    var sa = Number(a.d[13]) || 0, sb = Number(b.d[13]) || 0;
    if (sb !== sa) return sb - sa;
    return (Number(b.d[5]) || 0) - (Number(a.d[5]) || 0);
  });
  return list;
}
function v2aBuyData(cond) {
  cond = sanitizeCond(cond);
  var key = "buy|" + condKey(cond) + "|" + ROWS.length;
  if (__v2aViewCache.rowsRef === ROWS && __v2aViewCache.key === key) return __v2aViewCache.data;
  var items = v2aEligible(cond);
  var regs = {}, i, k;
  for (i = 0; i < V2A_REGION_ORDER.length; i++) {
    k = V2A_REGION_ORDER[i];
    regs[k] = { key: k, label: V2A_REGION_LABEL[k], count: 0, items: [] };
  }
  var topSale = 0, bargain = 0;
  for (i = 0; i < items.length; i++) {
    k = v2aRegionKey(items[i].d);
    if (!regs[k]) k = "ETC";
    regs[k].count++; regs[k].items.push(items[i]);
    if (items[i].sale > topSale) topSale = items[i].sale;
    if (items[i].bargain) bargain++;
  }
  var regions = [];
  for (i = 0; i < V2A_REGION_ORDER.length; i++) if (regs[V2A_REGION_ORDER[i]].count > 0) regions.push(regs[V2A_REGION_ORDER[i]]);
  var data = { cond: cond, total: items.length, topSale: topSale, bargain: bargain, items: items, regions: regions, allRegions: regs };
  __v2aViewCache = { rowsRef: ROWS, key: key, data: data };
  return data;
}
// 버틸 수 있는 집 = 살 수 있는 집 각각의 월 원리금을 세후 월급과 비교해 안정(≤25%)·주의(≤42%)·위험(>42%) 3단으로 나눈다.
function v2aSurviveData(cond) {
  cond = sanitizeCond(cond);
  var key = "survive|" + condKey(cond) + "|" + ROWS.length;
  if (__v2aViewCache.rowsRef === ROWS && __v2aViewCache.key === key) return __v2aViewCache.data;
  var items = v2aEligible(cond);
  var netMan = cond.net > 0 ? cond.net : estimateNetMonthlyMan(cond.inc);
  var counts = { safe: 0, warn: 0, risk: 0, all: items.length };
  var i;
  withCond(cond, function() {
    for (i = 0; i < items.length; i++) {
      var it = items[i];
      var pmt = 0;
      if (cond.mode === "LIVE") {
        var psi = null;
        try { psi = calcStressInfo(it.d); } catch (e) { psi = null; }
        if (psi && psi.hasLoan && psi.m4 > 0) pmt = psi.m4;
      }
      it.pmt = pmt;
      if (netMan > 0) {
        it.pct = Math.round((pmt / netMan) * 100);
        var v = v2aVerdictFor(it.pct);
        it.vkey = v.key; it.vtxt = v.txt;
        counts[v.key]++;
      } else { it.pct = 0; it.vkey = "na"; it.vtxt = ""; }
    }
  });
  var rank = { safe: 0, warn: 1, risk: 2, na: 0 };
  items.sort(function(a, b) {
    var ra = rank[a.vkey] || 0, rb = rank[b.vkey] || 0;
    if (ra !== rb) return ra - rb;
    if (b.sale !== a.sale) return b.sale - a.sale;
    return (Number(b.d[13]) || 0) - (Number(a.d[13]) || 0);
  });
  var data = { cond: cond, netMan: netMan, items: items, counts: counts };
  __v2aViewCache = { rowsRef: ROWS, key: key, data: data };
  return data;
}
function v2aRowFoot(d) {
  var jr = Number(d[8]) > 0 ? (Number(d[8]) + "%") : "—";
  var arTxt = (typeof areaRangeText === "function") ? areaRangeText(d) : ((d[25] != null && d[25] !== "") ? ("전용 " + d[25] + "㎡") : "");
  var area = arTxt ? (" · " + v2aEsc(arTxt)) : "";
  var ym = d[27] ? (" · " + v2aEsc(String(d[27]))) : "";
  return "전세가율 " + jr + area + ym;
}
function v2aRowHtml(it, mode) {
  var d = it.d;
  var cid = v2aEsc(String(it.cid));
  var loc = v2aEsc(String(d[2] || "") + " " + String(d[3] || "")) + " · " + fmtHhCount(d[5]);
  var tag = "";
  if (mode === "survive") {
    if (it.vkey === "safe" || it.vkey === "warn" || it.vkey === "risk") tag = '<span class="v2a-vchip v2a-vc-' + it.vkey + '">' + it.vtxt + '</span>';
  } else if (it.bargain) {
    tag = '<span class="v2a-tag v2a-tag-bargain">급매</span>';
  }
  var reqTxt;
  if (mode === "survive") {
    if (it.vkey === "na") reqTxt = "실부담 " + fmtEok(it.req) + " · 가능";
    else if (it.pmt > 0) reqTxt = "월 원리금 " + it.pmt.toLocaleString() + "만 · 부담률 " + it.pct + "%";
    else reqTxt = "월 원리금 없음 · 부담률 0%";
  } else {
    reqTxt = "실부담 " + fmtEok(it.req) + " · 가능";
  }
  return '<button type="button" class="v2a-row" data-v2a-open="' + cid + '">' +
    '<span class="v2a-row-l1"><span class="v2a-row-loc">' + loc + '</span>' + tag + '</span>' +
    '<span class="v2a-row-name">' + v2aEsc(d[4] || "") + '</span>' +
    '<span class="v2a-row-l2"><span class="v2a-row-price">' + fmtEok(it.sale) + '</span><span class="v2a-row-req">' + reqTxt + '</span></span>' +
    '<span class="v2a-row-l3">' + v2aRowFoot(d) + '</span>' +
    '</button>';
}
function v2aEmptyHtml() {
  return '<div class="v2a-empty"><b>조건에 맞는 집이 없어요</b><p>현금을 넓히거나 지역을 바꾸면 다시 찾아드릴게요.</p>' +
    '<button type="button" class="v2a-cta v2a-cta-go" onclick="v2aOpenView(\'input\')">조건 수정하기 →</button></div>';
}
function v2aBuyDetailHtml(data) {
  var reg = V2A_BUY_REGION;
  var list = (reg === "ALL") ? data.items : (data.allRegions[reg] ? data.allRegions[reg].items : []);
  var regLabel = reg === "ALL" ? "전체" : (V2A_REGION_LABEL[reg] || "전체");
  var out = [];
  out.push('<div class="v2a-detbar"><button type="button" class="v2a-backbtn" id="v2aBuyBackBtn" onclick="v2aBuyBack()">← 요약으로</button></div>');
  out.push('<div class="v2a-chiprow" role="group" aria-label="지역 선택">');
  out.push('<button type="button" class="v2a-chip' + (reg === "ALL" ? " on" : "") + '" onclick="v2aBuyRegion(\'ALL\')">전체 <b>' + data.total.toLocaleString() + '</b></button>');
  for (var i = 0; i < data.regions.length; i++) {
    var r = data.regions[i];
    out.push('<button type="button" class="v2a-chip' + (reg === r.key ? " on" : "") + '" onclick="v2aBuyRegion(\'' + r.key + '\')">' + r.label + ' <b>' + r.count.toLocaleString() + '</b></button>');
  }
  out.push('</div>');
  out.push('<div class="v2a-detmeta"><b>' + regLabel + '</b> ' + list.length.toLocaleString() + '곳 · 매매가 높은순 · 단지를 누르면 상세</div>');
  var lim = Math.min(list.length, V2A_BUY_LIMIT);
  out.push('<div class="v2a-rows">');
  for (var k = 0; k < lim; k++) out.push(v2aRowHtml(list[k], "buy"));
  out.push('</div>');
  if (list.length > lim) out.push('<button type="button" class="v2a-more" onclick="v2aMore(\'buy\')">더 보기 (' + (list.length - lim).toLocaleString() + '곳 남음)</button>');
  return out.join("");
}
function v2aRenderBuy() {
  var sumEl = document.getElementById("v2aBuySummary"), detEl = document.getElementById("v2aBuyDetail");
  if (!sumEl || !detEl) return;
  if (!v2aDataReady()) {
    sumEl.innerHTML = '<div class="v2a-loading">불러오는 중…</div>';
    sumEl.hidden = false; detEl.hidden = true; detEl.innerHTML = "";
    return;
  }
  var cond = v2aViewCond();
  var data = v2aBuyData(cond);
  var hasSaved = v2aHasSaved();
  var d = v2aReturningData({ cond: cond });
  var s = [];
  s.push('<div class="v2a-sumcard v2a-bycard">');
  s.push('<div class="v2a-kick"><span class="v2a-live" aria-hidden="true"></span>' + v2aEsc(v2aUpdLabel()) + '</div>');
  s.push('<div class="v2a-by-tag"><span class="' + (hasSaved ? 'v2a-mine' : 'v2a-demo') + '">' + (hasSaved ? '내 기준' : '예시') + '</span><span class="v2a-by-cond">' + v2aEsc(v2aCondLabel(cond, d.netMan)) + '</span></div>');
  if (data.total <= 0) {
    s.push(v2aEmptyHtml());
  } else {
    s.push('<div class="v2a-by-lbl">내 조건으로 살 수 있는 집</div>');
    s.push('<div class="v2a-by-num"><b>' + data.total.toLocaleString() + '</b><span>곳</span></div>');
    s.push('<div class="v2a-by-meta">');
    s.push('<div class="v2a-by-m"><span>최고 도달가</span><b>' + v2aEsc(fmtEok(data.topSale)) + '</b></div>');
    s.push('<div class="v2a-by-m"><span>급매</span><b>' + data.bargain.toLocaleString() + '곳</b></div>');
    s.push('</div>');
    s.push('<div class="v2a-by-regttl">지역별로 보기</div>');
    s.push('<div class="v2a-by-regs">');
    for (var i = 0; i < data.regions.length; i++) {
      var r = data.regions[i];
      s.push('<button type="button" class="v2a-regrow" onclick="v2aBuyRegion(\'' + r.key + '\')"><span class="v2a-regname">' + r.label + '</span><span class="v2a-regcnt">' + r.count.toLocaleString() + '곳</span>' + V2A_ICO_CHEV + '</button>');
    }
    s.push('</div>');
    s.push('<button type="button" class="v2a-cta v2a-cta-go" id="v2aBuyAllBtn" onclick="v2aBuyRegion(\'ALL\')">전체 세부 목록 보기 →</button>');
  }
  s.push('</div>');
  sumEl.innerHTML = s.join("");
  sumEl.hidden = !!V2A_BUY_DETAIL;
  detEl.hidden = !V2A_BUY_DETAIL;
  detEl.innerHTML = V2A_BUY_DETAIL ? v2aBuyDetailHtml(data) : "";
}
function v2aRenderSurvive() {
  var el = document.getElementById("v2aSurviveBody");
  if (!el) return;
  if (!v2aDataReady()) { el.innerHTML = '<div class="v2a-loading">불러오는 중…</div>'; return; }
  var cond = v2aViewCond();
  var sd = v2aSurviveData(cond);
  var d = v2aReturningData({ cond: cond });
  var hasSaved = v2aHasSaved();
  var netMan = sd.netMan;
  var hasNet = netMan > 0;
  var out = [];
  out.push('<div class="v2a-sumcard v2a-svcard" id="v2aSurviveSum">');
  out.push('<div class="v2a-kick"><span class="v2a-live" aria-hidden="true"></span>' + v2aEsc(v2aUpdLabel()) + '</div>');
  var vcls = "v2a-verdict v2a-v-" + d.verdict.key;
  var vhtml = (hasNet && d.cnt > 0) ? v2aVerdictSvg(d.verdict.key) + v2aEsc(d.verdict.txt) : "—";
  out.push('<div class="v2a-sv-head"><span class="' + (hasSaved ? 'v2a-mine' : 'v2a-demo') + '">' + (hasSaved ? '내 기준' : '예시') + '</span><span class="v2a-by-cond">' + v2aEsc(v2aCondLabel(cond, netMan)) + '</span><span class="' + vcls + '" id="v2aSvVerdict">' + vhtml + '</span></div>');
  if (d.cnt <= 0 || !d.topRow) {
    out.push(v2aEmptyHtml());
  } else if (!hasNet) {
    out.push('<div class="v2a-sv-mid"><div><div class="v2a-plbl">최고 도달가</div><div class="v2a-sv-price">' + v2aEsc(fmtEok(d.topSale)) + '</div></div></div>');
    out.push('<div class="v2a-sv-note">연봉(또는 월 실수령)을 넣으면 이 집들을 안정·주의·위험 3단으로 나눠 드려요.</div>');
    out.push('<button type="button" class="v2a-cta v2a-cta-go" onclick="v2aOpenView(\'input\')">연봉 넣고 판정하기 →</button>');
  } else {
    var remTxt = (d.remain < 0 ? "−" : "") + Math.abs(d.remain).toLocaleString();
    var pctClamped = Math.max(0, Math.min(100, d.pct));
    out.push('<div class="v2a-sv-mid"><div><div class="v2a-plbl">진짜 남는 돈</div><div class="v2a-sv-num"><b id="v2aSvRemain">' + remTxt + '</b><small>만 원 / 월</small></div></div><div class="v2a-sv-pct"><span>월급 부담률</span><b id="v2aSvPct">' + d.pct + '%</b></div></div>');
    out.push('<div class="v2a-sv-gauge" role="img" aria-label="월급 부담률 ' + d.pct + '%"><i style="width:' + pctClamped + '%"></i><s></s></div>');
    out.push('<div class="v2a-ledger v2a-sv-ledger"><span>월급 <b>' + d.netMan.toLocaleString() + '</b></span><span class="op">−</span><span>원리금 <b>' + d.pmt.toLocaleString() + '</b></span><span class="op">−</span><span>관리비 <b>' + V2A_MGMT_MAN + '</b></span><span class="op">=</span><span class="res">' + remTxt + '만</span></div>');
    out.push('<div class="v2a-sv-bands">');
    for (var b = 0; b < V2A_BAND_ORDER.length; b++) {
      var bk = V2A_BAND_ORDER[b];
      out.push('<button type="button" class="v2a-band v2a-bs-' + bk + (V2A_SURVIVE_BAND === bk ? ' on' : '') + '" data-v2a-band="' + bk + '" onclick="v2aSurviveBand(\'' + bk + '\')"><span>' + V2A_BAND_LABEL[bk] + '</span><b>' + sd.counts[bk].toLocaleString() + '곳</b></button>');
    }
    out.push('</div>');
    // 앵커링 대비(판정 요약): 은행 최대 한도 vs 월급이 편한 안전 컷 — 저장 조건·현재 조건 모두 같은 SSOT 공식
    var svAnc = null; try { svAnc = v2aAnchorFor(cond, netMan); } catch (eAnc) { svAnc = null; }
    if (svAnc) out.push('<div class="v2a-anchor v2a-anchor-sv" role="group" aria-label="' + v2aEsc(v2aAnchorAria(svAnc)) + '" title="' + v2aEsc(V2A_ANCHOR_TITLE) + '">' + v2aAnchorInner(svAnc) + '</div>');
  }
  out.push('<div class="v2a-pnote">' + v2aEsc(d.note) + '</div>');
  out.push('</div>');
  if (d.cnt > 0 && d.topRow) {
    if (hasNet) {
      out.push('<div class="v2a-chiprow" id="v2aSvChips" role="group" aria-label="3단 상태 필터">');
      out.push('<button type="button" class="v2a-chip' + (V2A_SURVIVE_BAND === "ALL" ? " on" : "") + '" onclick="v2aSurviveBand(\'ALL\')">전체 <b>' + sd.counts.all.toLocaleString() + '</b></button>');
      for (var c = 0; c < V2A_BAND_ORDER.length; c++) {
        var ck = V2A_BAND_ORDER[c];
        out.push('<button type="button" class="v2a-chip' + (V2A_SURVIVE_BAND === ck ? " on" : "") + '" onclick="v2aSurviveBand(\'' + ck + '\')">' + V2A_BAND_LABEL[ck] + ' <b>' + sd.counts[ck].toLocaleString() + '</b></button>');
      }
      out.push('</div>');
    }
    var band = (V2A_SURVIVE_BAND === "safe" || V2A_SURVIVE_BAND === "warn" || V2A_SURVIVE_BAND === "risk") && hasNet ? V2A_SURVIVE_BAND : "ALL";
    var list = [];
    for (var i = 0; i < sd.items.length; i++) { if (band === "ALL" || sd.items[i].vkey === band) list.push(sd.items[i]); }
    var meta = band === "ALL" ? "전체" : V2A_BAND_LABEL[band];
    out.push('<div class="v2a-detmeta"><b>' + meta + '</b> ' + list.length.toLocaleString() + '곳' + (hasNet ? ' · 안정부터 · 같은 판정 안은 매매가 높은순' : ' · 매매가 높은순') + ' · 단지를 누르면 상세</div>');
    var lim = Math.min(list.length, V2A_SURV_LIMIT);
    out.push('<div class="v2a-rows">');
    for (var k = 0; k < lim; k++) out.push(v2aRowHtml(list[k], "survive"));
    out.push('</div>');
    if (list.length > lim) out.push('<button type="button" class="v2a-more" onclick="v2aMore(\'survive\')">더 보기 (' + (list.length - lim).toLocaleString() + '곳 남음)</button>');
  }
  el.innerHTML = out.join("");
}
function v2aRenderView(view) {
  if (view === "buy") v2aRenderBuy();
  else if (view === "survive") v2aRenderSurvive();
  else if (view === "search") v2aRenderSearch();
  else if (view === "watch") v2aRenderWatch();
  else if (view === "feedback") v2aRenderFeedback();
  else if (view === "changes") v2aRenderChanges();
  else if (view === "news") v2aRenderNews();
  else if (view === "signal") v2aRenderSignal();
  else if (view === "rank") v2aRenderRank();
  else if (view === "card") { try { if (typeof renderFlexCard === "function") renderFlexCard(); } catch (e) {} }
}

/* ── 43행: 단지 검색 전용 화면 ── */
function v2aSearchRows(q) {
  q = String(q || "").trim();
  if (!q) {
    var pop = [];
    for (var i = 0; i < ROWS.length; i++) { var d = ROWS[i]; if (d && Number(d[5]) >= 1000 && v2aPassArea(d)) pop.push(d); }
    pop.sort(function(a, b) {
      if (Number(b[5]) !== Number(a[5])) return Number(b[5]) - Number(a[5]);
      return Number(b[6] || 0) - Number(a[6] || 0);
    });
    return { popular: true, list: pop.slice(0, 30) };
  }
  var tokens = q.split(" ").map(cleanStr).filter(Boolean);
  function isSubseq(query, str) {
    var i = 0, j = 0;
    while (i < query.length && j < str.length) { if (query[i] === str[j]) i++; j++; }
    return i === query.length;
  }
  var out = [];
  for (var k = 0; k < ROWS.length; k++) {
    var r = ROWS[k];
    if (!r) continue;
    if (!v2aPassArea(r)) continue; // 평형대·전용면적 구간(칩)
    var guShort = String(r[2] || "").replace("구", "").replace("시", "");
    var hay = cleanStr(String(r[2] || "") + " " + guShort + " " + String(r[3] || "") + " " + String(r[4] || ""));
    var ok = true;
    for (var t = 0; t < tokens.length; t++) {
      var tk = tokens[t];
      if (hay.indexOf(tk) !== -1) continue;
      if (tk.length >= 2 && isSubseq(tk, hay)) continue;
      ok = false; break;
    }
    if (ok) out.push(r);
  }
  out.sort(function(a, b) {
    var sa = Number(a[6]) || 0, sb = Number(b[6]) || 0;
    if (sb !== sa) return sb - sa;
    return (Number(b[13]) || 0) - (Number(a[13]) || 0) || (Number(b[5]) || 0) - (Number(a[5]) || 0);
  });
  return { popular: false, list: out };
}
function v2aSearchRowHtml(d) {
  var tag = (Number(d[13]) >= 70 || d[17] === "DROP" || d[17] === "KB_LOW") ? '<span class="v2a-tag v2a-tag-bargain">급매 ' + (Number(d[13]) || 0) + '점</span>' : "";
  var area = (typeof areaRangeText === "function") ? v2aEsc(areaRangeText(d)) : ((d[25] != null && d[25] !== "") ? ("전용 " + v2aEsc(d[25]) + "㎡") : "");
  var ym = d[27] ? v2aEsc(String(d[27])) : "";
  var foot = [area, ym].filter(Boolean).join(" · ");
  var jr = Number(d[8]) > 0 ? ("전세가율 " + Number(d[8]) + "%") : "전세 없음";
  return '<button type="button" class="v2a-row" data-v2a-open="' + v2aEsc(String(d[0])) + '">' +
    '<span class="v2a-row-l1"><span class="v2a-row-loc">' + v2aEsc(String(d[2] || "") + " " + String(d[3] || "")) + " · " + fmtHhCount(d[5]) + '</span>' + tag + '</span>' +
    '<span class="v2a-row-name">' + v2aEsc(d[4] || "") + '</span>' +
    '<span class="v2a-row-l2"><span class="v2a-row-price">' + fmtEok(d[6]) + '</span><span class="v2a-row-req">' + jr + '</span></span>' +
    '<span class="v2a-row-l3">' + foot + '</span>' +
    '</button>';
}
function v2aRenderSearch() {
  var resEl = document.getElementById("v2aSearchResults");
  var metaEl = document.getElementById("v2aSearchMeta");
  try { if (typeof renderAreaFilterUI === "function") renderAreaFilterUI(); } catch (eAf) {}
  if (!resEl) return;
  if (!v2aDataReady()) {
    if (metaEl) metaEl.textContent = "";
    resEl.innerHTML = '<div class="v2a-loading">불러오는 중…</div>';
    return;
  }
  var inp = document.getElementById("v2aSearchInput");
  var q = inp ? String(inp.value || "").trim() : "";
  var clr = document.getElementById("v2aSearchClear");
  if (clr) clr.hidden = !q;
  var bandKey = v2aAreaB().join(",");
  if (__v2aSearchCache.rowsRef !== ROWS || __v2aSearchCache.q !== q || __v2aSearchCache.band !== bandKey) {
    __v2aSearchCache = { rowsRef: ROWS, q: q, band: bandKey, data: v2aSearchRows(q) };
  }
  var data = __v2aSearchCache.data;
  var list = data.list || [];
  var total = list.length;
  var bandMeta = v2aAreaB().length ? (' · <b>' + v2aEsc(v2aAreaBandMeta()) + '</b>') : '';
  if (metaEl) {
    metaEl.innerHTML = (data.popular
      ? '<b>인기 대단지 TOP ' + total + '</b> · 1,000세대 이상 · 단지명·구·동을 입력해 보세요'
      : '<b>검색 결과 ' + total.toLocaleString() + '곳</b> · 매매가 높은순 · 단지를 누르면 상세') + bandMeta;
  }
  if (!total) {
    resEl.innerHTML = v2aAreaB().length
      ? '<div class="v2a-s-empty"><b>선택한 평형대에 맞는 단지가 없어요</b><p>' + v2aEsc(v2aAreaBandMeta()) + ' 구간이 이 검색 결과에 없어요. 평형대를 「전체」로 바꾸거나 다른 구간을 함께 골라 보세요.</p></div>'
      : '<div class="v2a-s-empty"><b>검색 결과가 없어요</b><p>띄어쓰기 없이 단지명이나 구·동 이름으로 다시 찾아보세요.</p></div>';
    return;
  }
  var lim = Math.min(total, V2A_SEARCH_LIMIT);
  var out = [];
  for (var i = 0; i < lim; i++) out.push(v2aSearchRowHtml(list[i]));
  var html = out.join("");
  if (total > lim) html += '<button type="button" class="v2a-more" onclick="v2aMore(\'search\')">더 보기 (' + (total - lim).toLocaleString() + '곳 남음)</button>';
  resEl.innerHTML = html;
}
function v2aSearchInput(val) {
  var inp = document.getElementById("v2aSearchInput");
  if (inp) inp.value = String(val == null ? "" : val);
  V2A_SEARCH_LIMIT = 20;
  v2aRenderSearch();
}
function v2aSearchTag(word) {
  var inp = document.getElementById("v2aSearchInput");
  if (inp) inp.value = String(word || "");
  V2A_SEARCH_LIMIT = 20;
  v2aRenderSearch();
  try { if (inp && inp.focus) inp.focus(); } catch (e) {}
}
function v2aSearchClear() {
  var inp = document.getElementById("v2aSearchInput");
  if (inp) inp.value = "";
  V2A_SEARCH_LIMIT = 20;
  v2aRenderSearch();
  try { if (inp && inp.focus) inp.focus(); } catch (e) {}
}

/* ── 43행: 관심 단지 전용 화면 ── */
function v2aWatchRows() {
  var favs = [];
  try { favs = getFavs() || []; } catch (e) { favs = []; }
  var out = [];
  for (var i = 0; i < favs.length; i++) {
    var cid = String(favs[i]);
    var d = null;
    if (typeof ROW_MAP !== "undefined" && ROW_MAP && ROW_MAP.get) d = ROW_MAP.get(cid);
    if (!d && typeof ROWS !== "undefined" && ROWS) {
      for (var k = 0; k < ROWS.length; k++) { if (ROWS[k] && String(ROWS[k][0]) === cid) { d = ROWS[k]; break; } }
    }
    if (d) out.push(d);
  }
  return out;
}
// 평형대 구간(칩)을 켰을 때만 보이는 관심 단지 — 저장 목록 자체(v2aWatchRows)는 그대로 두고 화면에서만 거른다
function v2aWatchFiltered(rows) {
  if (!v2aAreaB().length) return rows;
  var out = [];
  for (var i = 0; i < rows.length; i++) if (v2aPassArea(rows[i])) out.push(rows[i]);
  return out;
}
function v2aRenderWatch() {
  var el = document.getElementById("v2aWatchBody");
  try { if (typeof renderAreaFilterUI === "function") renderAreaFilterUI(); } catch (eAf) {}
  if (!el) return;
  if (!v2aDataReady()) { el.innerHTML = '<div class="v2a-loading">불러오는 중…</div>'; return; }
  var allRows = v2aWatchRows();
  var rows = v2aWatchFiltered(allRows);
  if (!rows.length) {
    if (allRows.length && v2aAreaB().length) {
      el.innerHTML = '<div class="v2a-wempty"><b>선택한 평형대에 맞는 관심 단지가 없어요</b><p>' + v2aEsc(v2aAreaBandMeta()) + ' 구간이 저장해 둔 ' + allRows.length + '곳에 없어요. 평형대를 「전체」로 바꾸거나 다른 구간을 함께 골라 보세요.</p></div>';
      return;
    }
    el.innerHTML = '<div class="v2a-wempty"><b>아직 관심 단지가 없어요</b><p>단지를 열어 <b>관심 단지 저장</b>을 누르면 여기에 모여요.</p><button type="button" class="v2a-cta v2a-cta-go" onclick="v2aOpenView(\'search\')">단지 검색하기 →</button></div>';
    return;
  }
  var bandNote = v2aAreaB().length ? (' · ' + v2aEsc(v2aAreaBandMeta()) + ' ' + rows.length + '/' + allRows.length + '곳') : '';
  var out = ['<div class="v2a-detmeta"><b>관심 단지</b> ' + rows.length + '곳' + bandNote + ' · 이 기기에 저장됨 · 단지를 누르면 상세</div><div class="v2a-rows">'];
  for (var i = 0; i < rows.length; i++) {
    var cid = v2aEsc(String(rows[i][0]));
    out.push('<div class="v2a-witem">' + v2aSearchRowHtml(rows[i]) +
      '<button type="button" class="v2a-wdel" onclick="v2aWatchRemove(\'' + cid + '\')" aria-label="관심 단지에서 빼기"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18"/></svg></button></div>');
  }
  out.push('</div>');
  el.innerHTML = out.join("");
}
function v2aWatchRemove(cid) {
  cid = String(cid || "");
  if (!cid) return;
  var favs = [];
  try { favs = getFavs() || []; } catch (e) { favs = []; }
  favs = favs.filter(function(x) { return String(x) !== cid; });
  try { localStorage.setItem("jikno_favs", JSON.stringify(favs)); } catch (e2) {}
  try { if (typeof updateFavBadge === "function") updateFavBadge(); } catch (e3) {}
  v2aRenderWatch();
  try { if (typeof v2aAuthAutoPush === "function") v2aAuthAutoPush(); } catch (e5) {}
  try { if (typeof showAppToast === "function") showAppToast("관심 단지에서 뺐어요"); } catch (e4) {}
}

/* ── 43행: 건의하기 전용 화면 (+ 1회성 업데이트 칩) ── */
function v2aFbSyncCats() {
  if (typeof document === "undefined" || !document.querySelectorAll) return;
  var nodes = document.querySelectorAll("[data-v2a-fb-cat]");
  for (var i = 0; i < nodes.length; i++) {
    var on = nodes[i].getAttribute("data-v2a-fb-cat") === V2A_FB_CAT;
    if (nodes[i].classList) nodes[i].classList.toggle("active", on);
    if (nodes[i].setAttribute) nodes[i].setAttribute("aria-pressed", on ? "true" : "false");
  }
}
function v2aFbSetCat(cat) {
  if (cat !== "feature" && cat !== "data" && cat !== "other") return;
  V2A_FB_CAT = cat;
  v2aFbSyncCats();
}
function v2aFbShowErr(msg) {
  var el = document.getElementById("v2aFbErr");
  if (!el) return;
  el.textContent = msg || "";
  el.style.display = msg ? "block" : "none";
}
function v2aFbOnInput() {
  var ta = document.getElementById("v2aFbContent");
  var cnt = document.getElementById("v2aFbCount");
  if (!ta || !cnt) return;
  var n = String(ta.value || "").length;
  cnt.textContent = n + " / 500";
  if (cnt.classList) { cnt.classList.toggle("over", n > 500); cnt.classList.toggle("ok", n >= 2 && n <= 500); }
}
function v2aRenderFeedback() {
  var ctx = document.getElementById("v2aFbCtx");
  if (ctx) {
    var t = "-";
    try { if (typeof buildFeedbackContext === "function") t = buildFeedbackContext() || "-"; } catch (e) {}
    ctx.textContent = t;
  }
  v2aFbSyncCats();
  v2aFbOnInput();
}
function v2aFbSubmit() {
  if (V2A_FB_SENDING) return;
  var ta = document.getElementById("v2aFbContent");
  var btn = document.getElementById("v2aFbSubmit");
  var content = ta ? String(ta.value || "").trim() : "";
  if (content.length < 2) { v2aFbShowErr("건의 내용을 2자 이상 적어 주세요."); if (ta && ta.focus) { try { ta.focus(); } catch (e) {} } return; }
  if (content.length > 500) { v2aFbShowErr("500자 이내로 줄여 주세요."); return; }
  V2A_FB_SENDING = true;
  if (btn) { btn.disabled = true; btn.textContent = "보내는 중..."; }
  v2aFbShowErr("");
  var ctxText = "";
  try { if (typeof buildFeedbackContext === "function") ctxText = buildFeedbackContext(); } catch (e) {}
  var anon = "";
  try { if (typeof getFeedbackAnon === "function") anon = getFeedbackAnon(); } catch (e) {}
  var payload = { category: V2A_FB_CAT, content: content, context: ctxText, anon: anon };
  fetch("/api/feedback", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(payload) })
    .then(function(res) { if (!res || !res.ok) throw new Error("bad_status"); return res.json().catch(function() { return {}; }); })
    .then(function() {
      V2A_FB_SENDING = false;
      if (btn) { btn.disabled = false; btn.textContent = "건의 보내기"; }
      if (ta) ta.value = "";
      v2aFbOnInput();
      try { if (typeof showAppToast === "function") showAppToast("건의가 접수됐어요. 감사합니다"); } catch (e) {}
    })
    .catch(function() {
      V2A_FB_SENDING = false;
      if (btn) { btn.disabled = false; btn.textContent = "건의 보내기"; }
      v2aFbShowErr("전송에 실패했어요. 잠시 후 다시 시도해 주세요.");
    });
}
function v2aInitUpdateChip() {
  try {
    var el = document.getElementById("v2aUpdChip");
    if (!el) return;
    var dismissed = false;
    try { dismissed = localStorage.getItem("naejipcut_upd_43_v3") === "1"; } catch (e) {}
    el.hidden = dismissed;
  } catch (e2) {}
}
function v2aDismissUpdateChip() {
  try { localStorage.setItem("naejipcut_upd_43_v3", "1"); } catch (e) {}
  var el = document.getElementById("v2aUpdChip");
  if (el) el.hidden = true;
}

/* ── 45행: 오늘의 변동 — 저장 스냅샷(jikno_saved_condition.items·snap)과 오늘 데이터를 비교해 변동된 단지만 모은다 ── */
var V2A_CHG_FILTER = "ALL"; // ALL | new | drop | up
var V2A_CHG_LIMIT = 20;
var __v2aChgCache = { savedRef: null, rowsRef: null, key: "", data: null };
var __v2aNationCache = { rowsRef: null, date: "", data: null };
function v2aDateStamp() {
  var ds = (typeof window !== "undefined" && window.DATA_DATE) ? String(window.DATA_DATE) : "";
  var m = ds.match(/^(\d{4})\.(\d{1,2})\.(\d{1,2})$/);
  return m ? (parseInt(m[2], 10) + "/" + parseInt(m[3], 10) + " 08:30 갱신") : "매일 08:30 갱신";
}
function v2aSavedAtLabel(iso) {
  if (!iso) return "";
  var d = new Date(iso);
  if (isNaN(d.getTime())) return String(iso).slice(0, 10);
  function p(n) { return (n < 10 ? "0" : "") + n; }
  return (d.getMonth() + 1) + "/" + d.getDate() + " " + p(d.getHours()) + ":" + p(d.getMinutes());
}
function v2aRowById(cid) {
  cid = String(cid);
  if (typeof ROW_MAP !== "undefined" && ROW_MAP && typeof ROW_MAP.get === "function") {
    var d = ROW_MAP.get(cid);
    if (d) return d;
  }
  if (typeof ROWS !== "undefined" && ROWS) {
    for (var i = 0; i < ROWS.length; i++) { if (ROWS[i] && String(ROWS[i][0]) === cid) return ROWS[i]; }
  }
  return null;
}
// 변동 분류: new = 새로 가능(cmp.newOnes) · drop = 실부담 하락(cmp.dropped) + 스냅샷 대비 시세 하락·갭 축소 · up = 시세 상승·갭 확대·실부담 상승
// 사유 문구는 기존 reasonForChange() 규칙(시세 ± · 전세 ± 갭축소/갭확대 · 실부담 ±)을 그대로 쓴다. 스냅샷이 없으면 지어내지 않고 건너뛴다.
function v2aChangesData() {
  var saved = null; try { saved = getSavedCondition(); } catch (e) { saved = null; }
  if (!saved) return null;
  var cmp = null; try { cmp = compareSavedCondition(); } catch (e2) { cmp = null; }
  if (!cmp) return null;
  var ds = (typeof window !== "undefined" && window.DATA_DATE) ? String(window.DATA_DATE) : "";
  var cacheKey = String(cmp.savedAt || "") + "|" + condKey(cmp.cond) + "|" + ds + "|" + ROWS.length;
  if (__v2aChgCache.savedRef === saved && __v2aChgCache.rowsRef === ROWS && __v2aChgCache.key === cacheKey) return __v2aChgCache.data;
  var today = cmp.today || {};
  var savedItems = (cmp.saved && cmp.saved.items && typeof cmp.saved.items === "object") ? cmp.saved.items : {};
  var snap = (cmp.saved && cmp.saved.snap && typeof cmp.saved.snap === "object") ? cmp.saved.snap : null;
  var hasOwn = Object.prototype.hasOwnProperty;
  var items = [], seen = {};
  var counts = { "new": 0, drop: 0, up: 0, total: 0 };
  function add(d, cid, kind, why, prevReq, curReq, mag) {
    items.push({ cid: cid, d: d, kind: kind, why: why || "", prevReq: prevReq || 0, curReq: curReq || 0, mag: mag || 0 });
    seen[cid] = 1;
    counts[kind]++;
  }
  var i, id, d, prev, why;
  var newOnes = cmp.newOnes || [];
  for (i = 0; i < newOnes.length; i++) {
    id = String(newOnes[i]);
    d = v2aRowById(id); if (!d) continue;
    prev = (snap && hasOwn.call(snap, id)) ? snap[id] : null;
    why = (cmp.reasons && hasOwn.call(cmp.reasons, id)) ? String(cmp.reasons[id] || "") : "";
    if (!why) why = "신규 진입";
    var nS = Number(d[6]) || 0, nP = prev ? (Number(prev[0]) || 0) : 0;
    add(d, id, "new", why, 0, Number(today[id]) || 0, (nP > 0 && nS > 0) ? Math.abs(nS - nP) : 0);
  }
  var dropped = cmp.dropped || [];
  for (i = 0; i < dropped.length; i++) {
    id = String(dropped[i]);
    d = v2aRowById(id); if (!d) continue;
    var pv = Number(savedItems[id]) || 0, cv = Number(today[id]) || 0;
    why = (cmp.reasons && hasOwn.call(cmp.reasons, id)) ? String(cmp.reasons[id] || "") : "";
    if (!why && pv > cv + 0.5) why = "실부담 -" + fmtDeltaMan(pv - cv);
    add(d, id, "drop", why || "실부담 하락", pv, cv, Math.max(0, pv - cv));
  }
  if (snap) {
    var ids = Object.keys(snap);
    for (i = 0; i < ids.length; i++) {
      id = String(ids[i]);
      if (seen[id]) continue;
      d = v2aRowById(id); if (!d) continue;
      prev = snap[id]; if (!prev) continue;
      why = "";
      try { why = reasonForChange(d, prev, 0, 0, false, cmp.cond.mode); } catch (e3) { why = ""; }
      if (!why) continue;
      var cS = Number(d[6]) || 0, pS = Number(prev[0]) || 0, cJ = Number(d[7]) || 0, pJ = Number(prev[1]) || 0;
      var kind = "drop";
      if (pS > 0 && cS > 0 && cS > pS) kind = "up";
      else if (pS > 0 && cS > 0 && cS < pS) kind = "drop";
      else if (pJ > 0 && cJ > 0 && cJ < pJ) kind = "up";
      var mag = Math.abs(cS - pS);
      if (pJ > 0 && cJ > 0 && Math.abs(cJ - pJ) > mag) mag = Math.abs(cJ - pJ);
      add(d, id, kind, why, 0, Number(today[id]) || 0, mag);
    }
  }
  // 스냅샷에 시세 변화가 없는데 실부담만 오른 단지(저장 items 대비)도 가격 상승으로 센다
  var sIds = Object.keys(savedItems);
  for (i = 0; i < sIds.length; i++) {
    id = String(sIds[i]);
    if (seen[id]) continue;
    var curV = Number(today[id]) || 0, prevV = Number(savedItems[id]) || 0;
    if (!curV || !prevV || curV <= prevV + 0.5) continue;
    d = v2aRowById(id); if (!d) continue;
    add(d, id, "up", "실부담 +" + fmtDeltaMan(curV - prevV), prevV, curV, curV - prevV);
  }
  var rank = { "new": 0, drop: 1, up: 2 };
  items.sort(function(a, b) {
    if (rank[a.kind] !== rank[b.kind]) return rank[a.kind] - rank[b.kind];
    if (b.mag !== a.mag) return b.mag - a.mag;
    var sa = Number(a.d[6]) || 0, sb = Number(b.d[6]) || 0;
    if (sb !== sa) return sb - sa;
    return (Number(b.d[5]) || 0) - (Number(a.d[5]) || 0);
  });
  counts.total = items.length;
  var data = { savedAt: cmp.savedAt || "", cond: cmp.cond, items: items, counts: counts };
  __v2aChgCache = { savedRef: saved, rowsRef: ROWS, key: cacheKey, data: data };
  return data;
}
function v2aChgChipLabel(ch) {
  if (!ch || !ch.counts) return "어제 대비 변동 확인";
  var c = ch.counts;
  var parts = [];
  if (c["new"] > 0) parts.push("새로 가능 +" + c["new"].toLocaleString());
  if (c.drop > 0) parts.push("하락 " + c.drop.toLocaleString());
  if (!parts.length && c.up > 0) parts.push("상승 " + c.up.toLocaleString());
  if (!parts.length) return "0건 · 매일 08:30 실거래 확인";
  return parts.join(" · ");
}
// 전국 데이터 요약(실제 ROWS 바인딩): 최근 7일 국토부 실거래 반영·급매 실거래·KB 상한 돌파 — 어제 대비를 지어내지 않는 실제 숫자만
function v2aDateMs(s) {
  var m = String(s || "").match(/^(\d{4})\.(\d{1,2})\.(\d{1,2})$/);
  if (!m) return 0;
  return Date.UTC(parseInt(m[1], 10), parseInt(m[2], 10) - 1, parseInt(m[3], 10));
}
function v2aNationStats() {
  var ds = (typeof window !== "undefined" && window.DATA_DATE) ? String(window.DATA_DATE) : "";
  if (__v2aNationCache.rowsRef === ROWS && __v2aNationCache.date === ds && __v2aNationCache.data) return __v2aNationCache.data;
  var base = v2aDateMs(ds);
  var from = base > 0 ? base - 6 * 86400000 : 0;
  var out = { total: 0, rtWeek: 0, drop: 0, surge: 0, recent: [] };
  var rec = [];
  for (var i = 0; i < ROWS.length; i++) {
    var d = ROWS[i]; if (!d) continue;
    out.total++;
    if (d[17] === "DROP") out.drop++;
    else if (d[17] === "SURGE") out.surge++;
    var ms = v2aDateMs(d[23]);
    if (ms > 0 && base > 0 && ms >= from && ms <= base + 86400000) { out.rtWeek++; rec.push({ ms: ms, d: d }); }
  }
  rec.sort(function(a, b) {
    if (b.ms !== a.ms) return b.ms - a.ms;
    return (Number(b.d[5]) || 0) - (Number(a.d[5]) || 0) || (Number(b.d[6]) || 0) - (Number(a.d[6]) || 0);
  });
  for (var k = 0; k < rec.length && k < 5; k++) out.recent.push(rec[k].d);
  __v2aNationCache = { rowsRef: ROWS, date: ds, data: out };
  return out;
}
function v2aChgReasonHtml(why) {
  var parts = String(why || "").split(" · ");
  var out = [];
  for (var i = 0; i < parts.length; i++) {
    var p = parts[i];
    if (!p) continue;
    var cls = "v2a-chg-rs";
    if (p.indexOf("신규") === 0) cls += " v2a-chg-rs-new";
    else if (p.indexOf("갭축소") !== -1) cls += " v2a-chg-rs-down";
    else if (p.indexOf("갭확대") !== -1) cls += " v2a-chg-rs-up";
    else if (p.indexOf("+") !== -1) cls += " v2a-chg-rs-up";
    else if (p.indexOf("-") !== -1) cls += " v2a-chg-rs-down";
    else cls += " v2a-chg-rs-new";
    out.push('<span class="' + cls + '">' + v2aEsc(p) + '</span>');
  }
  return out.length ? '<span class="v2a-chg-reasons">' + out.join("") + '</span>' : "";
}
function v2aChgRowHtml(it) {
  var d = it.d;
  var cid = v2aEsc(String(it.cid));
  var loc = v2aEsc(String(d[2] || "") + " " + String(d[3] || "")) + " · " + fmtHhCount(d[5]);
  var bcls = it.kind === "new" ? "v2a-chg-b-new" : (it.kind === "drop" ? "v2a-chg-b-drop" : "v2a-chg-b-up");
  var btxt = it.kind === "new" ? "새로 가능" : (it.kind === "drop" ? "하락" : "상승");
  var req;
  if (it.prevReq > 0 && it.curReq > 0 && it.prevReq !== it.curReq) req = "실부담 " + fmtEok(it.prevReq) + " → " + fmtEok(it.curReq);
  else if (it.curReq > 0) req = "실부담 " + fmtEok(it.curReq) + (it.kind === "new" ? " · 가능" : "");
  else req = Number(d[7]) > 0 ? ("전세 " + fmtEok(d[7])) : "전세 없음";
  return '<button type="button" class="v2a-row v2a-chg-row" data-v2a-open="' + cid + '">' +
    '<span class="v2a-row-l1"><span class="v2a-row-loc">' + loc + '</span><span class="v2a-chg-b ' + bcls + '">' + btxt + '</span></span>' +
    '<span class="v2a-row-name">' + v2aEsc(d[4] || "") + '</span>' +
    v2aChgReasonHtml(it.why) +
    '<span class="v2a-row-l2"><span class="v2a-row-price">' + fmtEok(d[6]) + '</span><span class="v2a-row-req">' + req + '</span></span>' +
    '<span class="v2a-row-l3">' + v2aRowFoot(d) + '</span>' +
    '</button>';
}
function v2aChgNationRowHtml(d) {
  var cid = v2aEsc(String(d[0]));
  var loc = v2aEsc(String(d[2] || "") + " " + String(d[3] || "")) + " · " + fmtHhCount(d[5]);
  var rtDate = String(d[23] || "");
  var mmdd = rtDate.length >= 10 ? (rtDate.slice(5, 7).replace(/^0/, "") + "." + rtDate.slice(8, 10)) : rtDate;
  return '<button type="button" class="v2a-row v2a-chg-row" data-v2a-open="' + cid + '">' +
    '<span class="v2a-row-l1"><span class="v2a-row-loc">' + loc + '</span><span class="v2a-chg-b v2a-chg-b-rt">실거래 ' + v2aEsc(mmdd) + '</span></span>' +
    '<span class="v2a-row-name">' + v2aEsc(d[4] || "") + '</span>' +
    '<span class="v2a-row-l2"><span class="v2a-row-price">' + fmtEok(d[6]) + '</span><span class="v2a-row-req">실거래 ' + fmtEok(d[24]) + '</span></span>' +
    '<span class="v2a-row-l3">' + v2aRowFoot(d) + '</span>' +
    '</button>';
}
function v2aChgNationHtml() {
  var st = null; try { st = v2aNationStats(); } catch (e) { st = null; }
  if (!st) return "";
  var out = [];
  out.push('<div class="v2a-chg-nation">');
  out.push('<div class="v2a-chg-nh"><b>전국 변동 요약</b><span>' + v2aEsc(v2aDateStamp()) + ' · 전국 데이터 기준</span></div>');
  out.push('<div class="v2a-chg-nstats">');
  out.push('<div class="v2a-chg-ns"><span>전국 단지</span><b>' + st.total.toLocaleString() + '개</b></div>');
  out.push('<div class="v2a-chg-ns"><span>최근 7일 실거래 반영</span><b>' + st.rtWeek.toLocaleString() + '곳</b></div>');
  out.push('<div class="v2a-chg-ns"><span>급매 실거래 (시세 대비 할인)</span><b>' + st.drop.toLocaleString() + '곳</b></div>');
  out.push('<div class="v2a-chg-ns"><span>KB 상한 돌파</span><b>' + st.surge.toLocaleString() + '곳</b></div>');
  out.push('</div>');
  if (st.recent && st.recent.length) {
    out.push('<div class="v2a-detmeta"><b>최근 실거래 반영</b> ' + st.recent.length + '곳 · 국토부 실거래일 최신순 · 단지를 누르면 상세</div>');
    out.push('<div class="v2a-rows">');
    for (var i = 0; i < st.recent.length; i++) out.push(v2aChgNationRowHtml(st.recent[i]));
    out.push('</div>');
  }
  out.push('</div>');
  return out.join("");
}
function v2aChgFirstHtml() {
  var out = [];
  out.push('<div class="v2a-sumcard v2a-chgcard">');
  out.push('<div class="v2a-kick"><span class="v2a-live" aria-hidden="true"></span>' + v2aEsc("전국 기준 · " + v2aDateStamp()) + '</div>');
  out.push('<div class="v2a-chg-first"><b>내 조건을 저장하면 어제와 달라진 단지를 매일 자동으로 표시해 드립니다</b><p>새로 가능한 집, 가격·실부담 하락, 가격 상승 — 어제와 달라진 단지만 모아 보여드려요. 입력한 조건은 이 기기에만 저장돼요.</p></div>');
  out.push('<button type="button" class="v2a-cta v2a-cta-go" id="v2aChgInputBtn" onclick="v2aStart()">내 조건 10초 입력하기 →</button>');
  out.push('</div>');
  out.push(v2aChgNationHtml());
  return out.join("");
}
function v2aChgFilter(kind) {
  if (kind !== "new" && kind !== "drop" && kind !== "up") kind = "ALL";
  V2A_CHG_FILTER = kind;
  V2A_CHG_LIMIT = 20;
  v2aRenderChanges();
  try { if (typeof window !== "undefined" && window.scrollTo) window.scrollTo(0, 0); } catch (e) {}
}
function v2aRenderChanges() {
  try { v2aPushInit(); v2aPushRefresh(); } catch (ePush) {}
  var el = document.getElementById("v2aChangesBody");
  if (!el) return;
  if (!v2aDataReady()) { el.innerHTML = '<div class="v2a-loading">불러오는 중…</div>'; return; }
  var sv = null; try { sv = getSavedCondition(); } catch (e) { sv = null; }
  if (!sv) { el.innerHTML = v2aChgFirstHtml(); return; }
  var data = null; try { data = v2aChangesData(); } catch (e2) { data = null; }
  if (!data) { el.innerHTML = v2aChgFirstHtml(); return; }
  var counts = data.counts || { "new": 0, drop: 0, up: 0, total: 0 };
  var rd = null; try { rd = v2aReturningData(sv); } catch (e3) { rd = null; }
  var cond = data.cond || (sv && sv.cond) || {};
  var condTxt = (rd && typeof v2aCondLabel === "function") ? v2aCondLabel(cond, rd.netMan) : "";
  var savedLbl = v2aSavedAtLabel(data.savedAt);
  var out = [];
  out.push('<div class="v2a-sumcard v2a-chgcard">');
  out.push('<div class="v2a-kick"><span class="v2a-live" aria-hidden="true"></span>' + v2aEsc(v2aUpdLabel()) + '</div>');
  if (counts.total <= 0) {
    out.push('<div class="v2a-chg-zero"><b>어제 저장 기준 대비 새로 달라진 단지가 없어요</b><p>저장한 조건과 오늘 데이터가 그대로예요. 내일 다시 오면 바뀐 단지를 알려드릴게요.</p></div>');
    out.push('<div class="v2a-chg-base">기준 · ' + v2aEsc((savedLbl ? savedLbl + " 저장한" : "저장한") + " 내 조건" + (condTxt ? " · " + condTxt : "")) + '</div>');
    out.push('</div>');
    out.push(v2aChgNationHtml());
    el.innerHTML = out.join("");
    return;
  }
  out.push('<div class="v2a-chg-lbl">' + v2aEsc((savedLbl ? savedLbl + " 저장한" : "저장한") + " 내 조건과 비교") + '</div>');
  out.push('<div class="v2a-chg-total"><b>' + counts.total.toLocaleString() + '</b><span>곳 달라졌어요</span></div>');
  out.push('<div class="v2a-chg-stats">');
  out.push('<div class="v2a-chg-stat v2a-chg-s-new"><span>새로 가능</span><b>' + counts["new"].toLocaleString() + '곳</b></div>');
  out.push('<div class="v2a-chg-stat v2a-chg-s-drop"><span>가격·실부담 하락</span><b>' + counts.drop.toLocaleString() + '곳</b></div>');
  out.push('<div class="v2a-chg-stat v2a-chg-s-up"><span>가격 상승</span><b>' + counts.up.toLocaleString() + '곳</b></div>');
  out.push('</div>');
  out.push('<div class="v2a-chg-base">기준 · ' + v2aEsc((savedLbl ? savedLbl + " 저장" : "저장") + (condTxt ? " · " + condTxt : "")) + '</div>');
  out.push('</div>');
  var f = V2A_CHG_FILTER;
  if (f !== "new" && f !== "drop" && f !== "up") f = "ALL";
  if ((f === "new" && counts["new"] <= 0) || (f === "drop" && counts.drop <= 0) || (f === "up" && counts.up <= 0)) f = "ALL";
  var chips = ['<button type="button" class="v2a-chip' + (f === "ALL" ? " on" : "") + '" onclick="v2aChgFilter(\'ALL\')">전체 <b>' + counts.total.toLocaleString() + '</b></button>'];
  if (counts["new"] > 0) chips.push('<button type="button" class="v2a-chip' + (f === "new" ? " on" : "") + '" onclick="v2aChgFilter(\'new\')">새로 가능 <b>' + counts["new"].toLocaleString() + '</b></button>');
  if (counts.drop > 0) chips.push('<button type="button" class="v2a-chip' + (f === "drop" ? " on" : "") + '" onclick="v2aChgFilter(\'drop\')">하락 <b>' + counts.drop.toLocaleString() + '</b></button>');
  if (counts.up > 0) chips.push('<button type="button" class="v2a-chip' + (f === "up" ? " on" : "") + '" onclick="v2aChgFilter(\'up\')">상승 <b>' + counts.up.toLocaleString() + '</b></button>');
  out.push('<div class="v2a-chiprow" id="v2aChgChips" role="group" aria-label="변동 종류">' + chips.join("") + '</div>');
  var list = [];
  for (var i = 0; i < data.items.length; i++) { if (f === "ALL" || data.items[i].kind === f) list.push(data.items[i]); }
  var fmeta = f === "ALL" ? "전체" : (f === "new" ? "새로 가능" : (f === "drop" ? "하락" : "상승"));
  out.push('<div class="v2a-detmeta"><b>' + fmeta + '</b> ' + list.length.toLocaleString() + '곳 · 어제와 달라진 것만 · 단지를 누르면 상세</div>');
  var lim = Math.min(list.length, V2A_CHG_LIMIT);
  out.push('<div class="v2a-rows">');
  for (var k = 0; k < lim; k++) out.push(v2aChgRowHtml(list[k]));
  out.push('</div>');
  if (list.length > lim) out.push('<button type="button" class="v2a-more" onclick="v2aMore(\'changes\')">더 보기 (' + (list.length - lim).toLocaleString() + '곳 남음)</button>');
  el.innerHTML = out.join("");
}

/* ── 47행: '오늘의 변동' 웹 푸시 알림 토글 (0원 · VAPID + Cloudflare KV) ──
   원칙: 첫 화면에서 알림 권한 팝업을 절대 띄우지 않는다. 첫 화면에는 알림 버튼을 두지 않는다 —
         삼성 인터넷·WebAPK 에서 권한 팝업 응답이 오지 않던 첫 화면 알림 알약은 제거했다.
         권한 요청(Notification.requestPermission)은 '오늘의 변동' 화면의 [변동 알림 받기](#v2aPushBtn)를
         누른 그 제스처 안에서만 호출한다.
   조용히 실패하지 않는다 — 상태가 바뀌면 색·문구가 바로 바뀌고, 실패는 정확한 원인을 1줄로 보여 준다:
   - 대기: 테두리 알약 ([변동 알림 받기])
   - 처리 중: 비활성 + '설정 중...' + 회전 스피너
   - 켜짐: 테라코타 채움 + 흰 글자 [알림 켜짐 · 끄기] + 토스트 '오늘의 변동 알림을 켰어요'
   - 실패·권한 거부·미지원: 1줄 안내(빨강/주황) + 같은 문구를 토스트로
     · 알림 권한이 차단돼 있어요 · 브라우저 사이트 설정에서 알림을 허용해 주세요
     · 알림 권한 허용을 눌러야 켤 수 있어요  (권한 팝업을 닫았을 때)
     · 서버 저장에 실패했어요 (503)  ·  알림 구독에 실패했어요 (AbortError)  ·  알림 서비스를 불러오지 못했어요
     · 홈 화면에 앱 추가 후 켤 수 있어요 (iOS Safari 미설치) · 홈 화면에 앱을 추가한 브라우저에서 알림을 켤 수 있어요
   · 응답 지연: 단계별 타임아웃(sw 8초 · getsub 5초 · subscribe 10초 · 서버 저장 10초) + 20초 강제 워치독이
     어느 단계에서 멈춰도 '설정 중...' 잠김을 반드시 풀고 지금 단계(phase)를 1줄로 알린다 */
var V2A_PUSH = {
  ready: false, loading: false, busy: false, runId: 0,
  mode: "checking", // checking | supported | unsupported | unconfigured | denied | sw_error
  subscribed: false, configured: false, publicKey: "", note: "", noteKind: "", reg: null, sub: null
};
var V2A_PUSH_NOTE = {
  denied: "알림 권한이 차단돼 있어요 · 브라우저 사이트 설정에서 알림을 허용해 주세요",
  ios: "홈 화면에 앱 추가 후 알림을 켤 수 있어요",
  unsupported: "홈 화면에 앱을 추가한 브라우저에서 알림을 켤 수 있어요",
  unconfigured: "알림 준비 중이에요",
  sw_error: "알림 서비스를 불러오지 못했어요 · 잠시 후 다시 시도해 주세요",
  dismissed: "알림 권한 허용을 눌러야 켤 수 있어요",
  checking: "알림을 준비하고 있어요 · 잠시 후 다시 눌러 주세요",
  sw_timeout: "서비스워커 준비가 늦어졌어요 · 새로고침 후 다시 눌러 주세요",
  sub_timeout: "브라우저 알림 서버 응답이 지연돼요 (push) · 다시 눌러 주세요",
  api_timeout: "서버 저장 응답이 늦어졌어요 · 다시 눌러 주세요",
  perm_watchdog: "알림 권한 응답을 기다리다 멈췄어요 (perm) · 다시 눌러 주세요"
};
function v2aPushEl(id) { try { return document.getElementById(id); } catch (e) { return null; } }
function v2aPushIosInstallNeeded() {
  try { return (typeof isIosDevice === "function" && isIosDevice() && !(typeof isStandaloneApp === "function" && isStandaloneApp())); } catch (e) { return false; }
}
function v2aPushSupportedEnv() {
  if (typeof navigator === "undefined" || typeof window === "undefined") return false;
  if (!("serviceWorker" in navigator) || !("PushManager" in window) || !("Notification" in window)) return false;
  if (v2aPushIosInstallNeeded()) return false;
  try { if (typeof isInAppBrowser === "function" && isInAppBrowser()) return false; } catch (e) {}
  return true;
}
function v2aPushTimeout(promise, ms, code) {
  return new Promise(function (resolve, reject) {
    var done = false;
    var t = setTimeout(function () {
      if (!done) {
        done = true;
        var e = new Error(code || "timeout");
        e.code = code || "timeout";
        reject(e);
      }
    }, ms);
    Promise.resolve(promise).then(function (v) { if (!done) { done = true; clearTimeout(t); resolve(v); } },
      function (e) { if (!done) { done = true; clearTimeout(t); reject(e); } });
  });
}
function v2aPushAbort() {
  try { if (typeof AbortController === "function") return new AbortController(); } catch (e) {}
  return null;
}
function v2aPushErrName(err) {
  if (!err) return "error";
  if (err.code) return String(err.code);
  var nm = err.name ? String(err.name) : "";
  if (nm && nm !== "Error") return nm;
  if (err.message) return String(err.message);
  return nm || "error";
}
function v2aPushErrMsg(phase, err) {
  var code = (err && err.code) ? String(err.code) : "";
  if (code === "sw_timeout") return V2A_PUSH_NOTE.sw_timeout;
  if (code === "sub_timeout") return V2A_PUSH_NOTE.sub_timeout;
  if (code === "api_timeout") return V2A_PUSH_NOTE.api_timeout;
  if (err && err.pushCode) return "서버 저장에 실패했어요 (" + err.pushCode + ")";
  if (err && err.message === "no_keys") return "알림 구독 정보를 읽지 못했어요 (no_keys)";
  var nm = v2aPushErrName(err);
  if (phase === "save") return "서버 저장에 실패했어요 (save / " + nm + ")";
  if (phase === "sw") return "서비스워커 준비에 실패했어요 (sw / " + nm + ")";
  if (phase === "perm") return "알림 설정을 준비하지 못했어요 (perm / " + nm + ")";
  return "알림 구독에 실패했어요 (sub / " + nm + ")";
}
function v2aPushUrlB64ToU8(b64) {
  var s = String(b64 || "").replace(/-/g, "+").replace(/_/g, "/");
  while (s.length % 4) s += "=";
  var raw = atob(s);
  var out = new Uint8Array(raw.length);
  for (var i = 0; i < raw.length; i++) out[i] = raw.charCodeAt(i);
  return out;
}
function v2aPushKeyB64(buf) {
  if (!buf) return "";
  var u = new Uint8Array(buf);
  var bin = "";
  for (var i = 0; i < u.length; i++) bin += String.fromCharCode(u[i]);
  return btoa(bin).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}
function v2aPushSubKeys(sub) {
  try {
    if (sub && typeof sub.toJSON === "function") {
      var j = sub.toJSON();
      if (j && j.keys && j.keys.p256dh && j.keys.auth) return { p256dh: j.keys.p256dh, auth: j.keys.auth };
    }
  } catch (e) {}
  try {
    var p = v2aPushKeyB64(sub.getKey("p256dh"));
    var a = v2aPushKeyB64(sub.getKey("auth"));
    if (p && a) return { p256dh: p, auth: a };
  } catch (e2) {}
  return null;
}
function v2aPushToast(msg, isErr) {
  try { if (typeof showAppToast === "function") showAppToast(msg, isErr ? "err" : ""); } catch (e) {}
}
function v2aPushRender() {
  var st = V2A_PUSH;
  var supported = (st.mode === "supported");
  // ① '오늘의 변동' 화면 안 토글 (#v2aPushBox)
  var box = v2aPushEl("v2aPushBox");
  if (box) {
    var btn = v2aPushEl("v2aPushBtn");
    var hint = v2aPushEl("v2aPushHint");
    var note = v2aPushEl("v2aPushNote");
    if (st.mode === "checking") {
      box.hidden = true;
    } else {
      box.hidden = false;
      if (btn) {
        btn.hidden = !supported;
        if (supported) {
          btn.textContent = st.busy ? "설정 중..." : (st.subscribed ? "알림 켜짐 · 끄기" : "변동 알림 받기");
          btn.setAttribute("aria-pressed", st.subscribed ? "true" : "false");
          if (btn.classList) {
            btn.classList.toggle("on", !!st.subscribed && !st.busy);
            btn.classList.toggle("is-busy", !!st.busy);
          }
          btn.disabled = !!st.busy;
        }
      }
      if (hint) hint.hidden = !(supported && !st.note);
      if (note) {
        note.textContent = st.note || "";
        note.hidden = !st.note;
        if (note.classList) note.classList.toggle("to-ok", st.noteKind === "ok");
      }
    }
  }
}
function v2aPushInit(force) {
  var st = V2A_PUSH;
  if (force) { st.ready = false; st.loading = false; }
  if (st.ready || st.loading) { v2aPushRender(); return; }
  if (!v2aPushSupportedEnv()) {
    st.mode = "unsupported";
    st.subscribed = false;
    st.note = v2aPushIosInstallNeeded() ? V2A_PUSH_NOTE.ios : V2A_PUSH_NOTE.unsupported;
    st.noteKind = "err";
    st.ready = true;
    v2aPushRender();
    return;
  }
  st.mode = "checking";
  st.loading = true;
  v2aPushRender();
  if (typeof fetch !== "function") {
    st.loading = false; st.ready = true; st.mode = "unconfigured"; st.note = V2A_PUSH_NOTE.unconfigured; st.noteKind = "err"; v2aPushRender(); return;
  }
  fetch("/api/push/config", { credentials: "same-origin", headers: { accept: "application/json" } })
    .then(function (res) { if (!res || !res.ok) throw new Error("bad_status"); return res.json(); })
    .then(function (cfg) {
      st.loading = false;
      st.configured = !!(cfg && cfg.enabled && typeof cfg.publicKey === "string" && cfg.publicKey);
      st.publicKey = st.configured ? cfg.publicKey : "";
      if (!st.configured) { st.mode = "unconfigured"; st.note = V2A_PUSH_NOTE.unconfigured; st.noteKind = "err"; st.ready = true; v2aPushRender(); return null; }
      st.configOk = true;
      var perm = "default";
      try { perm = Notification.permission || "default"; } catch (e) { perm = "default"; }
      if (perm === "denied") {
        st.mode = "denied"; st.note = V2A_PUSH_NOTE.denied; st.noteKind = "err";
        st.ready = true; v2aPushRender(); return null;
      }
      // 서비스 워커가 아직 없으면 한 번 더 등록을 시도하고, 준비를 넉넉히(12초) 기다린다.
      // 예전엔 5초 타임아웃을 '알림 준비 중(서버 미설정)'으로 잘못 표시하고 그 세션 동안 다시 시도하지 못했다.
      try { if (navigator.serviceWorker && typeof navigator.serviceWorker.register === "function") { navigator.serviceWorker.register("/sw.js").catch(function () {}); } } catch (eReg) {}
      if (!navigator.serviceWorker || !navigator.serviceWorker.ready) throw new Error("no_sw_ready");
      return v2aPushTimeout(navigator.serviceWorker.ready, 12000).then(function (reg) {
        st.reg = reg;
        return reg.pushManager.getSubscription().then(function (sub) { st.sub = sub || null; st.subscribed = !!sub; })
          .catch(function () { st.sub = null; st.subscribed = false; });
      }).then(function () {
        st.mode = "supported"; st.ready = true; st.note = ""; st.noteKind = "";
        v2aPushRender();
      });
    })
    .catch(function (err) {
      st.loading = false; st.ready = true;
      if (st.mode === "checking") {
        var isSw = !!st.configOk || !!(err && (err.message === "timeout" || err.message === "no_sw_ready"));
        st.mode = isSw ? "sw_error" : "unconfigured";
        st.note = isSw ? V2A_PUSH_NOTE.sw_error : V2A_PUSH_NOTE.unconfigured;
        st.noteKind = "err";
      }
      v2aPushRender();
    });
}
function v2aPushRefresh() {
  var st = V2A_PUSH;
  if (!st.ready || st.busy) return;
  // 권한이 막혀 있던 상태에서 사용자가 브라우저 설정에서 알림을 허용하면 다시 초기화한다
  if (st.mode === "denied") {
    try { if ((Notification.permission || "default") !== "denied") v2aPushInit(true); } catch (e0) {}
    return;
  }
  if (st.mode !== "supported") return;
  try {
    var perm = Notification.permission || "default";
    if (perm === "denied") {
      st.mode = "denied"; st.subscribed = false; st.note = V2A_PUSH_NOTE.denied; st.noteKind = "err";
      v2aPushRender(); return;
    }
  } catch (e) { return; }
  if (!st.reg || !st.reg.pushManager || !st.reg.pushManager.getSubscription) return;
  try {
    st.reg.pushManager.getSubscription().then(function (sub) {
      var on = !!sub;
      if (on !== st.subscribed) { st.sub = sub || null; st.subscribed = on; v2aPushRender(); }
    }).catch(function () {});
  } catch (e2) {}
}
function v2aPushToggle() {
  var st = V2A_PUSH;
  if (st.busy) return;
  if (st.mode !== "supported") {
    v2aPushToast(st.note || V2A_PUSH_NOTE.unsupported, true);
    return;
  }
  if (st.subscribed) { v2aPushOff(); return; }
  st.busy = true; st.note = ""; st.noteKind = ""; v2aPushRender();
  var runId = (st.runId = (st.runId || 0) + 1);
  var createdSub = null;
  var phase = "perm";
  var finished = false;
  function isStale() { return finished || st.runId !== runId; }
  function finish(msg, kind, toastMsg) {
    if (finished) return false;
    finished = true;
    try { clearTimeout(hardT); } catch (e0) {}
    st.busy = false;
    if (msg !== undefined && msg !== null) { st.note = msg; st.noteKind = kind || ""; }
    v2aPushRender();
    if (toastMsg) v2aPushToast(toastMsg, kind === "err");
    return true;
  }
  function watchdogMsg() {
    if (phase === "sw") return V2A_PUSH_NOTE.sw_timeout;
    if (phase === "sub") return V2A_PUSH_NOTE.sub_timeout;
    if (phase === "save") return V2A_PUSH_NOTE.api_timeout;
    return V2A_PUSH_NOTE.perm_watchdog;
  }
  // 20초 강제 안전망 — 어느 단계에서든 응답이 없으면 '설정 중...' 잠김을 반드시 풀고 현재 phase를 알린다.
  var hardT = setTimeout(function () {
    if (isStale()) return;
    var wmsg = watchdogMsg();
    st.sub = null; st.subscribed = false;
    finish(wmsg, "err", wmsg);
    try { if (createdSub && typeof createdSub.unsubscribe === "function") { Promise.resolve(createdSub.unsubscribe()).catch(function () {}); } } catch (e1) {}
  }, 20000);
  // 이미 허용(granted)된 상태면 requestPermission 을 부르지 않고 바로 통과한다.
  // 일부 안드로이드 WebAPK·삼성인터넷은 이미 허용돼 있어도 requestPermission 프러미스가 resolve 되지 않고 멈춘다.
  var curPerm = "default";
  try { curPerm = (typeof Notification !== "undefined" && Notification.permission) ? Notification.permission : "default"; } catch (eCur) { curPerm = "default"; }
  if (curPerm === "denied") {
    st.mode = "denied"; st.subscribed = false;
    finish(V2A_PUSH_NOTE.denied, "err", V2A_PUSH_NOTE.denied);
    return;
  }
  var permP;
  if (curPerm === "granted") {
    permP = Promise.resolve("granted");
  } else {
    // 구형/특수 브라우저는 requestPermission(cb) 콜백만 부르고 Promise 를 돌려주지 않는다 → 콜백·Promise 둘 다 받되 한 번만 처리
    permP = new Promise(function (resolve) {
      var settled = false;
      function done(p) { if (settled) return; settled = true; resolve(p || "default"); }
      try {
        var ret = Notification.requestPermission(function (p) { done(p); });
        if (ret && typeof ret.then === "function") ret.then(done, function () { done("default"); });
        else if (typeof ret === "string") done(ret);
      } catch (eReq) { done("default"); }
    });
  }
  permP.then(function (perm) {
    if (isStale()) return null;
    if (perm !== "granted") {
      st.subscribed = false;
      if (perm === "denied") {
        st.mode = "denied";
        finish(V2A_PUSH_NOTE.denied, "err", V2A_PUSH_NOTE.denied);
      } else {
        finish(V2A_PUSH_NOTE.dismissed, "err", V2A_PUSH_NOTE.dismissed);
      }
      return null;
    }
    var keyArr = v2aPushUrlB64ToU8(st.publicKey);
    var regP = st.reg ? Promise.resolve(st.reg) : navigator.serviceWorker.ready;
    phase = "sw";
    return v2aPushTimeout(regP, 8000, "sw_timeout").then(function (reg) {
      if (isStale()) return null;
      st.reg = reg;
      phase = "sub";
      var getP;
      try { getP = reg.pushManager.getSubscription(); } catch (eGet) { getP = Promise.reject(eGet); }
      return v2aPushTimeout(getP, 5000, "getsub_timeout").then(function (existing) {
        if (isStale()) return null;
        if (existing) return existing;
        var subP;
        try { subP = reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: keyArr }); } catch (eSub) { subP = Promise.reject(eSub); }
        return v2aPushTimeout(subP, 10000, "sub_timeout");
      });
    }).then(function (sub) {
      if (isStale() || !sub) return null;
      createdSub = sub;
      var keys = v2aPushSubKeys(sub);
      if (!keys) throw new Error("no_keys");
      phase = "save";
      var ctrl = v2aPushAbort();
      var opts = {
        method: "POST", credentials: "same-origin",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ endpoint: sub.endpoint, keys: keys })
      };
      if (ctrl) opts.signal = ctrl.signal;
      return v2aPushTimeout(fetch("/api/push/subscribe", opts), 10000, "api_timeout").then(function (res) {
        if (isStale()) return null;
        if (!res || !res.ok) {
          var eSave = new Error("save_failed");
          eSave.pushCode = (res && res.status) ? String(res.status) : "error";
          throw eSave;
        }
        st.sub = sub; st.subscribed = true;
        finish("오늘의 변동 알림을 켰어요 · 새 변동이 생긴 날 아침에만 보내요", "ok", null);
        v2aPushToast("오늘의 변동 알림을 켰어요", false);
      }).catch(function (eSaveErr) {
        try { if (ctrl) ctrl.abort(); } catch (eAbort) {}
        throw eSaveErr;
      });
    }).catch(function (err) {
      if (isStale()) return;
      st.sub = null; st.subscribed = false;
      var emsg = v2aPushErrMsg(phase, err);
      finish(emsg, "err", emsg);
      try { if (createdSub && typeof createdSub.unsubscribe === "function") { Promise.resolve(createdSub.unsubscribe()).catch(function () {}); } } catch (e) {}
    });
  }).catch(function (err) {
    if (isStale()) return;
    var emsg2 = v2aPushErrMsg(phase, err);
    finish(emsg2, "err", emsg2);
  });
}
function v2aPushOff() {
  var st = V2A_PUSH;
  st.busy = true; st.note = ""; st.noteKind = ""; v2aPushRender();
  var sub = st.sub;
  var endpoint = (sub && sub.endpoint) || "";
  function done(msg) {
    st.busy = false; st.sub = null; st.subscribed = false; st.note = msg; st.noteKind = "";
    v2aPushRender();
    v2aPushToast(msg, false);
  }
  var unsub = Promise.resolve(true);
  try { if (sub && typeof sub.unsubscribe === "function") unsub = Promise.resolve(sub.unsubscribe()).catch(function () { return false; }); } catch (e) {}
  v2aPushTimeout(unsub, 5000, "unsub_timeout").catch(function () { return false; }).then(function () {
    if (!endpoint || typeof fetch !== "function") { done("변동 알림을 껐어요."); return null; }
    var ctrl = v2aPushAbort();
    var opts = {
      method: "DELETE", credentials: "same-origin",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ endpoint: endpoint })
    };
    if (ctrl) opts.signal = ctrl.signal;
    var fp;
    try { fp = fetch("/api/push/subscribe", opts); } catch (eF) { done("변동 알림을 껐어요."); return null; }
    return v2aPushTimeout(fp, 10000, "api_timeout").then(function () { done("변동 알림을 껐어요."); })
      .catch(function () { try { if (ctrl) ctrl.abort(); } catch (eA) {} done("변동 알림을 껐어요."); });
  });
}

/* ── 46행: 부동산 뉴스 전용 화면 — dist/news.json (매일 08:20 KST 자동 수집: scripts/fetch_news.py) ──
   카테고리 칩(전체·금리·대출·정책·규제·청약·공급·시세·전세) · 기사 카드(배지·언론사·시각·제목 새 탭·내 통장 체크 1줄·내부 화면 링크)
   · 직노20 심층 분석(블로그 최신 2건) · 내 조건 다시 판정하기 → input 뷰. 로드 실패·빈 목록은 안내 문구로 깔끔하게 대체. */
var V2A_NEWS_CAT = "all";
var V2A_NEWS_CATS = ["all", "rate", "policy", "supply", "price"];
var V2A_NEWS_CAT_LABEL = { all: "전체", rate: "금리·대출", policy: "정책·규제", supply: "청약·공급", price: "시세·전세" };
var V2A_NEWS_ACT_VIEWS = ["buy", "survive", "input", "card"];
var __v2aNews = { state: "idle", data: null }; // idle | loading | ready | error
function v2aNewsSafeUrl(u) { u = String(u == null ? "" : u); return /^https?:\/\//i.test(u) ? u : ""; }
function v2aNewsPad(n) { return (n < 10 ? "0" : "") + n; }
function v2aNewsKstLabel(iso) {
  var d = new Date(String(iso || ""));
  if (isNaN(d.getTime())) return "";
  var k = new Date(d.getTime() + 9 * 3600 * 1000);
  return (k.getUTCMonth() + 1) + "월 " + k.getUTCDate() + "일 " + v2aNewsPad(k.getUTCHours()) + ":" + v2aNewsPad(k.getUTCMinutes()) + " KST 갱신";
}
function v2aNewsRelTime(iso) {
  var d = new Date(String(iso || ""));
  if (isNaN(d.getTime())) return "";
  var now = new Date();
  var diff = Math.floor((now.getTime() - d.getTime()) / 60000);
  if (diff < 0) diff = 0;
  if (diff < 60) return "방금 전";
  if (diff < 60 * 24) return Math.floor(diff / 60) + "시간 전";
  if (diff < 60 * 48) return "어제";
  var k = new Date(d.getTime() + 9 * 3600 * 1000);
  return (k.getUTCMonth() + 1) + "/" + k.getUTCDate();
}
function v2aNewsCatLabel(key) { return V2A_NEWS_CAT_LABEL[key] || ""; }
function v2aNewsItems(cat) {
  var data = __v2aNews.data || {};
  var list = Array.isArray(data.items) ? data.items : [];
  if (!cat || cat === "all") return list.slice();
  var out = [];
  for (var i = 0; i < list.length; i++) { if (list[i] && list[i].category === cat) out.push(list[i]); }
  return out;
}
function v2aNewsLoad(force) {
  if (__v2aNews.state === "loading") return;
  if (__v2aNews.state === "ready" && !force) { if (V2A_VIEW === "news") v2aRenderNews(); return; }
  __v2aNews.state = "loading";
  if (V2A_VIEW === "news") v2aRenderNews();
  try {
    if (typeof fetch !== "function") throw new Error("no_fetch");
    fetch("/news.json", { cache: "no-store" })
      .then(function(res) { if (!res || !res.ok) throw new Error("bad_status"); return res.json(); })
      .then(function(data) { v2aNewsApply(data); })
      .catch(function() { v2aNewsFail(); });
  } catch (e) { v2aNewsFail(); }
}
function v2aNewsApply(data) {
  if (!data || !Array.isArray(data.items)) { v2aNewsFail(); return; }
  __v2aNews.data = data;
  __v2aNews.state = "ready";
  if (V2A_VIEW === "news") v2aRenderNews();
}
function v2aNewsFail() {
  __v2aNews.state = "error";
  if (V2A_VIEW === "news") v2aRenderNews();
}
function v2aNewsReload() { __v2aNews.state = "idle"; v2aNewsLoad(true); }
function v2aNewsCat(cat) {
  if (V2A_NEWS_CATS.indexOf(cat) === -1) cat = "all";
  V2A_NEWS_CAT = cat;
  if (V2A_VIEW === "news") v2aRenderNews();
  try { if (typeof window !== "undefined" && window.scrollTo) window.scrollTo(0, 0); } catch (e) {}
}
function v2aNewsChipSync() {
  for (var i = 0; i < V2A_NEWS_CATS.length; i++) {
    var k = V2A_NEWS_CATS[i];
    var el = document.getElementById("v2aNewsChip-" + k);
    if (!el || !el.classList) continue;
    var on = (k === V2A_NEWS_CAT);
    if (el.classList.toggle) el.classList.toggle("on", on);
    else if (on) el.classList.add("on");
    else el.classList.remove("on");
    try { el.setAttribute("aria-pressed", on ? "true" : "false"); } catch (e) {}
  }
}
function v2aNewsCardHtml(it) {
  if (!it) return "";
  var cat = String(it.category || "");
  var badge = v2aEsc(String(it.categoryLabel || v2aNewsCatLabel(cat) || "뉴스"));
  var src = v2aEsc(String(it.source || ""));
  var rel = v2aEsc(v2aNewsRelTime(it.publishedAt));
  var title = v2aEsc(String(it.title || ""));
  var url = v2aNewsSafeUrl(it.url);
  var titleHtml = url
    ? '<a class="v2a-nc-title" href="' + v2aEsc(url) + '" target="_blank" rel="noopener noreferrer">' + title + '</a>'
    : '<span class="v2a-nc-title">' + title + '</span>';
  var check = v2aEsc(String(it.check || ""));
  var view = String(it.actionView || "input");
  if (V2A_NEWS_ACT_VIEWS.indexOf(view) === -1) view = "input";
  var act = v2aEsc(String(it.actionLabel || "내 조건 다시 판정하기 →"));
  var out = [];
  out.push('<article class="v2a-ncard" data-nws-cat="' + v2aEsc(cat) + '">');
  out.push('<div class="v2a-nc-top"><span class="v2a-nc-badge v2a-nc-b-' + v2aEsc(cat) + '">' + badge + '</span><span class="v2a-nc-src">' + src + '</span><span class="v2a-nc-time">' + rel + '</span></div>');
  out.push(titleHtml);
  out.push('<div class="v2a-nc-check"><span class="v2a-nc-k">내 통장 체크</span><p class="v2a-nc-c">' + check + '</p><button type="button" class="v2a-nc-act" onclick="v2aOpenView(\'' + view + '\')">' + act + '</button></div>');
  out.push('</article>');
  return out.join("");
}
function v2aNewsBlogHtml(list) {
  if (!Array.isArray(list) || !list.length) return "";
  var out = ['<div class="v2a-nws-blog-h"><span class="v2a-nws-blog-k">직노20 심층 분석</span><span class="v2a-nws-blog-s">블로그 최신 부동산·대출 글</span></div>'];
  for (var i = 0; i < list.length; i++) {
    var b = list[i] || {};
    var url = v2aNewsSafeUrl(b.url);
    if (!url) continue;
    var rel = v2aNewsRelTime(b.publishedAt);
    var meta = [String(b.category || ""), rel].filter(Boolean).join(" · ");
    out.push('<a class="v2a-nws-bcard" href="' + v2aEsc(url) + '" target="_blank" rel="noopener noreferrer">' +
      '<b>' + v2aEsc(String(b.title || "")) + '</b><span>' + v2aEsc(meta) + '</span></a>');
  }
  return out.length > 1 ? out.join("") : "";
}
function v2aRenderNews() {
  var listEl = document.getElementById("v2aNewsList");
  var updEl = document.getElementById("v2aNewsUpdated");
  var metaEl = document.getElementById("v2aNewsMeta");
  var blogEl = document.getElementById("v2aNewsBlog");
  if (!listEl) return;
  v2aNewsChipSync();
  if (__v2aNews.state === "idle") { v2aNewsLoad(false); return; }
  if (__v2aNews.state === "loading") {
    if (updEl) updEl.textContent = "불러오는 중…";
    if (metaEl) metaEl.innerHTML = "";
    if (blogEl) { blogEl.hidden = true; blogEl.innerHTML = ""; }
    listEl.innerHTML = '<div class="v2a-loading">뉴스를 불러오는 중…</div>';
    return;
  }
  if (__v2aNews.state === "error") {
    if (updEl) updEl.textContent = "자동 수집 연결 안 됨";
    if (metaEl) metaEl.innerHTML = "";
    if (blogEl) { blogEl.hidden = true; blogEl.innerHTML = ""; }
    listEl.innerHTML = '<div class="v2a-nws-empty"><b>뉴스를 불러오지 못했어요</b><p>잠시 후 다시 열어 주세요. 잠깐 네트워크가 끊겼거나 자동 수집이 지연됐을 수 있어요.<br>뉴스가 없어도 판정·단지 기능은 그대로 쓸 수 있어요.</p><button type="button" class="v2a-nws-retry" onclick="v2aNewsReload()">다시 불러오기</button></div>';
    return;
  }
  var data = __v2aNews.data || {};
  var upd = v2aNewsKstLabel(data.updatedAt) || String(data.updatedAtLabel || "");
  if (updEl) updEl.textContent = upd || "갱신 시각 없음";
  var total = v2aNewsItems("all").length;
  if (!total) {
    if (metaEl) metaEl.innerHTML = "";
    var bh0 = v2aNewsBlogHtml(data.blog);
    if (blogEl) { blogEl.innerHTML = bh0; blogEl.hidden = !bh0; }
    listEl.innerHTML = '<div class="v2a-nws-empty"><b>오늘 올라온 부동산 뉴스가 아직 없어요</b><p>매일 08:20 KST에 새 뉴스를 자동으로 모아 와요. 조금 뒤 다시 열어 주세요.</p></div>';
    return;
  }
  var cat = V2A_NEWS_CAT;
  if (V2A_NEWS_CATS.indexOf(cat) === -1) cat = "all";
  var list = v2aNewsItems(cat);
  if (metaEl) metaEl.innerHTML = '<b>' + v2aEsc(v2aNewsCatLabel(cat)) + ' ' + list.length + '건</b> · 최신순 · 제목을 누르면 원문 새 탭';
  if (!list.length) {
    listEl.innerHTML = '<div class="v2a-nws-empty"><b>이 카테고리 뉴스가 없어요</b><p>다른 카테고리나 전체로 보면 오늘 뉴스가 있어요.</p><button type="button" class="v2a-nws-retry" onclick="v2aNewsCat(\'all\')">전체 뉴스 보기</button></div>';
  } else {
    var out = [];
    for (var i = 0; i < list.length; i++) out.push(v2aNewsCardHtml(list[i]));
    listEl.innerHTML = out.join("");
  }
  if (blogEl) {
    var bh = v2aNewsBlogHtml(data.blog);
    blogEl.innerHTML = bh;
    blogEl.hidden = !bh;
  }
}

/* ── 42행 화면 이동(상태 머신) · ← 홈 · 뒤로가기 ── */
function v2aRelocate(el, host) {
  if (!el || !host || !host.appendChild || !el.parentNode) return;
  if (!el.__v2aOrigin) el.__v2aOrigin = { parent: el.parentNode, next: el.nextSibling || null };
  host.appendChild(el);
}
function v2aRestore(el) {
  if (!el || !el.__v2aOrigin) return;
  var o = el.__v2aOrigin;
  el.__v2aOrigin = null;
  if (!o.parent) return;
  try {
    if (o.next && o.next.parentNode === o.parent) o.parent.insertBefore(el, o.next);
    else o.parent.appendChild(el);
  } catch (e) {}
}
function v2aRestoreRelocated(prev) {
  if (prev === "input") v2aRestore(document.getElementById("filterPanel"));
  if (prev === "card") {
    // #flexCard 원래 next 가 #flexShareBar 이므로 공유 바를 먼저 제자리(#ruleBanner 앞)로 돌린다
    v2aRestore(document.getElementById("flexShareBar"));
    v2aRestore(document.getElementById("flexCard"));
  }
}
function v2aPrepareInput() {
  var host = document.getElementById("v2aInputHost");
  var panel = document.getElementById("filterPanel");
  if (host && panel) v2aRelocate(panel, host);
  try { if (typeof renderAreaFilterUI === "function") renderAreaFilterUI(); } catch (eArea) {}
  try { if (typeof setFilterCollapsed === "function") setFilterCollapsed(false); } catch (e) {}
  try { if (typeof pristineLanding !== "undefined") pristineLanding = false; } catch (e) {}
  try { if (typeof renderRegionPicker === "function") renderRegionPicker(); } catch (e2) {}
}
function v2aPrepareCard() {
  var host = document.getElementById("v2aCardHost");
  var card = document.getElementById("flexCard");
  var bar = document.getElementById("flexShareBar");
  if (!host || !card) return;
  v2aRelocate(card, host);
  v2aRelocate(bar, host);
  try { if (typeof pristineLanding !== "undefined") pristineLanding = false; } catch (e) {}
}
// 저장 조건이 있으면 항상 저장 조건 기준으로 맞춘다(전용 화면의 숫자 = 저장한 내 조건)
function v2aApplySavedForView() {
  var sv = null; try { sv = getSavedCondition(); } catch (e) { sv = null; }
  if (!sv) return;
  if (typeof pristineLanding !== "undefined") pristineLanding = false;
  var cur = null; try { cur = currentCond(); } catch (e) { cur = null; }
  if (!cur || condKey(cur) !== condKey(sv.cond)) { try { applyCondToCurrent(sv.cond); } catch (e) {} }
}
function v2aSyncSubBar() {
  var t = document.getElementById("v2aSubTitle");
  var title = V2A_VIEW_TITLES[V2A_VIEW] || "내집컷";
  if (t) t.textContent = title;
  var act = document.getElementById("v2aSubAct");
  if (act) {
    var showAct = (V2A_VIEW === "buy" || V2A_VIEW === "survive" || V2A_VIEW === "watch");
    act.hidden = !showAct;
    if (showAct) act.textContent = (V2A_VIEW === "watch") ? "단지 검색" : "조건 수정";
  }
  var sb = document.getElementById("v2aSubSearch");
  if (sb) sb.hidden = !(V2A_VIEW === "buy" || V2A_VIEW === "survive");
}
function v2aSubAction() {
  if (V2A_VIEW === "buy" || V2A_VIEW === "survive") v2aOpenView("input");
  else if (V2A_VIEW === "watch") v2aOpenView("search");
}
function v2aHistoryEnter(view) {
  try {
    if (typeof window === "undefined" || !window.history) return;
    var h = window.history;
    var st = h.state;
    var ours = !!(st && st.v2aView);
    if (ours) { if (h.replaceState) h.replaceState({ v2aView: view }, ""); return; }
    if (h.pushState) h.pushState({ v2aView: view }, "");
  } catch (e) {}
}
function v2aResetScroll() {
  // 문서 스크롤(서브 화면)과 홈 스크롤 영역(#v2aHome .v2a-scroll — 첫 화면 아래 /list 링크 푸터)을 함께 맨 위로 되돌린다
  try { if (typeof window !== "undefined" && window.scrollTo) window.scrollTo(0, 0); } catch (e) {}
  try {
    if (typeof document !== "undefined" && typeof document.querySelector === "function") {
      var sc = document.querySelector("#v2aHome .v2a-scroll");
      if (sc) sc.scrollTop = 0;
    }
  } catch (e2) {}
}
function v2aSetView(view, opts) {
  opts = opts || {};
  var prev = V2A_VIEW;
  if (prev !== view) v2aRestoreRelocated(prev);
  V2A_VIEW = view;
  try { if (document.body && document.body.setAttribute) document.body.setAttribute("data-v2a-view", view); } catch (e) {}
  var sub = document.getElementById("v2aSub");
  if (sub) sub.hidden = (view === "home");
  if (view !== prev) {
    if (view === "buy") { V2A_BUY_DETAIL = false; V2A_BUY_REGION = "ALL"; V2A_BUY_LIMIT = 20; }
    if (view === "survive") { V2A_SURVIVE_BAND = "ALL"; V2A_SURV_LIMIT = 20; }
    if (view === "search") { V2A_SEARCH_LIMIT = 20; }
    if (view === "changes") { V2A_CHG_FILTER = "ALL"; V2A_CHG_LIMIT = 20; }
    if (view === "news") { V2A_NEWS_CAT = "all"; }
    if (view === "input") v2aPrepareInput();
    if (view === "card") v2aPrepareCard();
    if (view !== "home" && view !== "rank") v2aApplySavedForView();
  }
  // [내집 순위] 공유 URL(?rank=<cid>) 동기화 — 순위 화면을 떠나면 rank 파라미터를 지우고, 순위 화면이면 현재 단지를 유지한다
  if (view === "rank") v2aRankUrlSync(V2A_RANK_CID);
  else if (prev === "rank") v2aRankUrlSync(null);
  v2aSyncSubBar();
  if (!opts.noScroll) v2aResetScroll();
  if (view !== "home") v2aRenderView(view);
  else if (prev !== "home") v2aRender();
  if (view === "search") {
    try { setTimeout(function() { var inp = document.getElementById("v2aSearchInput"); if (inp && inp.focus) inp.focus(); }, 60); } catch (e) {}
  }
}
function v2aOpenView(view, opts) {
  opts = opts || {};
  if (!V2A_ON) return;
  if (view === "signal") { /* 66행: 전국 시·도 신호등 지도 */ }
  else if (view !== "news" && ["buy", "survive", "input", "card", "search", "watch", "feedback", "rank"].indexOf(view) === -1 && view !== "changes") view = "home";
  if (view === "home") { v2aGoHome(); return; }
  if (!opts.fromPop) v2aHistoryEnter(view);
  v2aSetView(view, opts);
}
function v2aGoHome() {
  if (V2A_VIEW === "home") { v2aRender(); return; }
  var st = null;
  try { st = (typeof window !== "undefined" && window.history) ? window.history.state : null; } catch (e) { st = null; }
  if (st && st.v2aView && typeof window.history.back === "function") { try { window.history.back(); return; } catch (e) {} }
  v2aSetView("home");
}
function v2aOnPopState(e) {
  if (!V2A_ON) return;
  var st = e ? e.state : null;
  if (!st) { try { st = (typeof window !== "undefined" && window.history) ? window.history.state : null; } catch (e2) { st = null; } }
  var v = (st && st.v2aView && V2A_VIEW_TITLES[st.v2aView]) ? st.v2aView : "home";
  v2aSetView(v, { fromPop: true });
}
function v2aBuyRegion(key) {
  if (!key || !(key === "ALL" || V2A_REGION_LABEL[key])) key = "ALL";
  V2A_BUY_REGION = key;
  V2A_BUY_DETAIL = true;
  V2A_BUY_LIMIT = 20;
  v2aRenderView("buy");
  try { if (typeof window !== "undefined" && window.scrollTo) window.scrollTo(0, 0); } catch (e) {}
}
function v2aBuyBack() {
  V2A_BUY_DETAIL = false;
  v2aRenderView("buy");
  try { if (typeof window !== "undefined" && window.scrollTo) window.scrollTo(0, 0); } catch (e) {}
}
function v2aSurviveBand(band) {
  if (band !== "safe" && band !== "warn" && band !== "risk") band = "ALL";
  V2A_SURVIVE_BAND = band;
  V2A_SURV_LIMIT = 20;
  v2aRenderView("survive");
}
function v2aMore(which) {
  if (which === "buy") { V2A_BUY_LIMIT += 20; v2aRenderView("buy"); }
  else if (which === "survive") { V2A_SURV_LIMIT += 20; v2aRenderView("survive"); }
  else if (which === "search") { V2A_SEARCH_LIMIT += 20; v2aRenderView("search"); }
  else if (which === "changes") { V2A_CHG_LIMIT += 20; v2aRenderView("changes"); }
}
function v2aOpenRow(cid) {
  if (!cid) return;
  try { if (typeof openSheet === "function") openSheet(cid); } catch (e) {}
}
// 내 정보 입력 CTA: 기존 저장(saveMyCondition) + 기존 입력 완료 로직(collapseFilterPanel → input_complete 추적)을 그대로 실행
function v2aSaveInput() {
  var ok = false;
  try { ok = saveMyCondition(); } catch (e) { ok = false; }
  try { if (typeof collapseFilterPanel === "function") collapseFilterPanel(); } catch (e) {}
  if (ok) { try { v2aAuthAutoPush(); } catch (e2) {} v2aOpenView("home"); return; }
  v2aOpenView("survive");
}
function v2aScrollTo(el) {
  if (!el) return;
  try { el.scrollIntoView({ behavior: "smooth", block: "start" }); }
  catch (e) { try { el.scrollIntoView(true); } catch (e2) {} }
}
function v2aExitHome() {
  if (!V2A_ON) return;
  V2A_ON = false;
  if (V2A_VIEW !== "home") { v2aRestoreRelocated(V2A_VIEW); V2A_VIEW = "home"; }
  try { if (document.body && document.body.setAttribute) document.body.setAttribute("data-v2a-view", "home"); } catch (e) {}
  try {
    if (document.body && document.body.classList) {
      document.body.classList.remove("v2a-on");
      document.body.classList.remove("v2a-returning");
    }
  } catch (e) {}
  var sub = document.getElementById("v2aSub");
  if (sub) sub.hidden = true;
}
function v2aHomeBoot() {
  if (!(typeof document !== "undefined" && document.body && document.body.classList)) return;
  if (!document.getElementById("v2aHome")) return;
  if (!v2aShouldShow()) return;
  V2A_ON = true;
  document.body.classList.add("v2a-on");
  v2aSetView("home", { noScroll: true });
  v2aResetScroll();
  v2aInitUpdateChip();
  v2aRender();
  // 66행: 홈 1줄 신호등 바 — 빌드 스냅샷으로 먼저 그리고, 19호기 공개 JSON을 실시간으로 다시 받아 덮어쓴다
  try { v2aSignalBoot(); } catch (e) {}
  // 선택형 로그인 UI 확인은 부트 뒤 다음 틱에 — 첫 화면 그리기를 막지 않고, /api/auth/providers 가 configured일 때만 노출된다
  try { setTimeout(function() { try { v2aAuthInit(); } catch (e) {} }, 0); } catch (e) {}
  // 공유 직행 URL(?rank=<cid>): 홈을 거치지 않고 곧장 [내집 순위] 카드 화면을 연다
  try { v2aRankBootFromUrl(); } catch (eRank) {}
}
// 처음 방문 CTA · 내 정보: 전용 '내 정보 입력' 화면을 연다(기존 조건 입력 카드를 그대로 옮겨 온다)
function v2aOpenCondition() {
  v2aOpenView("input");
}
function v2aStart() {
  try { if (window.radarTrack) window.radarTrack("input_start", {}, true); } catch (e) {}
  v2aOpenView("input");
}
// CTA · 도크: 저장 조건(있으면)으로 전용 화면을 연다 (input_complete 가짜 기록 없음)
function v2aOpenResults(mode) {
  if (mode === "card") { v2aOpenView("card"); return; }
  v2aOpenView("survive");
}
function v2aDock(item) {
  if (item === "survive") { v2aOpenView("survive"); return; }
  if (item === "buy") { v2aOpenView("buy"); return; }
  if (item === "info") { v2aOpenView("input"); return; }
  if (item === "rc") {
    var sv = null; try { sv = getSavedCondition(); } catch (e) { sv = null; }
    if (sv) { v2aOpenView("card"); return; }
    showAppToast("현금·연봉을 넣으면 내 성적표 카드가 열려요");
    v2aOpenView("input");
  }
}
function v2aLink(kind) {
  if (kind === "copycond") {
    var sc = null; try { sc = getSavedCondition(); } catch (e) { sc = null; }
    if (!sc) return;
    shareOrCopyLink(buildConditionLinkForCond(sc.cond), "내집컷 · " + buildConditionSummaryBase(sc.cond));
    return;
  }
  if (kind === "bargain") {
    var sb = null; try { sb = getSavedCondition(); } catch (e) { sb = null; }
    v2aExitHome();
    if (typeof pristineLanding !== "undefined") pristineLanding = false;
    if (sb) applyCondToCurrent(sb.cond);
    try { setGoal("BARGAIN"); } catch (e) {}
    setFilterCollapsed(true);
    renderAll();
    setTimeout(function() {
      var t = document.getElementById("filterSummaryBar");
      if (t && t.classList && !t.classList.contains("show")) t = document.getElementById("listSection");
      v2aScrollTo(t || document.getElementById("listSection"));
    }, 90);
    return;
  }
  if (kind === "imjang") {
    v2aExitHome();
    var bar = document.getElementById("imjangQuickWrap"), qb = document.getElementById("imjangQuickBtn");
    if (bar && !bar.hidden && qb) { setTimeout(function() { v2aScrollTo(bar); try { qb.click(); } catch (e) {} }, 140); return; }
    try { setView("SEARCH"); } catch (e) {}
    showAppToast("단지를 열면 '이 집, 임장 준비하기'에서 현장 체크 10개를 볼 수 있어요");
    return;
  }
}
(function() {
  try {
    var sub = document.getElementById ? document.getElementById("v2aSub") : null;
    if (sub && sub.addEventListener) {
      sub.addEventListener("click", function(e) {
        var t = e && e.target && e.target.closest ? e.target.closest("[data-v2a-open]") : null;
        if (!t) return;
        var cid = t.getAttribute("data-v2a-open");
        if (cid) v2aOpenRow(cid);
      });
    }
  } catch (e) {}
  try {
    if (typeof window !== "undefined" && window.addEventListener) window.addEventListener("popstate", v2aOnPopState);
  } catch (e) {}
})();

/* ── 선택형 로그인(1단계): 카카오·구글 최소 수집 백업 — /api/auth/providers 가 configured일 때만 UI 노출(미설정·오프라인이면 그대로 숨김) ── */
var V2A_AUTH = { ready: false, shown: false, configured: false, kakao: false, google: false, loggedIn: false, provider: "", userKey: "", nickname: "", customNickname: "", busy: false, modal: false, confirmDelete: false };
var V2A_AUTH_SYNCED_KEY = "naejipcut_auth_synced";
function v2aAuthEsc(s) { return v2aEsc(s); }
function v2aAuthLabel(provider) { return provider === "kakao" ? "카카오" : (provider === "google" ? "구글" : ""); }
function v2aAuthEl(id) { try { return document.getElementById(id); } catch (e) { return null; } }
function v2aAuthSetHidden(id, hidden) { var el = v2aAuthEl(id); if (el) el.hidden = !!hidden; }
function v2aAuthToast(msg) { try { if (typeof showAppToast === "function") showAppToast(msg); } catch (e) {} }
function v2aAuthMsg(text) { var el = v2aAuthEl("v2aAuthMsg"); if (el) el.textContent = text || ""; }
function v2aAuthNick() { return V2A_AUTH.loggedIn ? String(V2A_AUTH.nickname || "").trim() : ""; }
function v2aAuthNickPrefix() { var n = v2aAuthNick(); return n ? (n + "님 기준") : "내 조건 기준"; }
function v2aAuthNickMsg(text, isErr) { var el = v2aAuthEl("v2aAuthNickMsg"); if (el) { el.textContent = text || ""; el.className = "v2a-authm-nick-fb" + (isErr ? " is-err" : ""); } }

function v2aAuthInit() {
  if (V2A_AUTH.ready) return;
  if (typeof fetch !== "function") return;
  V2A_AUTH.ready = true;
  var authFlag = "";
  var errFlag = "";
  try {
    var params = new URLSearchParams(location.search);
    authFlag = String(params.get("auth") || "");
    errFlag = String(params.get("auth_error") || "");
    if (authFlag || errFlag) {
      var clean = location.pathname + (location.hash || "");
      if (window.history && window.history.replaceState) window.history.replaceState(window.history.state, "", clean);
    }
  } catch (e) {}
  if (errFlag) v2aAuthToast("로그인에 실패했어요. 잠시 후 다시 시도해 주세요");
  fetch("/api/auth/providers", { credentials: "same-origin", headers: { accept: "application/json" } })
    .then(function(res) { if (!res || !res.ok) throw new Error("bad_status"); return res.json(); })
    .then(function(info) {
      V2A_AUTH.kakao = !!(info && info.kakao);
      V2A_AUTH.google = !!(info && info.google);
      V2A_AUTH.configured = !!(info && info.configured && (V2A_AUTH.kakao || V2A_AUTH.google));
      if (!V2A_AUTH.configured) { v2aAuthShow(false); return null; }
      v2aAuthShow(true);
      v2aAuthRender();
      return v2aAuthWhoAmI(authFlag === "ok");
    })
    .catch(function() { v2aAuthShow(false); });
}
function v2aAuthShow(on) {
  V2A_AUTH.shown = !!on;
  v2aAuthSetHidden("v2aAuthBox", !on);
  v2aAuthSetHidden("v2aAuthBarChanges", !on);
  v2aAuthSetHidden("v2aAuthBarWatch", !on);
  v2aAuthSetHidden("v2aAuthTop", !on);
  try { if (document.body && document.body.classList) document.body.classList.toggle("v2a-auth-ready", !!on); } catch (e) {}
  if (!on) { V2A_AUTH.modal = false; v2aAuthSetHidden("v2aAuthModal", true); }
  v2aAuthRenderTop();
}
// 첫 화면 상단 계정 아이콘: 비로그인=사람 아이콘+계정, 로그인=제공자(카카오 노랑 · 구글 파랑) 점 배지 + 닉네임이 있으면 '계정' 대신 닉네임
function v2aAuthRenderTop() {
  var top = v2aAuthEl("v2aAuthTop");
  if (!top) return;
  var on = !!V2A_AUTH.loggedIn;
  var prov = on ? String(V2A_AUTH.provider || "") : "";
  var known = (prov === "kakao" || prov === "google");
  var nick = v2aAuthNick();
  top.className = "v2a-auth-top" + (on ? " is-on" : "") + (known ? " is-" + prov : "") + (nick ? " has-nick" : "");
  var state = on ? (known ? prov : "on") : "off";
  try {
    top.setAttribute("data-auth", state);
    top.setAttribute("aria-label", on ? ((nick ? nick + " · " : "") + (v2aAuthLabel(prov) || "계정") + " 연결됨 · 계정 관리") : "계정 연동 · 카카오·구글 로그인");
  } catch (e) {}
  var lb = v2aAuthEl("v2aAuthTopLb");
  if (lb) lb.textContent = nick || "계정";
  var dot = v2aAuthEl("v2aAuthTopDot");
  if (dot) dot.hidden = !on;
}
// 닉네임이 바뀌면 재방문 히어로 아이브로우('{닉네임}님 기준 · …')와 열려 있는 서브 화면 문구를 다시 맞춘다.
function v2aAuthRefreshLabels() {
  var nick = v2aAuthNick();
  if (V2A_AUTH._nickShown === nick) return;
  V2A_AUTH._nickShown = nick;
  var upd = v2aAuthEl("v2aUpdTxt");
  if (upd && typeof v2aUpdLabel === "function") upd.textContent = v2aUpdLabel();
  try {
    if (typeof V2A_ON !== "undefined" && V2A_ON && typeof V2A_VIEW !== "undefined" && V2A_VIEW && V2A_VIEW !== "home" && typeof v2aRenderView === "function") v2aRenderView(V2A_VIEW);
  } catch (e) {}
}
function v2aAuthWhoAmI(justLoggedIn) {
  return fetch("/api/auth/me", { credentials: "same-origin", headers: { accept: "application/json" } })
    .then(function(res) { if (!res || !res.ok) throw new Error("bad_status"); return res.json(); })
    .then(function(me) {
      if (me && me.loggedIn) {
        V2A_AUTH.loggedIn = true;
        V2A_AUTH.provider = String(me.provider || "");
        V2A_AUTH.userKey = String(me.userKey || "");
        V2A_AUTH.nickname = String(me.nickname || "");
        V2A_AUTH.customNickname = String(me.customNickname || "");
        v2aAuthRender();
        var lastKey = "";
        try { lastKey = localStorage.getItem(V2A_AUTH_SYNCED_KEY) || ""; } catch (e) {}
        if (justLoggedIn || lastKey !== V2A_AUTH.userKey) return v2aAuthInitialSync(justLoggedIn);
      } else {
        V2A_AUTH.loggedIn = false; V2A_AUTH.provider = ""; V2A_AUTH.userKey = ""; V2A_AUTH.nickname = ""; V2A_AUTH.customNickname = "";
        v2aAuthRender();
      }
      return null;
    })
    .catch(function() { V2A_AUTH.loggedIn = false; V2A_AUTH.nickname = ""; V2A_AUTH.customNickname = ""; v2aAuthRender(); });
}
function v2aAuthRender() {
  var box = v2aAuthEl("v2aAuthBox");
  if (box) {
    if (V2A_AUTH.loggedIn) {
      box.innerHTML = '<div class="v2a-authbox-hd"><b>' + v2aAuthEsc(v2aAuthLabel(V2A_AUTH.provider)) + ' 연결됨</b><span>조건·관심 단지·임장 기록을 이 계정에 백업했어요</span></div>' +
        '<button type="button" class="v2a-authbox-btn" onclick="v2aAuthOpen()">지금 백업 · 불러오기 · 관리</button>';
    } else {
      box.innerHTML = '<div class="v2a-authbox-hd"><b>다른 기기에서도 이어보기 · 백업</b><span>같은 이메일이면 카카오·구글을 하나로 연결해요 · 조건·관심 단지만 백업</span></div>' +
        '<button type="button" class="v2a-authbox-btn" onclick="v2aAuthOpen()">선택형 로그인으로 백업하기</button>';
    }
  }
  var bars = ["v2aAuthBarChanges", "v2aAuthBarWatch"];
  for (var i = 0; i < bars.length; i++) {
    var b = v2aAuthEl(bars[i]);
    var btn = (b && b.querySelector) ? b.querySelector("button") : null;
    if (btn) {
      btn.innerHTML = V2A_AUTH.loggedIn
        ? '<span class="v2a-authbar-k">' + v2aAuthEsc(v2aAuthLabel(V2A_AUTH.provider)) + ' 연결됨 · 다른 기기에서도 이어보기</span><i aria-hidden="true">→</i>'
        : '<span class="v2a-authbar-k">다른 기기에서도 이어보기 · 백업</span><i aria-hidden="true">→</i>';
    }
  }
  var who = v2aAuthEl("v2aAuthWho");
  if (who) who.textContent = "(" + (v2aAuthLabel(V2A_AUTH.provider) || "연결") + ")";
  var nickIn = v2aAuthEl("v2aAuthNickInput");
  if (nickIn) nickIn.value = String(V2A_AUTH.customNickname || "");
  v2aAuthRefreshLabels();
  v2aAuthRenderTop();
  v2aAuthSetHidden("v2aAuthLoginPane", !!V2A_AUTH.loggedIn);
  v2aAuthSetHidden("v2aAuthLoggedPane", !V2A_AUTH.loggedIn);
  v2aAuthSetHidden("v2aAuthKakao", !V2A_AUTH.kakao);
  v2aAuthSetHidden("v2aAuthGoogle", !V2A_AUTH.google);
  v2aAuthSetHidden("v2aAuthDeleteConfirm", !V2A_AUTH.confirmDelete);
}
function v2aAuthOpen() {
  if (!V2A_AUTH.configured) return;
  V2A_AUTH.modal = true;
  V2A_AUTH.confirmDelete = false;
  v2aAuthMsg("");
  v2aAuthNickMsg("");
  v2aAuthRender();
  v2aAuthSetHidden("v2aAuthModal", false);
  try { if (document.body && document.body.classList) document.body.classList.add("v2a-auth-open"); } catch (e) {}
}
// 직접 설정 닉네임 저장(POST /api/auth/nickname). 빈 값이면 기본값(카카오 닉네임)으로 되돌린다.
// 서버가 돌려준 값만 화면에 반영하고 입력값·피드백은 textContent/value 로만 다룬다.
function v2aAuthNickKey(e) { if (e && e.key === "Enter") { try { e.preventDefault(); } catch (err) {} v2aAuthNicknameSave(); } }
function v2aAuthNicknameSave() {
  if (!V2A_AUTH.loggedIn) return Promise.resolve(false);
  if (V2A_AUTH.busy) return Promise.resolve(false);
  var input = v2aAuthEl("v2aAuthNickInput");
  var raw = (input && typeof input.value === "string") ? input.value : "";
  var val = raw.replace(/\s+/g, " ").trim();
  if (Array.from(val).length > 7) { v2aAuthNickMsg("7자까지 쓸 수 있어요", true); return Promise.resolve(false); }
  V2A_AUTH.busy = true;
  v2aAuthNickMsg("저장 중…");
  return fetch("/api/auth/nickname", {
    method: "POST",
    credentials: "same-origin",
    headers: { "content-type": "application/json", accept: "application/json" },
    body: JSON.stringify({ nickname: val })
  })
    .then(function(res) {
      if (res && res.status === 401) {
        V2A_AUTH.loggedIn = false; V2A_AUTH.provider = ""; V2A_AUTH.userKey = ""; V2A_AUTH.nickname = ""; V2A_AUTH.customNickname = "";
        throw new Error("unauthorized");
      }
      if (res && res.status === 400) throw new Error("too_long");
      if (!res || !res.ok) throw new Error("bad_status");
      return res.json();
    })
    .then(function(j) {
      if (!j || !j.ok) throw new Error("bad_result");
      V2A_AUTH.busy = false;
      V2A_AUTH.customNickname = String(j.customNickname || "");
      V2A_AUTH.nickname = String(j.nickname || "");
      v2aAuthRender();
      v2aAuthNickMsg(V2A_AUTH.customNickname ? "저장했어요" : "기본 닉네임으로 되돌렸어요");
      return true;
    })
    .catch(function(err) {
      V2A_AUTH.busy = false;
      var code = (err && err.message) || "";
      if (code === "too_long") v2aAuthNickMsg("7자까지 쓸 수 있어요", true);
      else if (code === "unauthorized") { v2aAuthRender(); v2aAuthNickMsg("다시 로그인해 주세요", true); }
      else v2aAuthNickMsg("저장하지 못했어요. 잠시 후 다시 시도해 주세요", true);
      return false;
    });
}
function v2aAuthClose() {
  V2A_AUTH.modal = false;
  V2A_AUTH.confirmDelete = false;
  v2aAuthSetHidden("v2aAuthModal", true);
  try { if (document.body && document.body.classList) document.body.classList.remove("v2a-auth-open"); } catch (e) {}
}
function v2aAuthGo(provider) {
  if (provider !== "kakao" && provider !== "google") return;
  if (provider === "kakao" && !V2A_AUTH.kakao) return;
  if (provider === "google" && !V2A_AUTH.google) return;
  try { window.location.href = "/api/auth/" + provider + "/start"; } catch (e) {}
}
function v2aAuthReadLocal() {
  var out = { condition: null, savedSnapshot: null, watchlist: [], imjang: null };
  try { var f = JSON.parse(localStorage.getItem("jikno_filter_state") || "null"); if (f && typeof f === "object" && !Array.isArray(f)) out.condition = f; } catch (e) {}
  try { var sc = JSON.parse(localStorage.getItem("jikno_saved_condition") || "null"); if (sc && typeof sc === "object" && sc.cond && sc.items) out.savedSnapshot = sc; } catch (e) {}
  try { var w = JSON.parse(localStorage.getItem("jikno_favs") || "[]"); if (Array.isArray(w)) out.watchlist = w.map(function(x) { return String(x); }).slice(0, 200); } catch (e) {}
  try { var ij = JSON.parse(localStorage.getItem("naejipcut_imjang_v1") || "null"); if (ij && typeof ij === "object" && !Array.isArray(ij)) out.imjang = ij; } catch (e) {}
  return out;
}
function v2aAuthHasLocal(d) {
  if (!d) return false;
  if (d.condition || d.savedSnapshot) return true;
  if (d.watchlist && d.watchlist.length) return true;
  if (d.imjang && typeof d.imjang === "object" && Object.keys(d.imjang).length) return true;
  return false;
}
// 서버 백업과 이 기기 데이터 병합. preferRemote(수동 불러오기)면 저장 조각은 서버 것을 우선하고,
// 그 밖에는 savedAt 이 더 최근인 쪽을 쓴다. 관심 단지·임장 기록은 단지별 합집합(이 기기 우선).
function v2aAuthMerge(local, remote, preferRemote) {
  remote = remote || {};
  local = local || { condition: null, savedSnapshot: null, watchlist: [], imjang: null };
  var out = { condition: local.condition, savedSnapshot: local.savedSnapshot, watchlist: (local.watchlist || []).slice(), imjang: local.imjang };
  var rSnap = remote.savedSnapshot || null;
  var lSnap = local.savedSnapshot || null;
  var useRemoteSaved = false;
  if (rSnap && !lSnap) useRemoteSaved = true;
  else if (rSnap && lSnap) {
    if (preferRemote) useRemoteSaved = true;
    else {
      var rt = Date.parse(rSnap.savedAt || "") || 0;
      var lt = Date.parse(lSnap.savedAt || "") || 0;
      if (rt > lt) useRemoteSaved = true;
    }
  }
  if (useRemoteSaved) {
    out.savedSnapshot = rSnap;
    if (remote.condition) out.condition = remote.condition;
  } else if (remote.condition && (!local.condition || (preferRemote && !lSnap))) {
    out.condition = remote.condition;
  }
  var seen = {};
  var merged = [];
  function pushId(id) { id = String(id || ""); if (!id || seen[id]) return; seen[id] = 1; merged.push(id); }
  (local.watchlist || []).forEach(pushId);
  (remote.watchlist || []).forEach(pushId);
  out.watchlist = merged.slice(0, 200);
  var lij = local.imjang && typeof local.imjang === "object" ? local.imjang : null;
  var rij = remote.imjang && typeof remote.imjang === "object" ? remote.imjang : null;
  if (lij && rij) {
    var ij = {};
    var k;
    for (k in rij) { if (Object.prototype.hasOwnProperty.call(rij, k)) ij[k] = rij[k]; }
    for (k in lij) { if (Object.prototype.hasOwnProperty.call(lij, k)) ij[k] = lij[k]; }
    out.imjang = ij;
  } else if (rij && !lij) out.imjang = rij;
  return out;
}
function v2aAuthApplyLocal(merged) {
  if (!merged) return;
  try { if (merged.savedSnapshot) localStorage.setItem("jikno_saved_condition", JSON.stringify(merged.savedSnapshot)); } catch (e) {}
  try { if (merged.condition) localStorage.setItem("jikno_filter_state", JSON.stringify(merged.condition)); } catch (e) {}
  try { localStorage.setItem("jikno_favs", JSON.stringify(merged.watchlist || [])); } catch (e) {}
  try { if (merged.imjang) localStorage.setItem("naejipcut_imjang_v1", JSON.stringify(merged.imjang)); } catch (e) {}
  try { __savedCondLoaded = false; } catch (e) {}
  try { __cmpCache = { savedRef: null, rowsRef: null, key: "", result: null }; } catch (e) {}
  try { if (merged.condition && typeof applyCondToCurrent === "function") applyCondToCurrent(merged.condition); } catch (e) {}
  try { if (typeof updateFavBadge === "function") updateFavBadge(); } catch (e) {}
  try { if (V2A_ON) v2aRender(); } catch (e) {}
  try { if (V2A_ON && V2A_VIEW === "watch") v2aRenderView("watch"); } catch (e) {}
  try { if (V2A_ON && V2A_VIEW === "changes") v2aRenderView("changes"); } catch (e) {}
}
function v2aAuthMarkSynced() {
  try { localStorage.setItem(V2A_AUTH_SYNCED_KEY, V2A_AUTH.userKey || ""); } catch (e) {}
}
function v2aAuthUnmarkSynced() {
  try { localStorage.removeItem(V2A_AUTH_SYNCED_KEY); } catch (e) {}
}
function v2aAuthPush(reason, data) {
  if (!V2A_AUTH.loggedIn) return Promise.resolve(false);
  var payload = data || v2aAuthReadLocal();
  if (!v2aAuthHasLocal(payload)) {
    if (reason === "manual") v2aAuthMsg("백업할 조건·관심 단지가 아직 없어요");
    return Promise.resolve(false);
  }
  return fetch("/api/me/sync", {
    method: "POST",
    credentials: "same-origin",
    headers: { "content-type": "application/json", accept: "application/json" },
    body: JSON.stringify(payload)
  })
    .then(function(res) {
      if (res && res.status === 401) { V2A_AUTH.loggedIn = false; v2aAuthRender(); throw new Error("unauthorized"); }
      if (!res || !res.ok) throw new Error("bad_status");
      return res.json();
    })
    .then(function(j) {
      if (!j || !j.ok) throw new Error("bad_result");
      v2aAuthMarkSynced();
      if (reason === "manual") { v2aAuthMsg("지금 백업했어요"); v2aAuthToast("지금 백업했어요"); }
      else if (reason === "auto") v2aAuthMsg("자동 백업됨");
      return true;
    })
    .catch(function() {
      if (reason === "manual") v2aAuthMsg("백업하지 못했어요. 잠시 후 다시 시도해 주세요");
      return false;
    });
}
function v2aAuthAutoPush() {
  if (!V2A_AUTH.configured || !V2A_AUTH.loggedIn || V2A_AUTH.busy) return;
  v2aAuthPush("auto", null);
}
function v2aAuthInitialSync(justLoggedIn) {
  if (V2A_AUTH.busy) return null;
  V2A_AUTH.busy = true;
  v2aAuthMsg("불러오는 중…");
  return fetch("/api/me/sync", { credentials: "same-origin", headers: { accept: "application/json" } })
    .then(function(res) { if (!res || !res.ok) throw new Error("bad_status"); return res.json(); })
    .then(function(remote) {
      var local = v2aAuthReadLocal();
      if (remote && remote.hasData && remote.data) {
        var merged = v2aAuthMerge(local, remote.data, false);
        v2aAuthApplyLocal(merged);
        return v2aAuthPush("merge", merged).then(function() {
          V2A_AUTH.busy = false;
          v2aAuthMsg("");
          if (justLoggedIn) v2aAuthToast("다른 기기에서 이어서 불러왔어요");
        });
      }
      if (!v2aAuthHasLocal(local)) {
        V2A_AUTH.busy = false;
        v2aAuthMarkSynced();
        v2aAuthMsg("");
        if (justLoggedIn) v2aAuthToast("연결됐어요. 조건을 저장하면 자동으로 백업돼요");
        return null;
      }
      return v2aAuthPush("upload", local).then(function() {
        V2A_AUTH.busy = false;
        v2aAuthMsg("");
        if (justLoggedIn) v2aAuthToast("이 기기 조건을 백업했어요");
      });
    })
    .catch(function() {
      V2A_AUTH.busy = false;
      v2aAuthMsg("연결은 됐는데 백업을 확인하지 못했어요");
    });
}
function v2aAuthPull() {
  if (!V2A_AUTH.loggedIn || V2A_AUTH.busy) return;
  V2A_AUTH.busy = true;
  v2aAuthMsg("불러오는 중…");
  fetch("/api/me/sync", { credentials: "same-origin", headers: { accept: "application/json" } })
    .then(function(res) { if (!res || !res.ok) throw new Error("bad_status"); return res.json(); })
    .then(function(remote) {
      V2A_AUTH.busy = false;
      if (!remote || !remote.hasData || !remote.data) {
        v2aAuthMsg("서버에 백업된 데이터가 없어요. 먼저 '지금 백업'을 눌러 주세요");
        return;
      }
      var merged = v2aAuthMerge(v2aAuthReadLocal(), remote.data, true);
      v2aAuthApplyLocal(merged);
      v2aAuthMarkSynced();
      v2aAuthMsg("서버에서 불러왔어요");
      v2aAuthToast("다른 기기에서 백업한 조건을 불러왔어요");
    })
    .catch(function() { V2A_AUTH.busy = false; v2aAuthMsg("불러오지 못했어요. 잠시 후 다시 시도해 주세요"); });
}
function v2aAuthLogout() {
  if (V2A_AUTH.busy) return;
  V2A_AUTH.busy = true;
  v2aAuthMsg("로그아웃 중…");
  fetch("/api/auth/logout", { method: "POST", credentials: "same-origin", headers: { accept: "application/json" } })
    .then(function(res) { if (!res || !res.ok) throw new Error("bad_status"); return res.json(); })
    .then(function() {
      V2A_AUTH.busy = false; V2A_AUTH.loggedIn = false; V2A_AUTH.provider = ""; V2A_AUTH.userKey = ""; V2A_AUTH.nickname = ""; V2A_AUTH.customNickname = "";
      v2aAuthUnmarkSynced();
      v2aAuthMsg("로그아웃했어요. 이 기기에 저장된 조건은 그대로예요");
      v2aAuthRender();
    })
    .catch(function() { V2A_AUTH.busy = false; v2aAuthMsg("로그아웃하지 못했어요. 잠시 후 다시 시도해 주세요"); });
}
function v2aAuthDeleteAsk() { V2A_AUTH.confirmDelete = true; v2aAuthRender(); }
function v2aAuthDeleteCancel() { V2A_AUTH.confirmDelete = false; v2aAuthRender(); }
function v2aAuthDeleteYes() {
  if (V2A_AUTH.busy) return;
  V2A_AUTH.busy = true;
  v2aAuthMsg("지우는 중…");
  fetch("/api/auth/account", { method: "DELETE", credentials: "same-origin", headers: { accept: "application/json" } })
    .then(function(res) { if (!res || !res.ok) throw new Error("bad_status"); return res.json(); })
    .then(function() {
      V2A_AUTH.busy = false; V2A_AUTH.loggedIn = false; V2A_AUTH.provider = ""; V2A_AUTH.userKey = ""; V2A_AUTH.nickname = ""; V2A_AUTH.customNickname = ""; V2A_AUTH.confirmDelete = false;
      v2aAuthUnmarkSynced();
      v2aAuthMsg("서버에 백업된 데이터를 지우고 연결을 해제했어요");
      v2aAuthToast("연결을 해제하고 서버 백업을 지웠어요");
      v2aAuthRender();
    })
    .catch(function() { V2A_AUTH.busy = false; v2aAuthMsg("연결 해제에 실패했어요. 잠시 후 다시 시도해 주세요"); });
}
(function() {
  try {
    if (typeof window !== "undefined" && window.addEventListener) {
      window.addEventListener("keydown", function(e) { if (e && e.key === "Escape" && V2A_AUTH.modal) v2aAuthClose(); });
    }
  } catch (e) {}
})();

/* ── 66행: 홈 1줄 신호등 바 · 전국 16개 시·도 신호등 지도 (19호기 housing_signal.v1) ──
   홈의 1줄 바는 집계(유리·관망·주의·주의 지역)만 보여 주고, 누르면 전용 지도 화면(body[data-v2a-view="signal"])을 연다.
   데이터는 threads-cards 공개 housing_signal.json(전국 16개 시·도 · 17개 시·도 전체)을 클라이언트가 직접 fetch(cache:no-store)한다.
   빌드 시점 스냅샷(#v2aSigSnap)은 첫 페인트·오프라인 폴백으로만 쓰고, 불러오지 못하면 숫자를 지어내지 않고 오류를 그대로 보여 준다. */
var V2A_SIGNAL_URL = "https://raw.githubusercontent.com/kwangil7lee-cloud/threads-cards/main/data/housing_signal.json";
var V2A_SIGNAL_SCHEMA = "housing_signal.v1";
var V2A_SIGNAL_MAX_AGE_DAYS = 45;
var V2A_SIGNAL_ORDER = ["서울", "부산", "대구", "인천", "대전", "울산", "세종", "경기", "강원", "충북", "충남", "전북", "전남광주", "경북", "경남", "제주"];
var V2A_SIGNAL_METRO = ["서울", "인천", "경기"];
var V2A_SIGNAL_KEYS = { "서울": "seoul", "부산": "busan", "대구": "daegu", "인천": "incheon", "대전": "daejeon", "울산": "ulsan", "세종": "sejong", "경기": "gyeonggi", "강원": "gangwon", "충북": "chungbuk", "충남": "chungnam", "전북": "jeonbuk", "전남광주": "jeonnam_gwangju", "경북": "gyeongbuk", "경남": "gyeongnam", "제주": "jeju" };
var V2A_SIGNAL_GRADE = { g: "유리", y: "관망", r: "주의" };
var V2A_SIGNAL_COLOR = { g: "#059669", y: "#D97706", r: "#E11D48" };
var V2A_SIGNAL_TEXTCOLOR = { g: "#046C4E", y: "#92560B", r: "#A1103A" };
// 대한민국 실루엣(19호기 카드 2와 같은 Natural Earth 50m 공개 경계 단순화) · 지도 viewBox 0 0 358 336 (1단위 ≈ 1 CSS px)
var V2A_SIGNAL_KOREA = "M149.3,33.5 L150.2,29.1 L161.4,17.0 L186.6,16.2 L190.1,14.6 L195.5,5.9 L202.0,20.6 L221.0,50.2 L224.7,67.7 L222.6,81.4 L222.9,90.3 L224.3,91.8 L227.4,90.4 L223.3,108.5 L217.8,118.9 L211.6,121.6 L199.1,121.6 L196.7,124.4 L197.4,129.1 L188.1,127.1 L186.5,124.2 L178.0,126.4 L176.0,128.5 L178.7,132.0 L178.0,134.0 L175.8,135.1 L172.9,130.1 L169.7,130.7 L169.4,133.3 L171.7,137.2 L167.6,142.5 L163.6,139.8 L165.9,136.0 L165.6,132.9 L159.8,137.8 L156.3,143.3 L152.5,140.9 L148.7,144.5 L148.0,147.3 L146.6,147.4 L145.2,141.5 L139.5,135.6 L140.4,134.1 L146.4,134.8 L145.0,132.9 L148.2,130.7 L143.6,130.7 L140.2,119.8 L145.5,108.4 L148.8,106.1 L145.4,105.0 L145.4,103.6 L151.5,99.6 L152.4,96.2 L149.6,94.6 L150.9,91.6 L146.8,86.6 L147.0,76.4 L145.4,69.3 L142.8,70.7 L137.2,69.3 L136.7,66.7 L138.2,63.4 L145.4,59.0 L147.8,58.6 L153.3,60.9 L155.6,65.0 L158.4,61.2 L155.5,60.0 L152.3,52.8 L153.4,49.5 L149.7,44.5 L149.9,41.1 L147.4,35.7 L149.3,33.5 Z M205.3,131.5 L202.8,133.5 L198.6,129.3 L203.3,124.6 L204.8,124.4 L205.3,131.5 Z M187.3,131.3 L187.0,134.5 L185.1,134.6 L184.0,132.6 L182.2,133.6 L181.1,129.0 L183.3,127.5 L186.6,128.9 L187.3,131.3 Z M138.6,145.6 L136.9,146.1 L135.3,144.6 L135.7,143.1 L139.0,139.2 L141.6,139.8 L142.5,141.4 L141.3,143.7 L138.6,145.6 Z M146.3,35.0 L146.1,39.3 L143.7,38.7 L142.2,33.8 L143.4,32.2 L146.3,35.0 Z M152.4,146.4 L152.9,148.0 L150.7,147.7 L149.8,144.9 L152.4,146.4 Z M180.2,137.5 L179.9,138.5 L178.6,137.0 L179.9,135.3 L180.2,137.5 Z M143.5,75.9 L143.2,78.0 L141.4,76.6 L140.9,71.9 L143.5,75.9 Z M137.0,133.7 L135.5,134.3 L132.6,129.2 L134.5,127.7 L136.9,130.5 L137.0,133.7 Z M141.1,183.2 L138.8,183.5 L136.8,180.3 L141.4,175.4 L150.9,172.5 L156.4,173.7 L157.2,176.0 L155.6,179.4 L147.9,182.7 L141.1,183.2 Z";
// 16개 시·도 대표점(지도 화면 좌표) · 수도권 3곳은 확대 박스에서 탭하고 지도 위에는 작은 점만 찍는다
var V2A_SIGNAL_PINS = { "강원": [196.3, 68.0], "충북": [172.4, 118.4], "충남": [138.5, 127.4], "세종": [152.4, 133.8], "대전": [163.6, 143.9], "경북": [213.2, 133.3], "전북": [148.3, 173.6], "대구": [218.1, 170.7], "울산": [252.3, 190.4], "경남": [203.7, 204.4], "부산": [240.8, 211.6], "전남광주": [133.9, 216.3], "제주": [119.1, 318.7] };
var V2A_SIGNAL_METRO_PINS = { "서울": [140.5, 70.5], "인천": [126.5, 77.0], "경기": [141.1, 88.3] };
var V2A_SIGNAL_LABELS = { "강원": [204.4, 72.6, "start"], "충북": [180.5, 123.0, "start"], "충남": [128.5, 131.5, "end"], "세종": [143.5, 152.0, "end"], "대전": [171.7, 148.6, "start"], "경북": [221.3, 138.0, "start"], "전북": [140.2, 178.3, "end"], "대구": [226.2, 175.4, "start"], "울산": [260.4, 195.0, "start"], "경남": [195.6, 209.1, "end"], "부산": [248.9, 216.3, "start"], "전남광주": [133.9, 236.0, "middle"], "제주": [127.2, 323.4, "start"] };
var __v2aSignal = { state: "idle", data: null, sel: "", live: false, loading: false, done: false };

function v2aSignalInt(n) {
  var v = Math.round(Number(n) || 0);
  return String(v).replace(/\B(?=(\d{3})+(?!\d))/g, ",");
}
function v2aSignalSigned(v, digits, suffix) {
  v = Number(v);
  if (!isFinite(v)) return "-";
  var d = digits == null ? 1 : digits;
  if (Math.abs(v) < 0.5 * Math.pow(10, -d)) return (0).toFixed(d) + (suffix || "");
  return (v > 0 ? "+" : "\u2212") + Math.abs(v).toFixed(d) + (suffix || "");
}
function v2aSignalNum(v) {
  var x = Number(v);
  if (!isFinite(x)) return "";
  var s = (Math.round(x * 10) / 10).toFixed(1).replace(/\.0$/, "");
  return x < 0 ? "\u2212" + s.replace("-", "") : s;
}
function v2aSignalAgeDays(d) {
  var t = NaN;
  try { t = Date.parse(String((d && d.generated_at) || "")); } catch (e) { t = NaN; }
  if (!isFinite(t)) {
    var m = String((d && d.published_date) || "").match(/^(\d{4})\.(\d{1,2})\.(\d{1,2})$/);
    if (m) t = Date.UTC(Number(m[1]), Number(m[2]) - 1, Number(m[3]));
  }
  if (!isFinite(t)) return 0;
  return (Date.now() - t) / 86400000;
}
function v2aSignalFresh(d) { return v2aSignalAgeDays(d) <= V2A_SIGNAL_MAX_AGE_DAYS; }
function v2aSignalValid(d) {
  if (!d || typeof d !== "object" || d.schema !== V2A_SIGNAL_SCHEMA) return false;
  var p = d.provinces;
  if (!p || typeof p !== "object") return false;
  if (!d.basis || !d.basis.molit_label || !d.basis.rone_label) return false;
  if (!Array.isArray(d.provinces_order) || d.provinces_order.length !== 16) return false;
  for (var i = 0; i < d.provinces_order.length; i++) { if (!p[d.provinces_order[i]]) return false; }
  for (var j = 0; j < V2A_SIGNAL_ORDER.length; j++) {
    var r = p[V2A_SIGNAL_ORDER[j]];
    if (!r || !r.unsold || !r.txn || !r.ratio) return false;
    if (r.final_level !== "g" && r.final_level !== "y" && r.final_level !== "r") return false;
    if (!isFinite(Number(r.unsold.pct)) || !isFinite(Number(r.txn.mom_pct)) || !isFinite(Number(r.txn.yoy_pct)) || !isFinite(Number(r.ratio.cur))) return false;
  }
  return true;
}
function v2aSignalSnapshotLoad() {
  var el = document.getElementById("v2aSigSnap");
  if (!el) return null;
  var raw = el.textContent || el.innerHTML || "";
  if (!raw) return null;
  var d = JSON.parse(raw);
  if (!v2aSignalValid(d) || !v2aSignalFresh(d)) return null;
  return d;
}
function v2aSignalCounts(d) {
  var c = { g: 0, y: 0, r: 0 };
  var order = (d && d.provinces_order) || [];
  for (var i = 0; i < order.length; i++) {
    var r = d.provinces[order[i]];
    if (r && c[r.final_level] != null) c[r.final_level]++;
  }
  return c;
}
function v2aSignalRedNames(d) {
  var out = [];
  var order = (d && d.provinces_order) || [];
  for (var i = 0; i < order.length; i++) {
    var r = d.provinces[order[i]];
    if (r && r.final_level === "r") out.push(order[i]);
  }
  return out;
}
function v2aSignalDefaultSel(d) {
  var order = (d && d.provinces_order) || [];
  for (var i = 0; i < order.length; i++) { if (d.provinces[order[i]].final_level === "r") return order[i]; }
  return order[0] || "";
}
function v2aSignalBarHtml() {
  var st = __v2aSignal;
  if (!st.data) {
    if (st.state === "error") return '<span class="v2a-sigbar-msg is-err">최신 신호등을 불러오지 못했어요</span>';
    return '<span class="v2a-sigbar-msg">불러오는 중…</span>';
  }
  var c = v2aSignalCounts(st.data);
  var red = v2aSignalRedNames(st.data);
  var rn = "";
  if (c.r > 0 && red.length) rn = "(" + red.slice(0, 2).join("·") + (red.length > 2 ? " 외" : "") + ")";
  return '<span class="v2a-sigbar-i is-g">유리 <b>' + c.g + '</b></span>' +
    '<span class="v2a-sigbar-sep" aria-hidden="true">·</span>' +
    '<span class="v2a-sigbar-i is-y">관망 <b>' + c.y + '</b></span>' +
    '<span class="v2a-sigbar-sep" aria-hidden="true">·</span>' +
    '<span class="v2a-sigbar-i is-r">주의 <b>' + c.r + '</b>' + (rn ? '<span class="v2a-sigbar-rn">' + v2aEsc(rn) + '</span>' : '') + '</span>';
}
function v2aSignalRenderBar() {
  var st = __v2aSignal;
  var vals = document.getElementById("v2aSigBarVals");
  var bar = document.getElementById("v2aSigBar");
  var goT = document.getElementById("v2aSigBarGoT");
  var hasData = !!st.data;
  var isErr = !hasData && st.state === "error";
  if (vals) {
    vals.innerHTML = v2aSignalBarHtml();
    vals.className = "v2a-sigbar-v" + (isErr ? " is-err" : (hasData ? "" : " is-loading"));
  }
  if (goT) goT.textContent = isErr ? "다시 시도" : "지도 보기";
  if (bar) {
    var lbl = "전국 시·도 신호등 지도 보기";
    if (hasData) {
      var c = v2aSignalCounts(st.data);
      var red = v2aSignalRedNames(st.data);
      lbl = "오늘의 신호등 · 유리 " + c.g + " · 관망 " + c.y + " · 주의 " + c.r + (red.length ? "(" + red.join("·") + ")" : "") + " · " + lbl;
    } else if (isErr) lbl = "최신 신호등을 불러오지 못했어요 · 다시 시도";
    try { bar.setAttribute("aria-label", lbl); } catch (e) {}
  }
}
function v2aSignalBoot() {
  var st = __v2aSignal;
  if (st.state !== "idle") return;
  var snap = null;
  try { snap = v2aSignalSnapshotLoad(); } catch (e) { snap = null; }
  if (snap) { st.data = snap; st.state = "ready"; st.sel = v2aSignalDefaultSel(snap); }
  else st.state = "loading";
  v2aSignalRenderBar();
  // 실시간 fetch는 부트 다음 틱에 — 첫 화면 그리기를 막지 않고, 폰 물리 뒤로가기·다른 화면 전환과도 겹치지 않는다
  try { setTimeout(function() { try { v2aSignalFetch(false); } catch (e1) {} }, 0); } catch (e2) { v2aSignalFetch(false); }
}
function v2aSignalFetch(force) {
  var st = __v2aSignal;
  if (st.loading) return;
  if (st.state === "ready" && st.live && !force) { if (V2A_VIEW === "signal") v2aRenderSignal(); return; }
  st.loading = true;
  st.done = false;
  if (!st.data) { st.state = "loading"; v2aSignalRenderBar(); if (V2A_VIEW === "signal") v2aRenderSignal(); }
  var done = false;
  function finish(data, ok) {
    if (done) return;
    done = true;
    st.loading = false;
    st.done = true;
    if (ok && data) {
      st.data = data; st.live = true; st.state = "ready";
      if (!st.sel || V2A_SIGNAL_ORDER.indexOf(st.sel) === -1) st.sel = v2aSignalDefaultSel(data);
      v2aSignalRenderBar();
      if (V2A_VIEW === "signal") v2aRenderSignal();
    } else if (!st.data) {
      st.state = "error";
      v2aSignalRenderBar();
      if (V2A_VIEW === "signal") v2aRenderSignal();
    } else if (V2A_VIEW === "signal") {
      v2aRenderSignal();
    }
  }
  try {
    if (typeof fetch !== "function") throw new Error("no_fetch");
    fetch(V2A_SIGNAL_URL, { cache: "no-store" })
      .then(function(res) { if (!res || !res.ok) throw new Error("bad_status"); return res.json(); })
      .then(function(data) { if (!v2aSignalValid(data) || !v2aSignalFresh(data)) throw new Error("bad_data"); finish(data, true); })
      .catch(function() { finish(null, false); });
  } catch (e) { finish(null, false); }
  try { setTimeout(function() { if (!done) finish(null, false); }, 8000); } catch (e2) {}
}
function v2aSignalRetry() {
  var st = __v2aSignal;
  if (st.loading) return;
  if (!st.data) st.state = "loading";
  v2aSignalRenderBar();
  if (V2A_VIEW === "signal") v2aRenderSignal();
  v2aSignalFetch(true);
}
function v2aOpenSignal() {
  try { if (window.radarTrack) window.radarTrack("signal_bar_click", {}); } catch (e) {}
  if (__v2aSignal.state === "idle") { try { v2aSignalBoot(); } catch (e0) {} }
  if (__v2aSignal.state === "error") { try { v2aSignalFetch(true); } catch (e1) {} }
  v2aOpenView("signal");
}
function v2aSignalSelect(name, from) {
  var d = __v2aSignal.data;
  if (!d || !d.provinces || !d.provinces[name]) return;
  __v2aSignal.sel = name;
  v2aSignalSyncSel();
  var src = (from === "list" || from === "metro") ? from : "map";
  try { if (window.radarTrack) window.radarTrack("signal_province_select", { region: V2A_SIGNAL_KEYS[name] || "etc", from: src }); } catch (e) {}
}
function v2aSignalSyncSel() {
  var d = __v2aSignal.data;
  if (!d) return;
  var sel = __v2aSignal.sel;
  var nodes = document.querySelectorAll("[data-sig-region]");
  for (var i = 0; i < nodes.length; i++) {
    var el = nodes[i];
    var on = el.getAttribute("data-sig-region") === sel;
    if (el.classList && el.classList.toggle) el.classList.toggle("is-sel", on);
    try { el.setAttribute("aria-pressed", on ? "true" : "false"); } catch (e) {}
  }
  var box = document.getElementById("v2aSigDetail");
  if (box) box.innerHTML = v2aSignalDetailHtml(d, sel);
}
function v2aSignalMetroCellHtml(d, name, sel) {
  var r = d.provinces[name];
  if (!r) return "";
  var lv = r.final_level;
  var g = V2A_SIGNAL_GRADE[lv];
  var u = r.unsold, t = r.txn, q = r.ratio;
  var aria = name + " " + g + " · 미분양 " + v2aSignalSigned(u.pct, 1, "%") + " · 매매 " + v2aSignalSigned(t.mom_pct, 1, "%") + " · 전세가율 " + Number(q.cur).toFixed(1) + "%";
  return '<button type="button" class="v2a-sig-mc' + (name === sel ? ' is-sel' : '') + '" data-sig-region="' + v2aEsc(name) + '" data-sig-from="metro" aria-pressed="' + (name === sel ? 'true' : 'false') + '" aria-label="' + v2aEsc(aria) + '">' +
    '<span class="v2a-sig-mc-top"><i class="v2a-sig-dot is-' + lv + '"></i><span class="v2a-sig-mc-name">' + v2aEsc(name) + '</span><span class="v2a-sig-mc-grade is-' + lv + '">' + g + '</span></span>' +
    '<span class="v2a-sig-mc-n">미분양 <b class="is-' + u.level + '">' + v2aSignalSigned(u.pct, 1, "%") + '</b></span>' +
    '<span class="v2a-sig-mc-n">매매 <b class="is-' + t.level + '">' + v2aSignalSigned(t.mom_pct, 1, "%") + '</b></span>' +
    '<span class="v2a-sig-mc-n">전세 <b class="is-' + q.level + '">' + Number(q.cur).toFixed(1) + '%</b></span>' +
  '</button>';
}
/* 2026-12-31 직노님 지적: "미분양이 느는데 왜 유리야?" — 같은 통계도 매도자·매수자 관점이 반대다.
   이 지도는 집 살 사람(매수자) 기준: 미분양이 늘면 물량이 많아져 할인·선택지가 늘고(유리), 줄면 매수 경쟁·가격 상승 압력이 커진다(주의).
   상세 카드의 각 지표 아래에 왜 그 색인지 1줄을 붙인다. */
var V2A_SIGNAL_WHY_UNSOLD = {
  g: "매수자 기준 · 물량 늘어 할인·선택지 확대",
  y: "매수자 기준 · 미분양 변동 보통",
  r: "매수자 기준 · 물량 줄어 매수 경쟁·가격 상승 압력"
};
function v2aSignalWhyUnsold(level) { return V2A_SIGNAL_WHY_UNSOLD[level] || ""; }
function v2aSignalWhyTxn(t, ru) {
  if (t.level === "g") return "매수자 기준 · 거래 회복 초입, 가격 부담 덜함";
  if (t.level === "y") return "매수자 기준 · 거래 흐름 보통";
  if (t.level === "r") {
    if (ru && typeof ru.yoy_hot_pct === "number" && Number(t.yoy_pct) >= ru.yoy_hot_pct) return "매수자 기준 · 거래 과열, 가격 상승·경쟁 부담";
    return "매수자 기준 · 거래 급감, 시세 파악 주의";
  }
  return "";
}
function v2aSignalWhyRatio(q, ru) {
  if (q.level === "g") return "매수자 기준 · 전세 수요 탄탄해 하방 지지";
  if (q.level === "y") return "매수자 기준 · 전세 수요 보통";
  if (q.level === "r") {
    if (ru && typeof ru.high_pct === "number" && Number(q.cur) >= ru.high_pct) return "매수자 기준 · 전세가율 높아 역전세 위험";
    return "매수자 기준 · 전세 수요 약해 하방 불안";
  }
  return "";
}
function v2aSignalDetailRow(k, cls, val, delta, grade, deltaK, sub, delta2, why) {
  return '<li class="v2a-sig-drow">' +
    '<div class="v2a-sig-dr1"><i class="v2a-sig-dot ' + cls + '"></i><span class="v2a-sig-dk">' + k + '</span>' +
      '<span class="v2a-sig-dv"><b>' + val + '</b><em class="' + cls + '">' + delta + '</em>' + (delta2 ? '<em class="' + cls + '">' + delta2 + '</em>' : '') + '</span>' +
      '<span class="v2a-sig-dg ' + cls + '">' + grade + '</span></div>' +
    '<div class="v2a-sig-dr2">' + deltaK + ' · ' + sub + '</div>' +
    (why ? '<div class="v2a-sig-dwhy">' + v2aEsc(why) + '</div>' : '') +
  '</li>';
}
function v2aSignalDetailHtml(d, name) {
  var r = d.provinces[name];
  if (!r) return "";
  var lv = r.final_level;
  var g = V2A_SIGNAL_GRADE[lv];
  var u = r.unsold, t = r.txn, q = r.ratio;
  var basis = d.basis || {};
  var uym = basis.molit_label || "", qym = basis.rone_label || "";
  var chgAbs = Number(u.chg);
  var uSub = "전월 " + v2aSignalInt(u.prev) + "호 → " + v2aSignalInt(u.cur) + "호" + (chgAbs ? " (" + (chgAbs > 0 ? "+" : "\u2212") + v2aSignalInt(Math.abs(chgAbs)) + "호)" : " (변동 없음)") + (uym ? " · 기준 " + uym : "");
  var tSub = "전년 동월 " + v2aSignalInt(t.prev_year) + "건 → " + v2aSignalInt(t.cur) + "건" + (uym ? " · 기준 " + uym : "");
  var qSub = "전월 " + Number(q.prev).toFixed(1) + "%" + (qym ? " · 기준 " + qym : "");
  var ru = d.rules || {};
  return '<div class="v2a-sig-dtop"><span class="v2a-sig-dname"><i class="v2a-sig-dot is-' + lv + '"></i>' + v2aEsc(name) + '</span><span class="v2a-sig-pill is-' + lv + '">종합 ' + g + '</span></div>' +
    '<div class="v2a-sig-dscore">합산 점수 <b>' + v2aSignalSigned(r.score, 0, "") + '</b><span>유리 +1 · 관망 0 · 주의 −1 · 3개 합산</span></div>' +
    '<ul class="v2a-sig-drows">' +
      v2aSignalDetailRow("미분양", "is-" + u.level, v2aSignalInt(u.cur) + "호", v2aSignalSigned(u.pct, 1, "%"), u.grade, "전월비", uSub, "", v2aSignalWhyUnsold(u.level)) +
      v2aSignalDetailRow("매매거래량", "is-" + t.level, v2aSignalInt(t.cur) + "건", v2aSignalSigned(t.mom_pct, 1, "%"), t.grade, "전월비", tSub, "전년 " + v2aSignalSigned(t.yoy_pct, 1, "%"), v2aSignalWhyTxn(t, ru.txn)) +
      v2aSignalDetailRow("아파트 전세가율", "is-" + q.level, Number(q.cur).toFixed(1) + "%", v2aSignalSigned(q.chg, 1, "%p"), q.grade, "전월 대비", qSub, "", v2aSignalWhyRatio(q, ru.ratio)) +
    '</ul>';
}
function v2aSignalRowHtml(d, name, sel) {
  var r = d.provinces[name];
  if (!r) return "";
  var lv = r.final_level;
  var g = V2A_SIGNAL_GRADE[lv];
  var u = r.unsold, t = r.txn, q = r.ratio;
  var aria = name + " " + g + " · 미분양 " + v2aSignalSigned(u.pct, 1, "%") + " · 매매 " + v2aSignalSigned(t.mom_pct, 1, "%") + " (전년 " + v2aSignalSigned(t.yoy_pct, 1, "%") + ") · 전세가율 " + Number(q.cur).toFixed(1) + "% · 합산 " + v2aSignalSigned(r.score, 0, "");
  return '<button type="button" class="v2a-sig-row' + (name === sel ? ' is-sel' : '') + '" data-sig-region="' + v2aEsc(name) + '" data-sig-from="list" aria-pressed="' + (name === sel ? 'true' : 'false') + '" aria-label="' + v2aEsc(aria) + '">' +
    '<span class="v2a-sig-rn"><span class="v2a-sig-rn-top"><i class="v2a-sig-dot is-' + lv + '"></i><b>' + v2aEsc(name) + '</b></span><em>합산 ' + v2aSignalSigned(r.score, 0, "") + '</em></span>' +
    '<span class="v2a-sig-rv"><b class="is-' + u.level + '">' + v2aSignalSigned(u.pct, 1, "%") + '</b><em>' + v2aSignalInt(u.cur) + '호</em></span>' +
    '<span class="v2a-sig-rv"><b class="is-' + t.level + '">' + v2aSignalSigned(t.mom_pct, 1, "%") + '</b><em>전년 ' + v2aSignalSigned(t.yoy_pct, 1, "%") + '</em></span>' +
    '<span class="v2a-sig-rv"><b class="is-' + q.level + '">' + Number(q.cur).toFixed(1) + '%</b><em>전월 ' + v2aSignalSigned(q.chg, 1, "%p") + '</em></span>' +
    '<span class="v2a-sig-rf"><span class="v2a-sig-pill is-' + lv + '">' + g + '</span></span>' +
  '</button>';
}
function v2aSignalFootHtml(d) {
  var ru = d.rules || {};
  var u = ru.unsold || {}, tx = ru.txn || {}, ra = ru.ratio || {}, cb = ru.combine || {};
  var note = (d.summary && d.summary.note) ? d.summary.note : "’26.7월 행정구역 개편으로 광주·전남은 「전남광주」 합산 공표(17개 시·도 전체 반영)";
  var basis = d.basis || {};
  var src = "출처 · 국토교통부 " + (basis.molit_title ? basis.molit_title + (basis.molit_posted ? "(" + basis.molit_posted + " 발표)" : "") : "국토교통부 주택통계") + " · 한국부동산원 R-ONE " + (basis.rone_label ? basis.rone_label + " 전세가율" : "전세가율");
  var disc = d.disclaimer || "공개 통계를 규칙으로 해석한 참고 지표이며 투자 권유가 아니다.";
  return '<div class="v2a-sig-foot">' +
    '<div class="v2a-sig-foot-h">3신호 판정 규칙</div>' +
    '<ul class="v2a-sig-rules">' +
      '<li><b>미분양</b> 전월비 +' + v2aSignalNum(u.up_pct) + '% 이상 유리 · ' + v2aSignalNum(u.down_pct) + '% 이하 주의</li>' +
      '<li><b>매매거래량</b> 전년 동월비 +' + v2aSignalNum(tx.yoy_hot_pct) + '% 이상 주의 · 전월비 ' + v2aSignalNum(tx.mom_down_pct) + '% 이하 주의 · +' + v2aSignalNum(tx.mom_up_pct) + '% 이상(전년비 0% 미만) 유리 · 그 외 관망</li>' +
      '<li><b>아파트 전세가율</b> ' + v2aSignalNum(ra.high_pct) + '% 이상 주의 · ' + v2aSignalNum(ra.ok_min_pct) + '~' + v2aSignalNum(ra.high_pct) + '% 유리 · ' + v2aSignalNum(ra.watch_min_pct) + '~' + v2aSignalNum(ra.ok_min_pct) + '% 관망 · ' + v2aSignalNum(ra.watch_min_pct) + '% 미만 주의</li>' +
      '<li><b>종합</b> 유리 +1 · 관망 0 · 주의 −1 합산 → +' + v2aSignalNum(cb.g_min) + ' 이상 유리 · ' + v2aSignalNum(cb.r_max) + ' 이하 주의 · 그 외 관망</li>' +
    '</ul>' +
    '<p class="v2a-sig-note">' + v2aEsc(note) + '</p>' +
    '<p class="v2a-sig-src">' + v2aEsc(src) + '</p>' +
    '<p class="v2a-sig-disc">' + v2aEsc(disc) + '</p>' +
  '</div>';
}
function v2aSignalSvg(d, sel) {
  var out = [];
  out.push('<svg viewBox="0 0 358 336" role="group" aria-label="대한민국 16개 시·도 신호등 지도" xmlns="http://www.w3.org/2000/svg">');
  out.push('<defs>' +
    '<linearGradient id="v2aSigLand" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#FFFFFF"/><stop offset="1" stop-color="#E9F1FA"/></linearGradient>' +
    '<filter id="v2aSigShadow" x="-30%" y="-30%" width="160%" height="160%"><feDropShadow dx="0" dy="2.2" stdDeviation="2.4" flood-color="#0F172A" flood-opacity="0.14"/></filter>' +
    '<radialGradient id="v2aSigGlowG"><stop offset="0" stop-color="#34D399" stop-opacity="0.72"/><stop offset="1" stop-color="#34D399" stop-opacity="0"/></radialGradient>' +
    '<radialGradient id="v2aSigGlowY"><stop offset="0" stop-color="#FBBF24" stop-opacity="0.72"/><stop offset="1" stop-color="#FBBF24" stop-opacity="0"/></radialGradient>' +
    '<radialGradient id="v2aSigGlowR"><stop offset="0" stop-color="#FB7185" stop-opacity="0.72"/><stop offset="1" stop-color="#FB7185" stop-opacity="0"/></radialGradient>' +
  '</defs>');
  out.push('<path d="' + V2A_SIGNAL_KOREA + '" transform="translate(-144.6,-2.6) scale(1.8)" fill="url(#v2aSigLand)" stroke="#9FB3C8" stroke-width="0.62" stroke-linejoin="round" filter="url(#v2aSigShadow)"/>');
  out.push('<ellipse cx="134" cy="80" rx="25" ry="22" fill="#FFFFFF" fill-opacity="0.55" stroke="#94A3B8" stroke-width="1" stroke-dasharray="3 2.4"/>');
  out.push('<text x="134" y="48" text-anchor="middle" font-size="11" font-weight="800" fill="#64748B" stroke="#FBF7F0" stroke-width="3" stroke-linejoin="round" paint-order="stroke">수도권</text>');
  for (var m = 0; m < V2A_SIGNAL_METRO.length; m++) {
    var mn = V2A_SIGNAL_METRO[m];
    var mr = d.provinces[mn];
    var mp = V2A_SIGNAL_METRO_PINS[mn];
    if (!mr || !mp) continue;
    out.push('<circle cx="' + mp[0] + '" cy="' + mp[1] + '" r="11" fill="url(#v2aSigGlow' + mr.final_level.toUpperCase() + ')" pointer-events="none"/>' +
      '<circle cx="' + mp[0] + '" cy="' + mp[1] + '" r="4.4" fill="' + V2A_SIGNAL_COLOR[mr.final_level] + '" stroke="#FFFFFF" stroke-width="1.6" pointer-events="none"/>');
  }
  for (var i = 0; i < V2A_SIGNAL_ORDER.length; i++) {
    var name = V2A_SIGNAL_ORDER[i];
    if (V2A_SIGNAL_METRO.indexOf(name) !== -1) continue;
    var r = d.provinces[name];
    var xy = V2A_SIGNAL_PINS[name];
    var lb = V2A_SIGNAL_LABELS[name];
    if (!r || !xy || !lb) continue;
    var lv = r.final_level;
    var on = (name === sel);
    out.push('<g class="v2a-sig-pin' + (on ? ' is-sel' : '') + '" data-sig-region="' + v2aEsc(name) + '" data-sig-from="map" role="button" tabindex="0" aria-pressed="' + (on ? 'true' : 'false') + '" aria-label="' + v2aEsc(name + " " + V2A_SIGNAL_GRADE[lv] + " · 자세히 보기") + '">' +
      '<circle class="v2a-sig-hit" cx="' + xy[0] + '" cy="' + xy[1] + '" r="15"/>' +
      '<circle cx="' + xy[0] + '" cy="' + xy[1] + '" r="13" fill="url(#v2aSigGlow' + lv.toUpperCase() + ')" pointer-events="none"/>' +
      '<circle cx="' + xy[0] + '" cy="' + xy[1] + '" r="5.6" fill="' + V2A_SIGNAL_COLOR[lv] + '" stroke="#FFFFFF" stroke-width="1.7" pointer-events="none"/>' +
      '<circle class="v2a-sig-ring" cx="' + xy[0] + '" cy="' + xy[1] + '" r="9.8" fill="none" stroke="' + V2A_SIGNAL_COLOR[lv] + '" stroke-width="2" pointer-events="none"/>' +
      '<text class="v2a-sig-pinlbl" x="' + lb[0] + '" y="' + lb[1] + '" text-anchor="' + lb[2] + '" font-size="11.5" font-weight="800" fill="' + V2A_SIGNAL_TEXTCOLOR[lv] + '" stroke="#FBF7F0" stroke-width="3" stroke-linejoin="round" paint-order="stroke">' + v2aEsc(name) + '</text>' +
    '</g>');
  }
  out.push('</svg>');
  return out.join("");
}
function v2aSignalViewHtml(d) {
  var sel = __v2aSignal.sel || v2aSignalDefaultSel(d);
  var c = v2aSignalCounts(d);
  var basis = d.basis || {};
  var basisTxt = "국토부 " + (basis.molit_label || "-") + " · 부동산원 " + (basis.rone_label || "-");
  var pub = d.published_date ? (String(d.published_date) + " 기준") : "";
  var out = [];
  out.push('<div class="v2a-sig-head">');
  out.push('<div class="v2a-sig-for" role="note"><span class="v2a-sig-for-k">집 살 사람(매수자) 기준 신호등</span><span class="v2a-sig-for-h">초록 유리 = 매수에 유리 · 빨강 주의 = 매수 부담·위험</span></div>');
  out.push('<div class="v2a-sig-basisrow"><span class="v2a-sig-basis">기준 <b>' + v2aEsc(basisTxt) + '</b></span>' + (pub ? '<span class="v2a-sig-pub">' + v2aEsc(pub) + '</span>' : '') + '</div>');
  out.push('<div class="v2a-sig-chips" role="group" aria-label="전국 16개 시·도 신호 집계">' +
    '<span class="v2a-sig-chip is-g"><i></i>유리 <b>' + c.g + '</b>곳</span>' +
    '<span class="v2a-sig-chip is-y"><i></i>관망 <b>' + c.y + '</b>곳</span>' +
    '<span class="v2a-sig-chip is-r"><i></i>주의 <b>' + c.r + '</b>곳</span></div>');
  out.push('<p class="v2a-sig-lead">미분양·매매거래량·아파트 전세가율 세 신호를 <b>집 사는 사람 입장</b>에서 같은 규칙으로 판정한 전국 <b>16개 시·도</b> 지도예요. 핀이나 지역을 누르면 아래에 자세히 보여요.</p>');
  out.push('</div>');
  out.push('<div class="v2a-sig-metro" role="group" aria-label="수도권 확대 — 서울·인천·경기">');
  out.push('<div class="v2a-sig-metro-h"><b>수도권 확대</b><span>서울 · 인천 · 경기</span></div>');
  out.push('<div class="v2a-sig-metro-g">');
  for (var m = 0; m < V2A_SIGNAL_METRO.length; m++) out.push(v2aSignalMetroCellHtml(d, V2A_SIGNAL_METRO[m], sel));
  out.push('</div></div>');
  out.push('<div class="v2a-sig-mapcard">');
  out.push('<div class="v2a-sig-maplegend"><span><i class="v2a-sig-dot is-g"></i>유리</span><span><i class="v2a-sig-dot is-y"></i>관망</span><span><i class="v2a-sig-dot is-r"></i>주의</span><span class="v2a-sig-maptip">핀을 누르면 자세히</span></div>');
  out.push('<div class="v2a-sig-map" id="v2aSigMap">' + v2aSignalSvg(d, sel) + '</div>');
  out.push('</div>');
  out.push('<div class="v2a-sig-detail" id="v2aSigDetail" aria-live="polite">' + v2aSignalDetailHtml(d, sel) + '</div>');
  out.push('<div class="v2a-sig-listsec">');
  out.push('<div class="v2a-sig-sec-h"><b>16개 시·도 전체 요약</b><span>미분양 · 매매(전년) · 전세가율 · 합산</span></div>');
  out.push('<div class="v2a-sig-table">');
  out.push('<div class="v2a-sig-thead" aria-hidden="true"><span>지역 · 합산</span><span>미분양</span><span>매매거래량</span><span>전세가율</span><span>종합</span></div>');
  var order = d.provinces_order || V2A_SIGNAL_ORDER;
  for (var i = 0; i < order.length; i++) out.push(v2aSignalRowHtml(d, order[i], sel));
  out.push('</div></div>');
  out.push(v2aSignalFootHtml(d));
  return out.join("");
}
function v2aSignalHostBind(host) {
  if (!host) return;
  host.onclick = function(ev) {
    var t = ev && ev.target && ev.target.closest ? ev.target.closest("[data-sig-region]") : null;
    if (!t || !t.getAttribute) return;
    v2aSignalSelect(t.getAttribute("data-sig-region"), t.getAttribute("data-sig-from") || "map");
  };
  host.onkeydown = function(ev) {
    if (!ev || (ev.key !== "Enter" && ev.key !== " " && ev.key !== "Spacebar")) return;
    var t = ev.target && ev.target.closest ? ev.target.closest("[data-sig-region]") : null;
    if (!t || !t.getAttribute) return;
    if (String(t.tagName || "").toUpperCase() === "BUTTON") return;
    if (ev.preventDefault) ev.preventDefault();
    v2aSignalSelect(t.getAttribute("data-sig-region"), t.getAttribute("data-sig-from") || "map");
  };
}
function v2aRenderSignal() {
  var host = document.getElementById("v2aSignalBody");
  if (!host) return;
  var st = __v2aSignal;
  if (!st.data) {
    if (st.state === "error") {
      host.innerHTML = '<div class="v2a-sig-state"><b>최신 신호등을 불러오지 못했어요</b><p>숫자는 신호등을 불러온 뒤에만 보여 드려요. 잠시 뒤 다시 시도해 주세요.</p><button type="button" class="v2a-sig-retry" onclick="v2aSignalRetry()">다시 불러오기</button></div>';
    } else {
      host.innerHTML = '<div class="v2a-loading">신호등을 불러오는 중…</div>';
    }
    return;
  }
  if (!st.sel || !st.data.provinces[st.sel]) st.sel = v2aSignalDefaultSel(st.data);
  host.innerHTML = v2aSignalViewHtml(st.data);
  v2aSignalHostBind(host);
}

/* ── [내집 순위] 전용 화면(rank) — 기존 '내 조건'과 완전히 구분되는 다크+샴페인 골드 카드 발급기 ──
   진입 3경로: 홈 '내집 순위 확인' 카드(from=home) · 단지 상세 시트 '내집 순위 카드'(from=sheet) · 공유 직행 ?rank=<cid>(from=share)
   숫자는 전부 실데이터(ROWS · FULL_ROWS)에서만 계산한다:
   - 순위: 전용 평당가(타입 평균, v2aRankUnitPyeong) 높은순 — 동점은 앞 순위(앞 순위 수 = 나보다 비싼 단지 수 + 1), 전국 / 시·도(group) / 시군구(group+sgg)
     · 단지별 전용 평당가 = types(r[28]) 중 전용㎡>0·매매시세>0인 유효 타입들의 (매매시세/전용㎡×3.3058) 평균(만 원/전용평)
     · types가 없는 경량 행(data-lite)은 대표 평형(r[6]/r[25])으로 임시 계산하고, data.js(FULL_ROWS) 도착 뒤 다시 그린다
   - 같은 평형대 구 대장 대비 %: 같은 시군구 · 전용 ±5㎡ 평형(types) 중 최고가 단지 대비 — 분양권('(분)')·다른 면적 제외(사과 대 사과)
   - 최근 같은 평형대 실거래 · 전세가율: types의 rt_date/rt_price 중 최신(없으면 대표 실거래 r[23]/r[24])
   카드는 Canvas 2D 1080×1350 한 장으로 그리고, 화면 미리보기와 '이미지 저장' PNG가 같은 그림(단일 소스)이다. */
var V2A_RANK_CID = null;
var V2A_RANK_FROM = "home";
var V2A_RANK_EX_PRE = false;   /* [분양권 제외] 토글 — 기본 OFF(전체 포함). 켜면 순위 계산에서 분양권('(분)' 단지)을 뺀다 */
var V2A_RANK_SUGG = [];
var V2A_RANK_EXAMPLES = ["더샵남천프레스티지", "래미안대치팰리스", "반포자이", "헬리오시티"];
var V2A_RANK_GROUP_CITY = { SEOUL: "서울", BUSAN: "부산", DAEGU: "대구", DAEJEON: "대전", GWANGJU: "광주", ULSAN: "울산", METRO: "수도권", LOCAL: "지방" };
var V2A_RANK_GROUP_LABEL = { SEOUL: "서울", BUSAN: "부산시", DAEGU: "대구시", DAEJEON: "대전시", GWANGJU: "광주시", ULSAN: "울산시", METRO: "경기·인천", LOCAL: "지방" };
var V2A_RANK_BASE = "https://apt-radar-5gh.pages.dev/";
var V2A_RANK_W = 1080;
var V2A_RANK_H = 1350;
var __v2aRankCache = { rowsRef: null, fullRef: null, cid: "", exPre: null, data: null };
var __v2aRankTracked = {};
var __rnkGrainCv = null;

function v2aRankTrack(ev, props) {
  try { if (typeof window !== "undefined" && typeof window.radarTrack === "function") window.radarTrack(ev, props || {}); } catch (e) {}
}
function v2aRankDataDate() { return (typeof window !== "undefined" && window.DATA_DATE) ? String(window.DATA_DATE) : ""; }
function v2aRankAsOf() {
  var s = v2aRankDataDate();
  var m = s.match(/^(\d{4})\.(\d{1,2})/);
  return m ? (m[1] + "." + ("0" + m[2]).slice(-2)) : "";
}
/* 분양권 판별 — 단지명 끝이 '(분)'인 행만 분양권으로 본다. '분당·분수대'처럼 이름에 '분'이 들어간 일반 아파트는 건드리지 않는다. */
function v2aRankIsPresale(r) {
  var nm = (r && typeof r === "object") ? r[4] : r;
  return /\(분(?:양권?)?\)\s*$/.test(String(nm == null ? "" : nm));
}
function v2aRankIsBunyang(nm) { return v2aRankIsPresale(nm); }
function v2aRankPctText(rank, n) {
  rank = Number(rank) || 0; n = Number(n) || 0;
  if (!(n > 0) || !(rank > 0)) return "-";
  var v = Math.round(rank / n * 1000) / 10;
  if (v >= 100) return "100%";
  if (v < 1) return v.toFixed(1) + "%";
  return (Math.round(v) === v ? String(Math.round(v)) : v.toFixed(1)) + "%";
}
function v2aRankGroupCity(grp) { return V2A_RANK_GROUP_CITY[String(grp || "")] || ""; }
function v2aRankGroupLabel(grp) { return V2A_RANK_GROUP_LABEL[String(grp || "")] || ""; }
function v2aRankShareUrl(cid) { return V2A_RANK_BASE + "?rank=" + encodeURIComponent(String(cid)) + (V2A_RANK_EX_PRE ? "&ex_pre=1" : ""); }

/* 전용 평당가(만 원/전용평) — 단지 타입(r[28]: [전용㎡, 평형, 매매시세, 전세시세, 최근실거래일, 최근실거래가]) 중
   전용㎡>0·매매시세>0인 유효 타입들의 (매매시세 / 전용㎡ × 3.3058) 평균. 반올림 전 실수로 비교한다.
   types가 없는 경량 행(data-lite)은 대표 평형(r[6] / r[25])으로 임시 계산 — FULL_ROWS 도착 시 renderAll→v2aRender가 다시 그린다.
   전용면적 오기재 등으로 10억/평을 넘는 값은 순위에서 제외한다. */
var V2A_RANK_PY_M2 = 3.3058;
function v2aRankUnitPyeong(r) {
  if (!r) return 0;
  var ts = r[28], sum = 0, n = 0, i;
  if (ts && ts.length) {
    for (i = 0; i < ts.length; i++) {
      var t = ts[i]; if (!t) continue;
      var a = Number(t[0]) || 0, sv = Number(t[2]) || 0;
      if (a > 0 && sv > 0) { sum += (sv / a) * V2A_RANK_PY_M2; n++; }
    }
    if (n > 0) {
      var avg = sum / n;
      return (isFinite(avg) && avg > 0 && avg < 100000) ? avg : 0;
    }
  }
  var ra = Number(r[25]) || 0, rp = Number(r[6]) || 0;
  if (ra > 0 && rp > 0) {
    var v = (rp / ra) * V2A_RANK_PY_M2;
    if (isFinite(v) && v > 0 && v < 100000) return v;
  }
  return 0;
}
function v2aRankTypeCount(r) {
  var ts = r && r[28]; if (!ts || !ts.length) return 0;
  var n = 0;
  for (var i = 0; i < ts.length; i++) {
    var t = ts[i]; if (!t) continue;
    if ((Number(t[0]) || 0) > 0 && (Number(t[2]) || 0) > 0) n++;
  }
  return n;
}

/* 순위 계산 — ROWS(전국 3.5만 단지) 한 번 훑어 전국·시·도·시군구 순위, FULL_ROWS가 있으면 같은 평형대 대장·최근 실거래까지 */
function v2aRankCompute(cid) {
  if (!v2aDataReady()) return null;
  var key = String(cid == null ? "" : cid);
  var fullRef = (typeof window !== "undefined" && window.FULL_ROWS && window.FULL_ROWS.length) ? window.FULL_ROWS : null;
  var exPreWant = !!V2A_RANK_EX_PRE;
  if (__v2aRankCache.cid === key && __v2aRankCache.exPre === exPreWant && __v2aRankCache.rowsRef === ROWS && __v2aRankCache.fullRef === fullRef && __v2aRankCache.data) return __v2aRankCache.data;
  var d = null;
  if (typeof ROW_MAP !== "undefined" && ROW_MAP && ROW_MAP.get) d = ROW_MAP.get(key);
  if (!d) { for (var q = 0; q < ROWS.length; q++) { if (ROWS[q] && String(ROWS[q][0]) === key) { d = ROWS[q]; break; } } }
  if (!d) return null;
  var price = Number(d[6]) || 0;
  var unitPy = v2aRankUnitPyeong(d);
  if (!(unitPy > 0)) return null;
  var isPre = v2aRankIsPresale(d);
  /* 선택한 단지 자체가 분양권이면 빼면 순위가 없으니 전체 기준으로 계산하고 화면에서 안내한다 */
  var exPre = exPreWant && !isPre;
  var grp = String(d[1] || ""), sgg = String(d[2] || ""), emd = String(d[3] || "");
  var nNat = 0, hNat = 0, nGrp = 0, hGrp = 0, nSgg = 0, hSgg = 0, excNat = 0;
  for (var i = 0; i < ROWS.length; i++) {
    var r = ROWS[i]; if (!r) continue;
    var p = v2aRankUnitPyeong(r); if (!(p > 0)) continue;
    if (exPre && v2aRankIsPresale(r)) { excNat++; continue; }
    nNat++; if (p > unitPy + 1e-6) hNat++;
    if (String(r[1]) === grp) {
      nGrp++; if (p > unitPy + 1e-6) hGrp++;
      if (String(r[2]) === sgg) { nSgg++; if (p > unitPy + 1e-6) hSgg++; }
    }
  }
  var area = Number(d[25]) || 0;
  var out = {
    cid: key, name: String(d[4] || ""), sgg: sgg, emd: emd, group: grp,
    city: v2aRankGroupCity(grp), grpLabel: v2aRankGroupLabel(grp),
    area: area, pyeong: (typeof toSupplyPyeong === "function" ? toSupplyPyeong(area) : 0),
    built: String(d[27] || ""), hh: Number(d[5]) || 0, price: price, jRatio: Number(d[8]) || 0,
    unitPy: unitPy, unitPyRound: Math.round(unitPy), typeCount: v2aRankTypeCount(d),
    nat: { rank: hNat + 1, n: nNat }, grp: { rank: hGrp + 1, n: nGrp }, gu: { rank: hSgg + 1, n: nSgg },
    exPre: exPre, exPreWant: exPreWant, isPresale: isPre, excluded: excNat,
    full: !!fullRef, leader: null, deal: null
  };
  if (fullRef && area > 0) {
    var lo = area - 5, hi = area + 5, lbest = 0, lname = "", larea = 0, lcid = "";
    for (var j = 0; j < fullRef.length; j++) {
      var fr = fullRef[j]; if (!fr) continue;
      if (String(fr[1]) !== grp || String(fr[2]) !== sgg) continue;
      if (String(fr[0]) === key) continue;
      if (v2aRankIsBunyang(fr[4])) continue;
      var ts = fr[28]; if (!ts || !ts.length) continue;
      for (var t = 0; t < ts.length; t++) {
        var tp = ts[t]; if (!tp) continue;
        var ta = Number(tp[0]) || 0, tsv = Number(tp[2]) || 0;
        if (!(ta >= lo && ta <= hi) || !(tsv > 0)) continue;
        if (tsv > lbest) { lbest = tsv; lname = String(fr[4] || ""); larea = ta; lcid = String(fr[0]); }
      }
    }
    if (lbest > price) out.leader = { name: lname, sale: lbest, area: larea, cid: lcid, ratio: Math.round(price / lbest * 100), self: false };
    else out.leader = { name: out.name, sale: price, area: area, cid: key, ratio: 100, self: true };
  }
  var latest = null;
  if (fullRef && Array.isArray(d[28])) {
    for (var u = 0; u < d[28].length; u++) {
      var ty = d[28][u]; if (!ty) continue;
      var ua = Number(ty[0]) || 0, dt = String(ty[4] || ""), amt = Number(ty[5]) || 0;
      if (area > 0 && !(ua >= area - 5 && ua <= area + 5)) continue;
      if (!dt || !(amt > 0)) continue;
      if (!latest || dt > latest.date) latest = { date: dt, amt: amt, area: ua, rep: false };
    }
  }
  if (!latest) {
    var rdt = String(d[23] || ""), ramt = Number(d[24]) || 0;
    if (rdt && ramt > 0) latest = { date: rdt, amt: ramt, area: area, rep: true };
  }
  out.deal = latest;
  __v2aRankCache = { rowsRef: ROWS, fullRef: fullRef, cid: key, exPre: exPreWant, data: out };
  return out;
}

/* 자동완성 — 단지명·구·동 검색(가격 있는 단지만, 최대 8개) */
function v2aRankSuggest(q) {
  q = String(q || "").trim();
  if (!q || !v2aDataReady()) return [];
  var tokens = q.split(" ").map(cleanStr).filter(Boolean);
  function isSubseq(query, str) {
    var i = 0, j = 0;
    while (i < query.length && j < str.length) { if (query[i] === str[j]) i++; j++; }
    return i === query.length;
  }
  var out = [];
  for (var k = 0; k < ROWS.length; k++) {
    var r = ROWS[k]; if (!r || !(v2aRankUnitPyeong(r) > 0)) continue;
    var guShort = String(r[2] || "").replace("구", "").replace("시", "");
    var hay = cleanStr(String(r[2] || "") + " " + guShort + " " + String(r[3] || "") + " " + String(r[4] || ""));
    var ok = true;
    for (var t = 0; t < tokens.length; t++) {
      var tk = tokens[t];
      if (hay.indexOf(tk) !== -1) continue;
      if (tk.length >= 2 && isSubseq(tk, hay)) continue;
      ok = false; break;
    }
    if (ok) out.push(r);
  }
  var qn = cleanStr(q);
  function score(r) { var nm = cleanStr(r[4]); if (nm === qn) return 0; if (nm.indexOf(qn) === 0) return 1; if (nm.indexOf(qn) !== -1) return 2; return 3; }
  out.sort(function(a, b) {
    var ds = score(a) - score(b);
    if (ds) return ds;
    var pa = Number(a[6]) || 0, pb = Number(b[6]) || 0;
    if (pb !== pa) return pb - pa;
    return (Number(b[5]) || 0) - (Number(a[5]) || 0);
  });
  return out.slice(0, 8);
}
function v2aRankExampleRows() {
  var out = [];
  if (!v2aDataReady()) return out;
  for (var i = 0; i < V2A_RANK_EXAMPLES.length; i++) {
    var nm = V2A_RANK_EXAMPLES[i], hit = null;
    for (var k = 0; k < ROWS.length; k++) {
      var r = ROWS[k];
      if (r && String(r[4]) === nm && v2aRankUnitPyeong(r) > 0) { if (!hit || Number(r[6]) > Number(hit[6])) hit = r; }
    }
    if (hit) out.push(hit);
  }
  return out;
}
function v2aRankRenderChips() {
  var host = document.getElementById("rnkChips");
  if (!host) return;
  var rows = v2aRankExampleRows();
  var out = [];
  for (var i = 0; i < rows.length; i++) {
    var r = rows[i], cid = String(r[0]);
    var on = V2A_RANK_CID && String(V2A_RANK_CID) === cid;
    out.push('<button type="button" class="rnk-chip' + (on ? " on" : "") + '" data-rnk-cid="' + v2aEsc(cid) + '" onclick="v2aRankPick(this.getAttribute(\'data-rnk-cid\'))">' + v2aEsc(String(r[4])) + '</button>');
  }
  host.innerHTML = out.join("");
  host.hidden = !out.length;
}
function v2aRankSearch(val) {
  var inp = document.getElementById("rnkSearchInput");
  var v = String(val == null ? "" : val);
  if (inp && inp.value !== v) inp.value = v;
  var q = v.trim();
  var clr = document.getElementById("rnkSearchClear");
  if (clr) clr.hidden = !q;
  var drop = document.getElementById("rnkSearchDrop");
  if (!drop) return;
  if (!q) { drop.hidden = true; drop.innerHTML = ""; V2A_RANK_SUGG = []; return; }
  var list = v2aRankSuggest(q);
  V2A_RANK_SUGG = list;
  if (!list.length) { drop.innerHTML = '<div class="rnk-snone">검색 결과가 없어요 · 단지명이나 구·동으로 다시 찾아보세요</div>'; drop.hidden = false; return; }
  var out = [];
  for (var i = 0; i < list.length; i++) {
    var r = list[i], cid = String(r[0]);
    out.push('<button type="button" class="rnk-sitem" role="option" data-rnk-cid="' + v2aEsc(cid) + '" onclick="v2aRankPick(this.getAttribute(\'data-rnk-cid\'))">' +
      '<span class="rnk-si-name">' + v2aEsc(String(r[4] || "")) + '</span>' +
      '<span class="rnk-si-meta">' + v2aEsc(String(r[2] || "") + " " + String(r[3] || "")) + ' · <b>' + fmtEok(r[6]) + '</b></span></button>');
  }
  drop.innerHTML = out.join("");
  drop.hidden = false;
}
function v2aRankSearchKey(ev) {
  if (!ev) return;
  if (ev.key === "Enter") {
    if (V2A_RANK_SUGG && V2A_RANK_SUGG.length) { try { ev.preventDefault(); } catch (e) {} v2aRankPick(String(V2A_RANK_SUGG[0][0])); }
  } else if (ev.key === "Escape") { v2aRankSearchClear(); }
}
function v2aRankSearchClear() {
  var inp = document.getElementById("rnkSearchInput");
  if (inp) inp.value = "";
  var clr = document.getElementById("rnkSearchClear");
  if (clr) clr.hidden = true;
  var drop = document.getElementById("rnkSearchDrop");
  if (drop) { drop.hidden = true; drop.innerHTML = ""; }
  V2A_RANK_SUGG = [];
}
/* 공유 URL(?rank=<cid>) 동기화 — 순위 화면이면 현재 단지를 유지, 떠나면 rank 파라미터 제거 */
function v2aRankUrlSync(cid) {
  try {
    if (typeof window === "undefined" || !window.history || !window.URL) return;
    var u = new window.URL(window.location.href);
    if (cid) u.searchParams.set("rank", String(cid)); else u.searchParams.delete("rank");
    if (cid && V2A_RANK_EX_PRE) u.searchParams.set("ex_pre", "1"); else u.searchParams.delete("ex_pre");
    var next = u.pathname + (u.search ? u.search : "") + (u.hash || "");
    window.history.replaceState(window.history.state, "", next);
  } catch (e) {}
}
function v2aRankEnsureOn() {
  if (V2A_ON) return;
  V2A_ON = true;
  try { if (document.body && document.body.classList) document.body.classList.add("v2a-on"); } catch (e) {}
}
function v2aOpenRank(from) {
  V2A_RANK_CID = null;
  V2A_RANK_FROM = (from === "sheet" || from === "share") ? from : "home";
  v2aRankEnsureOn();
  v2aOpenView("rank");
}
function v2aRankOpenCid(cid, from) {
  cid = String(cid == null ? "" : cid);
  if (!cid) return;
  V2A_RANK_CID = cid;
  V2A_RANK_FROM = (from === "sheet" || from === "share") ? from : "home";
  v2aRankEnsureOn();
  v2aOpenView("rank");
}
function v2aOpenRankFromSheet() {
  var cid = "";
  try { cid = (typeof currentSheetCid !== "undefined" && currentSheetCid != null) ? String(currentSheetCid) : ""; } catch (e) { cid = ""; }
  if (!cid) return;
  try { if (typeof closeSheet === "function") closeSheet(); } catch (e2) {}
  v2aRankOpenCid(cid, "sheet");
}
function v2aRankBootFromUrl() {
  var rk = "", exPre = false;
  try {
    var sp = new URLSearchParams(location.search);
    rk = String(sp.get("rank") || "").trim();
    var xp = String(sp.get("ex_pre") || "").trim();
    exPre = (xp === "1" || xp === "true");
  } catch (e) { rk = ""; }
  if (!rk) return;
  V2A_RANK_CID = rk;
  V2A_RANK_EX_PRE = exPre;
  V2A_RANK_FROM = "share";
  v2aOpenView("rank");
}
function v2aRankToggleExPre() {
  V2A_RANK_EX_PRE = !V2A_RANK_EX_PRE;
  v2aRankUrlSync(V2A_RANK_CID);
  v2aRenderRank();
}
function v2aRankPick(cid) {
  cid = String(cid == null ? "" : cid);
  if (!cid) return;
  V2A_RANK_CID = cid;
  v2aRankSearchClear();
  v2aRankUrlSync(cid);
  if (V2A_VIEW !== "rank") { v2aOpenView("rank"); return; }
  v2aRenderRank();
  try { window.scrollTo(0, 0); } catch (e) {}
}
function v2aRankTrackView(R) {
  if (!R) return;
  if (__v2aRankTracked[R.cid]) return;
  __v2aRankTracked[R.cid] = 1;
  v2aRankTrack("rank_view", { cid: R.cid, region: String(R.group || "").toLowerCase(), sgg: R.sgg, from: V2A_RANK_FROM || "home" });
}
function v2aRankCurrent() {
  if (!V2A_RANK_CID) return null;
  try { return v2aRankCompute(V2A_RANK_CID); } catch (e) { return null; }
}
function v2aRankGoCondition() { v2aOpenView("input"); }
function v2aRankFocusSearch() {
  try { window.scrollTo(0, 0); } catch (e) {}
  var inp = document.getElementById("rnkSearchInput");
  if (inp && inp.focus) { try { inp.focus(); } catch (e2) {} }
}

var V2A_RANK_ICO_DL = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 4v10.5"/><path d="m7.6 10.6 4.4 4.4 4.4-4.4"/><path d="M5 19.2h14"/></svg>';
var V2A_RANK_ICO_SH = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="17.5" cy="5.5" r="2.4"/><circle cx="6.5" cy="12" r="2.4"/><circle cx="17.5" cy="18.5" r="2.4"/><path d="m8.6 10.8 6.8-4M8.6 13.2l6.8 4"/></svg>';

function v2aRankEmptyHtml() {
  return '<div class="rnk-empty" id="rnkEmpty">' +
    '<div class="rnk-empty-k"><span class="rnk-badge">내집</span>내집 순위 리포트</div>' +
    '<div class="rnk-empty-t">이미 집이 있다면,<br>우리 집은 전국에서 몇 위일까?</div>' +
    '<p class="rnk-empty-d">연봉·현금 입력 없이 단지명만 고르면 3초 만에 전국·시·도·시군구 상위 % 카드가 나와요.</p>' +
    '<ul class="rnk-empty-list">' +
      '<li><i aria-hidden="true"></i><span>전국 · 시·도 · 시군구 3단 순위 — 타입 평균 전용 평당가 기준</span></li>' +
      '<li><i aria-hidden="true"></i><span>같은 평형대 구 대장 대비 % · 최근 실거래 · 전세가율</span></li>' +
      '<li><i aria-hidden="true"></i><span>1080×1350 카드 이미지 저장 · 링크 공유</span></li>' +
    '</ul>' +
    '<p class="rnk-empty-d">위 검색창에 단지명을 넣거나 예시 단지를 눌러 보세요.</p>' +
    '</div>';
}

function v2aRankCardHtml(R) {
  var lbl = R.name + " 내집 순위 리포트 · " + (R.sgg || "") + " 상위 " + v2aRankPctText(R.gu.rank, R.gu.n) + (R.exPre ? " · 분양권 제외" : "");
  var preNote = (V2A_RANK_EX_PRE && R.isPresale)
    ? '<div class="rnk-prenote" id="rnkPreNote" role="status">선택한 단지는 분양권이에요 — 분양권 제외 시 순위에서 빠집니다. 지금은 전체 기준 순위예요.</div>'
    : '';
  return preNote + '<div class="rnk-cardwrap"><canvas id="rnkCanvas" class="rnk-canvas" width="' + V2A_RANK_W + '" height="' + V2A_RANK_H + '" role="img" aria-label="' + v2aEsc(lbl) + '"></canvas></div>' +
    '<div class="rnk-acts">' +
      '<button type="button" class="rnk-btn rnk-btn-save" id="rnkSaveBtn" onclick="v2aRankSaveImage()">' + V2A_RANK_ICO_DL + '이미지 저장</button>' +
      '<button type="button" class="rnk-btn rnk-btn-share" id="rnkShareBtn" onclick="v2aRankShareLink()">' + V2A_RANK_ICO_SH + '링크 공유</button>' +
    '</div>' +
    '<button type="button" class="rnk-ticket" id="rnkTicketBtn" onclick="v2aRankGoCondition()">이 집 팔고 갈아탄다면? 내 조건으로 위 단계 보기 <span class="rnk-arrow" aria-hidden="true">→</span></button>' +
    '<button type="button" class="rnk-again" id="rnkAgainBtn" onclick="v2aRankFocusSearch()">우리 집도 무료로 확인하기</button>' +
    '<p class="rnk-note">전국 아파트 ' + R.nat.n.toLocaleString() + '개 단지' + (R.exPre ? ' · 분양권 ' + R.excluded.toLocaleString() + '개 제외' : '') + ' · 타입 평균 전용 평당가 기준 · 상위 %는 해당 지역 단지 수 대비 순위 비율</p>';
}

function v2aRenderRank() {
  var host = document.getElementById("rnkBody");
  if (!host) return;
  var asofEl = document.getElementById("rnkAsofYm");
  if (asofEl) asofEl.textContent = v2aRankAsOf() || "-";
  var tg = document.getElementById("rnkExPreToggle");
  if (tg) {
    if (V2A_RANK_EX_PRE) tg.classList.add("on"); else tg.classList.remove("on");
    tg.setAttribute("aria-checked", V2A_RANK_EX_PRE ? "true" : "false");
  }
  v2aRankRenderChips();
  if (!v2aDataReady()) { host.innerHTML = '<div class="rnk-loading">불러오는 중…</div>'; return; }
  if (!V2A_RANK_CID) { host.innerHTML = v2aRankEmptyHtml(); return; }
  var R = v2aRankCompute(V2A_RANK_CID);
  if (!R) {
    host.innerHTML = '<div class="rnk-empty"><div class="rnk-empty-k"><span class="rnk-badge">내집</span>내집 순위 리포트</div><div class="rnk-empty-t">이 단지의 순위 정보를 찾지 못했어요</div><div class="rnk-empty-d">단지명을 다시 검색해 주세요. 매매 시세가 있는 아파트만 순위를 매겨요.</div></div>';
    return;
  }
  host.innerHTML = v2aRankCardHtml(R);
  var cv = document.getElementById("rnkCanvas");
  if (cv) { try { v2aRankDrawCanvas(cv, R); } catch (e) {} }
  v2aRankTrackView(R);
}

function v2aRankSaveImage() {
  try {
    var R = v2aRankCurrent();
    if (!R) return;
    if (!R.full) { try { showAppToast("실거래 데이터를 불러오는 중이에요. 잠시 후 다시 시도해 주세요"); } catch (e0) {} return; }
    var cv = document.createElement("canvas");
    cv.width = V2A_RANK_W; cv.height = V2A_RANK_H;
    v2aRankDrawCanvas(cv, R);
    var dataUrl = cv.toDataURL("image/png");
    var safe = String(R.name || "내집").replace(/[\\/:*?"<>|]/g, "").slice(0, 40);
    if (typeof flexDownloadDataUrl === "function") flexDownloadDataUrl(dataUrl, "내집순위_" + safe + ".png");
    v2aRankTrack("rank_card_save", { cid: R.cid, region: String(R.group || "").toLowerCase(), from: V2A_RANK_FROM || "home" });
    try { showAppToast("내집 순위 카드를 저장했어요"); } catch (e1) {}
  } catch (err) {
    try { showAppToast("이미지를 저장하지 못했어요. 잠시 후 다시 시도해 주세요"); } catch (e2) {}
  }
}
function v2aRankShareText(R, link) {
  return R.name + " · " + (R.sgg || "") + " " + R.gu.n.toLocaleString() + "개 단지 중 " + R.gu.rank.toLocaleString() + "위 (상위 " + v2aRankPctText(R.gu.rank, R.gu.n) + (R.exPre ? " · 분양권 제외" : "") + ")\n" +
    "전국 " + R.nat.n.toLocaleString() + "개 단지 중 " + R.nat.rank.toLocaleString() + "위 · 내집컷 내집 순위\n" + link;
}
function v2aRankShareLink() {
  try {
    var R = v2aRankCurrent();
    if (!R) return;
    var link = v2aRankShareUrl(R.cid);
    var text = v2aRankShareText(R, link);
    var base = { cid: R.cid, region: String(R.group || "").toLowerCase(), from: V2A_RANK_FROM || "home" };
    function copied() {
      v2aRankTrack("rank_share_link", { cid: base.cid, region: base.region, from: base.from, mode: "copy" });
      try { showAppToast("내집 순위 링크를 복사했어요"); } catch (e1) {}
    }
    if (typeof navigator !== "undefined" && typeof navigator.share === "function") {
      var pd;
      try { pd = navigator.share({ title: "내집컷 · " + R.name + " 내집 순위", text: text, url: link }); } catch (errSync) { pd = null; }
      if (pd && typeof pd.then === "function") {
        pd.then(function() {
          v2aRankTrack("rank_share_link", { cid: base.cid, region: base.region, from: base.from, mode: "native" });
        }).catch(function(err) {
          if (err && (err.name === "AbortError" || err.name === "NotAllowedError")) return;
          var pr1 = (typeof copyTextToClipboard === "function") ? copyTextToClipboard(text) : null;
          if (pr1 && typeof pr1.then === "function") pr1.then(function(ok) { if (ok) copied(); }); else copied();
        });
        return;
      }
    }
    var pr2 = (typeof copyTextToClipboard === "function") ? copyTextToClipboard(text) : null;
    if (pr2 && typeof pr2.then === "function") {
      pr2.then(function(ok) {
        if (ok) copied();
        else { try { showAppToast("링크를 복사하지 못했어요. 주소창 링크를 쓰셔도 돼요"); } catch (e3) {} }
      });
    } else copied();
  } catch (err) {
    try { showAppToast("링크를 공유하지 못했어요. 잠시 후 다시 시도해 주세요"); } catch (e2) {}
  }
}

/* ── 내집 순위 카드 Canvas 2D(1080×1350) — 승인 시안(다크 흑청 + 샴페인 골드) 그대로 ── */
function rnkRR(ctx, x, y, w, h, r) {
  r = Math.min(r, w / 2, h / 2);
  ctx.beginPath();
  ctx.moveTo(x + r, y);
  ctx.lineTo(x + w - r, y); ctx.arcTo(x + w, y, x + w, y + r, r);
  ctx.lineTo(x + w, y + h - r); ctx.arcTo(x + w, y + h, x + w - r, y + h, r);
  ctx.lineTo(x + r, y + h); ctx.arcTo(x, y + h, x, y + h - r, r);
  ctx.lineTo(x, y + r); ctx.arcTo(x, y, x + r, y, r);
  ctx.closePath();
}
function rnkFont(weight, px) { return weight + " " + px + "px -apple-system, BlinkMacSystemFont, 'Apple SD Gothic Neo', 'Noto Sans KR', 'Malgun Gothic', sans-serif"; }
function rnkSetFont(ctx, weight, px, baseline) { ctx.font = rnkFont(weight, px); ctx.textBaseline = baseline || "alphabetic"; ctx.textAlign = "left"; }
function rnkSpacedW(ctx, text, sp) {
  text = String(text == null ? "" : text);
  if (!sp) return ctx.measureText(text).width;
  var w = 0;
  for (var i = 0; i < text.length; i++) w += ctx.measureText(text.charAt(i)).width + sp;
  return Math.max(0, w - sp);
}
function rnkSpaced(ctx, text, x, y, sp) {
  text = String(text == null ? "" : text);
  if (!sp) { ctx.fillText(text, x, y); return x + ctx.measureText(text).width; }
  var cur = x;
  for (var i = 0; i < text.length; i++) { var ch = text.charAt(i); ctx.fillText(ch, cur, y); cur += ctx.measureText(ch).width + sp; }
  return cur - sp;
}
function rnkFitSize(ctx, text, maxW, weight, px, minPx, sp) {
  var size = px;
  while (size > minPx) {
    ctx.font = rnkFont(weight, size);
    if (rnkSpacedW(ctx, text, sp || 0) <= maxW) break;
    size -= 2;
  }
  ctx.font = rnkFont(weight, size);
  return size;
}
function rnkGoldGrad(ctx, yTop, yBot) {
  var g = ctx.createLinearGradient(0, yTop, 0, yBot);
  g.addColorStop(0, "#FFF9E6"); g.addColorStop(0.20, "#F6E1AE"); g.addColorStop(0.42, "#E7C584");
  g.addColorStop(0.63, "#C0955A"); g.addColorStop(0.79, "#9C733C"); g.addColorStop(0.90, "#D8B678"); g.addColorStop(1, "#F3DFAE");
  return g;
}
function rnkWrapLines(ctx, text, maxW) {
  var words = String(text || "").split(" ");
  var lines = [], cur = "";
  for (var i = 0; i < words.length; i++) {
    var cand = cur ? (cur + " " + words[i]) : words[i];
    if (!cur || ctx.measureText(cand).width <= maxW) cur = cand;
    else { lines.push(cur); cur = words[i]; }
  }
  if (cur) lines.push(cur);
  var out = [];
  for (var k = 0; k < lines.length; k++) {
    var ln = lines[k];
    if (ctx.measureText(ln).width <= maxW) { out.push(ln); continue; }
    var t = "";
    for (var j = 0; j < ln.length; j++) {
      if (t && ctx.measureText(t + ln.charAt(j)).width > maxW) { out.push(t); t = ln.charAt(j); }
      else t += ln.charAt(j);
    }
    if (t) out.push(t);
  }
  return out;
}
function rnkGrain(ctx, W, H) {
  if (!__rnkGrainCv && typeof document !== "undefined" && document.createElement) {
    var c = document.createElement("canvas"); c.width = 256; c.height = 256;
    var cc = c.getContext && c.getContext("2d");
    if (cc && cc.createImageData) {
      var im = cc.createImageData(256, 256), dd = im.data, seed = 20261231;
      for (var i = 0; i < dd.length; i += 4) {
        seed = (seed * 1664525 + 1013904223) >>> 0;
        var v = (seed >>> 24) & 255;
        dd[i] = v; dd[i + 1] = v; dd[i + 2] = v; dd[i + 3] = 255;
      }
      cc.putImageData(im, 0, 0);
      __rnkGrainCv = c;
    }
  }
  if (!__rnkGrainCv || !ctx.createPattern) return;
  var pat = ctx.createPattern(__rnkGrainCv, "repeat");
  if (!pat) return;
  ctx.save(); ctx.globalCompositeOperation = "overlay"; ctx.globalAlpha = 0.10; ctx.fillStyle = pat; ctx.fillRect(0, 0, W, H); ctx.restore();
}
function rnkCellBox(ctx, x, y, w, h, on) {
  ctx.save();
  rnkRR(ctx, x + 0.5, y + 0.5, w - 1, h - 1, 14);
  var g = ctx.createLinearGradient(0, y, 0, y + h);
  if (on) { g.addColorStop(0, "rgba(230,198,135,.16)"); g.addColorStop(1, "rgba(230,198,135,.035)"); }
  else { g.addColorStop(0, "rgba(244,239,228,.045)"); g.addColorStop(1, "rgba(244,239,228,.015)"); }
  ctx.fillStyle = g; ctx.fill();
  ctx.lineWidth = 1;
  ctx.strokeStyle = on ? "rgba(230,198,135,.58)" : "rgba(230,198,135,.18)";
  if (on) { ctx.shadowColor = "rgba(230,198,135,.10)"; ctx.shadowBlur = 30; }
  ctx.stroke();
  ctx.restore();
}

function v2aRankDrawCanvas(cv, R) {
  if (!cv || !R || !cv.getContext) return;
  var ctx = cv.getContext("2d");
  if (!ctx) return;
  var W = V2A_RANK_W, H = V2A_RANK_H, PAD = 82, CW = W - PAD * 2;
  var asof = v2aRankAsOf(), dateStr = v2aRankDataDate();
  ctx.setTransform(1, 0, 0, 1, 0, 0);
  ctx.globalAlpha = 1; ctx.globalCompositeOperation = "source-over"; ctx.setLineDash([]);
  ctx.clearRect(0, 0, W, H);
  /* 1) 배경 */
  var bg = ctx.createLinearGradient(0, 0, 0, H);
  bg.addColorStop(0, "#0C1119"); bg.addColorStop(0.46, "#0B0F17"); bg.addColorStop(1, "#090D14");
  ctx.fillStyle = bg; ctx.fillRect(0, 0, W, H);
  var rg = ctx.createRadialGradient(W * 0.86, -H * 0.06, 0, W * 0.86, -H * 0.06, 760);
  rg.addColorStop(0, "rgba(230,198,135,.16)"); rg.addColorStop(0.62, "rgba(230,198,135,0)");
  ctx.fillStyle = rg; ctx.fillRect(0, 0, W, H);
  rg = ctx.createRadialGradient(-W * 0.08, H * 1.04, 0, -W * 0.08, H * 1.04, 820);
  rg.addColorStop(0, "rgba(120,148,196,.10)"); rg.addColorStop(0.6, "rgba(120,148,196,0)");
  ctx.fillStyle = rg; ctx.fillRect(0, 0, W, H);
  var vg = ctx.createRadialGradient(W * 0.5, H * 0.4, 0, W * 0.5, H * 0.4, 680);
  vg.addColorStop(0.5, "rgba(4,7,12,0)"); vg.addColorStop(1, "rgba(4,7,12,.52)");
  ctx.fillStyle = vg; ctx.fillRect(0, 0, W, H);
  rnkGrain(ctx, W, H);
  /* 2) 헤어라인 프레임 + 코너 틱 */
  ctx.save();
  ctx.lineWidth = 1;
  ctx.strokeStyle = "rgba(230,198,135,.34)"; ctx.strokeRect(34.5, 34.5, W - 69, H - 69);
  ctx.strokeStyle = "rgba(230,198,135,.09)"; ctx.strokeRect(42.5, 42.5, W - 85, H - 85);
  ctx.strokeStyle = "#E6C687"; ctx.lineWidth = 2;
  var ck = 22, mg = 33;
  var corners = [[mg, mg, 1, 1], [W - mg, mg, -1, 1], [mg, H - mg, 1, -1], [W - mg, H - mg, -1, -1]];
  for (var ci = 0; ci < corners.length; ci++) {
    var cn = corners[ci];
    ctx.beginPath(); ctx.moveTo(cn[0] + cn[2] * ck, cn[1]); ctx.lineTo(cn[0], cn[1]); ctx.lineTo(cn[0], cn[1] + cn[3] * ck); ctx.stroke();
  }
  ctx.restore();
  /* 3) 상단 바 — [내집] 내집 순위 리포트 ───── 기준 2026.12 */
  var topY = 74, topH = 46;
  rnkSetFont(ctx, 900, 29, "middle");
  var bW = Math.round(rnkSpacedW(ctx, "내집", 0.9) + 38);
  var bGrad = ctx.createLinearGradient(0, topY, 0, topY + topH);
  bGrad.addColorStop(0, "#FAEBC5"); bGrad.addColorStop(0.44, "#E7C68A"); bGrad.addColorStop(1, "#CFA765");
  ctx.save();
  ctx.shadowColor = "rgba(230,198,135,.30)"; ctx.shadowBlur = 14; ctx.shadowOffsetY = 2;
  rnkRR(ctx, PAD, topY, bW, topH, 8); ctx.fillStyle = bGrad; ctx.fill();
  ctx.restore();
  ctx.fillStyle = "#14100A";
  rnkSpaced(ctx, "내집", PAD + 19, topY + topH / 2 + 1, 0.9);
  rnkSetFont(ctx, 760, 26, "middle");
  var repX = PAD + bW + 16;
  ctx.fillStyle = "rgba(244,239,228,.90)";
  var repEnd = rnkSpaced(ctx, "내집 순위 리포트", repX, topY + topH / 2 + 2, 1.4);
  /* 분양권 제외 기준일 때만 — 상단 바에 작은 아웃라인 필(과하지 않게 1개) */
  if (R.exPre) {
    var prePillTxt = "분양권 제외";
    rnkSetFont(ctx, 720, 19, "middle");
    var prePillW = Math.round(rnkSpacedW(ctx, prePillTxt, 0.9) + 26);
    var prePillH = 32, prePillX = repEnd + 16, prePillY = Math.round(topY + (topH - prePillH) / 2);
    rnkRR(ctx, prePillX, prePillY, prePillW, prePillH, 16);
    ctx.fillStyle = "rgba(230,198,135,.13)"; ctx.fill();
    ctx.lineWidth = 1; ctx.strokeStyle = "rgba(230,198,135,.55)"; ctx.stroke();
    ctx.fillStyle = "rgba(243,226,189,.96)";
    rnkSpaced(ctx, prePillTxt, prePillX + 13, topY + topH / 2 + 2, 0.9);
    repEnd = prePillX + prePillW;
  }
  var asofTxt = "기준 " + asof;
  rnkSetFont(ctx, 650, 22, "middle");
  var asofW = rnkSpacedW(ctx, asofTxt, 0.6);
  var asofX = PAD + CW - asofW;
  ctx.fillStyle = "rgba(230,198,135,.78)";
  rnkSpaced(ctx, asofTxt, asofX, topY + topH / 2 + 2, 0.6);
  var hlX0 = repEnd + 22, hlX1 = asofX - 22;
  if (hlX1 > hlX0 + 20) {
    var hlG = ctx.createLinearGradient(hlX0, 0, hlX1, 0);
    hlG.addColorStop(0, "rgba(230,198,135,.42)"); hlG.addColorStop(1, "rgba(230,198,135,0)");
    ctx.fillStyle = hlG; ctx.fillRect(hlX0, topY + topH / 2, hlX1 - hlX0, 1);
  }
  /* 4) 단지 헤더 */
  var y = 150;
  ctx.save(); ctx.translate(PAD + 4, y + 15); ctx.rotate(Math.PI / 4); ctx.fillStyle = "#E6C687"; ctx.fillRect(-3.5, -3.5, 7, 7); ctx.restore();
  rnkSetFont(ctx, 720, 27, "alphabetic");
  ctx.fillStyle = "#E6C687";
  var eyebrow = [[R.city, R.sgg].filter(Boolean).join(" "), R.emd].filter(Boolean).join(" · ");
  rnkSpaced(ctx, eyebrow, PAD + 19, y + 27, 1.4);
  y += 48;
  var nameSize = 82;
  while (nameSize > 44) {
    ctx.font = rnkFont(900, nameSize);
    if (rnkSpacedW(ctx, R.name, -nameSize * 0.03) <= CW) break;
    nameSize -= 2;
  }
  rnkSetFont(ctx, 900, nameSize, "alphabetic");
  ctx.fillStyle = "#F7F3EA";
  rnkSpaced(ctx, R.name, PAD, y + Math.round(nameSize * 0.86), -nameSize * 0.03);
  y += Math.round(nameSize * 1.04) + 12;
  /* meta */
  var metaParts = [];
  if (R.area > 0) metaParts.push({ t: "전용 " + R.area + "㎡", b: true });
  if (R.pyeong > 0) metaParts.push({ t: "약 " + R.pyeong + "평형", b: false });
  if (R.built) metaParts.push({ t: /^\d{4}/.test(R.built) ? (R.built + " 준공") : R.built, b: false });
  if (R.hh > 0) metaParts.push({ t: R.hh.toLocaleString() + "세대", b: true });
  var metaSize = 26;
  function metaW(sz) {
    var w = 0;
    for (var mi = 0; mi < metaParts.length; mi++) {
      if (mi > 0) { rnkSetFont(ctx, 400, sz, "alphabetic"); w += ctx.measureText(" · ").width; }
      rnkSetFont(ctx, metaParts[mi].b ? 760 : 560, sz, "alphabetic");
      w += ctx.measureText(metaParts[mi].t).width;
    }
    return w;
  }
  while (metaSize > 16 && metaW(metaSize) > CW) metaSize -= 1;
  var mx = PAD, metaBase = y + Math.round(metaSize * 0.86);
  for (var mj = 0; mj < metaParts.length; mj++) {
    if (mj > 0) { rnkSetFont(ctx, 400, metaSize, "alphabetic"); ctx.fillStyle = "rgba(230,198,135,.45)"; ctx.fillText(" · ", mx, metaBase); mx += ctx.measureText(" · ").width; }
    rnkSetFont(ctx, metaParts[mj].b ? 760 : 560, metaSize, "alphabetic");
    ctx.fillStyle = metaParts[mj].b ? "rgba(244,239,228,.86)" : "rgba(244,239,228,.62)";
    ctx.fillText(metaParts[mj].t, mx, metaBase); mx += ctx.measureText(metaParts[mj].t).width;
  }
  y += Math.round(metaSize * 1.3) + 30;
  /* 5) 히어로 — {시군구} 상위 X.X% + N개 단지 중 M위 + 골드 게이지 */
  var leadTxt = (R.sgg || R.grpLabel || "전국") + " 상위";
  var leadSize = rnkFitSize(ctx, leadTxt, CW, 840, 74, 40, 0);
  rnkSetFont(ctx, 840, leadSize, "alphabetic"); ctx.fillStyle = "#F7F3EA";
  ctx.fillText(leadTxt, PAD, y + Math.round(leadSize * 0.86));
  y += Math.round(leadSize * 1.02) + 4;
  var bigTop = y;
  var pctTxt = v2aRankPctText(R.gu.rank, R.gu.n);
  var pctNum = pctTxt.replace("%", "");
  var skTxt = (R.sgg || "") + " " + R.gu.n.toLocaleString() + "개 단지 중";
  var svNum = R.gu.rank.toLocaleString();
  var pyManTxt = Math.round(R.unitPy).toLocaleString() + "만 원";
  var ssPre = "전용 평당 약 ", ssPost = " 기준";
  var ss2Txt = "매매 " + fmtEok(R.price) + (R.typeCount > 0 ? " · 타입 " + R.typeCount + "개 평균" : "");
  rnkSetFont(ctx, 640, 22, "alphabetic"); var skW = rnkSpacedW(ctx, skTxt, 0.8);
  rnkSetFont(ctx, 900, 104, "alphabetic"); var svNumW = ctx.measureText(svNum).width;
  rnkSetFont(ctx, 760, 28, "alphabetic"); var svUnitW = ctx.measureText("위").width;
  rnkSetFont(ctx, 560, 21, "alphabetic"); var ssAW = ctx.measureText(ssPre).width;
  rnkSetFont(ctx, 780, 21, "alphabetic"); var ssBW = ctx.measureText(pyManTxt).width;
  rnkSetFont(ctx, 560, 21, "alphabetic"); var ssCW = ctx.measureText(ssPost).width;
  var ssW = ssAW + ssBW + ssCW;
  rnkSetFont(ctx, 540, 17, "alphabetic"); var ss2W = ctx.measureText(ss2Txt).width;
  var svW = svNumW + 7 + svUnitW;
  var sideW = Math.max(skW, svW, ssW, ss2W, 110);
  var numSize = 266, gapN = 10;
  var maxNumW = CW - sideW - 16;
  while (numSize > 110) {
    rnkSetFont(ctx, 900, numSize, "alphabetic"); var wN = rnkSpacedW(ctx, pctNum, -numSize * 0.055);
    rnkSetFont(ctx, 850, Math.round(numSize * 0.466), "alphabetic"); var wP = rnkSpacedW(ctx, "%", -1);
    if (wN + gapN + wP <= maxNumW) break;
    numSize -= 6;
  }
  var pctSize = Math.round(numSize * 0.466);
  var base = bigTop + Math.round(numSize * 0.78);
  ctx.save();
  ctx.shadowColor = "rgba(230,198,135,.22)"; ctx.shadowBlur = 26; ctx.shadowOffsetY = 6;
  rnkSetFont(ctx, 900, numSize, "alphabetic");
  ctx.fillStyle = rnkGoldGrad(ctx, base - Math.round(numSize * 0.73), base + Math.round(numSize * 0.05));
  var nEnd = rnkSpaced(ctx, pctNum, PAD, base, -numSize * 0.055);
  rnkSetFont(ctx, 850, pctSize, "alphabetic");
  ctx.fillStyle = rnkGoldGrad(ctx, base - Math.round(pctSize * 0.73), base + Math.round(pctSize * 0.05));
  rnkSpaced(ctx, "%", nEnd + gapN, base, -1);
  ctx.restore();
  /* 히어로 우측: N개 단지 중 / M위 / 전용 평당 약 X만 원 기준 / 매매 시세 · 타입 평균 */
  var bigH = Math.round(numSize * 0.86);
  var sRight = PAD + CW;
  var sideBottom = bigTop + bigH - 24;
  var ss2Base = sideBottom;
  var ssBase = ss2Base - Math.round(17 * 1.35) - 5;
  var svBase = ssBase - Math.round(21 * 1.3) - 6;
  var skBase = svBase - Math.round(104 * 0.8) - 8;
  var svSize = 104;
  if (svW > sideW) {
    while (svSize > 48) {
      rnkSetFont(ctx, 900, svSize, "alphabetic"); var tw = ctx.measureText(svNum).width;
      rnkSetFont(ctx, 760, Math.max(18, Math.round(svSize * 0.27)), "alphabetic"); tw += 7 + ctx.measureText("위").width;
      if (tw <= sideW) break;
      svSize -= 4;
    }
  }
  rnkSetFont(ctx, 640, 22, "alphabetic"); ctx.fillStyle = "rgba(244,239,228,.55)";
  rnkSpaced(ctx, skTxt, sRight - skW, skBase, 0.8);
  ctx.save();
  ctx.shadowColor = "rgba(230,198,135,.16)"; ctx.shadowBlur = 16; ctx.shadowOffsetY = 4;
  rnkSetFont(ctx, 900, svSize, "alphabetic");
  var svNumW2 = ctx.measureText(svNum).width;
  rnkSetFont(ctx, 760, Math.max(18, Math.round(svSize * 0.27)), "alphabetic");
  var svUnitW2 = ctx.measureText("위").width;
  var svX = sRight - (svNumW2 + 7 + svUnitW2);
  rnkSetFont(ctx, 900, svSize, "alphabetic");
  ctx.fillStyle = rnkGoldGrad(ctx, svBase - Math.round(svSize * 0.8), svBase + 4);
  ctx.fillText(svNum, svX, svBase);
  rnkSetFont(ctx, 760, Math.max(18, Math.round(svSize * 0.27)), "alphabetic");
  ctx.fillStyle = "rgba(244,239,228,.62)";
  ctx.fillText("위", svX + svNumW2 + 7, svBase);
  ctx.restore();
  var ssX = sRight - ssW;
  rnkSetFont(ctx, 560, 21, "alphabetic"); ctx.fillStyle = "rgba(244,239,228,.58)";
  ctx.fillText(ssPre, ssX, ssBase);
  rnkSetFont(ctx, 780, 21, "alphabetic"); ctx.fillStyle = "rgba(230,198,135,.96)";
  ctx.fillText(pyManTxt, ssX + ssAW, ssBase);
  rnkSetFont(ctx, 560, 21, "alphabetic"); ctx.fillStyle = "rgba(244,239,228,.58)";
  ctx.fillText(ssPost, ssX + ssAW + ssBW, ssBase);
  rnkSetFont(ctx, 540, 17, "alphabetic"); ctx.fillStyle = "rgba(244,239,228,.48)";
  ctx.fillText(ss2Txt, sRight - ss2W, ss2Base);
  /* 게이지 */
  var gy = bigTop + bigH + 16;
  rnkRR(ctx, PAD, gy, CW, 8, 4); ctx.fillStyle = "rgba(244,239,228,.10)"; ctx.fill();
  var rankPct = R.gu.rank / Math.max(1, R.gu.n) * 100;
  var fillW = Math.max(26, Math.round(CW * Math.min(100, rankPct) / 100));
  ctx.save();
  ctx.shadowColor = "rgba(240,215,158,.55)"; ctx.shadowBlur = 18;
  rnkRR(ctx, PAD, gy, fillW, 8, 4);
  var fg = ctx.createLinearGradient(PAD, 0, PAD + fillW, 0);
  fg.addColorStop(0, "#B78C4E"); fg.addColorStop(0.55, "#EAD09A"); fg.addColorStop(1, "#FFF4D6");
  ctx.fillStyle = fg; ctx.fill();
  ctx.restore();
  var pinX = PAD + fillW;
  ctx.save();
  ctx.translate(pinX, gy + 4); ctx.rotate(Math.PI / 4);
  ctx.shadowColor = "rgba(11,15,23,.9)"; ctx.shadowBlur = 0; ctx.fillStyle = "#0B0F17"; ctx.fillRect(-13, -13, 26, 26);
  var pinG = ctx.createLinearGradient(-9, -9, 9, 9);
  pinG.addColorStop(0, "#FFF4D6"); pinG.addColorStop(0.5, "#E6C687"); pinG.addColorStop(1, "#B78C4E");
  ctx.shadowColor = "rgba(240,215,158,.65)"; ctx.shadowBlur = 18;
  ctx.fillStyle = pinG; ctx.fillRect(-9, -9, 18, 18);
  ctx.restore();
  var endsBase = gy + 8 + 12 + 17;
  rnkSetFont(ctx, 600, 21, "alphabetic"); ctx.fillStyle = "rgba(244,239,228,.46)";
  var hiEndTxt = "하위 100%";
  ctx.fillText(hiEndTxt, PAD + CW - ctx.measureText(hiEndTxt).width, endsBase);
  rnkSetFont(ctx, 720, 21, "alphabetic"); ctx.fillStyle = "rgba(230,198,135,.88)";
  ctx.fillText("최상위 " + Math.floor(rankPct) + "%", PAD, endsBase);
  /* 6) 3단 그리드 — 전국 / 시·도 / 시군구 */
  var gridTop = endsBase + 26;
  var gap = 14, cellW = Math.floor((CW - gap * 2) / 3), cellH = 136;
  var cells = [
    { k: "전국", r: R.nat, on: false },
    { k: R.grpLabel || "시·도", r: R.grp, on: false },
    { k: R.sgg || "시군구", r: R.gu, on: true }
  ];
  for (var gi = 0; gi < 3; gi++) {
    var cx = PAD + gi * (cellW + gap), ce = cells[gi];
    rnkCellBox(ctx, cx, gridTop, cellW, cellH, ce.on);
    var ipx = cx + 22;
    ctx.save(); ctx.translate(ipx + 3, gridTop + 18 + 10); ctx.rotate(Math.PI / 4);
    ctx.fillStyle = ce.on ? "rgba(230,198,135,.9)" : "rgba(230,198,135,.7)"; ctx.fillRect(-3, -3, 6, 6); ctx.restore();
    rnkSetFont(ctx, 680, 23, "alphabetic"); ctx.fillStyle = ce.on ? "rgba(244,239,228,.92)" : "rgba(230,198,135,.82)";
    rnkSpaced(ctx, ce.k, ipx + 14, gridTop + 18 + 20, 1.2);
    var vTxt = v2aRankPctText(ce.r.rank, ce.r.n);
    var vBase = gridTop + cellH - 18 - 27 - 10;
    rnkSetFont(ctx, 780, 28, "alphabetic");
    ctx.fillStyle = ce.on ? "rgba(244,239,228,.74)" : "rgba(244,239,228,.66)";
    ctx.fillText("상위", ipx, vBase);
    var wPre = ctx.measureText("상위").width + 7;
    var vSize = rnkFitSize(ctx, vTxt, cellW - 40 - wPre, 880, 50, 26, 0);
    rnkSetFont(ctx, 880, vSize, "alphabetic");
    if (ce.on) ctx.fillStyle = rnkGoldGrad(ctx, vBase - Math.round(vSize * 0.8), vBase + 6);
    else ctx.fillStyle = "#F7F3EA";
    rnkSpaced(ctx, vTxt, ipx + wPre, vBase, -vSize * 0.03);
    var sBase = gridTop + cellH - 18 - 4;
    rnkSetFont(ctx, 760, 21, "alphabetic"); ctx.fillStyle = "rgba(244,239,228,.86)";
    var rankTxt = ce.r.rank.toLocaleString() + "위";
    ctx.fillText(rankTxt, ipx, sBase);
    var rw = ctx.measureText(rankTxt).width;
    rnkSetFont(ctx, 580, 21, "alphabetic"); ctx.fillStyle = "rgba(244,239,228,.52)";
    ctx.fillText(" / " + ce.r.n.toLocaleString() + "개", ipx + rw, sBase);
  }
  /* 7) 실전 비교 2칸 — 같은 평형대 구 대장 대비 % · 최근 실거래 · 전세가율 */
  var cmpTop = gridTop + cellH + 16;
  var cw2 = Math.floor((CW - gap) / 2), ch2 = 142;
  var bandTxt = R.area > 0 ? (Math.floor(R.area) + "㎡") : "대표 평형";
  var k1 = (R.sgg || "") + " " + bandTxt + " 대장 대비";
  rnkCellBox(ctx, PAD, cmpTop, cw2, ch2, false);
  var k1Size = rnkFitSize(ctx, k1, cw2 - 44, 680, 22, 14, 1);
  rnkSetFont(ctx, 680, k1Size, "alphabetic"); ctx.fillStyle = "rgba(230,198,135,.82)";
  rnkSpaced(ctx, k1, PAD + 22, cmpTop + 17 + 18, 1);
  var v1Base = cmpTop + 17 + 27 + 8 + 40;
  if (!R.full) {
    rnkSetFont(ctx, 760, 26, "alphabetic"); ctx.fillStyle = "rgba(244,239,228,.45)";
    ctx.fillText("불러오는 중", PAD + 22, v1Base - 10);
    rnkSetFont(ctx, 580, 20, "alphabetic"); ctx.fillStyle = "rgba(244,239,228,.48)";
    ctx.fillText("실거래 데이터를 불러오는 중", PAD + 22, cmpTop + ch2 - 17 - 4);
  } else if (!R.leader) {
    rnkSetFont(ctx, 880, 50, "alphabetic"); ctx.fillStyle = "#F7F3EA";
    ctx.fillText("—", PAD + 22, v1Base);
    rnkSetFont(ctx, 580, 20, "alphabetic"); ctx.fillStyle = "rgba(244,239,228,.55)";
    ctx.fillText("같은 평형대 비교 단지 없음", PAD + 22, cmpTop + ch2 - 17 - 4);
  } else {
    rnkSetFont(ctx, 880, 52, "alphabetic"); ctx.fillStyle = "#F7F3EA";
    ctx.fillText(R.leader.ratio + "%", PAD + 22, v1Base + 2);
    var l2txt = (R.leader.self ? "이 단지가 " + bandTxt + " 대장" : R.leader.name) + "  " + fmtEok(R.leader.sale);
    var l2Size = rnkFitSize(ctx, l2txt, cw2 - 44, 760, 21, 13, 0);
    rnkSetFont(ctx, 760, l2Size, "alphabetic"); ctx.fillStyle = "rgba(244,239,228,.88)";
    ctx.fillText(l2txt, PAD + 22, cmpTop + ch2 - 17 - 4);
  }
  /* 칸 2 — 최근 실거래 · 전세가율 */
  var x2 = PAD + cw2 + gap;
  var k2 = "최근 " + (R.area > 0 ? (Math.floor(R.area) + "㎡ ") : "") + "실거래 · 전세가율";
  rnkCellBox(ctx, x2, cmpTop, cw2, ch2, false);
  var k2Size = rnkFitSize(ctx, k2, cw2 - 44, 680, 22, 14, 0.8);
  rnkSetFont(ctx, 680, k2Size, "alphabetic"); ctx.fillStyle = "rgba(230,198,135,.82)";
  rnkSpaced(ctx, k2, x2 + 22, cmpTop + 17 + 18, 0.8);
  var s2Base = cmpTop + ch2 - 17 - 4;
  if (!R.full) {
    rnkSetFont(ctx, 760, 26, "alphabetic"); ctx.fillStyle = "rgba(244,239,228,.45)";
    ctx.fillText("불러오는 중", x2 + 22, v1Base - 10);
    rnkSetFont(ctx, 580, 20, "alphabetic"); ctx.fillStyle = "rgba(244,239,228,.48)";
    ctx.fillText("실거래 데이터를 불러오는 중", x2 + 22, s2Base);
  } else {
    if (R.deal) {
      var dSize = rnkFitSize(ctx, fmtEok(R.deal.amt), cw2 - 44, 880, 52, 30, 0);
      rnkSetFont(ctx, 880, dSize, "alphabetic"); ctx.fillStyle = "#F7F3EA";
      ctx.fillText(fmtEok(R.deal.amt), x2 + 22, v1Base + 2);
      var jTxt = R.jRatio > 0 ? ("전세가율 " + R.jRatio + "%") : "전세 데이터 없음";
      var s2Txt = jTxt + " · " + R.deal.date;
      rnkSetFont(ctx, 580, 21, "alphabetic"); ctx.fillStyle = "rgba(244,239,228,.55)";
      var tail = " · " + R.deal.date;
      var s2Size = rnkFitSize(ctx, s2Txt, cw2 - 44, 580, 21, 13, 0);
      rnkSetFont(ctx, 580, s2Size, "alphabetic");
      var j2w = ctx.measureText(jTxt).width;
      /* 전세가율 · 실거래일 줄은 같은 칸의 다른 텍스트처럼 좌측 정렬(textAlign='left') */
      ctx.textAlign = "left";
      ctx.fillText(jTxt, x2 + 22, s2Base);
      ctx.fillText(tail, x2 + 22 + j2w, s2Base);
    } else {
      rnkSetFont(ctx, 760, 30, "alphabetic"); ctx.fillStyle = "rgba(244,239,228,.6)";
      ctx.fillText("최근 실거래 없음", x2 + 22, v1Base);
      rnkSetFont(ctx, 580, 21, "alphabetic"); ctx.fillStyle = "rgba(244,239,228,.55)";
      ctx.fillText(R.jRatio > 0 ? ("전세가율 " + R.jRatio + "%") : "전세 데이터 없음", x2 + 22, s2Base);
    }
  }
  /* 8) 티켓 CTA 바 + 푸터(하단 고정) */
  var footSize = 18, footLH = Math.round(footSize * 1.36);
  var footTxt = "전국 아파트 " + R.nat.n.toLocaleString() + "개 단지" + (R.exPre ? " · 분양권 제외 기준" : "") + " · 타입 평균 전용 평당가 기준 · 상위 %는 해당 지역 단지 수 대비 순위 비율" + (dateStr ? " · " + dateStr : "") + " 내집컷";
  rnkSetFont(ctx, 520, footSize, "alphabetic");
  var footLines = rnkWrapLines(ctx, footTxt, CW);
  while (footLines.length > 1 && footSize > 13) {
    footSize -= 1;
    rnkSetFont(ctx, 520, footSize, "alphabetic");
    footLines = rnkWrapLines(ctx, footTxt, CW);
  }
  if (footLines.length > 2) footLines = footLines.slice(0, 2);
  footLH = Math.round(footSize * 1.36);
  var contentBottom = H - 48;
  var footTop = contentBottom - footLines.length * footLH;
  var ticketH = 129;
  var ticketBottom = footTop - 15;
  var ticketTop = ticketBottom - ticketH;
  ctx.save();
  rnkRR(ctx, PAD + 0.5, ticketTop + 0.5, CW - 1, ticketH - 1, 16);
  var tg = ctx.createLinearGradient(0, ticketTop, 0, ticketTop + ticketH);
  tg.addColorStop(0, "rgba(230,198,135,.17)"); tg.addColorStop(1, "rgba(230,198,135,.045)");
  ctx.fillStyle = tg; ctx.fill();
  ctx.lineWidth = 1; ctx.strokeStyle = "rgba(230,198,135,.50)";
  ctx.shadowColor = "rgba(230,198,135,.09)"; ctx.shadowBlur = 36;
  ctx.stroke();
  ctx.restore();
  for (var ni = 0; ni < 2; ni++) {
    var nx = ni === 0 ? PAD : PAD + CW;
    ctx.beginPath(); ctx.arc(nx, ticketTop + ticketH / 2, 11, 0, Math.PI * 2);
    ctx.fillStyle = "#0B0F17"; ctx.fill();
    ctx.lineWidth = 1; ctx.strokeStyle = "rgba(230,198,135,.50)"; ctx.stroke();
  }
  var l1a = "이 집 팔고 갈아탄다면? 내 조건으로 위 단계 보기";
  var l1Size = rnkFitSize(ctx, l1a, CW - 52 - 40, 840, 31, 18, -0.6);
  var l1Base = ticketTop + 19 + Math.round(l1Size * 0.86);
  rnkSetFont(ctx, 840, l1Size, "alphabetic"); ctx.fillStyle = "#FBF4E2";
  var l1w = rnkSpaced(ctx, l1a, PAD + 26, l1Base, -0.6);
  rnkSetFont(ctx, 800, l1Size, "alphabetic"); ctx.fillStyle = "#E6C687";
  ctx.fillText("→", l1w + 10, l1Base);
  var divY = ticketTop + 70;
  ctx.save(); ctx.setLineDash([4, 5]); ctx.lineWidth = 1; ctx.strokeStyle = "rgba(230,198,135,.30)";
  ctx.beginPath(); ctx.moveTo(PAD + 26, divY); ctx.lineTo(PAD + CW - 26, divY); ctx.stroke(); ctx.restore();
  var l2Base = divY + 11 + Math.round(23 * 0.86);
  var l2Left1 = "우리 집도 무료로 확인하기", l2Dot = " · ", l2Brand = "내집컷";
  var l2Right = "naejipcut · apt-radar-5gh.pages.dev";
  var l2Max = CW - 52;
  var l2Size = 23;
  while (l2Size > 15) {
    rnkSetFont(ctx, 760, l2Size, "alphabetic"); var wa = ctx.measureText(l2Left1).width + ctx.measureText(l2Dot).width + ctx.measureText(l2Brand).width;
    rnkSetFont(ctx, 620, Math.round(l2Size * 0.91), "alphabetic"); var wb = ctx.measureText(l2Right).width;
    if (wa + 14 + wb <= l2Max) break;
    l2Size -= 1;
  }
  rnkSetFont(ctx, 760, l2Size, "alphabetic"); ctx.fillStyle = "rgba(244,239,228,.92)";
  var lx = PAD + 26;
  ctx.fillText(l2Left1, lx, l2Base); lx += ctx.measureText(l2Left1).width;
  ctx.fillStyle = "#E6C687"; ctx.fillText(l2Dot, lx, l2Base); lx += ctx.measureText(l2Dot).width;
  ctx.fillStyle = "rgba(244,239,228,.92)"; ctx.fillText(l2Brand, lx, l2Base);
  rnkSetFont(ctx, 620, Math.round(l2Size * 0.91), "alphabetic"); ctx.fillStyle = "rgba(230,198,135,.82)";
  var urW = ctx.measureText(l2Right).width;
  ctx.fillText(l2Right, PAD + CW - 26 - urW, l2Base + 1);
  /* 푸터 */
  rnkSetFont(ctx, 520, footSize, "alphabetic"); ctx.fillStyle = "rgba(244,239,228,.46)";
  for (var fi = 0; fi < footLines.length; fi++) ctx.fillText(footLines[fi], PAD, footTop + Math.round(footSize * 0.86) + fi * footLH);
}

'''
APP_JS_CODE = APP_JS_CODE.replace("/* __V2A_HOME_JS__ */", V2A_JS, 1)
APP_JS_CODE = APP_JS_CODE.replace("__BRAND_TAGLINE_JSON__", json.dumps(BRAND_TAGLINE, ensure_ascii=False))
APP_JS_CODE = APP_JS_CODE.replace("__BRAND_TAGLINE_LEAD_JSON__", json.dumps(BRAND_TAGLINE_LEAD, ensure_ascii=False))
APP_JS_CODE = APP_JS_CODE.replace("__BRAND_TAGLINE_GOLD_JSON__", json.dumps(BRAND_TAGLINE_GOLD, ensure_ascii=False))
APP_JS_CODE = APP_JS_CODE.replace("__BRAND_TAGLINE_GOLD_HEX_JSON__", json.dumps(FLEX_CARD_TAGLINE_GOLD_HEX))


def ny2027_ram_paths():
    def _spiral(cx, cy, r0, r1, a0_deg, sweep_deg, steps=140):
        pts = []
        for i in range(steps + 1):
            t = i / steps
            a = math.radians(a0_deg + sweep_deg * t)
            r = r0 + (r1 - r0) * t
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
        return pts

    def _to_path(pts, mirror=False):
        out = []
        for i, (x, y) in enumerate(pts):
            if mirror:
                x = 64 - x
            out.append(("M" if i == 0 else "L") + ("%.2f %.2f" % (x, y)))
        return "".join(out)

    horn_l = _to_path(_spiral(14.8, 23.5, 10.6, 3.0, -22, -540))
    horn_r = _to_path(_spiral(14.8, 23.5, 10.6, 3.0, -22, -540), mirror=True)
    face = ("M32 15.5 C28.2 15.5 24.4 18.3 23.8 23.2 C23.3 27.5 24.6 31.2 26.8 34.4 "
            "C28.8 37.4 29.9 41 30.4 45.2 C30.7 47.8 31.1 50.4 32 51.6 "
            "C32.9 50.4 33.3 47.8 33.6 45.2 C34.1 41 35.2 37.4 37.2 34.4 "
            "C39.4 31.2 40.7 27.5 40.2 23.2 C39.6 18.3 35.8 15.5 32 15.5 Z")
    return {"hornL": horn_l, "hornR": horn_r, "face": face}


NY2027_RAM_PATHS = ny2027_ram_paths()
APP_JS_CODE = APP_JS_CODE.replace("__NY2027_RAM_PATHS_JSON__", json.dumps(NY2027_RAM_PATHS, ensure_ascii=False))


def ny2027_hero_ram_svg():
    """히어로 배지용 18px 램 헤드 단일 선 SVG (stroke 2.9, 원형 링 없음)."""
    p = NY2027_RAM_PATHS
    return ('<svg class="ny-ram" viewBox="0 0 64 64" fill="none" aria-hidden="true" focusable="false">'
            '<path d="%s" fill="none" stroke="currentColor" stroke-width="2.9" stroke-linecap="round" stroke-linejoin="round"/>'
            '<path d="%s" fill="none" stroke="currentColor" stroke-width="2.9" stroke-linecap="round" stroke-linejoin="round"/>'
            '<path d="%s" fill="none" stroke="currentColor" stroke-width="2.9" stroke-linecap="round" stroke-linejoin="round"/>'
            '<circle cx="27.6" cy="28.4" r="1.15" fill="currentColor"/><circle cx="36.4" cy="28.4" r="1.15" fill="currentColor"/>'
            '</svg>') % (p["hornL"], p["hornR"], p["face"])


# ── V2A 홈(첫 화면 A안 · 37행 3인 합의) ──────────────────────────────
# 37행 합의: ① 담백한 '내 월급 기준 컷' 에디토리얼 톤(무거운 단어 금지) ② 성적표 카드 닥은 입력·저장 전
# 맨 뒤 비활성 → 저장 후 골드 활성 ③ 단지 수는 실데이터(len(items)/ROWS.length) 바인딩(하드코딩 금지)
# - 처음 방문: 다크 히어로 판정 티저(예시 배지 + 실데이터 계산) + 테라코타 CTA 1방 + 4아이콘 도크
# - 저장 후 재방문(jikno_saved_condition): 내 기준 판정 대시보드 + 성적표 카드 골드 활성
# - 2027 정미년 배지: 딥 네이비 + 매트 샴페인 골드 테두리 + 램 단일 선 + 테라코타 未 인장(시즌 게이트 안에서만)
V2A_EXAMPLE_CASH = 20000      # 예시 보유 현금(만 원)
V2A_EXAMPLE_INC = 7700        # 예시 연소득(만 원) → 세후 월 520만 추정 (7,700 × 81% ÷ 12)
V2A_EXAMPLE_SALE_CAP = 60000  # 예시 대표 단지 상한(6억) — 실데이터에서 이 이하 최고 적격 단지
V2A_MGMT_MAN = 60             # 관리비 월 가정(만 원) — 첫 방문 예시·재방문 대시보드 공통


def v2a_net_monthly_man(annual_inc_man):
    """app.js estimateNetMonthlyMan 미러 — 연봉 구간별 실수령률(88/84/81/78/73/68%)로 세후 월 환산."""
    a = float(annual_inc_man or 0)
    if a <= 0:
        return 0
    rate = 0.88 if a <= 4000 else 0.84 if a <= 6000 else 0.81 if a <= 8000 else 0.78 if a <= 10000 else 0.73 if a <= 15000 else 0.68
    return int(math.floor(a * rate / 12.0 + 0.5))


def v2a_verdict_for(pct):
    """월급 부담률(원리금 ÷ 세후 월) 3단 판정 — app.js v2aVerdictFor 미러 (25% 이하 안정 · 42% 이하 주의 · 초과 위험)."""
    p = float(pct or 0)
    if p <= 25:
        return "safe", "안정"
    if p <= 42:
        return "warn", "주의"
    return "risk", "위험"


def v2a_eok_short(man):
    """예시 문구용 짧은 금액 표기: 60000 → '6억', 58300 → '5.8억'."""
    man = float(man or 0)
    if man <= 0:
        return "0원"
    r = round(man / 10000.0, 1)
    if abs(r - round(r)) < 1e-9:
        return f"{int(round(r))}억"
    return f"{r:.1f}억"


# ── 앵커링 대비: '은행 최대 한도' vs '월급이 편한 안전 컷' (실데이터·SSOT 공식 그대로) ──
# - 은행 최대 한도: 대출(LTV·DSR)·취득세·중개보수를 넣고 보유 현금으로 살 수 있는 최대 매매가
# - 월급이 편한 안전 컷: 월 원리금(4.0%·30년)이 세후 월급의 25%(v2a_verdict_for '안정' 경계) 이하인 최대 매매가
# 가정: 실거주 · 비규제(무주택/1주택 LTV 70% · 다주택 60%) · DSR 40% · 전용 84㎡ · 취득세·중개보수 포함.
V2A_ANCHOR_MAX_MAN = 600000   # 탐색 상한(만 원) — 60억
V2A_ANCHOR_AREA = 84.0        # 대표 전용면적(㎡) — 국평
V2A_ANCHOR_GROUP = "SEOUL"    # 수도권 비규제 기준(생애최초 70% 상한 등 보수적 가정)


def v2a_anchor_for(cond):
    """조건(현금·연소득·주택수·생애최초·월 실수령)으로 앵커링 대비 두 값을 SSOT 공식으로 계산한다.
    은행 최대 한도와 안전 컷 모두 같은 calc_real_cash_info_man·_calc_pmt_man만 쓴다. GAP 이면 None."""
    c = cond or {}
    if str(c.get("mode") or "LIVE").upper() == "GAP":
        return None
    cash = max(0, int(round(float(c.get("cash") or 0))))
    inc = max(0, int(round(float(c.get("inc") or 0))))
    houses = int(c.get("houses") or 1)
    if houses < 1:
        houses = 1
    first = 1 if c.get("first") else 0
    net = max(0, int(round(float(c.get("net") or 0))))
    if net <= 0:
        net = v2a_net_monthly_man(inc)

    def _info(price):
        return calc_real_cash_info_man(price, V2A_ANCHOR_AREA, False, V2A_ANCHOR_GROUP,
                                       houses=houses, first_home=first, income_man=inc, mode="LIVE")

    def _max_by(ok, hi):
        lo, hi2 = 0, int(hi)
        while lo < hi2:
            mid = (lo + hi2 + 1) // 2
            if ok(mid):
                lo = mid
            else:
                hi2 = mid - 1
        return lo

    bank = _max_by(lambda p: _info(p)["real_cash"] <= cash, V2A_ANCHOR_MAX_MAN)
    if bank <= 0:
        return None
    bank_loan = int(round(_info(bank)["loan"]))
    out = {"ok": True, "cash": cash, "inc": inc, "houses": houses, "first": first, "net_man": net,
           "bank_max": bank, "bank_loan": bank_loan, "safe_max": 0, "safe_loan": 0, "safe_pmt": 0,
           "safe_pct": 0, "ratio_pct": 0, "has_safe": False}
    if net > 0:
        def _safe_ok(p):
            pmt = _calc_pmt_man(_info(p)["loan"], 4.0, 30)
            pct = int(math.floor(pmt / float(net) * 100.0 + 0.5))
            return v2a_verdict_for(pct)[0] == "safe"

        safe = _max_by(_safe_ok, bank)
        if safe > 0:
            safe_loan = int(round(_info(safe)["loan"]))
            safe_pmt = _calc_pmt_man(safe_loan, 4.0, 30)
            safe_pct = int(math.floor(safe_pmt / float(net) * 100.0 + 0.5))
            out.update({"safe_max": safe, "safe_loan": safe_loan, "safe_pmt": safe_pmt, "safe_pct": safe_pct,
                        "ratio_pct": int(math.floor(safe / float(bank) * 100.0 + 0.5)), "has_safe": True})
    return out


V2A_ANCHOR_TITLE = "실거주 · 비규제(무주택/1주택 LTV 70% · 다주택 60%) · DSR 40% · 4.0%·30년 · 취득세·중개보수 포함 · 전용 84㎡ 기준"


def v2a_anchor_html(a):
    """앵커링 대비 블록(HTML) — 첫 방문 예시 카드·재방문 홈·버틸 수 있는 집 요약이 같은 구조를 쓴다."""
    if not a or not a.get("ok") or not a.get("bank_max"):
        return ""
    bank_s = v2a_eok_short(a["bank_max"])
    aria = "은행 최대 한도 " + bank_s
    rows = ['<div class="v2a-arow"><span class="v2a-ak">은행 최대 한도</span><b class="v2a-av v2a-av-bank">' + bank_s + '</b></div>']
    if a.get("has_safe"):
        safe_s = v2a_eok_short(a["safe_max"])
        ratio = max(0, min(100, int(a.get("ratio_pct") or 0)))
        aria += " 대비 월급이 편한 안전 컷 " + safe_s
        rows.append('<div class="v2a-arow v2a-arow-safe"><span class="v2a-ak">월급이 편한 안전 컷</span><b class="v2a-av v2a-av-safe">' + safe_s + '</b></div>')
        rows.append('<div class="v2a-abar" aria-hidden="true"><i style="width:' + str(ratio) + '%"></i></div>')
        if ratio >= 100:
            cap = "최대 한도까지 월급 부담률 25% 이내예요"
        else:
            cap = "더 비싼 집도 대출은 나옵니다 — 월급 25% 안에서 버티는 컷"
    else:
        cap = "연봉을 넣으면 월급이 편한 안전 컷까지 계산해요"
    rows.append('<div class="v2a-acap">' + cap + '</div>')
    return ('<div class="v2a-anchor" role="group" aria-label="' + aria + '" title="' + V2A_ANCHOR_TITLE + '">'
            + "".join(rows) + '</div>')


def v2a_example_teaser(rows_data):
    """처음 방문 판정 티저 예시 — 실제 rows_data에서 calc_real_cash_info_man(SSOT)·_calc_pmt_man으로 계산.
    조건: 현금 2억 · 연소득 7,700만(세후 월 520만 추정) · 실거주 · 무주택, 6억 이하 최고 적격 단지."""
    net = v2a_net_monthly_man(V2A_EXAMPLE_INC)
    # 예시 조건(현금 2억 · 연소득 7,700만 · 무주택 실거주)의 앵커링 대비 — 은행 최대 한도 vs 월급이 편한 안전 컷
    anchor_ex = v2a_anchor_for({"mode": "LIVE", "cash": V2A_EXAMPLE_CASH, "inc": V2A_EXAMPLE_INC, "houses": 1, "first": 0, "net": 0})
    best = None
    for r in rows_data or []:
        try:
            sale = float(r[6] or 0)
            hh = int(r[5] or 0)
            area = float(r[25] or 0) or 84.0
            is_toheo = int(r[26] or 0) == 1
        except (TypeError, ValueError, IndexError):
            continue
        if hh < 300 or sale <= 0 or sale > V2A_EXAMPLE_SALE_CAP or is_toheo:
            continue
        info = calc_real_cash_info_man(sale, area, is_toheo, str(r[1] or ""), houses=1, first_home=0,
                                       income_man=V2A_EXAMPLE_INC, mode="LIVE")
        if info["blocked"] or info["nodata"]:
            continue
        if not (0 < info["real_cash"] <= V2A_EXAMPLE_CASH):
            continue
        key = (sale, hh)
        if best is None or key > best[0]:
            best = (key, r, info)
    if best is None:
        # 데이터에서 후보를 못 찾으면 가정값으로 같은 문장을 유지한다(예시 배지로 표시)
        pmt = 201
        net_v = net or 520
        pct = int(math.floor(pmt / float(net_v) * 100.0 + 0.5))
        vk, vt = v2a_verdict_for(pct)
        return {"ok": False, "sale": 60000, "sale_short": "6억", "net_man": net_v, "pmt": pmt,
                "mgmt": V2A_MGMT_MAN, "remain": net_v - pmt - V2A_MGMT_MAN, "pct": pct,
                "verdict_key": vk, "verdict_txt": vt, "anchor": anchor_ex,
                "note": "실거래 6억 단지 기준 예시 · 현금 2억 · 연소득 7,700만(세후 월 520만 추정) · 관리비 60만 가정"}
    _key, row, info = best
    sale = int(round(float(row[6])))
    pmt = _calc_pmt_man(info["loan"], 4.0, 30)
    pct = int(math.floor(pmt / float(net) * 100.0 + 0.5)) if net > 0 else 0
    remain = net - pmt - V2A_MGMT_MAN
    vk, vt = v2a_verdict_for(pct)
    sgg_parts = str(row[2] or "").split()
    sgg_short = sgg_parts[-1] if sgg_parts else ""
    where = (sgg_short + " " + str(row[3] or "")).strip()
    note = ("실거래 %s 단지(%s) 기준 · 현금 2억 · 연소득 7,700만 → 세후 월 %d만 추정 · 관리비 %d만 가정"
            % (v2a_eok_short(sale), where, net, V2A_MGMT_MAN))
    return {"ok": True, "sale": sale, "sale_short": v2a_eok_short(sale), "net_man": net, "pmt": pmt,
            "mgmt": V2A_MGMT_MAN, "remain": remain, "pct": pct, "verdict_key": vk, "verdict_txt": vt,
            "anchor": anchor_ex, "note": note}


V2A_ICO_ARROW = ('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" '
                 'stroke-linejoin="round" aria-hidden="true"><path d="M4.5 12h14.5"/><path d="m13 6 6 6-6 6"/></svg>')
V2A_ICO_WARN = ('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" '
                'stroke-linejoin="round" aria-hidden="true"><path d="M12 4.2 3.2 19.4h17.6L12 4.2Z"/>'
                '<path d="M12 10v4.2"/><circle cx="12" cy="16.9" r=".6" fill="currentColor"/></svg>')
V2A_ICO_CHECK = ('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" '
                 'stroke-linejoin="round" aria-hidden="true"><path d="M4.5 12.5 9.6 17.5 19.5 6.8"/></svg>')


def v2a_year_badge_html():
    """2027 정미년 배지: 딥 네이비 필 + 매트 샴페인 골드 테두리 + 미니 양(丁未) 단일 선 + 테라코타 未 인장.
    기본은 숨김(.v2a-year display:none) — body.ny2027-season(시즌 게이트 20261226~20270107 KST·?ny2027=1)일 때만 노출."""
    p = NY2027_RAM_PATHS
    ram = ('<svg class="v2a-ram" viewBox="0 0 64 64" fill="none" aria-hidden="true" focusable="false">'
           '<path d="%s" fill="none" stroke="currentColor" stroke-width="3.1" stroke-linecap="round" stroke-linejoin="round"/>'
           '<path d="%s" fill="none" stroke="currentColor" stroke-width="3.1" stroke-linecap="round" stroke-linejoin="round"/>'
           '<path d="%s" fill="none" stroke="currentColor" stroke-width="3.1" stroke-linecap="round" stroke-linejoin="round"/>'
           '<circle cx="27.6" cy="28.4" r="1.5" fill="currentColor"/><circle cx="36.4" cy="28.4" r="1.5" fill="currentColor"/>'
           '</svg>') % (p["hornL"], p["hornR"], p["face"])
    # '정미년'은 .v2a-year-kr 로 감싼다 — 모바일(≤445px)·닉네임 표시(has-nick) 때만 CSS로 접어 '羊 + 2027 + 未' 컴팩트 배지
    return ('<span class="v2a-year" role="img" aria-label="2027 정미년">' + ram +
            '<span class="v2a-year-txt"><b>2027</b><span class="v2a-year-kr"> 정미년</span></span>' +
            '<span class="v2a-year-div" aria-hidden="true"></span>' +
            '<span class="v2a-year-seal" aria-hidden="true">未</span></span>')


# ── 66행: 홈 1줄 신호등 바 · 전국 16개 시·도 신호등 지도 — 빌드 시점 스냅샷(19호기 housing_signal.v1) ──
# 공개 원문(raw.githubusercontent)을 빌드 때 한 번 받아 index.html에 JSON으로 안전하게 내장하고,
# 브라우저는 같은 원문을 실시간 fetch로 다시 받아 덮어쓴다(스냅샷은 첫 페인트·오프라인 폴백 전용 — 거짓 수치 금지).
HOUSING_SIGNAL_URL = "https://raw.githubusercontent.com/kwangil7lee-cloud/threads-cards/main/data/housing_signal.json"
HOUSING_SIGNAL_SNAPSHOT_FILE = "housing_signal_snapshot.json"  # 로컬 폴백(선택) — 있으면 네트워크 실패 시 사용
HOUSING_SIGNAL_SCHEMA = "housing_signal.v1"
HOUSING_SIGNAL_MAX_AGE_DAYS = 45
HOUSING_SIGNAL_PROVINCES = ("서울", "부산", "대구", "인천", "대전", "울산", "세종", "경기", "강원", "충북", "충남", "전북", "전남광주", "경북", "경남", "제주")


def housing_signal_snapshot_valid(data):
    """19호기 housing_signal.v1 최소 스키마 검증 — 16개 시·도(17개 시·도 전체) 판정이 모두 있어야 스냅샷으로 쓴다."""
    if not isinstance(data, dict) or data.get("schema") != HOUSING_SIGNAL_SCHEMA:
        return False
    provs = data.get("provinces")
    order = data.get("provinces_order")
    basis = data.get("basis") or {}
    if not isinstance(provs, dict) or not isinstance(order, list) or len(order) != 16:
        return False
    if not basis.get("molit_label") or not basis.get("rone_label"):
        return False
    for name in HOUSING_SIGNAL_PROVINCES:
        r = provs.get(name)
        if not isinstance(r, dict):
            return False
        if not all(isinstance(r.get(k), dict) for k in ("unsold", "txn", "ratio")):
            return False
        if r.get("final_level") not in ("g", "y", "r"):
            return False
    return True


def housing_signal_snapshot_fresh(data, now=None):
    """기준 시각(generated_at · 없으면 published_date) 기준 45일이 지난 스냅샷은 싣지 않는다(묵은 신호등 금지)."""
    now = now or datetime.now(KST)
    ts = None
    try:
        ts = datetime.fromisoformat(str(data.get("generated_at") or ""))
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=KST)
    except Exception:
        ts = None
    if ts is None:
        m = re.match(r"^(\d{4})\.(\d{1,2})\.(\d{1,2})$", str(data.get("published_date") or ""))
        if m:
            ts = datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)), tzinfo=KST)
    if ts is None:
        return True
    return (now - ts).total_seconds() <= HOUSING_SIGNAL_MAX_AGE_DAYS * 86400


def load_housing_signal_snapshot(fetch=True, timeout=4.0):
    """빌드 시점 스냅샷: ① 공개 housing_signal.json 내려받기 → ② 실패하면 로컬 캐시 파일 → 둘 다 없으면 None.
    네트워크·파일 문제로 빌드가 실패하면 안 되므로 항상 조용히 None으로 떨어진다."""
    if fetch:
        try:
            req = _urllib_request.Request(HOUSING_SIGNAL_URL, headers={"User-Agent": "naejipcut-build/1.0"})
            with _urllib_request.urlopen(req, timeout=timeout) as res:
                data = json.loads(res.read().decode("utf-8"))
            if housing_signal_snapshot_valid(data) and housing_signal_snapshot_fresh(data):
                return data
        except Exception:
            pass
    try:
        if os.path.exists(HOUSING_SIGNAL_SNAPSHOT_FILE):
            with open(HOUSING_SIGNAL_SNAPSHOT_FILE, encoding="utf-8") as f:
                data = json.load(f)
            if housing_signal_snapshot_valid(data) and housing_signal_snapshot_fresh(data):
                return data
    except Exception:
        pass
    return None


def build_signal_snapshot_html(data):
    """스냅샷 JSON을 <script type="application/json" id="v2aSigSnap"> 로 안전하게 내장한다(없으면 빈 문자열).
    '</script>' 로 조기 종료되지 않도록 '<'·'>' 를 JSON 유니코드 이스케이프로 바꾼다."""
    if not data:
        return ""
    raw = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c").replace(">", "\\u003e")
    return '<script type="application/json" id="v2aSigSnap">' + raw + '</script>\n'


def build_v2a_home_html(n_items, t, v2a_seo_links=None):
    """V2A A안 첫 화면 섹션 HTML. body.v2a-on 일 때만 표시(기본 display:none).
    첫 방문(.v2a-hero-first) / 저장 후 재방문(body.v2a-returning → .v2a-hero-return) 두 벌을 정적으로 싣고 CSS로 토글한다.
    - 문서의 h1 태그는 첫 방문 히어로 하나뿐 — 재방문 히어로는 같은 클래스(.v2a-hl)의 h2.
    - v2a_seo_links: [(href, label), …] — 첫 화면(100dvh) 아래 스크롤 영역(.v2a-scroll) 맨 끝에
      /list/{지역}-{예산} 내부 링크 푸터(.v2a-seo)로 싣는다(검색 로봇·둘러보기용, 첫 화면 높이 변화 0)."""
    seo_footer_html = ""
    if v2a_seo_links:
        chips = "".join(
            f'<a class="v2a-seo-link" href="{_esc_html(href)}">{_esc_html(label)}</a>'
            for href, label in v2a_seo_links
        )
        seo_footer_html = (
            '  <footer class="v2a-seo" aria-label="지역·예산별 실거주 가능 단지">\n'
            '    <div class="v2a-seo-in">\n'
            '      <div class="v2a-seo-title">예산 × 지역으로 먼저 찾아보기</div>\n'
            f'      <div class="v2a-seo-grid">{chips}</div>\n'
            '      <div class="v2a-seo-note">실거주 필요 현금 기준 · 매일 08:30 KB시세·실거래 갱신</div>\n'
            '    </div>\n'
            '  </footer>\n'
        )
    vkey = t["verdict_key"]
    vtxt = t["verdict_txt"]
    vic = V2A_ICO_CHECK if vkey == "safe" else V2A_ICO_WARN
    remain_txt = ("−" + f"{abs(t['remain']):,}") if t["remain"] < 0 else f"{t['remain']:,}"
    num_cls = "v2a-num" + (" is-sm" if len(remain_txt) >= 4 else "")
    pct = max(0, min(100, int(t["pct"])))
    anchor_html = v2a_anchor_html(t.get("anchor"))
    return f'''
<!-- ── V2A 홈(첫 화면 A안): 처음 방문 판정 티저 · 저장 후 재방문 대시보드 — 기본 숨김(body.v2a-on일 때 표시) ── -->
<section id="v2aHome" class="v2a" aria-label="내집컷 첫 화면">
  <div class="v2a-scroll">
  <div class="v2a-in">
    <header class="v2a-top">
      <div class="v2a-brand">
        <span class="v2a-mark" aria-hidden="true">
          <svg viewBox="0 0 24 24" fill="none" stroke="#D8B878" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">
            <path d="M3.4 11.2 12 3.9l8.6 7.3"/>
            <path d="M5.7 9.6v9.2a1 1 0 0 0 1 1h10.6a1 1 0 0 0 1-1V9.6"/>
            <path d="M8.8 12.7l2.2 2.2 4.1-4.5" stroke="#E58A63"/>
          </svg>
        </span>
        <div class="v2a-bt">
          <span class="v2a-word">내집컷</span>
          <span class="v2a-sub"><span class="v2a-only-first">매일 08:30 실거래 업데이트</span><span class="v2a-only-return">실데이터 자동 반영</span></span>
        </div>
      </div>
      <div class="v2a-top-r">
        <button type="button" class="v2a-search-btn" id="v2aTopSearch" onclick="v2aOpenView('search')" aria-label="단지 검색">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="11" cy="11" r="6.4"/><path d="m15.8 15.8 4.2 4.2"/></svg>
        </button>
        <!-- 선택형 로그인(1단계) 진입: 헤더 높이 그대로, providers configured:true 일 때만 JS가 hidden 해제 · 로그인 시 카카오/구글 색 점 배지 -->
        <button type="button" class="v2a-auth-top" id="v2aAuthTop" onclick="v2aAuthOpen()" aria-label="계정 연동" hidden>
          <span class="v2a-auth-ico" aria-hidden="true">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="8.2" r="3.6"/><path d="M4.8 19.4c.9-3.3 3.7-5.1 7.2-5.1s6.3 1.8 7.2 5.1"/></svg>
            <span class="v2a-auth-dot" id="v2aAuthTopDot" hidden></span>
          </span>
          <span class="v2a-auth-lb" id="v2aAuthTopLb">계정</span>
        </button>
        {v2a_year_badge_html()}
      </div>
    </header>

    <!-- 66행: 홈 1줄 신호등 바 — 19호기 housing_signal.v1(전국 16개 시·도) 요약 · 누르면 전용 지도 화면. 숫자는 JS가 실데이터로만 채운다 -->
    <button type="button" class="v2a-sigbar" id="v2aSigBar" onclick="v2aOpenSignal()" aria-label="오늘의 신호등 · 전국 시·도 신호등 지도 보기">
      <span class="v2a-sigbar-lamp" aria-hidden="true"><i></i><i></i><i></i></span>
      <span class="v2a-sigbar-k">오늘의 신호등</span>
      <span class="v2a-sigbar-v is-loading" id="v2aSigBarVals">불러오는 중…</span>
      <span class="v2a-sigbar-go"><span class="v2a-sigbar-go-t" id="v2aSigBarGoT">지도 보기</span> <i aria-hidden="true">›</i></span>
    </button>

    <!-- 43행: 1회성 업데이트 칩 — 닫으면 localStorage(naejipcut_upd_43_v3)로 기억 · 문구가 바뀌면 키를 올려 다시 보이게 한다 -->
    <div class="v2a-upd" id="v2aUpdChip">
      <button type="button" class="v2a-upd-go" onclick="v2aOpenView('feedback')"><span class="v2a-upd-dot" aria-hidden="true"></span><span class="v2a-upd-txt">건의 반영 · 14:40 접수→15:30 개선 · 평형대 필터</span><i aria-hidden="true">→</i></button>
      <button type="button" class="v2a-upd-x" onclick="v2aDismissUpdateChip()" aria-label="업데이트 안내 닫기">×</button>
    </div>

    <!-- 45행: 오늘의 변동 칩 — 히어로 위 한 줄(32px 컴팩트, 100% 폭). 재방문은 저장 스냅샷과 비교한 실제 변동, 첫 방문은 거짓 숫자 없이 안내만 -->
    <button type="button" class="v2a-tday" id="v2aChgChip" onclick="v2aOpenView('changes')" aria-label="오늘의 변동 보기">
      <span class="v2a-tday-dot" aria-hidden="true"></span>
      <span class="v2a-tday-k">오늘의 변동</span>
      <span class="v2a-tday-t v2a-only-first">매일 08:30 시세 갱신</span>
      <span class="v2a-tday-t v2a-only-return" id="v2aChgRetTxt">어제 대비 변동 확인</span>
      <span class="v2a-tday-ar" aria-hidden="true">→</span>
    </button>

    <!-- ① 처음 방문(저장 조건 없음): 예시 판정 티저 + 테라코타 CTA 1방 -->
    <section class="v2a-hero v2a-hero-first" aria-label="처음 방문 판정 맛보기">
      <div class="v2a-kick">살 수 있는 집 vs 버틸 수 있는 집</div>
      <h1 class="v2a-hl"><em>내 월급 기준 컷</em>,<br>얼마까지 버틸까?</h1>

      <div class="v2a-proof v2a-is-{vkey}" aria-label="판정 맛보기 예시">
        <div class="v2a-pt">
          <span class="v2a-demo">예시</span>
          <span class="v2a-pcond">{t["sale_short"]} 아파트 · 세후 월 {t["net_man"]}만</span>
          <span class="v2a-verdict v2a-v-{vkey}">{vic}{vtxt}</span>
        </div>
        <div class="v2a-pmid">
          <div class="v2a-plbl">진짜 남는 돈</div>
          <div class="v2a-pval"><span class="{num_cls}">{remain_txt}</span><span class="v2a-unit">만 원 / 월</span></div>
        </div>
        <div class="v2a-g">
          <div class="v2a-gh"><span>월급 부담률</span><b>{t["pct"]}%</b></div>
          <div class="v2a-gb" role="img" aria-label="월급 부담률 {t["pct"]}%"><i style="width:{pct}%"></i><s></s></div>
        </div>
        <div class="v2a-ledger">
          <span>월급 <b>{t["net_man"]}</b></span><span class="op">−</span><span>원리금 <b>{t["pmt"]}</b></span><span class="op">−</span><span>관리비 <b>{t["mgmt"]}</b></span><span class="op">=</span><span class="res">{t["remain"]}만</span>
        </div>
        {anchor_html}
        <div class="v2a-pnote">{t["note"]}</div>
      </div>

      <div class="v2a-cta-wrap">
        <button type="button" class="v2a-cta" id="v2aCtaFirst" onclick="v2aStart()">내 조건 10초 판정하기 {V2A_ICO_ARROW}</button>
        <div class="v2a-cta-sub">무료<i>·</i>로그인 없음</div>
      </div>
      <p class="v2a-tagline" id="v2aTagline">{BRAND_TAGLINE_HTML}</p>
    </section>

    <!-- ② 저장 후 재방문(jikno_saved_condition 있음): 내 기준 판정 대시보드 — 수치는 JS가 실데이터로 계산해 채운다 -->
    <section class="v2a-hero v2a-hero-return" aria-label="저장한 조건 재방문 판정">
      <div class="v2a-kick"><span class="v2a-live" aria-hidden="true"></span><span id="v2aUpdTxt">내 조건 기준 · 실데이터 갱신</span><span class="v2a-saved-tag" aria-label="내 조건 저장됨 · 매일 08:30 실거래 변동 반영">저장됨</span></div>
      <h2 class="v2a-hl"><span class="v2a-hsub" id="v2aCondLine">저장한 내 조건</span>지금 <em>버틸 수 있는 집</em></h2>

      <div class="v2a-proof" id="v2aProof" aria-label="내 기준 판정">
        <div class="v2a-pt">
          <span class="v2a-mine">내 기준</span>
          <span class="v2a-pcond" id="v2aTopSale">-</span>
          <span class="v2a-verdict v2a-v-warn" id="v2aVerdict">{V2A_ICO_WARN}주의</span>
        </div>
        <div class="v2a-pmid">
          <div class="v2a-plbl">진짜 남는 돈</div>
          <div class="v2a-pval"><span class="v2a-num" id="v2aRemainNum">-</span><span class="v2a-unit">만 원 / 월</span></div>
        </div>
        <div class="v2a-g">
          <div class="v2a-gh"><span>월급 부담률</span><b id="v2aGaugePct">-</b></div>
          <div class="v2a-gb" role="img" aria-label="월급 부담률"><i id="v2aGaugeFill" style="width:0%"></i><s></s></div>
        </div>
        <div class="v2a-ledger" id="v2aLedger"><span>월급 <b>-</b></span><span class="op">−</span><span>원리금 <b>-</b></span><span class="op">−</span><span>관리비 <b>-</b></span><span class="op">=</span><span class="res">-</span></div>
        <!-- 앵커링 대비(재방문): 저장한 내 조건의 은행 최대 한도 vs 월급이 편한 안전 컷 — JS가 실데이터·SSOT 공식으로 계산해 채운다 -->
        <div class="v2a-anchor" id="v2aAnchor" role="group" aria-label="은행 최대 한도 대비 월급이 편한 안전 컷" hidden></div>
        <div class="v2a-delta">
          <span>가능 단지 <b id="v2aElig">-</b></span><span class="v2a-dotsep" aria-hidden="true"></span><span class="v2a-dd" id="v2aBargain">급매 -</span><span class="v2a-dd v2a-new" id="v2aNewWrap" hidden></span>
        </div>
        <div class="v2a-pnote" id="v2aNote">-</div>
      </div>

      <div class="v2a-cta-wrap">
        <button type="button" class="v2a-cta" id="v2aCtaReturn" onclick="v2aOpenResults('list')">내 판정·가능 단지 자세히 보기 {V2A_ICO_ARROW}</button>
      </div>
      <p class="v2a-tagline" id="v2aTaglineReturn">{BRAND_TAGLINE_HTML}</p>
    </section>

    <!-- [내집 순위] 전용 입구 — 프리미엄 블랙·골드 미니 티켓 (좌: 내집 배지 · 중앙: 카피 · 우: 골드 원형 화살표) -->
    <button type="button" class="v2a-rank-entry" id="v2aRankEntry" onclick="v2aOpenRank('home')" aria-label="내집 순위 확인 · 집 가진 사람 전용 · 연봉·현금 입력 없이 3초">
      <span class="v2a-rank-badge" aria-hidden="true">내집</span>
      <span class="v2a-rank-copy"><b>우리 집, 상위 몇 %?</b><small>연봉·현금 입력 없이 3초 · 무료</small></span>
      <span class="v2a-rank-go" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12h13"/><path d="m12.6 5.8 6.2 6.2-6.2 6.2"/></svg></span>
    </button>

    <!-- 4아이콘 도크: 성적표 카드는 입력 전 맨 뒤 비활성 → 저장 후 재방문에서 골드로 활성 -->
    <nav class="v2a-dock" aria-label="빠른 메뉴">
      <button type="button" class="v2a-d v2a-d-core" onclick="v2aDock('survive')">
        <span class="v2a-ico" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3.4 5 6.1v5.3c0 4.4 2.9 7.8 7 9.2 4.1-1.4 7-4.8 7-9.2V6.1l-7-2.7Z"/><path d="M8.2 12.2h1.9l1.2-2.7 1.9 5.3 1.2-2.6h1.9"/></svg></span>
        <span class="v2a-lb"><span class="v2a-dot"></span>버틸 수 있는 집</span>
      </button>
      <button type="button" class="v2a-d" onclick="v2aDock('buy')">
        <span class="v2a-ico" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><path d="M3.4 11.2 12 3.9l8.6 7.3"/><path d="M5.7 9.6v9.2a1 1 0 0 0 1 1h10.6a1 1 0 0 0 1-1V9.6"/><path d="M9.9 19.8v-4.9a1 1 0 0 1 1-1h2.2a1 1 0 0 1 1 1v4.9"/></svg></span>
        <span class="v2a-lb">살 수 있는 집</span>
      </button>
      <button type="button" class="v2a-d" onclick="v2aDock('info')">
        <span class="v2a-ico" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><line x1="4" y1="6.4" x2="6.6" y2="6.4"/><circle cx="9" cy="6.4" r="2.4"/><line x1="11.4" y1="6.4" x2="20" y2="6.4"/><line x1="4" y1="12" x2="13.6" y2="12"/><circle cx="16" cy="12" r="2.4"/><line x1="18.4" y1="12" x2="20" y2="12"/><line x1="4" y1="17.6" x2="4.9" y2="17.6"/><circle cx="7.3" cy="17.6" r="2.4"/><line x1="9.7" y1="17.6" x2="20" y2="17.6"/></svg></span>
        <span class="v2a-lb"><span class="v2a-only-first">내 정보 입력</span><span class="v2a-only-return">내 정보 수정</span></span>
      </button>
      <button type="button" class="v2a-d v2a-d-rc" id="v2aDockRc" onclick="v2aDock('rc')" aria-disabled="true">
        <span class="v2a-ico-wrap">
          <span class="v2a-ico" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><rect x="5" y="3.4" width="14" height="17.2" rx="2.6"/><path d="M8.6 7.9h4.6"/><path d="M9.1 16.6v-2.7M12 16.6v-4.7M14.9 16.6v-1.8"/></svg></span>
          <span class="v2a-lock" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><rect x="5" y="11" width="14" height="9" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/></svg></span>
          <span class="v2a-unlock" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3.2" stroke-linecap="round" stroke-linejoin="round"><path d="M4.5 12.5 9.6 17.5 19.5 6.8"/></svg></span>
        </span>
        <span class="v2a-lb"><span class="v2a-dot"></span><span class="v2a-rc-txt">성적표 카드</span></span>
      </button>
    </nav>

    <footer class="v2a-links">
      <div class="v2a-l1 v2a-foot-first"><button type="button" class="v2a-lk" onclick="v2aOpenView('watch')">관심 단지</button><i>·</i><button type="button" class="v2a-lk" onclick="v2aLink('imjang')">임장 체크</button><i>·</i><button type="button" class="v2a-lk v2a-lk-news" onclick="v2aOpenView('news')">부동산 뉴스</button><i>·</i><button type="button" class="v2a-lk" onclick="v2aOpenView('feedback')">건의하기</button></div>
      <div class="v2a-l1 v2a-foot-return"><button type="button" class="v2a-lk" onclick="v2aOpenView('watch')">관심 단지</button><i>·</i><button type="button" class="v2a-lk" onclick="v2aLink('imjang')">임장 체크</button><i>·</i><button type="button" class="v2a-lk v2a-lk-news" onclick="v2aOpenView('news')">부동산 뉴스</button><i>·</i><button type="button" class="v2a-lk" onclick="v2aOpenView('feedback')">건의하기</button></div>
    </footer>
  </div>
{seo_footer_html}  </div>
</section>
''' + build_v2a_views_html(n_items)


def build_v2a_views_html(n_items=0):
    """V2A 전용 서브 화면(살 수 있는 집 · 버틸 수 있는 집 · 내 정보 입력 · 성적표 카드 + 43행 단지 검색 · 관심 단지 · 건의하기).
    body[data-v2a-view] 로 한 화면만 보여 주고, 모든 서브 화면 위에 ← 홈 공통 상단 바(#v2aSubBar)를 고정한다.
    - buy: 요약(개수·최고 도달가·급매·지역별) → 지역/전체 클릭 시 세부 목록
    - survive: 부담률·남는 돈 요약 + 안정/주의/위험 3단 필터 목록
    - input: 기존 조건 입력 카드(#filterPanel)를 JS가 이 자리로 옮겨 온다(기존 ID·로직 보존)
    - card: 기존 성적표 카드(#flexCard · #flexShareBar)를 JS가 이 자리로 옮겨 온다
    - search: 단지 검색 전용 화면(전국 실데이터 검색) · watch: 관심 단지 전용 화면 · feedback: 건의하기 + 반영된 건의 로그
    """
    back_ico = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M14.5 5.5 8 12l6.5 6.5"/></svg>'
    search_ico = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="11" cy="11" r="6.4"/><path d="m15.8 15.8 4.2 4.2"/></svg>'
    return f'''
<!-- ── V2A 전용 서브 화면: body[data-v2a-view] 상태 머신 · 모든 화면 공통 ← 홈 상단 바 ── -->
<div id="v2aSub" class="v2a-views" hidden>
  <div class="v2a-sub-in">
    <header id="v2aSubBar" class="v2a-subbar">
      <button type="button" class="v2a-back" id="v2aBackBtn" onclick="v2aGoHome()" aria-label="홈으로 돌아가기">{back_ico}<span>홈</span></button>
      <h2 class="v2a-subtitle" id="v2aSubTitle">살 수 있는 집</h2>
      <div class="v2a-subacts">
        <button type="button" class="v2a-subsearch" id="v2aSubSearch" onclick="v2aOpenView('search')" aria-label="단지 검색" hidden>{search_ico}</button>
        <button type="button" class="v2a-subact" id="v2aSubAct" onclick="v2aSubAction()" hidden>조건 수정</button>
      </div>
    </header>

    <section class="v2a-view" id="v2aViewBuy" aria-label="살 수 있는 집">
      <div id="v2aBuySummary" class="v2a-buysum"><div class="v2a-loading">불러오는 중…</div></div>
      <div id="v2aBuyDetail" class="v2a-buydet" hidden></div>
    </section>

    <section class="v2a-view" id="v2aViewSurvive" aria-label="버틸 수 있는 집">
      <div id="v2aSurviveBody" class="v2a-survive"><div class="v2a-loading">불러오는 중…</div></div>
    </section>

    <section class="v2a-view" id="v2aViewInput" aria-label="내 정보 입력">
      <div class="v2a-inlead">
        <span class="v2a-inkick">내 현금 · 연봉 · 주택수</span>
        <!-- 디폴트 효과: 현금 2억 · 연봉 6천 · 전국이 이미 선택된 상태 — 빈칸에서 멈추지 않는다 -->
        <p>가장 흔한 조건으로 미리 채워 뒀어요. 내 숫자 하나만 바꿔도 바로 판정돼요.</p>
      </div>
      <div id="v2aInputHost" class="v2a-inhost"></div>
      <!-- 선택형 로그인(1단계): /api/auth/providers 가 configured일 때만 JS가 hidden을 해제한다(미설정 시 비노출) -->
      <div id="v2aAuthBox" class="v2a-authbox" hidden></div>
      <div class="v2a-incta">
        <div class="v2a-inkeep">저장해 두면 <b>내 조건 저장됨</b> · 매일 08:30 실거래 변동 반영</div>
        <button type="button" class="v2a-cta" id="v2aInputCta" onclick="v2aSaveInput()">저장하고 결과 보기 →</button>
      </div>
    </section>

    <section class="v2a-view" id="v2aViewCard" aria-label="성적표 카드">
      <div id="v2aCardHost" class="v2a-cardhost"></div>
    </section>

    <!-- 43행: 단지 검색 전용 화면 -->
    <section class="v2a-view" id="v2aViewSearch" aria-label="단지 검색">
      <div class="v2a-slead">
        <span class="v2a-inkick">단지 검색</span>
        <p>전국 <span data-v2a-rows>{n_items:,}개 단지</span> · 단지명·구·동으로 바로 찾아요</p>
      </div>
      <div class="v2a-sbox">
        <span class="v2a-sico" aria-hidden="true">{search_ico}</span>
        <input type="search" id="v2aSearchInput" class="v2a-sinput" placeholder="단지명, 구, 동 (예: 해운대구, 래미안)" aria-label="단지 검색어" autocomplete="off" enterkeyhint="search" oninput="v2aSearchInput(this.value)">
        <button type="button" class="v2a-sclear" id="v2aSearchClear" onclick="v2aSearchClear()" aria-label="검색어 지우기" hidden>×</button>
      </div>
      <div class="v2a-sq" role="group" aria-label="빠른 검색어">
        <button type="button" class="v2a-sq-chip" onclick="v2aSearchTag('해운대구')">해운대구</button>
        <button type="button" class="v2a-sq-chip" onclick="v2aSearchTag('수영구')">수영구</button>
        <button type="button" class="v2a-sq-chip" onclick="v2aSearchTag('강남구')">강남구</button>
        <button type="button" class="v2a-sq-chip" onclick="v2aSearchTag('분당구')">분당구</button>
        <button type="button" class="v2a-sq-chip" onclick="v2aSearchTag('래미안')">래미안</button>
      </div>
      <!-- 2026-12-31 14:40 건의: 평형대·전용면적 구간 필터(칩) — 검색 결과가 이 구간으로 거러진다 -->
      <div class="area-filter v2a-area-filter" id="v2aSearchAreaFilter" role="region" aria-label="평형대·전용면적 구간 필터"></div>
      <div id="v2aSearchMeta" class="v2a-detmeta"></div>
      <div id="v2aSearchResults" class="v2a-rows"><div class="v2a-loading">불러오는 중…</div></div>
    </section>

    <!-- 43행: 관심 단지 전용 화면 -->
    <section class="v2a-view" id="v2aViewWatch" aria-label="관심 단지">
      <div class="v2a-slead">
        <span class="v2a-inkick">관심 단지</span>
        <p>이 기기에 저장해 둔 단지를 한곳에서 봐요.</p>
      </div>
      <div class="v2a-authbar" id="v2aAuthBarWatch" hidden>
        <button type="button" class="v2a-authbar-btn" onclick="v2aAuthOpen()"><span class="v2a-authbar-k">다른 기기에서도 이어보기 · 백업</span><i aria-hidden="true">→</i></button>
      </div>
      <div id="v2aWatchAreaFilter" class="area-filter v2a-area-filter" role="region" aria-label="평형대·전용면적 구간 필터"></div>
      <div id="v2aWatchBody" class="v2a-watch"><div class="v2a-loading">불러오는 중…</div></div>
    </section>

    <!-- 43행: 건의하기 전용 화면 + 반영된 건의 로그 -->
    <section class="v2a-view" id="v2aViewFeedback" aria-label="건의하기">
      <div class="v2a-slead">
        <span class="v2a-inkick">건의하기</span>
        <p>불편한 점이나 아쉬운 점을 남겨 주세요. 로그인 없이 바로 보낼 수 있어요.</p>
      </div>
      <div class="v2a-fb-card">
        <div class="v2a-fb-lbl">건의 유형</div>
        <div class="v2a-fb-cats" role="group" aria-label="건의 유형">
          <button type="button" class="v2a-fb-cat active" data-v2a-fb-cat="feature" aria-pressed="true" onclick="v2aFbSetCat('feature')">기능 건의</button>
          <button type="button" class="v2a-fb-cat" data-v2a-fb-cat="data" aria-pressed="false" onclick="v2aFbSetCat('data')">데이터 오류</button>
          <button type="button" class="v2a-fb-cat" data-v2a-fb-cat="other" aria-pressed="false" onclick="v2aFbSetCat('other')">기타</button>
        </div>
        <div class="v2a-fb-lblrow">
          <label class="v2a-fb-lbl" for="v2aFbContent">건의 내용</label>
          <span class="v2a-fb-count" id="v2aFbCount">0 / 500</span>
        </div>
        <textarea id="v2aFbContent" class="v2a-fb-ta" rows="5" maxlength="500" placeholder="예: 시·군·구를 여러 개 골라 저장하고 싶어요" oninput="v2aFbOnInput()"></textarea>
        <div class="v2a-fb-ctx"><span>함께 전달되는 정보</span><b id="v2aFbCtx">-</b></div>
        <div class="v2a-fb-err" id="v2aFbErr" role="alert"></div>
        <button type="button" class="v2a-cta v2a-fb-submit" id="v2aFbSubmit" onclick="v2aFbSubmit()">건의 보내기</button>
        <div class="v2a-fb-privacy">이름·연락처는 받지 않습니다. 건의 내용과 현재 조건만 저장돼요.</div>
      </div>
      <div class="v2a-fb-log" aria-label="반영된 건의">
        <div class="v2a-fb-log-h"><b>반영된 건의</b><span>실제 접수된 의견 중 반영한 내용</span></div>
        <ul class="v2a-fb-log-list">
          <li><time datetime="2026-12-31T15:30+09:00">2026-12-31</time><p>평형대·전용면적 구간 필터 추가<span class="v2a-fb-times">14:40 접수 → 15:30 반영</span></p><span class="v2a-fb-done">반영 완료</span></li>
          <li><time datetime="2026-12-31T14:41+09:00">2026-12-31</time><p>보유현금 변경 시 아래 선택 조건 유지<span class="v2a-fb-times">14:30 접수 → 14:41 반영</span></p><span class="v2a-fb-done">반영 완료</span></li>
          <li><time datetime="2026-12-26">2026-12-26</time><p>경기·인천 분리 &amp; 시·군·구 다중 선택 저장</p><span class="v2a-fb-done">반영 완료</span></li>
          <li><time datetime="2026-12-23">2026-12-23</time><p>대표 조건 현금 6억~20억 바로 보기</p><span class="v2a-fb-done">반영 완료</span></li>
          <li><time datetime="2026-12-22">2026-12-22</time><p>생애최초 지방 80% · 수도권 70% LTV</p><span class="v2a-fb-done">반영 완료</span></li>
          <li><time datetime="2026-12-22">2026-12-22</time><p>인앱 브라우저에서 홈 화면 추가 안내</p><span class="v2a-fb-done">반영 완료</span></li>
        </ul>
        <div class="v2a-fb-log-foot">지금 전국 <span data-v2a-rows>{n_items:,}개 단지</span> 데이터로 운영 중이에요.</div>
      </div>
    </section>

    <!-- 45행: 오늘의 변동 전용 화면 — 어제 저장 스냅샷과 오늘 데이터를 비교해 달라진 단지만 -->
    <section class="v2a-view" id="v2aViewChanges" aria-label="오늘의 변동">
      <div class="v2a-authbar" id="v2aAuthBarChanges" hidden>
        <button type="button" class="v2a-authbar-btn" onclick="v2aAuthOpen()"><span class="v2a-authbar-k">다른 기기에서도 이어보기 · 백업</span><i aria-hidden="true">→</i></button>
      </div>
      <!-- 47행: '오늘의 변동' 웹 푸시 알림 토글 — 첫 화면 팝업 금지, 이 화면 안의 버튼 1개만(권한 요청은 클릭 때만) -->
      <div class="v2a-push" id="v2aPushBox" hidden>
        <button type="button" class="v2a-push-btn" id="v2aPushBtn" onclick="v2aPushToggle()" aria-pressed="false" hidden>변동 알림 받기</button>
        <p class="v2a-push-hint" id="v2aPushHint" hidden>새 변동이 생긴 날 아침에만 보내요. 언제든 끌 수 있어요.</p>
        <p class="v2a-push-note" id="v2aPushNote" hidden></p>
      </div>
      <div id="v2aChangesBody" class="v2a-chg"><div class="v2a-loading">불러오는 중…</div></div>
    </section>

    <!-- 46행: 부동산 뉴스 전용 화면 — dist/news.json(매일 08:20 KST 자동 수집: scripts/fetch_news.py) -->
    <section class="v2a-view" id="v2aViewNews" aria-label="부동산 뉴스">
      <div class="v2a-nws-head">
        <div class="v2a-nws-kickrow"><span class="v2a-inkick">오늘의 부동산 뉴스</span><span class="v2a-nws-upd" id="v2aNewsUpdated">불러오는 중…</span></div>
        <p class="v2a-nws-lead">부동산·대출·청약 뉴스를 내 통장 관점 한 줄과 함께 정리했어요. 제목을 누르면 원문이 새 탭으로 열려요.</p>
      </div>
      <div class="v2a-nws-chips" role="group" aria-label="뉴스 카테고리">
        <button type="button" class="v2a-nws-chip on" id="v2aNewsChip-all" data-nws-cat="all" aria-pressed="true" onclick="v2aNewsCat('all')">전체</button>
        <button type="button" class="v2a-nws-chip" id="v2aNewsChip-rate" data-nws-cat="rate" aria-pressed="false" onclick="v2aNewsCat('rate')">금리·대출</button>
        <button type="button" class="v2a-nws-chip" id="v2aNewsChip-policy" data-nws-cat="policy" aria-pressed="false" onclick="v2aNewsCat('policy')">정책·규제</button>
        <button type="button" class="v2a-nws-chip" id="v2aNewsChip-supply" data-nws-cat="supply" aria-pressed="false" onclick="v2aNewsCat('supply')">청약·공급</button>
        <button type="button" class="v2a-nws-chip" id="v2aNewsChip-price" data-nws-cat="price" aria-pressed="false" onclick="v2aNewsCat('price')">시세·전세</button>
      </div>
      <div id="v2aNewsMeta" class="v2a-nws-meta"></div>
      <div id="v2aNewsList" class="v2a-nws-list"><div class="v2a-loading">뉴스를 불러오는 중…</div></div>
      <section class="v2a-nws-blog" id="v2aNewsBlog" aria-label="직노20 심층 분석" hidden></section>
      <div class="v2a-nws-note">내 통장 체크 한 줄은 기사 제목 키워드 기준 참고용이에요. 투자 판단은 꼭 원문에서 확인하세요.</div>
      <div class="v2a-nws-cta">
        <button type="button" class="v2a-nws-ctabtn" onclick="v2aOpenView('input')">내 조건 다시 판정하기 →</button>
      </div>
    </section>

    <!-- 66행: 전국 시·도 신호등 지도 전용 화면 — 19호기 housing_signal.v1(전국 16개 시·도 · 17개 시·도 전체) -->
    <section class="v2a-view" id="v2aViewSignal" aria-label="전국 시·도 신호등 지도">
      <div id="v2aSignalBody" class="v2a-sig"><div class="v2a-loading">신호등을 불러오는 중…</div></div>
    </section>

    <!-- [내집 순위] 전용 화면 — 기존 '내 조건' 필터·요약 바 없이 다크+샴페인 골드로만 구성한 별도 뷰(공유 직행 ?rank=<cid>) -->
    <section class="v2a-view" id="v2aViewRank" aria-label="내집 순위">
      <div class="rnk">
        <header class="rnk-top">
          <button type="button" class="rnk-back" id="rnkBackBtn" onclick="v2aGoHome()" aria-label="홈으로 돌아가기">{back_ico}<span>홈</span></button>
          <span class="rnk-badge">내집</span>
          <span class="rnk-ttl">내집 순위 리포트</span>
          <span class="rnk-asof" id="rnkAsof">기준 <span id="rnkAsofYm">-</span></span>
        </header>

        <div class="rnk-find">
          <div class="rnk-sbox">
            <span class="rnk-sico" aria-hidden="true">{search_ico}</span>
            <input type="search" id="rnkSearchInput" class="rnk-sinput" placeholder="우리 집 단지명 · 구 · 동 검색" aria-label="내집 순위를 볼 단지 검색" autocomplete="off" enterkeyhint="search" oninput="v2aRankSearch(this.value)" onkeydown="v2aRankSearchKey(event)">
            <button type="button" class="rnk-sclear" id="rnkSearchClear" onclick="v2aRankSearchClear()" aria-label="검색어 지우기" hidden>×</button>
          </div>
          <div class="rnk-sdrop" id="rnkSearchDrop" role="listbox" aria-label="단지 검색 결과" hidden></div>
          <div class="rnk-opts">
            <button type="button" class="rnk-toggle" id="rnkExPreToggle" role="switch" aria-checked="false" onclick="v2aRankToggleExPre()" title="분양권 단지를 빼고 순위를 매겨요">
              <span class="rnk-tg-sw" aria-hidden="true"><i></i></span>
              <span class="rnk-tg-tx">분양권 제외</span>
            </button>
            <span class="rnk-tg-hint" id="rnkExPreHint">켜면 분양권 단지를 빼고 매겨요</span>
          </div>
          <div class="rnk-chips" id="rnkChips" role="group" aria-label="인기 예시 단지"></div>
        </div>

        <div id="rnkBody" class="rnk-body" aria-live="polite"><div class="rnk-loading">불러오는 중…</div></div>
      </div>
    </section>
  </div>
</div>

<!-- ── 선택형 로그인 바텀시트(1단계): 카카오·구글 최소 수집 백업. /api/auth/providers configured일 때만 JS가 노출하고 첫 화면(#v2aHome)에서는 상단 헤더의 작은 계정 아이콘(#v2aAuthTop)으로만 연다 ── -->
<div id="v2aAuthModal" class="v2a-authm" hidden role="dialog" aria-modal="true" aria-labelledby="v2aAuthTitle">
  <div class="v2a-authm-bd" onclick="v2aAuthClose()"></div>
  <div class="v2a-authm-sh" role="document">
    <div class="v2a-authm-hd">
      <span class="v2a-authm-grip" aria-hidden="true"></span>
      <button type="button" class="v2a-authm-x" onclick="v2aAuthClose()" aria-label="닫기">×</button>
    </div>
    <div id="v2aAuthLoginPane">
      <div class="v2a-authm-kick">선택형 로그인 · 무료</div>
      <h3 class="v2a-authm-t" id="v2aAuthTitle">다른 기기에서도 이어보기</h3>
      <p class="v2a-authm-d">같은 이메일이면 카카오·구글을 하나로 연결해요 · 이메일 원문은 저장하지 않고 조건·관심 단지만 백업</p>
      <button type="button" class="v2a-auth-k" id="v2aAuthKakao" onclick="v2aAuthGo('kakao')">카카오로 1초 시작</button>
      <button type="button" class="v2a-auth-g" id="v2aAuthGoogle" onclick="v2aAuthGo('google')">Google로 계속하기</button>
      <div class="v2a-authm-note">로그인은 선택이에요. 로그인 없이도 모든 기능을 그대로 쓸 수 있어요.</div>
      <a class="v2a-authm-pv" href="/privacy.html">개인정보처리방침</a>
    </div>
    <div id="v2aAuthLoggedPane" hidden>
      <div class="v2a-authm-kick">백업 연결</div>
      <h3 class="v2a-authm-t">연결됨 <span id="v2aAuthWho"></span></h3>
      <p class="v2a-authm-d">조건·관심 단지·임장 기록을 이 계정에 백업했어요. 다른 기기에서 로그인하면 그대로 이어서 볼 수 있어요.</p>
      <!-- 직접 설정 닉네임(최대 7자): 저장하면 상단 계정 알약과 재방문 홈 '닉네임님 기준'에 표시된다 -->
      <div class="v2a-authm-nick">
        <label class="v2a-authm-nick-lb" for="v2aAuthNickInput">닉네임 <span>(최대 7자)</span></label>
        <div class="v2a-authm-nick-row">
          <input type="text" class="v2a-authm-nick-in" id="v2aAuthNickInput" name="nickname" maxlength="7" placeholder="예: 직노" autocomplete="nickname" enterkeyhint="done" aria-label="닉네임 (최대 7자)" onkeydown="v2aAuthNickKey(event)">
          <button type="button" class="v2a-auth-act v2a-auth-nick-save" id="v2aAuthNickSave" onclick="v2aAuthNicknameSave()">저장</button>
        </div>
        <div class="v2a-authm-nick-fb" id="v2aAuthNickMsg" role="status" aria-live="polite"></div>
      </div>
      <div class="v2a-authm-row">
        <button type="button" class="v2a-auth-act v2a-auth-strong" id="v2aAuthPushBtn" onclick="v2aAuthPush('manual')">지금 백업</button>
        <button type="button" class="v2a-auth-act" id="v2aAuthPullBtn" onclick="v2aAuthPull()">불러오기</button>
      </div>
      <div class="v2a-authm-row">
        <button type="button" class="v2a-auth-act" id="v2aAuthLogoutBtn" onclick="v2aAuthLogout()">로그아웃</button>
        <button type="button" class="v2a-auth-act v2a-auth-danger" id="v2aAuthDeleteBtn" onclick="v2aAuthDeleteAsk()">연결 해제(탈퇴)</button>
      </div>
      <div class="v2a-authm-conf" id="v2aAuthDeleteConfirm" hidden>
        <p>서버에 백업된 내 조건·관심 단지·임장 기록이 바로 지워져요. 이 기기에 저장된 조건은 그대로 남아요.</p>
        <div class="v2a-authm-row">
          <button type="button" class="v2a-auth-act v2a-auth-danger" id="v2aAuthDeleteYes" onclick="v2aAuthDeleteYes()">지우고 연결 해제</button>
          <button type="button" class="v2a-auth-act" onclick="v2aAuthDeleteCancel()">취소</button>
        </div>
      </div>
      <a class="v2a-authm-pv" href="/privacy.html">개인정보처리방침</a>
    </div>
    <div class="v2a-authm-msg" id="v2aAuthMsg" role="status" aria-live="polite"></div>
  </div>
</div>
'''


V2A_CSS = r'''
  /* ══ V2A 홈(첫 화면 A안): 처음 방문 판정 티저 · 저장 후 재방문 대시보드 ══ */
  #v2aHome { --v2a-gold: __BRAND_TAGLINE_GOLD_HEX__; }
  #v2aHome { display: none; }
  body.v2a-on { background: #F4EFE6; overflow-x: visible; }
  body.v2a-on .brand-bar, body.v2a-on .dark-hero, body.v2a-on #imjangQuickWrap,
  body.v2a-on #listSection, body.v2a-on .seo-links, body.v2a-on .bottom-nav, body.v2a-on .compare-bar { display: none !important; }
  /* PWA 홈 화면 설치 한 줄 배너 복구: 조건을 저장한 재방문 사용자에게 JS가 .show를 붙였을 때만 V2A에서도 상단 한 줄로 노출한다.
     첫 방문은 JS(hasSavedCondition)가 .show를 주지 않고, standalone(body.is-standalone · display-mode: standalone)은 설치 배너 !important 숨김 규칙이 그대로 막는다. */
  body.v2a-on #pwaInstallBanner.show:not(.is-inapp) { display: block; }
  /* 배너가 뜬 V2A 첫 화면·서브 화면은 배너 높이(45px)만큼 100dvh를 줄여 도크가 한 화면 안에 들어와 보이게 한다 */
  body.v2a-on:has(> #pwaInstallBanner.show:not(.is-inapp)) #v2aHome,
  body.v2a-on:has(> #pwaInstallBanner.show:not(.is-inapp)) #v2aSub,
  body.v2a-on:has(> #pwaInstallBanner.show:not(.is-inapp)) .v2a-in { min-height: calc(100vh - 45px); min-height: calc(100dvh - 45px); }
  body.v2a-on #v2aHome { display: block; position: relative; min-height: 100vh; min-height: 100dvh; color: #0F1B2D;
    background:
      radial-gradient(120% 44% at 100% 0%, rgba(216, 184, 120, .22), rgba(216, 184, 120, 0) 62%),
      radial-gradient(90% 34% at 0% 100%, rgba(198, 93, 59, .06), rgba(198, 93, 59, 0) 60%),
      linear-gradient(180deg, #F8F4EB 0%, #F1EBDE 100%); }
  .v2a *, .v2a *::before, .v2a *::after { box-sizing: border-box; }
  .v2a-in { display: flex; flex-direction: column; min-height: 100vh; min-height: 100dvh; max-width: 480px; margin: 0 auto;
    padding: calc(10px + env(safe-area-inset-top, 0px)) 20px calc(6px + env(safe-area-inset-bottom, 0px)); }
  /* 홈 스크롤 컨테이너: 보이는 첫 화면(.v2a-in)은 지금처럼 꼭 100dvh 한 화면(문서 스크롤 0) — 그 아래에 /list 지역·예산 내부 링크 푸터(.v2a-seo)가 scroll 로만 이어진다 */
  .v2a-scroll { height: 100vh; height: 100dvh; overflow-y: auto; -webkit-overflow-scrolling: touch; overscroll-behavior-y: contain; }
  .v2a-seo { max-width: 480px; margin: 0 auto; padding: 2px 20px calc(22px + env(safe-area-inset-bottom, 0px)); }
  .v2a-seo-in { padding: 14px 14px 12px; border: 1px solid rgba(15, 27, 45, .10); border-radius: 18px; background: rgba(255, 253, 248, .82); box-shadow: 0 10px 22px -18px rgba(15, 27, 45, .35); }
  .v2a-seo-title { margin-bottom: 9px; font-size: 12.5px; font-weight: 800; letter-spacing: -0.2px; color: #0F1B2D; }
  .v2a-seo-grid { display: flex; flex-wrap: wrap; gap: 6px; }
  .v2a-seo-link { display: inline-block; padding: 7px 11px; border-radius: 999px; border: 1px solid rgba(15, 27, 45, .12); background: #FFFDF8; color: #0F1B2D; font-size: 12px; font-weight: 700; letter-spacing: -0.2px; text-decoration: none; white-space: nowrap; }
  .v2a-seo-link:active { opacity: .8; }
  .v2a-seo-note { margin-top: 9px; font-size: 10.5px; font-weight: 600; color: #7A8494; }
  .v2a-top { display: flex; align-items: center; justify-content: space-between; gap: 6px; height: 44px; flex: 0 0 auto; }
  .v2a-top-r { display: flex; align-items: center; gap: 0; flex: 0 0 auto; }
  .v2a-search-btn { width: 44px; height: 44px; flex: 0 0 auto; display: grid; place-items: center; padding: 0; border: none; border-radius: 999px; background: transparent; color: #0F1B2D; cursor: pointer; -webkit-tap-highlight-color: transparent; }
  .v2a-search-btn svg { width: 21px; height: 21px; display: block; }
  .v2a-search-btn:active { transform: scale(0.94); background: rgba(15, 27, 45, .06); }
  .v2a-upd { flex: 0 0 auto; display: flex; align-items: center; gap: 2px; margin-top: 4px; }
  .v2a-upd[hidden] { display: none; }
  .v2a-upd-go { flex: 1 1 auto; min-width: 0; display: flex; align-items: center; gap: 6px; height: 30px; padding: 0 10px; border-radius: 999px; border: 1px solid rgba(216, 184, 120, .5); background: rgba(255, 253, 248, .7); color: #6E5527; font-family: inherit; font-size: 11px; font-weight: 800; letter-spacing: -0.2px; cursor: pointer; text-align: left; -webkit-tap-highlight-color: transparent; }
  .v2a-upd-dot { width: 6px; height: 6px; border-radius: 50%; background: #C65D3B; flex: 0 0 auto; box-shadow: 0 0 0 3px rgba(198, 93, 59, .14); }
  .v2a-upd-txt { flex: 1 1 auto; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .v2a-upd-go i { font-style: normal; color: #C65D3B; font-weight: 900; flex: 0 0 auto; }
  .v2a-upd-x { width: 30px; height: 30px; flex: 0 0 auto; border: none; border-radius: 50%; background: transparent; color: #8A7A5E; font-family: inherit; font-size: 16px; font-weight: 700; line-height: 1; cursor: pointer; padding: 0; }
  /* 45행: 오늘의 변동 칩 — 히어로 위 한 줄, 높이 32px 컴팩트 · 100% 폭
     margin-bottom: 12px = 칩 ↔ 히어로 '최소 간격'(남는 높이는 히어로의 margin-top:auto가 더해 준다) */
  .v2a-tday { flex: 0 0 auto; display: flex; align-items: center; gap: 6px; width: 100%; height: 32px; margin-top: 4px; margin-bottom: 12px; padding: 0 11px;
    border-radius: 999px; border: 1px solid rgba(15, 27, 45, .12); background: linear-gradient(180deg, #FFFDF8 0%, #FBF5E9 100%);
    font-family: inherit; color: #0F1B2D; text-align: left; cursor: pointer; -webkit-tap-highlight-color: transparent;
    box-shadow: 0 6px 14px -12px rgba(15, 27, 45, .35), inset 0 1px 0 rgba(255, 255, 255, .85); }
  .v2a-tday:active { transform: scale(0.985); }
  .v2a-tday-dot { width: 6px; height: 6px; border-radius: 50%; background: #C65D3B; flex: 0 0 auto; box-shadow: 0 0 0 3px rgba(198, 93, 59, .14); }
  .v2a-tday-k { flex: 0 0 auto; font-size: 11px; font-weight: 900; letter-spacing: -0.2px; color: #9A3E24; white-space: nowrap; }
  .v2a-tday-t { flex: 1 1 auto; min-width: 0; font-size: 11px; font-weight: 700; letter-spacing: -0.2px; color: #5B6576; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .v2a-tday-ar { flex: 0 0 auto; font-size: 12px; font-weight: 900; color: #9C7B3C; }
  @keyframes v2aPushSpin { to { transform: rotate(360deg); } }
  .v2a-brand { display: flex; align-items: center; gap: 8px; min-width: 0; flex: 1 1 auto; overflow: hidden; }
  .v2a-mark { width: 34px; height: 34px; border-radius: 11px; display: grid; place-items: center; flex: 0 0 auto;
    background: linear-gradient(158deg, #1A2C45 0%, #0F1B2D 58%, #0B1422 100%);
    box-shadow: 0 4px 10px -3px rgba(15, 27, 45, .45), inset 0 0 0 1px rgba(216, 184, 120, .38), inset 0 1px 0 rgba(255, 255, 255, .10); }
  .v2a-mark svg { width: 21px; height: 21px; display: block; }
  .v2a-bt { display: flex; flex-direction: column; gap: 3px; min-width: 0; overflow: hidden; }
  .v2a-word { font-size: 21px; font-weight: 900; letter-spacing: -0.7px; color: #0F1B2D; line-height: 1; }
  .v2a-sub { font-size: 10px; font-weight: 600; letter-spacing: -0.1px; color: #7A8494; line-height: 1; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 100%; }
  .v2a-only-return { display: none; }
  body.v2a-returning .v2a-only-first { display: none; }
  body.v2a-returning .v2a-only-return { display: inline; }

  /* 2027 정미년 배지 — 딥 네이비 + 매트 샴페인 골드 테두리 + 미니 양(丁未) 단일 선 + 테라코타 未 인장.
     기본 숨김: body.ny2027-season(시즌 게이트 2026-12-26~2027-01-07 KST · ?ny2027=1)에서만 자동 노출 */
  .v2a-year { display: none; position: relative; overflow: hidden; flex: 0 0 auto; align-items: center; gap: 5px;
    /* 34px(border-box) — 옆의 계정·닉네임 알약(#v2aAuthTop)·로고 마크(.v2a-mark)와 렌더 높이·중심 y를 똑같이 맞춘다 */
    height: 34px; padding: 0 5px 0 8px; border-radius: 999px; border: 1px solid transparent;
    background: linear-gradient(180deg, #1D3252 0%, #12233B 46%, #0A1526 100%) padding-box, linear-gradient(135deg, #F6E4BC 0%, #D8B878 24%, #9C7B3C 50%, #EBCB93 74%, #F6E4BC 100%) border-box;
    box-shadow: 0 8px 18px -8px rgba(10, 18, 32, .72), inset 0 1px 0 rgba(246, 228, 188, .26), inset 0 -8px 12px rgba(0, 0, 0, .20); }
  .v2a-year::before { content: ""; position: absolute; left: 16px; right: 16px; top: 1.5px; height: 1px; pointer-events: none;
    background: linear-gradient(90deg, rgba(246, 228, 188, 0), rgba(246, 228, 188, .75) 50%, rgba(246, 228, 188, 0)); }
  .v2a-year::after { content: ""; position: absolute; left: -34%; top: 0; bottom: 0; width: 46%; pointer-events: none;
    background: linear-gradient(100deg, rgba(255, 255, 255, 0) 0%, rgba(240, 217, 168, .22) 50%, rgba(255, 255, 255, 0) 100%); transform: skewX(-20deg); }
  body.ny2027-season .v2a-year { display: inline-flex; }
  .v2a-ram { position: relative; z-index: 1; width: 22px; height: 22px; flex: 0 0 auto; display: block; color: #E9C98E; filter: drop-shadow(0 0 3px rgba(233, 201, 142, .35)); }
  .v2a-year-txt { position: relative; z-index: 1; font-size: 11px; font-weight: 800; letter-spacing: -0.1px; color: #E9DAB8; white-space: nowrap; line-height: 1; }
  .v2a-year-txt b { font-family: Georgia, "Times New Roman", "Noto Serif CJK KR", serif; font-weight: 700; font-size: 13px; letter-spacing: 0.4px; color: #F4DFB0; }
  .v2a-year-div { position: relative; z-index: 1; width: 1px; height: 14px; margin: 0 1px 0 2px; flex: 0 0 auto;
    background: linear-gradient(180deg, rgba(216, 184, 120, 0), rgba(216, 184, 120, .65) 50%, rgba(216, 184, 120, 0)); }
  /* 2027 배지 컴팩트: 닉네임이 상단 알약에 들어오면(has-nick) '정미년'을 접어 羊 라인아트 + 2027 + 未 인장만 남긴다(7자 닉네임이 말줄임 없이 들어가도록) */
  #v2aAuthTop.has-nick + .v2a-year .v2a-year-kr { display: none; }
  .v2a-year-seal { position: relative; z-index: 1; width: 20px; height: 20px; border-radius: 6px; display: grid; place-items: center; flex: 0 0 auto;
    font-family: "Noto Serif CJK KR", "Nanum Myeongjo", Georgia, "Times New Roman", serif; font-size: 12px; font-weight: 900; line-height: 1; color: #FFF3E8;
    background: linear-gradient(145deg, #D57049 0%, #C65D3B 46%, #A4452A 100%);
    box-shadow: inset 0 1px 0 rgba(255, 224, 206, .50), inset 0 0 0 1px rgba(255, 216, 194, .30), 0 3px 6px -1px rgba(120, 48, 28, .70);
    text-shadow: 0 1px 1px rgba(96, 34, 18, .55); }

  /* ── 다크 히어로 카드 ── */
  /* 세로 숨통: .v2a-in(flex column) 안에서 히어로·내집 티켓·도크의 margin-top:auto 세 곳이 남는 높이를 똑같이 나눠 갖는다.
     앞 요소의 margin-bottom 12px은 '최소 간격' — 화면이 낮아 남는 높이가 없어도 칩↔히어로↔내집 티켓↔도크가 12px 이상 띄워지고,
     그보다 내용이 길면(로그인 상태·안드로이드 실제 가용 높이) 억지로 구기지 않고 .v2a-scroll(overflow-y:auto)로 자연 스크롤한다. */
  .v2a-hero { position: relative; overflow: hidden; flex: 0 0 auto; margin-top: auto; margin-bottom: 12px; display: flex; flex-direction: column;
    padding: 16px 20px 10px; border-radius: 28px; color: #FFFFFF;
    background:
      radial-gradient(88% 56% at 100% 0%, rgba(198, 93, 59, .30), rgba(198, 93, 59, 0) 60%),
      radial-gradient(70% 48% at 0% 100%, rgba(216, 184, 120, .13), rgba(216, 184, 120, 0) 64%),
      linear-gradient(158deg, #17283F 0%, #0F1B2D 52%, #0A1220 100%);
    box-shadow: 0 24px 40px -20px rgba(10, 18, 32, .78), inset 0 0 0 1px rgba(255, 255, 255, .05); }
  .v2a-hero::before { content: ""; position: absolute; left: 0; right: 0; top: 0; height: 3px;
    background: linear-gradient(90deg, rgba(198, 93, 59, 0) 0%, #C65D3B 14%, #E9A377 42%, #EFD49E 55%, #D07A50 74%, rgba(198, 93, 59, 0) 100%); }
  .v2a-hero-first { }
  body.v2a-returning .v2a-hero-first { display: none; }
  .v2a-hero-return { display: none; }
  body.v2a-returning .v2a-hero-return { display: flex; }
  .v2a-kick { display: flex; align-items: center; gap: 8px; font-size: 11.5px; font-weight: 800; letter-spacing: 0.1px; color: #D8B878; line-height: 1.25; }
  .v2a-hero-first .v2a-kick::before { content: ""; flex: 0 0 auto; width: 18px; height: 1.5px; border-radius: 2px; background: linear-gradient(90deg, rgba(216, 184, 120, .25), #D8B878); }
  .v2a-kick .v2a-live { width: 7px; height: 7px; border-radius: 50%; flex: 0 0 auto;
    background: radial-gradient(circle at 35% 30%, #A6E8C2 0%, #5FB98A 72%); box-shadow: 0 0 0 3px rgba(95, 185, 138, .16), 0 0 9px rgba(95, 185, 138, .65); }
  .v2a-hl { margin-top: 8px; font-size: 32px; line-height: 1.3; font-weight: 900; letter-spacing: -1.2px; color: #FFFFFF; word-break: keep-all; }
  .v2a-hl em { font-style: normal; color: var(--v2a-gold); }
  /* 66행: 홈 1줄 신호등 바 자리 확보 — 히어로 제목 위 여백만 조인다(글자 크기·줄바꿈 그대로) */
  .v2a-on .v2a-hl { margin-top: 4px; }
  .v2a-hl .v2a-hsub { display: block; margin-bottom: 2px; font-size: 24px; font-weight: 800; letter-spacing: -0.9px; color: #DCE4EE; }

  /* ── 판정 박스 ── */
  .v2a-proof { position: relative; margin-top: 6px; padding: 8px 14px 8px; border-radius: 20px;
    background: linear-gradient(180deg, rgba(255, 255, 255, .085) 0%, rgba(255, 255, 255, .032) 100%);
    border: 1px solid rgba(216, 184, 120, .28);
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, .09), 0 12px 24px -16px rgba(0, 0, 0, .6); }
  .v2a-pt { display: flex; align-items: center; gap: 8px; }
  .v2a-demo { flex: 0 0 auto; display: inline-flex; align-items: center; height: 20px; padding: 0 7px; border-radius: 6px;
    border: 1px solid rgba(216, 184, 120, .58); background: rgba(216, 184, 120, .14);
    color: #F0D9A8; font-size: 10.5px; font-weight: 800; letter-spacing: 0.3px; line-height: 1; }
  .v2a-mine { flex: 0 0 auto; display: inline-flex; align-items: center; height: 22px; padding: 0 8px; border-radius: 7px;
    background: linear-gradient(135deg, #F0D9A8 0%, #D8B878 55%, #B78D46 100%); color: #2A1C07; font-size: 11px; font-weight: 900; letter-spacing: 0.2px; line-height: 1;
    box-shadow: 0 5px 12px -5px rgba(216, 184, 120, .75), inset 0 1px 0 rgba(255, 250, 232, .60); }
  .v2a-pcond { flex: 1 1 auto; min-width: 0; font-size: 12px; font-weight: 700; letter-spacing: -0.2px; color: #C3CFDF; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .v2a-verdict { flex: 0 0 auto; display: inline-flex; align-items: center; gap: 4px; height: 24px; padding: 0 9px 0 7px; border-radius: 999px;
    background: linear-gradient(180deg, #D36A44 0%, #BC5331 60%, #A8462A 100%); color: #FFF5EE; font-size: 11.5px; font-weight: 800; letter-spacing: 0.2px; line-height: 1; white-space: nowrap;
    box-shadow: 0 5px 12px -5px rgba(168, 70, 42, .85), inset 0 1px 0 rgba(255, 222, 203, .40); }
  .v2a-verdict svg { width: 12px; height: 12px; display: block; flex: 0 0 auto; }
  .v2a-v-safe { background: linear-gradient(180deg, #2F9E6B 0%, #237E55 60%, #1B6645 100%); box-shadow: 0 5px 12px -5px rgba(27, 102, 69, .85), inset 0 1px 0 rgba(197, 240, 219, .40); color: #F0FFF7; }
  .v2a-v-risk { background: linear-gradient(180deg, #B7362F 0%, #96261F 60%, #7A1A15 100%); box-shadow: 0 5px 12px -5px rgba(122, 26, 21, .85), inset 0 1px 0 rgba(255, 203, 196, .36); color: #FFF3F1; }
  .v2a-pmid { margin-top: 4px; }
  .v2a-plbl { font-size: 12.5px; font-weight: 800; letter-spacing: -0.1px; color: #D8B878; line-height: 1.2; }
  .v2a-pval { margin-top: 2px; display: flex; align-items: baseline; gap: 9px; white-space: nowrap; }
  .v2a-num { font-size: 60px; font-weight: 900; letter-spacing: -2.4px; line-height: 0.94; color: #FFFFFF; font-feature-settings: "tnum"; font-variant-numeric: tabular-nums; }
  .v2a-num.is-sm { font-size: 46px; letter-spacing: -1.8px; }
  .v2a-unit { font-size: 18px; font-weight: 800; letter-spacing: -0.3px; color: #D8B878; }
  .v2a-g { margin-top: 5px; }
  .v2a-gh { display: flex; align-items: baseline; justify-content: space-between; font-size: 11.5px; font-weight: 600; letter-spacing: -0.1px; color: #94A5BC; line-height: 1.28; }
  .v2a-gh b { font-size: 12.5px; font-weight: 900; color: #FF9E7C; letter-spacing: 0; font-variant-numeric: tabular-nums; }
  .v2a-gb { position: relative; margin-top: 4px; height: 6px; border-radius: 999px; background: rgba(255, 255, 255, .12); }
  .v2a-gb i { position: absolute; left: 0; top: 0; bottom: 0; width: 38%; max-width: 100%; border-radius: 999px; background: linear-gradient(90deg, #B64C2D 0%, #E58A63 100%); box-shadow: 0 0 10px rgba(229, 138, 99, .45); }
  .v2a-gb s { position: absolute; left: 42%; top: -3px; bottom: -3px; width: 1.5px; background: rgba(240, 217, 168, .9); border-radius: 2px; }
  .v2a-is-safe .v2a-gh b { color: #7FD9A8; }
  .v2a-is-safe .v2a-gb i { background: linear-gradient(90deg, #1F7A52 0%, #4FC08A 100%); box-shadow: 0 0 10px rgba(79, 192, 138, .45); }
  .v2a-is-risk .v2a-gh b { color: #FF8A7E; }
  .v2a-is-risk .v2a-gb i { background: linear-gradient(90deg, #8E231D 0%, #E0584D 100%); box-shadow: 0 0 10px rgba(224, 88, 77, .45); }
  .v2a-ledger { margin-top: 5px; padding-top: 5px; border-top: 1px solid rgba(255, 255, 255, .09);
    display: flex; align-items: baseline; justify-content: space-between; white-space: nowrap;
    font-size: 11.5px; font-weight: 600; letter-spacing: -0.25px; line-height: 1.3; color: #8FA1B8; }
  .v2a-ledger b { font-weight: 800; color: #E4EAF2; font-variant-numeric: tabular-nums; }
  .v2a-ledger .op { font-weight: 700; color: #5F7089; }
  .v2a-ledger .res { color: #EBCB93; font-weight: 800; font-variant-numeric: tabular-nums; }
  .v2a-delta { margin-top: 3px; padding-top: 3px; border-top: 1px solid rgba(255, 255, 255, .09);
    display: flex; align-items: center; flex-wrap: wrap; gap: 4px 6px; font-size: 10.5px; font-weight: 700; letter-spacing: -0.25px; color: #93A5BC; line-height: 1.22; }
  .v2a-delta b { font-weight: 900; color: #FFFFFF; font-size: 11.5px; letter-spacing: -0.1px; font-variant-numeric: tabular-nums; }
  .v2a-delta .v2a-dotsep { width: 3px; height: 3px; border-radius: 50%; background: #5F7089; flex: 0 0 auto; }
  .v2a-delta .v2a-dd { white-space: nowrap; }
  .v2a-delta .v2a-dd.v2a-new b { color: #8BD8AC; }
  .v2a-pnote { margin-top: 3px; font-size: 10px; font-weight: 600; letter-spacing: -0.15px; line-height: 1.36; color: #7E90A8; word-break: keep-all; }

  /* ── 앵커링 대비: 은행 최대 한도 vs 월급이 편한 안전 컷 (실데이터·SSOT 계산값만) ── */
  .v2a-anchor { margin-top: 5px; padding-top: 5px; border-top: 1px solid rgba(255, 255, 255, .09); }
  .v2a-anchor[hidden] { display: none !important; }
  .v2a-anchor-sv { margin-top: 14px; }
  .v2a-arow { display: flex; align-items: baseline; justify-content: space-between; gap: 8px; }
  .v2a-arow + .v2a-arow { margin-top: 1px; }
  .v2a-ak { font-size: 11px; font-weight: 800; letter-spacing: -0.1px; color: #93A5BC; line-height: 1.2; white-space: nowrap; }
  .v2a-av { font-weight: 900; letter-spacing: -0.3px; font-variant-numeric: tabular-nums; line-height: 1.1; white-space: nowrap; }
  .v2a-av-bank { font-size: 14px; color: #B4C2D6; }
  .v2a-arow-safe .v2a-ak { color: #8BD8AC; }
  .v2a-av-safe { font-size: 18px; color: #EAFBF2; }
  .v2a-abar { position: relative; margin-top: 3px; height: 5px; border-radius: 999px; background: rgba(255, 255, 255, .13); overflow: hidden; }
  .v2a-abar i { position: absolute; left: 0; top: 0; bottom: 0; border-radius: 999px; background: linear-gradient(90deg, #1F7A52 0%, #4FC08A 100%); box-shadow: 0 0 8px rgba(79, 192, 138, .4); }
  .v2a-acap { margin-top: 3px; font-size: 10px; font-weight: 700; letter-spacing: -0.15px; line-height: 1.28; color: #93A5BC; word-break: keep-all; }

  /* 보유 효과: 재방문 홈 kick 옆 '저장됨' 알약 — 내 조건 저장됨 · 매일 08:30 실거래 변동 반영 */
  .v2a-saved-tag { flex: 0 0 auto; display: inline-flex; align-items: center; height: 16px; padding: 0 6px; border-radius: 999px;
    border: 1px solid rgba(79, 192, 138, .42); background: rgba(79, 192, 138, .12); color: #9CE3BD;
    font-size: 9.5px; font-weight: 900; letter-spacing: -0.1px; line-height: 1; }

  /* ── CTA ── */
  .v2a-cta-wrap { margin-top: 12px; padding-top: 0; }
  .v2a-cta { display: flex; align-items: center; justify-content: center; gap: 8px; width: 100%; height: 56px; border: none; border-radius: 17px;
    background: linear-gradient(180deg, #DB6E46 0%, #C65D3B 52%, #A9472A 100%);
    color: #FFF8F2; font-family: inherit; font-size: 17.5px; font-weight: 900; letter-spacing: -0.45px; white-space: nowrap; cursor: pointer; -webkit-tap-highlight-color: transparent;
    box-shadow: 0 16px 26px -12px rgba(198, 93, 59, .78), inset 0 1px 0 rgba(255, 226, 208, .50), inset 0 -1px 0 rgba(90, 30, 12, .35); }
  .v2a-cta:active { transform: scale(0.985); }
  .v2a-cta svg { width: 18px; height: 18px; display: block; flex: 0 0 auto; }
  .v2a-cta-sub { margin-top: 2px; text-align: center; font-size: 11px; font-weight: 600; letter-spacing: 0.1px; color: #93A4BA; }
  .v2a-cta-sub i { font-style: normal; color: rgba(216, 184, 120, .75); margin: 0 5px; }
  .v2a-cta-sub b { font-weight: 800; color: #EBCB93; }

  /* ── 브랜드 한 줄: 히어로 카드 맨 아래 조용한 서명 (강조 박스·테두리 없음) ── */
  .v2a-tagline { flex: 0 0 auto; margin: 4px 0 0; text-align: center; font-size: 11.5px; font-weight: 600; letter-spacing: -0.15px; line-height: 1.42;
    color: rgba(248, 244, 236, .72); word-break: keep-all; text-wrap: balance; }
  /* 뒷구절 '매달 마음이 편한 집.' — 히어로 강조색('버틸 수 있는 집')과 같은 샴페인 골드, 굵기·크기 변화 없이 색만 */
  .v2a-tagline-gold { color: var(--v2a-gold); }

  /* ── [내집 순위] 홈 전용 입구 — 프리미엄 블랙·골드 미니 티켓 (좌: 내집 배지 · 중앙: 카피 · 우: 골드 원형 화살표) ── */
  .v2a-rank-entry { position: relative; overflow: hidden; flex: 0 0 auto; margin-top: auto; margin-bottom: 12px; display: grid; grid-template-columns: 46px minmax(0, 1fr) 46px; align-items: center; column-gap: 10px; width: 100%; height: 68px; padding: 0 12px; border-radius: 18px;
    border: 1px solid rgba(230, 198, 135, .55);
    background:
      radial-gradient(120% 170% at 0% 0%, rgba(230, 198, 135, .16), rgba(230, 198, 135, 0) 58%),
      linear-gradient(135deg, #141923 0%, #0B0F17 100%);
    color: #F6E7C6; font-family: inherit; text-align: left; cursor: pointer; -webkit-tap-highlight-color: transparent;
    box-shadow: 0 16px 30px -18px rgba(8, 12, 20, .82), 0 3px 8px -4px rgba(8, 12, 20, .35), inset 0 1px 0 rgba(246, 228, 188, .20); }
  .v2a-rank-entry::before { content: ""; position: absolute; left: 14px; right: 14px; top: 0; height: 1px; pointer-events: none;
    background: linear-gradient(90deg, rgba(230, 198, 135, 0), rgba(246, 228, 188, .8) 50%, rgba(230, 198, 135, 0)); }
  .v2a-rank-entry:active { transform: scale(0.985); }
  .v2a-rank-badge { justify-self: center; display: inline-flex; align-items: center; justify-content: center; width: 44px; height: 40px; padding: 2px 0 0 1px; border-radius: 12px;
    background: linear-gradient(180deg, #FAEBC5 0%, #E7C68A 44%, #CFA765 100%); color: #14100A; font-size: 14px; font-weight: 900; letter-spacing: 0.02em; line-height: 1;
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, .55), 0 4px 12px -2px rgba(230, 198, 135, .35); }
  .v2a-rank-copy { min-width: 0; display: flex; flex-direction: column; align-items: center; gap: 3px; text-align: center; }
  .v2a-rank-copy b { max-width: 100%; font-size: 15.5px; font-weight: 900; letter-spacing: -0.35px; color: #FBF4E2; line-height: 1.15; white-space: nowrap; }
  .v2a-rank-copy small { max-width: 100%; font-size: 11px; font-weight: 600; letter-spacing: -0.15px; color: rgba(246, 231, 198, .66); line-height: 1.15; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .v2a-rank-go { justify-self: center; width: 34px; height: 34px; border-radius: 50%; display: inline-flex; align-items: center; justify-content: center;
    background: linear-gradient(180deg, #FAEBC5 0%, #E7C68A 46%, #CFA765 100%); color: #0B0F17;
    box-shadow: 0 4px 12px -3px rgba(230, 198, 135, .55), inset 0 1px 0 rgba(255, 255, 255, .55); }
  .v2a-rank-go svg { width: 17px; height: 17px; display: block; }
  /* 홈에 [내집 순위] 카드 1칸이 들어가도 낮은 화면(360×800·390×844)에서 도크까지 한 화면에 남도록 히어로 안쪽 여백만 조인다(글자 크기 유지)
     — 히어로가 25~35px 짧아진 만큼 칩↔히어로↔내집 티켓↔도크 최소 간격(12px)이 낮은 화면에서도 지켜진다 */
  @media (max-height: 860px) {
    .v2a-rank-entry { height: 66px; }
    .v2a-hero { padding-top: 11px; padding-bottom: 8px; }
    .v2a-hl { font-size: 27px; line-height: 1.18; margin-top: 3px; }
    .v2a-on .v2a-hl { margin-top: 3px; }
    .v2a-hl .v2a-hsub { font-size: 20px; }
    .v2a-proof { margin-top: 5px; padding-top: 6px; padding-bottom: 6px; }
    .v2a-pmid { margin-top: 2px; }
    .v2a-num { font-size: 46px; }
    .v2a-num.is-sm { font-size: 38px; }
    .v2a-unit { font-size: 15px; }
    .v2a-g { margin-top: 3px; }
    .v2a-ledger { margin-top: 3px; padding-top: 3px; }
    .v2a-delta { margin-top: 2px; padding-top: 2px; }
    .v2a-anchor { margin-top: 3px; padding-top: 3px; }
    .v2a-arow-safe .v2a-av-safe, .v2a-av-safe { font-size: 15px; }
    .v2a-av-bank { font-size: 12.5px; }
    .v2a-abar { margin-top: 2px; }
    .v2a-acap { margin-top: 2px; font-size: 9.5px; }
    .v2a-pnote { margin-top: 2px; font-size: 9.5px; line-height: 1.32; }
    .v2a-cta-wrap { margin-top: 12px; }
    .v2a-cta { height: 48px; }
    .v2a-cta-sub { display: none; }
    .v2a-tagline { margin-top: 2px; }
    .v2a-links { margin-top: 6px; }
  }

  /* ── 4아이콘 도크 — margin-top:auto는 히어로·내집 티켓과 함께 남는 높이를 3등분한다 ── */
  .v2a-dock { flex: 0 0 auto; margin-top: auto; display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 7px; }
  .v2a-d { position: relative; display: flex; flex-direction: column; align-items: center; gap: 7px; width: 100%; min-width: 0;
    padding: 10px 3px 9px; border-radius: 18px; border: 1px solid rgba(15, 27, 45, .11);
    background: linear-gradient(180deg, #FFFDF8 0%, #FBF7EE 100%); font-family: inherit; color: inherit; cursor: pointer; -webkit-tap-highlight-color: transparent;
    box-shadow: 0 8px 18px -13px rgba(15, 27, 45, .28), inset 0 1px 0 rgba(255, 255, 255, .85); }
  .v2a-d:active { transform: scale(0.98); }
  .v2a-ico-wrap { position: relative; width: 42px; height: 42px; flex: 0 0 auto; display: block; }
  .v2a-ico { width: 42px; height: 42px; border-radius: 13px; display: grid; place-items: center; flex: 0 0 auto;
    background: linear-gradient(158deg, #1B2E48 0%, #0F1B2D 62%, #0B1422 100%);
    box-shadow: 0 6px 11px -6px rgba(15, 27, 45, .55), inset 0 1px 0 rgba(255, 255, 255, .12); color: #D8B878; }
  .v2a-ico svg { width: 22px; height: 22px; display: block; }
  .v2a-lb { display: flex; align-items: center; justify-content: center; gap: 2px; max-width: 100%;
    font-size: 10.5px; font-weight: 800; letter-spacing: -0.7px; word-spacing: 0.5px; color: #0F1B2D; line-height: 1.2; white-space: nowrap; }
  .v2a-d-core .v2a-lb { letter-spacing: -0.85px; }
  .v2a-dot { display: none; width: 4px; height: 4px; border-radius: 50%; flex: 0 0 auto; }
  .v2a-d-core { border: 1.5px solid #C65D3B; padding: 9.5px 2px 8.5px;
    background: linear-gradient(180deg, #FFF9F3 0%, #FBEDE0 100%);
    box-shadow: 0 12px 22px -12px rgba(198, 93, 59, .48), inset 0 1px 0 rgba(255, 255, 255, .8); }
  .v2a-d-core .v2a-ico { background: linear-gradient(158deg, #D36A44 0%, #C65D3B 55%, #A8462A 100%);
    box-shadow: 0 6px 11px -5px rgba(168, 70, 42, .6), inset 0 1px 0 rgba(255, 225, 205, .45); color: #FFF6EE; }
  .v2a-d-core .v2a-lb { color: #9A3E24; }
  .v2a-d-core .v2a-dot { display: inline-block; background: #C65D3B; }
  /* 성적표 카드: 입력 전(처음 방문) = 맨 뒤 연한 비활성/안내 톤 + 자물쇠 배지 */
  .v2a-d-rc { border: 1px dashed rgba(15, 27, 45, .18); padding: 10px 3px 9px;
    background: linear-gradient(180deg, #FBF8F1 0%, #F5F0E5 100%); box-shadow: inset 0 1px 0 rgba(255, 255, 255, .7); }
  .v2a-d-rc .v2a-ico { background: linear-gradient(158deg, #243A57 0%, #17283F 62%, #101E33 100%); color: rgba(216, 184, 120, .72);
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, .08); }
  .v2a-d-rc .v2a-lb { color: #7B8494; }
  .v2a-lock { position: absolute; top: -4px; right: -5px; width: 16px; height: 16px; border-radius: 50%; display: grid; place-items: center;
    background: linear-gradient(135deg, #E9E3D6 0%, #CFC6B3 100%); color: #5E6878; box-shadow: 0 2px 5px -1px rgba(15, 27, 45, .3), 0 0 0 2px #FFFDF8; }
  .v2a-lock svg { width: 9px; height: 9px; display: block; }
  .v2a-unlock { display: none; position: absolute; top: -4px; right: -5px; width: 16px; height: 16px; border-radius: 50%; place-items: center;
    background: linear-gradient(135deg, #F0D9A8 0%, #D8B878 55%, #B78D46 100%); color: #2A1C07; box-shadow: 0 3px 7px -2px rgba(120, 90, 30, .55), 0 0 0 2px #FFFDF8; }
  .v2a-unlock svg { width: 9px; height: 9px; display: block; }
  /* 저장 후 재방문 = 골드 테두리 + 골드 체크 배지로 활성 */
  body.v2a-returning .v2a-d-rc { border: 1.5px solid rgba(216, 184, 120, .78); padding: 9.5px 2px 8.5px;
    background: linear-gradient(180deg, #FFFDF6 0%, #FBF2DF 100%);
    box-shadow: 0 12px 22px -12px rgba(184, 141, 70, .45), inset 0 1px 0 rgba(255, 255, 255, .85); }
  body.v2a-returning .v2a-d-rc .v2a-ico { color: #F0D9A8; box-shadow: 0 6px 11px -5px rgba(15, 27, 45, .55), inset 0 0 0 1px rgba(216, 184, 120, .35), inset 0 1px 0 rgba(255, 255, 255, .14); }
  body.v2a-returning .v2a-d-rc .v2a-lb { color: #6E5527; }
  body.v2a-returning .v2a-d-rc .v2a-dot { display: inline-block; background: #D8B878; }
  body.v2a-returning .v2a-lock { display: none; }
  body.v2a-returning .v2a-unlock { display: grid; }

  /* ── 하단 보조 줄 ── */
  .v2a-links { flex: 0 0 auto; margin-top: 6px; display: flex; flex-direction: column; align-items: center; }
  .v2a-l1 { display: flex; align-items: center; justify-content: center; gap: 6px; height: 18px; white-space: nowrap;
    font-size: 10.5px; font-weight: 600; letter-spacing: -0.25px; color: #5B6576; }
  .v2a-l1 i { font-style: normal; color: #9C7B3C; font-weight: 800; font-size: 9px; }
  .v2a-lk { border: none; background: transparent; padding: 0; font-family: inherit; font-size: inherit; font-weight: inherit; letter-spacing: inherit; color: inherit; cursor: pointer; -webkit-tap-highlight-color: transparent; }
  .v2a-l1 .v2a-data { color: #0F1B2D; font-weight: 800; }
  /* 하단 보조 줄 '부동산 뉴스'만 테라코타 글자 + 5px 점으로 강조 (높이·줄바꿈 변화 0) */
  .v2a-lk.v2a-lk-news { display: inline-flex; align-items: center; gap: 4px; color: #C85D37; font-weight: 700; }
  .v2a-lk.v2a-lk-news::before { content: ""; width: 5px; height: 5px; border-radius: 50%; background: #C85D37; flex: 0 0 auto; }
  .v2a-foot-return { display: none; }
  body.v2a-returning .v2a-foot-first { display: none; }
  body.v2a-returning .v2a-foot-return { display: flex; }
  #flexCard { scroll-margin-top: 56px; }
  #cashRange:focus { outline: 2px solid #D8B878; outline-offset: 4px; border-radius: 8px; }
  @media (max-width: 360px) {
    .v2a-in { padding-left: 16px; padding-right: 16px; }
    .v2a-seo { padding-left: 16px; padding-right: 16px; }
    .v2a-hl { font-size: 28px; letter-spacing: -1px; }
    .v2a-hl .v2a-hsub { font-size: 21px; }
    .v2a-num { font-size: 54px; }
    .v2a-num.is-sm { font-size: 42px; }
    .v2a-lb { font-size: 10px; letter-spacing: -0.55px; }
    .v2a-year-txt { font-size: 10.5px; }
    .v2a-year-txt b { font-size: 12px; }
  }
  @media (max-width: 380px) {
    .v2a-year { padding: 0 4px 0 6px; gap: 4px; }
    .v2a-year-div { display: none; }
    .v2a-year-seal { width: 18px; height: 18px; font-size: 11px; }
    .v2a-ram { width: 19px; height: 19px; }
    /* 45행: 오늘의 변동 칩이 한 줄 늘어도 작은 화면(360×800) 한 화면 유지 · 앵커링 대비 블록까지 한 화면에 들어오게 조인다 */
    .v2a-in { padding-top: calc(8px + env(safe-area-inset-top, 0px)); }
    .v2a-upd { margin-top: 3px; }
    .v2a-tday { margin-top: 3px; }
    .v2a-hero { padding: 9px 14px 6px; }
    .v2a-proof { margin-top: 4px; }
    .v2a-cta-wrap { margin-top: 12px; }
    .v2a-rank-entry { height: 60px; margin-bottom: 12px; grid-template-columns: 44px minmax(0, 1fr) 44px; column-gap: 8px; padding: 0 10px; }
    .v2a-rank-badge { width: 42px; height: 34px; padding: 2px 0 0 1px; font-size: 13px; }
    .v2a-rank-copy b { font-size: 14.5px; }
    .v2a-rank-copy small { font-size: 10.5px; }
    .v2a-rank-go { width: 32px; height: 32px; }
    .v2a-links { margin-top: 6px; }
    .v2a-tagline { margin-top: 3px; font-size: 11.5px; }
    .v2a-acap { font-size: 9.5px; }
  }
  @media (max-width: 340px) {
    .v2a-sub { display: none; }
  }
  /* 첫 화면 헤더 계정 아이콘(#v2aAuthTop) 반응형: 390px 폭에서 돋보기·계정 아이콘·2027 배지가 한 줄에 겹침 없이 들어가도록 400px 이하에서 배지를 컴팩트하게(내용 동일) */
  @media (max-width: 400px) {
    .v2a-year { padding: 0 4px 0 6px; gap: 4px; }
    .v2a-year-div { display: none; }
    .v2a-year-seal { width: 18px; height: 18px; font-size: 11px; }
    .v2a-ram { width: 19px; height: 19px; }
    .v2a-search-btn { width: 40px; }
    #v2aAuthTop { gap: 3px; padding: 0 8px 0 7px; font-size: 10.5px; }
    #v2aAuthTop.is-on { gap: 5px; }
    #v2aAuthTop > span:first-child, #v2aAuthTop svg { width: 16px; height: 16px; }
    /* 2027 배지는 '정미년'을 접은 컴팩트(羊 + 2027 + 未) — 로그인 닉네임 최대 7자(약 69px)가 말줄임 없이 다 들어가는 만큼 닉네임 폭 허용 */
    #v2aAuthTop.has-nick .v2a-auth-lb { max-width: calc(100vw - 310px); }
  }
  /* 375px 이하: 7자 한글 닉네임도 말줄임 없이 들어가도록 알약·돋보기·배지의 여백을 조금 더 조인다(겹침·줄바꿈 0) */
  @media (max-width: 380px) {
    .v2a-brand { gap: 6px; }
    .v2a-year { padding: 0 2px 0 4px; gap: 3px; }
    .v2a-ram { width: 18px; height: 18px; }
    .v2a-search-btn { width: 36px; }
    #v2aAuthTop { padding: 0 5px 0 4px; }
    #v2aAuthTop.is-on { gap: 4px; }
    /* 알약 gap이 4px로 좁아져도 점 배지 테두리가 닉네임 첫 글자에 닿지 않도록 1px 왼쪽으로 */
    #v2aAuthTopDot { right: -1px; }
    #v2aAuthTop.has-nick .v2a-auth-lb { max-width: calc(100vw - 292px); }
  }
  @media (max-width: 360px) {
    #v2aAuthTop.has-nick .v2a-auth-lb { max-width: calc(100vw - 283px); }
  }
  /* 계정 아이콘이 헤더에 들어오면 휴대폰 폭(≤445px)에서는 로고 옆 작은 태그라인을 접어 '내집컷' 워드마크·계정·배지가 한 줄에 깔끔히 들어가게 한다(아래 '오늘의 변동' 칩이 같은 안내를 보여 줌). 이 폭에서는 2027 배지도 '정미년'을 접어 컴팩트(羊 + 2027 + 未) */
  @media (max-width: 445px) {
    body.v2a-auth-ready .v2a-sub { display: none; }
    .v2a-year .v2a-year-kr { display: none; }
  }
  /* 320~340px 아주 좁은 폭: 계정 아이콘은 사람 아이콘만(라벨은 aria-label로 유지 · 34×34 터치 타깃) 두고 2027 배지의 미니 양을 접어 워드마크가 잘리지 않게 한다 */
  @media (max-width: 340px) {
    .v2a-search-btn { width: 36px; }
    #v2aAuthTop { width: 34px; padding: 0; justify-content: center; margin-right: 1px; }
    #v2aAuthTop .v2a-auth-lb { display: none; }
    .v2a-year .v2a-ram { display: none; }
  }

  /* 첫 화면 헤더 계정 알약 라벨: 로그인 닉네임이 들어오면 길어질 수 있어 말줄임(…) 처리. (42행 블록 밖에 둔다 — 새 화면 클래스 충돌 검사 대상 아님) */
  /* 한글 닉네임 윗부분 클리핑 방지: line-height 1(10.5px)로는 글자 잉크(약 12px)가 overflow:hidden 위쪽에 잘린다.
     line-height 1.35 + 상하 여유(위 3px·아래 1px — 한글 글자 몸통이 베이스라인 위로 쏠린 폰트여도 세로 가운데에 오도록) */
  .v2a-auth-lb { display: inline-block; max-width: 7.4em; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; vertical-align: bottom; line-height: 1.35; padding: 3px 0 1px; }

  /* ══ V2A 전용 서브 화면(42행): body[data-v2a-view] 상태 머신 · ← 홈 고정 상단 바 ══ */
  #v2aSub { display: none; }
  #v2aSub[hidden] { display: none !important; }
  body.v2a-on[data-v2a-view="buy"] #v2aSub,
  body.v2a-on[data-v2a-view="survive"] #v2aSub,
  body.v2a-on[data-v2a-view="input"] #v2aSub,
  body.v2a-on[data-v2a-view="card"] #v2aSub,
  body.v2a-on[data-v2a-view="search"] #v2aSub,
  body.v2a-on[data-v2a-view="watch"] #v2aSub,
  body.v2a-on[data-v2a-view="feedback"] #v2aSub { display: block; }
  body.v2a-on[data-v2a-view="buy"] #v2aHome,
  body.v2a-on[data-v2a-view="survive"] #v2aHome,
  body.v2a-on[data-v2a-view="input"] #v2aHome,
  body.v2a-on[data-v2a-view="card"] #v2aHome,
  body.v2a-on[data-v2a-view="search"] #v2aHome,
  body.v2a-on[data-v2a-view="watch"] #v2aHome,
  body.v2a-on[data-v2a-view="feedback"] #v2aHome { display: none !important; }
  .v2a-views, .v2a-views * { box-sizing: border-box; }
  #v2aSub { position: relative; min-height: 100vh; min-height: 100dvh; color: #0F1B2D;
    background:
      radial-gradient(120% 44% at 100% 0%, rgba(216, 184, 120, .22), rgba(216, 184, 120, 0) 62%),
      radial-gradient(90% 34% at 0% 100%, rgba(198, 93, 59, .06), rgba(198, 93, 59, 0) 60%),
      linear-gradient(180deg, #F8F4EB 0%, #F1EBDE 100%); }
  .v2a-sub-in { max-width: 480px; margin: 0 auto; padding-bottom: calc(28px + env(safe-area-inset-bottom, 0px)); }
  .v2a-subbar { position: sticky; top: 0; z-index: 20; display: grid; grid-template-columns: 1fr auto 1fr; align-items: center; gap: 6px;
    height: calc(56px + env(safe-area-inset-top, 0px)); padding: env(safe-area-inset-top, 0px) 14px 0;
    background: rgba(250, 246, 238, .93); -webkit-backdrop-filter: blur(12px); backdrop-filter: blur(12px);
    border-bottom: 1px solid rgba(15, 27, 45, .08); }
  .v2a-back { justify-self: start; display: inline-flex; align-items: center; gap: 3px; height: 36px; padding: 0 12px 0 8px;
    border: 1px solid rgba(15, 27, 45, .16); border-radius: 999px; background: linear-gradient(180deg, #1B2E48 0%, #101D32 100%);
    color: #F0D9A8; font-family: inherit; font-size: 13.5px; font-weight: 800; letter-spacing: -0.2px; cursor: pointer;
    box-shadow: 0 6px 14px -8px rgba(10, 18, 32, .6), inset 0 1px 0 rgba(255, 255, 255, .12); -webkit-tap-highlight-color: transparent; }
  .v2a-back svg { width: 16px; height: 16px; display: block; }
  .v2a-back:active { transform: scale(0.97); }
  .v2a-subtitle { font-size: 16px; font-weight: 900; letter-spacing: -0.5px; color: #0F1B2D; white-space: nowrap; line-height: 1; }
  .v2a-subacts { justify-self: end; display: flex; align-items: center; gap: 6px; min-width: 0; }
  .v2a-subsearch { width: 36px; height: 36px; flex: 0 0 auto; display: grid; place-items: center; padding: 0; border-radius: 999px; border: 1px solid rgba(15, 27, 45, .16); background: #FFFDF8; color: #0F1B2D; cursor: pointer; box-shadow: 0 6px 14px -10px rgba(15, 27, 45, .35); -webkit-tap-highlight-color: transparent; }
  .v2a-subsearch svg { width: 17px; height: 17px; display: block; }
  .v2a-subsearch[hidden] { display: none; }
  .v2a-subact { justify-self: end; height: 32px; padding: 0 11px; border-radius: 999px; border: 1px solid rgba(198, 93, 59, .38);
    background: rgba(198, 93, 59, .08); color: #A4452A; font-family: inherit; font-size: 12px; font-weight: 800; letter-spacing: -0.2px; cursor: pointer; white-space: nowrap; }
  .v2a-subact[hidden] { display: none; }
  .v2a-view { display: none; padding: 14px 16px 0; }
  .v2a-view [hidden] { display: none !important; }
  body[data-v2a-view="buy"] #v2aViewBuy,
  body[data-v2a-view="survive"] #v2aViewSurvive,
  body[data-v2a-view="input"] #v2aViewInput,
  body[data-v2a-view="card"] #v2aViewCard,
  body[data-v2a-view="search"] #v2aViewSearch,
  body[data-v2a-view="watch"] #v2aViewWatch,
  body[data-v2a-view="feedback"] #v2aViewFeedback { display: block; }
  .v2a-loading { padding: 44px 0; text-align: center; font-size: 13px; font-weight: 700; color: #7A8494; }

  /* 공통 다크 요약 카드 */
  .v2a-sumcard { position: relative; overflow: hidden; border-radius: 26px; padding: 22px 18px 18px; color: #FFFFFF;
    background:
      radial-gradient(88% 56% at 100% 0%, rgba(198, 93, 59, .30), rgba(198, 93, 59, 0) 60%),
      radial-gradient(70% 48% at 0% 100%, rgba(216, 184, 120, .13), rgba(216, 184, 120, 0) 64%),
      linear-gradient(158deg, #17283F 0%, #0F1B2D 52%, #0A1220 100%);
    box-shadow: 0 24px 40px -22px rgba(10, 18, 32, .78), inset 0 0 0 1px rgba(255, 255, 255, .05); }
  .v2a-sumcard::before { content: ""; position: absolute; left: 0; right: 0; top: 0; height: 3px;
    background: linear-gradient(90deg, rgba(198, 93, 59, 0) 0%, #C65D3B 14%, #E9A377 42%, #EFD49E 55%, #D07A50 74%, rgba(198, 93, 59, 0) 100%); }
  .v2a-by-tag { margin-top: 12px; display: flex; align-items: center; gap: 8px; }
  .v2a-by-cond { flex: 1 1 auto; min-width: 0; font-size: 14px; font-weight: 800; letter-spacing: -0.3px; color: #E4EAF2; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .v2a-by-lbl { margin-top: 22px; font-size: 13px; font-weight: 800; letter-spacing: -0.2px; color: #D8B878; }
  .v2a-by-num { margin-top: 4px; display: flex; align-items: baseline; gap: 8px; }
  .v2a-by-num b { font-size: 64px; font-weight: 900; letter-spacing: -2.4px; line-height: 0.95; color: #FFFFFF; font-variant-numeric: tabular-nums; }
  .v2a-by-num span { font-size: 20px; font-weight: 800; color: #EBCB93; }
  .v2a-by-meta { margin-top: 14px; display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }
  .v2a-by-m { padding: 10px 12px; border-radius: 14px; background: rgba(255, 255, 255, .06); border: 1px solid rgba(216, 184, 120, .2); display: flex; flex-direction: column; gap: 3px; min-width: 0; }
  .v2a-by-m span { font-size: 11px; font-weight: 700; color: #93A5BC; }
  .v2a-by-m b { font-size: 15.5px; font-weight: 900; color: #F4E7CB; letter-spacing: -0.3px; font-variant-numeric: tabular-nums; white-space: nowrap; }
  .v2a-by-regttl { margin-top: 18px; font-size: 11.5px; font-weight: 800; letter-spacing: 0.1px; color: #93A5BC; }
  .v2a-by-regs { margin-top: 6px; border-top: 1px solid rgba(255, 255, 255, .09); }
  .v2a-regrow { width: 100%; display: flex; align-items: center; gap: 8px; height: 50px; padding: 0 2px; border: none; border-bottom: 1px solid rgba(255, 255, 255, .07); background: transparent; color: #FFFFFF; font-family: inherit; cursor: pointer; -webkit-tap-highlight-color: transparent; }
  .v2a-regrow:active { background: rgba(255, 255, 255, .04); }
  .v2a-regname { flex: 1 1 auto; text-align: left; font-size: 15px; font-weight: 800; letter-spacing: -0.3px; color: #F2F5F9; }
  .v2a-regcnt { font-size: 14px; font-weight: 900; color: #EBCB93; font-variant-numeric: tabular-nums; }
  .v2a-regrow svg { width: 16px; height: 16px; display: block; color: #6F8098; flex: 0 0 auto; }
  .v2a-cta-go { margin-top: 18px; }

  /* 세부 목록 · 칩 · 단지 행 */
  .v2a-detbar { display: flex; align-items: center; justify-content: space-between; }
  .v2a-backbtn { height: 36px; padding: 0 13px; border-radius: 999px; border: 1px solid rgba(15, 27, 45, .14); background: #FFFDF8; color: #0F1B2D; font-family: inherit; font-size: 13px; font-weight: 800; letter-spacing: -0.2px; cursor: pointer; box-shadow: 0 6px 14px -10px rgba(15, 27, 45, .35); }
  .v2a-chiprow { margin-top: 12px; display: flex; gap: 6px; overflow-x: auto; padding-bottom: 2px; -webkit-overflow-scrolling: touch; scrollbar-width: none; }
  .v2a-chiprow::-webkit-scrollbar { display: none; }
  .v2a-chip { flex: 0 0 auto; height: 36px; padding: 0 12px; border-radius: 999px; border: 1px solid rgba(15, 27, 45, .12); background: #FFFDF8; color: #33415A; font-family: inherit; font-size: 13px; font-weight: 800; letter-spacing: -0.2px; cursor: pointer; white-space: nowrap; }
  .v2a-chip b { font-weight: 900; color: #9A3E24; margin-left: 3px; font-variant-numeric: tabular-nums; }
  .v2a-chip.on { background: linear-gradient(180deg, #1B2E48 0%, #101D32 100%); border-color: #101D32; color: #F6E7C6; }
  .v2a-chip.on b { color: #EBCB93; }
  .v2a-detmeta { margin-top: 12px; font-size: 12px; font-weight: 700; color: #6B7684; letter-spacing: -0.15px; word-break: keep-all; line-height: 1.45; text-wrap: balance; }
  .v2a-detmeta b { color: #0F1B2D; font-weight: 900; }
  .v2a-rows { margin-top: 8px; display: flex; flex-direction: column; gap: 8px; }
  .v2a-row { display: flex; flex-direction: column; gap: 3px; width: 100%; text-align: left; padding: 13px 14px 12px; border-radius: 16px; border: 1px solid rgba(15, 27, 45, .09); background: linear-gradient(180deg, #FFFDF8 0%, #FBF7EE 100%); font-family: inherit; color: #0F1B2D; cursor: pointer; box-shadow: 0 8px 18px -14px rgba(15, 27, 45, .35), inset 0 1px 0 rgba(255, 255, 255, .85); -webkit-tap-highlight-color: transparent; }
  .v2a-row:active { transform: scale(0.99); }
  .v2a-row-l1 { display: flex; align-items: center; justify-content: space-between; gap: 6px; }
  .v2a-row-loc { font-size: 11.5px; font-weight: 700; color: #7A8494; letter-spacing: -0.15px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .v2a-row-name { font-size: 15.5px; font-weight: 900; letter-spacing: -0.4px; color: #0F1B2D; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .v2a-row-l2 { display: flex; align-items: baseline; gap: 8px; margin-top: 2px; }
  .v2a-row-price { font-size: 15px; font-weight: 900; color: #0F1B2D; letter-spacing: -0.3px; font-variant-numeric: tabular-nums; }
  .v2a-row-req { font-size: 12px; font-weight: 800; color: #9A3E24; letter-spacing: -0.2px; font-variant-numeric: tabular-nums; }
  .v2a-row-l3 { font-size: 11px; font-weight: 600; color: #7A8494; letter-spacing: -0.1px; }
  .v2a-tag { flex: 0 0 auto; display: inline-flex; align-items: center; height: 20px; padding: 0 7px; border-radius: 6px; font-size: 10.5px; font-weight: 800; }
  .v2a-tag-bargain { border: 1px solid rgba(198, 93, 59, .34); background: rgba(198, 93, 59, .10); color: #A4452A; }
  .v2a-vchip { flex: 0 0 auto; display: inline-flex; align-items: center; height: 22px; padding: 0 9px; border-radius: 999px; font-size: 11px; font-weight: 900; letter-spacing: 0.1px; }
  .v2a-vc-safe { background: linear-gradient(180deg, #2F9E6B 0%, #237E55 60%, #1B6645 100%); color: #F0FFF7; }
  .v2a-vc-warn { background: linear-gradient(180deg, #D36A44 0%, #BC5331 60%, #A8462A 100%); color: #FFF5EE; }
  .v2a-vc-risk { background: linear-gradient(180deg, #B7362F 0%, #96261F 60%, #7A1A15 100%); color: #FFF3F1; }
  .v2a-more { width: 100%; height: 48px; margin-top: 10px; border-radius: 15px; border: 1px solid rgba(15, 27, 45, .14); background: #FFFDF8; color: #0F1B2D; font-family: inherit; font-size: 13.5px; font-weight: 800; cursor: pointer; }
  .v2a-empty { padding: 14px 0 4px; }
  .v2a-empty b { display: block; font-size: 18px; font-weight: 900; color: #FFFFFF; letter-spacing: -0.4px; }
  .v2a-empty p { margin-top: 6px; font-size: 13px; font-weight: 600; color: #93A5BC; }
  .v2a-empty .v2a-cta { margin-top: 16px; }

  /* 버틸 수 있는 집 요약 */
  .v2a-sv-head { margin-top: 12px; display: flex; align-items: center; gap: 8px; }
  .v2a-sv-head .v2a-verdict { margin-left: auto; }
  .v2a-sv-mid { margin-top: 18px; display: flex; align-items: flex-end; justify-content: space-between; gap: 10px; }
  .v2a-sv-num b { font-size: 62px; font-weight: 900; letter-spacing: -2.4px; line-height: 0.95; color: #FFFFFF; font-variant-numeric: tabular-nums; }
  .v2a-sv-num small { font-size: 15px; font-weight: 800; color: #D8B878; margin-left: 6px; letter-spacing: -0.2px; }
  .v2a-sv-pct { text-align: right; padding-bottom: 4px; flex: 0 0 auto; }
  .v2a-sv-pct span { display: block; font-size: 11.5px; font-weight: 700; color: #93A5BC; }
  .v2a-sv-pct b { font-size: 24px; font-weight: 900; color: #FF9E7C; letter-spacing: -0.6px; font-variant-numeric: tabular-nums; }
  .v2a-sv-gauge { position: relative; margin-top: 12px; height: 6px; border-radius: 999px; background: rgba(255, 255, 255, .12); }
  .v2a-sv-gauge i { position: absolute; left: 0; top: 0; bottom: 0; border-radius: 999px; background: linear-gradient(90deg, #B64C2D 0%, #E58A63 100%); }
  .v2a-sv-gauge s { position: absolute; left: 42%; top: -3px; bottom: -3px; width: 1.5px; background: rgba(240, 217, 168, .9); border-radius: 2px; }
  .v2a-sv-ledger { margin-top: 12px; }
  .v2a-sv-bands { margin-top: 16px; display: grid; grid-template-columns: repeat(3, 1fr); gap: 7px; }
  .v2a-band { display: flex; flex-direction: column; align-items: center; gap: 3px; padding: 10px 4px 9px; border-radius: 14px; border: 1px solid rgba(255, 255, 255, .12); background: rgba(255, 255, 255, .045); font-family: inherit; cursor: pointer; -webkit-tap-highlight-color: transparent; }
  .v2a-band span { font-size: 11.5px; font-weight: 800; color: #C9D4E2; }
  .v2a-band b { font-size: 15px; font-weight: 900; letter-spacing: -0.3px; color: #FFFFFF; font-variant-numeric: tabular-nums; }
  .v2a-band.on { border-color: rgba(216, 184, 120, .8); background: rgba(216, 184, 120, .14); box-shadow: inset 0 1px 0 rgba(255, 255, 255, .1); }
  .v2a-band.v2a-bs-safe b { color: #8BD8AC; }
  .v2a-band.v2a-bs-warn b { color: #FFB48F; }
  .v2a-band.v2a-bs-risk b { color: #FF9C93; }
  .v2a-sv-price { font-size: 34px; font-weight: 900; letter-spacing: -1.2px; color: #FFFFFF; margin-top: 2px; }
  .v2a-sv-note { margin-top: 10px; font-size: 12.5px; font-weight: 700; color: #C3CFDF; line-height: 1.5; word-break: keep-all; }
  .v2a-svcard .v2a-ledger { color: #8FA1B8; }
  .v2a-svcard .v2a-ledger b { color: #E4EAF2; }
  .v2a-svcard .v2a-ledger .op { color: #5F7089; }
  .v2a-svcard .v2a-ledger .res { color: #EBCB93; }

  /* 내 정보 입력: 기존 #filterPanel 을 이 자리로 옮겨 V2A 톤으로 입힌다 */
  .v2a-inlead { padding: 4px 4px 10px; }
  .v2a-inkick { display: inline-block; font-size: 11.5px; font-weight: 800; letter-spacing: 0.1px; color: #9C7B3C; }
  .v2a-inlead p { margin-top: 4px; font-size: 13px; font-weight: 700; color: #5B6576; letter-spacing: -0.2px; }
  .v2a-inhost { min-height: 80px; }
  .v2a-incta { position: sticky; bottom: 0; z-index: 5; margin: 14px -16px 0; padding: 16px 16px calc(14px + env(safe-area-inset-bottom, 0px));
    background: #F4EFE6; box-shadow: 0 -10px 14px -10px rgba(15, 27, 45, .10); }
  /* 보유 효과 1줄 앵커: 저장 CTA 바로 위 — 저장해 두면 내 조건 저장됨 · 매일 08:30 실거래 변동 반영 */
  .v2a-inkeep { margin: 0 2px 9px; text-align: center; font-size: 11.5px; font-weight: 700; letter-spacing: -0.2px; line-height: 1.4; color: #5B6576; word-break: keep-all; }
  .v2a-inkeep b { font-weight: 900; color: #9A3E24; }
  #v2aViewInput #filterPanel { background: linear-gradient(160deg, #17283F 0%, #0F1B2D 55%, #0A1220 100%); border: 1px solid rgba(216, 184, 120, .26); border-radius: 22px; padding: 18px 15px 16px;
    box-shadow: 0 18px 32px -20px rgba(10, 18, 32, .7), inset 0 1px 0 rgba(255, 255, 255, .07); }
  #v2aViewInput #filterPanel .step-num { background: rgba(216, 184, 120, .14); color: #EBCB93; border-color: rgba(216, 184, 120, .44); }
  #v2aViewInput #filterPanel .step-lbl { color: #DCE4EE; }
  #v2aViewInput #filterPanel .seg-btn, #v2aViewInput #filterPanel .reg-btn, #v2aViewInput #filterPanel .bud-btn { border-color: rgba(255, 255, 255, .13); background: rgba(255, 255, 255, .045); color: #DCE4EE; }
  #v2aViewInput #filterPanel .seg-btn.active, #v2aViewInput #filterPanel .reg-btn.active, #v2aViewInput #filterPanel .bud-btn.active { background: linear-gradient(135deg, #F0D9A8 0%, #D8B878 55%, #B78D46 100%); border-color: #E9CD96; color: #2A1C07; box-shadow: 0 6px 14px -8px rgba(216, 184, 120, .6); }
  #v2aViewInput #filterPanel .goal-btn { border-color: rgba(255, 255, 255, .13); background: rgba(255, 255, 255, .045); color: #DCE4EE; }
  #v2aViewInput #filterPanel .goal-btn.active { border-color: #D8B878; background: rgba(216, 184, 120, .16); color: #EBCB93; }
  #v2aViewInput #filterPanel .first-home-btn { border-color: rgba(216, 184, 120, .34); background: rgba(216, 184, 120, .08); color: #F3E7C8; }
  #v2aViewInput #filterPanel .first-home-btn.active { background: linear-gradient(135deg, #FBE7AC 0%, #E8C56A 100%); border-color: #FBE7AC; color: #241707; }
  #v2aViewInput #filterPanel .loan-hint { color: #8FA1B8; white-space: normal !important; line-height: 1.5; }
  #v2aViewInput #filterPanel .hh300-toggle { border-color: rgba(255, 255, 255, .13); background: rgba(255, 255, 255, .045); color: #DCE4EE; }
  #v2aViewInput #filterPanel .hh300-toggle.active { border-color: #D8B878; background: rgba(216, 184, 120, .16); color: #EBCB93; }
  #v2aViewInput #filterPanel .hh300-hint { color: #8FA1B8; }
  #v2aViewInput #filterPanel .custom-cash-wrap { background: rgba(7, 12, 22, .85); border-color: rgba(216, 184, 120, .34); }
  #v2aViewInput #filterPanel .custom-cash-wrap input[type="range"] { accent-color: #D8B878; }
  #v2aViewInput #filterPanel .reg-sgg { border-color: rgba(255, 255, 255, .13); background: rgba(255, 255, 255, .045); }
  #v2aViewInput #filterPanel .reg-sgg-lbl { color: #DCE4EE; }
  #v2aViewInput #filterPanel .reg-sgg-hint { color: #8FA1B8; }
  #v2aViewInput #filterPanel .reg-sgg-clear { border-color: rgba(216, 184, 120, .45); background: rgba(216, 184, 120, .12); color: #EBCB93; }
  #v2aViewInput #filterPanel .sgg-chip { border-color: rgba(255, 255, 255, .13); background: rgba(255, 255, 255, .045); color: #DCE4EE; }
  #v2aViewInput #filterPanel .sgg-chip b { color: #8FA1B8; }
  #v2aViewInput #filterPanel .sgg-chip.on { background: linear-gradient(135deg, #F0D9A8 0%, #D8B878 55%, #B78D46 100%); border-color: #E9CD96; color: #2A1C07; box-shadow: 0 6px 14px -8px rgba(216, 184, 120, .6); }
  #v2aViewInput #filterPanel .sgg-chip.on b { color: #4A3608; }
  #v2aViewInput #filterPanel .reg-sgg-sum { color: #EBCB93; }
  #v2aViewInput #filterPanel .filter-apply-row { display: none; }
  #v2aViewInput #filterPanel > div:last-child { color: #7E90A8 !important; white-space: normal !important; padding: 0 2px; }

  /* 성적표 카드: 기존 #flexCard · #flexShareBar 를 이 자리로 옮겨 온다 */
  #v2aViewCard { padding-top: 16px; }
  #v2aCardHost { min-height: 120px; }

  /* 43행: 단지 검색 · 관심 단지 · 건의하기 전용 화면 */
  .v2a-slead { padding: 4px 4px 12px; }
  .v2a-slead p { margin-top: 4px; font-size: 13px; font-weight: 700; color: #5B6576; letter-spacing: -0.2px; line-height: 1.5; word-break: keep-all; }
  .v2a-slead p [data-v2a-rows] { color: #0F1B2D; font-weight: 900; }
  .v2a-sbox { position: relative; display: flex; align-items: center; gap: 8px; height: 52px; padding: 0 10px 0 13px; border-radius: 16px; background: #FFFDF8; border: 1px solid rgba(15, 27, 45, .14); box-shadow: 0 10px 22px -16px rgba(15, 27, 45, .4), inset 0 1px 0 rgba(255, 255, 255, .9); }
  .v2a-sbox:focus-within { border-color: rgba(198, 93, 59, .55); box-shadow: 0 0 0 3px rgba(198, 93, 59, .10), 0 10px 22px -16px rgba(15, 27, 45, .4); }
  .v2a-sico { flex: 0 0 auto; color: #9C7B3C; display: grid; place-items: center; }
  .v2a-sico svg { width: 19px; height: 19px; display: block; }
  .v2a-sinput { flex: 1 1 auto; min-width: 0; height: 100%; border: none; outline: none; background: transparent; font-family: inherit; font-size: 15px; font-weight: 700; letter-spacing: -0.3px; color: #0F1B2D; -webkit-appearance: none; appearance: none; padding: 0; }
  .v2a-sinput::placeholder { color: #9AA4B2; font-weight: 600; }
  .v2a-sinput::-webkit-search-cancel-button { display: none; }
  .v2a-sclear { flex: 0 0 auto; width: 28px; height: 28px; border-radius: 50%; border: none; background: rgba(15, 27, 45, .08); color: #5B6576; font-family: inherit; font-size: 16px; font-weight: 800; line-height: 1; cursor: pointer; padding: 0; }
  .v2a-sclear[hidden] { display: none; }
  .v2a-sq { margin-top: 10px; display: flex; gap: 6px; flex-wrap: wrap; }
  .v2a-sq-chip { height: 32px; padding: 0 12px; border-radius: 999px; border: 1px solid rgba(15, 27, 45, .12); background: #FFFDF8; color: #33415A; font-family: inherit; font-size: 12px; font-weight: 800; letter-spacing: -0.2px; cursor: pointer; -webkit-tap-highlight-color: transparent; }
  .v2a-sq-chip:active { transform: scale(0.97); }
  .v2a-s-empty { margin-top: 4px; padding: 24px 16px; border-radius: 18px; border: 1px dashed rgba(15, 27, 45, .16); background: rgba(255, 253, 248, .7); text-align: center; }
  .v2a-s-empty b { display: block; font-size: 15px; font-weight: 900; color: #0F1B2D; letter-spacing: -0.3px; }
  .v2a-s-empty p { margin-top: 5px; font-size: 12px; font-weight: 600; color: #6B7684; line-height: 1.5; word-break: keep-all; }
  .v2a-watch { min-height: 60px; }
  .v2a-witem { position: relative; }
  .v2a-witem .v2a-row { padding-right: 50px; }
  .v2a-wdel { position: absolute; top: 9px; right: 8px; width: 34px; height: 34px; border-radius: 50%; border: 1px solid rgba(15, 27, 45, .12); background: #FFFDF8; color: #7A8494; display: grid; place-items: center; cursor: pointer; padding: 0; -webkit-tap-highlight-color: transparent; }
  .v2a-wdel svg { width: 13px; height: 13px; display: block; }
  .v2a-wempty { padding: 26px 16px 22px; border-radius: 20px; border: 1px dashed rgba(15, 27, 45, .18); background: linear-gradient(180deg, #FFFDF8 0%, #FBF7EE 100%); text-align: center; }
  .v2a-wempty b { display: block; font-size: 16px; font-weight: 900; color: #0F1B2D; letter-spacing: -0.4px; }
  .v2a-wempty p { margin-top: 6px; font-size: 12.5px; font-weight: 600; color: #6B7684; line-height: 1.55; word-break: keep-all; }
  .v2a-wempty p b { display: inline; font-size: inherit; letter-spacing: inherit; }
  .v2a-wempty .v2a-cta { margin-top: 15px; height: 50px; font-size: 15.5px; }
  .v2a-fb-card { border-radius: 22px; padding: 14px 14px 13px; background: linear-gradient(160deg, #17283F 0%, #0F1B2D 55%, #0A1220 100%); border: 1px solid rgba(216, 184, 120, .26); box-shadow: 0 18px 32px -20px rgba(10, 18, 32, .7), inset 0 1px 0 rgba(255, 255, 255, .07); }
  .v2a-fb-lbl { font-size: 11.5px; font-weight: 800; letter-spacing: -0.1px; color: #D8B878; }
  .v2a-fb-cats { margin-top: 7px; display: grid; grid-template-columns: repeat(3, 1fr); gap: 6px; }
  .v2a-fb-cat { height: 36px; border-radius: 10px; border: 1px solid rgba(255, 255, 255, .13); background: rgba(255, 255, 255, .045); color: #DCE4EE; font-family: inherit; font-size: 12px; font-weight: 800; letter-spacing: -0.2px; cursor: pointer; padding: 0 2px; white-space: nowrap; }
  .v2a-fb-cat.active { background: linear-gradient(135deg, #F0D9A8 0%, #D8B878 55%, #B78D46 100%); border-color: #E9CD96; color: #2A1C07; }
  .v2a-fb-lblrow { margin-top: 11px; display: flex; align-items: baseline; justify-content: space-between; }
  .v2a-fb-count { font-size: 10.5px; font-weight: 700; color: #8FA1B8; font-variant-numeric: tabular-nums; }
  .v2a-fb-count.ok { color: #8BD8AC; }
  .v2a-fb-count.over { color: #FF9C93; }
  .v2a-fb-ta { margin-top: 6px; width: 100%; min-height: 92px; padding: 10px 12px; border-radius: 14px; border: 1px solid rgba(255, 255, 255, .14); background: rgba(7, 12, 22, .55); color: #F2F5F9; font-family: inherit; font-size: 14px; font-weight: 600; line-height: 1.55; letter-spacing: -0.2px; resize: vertical; box-sizing: border-box; }
  .v2a-fb-ta::placeholder { color: #6F8098; }
  .v2a-fb-ta:focus { outline: none; border-color: rgba(216, 184, 120, .65); box-shadow: 0 0 0 3px rgba(216, 184, 120, .12); }
  .v2a-fb-ctx { margin-top: 8px; padding: 8px 11px; border-radius: 12px; background: rgba(255, 255, 255, .045); border: 1px solid rgba(255, 255, 255, .07); }
  .v2a-fb-ctx span { display: block; font-size: 10px; font-weight: 700; color: #8FA1B8; }
  .v2a-fb-ctx b { display: block; margin-top: 3px; font-size: 11px; font-weight: 700; color: #C3CFDF; line-height: 1.45; word-break: break-all; }
  .v2a-fb-err { display: none; margin-top: 9px; font-size: 12px; font-weight: 800; color: #FF9C93; }
  .v2a-fb-submit { margin-top: 10px; height: 48px; font-size: 16.5px; }
  .v2a-fb-privacy { margin-top: 7px; text-align: center; font-size: 10.5px; font-weight: 600; color: #7E90A8; line-height: 1.45; word-break: keep-all; }
  .v2a-fb-log { margin-top: 12px; border-radius: 22px; padding: 14px 14px 11px; background: linear-gradient(180deg, #FFFDF8 0%, #FBF7EE 100%); border: 1px solid rgba(15, 27, 45, .09); box-shadow: 0 10px 22px -18px rgba(15, 27, 45, .35), inset 0 1px 0 rgba(255, 255, 255, .85); }
  .v2a-fb-log-h { display: flex; align-items: baseline; gap: 8px; flex-wrap: wrap; }
  .v2a-fb-log-h b { font-size: 14px; font-weight: 900; letter-spacing: -0.35px; color: #0F1B2D; }
  .v2a-fb-log-h span { font-size: 10.5px; font-weight: 600; color: #7A8494; letter-spacing: -0.1px; }
  .v2a-fb-log-list { margin: 9px 0 0; padding: 0; list-style: none; border-top: 1px solid rgba(15, 27, 45, .08); }
  .v2a-fb-log-list li { display: grid; grid-template-columns: auto 1fr auto; align-items: center; gap: 8px; padding: 8px 0; border-bottom: 1px solid rgba(15, 27, 45, .06); }
  .v2a-fb-log-list li:last-child { border-bottom: none; }
  .v2a-fb-log-list time { font-size: 10.5px; font-weight: 800; color: #9C7B3C; font-variant-numeric: tabular-nums; white-space: nowrap; }
  .v2a-fb-log-list p { margin: 0; font-size: 12px; font-weight: 800; letter-spacing: -0.25px; color: #1B2940; line-height: 1.4; word-break: keep-all; }
  .v2a-fb-done { flex: 0 0 auto; display: inline-flex; align-items: center; height: 21px; padding: 0 7px; border-radius: 999px; background: rgba(47, 158, 107, .12); border: 1px solid rgba(47, 158, 107, .32); color: #237E55; font-size: 10px; font-weight: 900; white-space: nowrap; }
  .v2a-fb-log-foot { margin-top: 8px; font-size: 10.5px; font-weight: 600; color: #7A8494; word-break: keep-all; }
  .v2a-fb-log-list .v2a-fb-times { display: block; margin-top: 2px; font-size: 10.5px; font-weight: 700; letter-spacing: -0.1px; color: #7A8494; font-variant-numeric: tabular-nums; }
  .v2a-fb-log-foot [data-v2a-rows] { color: #0F1B2D; font-weight: 800; }

  /* ── 45행: 오늘의 변동 전용 화면 (변동된 단지만) ── */
  body.v2a-on[data-v2a-view="changes"] #v2aSub { display: block; }
  body.v2a-on[data-v2a-view="changes"] #v2aHome { display: none !important; }
  body[data-v2a-view="changes"] #v2aViewChanges { display: block; }
  .v2a-chg { min-height: 60px; }
  .v2a-chgcard { padding: 20px 18px 16px; }
  .v2a-chg-lbl { margin-top: 14px; font-size: 12.5px; font-weight: 800; letter-spacing: -0.2px; color: #D8B878; }
  .v2a-chg-total { margin-top: 2px; display: flex; align-items: baseline; gap: 7px; }
  .v2a-chg-total b { font-size: 58px; font-weight: 900; letter-spacing: -2.2px; line-height: 1; color: #FFFFFF; font-variant-numeric: tabular-nums; }
  .v2a-chg-total span { font-size: 18px; font-weight: 800; color: #EBCB93; }
  .v2a-chg-stats { margin-top: 14px; display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 6px; }
  .v2a-chg-stat { padding: 9px 9px 8px; border-radius: 13px; background: rgba(255, 255, 255, .06); border: 1px solid rgba(216, 184, 120, .2); display: flex; flex-direction: column; gap: 3px; min-width: 0; }
  .v2a-chg-stat span { font-size: 10.5px; font-weight: 700; color: #93A5BC; letter-spacing: -0.2px; word-break: keep-all; line-height: 1.25; }
  .v2a-chg-stat b { font-size: 15px; font-weight: 900; color: #F4E7CB; letter-spacing: -0.3px; font-variant-numeric: tabular-nums; white-space: nowrap; }
  .v2a-chg-s-new b { color: #F0D9A8; }
  .v2a-chg-s-drop b { color: #8BD8AC; }
  .v2a-chg-s-up b { color: #FF9E7C; }
  .v2a-chg-base { margin-top: 12px; padding-top: 10px; border-top: 1px solid rgba(255, 255, 255, .09); font-size: 10.5px; font-weight: 600; letter-spacing: -0.15px; line-height: 1.45; color: #8FA1B8; word-break: keep-all; }
  .v2a-chg-zero b { display: block; margin-top: 18px; font-size: 24px; font-weight: 900; letter-spacing: -0.8px; line-height: 1.32; color: #FFFFFF; word-break: keep-all; }
  .v2a-chg-zero p { margin-top: 9px; font-size: 12.5px; font-weight: 600; line-height: 1.55; color: #C3CFDF; word-break: keep-all; }
  .v2a-chg-first b { display: block; margin-top: 16px; font-size: 20px; font-weight: 900; letter-spacing: -0.6px; line-height: 1.38; color: #FFFFFF; word-break: keep-all; }
  .v2a-chg-first p { margin-top: 8px; font-size: 12.5px; font-weight: 600; line-height: 1.55; color: #C3CFDF; word-break: keep-all; }
  .v2a-chg-first .v2a-cta { margin-top: 16px; height: 50px; font-size: 16px; }
  .v2a-chg-reasons { display: flex; flex-wrap: wrap; gap: 4px; margin-top: 3px; }
  .v2a-chg-rs { display: inline-flex; align-items: center; height: 22px; padding: 0 8px; border-radius: 7px; font-size: 11px; font-weight: 900; letter-spacing: -0.15px; white-space: nowrap; font-variant-numeric: tabular-nums; }
  .v2a-chg-rs-down { border: 1px solid rgba(47, 158, 107, .34); background: rgba(47, 158, 107, .10); color: #1F7A52; }
  .v2a-chg-rs-up { border: 1px solid rgba(198, 93, 59, .34); background: rgba(198, 93, 59, .10); color: #A4452A; }
  .v2a-chg-rs-new { border: 1px solid rgba(216, 184, 120, .6); background: rgba(216, 184, 120, .18); color: #6E5527; }
  .v2a-chg-b { flex: 0 0 auto; display: inline-flex; align-items: center; height: 20px; padding: 0 7px; border-radius: 6px; font-size: 10.5px; font-weight: 800; letter-spacing: -0.1px; white-space: nowrap; }
  .v2a-chg-b-new { border: 1px solid rgba(216, 184, 120, .6); background: rgba(216, 184, 120, .18); color: #6E5527; }
  .v2a-chg-b-drop { border: 1px solid rgba(47, 158, 107, .32); background: rgba(47, 158, 107, .10); color: #1F7A52; }
  .v2a-chg-b-up { border: 1px solid rgba(198, 93, 59, .34); background: rgba(198, 93, 59, .10); color: #A4452A; }
  .v2a-chg-b-rt { border: 1px solid rgba(15, 27, 45, .14); background: rgba(15, 27, 45, .04); color: #33415A; }
  .v2a-chg-nation { margin-top: 14px; border-radius: 22px; padding: 14px 14px 12px; background: linear-gradient(180deg, #FFFDF8 0%, #FBF7EE 100%); border: 1px solid rgba(15, 27, 45, .09); box-shadow: 0 10px 22px -18px rgba(15, 27, 45, .35), inset 0 1px 0 rgba(255, 255, 255, .85); }
  .v2a-chg-nh { display: flex; align-items: baseline; gap: 8px; flex-wrap: wrap; }
  .v2a-chg-nh b { font-size: 14px; font-weight: 900; letter-spacing: -0.35px; color: #0F1B2D; }
  .v2a-chg-nh span { font-size: 10.5px; font-weight: 600; color: #7A8494; letter-spacing: -0.1px; }
  .v2a-chg-nstats { margin-top: 9px; display: grid; grid-template-columns: 1fr 1fr; gap: 6px; }
  .v2a-chg-ns { padding: 9px 10px; border-radius: 12px; border: 1px solid rgba(15, 27, 45, .08); background: rgba(255, 255, 255, .55); display: flex; flex-direction: column; gap: 2px; min-width: 0; }
  .v2a-chg-ns span { font-size: 10.5px; font-weight: 700; color: #6B7684; letter-spacing: -0.15px; }
  .v2a-chg-ns b { font-size: 14.5px; font-weight: 900; color: #0F1B2D; letter-spacing: -0.3px; font-variant-numeric: tabular-nums; white-space: nowrap; }
  .v2a-chg-nation .v2a-detmeta { margin-top: 12px; }
  /* 47행: '오늘의 변동' 웹 푸시 알림 토글 — 조용한 알약 버튼 1개 + 1줄 안내 */
  .v2a-push { display: flex; flex-direction: column; align-items: flex-end; gap: 4px; margin: 0 2px 10px; }
  .v2a-push-btn { display: inline-flex; align-items: center; justify-content: center; gap: 6px; min-width: 112px; height: 32px; padding: 0 12px; border-radius: 999px; border: 1px solid rgba(15, 27, 45, .18); background: #FFFDF8; color: #1B2940; font-family: inherit; font-size: 12px; font-weight: 800; letter-spacing: -0.2px; cursor: pointer; box-shadow: 0 6px 14px -12px rgba(15, 27, 45, .5); -webkit-tap-highlight-color: transparent; }
  .v2a-push-btn:active { transform: scale(0.97); }
  .v2a-push-btn:disabled { opacity: .62; cursor: default; }
  .v2a-push-btn::before { content: ""; width: 7px; height: 7px; border-radius: 50%; background: #B9C4D3; flex: 0 0 auto; }
  /* 처리 중: 회전 스피너 + '설정 중...' (점 대신 스피너) */
  .v2a-push-btn.is-busy::before { width: 10px; height: 10px; border-radius: 50%; background: transparent; border: 2px solid rgba(15, 27, 45, .22); border-top-color: #C65D3B; animation: v2aPushSpin .7s linear infinite; }
  /* 켜짐: 테라코타 채움 + 흰 글자 + 흰 점 + 토스트 — 한눈에 바뀐 게 보인다 */
  .v2a-push-btn.on { border-color: #A4452A; background: linear-gradient(180deg, #D0693F 0%, #B4502F 100%); color: #FFFFFF; box-shadow: 0 8px 16px -10px rgba(180, 80, 47, .85), inset 0 1px 0 rgba(255, 255, 255, .28); }
  .v2a-push-btn.on::before { background: #FFFFFF; box-shadow: 0 0 0 3px rgba(255, 255, 255, .22); }
  .v2a-push-hint, .v2a-push-note { margin: 0; font-size: 10.5px; font-weight: 600; letter-spacing: -0.1px; line-height: 1.4; color: #7A8494; text-align: right; word-break: keep-all; }
  .v2a-push-note { color: #9A3E24; font-weight: 700; }
  .v2a-push-note.to-ok { color: #2F7A52; }

  /* ── 46행: 부동산 뉴스 전용 화면 (dist/news.json · 매일 08:20 KST 자동 수집) ── */
  body.v2a-on[data-v2a-view="news"] #v2aSub { display: block; }
  body.v2a-on[data-v2a-view="news"] #v2aHome { display: none !important; }
  body[data-v2a-view="news"] #v2aViewNews { display: block; }
  .v2a-nws-head { padding: 2px 4px 2px; }
  .v2a-nws-kickrow { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
  .v2a-nws-upd { flex: 0 0 auto; display: inline-flex; align-items: center; height: 24px; padding: 0 9px; border-radius: 999px; border: 1px solid rgba(15, 27, 45, .12); background: rgba(255, 253, 248, .78); font-size: 10.5px; font-weight: 800; color: #5B6576; letter-spacing: -0.15px; white-space: nowrap; font-variant-numeric: tabular-nums; }
  .v2a-nws-lead { margin-top: 6px; font-size: 13px; font-weight: 700; color: #5B6576; letter-spacing: -0.2px; line-height: 1.5; word-break: keep-all; }
  .v2a-nws-chips { margin-top: 11px; display: flex; flex-wrap: wrap; gap: 6px; }
  .v2a-nws-chip { flex: 0 0 auto; height: 32px; padding: 0 10px; border-radius: 999px; border: 1px solid rgba(15, 27, 45, .12); background: #FFFDF8; color: #33415A; font-family: inherit; font-size: 11.5px; font-weight: 800; letter-spacing: -0.25px; cursor: pointer; white-space: nowrap; -webkit-tap-highlight-color: transparent; }
  .v2a-nws-chip:active { transform: scale(0.97); }
  .v2a-nws-chip.on { background: linear-gradient(180deg, #1B2E48 0%, #101D32 100%); border-color: #101D32; color: #F6E7C6; }
  .v2a-nws-meta { margin-top: 10px; font-size: 11.5px; font-weight: 700; color: #7A8494; letter-spacing: -0.1px; }
  .v2a-nws-meta b { color: #0F1B2D; font-weight: 900; }
  .v2a-nws-list { margin-top: 8px; display: flex; flex-direction: column; gap: 10px; min-height: 60px; }
  .v2a-ncard { padding: 13px 14px 12px; border-radius: 18px; border: 1px solid rgba(15, 27, 45, .09); background: linear-gradient(180deg, #FFFDF8 0%, #FBF7EE 100%); box-shadow: 0 10px 20px -16px rgba(15, 27, 45, .4), inset 0 1px 0 rgba(255, 255, 255, .85); }
  .v2a-nc-top { display: flex; align-items: center; gap: 6px; min-width: 0; }
  .v2a-nc-badge { flex: 0 0 auto; display: inline-flex; align-items: center; height: 21px; padding: 0 7px; border-radius: 6px; font-size: 10.5px; font-weight: 900; letter-spacing: -0.15px; white-space: nowrap; }
  .v2a-nc-b-rate { border: 1px solid rgba(27, 46, 72, .2); background: rgba(27, 46, 72, .08); color: #1B2E48; }
  .v2a-nc-b-policy { border: 1px solid rgba(198, 93, 59, .32); background: rgba(198, 93, 59, .10); color: #A4452A; }
  .v2a-nc-b-supply { border: 1px solid rgba(47, 158, 107, .32); background: rgba(47, 158, 107, .10); color: #1F7A52; }
  .v2a-nc-b-price { border: 1px solid rgba(216, 184, 120, .6); background: rgba(216, 184, 120, .2); color: #6E5527; }
  .v2a-nc-src { flex: 0 1 auto; min-width: 0; font-size: 11px; font-weight: 800; color: #5B6576; letter-spacing: -0.15px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .v2a-nc-time { flex: 0 0 auto; margin-left: auto; font-size: 10.5px; font-weight: 700; color: #8A94A4; letter-spacing: -0.1px; white-space: nowrap; font-variant-numeric: tabular-nums; }
  .v2a-nc-title { display: block; margin-top: 7px; font-size: 15px; font-weight: 900; letter-spacing: -0.45px; line-height: 1.4; color: #0F1B2D; text-decoration: none; word-break: keep-all; }
  a.v2a-nc-title:active { color: #9A3E24; }
  .v2a-nc-check { margin-top: 9px; padding: 9px 10px 9px; border-radius: 13px; border: 1px solid rgba(15, 27, 45, .08); background: rgba(255, 255, 255, .62); }
  .v2a-nc-k { display: inline-block; font-size: 10px; font-weight: 900; letter-spacing: 0.1px; color: #9C7B3C; }
  .v2a-nc-c { margin: 2px 0 0; font-size: 12.5px; font-weight: 700; letter-spacing: -0.2px; line-height: 1.5; color: #33415A; word-break: keep-all; }
  .v2a-nc-act { margin-top: 6px; border: none; background: transparent; padding: 0; font-family: inherit; font-size: 12px; font-weight: 900; letter-spacing: -0.2px; color: #A4452A; cursor: pointer; -webkit-tap-highlight-color: transparent; }
  .v2a-nc-act:active { opacity: .7; }
  .v2a-nws-empty { padding: 24px 16px 22px; border-radius: 20px; border: 1px dashed rgba(15, 27, 45, .18); background: linear-gradient(180deg, #FFFDF8 0%, #FBF7EE 100%); text-align: center; }
  .v2a-nws-empty b { display: block; font-size: 16px; font-weight: 900; color: #0F1B2D; letter-spacing: -0.4px; }
  .v2a-nws-empty p { margin-top: 6px; font-size: 12.5px; font-weight: 600; color: #6B7684; line-height: 1.55; word-break: keep-all; }
  .v2a-nws-retry { margin-top: 13px; height: 40px; padding: 0 16px; border-radius: 12px; border: 1px solid rgba(15, 27, 45, .16); background: #FFFDF8; color: #0F1B2D; font-family: inherit; font-size: 13px; font-weight: 800; cursor: pointer; }
  .v2a-nws-blog { margin-top: 16px; border-radius: 20px; padding: 13px 14px 12px; background: linear-gradient(160deg, #17283F 0%, #0F1B2D 55%, #0A1220 100%); border: 1px solid rgba(216, 184, 120, .26); box-shadow: 0 18px 32px -20px rgba(10, 18, 32, .7), inset 0 1px 0 rgba(255, 255, 255, .07); }
  .v2a-nws-blog[hidden] { display: none !important; }
  .v2a-nws-blog-h { display: flex; align-items: baseline; gap: 8px; flex-wrap: wrap; }
  .v2a-nws-blog-k { font-size: 13.5px; font-weight: 900; letter-spacing: -0.3px; color: #F0D9A8; }
  .v2a-nws-blog-s { font-size: 10.5px; font-weight: 600; color: #93A5BC; letter-spacing: -0.1px; }
  .v2a-nws-bcard { display: block; margin-top: 8px; padding: 10px 11px 9px; border-radius: 13px; border: 1px solid rgba(255, 255, 255, .09); background: rgba(255, 255, 255, .045); text-decoration: none; }
  .v2a-nws-bcard:active { background: rgba(255, 255, 255, .08); }
  .v2a-nws-bcard b { display: block; font-size: 13.5px; font-weight: 800; letter-spacing: -0.3px; line-height: 1.45; color: #F2F5F9; word-break: keep-all; }
  .v2a-nws-bcard span { display: block; margin-top: 4px; font-size: 10.5px; font-weight: 700; color: #93A5BC; }
  .v2a-nws-note { margin-top: 14px; padding: 0 4px; font-size: 10.5px; font-weight: 600; color: #7A8494; line-height: 1.5; word-break: keep-all; }
  .v2a-nws-cta { margin-top: 10px; padding-bottom: 6px; text-align: center; }
  .v2a-nws-ctabtn { height: 42px; padding: 0 18px; border-radius: 999px; border: 1px solid rgba(15, 27, 45, .9); background: linear-gradient(180deg, #1B2E48 0%, #101D32 100%); color: #F0D9A8; font-family: inherit; font-size: 13px; font-weight: 800; letter-spacing: -0.2px; cursor: pointer; box-shadow: 0 8px 16px -10px rgba(10, 18, 32, .55); -webkit-tap-highlight-color: transparent; }
  .v2a-nws-ctabtn:active { transform: scale(0.98); }

  /* ── 66행: 홈 1줄 신호등 바 → 전국 16개 시·도 신호등 지도 (19호기 housing_signal.v1 · 실시간 fetch + 빌드 스냅샷) ── */
  body.v2a-on[data-v2a-view="signal"] #v2aSub { display: block; }
  body.v2a-on[data-v2a-view="signal"] #v2aHome { display: none !important; }
  body[data-v2a-view="signal"] #v2aViewSignal { display: block; }
  /* 홈 1줄 바 — 높이 36px, 담백한 크림 알약(오늘의 변동 칩과 같은 톤). 누르면 전용 지도 화면 */
  .v2a-sigbar { flex: 0 0 auto; display: flex; align-items: center; gap: 5px; width: 100%; height: 36px; margin-top: 4px; padding: 0 10px 0 9px;
    border-radius: 999px; border: 1px solid rgba(15, 27, 45, .12); background: linear-gradient(180deg, #FFFDF8 0%, #FBF5E9 100%);
    font-family: inherit; color: #0F1B2D; text-align: left; cursor: pointer; -webkit-tap-highlight-color: transparent;
    box-shadow: 0 6px 14px -12px rgba(15, 27, 45, .35), inset 0 1px 0 rgba(255, 255, 255, .85); }
  .v2a-sigbar:active { transform: scale(0.985); }
  .v2a-sigbar-lamp { flex: 0 0 auto; width: 9px; height: 17px; display: flex; flex-direction: column; align-items: center; justify-content: space-between; }
  .v2a-sigbar-lamp i { display: block; width: 4px; height: 4px; border-radius: 50%; }
  .v2a-sigbar-lamp i:nth-child(1) { background: #E0435A; }
  .v2a-sigbar-lamp i:nth-child(2) { background: #E3A11B; }
  .v2a-sigbar-lamp i:nth-child(3) { background: #2F9E6B; }
  .v2a-sigbar-k { flex: 0 0 auto; font-size: 11px; font-weight: 900; letter-spacing: -0.25px; color: #0F1B2D; white-space: nowrap; }
  .v2a-sigbar-v { flex: 1 1 auto; min-width: 0; display: block; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 11px; font-weight: 800; letter-spacing: -0.25px; color: #5B6576; }
  .v2a-sigbar-v.is-loading { font-weight: 700; color: #7A8494; }
  .v2a-sigbar-v.is-err { font-weight: 800; color: #A4452A; }
  .v2a-sigbar-i { display: inline-flex; align-items: center; gap: 3px; font-weight: 900; vertical-align: baseline; }
  .v2a-sigbar-i::before { content: ""; width: 6px; height: 6px; border-radius: 50%; flex: 0 0 auto; }
  .v2a-sigbar-i.is-g { color: #047857; }
  .v2a-sigbar-i.is-g::before { background: #10B981; }
  .v2a-sigbar-i.is-y { color: #92560B; }
  .v2a-sigbar-i.is-y::before { background: #F59E0B; }
  .v2a-sigbar-i.is-r { color: #A1103A; }
  .v2a-sigbar-i.is-r::before { background: #F43F5E; }
  .v2a-sigbar-i b { font-weight: 900; font-variant-numeric: tabular-nums; }
  .v2a-sigbar-rn { margin-left: -2px; font-weight: 800; }
  .v2a-sigbar-sep { margin: 0 4px; color: #B9B2A3; font-weight: 900; }
  .v2a-sigbar-go { flex: 0 0 auto; display: inline-flex; align-items: center; gap: 2px; margin-left: auto; padding-left: 2px; font-size: 11px; font-weight: 800; letter-spacing: -0.2px; color: #9C7B3C; white-space: nowrap; }
  .v2a-sigbar-go i { font-style: normal; font-size: 13px; font-weight: 900; line-height: 1; color: #9C7B3C; }

  .v2a-sig { display: block; padding-bottom: 6px; }
  .v2a-sig-head { padding: 2px 2px 0; }
  .v2a-sig-for { display: flex; flex-direction: column; gap: 1px; margin-bottom: 8px; padding: 8px 11px 8px 12px; border-radius: 12px; border: 1px solid rgba(15, 27, 45, .14); border-left: 3px solid #0F1B2D; background: rgba(255, 253, 248, .94); }
  .v2a-sig-for-k { font-size: 13px; font-weight: 900; letter-spacing: -0.3px; color: #0F1B2D; word-break: keep-all; }
  .v2a-sig-for-h { font-size: 11px; font-weight: 700; letter-spacing: -0.15px; color: #6B7684; word-break: keep-all; line-height: 1.4; }
  .v2a-sig-basisrow { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
  .v2a-sig-basis { flex: 0 1 auto; min-width: 0; display: inline-flex; align-items: center; gap: 5px; height: 26px; padding: 0 10px; border-radius: 999px; border: 1px solid rgba(15, 27, 45, .12); background: rgba(255, 253, 248, .86); font-size: 11px; font-weight: 700; color: #6B7684; letter-spacing: -0.2px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .v2a-sig-basis b { font-weight: 900; color: #0F1B2D; }
  .v2a-sig-pub { flex: 0 0 auto; font-size: 10.5px; font-weight: 700; color: #8A94A4; white-space: nowrap; font-variant-numeric: tabular-nums; }
  .v2a-sig-chips { margin-top: 9px; display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 6px; }
  .v2a-sig-chip { display: flex; align-items: center; justify-content: center; gap: 5px; height: 34px; border-radius: 12px; font-size: 12.5px; font-weight: 800; letter-spacing: -0.2px; white-space: nowrap; }
  .v2a-sig-chip i { flex: 0 0 auto; width: 8px; height: 8px; border-radius: 50%; }
  .v2a-sig-chip b { font-size: 14.5px; font-weight: 900; font-variant-numeric: tabular-nums; }
  .v2a-sig-chip.is-g { background: #E7F7EF; border: 1px solid #B5E3CC; color: #046C4E; }
  .v2a-sig-chip.is-g i { background: #10B981; }
  .v2a-sig-chip.is-y { background: #FEF4E6; border: 1px solid #F6D8AA; color: #92560B; }
  .v2a-sig-chip.is-y i { background: #F59E0B; }
  .v2a-sig-chip.is-r { background: #FDECEF; border: 1px solid #F8C2CE; color: #A1103A; }
  .v2a-sig-chip.is-r i { background: #F43F5E; }
  .v2a-sig-lead { margin: 10px 0 0; padding: 0 2px; font-size: 12.5px; font-weight: 700; letter-spacing: -0.2px; line-height: 1.5; color: #5B6576; word-break: keep-all; }
  .v2a-sig-lead b { font-weight: 900; color: #0F1B2D; }

  /* 수도권 확대 박스 — 서울·인천·경기 3칸(누르면 선택) */
  .v2a-sig-metro { margin-top: 12px; padding: 10px 10px 10px; border-radius: 18px; border: 1px solid #D6E3F1; background: linear-gradient(180deg, #FFFFFF 0%, #F7FAFE 100%); box-shadow: 0 10px 20px -16px rgba(15, 27, 45, .35), inset 0 1px 0 rgba(255, 255, 255, .9); }
  .v2a-sig-metro-h { display: flex; align-items: baseline; justify-content: space-between; gap: 8px; padding: 0 2px 7px; }
  .v2a-sig-metro-h b { font-size: 12.5px; font-weight: 900; letter-spacing: -0.3px; color: #0F1B2D; }
  .v2a-sig-metro-h span { font-size: 10.5px; font-weight: 700; color: #8A94A4; letter-spacing: -0.1px; }
  .v2a-sig-metro-g { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 6px; }
  .v2a-sig-mc { display: flex; flex-direction: column; gap: 3px; min-width: 0; padding: 8px 8px 8px; border-radius: 12px; border: 1px solid rgba(15, 27, 45, .1); background: #FFFFFF; font-family: inherit; text-align: left; cursor: pointer; -webkit-tap-highlight-color: transparent; }
  .v2a-sig-mc:active { transform: scale(0.98); }
  .v2a-sig-mc.is-sel { border-color: #0F1B2D; box-shadow: 0 0 0 1.5px #0F1B2D inset, 0 8px 16px -12px rgba(15, 27, 45, .55); }
  .v2a-sig-mc-top { display: flex; align-items: center; gap: 4px; min-width: 0; }
  .v2a-sig-dot { flex: 0 0 auto; display: inline-block; width: 8px; height: 8px; border-radius: 50%; }
  .v2a-sig-dot.is-g { background: #10B981; }
  .v2a-sig-dot.is-y { background: #F59E0B; }
  .v2a-sig-dot.is-r { background: #F43F5E; }
  .v2a-sig-mc-name { flex: 0 1 auto; min-width: 0; font-size: 12.5px; font-weight: 900; letter-spacing: -0.35px; color: #0F1B2D; white-space: nowrap; }
  .v2a-sig-mc-grade { flex: 0 0 auto; margin-left: auto; font-size: 10px; font-weight: 900; letter-spacing: -0.2px; white-space: nowrap; }
  .v2a-sig-mc-grade.is-g { color: #046C4E; }
  .v2a-sig-mc-grade.is-y { color: #92560B; }
  .v2a-sig-mc-grade.is-r { color: #A1103A; }
  .v2a-sig-mc-n { font-size: 10px; font-weight: 700; color: #7A8494; letter-spacing: -0.15px; white-space: nowrap; }
  .v2a-sig-mc-n b { font-weight: 800; font-variant-numeric: tabular-nums; }

  /* 지도 카드 — 웜 크림(#FBF7F0) · 딥 네이비 글자 · 유리/관망/주의 신호색 */
  .v2a-sig-mapcard { margin-top: 10px; padding: 9px 4px 2px; border-radius: 22px; border: 1px solid #E6DFCF; background: #FBF7F0; box-shadow: 0 14px 28px -22px rgba(15, 27, 45, .45), inset 0 1px 0 rgba(255, 255, 255, .8); }
  .v2a-sig-maplegend { display: flex; align-items: center; gap: 11px; padding: 0 10px; font-size: 10.5px; font-weight: 800; color: #5B6576; letter-spacing: -0.15px; }
  .v2a-sig-maplegend span { display: inline-flex; align-items: center; gap: 4px; white-space: nowrap; }
  .v2a-sig-maplegend .v2a-sig-maptip { margin-left: auto; font-weight: 700; color: #8A94A4; }
  .v2a-sig-map { margin-top: 1px; }
  .v2a-sig-map svg { display: block; width: 100%; height: auto; }
  .v2a-sig-pin { cursor: pointer; outline: none; }
  .v2a-sig-pin .v2a-sig-hit { fill: transparent; }
  .v2a-sig-pin .v2a-sig-ring { opacity: 0; }
  .v2a-sig-pin.is-sel .v2a-sig-ring { opacity: 1; }
  .v2a-sig-pin:focus-visible .v2a-sig-ring { opacity: 1; }
  .v2a-sig-pinlbl { font-family: -apple-system, BlinkMacSystemFont, "Pretendard", "Apple SD Gothic Neo", "Malgun Gothic", sans-serif; }

  /* 선택한 시·도 상세 카드 */
  .v2a-sig-detail { margin-top: 12px; padding: 13px 14px 11px; border-radius: 20px; border: 1px solid rgba(15, 27, 45, .1); background: linear-gradient(180deg, #FFFDF8 0%, #FBF7EE 100%); box-shadow: 0 12px 24px -18px rgba(15, 27, 45, .4), inset 0 1px 0 rgba(255, 255, 255, .85); }
  .v2a-sig-dtop { display: flex; align-items: center; gap: 7px; }
  .v2a-sig-dname { display: inline-flex; align-items: center; gap: 6px; font-size: 19px; font-weight: 900; letter-spacing: -0.6px; color: #0F1B2D; white-space: nowrap; }
  .v2a-sig-dname .v2a-sig-dot { width: 10px; height: 10px; }
  .v2a-sig-pill { flex: 0 0 auto; display: inline-flex; align-items: center; justify-content: center; height: 24px; padding: 0 9px; border-radius: 999px; font-size: 11px; font-weight: 900; letter-spacing: -0.2px; white-space: nowrap; }
  .v2a-sig-dtop .v2a-sig-pill { margin-left: auto; height: 26px; padding: 0 11px; font-size: 12px; }
  .v2a-sig-pill.is-g { background: #E7F7EF; border: 1px solid #B5E3CC; color: #046C4E; }
  .v2a-sig-pill.is-y { background: #FEF4E6; border: 1px solid #F6D8AA; color: #92560B; }
  .v2a-sig-pill.is-r { background: #FDECEF; border: 1px solid #F8C2CE; color: #A1103A; }
  .v2a-sig-dscore { margin-top: 8px; display: flex; align-items: baseline; gap: 6px; font-size: 11.5px; font-weight: 700; color: #6B7684; letter-spacing: -0.15px; white-space: nowrap; }
  .v2a-sig-dscore b { font-size: 15px; font-weight: 900; color: #0F1B2D; font-variant-numeric: tabular-nums; }
  .v2a-sig-dscore span { margin-left: auto; font-size: 10px; font-weight: 600; color: #8A94A4; letter-spacing: -0.05px; }
  .v2a-sig-drows { list-style: none; margin: 9px 0 0; padding: 0; border-top: 1px solid rgba(15, 27, 45, .08); }
  .v2a-sig-drow { padding: 9px 0 8px; border-bottom: 1px solid rgba(15, 27, 45, .07); }
  .v2a-sig-drow:last-child { border-bottom: none; padding-bottom: 1px; }
  .v2a-sig-dr1 { display: flex; align-items: center; flex-wrap: wrap; gap: 4px 6px; min-width: 0; }
  .v2a-sig-dk { font-size: 12px; font-weight: 800; color: #33415A; letter-spacing: -0.2px; white-space: nowrap; }
  .v2a-sig-dv { margin-left: auto; display: inline-flex; align-items: baseline; gap: 5px; white-space: nowrap; font-variant-numeric: tabular-nums; }
  .v2a-sig-dv b { font-size: 14px; font-weight: 900; color: #0F1B2D; letter-spacing: -0.2px; }
  .v2a-sig-dv em { font-style: normal; font-size: 11.5px; font-weight: 800; letter-spacing: -0.2px; }
  .v2a-sig-dg { flex: 0 0 auto; display: inline-flex; align-items: center; height: 20px; padding: 0 6px; border-radius: 6px; font-size: 10px; font-weight: 900; letter-spacing: -0.15px; white-space: nowrap; }
  .v2a-sig-dg.is-g { background: #E7F7EF; color: #046C4E; }
  .v2a-sig-dg.is-y { background: #FEF4E6; color: #92560B; }
  .v2a-sig-dg.is-r { background: #FDECEF; color: #A1103A; }
  .v2a-sig-dr2 { margin-top: 3px; padding-left: 14px; font-size: 10.5px; font-weight: 600; color: #7A8494; letter-spacing: -0.1px; line-height: 1.4; word-break: keep-all; }
  .v2a-sig-dwhy { margin-top: 3px; padding-left: 14px; font-size: 11px; font-weight: 800; color: #33415A; letter-spacing: -0.15px; line-height: 1.4; word-break: keep-all; }
  .v2a-sig-dwhy::before { content: "↳ "; font-weight: 700; color: #8A94A4; }
  .v2a-sig-mc-n b.is-g, .v2a-sig-rv b.is-g, .v2a-sig-dv em.is-g { color: #046C4E; }
  .v2a-sig-mc-n b.is-y, .v2a-sig-rv b.is-y, .v2a-sig-dv em.is-y { color: #92560B; }
  .v2a-sig-mc-n b.is-r, .v2a-sig-rv b.is-r, .v2a-sig-dv em.is-r { color: #A1103A; }

  /* 16개 시·도 전체 요약 리스트 */
  .v2a-sig-listsec { margin-top: 16px; }
  .v2a-sig-sec-h { display: flex; align-items: baseline; justify-content: space-between; gap: 2px 8px; flex-wrap: wrap; padding: 0 2px; }
  .v2a-sig-sec-h b { font-size: 14px; font-weight: 900; letter-spacing: -0.35px; color: #0F1B2D; }
  .v2a-sig-sec-h span { font-size: 10.5px; font-weight: 700; color: #8A94A4; letter-spacing: -0.1px; }
  .v2a-sig-table { margin-top: 8px; border-radius: 18px; border: 1px solid rgba(15, 27, 45, .09); background: linear-gradient(180deg, #FFFDF8 0%, #FBF7EE 100%); overflow: hidden; box-shadow: 0 10px 20px -16px rgba(15, 27, 45, .35), inset 0 1px 0 rgba(255, 255, 255, .85); }
  .v2a-sig-thead, .v2a-sig-row { display: grid; grid-template-columns: minmax(0, 1.2fr) minmax(0, .92fr) minmax(0, 1.15fr) minmax(0, 1.02fr) 44px; column-gap: 4px; align-items: center; padding: 0 12px; }
  .v2a-sig-thead { height: 30px; background: rgba(15, 27, 45, .04); border-bottom: 1px solid rgba(15, 27, 45, .07); font-size: 10px; font-weight: 800; color: #7A8494; letter-spacing: -0.1px; }
  .v2a-sig-thead span:last-child { text-align: center; }
  .v2a-sig-row { width: 100%; min-height: 46px; padding-top: 7px; padding-bottom: 7px; border: none; border-bottom: 1px solid rgba(15, 27, 45, .06); background: transparent; font-family: inherit; text-align: left; cursor: pointer; -webkit-tap-highlight-color: transparent; }
  .v2a-sig-row:last-child { border-bottom: none; }
  .v2a-sig-row:active { background: rgba(15, 27, 45, .035); }
  .v2a-sig-row.is-sel { background: rgba(216, 184, 120, .16); box-shadow: inset 3px 0 0 #9C7B3C; }
  .v2a-sig-rn, .v2a-sig-rv { display: flex; flex-direction: column; gap: 1px; min-width: 0; }
  .v2a-sig-rn-top { display: flex; align-items: center; gap: 4px; min-width: 0; }
  .v2a-sig-rn b { font-size: 12.5px; font-weight: 900; letter-spacing: -0.4px; color: #0F1B2D; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .v2a-sig-rv b { font-size: 12.5px; font-weight: 800; letter-spacing: -0.25px; font-variant-numeric: tabular-nums; white-space: nowrap; }
  .v2a-sig-rn em, .v2a-sig-rv em { font-style: normal; font-size: 9.5px; font-weight: 700; color: #8A94A4; letter-spacing: -0.15px; white-space: nowrap; font-variant-numeric: tabular-nums; overflow: hidden; text-overflow: ellipsis; }
  .v2a-sig-rf { display: flex; justify-content: center; }

  /* 3신호 판정 규칙 · 출처 · 면책 */
  .v2a-sig-foot { margin-top: 14px; padding: 12px 12px 11px; border-radius: 16px; border: 1px solid rgba(15, 27, 45, .07); background: rgba(15, 27, 45, .035); }
  .v2a-sig-foot-h { font-size: 11px; font-weight: 900; letter-spacing: -0.2px; color: #33415A; }
  .v2a-sig-rules { list-style: none; margin: 5px 0 0; padding: 0; display: flex; flex-direction: column; gap: 3px; font-size: 10.5px; font-weight: 600; line-height: 1.5; color: #5B6576; letter-spacing: -0.1px; word-break: keep-all; }
  .v2a-sig-rules b { font-weight: 800; color: #33415A; }
  .v2a-sig-note { margin: 9px 0 0; padding-top: 8px; border-top: 1px solid rgba(15, 27, 45, .07); font-size: 10.5px; font-weight: 600; line-height: 1.5; color: #5B6576; word-break: keep-all; }
  .v2a-sig-src { margin: 4px 0 0; font-size: 10px; font-weight: 600; line-height: 1.5; color: #8A94A4; word-break: keep-all; }
  .v2a-sig-disc { margin: 5px 0 0; font-size: 10.5px; font-weight: 700; line-height: 1.5; color: #7A8494; word-break: keep-all; }

  /* 신호등 불러오기 · 오류 상태(숫자를 지어내지 않는다) */
  .v2a-sig-state { margin-top: 18px; padding: 26px 16px 24px; border-radius: 20px; border: 1px dashed rgba(15, 27, 45, .18); background: linear-gradient(180deg, #FFFDF8 0%, #FBF7EE 100%); text-align: center; }
  .v2a-sig-state b { display: block; font-size: 16px; font-weight: 900; letter-spacing: -0.4px; color: #0F1B2D; }
  .v2a-sig-state p { margin: 6px 0 0; font-size: 12.5px; font-weight: 600; color: #6B7684; line-height: 1.55; word-break: keep-all; }
  .v2a-sig-retry { margin-top: 13px; height: 40px; padding: 0 16px; border-radius: 12px; border: 1px solid rgba(15, 27, 45, .16); background: #FFFDF8; color: #0F1B2D; font-family: inherit; font-size: 13px; font-weight: 800; cursor: pointer; }
  @media (max-width: 380px) {
    .v2a-sigbar { gap: 4px; padding: 0 9px 0 8px; }
    .v2a-sigbar-go-t { display: none; }
  }
  @media (max-width: 360px) {
    .v2a-sig-rn em, .v2a-sig-rv em { font-size: 9px; letter-spacing: -0.2px; }
  }

  /* ══ 선택형 로그인(1단계): 카카오·구글 최소 수집 백업 — /api/auth/providers configured일 때만 JS가 hidden을 해제 ══ */
  /* 첫 화면 상단 헤더 우측 계정 아이콘: 헤더 44px 높이를 늘리지 않는 34px 알약(돋보기 옆·2027 배지 왼쪽 — 2027 배지·로고 마크와 높이 34px 동일).
     기본 hidden(미설정이면 그대로 숨김) · 비로그인=사람 아이콘+계정 · 로그인=제공자 색 점 배지 */
  .v2a-auth-top { flex: 0 0 auto; display: inline-flex; align-items: center; gap: 4px; height: 34px; padding: 0 9px 0 8px; margin-right: 3px;
    border-radius: 999px; border: 1px solid rgba(15, 27, 45, .14); background: linear-gradient(180deg, #FFFDF8 0%, #F6EFE1 100%); color: #0F1B2D;
    font-family: inherit; font-size: 11px; font-weight: 800; letter-spacing: -0.2px; line-height: 1; white-space: nowrap; cursor: pointer; -webkit-tap-highlight-color: transparent;
    box-shadow: 0 6px 14px -10px rgba(15, 27, 45, .4), inset 0 1px 0 rgba(255, 255, 255, .85); }
  .v2a-auth-top[hidden] { display: none !important; }
  .v2a-auth-top:active { transform: scale(0.95); }
  .v2a-auth-top svg { width: 17px; height: 17px; display: block; flex: 0 0 auto; }
  .v2a-auth-ico { position: relative; width: 17px; height: 17px; display: block; flex: 0 0 auto; color: #33415A; }
  .v2a-auth-dot { position: absolute; top: -4px; right: -2px; width: 8px; height: 8px; border-radius: 50%; display: block; background: #9C7B3C;
    box-shadow: 0 0 0 1.5px #FFFDF8, 0 0 0 2.5px rgba(15, 27, 45, .16); }
  .v2a-auth-dot[hidden] { display: none; }
  .v2a-auth-top.is-on { border-color: rgba(156, 123, 60, .55); background: linear-gradient(180deg, #FFFDF6 0%, #F7EEDB 100%); color: #5A431B; gap: 6px; }
  .v2a-auth-top.is-on .v2a-auth-ico { color: #9C7B3C; }
  .v2a-auth-top.is-kakao .v2a-auth-dot { background: #FEE500; }
  .v2a-auth-top.is-google .v2a-auth-dot { background: #4285F4; }
  .v2a-authm-nick { margin-top: 14px; padding: 12px 12px 10px; border-radius: 16px; border: 1px solid rgba(15, 27, 45, .1); background: rgba(255, 253, 248, .85); }
  .v2a-authm-nick-lb { display: block; font-size: 11.5px; font-weight: 800; letter-spacing: -0.1px; color: #5A431B; }
  .v2a-authm-nick-lb span { font-weight: 700; color: #8A7A5E; }
  .v2a-authm-nick-row { display: flex; gap: 8px; margin-top: 7px; }
  .v2a-authm-nick-in { flex: 1 1 auto; min-width: 0; height: 46px; padding: 0 13px; border-radius: 12px; border: 1px solid rgba(15, 27, 45, .16); background: #FFFFFF; color: #0F1B2D; font-family: inherit; font-size: 15px; font-weight: 800; letter-spacing: -0.2px; outline: none; -webkit-appearance: none; }
  .v2a-authm-nick-in::placeholder { color: #9AA3B0; font-weight: 600; }
  .v2a-authm-nick-in:focus { border-color: rgba(156, 123, 60, .75); box-shadow: 0 0 0 3px rgba(216, 184, 120, .22); }
  .v2a-auth-nick-save { flex: 0 0 auto; min-width: 74px; padding: 0 14px; height: 46px; border-color: rgba(15, 27, 45, .9); background: linear-gradient(180deg, #1B2E48 0%, #101D32 100%); color: #F0D9A8; }
  .v2a-authm-nick-fb { min-height: 16px; margin-top: 6px; font-size: 11.5px; font-weight: 800; color: #3E6B4A; line-height: 1.4; }
  .v2a-authm-nick-fb.is-err { color: #A4452A; }
  .v2a-authm-nick-fb:empty { display: none; }
  .v2a-authbox { margin-top: 14px; padding: 14px 14px 13px; border-radius: 20px; border: 1px solid rgba(15, 27, 45, .1); background: linear-gradient(180deg, #FFFDF8 0%, #FBF5E9 100%); box-shadow: 0 10px 22px -18px rgba(15, 27, 45, .35), inset 0 1px 0 rgba(255, 255, 255, .85); }
  .v2a-authbox[hidden] { display: none; }
  .v2a-authbox-hd { display: flex; flex-direction: column; gap: 3px; }
  .v2a-authbox-hd b { font-size: 14px; font-weight: 900; letter-spacing: -0.35px; color: #0F1B2D; }
  .v2a-authbox-hd span { font-size: 11.5px; font-weight: 600; color: #6B7684; line-height: 1.45; word-break: keep-all; }
  .v2a-authbox-btn { margin-top: 10px; width: 100%; height: 42px; border-radius: 12px; border: 1px solid rgba(156, 123, 60, .5); background: rgba(216, 184, 120, .14); color: #5A431B; font-family: inherit; font-size: 13px; font-weight: 800; letter-spacing: -0.2px; cursor: pointer; -webkit-tap-highlight-color: transparent; }
  .v2a-authbox-btn:active { transform: scale(0.985); }
  .v2a-authbar { margin-bottom: 10px; }
  .v2a-authbar[hidden] { display: none; }
  .v2a-authbar-btn { display: flex; align-items: center; justify-content: space-between; gap: 8px; width: 100%; height: 34px; padding: 0 12px; border-radius: 999px; border: 1px dashed rgba(156, 123, 60, .5); background: rgba(255, 253, 248, .7); color: #6E5527; font-family: inherit; font-size: 11.5px; font-weight: 800; letter-spacing: -0.2px; cursor: pointer; text-align: left; -webkit-tap-highlight-color: transparent; }
  .v2a-authbar-btn:active { transform: scale(0.985); }
  .v2a-authbar-k { flex: 1 1 auto; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .v2a-authbar-btn i { font-style: normal; color: #C65D3B; font-weight: 900; flex: 0 0 auto; }
  body.v2a-auth-open { overflow: hidden; }
  .v2a-authm { position: fixed; inset: 0; z-index: 200; display: flex; align-items: flex-end; justify-content: center; }
  .v2a-authm, .v2a-authm *, .v2a-authm *::before, .v2a-authm *::after { box-sizing: border-box; }
  .v2a-authm[hidden] { display: none !important; }
  .v2a-authm-bd { position: absolute; inset: 0; background: rgba(10, 18, 32, .56); -webkit-backdrop-filter: blur(2px); backdrop-filter: blur(2px); }
  .v2a-authm-sh { position: relative; width: 100%; max-width: 480px; padding: 10px 20px calc(20px + env(safe-area-inset-bottom, 0px)); border-radius: 26px 26px 0 0; background: linear-gradient(180deg, #FFFDF8 0%, #F6F0E2 100%); color: #0F1B2D; box-shadow: 0 -18px 40px -20px rgba(10, 18, 32, .6), inset 0 1px 0 rgba(255, 255, 255, .9); }
  .v2a-authm-hd { position: relative; display: flex; justify-content: center; align-items: center; height: 26px; }
  .v2a-authm-grip { width: 40px; height: 4px; border-radius: 999px; background: rgba(15, 27, 45, .18); }
  .v2a-authm-x { position: absolute; right: -6px; top: -2px; width: 36px; height: 36px; border: none; border-radius: 50%; background: transparent; color: #5B6576; font-family: inherit; font-size: 22px; font-weight: 700; line-height: 1; cursor: pointer; padding: 0; }
  .v2a-authm-kick { margin-top: 8px; font-size: 11px; font-weight: 800; letter-spacing: 0.1px; color: #9C7B3C; }
  .v2a-authm-t { margin-top: 4px; font-size: 20px; font-weight: 900; letter-spacing: -0.6px; color: #0F1B2D; }
  .v2a-authm-t span { font-size: 15px; font-weight: 800; color: #9C7B3C; }
  .v2a-authm-d { margin-top: 5px; font-size: 12.5px; font-weight: 700; color: #5B6576; letter-spacing: -0.2px; line-height: 1.5; word-break: keep-all; }
  .v2a-auth-k { margin-top: 16px; width: 100%; height: 52px; border-radius: 14px; border: 1px solid rgba(15, 27, 45, .06); background: #FEE500; color: #191600; font-family: inherit; font-size: 16px; font-weight: 900; letter-spacing: -0.3px; cursor: pointer; -webkit-tap-highlight-color: transparent; box-shadow: 0 8px 16px -10px rgba(120, 100, 0, .5); }
  .v2a-auth-g { margin-top: 8px; width: 100%; height: 52px; border-radius: 14px; border: 1px solid rgba(15, 27, 45, .16); background: #FFFFFF; color: #1F2937; font-family: inherit; font-size: 16px; font-weight: 800; letter-spacing: -0.3px; cursor: pointer; -webkit-tap-highlight-color: transparent; box-shadow: 0 8px 16px -12px rgba(15, 27, 45, .35); }
  .v2a-auth-k:active, .v2a-auth-g:active, .v2a-auth-act:active { transform: scale(0.985); }
  .v2a-auth-k[hidden], .v2a-auth-g[hidden] { display: none; }
  .v2a-authm-note { margin-top: 12px; font-size: 11px; font-weight: 600; color: #7A8494; line-height: 1.5; text-align: center; word-break: keep-all; }
  .v2a-authm-pv { display: block; margin-top: 10px; text-align: center; font-size: 11.5px; font-weight: 800; color: #6E5527; text-decoration: underline; text-underline-offset: 2px; }
  .v2a-authm-row { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; margin-top: 10px; }
  .v2a-auth-act { height: 46px; border-radius: 12px; border: 1px solid rgba(15, 27, 45, .14); background: #FFFDF8; color: #1B2940; font-family: inherit; font-size: 13.5px; font-weight: 800; letter-spacing: -0.2px; cursor: pointer; padding: 0 6px; -webkit-tap-highlight-color: transparent; }
  .v2a-auth-strong { border-color: rgba(15, 27, 45, .9); background: linear-gradient(180deg, #1B2E48 0%, #101D32 100%); color: #F0D9A8; }
  .v2a-auth-danger { border-color: rgba(198, 93, 59, .4); color: #A4452A; background: rgba(198, 93, 59, .07); }
  .v2a-authm-conf { margin-top: 10px; padding: 11px 12px; border-radius: 14px; border: 1px solid rgba(198, 93, 59, .3); background: rgba(198, 93, 59, .06); }
  .v2a-authm-conf[hidden] { display: none; }
  .v2a-authm-conf p { font-size: 12px; font-weight: 700; color: #7A2E18; line-height: 1.5; word-break: keep-all; }
  .v2a-authm-msg { min-height: 16px; margin-top: 10px; text-align: center; font-size: 12px; font-weight: 800; color: #5B6576; line-height: 1.4; word-break: keep-all; }
  .v2a-authm-msg:empty { display: none; }

  @media (max-width: 360px) {
    .v2a-by-num b { font-size: 56px; }
    .v2a-sv-num b { font-size: 54px; }
    .v2a-subtitle { font-size: 15px; }
    .v2a-subbar { padding-left: 10px; padding-right: 10px; }
    .v2a-back { padding: 0 9px 0 6px; font-size: 12.5px; }
    .v2a-subsearch { width: 32px; height: 32px; }
    .v2a-subact { padding: 0 8px; font-size: 11.5px; }
    .v2a-subacts { gap: 4px; }
    .v2a-fb-log-list li { gap: 6px; }
  }
  /* ══ [내집 순위] 전용 화면(rank) — 기존 '내 조건'과 완전히 분리된 다크+샴페인 골드 뷰 ══ */
  body.v2a-on[data-v2a-view="rank"] #v2aSub { display: block; }
  body.v2a-on[data-v2a-view="rank"] #v2aHome { display: none !important; }
  body[data-v2a-view="rank"] #v2aViewRank { display: block; }
  body[data-v2a-view="rank"] #v2aSub { background: #0B0F17; color: #F4EFE4; }
  body[data-v2a-view="rank"] #v2aSubBar { display: none; }
  #v2aViewRank.v2a-view { padding: 0; }
  .rnk, .rnk * { box-sizing: border-box; }
  .rnk { max-width: 480px; margin: 0 auto; padding: 0 16px calc(30px + env(safe-area-inset-bottom, 0px)); color: #F4EFE4; }
  .rnk-top { position: sticky; top: 0; z-index: 30; display: flex; align-items: center; gap: 8px; height: calc(54px + env(safe-area-inset-top, 0px)); margin: 0 -16px; padding: env(safe-area-inset-top, 0px) 16px 0;
    background: rgba(11, 15, 23, .94); -webkit-backdrop-filter: blur(12px); backdrop-filter: blur(12px); border-bottom: 1px solid rgba(230, 198, 135, .16); }
  .rnk-back { flex: 0 0 auto; display: inline-flex; align-items: center; gap: 2px; height: 36px; padding: 0 11px 0 7px; border-radius: 999px; border: 1px solid rgba(230, 198, 135, .42); background: rgba(244, 239, 228, .05); color: #F0D9A8; font-family: inherit; font-size: 13px; font-weight: 800; letter-spacing: -0.2px; cursor: pointer; -webkit-tap-highlight-color: transparent; }
  .rnk-back svg { width: 15px; height: 15px; display: block; }
  .rnk-back:active { transform: scale(0.96); }
  .rnk-badge { flex: 0 0 auto; display: inline-flex; align-items: center; justify-content: center; height: 28px; padding: 0 10px 1px; border-radius: 7px; background: linear-gradient(180deg, #FAEBC5 0%, #E7C68A 44%, #CFA765 100%); color: #14100A; font-size: 13.5px; font-weight: 900; letter-spacing: 0.03em; line-height: 1; box-shadow: 0 2px 10px rgba(230, 198, 135, .22), inset 0 1px 0 rgba(255, 255, 255, .55); }
  .rnk-ttl { flex: 1 1 auto; min-width: 0; font-size: 14px; font-weight: 800; letter-spacing: -0.2px; color: rgba(244, 239, 228, .92); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .rnk-asof { flex: 0 0 auto; font-size: 11px; font-weight: 700; letter-spacing: 0.2px; color: rgba(230, 198, 135, .78); white-space: nowrap; }
  .rnk-find { position: relative; margin-top: 12px; }
  .rnk-sbox { position: relative; display: flex; align-items: center; height: 48px; border-radius: 14px; border: 1px solid rgba(230, 198, 135, .36); background: linear-gradient(180deg, rgba(244, 239, 228, .065), rgba(244, 239, 228, .028)); box-shadow: inset 0 1px 0 rgba(255, 255, 255, .06); }
  .rnk-sbox:focus-within { border-color: rgba(230, 198, 135, .72); box-shadow: 0 0 0 3px rgba(230, 198, 135, .12); }
  .rnk-sico { flex: 0 0 auto; width: 40px; display: grid; place-items: center; color: #E6C687; }
  .rnk-sico svg { width: 18px; height: 18px; display: block; }
  .rnk-sinput { flex: 1 1 auto; min-width: 0; height: 100%; padding: 0 6px 0 0; border: none; background: transparent; color: #F7F3EA; font-family: inherit; font-size: 14px; font-weight: 700; letter-spacing: -0.2px; outline: none; -webkit-appearance: none; }
  .rnk-sinput::placeholder { color: rgba(244, 239, 228, .42); font-weight: 600; }
  .rnk-sinput::-webkit-search-cancel-button { display: none; }
  .rnk-sclear { flex: 0 0 auto; width: 38px; height: 38px; margin-right: 3px; border: none; border-radius: 50%; background: transparent; color: rgba(244, 239, 228, .6); font-family: inherit; font-size: 20px; font-weight: 700; line-height: 1; cursor: pointer; padding: 0; }
  .rnk-sclear[hidden] { display: none; }
  .rnk-sdrop { position: absolute; left: 0; right: 0; top: 52px; z-index: 40; border-radius: 14px; border: 1px solid rgba(230, 198, 135, .42); background: #0E141F; overflow: hidden; box-shadow: 0 22px 44px -14px rgba(0, 0, 0, .85); }
  .rnk-sdrop[hidden] { display: none; }
  .rnk-sitem { display: flex; flex-direction: column; gap: 2px; width: 100%; padding: 11px 14px 10px; border: none; border-bottom: 1px solid rgba(230, 198, 135, .10); background: transparent; text-align: left; color: #F4EFE4; font-family: inherit; cursor: pointer; -webkit-tap-highlight-color: transparent; }
  .rnk-sitem:last-child { border-bottom: none; }
  .rnk-sitem:active { background: rgba(230, 198, 135, .09); }
  .rnk-si-name { font-size: 14px; font-weight: 800; letter-spacing: -0.3px; color: #F7F3EA; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .rnk-si-meta { font-size: 11.5px; font-weight: 600; letter-spacing: -0.15px; color: rgba(244, 239, 228, .55); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .rnk-si-meta b { font-weight: 800; color: rgba(230, 198, 135, .9); }
  .rnk-snone { padding: 14px; font-size: 12.5px; font-weight: 700; color: rgba(244, 239, 228, .6); }
  .rnk-chips { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 9px; }
  .rnk-opts { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 8px; margin-top: 9px; }
  .rnk-toggle { flex: 0 0 auto; display: inline-flex; align-items: center; gap: 7px; height: 32px; padding: 0 12px 0 6px; border-radius: 999px; border: 1px solid rgba(230, 198, 135, .32); background: linear-gradient(180deg, rgba(244, 239, 228, .06), rgba(244, 239, 228, .025)); color: rgba(244, 239, 228, .84); font-family: inherit; font-size: 12px; font-weight: 800; letter-spacing: -0.2px; cursor: pointer; white-space: nowrap; -webkit-tap-highlight-color: transparent; transition: border-color .16s, color .16s; }
  .rnk-toggle:active { transform: scale(0.97); }
  .rnk-tg-sw { position: relative; flex: 0 0 auto; width: 26px; height: 16px; border-radius: 999px; background: rgba(244, 239, 228, .14); border: 1px solid rgba(230, 198, 135, .30); }
  .rnk-tg-sw i { position: absolute; top: 1px; left: 1px; width: 12px; height: 12px; border-radius: 50%; background: rgba(244, 239, 228, .66); transition: transform .16s, background .16s; }
  .rnk-toggle.on { border-color: transparent; background: linear-gradient(180deg, #FAEBC5 0%, #E7C68A 44%, #CFA765 100%); color: #14100A; box-shadow: 0 6px 14px -8px rgba(230, 198, 135, .6); }
  .rnk-toggle.on .rnk-tg-sw { background: rgba(20, 16, 10, .74); border-color: rgba(20, 16, 10, .5); }
  .rnk-toggle.on .rnk-tg-sw i { transform: translateX(10px); background: #FAEBC5; }
  .rnk-tg-hint { flex: 0 0 auto; font-size: 10.5px; font-weight: 600; letter-spacing: -0.1px; color: rgba(244, 239, 228, .44); white-space: nowrap; }
  .rnk-toggle.on + .rnk-tg-hint { color: rgba(230, 198, 135, .74); }
  .rnk-prenote { margin-bottom: 10px; padding: 10px 12px; border-radius: 12px; border: 1px solid rgba(230, 198, 135, .42); background: rgba(230, 198, 135, .09); color: #F3E2BD; font-size: 12px; font-weight: 700; letter-spacing: -0.15px; line-height: 1.5; word-break: keep-all; }
  .rnk-chips[hidden] { display: none; }
  .rnk-chip { height: 32px; padding: 0 11px; border-radius: 999px; border: 1px solid rgba(230, 198, 135, .28); background: rgba(244, 239, 228, .045); color: #EAD9B4; font-family: inherit; font-size: 12px; font-weight: 800; letter-spacing: -0.2px; cursor: pointer; white-space: nowrap; -webkit-tap-highlight-color: transparent; }
  .rnk-chip.on { border-color: transparent; background: linear-gradient(180deg, #FAEBC5 0%, #E7C68A 44%, #CFA765 100%); color: #14100A; }
  .rnk-body { margin-top: 14px; }
  .rnk-loading { padding: 56px 0; text-align: center; font-size: 13px; font-weight: 700; color: rgba(244, 239, 228, .6); }
  .rnk-empty { position: relative; overflow: hidden; padding: 22px 18px 20px; border-radius: 22px; border: 1px solid rgba(230, 198, 135, .32); background: radial-gradient(90% 70% at 100% 0%, rgba(230, 198, 135, .16), rgba(230, 198, 135, 0) 62%), linear-gradient(158deg, #141B27 0%, #0E131C 60%, #090D14 100%); }
  .rnk-empty-k { display: flex; align-items: center; gap: 8px; font-size: 11.5px; font-weight: 800; letter-spacing: 0.3px; color: rgba(230, 198, 135, .86); }
  .rnk-empty-t { margin-top: 12px; font-size: 22px; font-weight: 900; letter-spacing: -0.7px; line-height: 1.32; color: #F7F3EA; word-break: keep-all; }
  .rnk-empty-d { margin-top: 9px; font-size: 12.5px; font-weight: 600; letter-spacing: -0.15px; line-height: 1.6; color: rgba(244, 239, 228, .62); word-break: keep-all; }
  .rnk-empty-list { margin: 14px 0 0; padding: 0; list-style: none; display: flex; flex-direction: column; gap: 7px; }
  .rnk-empty-list li { display: flex; align-items: flex-start; gap: 8px; font-size: 12.5px; font-weight: 700; letter-spacing: -0.15px; color: rgba(244, 239, 228, .82); line-height: 1.45; word-break: keep-all; }
  .rnk-empty-list li i { flex: 0 0 auto; width: 5px; height: 5px; margin-top: 7px; background: #E6C687; transform: rotate(45deg); }
  .rnk-cardwrap { position: relative; border-radius: 16px; overflow: hidden; background: #0B0F17; box-shadow: 0 26px 54px -20px rgba(0, 0, 0, .9), 0 0 0 1px rgba(230, 198, 135, .22); }
  .rnk-canvas { display: block; width: 100%; height: auto; aspect-ratio: 1080 / 1350; }
  .rnk-acts { display: grid; grid-template-columns: 1.2fr 1fr; gap: 8px; margin-top: 12px; }
  .rnk-btn { display: flex; align-items: center; justify-content: center; gap: 6px; height: 52px; border-radius: 15px; font-family: inherit; font-size: 15px; font-weight: 900; letter-spacing: -0.35px; cursor: pointer; -webkit-tap-highlight-color: transparent; white-space: nowrap; }
  .rnk-btn svg { width: 17px; height: 17px; display: block; flex: 0 0 auto; }
  .rnk-btn:active { transform: scale(0.985); }
  .rnk-btn-save { border: none; background: linear-gradient(135deg, #FAEBC5 0%, #E7C68A 46%, #CFA765 100%); color: #14100A; box-shadow: 0 14px 26px -14px rgba(230, 198, 135, .6), inset 0 1px 0 rgba(255, 255, 255, .6), inset 0 -1px 0 rgba(120, 86, 36, .35); }
  .rnk-btn-share { border: 1px solid rgba(230, 198, 135, .55); background: rgba(230, 198, 135, .08); color: #F6E7C6; }
  .rnk-ticket { display: flex; align-items: center; justify-content: center; gap: 7px; width: 100%; height: 48px; margin-top: 10px; padding: 0 10px; border-radius: 14px; border: 1px solid rgba(230, 198, 135, .5); background: linear-gradient(180deg, rgba(230, 198, 135, .17) 0%, rgba(230, 198, 135, .045) 100%); color: #FBF4E2; font-family: inherit; font-size: 13.5px; font-weight: 900; letter-spacing: -0.35px; cursor: pointer; -webkit-tap-highlight-color: transparent; white-space: nowrap; }
  .rnk-ticket:active { transform: scale(0.985); }
  .rnk-arrow { color: #E6C687; font-weight: 900; }
  .rnk-again { width: 100%; height: 46px; margin-top: 8px; border-radius: 14px; border: 1px solid rgba(230, 198, 135, .3); background: transparent; color: rgba(244, 239, 228, .86); font-family: inherit; font-size: 13px; font-weight: 800; letter-spacing: -0.25px; cursor: pointer; -webkit-tap-highlight-color: transparent; }
  .rnk-again:active { transform: scale(0.985); }
  .rnk-note { margin: 12px 2px 0; text-align: center; font-size: 11px; font-weight: 600; line-height: 1.55; color: rgba(244, 239, 228, .46); letter-spacing: -0.1px; word-break: keep-all; }
  @media (max-width: 360px) {
    .rnk-ticket { font-size: 12.5px; letter-spacing: -0.45px; }
    .rnk-btn { font-size: 14px; }
  }
'''
V2A_CSS = V2A_CSS.replace("__BRAND_TAGLINE_GOLD_HEX__", BRAND_TAGLINE_GOLD_HEX)


def _dedup_types(types, rt_rows=None):
    """같은 면적(㎡)·평형 라벨의 중복 타입 칩을 제거(첫 항목 유지)하고,
    실거래 면적 클러스터(±RT_TYPE_AREA_TOL㎡)를 기존 타입에 배정하거나,
    기존 타입에 없는 면적 클러스터는 새 타입으로 추가한다.
    각 타입 튜플: [area, pyeong, sale_avg, lease_avg, rt_date, rt_price]
    rt_date/rt_price 는 해당 전용면적의 최근 국토부 실거래(없으면 "" / 0)."""
    seen = set()
    unique = []
    for t in (types or []):
        if not isinstance(t, dict):
            continue
        try:
            key = (round(float(t.get("area") or 0), 1), int(t.get("pyeong") or 0))
        except Exception:
            key = (str(t.get("area")), str(t.get("pyeong")))
        if key in seen:
            continue
        seen.add(key)
        unique.append(t)
    clusters = _cluster_rt_rows(rt_rows)
    matches = _match_rt_clusters_to_types(clusters, unique) if (clusters and unique) else []
    assigned = {ti: clusters[ci]["latest"] for ti, ci in matches}
    matched_clusters = {ci for _, ci in matches}
    out = []
    for i, t in enumerate(unique):
        rt = assigned.get(i)
        out.append([
            t["area"], t["pyeong"], t["sale_avg"], t["lease_avg"],
            _rt_deal_date(rt) if rt else "",
            int(rt.get("deal_amt") or 0) if rt else 0,
        ])
    for ci, c in enumerate(clusters):
        if ci in matched_clusters:
            continue
        # KB 타입에 없는 실거래 면적 클러스터 → 클러스터 중앙값 기준 새 타입 생성
        latest = c.get("latest") or {}
        out.append([
            c["area"], c["pyeong"], c["median"], 0,
            _rt_deal_date(latest) if latest else "",
            int(latest.get("deal_amt") or 0) if latest else 0,
        ])
    out.sort(key=lambda x: (float(x[0] or 0), int(x[1] or 0)))
    return out

def _item_match_keys(item):
    """단지 좌표 매칭 키: (구, 동키, 1차 정규화명, 2차 보조키)."""
    sgg = str(item.get("sgg") or "").strip()
    emd = str(item.get("emd") or "").strip()
    nm = item.get("nm")
    gu = sgg.split()[-1] if sgg else ""
    dong = _dong_key(emd)
    p = normalize_apt_name(nm, sgg, emd)
    s = normalize_apt_name_secondary(nm, sgg, emd)
    return gu, dong, p, s

def _is_rt_item(item):
    return str(item.get("cid", "")).startswith("RT_")

def _merge_complex_group(items):
    """같은 (구, 동, 1차 정규화명) 그룹을 하나의 단지 row로 병합한다.
    - KB 행(비-RT) 우선, 그 다음 전세 데이터(j_ratio)>0, 세대수(hh) 큰 순, cid 오름차순으로 기준 행 결정
    - KB 행의 hh/전세/ym/rep 유지, hh가 0이면 다른 행의 hh 사용
    - 타입 목록은 합치되 면적 ±REALTRADE_AREA_TOL㎡ 이내는 같은 타입으로 보고 한 번만 유지
    """
    def _rank(it):
        cid = str(it.get("cid", ""))
        cid_key = (1, 0, cid) if not cid.isdigit() else (0, int(cid), "")
        return (
            0 if not _is_rt_item(it) else 1,
            0 if (it.get("j_ratio") or 0) > 0 else 1,
            -(int(it.get("hh") or 0)),
            cid_key,
        )
    ordered = sorted(items, key=_rank)
    base = ordered[0]
    others = ordered[1:]

    if not base.get("hh"):
        for o in others:
            if o.get("hh"):
                base["hh"] = o["hh"]
                break
    if not base.get("ym") or base.get("ym") == "신축·실거래":
        for o in others:
            if o.get("ym") and o.get("ym") != "신축·실거래":
                base["ym"] = o["ym"]
                break
    if not base.get("j_ratio"):
        for o in others:
            if o.get("j_ratio"):
                base["j_ratio"] = o["j_ratio"]
                break
    if not base.get("gap_man"):
        for o in others:
            if o.get("gap_man"):
                base["gap_man"] = o["gap_man"]
                break
    if not base.get("rc") or str(base.get("rc")) == "0":
        for o in others:
            if o.get("rc") and str(o.get("rc")) != "0":
                base["rc"] = o["rc"]
                break
    if not base.get("live_cash_man"):
        for o in others:
            if o.get("live_cash_man"):
                base["live_cash_man"] = o["live_cash_man"]
                break

    rep = base.get("rep") or {}
    if not rep.get("sale_avg"):
        for o in others:
            orep = o.get("rep") or {}
            if orep.get("sale_avg"):
                base["rep"] = orep
                break

    def _area(t):
        try:
            return float(t.get("area") or 0)
        except Exception:
            return 0.0

    merged_types = [dict(t) for t in (base.get("types") or []) if isinstance(t, dict)]
    for o in others:
        for t in (o.get("types") or []):
            if not isinstance(t, dict):
                continue
            same = False
            for mt in merged_types:
                if abs(_area(mt) - _area(t)) <= REALTRADE_AREA_TOL:
                    if not mt.get("lease_avg") and t.get("lease_avg"):
                        mt["lease_avg"] = t["lease_avg"]
                    if not mt.get("sale_avg") and t.get("sale_avg"):
                        mt["sale_avg"] = t["sale_avg"]
                    same = True
                    break
            if not same:
                merged_types.append(dict(t))
    base["types"] = merged_types
    return base

def normalize_and_merge_items(items):
    """단지명 정규화 + KB↔실거래 중복 병합 파이프라인.
    1) (구, 동, 1차 정규화명)으로 그룹핑해 같은 단지 row 병합 (KB+RT, KB 중복, RT 중복)
    2) 1차 키로 매칭되지 않은 RT 전용 row를 같은 (구, 동) 안의 유일한 KB row에
      2차 보조키로 병합
    3) 남은 모든 단지에 실거래(rt/rt_rows)를 붙인다 (d[23]/d[24]/d[28]용)
    """
    groups = {}
    order = []
    singular = []
    for it in items:
        gu, dong, p, s = _item_match_keys(it)
        if not p:
            singular.append(it)
            continue
        k = (gu, dong, p)
        if k not in groups:
            groups[k] = []
            order.append(k)
        groups[k].append(it)
    merged = [_merge_complex_group(groups[k]) for k in order] + singular
    primary_removed = len(items) - len(merged)

    # 2) 2차 보조키 폴백: RT 전용 row → 같은 (구, 동) 안에서 유일하게 매칭되는 KB row 하나
    kb_groups = {}
    rt_groups = {}
    for it in merged:
        gu, dong, p, s = _item_match_keys(it)
        k = (gu, dong, s)
        if not s:
            continue
        if _is_rt_item(it):
            rt_groups.setdefault(k, []).append(it)
        else:
            kb_groups.setdefault(k, []).append(it)
    merge_target = {}
    for k, rts in rt_groups.items():
        kbc = kb_groups.get(k, [])
        if len(kbc) == 1 and len(rts) == 1:
            merge_target[id(rts[0])] = kbc[0]
    secondary_removed = 0
    if merge_target:
        new_by_kb = {}
        for rid, kb in merge_target.items():
            rt_item = next(x for x in merged if id(x) == rid)
            new_by_kb[id(kb)] = _merge_complex_group([kb, rt_item])
        merged = [new_by_kb.get(id(x), x) for x in merged]
        merged = [x for x in merged if id(x) not in merge_target]
        secondary_removed = len(merge_target)

    # 3) 실거래 부착 (모든 단지 row가 타입별 실거래 d[23]/d[24]/d[28]을 갖도록)
    for it in merged:
        gu, dong, p, s = _item_match_keys(it)
        recs = _lookup_realtrade_recs(gu, dong, p, s)
        it["rt_rows"] = recs or []
        it["rt"] = _latest_realtrade_rec(it["rt_rows"])

    # 4) RT_ 전용 행: 실거래 면적 클러스터(±0.2㎡)로 타입 전체와 대표 평형 재선정
    rt_refreshed = 0
    for it in merged:
        if _apply_rt_clusters_to_item(it):
            rt_refreshed += 1

    print(f"🧹 단지명 정규화·중복 병합: {len(items):,}개 -> {len(merged):,}개 "
          f"(1차 병합 {primary_removed:,} · 보조키 병합 {secondary_removed:,})", flush=True)
    if rt_refreshed:
        print(f"📐 RT_ 실거래 타입 재구성: {rt_refreshed:,}개 단지 (전용면적 ±{RT_TYPE_AREA_TOL}㎡ 클러스터)", flush=True)
    return merged

# ============================================================================
# RT↔KB 표기 차이 중복 병합 (2026-12-31 · '사상중흥S-클래스' ↔ '사상중흥에스-클래스' 등 전수 제거)
# ----------------------------------------------------------------------------
# KB(부동산원 시세) 이름과 국토부 실거래 단지명은 같은 단지인데도 표기가 다르게 들어온다.
#   · 영문↔한글 음차: S↔에스, SK↔에스케이, KCC↔케이씨씨, HDC↔에이치디씨, GS↔지에스,
#     LH↔엘에이치, SH↔에스에이치, LG↔엘지, IPARK↔아이파크, THESHARP↔더샵,
#     HILLSTATE↔힐스테이트, PRUGIO↔푸르지오, XI↔자이, SKVIEW↔에스케이뷰, e편한세상↔이편한세상
#   · 괄호 부가표기: (영동한양)·(71,72동)·(주공)·(도)·(101동) 등 한쪽에만 붙은 보조 표기
#   · 로마숫자(Ⅰ↔I), 마지막 'N차'↔'N', '마을' 유무
# 안전장치(오병합 금지):
#   1) 같은 (구, 동) 안에서만 비교한다.
#   2) 핵심 이름이 같고, 양쪽 모두에 괄호 부가표기가 있으면 서로 충돌하지 않아야 한다
#      (예: 향촌(현대4차)↔향촌마을현대5차, ○○(대림)↔○○(서안)은 부가표기가 달라 매칭하지 않는다).
#   3) 세대수·준공연월이 실질적으로 같거나(±10%), 전용면적(±0.6㎡)·매매시세(±20%)가 겹치는 타입이 있어야 한다.
#      준공연월이 양쪽 모두 실제 값인데 다르면 절대 병합하지 않는다.
#   4) 증거가 맞는 KB 후보가 정확히 1개일 때만, 그리고 그 KB 후보에 다른 RT 행이 함께 몰리지 않을 때만 병합한다.
# ============================================================================
_APT_DUP_ROMAN_TRANS = str.maketrans({
    "Ⅰ": "i", "Ⅱ": "ii", "Ⅲ": "iii", "Ⅳ": "iv", "Ⅴ": "v", "Ⅵ": "vi",
    "Ⅶ": "vii", "Ⅷ": "viii", "Ⅸ": "ix", "Ⅹ": "x",
    "ⅰ": "i", "ⅱ": "ii", "ⅲ": "iii", "ⅳ": "iv", "ⅴ": "v", "ⅵ": "vi",
})
_APT_DUP_BRAND_PRE = (
    ("skview", "에스케이뷰"),
    ("thesharp", "더샵"), ("the샵", "더샵"), ("더샾", "더샵"),
)
_APT_DUP_BRAND_REGEX = (
    (re.compile(r"(?<![a-z])sk(?![a-z])"), "에스케이"),
    (re.compile(r"(?<![a-z])kcc(?![a-z])"), "케이씨씨"),
    (re.compile(r"(?<![a-z])hdc(?![a-z])"), "에이치디씨"),
    (re.compile(r"(?<![a-z])gs(?![a-z])"), "지에스"),
    (re.compile(r"(?<![a-z])lh(?![a-z])"), "엘에이치"),
    (re.compile(r"(?<![a-z])sh(?![a-z])"), "에스에이치"),
    (re.compile(r"(?<![a-z])lg(?![a-z])"), "엘지"),
    (re.compile(r"(?<![a-z])ipark(?![a-z])"), "아이파크"),
    (re.compile(r"(?<![a-z])hillstate(?![a-z])"), "힐스테이트"),
    (re.compile(r"(?<![a-z])prugio(?![a-z])"), "푸르지오"),
    (re.compile(r"(?<![a-z])xi(?![a-z])"), "자이"),
    (re.compile(r"(?<![a-z])s(?![a-z])"), "에스"),
)
APT_DUP_AREA_TOL_M2 = 0.6   # ㎡ — 전용면적 비교 허용 오차 (KB 소수1자리 ↔ 실거래 소수2자리)
APT_DUP_PRICE_TOL = 0.20    # 매매시세 상대 차이 허용 (20% 이내)
APT_DUP_HH_TOL = 1.10       # 세대수 비율 허용 (10% 이내)


def _apt_dup_clean(s):
    """단지명 매칭용 정리: 로마숫자·음차 브랜드 통일 + 공백/구두점 제거."""
    t = str(s or "").translate(_APT_DUP_ROMAN_TRANS)
    t = t.replace("e편한세상", "이편한세상")
    for a, b in _APT_DUP_BRAND_PRE:
        t = t.replace(a, b)
    for rx, rep in _APT_DUP_BRAND_REGEX:
        t = rx.sub(rep, t)
    return re.sub(r"[\s\[\]\.·\-_,~#:：]", "", t)


def _apt_dup_name_parts(name):
    """단지명 → (핵심 이름, 괄호 부가표기 집합).
    괄호 안이라도 '차/단지/블록/블럭'은 단지 구분자라 핵심 이름에 남기고,
    그 외(동·번지·브랜드 별칭·(도))는 부가표기로 분리한다."""
    t = str(name or "").strip().lower()
    quals = []

    def _repl(m):
        c = m.group(1)
        if c == "분":
            return ""
        cc = _apt_dup_clean(c)
        if re.search(r"(차|단지|블록|블럭)", c):
            return cc
        quals.append(cc)
        return ""

    t = re.sub(r"\(([^)]*)\)", _repl, t)
    t = _apt_dup_clean(t)
    t = re.sub(r"(아파트|주상복합|오피스텔)+$", "", t)
    t = re.sub(r"(\d+)차$", r"\1", t)
    return t, tuple(sorted(q for q in quals if q))


def _apt_dup_names_compatible(pa, pb):
    """(핵심, 부가표기) 쌍이 같은 단지의 표기 변형인지 — '마을' 유무 무시, 양쪽 부가표기는 충돌 불가."""
    ca, qa = pa
    cb, qb = pb
    if not ca or not cb:
        return False
    if ca.replace("마을", "") != cb.replace("마을", ""):
        return False
    if qa and qb and not (set(qa) <= set(qb) or set(qb) <= set(qa)):
        return False
    return True


def _apt_dup_evidence(kb, rt):
    """세대수·준공연월(±10%·동일 연월) 또는 전용면적±0.6㎡·매매시세±20% 타입이 겹치면 True.
    준공연월이 양쪽 모두 실제 값인데 다르면 즉시 False (예: 청담아이파크 1992 vs 청구 2014)."""
    ya = str(kb.get("ym") or "").strip()
    yb = str(rt.get("ym") or "").strip()
    if not _is_placeholder_ym(ya) and not _is_placeholder_ym(yb) and ya != yb:
        return False
    try:
        hha = int(kb.get("hh") or 0)
        hhb = int(rt.get("hh") or 0)
    except (TypeError, ValueError):
        hha = hhb = 0
    if (not _is_placeholder_ym(ya) and not _is_placeholder_ym(yb) and ya == yb
            and hha > 0 and hhb > 0 and max(hha, hhb) / min(hha, hhb) <= APT_DUP_HH_TOL):
        return True
    for x in (kb.get("types") or []):
        if not isinstance(x, dict):
            continue
        try:
            xa = float(x.get("area") or 0)
            xs = int(round(float(x.get("sale_avg") or 0)))
        except (TypeError, ValueError):
            continue
        if xa <= 0 or xs <= 0:
            continue
        for y in (rt.get("types") or []):
            if not isinstance(y, dict):
                continue
            try:
                ya2 = float(y.get("area") or 0)
                ys = int(round(float(y.get("sale_avg") or 0)))
            except (TypeError, ValueError):
                continue
            if ya2 <= 0 or ys <= 0:
                continue
            if abs(xa - ya2) <= APT_DUP_AREA_TOL_M2 and abs(xs - ys) / max(xs, ys) <= APT_DUP_PRICE_TOL:
                return True
    return False


def _rt_dup_signature(rec):
    try:
        area = round(float(rec.get("area_exact") if rec.get("area_exact") is not None else rec.get("area") or 0), 2)
    except (TypeError, ValueError):
        area = 0.0
    try:
        amt = int(rec.get("deal_amt") or 0)
    except (TypeError, ValueError):
        amt = 0
    return (str(rec.get("deal_ymd") or ""), amt, area)


def dedupe_rt_into_kb(items):
    """RT_ 전용 행을 같은 (구, 동)의 '표기만 다른' KB 행에 — 증거가 유일하게 맞을 때만 — 흡수한다."""
    items = items or []
    by_area = {}
    for it in items:
        gu, dong, _p, _s = _item_match_keys(it)
        by_area.setdefault((gu, dong), []).append(it)

    merge_target = {}
    for it in items:
        if not _is_rt_item(it):
            continue
        gu, dong, _p, _s = _item_match_keys(it)
        prt = _apt_dup_name_parts(it.get("nm"))
        cands = []
        for cand in by_area.get((gu, dong), []):
            if cand is it or _is_rt_item(cand):
                continue
            if not _apt_dup_names_compatible(prt, _apt_dup_name_parts(cand.get("nm"))):
                continue
            if _apt_dup_evidence(cand, it):
                cands.append(cand)
        if len(cands) == 1:
            merge_target[id(it)] = cands[0]

    # 한 KB 행에 RT 행이 2개 이상 몰리면 어느 쪽이 그 단지인지 단정할 수 없어 모두 보류한다.
    claim = {}
    for rid, kb in merge_target.items():
        claim.setdefault(id(kb), []).append(rid)
    for kb_id, rids in claim.items():
        if len(rids) > 1:
            for rid in rids:
                merge_target.pop(rid, None)

    merged = 0
    for rt in [x for x in items if id(x) in merge_target]:
        kb = merge_target[id(rt)]
        rows = list(kb.get("rt_rows") or [])
        seen = {_rt_dup_signature(r) for r in rows}
        for r in (rt.get("rt_rows") or []):
            sig = _rt_dup_signature(r)
            if sig in seen:
                continue
            seen.add(sig)
            rows.append(r)
        _merge_complex_group([kb, rt])
        kb["rt_rows"] = rows
        kb["rt"] = _latest_realtrade_rec(rows)
        merged += 1
        print(f"🧹 RT↔KB 표기 중복 병합: {rt.get('cid')} «{rt.get('nm')}» → {kb.get('cid')} «{kb.get('nm')}»", flush=True)

    removed = set(merge_target.keys())
    out = [x for x in items if id(x) not in removed]
    if merged:
        print(f"🧹 RT↔KB 표기 차이 중복 병합: {len(items):,}개 -> {len(out):,}개 ({merged}건 · 세대수/준공 또는 전용면적/시세 증거가 유일하게 맞는 경우만)", flush=True)
    else:
        print("🧹 RT↔KB 표기 차이 중복 병합: 0건", flush=True)
    return out

# ============================================================================
# Phase 2: 세대수(hh)·준공연식(ym) 보강 — complex_meta_cache.json + 국토부 KAPT API
# ----------------------------------------------------------------------------
# - complex_meta_cache.json: 정규화 키 "(구)|(동키)|(정규화 단지명)" -> {"hh": int, "ym": "YYYY.MM"}
# - enrich_missing_meta(items):
#     1) 캐시에 이미 있는 보강값을 hh==0 / ym 플레이스홀더(신축·실거래 등) 행에 적용
#     2) MOLIT_API_KEY 없이도 결정적 내부 교차 보강(kb_pool/kb_prices_cache/kapt 목록+h 캐시)
#     3) MOLIT_API_KEY 가 있으면 국토부 공동주택 단지목록 + 기본정보 API를 소량(상한 150건/실행)만
#        증분 조회해 캐시에 저장. 네트워크/인증 오류는 전부 삼키고 auto_update.yml 이 멈추지 않게 한다.
# ============================================================================
META_CACHE_FILE = "complex_meta_cache.json"
KAPT_LIST_CACHE_FILE = "kapt_list_cache.json"
KAPT_HH_CACHE_FILE = "kapt_hh_cache.json"
MAX_META_LOOKUPS_DEFAULT = 150
META_LOOKUP_TIMEOUT_SEC = 6.0
META_LOOKUP_SLEEP_SEC = 0.12
META_LOOKUP_BUDGET_SEC = 120.0
MOLIT_BASE_URL = "https://apis.data.go.kr/1613000"
MOLIT_BASS_ENDPOINTS = (
    "AptBasisInfoServiceV6/getAphusBassInfoV6",
    "AptBasisInfoServiceV5/getAphusBassInfoV5",
    "AptBasisInfoServiceV4/getAphusBassInfoV4",
    "AptBasisInfoServiceV3/getAphusBassInfoV3",
    "AptBasisInfoService/getAphusBassInfo",
)
MOLIT_LIST_ENDPOINTS = (
    "AptListService4/getTotalAptList4",
    "AptListService3/getTotalAptList3",
    "AptListService4/getSigunguAptList4",
    "AptListService3/getSigunguAptList3",
)
_PLACEHOLDER_YMS = ("", "확인필요", "신축·실거래", "세대수 확인필요", "세대수 확인중")
_ROMAN_RE = re.compile(r"[ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩ]")


def _canon_ym(raw):
    """'2010.09.30' / '20100930' / '2010-9' -> 'YYYY.MM' (실패 시 '')."""
    s = str(raw or "").strip()
    if not s or s in _PLACEHOLDER_YMS:
        return ""
    m = re.search(r"(\d{4})\s*[.\-/]?\s*(\d{1,2})", s)
    if not m:
        return ""
    y, mo = int(m.group(1)), int(m.group(2))
    if not (1900 <= y <= 2100 and 1 <= mo <= 12):
        return ""
    return f"{y:04d}.{mo:02d}"


def _is_placeholder_ym(ym):
    s = str(ym or "").strip()
    if s in _PLACEHOLDER_YMS:
        return True
    return not (len(s) >= 4 and s[:4].isdigit())


def _meta_cache_key(sgg, emd, nm):
    """complex_meta_cache.json 키: 정규화된 (구, 동키, 정규화 단지명) -> '구|동키|정규화명'."""
    sgg_s = str(sgg or "").strip()
    gu = sgg_s.split()[-1] if sgg_s else ""
    dong = _dong_key(emd)
    p = normalize_apt_name(nm, sgg_s, emd) or _norm_name(nm)
    if not p:
        return ""
    return f"{gu}|{dong}|{p}"


def _meta_loose_key(sgg, emd, nm):
    """괄호 안 내용을 뺀 보조 조회 키 (오매칭 방지용 보수적 가드와 함께만 사용)."""
    sgg_s = str(sgg or "").strip()
    gu = sgg_s.split()[-1] if sgg_s else ""
    dong = _dong_key(emd)
    loose = _norm_name(nm)
    if not loose:
        return ""
    return f"{gu}|{dong}|{loose}"


def _phase_numbers(nm):
    """단지명의 차수/단지/구역 숫자 (예: '현대10차' -> ('10',), '하얀마을(주공5단지)' -> ('5',))."""
    return tuple(sorted(set(re.findall(r"(\d+)\s*(?:차|단지|구역)", str(nm or "")))))


def _roman_sig(nm):
    return tuple(sorted(set(_ROMAN_RE.findall(str(nm or "")))))


def _parens_content(nm):
    return [re.sub(r"[^가-힣a-zA-Z0-9]", "", x) for x in re.findall(r"\(([^()]*)\)", str(nm or "")) if str(x).strip()]


def _loose_meta_ok(rt_nm, cand_nm):
    """괄호·접미 표기만 다른 이름을 같은 단지로 봐도 되는지 보수적으로 검사.
    - 차수/단지/구역 숫자가 양쪽에 있는데 다르면 다른 단지 -> 거부 (가락쌍용(2차) != (1차))
    - 로마숫자 표기가 다르면 거부 (지오스 != 지오스Ⅲ)
    - 양쪽 괄호 내용이 모두 있고 문자 구성이 다르면 거부 (수정(1175-1) != 수정(170-1))
    """
    a, b = str(rt_nm or ""), str(cand_nm or "")
    pa, pb = _phase_numbers(a), _phase_numbers(b)
    if pa and pb and pa != pb:
        return False
    if _roman_sig(a) != _roman_sig(b):
        return False
    ca, cb = _parens_content(a), _parens_content(b)
    if ca and cb and sorted("".join(ca)) != sorted("".join(cb)):
        return False
    return True


def _load_json_safe(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return default
    except Exception as e:
        print(f"⚠️ {path} 읽기 실패({e}) — 기본값으로 진행합니다.", flush=True)
        return default


def _load_meta_cache(path=META_CACHE_FILE):
    data = _load_json_safe(path, {})
    if not isinstance(data, dict):
        return {}
    out = {}
    for k, v in data.items():
        if isinstance(v, dict):
            entry = {}
            try:
                hh = int(v.get("hh") or 0)
            except (TypeError, ValueError):
                hh = 0
            if hh > 0:
                entry["hh"] = hh
            ym = _canon_ym(v.get("ym"))
            if ym:
                entry["ym"] = ym
            if entry:
                out[str(k)] = entry
    return out


def _save_meta_cache(cache, path=META_CACHE_FILE):
    try:
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(cache, f, ensure_ascii=False, indent=0, sort_keys=True)
            f.write("\n")
        os.replace(tmp, path)
        return True
    except Exception as e:
        print(f"⚠️ {path} 저장 실패: {e}", flush=True)
        return False


def _needs_meta(item):
    try:
        hh = int(item.get("hh") or 0)
    except (TypeError, ValueError):
        hh = 0
    return hh <= 0 or _is_placeholder_ym(item.get("ym"))


def _apply_meta_entry(item, entry):
    changed = False
    if not isinstance(entry, dict):
        return False
    try:
        hh = int(entry.get("hh") or 0)
    except (TypeError, ValueError):
        hh = 0
    try:
        cur_hh = int(item.get("hh") or 0)
    except (TypeError, ValueError):
        cur_hh = 0
    if hh > 0 and cur_hh <= 0:
        item["hh"] = hh
        changed = True
    ym = _canon_ym(entry.get("ym"))
    if ym and _is_placeholder_ym(item.get("ym")):
        item["ym"] = ym
        changed = True
    return changed


def _build_kb_meta_indexes(pool, cached):
    """kb_pool.json meta + kb_prices_cache.json 에서 hh>0 인 단지의 보강 인덱스(결정적)."""
    exact = {}
    loose = {}
    srcs = []
    if isinstance(pool, dict):
        for v in (pool.get("meta") or {}).values():
            if isinstance(v, dict):
                srcs.append(v)
    if isinstance(cached, dict):
        for v in cached.values():
            if isinstance(v, dict):
                srcs.append(v)
    seen = set()
    for e in srcs:
        try:
            hh = int(e.get("hh") or 0)
        except (TypeError, ValueError):
            continue
        if hh <= 0:
            continue
        sgg = str(e.get("sgg") or "").strip()
        emd = str(e.get("emd") or "").strip()
        nm = str(e.get("nm") or "").strip()
        if not nm:
            continue
        u = (sgg, emd, nm, hh, _canon_ym(e.get("ym")))
        if u in seen:
            continue
        seen.add(u)
        rec = {"hh": hh, "ym": _canon_ym(e.get("ym")), "nm": nm}
        ek = _meta_cache_key(sgg, emd, nm)
        if ek:
            exact.setdefault(ek, []).append(rec)
        lk = _meta_loose_key(sgg, emd, nm)
        if lk:
            loose.setdefault(lk, []).append(rec)
    return exact, loose


def _pick_unique_kb_meta(recs, rt_nm=None, loose=False):
    if not recs:
        return None
    if loose:
        recs = [r for r in recs if _loose_meta_ok(rt_nm, r.get("nm"))]
        if not recs:
            return None
    hhs = {r["hh"] for r in recs}
    if len(hhs) != 1:
        return None
    yms = {r["ym"] for r in recs if r.get("ym")}
    ym = next(iter(yms)) if len(yms) == 1 else ""
    return {"hh": next(iter(hhs)), "ym": ym}


def _load_kapt_list_index():
    """kapt_list_cache.json(국토부 단지 목록 캐시)으로 단지명 -> kaptCode 인덱스를 만든다."""
    rows = _load_json_safe(KAPT_LIST_CACHE_FILE, None)
    if not isinstance(rows, list) or not rows:
        return None
    idx = {"exact": {}, "loose": {}, "sec": {}}
    for it in rows:
        if not isinstance(it, dict):
            continue
        code = str(it.get("kaptCode") or "").strip()
        nm = str(it.get("kaptName") or "").strip()
        if not code or not nm:
            continue
        sgg = str(it.get("as2") or "").strip()
        emd = str(it.get("as3") or "").strip()
        gu = sgg.split()[-1] if sgg else ""
        dong = _dong_key(emd)
        keys = (
            ("exact", normalize_apt_name(nm, sgg, emd)),
            ("loose", _norm_name(nm)),
            ("sec", normalize_apt_name_secondary(nm, sgg, emd)),
        )
        for mode, k in keys:
            if k:
                idx[mode].setdefault(f"{gu}|{dong}|{k}", {})[code] = nm
    return idx


def _kapt_codes_for_item(kidx, sgg, emd, nm):
    """단지명 -> 유일한 kaptCode 후보. 괄호/접미 변형은 보수적 가드를 통과할 때만 채택."""
    sgg_s = str(sgg or "").strip()
    gu = sgg_s.split()[-1] if sgg_s else ""
    dong = _dong_key(emd)
    probes = (
        ("exact", normalize_apt_name(nm, sgg_s, emd), False),
        ("loose", _norm_name(nm), True),
        ("sec", normalize_apt_name_secondary(nm, sgg_s, emd), True),
    )
    for mode, k, need_guard in probes:
        if not k:
            continue
        cands = kidx.get(mode, {}).get(f"{gu}|{dong}|{k}") or {}
        if len(cands) != 1:
            continue
        code, kname = next(iter(cands.items()))
        if need_guard and not _loose_meta_ok(nm, kname):
            continue
        return code
    return None


def _molit_encoded_key(api_key):
    key = str(api_key or "").strip()
    return key if "%" in key else _url_quote(key, safe="")


def _molit_http_get_json(url, timeout=META_LOOKUP_TIMEOUT_SEC):
    """국토부 OpenAPI GET -> JSON dict. 테스트에서 monkeypatch 하기 쉬운 단일 지점."""
    req = _urllib_request.Request(url, headers={"User-Agent": "Mozilla/5.0 (apt-radar)"})
    with _urllib_request.urlopen(req, timeout=timeout) as r:
        raw = r.read().decode("utf-8", errors="ignore")
    return json.loads(raw)


def _molit_error_reason(data):
    if not isinstance(data, dict):
        return "invalid-response"
    if "OpenAPI_ServiceResponse" in data:
        hdr = (data.get("OpenAPI_ServiceResponse") or {}).get("cmmMsgHeader") or {}
        return str(hdr.get("returnReasonCode") or hdr.get("errMsg") or "openapi-error")
    resp = data.get("response")
    if isinstance(resp, dict):
        hdr = resp.get("header") or ((resp.get("body") or {}).get("header") if isinstance(resp.get("body"), dict) else None) or {}
        code = str(hdr.get("resultCode") or "")
        if code and code not in ("00", "0", "000"):
            return f"{code} {hdr.get('resultMsg') or ''}".strip()
    return None


def _molit_is_fatal(err):
    s = " " + str(err or "").upper() + " "
    if any(tok in s for tok in (" 30 ", " 31 ", "SERVICE_KEY", "ACCESS", "LIMIT")):
        return True
    return " 22 " in s


def _molit_as_list(x):
    if x is None:
        return []
    return x if isinstance(x, list) else [x]


def _molit_items(data):
    if not isinstance(data, dict):
        return []
    resp = data.get("response")
    if not isinstance(resp, dict):
        return []
    body = resp.get("body") or {}
    if not isinstance(body, dict):
        return []
    out = []
    items = body.get("items")
    if isinstance(items, dict) and "item" in items:
        out.extend(_molit_as_list(items.get("item")))
    elif items is not None:
        out.extend(_molit_as_list(items))
    if body.get("item") is not None:
        out.extend(_molit_as_list(body.get("item")))
    return [x for x in out if isinstance(x, dict)]


def _parse_kapt_basis(item):
    """기본정보 item -> {'hh': 세대수, 'ym': 사용승인 연월}. 필드명은 버전별로 달라 모두 허용."""
    if not isinstance(item, dict):
        return {"hh": 0, "ym": ""}

    def _to_int(v):
        try:
            return int(float(str(v).replace(",", "").strip()))
        except (TypeError, ValueError):
            return 0

    hh = _to_int(item.get("kaptdaCnt"))
    if hh <= 0:
        hh = _to_int(item.get("hoCnt"))
    if hh <= 0:
        hh = _to_int(item.get("householdCnt"))
    raw_used = (item.get("kaptUsedate") or item.get("kaptUseDate") or item.get("useDate")
                or item.get("useApprovalDate") or "")
    return {"hh": hh, "ym": _canon_ym(raw_used)}


def _molit_basis_query(api_key, kapt_code, state):
    """kaptCode -> 기본정보 item dict. 엔드포인트 버전 후보를 순서대로 시도하고 성공 위치를 기억."""
    endpoints = MOLIT_BASS_ENDPOINTS
    start = int(state.get("bass_idx", 0) or 0)
    last_err = None
    tried = 0
    for i in range(start, len(endpoints)):
        url = (f"{MOLIT_BASE_URL}/{endpoints[i]}?serviceKey={_molit_encoded_key(api_key)}"
               f"&kaptCode={_url_quote(str(kapt_code), safe='')}&pageNo=1&numOfRows=1&_type=json")
        tried += 1
        try:
            data = _molit_http_get_json(url, timeout=META_LOOKUP_TIMEOUT_SEC)
        except _urllib_error.HTTPError as e:
            last_err = f"HTTP {e.code}"
            if e.code in (400, 404) and tried < len(endpoints):
                continue
            raise RuntimeError(last_err)
        except ValueError:
            # 경로가 바뀌었거나 HTML 오류 페이지면 다음 버전 후보로 넘어간다.
            last_err = "invalid-json"
            if tried < len(endpoints):
                continue
            raise RuntimeError(last_err)
        except Exception as e:
            # 타임아웃·연결 실패는 다른 엔드포인트를 더 시도하지 않고 즉시 실패 처리
            raise RuntimeError(str(e))
        err = _molit_error_reason(data)
        if err:
            last_err = err
            if _molit_is_fatal(err):
                raise RuntimeError(f"국토부 API 오류: {err}")
            if tried < len(endpoints) and ("404" in str(err) or "invalid" in str(err).lower() or "NO_OPENAPI" in str(err).upper()):
                continue
            raise RuntimeError(f"국토부 API 오류: {err}")
        state["bass_idx"] = i
        items = _molit_items(data)
        return items[0] if items else {}
    raise RuntimeError(last_err or "no endpoint")


def _molit_fetch_list_index(api_key):
    """kapt_list_cache.json 이 없을 때 국토부 단지목록 API로 전국 목록을 받아 인덱스/캐시를 만든다."""
    endpoints = MOLIT_LIST_ENDPOINTS
    rows = []
    ok = False
    for ep in endpoints:
        rows = []
        good = True
        endpoint_ok = False
        for page in range(1, 41):
            url = (f"{MOLIT_BASE_URL}/{ep}?serviceKey={_molit_encoded_key(api_key)}"
                   f"&pageNo={page}&numOfRows=1000&_type=json")
            try:
                data = _molit_http_get_json(url, timeout=META_LOOKUP_TIMEOUT_SEC)
            except Exception as e:
                print(f"⚠️ 국토부 단지목록 조회 실패({ep} p{page}): {e}", flush=True)
                good = False
                break
            err = _molit_error_reason(data)
            if err:
                print(f"⚠️ 국토부 단지목록 API 오류({ep}): {err}", flush=True)
                good = False
                break
            endpoint_ok = True
            items = _molit_items(data)
            if not items:
                break
            rows.extend(items)
            if len(items) < 1000:
                break
        if good and endpoint_ok and rows:
            ok = True
            break
    if not ok or not rows:
        return None
    try:
        with open(KAPT_LIST_CACHE_FILE, "w", encoding="utf-8") as f:
            json.dump(rows, f, ensure_ascii=False)
        print(f"📥 국토부 단지목록 캐시 저장: {len(rows):,}건", flush=True)
    except Exception as e:
        print(f"⚠️ {KAPT_LIST_CACHE_FILE} 저장 실패: {e}", flush=True)
    return _load_kapt_list_index()


def _molit_enrich_missing(items, meta_cache):
    api_key = os.environ.get("MOLIT_API_KEY", "").strip()
    if not api_key:
        return False
    targets = []
    seen = set()
    for it in items:
        if not _needs_meta(it):
            continue
        k = _meta_cache_key(it.get("sgg"), it.get("emd"), it.get("nm"))
        if not k or k in seen or k in meta_cache:
            continue
        seen.add(k)
        targets.append((k, it))
    if not targets:
        return False
    kidx = _load_kapt_list_index()
    if kidx is None:
        kidx = _molit_fetch_list_index(api_key)
        if not kidx:
            return False
    try:
        max_lookups = int(os.environ.get("MAX_META_LOOKUPS") or MAX_META_LOOKUPS_DEFAULT)
    except (TypeError, ValueError):
        max_lookups = MAX_META_LOOKUPS_DEFAULT
    max_lookups = max(0, min(max_lookups, 1000))
    try:
        budget = float(os.environ.get("MAX_META_SECONDS") or META_LOOKUP_BUDGET_SEC)
    except (TypeError, ValueError):
        budget = META_LOOKUP_BUDGET_SEC
    deadline = time.monotonic() + max(1.0, budget)
    lookups = 0
    filled = 0
    consecutive_errors = 0
    state = {"bass_idx": 0}
    dirty = False
    for key, it in targets:
        if lookups >= max_lookups or time.monotonic() >= deadline:
            break
        code = _kapt_codes_for_item(kidx, it.get("sgg"), it.get("emd"), it.get("nm"))
        if not code:
            continue
        if lookups > 0:
            time.sleep(META_LOOKUP_SLEEP_SEC)
        lookups += 1
        try:
            item = _molit_basis_query(api_key, code, state)
        except Exception as e:
            consecutive_errors += 1
            print(f"⚠️ 국토부 기본정보 조회 실패({code}): {e}", flush=True)
            if consecutive_errors >= 3:
                print("⚠️ 국토부 API 연속 오류 3회 — 이번 실행의 보강 조회를 중단합니다.", flush=True)
                break
            continue
        consecutive_errors = 0
        entry = _parse_kapt_basis(item)
        if entry.get("hh") or entry.get("ym"):
            meta_cache[key] = entry
            dirty = True
            filled += 1
            _apply_meta_entry(it, entry)
    print(f"🏢 국토부 공동주택 기본정보 보강: 조회 {lookups}건 · 반영 {filled}건 "
          f"(남은 미확인 {sum(1 for it in items if _needs_meta(it)):,}건)", flush=True)
    return dirty


def enrich_missing_meta(items, pool=None, cached=None):
    """0세대·준공연식 미상 단지 보강 (Phase 2).
    1) complex_meta_cache.json 기존 엔트리 적용
    2) kb_pool/kb_prices_cache/kapt 목록+세대수 캐시에서 결정적 내부 교차 보강 (네트워크 없음)
    3) MOLIT_API_KEY 가 있으면 국토부 API 증분 조회(상한 있음) 후 캐시 저장
    """
    items = items or []
    cache_existed = os.path.exists(META_CACHE_FILE)
    meta_cache = _load_meta_cache(META_CACHE_FILE)
    dirty = not cache_existed
    targets = [it for it in items if _needs_meta(it)]
    if not targets:
        if dirty:
            _save_meta_cache(meta_cache, META_CACHE_FILE)
        return items

    # 1) 기존 캐시 먼저 적용
    cache_hit = 0
    for it in targets:
        k = _meta_cache_key(it.get("sgg"), it.get("emd"), it.get("nm"))
        if not k:
            continue
        entry = meta_cache.get(k)
        if entry and _apply_meta_entry(it, entry):
            cache_hit += 1

    # 2) 결정적 내부 교차 보강 (MOLIT_API_KEY 없어도 동작)
    internal_filled = 0
    still = [it for it in items if _needs_meta(it)]
    if still:
        if pool is None:
            pool = _load_json_safe("kb_pool.json", {})
        if cached is None:
            cached = _load_json_safe(CACHE_FILE, {})
        try:
            kb_exact, kb_loose = _build_kb_meta_indexes(pool, cached)
        except Exception as e:
            print(f"⚠️ 내부 교차 보강 인덱스 생성 실패: {e}", flush=True)
            kb_exact, kb_loose = {}, {}
        for it in still:
            k = _meta_cache_key(it.get("sgg"), it.get("emd"), it.get("nm"))
            if not k:
                continue
            lk = _meta_loose_key(it.get("sgg"), it.get("emd"), it.get("nm"))
            nm = it.get("nm")
            entry = _pick_unique_kb_meta(kb_exact.get(k), nm, loose=False)
            if not entry and lk:
                entry = _pick_unique_kb_meta(kb_loose.get(lk), nm, loose=True)
            if entry and (entry.get("hh") or entry.get("ym")):
                if _apply_meta_entry(it, entry):
                    internal_filled += 1
                    if not isinstance(meta_cache.get(k), dict):
                        meta_cache[k] = {}
                    if entry.get("hh"):
                        meta_cache[k]["hh"] = entry["hh"]
                    if entry.get("ym"):
                        meta_cache[k]["ym"] = entry["ym"]
                    dirty = True

    # 2-b) kapt 목록 + 기존 세대수 캐시(kapt_hh_cache.json)로 오프라인 보강
    still = [it for it in items if _needs_meta(it)]
    kapt_offline = 0
    if still:
        kapt_hh = _load_json_safe(KAPT_HH_CACHE_FILE, {})
        if isinstance(kapt_hh, dict) and kapt_hh:
            kidx = _load_kapt_list_index()
            if kidx:
                for it in still:
                    k = _meta_cache_key(it.get("sgg"), it.get("emd"), it.get("nm"))
                    if not k or k in meta_cache:
                        continue
                    code = _kapt_codes_for_item(kidx, it.get("sgg"), it.get("emd"), it.get("nm"))
                    if not code:
                        continue
                    try:
                        hh = int(kapt_hh.get(code) or 0)
                    except (TypeError, ValueError):
                        hh = 0
                    if hh > 0 and _apply_meta_entry(it, {"hh": hh}):
                        kapt_offline += 1
                        meta_cache[k] = {"hh": hh, "ym": ""}
                        dirty = True

    # 3) 국토부 API 증분 조회 (키가 있을 때만)
    api_filled = 0
    if os.environ.get("MOLIT_API_KEY", "").strip():
        before = sum(1 for it in items if _needs_meta(it))
        try:
            if _molit_enrich_missing(items, meta_cache):
                dirty = True
        except Exception as e:
            print(f"⚠️ 국토부 KAPT 보강 중단(빌드는 계속): {e}", flush=True)
        after = sum(1 for it in items if _needs_meta(it))
        api_filled = max(0, before - after)

    if dirty:
        _save_meta_cache(meta_cache, META_CACHE_FILE)
    remaining = sum(1 for it in items if _needs_meta(it))
    print(f"🏢 세대수·연식 보강: 캐시 {cache_hit}건 · 내부 교차 {internal_filled + kapt_offline}건 · "
          f"국토부 API {api_filled}건 · 남은 미확인 {remaining:,}건 · 캐시 {len(meta_cache):,}건", flush=True)
    return items


def rt_rows_by_complex(x):
    """해당 단지의 전체 실거래 목록을 반환 (정규화·병합 단계에서 부착한 rt_rows 우선)."""
    rows = x.get("rt_rows")
    if rows:
        return rows
    if not x.get("rt"):
        return None
    gu, dong, p, s = _item_match_keys(x)
    return _lookup_realtrade_recs(gu, dong, p, s)

def build_rows_data(items):
    """단지 목록을 app.js/data.js가 쓰는 29칸 행 배열로 변환하고 매매가 높은 순으로 정렬한다."""
    rows_data = []
    for x in items:
        rt = x.get("rt")
        dm = evaluate_decision_metrics(x)
        rep = x["rep"]
        t1 = dm["tags"][0] if len(dm["tags"]) > 0 else ""
        t2 = dm["tags"][1] if len(dm["tags"]) > 1 else ""
        rows_data.append([
            x["cid"],
            x["group"],
            x["sgg"],
            x["emd"],
            x["nm"],
            x["hh"],
            rep["sale_avg"],
            rep["lease_avg"],
            x["j_ratio"],
            x["gap_man"],
            x.get("live_cash_man", int(round(x["rep"]["sale_avg"] * 0.30))),
            dm["tax_man"],
            dm["fee_man"],
            dm["bargain_score"],
            dm["disc_pts"],
            dm["j_pts"],
            dm["hh_pts"],
            dm["sig_code"],
            t1,
            t2,
            dm["reason_line"],
            dm["warn_level"],
            dm["warn_label"],
            rt["deal_date"] if rt else "",
            rt["deal_amt"] if rt else 0,
            rep["area"],
            1 if dm["is_toheo"] else 0,
            str(x.get("ym") or ""),
            _dedup_types(x.get("types"), rt_rows_by_complex(x))[:RT_TYPE_LIMIT],
        ])

    rows_data.sort(key=lambda r: (r[6], r[13], r[5]), reverse=True)
    return rows_data


# 크리스마스 시즌(KST) 종료일 — 이 날까지 배지·장식 마크업을 내보내고, 다음 날 빌드부터는 아예 싣지 않는다.
XMAS_SEASON_END_ISO = "2026-12-25"
XMAS_CSS_BLOCK_START = "  /* 크리스마스 시즌 테마: KST 2026-12-01 ~ 12-25 23:59:59 한정"
XMAS_CSS_BLOCK_END = "  /* 2027 정미년 새해 스킨: KST 2026-12-26 ~ 2027-01-07 23:59:59 한정"
XMAS_MARKUP_BLOCK_START = "  <!-- 크리스마스 시즌 한정:"
XMAS_MARKUP_BLOCK_END = '  <div class="hero-in">'
XMAS_HERO_EYEBROW = '<div class="hero-eyebrow hero-eyebrow-xmas"><span class="hero-eyebrow-kr">NAEJIPCUT · 직노20퍼센트 RESEARCH</span></div>'


def is_xmas_build_day(iso_date=None):
    """이 빌드가 크리스마스 시즌(≤ 2026-12-25 KST) 안에 만들어졌는지."""
    return str(iso_date or ISO_DATE) <= XMAS_SEASON_END_ISO


def strip_xmas_offseason_html(html, iso_date=None):
    """크리스마스 시즌이 끝난 빌드에서는 배지·오너먼트·눈송이 마크업과 전용 CSS를 통째로 뺀다.

    날짜 게이트(app.js)만으로는 HTML 소스에 'MERRY XMAS · ~12/25' 배지·장식이 계속 남고,
    12/25에 열어 둔 탭·PWA는 다시 그리기 전까지 body.xmas-season이 유지돼 배지가 잔류한다.
    → 런타임 재판정(applySeasonClasses)과 함께, 시즌이 지난 빌드는 마크업 자체를 싣지 않는다.
    """
    if is_xmas_build_day(iso_date):
        return html
    # 1) 크리스마스 전용 CSS 블록 제거 (히어로 레이아웃 기본 규칙 2줄은 남김)
    css_start = html.find(XMAS_CSS_BLOCK_START)
    css_end = html.find(XMAS_CSS_BLOCK_END, css_start) if css_start != -1 else -1
    if css_start != -1 and css_end != -1:
        html = (html[:css_start]
                + "  .dark-hero { position: relative; overflow: hidden; }\n  .hero-in { position: relative; z-index: 1; }\n"
                + html[css_end:])
    # 2) 상단 코너 오너먼트 + 눈송이 블록 제거 (hero-in 직전까지)
    mk_start = html.find(XMAS_MARKUP_BLOCK_START)
    mk_end = html.find(XMAS_MARKUP_BLOCK_END, mk_start) if mk_start != -1 else -1
    if mk_start != -1 and mk_end != -1:
        html = html[:mk_start] + html[mk_end:]
    # 3) 히어로 아이브로우: 크리스마스 전용 클래스 → 기본 클래스
    html = html.replace(XMAS_HERO_EYEBROW, '<div class="hero-eyebrow">NAEJIPCUT · 직노20퍼센트 RESEARCH</div>')
    # 4) 홀리데이 배지 줄 제거
    badge_at = html.find('      <div class="xmas-badge-row">')
    if badge_at != -1:
        badge_end = html.find("\n", badge_at)
        if badge_end != -1:
            html = html[:badge_at] + html[badge_end + 1:]
    return html


def build_rows_and_index(items, rows_data=None, landing_links=None, lite_js_ver=None, v2a_seo_links=None):
    if rows_data is None:
        rows_data = build_rows_data(items)
    def _py_burden(r):
        # 시드 선별도 메인 앱과 같은 SSOT(calc_real_cash_info_man)로 계산한다
        try:
            area_arg = float(r[25] or 0) or 84
        except (TypeError, ValueError):
            area_arg = 84
        return calc_real_burden_man(float(r[6] or 0), area_arg, r[26] == 1, str(r[1] or ""),
                                    houses=1, first_home=0, income_man=0, mode="LIVE")
    seed_3eok = [r for r in rows_data if _py_burden(r) <= 30000][:150]
    seed_ids = {r[0] for r in seed_3eok}
    seed_rows = seed_3eok + [r for r in rows_data if r[0] not in seed_ids][:100]
    seed_json = json.dumps(seed_rows, ensure_ascii=False, separators=(",", ":"))
    full_js = "window.FULL_ROWS=" + json.dumps(rows_data, ensure_ascii=False, separators=(",", ":")) + ";if(window.onFullRowsLoaded)window.onFullRowsLoaded();"
    app_js_ver = asset_version(APP_JS_CODE)
    data_js_ver = asset_version(full_js)
    _ij_index = imjang_assets()
    ij_css_ver = _ij_index["css_ver"]
    ij_js_ver = _ij_index["js_ver"]
    lite_tag = (f'<script src="data-lite.js?v={lite_js_ver}" defer fetchpriority="high" onerror="window.onLiteRowsFailed&&window.onLiteRowsFailed()"></script>\n'
                if lite_js_ver else "")
    landing_footer_html = ""
    if landing_links:
        chips = "".join(
            f'<a class="seo-link" href="{_esc_html(href)}">{_esc_html(label)}</a>' for href, label in landing_links
        )
        landing_footer_html = (
            '<footer class="seo-links" aria-label="예산별 실거주 가능 단지">\n'
            '  <div class="seo-links-in">\n'
            '    <div class="seo-links-title">예산 × 지역으로 먼저 찾아보기</div>\n'
            f'    <div class="seo-links-grid">{chips}</div>\n'
            '    <div class="seo-links-note">실거주 필요 현금 기준 · 매일 08:30 KB시세·실거래 갱신</div>\n'
            '  </div>\n'
            '</footer>\n'
        )

    ny2027_hero_svg = ny2027_hero_ram_svg()
    v2a_home_html = build_v2a_home_html(len(items), v2a_example_teaser(rows_data), v2a_seo_links=v2a_seo_links)
    v2a_signal_snapshot_html = build_signal_snapshot_html(load_housing_signal_snapshot())
    html = f"""<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{_esc_html(SITE_TITLE)}</title>
<meta name="description" content="{_esc_html(SITE_DESC)}">
<meta name="robots" content="index,follow,max-image-preview:large">
<link rel="canonical" href="{SITE_BASE_URL}/">
<meta property="og:type" content="website">
<meta property="og:site_name" content="{_esc_html(SITE_NAME)}">
<meta property="og:locale" content="ko_KR">
<meta property="og:title" content="{_esc_html(SITE_TITLE)}">
<meta property="og:description" content="{_esc_html(SITE_DESC)}">
<meta property="og:url" content="{SITE_BASE_URL}/">
<meta property="og:image" content="{_esc_html(OG_IMAGE_URL)}">
<meta property="og:image:width" content="{OG_IMAGE_W}">
<meta property="og:image:height" content="{OG_IMAGE_H}">
<meta property="og:image:alt" content="{_esc_html(OG_IMAGE_ALT)}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{_esc_html(SITE_TITLE)}">
<meta name="twitter:description" content="{_esc_html(SITE_DESC)}">
<meta name="twitter:image" content="{_esc_html(OG_IMAGE_URL)}">
{_pwa_head_tags()}<link rel="stylesheet" href="/imjang.css?v={ij_css_ver}">
<style>
  :root {{
    --green: #059669;
    --red: #E11D48;
    --yellow: #D97706;
    --blue: #2563EB;
    --gold: #FBBF24;
    --cyan: #38BDF8;
    --purple: #C084FC;
    --navy: #0B101E;
    --bg: #F3F5F8;
    --card: #FFFFFF;
    --line: #E5E8EB;
    --text: #191F28;
    --muted: #6B7684;
  }}
  * {{ box-sizing: border-box; margin: 0; padding: 0; -webkit-tap-highlight-color: transparent; }}
  html, body {{ width: 100%; overflow-x: hidden; background: var(--bg); color: var(--text); font-family: -apple-system, BlinkMacSystemFont, "Pretendard", "Apple SD Gothic Neo", "Malgun Gothic", sans-serif; font-size: 16px; line-height: 1.45; }}

  /* 상단 고정 브랜드 바 (딥 네이비) */
  .brand-bar {{ background: #070B14; color: #FFFFFF; height: 48px; padding: 0 16px; display: flex; justify-content: space-between; align-items: center; position: sticky; top: 0; z-index: 30; border-bottom: 1px solid rgba(255,255,255,0.08); }}
  .brand-bar .logo {{ font-size: 15px; font-weight: 900; letter-spacing: -0.3px; display: flex; align-items: center; gap: 6px; }}
  .brand-bar .logo-mark {{ width: 23px; height: 23px; border-radius: 6px; display: block; flex: 0 0 auto; box-shadow: 0 0 0 1px rgba(255,255,255,0.10); }}
  .brand-actions {{ display: flex; align-items: center; gap: 10px; }}

  /* PWA 홈 화면 설치 한 줄 배너 (문서 흐름 안에 두어 헤더·탭바와 겹치지 않음) */
  .pwa-install-banner {{ display: none; background: var(--navy); color: #E2E8F0; border-bottom: 1px solid rgba(56,189,248,0.28); padding: 8px 12px; }}
  .pwa-install-banner.show {{ display: block; }}
  .pwa-banner-in {{ max-width: 480px; margin: 0 auto; display: flex; align-items: center; gap: 8px; }}
  .pwa-banner-ico {{ flex: 0 0 auto; width: 26px; height: 26px; border-radius: 7px; display: block; }}
  .pwa-banner-txt {{ flex: 1 1 auto; min-width: 0; font-size: 12.5px; font-weight: 700; color: #E2E8F0; line-height: 1.3; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; word-break: keep-all; }}
  .pwa-banner-btn {{ flex: 0 0 auto; border: none; border-radius: 8px; background: var(--gold); color: #0B101E; font-size: 12px; font-weight: 900; padding: 6px 11px; cursor: pointer; white-space: nowrap; }}
  .pwa-banner-close {{ flex: 0 0 auto; width: 28px; height: 28px; border: none; background: transparent; color: #94A3B8; font-size: 18px; line-height: 1; cursor: pointer; padding: 0; }}
  /* 인앱 브라우저 전용 배너: 앱 이름 + 외부 브라우저 안내(2줄) + 열기/링크 복사 버튼 */
  .pwa-install-banner.is-inapp {{ display: none; padding: 10px 12px; background: linear-gradient(180deg, #0B1324 0%, #070B14 100%); border-bottom: 1px solid rgba(251,191,36,0.32); }}
  .pwa-install-banner.is-inapp.show {{ display: block; }}
  .pwa-install-banner.is-inapp .pwa-banner-in {{ display: none; }}
  .pwa-install-banner.is-inapp .pwa-banner-txt {{ white-space: normal; overflow: visible; text-overflow: clip; }}
  .pwa-inapp-in {{ display: none; max-width: 480px; margin: 0 auto; flex-direction: column; gap: 8px; }}
  .pwa-install-banner.is-inapp .pwa-inapp-in {{ display: flex; }}
  .pwa-inapp-head {{ display: flex; align-items: flex-start; gap: 8px; }}
  .pwa-inapp-copy {{ flex: 1 1 auto; min-width: 0; }}
  .pwa-inapp-title {{ display: block; font-size: 13px; font-weight: 800; color: #FFFFFF; line-height: 1.35; letter-spacing: -0.1px; word-break: keep-all; }}
  .pwa-inapp-sub {{ display: block; margin-top: 2px; font-size: 11.5px; font-weight: 600; color: #A9B8CC; line-height: 1.45; word-break: keep-all; }}
  .pwa-inapp-actions {{ display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }}
  .pwa-inapp-actions .pwa-banner-btn {{ padding: 8px 13px; font-size: 12.5px; }}
  .pwa-banner-btn-ghost {{ background: rgba(255,255,255,0.08); color: #E2E8F0; border: 1px solid rgba(255,255,255,0.22); }}
  body.is-standalone .install-entry, body.is-standalone #pwaInstallBanner {{ display: none !important; }}
  @media (display-mode: standalone) {{ .install-entry, #pwaInstallBanner {{ display: none !important; }} }}

  /* PWA 설치 가이드 모달 (다크 핀테크 톤 · iOS Safari / 인앱 브라우저 / Android) */
  .pwa-guide-backdrop {{ position: fixed; inset: 0; z-index: 60; background: rgba(4, 7, 15, 0.78); -webkit-backdrop-filter: blur(6px); backdrop-filter: blur(6px); display: none; align-items: center; justify-content: center; padding: 16px 14px; }}
  .pwa-guide-backdrop.open {{ display: flex; }}
  .pwa-guide-card {{ width: 100%; max-width: 380px; max-height: calc(100vh - 32px); max-height: calc(100dvh - 32px); overflow-y: auto; -webkit-overflow-scrolling: touch; border-radius: 22px; padding: 16px 18px 18px; color: #F8FAFC; background-color: #0B101E; background-image: radial-gradient(circle at 88% 0%, rgba(56,189,248,0.20), transparent 46%), radial-gradient(circle at 0% 100%, rgba(251,191,36,0.12), transparent 42%); border: 1px solid rgba(56,189,248,0.30); box-shadow: 0 24px 60px rgba(0,0,0,0.55); }}
  .pwa-guide-top {{ display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-bottom: 12px; }}
  .pwa-guide-eyebrow {{ font-size: 10.5px; font-weight: 800; letter-spacing: 0.08em; color: #FBBF24; min-width: 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
  .pwa-guide-close {{ width: 32px; height: 32px; flex: 0 0 auto; border-radius: 50%; border: 1px solid rgba(255,255,255,0.14); background: rgba(255,255,255,0.06); color: #E2E8F0; font-size: 14px; font-weight: 800; line-height: 1; cursor: pointer; padding: 0; }}
  .pwa-guide-app {{ display: flex; align-items: center; gap: 12px; padding: 10px 12px; border-radius: 16px; background: rgba(17,24,39,0.82); border: 1px solid rgba(255,255,255,0.08); margin-bottom: 14px; }}
  .pwa-guide-icon-wrap {{ flex: 0 0 auto; width: 56px; height: 56px; border-radius: 14px; overflow: hidden; display: block; background: #070B14; border: 1px solid rgba(251,191,36,0.35); box-shadow: 0 6px 18px rgba(56,189,248,0.25); }}
  .pwa-guide-icon {{ display: block; width: 100%; height: 100%; object-fit: cover; }}
  .pwa-guide-app-txt {{ min-width: 0; display: flex; flex-direction: column; gap: 2px; }}
  .pwa-guide-name {{ font-size: 16px; font-weight: 900; color: #FFFFFF; letter-spacing: -0.2px; }}
  .pwa-guide-sub {{ font-size: 11.5px; font-weight: 600; color: #94A3B8; word-break: keep-all; }}
  .pwa-guide-title {{ font-size: 19px; font-weight: 900; line-height: 1.3; color: #FFFFFF; letter-spacing: -0.3px; margin-bottom: 10px; word-break: keep-all; }}
  .pwa-guide-notice {{ display: none; margin-bottom: 10px; padding: 10px 12px; border-radius: 12px; background: rgba(251,191,36,0.12); border: 1px solid rgba(251,191,36,0.4); color: #FDE68A; font-size: 12.5px; line-height: 1.5; font-weight: 600; word-break: keep-all; }}
  .pwa-guide-notice.show {{ display: block; }}
  .pwa-guide-steps {{ list-style: none; display: flex; flex-direction: column; gap: 8px; margin: 0 0 14px; padding: 0; }}
  .pwa-step {{ display: flex; align-items: flex-start; gap: 10px; padding: 10px 12px; border-radius: 14px; background: rgba(17,24,39,0.82); border: 1px solid rgba(56,189,248,0.20); }}
  .pwa-step-num {{ flex: 0 0 auto; width: 22px; height: 22px; border-radius: 50%; background: linear-gradient(135deg, #FBBF24, #F59E0B); color: #0B101E; font-size: 12px; font-weight: 900; display: flex; align-items: center; justify-content: center; margin-top: 1px; }}
  .pwa-step-body {{ flex: 1 1 auto; min-width: 0; display: block; }}
  .pwa-step-title {{ display: block; font-size: 14px; font-weight: 800; color: #F8FAFC; line-height: 1.35; word-break: keep-all; }}
  .pwa-step-desc {{ display: block; font-size: 12px; font-weight: 500; color: #94A3B8; line-height: 1.45; margin-top: 2px; word-break: keep-all; }}
  .pwa-step-ico {{ flex: 0 0 auto; width: 30px; height: 30px; border-radius: 9px; background: rgba(56,189,248,0.12); border: 1px solid rgba(56,189,248,0.32); color: #38BDF8; display: flex; align-items: center; justify-content: center; }}
  .pwa-step-ico svg {{ width: 17px; height: 17px; stroke: currentColor; fill: none; stroke-width: 1.9; stroke-linecap: round; stroke-linejoin: round; display: block; }}
  .pwa-guide-actions {{ display: flex; flex-direction: column; gap: 8px; margin: 0 0 10px; }}
  .pwa-guide-actions:empty {{ display: none; }}
  .pwa-guide-action {{ width: 100%; height: 46px; border: none; border-radius: 14px; background: var(--gold); color: #0B101E; font-size: 14.5px; font-weight: 900; cursor: pointer; }}
  .pwa-guide-action.secondary {{ background: rgba(56,189,248,0.14); color: #7DD3FC; border: 1px solid rgba(56,189,248,0.45); }}
  .pwa-guide-actions:not(:empty) + .pwa-guide-confirm {{ height: 42px; background: rgba(255,255,255,0.08); color: #CBD5E1; border: 1px solid rgba(255,255,255,0.16); font-size: 13.5px; }}
  .pwa-guide-confirm {{ width: 100%; height: 48px; border: none; border-radius: 14px; background: var(--gold); color: #0B101E; font-size: 15.5px; font-weight: 900; cursor: pointer; }}
  .pwa-guide-foot {{ margin-top: 8px; text-align: center; font-size: 11px; color: #64748B; font-weight: 600; word-break: keep-all; }}
  body.pwa-guide-open {{ overflow: hidden; }}
  body.is-standalone #installModal {{ display: none !important; }}
  @media (display-mode: standalone) {{ #installModal {{ display: none !important; }} }}
  .top-search-btn {{ background: rgba(255,255,255,0.1); border: 1px solid rgba(255,255,255,0.15); color: #F8FAFC; font-size: 12.5px; font-weight: 700; padding: 5px 10px; border-radius: 8px; cursor: pointer; }}
  .tg-link {{ color: var(--gold); text-decoration: none; font-size: 12.5px; font-weight: 800; }}

  /* 상단 프리미엄 다크 리서치 콘솔 (첨부 32471.jpg 감성) */
  .dark-hero {{
    background-color: var(--navy);
    background-image:
      radial-gradient(circle at 85% 15%, rgba(168,85,247,0.18), transparent 45%),
      radial-gradient(circle at 15% 25%, rgba(56,189,248,0.15), transparent 45%),
      linear-gradient(rgba(255,255,255,0.025) 1px, transparent 1px),
      linear-gradient(90deg, rgba(255,255,255,0.025) 1px, transparent 1px);
    background-size: 100% 100%, 100% 100%, 26px 26px, 26px 26px;
    padding: 16px 16px 20px;
    color: #FFFFFF;
  }}
  .hero-in {{ max-width: 480px; margin: 0 auto; }}
  .hero-eyebrow {{ font-size: 11px; font-weight: 800; color: var(--gold); letter-spacing: 0.6px; margin-bottom: 6px; }}
  .dark-hero .hero-h {{ font-size: 23px; font-weight: 900; letter-spacing: -0.6px; color: #FFFFFF; line-height: 1.25; }}
  .dark-hero .hero-h span {{ background: linear-gradient(90deg, #38BDF8, #C084FC); -webkit-background-clip: text; -webkit-text-fill-color: transparent; }}
  .dark-hero .sub-line {{ font-size: 12.5px; color: #94A3B8; margin-top: 4px; margin-bottom: 14px; }}
  /* 첫 화면 대표 조건 프리셋: 다크 글래스 프레임 + 샴페인 골드 헤어라인 */
  .preset-box {{ position: relative; margin: 0 0 12px; padding: 10px 9px 9px; border-radius: 16px; border: 1px solid rgba(212,175,55,0.28); background: linear-gradient(180deg, rgba(19,26,45,0.72) 0%, rgba(9,14,27,0.82) 100%); box-shadow: 0 10px 26px rgba(3,7,18,0.34), 0 0 22px rgba(212,175,55,0.06), inset 0 1px 0 rgba(255,240,200,0.14); -webkit-backdrop-filter: blur(10px); backdrop-filter: blur(10px); overflow: hidden; }}
  .preset-box::before {{ content: ""; position: absolute; top: 0; left: 18px; right: 18px; height: 1px; background: linear-gradient(90deg, rgba(212,175,55,0) 0%, rgba(246,223,160,0.55) 50%, rgba(212,175,55,0) 100%); pointer-events: none; }}
  .preset-box::after {{ content: ""; position: absolute; top: -36px; left: 50%; width: 62%; height: 72px; transform: translateX(-50%); background: radial-gradient(ellipse at center, rgba(232,197,106,0.14) 0%, rgba(232,197,106,0) 70%); pointer-events: none; }}
  .preset-head {{ position: relative; z-index: 1; display: flex; align-items: baseline; justify-content: space-between; gap: 8px; margin-bottom: 8px; padding: 0 3px; }}
  .preset-title {{ font-size: 12px; font-weight: 800; color: #F3E6C4; letter-spacing: -0.1px; }}
  .preset-hint {{ font-size: 10.5px; font-weight: 600; color: #93A0B5; }}
  /* cash·inc 없는 share·tax 유입: 첫 화면에서 "내 조건 10초 비교하기" 안내와 대표 프리셋을 먼저 보여 준다 */
  .landing-guide {{ display: none; position: relative; z-index: 1; margin: 0 0 9px; padding: 9px 10px 10px; border-radius: 12px; border: 1px solid rgba(232,197,106,0.46); background: linear-gradient(135deg, rgba(232,197,106,0.17) 0%, rgba(255,255,255,0.035) 52%, rgba(56,189,248,0.07) 100%); box-shadow: inset 0 1px 0 rgba(255,244,214,0.20), 0 4px 14px rgba(3,7,18,0.24); }}
  .landing-guide.show {{ display: block; }}
  .landing-guide:focus {{ outline: none; }}
  .lg-row {{ display: flex; align-items: center; justify-content: space-between; gap: 8px; }}
  .lg-title {{ min-width: 0; font-size: 13px; font-weight: 900; color: #FFE9B0; letter-spacing: -0.2px; line-height: 1.3; }}
  .lg-cta {{ flex: 0 0 auto; min-height: 36px; padding: 0 11px; border-radius: 9px; border: 1px solid rgba(255,240,205,0.82); background: linear-gradient(135deg, #F8E8BC 0%, #E8CA7C 48%, #D0A651 100%); color: #101A2E; font-family: inherit; font-size: 11.5px; font-weight: 900; letter-spacing: -0.1px; cursor: pointer; white-space: nowrap; box-shadow: 0 3px 10px rgba(208,166,81,0.26), inset 0 1px 0 rgba(255,255,255,0.55); -webkit-tap-highlight-color: transparent; }}
  .lg-cta:active {{ transform: scale(0.98); }}
  .lg-desc {{ margin-top: 5px; font-size: 11px; font-weight: 600; color: #C7D2E2; line-height: 1.45; word-break: keep-all; }}
  .lg-desc b {{ color: #F6DFA0; font-weight: 800; }}
  .lg-example {{ margin-top: 4px; color: #F6DFA0; }}
  .preset-chips {{ position: relative; z-index: 1; display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 7px; }}
  .preset-chip {{ position: relative; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 1px; min-height: 62px; padding: 9px 6px 8px; border-radius: 12px; border: 1px solid rgba(212,175,55,0.28); background: linear-gradient(180deg, rgba(255,255,255,0.075) 0%, rgba(255,255,255,0.022) 46%, rgba(255,255,255,0.012) 100%); color: #E2E8F0; cursor: pointer; font-family: inherit; line-height: 1.2; white-space: nowrap; -webkit-tap-highlight-color: transparent; box-shadow: inset 0 1px 0 rgba(255,244,214,0.16), 0 1px 0 rgba(0,0,0,0.25); transition: border-color .15s ease, background .15s ease, transform .12s ease, box-shadow .15s ease; }}
  .preset-chip .pc-tag {{ display: inline-flex; align-items: center; gap: 3.5px; margin-bottom: 3px; font-size: 9.5px; font-weight: 700; letter-spacing: 0.2px; color: #E4C982; line-height: 1.15; }}
  .preset-chip .pc-tag::before {{ content: ""; flex: 0 0 auto; width: 3px; height: 3px; border-radius: 50%; background: #D4AF37; box-shadow: 0 0 4px rgba(212,175,55,0.8); }}
  .preset-chip .pc-main {{ font-size: 14px; font-weight: 800; color: #FFFFFF; letter-spacing: -0.25px; }}
  .preset-chip .pc-sub {{ font-size: 11.5px; font-weight: 600; color: #9FB0C7; letter-spacing: -0.1px; }}
  .preset-chip:active {{ transform: scale(0.98); }}
  .preset-chip.active {{ border-color: rgba(255,240,205,0.85); background: linear-gradient(135deg, #F8E8BC 0%, #E8CA7C 48%, #D0A651 100%); box-shadow: 0 4px 16px rgba(212,175,55,0.30), inset 0 1px 0 rgba(255,255,255,0.55), inset 0 -1px 0 rgba(120,85,20,0.28); }}
  .preset-chip.active .pc-tag {{ color: #6A4C12; }}
  .preset-chip.active .pc-tag::before {{ background: #5C3F0C; box-shadow: none; }}
  .preset-chip.active .pc-main {{ color: #101A2E; }}
  .preset-chip.active .pc-sub {{ color: #3E3218; }}
  @media (hover: hover) {{
    .preset-chip:hover {{ border-color: rgba(232,197,106,0.55); }}
  }}
  /* 6억~20억 가로 스크롤 칩: 2×2 대표 조건 아래 조용한 한 줄 보조 스트립 */
  .preset-more-row {{ position: relative; z-index: 1; display: flex; align-items: center; gap: 7px; margin-top: 7px; min-width: 0; }}
  .pm-label {{ flex: 0 0 auto; font-size: 10px; font-weight: 700; color: #8D9BB0; letter-spacing: -0.1px; white-space: nowrap; }}
  .preset-more-scroll {{ flex: 1 1 auto; min-width: 0; display: flex; flex-wrap: nowrap; align-items: center; gap: 5px; overflow-x: auto; -webkit-overflow-scrolling: touch; scrollbar-width: none; -ms-overflow-style: none; padding: 1px 1px 1px 0; }}
  .preset-more-scroll::-webkit-scrollbar {{ display: none; }}
  .preset-more-chip {{ flex: 0 0 auto; min-height: 34px; padding: 0 11px; border-radius: 999px; border: 1px solid rgba(148,163,184,0.26); background: rgba(11,16,30,0.62); color: #B6C2D4; font-family: inherit; font-size: 11.5px; font-weight: 700; letter-spacing: -0.1px; line-height: 1; white-space: nowrap; cursor: pointer; -webkit-tap-highlight-color: transparent; box-shadow: inset 0 1px 0 rgba(255,255,255,0.05); transition: border-color .15s ease, background .15s ease, color .15s ease, transform .12s ease; }}
  .preset-more-chip:active {{ transform: scale(0.97); }}
  .preset-more-chip.active {{ border-color: rgba(255,240,205,0.82); background: linear-gradient(135deg, #F8E8BC 0%, #E8CA7C 48%, #D0A651 100%); color: #101A2E; font-weight: 900; box-shadow: 0 3px 12px rgba(212,175,55,0.26), inset 0 1px 0 rgba(255,255,255,0.55); }}
  @media (hover: hover) {{
    .preset-more-chip:hover {{ border-color: rgba(148,163,184,0.48); color: #D7E0EC; }}
  }}
  /* 크리스마스 시즌 테마: KST 2026-12-01 ~ 12-25 23:59:59 한정 (JS가 body.xmas-season 부여, 12/26 자동 해제) */
  .dark-hero {{ position: relative; overflow: hidden; }}
  .hero-in {{ position: relative; z-index: 1; }}
  .xmas-badge, .xmas-badge-row, .xmas-snow, .xmas-ornament {{ display: none; }}
  /* 상단 브랜드 바: 샴페인 골드 로고 점 + 루비↔에메랄드 연말 헤어라인 */
  body.xmas-season .brand-bar {{ background: linear-gradient(90deg, rgba(165,29,29,0.34) 0%, rgba(246,223,160,0.10) 42%, rgba(246,223,160,0.10) 58%, rgba(5,150,105,0.30) 100%), linear-gradient(180deg, #0B1120 0%, #0A0F1C 100%); border-bottom-color: transparent; box-shadow: 0 1px 0 rgba(232,197,106,0.24), 0 6px 18px rgba(0,0,0,0.35); }}
  body.xmas-season .brand-bar::after {{ content: ""; position: absolute; left: 0; right: 0; bottom: -1px; height: 1px; background: linear-gradient(90deg, rgba(190,24,60,0.80) 0%, rgba(246,223,160,0.92) 30%, rgba(255,244,210,0.96) 50%, rgba(246,223,160,0.92) 70%, rgba(16,185,129,0.65) 100%); pointer-events: none; }}
  body.xmas-season .brand-bar .logo-mark {{ box-shadow: 0 0 0 1px rgba(246,223,160,0.70), 0 0 8px rgba(246,223,160,0.50); }}
  /* 히어로: 샴페인 골드 + 은은한 루비/에메랄드 연말 오로라 */
  body.xmas-season .dark-hero {{
    background-color: #081020;
    background-image:
      radial-gradient(ellipse 74% 40% at 50% -8%, rgba(246,223,160,0.30), transparent 64%),
      radial-gradient(ellipse 54% 44% at 2% 2%, rgba(190,24,60,0.42), transparent 68%),
      radial-gradient(ellipse 54% 44% at 98% 4%, rgba(5,150,105,0.38), transparent 68%),
      radial-gradient(ellipse 86% 24% at 50% 104%, rgba(232,197,106,0.10), transparent 72%),
      linear-gradient(rgba(255,255,255,0.02) 1px, transparent 1px),
      linear-gradient(90deg, rgba(255,255,255,0.02) 1px, transparent 1px);
    background-size: 100% 100%, 100% 100%, 100% 100%, 100% 100%, 26px 26px, 26px 26px;
    border-bottom: 1px solid rgba(232,197,106,0.36);
    box-shadow: inset 0 1px 0 rgba(246,223,160,0.20);
    padding-top: 18px;
  }}
  /* 장식 레이어: 전부 pointer-events: none (클릭·스크롤 방해 없음) */
  body.xmas-season .xmas-ornament {{ display: block; position: absolute; top: 0; height: 64px; pointer-events: none; z-index: 0; }}
  body.xmas-season .xmas-ornament-l {{ left: 0; width: 22px; }}
  body.xmas-season .xmas-ornament-r {{ right: 0; width: 46px; }}
  body.xmas-season .xmas-snow {{ display: block; position: absolute; top: 0; left: 0; right: 0; height: 150px; overflow: hidden; pointer-events: none; z-index: 0; -webkit-mask-image: linear-gradient(180deg, rgba(0,0,0,1) 0%, rgba(0,0,0,1) 74%, rgba(0,0,0,0) 100%); mask-image: linear-gradient(180deg, rgba(0,0,0,1) 0%, rgba(0,0,0,1) 74%, rgba(0,0,0,0) 100%); }}
  body.xmas-season .xmas-snow .xs {{ position: absolute; top: var(--t, 12%); left: var(--l, 10%); width: var(--s, 3px); height: var(--s, 3px); border-radius: 50%; background: radial-gradient(circle at 35% 30%, #FFFFFF 0%, rgba(255,246,220,0.95) 42%, rgba(246,223,160,0.30) 72%, rgba(246,223,160,0) 100%); box-shadow: 0 0 7px rgba(255,244,212,0.75), 0 0 2px rgba(255,255,255,0.65); opacity: var(--o, 0.6); animation: xmas-fall var(--d, 8s) linear var(--dl, 0s) infinite; will-change: top, transform; }}
  body.xmas-season .xmas-snow .xs.xgold {{ background: radial-gradient(circle at 35% 30%, #FFF9E3 0%, #F8DC90 46%, rgba(232,197,106,0.28) 74%, rgba(232,197,106,0) 100%); box-shadow: 0 0 9px rgba(250,224,150,0.90), 0 0 3px rgba(255,246,214,0.75); }}
  @keyframes xmas-fall {{
    0% {{ top: -5%; transform: translateX(0); opacity: 0; }}
    8% {{ opacity: var(--o, 0.65); }}
    50% {{ transform: translateX(var(--sw, 10px)); }}
    92% {{ opacity: var(--o, 0.65); }}
    100% {{ top: 104%; transform: translateX(0); opacity: 0; }}
  }}
  @keyframes xmas-twinkle {{ 0%, 100% {{ opacity: 0.55; }} 50% {{ opacity: 1; }} }}
  body.xmas-season .xmas-ornament .tw {{ animation: xmas-twinkle 6.5s ease-in-out infinite; }}
  body.xmas-season .xmas-ornament .tw-b {{ animation-duration: 8.5s; animation-delay: -2.8s; }}
  /* 아이브로우 + 선명한 홀리데이 배지 (루비 그라데이션 + 샴페인 골드 테두리) */
  body.xmas-season .hero-eyebrow-xmas {{ display: flex; align-items: center; margin-bottom: 7px; }}
  body.xmas-season .hero-eyebrow-xmas .hero-eyebrow-kr {{ font-size: 10.5px; letter-spacing: 0.35px; color: #F3DA96; }}
  body.xmas-season .xmas-badge-row {{ display: flex; align-items: center; margin-bottom: 9px; }}
  body.xmas-season .xmas-badge {{ display: inline-flex; align-items: center; gap: 5px; height: 27px; padding: 0 12px 0 8px; border-radius: 999px; border: 1.3px solid transparent; background: linear-gradient(135deg, #A51D1D 0%, #7F1D1D 55%, #5A1014 100%) padding-box, linear-gradient(135deg, #FFF3C8 0%, #EBCB76 26%, #B07C22 48%, #F6DC94 70%, #FFF7DC 100%) border-box; box-shadow: 0 0 16px rgba(246,223,160,0.34), 0 4px 12px rgba(0,0,0,0.42), inset 0 1px 0 rgba(255,240,200,0.32), inset 0 -7px 10px rgba(0,0,0,0.20); color: #FFEDB8; font-size: 11.5px; font-weight: 900; letter-spacing: 0.6px; line-height: 1; white-space: nowrap; text-shadow: 0 1px 0 rgba(70,10,10,0.60); }}
  body.xmas-season .xmas-badge svg {{ width: 14px; height: 16px; display: block; flex: 0 0 auto; filter: drop-shadow(0 0 3px rgba(255,226,142,0.70)); }}
  /* 제목 가독성 100%: 흰색 제목 + 샴페인 골드 포인트 */
  body.xmas-season .dark-hero .hero-h {{ text-shadow: 0 2px 14px rgba(0,0,0,0.45); }}
  body.xmas-season .dark-hero .hero-h span {{ background: linear-gradient(90deg, #FFF0C2 0%, #F8D577 48%, #EFB94E 100%); -webkit-background-clip: text; background-clip: text; -webkit-text-fill-color: transparent; }}
  body.xmas-season .dark-hero .sub-line {{ color: #D9CFB8; }}
  /* 리서치 콘솔(01~06): 샴페인 골드 상단 라인 글로우로 선물 상자 느낌 */
  body.xmas-season .step-card {{ position: relative; border-color: rgba(232,197,106,0.36); background: linear-gradient(180deg, rgba(21,24,40,0.92) 0%, rgba(11,16,30,0.88) 100%); box-shadow: 0 0 0 1px rgba(246,223,160,0.06), 0 14px 34px rgba(0,0,0,0.40), inset 0 1px 0 rgba(255,238,190,0.16); }}
  body.xmas-season .step-card::before {{ content: ""; position: absolute; top: -1px; left: 16px; right: 16px; height: 2px; border-radius: 2px; background: linear-gradient(90deg, rgba(246,223,160,0) 0%, #F6DFA0 18%, #FFF6D6 50%, #E8C56A 82%, rgba(232,197,106,0) 100%); box-shadow: 0 0 12px rgba(246,223,160,0.65); pointer-events: none; }}
  body.xmas-season .step-num {{ background: linear-gradient(135deg, #A51D1D, #7F1D1D); color: #FFE9B0; border-color: rgba(246,223,160,0.62); box-shadow: 0 0 8px rgba(153,27,27,0.45); }}
  body.xmas-season .seg-btn.active {{ border-color: rgba(246,223,160,0.72); background: linear-gradient(180deg, rgba(246,223,160,0.20), rgba(232,197,106,0.08)); color: #FFF8E7; box-shadow: 0 0 14px rgba(232,197,106,0.20), inset 0 1px 0 rgba(255,240,200,0.22); }}
  body.xmas-season .reg-btn.active, body.xmas-season .bud-btn.active {{ background: linear-gradient(135deg, #FBE7AC 0%, #E8C56A 100%); border-color: #FBE7AC; color: #241707; box-shadow: 0 2px 10px rgba(232,197,106,0.28); }}
  body.xmas-season .preset-box {{ border-color: rgba(232,197,106,0.36); box-shadow: 0 10px 26px rgba(0,0,0,0.40), 0 0 24px rgba(232,197,106,0.10), inset 0 1px 0 rgba(255,238,190,0.18); }}
  body.xmas-season .landing-guide {{ border-color: rgba(246,223,160,0.60); }}
  body.xmas-season .preset-chip.active {{ background: linear-gradient(135deg, #F9E9BE 0%, #EACD7E 48%, #D2A853 100%); border-color: rgba(255,244,214,0.90); box-shadow: 0 4px 16px rgba(232,197,106,0.30), inset 0 1px 0 rgba(255,255,255,0.55); }}
  body.xmas-season .preset-chip.active .pc-tag {{ color: #6A4C12; }}
  body.xmas-season .preset-chip.active .pc-main {{ color: #101A2E; }}
  body.xmas-season .preset-chip.active .pc-sub {{ color: #3E3218; }}
  @media (prefers-reduced-motion: reduce) {{
    body.xmas-season .xmas-snow .xs {{ animation: none; top: var(--t, 12%); opacity: var(--o, 0.6); }}
    body.xmas-season .xmas-ornament .tw {{ animation: none; }}
  }}
  /* 2027 정미년 새해 스킨: KST 2026-12-26 ~ 2027-01-07 23:59:59 한정 (JS가 body.ny2027-season 부여, 1/8 자동 해제 · ?ny2027=1 미리보기) */
  .ny2027-badge-row, .ny2027-sub-line {{ display: none; }}
  body.ny2027-season .ny2027-badge-row {{ display: flex; align-items: center; margin: 1px 0 6px; }}
  .ny2027-badge {{ display: inline-flex; align-items: center; gap: 7px; height: 29px; padding: 0 13px 0 8px; border-radius: 999px; border: 1px solid transparent; background: linear-gradient(180deg, rgba(56,22,15,0.94) 0%, rgba(30,13,10,0.94) 100%) padding-box, linear-gradient(135deg, #EE9476 0%, #D46A4E 38%, #8F3A27 100%) border-box; box-shadow: 0 6px 16px rgba(0,0,0,0.38), inset 0 1px 0 rgba(255,208,186,0.22); color: #FFE4D5; font-size: 11.5px; font-weight: 800; letter-spacing: -0.15px; line-height: 1; white-space: nowrap; }}
  .ny2027-badge .ny-ram {{ width: 18px; height: 18px; flex: 0 0 auto; display: block; color: #E27856; }}
  .ny2027-badge b {{ font-family: Georgia, "Times New Roman", "Noto Serif CJK KR", serif; font-weight: 700; font-size: 13px; letter-spacing: 0.2px; color: #FFD3B8; margin-right: -1px; }}
  .ny-kicker {{ display: inline-flex; align-items: center; gap: 7px; margin-left: 10px; color: rgba(240,170,138,0.82); font-size: 10.5px; font-weight: 800; letter-spacing: 1.4px; line-height: 1; white-space: nowrap; }}
  .ny-kicker::before {{ content: ""; width: 16px; height: 1px; background: linear-gradient(90deg, rgba(212,106,78,0.25), rgba(212,106,78,0.9)); }}
  body.ny2027-season #viewFilter > .sub-line {{ display: none; }}
  body.ny2027-season #viewFilter > .ny2027-sub-line {{ display: block; margin-bottom: 8px; color: #A9B6C9; }}
  .ny2027-sub-line .ny-em {{ font-style: normal; font-weight: 800; color: #F6B79C; }}
  body.ny2027-season .hero-eyebrow {{ margin-bottom: 4px; }}
  body.ny2027-season .dark-hero {{ padding-top: 12px; }}
  body.ny2027-season .preset-box {{ margin-bottom: 8px; }}
  body.ny2027-season #listSection {{ padding-top: 7px; }}
  body.ny2027-season .lg-cta {{ border-color: rgba(255,226,212,0.78); background: linear-gradient(135deg, #B85137 0%, #A3422A 52%, #8A331E 100%); color: #FFF7F0; box-shadow: 0 4px 14px rgba(200,90,63,0.40), inset 0 1px 0 rgba(255,223,206,0.38); text-shadow: 0 1px 0 rgba(70,20,10,0.35); }}
  body.ny2027-season .landing-guide {{ border-color: rgba(226,150,120,0.46); background: linear-gradient(135deg, rgba(212,106,78,0.18) 0%, rgba(255,255,255,0.035) 52%, rgba(232,197,106,0.07) 100%); }}
  body.ny2027-season .landing-guide .lg-desc b {{ color: #F7D6B4; }}
  body.ny2027-season .landing-guide .lg-example {{ color: #F2C3A6; }}
  /* 2027 성적표 카드 새해 에디션: 시즌 활성 시 JS가 포일·그레인·램 워터마크·스탬프 배지를 출력한다 */
  .fc-ny-top {{ display: flex; align-items: center; justify-content: space-between; margin-bottom: 9px; }}
  .fc-ny-badge {{ display: inline-flex; align-items: center; height: 20px; padding: 0 8px; border-radius: 4px; background: linear-gradient(135deg, #BC543A 0%, #A3422A 55%, #88321D 100%); color: #FFFFFF; font-size: 9.5px; font-weight: 900; letter-spacing: 1.3px; line-height: 1; text-transform: uppercase; box-shadow: 0 2px 8px rgba(0,0,0,0.35), inset 0 1px 0 rgba(255,222,204,0.40); white-space: nowrap; }}
  .fc-ny-ram {{ position: absolute; right: -16px; bottom: -14px; width: 140px; height: 140px; z-index: 0; pointer-events: none; color: var(--fc-mid); opacity: 0.15; }}
  .fc-ny-ram svg {{ width: 100%; height: 100%; display: block; }}
  .fc-ny-grain {{ position: absolute; inset: 0; z-index: 0; pointer-events: none; background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='140' height='140'%3E%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='.85' numOctaves='2' stitchTiles='stitch'/%3E%3CfeColorMatrix type='saturate' values='0'/%3E%3C/filter%3E%3Crect width='140' height='140' filter='url(%23n)' opacity='.6'/%3E%3C/svg%3E"); background-size: 140px 140px; mix-blend-mode: soft-light; opacity: 0.62; }}
  .fc-ny-foil {{ position: absolute; top: 0; left: 0; right: 0; height: 3px; z-index: 2; pointer-events: none; background: linear-gradient(90deg, rgba(200,90,63,0) 0%, #C85A3F 14%, #F0B48A 42%, var(--fc-hi) 55%, #D88A62 70%, #C85A3F 88%, rgba(200,90,63,0) 100%); opacity: 0.9; }}
  body.ny2027-season .flex-card {{ box-shadow: 0 18px 40px rgba(6,10,20,0.32), 0 0 0 1px rgba(212,106,78,0.16), inset 0 0 0 4px rgba(0,0,0,0.30), inset 0 0 0 5px var(--fc-line-soft), inset 0 1px 0 rgba(255,255,255,0.16); }}
  body.ny2027-season .fc-title {{ font-size: 36px; letter-spacing: -1.4px; }}
  @media (max-width: 360px) {{ body.ny2027-season .fc-title {{ font-size: 31px; }} }}
  .hero-title-wrap {{ position: relative; }}

  /* 01~04단계 프리미엄 다크 카드 */
  .step-card {{ background: rgba(15, 23, 42, 0.78); border: 1px solid rgba(56,189,248,0.28); border-radius: 18px; padding: 15px; backdrop-filter: blur(8px); }}
  .step-block {{ margin-bottom: 13px; }}
  .step-block:last-child {{ margin-bottom: 0; }}
  .step-lbl {{ font-size: 12px; font-weight: 800; color: #CBD5E1; margin-bottom: 7px; display: flex; align-items: center; gap: 6px; }}
  .step-num {{ background: rgba(251,191,36,0.16); color: var(--gold); border: 1px solid rgba(251,191,36,0.4); font-size: 11px; font-weight: 900; padding: 1px 6px; border-radius: 5px; }}

  .seg-2 {{ display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }}
  .seg-btn {{ height: 40px; border: 1px solid rgba(255,255,255,0.14); border-radius: 10px; background: rgba(255,255,255,0.04); color: #CBD5E1; font-size: 13.5px; font-weight: 800; cursor: pointer; }}
  .seg-btn.active {{ border-color: var(--cyan); background: rgba(56,189,248,0.16); color: #FFFFFF; box-shadow: 0 0 12px rgba(56,189,248,0.18); }}

  .pill-grid-5 {{ display: grid; grid-template-columns: repeat(5, 1fr); gap: 6px; }}
  .reg-btn {{ height: 35px; border: 1px solid rgba(255,255,255,0.12); border-radius: 9px; background: rgba(255,255,255,0.04); color: #CBD5E1; font-size: 12.5px; font-weight: 700; cursor: pointer; }}
  .reg-btn.active {{ background: var(--purple); color: #0B101E; border-color: var(--purple); font-weight: 900; }}
  .reg-sgg {{ margin-top: 8px; padding: 9px 10px 10px; border: 1px solid rgba(255,255,255,0.10); border-radius: 12px; background: rgba(255,255,255,0.03); }}
  .reg-sgg[hidden] {{ display: none !important; }}
  .reg-sgg-head {{ display: flex; align-items: center; gap: 6px; flex-wrap: wrap; margin-bottom: 7px; }}
  .reg-sgg-lbl {{ font-size: 11.5px; font-weight: 800; color: #E2E8F0; }}
  .reg-sgg-hint {{ font-size: 10px; font-weight: 600; color: #94A3B8; }}
  .reg-sgg-clear {{ margin-left: auto; height: 26px; padding: 0 9px; border-radius: 999px; border: 1px solid rgba(251,191,36,0.4); background: rgba(251,191,36,0.10); color: #FBBF24; font-family: inherit; font-size: 10.5px; font-weight: 800; cursor: pointer; }}
  .reg-sgg-clear[hidden] {{ display: none; }}
  .reg-sgg-chips {{ display: flex; flex-wrap: wrap; gap: 5px; max-height: 148px; overflow-y: auto; -webkit-overflow-scrolling: touch; padding-right: 2px; }}
  .sgg-chip {{ flex: 0 0 auto; height: 30px; padding: 0 9px; border-radius: 999px; border: 1px solid rgba(255,255,255,0.14); background: rgba(255,255,255,0.04); color: #CBD5E1; font-family: inherit; font-size: 11.5px; font-weight: 700; letter-spacing: -0.2px; cursor: pointer; white-space: nowrap; }}
  .sgg-chip b {{ font-weight: 800; font-size: 10px; color: #94A3B8; margin-left: 2px; }}
  .sgg-chip.on {{ border-color: var(--gold); background: var(--gold); color: #0B101E; font-weight: 900; }}
  .sgg-chip.on b {{ color: #3B2E07; }}
  .reg-sgg-sum {{ margin-top: 6px; font-size: 10.5px; font-weight: 700; color: #FBBF24; word-break: keep-all; line-height: 1.4; }}
  .reg-sgg-sum:empty {{ display: none; }}

  .pill-grid-3 {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 6px; }}
  .bud-btn {{ height: 37px; border: 1px solid rgba(255,255,255,0.12); border-radius: 9px; background: rgba(255,255,255,0.04); color: #E2E8F0; font-size: 12.5px; font-weight: 800; cursor: pointer; white-space: nowrap; padding: 0 2px; letter-spacing: -0.3px; }}
  .bud-btn.active {{ background: var(--gold); color: #0B101E; border-color: var(--gold); font-weight: 900; }}
  .loan-first-row {{ display: flex; margin-top: 6px; }}
  .first-home-btn {{ flex: 1 1 100%; width: 100%; padding: 0 8px; border-color: rgba(212,175,55,0.34); background: rgba(212,175,55,0.07); color: #F3E7C8; }}
  .first-home-btn.active {{ background: linear-gradient(135deg, #FBE7AC 0%, #E8C56A 100%); border-color: #FBE7AC; color: #241707; }}
  .loan-hint {{ margin-top: 7px; font-size: 10.5px; font-weight: 600; color: #94A3B8; line-height: 1.5; word-break: keep-all; }}
  .sh-loan-note {{ margin: -2px 0 9px; font-size: 11px; font-weight: 700; color: #FBBF24; line-height: 1.5; word-break: keep-all; }}

  .custom-cash-wrap {{ display: none; margin-top: 10px; padding: 12px; background: rgba(7,11,20,0.85); border: 1px solid rgba(251,191,36,0.35); border-radius: 12px; }}
  .cc-top {{ display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px; }}
  .cc-human {{ font-size: 17px; font-weight: 900; color: var(--gold); }}
  .cc-input {{ display: flex; align-items: center; gap: 4px; background: #111827; border: 1px solid #334155; border-radius: 8px; padding: 4px 8px; }}
  .cc-input input {{ width: 76px; border: none; outline: none; font-size: 16px; font-weight: 800; text-align: right; background: transparent; color: #FFFFFF; }}
  .custom-cash-wrap input[type="range"] {{ width: 100%; accent-color: var(--gold); }}

  .goal-btn {{ height: 37px; border: 1px solid rgba(255,255,255,0.12); border-radius: 9px; background: rgba(255,255,255,0.04); color: #CBD5E1; font-size: 12.5px; font-weight: 800; cursor: pointer; }}
  .goal-btn.active {{ border-color: #34D399; background: rgba(52,211,153,0.16); color: #34D399; }}

  /* 별도 검색 화면 (다크 카드) */
  .search-card {{ background: rgba(15, 23, 42, 0.85); border: 1px solid rgba(56,189,248,0.35); border-radius: 18px; padding: 16px; }}
  .search-card input {{ width: 100%; height: 46px; padding: 0 14px; border: 1.5px solid var(--cyan); border-radius: 12px; font-size: 16px; outline: none; margin-bottom: 10px; background: #070B14; color: #FFFFFF; }}
  .search-card input::placeholder {{ color: #64748B; }}
  .quick-tags {{ display: flex; gap: 6px; flex-wrap: wrap; }}
  .q-tag {{ border: 1px solid rgba(255,255,255,0.12); background: rgba(255,255,255,0.06); color: #E2E8F0; font-size: 13px; font-weight: 700; padding: 6px 11px; border-radius: 8px; cursor: pointer; }}

  /* 하단 결과 목록 영역 */
  .container {{ max-width: 480px; margin: 0 auto; padding: 14px 16px 84px; }}
  #listSection, #filterPanel, #filterSummaryBar {{ scroll-margin-top: 56px; }}
  .flex-card:focus {{ outline: none; }}
  .new-open-banner {{ display: none; background: rgba(15,23,42,0.94); border: 1px solid rgba(251,191,36,0.45); border-radius: 18px; padding: 16px; margin-bottom: 12px; color: #FFFFFF; box-shadow: 0 8px 24px rgba(15,23,42,0.18); }}
  .no-eyebrow {{ display: inline-block; font-size: 11px; font-weight: 900; letter-spacing: 0.6px; color: var(--gold); border: 1px solid rgba(251,191,36,0.45); background: rgba(251,191,36,0.12); border-radius: 999px; padding: 3px 10px; margin-bottom: 10px; }}
  .no-title {{ display: block; font-size: 16.5px; font-weight: 900; line-height: 1.4; letter-spacing: -0.3px; word-break: keep-all; }}
  .no-desc {{ display: block; font-size: 13px; font-weight: 600; color: #CBD5E1; line-height: 1.55; margin-top: 6px; word-break: keep-all; }}
  .no-list {{ display: flex; flex-direction: column; gap: 8px; margin-top: 12px; }}
  .no-item {{ display: block; width: 100%; text-align: left; font-family: inherit; cursor: pointer; background: rgba(255,255,255,0.06); border: 1px solid rgba(255,255,255,0.10); border-radius: 12px; padding: 10px 12px; font-size: 13px; font-weight: 700; line-height: 1.5; color: #E2E8F0; word-break: keep-all; }}
  .no-item-top {{ display: flex; align-items: center; gap: 6px; min-width: 0; }}
  .no-kind {{ flex: 0 0 auto; display: inline-block; font-size: 10.5px; font-weight: 900; padding: 1px 6px; border-radius: 5px; line-height: 1.5; }}
  .no-kind.new {{ background: rgba(52,211,153,0.14); border: 1px solid rgba(52,211,153,0.42); color: #6EE7B7; }}
  .no-kind.drop {{ background: rgba(56,189,248,0.14); border: 1px solid rgba(56,189,248,0.42); color: #7DD3FC; }}
  .no-item-name {{ flex: 1; min-width: 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; color: #FFFFFF; font-weight: 800; }}
  .no-item-meta {{ display: block; margin-top: 4px; font-size: 12px; font-weight: 600; color: #CBD5E1; line-height: 1.5; }}
  .no-more {{ display: block; margin-top: 8px; font-size: 12px; font-weight: 600; color: #94A3B8; }}
  .no-note {{ display: flex; align-items: center; flex-wrap: wrap; gap: 6px; margin-top: 10px; font-size: 12px; font-weight: 600; color: #CBD5E1; }}
  .no-link {{ border: none; background: transparent; color: #38BDF8; font-size: 12px; font-weight: 800; cursor: pointer; padding: 0; text-decoration: underline; }}
  .no-btn {{ display: inline-block; margin-top: 14px; height: 40px; padding: 0 18px; border-radius: 999px; border: 1px solid rgba(251,191,36,0.65); background: rgba(251,191,36,0.14); color: var(--gold); font-size: 13.5px; font-weight: 900; cursor: pointer; white-space: nowrap; }}
  .no-actions {{ display: flex; gap: 8px; flex-wrap: wrap; margin-top: 14px; }}
  .no-actions .no-btn {{ flex: 1 1 140px; margin-top: 0; padding: 0 10px; min-width: 0; font-size: 13px; }}
  .no-btn-cyan {{ border-color: rgba(56,189,248,0.6); background: rgba(56,189,248,0.12); color: #38BDF8; }}
  .j-warn-badge {{ display: inline-block; font-size: 11px; font-weight: 800; color: #BE123C; background: #FFF1F2; border: 1px solid #FECDD3; padding: 1px 6px; border-radius: 6px; line-height: 1.4; white-space: nowrap; }}
  .no-item .j-warn-badge {{ color: #FDA4AF; background: rgba(225,29,72,0.16); border-color: rgba(225,29,72,0.45); }}
  .reason-tag {{ display: inline-block; font-size: 11px; font-weight: 800; color: #FBBF24; border: 1px solid rgba(251,191,36,0.4); background: rgba(251,191,36,0.10); padding: 1px 6px; border-radius: 6px; line-height: 1.4; white-space: nowrap; }}
  .threshold-card {{ display: none; background: rgba(15,23,42,0.94); border: 1px solid rgba(56,189,248,0.4); border-radius: 18px; padding: 16px; margin-bottom: 12px; color: #FFFFFF; box-shadow: 0 8px 24px rgba(15,23,42,0.18); }}
  .thr-eyebrow {{ display: inline-block; font-size: 11px; font-weight: 900; letter-spacing: 0.6px; color: #38BDF8; border: 1px solid rgba(56,189,248,0.45); background: rgba(56,189,248,0.12); border-radius: 999px; padding: 3px 10px; margin-bottom: 10px; }}
  .thr-title {{ display: block; font-size: 16.5px; font-weight: 900; line-height: 1.4; letter-spacing: -0.3px; word-break: keep-all; }}
  .thr-desc {{ display: block; font-size: 13px; font-weight: 600; color: #CBD5E1; line-height: 1.55; margin-top: 6px; word-break: keep-all; }}
  .thr-list {{ display: flex; flex-direction: column; gap: 8px; margin-top: 12px; }}
  .thr-item {{ display: block; width: 100%; text-align: left; font-family: inherit; cursor: pointer; background: rgba(255,255,255,0.06); border: 1px solid rgba(255,255,255,0.10); border-radius: 12px; padding: 10px 12px; color: #E2E8F0; }}
  .thr-top {{ display: flex; align-items: baseline; justify-content: space-between; gap: 8px; }}
  .thr-name {{ flex: 1; min-width: 0; font-size: 13px; font-weight: 800; color: #FFFFFF; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
  .thr-need {{ flex: 0 0 auto; font-size: 12.5px; font-weight: 900; color: #FBBF24; white-space: nowrap; font-variant-numeric: tabular-nums; }}
  .thr-meta {{ display: block; margin-top: 3px; font-size: 12px; font-weight: 600; color: #94A3B8; line-height: 1.45; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
  .thr-warn {{ color: #FDA4AF; font-weight: 800; }}
  .thr-more {{ display: block; margin-top: 8px; font-size: 12px; font-weight: 600; color: #94A3B8; }}
  .rule-banner {{ background: #FFFFFF; border: 1px solid #CBD5E1; border-left: 4px solid #2563EB; border-radius: 11px; padding: 9px 12px; font-size: 12px; font-weight: 700; color: #334155; margin-bottom: 10px; line-height: 1.4; }}
  .kb-est-note {{ font-size: 11px; font-weight: 700; color: #64748B; background: #F8FAFC; border: 1px solid #E2E8F0; padding: 1px 6px; border-radius: 5px; }}
  .status-line {{ font-size: 13px; color: var(--muted); font-weight: 800; margin-bottom: 10px; padding-left: 2px; }}

  .card-list {{ display: flex; flex-direction: column; gap: 12px; }}
  .apt-card {{ background: var(--card); border: 1px solid var(--line); border-radius: 18px; padding: 16px; cursor: pointer; box-shadow: 0 2px 8px rgba(15,23,42,0.04); }}
  .apt-card.warn-RED {{ border-left: 4px solid var(--red); }}
  .apt-card.warn-YELLOW {{ border-left: 4px solid var(--yellow); }}

  .c-row1 {{ display: flex; justify-content: space-between; align-items: flex-start; gap: 8px; margin-bottom: 4px; }}
  .c-loc {{ font-size: 12.5px; color: var(--muted); line-height: 1.45; min-width: 0; }}
  .c-loc-l1, .c-loc-l2 {{ display: block; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
  .score-badge {{ flex: 0 0 auto; font-size: 12px; font-weight: 800; padding: 3px 8px; border-radius: 7px; }}
  .sb-green {{ background: #ECFDF5; color: var(--green); }}
  .sb-blue {{ background: #EFF6FF; color: var(--blue); }}
  .sb-gray {{ background: #F2F4F6; color: var(--muted); }}

  .c-name {{ font-size: 18px; font-weight: 800; color: var(--text); letter-spacing: -0.4px; margin-bottom: 6px; }}
  .c-area {{ font-size: 12.5px; font-weight: 600; color: var(--muted); line-height: 1.45; margin: -3px 0 6px; word-break: keep-all; }}
  .c-area b {{ color: #334155; font-weight: 800; letter-spacing: -0.1px; }}
  .c-row2 {{ display: flex; align-items: baseline; flex-wrap: wrap; gap: 8px; margin-bottom: 8px; }}
  .c-price {{ font-size: 22px; font-weight: 900; color: var(--text); letter-spacing: -0.5px; font-variant-numeric: tabular-nums; }}
  .ok-pill {{ font-size: 12px; font-weight: 800; padding: 3px 8px; border-radius: 6px; }}
  .ok-yes {{ background: #ECFDF5; color: var(--green); }}
  .ok-no {{ background: #FFF1F2; color: var(--red); }}
  .ok-warn {{ background: #FFFBEB; color: var(--yellow); }}
  .ok-gray {{ background: #F2F4F6; color: var(--muted); }}

  .c-row3 {{ display: flex; align-items: center; flex-wrap: wrap; gap: 6px; font-size: 13px; color: var(--muted); }}
  .r-tag {{ background: #F2F4F6; color: #4E5968; font-weight: 700; padding: 2px 8px; border-radius: 6px; font-size: 12px; }}
  .r-tag.surge {{ background: #FFF1F2; color: var(--red); }}
  .r-tag.drop {{ background: #ECFDF5; color: var(--green); }}
  .r-tag.reason {{ background: #FFF7ED; color: #C2410C; }}

  .empty-card {{ background: #FFFFFF; border: 1px solid var(--line); border-radius: 18px; padding: 24px 18px; text-align: center; }}
  .empty-card h3 {{ font-size: 17px; font-weight: 800; margin-bottom: 6px; }}
  .empty-card p {{ font-size: 14px; color: var(--muted); margin-bottom: 14px; }}
  .suggest-btn {{ background: var(--navy); color: var(--gold); border: none; border-radius: 12px; padding: 13px 18px; font-size: 15px; font-weight: 900; cursor: pointer; width: 100%; }}

  .more-btn {{ width: 100%; height: 48px; margin-top: 12px; background: #FFFFFF; border: 1px solid var(--line); border-radius: 14px; font-size: 14px; font-weight: 800; color: var(--navy); cursor: pointer; }}

  /* 1) 하단 바: 아래 흰 여백 완전 제거 + 위아래 정중앙 정렬 + 딥 네이비 & 골드 포인트 */
  .bottom-nav {{
    position: fixed; bottom: 0; left: 0; right: 0;
    height: 56px;
    background: #080C17;
    border-top: 1px solid rgba(251,191,36,0.28);
    display: flex; justify-content: space-around; align-items: center;
    z-index: 40;
    padding: 0;
  }}
  .b-tab {{
    flex: 1; height: 56px;
    border: none; background: transparent;
    display: flex; flex-direction: column; align-items: center; justify-content: center;
    gap: 3px; font-size: 11.5px; font-weight: 700; color: #94A3B8;
    cursor: pointer; padding: 0; margin: 0;
  }}
  .b-tab svg {{ width: 19px; height: 19px; stroke: currentColor; fill: none; stroke-width: 2; stroke-linecap: round; stroke-linejoin: round; display: block; }}
  .b-tab.active {{ color: var(--gold); font-weight: 900; }}

  /* 3) 바텀시트: 딥 네이비 + 골드·시안·퍼플 프리미엄 리서치 카드 테마 */
  .sheet-backdrop {{ position: fixed; inset: 0; background: rgba(4, 7, 15, 0.72); z-index: 50; display: none; align-items: flex-end; justify-content: center; }}
  .sheet-backdrop.open {{ display: flex; }}
  .sheet {{
    background-color: #0B101E;
    background-image: radial-gradient(circle at 85% 0%, rgba(168,85,247,0.16), transparent 45%);
    border-top: 1.5px solid rgba(251,191,36,0.45);
    width: 100%; max-width: 480px; max-height: 86vh;
    border-radius: 22px 22px 0 0; padding: 12px 18px 26px; overflow-y: auto; color: #F8FAFC;
    scroll-padding-bottom: 104px;
  }}
  /* 단지 상세 시트: 브라우저 우하단·중앙 플로팅 '맨 위로(^)' 버튼에 마지막 줄이 가리지 않도록 하단 여백 확보 */
  .sheet.sheet-detail {{ padding-bottom: calc(104px + env(safe-area-inset-bottom, 0px)); }}
  .sheet-handle {{ width: 38px; height: 4px; background: #334155; border-radius: 99px; margin: 0 auto 12px; }}
  .sheet-head {{ display: flex; justify-content: space-between; align-items: flex-start; margin-bottom: 14px; }}
  .sheet-head > div:first-child {{ flex: 1 1 auto; min-width: 0; padding-right: 8px; }}
  .sh-types {{ display: flex; flex-wrap: wrap; gap: 6px; margin: 8px 0 6px; max-height: 240px; overflow-y: auto; -webkit-overflow-scrolling: touch; }}
  .sheet-close {{ border: 1px solid rgba(255,255,255,0.14); background: rgba(255,255,255,0.06); color: #E2E8F0; width: 34px; height: 34px; border-radius: 50%; font-size: 15px; font-weight: 800; cursor: pointer; }}
  .sec-box {{ background: rgba(17, 24, 39, 0.85); border: 1px solid rgba(56,189,248,0.25); border-radius: 14px; padding: 14px 16px; margin-bottom: 10px; }}
  .sec-box.purple-b {{ border-color: rgba(192,132,252,0.3); }}
  .sec-box.gold-b {{ border-color: rgba(251,191,36,0.35); }}
  .sec-box h4 {{ font-size: 13.5px; font-weight: 800; margin-bottom: 8px; color: var(--gold); letter-spacing: -0.2px; }}
  .kv {{ display: flex; justify-content: space-between; gap: 2px 8px; flex-wrap: wrap; align-items: baseline; font-size: 14px; padding: 5px 0; color: #CBD5E1; }}
  .kv span {{ flex: 1 1 auto; min-width: 0; word-break: keep-all; }}
  .kv strong {{ color: #FFFFFF; flex: 0 0 auto; margin-left: auto; white-space: nowrap; text-align: right; font-variant-numeric: tabular-nums; }}
  .kv.total {{ font-size: 15.5px; font-weight: 900; color: var(--gold); border-top: 1px solid rgba(255,255,255,0.1); margin-top: 6px; padding-top: 10px; }}
  .kv.total strong {{ color: var(--gold); }}
  .sheet-save-btn {{ width: 100%; height: 50px; border: none; border-radius: 14px; background: var(--gold); color: #0B101E; font-size: 16px; font-weight: 900; cursor: pointer; margin-top: 6px; }}
  .sheet-imjang-link {{ display: flex; align-items: center; gap: 11px; width: 100%; min-height: 56px; padding: 10px 12px; border-radius: 13px; border: 1px solid rgba(251,191,36,0.5); background: linear-gradient(135deg, rgba(251,191,36,0.16) 0%, rgba(15,23,42,0.92) 52%, rgba(11,16,30,0.96) 100%); color: #F8FAFC; text-decoration: none; letter-spacing: -0.2px; -webkit-tap-highlight-color: transparent; }}
  .sheet-imjang-link:active {{ filter: brightness(1.12); }}
  .sh-imjang-box {{ margin-bottom: 10px; }}
  .sh-imjang-kicker {{ flex: 0 0 auto; display: inline-flex; align-items: center; justify-content: center; width: 40px; height: 40px; border-radius: 11px; background: linear-gradient(135deg, #F8E8BC 0%, #E8CA7C 48%, #D0A651 100%); color: #101A2E; font-size: 11.5px; font-weight: 900; box-shadow: inset 0 1px 0 rgba(255,255,255,0.5); }}
  .sh-imjang-copy {{ flex: 1 1 auto; min-width: 0; display: flex; flex-direction: column; gap: 2px; }}
  .sh-imjang-copy strong {{ display: block; font-size: 14.5px; font-weight: 900; color: #FBE7AC; line-height: 1.3; letter-spacing: -0.3px; word-break: keep-all; }}
  .sh-imjang-copy small {{ display: block; font-size: 11px; font-weight: 700; color: #94A3B8; line-height: 1.35; word-break: keep-all; }}
  .sh-imjang-arrow {{ color: #FBBF24; font-weight: 900; }}
  .sh-imjang-save {{ display: flex; align-items: center; justify-content: center; gap: 6px; width: 100%; min-height: 42px; margin-top: 8px; border-radius: 11px; border: 1px solid rgba(251,191,36,0.45); background: rgba(251,191,36,0.10); color: #FDE68A; font-family: inherit; font-size: 12.5px; font-weight: 900; letter-spacing: -0.2px; cursor: pointer; -webkit-tap-highlight-color: transparent; }}
  .sh-imjang-save.is-saved {{ background: linear-gradient(135deg, #F8E8BC 0%, #E8CA7C 48%, #D0A651 100%); color: #101A2E; border-color: rgba(255,240,205,0.85); box-shadow: inset 0 1px 0 rgba(255,255,255,0.55); }}
  /* 모두이사 컴팩트 배너(2026-12-31 하단 이동): 결과 시트 맨 아래 웜 크림 종이 카드 + 딥 네이비 글자 + 테라코타 화살표. 광고·제휴 링크 라벨·공정위 문구를 같은 카드 안에 표시 */
  .sh-cpa-wrap {{ margin: 12px 0 0; }}
  .sh-cpa-banner {{ display: flex; align-items: center; gap: 10px; padding: 8px 9px 8px 12px; border-radius: 14px; background: linear-gradient(180deg, #FFFDF8 0%, #FBF7EE 100%); border: 1px solid rgba(216, 184, 120, 0.62); box-shadow: 0 10px 22px -18px rgba(0, 0, 0, 0.55); text-decoration: none; color: #0F1B2D; -webkit-tap-highlight-color: transparent; }}
  .sh-cpa-banner:active {{ filter: brightness(0.98); }}
  .sh-cpa-btxt {{ flex: 1 1 auto; min-width: 0; display: flex; flex-direction: column; align-items: flex-start; }}
  .sh-cpa-tag {{ display: inline-block; font-size: 10.5px; font-weight: 900; color: #87621F; border: 1px solid rgba(135, 98, 31, 0.45); border-radius: 5px; padding: 1px 5px; letter-spacing: -0.1px; line-height: 1.35; white-space: nowrap; }}
  .sh-cpa-btitle {{ display: block; margin-top: 2px; font-size: 14px; font-weight: 900; color: #0F1B2D; letter-spacing: -0.35px; line-height: 1.3; word-break: keep-all; }}
  .sh-cpa-disc {{ display: block; margin-top: 1px; font-size: 12px; font-weight: 600; color: #5B6B82; line-height: 1.4; letter-spacing: -0.15px; word-break: keep-all; }}
  .sh-cpa-go {{ flex: 0 0 auto; width: 32px; height: 32px; border-radius: 10px; display: flex; align-items: center; justify-content: center; background: linear-gradient(180deg, #DB6E46 0%, #C65D3B 52%, #A9472A 100%); color: #FFF8F2; box-shadow: 0 8px 14px -10px rgba(169, 71, 42, 0.7), inset 0 1px 0 rgba(255, 226, 208, 0.45); }}
  .sh-cpa-go svg {{ width: 16px; height: 16px; stroke: currentColor; fill: none; stroke-width: 2.4; stroke-linecap: round; stroke-linejoin: round; }}
  .sh-cpa-note {{ margin-top: 5px; text-align: center; font-size: 11px; font-weight: 600; color: #7C8BA1; line-height: 1.4; letter-spacing: -0.15px; word-break: keep-all; }}
  .sheet-save-btn.saved {{ background: #10B981; color: #FFFFFF; }}
  /* 단지 상세 시트 '내집 순위 카드' — 기존 '리서치 카드 저장'과 구분되는 샴페인 골드 전용 버튼 */
  .sheet-rank-btn {{ display: flex; align-items: center; justify-content: center; gap: 7px; width: 100%; height: 48px; margin-top: 8px; padding: 0 10px; border-radius: 14px; border: 1px solid rgba(230,198,135,0.62); background: linear-gradient(135deg, rgba(230,198,135,0.20) 0%, rgba(17,27,45,0.96) 46%, rgba(11,16,30,0.98) 100%); color: #FBF4E2; font-family: inherit; font-size: 15px; font-weight: 900; letter-spacing: -0.3px; cursor: pointer; -webkit-tap-highlight-color: transparent; box-shadow: 0 10px 24px -16px rgba(0,0,0,0.7), inset 0 1px 0 rgba(255,244,214,0.18); }}
  .sheet-rank-btn:active {{ transform: scale(0.985); }}
  .sh-rank-badge {{ flex: 0 0 auto; display: inline-flex; align-items: center; justify-content: center; height: 24px; padding: 0 8px 1px; border-radius: 6px; background: linear-gradient(180deg, #FAEBC5 0%, #E7C68A 44%, #CFA765 100%); color: #14100A; font-size: 12px; font-weight: 900; letter-spacing: 0.02em; line-height: 1; box-shadow: inset 0 1px 0 rgba(255,255,255,0.55); }}
  .sh-rank-sub {{ font-size: 11.5px; font-weight: 700; letter-spacing: -0.2px; color: rgba(246,231,198,0.62); white-space: nowrap; }}
  .sh-rank-go {{ font-size: 15px; font-weight: 900; color: #E6C687; }}

/* 2026-12-31 PR #69: 상단 컨트롤 바(시·군·구 전체 · 세부 필터 · 기본 정렬) — 360px에서도 줄바꿈 없이 한 줄, 간격 6px 균등 + 전체 너비를 세 버튼이 꽉 채움(비율 1.42:0.95:0.9) */
.sub-filter-bar{{display:flex;gap:6px;align-items:center;margin-top:8px;flex-wrap:nowrap;}}
.sub-filter-bar #sggSelect{{flex:1.42 1 0;min-width:0;}}
#areaFilterBar{{margin-top:10px;}}
.sub-filter-bar .adv-toggle-btn{{flex:0.95 1 0;min-width:0;white-space:nowrap;text-align:center;}}
.sub-filter-bar #sortSelect{{flex:0.9 1 0;min-width:0;}}
@media (max-width: 430px) {{
  .sub-filter-bar .sub-sel{{padding:8px 6px;font-size:12.5px;}}
  .sub-filter-bar .adv-toggle-btn{{padding:8px 8px;font-size:12.5px;}}
}}
@media (max-width: 380px) {{
  .sub-filter-bar .sub-sel,
  .sub-filter-bar .adv-toggle-btn{{font-size:12px;}}
}}
.sub-sel{{background:#0F172A;color:#F8FAFC;border:1px solid #334155;border-radius:10px;padding:8px 10px;font-size:13px;font-weight:600;outline:none;cursor:pointer;color-scheme:dark;}}
.sub-sel:focus{{border-color:#38BDF8;}}
.adv-toggle-btn{{background:#1E293B;color:#38BDF8;border:1px solid rgba(56,189,248,0.4);border-radius:10px;padding:8px 12px;font-size:13px;font-weight:700;cursor:pointer;}}
.adv-panel{{display:none;grid-template-columns:repeat(2,1fr);gap:8px;background:#0F172A;border:1px solid #334155;border-radius:12px;padding:12px;margin-top:8px;}}
.adv-panel.open{{display:grid;}}
.adv-item{{display:flex;flex-direction:column;gap:4px;}}
.adv-item label{{font-size:11px;color:#94A3B8;font-weight:700;}}

  /* 2026-12-31 14:40 건의: 평형대·전용면적 구간 필터(칩) — 맞춤 찾기·단지 검색·관심 단지 목록 상단 */
  .area-filter{{background:#FFFFFF;border:1px solid var(--line);border-radius:14px;padding:10px 12px 11px;margin-bottom:10px;box-shadow:0 2px 8px rgba(15,23,42,0.04);}}
  .area-filter-head{{display:flex;align-items:center;gap:6px;margin-bottom:7px;min-width:0;}}
  .area-filter-lbl{{font-size:12px;font-weight:900;color:#0F1B2D;letter-spacing:-0.2px;}}
  .area-filter-hint{{font-size:11px;font-weight:600;color:#8A96AA;letter-spacing:-0.1px;min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;}}
  .area-filter-clear{{margin-left:auto;flex:0 0 auto;border:1px solid #CBD5E1;background:#F8FAFC;color:#334155;font-size:11px;font-weight:800;padding:3px 8px;border-radius:8px;cursor:pointer;font-family:inherit;}}
  .area-filter-chips{{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:5px;}}
  .area-chip{{display:inline-flex;min-width:0;flex-direction:column;align-items:center;justify-content:center;gap:1px;min-height:42px;padding:5px 4px;border-radius:11px;border:1px solid #DCE3EC;background:#F8FAFC;color:#334155;font-family:inherit;cursor:pointer;-webkit-tap-highlight-color:transparent;line-height:1.15;white-space:nowrap;}}
  .area-chip b{{font-size:12.5px;font-weight:900;letter-spacing:-0.3px;font-variant-numeric:tabular-nums;}}
  .area-chip i{{font-style:normal;font-size:10px;font-weight:700;color:#7A8494;letter-spacing:-0.1px;}}
  .area-chip-all{{font-size:12.5px;font-weight:900;}}
  .area-chip.on{{background:linear-gradient(180deg, #1B2E48 0%, #101D32 100%);border-color:#101D32;color:#F6E7C6;}}
  .area-chip.on i{{color:#C9B78D;}}
  .area-chip:focus-visible{{outline:2px solid #38BDF8;outline-offset:1px;}}

  /* PR #69 후속: '내 정보 입력' 다크 카드 03 평형대 선택 — 01/02/04 칩과 같은 톤(비활성 다크 네이비 · 활성 골드) */
  #filterPanel .step-area .area-filter-chips{{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:6px;}}
  #filterPanel .step-area .area-chip{{min-height:44px;padding:5px 4px;border-radius:10px;border:1px solid rgba(255,255,255,.13);background:rgba(255,255,255,.045);color:#DCE4EE;}}
  #filterPanel .step-area .area-chip b{{font-size:12.5px;font-weight:900;color:#DCE4EE;}}
  #filterPanel .step-area .area-chip i{{font-size:10px;font-weight:700;color:#8FA1B8;}}
  #filterPanel .step-area .area-chip-all{{font-size:12.5px;font-weight:900;color:#DCE4EE;}}
  #filterPanel .step-area .area-chip.on{{background:linear-gradient(135deg, #F0D9A8 0%, #D8B878 55%, #B78D46 100%);border-color:#E9CD96;color:#2A1C07;box-shadow:0 6px 14px -8px rgba(216,184,120,.6);}}
  #filterPanel .step-area .area-chip.on b{{color:#2A1C07;}}
  #filterPanel .step-area .area-chip.on i{{color:#4A3608;}}
  @media (max-width: 380px) {{
    #filterPanel .step-area .area-chip b{{font-size:12px;letter-spacing:-0.4px;}}
  }}

  /* 300세대+ 환금성 토글 · 필터 요약 바(접기) · 카드 월 원리금 배지 · 외부 매물 링크 */
  .hh300-row{{display:flex;gap:6px;align-items:center;margin-top:8px;flex-wrap:wrap;}}
  .hh300-toggle{{height:33px;border:1px solid rgba(255,255,255,0.12);border-radius:9px;background:rgba(255,255,255,0.04);color:#CBD5E1;font-size:12.5px;font-weight:800;cursor:pointer;padding:0 11px;display:inline-flex;align-items:center;gap:4px;}}
  .hh300-toggle.active{{border-color:#34D399;background:rgba(52,211,153,0.16);color:#34D399;}}
  .hh300-hint{{font-size:11px;color:#94A3B8;font-weight:600;}}
  .filter-summary-bar{{display:none;background:rgba(15,23,42,0.88);border:1px solid rgba(56,189,248,0.32);border-radius:14px;padding:10px 11px 10px 13px;margin-bottom:10px;align-items:center;gap:8px;}}
  .filter-summary-bar.show{{display:flex;}}
  .fs-text{{flex:1;min-width:0;font-size:12.5px;font-weight:800;color:#E2E8F0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;letter-spacing:-0.2px;}}
  .fs-edit-btn{{flex:0 0 auto;border:1px solid rgba(251,191,36,0.5);background:rgba(251,191,36,0.14);color:#FBBF24;font-size:12px;font-weight:900;padding:6px 10px;border-radius:9px;cursor:pointer;white-space:nowrap;}}
  .filter-panel-wrap{{max-height:2600px;opacity:1;transition:max-height .35s ease,opacity .22s ease;overflow:hidden;}}
  .filter-panel-wrap.collapsed{{max-height:0;opacity:0;pointer-events:none;}}
  .filter-apply-row{{display:flex;flex-wrap:wrap;margin-top:13px;}}
  .filter-apply-btn{{flex:1 1 100%;width:100%;height:42px;white-space:nowrap;border:1px solid rgba(56,189,248,0.4);border-radius:12px;background:rgba(56,189,248,0.12);color:#38BDF8;font-size:13.5px;font-weight:900;cursor:pointer;}}
  .pay-badge{{font-size:12px;font-weight:800;padding:3px 8px;border-radius:6px;border:1px solid transparent;white-space:nowrap;font-variant-numeric:tabular-nums;line-height:1.35;}}
  .pay-safe{{background:#ECFDF5;color:#047857;border-color:#A7F3D0;}}
  .pay-warn{{background:#FFFBEB;color:#B45309;border-color:#FDE68A;}}
  .pay-press{{background:#FFF7ED;color:#C2410C;border-color:#FED7AA;}}
  .pay-risk{{background:#FFF1F2;color:#BE123C;border-color:#FECDD3;}}
  .pay-none{{background:#F2F4F6;color:#4E5968;border-color:#E5E8EB;}}
  .ext-links{{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;}}
  .ext-link{{display:flex;align-items:center;justify-content:center;text-align:center;text-decoration:none;font-size:12.5px;font-weight:800;padding:11px 4px;border-radius:11px;border:1px solid rgba(255,255,255,0.14);background:rgba(15,23,42,0.85);color:#E2E8F0;}}
  .ext-link.naver{{border-color:rgba(3,199,90,0.55);color:#34D399;}}
  .ext-link.hogang{{border-color:rgba(56,189,248,0.5);color:#38BDF8;}}
  .ext-link.kakao{{border-color:rgba(251,191,36,0.5);color:#FBBF24;}}

  /* 진짜 필요 현금 · VS 비교 모드 */
  .real-cash-box{{margin-top:10px;padding:12px 12px 11px;border-radius:12px;background:linear-gradient(135deg,rgba(52,211,153,0.16),rgba(56,189,248,0.10));border:1px solid rgba(52,211,153,0.55);}}
  .real-cash-lbl{{font-size:12px;font-weight:900;color:#6EE7B7;margin-bottom:2px;}}
  .real-cash-lbl span{{color:#94A3B8;font-weight:600;font-size:10.5px;}}
  .real-cash-main{{font-size:25px;font-weight:900;color:#FFFFFF;letter-spacing:-0.5px;font-variant-numeric:tabular-nums;line-height:1.2;}}
  .real-cash-sub{{font-size:12px;font-weight:800;color:#CBD5E1;margin-top:3px;}}
  .real-cash-tbl{{margin-top:7px;}}
  .real-cash-tbl .kv{{font-size:12px;padding:3px 0;}}
  .real-cash-tbl .kv span{{line-height:1.4;}}
  .real-cash-note{{font-size:10.5px;color:#94A3B8;line-height:1.45;margin-top:6px;font-weight:600;}}
  .c-r1-right{{display:flex;align-items:center;gap:6px;flex:0 0 auto;}}
  .cmp-btn{{flex:0 0 auto;border:1px solid #CBD5E1;background:#F8FAFC;color:#334155;font-size:11.5px;font-weight:800;padding:4px 7px;border-radius:7px;cursor:pointer;line-height:1.2;white-space:nowrap;}}
  .cmp-btn.on{{background:#ECFDF5;border-color:#6EE7B7;color:#047857;}}
  .apt-card.in-cmp{{border-color:#34D399;box-shadow:0 0 0 2px rgba(52,211,153,0.18);}}
  .compare-bar{{position:fixed;left:10px;right:10px;bottom:64px;max-width:460px;margin:0 auto;display:none;align-items:center;gap:8px;padding:10px 12px;background:rgba(8,12,23,0.97);border:1px solid rgba(251,191,36,0.55);border-radius:16px;box-shadow:0 8px 24px rgba(0,0,0,0.45);z-index:45;}}
  .compare-bar.show{{display:flex;}}
  .cmp-bar-info{{flex:1;min-width:0;}}
  .cmp-bar-title{{font-size:11px;font-weight:800;color:#FBBF24;letter-spacing:0.2px;margin-bottom:2px;}}
  .cmp-bar-names{{font-size:12.5px;font-weight:800;color:#F8FAFC;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;}}
  .cmp-bar-go{{flex:0 0 auto;border:none;border-radius:11px;padding:10px 11px;font-size:12.5px;font-weight:900;background:#334155;color:#94A3B8;cursor:pointer;white-space:nowrap;}}
  .cmp-bar-go.ready{{background:linear-gradient(135deg,#FBBF24,#38BDF8);color:#070B14;}}
  .cmp-bar-clear{{flex:0 0 auto;width:28px;height:28px;border-radius:50%;border:1px solid rgba(255,255,255,0.18);background:rgba(255,255,255,0.06);color:#CBD5E1;font-size:12px;font-weight:800;cursor:pointer;}}
  body.has-compare .container{{padding-bottom:150px;}}
  .vs-top{{display:grid;grid-template-columns:1fr auto 1fr;gap:8px;align-items:stretch;margin-bottom:10px;}}
  .vs-card{{background:rgba(17,24,39,0.9);border:1px solid rgba(56,189,248,0.35);border-radius:14px;padding:10px;min-width:0;}}
  .vs-card.vs-b{{border-color:rgba(251,191,36,0.4);}}
  .vs-tag{{display:inline-block;font-size:10.5px;font-weight:900;padding:1px 6px;border-radius:5px;background:rgba(56,189,248,0.18);color:#38BDF8;margin-bottom:4px;}}
  .vs-card.vs-b .vs-tag{{background:rgba(251,191,36,0.18);color:#FBBF24;}}
  .vs-name{{font-size:14px;font-weight:900;color:#FFFFFF;line-height:1.25;word-break:keep-all;}}
  .vs-sub{{font-size:11px;color:#94A3B8;font-weight:600;margin-top:3px;line-height:1.3;}}
  .vs-mid{{display:flex;align-items:center;justify-content:center;font-size:13px;font-weight:900;color:#64748B;}}
  .vs-table{{display:flex;flex-direction:column;border:1px solid rgba(255,255,255,0.08);border-radius:14px;overflow:hidden;background:rgba(255,255,255,0.06);gap:1px;}}
  .vs-row{{display:grid;grid-template-columns:76px 1fr 1fr;gap:1px;background:rgba(255,255,255,0.07);}}
  .vs-row > div{{background:#0F172A;padding:8px 7px;font-size:12.5px;color:#E2E8F0;min-width:0;word-break:keep-all;}}
  .vs-row.vs-row-head > div{{background:#111827;font-size:11px;color:#94A3B8;font-weight:800;padding:5px 7px;}}
  .vs-lbl{{color:#94A3B8 !important;font-size:11.5px !important;font-weight:800;line-height:1.3;}}
  .vs-val b{{display:block;font-size:13.5px;font-weight:900;color:#FFFFFF;letter-spacing:-0.2px;}}
  .vs-val small{{display:block;font-size:10.5px;color:#94A3B8;font-weight:600;margin-top:2px;line-height:1.3;}}
  .vs-val.vs-win{{background:rgba(52,211,153,0.13);box-shadow:inset 0 0 0 1px rgba(52,211,153,0.38);}}
  .vs-val.vs-win b{{color:#6EE7B7;}}
  .vs-win-mark{{display:inline-block;font-size:10px;font-weight:900;color:#34D399;margin-left:3px;}}
  .vs-summary{{font-size:12.5px;color:#CBD5E1;font-weight:700;margin-top:10px;background:rgba(56,189,248,0.1);border:1px solid rgba(56,189,248,0.3);border-radius:12px;padding:9px 12px;}}
  .vs-detail-row{{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-top:8px;}}

  /* 공유 딥링크 버튼 + 토스트 */
  .filter-apply-row{{gap:8px;}}
  .filter-share-btn{{flex:1 1 0;width:auto;height:42px;padding:0 8px;border:1px solid rgba(251,191,36,0.45);border-radius:12px;background:rgba(251,191,36,0.14);color:#FBBF24;font-size:13px;font-weight:900;cursor:pointer;white-space:nowrap;}}
  .fs-share-btn{{flex:0 0 auto;border:1px solid rgba(56,189,248,0.5);background:rgba(56,189,248,0.14);color:#38BDF8;font-size:12px;font-weight:900;padding:6px 9px;border-radius:9px;cursor:pointer;white-space:nowrap;}}
  .app-toast{{position:fixed;left:50%;bottom:74px;transform:translate(-50%,16px);max-width:min(420px,calc(100vw - 28px));background:#0B101E;color:#F8FAFC;border:1px solid rgba(251,191,36,0.6);border-radius:14px;padding:12px 16px;font-size:13.5px;font-weight:800;line-height:1.45;box-shadow:0 10px 30px rgba(0,0,0,0.5);z-index:95;opacity:0;pointer-events:none;transition:opacity .22s ease,transform .22s ease;text-align:center;word-break:keep-all;}}
  .app-toast.show{{opacity:1;transform:translate(-50%,0);}}
  /* 47행: 알림 실패 안내 토스트 — 빨강/주황 테두리(성공 토스트는 기본 골드 테두리 그대로) */
  .app-toast.is-err{{border-color:rgba(224,122,84,0.85);color:#FFE4D6;}}

  /* 건의하기 모달 (딥 네이비 바텀시트) */
  .b-tab-fb {{ color:#94A3B8; }}
  .fb-sheet {{ max-height:90vh; }}
  .fb-eyebrow {{ font-size:12px; color:#FBBF24; font-weight:800; letter-spacing:0.4px; margin-bottom:2px; }}
  .fb-title {{ font-size:21px; font-weight:900; color:#FFFFFF; letter-spacing:-0.3px; }}
  .fb-lead {{ font-size:13px; color:#94A3B8; font-weight:600; line-height:1.55; margin:-2px 0 14px; word-break:keep-all; }}
  .fb-field {{ margin-bottom:12px; }}
  .fb-label-row {{ display:flex; justify-content:space-between; align-items:baseline; gap:8px; margin-bottom:6px; }}
  .fb-label {{ display:block; font-size:12.5px; font-weight:800; color:#CBD5E1; margin-bottom:6px; }}
  .fb-label-row .fb-label {{ margin-bottom:0; }}
  .fb-count {{ font-size:11.5px; font-weight:700; color:#94A3B8; font-variant-numeric:tabular-nums; }}
  .fb-count.ok {{ color:#34D399; }}
  .fb-count.over {{ color:#FDA4AF; }}
  .fb-cats {{ display:grid; grid-template-columns:repeat(3,1fr); gap:6px; }}
  .fb-cat {{ height:40px; border:1px solid rgba(255,255,255,0.14); border-radius:10px; background:rgba(255,255,255,0.04); color:#CBD5E1; font-size:13px; font-weight:800; cursor:pointer; padding:0 4px; white-space:nowrap; }}
  .fb-cat.active {{ border-color:#FBBF24; background:rgba(251,191,36,0.16); color:#FBBF24; }}
  .fb-textarea {{ width:100%; min-height:112px; resize:vertical; background:#070B14; border:1px solid #334155; border-radius:12px; padding:11px 12px; color:#F8FAFC; font-family:inherit; font-size:14px; line-height:1.55; outline:none; }}
  .fb-textarea:focus {{ border-color:#38BDF8; }}
  .fb-textarea::placeholder {{ color:#64748B; }}
  .fb-context {{ background:rgba(7,11,20,0.72); border:1px solid rgba(255,255,255,0.08); border-radius:11px; padding:9px 11px; margin-bottom:10px; }}
  .fb-context-lbl {{ font-size:11px; font-weight:800; color:#94A3B8; margin-bottom:3px; }}
  .fb-context-val {{ font-size:11.5px; font-weight:600; color:#CBD5E1; line-height:1.5; word-break:keep-all; }}
  .fb-error {{ display:none; background:rgba(225,29,72,0.14); border:1px solid rgba(225,29,72,0.45); color:#FDA4AF; font-size:12.5px; font-weight:700; border-radius:10px; padding:9px 11px; margin-bottom:10px; line-height:1.45; }}
  .fb-submit {{ width:100%; height:50px; border:none; border-radius:14px; background:linear-gradient(135deg,#FBBF24,#38BDF8); color:#070B14; font-size:16px; font-weight:900; cursor:pointer; }}
  .fb-submit:disabled {{ opacity:0.55; cursor:default; }}
  .fb-privacy {{ text-align:center; font-size:11px; color:#94A3B8; font-weight:600; margin-top:8px; line-height:1.45; }}

  /* 1단계 내 조건 등급표 카드 — 등급별 메탈릭 티어 테마 · 프리미엄 카드 질감 · 프라이버시 기본 보호 */
  .flex-card {{ --fc-hi: #FFF6DC; --fc-mid: #F0D27C; --fc-lo: #C99B3F; --fc-ink: #101A2E; --fc-line: rgba(212,175,55,0.42); --fc-line-soft: rgba(212,175,55,0.20); --fc-glow-1: rgba(232,197,106,0.22); --fc-glow-2: rgba(56,189,248,0.10); --fc-bg-1: #111C33; --fc-bg-2: #0B1220; --fc-bg-3: #070C16; --fc-sub: #8E9BB0; --fc-text-2: #C7D2E2; --fc-pill-bg: rgba(212,175,55,0.10); --fc-pill-text: #F3E7C8; --fc-pill-line: rgba(212,175,55,0.38); --fc-sheen: rgba(255,246,214,0.14); --fc-mark: rgba(255,246,214,0.06); --fc-track: rgba(212,175,55,0.14); --fc-pin-ink: #12161F; position: relative; display: none; margin: 0 0 14px; padding: 24px 20px 18px; border-radius: 22px; overflow: hidden; color: #FFFFFF; background: radial-gradient(ellipse 86% 64% at 88% -12%, var(--fc-glow-1), transparent 62%), radial-gradient(ellipse 62% 52% at -8% 112%, var(--fc-glow-2), transparent 62%), linear-gradient(155deg, var(--fc-bg-1) 0%, var(--fc-bg-2) 52%, var(--fc-bg-3) 100%); border: 1px solid var(--fc-line); box-shadow: 0 18px 40px rgba(6,10,20,0.30), inset 0 0 0 4px rgba(0,0,0,0.30), inset 0 0 0 5px var(--fc-line-soft), inset 0 1px 0 rgba(255,255,255,0.16); }}
  .flex-card[data-tier="S"] {{ --fc-hi: #FFF7D1; --fc-mid: #F5CE4E; --fc-lo: #B8861B; --fc-ink: #1A1304; --fc-line: rgba(245,205,90,0.62); --fc-line-soft: rgba(245,205,90,0.26); --fc-glow-1: rgba(250,205,70,0.30); --fc-glow-2: rgba(255,222,140,0.10); --fc-bg-1: #1A150A; --fc-bg-2: #0C0A06; --fc-bg-3: #020203; --fc-sub: #AB9E80; --fc-text-2: #E8DDC2; --fc-pill-bg: rgba(245,205,90,0.13); --fc-pill-text: #FCF0CC; --fc-pill-line: rgba(245,205,90,0.50); --fc-sheen: rgba(255,240,180,0.16); --fc-mark: rgba(245,205,90,0.075); --fc-track: rgba(245,205,90,0.16); }}
  .flex-card[data-tier="A"] {{ --fc-hi: #FBF1D6; --fc-mid: #E4C990; --fc-lo: #A98A4E; --fc-ink: #16130A; --fc-line: rgba(214,196,146,0.52); --fc-line-soft: rgba(214,196,146,0.22); --fc-glow-1: rgba(28,170,140,0.30); --fc-glow-2: rgba(230,200,140,0.22); --fc-bg-1: #0D2A33; --fc-bg-2: #0A1B2E; --fc-bg-3: #050E18; --fc-sub: #8DA3AB; --fc-text-2: #D3DEE2; --fc-pill-bg: rgba(228,201,144,0.11); --fc-pill-text: #F5EBD3; --fc-pill-line: rgba(228,201,144,0.42); --fc-sheen: rgba(228,240,230,0.13); --fc-mark: rgba(228,201,144,0.07); --fc-track: rgba(228,201,144,0.16); }}
  .flex-card[data-tier="B"] {{ --fc-hi: #FFFFFF; --fc-mid: #DCE5F2; --fc-lo: #8FA2BE; --fc-ink: #0D1526; --fc-line: rgba(190,206,230,0.50); --fc-line-soft: rgba(190,206,230,0.22); --fc-glow-1: rgba(78,130,240,0.30); --fc-glow-2: rgba(190,205,230,0.14); --fc-bg-1: #12295C; --fc-bg-2: #0C1B40; --fc-bg-3: #060D22; --fc-sub: #8E9FBC; --fc-text-2: #D6DFEF; --fc-pill-bg: rgba(206,218,238,0.10); --fc-pill-text: #EFF4FB; --fc-pill-line: rgba(206,218,238,0.40); --fc-sheen: rgba(220,235,255,0.14); --fc-mark: rgba(206,218,238,0.07); --fc-track: rgba(206,218,238,0.16); }}
  .flex-card[data-tier="C"] {{ --fc-hi: #FFE6D6; --fc-mid: #E0A488; --fc-lo: #9E604A; --fc-ink: #1F110B; --fc-line: rgba(220,155,128,0.50); --fc-line-soft: rgba(220,155,128,0.22); --fc-glow-1: rgba(215,135,105,0.28); --fc-glow-2: rgba(160,100,80,0.12); --fc-bg-1: #2E2522; --fc-bg-2: #1D1716; --fc-bg-3: #0C0A0A; --fc-sub: #A89489; --fc-text-2: #E6D8D0; --fc-pill-bg: rgba(224,164,136,0.12); --fc-pill-text: #FBEAE0; --fc-pill-line: rgba(224,164,136,0.42); --fc-sheen: rgba(255,225,205,0.13); --fc-mark: rgba(224,164,136,0.07); --fc-track: rgba(224,164,136,0.16); }}
  .flex-card[data-tier="D"] {{ --fc-hi: #F7FAFF; --fc-mid: #C6D0DC; --fc-lo: #7F8C9E; --fc-ink: #0B1018; --fc-line: rgba(175,190,206,0.45); --fc-line-soft: rgba(175,190,206,0.20); --fc-glow-1: rgba(160,180,205,0.24); --fc-glow-2: rgba(110,130,155,0.12); --fc-bg-1: #232A35; --fc-bg-2: #161B23; --fc-bg-3: #0A0D12; --fc-sub: #929BAA; --fc-text-2: #D9DFE7; --fc-pill-bg: rgba(198,208,220,0.10); --fc-pill-text: #EEF2F7; --fc-pill-line: rgba(198,208,220,0.38); --fc-sheen: rgba(225,235,250,0.12); --fc-mark: rgba(198,208,220,0.065); --fc-track: rgba(198,208,220,0.15); }}
  .flex-card::before {{ content: attr(data-tier); position: absolute; right: -10px; top: 70px; z-index: 0; font-family: Georgia, "Times New Roman", serif; font-size: 190px; font-weight: 900; line-height: 0.8; letter-spacing: -4px; color: var(--fc-mark); -webkit-text-stroke: 1px var(--fc-line-soft); pointer-events: none; user-select: none; }}
  .flex-card::after {{ content: ""; position: absolute; inset: 0; z-index: 0; pointer-events: none; background: linear-gradient(118deg, transparent 10%, var(--fc-sheen) 28%, rgba(255,255,255,0.03) 38%, transparent 48%, transparent 64%, rgba(255,255,255,0.05) 76%, transparent 86%); mix-blend-mode: screen; }}
  .fc-inner {{ position: relative; z-index: 1; }}
  .fc-top {{ display: flex; align-items: center; justify-content: space-between; gap: 10px; margin-bottom: 12px; }}
  .fc-brand {{ display: inline-flex; align-items: center; gap: 7px; font-size: 10px; font-weight: 800; letter-spacing: 1.6px; line-height: 1.3; white-space: nowrap; color: var(--fc-mid); background: linear-gradient(90deg, var(--fc-hi) 0%, var(--fc-mid) 55%, var(--fc-lo) 100%); -webkit-background-clip: text; background-clip: text; -webkit-text-fill-color: transparent; }}
  .fc-brand::before {{ content: ""; flex: 0 0 auto; width: 5px; height: 5px; border-radius: 1px; transform: rotate(45deg); background: linear-gradient(135deg, var(--fc-hi), var(--fc-lo)); box-shadow: 0 0 6px var(--fc-mid); }}
  .fc-seal {{ position: relative; flex: 0 0 auto; width: 48px; height: 52px; display: inline-flex; flex-direction: column; align-items: center; justify-content: center; gap: 2px; clip-path: polygon(50% 0%, 94% 24%, 94% 76%, 50% 100%, 6% 76%, 6% 24%); background: linear-gradient(150deg, var(--fc-hi) 0%, var(--fc-mid) 46%, var(--fc-lo) 100%); filter: drop-shadow(0 4px 8px rgba(0,0,0,0.38)); }}
  .fc-seal::before {{ content: ""; position: absolute; inset: 2px; clip-path: polygon(50% 0%, 94% 24%, 94% 76%, 50% 100%, 6% 76%, 6% 24%); background: linear-gradient(160deg, #14181F 0%, #07090D 100%); }}
  .fc-seal-tier {{ position: relative; z-index: 1; font-size: 7px; font-weight: 900; letter-spacing: 1.2px; text-indent: 1.2px; line-height: 1; color: var(--fc-mid); }}
  .fc-seal-letter {{ position: relative; z-index: 1; font-size: 17px; font-weight: 900; line-height: 1; background: linear-gradient(160deg, var(--fc-hi) 0%, var(--fc-mid) 55%, var(--fc-lo) 100%); -webkit-background-clip: text; background-clip: text; -webkit-text-fill-color: transparent; }}
  .fc-title {{ margin-top: 2px; font-size: 34px; font-weight: 900; letter-spacing: -1.2px; line-height: 1.14; color: var(--fc-mid); background: linear-gradient(100deg, var(--fc-hi) 0%, var(--fc-mid) 46%, var(--fc-lo) 100%); -webkit-background-clip: text; background-clip: text; -webkit-text-fill-color: transparent; filter: drop-shadow(0 2px 1px rgba(0,0,0,0.35)); word-break: keep-all; }}
  .fc-reason {{ margin-top: 9px; font-size: 12px; font-weight: 600; color: var(--fc-sub); line-height: 1.5; word-break: keep-all; }}
  .fc-metrics {{ margin-top: 18px; padding-top: 16px; border-top: 1px solid var(--fc-line-soft); display: flex; flex-direction: column; gap: 7px; }}
  .fc-metric-main {{ font-size: 19px; font-weight: 800; color: #FFFFFF; letter-spacing: -0.4px; line-height: 1.32; word-break: keep-all; }}
  .fc-metric-sub {{ font-size: 14px; font-weight: 700; color: var(--fc-text-2); letter-spacing: -0.2px; line-height: 1.4; word-break: keep-all; }}
  .fc-em {{ color: var(--fc-hi); font-weight: 900; font-variant-numeric: tabular-nums; }}
  .fc-gauge {{ margin: 2px 0 4px; }}
  .fc-gauge-head {{ display: flex; align-items: baseline; justify-content: space-between; gap: 8px; margin-bottom: 8px; }}
  .fc-gauge-cap {{ font-size: 10.5px; font-weight: 700; color: var(--fc-sub); line-height: 1.3; letter-spacing: 0.1px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; min-width: 0; }}
  .fc-gauge-top {{ flex: 0 0 auto; font-size: 11px; font-weight: 900; letter-spacing: 0.6px; color: var(--fc-mid); font-variant-numeric: tabular-nums; white-space: nowrap; line-height: 1.2; }}
  .fc-gauge-top b {{ font-size: 13.5px; font-weight: 900; color: var(--fc-hi); margin-left: 3px; }}
  .fc-gauge-track {{ position: relative; height: 10px; border-radius: 999px; background: linear-gradient(90deg, var(--fc-line-soft) 0%, var(--fc-track) 46%, rgba(255,255,255,0.05) 100%); border: 1px solid rgba(255,255,255,0.09); box-shadow: inset 0 1px 2px rgba(0,0,0,0.5); }}
  .fc-gauge-fill {{ position: absolute; left: 0; top: 0; bottom: 0; border-radius: 999px; background: linear-gradient(90deg, var(--fc-lo) 0%, var(--fc-mid) 55%, var(--fc-hi) 100%); box-shadow: 0 0 10px var(--fc-line); }}
  .fc-gauge-pin {{ position: absolute; top: 50%; width: 13px; height: 13px; margin-top: -6.5px; margin-left: -6.5px; border-radius: 2px; transform: rotate(45deg); background: linear-gradient(135deg, var(--fc-hi), var(--fc-mid)); border: 1px solid var(--fc-pin-ink); box-shadow: 0 0 0 2px var(--fc-line-soft), 0 0 12px var(--fc-mid); }}
  .fc-gauge-ends {{ display: flex; justify-content: space-between; gap: 8px; margin-top: 6px; font-size: 9px; font-weight: 700; letter-spacing: 0.2px; color: var(--fc-sub); line-height: 1.2; opacity: 0.9; }}
  .fc-positives {{ display: flex; flex-wrap: wrap; gap: 6px; margin-top: 16px; }}
  .fc-pill {{ display: inline-flex; align-items: center; min-height: 30px; padding: 6px 11px; border-radius: 999px; border: 1px solid var(--fc-pill-line); background: var(--fc-pill-bg); color: var(--fc-pill-text); font-size: 12px; font-weight: 800; line-height: 1.35; letter-spacing: -0.1px; word-break: keep-all; }}
  .fc-loc {{ display: flex; align-items: center; gap: 8px; margin-top: 12px; font-size: 13px; font-weight: 800; color: var(--fc-text-2); letter-spacing: -0.1px; line-height: 1.4; }}
  .fc-loc::before {{ content: ""; flex: 0 0 auto; width: 6px; height: 6px; border-radius: 1px; transform: rotate(45deg); background: linear-gradient(135deg, var(--fc-hi), var(--fc-lo)); box-shadow: 0 0 0 3px var(--fc-line-soft); }}
  .fc-toggle-row {{ display: flex; align-items: center; justify-content: space-between; gap: 10px; margin-top: 16px; padding-top: 14px; border-top: 1px solid rgba(255,255,255,0.08); }}
  .fc-toggle {{ display: inline-flex; align-items: center; gap: 8px; min-height: 40px; padding: 0 14px 0 10px; border-radius: 999px; border: 1px solid var(--fc-pill-line); background: rgba(255,255,255,0.05); color: var(--fc-pill-text); font-family: inherit; font-size: 12.5px; font-weight: 800; cursor: pointer; white-space: nowrap; -webkit-tap-highlight-color: transparent; }}
  .fc-switch {{ position: relative; flex: 0 0 auto; width: 30px; height: 18px; border-radius: 999px; background: rgba(255,255,255,0.14); transition: background .15s ease; }}
  .fc-switch::after {{ content: ""; position: absolute; top: 2px; left: 2px; width: 14px; height: 14px; border-radius: 50%; background: #CBD5E1; transition: transform .15s ease, background .15s ease; }}
  .fc-toggle[aria-checked="true"] {{ border-color: var(--fc-hi); background: var(--fc-pill-bg); color: #FFFFFF; }}
  .fc-toggle[aria-checked="true"] .fc-switch {{ background: linear-gradient(135deg, var(--fc-hi), var(--fc-lo)); }}
  .fc-toggle[aria-checked="true"] .fc-switch::after {{ transform: translateX(12px); background: var(--fc-pin-ink); }}
  .fc-toggle-hint {{ font-size: 10.5px; font-weight: 600; color: var(--fc-sub); text-align: right; line-height: 1.35; word-break: keep-all; }}
  .fc-amounts {{ display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; margin-top: 12px; }}
  .fc-amt {{ min-width: 0; padding: 10px 11px; border-radius: 12px; background: rgba(255,255,255,0.055); border: 1px solid rgba(255,255,255,0.09); }}
  .fc-amt-lbl {{ display: block; font-size: 10.5px; font-weight: 700; color: var(--fc-sub); margin-bottom: 3px; }}
  .fc-amt-val {{ display: block; font-size: 14px; font-weight: 900; color: var(--fc-hi); line-height: 1.3; font-variant-numeric: tabular-nums; word-break: keep-all; }}
  .fc-foot {{ margin-top: 14px; font-size: 9.5px; font-weight: 600; color: var(--fc-sub); opacity: 0.82; text-align: right; line-height: 1.4; word-break: keep-all; }}
  /* 등급 카드 로딩 스켈레톤 — 데이터 로딩 전에도 같은 자리에 다크 글래스로 먼저 보여 주고 완료되면 실제 카드로 전환 */
  .fc-skel {{ min-height: 210px; }}
  .fc-skel-title {{ margin-top: 2px; font-size: 24px; font-weight: 900; letter-spacing: -0.7px; line-height: 1.26; color: #FBE7AC; word-break: keep-all; }}
  .fc-skel-sub {{ margin-top: 8px; font-size: 12.5px; font-weight: 600; color: #9AA8BD; line-height: 1.5; word-break: keep-all; }}
  .fc-skel-seal {{ flex: 0 0 auto; width: 48px; height: 52px; border-radius: 10px; background: linear-gradient(150deg, rgba(251,231,172,0.28) 0%, rgba(232,197,106,0.10) 100%); border: 1px solid rgba(212,175,55,0.28); animation: fcSkelPulse 1.5s ease-in-out infinite; }}
  .fc-skel-gauge {{ position: relative; height: 10px; margin-top: 20px; border-radius: 999px; background: rgba(212,175,55,0.12); border: 1px solid rgba(255,255,255,0.08); overflow: hidden; }}
  .fc-skel-gauge .fc-skel-shimmer {{ position: absolute; top: 0; bottom: 0; left: 0; width: 45%; border-radius: 999px; background: linear-gradient(90deg, rgba(232,197,106,0.05) 0%, rgba(251,231,172,0.42) 50%, rgba(232,197,106,0.05) 100%); animation: fcSkelMove 1.35s linear infinite; }}
  .fc-skel-pills {{ display: flex; flex-wrap: wrap; gap: 6px; margin-top: 16px; }}
  .fc-skel-pills span {{ display: inline-block; height: 30px; border-radius: 999px; background: rgba(255,255,255,0.07); border: 1px solid rgba(212,175,55,0.18); animation: fcSkelPulse 1.5s ease-in-out infinite; }}
  .fc-skel-pills span:nth-child(1) {{ width: 112px; }}
  .fc-skel-pills span:nth-child(2) {{ width: 86px; animation-delay: .18s; }}
  .fc-skel-pills span:nth-child(3) {{ width: 132px; animation-delay: .36s; }}
  .fc-skel-foot {{ margin-top: 14px; text-align: right; font-size: 9.5px; font-weight: 600; color: var(--fc-sub); opacity: 0.82; line-height: 1.4; word-break: keep-all; }}
  .fc-skel-retry {{ display: block; margin-top: 16px; width: 100%; height: 42px; border: 1px solid rgba(212,175,55,0.42); border-radius: 12px; background: rgba(255,255,255,0.05); color: #F3E7C8; font-family: inherit; font-size: 13px; font-weight: 800; cursor: pointer; }}
  @keyframes fcSkelMove {{ 0% {{ transform: translateX(-110%); }} 100% {{ transform: translateX(230%); }} }}
  @keyframes fcSkelPulse {{ 0%, 100% {{ opacity: 0.55; }} 50% {{ opacity: 1; }} }}
  @media (prefers-reduced-motion: reduce) {{ .fc-skel-seal, .fc-skel-pills span, .fc-skel-gauge .fc-skel-shimmer {{ animation: none; }} }}
  /* 모바일 WebView 호환 fallback: background-clip:text 를 못 쓰는 기기는 금색 단색으로 텍스트를 그린다 */
  @supports not ((-webkit-background-clip: text) or (background-clip: text)) {{
    .fc-brand, .fc-seal-letter, .fc-title {{ background: none; -webkit-text-fill-color: var(--fc-mid); color: var(--fc-mid); }}
  }}
  /* 2단계 성적표 공유 액션 — 카드 바로 아래 · 골드 주 버튼 */
  .fc-share-bar {{ display: none; margin: 0 0 14px; padding: 12px 12px 8px; border-radius: 18px; background: linear-gradient(180deg, rgba(15,23,42,0.94) 0%, rgba(9,14,24,0.94) 100%); border: 1px solid rgba(212,175,55,0.26); box-shadow: 0 12px 26px rgba(6,10,20,0.22), inset 0 1px 0 rgba(255,244,214,0.10); }}
  .fc-share-bar.show {{ display: block; }}
  .fc-share-primary {{ width: 100%; height: 50px; display: inline-flex; align-items: center; justify-content: center; gap: 8px; border: 1px solid rgba(255,244,214,0.55); border-radius: 14px; background: linear-gradient(135deg, #F8E8BC 0%, #E8CA7C 48%, #D0A651 100%); color: #101A2E; font-family: inherit; font-size: 14.5px; font-weight: 900; letter-spacing: -0.2px; cursor: pointer; white-space: nowrap; box-shadow: inset 0 1px 0 rgba(255,255,255,0.55), 0 6px 16px rgba(208,166,81,0.26); -webkit-tap-highlight-color: transparent; }}
  .fc-share-primary:active {{ transform: translateY(1px); }}
  .fc-share-primary svg {{ width: 17px; height: 17px; display: block; flex: 0 0 auto; }}
  .fc-share-row {{ display: flex; gap: 8px; margin-top: 8px; }}
  .fc-share-secondary {{ flex: 1 1 0; min-width: 0; height: 42px; display: inline-flex; align-items: center; justify-content: center; gap: 6px; padding: 0 8px; border: 1px solid rgba(212,175,55,0.34); border-radius: 12px; background: rgba(255,255,255,0.045); color: #F3E7C8; font-family: inherit; font-size: 12.5px; font-weight: 800; cursor: pointer; white-space: nowrap; -webkit-tap-highlight-color: transparent; }}
  .fc-share-secondary:active {{ background: rgba(255,255,255,0.10); }}
  .fc-share-secondary svg {{ width: 14px; height: 14px; display: block; flex: 0 0 auto; color: #E4C982; }}
  .fc-share-compare {{ width: 100%; min-height: 44px; margin-top: 8px; display: inline-flex; align-items: center; justify-content: center; gap: 7px; padding: 8px 10px; border: 1px solid rgba(251,191,36,0.48); border-radius: 12px; background: linear-gradient(135deg, rgba(251,191,36,0.14) 0%, rgba(255,255,255,0.035) 52%, rgba(56,189,248,0.07) 100%); color: #FBE7AC; font-family: inherit; font-size: 12.5px; font-weight: 900; letter-spacing: -0.1px; cursor: pointer; white-space: nowrap; -webkit-tap-highlight-color: transparent; }}
  .fc-share-compare:active {{ background: rgba(251,191,36,0.18); }}
  .fc-share-compare svg {{ width: 15px; height: 15px; display: block; flex: 0 0 auto; color: #FBBF24; }}
  .fc-share-compare-hint {{ margin-top: 5px; text-align: center; font-size: 10.5px; font-weight: 600; color: #8A96AA; line-height: 1.4; word-break: keep-all; }}
  .fc-share-links {{ display: flex; align-items: center; justify-content: center; margin-top: 4px; }}
  .fc-share-link {{ border: none; background: transparent; color: #A9B4C6; font-family: inherit; font-size: 11.5px; font-weight: 700; padding: 7px 4px; cursor: pointer; text-decoration: underline; text-decoration-color: rgba(169,180,198,0.45); text-underline-offset: 3px; -webkit-tap-highlight-color: transparent; white-space: nowrap; }}
  /* 예산×지역 SEO 랜딩 링크 (하단 푸터) */
  .seo-links {{ max-width: 480px; margin: 2px auto 86px; padding: 0 16px; }}
  .seo-links-in {{ background: #FFFFFF; border: 1px solid var(--line); border-radius: 16px; padding: 14px 14px 12px; }}
  .seo-links-title {{ font-size: 12.5px; font-weight: 800; color: var(--text); margin-bottom: 8px; }}
  .seo-links-grid {{ display: flex; flex-wrap: wrap; gap: 6px; }}
  .seo-link {{ display: inline-block; padding: 7px 11px; border-radius: 999px; background: var(--navy); color: #F3E7C8; font-size: 12px; font-weight: 700; text-decoration: none; white-space: nowrap; }}
  .seo-link:active {{ opacity: 0.85; }}
  .seo-links-note {{ margin-top: 9px; font-size: 10.5px; color: var(--muted); font-weight: 600; }}
{V2A_CSS}
  @media (max-width:360px) {{
    .fb-cat {{ font-size:12px; }}
    .fb-sheet {{ padding-left:14px; padding-right:14px; }}
    .preset-box {{ padding:8px 7px 7px; }}
    .preset-chip {{ min-height:56px; padding:7px 2px 6px; }}
    .preset-chip .pc-tag {{ font-size:9px; letter-spacing:0.1px; margin-bottom:2px; }}
    .preset-chip .pc-tag::before {{ width:2.5px; height:2.5px; }}
    .preset-chip .pc-main {{ font-size:13px; }}
    .preset-chip .pc-sub {{ font-size:10.5px; }}
    .pm-label {{ font-size:9.5px; }}
    .preset-more-chip {{ min-height:32px; padding:0 9px; font-size:11px; }}
    .landing-guide {{ padding:8px 8px 9px; }}
    .lg-title {{ font-size:12px; }}
    .lg-cta {{ padding:0 9px; font-size:11px; }}
    .lg-desc {{ font-size:10.5px; }}
    .flex-card {{ padding: 20px 16px 15px; }}
    .fc-title {{ font-size: 30px; }}
    .fc-metric-main {{ font-size: 17.5px; }}
    .fc-metric-sub {{ font-size: 13px; }}
    .fc-brand {{ font-size: 8.5px; letter-spacing: 0.9px; gap: 5px; }}
    .fc-seal {{ width: 42px; height: 46px; }}
    .fc-seal-letter {{ font-size: 15px; }}
    .fc-seal-tier {{ font-size: 6.5px; letter-spacing: 1px; text-indent: 1px; }}
    .fc-gauge-cap {{ font-size: 10px; }}
    .fc-toggle-hint {{ display: none; }}
    .fc-share-bar {{ padding: 10px 10px 6px; border-radius: 16px; }}
    .fc-share-primary {{ height: 48px; font-size: 14px; }}
    .fc-share-secondary {{ height: 40px; font-size: 12px; gap: 5px; }}
    .fc-share-compare {{ min-height: 42px; font-size: 12px; gap: 6px; }}
    .fc-share-compare-hint {{ font-size: 10px; }}
    .fc-share-link {{ font-size: 11px; }}
  }}
</style>
</head>
<body>
<div class="brand-bar">
  <span class="logo"><img class="logo-mark" src="/icon-192.png" width="23" height="23" alt="">내집컷</span>
  <div class="brand-actions">
    <button class="top-search-btn install-entry" id="topInstallBtn" style="border-color:rgba(251,191,36,0.45);color:#FBBF24;" onclick="openInstallGuide()">+ 홈 화면 추가</button>
    <a href="{TELEGRAM_URL}" target="_blank" class="tg-link">08:30 알람 ›</a>
  </div>
</div>

<!-- 홈 화면 설치 한 줄 배너: standalone이거나 한 번 닫으면 다시 뜨지 않음 -->
<div class="pwa-install-banner" id="pwaInstallBanner" role="region" aria-label="홈 화면에 앱 설치">
  <div class="pwa-banner-in" id="pwaBannerDefault">
    <img class="pwa-banner-ico" src="/icon-192.png" width="26" height="26" alt="">
    <div class="pwa-banner-txt" id="pwaBannerTxt">홈 화면에 앱처럼 설치</div>
    <button type="button" class="pwa-banner-btn" id="pwaBannerBtn" onclick="activatePwaBanner()">설치</button>
    <button type="button" class="pwa-banner-close" id="pwaBannerClose" onclick="dismissPwaBanner()" aria-label="설치 안내 닫기">×</button>
  </div>
  <!-- 인앱 브라우저(카톡·스레드·인스타·네이버 등) 전용 안내: 외부 브라우저로 열어야 PWA로 설치할 수 있음 -->
  <div class="pwa-inapp-in" id="pwaInAppBox">
    <div class="pwa-inapp-head">
      <img class="pwa-banner-ico" src="/icon-192.png" width="26" height="26" alt="">
      <div class="pwa-inapp-copy">
        <span class="pwa-inapp-title" id="pwaInAppTitle">지금 인앱 브라우저에서 열려 있어요</span>
        <span class="pwa-inapp-sub" id="pwaInAppSub">외부 브라우저(크롬·삼성 인터넷·사파리)로 열어야 앱으로 설치돼요.</span>
      </div>
      <button type="button" class="pwa-banner-close" id="pwaInAppClose" onclick="dismissPwaBanner()" aria-label="설치 안내 닫기">×</button>
    </div>
    <div class="pwa-inapp-actions" id="pwaInAppActions">
      <button type="button" class="pwa-banner-btn" id="pwaInAppOpenBtn" onclick="openInAppExternal()">외부 브라우저로 열기</button>
      <button type="button" class="pwa-banner-btn pwa-banner-btn-ghost" id="pwaInAppCopyBtn" onclick="copyInAppLink(this)">링크 복사</button>
    </div>
  </div>
</div>

{v2a_home_html}<!-- 상단 딥 네이비 리서치 콘솔 -->
<div class="dark-hero">
  <!-- 크리스마스 시즌 한정: 상단 코너 골드 오너먼트 + 낙하 눈송이/빛 입자 + 홀리데이 배지 (장식용 · pointer-events: none) -->
  <svg class="xmas-ornament xmas-ornament-l" viewBox="0 0 22 64" aria-hidden="true" focusable="false">
    <defs>
      <linearGradient id="xoGoldL" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#FFF6D2"/><stop offset="0.5" stop-color="#F0D27C"/><stop offset="1" stop-color="#B98428"/></linearGradient>
      <linearGradient id="xoRubyL" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#E04747"/><stop offset="0.55" stop-color="#A01919"/><stop offset="1" stop-color="#6B1212"/></linearGradient>
    </defs>
    <g fill="none" stroke="url(#xoGoldL)" stroke-width="1" stroke-linecap="round">
      <path d="M6.5 0V29"/>
      <path d="M12 0V13"/>
      <path d="M2.5 0V7"/>
    </g>
    <path d="M6.5 28.4l1.3 3.1 3.3.4-2.5 2.2.8 3.3-2.9-1.7-2.9 1.7.8-3.3-2.5-2.2 3.3-.4z" fill="url(#xoGoldL)" class="tw"/>
    <circle cx="12" cy="17.5" r="3.1" fill="url(#xoRubyL)" stroke="url(#xoGoldL)" stroke-width="0.8" class="tw tw-b"/>
    <rect x="11.1" y="13.2" width="1.8" height="1.8" rx="0.4" fill="url(#xoGoldL)"/>
    <path d="M2.5 7l1.7 2.3-1.7 2.3-1.7-2.3z" fill="url(#xoGoldL)" opacity="0.9" class="tw-b"/>
  </svg>
  <svg class="xmas-ornament xmas-ornament-r" viewBox="0 0 46 64" aria-hidden="true" focusable="false">
    <defs>
      <linearGradient id="xoGoldR" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#FFF6D2"/><stop offset="0.5" stop-color="#F0D27C"/><stop offset="1" stop-color="#B98428"/></linearGradient>
      <linearGradient id="xoRubyR" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#E04747"/><stop offset="0.55" stop-color="#A01919"/><stop offset="1" stop-color="#6B1212"/></linearGradient>
    </defs>
    <g fill="none" stroke="url(#xoGoldR)" stroke-width="1" stroke-linecap="round">
      <path d="M40 0V27"/>
      <path d="M29 0V15"/>
      <path d="M20 0V6"/>
    </g>
    <path d="M40 26.4l1.5 3.6 3.8.5-2.9 2.5.9 3.8-3.3-2-3.3 2 .9-3.8-2.9-2.5 3.8-.5z" fill="url(#xoGoldR)" class="tw tw-b"/>
    <circle cx="29" cy="19.5" r="3.7" fill="url(#xoRubyR)" stroke="url(#xoGoldR)" stroke-width="0.9" class="tw"/>
    <rect x="28" y="14.5" width="2" height="2" rx="0.5" fill="url(#xoGoldR)"/>
    <path d="M20 6l2 2.7-2 2.7-2-2.7z" fill="url(#xoGoldR)" opacity="0.9" class="tw"/>
  </svg>
  <!-- 부드럽게 낙하하는 눈송이·빛 입자 12개 (크기·투명도·낙하 시간 제각각 6.5~10초) -->
  <div class="xmas-snow" aria-hidden="true">
    <span class="xs" style="--l:6%;--t:18%;--s:3.4px;--o:.80;--d:8.4s;--dl:-6.4s;--sw:10px;"></span>
    <span class="xs xgold" style="--l:13%;--t:62%;--s:5.2px;--o:.66;--d:9.6s;--dl:-9.0s;--sw:-12px;"></span>
    <span class="xs" style="--l:21%;--t:38%;--s:2.8px;--o:.90;--d:6.8s;--dl:-6.5s;--sw:8px;"></span>
    <span class="xs" style="--l:29%;--t:80%;--s:4.2px;--o:.58;--d:10s;--dl:-2.0s;--sw:-10px;"></span>
    <span class="xs xgold" style="--l:38%;--t:12%;--s:3.2px;--o:.76;--d:7.6s;--dl:-1.7s;--sw:12px;"></span>
    <span class="xs" style="--l:47%;--t:52%;--s:4.8px;--o:.55;--d:9.2s;--dl:-3.5s;--sw:-8px;"></span>
    <span class="xs" style="--l:56%;--t:26%;--s:2.6px;--o:.88;--d:6.5s;--dl:-2.3s;--sw:9px;"></span>
    <span class="xs xgold" style="--l:65%;--t:72%;--s:4.0px;--o:.70;--d:8.8s;--dl:-4.7s;--sw:-11px;"></span>
    <span class="xs" style="--l:74%;--t:44%;--s:3.0px;--o:.92;--d:7.2s;--dl:-5.7s;--sw:10px;"></span>
    <span class="xs" style="--l:83%;--t:16%;--s:5.0px;--o:.60;--d:9.8s;--dl:-1.2s;--sw:-9px;"></span>
    <span class="xs xgold" style="--l:90%;--t:58%;--s:3.6px;--o:.78;--d:8s;--dl:-2.3s;--sw:7px;"></span>
    <span class="xs" style="--l:95%;--t:34%;--s:2.8px;--o:.66;--d:6.9s;--dl:-2.3s;--sw:-7px;"></span>
  </div>
  <div class="hero-in">
    <!-- [탭 1] 4단계 원터치 맞춤 찾기 -->
    <div id="viewFilter">
      <div class="hero-eyebrow hero-eyebrow-xmas"><span class="hero-eyebrow-kr">NAEJIPCUT · 직노20퍼센트 RESEARCH</span></div>
      <div class="ny2027-badge-row"><span class="ny2027-badge">{ny2027_hero_svg}<span class="ny2027-badge-txt"><b>2027</b>, 내 현금 컷부터 다시</span></span><span class="ny-kicker">정미년</span></div>
      <div class="xmas-badge-row"><span class="xmas-badge"><svg viewBox="0 0 14 16" aria-hidden="true" focusable="false"><defs><linearGradient id="xbGold" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#FFF8DE"/><stop offset="0.5" stop-color="#F8DA85"/><stop offset="1" stop-color="#C48F2E"/></linearGradient></defs><path d="M7 0.8l1 2.1 2.3.3-1.7 1.6.4 2.3L7 6l-2 1.1.4-2.3L3.7 3.2l2.3-.3z" fill="url(#xbGold)"/><path d="M7 5.2L3.9 9.1h1.7L3.1 12.1h2.5v2.1h2.8v-2.1h2.5L8.4 9.1h1.7L7 5.2z" fill="url(#xbGold)"/><rect x="6.1" y="13.9" width="1.8" height="1.6" rx="0.5" fill="#B98428"/></svg><span>MERRY XMAS · ~12/25</span></span></div>
      <div class="hero-title-wrap"><h2 class="hero-h">내 월급으로 <span>버틸 수 있는</span> 집은?</h2></div>
      <div class="sub-line">내 현금·월급 컷에 딱 드는 집 · 전국 {len(items):,}개 단지 · 매일 08:30 업데이트</div>
      <div class="sub-line ny2027-sub-line">2027년, 내 월급으로 버티는 <span class="ny-em">첫 집 컷</span> · 전국 {len(items):,}개 단지 · 매일 08:30 업데이트</div>

      <div class="preset-box" id="presetBox">
        <div class="landing-guide" id="landingGuide" tabindex="-1" role="region" aria-label="내 조건 10초 비교하기 안내">
          <div class="lg-row">
            <span class="lg-title">내 조건 10초 비교하기</span>
            <button type="button" class="lg-cta" id="landingGuideCta" onclick="openConditionFromGuide()">내 현금·연봉 넣기</button>
          </div>
          <p class="lg-desc">아래 <b>현금 1억 · 생애최초</b>나 <b>현금 2억 · 연봉 6천</b>을 탭하면 바로 내 등급 성적표가 나와요.</p>
          <p class="lg-desc lg-example" id="landingGuideExample">지금 아래 등급표는 입력한 적 없는 <b>기본 조건(현금 2억 · 연봉 6천)</b>으로 계산한 예시예요. 내 현금·연봉을 넣으면 바로 내 등급으로 바뀌어요.</p>
        </div>
        <div class="preset-head"><span class="preset-title">대표 조건 바로 보기</span><span class="preset-hint">탭하면 바로 계산</span></div>
        <div class="preset-chips" role="group" aria-label="대표 조건 바로 보기">
          <button type="button" class="preset-chip" data-preset="cash1_inc5_first" onclick="applyQuickPreset('cash1_inc5_first')" aria-pressed="false"><span class="pc-tag">생애최초 · 무주택</span><span class="pc-main">현금 1억</span><span class="pc-sub">연봉 5천</span></button>
          <button type="button" class="preset-chip" data-preset="cash2_inc6" onclick="applyQuickPreset('cash2_inc6')" aria-pressed="false"><span class="pc-tag">사회초년 · 1인</span><span class="pc-main">현금 2억</span><span class="pc-sub">연봉 6천</span></button>
          <button type="button" class="preset-chip" data-preset="cash3_inc8" onclick="applyQuickPreset('cash3_inc8')" aria-pressed="false"><span class="pc-tag">맞벌이 · 30대</span><span class="pc-main">현금 3억</span><span class="pc-sub">연봉 8천</span></button>
          <button type="button" class="preset-chip" data-preset="cash5_inc10" onclick="applyQuickPreset('cash5_inc10')" aria-pressed="false"><span class="pc-tag">상급지 갈아타기</span><span class="pc-main">현금 5억</span><span class="pc-sub">연봉 1억</span></button>
        </div>
        <div class="preset-more-row" role="group" aria-label="더 큰 현금 6억~20억 바로 보기">
          <span class="pm-label" aria-hidden="true">더 큰 현금</span>
          <div class="preset-more-scroll">
            <button type="button" class="preset-more-chip" data-more-preset="cash6" onclick="applyCashStripPreset('cash6')" aria-pressed="false">6억</button>
            <button type="button" class="preset-more-chip" data-more-preset="cash8" onclick="applyCashStripPreset('cash8')" aria-pressed="false">8억</button>
            <button type="button" class="preset-more-chip" data-more-preset="cash10" onclick="applyCashStripPreset('cash10')" aria-pressed="false">10억</button>
            <button type="button" class="preset-more-chip" data-more-preset="cash12" onclick="applyCashStripPreset('cash12')" aria-pressed="false">12억</button>
            <button type="button" class="preset-more-chip" data-more-preset="cash14" onclick="applyCashStripPreset('cash14')" aria-pressed="false">14억</button>
            <button type="button" class="preset-more-chip" data-more-preset="cash16" onclick="applyCashStripPreset('cash16')" aria-pressed="false">16억</button>
            <button type="button" class="preset-more-chip" data-more-preset="cash18" onclick="applyCashStripPreset('cash18')" aria-pressed="false">18억</button>
            <button type="button" class="preset-more-chip" data-more-preset="cash20" onclick="applyCashStripPreset('cash20')" aria-pressed="false">20억</button>
          </div>
        </div>
      </div>

      <div class="filter-summary-bar" id="filterSummaryBar">
        <div class="fs-text" id="filterSummaryText">-</div>
        <button type="button" class="fs-share-btn" id="filterSummaryShareBtn" onclick="copyConditionLink()" title="현재 조건을 담은 공유 링크 복사">🔗 복사</button>
        <button type="button" class="fs-edit-btn" id="filterEditBtn" onclick="expandFilterPanel()">조건 변경</button>
      </div>
      <div class="filter-panel-wrap" id="filterPanelWrap">
      <div class="step-card" id="filterPanel">
        <div class="step-block">
          <div class="step-lbl"><span class="step-num">01</span>매수 방식</div>
          <div class="seg-2">
            <button class="seg-btn active" id="m-LIVE" onclick="setMode('LIVE')">실거주 (대출포함)</button>
            <button class="seg-btn" id="m-GAP" onclick="setMode('GAP')">전세 낀 갭투자</button>
          </div>
        </div>

        <div class="step-block">
          <div class="step-lbl"><span class="step-num">02</span>지역 선택</div>
          <!-- 43행: 경기·인천 분리 — 누를 때마다 여러 대분류를 함께 고를 수 있고(경기+인천 = 예전 METRO 와 호환), 고른 대분류의 시·군·구를 아래에서 다중 선택한다 -->
          <div class="pill-grid-5" style="display:grid;grid-template-columns:repeat(5,1fr);gap:6px;">
            <button class="reg-btn active" data-r="ALL" aria-pressed="true" onclick="toggleRegion('ALL')">전국</button>
            <button class="reg-btn" data-r="SEOUL" aria-pressed="false" onclick="toggleRegion('SEOUL')">서울</button>
            <button class="reg-btn" data-r="GYEONGGI" aria-pressed="false" onclick="toggleRegion('GYEONGGI')">경기</button>
            <button class="reg-btn" data-r="INCHEON" aria-pressed="false" onclick="toggleRegion('INCHEON')">인천</button>
            <button class="reg-btn" data-r="BUSAN" aria-pressed="false" onclick="toggleRegion('BUSAN')">부산</button>
          </div>
          <div class="pill-grid-5" style="display:grid;grid-template-columns:repeat(5,1fr);gap:6px;margin-top:6px;">
            <button class="reg-btn" data-r="DAEGU" aria-pressed="false" onclick="toggleRegion('DAEGU')">대구</button>
            <button class="reg-btn" data-r="DAEJEON" aria-pressed="false" onclick="toggleRegion('DAEJEON')">대전</button>
            <button class="reg-btn" data-r="GWANGJU" aria-pressed="false" onclick="toggleRegion('GWANGJU')">광주</button>
            <button class="reg-btn" data-r="ULSAN" aria-pressed="false" onclick="toggleRegion('ULSAN')">울산</button>
            <button class="reg-btn" data-r="LOCAL" aria-pressed="false" onclick="toggleRegion('LOCAL')">기타 지방</button>
          </div>
          <div class="reg-sgg" id="regSggBox" hidden>
            <div class="reg-sgg-head">
              <span class="reg-sgg-lbl" id="regSggLbl">시·군·구</span>
              <span class="reg-sgg-hint">여러 개 선택 가능 · 저장됨</span>
              <button type="button" class="reg-sgg-clear" id="regSggClear" onclick="clearSggs()" hidden>선택 해제</button>
            </div>
            <div class="reg-sgg-chips" id="regSggChips" role="group" aria-label="시·군·구 다중 선택"></div>
            <div class="reg-sgg-sum" id="regSggSum"></div>
          </div>
          <div class="hh300-row">
            <button type="button" class="hh300-toggle active" id="hh300Toggle" onclick="toggleHh300()">✓ 300세대+ 환금성 추천</button>
            <span class="hh300-hint">기본 ON · 누르면 해제</span>
          </div>
        </div>

        <div class="step-block step-area" id="stepAreaBlock">
          <div class="step-lbl"><span class="step-num">03</span>평형대 (전용면적 구간 · 여러 개 선택)</div>
          <!-- PR #69 후속: 결과 화면 필터와 같은 curAreaB 를 쓰는 선택 칩 — 어디서 바꿔도 양방향으로 같이 켜진다 -->
          <div class="area-filter-chips" id="inputAreaChips" role="group" aria-label="평형대·전용면적 구간 선택"></div>
        </div>

        <div class="step-block">
          <div class="step-lbl"><span class="step-num">04</span>보유 현금 (취득세·중개보수 포함 실부담)</div>
          <div class="pill-grid-3">
            <button class="bud-btn" data-v="10000" onclick="setPresetCash(10000)">1억 이하</button>
            <button class="bud-btn active" data-v="20000" onclick="setPresetCash(20000)">2억 이하</button>
            <button class="bud-btn" data-v="30000" onclick="setPresetCash(30000)">3억 이하</button>
            <button class="bud-btn" data-v="50000" onclick="setPresetCash(50000)">5억 이하</button>
            <button class="bud-btn" data-v="100000" onclick="setPresetCash(100000)">10억 이하</button>
            <button class="bud-btn" id="btnCustomCash" onclick="toggleCustomCash()">직접 입력</button>
          </div>
          <div class="custom-cash-wrap" id="customCashWrap">
            <div class="cc-top">
              <span class="cc-human" id="customCashLabel">2억 원</span>
              <div class="cc-input">
                <input type="number" id="cashNum" value="20000" min="0" max="300000" step="1000" oninput="onCustomCashInput()">
                <span style="font-size:12px;color:#94A3B8;font-weight:700;">만 원</span>
              </div>
            </div>
            <input type="range" id="cashRange" min="0" max="300000" step="1000" value="20000" oninput="onCustomRangeInput()">
          </div>
        </div>
        <div class="step-block" style="margin-top:12px;">
          <div class="step-lbl"><span class="step-num">05</span>보유 주택 수 (LTV(집값 대비 대출한도) 자동반영)</div>
          <div class="pill-grid-4" style="display:grid;grid-template-columns:repeat(4,1fr);gap:6px;">
            <button class="bud-btn house-btn active" data-h="1" onclick="setHouses(1)">무주택·1주택</button>
            <button class="bud-btn house-btn" data-h="2" onclick="setHouses(2)">2주택</button>
            <button class="bud-btn house-btn" data-h="3" onclick="setHouses(3)">3주택 (8.4%)</button>
            <button class="bud-btn house-btn" data-h="4" onclick="setHouses(4)">4주택+ (12.4%)</button>
          </div>
          <div class="loan-first-row">
            <button type="button" class="bud-btn first-home-btn" id="firstHomeBtn" onclick="toggleFirstHome()" aria-pressed="false">생애최초 무주택 (지방 80% · 수도권 70%)</button>
          </div>
          <div class="loan-hint" id="loanRuleHint">LTV · 비규제 70% / 규제지역(토허제) 무주택·처분조건부 1주택 40%(시가별 6·4·2억 상한) · 규제지역 2주택 이상 0%</div>
        </div>

        <div class="step-block" style="margin-top:12px;">
          <div class="step-lbl"><span class="step-num">06</span>연소득 기준 (DSR(연소득 대비 상환비율) 40% 반영)</div>
          <!-- 디폴트 효과: 현금 2억 · 연봉 6천(사회초년·1인 대표 조건)이 미리 선택된 상태 — 6천만 칩 추가(3×2) -->
          <div class="pill-grid-3">
            <button class="bud-btn inc-btn" data-inc="5000" onclick="setIncome(5000)">5천만</button>
            <button class="bud-btn inc-btn active" data-inc="6000" onclick="setIncome(6000)">6천만</button>
            <button class="bud-btn inc-btn" data-inc="7000" onclick="setIncome(7000)">7천만</button>
            <button class="bud-btn inc-btn" data-inc="10000" onclick="setIncome(10000)">1억</button>
            <button class="bud-btn inc-btn" data-inc="15000" onclick="setIncome(15000)">1.5억</button>
            <button class="bud-btn inc-btn" data-inc="0" onclick="setIncome(0)">제한없음</button>
          </div>
        </div>

        <div class="step-block">
          <div class="step-lbl"><span class="step-num">07</span>우선 볼 기준 (매매가 높은 상급지순)</div>
          <div class="seg-2">
            <button class="goal-btn active" data-g="MAX" onclick="setGoal('MAX')">최대 가능 (고가순)</button>
            <button class="goal-btn" data-g="REBOUND" onclick="setGoal('REBOUND')">알짜반등 (낙폭+전세)</button>
            <button class="goal-btn" data-g="BARGAIN" onclick="setGoal('BARGAIN')">급매 중 최고가</button>
            <button class="goal-btn" data-g="SURGE" onclick="setGoal('SURGE')">상한돌파</button>
            <button class="goal-btn" data-g="SAFE" onclick="setGoal('SAFE')">전세가율 안전</button>
            <button class="goal-btn" data-g="NEWBIG" onclick="setGoal('NEWBIG')">신축·대단지 (환금성)</button>
          </div>
        </div>
        <div class="filter-apply-row">
          <button type="button" class="filter-apply-btn" id="filterApplyBtn" onclick="collapseFilterPanel()">✓ 조건 적용하고 단지 목록 보기</button>
          <button type="button" class="filter-share-btn" id="filterShareBtn" onclick="copyConditionLink()">🔗 내 조건 링크 복사</button>
          <button type="button" class="filter-share-btn" id="saveCondBtn" onclick="saveMyCondition()">⭐ 내 조건 저장하기</button>
        </div>
        <div style="font-size:11px;color:#94A3B8;text-align:center;margin-top:8px;line-height:1.5;">입력한 조건은 이 브라우저에만 저장되고, 현금·연소득 금액은 서버로 보내지 않습니다. 방문·사용 횟수만 익명으로 집계합니다.</div>
      </div>
      </div>
    </div>

    <!-- [탭 2] 분리된 단지 검색 화면 -->
    <div id="viewSearch" style="display:none;">
      <div class="hero-eyebrow">DIRECT SEARCH · 내집컷</div>
      <h2 class="hero-h">단지명 · 지역 <span>직접 검색</span></h2>
      <div class="sub-line">예산 제한 없이 전국 {len(items):,}개 단지를 바로 조회합니다</div>
      <div class="search-card">
        <input type="text" id="qInput" placeholder="단지명, 구, 동 입력 (예: 해운대센트럴푸르지오)" oninput="renderAll()">
        <div class="quick-tags">
          <button class="q-tag" onclick="quickSearch('해운대구')">해운대구</button>
          <button class="q-tag" onclick="quickSearch('수영구')">수영구</button>
          <button class="q-tag" onclick="quickSearch('강남구')">강남구</button>
          <button class="q-tag" onclick="quickSearch('분당구')">분당구</button>
          <button class="q-tag" onclick="quickSearch('래미안')">래미안</button>
        </div>
      </div>
    </div>

    <!-- [탭 3] 관심 단지 헤더 -->
    <div id="viewFavHead" style="display:none;">
      <div class="hero-eyebrow">MY WATCHLIST · 내집컷</div>
      <h2 class="hero-h">내 <span>관심 단지</span> 보관함</h2>
      <div class="sub-line">기기에 저장된 단지의 실부담금과 급매 점수를 비교하세요</div>
    </div>
  </div>
</div>

<!-- 임장 비교 진입 바: 저장·체크한 임장 단지가 있을 때만 표시 -->
<div class="ij-quick-wrap" id="imjangQuickBar" hidden>
  <button type="button" class="ij-quick-btn" id="imjangQuickBtn" aria-haspopup="dialog" aria-controls="ijGlobalBackdrop">
    <span class="ij-quick-kicker" aria-hidden="true">임장</span>
    <span class="ij-quick-txt"><strong>임장 비교·판단</strong><small id="imjangQuickSub">담은 단지 비교표 보기</small></span>
    <span class="ij-quick-arrow" aria-hidden="true">→</span>
  </button>
</div>

<!-- 하단 결과 단지 목록 -->
<div class="container" id="listSection">
  <section id="flexCard" class="flex-card" role="region" aria-label="내 조건 등급표"></section>
  <div id="flexShareBar" class="fc-share-bar" role="group" aria-label="성적표 공유">
    <button type="button" class="fc-share-primary" id="flexShareBtn" onclick="shareFlexReport()"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 15V3"/><path d="M7 8l5-5 5 5"/><path d="M5 13v6a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-6"/></svg><span>성적표 이미지 공유</span></button>
    <div class="fc-share-row">
      <button type="button" class="fc-share-secondary" id="flexSaveBtn" onclick="saveFlexReportImage()"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 3v12"/><path d="M7 10l5 5 5-5"/><path d="M5 21h14"/></svg><span>성적표 이미지 저장</span></button>
      <button type="button" class="fc-share-secondary" id="flexCopyBtn" onclick="copyFlexReportText(false)"><span>공유 문구 복사</span></button>
    </div>
    <button type="button" class="fc-share-compare" id="flexCompareBtn" onclick="copyFlexCompareLink()"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M16 3l4 4-4 4"/><path d="M20 7H8a4 4 0 0 0-4 4"/><path d="M8 21l-4-4 4-4"/><path d="M4 17h12a4 4 0 0 0 4-4"/></svg><span>배우자·친구와 조건 비교하기</span></button>
    <div class="fc-share-compare-hint">현금·연봉 금액은 담지 않고, 지역·조건만 링크에 담아요</div>
    <div class="fc-share-links">
      <button type="button" class="fc-share-link" id="flexCopyLinkBtn" onclick="copyFlexReportText(true)">링크 포함해 복사 (Threads · 카톡용)</button>
    </div>
  </div>
  <div class="rule-banner" id="ruleBanner">판정 기준: 실부담금 이하 중 KB일반가 높은 순 · 토허제 반영</div>
  <div class="status-line" id="statusLine">불러오는 중...</div>
  <div id="newOpenBanner" class="new-open-banner"></div>
  <div id="thresholdCard" class="threshold-card"></div>
  <div id="subFilterWrap">
          <div class="sub-filter-bar">
            <select id="sggSelect" class="sub-sel" onchange="onSubFilterChange()">
              <option value="ALL">시·군·구 전체</option>
            </select>
            <button type="button" class="adv-toggle-btn" id="advToggleBtn" onclick="toggleAdvPanel()">세부 필터 ▾</button>
            <select id="sortSelect" class="sub-sel" onchange="onSubFilterChange()">
              <option value="DEFAULT">기본 정렬</option>
              <option value="SCORE">급매 점수순</option>
              <option value="PRICE_DESC">매매가 높은순</option>
              <option value="PRICE_ASC">매매가 낮은순</option>
              <option value="BURDEN_ASC">실부담금 낮은순</option>
              <option value="J_ASC">전세가율 낮은순</option>
              <option value="YEAR_DESC">최신 연식순</option>
            </select>
          </div>
          <div class="adv-panel" id="advPanel">
            <div class="adv-item">
              <label>연식</label>
              <select id="ageSelect" class="sub-sel" onchange="onSubFilterChange()">
                <option value="ALL">전체</option>
                <option value="5">5년 이내</option>
                <option value="10">10년 이내</option>
                <option value="15">15년 이내</option>
                <option value="20P">20년 이상</option>
              </select>
            </div>
            <div class="adv-item">
              <label>세대수</label>
              <select id="hhSelect" class="sub-sel" onchange="onSubFilterChange()">
                <option value="0">전체</option>
                <option value="300">300세대 이상</option>
                <option value="500">500세대 이상</option>
                <option value="1000">1,000세대 이상</option>
              </select>
            </div>
            <div class="adv-item">
              <label>매매가대</label>
              <select id="priceSelect" class="sub-sel" onchange="onSubFilterChange()">
                <option value="ALL">전체</option>
                <option value="U5">5억 이하</option>
                <option value="5T9">5~9억</option>
                <option value="9T15">9~15억</option>
                <option value="O15">15억 초과</option>
              </select>
            </div>
          </div>
  </div>
  <!-- 2026-12-31 14:40 건의: 평형대·전용면적 구간 필터 — 맞춤 찾기·단지 검색·관심 단지 목록 위에 항상 보인다 -->
  <div class="area-filter" id="areaFilterBar" role="region" aria-label="평형대·전용면적 구간 필터"></div>
  <div class="card-list" id="cardList"></div>
  <button class="more-btn" id="moreBtn" onclick="loadMore()" style="display:none;">단지 더 보기</button>
</div>

{landing_footer_html}
<!-- 2개 단지 VS 비교 플로팅 바 -->
<div class="compare-bar" id="compareBar">
  <div class="cmp-bar-info">
    <div class="cmp-bar-title" id="cmpBarTitle">⚖️ 비교함 0/2</div>
    <div class="cmp-bar-names" id="cmpBarNames"></div>
  </div>
  <button type="button" class="cmp-bar-clear" onclick="clearCompare()" title="비교함 비우기">✕</button>
  <button type="button" class="cmp-bar-go" id="cmpBarGo" onclick="openCompare()" disabled>1개 더 담기</button>
</div>

<!-- 하단 고정 탭바 (딥 네이비 + 골드, 위아래 정중앙 정렬) -->
<nav class="bottom-nav">
  <button class="b-tab active" id="tab-FILTER" onclick="setView('FILTER')">
    <svg viewBox="0 0 24 24"><line x1="4" y1="6" x2="20" y2="6"/><line x1="4" y1="12" x2="14" y2="12"/><line x1="4" y1="18" x2="10" y2="18"/></svg>
    <span>맞춤 찾기</span>
  </button>
  <button class="b-tab" id="tab-SEARCH" onclick="setView('SEARCH')">
    <svg viewBox="0 0 24 24"><circle cx="11" cy="11" r="7"/><line x1="21" y1="21" x2="16.65" y2="16.65"/></svg>
    <span>단지 검색</span>
  </button>
  <button class="b-tab" id="tab-FAV" onclick="setView('FAV')">
    <svg viewBox="0 0 24 24"><path d="M19 21l-7-5-7 5V5a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2z"/></svg>
    <span id="favTabTxt">관심 단지</span>
  </button>
  <button type="button" class="b-tab b-tab-fb" id="tab-FEEDBACK" onclick="openFeedback()" aria-label="건의하기">
    <svg viewBox="0 0 24 24"><path d="M21 15a2 2 0 0 1-2 2H8l-4 4V5a2 2 0 0 1 2-2h13a2 2 0 0 1 2 2z"/></svg>
    <span>건의하기</span>
  </button>
</nav>


<!-- 홈 화면 앱 설치 가이드 모달 (iOS Safari · 인앱 브라우저 · Android) -->
<div class="pwa-guide-backdrop" id="installModal" onclick="closeInstallGuide()">
  <div class="pwa-guide-card" role="dialog" aria-modal="true" aria-labelledby="pwaGuideTitle" onclick="event.stopPropagation()">
    <div class="pwa-guide-top">
      <div class="pwa-guide-eyebrow" id="pwaGuideEyebrow">HOME SCREEN · APP INSTALL</div>
      <button type="button" class="pwa-guide-close" onclick="closeInstallGuide()" aria-label="닫기">✕</button>
    </div>
    <div class="pwa-guide-app">
      <span class="pwa-guide-icon-wrap"><img class="pwa-guide-icon" src="/icon-192.png" width="56" height="56" alt="내집컷 앱 아이콘"></span>
      <span class="pwa-guide-app-txt">
        <strong class="pwa-guide-name">내집컷</strong>
        <span class="pwa-guide-sub">내 예산·월급 컷에 딱 들어오는 집 · 홈 화면 앱</span>
      </span>
    </div>
    <h2 class="pwa-guide-title" id="pwaGuideTitle">홈 화면에 앱처럼 추가하기</h2>
    <div class="pwa-guide-notice" id="pwaGuideNotice" role="note"></div>
    <ol class="pwa-guide-steps" id="pwaGuideSteps"></ol>
    <div class="pwa-guide-actions" id="pwaGuideActions"></div>
    <button type="button" class="pwa-guide-confirm" id="pwaGuideConfirm" onclick="closeInstallGuide()">확인</button>
    <div class="pwa-guide-foot">크롬 · 삼성 인터넷 · 사파리 모두 지원해요 · 설치하면 주소창 없이 앱처럼 전체 화면으로 열려요.</div>
  </div>
</div>

<!-- 프리미엄 다크 바텀시트 (골드·시안·퍼플 포인트) -->
<div class="sheet-backdrop" id="sheetBackdrop" onclick="closeSheet()">
  <div class="sheet sheet-detail" onclick="event.stopPropagation()">
    <div class="sheet-handle"></div>
    <div class="sheet-head">
      <div>
        <div style="font-size:12px;color:#FBBF24;font-weight:800;margin-bottom:2px;" id="shLoc">-</div>
        <div id="shTypes" class="sh-types"></div>
        <h2 style="font-size:21px;font-weight:900;color:#FFFFFF;" id="shName">-</h2>
      </div>
      <button class="sheet-close" onclick="closeSheet()">✕</button>
    </div>

    <div class="sec-box gold-b">
      <h4>01. 실부담금 내역 (전용 <span id="shArea">-</span>㎡ · <span id="shPyeong">-</span> 기준)</h4>
      <div class="kv"><span id="shSaleLbl">KB 매매 일반가 ({NOW_STR})</span><strong id="shSale">-</strong></div>
      <div class="kv"><span id="shDeductLbl">대출 가능액 (LTV 70%)</span><strong id="shDeduct">-</strong></div>
      <div class="sh-loan-note" id="shLoanNote" style="display:none"></div>
      <div class="real-cash-box" id="shRealBox">
        <div class="real-cash-lbl">💎 진짜 필요 현금 <span>(취득세·복비 포함 추정)</span></div>
        <div class="real-cash-main" id="shRealCash">-</div>
        <div class="real-cash-sub" id="shRealBreak">-</div>
        <div class="real-cash-tbl">
          <div class="kv"><span id="shRealEquityLbl">자기자본 (매매가 - 대출한도)</span><strong id="shRealEquity">-</strong></div>
          <div class="kv"><span>취득세·교육세·농특세 (추정)</span><strong id="shRealTax">-</strong></div>
          <div class="kv"><span>중개보수 (추정)</span><strong id="shRealFee">-</strong></div>
        </div>
        <div class="real-cash-note" id="shRealNote">-</div>
      </div>
    </div>

    <div class="sec-box">
      <h4>02. 급매 점수 (<span id="shScore">-</span>점 / 100점)</h4>
      <div class="kv"><span>시세 대비 할인·낙폭 (50점)</span><strong id="shPtsDisc">-</strong></div>
      <div class="kv"><span>전세가율 안전마진 (30점)</span><strong id="shPtsJ">-</strong></div>
      <div class="kv"><span>단지 세대수·환금성 (20점)</span><strong id="shPtsHh">-</strong></div>
      <div style="font-size:13px;color:#38BDF8;font-weight:700;margin-top:8px;" id="shReason">-</div>
    </div>

    <div class="sec-box purple-b">
      <h4>03. 전세가율 · 최근 실거래</h4>
      <div class="kv"><span id="shJeonseLbl">KB 전세 · 전세가율</span><strong id="shJeonse">-</strong></div>
      <div class="kv"><span>최근 국토부 실거래가</span><strong id="shRt">-</strong></div>
    </div>

    <div class="sec-box" id="shWarnBox">
      <h4>04. 위험 점검</h4>
      <div style="font-size:14px;font-weight:700;" id="shWarnTxt">-</div>
    </div>

    <div class="sec-box gold-b" id="shStressBox">
      <h4>05. 월급·금리 스트레스 (버틸 수 있는 집?)</h4>
      <div class="kv"><span>적용 월 실수령액</span><strong id="shStNet">-</strong></div>
      <div class="kv"><span>기준 금리 4.0% (30년)</span><strong id="shStBase">-</strong></div>
      <div class="kv"><span>금리 +1%p (5.0%)</span><strong id="shStP1">-</strong></div>
      <div class="kv"><span>금리 +2%p (6.0%)</span><strong id="shStP2">-</strong></div>
      <div style="font-size:14px;font-weight:800;margin-top:8px;" id="shStVerdict">-</div>
      <div style="font-size:11px;color:#94A3B8;margin-top:4px;">원리금균등상환 표준 PMT 공식 · 실수령액은 jikno20-tax(?net=) 연동 가능</div>
    </div>

    <div class="sec-box" id="shLinksBox">
      <h4>06. 실매물 · 지도 바로가기</h4>
      <div class="ext-links">
        <a class="ext-link naver" id="shLinkNaver" href="#" target="_blank" rel="noopener noreferrer">네이버 부동산 ↗</a>
        <a class="ext-link hogang" id="shLinkHogang" href="#" target="_blank" rel="noopener noreferrer">호갱노노 ↗</a>
        <a class="ext-link kakao" id="shLinkKakao" href="#" target="_blank" rel="noopener noreferrer">카카오맵 ↗</a>
      </div>
      <div style="font-size:11px;color:#94A3B8;margin-top:7px;">단지명과 지역명으로 검색 결과를 엽니다 · 실제 매물 호가는 해당 서비스에서 확인</div>
    </div>

    <div class="sec-box gold-b sh-imjang-box" id="shImjangBox">
      <h4>07. 임장 준비팩</h4>
      <a class="sheet-imjang-link" id="shImjangLink" href="#">
        <span class="sh-imjang-kicker" aria-hidden="true">임장</span>
        <span class="sh-imjang-copy">
          <strong>이 집, 임장 준비하기 <span class="sh-imjang-arrow" aria-hidden="true">↗</span></strong>
          <small>현장 체크 10개 · 중개사 문자 복사</small>
        </span>
      </a>
      <button type="button" class="sh-imjang-save" id="shImjangSaveBtn" onclick="toggleSheetImjang()" aria-pressed="false"><span id="shImjangSaveTxt">임장 대상으로 담기</span></button>
    </div>

    <!-- [내집 순위] 시트 진입 — 기존 '리서치 카드 저장'과 헷갈리지 않게 샴페인 골드 전용 버튼 1개(시트 상단 중복 없음) -->
    <button type="button" class="sheet-rank-btn" id="shRankBtn" onclick="v2aOpenRankFromSheet()"><span class="sh-rank-badge" aria-hidden="true">내집</span><span>내집 순위 카드</span><span class="sh-rank-sub">전국·구 상위 %</span><span class="sh-rank-go" aria-hidden="true">→</span></button>

    <div style="display:grid;grid-template-columns:1fr 1.25fr;gap:8px;margin-top:8px;">
      <button class="sheet-save-btn" style="margin-top:0;background:#1E293B;color:#F8FAFC;border:1px solid #334155;" id="shSaveBtn" onclick="toggleSheetFav()">관심 단지 저장</button>
      <button class="sheet-save-btn" style="margin-top:0;background:linear-gradient(135deg,#FBBF24,#38BDF8);color:#070B14;" onclick="downloadCardImage()">리서치 카드 저장</button>
    </div>
    <button class="sheet-save-btn" id="shCompareBtn" style="margin-top:8px;background:#1E293B;color:#38BDF8;border:1px solid rgba(56,189,248,0.45);" onclick="toggleSheetCompare()">⚖️ 이 단지 비교 담기</button>
    <button class="sheet-save-btn" id="shShareLinkBtn" style="margin-top:8px;background:#1E293B;color:#F8FAFC;border:1px solid rgba(255,255,255,0.22);" onclick="shareSheetLink()">🔗 이 단지·내 조건 공유하기</button>
    <div style="text-align:center;font-size:11.5px;color:#94A3B8;margin-top:8px;">가족·배우자 공유 및 블로그·스레드 첨부용 직노20퍼센트 리서치 카드가 저장됩니다</div>
    <div class="sh-cpa-wrap" id="shCpaBox">
      <a class="sh-cpa-banner" id="shCpaLink" href="https://dbdbdeep.com/ma/link.php?lncd=S00280362TC06187025T" target="_blank" rel="noopener noreferrer sponsored" onclick="trackCpaClick()">
        <span class="sh-cpa-btxt">
          <span class="sh-cpa-tag">광고 · 제휴 링크</span>
          <strong class="sh-cpa-btitle">모두이사 무료 견적 →</strong>
          <span class="sh-cpa-disc">이 링크로 상담을 신청하면 내집컷이 수수료를 받아요. (마케팅이즈 이벤트 참여)</span>
        </span>
        <span class="sh-cpa-go" aria-hidden="true"><svg viewBox="0 0 24 24"><path d="M5 12h13"/><path d="m12.5 6 6 6-6 6"/></svg></span>
      </a>
      <p class="sh-cpa-note">연봉·현금·지역·단지명 전달 없음 · 이름·연락처는 모두이사에서 직접 입력</p>
    </div>
  </div>
</div>

<!-- 2개 단지 VS 비교 모달 -->
<div class="sheet-backdrop" id="compareBackdrop" onclick="closeCompare()">
  <div class="sheet" onclick="event.stopPropagation()" style="max-height:92vh;">
    <div class="sheet-handle"></div>
    <div class="sheet-head" style="margin-bottom:10px;">
      <div>
        <div style="font-size:12px;color:#FBBF24;font-weight:800;margin-bottom:2px;">HEAD TO HEAD · 직노20퍼센트 RESEARCH</div>
        <h2 style="font-size:21px;font-weight:900;color:#FFFFFF;">⚖️ 2개 단지 VS 비교</h2>
      </div>
      <button class="sheet-close" onclick="closeCompare()">✕</button>
    </div>
    <div id="compareBody"></div>
    <div style="text-align:center;font-size:11px;color:#94A3B8;margin-top:8px;">✓ 표시는 해당 항목에서 더 유리한 단지입니다 · 취득세·중개보수·대출한도는 추정치</div>
  </div>
</div>

<!-- 건의하기 모달 -->
<div class="sheet-backdrop" id="feedbackBackdrop" onclick="closeFeedback()">
  <div class="sheet fb-sheet" role="dialog" aria-modal="true" aria-labelledby="fbTitle" onclick="event.stopPropagation()">
    <div class="sheet-handle"></div>
    <div class="sheet-head">
      <div>
        <div class="fb-eyebrow">FEEDBACK · 의견 보내기</div>
        <h2 class="fb-title" id="fbTitle">건의하기</h2>
      </div>
      <button type="button" class="sheet-close" onclick="closeFeedback()" aria-label="닫기">✕</button>
    </div>
    <div class="fb-lead">불편한 점이나 아쉬운 점을 남겨 주세요. 로그인 없이 바로 보낼 수 있어요.</div>
    <div class="fb-field">
      <div class="fb-label">건의 유형</div>
      <div class="fb-cats" role="group" aria-label="건의 유형">
        <button type="button" class="fb-cat active" data-fb-cat="feature" aria-pressed="true" onclick="setFeedbackCategory('feature')">기능 건의</button>
        <button type="button" class="fb-cat" data-fb-cat="data" aria-pressed="false" onclick="setFeedbackCategory('data')">데이터 오류</button>
        <button type="button" class="fb-cat" data-fb-cat="other" aria-pressed="false" onclick="setFeedbackCategory('other')">기타</button>
      </div>
    </div>
    <div class="fb-field">
      <div class="fb-label-row">
        <label class="fb-label" for="fbContent">건의 내용</label>
        <span class="fb-count" id="fbCount">0 / 500</span>
      </div>
      <textarea id="fbContent" class="fb-textarea" rows="5" maxlength="500" placeholder="예: 단지 카드에서 실거래가가 오래됐을 때 표시가 있으면 좋겠어요" oninput="updateFeedbackCount()"></textarea>
    </div>
    <div class="fb-context">
      <div class="fb-context-lbl">함께 전달되는 정보</div>
      <div class="fb-context-val" id="fbContextText">-</div>
    </div>
    <div class="fb-error" id="fbError" role="alert"></div>
    <button type="button" class="fb-submit" id="fbSubmitBtn" onclick="submitFeedback()">건의 보내기</button>
    <div class="fb-privacy">이름·연락처는 받지 않습니다. 건의 내용과 현재 조건만 저장돼요.</div>
  </div>
</div>

<!-- 공유 링크 복사 토스트 -->
<div class="app-toast" id="appToast" role="status" aria-live="polite"></div>
<div id="imjangGlobalMount"></div>

<script>
window.DATA_DATE = "{NOW_STR}";
window.SEED_ROWS = {seed_json};
</script>
{v2a_signal_snapshot_html}<script src="app.js?v={app_js_ver}"></script>
<script src="/imjang.js?v={ij_js_ver}" defer></script>
{lite_tag}<script src="data.js?v={data_js_ver}" defer onerror="window.onFullRowsFailed&&window.onFullRowsFailed()" type="text/plain" id="fullDataLazy" data-lazy="full-rows"></script>
</body>
</html>"""
    # 크리스마스 시즌(KST 2026-12-25)이 끝난 빌드에서는 홀리데이 배지·장식 마크업·CSS를 내보내지 않는다
    html = strip_xmas_offseason_html(html)
    return full_js, html

# 평형대·전용면적 구간(2026-12-31 14:40 건의) — app.js AREA_BANDS 와 같은 경계·비트.
# [lo, hi) 구간이고 59.9/60.0 · 84.x/85.0 · 114.9/115.0 처럼 같은 평형의 0.1㎡ 차이가 경계를 넘지 않게 0.05 여유.
AREA_BAND_BOUNDS = [
    ("S", 1, 0.0, 60.05),
    ("M", 2, 60.05, 84.0),
    ("G", 4, 84.0, 86.0),
    ("L", 8, 86.0, 115.05),
    ("XL", 16, 115.05, float("inf")),
]


def area_band_bit(area_m2):
    try:
        a = float(area_m2 or 0)
    except (TypeError, ValueError):
        return 0
    if not (a > 0):
        return 0
    for _k, bit, lo, hi in AREA_BAND_BOUNDS:
        if lo <= a < hi:
            return bit
    return 0


def area_band_mask(row):
    """행(29칸)이 가진 모든 타입의 전용면적을 평형대 비트마스크로 — data-lite 의 am 열."""
    mask = 0
    for t in (row[28] if len(row) > 28 else None) or []:
        try:
            mask |= area_band_bit(t[0])
        except (TypeError, IndexError):
            continue
    if not mask and len(row) > 25:
        mask |= area_band_bit(row[25])
    return mask


def build_lite_data_js(rows_data):
    """첫 화면 등급표·건수·목록 카드에 필요한 20개 필드 + 평형대 비트마스크(am)를 담은 열(column) 기반 경량 인덱스(data-lite.js).

    - data.js(window.FULL_ROWS, 29칸 행 그대로)는 100% 호환 유지하고, 이 파일은 먼저 로드해
      app.js의 expandLiteRows()가 같은 29칸 모양으로 펼쳐 기존 계산·렌더 함수를 그대로 쓴다.
    - 반복 문자열(지역·시군구·태그·상태)과 날짜·준공연월은 사전(dict) 인덱스로, 숫자는 숫자 그대로 담는다.
    - am(0~31)은 단지가 가진 전용면적 구간 비트마스크(S=1·M=2·G=4·L=8·XL=16) — 첫 화면에서 평형대 필터·전용면적 범위를 그리기 위해.
    """
    n = len(rows_data)
    dict_specs = [("g", 1), ("s", 2), ("e", 3), ("sig", 17), ("t1", 18), ("t2", 19),
                  ("warn", 21), ("rtd", 23), ("ym", 27)]
    num_specs = [("hh", 5, "i"), ("sale", 6, "i"), ("lease", 7, "i"), ("j", 8, "f1"),
                 ("gap", 9, "i"), ("score", 13, "i"), ("rta", 24, "i"), ("area", 25, "f1"),
                 ("to", 26, "i")]
    dict_vals = {name: [] for name, _ci in dict_specs}
    dict_map = {name: {} for name, _ci in dict_specs}
    col = {name: [] for name, _ci in dict_specs}
    col["cid"] = []
    col["nm"] = []
    col["am"] = []
    for name, _ci, _kind in num_specs:
        col[name] = []
    for r in rows_data:
        cid_raw = str(r[0])
        try:
            iv = int(cid_raw)
            col["cid"].append(iv if str(iv) == cid_raw else cid_raw)
        except (TypeError, ValueError):
            col["cid"].append(cid_raw)
        col["nm"].append(str(r[4] or ""))
        col["am"].append(area_band_mask(r))
        for name, ci in dict_specs:
            v = str(r[ci] if r[ci] is not None else "")
            mp = dict_map[name]
            idx = mp.get(v)
            if idx is None:
                idx = len(dict_vals[name])
                mp[v] = idx
                dict_vals[name].append(v)
            col[name].append(idx)
        for name, ci, kind in num_specs:
            raw = r[ci]
            try:
                if kind == "i":
                    val = int(round(float(raw or 0)))
                else:
                    val = round(float(raw or 0), 1)
            except (TypeError, ValueError):
                val = 0
            col[name].append(val)
    payload = {"v": 1, "n": n, "date": NOW_STR, "dict": dict_vals, "col": col}
    return ("window.LITE_DATA=" + json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
            + ";if(window.onLiteRowsLoaded)window.onLiteRowsLoaded();")


# ── 배우자·친구와 조건 비교하기(compare_link) 정적 공유 미리보기 페이지 ──
COMPARE_CSS = """
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body { font-family: -apple-system, BlinkMacSystemFont, "Pretendard", "Malgun Gothic", sans-serif; background: #070B14; color: #F8FAFC; font-size: 16px; line-height: 1.55; min-height: 100vh; display: flex; align-items: center; justify-content: center; padding: 20px 16px; background-image: radial-gradient(circle at 86% 0%, rgba(56,189,248,0.18), transparent 46%), radial-gradient(circle at 0% 100%, rgba(251,191,36,0.12), transparent 44%); }
  .box { width: 100%; max-width: 440px; padding: 26px 22px 22px; border-radius: 22px; background: rgba(11,16,30,0.92); border: 1px solid rgba(251,191,36,0.38); box-shadow: 0 24px 60px rgba(0,0,0,0.5); }
  .eyebrow { font-size: 10.5px; font-weight: 900; letter-spacing: 0.8px; color: #FBBF24; margin-bottom: 10px; }
  .tier { display: inline-flex; align-items: center; justify-content: center; width: 62px; height: 66px; border-radius: 14px; margin-bottom: 12px; font-size: 30px; font-weight: 900; color: #101A2E; background: linear-gradient(135deg, #F8E8BC 0%, #E8CA7C 48%, #D0A651 100%); box-shadow: 0 8px 20px rgba(208,166,81,0.30); }
  h1 { font-size: 23px; font-weight: 900; line-height: 1.3; letter-spacing: -0.4px; margin-bottom: 8px; word-break: keep-all; }
  .desc { font-size: 13.5px; color: #CBD5E1; line-height: 1.6; margin-bottom: 18px; word-break: keep-all; }
  .btn { display: flex; align-items: center; justify-content: center; width: 100%; min-height: 52px; border-radius: 14px; background: linear-gradient(135deg, #F8E8BC 0%, #E8CA7C 48%, #D0A651 100%); color: #101A2E; font-size: 15px; font-weight: 900; text-decoration: none; box-shadow: inset 0 1px 0 rgba(255,255,255,0.55), 0 6px 16px rgba(208,166,81,0.28); }
  .foot { margin-top: 12px; text-align: center; font-size: 11px; color: #8A96AA; line-height: 1.5; word-break: keep-all; }
"""


def _compare_share_slug(reg, mode, grade=""):
    base = f"{str(reg).lower()}-{str(mode).lower()}"
    return base + (f"-{str(grade).lower()}" if grade else "")


def render_compare_share_html(reg, mode, grade=None):
    rlabel = COMPARE_REGION_LABEL.get(reg, reg)
    mlabel = dict(COMPARE_MODES).get(mode, mode)
    g = (grade or "").upper()
    gtitle = COMPARE_GRADE_TITLE.get(g, "")
    if g:
        og_title = f"내집컷 {g}등급 도전장 · {rlabel} {mlabel}"
        desc = (f"나는 내집컷에서 {g}등급({gtitle}) 나왔어. {rlabel} {mlabel} 기준 너의 현금·연봉 컷으로는 "
                f"몇 등급인지 10초 만에 비교해 보자. 금액은 공유되지 않아.")
    else:
        og_title = f"{rlabel} {mlabel} 조건 비교 · 내집컷 등급 대결"
        desc = (f"{rlabel} {mlabel} 기준 내집컷 등급을 비교해 보자. 네 현금·연봉 컷으로 몇 등급인지 "
                f"10초 만에 확인할 수 있어. 금액은 공유되지 않아.")
    slug = _compare_share_slug(reg, mode, g)
    canonical = f"{SITE_BASE_URL}/compare/{slug}"
    img_slug = g.lower() if g else "default"
    og_img = f"{SITE_BASE_URL}/{OG_COMPARE_DIR}/compare-{img_slug}.png"
    og_alt = f"내집컷 {g + '등급' if g else ''} 조건 비교 카드 · {rlabel} {mlabel}"
    fb_query = f"?mode={mode}&reg={reg}&goal=MAX&hh300=1&utm_source=share&utm_campaign=compare_link"
    tier_html = f'<div class="tier">{_esc_html(g)}</div>\n  ' if g else ""
    return f"""<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{_esc_html(og_title)}</title>
<meta name="description" content="{_esc_html(desc)}">
<meta name="robots" content="noindex,follow">
<link rel="canonical" href="{_esc_html(canonical)}">
<meta property="og:type" content="website">
<meta property="og:site_name" content="{_esc_html(SITE_NAME)}">
<meta property="og:locale" content="ko_KR">
<meta property="og:title" content="{_esc_html(og_title)}">
<meta property="og:description" content="{_esc_html(desc)}">
<meta property="og:url" content="{_esc_html(canonical)}">
<meta property="og:image" content="{_esc_html(og_img)}">
<meta property="og:image:width" content="{OG_IMAGE_W}">
<meta property="og:image:height" content="{OG_IMAGE_H}">
<meta property="og:image:alt" content="{_esc_html(og_alt)}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{_esc_html(og_title)}">
<meta name="twitter:description" content="{_esc_html(desc)}">
<meta name="twitter:image" content="{_esc_html(og_img)}">
<meta name="theme-color" content="{PWA_THEME_COLOR}">
<style>{COMPARE_CSS}</style>
<script>
(function() {{
  try {{
    var fb = "{fb_query}";
    var q = (location.search && location.search.length > 1) ? location.search : fb;
    location.replace("/" + q + (location.hash || ""));
  }} catch (e) {{}}
}})();
</script>
</head>
<body>
<div class="box">
  <div class="eyebrow">COMPARE CHALLENGE · 내집컷</div>
  {tier_html}<h1>{_esc_html(og_title)}</h1>
  <div class="desc">{_esc_html(desc)}</div>
  <a class="btn" id="goApp" href="/{_esc_html(fb_query)}">내 등급 확인하러 가기 →</a>
  <div class="foot">잠시 후 내집컷으로 이동합니다 · 금액·단지명은 공유되지 않아요</div>
</div>
</body>
</html>"""


def build_compare_share_pages(out_dir="dist"):
    """compare_link 공유용 정적 페이지(/compare/{reg}-{mode}[-{grade}].html)를 모두 생성한다."""
    cmp_dir = os.path.join(out_dir, "compare")
    os.makedirs(cmp_dir, exist_ok=True)
    slugs = []
    for reg, _rlabel in COMPARE_REGIONS:
        for mode, _mlabel in COMPARE_MODES:
            for grade in [None] + [g for g, _t in COMPARE_GRADES]:
                slug = _compare_share_slug(reg, mode, grade or "")
                html = render_compare_share_html(reg, mode, grade)
                with open(os.path.join(cmp_dir, slug + ".html"), "w", encoding="utf-8") as f:
                    f.write(html)
                slugs.append(slug)
    return slugs


def sync_daily_new_complexes(pool, cached):
    """매일 업데이트 시 실거래·KB에서 포착된 신규 단지를 kb_pool과 캐시에 자동 편입"""
    meta = pool.setdefault("meta", {})
    nat_list = pool.setdefault("nat", [])
    # 정규화 규칙(1차 키 + 유일 매칭 2차 키)으로 이미 있는 단지면 RT_ 행을 새로 만들지 않는다
    existing_primary = set()
    existing_secondary = {}

    def _register_existing(sgg, emd, nm):
        sgg = str(sgg or "").strip()
        emd = str(emd or "").strip()
        gu = sgg.split()[-1] if sgg else ""
        dong = _dong_key(emd)
        p = normalize_apt_name(nm, sgg, emd)
        if not p:
            return
        existing_primary.add((gu, dong, p))
        s = normalize_apt_name_secondary(nm, sgg, emd)
        if s:
            existing_secondary.setdefault((gu, dong, s), set()).add(p)

    for v in cached.values():
        if isinstance(v, dict):
            _register_existing(v.get("sgg"), v.get("emd"), v.get("nm"))
    # kb_pool 숫자 meta(KB 단지번호)도 중복 판정에 포함: 가격 캐시에 없어도 이미 KB 단지로 잡힌 곳에
    # RT_ 대체 행을 중복 생성하지 않는다 (예: 동래래미안아이파크)
    for cid, info in meta.items():
        if not str(cid).isdigit() or not isinstance(info, dict):
            continue
        _register_existing(info.get("sgg"), info.get("emd"), info.get("nm"))

    # cached에 RT_ 엔트리가 이미 있는데 kb_pool meta가 빠져 있으면 meta를 보충한다
    # (main()이 meta가 없는 cached 항목을 건너뛰어 단지가 하루 만에 사라지는 것 방지)
    meta_added = 0
    for cid, v in cached.items():
        scid = str(cid)
        if not scid.startswith("RT_") or scid in meta or not isinstance(v, dict):
            continue
        sgg = str(v.get("sgg") or "").strip()
        if not sgg:
            continue
        meta[scid] = {
            "sgg": sgg,
            "emd": str(v.get("emd") or ""),
            "nm": str(v.get("nm") or ""),
            "hh": int(v.get("hh") or 0),
            "ym": str(v.get("ym") or "신축·실거래"),
        }
        if scid not in nat_list:
            nat_list.append(scid)
        meta_added += 1

    rt_candidates = ["realtrade_weekly_cache.json", r"C:\작업\realtrade_weekly_cache.json"]
    rt_rows = []
    for p in rt_candidates:
        if os.path.exists(p):
            raw_txt = open(p, encoding="utf-8-sig", errors="replace").read().strip()
            try:
                parsed = json.loads(raw_txt)
                if isinstance(parsed, list):
                    rt_rows = parsed
                elif isinstance(parsed, dict):
                    for v in parsed.values():
                        if isinstance(v, list):
                            rt_rows.extend(v)
            except Exception:
                for line in raw_txt.splitlines():
                    line = line.strip()
                    if line.startswith("{") and line.endswith("}"):
                        try:
                            rt_rows.append(json.loads(line))
                        except Exception:
                            pass
            if rt_rows:
                break

    # 같은 정규화 키의 실거래를 전부 모아둔다 (신규 RT_ 단지의 타입 전체·대표 평형을 클러스터로 생성)
    rt_groups = {}
    for row in rt_rows:
        if not isinstance(row, dict):
            continue
        gu = str(row.get("region_name") or "").strip().split()[-1] if row.get("region_name") else ""
        nm = str(row.get("apt_nm") or "").strip()
        try:
            amt = int(row.get("deal_amt") or 0)
        except (TypeError, ValueError):
            amt = 0
        if not gu or not nm or amt <= 0:
            continue
        dong = _dong_key(row.get("umd_nm"))
        norm_p = normalize_apt_name(nm, gu, dong)
        if not norm_p:
            continue
        try:
            area_exact = float(row.get("area") or 84.0)
        except (TypeError, ValueError):
            area_exact = 84.0
        ymd = str(row.get("deal_ymd") or "")
        rec = {
            "deal_amt": amt,
            "deal_ymd": ymd,
            "deal_date": f"{ymd[:4]}.{ymd[4:6]}.{ymd[6:8]}" if len(ymd) == 8 else ymd,
            "area": round(area_exact, 1),
            "area_exact": area_exact,
            "pyeong": int(row.get("pyeong") or max(1, round(area_exact / 3.3058))),
        }
        rt_groups.setdefault((gu, dong, norm_p), []).append(rec)

    added = 0
    for row in rt_rows:
        if not isinstance(row, dict):
            continue
        gu = str(row.get("region_name") or "").strip().split()[-1]
        nm = str(row.get("apt_nm") or "").strip()
        deal_amt = int(row.get("deal_amt") or 0)
        if not gu or not nm or deal_amt <= 0:
            continue
        dong = _dong_key(row.get("umd_nm"))
        norm_p = normalize_apt_name(nm, gu, dong)
        if not norm_p or (gu, dong, norm_p) in existing_primary:
            continue
        norm_s = normalize_apt_name_secondary(nm, gu, dong)
        if norm_s and len(existing_secondary.get((gu, dong, norm_s), set())) == 1:
            continue
        norm_nm = _norm_name(nm)
        rt_cid = f"RT_{gu}_{norm_nm}"
        if rt_cid in cached:
            if rt_cid not in meta:
                meta[rt_cid] = {"sgg": gu, "emd": str(row.get("umd_nm") or ""), "nm": nm, "hh": 0, "ym": "신축·실거래"}
                if rt_cid not in nat_list:
                    nat_list.append(rt_cid)
                meta_added += 1
            continue
        clusters = _cluster_rt_rows(rt_groups.get((gu, dong, norm_p), []))
        if not clusters:
            continue
        types = sorted((_rt_type_dict_from_cluster(c) for c in clusters), key=lambda t: t["area"])
        rep_obj = _rt_type_dict_from_cluster(_pick_rep_cluster(clusters))
        cached[rt_cid] = {
            "cid": rt_cid,
            "group": "BUSAN" if str(row.get("trade_key","")).startswith("APT_26") or gu in ("해운대구","수영구","동래구","연제구","부산진구","사하구","금정구","기장군","사상구","영도구") else "SEOUL",
            "sgg": gu,
            "emd": str(row.get("umd_nm") or ""),
            "nm": nm,
            "hh": 0,
            "ym": "신축·실거래",
            "rc": "0",
            "rep": rep_obj,
            "types": types,
            "gap_man": 0,
            "live_cash_man": int(round(rep_obj["sale_avg"] * 0.30)),
            "j_ratio": 0.0,
            "pp_pyeong": int(round(rep_obj["sale_avg"] / max(1.0, rep_obj["area"] / 3.3058))),
        }
        meta[rt_cid] = {"sgg": gu, "emd": str(row.get("umd_nm") or ""), "nm": nm, "hh": 0, "ym": "신축·실거래"}
        if rt_cid not in nat_list:
            nat_list.append(rt_cid)
        existing_primary.add((gu, dong, norm_p))
        if norm_s:
            existing_secondary.setdefault((gu, dong, norm_s), set()).add(norm_p)
        added += 1
    if added > 0 or meta_added > 0:
        with open("kb_pool.json", "w", encoding="utf-8") as f:
            json.dump(pool, f, ensure_ascii=False)
        with open(CACHE_FILE, "w", encoding="utf-8") as f:
            json.dump(cached, f, ensure_ascii=False)
    if added > 0:
        print(f"신규 단지 자동 편입 완료: +{added}개", flush=True)
    if meta_added > 0:
        print(f"kb_pool meta 보충 완료: +{meta_added}개", flush=True)

PRIVACY_PAGE_UPDATED = "2026-12-27"


def build_privacy_html():
    """정적 개인정보처리방침 초안(/privacy.html) — 선택형 카카오·구글 로그인 1단계(최소 수집) 기준.
    build_site.py main() 이 매일 dist/privacy.html 로 다시 쓰므로 dist 를 비워도 남는다."""
    return '''<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>개인정보처리방침 | 내집컷</title>
<meta name="description" content="내집컷 개인정보처리방침 — 인증된 이메일은 계정 연결 대조용 해시로만 쓰고 원문은 저장하지 않으며, 선택형 로그인으로 내 조건·관심 단지만 백업합니다.">
<meta name="robots" content="index,follow">
<link rel="canonical" href="https://apt-radar-5gh.pages.dev/privacy.html">
<meta name="theme-color" content="#0F1B2D">
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; -webkit-tap-highlight-color: transparent; }
  html, body { background: #F4EFE6; color: #0F1B2D; font-family: -apple-system, BlinkMacSystemFont, "Pretendard", "Apple SD Gothic Neo", "Malgun Gothic", sans-serif; line-height: 1.6; }
  a { color: inherit; }
  .pv-wrap { max-width: 720px; margin: 0 auto; padding: 18px 18px calc(40px + env(safe-area-inset-bottom, 0px)); }
  .pv-top { display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-bottom: 16px; }
  .pv-back { display: inline-flex; align-items: center; gap: 4px; height: 36px; padding: 0 12px 0 9px; border-radius: 999px; border: 1px solid rgba(15, 27, 45, .16); background: linear-gradient(180deg, #1B2E48 0%, #101D32 100%); color: #F0D9A8; font-size: 13.5px; font-weight: 800; text-decoration: none; }
  .pv-brand { font-size: 13px; font-weight: 900; letter-spacing: -0.3px; color: #6E5527; }
  .pv-hero { padding: 20px 18px 18px; border-radius: 22px; color: #FFFFFF; background: linear-gradient(158deg, #17283F 0%, #0F1B2D 55%, #0A1220 100%); box-shadow: 0 20px 36px -22px rgba(10, 18, 32, .7), inset 0 1px 0 rgba(255, 255, 255, .07); }
  .pv-kick { font-size: 11.5px; font-weight: 800; letter-spacing: 0.1px; color: #D8B878; }
  .pv-hero h1 { margin-top: 6px; font-size: 25px; font-weight: 900; letter-spacing: -0.8px; line-height: 1.25; }
  .pv-hero p { margin-top: 8px; font-size: 13.5px; font-weight: 700; color: #C3CFDF; line-height: 1.55; word-break: keep-all; }
  .pv-hero .pv-upd { display: inline-block; margin-top: 12px; padding: 5px 10px; border-radius: 999px; border: 1px solid rgba(216, 184, 120, .5); background: rgba(216, 184, 120, .12); color: #EBCB93; font-size: 11px; font-weight: 800; }
  .pv-card { margin-top: 12px; padding: 16px 16px 14px; border-radius: 20px; border: 1px solid rgba(15, 27, 45, .09); background: linear-gradient(180deg, #FFFDF8 0%, #FBF7EE 100%); box-shadow: 0 10px 22px -18px rgba(15, 27, 45, .35); }
  .pv-card h2 { font-size: 16px; font-weight: 900; letter-spacing: -0.4px; color: #0F1B2D; }
  .pv-card h2 span { display: inline-block; min-width: 22px; margin-right: 6px; color: #9C7B3C; }
  .pv-card p, .pv-card li { margin-top: 8px; font-size: 13px; font-weight: 600; color: #33415A; line-height: 1.65; word-break: keep-all; }
  .pv-card ul { margin-top: 4px; padding-left: 18px; }
  .pv-card li { margin-top: 5px; }
  .pv-card b { color: #0F1B2D; font-weight: 900; }
  .pv-tbl { width: 100%; margin-top: 8px; border-collapse: collapse; font-size: 12.5px; }
  .pv-tbl th, .pv-tbl td { padding: 8px 8px; text-align: left; vertical-align: top; border-bottom: 1px solid rgba(15, 27, 45, .08); word-break: keep-all; }
  .pv-tbl th { width: 34%; font-weight: 900; color: #0F1B2D; }
  .pv-tbl td { font-weight: 600; color: #33415A; }
  .pv-tbl tr:last-child th, .pv-tbl tr:last-child td { border-bottom: none; }
  .pv-note { margin-top: 12px; padding: 12px 14px; border-radius: 16px; border: 1px dashed rgba(156, 123, 60, .5); background: rgba(216, 184, 120, .1); font-size: 12px; font-weight: 700; color: #5A431B; line-height: 1.6; word-break: keep-all; }
  .pv-foot { margin-top: 16px; text-align: center; font-size: 11.5px; font-weight: 600; color: #7A8494; line-height: 1.6; }
</style>
</head>
<body>
<main class="pv-wrap">
  <div class="pv-top">
    <a class="pv-back" href="/"><span aria-hidden="true">←</span> 내집컷</a>
    <span class="pv-brand">직노20퍼센트</span>
  </div>

  <section class="pv-hero">
    <div class="pv-kick">내집컷 개인정보처리방침</div>
    <h1>이메일은 계정 연결에만, 원문은 저장하지 않습니다</h1>
    <p>로그인은 선택이에요. 카카오 또는 구글로 연결하면 내 조건·관심 단지·임장 기록만 이 계정에 백업해 다른 기기에서 이어 볼 수 있어요. 같은 인증 이메일이면 카카오·구글 로그인을 하나의 계정으로 연결합니다.</p>
    <span class="pv-upd">2단계 계정 통합·제휴 링크 안내 반영 · 최종 업데이트 2026-12-29</span>
  </section>

  <section class="pv-card">
    <h2><span>1</span>수집하는 정보</h2>
    <table class="pv-tbl">
      <tr><th>카카오로 연결</th><td>카카오가 알려 주는 고유 회원번호를 서버에서만 <b>HMAC 해시</b>로 바꿔 저장(원본 번호는 저장하지 않음) · 닉네임(선택, 받아올 수 있을 때만) · 카카오가 인증(<b>is_email_valid·is_email_verified</b>)했다고 알려 준 이메일의 <b>SHA-256 해시</b>(계정 연결 대조용, 원문은 저장하지 않음)</td></tr>
      <tr><th>구글로 연결</th><td>구글 고유 식별자(sub)의 <b>HMAC 해시</b>만 저장(원본·이름은 저장하지 않음) · 구글이 인증(<b>email_verified</b>)했다고 알려 준 이메일의 <b>SHA-256 해시</b>(계정 연결 대조용, 원문은 저장하지 않음)</td></tr>
      <tr><th>계정 연결</th><td>카카오·구글 중 <b>같은 인증 이메일 해시</b>가 확인되면 하나의 계정으로 연결하고, 두 계정에 저장돼 있던 조건·관심 단지·임장 기록을 합칩니다(관심 단지·임장은 합집합, 비어 있는 항목은 서로 채움). 미인증·누락 이메일은 절대 연결하지 않습니다.</td></tr>
      <tr><th>백업 데이터<br>(로그인한 경우만)</th><td>내 현금·연봉 등 내 조건, 저장 시점의 가격 스냅샷, 관심 단지 목록, 임장 기록(현장 체크·메모)</td></tr>
      <tr><th>직접 설정 닉네임<br>(선택)</th><td>로그인한 사용자가 계정 화면에서 직접 정한 표시용 닉네임(최대 7자). 상단 계정 알약과 첫 화면에만 표시되며, 비워 두면 카카오 닉네임 또는 '계정'으로 표시합니다.</td></tr>
      <tr><th>받지 않는 것</th><td><b>이메일 원문, 전화번호, 이름, 위치, 연락처, 결제 정보, 광고 식별자</b>는 저장하지 않습니다. 이메일은 제공자가 인증한 경우에만 계정 연결 대조에 쓰고 곧바로 SHA-256 해시로 바꿔 저장합니다.</td></tr>
    </table>
  </section>

  <section class="pv-card">
    <h2><span>2</span>이용 목적</h2>
    <p>내 조건·관심 단지·임장 기록을 백업하고 다른 기기에서 그대로 이어 보는 <b>한 가지 목적</b>으로만 이용합니다. 광고·마케팅·판매·신용평가에 이용하지 않습니다.</p>
  </section>

  <section class="pv-card">
    <h2><span>3</span>보관 기간과 삭제</h2>
    <ul>
      <li>백업 데이터·연결된 다른 제공자 계정·이메일 인덱스는 <b>연결 해제(탈퇴)</b>를 누를 때까지 보관하고, 누르는 즉시 서버에서 삭제합니다.</li>
      <li>로그아웃하면 로그인 세션 쿠키가 바로 삭제됩니다. 서버의 백업 데이터는 남아 있어 다시 로그인하면 이어 볼 수 있습니다.</li>
      <li>로그인하지 않았을 때의 조건·관심 단지·임장 기록은 사용자 기기(브라우저 저장소)에만 있고 서버로 보내지 않습니다. 브라우저 데이터를 지우면 함께 삭제됩니다.</li>
    </ul>
  </section>

  <section class="pv-card">
    <h2><span>4</span>보안</h2>
    <ul>
      <li>로그인 세션은 서버가 서명한 <b>HttpOnly · Secure · SameSite=Lax</b> 쿠키로만 유지합니다(90일).</li>
      <li>서명 비밀 키와 카카오·구글 키는 서버 환경 변수에만 두며, 화면·응답·로그에 남기지 않습니다.</li>
      <li>카카오·구글이 준 액세스 토큰은 고유 식별자를 확인하는 데만 쓰고 저장하지 않습니다.</li>
      <li>인증된 이메일은 정규화(앞뒤 공백 제거·소문자)한 뒤 SHA-256 해시로만 저장하며, 원문 이메일은 서버 로그·응답·KV 어디에도 남기지 않습니다.</li>
    </ul>
  </section>

  <section class="pv-card">
    <h2><span>5</span>제3자 제공·처리 위탁</h2>
    <p>이용자의 동의 없이 개인정보를 제3자에게 제공·판매하지 않습니다. 로그인 화면은 카카오·구글이 각자의 약관에 따라 처리하고, 백업 데이터는 서비스 운영에 쓰는 Cloudflare Pages·KV 인프라에 저장됩니다.</p>
    <p><b>제휴 링크</b> — 화면에 보이는 제휴 링크(모두이사 무료 견적)를 누르면 제휴사 사이트로 이동합니다. 내집컷에 입력한 연봉·현금·지역·단지명은 제휴사에 전달되지 않으며, 견적 신청에 필요한 이름·연락처·주소는 제휴사 화면에서 직접 동의하고 입력합니다. 내집컷은 링크 클릭 수만 익명으로 기록합니다.</p>
  </section>

  <section class="pv-card">
    <h2><span>6</span>쿠키</h2>
    <ul>
      <li><b>naejipcut_session</b> — 로그인 상태 유지(90일, HttpOnly·Secure·SameSite=Lax). 세션에는 제공자 고유 ID의 HMAC 해시와 (인증된 경우) 이메일의 SHA-256 해시만 담깁니다.</li>
      <li><b>naejipcut_oauth_state</b> — 로그인 요청 위조(CSRF)를 막는 1회용 값(10분, HttpOnly·Secure·SameSite=Lax).</li>
      <li>광고·추적 쿠키는 쓰지 않습니다. 익명 방문 통계(방문·입력 완료 구간)는 로그인 정보·금액·단지명과 연결하지 않습니다. 제휴 링크로 이동한 제휴사 사이트의 쿠키는 그 사이트의 방침을 따릅니다.</li>
    </ul>
  </section>

  <section class="pv-card">
    <h2><span>7</span>이용자의 권리</h2>
    <p>로그인은 선택이며, 로그인하지 않아도 모든 기능을 그대로 쓸 수 있습니다. <b>불러오기</b>로 서버에 저장된 내 데이터를 확인하고, <b>로그아웃</b>·<b>연결 해제(탈퇴)</b>로 언제든 연결을 끊거나 서버 데이터를 삭제할 수 있습니다. 직접 설정한 닉네임은 계정 화면에서 언제든 바꾸거나 비워서 되돌릴 수 있습니다.</p>
  </section>

  <section class="pv-card">
    <h2><span>8</span>문의</h2>
    <p>운영자: <b>직노20퍼센트</b> · 내집컷<br>문의는 앱 안의 <b>건의하기</b>(로그인 없이 이용 가능)로 남겨 주세요.</p>
  </section>

  <section class="pv-card">
    <h2><span>9</span>방침 변경</h2>
    <p>내용이 바뀌면 이 페이지 상단의 업데이트 날짜를 갱신해 알려 드립니다.</p>
  </section>

  <div class="pv-note">이 문서는 선택형 로그인 2단계(최소 수집·인증 이메일 계정 통합) 기준 초안입니다. 유료화·사업자 등록 전에 법률 검토로 보완할 예정입니다.</div>
  <div class="pv-foot">내집컷 · 직노20퍼센트 · apt-radar-5gh.pages.dev</div>
</main>
</body>
</html>
'''


def main():
    with open("kb_pool.json", encoding="utf-8") as f:
        pool = json.load(f)

    meta = pool.get("meta", {})
    cached = {}
    if os.path.exists(CACHE_FILE):
        with open(CACHE_FILE, encoding="utf-8") as f:
            cached = json.load(f)
    sync_daily_new_complexes(pool, cached)

    results = []
    for grp, id_list in [("NAT", pool.get("nat", [])), ("BUSAN", pool.get("busan", []))]:
        for cid in id_list:
            scid = str(cid)
            info = meta.get(scid)
            if not info or scid not in cached:
                continue
            item = cached[scid]
            item["group"] = classify_region(info, grp)
            item["rc"] = str(info.get("rc") or item.get("rc") or "0")
            results.append(item)

    # 단지명 정규화·KB↔실거래 병합·실거래 부착을 전체 단지에 먼저 적용
    results = normalize_and_merge_items(results)

    # Phase 1.5: 시세 N 단지의 KB 구조(세대수·준공·전 타입) 병합 (kb_struct_cache.json)
    results = apply_kb_struct(results)

    # Phase 2: 0세대·준공연식 미상 단지 보강 (complex_meta_cache.json + 국토부 KAPT API)
    results = enrich_missing_meta(results, pool=pool, cached=cached)

    # 표기만 다른 RT↔KB 중복 흡수 (세대수/준공·전용면적/시세 증거가 유일하게 맞을 때만)
    results = dedupe_rt_into_kb(results)

    def _seo_sort_key(item):
        try:
            hh = int(item.get("hh") or 0)
        except (TypeError, ValueError):
            hh = 0
        cid = str(item.get("cid", ""))
        cid_key = (0, int(cid), "") if cid.isdigit() else (1, 0, cid)
        # 세대수 내림차순(300세대 이상 먼저) → cid 오름차순으로 항상 같은 15,000개를 고른다
        return (-hh, cid_key)

    seo_items = sorted(results, key=_seo_sort_key)[:SEO_PAGE_LIMIT]
    seo_ids = {str(it["cid"]) for it in seo_items}
    rows_data = build_rows_data(results)

    # 46행: 부동산 뉴스(dist/news.json)는 scripts/fetch_news.py가 매일 08:20 KST에 자동 갱신한다.
    # 아래에서 dist/를 통째로 비우므로, 기존 news.json 원문을 읽어 두었다가 빌드 끝에 그대로 되돌려 놓는다.
    _news_json_path = os.path.join("dist", "news.json")
    _news_json_raw = None
    if os.path.exists(_news_json_path):
        try:
            with open(_news_json_path, encoding="utf-8") as f:
                _news_json_raw = f.read()
        except Exception:
            _news_json_raw = None

    if os.path.exists("dist"):
        shutil.rmtree("dist")
    # 이전 빌드에서 남은 dist/apt/*.html 이 쌓여 20,000파일 한도를 넘지 않도록 항상 비우고 다시 쓴다
    shutil.rmtree("dist/apt", ignore_errors=True)
    os.makedirs("dist/apt", exist_ok=True)

    sitemap_entries = [(SITE_BASE_URL + "/", 1.0, "daily")]

    # ── 예산×지역 SEO 랜딩 페이지 (/list/{slug}.html) ──
    landing_pages = build_landing_pages(rows_data, seo_ids, out_dir="dist")
    for _page in landing_pages:
        sitemap_entries.append((_page["url"], 0.8, "weekly"))
    print(f"📄 예산×지역 랜딩 페이지 {len(landing_pages)}개 생성 · sitemap 반영", flush=True)

    # ── 단지 상세 15,000개 + ‘같은 예산 주변 TOP 3’ 내부 링크 ──
    nearby_index = build_nearby_index(seo_items)
    # 같은 지역·동에 동명 단지가 있으면 전용면적(필요 시 cid)을 title에 붙여 모든 상세 페이지 title을 고유하게 만든다
    _name_cnt = {}
    for item in seo_items:
        _k = (item['nm'], item['sgg'], item['emd'])
        _name_cnt[_k] = _name_cnt.get(_k, 0) + 1
    _used_title_extras = set()
    _nearby_added = 0
    for item in seo_items:
        _k = (item['nm'], item['sgg'], item['emd'])
        _extra = ""
        if _name_cnt.get(_k, 0) > 1:
            _area = (item.get("rep") or {}).get("area", 0)
            _extra = f"전용 {_area}㎡"
            if (_k, _extra) in _used_title_extras:
                _extra = f"전용 {_area}㎡ {item['cid']}"
            _used_title_extras.add((_k, _extra))
        _nearby = find_nearby_top3(item, nearby_index)
        if _nearby:
            _nearby_added += 1
        html = render_detail_html(item, _extra, nearby=_nearby)
        with open(f"dist/apt/{item['cid']}.html", "w", encoding="utf-8") as f:
            f.write(html)
        sitemap_entries.append((_apt_page_url(item['cid']), 0.7, "weekly"))
    print(f"🔗 상세 페이지 주변 TOP 3 내부 링크: {_nearby_added:,} / {len(seo_items):,}건", flush=True)

    from save_to_pg import save_results_to_postgres
    save_results_to_postgres(results, ISO_DATE)

    lite_js = build_lite_data_js(rows_data)
    lite_js_ver = asset_version(lite_js)
    full_js, index_html = build_rows_and_index(
        results, rows_data=rows_data, landing_links=landing_footer_links(landing_pages),
        v2a_seo_links=v2a_seo_footer_links(landing_pages), lite_js_ver=lite_js_ver)
    with open("dist/app.js", "w", encoding="utf-8") as f:
        f.write(APP_JS_CODE)
    _ij_assets = imjang_assets()
    with open("dist/imjang.js", "w", encoding="utf-8") as f:
        f.write(_ij_assets["js"])
    with open("dist/imjang.css", "w", encoding="utf-8") as f:
        f.write(_ij_assets["css"])
    with open("dist/data.js", "w", encoding="utf-8") as f:
        f.write(full_js)
    with open("dist/data-lite.js", "w", encoding="utf-8") as f:
        f.write(lite_js)
    with open("dist/index.html", "w", encoding="utf-8") as f:
        f.write(index_html)
    print(f"⚡ data-lite.js {len(lite_js.encode('utf-8')):,} bytes / data.js {len(full_js.encode('utf-8')):,} bytes", flush=True)

    sitemap_chunks = write_sitemap_files("dist", sitemap_entries, ISO_DATE)
    print(f"🗺️ sitemap.xml 생성 완료: {len(sitemap_entries):,}개 URL · {sitemap_chunks}개 파일", flush=True)

    # PWA 아이콘 복사 (scripts/generate_pwa_icons.py 로 만든 pwa/ 원본)
    for _icon in PWA_ICON_FILES:
        _icon_src = os.path.join(PWA_SOURCE_DIR, _icon)
        if not os.path.exists(_icon_src):
            raise SystemExit(f"❌ PWA 아이콘 원본이 없습니다: {_icon_src}")
        shutil.copy2(_icon_src, os.path.join("dist", _icon))

    # 1200x630 OG 공유 미리보기 커버 (카톡·스레드 링크 미리보기)
    with open("dist/og-cover.png", "wb") as f:
        f.write(_make_og_cover_png())

    # 예산×지역 랜딩·compare_link 공유용 정적 OG 카드 세트 + 조건·등급별 공유 페이지
    os.makedirs("dist/og", exist_ok=True)
    with open(os.path.join("dist/og", "list-cover.png"), "wb") as f:
        f.write(_make_list_og_png())
    for _og_grade in ("", "S", "A", "B", "C", "D"):
        _og_name = f"compare-{_og_grade.lower() or 'default'}.png"
        with open(os.path.join("dist/og", _og_name), "wb") as f:
            f.write(_make_compare_og_png(_og_grade))
    compare_slugs = build_compare_share_pages("dist")
    print(f"🖼️ OG 카드 7장 + compare_link 공유 페이지 {len(compare_slugs)}개 생성", flush=True)

    # 서비스 워커 + 웹 앱 매니페스트
    with open("dist/sw.js", "w", encoding="utf-8") as f:
        f.write(PWA_SW_JS)
    with open(f"dist/{PWA_MANIFEST_FILE}", "w", encoding="utf-8") as f:
        json.dump(build_pwa_manifest(), f, ensure_ascii=False, indent=2)


    for _lp in ["brand_logo.png", r"C:\작업\brand_logo.png"]:
        if os.path.exists(_lp):
            shutil.copy2(_lp, "dist/brand_logo.png")
            break
    for _lw in ["brand_logo.webp", os.path.join("pwa", "brand_logo.webp")]:
        if os.path.exists(_lw):
            shutil.copy2(_lw, "dist/brand_logo.webp")
            break
    with open("dist/robots.txt", "w", encoding="utf-8") as f:
        f.write(f"User-agent: *\nAllow: /\n\nSitemap: {SITE_BASE_URL}/sitemap.xml\n")

    with open("dist/google894f2b1e5c838284.html", "w", encoding="utf-8") as f:
        f.write("google-site-verification: google894f2b1e5c838284.html\n")

    with open("dist/naver88d08aa267b4ce5fe3521adc264171ae.html", "w", encoding="utf-8") as f:
        f.write("naver-site-verification: naver88d08aa267b4ce5fe3521adc264171ae.html\n")

    with open("dist/privacy.html", "w", encoding="utf-8") as f:
        f.write(build_privacy_html())

    # 46행: 빌드 전에 읽어 둔 부동산 뉴스(dist/news.json) 복원 — auto_update.yml이 build_site.py만 돌려도 뉴스가 사라지지 않는다
    if _news_json_raw is not None:
        with open("dist/news.json", "w", encoding="utf-8") as f:
            f.write(_news_json_raw)

    dist_file_count = sum(len(files) for _, _, files in os.walk("dist"))
    print(f"📦 dist/ 파일 수: {dist_file_count:,}개 · SEO 상세 페이지 {len(seo_items):,}개 / 전체 단지 {len(results):,}개", flush=True)
    if dist_file_count > CF_PAGES_FILE_LIMIT:
        raise SystemExit(
            f"❌ dist/ 파일 수({dist_file_count:,})가 Cloudflare Pages 한도({CF_PAGES_FILE_LIMIT:,})를 넘었습니다."
        )

    print(f"🎉 프리미엄 다크+골드 테마 빌드 완료! ({len(results)}개 단지)", flush=True)

if __name__ == "__main__":
    main()
