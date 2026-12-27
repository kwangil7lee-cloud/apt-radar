#!/usr/bin/env python3
"""내집컷 부동산 뉴스 자동 수집 — dist/news.json 생성 (서버비 0원 · 표준 라이브러리만).

수집 흐름
  1) Google News RSS(한국어) 3개 쿼리로 최신 부동산·대출·청약·전세 기사를 모은다.
     https://news.google.com/rss/search?q=...&hl=ko&gl=KR&ceid=KR:ko
     ※ Google News가 일시적으로 막히면(HTTP 503 등) 같은 쿼리를 Bing News RSS(한국어)로
       대체 수집한다. Bing RSS는 원문 기사 URL·언론사·게시 시각을 그대로 준다.
  2) 중복 제거 + 광고·단순 홍보 키워드 필터링 + 카테고리 분류(금리·대출 / 정책·규제 / 청약·공급 / 시세·전세).
  3) 기사 제목 키워드로 '내 통장 체크 1줄'과 내집컷 내부 화면 링크(actionView)를 붙인다.
  4) 네이버 블로그 '직노20퍼센트'(pois85) RSS에서 부동산·대출·내집컷 관련 최신 글 2건을 뽑는다.
  5) dist/news.json 으로 저장한다. (수집 실패로 빈 목록이면 기존 파일을 덮어쓰지 않고 exit 1)

실행
  python3 scripts/fetch_news.py                  # dist/news.json 갱신
  python3 scripts/fetch_news.py --out dist/news.json --max-items 12 --timeout 20
"""
import argparse
import email.utils
import hashlib
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))

NEWS_QUERIES = [
    "부동산 금리 주담대",
    "아파트 청약 분양 규제",
    "전세 월세 실거래가",
]
# Google News 검색 연산자 — 최근 14일 기사만(최신성). 쿼리 자체는 위 3개 그대로다.
NEWS_QUERY_WINDOW = "when:14d"
GOOGLE_NEWS_RSS = "https://news.google.com/rss/search?q={q}&hl=ko&gl=KR&ceid=KR:ko"
BING_NEWS_RSS = "https://www.bing.com/news/search?q={q}&format=rss&setlang=ko&cc=KR"
BLOG_RSS_URL = "https://rss.blog.naver.com/pois85.xml"
BLOG_BASE_URL = "https://blog.naver.com/pois85"
USER_AGENT = "Mozilla/5.0 (compatible; naejipcut-news/1.0; +https://apt-radar-5gh.pages.dev)"

DEFAULT_MAX_ITEMS = 12
DEFAULT_BLOG_MAX = 2
DEFAULT_TIMEOUT = 20
# Google News가 이보다 적게 건지면(차단·부분 실패) Bing News로 대체 수집한다
GOOGLE_MIN_OK = 8

CATEGORIES = [
    ("all", "전체"),
    ("rate", "금리·대출"),
    ("policy", "정책·규제"),
    ("supply", "청약·공급"),
    ("price", "시세·전세"),
]
CATEGORY_KEYS = [k for k, _ in CATEGORIES if k != "all"]
CATEGORY_LABELS = dict(CATEGORIES)

# 카테고리 분류 규칙: (키워드, 가중치). 제목 안 등장 횟수 × 가중치 합이 가장 큰 카테고리로 분류.
CATEGORY_RULES = {
    "rate": [
        ("주담대", 2), ("전세대출", 2), ("신용대출", 2), ("가계대출", 2), ("대출금리", 2),
        ("DSR", 2), ("LTV", 2), ("원리금", 2), ("금리 인상", 2), ("금리 인하", 2),
        ("기준금리", 2), ("금리", 1), ("대출", 1), ("대환", 1), ("모기지", 1),
        ("한도", 0.5), ("이자", 0.5), ("은행", 0.5), ("금융", 0.5),
    ],
    "policy": [
        ("토지거래허가", 2), ("토허제", 2), ("토허구역", 3.5), ("허가구역", 2), ("분양가상한제", 2), ("대출 규제", 2),
        ("규제", 2), ("세제", 2), ("취득세", 2), ("종합부동산세", 2), ("종부세", 2), ("양도세", 2),
        ("정책", 2), ("대책", 1.5), ("법안", 1.5), ("개정", 1.5), ("국토부", 1.5), ("보금자리", 1.5),
        ("다주택", 1.5), ("재건축", 1.5), ("재개발", 1.5), ("과세", 1.5), ("세금", 1.5),
        ("공시가", 1.5), ("특례", 1), ("정부", 1), ("안전진단", 1), ("1주택", 0.5),
    ],
    "supply": [
        ("청약", 2), ("분양", 2), ("미분양", 2), ("분양권", 2), ("사전청약", 2), ("신규 분양", 2),
        ("주택 공급", 2), ("공급", 1.5), ("입주", 1.5), ("전매", 1.5), ("착공", 1), ("신축", 1),
        ("당첨컷", 2), ("당첨", 1), ("옵션비", 2), ("세대", 0.5),
    ],
    "price": [
        ("전세가율", 2), ("실거래", 2), ("집값", 2), ("매매가", 2), ("반전세", 2), ("시세", 2),
        ("아파트값", 2), ("아파트 값", 2), ("호가", 1.5), ("급매", 1.5), ("전세", 2), ("월세", 1.5),
        ("보증금", 1.5), ("오피스텔", 1.5), ("임대차", 1.5), ("임대료", 1.5), ("신고가", 1.5),
        ("아파트 매매", 2), ("매물", 1), ("재계약", 1), ("갭", 1), ("상승", 0.5), ("하락", 0.5), ("거래", 0.5),
    ],
}
# 동점일 때 우선순위: 금리·대출 → 정책·규제 → 청약·공급 → 시세·전세
CATEGORY_ORDER = ["rate", "policy", "supply", "price"]

# 카테고리별 '내 통장 체크 1줄' + 내집컷 내부 화면 링크 (과장·허위 없는 키워드 기준 참고 해석)
CHECK_LINES = {
    "rate": "대출 한도·월 원리금 변화 여부를 내 조건에서 다시 확인해 보세요",
    "policy": "LTV·DSR·취득세 적용 시점을 원문에서 확인하세요",
    "supply": "자금 계획·중도금 이자 조건을 먼저 체크해 보세요",
    "price": "전세가율·갭 변화가 실부담에 바로 반영됩니다",
}
ACTIONS = {
    "rate": ("내 조건으로 버틸 수 있는 집 보기 →", "survive"),
    "policy": ("내 조건 다시 판정하기 →", "input"),
    "supply": ("내 집 마련 자금 계획 보기 →", "input"),
    "price": ("내 예산에 드는 집 보기 →", "buy"),
}
ACTION_VIEWS = ("buy", "survive", "input", "card")

# 광고·단순 홍보(상담 유도·앱 설치·조회수용 방법글 등) 제외 키워드 — 제목 기준
PROMO_KEYWORDS = [
    "광고", "프로모션", "이벤트", "쿠폰", "선착순", "무료 상담", "상담 신청", "분양 문의",
    "매물 문의", "앱 설치", "어플 설치", "구독", "제휴", "협찬", "리딩방", "수익률 보장",
    "원금 보장", "유료 회원", "조회 방법", "확인법", "꿀팁", "총정리", "완벽 정리",
    "[광고]", "(광고)", "PR]", "보도자료",
    # 청약 공고 자동 나열형(SEO 스팸)·분양 홍보 문구
    "청약홈 분양정보", "한눈에", "공고 링크", "일정 타이밍", "공급 예고", "공급 예정",
    "분양 예고", "당첨 확률 높이려면",
]
# 날짜 구간만 붙인 청약 일정 카드형 게시글: '… 청약 (’27. 1/4~7)'
_PROMO_DATE_RANGE_RE = re.compile(r"\(\s*[’'`]?\d{2,4}\.\s*\d{1,2}/\d{1,2}")

# 개인 블로그 재유통 글은 뉴스 카드에서 제외
BLOCKED_SOURCES = {"naver blog", "네이버 블로그", "브런치", "brunch", "티스토리", "tistory"}
# 해외 시장 시세·금리 기사 — 국내 실거주·대출 판단과 무관해 제외
FOREIGN_MARKET_KEYWORDS = [
    "세계 집값", "글로벌 집값", "美 주담대", "미국 주담대", "美주담대", "美 주택", "미국 주택",
    "영국 집값", "중국 부동산", "中 부동산",
]
# Google News가 언론사 자리에 도메인을 줄 때 보기 좋은 이름으로
SOURCE_DOMAIN_NAMES = {
    "ebn.co.kr": "EBN",
    "dt.co.kr": "디지털타임스",
    "diarypoint.com": "다이어리포인트",
    "edaily.co.kr": "이데일리",
    "thedailyeconomy.kr": "더데일리이코노미",
    "kscnews.co.kr": "KSC뉴스",
    "intn.co.kr": "인터넷신문",
    "hankyung.com": "한국경제",
    "mk.co.kr": "매일경제",
    "yna.co.kr": "연합뉴스",
}
# 블로그 '직노20 심층 분석' — 부동산·대출·내집컷 관련 글만
BLOG_CATEGORY_ALWAYS = {"내집컷 단지 분석"}
BLOG_CATEGORY_EXCLUDE = {"대기업 직장인 성장 스토리", "유용한정보"}
BLOG_KEYWORDS = [
    "내집컷", "부동산", "아파트", "실거래", "전세", "청약", "분양", "주담대", "대출",
    "DSR", "LTV", "집값", "매매", "임장", "재건축", "재개발", "공시가", "종합부동산세",
    "취득세", "전세가율", "신생아 특례",
]
# 가까운 중복 제목 판정용 조사 꼬리 — 2자 이상 어간 뒤에 붙으면 떼고 비교한다('집값'과 '집값에'를 같은 단어로)
_PARTICLE_SUFFIXES = (
    "으로", "까지", "부터", "보다", "처럼", "에서는", "에는", "에도", "에서", "에게",
    "에", "은", "는", "을", "를", "의", "도", "로", "와", "과", "만",
)
# 가까운 중복 제목 판정용 불용어
_TITLE_STOPWORDS = {
    "때문에", "그대로인데", "무슨", "일이", "한다", "된다", "나온다", "이란", "위한", "대한",
    "올해", "내년", "지난", "이번", "관련", "기자", "기준", "현황", "전망", "발표", "확인",
}

_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")
_NONWORD_RE = re.compile(r"[^0-9a-z가-힣]+")
_BRACKET_PREFIX_RE = re.compile(r"^\s*(?:\[[^\]]*\]|\([^)]*\)|【[^】]*】)\s*")


# ── 텍스트 유틸 ────────────────────────────────────────────────────────
def clean_text(s):
    """HTML 엔티티·태그·과한 공백 정리."""
    s = html.unescape(str(s or ""))
    s = _TAG_RE.sub(" ", s)
    s = _WS_RE.sub(" ", s)
    return s.strip()


def _count_occurrences(haystack, needle):
    """대소문자 무시 등장 횟수."""
    if not needle:
        return 0
    h = haystack.lower()
    n = needle.lower()
    cnt = 0
    start = 0
    while True:
        i = h.find(n, start)
        if i == -1:
            break
        cnt += 1
        start = i + len(n)
    return cnt


def classify_news(title):
    """기사 제목 → 카테고리 키(rate/policy/supply/price). 부동산 관련이 아니면 None."""
    title = clean_text(title)
    if not title:
        return None
    scores = {}
    for key in CATEGORY_ORDER:
        score = 0.0
        for kw, weight in CATEGORY_RULES[key]:
            n = _count_occurrences(title, kw)
            if n:
                score += n * weight
        scores[key] = score
    best = max(CATEGORY_ORDER, key=lambda k: (scores[k], -CATEGORY_ORDER.index(k)))
    if scores[best] < 1:
        return None
    return best


def is_promotional(title):
    """광고·단순 홍보성 제목이면 True."""
    t = clean_text(title)
    if len(t) < 6:
        return True
    low = t.lower()
    for kw in PROMO_KEYWORDS:
        if kw.lower() in low:
            return True
    if _PROMO_DATE_RANGE_RE.search(t):
        return True
    # '상담'·'문의'만 있는 유인 문구, 전화번호·연락처 나열
    if re.search(r"(상담|문의)\s*(환영|접수|바랍니다|주세요)", t):
        return True
    if re.search(r"0\d{1,2}[-.\s]?\d{3,4}[-.\s]?\d{4}", t):
        return True
    return False


def normalize_source(source):
    """언론사명 정리 — 도메인으로 온 경우 보기 좋은 이름으로."""
    s = clean_text(source)
    if not s:
        return ""
    if re.match(r"^https?://", s) or "/" in s or re.match(r"^www\.", s, re.I):
        try:
            host = urllib.parse.urlsplit(s if "://" in s else "http://" + s).netloc.lower()
        except Exception:
            host = s.lower()
        if host.startswith("www."):
            host = host[4:]
        if host in SOURCE_DOMAIN_NAMES:
            return SOURCE_DOMAIN_NAMES[host]
        label = host.split(".")[0]
        return label.upper() if label.isascii() else label
    return s


def _strip_press_suffix(title, source=""):
    """Google News 제목 끝 ' - 언론사' 접미사 제거."""
    t = clean_text(title)
    if source:
        suffix = " - " + clean_text(source)
        if t.endswith(suffix):
            return t[: -len(suffix)].strip()
    return t


def _url_key(url):
    """중복 판정용 URL 키 — 스킴·추적 파라미터·조각 제거."""
    try:
        p = urllib.parse.urlsplit(str(url or "").strip())
    except Exception:
        return ""
    if not p.netloc:
        return ""
    host = p.netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    path = p.path.rstrip("/")
    # 블로그 RSS·utm 등 추적 파라미터는 같은 글을 가리킨다 → 키에서 뺀다
    tracking = ("utm_", "fbclid", "gclid", "fromrss", "trackingcode", "oc", "ref")
    kept = []
    for k, v in urllib.parse.parse_qsl(p.query, keep_blank_values=False):
        kl = k.lower()
        if kl.startswith(tracking) or kl in ("oc", "ref"):
            continue
        kept.append((k, v))
    kept.sort()
    query = urllib.parse.urlencode(kept)
    return host + path + ("?" + query if query else "")


def _title_key(title):
    """중복 판정용 제목 키 — 앞 괄호 태그([단독] 등)와 기호·공백 제거."""
    t = clean_text(title)
    t = _BRACKET_PREFIX_RE.sub("", t)
    # ' - 언론사' 접미사가 남아 있으면 잘라 낸다
    t = re.split(r"\s[-–|]\s", t)[0]
    return _NONWORD_RE.sub("", t.lower())


def _norm_token(tok):
    """조사 꼬리를 떼어 비교용 토큰으로 ('집값에' → '집값'). 짧은 단어는 그대로."""
    t = tok.lower()
    for suf in _PARTICLE_SUFFIXES:
        if len(t) - len(suf) >= 2 and t.endswith(suf):
            return t[: -len(suf)]
    return t


def _title_tokens(title):
    t = clean_text(title)
    toks = re.findall(r"[가-힣A-Za-z0-9]{2,}", t)
    return {_norm_token(x) for x in toks if x.lower() not in _TITLE_STOPWORDS and not x.isdigit()}


def _near_dup_title(a, b):
    """같은 날 올라온 사실상 같은 기사(제목 단어 겹침) 판정."""
    ta, tb = _title_tokens(a), _title_tokens(b)
    if len(ta) < 3 or len(tb) < 3:
        return False
    shared = len(ta & tb)
    if shared >= 3:
        return True
    return shared >= 2 and shared / float(min(len(ta), len(tb))) >= 0.5


def dedupe_news(items):
    """URL·제목·같은 날 비슷한 제목 기준 중복 제거(먼저 들어온 항목 유지)."""
    seen_url = set()
    seen_title = set()
    kept = []
    kept_by_day = {}
    for it in items or []:
        uk = _url_key(it.get("url"))
        tk = _title_key(it.get("title"))
        if not tk:
            continue
        if uk and uk in seen_url:
            continue
        if tk in seen_title:
            continue
        day = str(it.get("publishedAt") or "")[:10]
        if day and any(_near_dup_title(it.get("title"), k.get("title")) for k in kept_by_day.get(day, [])):
            continue
        if uk:
            seen_url.add(uk)
        seen_title.add(tk)
        kept.append(it)
        if day:
            kept_by_day.setdefault(day, []).append(it)
    return kept


# ── 시각 파싱 ──────────────────────────────────────────────────────────
def parse_pubdate(s):
    """RFC 2822(RSS pubDate) → KST aware datetime. 실패하면 None."""
    s = str(s or "").strip()
    if not s:
        return None
    try:
        dt = email.utils.parsedate_to_datetime(s)
    except Exception:
        dt = None
    if dt is None:
        for fmt in ("%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
            try:
                dt = datetime.strptime(s[: len(fmt) + 6], fmt)
                break
            except Exception:
                continue
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(KST)


def iso_kst(dt):
    if dt is None:
        return ""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=KST)
    return dt.astimezone(KST).replace(microsecond=0).isoformat()


# ── HTTP ──────────────────────────────────────────────────────────────
def http_get(url, timeout=DEFAULT_TIMEOUT, retries=1):
    last = None
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers={
                "User-Agent": USER_AGENT,
                "Accept": "application/rss+xml, application/xml;q=0.9, */*;q=0.8",
                "Accept-Language": "ko-KR,ko;q=0.9",
            })
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except Exception as e:  # noqa: BLE001 — 폴백 원인 기록용
            last = e
            if attempt < retries:
                time.sleep(1.0)
    raise last


def _xml_root(raw):
    if isinstance(raw, str):
        raw = raw.encode("utf-8")
    return ET.fromstring(raw)


# ── RSS 파서 ───────────────────────────────────────────────────────────
def parse_google_rss(raw):
    """Google News RSS XML → [{title, url, source, published}]."""
    root = _xml_root(raw)
    out = []
    for it in root.iter("item"):
        title = clean_text(it.findtext("title"))
        link = clean_text(it.findtext("link"))
        source_el = it.find("source")
        source = clean_text(source_el.text) if source_el is not None else ""
        title = _strip_press_suffix(title, source)
        if not title or not link:
            continue
        if not source:
            parts = re.split(r"\s[-–]\s", title)
            if len(parts) >= 2 and len(parts[-1]) <= 20:
                source = parts[-1].strip()
                title = " - ".join(parts[:-1]).strip()
        published = parse_pubdate(it.findtext("pubDate"))
        if not re.match(r"^https?://", link):
            continue
        out.append({"title": title, "url": link, "source": source, "published": published})
    return out


def _bing_original_url(link):
    """Bing News RSS apiclick 링크에서 원문 URL(url= 파라미터)을 꺼낸다."""
    link = clean_text(link)
    if not link:
        return ""
    if "bing.com/news/apiclick" not in link:
        return link if re.match(r"^https?://", link) else ""
    try:
        q = urllib.parse.urlsplit(link).query
        params = urllib.parse.parse_qs(q)
        orig = (params.get("url") or [""])[0]
        if orig and re.match(r"^https?://", orig):
            return orig.strip()
    except Exception:
        pass
    return ""


def parse_bing_rss(raw):
    """Bing News RSS XML → [{title, url, source, published}] (원문 URL 복원)."""
    root = _xml_root(raw)
    out = []
    for it in root.iter("item"):
        title = clean_text(it.findtext("title"))
        url = _bing_original_url(it.findtext("link"))
        source = ""
        for ch in it:
            if str(ch.tag).split("}")[-1].lower() == "source":
                source = clean_text(ch.text)
                break
        if not title or not url:
            continue
        published = parse_pubdate(it.findtext("pubDate"))
        out.append({"title": title, "url": url, "source": source, "published": published})
    return out


def parse_blog_rss(raw):
    """네이버 블로그 RSS XML → [{title, url, category, published, description}]."""
    root = _xml_root(raw)
    out = []
    for it in root.iter("item"):
        title = clean_text(it.findtext("title"))
        link = clean_text(it.findtext("link"))
        cat = clean_text(it.findtext("category"))
        desc = clean_text(it.findtext("description"))
        published = parse_pubdate(it.findtext("pubDate"))
        if not title or not link:
            continue
        out.append({"title": title, "url": link, "category": cat, "published": published, "description": desc})
    return out


def clean_blog_url(url):
    """블로그 RSS 링크에서 fromRss·trackingCode 추적 파라미터를 떼어 깨끗한 원본 링크로."""
    try:
        p = urllib.parse.urlsplit(str(url or "").strip())
    except Exception:
        return str(url or "").strip()
    return urllib.parse.urlunsplit((p.scheme, p.netloc, p.path, "", ""))


def is_blog_relevant(post):
    """부동산·대출·내집컷 관련 글인지 — 제목 + 카테고리만 본다(본문 요약까지 보면 절세·지원금 글이 섞임)."""
    cat = clean_text(post.get("category"))
    title = clean_text(post.get("title"))
    if cat in BLOG_CATEGORY_EXCLUDE:
        return False
    if cat in BLOG_CATEGORY_ALWAYS:
        return True
    low = (title + " " + cat).lower()
    return any(kw.lower() in low for kw in BLOG_KEYWORDS)


def select_blog_posts(posts, max_items=DEFAULT_BLOG_MAX):
    cand = [p for p in (posts or []) if is_blog_relevant(p)]
    cand.sort(key=lambda p: p.get("published") or datetime.min.replace(tzinfo=KST), reverse=True)
    out = []
    for p in dedupe_news(cand)[:max_items]:
        out.append({
            "title": clean_text(p.get("title")),
            "url": clean_blog_url(p.get("url")),
            "publishedAt": iso_kst(p.get("published")),
            "category": clean_text(p.get("category")) or "블로그",
        })
    return out


# ── 수집 ──────────────────────────────────────────────────────────────
def fetch_google_news(queries=None, timeout=DEFAULT_TIMEOUT):
    items = []
    for q in queries or NEWS_QUERIES:
        q2 = (q + " " + NEWS_QUERY_WINDOW).strip() if NEWS_QUERY_WINDOW and NEWS_QUERY_WINDOW not in q else q
        url = GOOGLE_NEWS_RSS.format(q=urllib.parse.quote(q2))
        raw = http_get(url, timeout=timeout)
        items.extend(parse_google_rss(raw))
    return items


def fetch_bing_news(queries=None, timeout=DEFAULT_TIMEOUT):
    items = []
    for q in queries or NEWS_QUERIES:
        url = BING_NEWS_RSS.format(q=urllib.parse.quote(q))
        raw = http_get(url, timeout=timeout)
        items.extend(parse_bing_rss(raw))
    return items


def fetch_blog_posts(timeout=DEFAULT_TIMEOUT):
    return parse_blog_rss(http_get(BLOG_RSS_URL, timeout=timeout))


# ── 가공 ──────────────────────────────────────────────────────────────
def make_news_item(raw):
    """수집 원본 → UI 카드용 항목. 부동산 무관·광고성은 None."""
    title = clean_text(raw.get("title"))
    url = str(raw.get("url") or "").strip()
    if not title or not re.match(r"^https?://", url):
        return None
    source = normalize_source(raw.get("source"))
    if source.lower() in BLOCKED_SOURCES:
        return None
    if is_promotional(title):
        return None
    if any(k in title for k in FOREIGN_MARKET_KEYWORDS):
        return None
    cat = classify_news(title)
    if not cat:
        return None
    action_label, action_view = ACTIONS[cat]
    return {
        "id": hashlib.sha1((_url_key(url) + "|" + _title_key(title)).encode("utf-8")).hexdigest()[:10],
        "title": title,
        "url": url,
        "source": source or "뉴스",
        "publishedAt": iso_kst(raw.get("published")),
        "category": cat,
        "categoryLabel": CATEGORY_LABELS[cat],
        "check": CHECK_LINES[cat],
        "actionLabel": action_label,
        "actionView": action_view if action_view in ACTION_VIEWS else "input",
    }


def select_news_items(raw_items, max_items=DEFAULT_MAX_ITEMS):
    """필터·분류 → 중복 제거 → 카테고리 균형 라운드로빈으로 최신 max_items건.

    한 카테고리(예: 시세·전세)가 최신순 상위를 독차지하면 카테고리 필터 칩이 죽으므로,
    가장 최신 기사가 있는 카테고리부터 돌아가며 1건씩 채운 뒤 최신순으로 정렬한다.
    """
    picked = []
    for raw in raw_items or []:
        it = make_news_item(raw)
        if it:
            picked.append(it)
    # 먼저 최신순으로 정렬한 뒤 중복 제거 → 같은 날 유사 기사 중 더 최신 글을 남긴다
    picked.sort(key=lambda x: x.get("publishedAt") or "", reverse=True)
    picked = dedupe_news(picked)
    by_cat = {}
    for it in picked:
        by_cat.setdefault(it["category"], []).append(it)
    for k in by_cat:
        by_cat[k].sort(key=lambda x: x.get("publishedAt") or "", reverse=True)
    order = sorted(
        [k for k in CATEGORY_ORDER if by_cat.get(k)],
        key=lambda k: by_cat[k][0].get("publishedAt") or "",
        reverse=True,
    )
    out = []
    idx = {k: 0 for k in order}
    while len(out) < max_items and any(idx[k] < len(by_cat[k]) for k in order):
        for k in order:
            if len(out) >= max_items:
                break
            if idx[k] < len(by_cat[k]):
                out.append(by_cat[k][idx[k]])
                idx[k] += 1
    out.sort(key=lambda it: it.get("publishedAt") or "", reverse=True)
    return out

def build_payload(news_items, blog_items, updated_at=None, news_source="google_news_rss"):
    updated_at = updated_at or datetime.now(KST)
    if updated_at.tzinfo is None:
        updated_at = updated_at.replace(tzinfo=KST)
    updated_at = updated_at.astimezone(KST).replace(microsecond=0)
    return {
        "version": 1,
        "updatedAt": updated_at.isoformat(),
        "updatedAtLabel": updated_at.strftime("%Y-%m-%d %H:%M KST"),
        "newsSource": news_source,
        "categories": [{"key": k, "label": v} for k, v in CATEGORIES],
        "items": list(news_items),
        "blog": list(blog_items),
    }


def collect(max_items=DEFAULT_MAX_ITEMS, blog_max=DEFAULT_BLOG_MAX, timeout=DEFAULT_TIMEOUT, log=print):
    """실제 수집. (payload, source_label, warnings) 반환. 뉴스가 0건이면 RuntimeError."""
    warnings = []
    news_raw = []
    source_label = "google_news_rss"
    google_err = None
    try:
        news_raw = fetch_google_news(timeout=timeout)
    except Exception as e:  # noqa: BLE001
        google_err = e
        news_raw = []
    news_items = select_news_items(news_raw, max_items=max_items)
    if len(news_items) < GOOGLE_MIN_OK:
        if google_err is not None:
            warnings.append("Google News RSS 실패(%s) → Bing News RSS로 대체" % str(google_err)[:80])
        elif len(news_items) < GOOGLE_MIN_OK:
            warnings.append("Google News RSS 수집 %d건으로 부족 → Bing News RSS로 보강" % len(news_items))
        try:
            bing_raw = fetch_bing_news(timeout=timeout)
            bing_items = select_news_items(bing_raw, max_items=max_items)
            # Google 수집분과 Bing 수집분을 합쳐 중복 제거 후 최신순
            merged = dedupe_news(news_items + bing_items)
            merged.sort(key=lambda it: it.get("publishedAt") or "", reverse=True)
            news_items = merged[:max_items]
            source_label = "google_news_rss+bing_news_rss" if news_items and google_err is None else "bing_news_rss"
        except Exception as e:  # noqa: BLE001
            warnings.append("Bing News RSS도 실패: %s" % str(e)[:80])
    if not news_items:
        raise RuntimeError("부동산 뉴스를 한 건도 수집하지 못했습니다: " + "; ".join(warnings))

    blog_items = []
    try:
        blog_posts = fetch_blog_posts(timeout=timeout)
        blog_items = select_blog_posts(blog_posts, max_items=blog_max)
    except Exception as e:  # noqa: BLE001
        warnings.append("블로그 RSS 실패: %s" % str(e)[:80])

    payload = build_payload(news_items, blog_items, news_source=source_label)
    for w in warnings:
        log("⚠️ " + w)
    return payload, source_label, warnings


def write_payload(payload, out_path):
    d = os.path.dirname(os.path.abspath(out_path))
    if d and not os.path.isdir(d):
        os.makedirs(d, exist_ok=True)
    tmp = out_path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp, out_path)


def main(argv=None):
    ap = argparse.ArgumentParser(description="내집컷 부동산 뉴스 자동 수집 → dist/news.json")
    ap.add_argument("--out", default=os.path.join("dist", "news.json"), help="출력 경로 (기본 dist/news.json)")
    ap.add_argument("--max-items", type=int, default=DEFAULT_MAX_ITEMS, help="뉴스 카드 최대 건수 (기본 12)")
    ap.add_argument("--blog-max", type=int, default=DEFAULT_BLOG_MAX, help="직노20 심층 분석 최대 건수 (기본 2)")
    ap.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT, help="HTTP 타임아웃 초")
    args = ap.parse_args(argv)

    try:
        payload, source_label, _warnings = collect(
            max_items=args.max_items, blog_max=args.blog_max, timeout=args.timeout
        )
    except Exception as e:  # noqa: BLE001
        print("❌ 뉴스 수집 실패 — 기존 파일을 유지합니다: %s" % e, file=sys.stderr)
        return 1

    write_payload(payload, args.out)
    print("✅ %s · %s · 기사 %d건 · 블로그 %d건 · 출처 %s" % (
        args.out, payload["updatedAtLabel"], len(payload["items"]), len(payload["blog"]), source_label))
    for it in payload["items"][:3]:
        print("  · [%s] %s — %s (%s)" % (it["categoryLabel"], it["title"], it["source"], it["publishedAt"][:16]))
    for b in payload["blog"]:
        print("  · [블로그] %s" % b["title"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
