"""47행: '오늘의 변동' 웹 푸시 알림 (0원 · VAPID + Cloudflare KV) 테스트.

실행: python3 -m unittest tests.test_webpush -v   (저장소 루트에서)

- 정적: build_site.py · dist/index.html · dist/app.js · dist/sw.js · functions/api/push/* · docs · 워크플로 스니펫
  * 첫 화면에 권한 팝업 없음 — Notification.requestPermission 은 버튼 클릭(v2aPushToggle) 안에서만 호출
  * '오늘의 변동' 화면(#v2aViewChanges) 안 버튼 1개(#v2aPushBtn) + 1줄 안내(#v2aPushNote), 기본 hidden
  * iOS 미지원 안내 문구 · 버튼 문구([변동 알림 받기] / [알림 켜짐 · 끄기]) · VAPID 비밀키 비노출
  * .github/workflows 는 건드리지 않고 drafts/webpush_workflow_snippet.yml 제안만
- 함수 실행(quickjs + cryptography 로 Web Crypto 대역):
  * functions/_lib/webpush.js: VAPID JWT(ES256) 서명 · RFC 8291 aes128gcm 암호화 → Python 이 실제로 복호화·검증
  * config.js: enabled/publicKey 만 공개(비밀키·subject 없음), 형식 오류면 enabled:false
  * subscribe.js: POST 저장(push:sub:{sha256(endpoint)}) · 같은 endpoint 재등록 시 createdAt 유지 · 검증/출처/용량/도배 제한 · DELETE 삭제
  * stats.js: x-radar-admin 인증 · push:sub:* 만 집계 · lastSend · 페이지 상한 truncated · 개별 구독 정보 0개
  * send.js: 인증 · VAPID 미설정 503 · count 검증(0이면 skipped) · dryRun 무발송 · 발송 본문/JWT 암호화 검증
    · 404/410 만료 구독 자동 삭제 · 실패 카운트 · skip/max 이어 보내기(nextSkip) · push:last 요약 저장
- 서비스 워커(quickjs): push → showNotification · notificationclick → 열린 탭 focus+navigate 또는 새 창
- 프런트(quickjs 가짜 DOM): 미지원/iOS 안내 · VAPID 미설정 안내 · 토글 켜기(POST)·끄기(DELETE) · 권한 거부 · 저장 실패 롤백
  · 초기화만으로는 Notification.requestPermission 을 절대 부르지 않는다
- Python 스크립트: scripts/send_daily_push.py 변동 계산(중복 단지 제거 · 변동 0건이면 호출 없음) · --dry-run
  · 실제 HTTP 호출(로컬 서버 모킹) 헤더/본문 · nextSkip 이어 보내기 · VAPID 미설정 503 정상 종료 · 토큰 없음 exit 2
  · scripts/generate_vapid_keys.py 키 형식
"""
import base64
import hashlib
import hmac as hmac_mod
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from datetime import datetime, timezone, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

import build_site as bs  # noqa: E402

try:
    import quickjs  # type: ignore
except Exception:  # pragma: no cover
    quickjs = None

try:
    import esprima  # type: ignore
except Exception:  # pragma: no cover
    esprima = None

try:
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature, encode_dss_signature
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    HAVE_CRYPTOGRAPHY = True
except Exception:  # pragma: no cover
    HAVE_CRYPTOGRAPHY = False

DIST = os.path.join(REPO_ROOT, "dist")
FUNCS = os.path.join(REPO_ROOT, "functions")
KST = timezone(timedelta(hours=9))

ADMIN_TOKEN = "admin-secret-push-token"
SITE = "https://apt-radar-5gh.pages.dev"

V2A_PUSH_START = "/* ── 47행: '오늘의 변동' 웹 푸시 알림 토글"
V2A_NEWS_START = "/* ── 46행: 부동산 뉴스 전용 화면"


# ── 공통 유틸 ────────────────────────────────────────────────────────────────

def b64u(raw):
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def b64u_decode(s):
    t = str(s).replace("-", "+").replace("_", "/")
    while len(t) % 4:
        t += "="
    return base64.b64decode(t)


def gen_p256():
    priv = ec.generate_private_key(ec.SECP256R1())
    d = priv.private_numbers().private_value.to_bytes(32, "big")
    pub = priv.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    return {"d": d.hex(), "pub": pub.hex()}


def gen_vapid():
    k = gen_p256()
    return {
        "publicKey": b64u(bytes.fromhex(k["pub"])),
        "privateKey": b64u(bytes.fromhex(k["d"])),
        "subject": "mailto:kwangil7.lee@gmail.com",
    }


def make_sub(endpoint, auth_seed=b"auth-secret-16by"):
    ua = gen_p256()
    auth = auth_seed[:16]
    return {
        "endpoint": endpoint,
        "ua": ua,
        "auth": auth,
        "p256dh": b64u(bytes.fromhex(ua["pub"])),
        "authB64": b64u(auth),
    }


def make_sub_record(sub, created="2026-12-27T00:00:00.000Z"):
    return json.dumps(
        {
            "v": 1,
            "endpoint": sub["endpoint"],
            "p256dh": sub["p256dh"],
            "auth": sub["authB64"],
            "createdAt": created,
            "updatedAt": created,
        }
    )


def sub_kv_key(endpoint):
    return "push:sub:" + hashlib.sha256(endpoint.encode("utf-8")).hexdigest()


def decrypt_aes128gcm(sub, body):
    """RFC 8291 aes128gcm 본문을 구독자의 개인키로 복호화해 JSON 페이로드를 돌려준다."""
    salt = body[0:16]
    rs = int.from_bytes(body[16:20], "big")
    idlen = body[20]
    as_pub = body[21:21 + idlen]
    ciphertext = body[21 + idlen:]
    assert rs == 4096, rs
    assert idlen == 65, idlen
    assert as_pub[0] == 4
    ua_priv = ec.derive_private_key(int(sub["ua"]["d"], 16), ec.SECP256R1())
    as_key = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), as_pub)
    shared = ua_priv.exchange(ec.ECDH(), as_key)
    ua_pub = bytes.fromhex(sub["ua"]["pub"])
    prk_key = hmac_mod.new(sub["auth"], shared, hashlib.sha256).digest()
    key_info = b"WebPush: info\x00" + ua_pub + as_pub
    ikm = hmac_mod.new(prk_key, key_info + b"\x01", hashlib.sha256).digest()
    prk = hmac_mod.new(salt, ikm, hashlib.sha256).digest()
    cek = hmac_mod.new(prk, b"Content-Encoding: aes128gcm\x00\x01", hashlib.sha256).digest()[:16]
    nonce = hmac_mod.new(prk, b"Content-Encoding: nonce\x00\x01", hashlib.sha256).digest()[:12]
    plain = AESGCM(cek).decrypt(nonce, ciphertext, None)
    assert plain[-1] == 2, plain[-1]
    return json.loads(plain[:-1].decode("utf-8"))


def verify_vapid_header(auth_header, vapid_public_b64, expected_aud, expected_sub):
    assert auth_header.startswith("vapid t="), auth_header[:30]
    rest = auth_header[len("vapid t="):]
    token, k = rest.split(", k=")
    assert k == vapid_public_b64
    h64, c64, s64 = token.split(".")
    header = json.loads(b64u_decode(h64))
    claims = json.loads(b64u_decode(c64))
    assert header == {"typ": "JWT", "alg": "ES256"}, header
    assert claims["aud"] == expected_aud, claims
    assert claims["sub"] == expected_sub, claims
    now = int(datetime.now(timezone.utc).timestamp())
    assert now < claims["exp"] <= now + 24 * 3600 + 60, claims
    sig = b64u_decode(s64)
    assert len(sig) == 64, len(sig)
    r = int.from_bytes(sig[:32], "big")
    s = int.from_bytes(sig[32:], "big")
    pub = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), b64u_decode(vapid_public_b64))
    try:
        pub.verify(encode_dss_signature(r, s), (h64 + "." + c64).encode("ascii"), ec.ECDSA(hashes.SHA256()))
    except InvalidSignature:  # pragma: no cover
        raise AssertionError("VAPID JWT 서명이 공개키로 검증되지 않습니다")
    return claims


# ── 정적 테스트 ──────────────────────────────────────────────────────────────

class WebPushStaticTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(DIST, "index.html"), encoding="utf-8") as f:
            cls.html = f.read()
        with open(os.path.join(DIST, "app.js"), encoding="utf-8") as f:
            cls.app = f.read()
        with open(os.path.join(DIST, "sw.js"), encoding="utf-8") as f:
            cls.sw = f.read()
        cls.views = bs.build_v2a_views_html(12345)
        cls.home = bs.build_v2a_home_html(12345, {"verdict_key": "risk", "verdict_txt": "위험", "sale_short": "5.8억",
                                                  "net_man": 520, "pmt": 199, "mgmt": 60, "remain": 261, "pct": 38, "note": "x"})
        cls.home_section = cls.html[cls.html.index('id="v2aHome"'):cls.html.index('<!-- ── V2A 전용 서브 화면')]

    def test_function_files_exist_with_expected_exports(self):
        files = {
            "functions/_lib/webpush.js": ["encryptPayload", "createVapidJwt", "buildPushRequest"],
            "functions/api/push/config.js": ["onRequestGet"],
            "functions/api/push/subscribe.js": ["onRequestPost", "onRequestDelete"],
            "functions/api/push/stats.js": ["onRequestGet"],
            "functions/api/push/send.js": ["onRequestPost", "buildDailyPushPayload"],
        }
        for rel, names in files.items():
            src = open(os.path.join(REPO_ROOT, rel), encoding="utf-8").read()
            for n in names:
                self.assertIn("export ", src, rel)
                self.assertRegex(src, r"export\s+(async\s+)?function\s+" + re.escape(n), rel)

    def test_no_vapid_private_key_leak_in_public_config_or_stats(self):
        cfg = open(os.path.join(REPO_ROOT, "functions/api/push/config.js"), encoding="utf-8").read()
        # config 응답은 { enabled, publicKey } 뿐 — 비밀키·subject 는 응답에 넣지 않는다
        self.assertIn("return json({ enabled, publicKey: enabled ? pub : null }, 200);", cfg)
        self.assertEqual(cfg.count("return json("), 1)
        stats = open(os.path.join(REPO_ROOT, "functions/api/push/stats.js"), encoding="utf-8").read()
        for bad in ["endpoint", "p256dh", "p256dh"]:
            self.assertNotIn(bad + ":", stats)
        # 저장소 어디에도 실제 VAPID 비밀키 리터럴이 없다(설정 이름·변수로만 등장)
        self.assertNotRegex(cfg, r"VAPID_PRIVATE_KEY\s*=\s*['\"][A-Za-z0-9_-]{40,}")
        send = open(os.path.join(REPO_ROOT, "functions/api/push/send.js"), encoding="utf-8").read()
        # send.js 에서 privateKey 라는 이름은 readVapid 안에서만 쓰인다(응답·로그·다른 함수 0개)
        rv = send[send.index("function readVapid"):send.index("function fmtCount")]
        self.assertIn("return { publicKey, privateKey, subject };", rv)
        outside = send[:send.index("function readVapid")] + send[send.index("function fmtCount"):]
        self.assertNotIn("privateKey", outside)

    def test_changes_view_has_single_quiet_toggle_and_ios_note(self):
        views = self.views
        # '오늘의 변동' 화면 안에 푸시 토글 버튼 1개
        sec_start = views.index('id="v2aViewChanges"')
        sec = views[sec_start:views.index("</section>", sec_start)]
        self.assertEqual(sec.count('id="v2aPushBox"'), 1)
        self.assertEqual(sec.count('id="v2aPushBtn"'), 1)
        self.assertIn('class="v2a-push" id="v2aPushBox" hidden', sec)
        self.assertIn('class="v2a-push-btn" id="v2aPushBtn" onclick="v2aPushToggle()" aria-pressed="false" hidden>변동 알림 받기</button>', sec)
        self.assertIn('id="v2aPushNote" hidden', sec)
        # 첫 화면(홈)에는 권한 팝업·토스트 요청이 없고, '오늘의 변동' 줄 오른쪽 끝에 작은 [알림] 알약만 있다(47행 스티어링)
        home = self.home_section
        self.assertNotIn("v2aPushBox", home)
        self.assertNotIn("v2aPushBtn", home)
        self.assertNotIn("Notification.requestPermission", home)
        self.assertEqual(home.count('id="v2aPushPill"'), 1)
        self.assertIn('class="v2a-tdayrow" id="v2aTdayRow"', home)
        row_start = home.index('id="v2aTdayRow"')
        row = home[row_start:home.index("</div>", row_start) + 6]
        self.assertIn('id="v2aChgChip"', row)
        self.assertIn('class="v2a-tpush" id="v2aPushPill" onclick="v2aPushPillTap()" aria-pressed="false" aria-label="변동 알림 받기"', row)
        # 같은 줄 안에서 칩 오른쪽(뒤)에 알약이 온다
        self.assertLess(row.index('id="v2aChgChip"'), row.index('id="v2aPushPill"'))
        self.assertIn('id="v2aPushPillLb">알림</span>', row)
        # 실제 권한 요청 호출은 버튼 클릭(v2aPushToggle) 안 한 곳뿐 — 자동 팝업 없음 (콜백 인자를 받는 한 번의 호출)
        self.assertEqual(self.app.count("Notification.requestPermission("), 1)

    def test_request_permission_only_inside_toggle_click(self):
        js = self.app
        push_js = js[js.index(V2A_PUSH_START):js.index(V2A_NEWS_START)]
        self.assertEqual(push_js.count("Notification.requestPermission("), 1)
        idx_toggle = push_js.index("function v2aPushToggle()")
        idx_perm = push_js.index("Notification.requestPermission(")
        self.assertGreater(idx_perm, idx_toggle)
        # init 함수에는 권한 요청이 없다(읽기만)
        init_src = push_js[push_js.index("function v2aPushInit("):push_js.index("function v2aPushRefresh()")]
        self.assertNotIn("requestPermission", init_src)
        # 홈 알약 탭 함수(v2aPushPillTap)는 토글을 부르기만 하고 권한 요청을 직접 하지 않는다
        pill_src = push_js[push_js.index("function v2aPushPillTap()"):push_js.index("function v2aPushToggle()")]
        self.assertNotIn("requestPermission", pill_src)

    def test_js_labels_and_ios_install_note(self):
        js = self.app
        for needle in [
            "var V2A_PUSH = {",
            "var V2A_PUSH_NOTE = {",
            "function v2aPushInit(force)",
            "function v2aPushToggle()",
            "function v2aPushOff()",
            "function v2aPushRender()",
            "function v2aPushPillTap()",
            "function v2aPushToast(msg, isErr)",
            'btn.textContent = st.busy ? "설정 중..." : (st.subscribed ? "알림 켜짐 · 끄기" : "변동 알림 받기");',
            'plb.textContent = busy ? "설정 중..." : (on ? "알림 켜짐" : "알림");',
            "홈 화면에 앱 추가 후 알림을 켤 수 있어요",
            "홈 화면에 앱을 추가한 브라우저에서 알림을 켤 수 있어요",
            "알림 준비 중이에요",
            "알림 권한이 차단돼 있어요",
            "알림 권한 허용을 눌러야 켤 수 있어요",
            "서버 저장에 실패했어요 (",
            "알림 구독에 실패했어요 (",
            "알림 서비스를 불러오지 못했어요",
            'v2aPushToast("오늘의 변동 알림을 켰어요", false);',
            'fetch("/api/push/config"',
            'fetch("/api/push/subscribe"',
            'method: "POST"',
            'method: "DELETE"',
            "userVisibleOnly: true",
            "applicationServerKey",
            "try { v2aPushInit(); v2aPushRefresh(); } catch (ePush) {}",
            "try { v2aPushInit(); v2aPushRefresh(); } catch (ePushHome) {}",
        ]:
            self.assertIn(needle, js, needle)
        # 새 코드에 이모지·별표 없음
        push_js = js[js.index(V2A_PUSH_START):js.index(V2A_NEWS_START)]
        for bad in ["🔗", "⭐", "🔥", "✨", "💡", "🚀", "🔔", "**"]:
            self.assertNotIn(bad, push_js, bad)
        self.assertNotIn("🔔", self.views[self.views.index('id="v2aViewChanges"'):self.views.index('id="v2aViewChanges"') + 2000])
        self.assertNotIn("🔔", self.home_section)

    def test_css_added_inside_v2a_section_without_collision(self):
        for needle in [
            ".v2a-push { display: flex;",
            ".v2a-push-btn { display: inline-flex;",
            ".v2a-push-btn.on {",
            ".v2a-push-btn.is-busy::before {",
            ".v2a-push-note {",
            ".v2a-push-note.to-ok {",
            # 첫 화면 '오늘의 변동' 줄 + 오른쪽 끝 알림 알약(한 줄 32px, 높이 증가 0)
            ".v2a-tdayrow { flex: 0 0 auto; display: flex; align-items: center; gap: 6px; width: 100%; height: 32px; margin-top: 4px; }",
            ".v2a-tday { flex: 1 1 auto; min-width: 0; display: flex; align-items: center; gap: 6px; height: 32px;",
            ".v2a-tpush { flex: 0 0 auto; display: inline-flex; align-items: center; justify-content: center; gap: 3px; height: 32px;",
            ".v2a-tpush.on {",
            ".v2a-tpush.is-busy::before {",
            ".app-toast.is-err{",
        ]:
            self.assertIn(needle, self.html, needle)

    def test_sw_has_push_and_notificationclick_handlers(self):
        self.assertEqual(self.sw, bs.PWA_SW_JS)
        if esprima is not None:
            esprima.parseScript(self.sw)
        self.assertIn('self.addEventListener("push"', self.sw)
        self.assertIn('self.addEventListener("notificationclick"', self.sw)
        self.assertIn("showNotification", self.sw)
        self.assertIn('icon: "/icon-192.png"', self.sw)
        self.assertIn("self.clients.matchAll", self.sw)
        self.assertIn("openWindow", self.sw)
        # 기존 캐시 이름 유지
        self.assertIn('"apt-radar-static-v3"', self.sw)
        self.assertIn('"apt-radar-html-v2"', self.sw)

    def test_docs_and_workflow_snippet(self):
        doc = open(os.path.join(REPO_ROOT, "docs/webpush-daily-change.md"), encoding="utf-8").read()
        for needle in [
            "VAPID_PUBLIC_KEY", "VAPID_PRIVATE_KEY", "VAPID_SUBJECT", "RADAR_ADMIN_TOKEN", "RADAR_EVENTS",
            "GET /api/push/config", "POST /api/push/subscribe", "DELETE /api/push/subscribe",
            "GET /api/push/stats", "POST /api/push/send", "scripts/send_daily_push.py",
        ]:
            self.assertIn(needle, doc, needle)
        snippet = open(os.path.join(REPO_ROOT, "drafts/webpush_workflow_snippet.yml"), encoding="utf-8").read()
        self.assertIn("python scripts/send_daily_push.py", snippet)
        self.assertIn("secrets.RADAR_ADMIN_TOKEN", snippet)
        self.assertIn("Run 08:30 Change Alert Bot", snippet)
        # 워크플로에는 어떤 비밀키도 넣지 않는다(VAPID 는 Cloudflare Pages 환경변수에만)
        self.assertNotIn("secrets.VAPID", snippet)
        for line in snippet.splitlines():
            if line.strip().startswith("#"):
                continue
            self.assertNotIn("VAPID", line)
        # .github/workflows 는 이 PR에서 건드리지 않는다(스니펫만 제안) — 단, 저장소 주인이 스니펫을 radar_alert.yml 에 이미 붙였으면
        # 그 스텝은 비밀키(VAPID) 없이 secrets.RADAR_ADMIN_TOKEN 만 써야 한다.
        for wf in ["auto_update.yml", "update_news.yml"]:
            src = open(os.path.join(REPO_ROOT, ".github/workflows", wf), encoding="utf-8").read()
            self.assertNotIn("send_daily_push", src)
        wf_src = open(os.path.join(REPO_ROOT, ".github/workflows", "radar_alert.yml"), encoding="utf-8").read()
        if "send_daily_push" in wf_src:
            step = wf_src[wf_src.index("send_daily_push") - 400:wf_src.index("send_daily_push") + 200]
            self.assertIn("secrets.RADAR_ADMIN_TOKEN", step)
            self.assertNotIn("secrets.VAPID", step)

    def test_build_site_source_contains_push_block(self):
        self.assertIn("v2aPushBox", bs.V2A_CSS + bs.build_v2a_views_html(1))
        src = open(os.path.join(REPO_ROOT, "build_site.py"), encoding="utf-8").read()
        self.assertIn('self.addEventListener("push"', src)
        self.assertIn('self.addEventListener("notificationclick"', src)


# ── quickjs: Cloudflare Functions 런타임 대역 ─────────────────────────────────

SHIM_JS = r'''
var __done = null;
function Response(body, init) {
  this._body = (typeof body === "string") ? body : String(body);
  this.status = (init && init.status) || 200;
  this.ok = this.status >= 200 && this.status < 300;
  this.headers = (init && init.headers) || {};
}
Response.prototype.text = function () { return Promise.resolve(String(this._body)); };
Response.prototype.json = function () { return Promise.resolve(JSON.parse(this._body)); };

function TextEncoder() {}
TextEncoder.prototype.encode = function (str) {
  var out = [];
  for (var i = 0; i < str.length; i++) {
    var c = str.charCodeAt(i);
    if (c >= 0xD800 && c <= 0xDBFF) {
      var c2 = str.charCodeAt(++i);
      c = 0x10000 + ((c - 0xD800) << 10) + (c2 - 0xDC00);
    }
    if (c < 0x80) out.push(c);
    else if (c < 0x800) out.push(0xC0 | (c >> 6), 0x80 | (c & 63));
    else if (c < 0x10000) out.push(0xE0 | (c >> 12), 0x80 | ((c >> 6) & 63), 0x80 | (c & 63));
    else out.push(0xF0 | (c >> 18), 0x80 | ((c >> 12) & 63), 0x80 | ((c >> 6) & 63), 0x80 | (c & 63));
  }
  return new Uint8Array(out);
};

var __B64 = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
function btoa(bin) {
  bin = String(bin);
  var out = "";
  for (var i = 0; i < bin.length; i += 3) {
    var b0 = bin.charCodeAt(i);
    var has1 = i + 1 < bin.length, has2 = i + 2 < bin.length;
    var b1 = has1 ? bin.charCodeAt(i + 1) : 0;
    var b2 = has2 ? bin.charCodeAt(i + 2) : 0;
    out += __B64.charAt(b0 >> 2);
    out += __B64.charAt(((b0 & 3) << 4) | (b1 >> 4));
    out += has1 ? __B64.charAt(((b1 & 15) << 2) | (b2 >> 6)) : "=";
    out += has2 ? __B64.charAt(b2 & 63) : "=";
  }
  return out;
}
function atob(s) {
  s = String(s).replace(/=+$/, "");
  var out = "", bits = 0, acc = 0; // acc 는 6비트씩 shift 되어 32비트 안에서 충분하다
  for (var i = 0; i < s.length; i++) {
    var idx = __B64.indexOf(s.charAt(i));
    if (idx < 0) throw new Error("bad base64");
    acc = (acc << 6) | idx;
    bits += 6;
    if (bits >= 8) { bits -= 8; out += String.fromCharCode((acc >> bits) & 255); }
  }
  return out;
}
function __toHex(data) {
  if (data === null || data === undefined) return "";
  var u = (data instanceof Uint8Array) ? data : new Uint8Array(data);
  var s = "";
  for (var i = 0; i < u.length; i++) s += (u[i] < 16 ? "0" : "") + u[i].toString(16);
  return s;
}
function __fromHex(hex) {
  var arr = new Uint8Array(hex.length / 2);
  for (var i = 0; i < arr.length; i++) arr[i] = parseInt(hex.substr(i * 2, 2), 16);
  return arr;
}
function __b64uToHex(s) {
  var t = String(s).replace(/-/g, "+").replace(/_/g, "/");
  while (t.length % 4) t += "=";
  var bin = atob(t);
  var out = "";
  for (var i = 0; i < bin.length; i++) out += (bin.charCodeAt(i) < 16 ? "0" : "") + bin.charCodeAt(i).toString(16);
  return out;
}

var crypto = {
  getRandomValues: function (arr) {
    var b = __fromHex(host_random_hex(arr.length));
    for (var i = 0; i < arr.length; i++) arr[i] = b[i];
    return arr;
  },
  subtle: {
    digest: function (alg, data) {
      return Promise.resolve(__fromHex(host_sha256(__toHex(data))).buffer);
    },
    importKey: function (format, keyData, alg, extractable, usages) {
      var name = alg && alg.name;
      if (name === "HMAC") return Promise.resolve({ __type: "hmac", keyHex: __toHex(keyData) });
      if (name === "ECDH") return Promise.resolve({ __type: "ecdh-pub", pubHex: __toHex(keyData) });
      if (name === "AES-GCM") return Promise.resolve({ __type: "aes", keyHex: __toHex(keyData) });
      if (name === "ECDSA") {
        if (format === "jwk" && keyData && keyData.d) return Promise.resolve({ __type: "ecdsa", dHex: __b64uToHex(keyData.d) });
        return Promise.reject(new Error("bad ecdsa import"));
      }
      return Promise.reject(new Error("unsupported importKey " + name));
    },
    generateKey: function (alg, extractable, usages) {
      if (alg && alg.name === "ECDH") {
        var g = JSON.parse(host_p256_generate());
        return Promise.resolve({
          publicKey: { __type: "ecdh-pub-gen", pubHex: g.pub },
          privateKey: { __type: "ecdh-priv", dHex: g.d }
        });
      }
      return Promise.reject(new Error("unsupported generateKey"));
    },
    exportKey: function (format, key) {
      if (format === "raw" && key && key.pubHex) return Promise.resolve(__fromHex(key.pubHex).buffer);
      return Promise.reject(new Error("unsupported exportKey"));
    },
    deriveBits: function (alg, privateKey, length) {
      if (alg && alg.name === "ECDH" && privateKey && privateKey.dHex && alg.public && alg.public.pubHex) {
        return Promise.resolve(__fromHex(host_ecdh(privateKey.dHex, alg.public.pubHex)).buffer);
      }
      return Promise.reject(new Error("unsupported deriveBits"));
    },
    sign: function (alg, key, data) {
      if (alg === "HMAC" || (alg && alg.name === "HMAC")) {
        return Promise.resolve(__fromHex(host_hmac_sha256(key.keyHex, __toHex(data))).buffer);
      }
      if (alg && alg.name === "ECDSA") {
        return Promise.resolve(__fromHex(host_ecdsa_sign(key.dHex, __toHex(data))).buffer);
      }
      return Promise.reject(new Error("unsupported sign"));
    },
    encrypt: function (alg, key, data) {
      if (alg && alg.name === "AES-GCM") {
        return Promise.resolve(__fromHex(host_aesgcm_encrypt(key.keyHex, __toHex(alg.iv), __toHex(data))).buffer);
      }
      return Promise.reject(new Error("unsupported encrypt"));
    }
  }
};

function URL(input, base) {
  var s = String(input);
  if (base && !/^[a-zA-Z][a-zA-Z0-9+.-]*:/.test(s)) {
    var bm = String(base).match(/^([a-zA-Z][a-zA-Z0-9+.-]*):\/\/([^\/?#]+)/);
    if (bm) {
      if (s.charAt(0) === "/") s = bm[1] + "://" + bm[2] + s;
      else s = String(base).replace(/[^\/]*$/, "") + s;
    }
  }
  var m = s.match(/^([a-zA-Z][a-zA-Z0-9+.-]*):\/\/(?:([^:@\/?#]*)(?::([^@\/?#]*))?@)?([^\/?#:]+)(?::(\d+))?([^?#]*)(\?[^#]*)?(#.*)?$/);
  this.protocol = m ? (m[1].toLowerCase() + ":") : "";
  this.username = (m && m[2]) || "";
  this.password = (m && m[3]) || "";
  this.hostname = m ? m[4].toLowerCase() : "";
  this.port = (m && m[5]) || "";
  this.host = this.hostname + (this.port ? ":" + this.port : "");
  this.pathname = (m && m[6]) ? m[6] : (m ? "/" : "");
  var q = (m && m[7]) ? m[7].slice(1) : "";
  var hash = (m && m[8]) || "";
  this.origin = this.protocol ? (this.protocol + "//" + this.host) : "";
  this.href = this.origin + this.pathname + (q ? "?" + q : "") + hash;
  this.searchParams = { get: function (k) {
    var parts = q ? q.split("&") : [];
    for (var i = 0; i < parts.length; i++) {
      var kv = parts[i].split("=");
      if (decodeURIComponent(kv[0] || "") === k) return decodeURIComponent((kv.slice(1).join("=") || "").replace(/\+/g, " "));
    }
    return null;
  } };
}

function makeKV(seed, options) {
  options = options || {};
  var store = {};
  var keys = Object.keys(seed || {});
  for (var i = 0; i < keys.length; i++) store[keys[i]] = seed[keys[i]];
  var pageSize = options.pageSize || 1000;
  var failList = !!options.failList;
  var calls = { list: 0, get: 0, put: 0, delete: 0, cursors: [], prefixes: [], deleted: [], puts: [] };
  return {
    get: function (k) { calls.get++; return Promise.resolve(Object.prototype.hasOwnProperty.call(store, k) ? store[k] : null); },
    put: function (k, v, opts) { calls.put++; calls.puts.push({ key: k, ttl: opts && opts.expirationTtl }); store[k] = String(v); return Promise.resolve(); },
    delete: function (k) { calls.delete++; calls.deleted.push(k); delete store[k]; return Promise.resolve(); },
    list: function (opts) {
      calls.list++;
      var prefix = (opts && opts.prefix) || "";
      calls.prefixes.push(prefix);
      var cursor = (opts && opts.cursor) || "";
      var start = cursor ? (parseInt(String(cursor).replace(/^c:/, ""), 10) || 0) : 0;
      calls.cursors.push(start);
      if (failList) return Promise.reject(new Error("kv list failed"));
      var names = Object.keys(store).filter(function (k) { return k.indexOf(prefix) === 0; }).sort();
      var limit = (opts && opts.limit) ? opts.limit : pageSize;
      if (limit > pageSize) limit = pageSize;
      var slice = names.slice(start, start + limit);
      var next = start + slice.length;
      var complete = next >= names.length;
      return Promise.resolve({
        keys: slice.map(function (n) { return { name: n }; }),
        list_complete: complete,
        cursor: complete ? undefined : "c:" + next
      });
    },
    _calls: calls,
    _store: store
  };
}

var __fetchCalls = [];
var __fetchMap = {};
function fetch(url, init) {
  __fetchCalls.push({
    url: url,
    method: (init && init.method) || "GET",
    headers: (init && init.headers) || {},
    bodyHex: (init && init.body) ? __toHex(init.body) : ""
  });
  var status = 201;
  if (Object.prototype.hasOwnProperty.call(__fetchMap, url)) status = __fetchMap[url];
  if (status === -1) return Promise.reject(new Error("network down"));
  return Promise.resolve({ status: status, ok: status >= 200 && status < 300 });
}
'''

FN_DRIVER = r'''
var __env = {};
if (__cfg.adminToken !== null && __cfg.adminToken !== undefined) __env.RADAR_ADMIN_TOKEN = __cfg.adminToken;
if (__cfg.vapid !== null && __cfg.vapid !== undefined) {
  if (__cfg.vapid.publicKey !== undefined) __env.VAPID_PUBLIC_KEY = __cfg.vapid.publicKey;
  if (__cfg.vapid.privateKey !== undefined) __env.VAPID_PRIVATE_KEY = __cfg.vapid.privateKey;
  if (__cfg.vapid.subject !== undefined) __env.VAPID_SUBJECT = __cfg.vapid.subject;
}
if (__cfg.hasKv !== false) __env.RADAR_EVENTS = makeKV(__seed, __cfg.kvOpts || {});
__fetchMap = __cfg.fetchMap || {};
var __h = {};
Object.keys(__headers || {}).forEach(function (k) { __h[k.toLowerCase()] = __headers[k]; });
var __request = {
  method: __cfg.method || "GET",
  url: __cfg.url,
  headers: { get: function (k) { var v = __h[String(k).toLowerCase()]; return v === undefined ? null : v; } },
  text: function () { return Promise.resolve(__reqBody === null ? "" : __reqBody); }
};
var __fn = null;
if (__cfg.handler === "config") __fn = onRequestGet;
else if (__cfg.handler === "subscribe") __fn = (__cfg.method === "DELETE") ? onRequestDelete : onRequestPost;
else if (__cfg.handler === "stats") __fn = onRequestGet;
else if (__cfg.handler === "send") __fn = onRequestPost;
var __p = __fn({ request: __request, env: __env });
__p.then(function (res) {
  var out = { status: res.status, headers: res.headers, raw: res._body };
  try { out.body = JSON.parse(res._body); } catch (e) { out.body = res._body; }
  if (__env.RADAR_EVENTS) { out.store = __env.RADAR_EVENTS._store; out.calls = __env.RADAR_EVENTS._calls; }
  out.fetchCalls = __fetchCalls;
  __done = JSON.stringify(out);
}).catch(function (e) {
  __done = JSON.stringify({ error: String((e && e.stack) || e) });
});
'''


def _strip_module(src):
    src = re.sub(r"^\s*import\s+[^;]+;\s*$", "", src, flags=re.M)
    src = re.sub(r"^\s*export\s+", "", src, flags=re.M)
    return src


def _read(rel):
    with open(os.path.join(REPO_ROOT, rel), encoding="utf-8") as f:
        return f.read()


def _fn_js(kind):
    lib = _strip_module(_read("functions/_lib/webpush.js"))
    if kind == "config":
        return lib + "\n" + _strip_module(_read("functions/api/push/config.js"))
    if kind == "subscribe":
        return lib + "\n" + _strip_module(_read("functions/api/push/subscribe.js"))
    if kind == "stats":
        return _strip_module(_read("functions/api/push/stats.js"))
    if kind == "send":
        return lib + "\n" + _strip_module(_read("functions/api/push/send.js"))
    raise ValueError(kind)


def _host_fns():
    return {
        "host_sha256": lambda hexstr: hashlib.sha256(bytes.fromhex(hexstr)).hexdigest(),
        "host_hmac_sha256": lambda keyhex, msghex: hmac_mod.new(bytes.fromhex(keyhex), bytes.fromhex(msghex), hashlib.sha256).hexdigest(),
        "host_random_hex": lambda n: os.urandom(int(n)).hex(),
        "host_p256_generate": lambda: json.dumps(gen_p256()),
        "host_ecdh": lambda dhex, pubhex: ec.derive_private_key(int(dhex, 16), ec.SECP256R1()).exchange(
            ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), bytes.fromhex(pubhex))
        ).hex(),
        "host_ecdsa_sign": _host_ecdsa_sign,
        "host_aesgcm_encrypt": _host_aesgcm_encrypt,
    }


def _host_ecdsa_sign(dhex, msghex):
    priv = ec.derive_private_key(int(dhex, 16), ec.SECP256R1())
    der = priv.sign(bytes.fromhex(msghex), ec.ECDSA(hashes.SHA256()))
    r, s = decode_dss_signature(der)
    return (r.to_bytes(32, "big") + s.to_bytes(32, "big")).hex()


def _host_aesgcm_encrypt(keyhex, ivhex, pthex):
    return AESGCM(bytes.fromhex(keyhex)).encrypt(bytes.fromhex(ivhex), bytes.fromhex(pthex), None).hex()


def _vapid_cfg(env):
    keys = ("VAPID_PUBLIC_KEY", "VAPID_PRIVATE_KEY", "VAPID_SUBJECT")
    if not any(k in env for k in keys):
        return None
    out = {}
    if "VAPID_PUBLIC_KEY" in env:
        out["publicKey"] = env["VAPID_PUBLIC_KEY"]
    if "VAPID_PRIVATE_KEY" in env:
        out["privateKey"] = env["VAPID_PRIVATE_KEY"]
    if "VAPID_SUBJECT" in env:
        out["subject"] = env["VAPID_SUBJECT"]
    return out


def run_fn(kind, *, method="GET", url=None, headers=None, body=None, env=None, seed=None, kv_opts=None, fetch_map=None):
    if quickjs is None:
        raise unittest.SkipTest("quickjs 패키지가 없어 함수 실행 테스트를 건너뜁니다")
    if not HAVE_CRYPTOGRAPHY:
        raise unittest.SkipTest("cryptography 패키지가 없어 암호화 실행 테스트를 건너뜁니다")
    env = dict(env or {})
    cfg = {
        "handler": kind,
        "method": method,
        "url": url or (SITE + "/api/push/" + ("send" if kind == "send" else kind)),
        "adminToken": env.get("RADAR_ADMIN_TOKEN"),
        "vapid": _vapid_cfg(env),
        "hasKv": env.get("hasKv", True),
        "kvOpts": kv_opts or {},
        "fetchMap": fetch_map or {},
    }
    ctx = quickjs.Context()
    for name, fn in _host_fns().items():
        ctx.add_callable(name, fn)
    ctx.eval(SHIM_JS)
    ctx.eval(_fn_js(kind))
    ctx.eval("var __seed = " + json.dumps(seed or {}, ensure_ascii=False) + ";")
    ctx.eval("var __cfg = " + json.dumps(cfg, ensure_ascii=False) + ";")
    ctx.eval("var __headers = " + json.dumps(headers or {}, ensure_ascii=False) + ";")
    ctx.eval("var __reqBody = " + json.dumps(body, ensure_ascii=False) + ";")
    ctx.eval(FN_DRIVER)
    for _ in range(5000):
        if ctx.eval("__done !== null"):
            break
        if not ctx.execute_pending_job():
            if ctx.eval("__done !== null"):
                break
            break
    res = ctx.eval("__done")
    if not res:
        raise AssertionError("%s 핸들러가 끝나지 않았습니다" % kind)
    out = json.loads(res)
    if "error" in out:
        raise AssertionError("%s 핸들러 오류: %s" % (kind, out["error"]))
    return out


# ── functions: config.js ────────────────────────────────────────────────────

@unittest.skipIf(quickjs is None or not HAVE_CRYPTOGRAPHY, "quickjs/cryptography 없음")
class PushConfigFnTest(unittest.TestCase):
    def test_enabled_returns_public_key_only(self):
        v = gen_vapid()
        res = run_fn("config", env={"VAPID_PUBLIC_KEY": v["publicKey"], "VAPID_PRIVATE_KEY": v["privateKey"], "VAPID_SUBJECT": v["subject"]})
        self.assertEqual(res["status"], 200)
        self.assertEqual(res["body"], {"enabled": True, "publicKey": v["publicKey"]})
        self.assertNotIn(v["privateKey"], res["raw"])
        self.assertNotIn(v["subject"], res["raw"])
        self.assertEqual(res["headers"]["cache-control"], "no-store")

    def test_missing_or_bad_env_disables(self):
        v = gen_vapid()
        cases = [
            {},
            {"VAPID_PUBLIC_KEY": v["publicKey"]},
            {"VAPID_PUBLIC_KEY": v["publicKey"], "VAPID_PRIVATE_KEY": v["privateKey"]},
            {"VAPID_PUBLIC_KEY": v["publicKey"], "VAPID_PRIVATE_KEY": "short", "VAPID_SUBJECT": v["subject"]},
            {"VAPID_PUBLIC_KEY": "not-a-key", "VAPID_PRIVATE_KEY": v["privateKey"], "VAPID_SUBJECT": v["subject"]},
            {"VAPID_PUBLIC_KEY": v["publicKey"], "VAPID_PRIVATE_KEY": v["privateKey"], "VAPID_SUBJECT": "ftp://x"},
        ]
        for env in cases:
            res = run_fn("config", env=env)
            self.assertEqual(res["status"], 200, env)
            self.assertEqual(res["body"], {"enabled": False, "publicKey": None}, env)


# ── functions: subscribe.js ─────────────────────────────────────────────────

@unittest.skipIf(quickjs is None or not HAVE_CRYPTOGRAPHY, "quickjs/cryptography 없음")
class PushSubscribeFnTest(unittest.TestCase):
    URL = SITE + "/api/push/subscribe"

    def _sub(self, endpoint="https://fcm.googleapis.com/fcm/send/abc123"):
        s = make_sub(endpoint)
        return s, {"endpoint": s["endpoint"], "keys": {"p256dh": s["p256dh"], "auth": s["authB64"]}}

    def test_post_stores_hashed_key_record_without_ip_or_ua(self):
        s, payload = self._sub()
        res = run_fn("subscribe", method="POST", url=self.URL, body=json.dumps(payload),
                     headers={"origin": SITE, "cf-connecting-ip": "203.0.113.9"}, seed={})
        self.assertEqual(res["status"], 201, res.get("body"))
        self.assertTrue(res["body"]["ok"])
        self.assertTrue(res["body"]["subscribed"])
        self.assertEqual(len(res["body"]["id"]), 8)
        key = sub_kv_key(s["endpoint"])
        self.assertIn(key, res["store"])
        self.assertNotIn(s["endpoint"], key)  # 키에 endpoint 원문 없음
        rec = json.loads(res["store"][key])
        self.assertEqual(rec["endpoint"], s["endpoint"])
        self.assertEqual(rec["p256dh"], s["p256dh"])
        self.assertEqual(rec["auth"], s["authB64"])
        self.assertEqual(rec["v"], 1)
        self.assertIn("createdAt", rec)
        self.assertEqual(rec["createdAt"], rec["updatedAt"])
        raw_store = json.dumps(res["store"])
        self.assertNotIn("203.0.113.9", raw_store)  # IP 저장 안 함
        self.assertNotIn("user-agent", raw_store.lower())
        self.assertEqual(res["headers"]["cache-control"], "no-store")

    def test_post_wrapped_subscription_shape_and_keeps_created_at(self):
        s, payload = self._sub("https://web.push.apple.com/abcDEF123")
        key = sub_kv_key(s["endpoint"])
        seed = {key: make_sub_record(s, created="2026-12-20T01:00:00.000Z")}
        res = run_fn("subscribe", method="POST", url=self.URL, body=json.dumps({"subscription": payload}),
                     headers={"origin": SITE}, seed=seed)
        self.assertEqual(res["status"], 201, res.get("body"))
        rec = json.loads(res["store"][key])
        self.assertEqual(rec["createdAt"], "2026-12-20T01:00:00.000Z")
        self.assertNotEqual(rec["updatedAt"], rec["createdAt"])

    def test_post_rejects_bad_endpoint(self):
        s, payload = self._sub()
        for endpoint in [
            "http://fcm.googleapis.com/fcm/send/abc",
            "https://user:pass@fcm.googleapis.com/fcm/send/abc",
            "https://fcm.googleapis.com:8443/fcm/send/abc",
            "https://localhost/abc",
            "not-a-url",
            "",
            "https://" + "a" * 1100 + ".com/x",
        ]:
            p = dict(payload, endpoint=endpoint)
            res = run_fn("subscribe", method="POST", url=self.URL, body=json.dumps(p), headers={"origin": SITE}, seed={})
            self.assertEqual(res["status"], 400, endpoint[:60])
            self.assertEqual(res["body"]["error"], "bad_endpoint", endpoint[:60])
            self.assertEqual(res["calls"]["put"], 0)

    def test_post_rejects_bad_keys(self):
        s, payload = self._sub()
        bad_p256 = b64u(b"\x04" + b"\x01" * 30)  # 길이 부족
        bad_first = b64u(b"\x05" + b"\x01" * 64)
        bad_auth = b64u(b"short")
        for keys in [
            {"p256dh": bad_p256, "auth": s["authB64"]},
            {"p256dh": bad_first, "auth": s["authB64"]},
            {"p256dh": s["p256dh"], "auth": bad_auth},
            {"p256dh": s["p256dh"]},
            {},
        ]:
            res = run_fn("subscribe", method="POST", url=self.URL, body=json.dumps({"endpoint": s["endpoint"], "keys": keys}),
                         headers={"origin": SITE}, seed={})
            self.assertEqual(res["status"], 400)
            self.assertEqual(res["body"]["error"], "bad_keys")
            self.assertEqual(res["calls"]["put"], 0)

    def test_post_rejects_bad_origin_json_size_and_kv(self):
        s, payload = self._sub()
        res = run_fn("subscribe", method="POST", url=self.URL, body=json.dumps(payload), headers={"origin": "https://evil.example"}, seed={})
        self.assertEqual(res["status"], 403)
        res = run_fn("subscribe", method="POST", url=self.URL, body="{bad", headers={"origin": SITE}, seed={})
        self.assertEqual(res["status"], 400)
        res = run_fn("subscribe", method="POST", url=self.URL, body="x" * 5000, headers={"origin": SITE}, seed={})
        self.assertEqual(res["status"], 413)
        res = run_fn("subscribe", method="POST", url=self.URL, body=json.dumps(payload), headers={"origin": SITE}, env={"hasKv": False})
        self.assertEqual(res["status"], 503)
        self.assertEqual(res["body"]["error"], "kv_not_bound")

    def test_post_rate_limit_per_ip_day(self):
        s, payload = self._sub()
        today = datetime.now(KST).strftime("%Y-%m-%d")
        iph = hashlib.sha256(b"push-rl:203.0.113.5").hexdigest()[:24]
        seed = {"push_cnt:" + today + ":" + iph: "30"}
        res = run_fn("subscribe", method="POST", url=self.URL, body=json.dumps(payload),
                     headers={"origin": SITE, "cf-connecting-ip": "203.0.113.5"}, seed=seed)
        self.assertEqual(res["status"], 429)
        self.assertEqual(res["body"]["error"], "rate_limited")
        self.assertEqual(res["calls"]["put"], 0)

    def test_delete_removes_by_body_or_query(self):
        s, _ = self._sub("https://updates.push.services.mozilla.com/wpush/v2/xyz")
        key = sub_kv_key(s["endpoint"])
        seed = {key: make_sub_record(s)}
        res = run_fn("subscribe", method="DELETE", url=self.URL, body=json.dumps({"endpoint": s["endpoint"]}),
                     headers={"origin": SITE}, seed=dict(seed))
        self.assertEqual(res["status"], 200)
        self.assertEqual(res["body"], {"ok": True, "removed": True})
        self.assertEqual(res["calls"]["deleted"], [key])
        self.assertNotIn(key, res["store"])
        # 이미 없는 구독도 200 removed:false (멱등)
        res2 = run_fn("subscribe", method="DELETE", url=self.URL, body=json.dumps({"endpoint": s["endpoint"]}),
                      headers={"origin": SITE}, seed={})
        self.assertEqual(res2["status"], 200)
        self.assertEqual(res2["body"], {"ok": True, "removed": False})
        # 쿼리 파라미터 방식
        from urllib.parse import quote
        res3 = run_fn("subscribe", method="DELETE", url=self.URL + "?endpoint=" + quote(s["endpoint"], safe=""),
                      body="", headers={"origin": SITE}, seed=dict(seed))
        self.assertEqual(res3["status"], 200)
        self.assertEqual(res3["body"], {"ok": True, "removed": True})
        # 잘못된 endpoint · 교차 출처
        res4 = run_fn("subscribe", method="DELETE", url=self.URL, body=json.dumps({"endpoint": "http://x.com/a"}),
                      headers={"origin": SITE}, seed={})
        self.assertEqual(res4["status"], 400)
        res5 = run_fn("subscribe", method="DELETE", url=self.URL, body=json.dumps({"endpoint": s["endpoint"]}),
                      headers={"origin": "https://evil.example"}, seed=dict(seed))
        self.assertEqual(res5["status"], 403)

    def test_immediate_counter_push_count_on_new_update_and_delete(self):
        # KV list() 전파 지연(실측 6~11초) 때문에 구독 직후 stats 가 0으로 보이지 않도록
        # subscribe/delete 가 즉시 카운터 push:count 를 함께 갱신한다.
        s, payload = self._sub("https://fcm.googleapis.com/fcm/send/cnt1")
        res = run_fn("subscribe", method="POST", url=self.URL, body=json.dumps(payload), headers={"origin": SITE}, seed={})
        self.assertEqual(res["status"], 201)
        self.assertEqual(res["store"].get("push:count"), "1")
        # 같은 endpoint 재등록(업데이트)은 카운트하지 않는다
        res2 = run_fn("subscribe", method="POST", url=self.URL, body=json.dumps(payload), headers={"origin": SITE}, seed=dict(res["store"]))
        self.assertEqual(res2["status"], 201)
        self.assertEqual(res2["store"].get("push:count"), "1")
        # 다른 구독은 +1
        s2, payload2 = self._sub("https://fcm.googleapis.com/fcm/send/cnt2")
        res3 = run_fn("subscribe", method="POST", url=self.URL, body=json.dumps(payload2), headers={"origin": SITE}, seed=dict(res2["store"]))
        self.assertEqual(res3["status"], 201)
        self.assertEqual(res3["store"].get("push:count"), "2")
        # 삭제하면 -1 (이미 없는 구독 삭제는 그대로)
        res4 = run_fn("subscribe", method="DELETE", url=self.URL, body=json.dumps({"endpoint": s["endpoint"]}), headers={"origin": SITE}, seed=dict(res3["store"]))
        self.assertEqual(res4["status"], 200)
        self.assertEqual(res4["store"].get("push:count"), "1")
        res5 = run_fn("subscribe", method="DELETE", url=self.URL, body=json.dumps({"endpoint": s["endpoint"]}), headers={"origin": SITE}, seed=dict(res4["store"]))
        self.assertEqual(res5["body"]["removed"], False)
        self.assertEqual(res5["store"].get("push:count"), "1")
        # 0 아래로는 내려가지 않는다
        seed0 = dict(res3["store"]); seed0["push:count"] = "0"
        res6 = run_fn("subscribe", method="DELETE", url=self.URL, body=json.dumps({"endpoint": s2["endpoint"]}), headers={"origin": SITE}, seed=seed0)
        self.assertEqual(res6["store"].get("push:count"), "0")


# ── functions: stats.js ─────────────────────────────────────────────────────

@unittest.skipIf(quickjs is None or not HAVE_CRYPTOGRAPHY, "quickjs/cryptography 없음")
class PushStatsFnTest(unittest.TestCase):
    URL = SITE + "/api/push/stats"

    def _seed(self, n):
        seed = {}
        for i in range(n):
            s = make_sub("https://fcm.googleapis.com/fcm/send/sub%03d" % i)
            seed[sub_kv_key(s["endpoint"])] = make_sub_record(s)
        # 구독이 아닌 키들은 세지 않는다
        seed["cnt:2026-12-28:visit"] = "10"
        seed["push_cnt:2026-12-28:abc"] = "1"
        seed["push:last"] = json.dumps({"date": "2026-12-28", "sent": 2, "removed": 1, "failed": 0, "deferred": 0})
        return seed

    def test_auth_and_config_errors(self):
        seed = self._seed(2)
        res = run_fn("stats", url=self.URL, headers={"x-radar-admin": ADMIN_TOKEN}, env={}, seed=seed)
        self.assertEqual(res["status"], 503)
        self.assertEqual(res["body"]["error"], "admin_not_configured")
        for headers in [{}, {"x-radar-admin": ""}, {"x-radar-admin": "wrong"}, {"x-radar-admin": ADMIN_TOKEN + "x"}]:
            res = run_fn("stats", url=self.URL, headers=headers, env={"RADAR_ADMIN_TOKEN": ADMIN_TOKEN}, seed=seed)
            self.assertEqual(res["status"], 401, headers)
            self.assertEqual(res["body"]["error"], "unauthorized")
        res = run_fn("stats", url=self.URL, headers={"x-radar-admin": ADMIN_TOKEN},
                     env={"RADAR_ADMIN_TOKEN": ADMIN_TOKEN, "hasKv": False})
        self.assertEqual(res["status"], 503)
        self.assertEqual(res["body"]["error"], "kv_not_bound")
        res = run_fn("stats", url=self.URL, headers={"x-radar-admin": ADMIN_TOKEN},
                     env={"RADAR_ADMIN_TOKEN": ADMIN_TOKEN}, seed=seed, kv_opts={"failList": True})
        self.assertEqual(res["status"], 503)
        self.assertEqual(res["body"]["error"], "kv_error")

    def test_counts_only_push_sub_keys_and_returns_last_send(self):
        res = run_fn("stats", url=self.URL, headers={"x-radar-admin": ADMIN_TOKEN},
                     env={"RADAR_ADMIN_TOKEN": ADMIN_TOKEN}, seed=self._seed(3))
        self.assertEqual(res["status"], 200)
        b = res["body"]
        self.assertEqual(b["subscribers"], 3)
        self.assertFalse(b["truncated"])
        self.assertEqual(b["lastSend"]["sent"], 2)
        self.assertIn("generatedAt", b)
        # 개별 구독 정보 0개
        for s in ["fcm.googleapis.com", "push:sub:", "p256dh"]:
            self.assertNotIn(s, res["raw"])
        self.assertEqual(res["headers"]["cache-control"], "no-store")
        # list 는 push:sub: 접두사로만
        self.assertTrue(all(p == "push:sub:" for p in res["calls"]["prefixes"]))

    def test_pagination_and_truncation(self):
        res = run_fn("stats", url=self.URL, headers={"x-radar-admin": ADMIN_TOKEN},
                     env={"RADAR_ADMIN_TOKEN": ADMIN_TOKEN}, seed=self._seed(5), kv_opts={"pageSize": 2})
        self.assertEqual(res["body"]["subscribers"], 5)
        self.assertFalse(res["body"]["truncated"])
        self.assertEqual(res["body"]["pages"], 3)
        # 페이지 상한(10)에 걸리면 truncated:true
        res2 = run_fn("stats", url=self.URL, headers={"x-radar-admin": ADMIN_TOKEN},
                      env={"RADAR_ADMIN_TOKEN": ADMIN_TOKEN}, seed=self._seed(11), kv_opts={"pageSize": 1})
        self.assertTrue(res2["body"]["truncated"])
        self.assertEqual(res2["body"]["subscribers"], 10)
        self.assertEqual(res2["body"]["pages"], 10)

    def test_get_sends_no_endpoint_get_calls(self):
        # 키 수만 세고 값은 읽지 않는다 — get 은 즉시 카운터(push:count)와 push:last 2건뿐, push:sub:* 값은 읽지 않는다
        res = run_fn("stats", url=self.URL, headers={"x-radar-admin": ADMIN_TOKEN},
                     env={"RADAR_ADMIN_TOKEN": ADMIN_TOKEN}, seed=self._seed(4))
        self.assertEqual(res["calls"]["get"], 2)
        self.assertEqual(res["body"]["subscribers"], 4)
        self.assertEqual(res["body"]["listed"], 4)
        self.assertEqual(res["body"]["counter"], 0)

    def test_counter_covers_kv_list_lag_right_after_subscribe(self):
        # KV list() 전파가 늦어 push:sub:* 키가 아직 안 보여도(목록 0개) 즉시 카운터(push:count)가 1이면 구독자 1로 보고한다
        seed = {"push:count": "1", "push:last": None}
        seed.pop("push:last")
        res = run_fn("stats", url=self.URL, headers={"x-radar-admin": ADMIN_TOKEN},
                     env={"RADAR_ADMIN_TOKEN": ADMIN_TOKEN}, seed=seed)
        self.assertEqual(res["status"], 200)
        self.assertEqual(res["body"]["listed"], 0)
        self.assertEqual(res["body"]["counter"], 1)
        self.assertEqual(res["body"]["subscribers"], 1)
        # 반대로 카운터가 낡아 목록이 더 많으면 목록(listed)을 정본으로 쓴다
        seed2 = self._seed(3)
        seed2["push:count"] = "1"
        res2 = run_fn("stats", url=self.URL, headers={"x-radar-admin": ADMIN_TOKEN},
                      env={"RADAR_ADMIN_TOKEN": ADMIN_TOKEN}, seed=seed2)
        self.assertEqual(res2["body"]["listed"], 3)
        self.assertEqual(res2["body"]["counter"], 1)
        self.assertEqual(res2["body"]["subscribers"], 3)
        # truncated 일 때는 카운터를 읽지 않는다(기존 동작 유지)
        seed3 = self._seed(11)
        seed3["push:count"] = "99"
        res3 = run_fn("stats", url=self.URL, headers={"x-radar-admin": ADMIN_TOKEN},
                      env={"RADAR_ADMIN_TOKEN": ADMIN_TOKEN}, seed=seed3, kv_opts={"pageSize": 1})
        self.assertTrue(res3["body"]["truncated"])
        self.assertEqual(res3["body"]["subscribers"], 10)


# ── functions: send.js ──────────────────────────────────────────────────────

@unittest.skipIf(quickjs is None or not HAVE_CRYPTOGRAPHY, "quickjs/cryptography 없음")
class PushSendFnTest(unittest.TestCase):
    URL = SITE + "/api/push/send"

    def _vapid_env(self):
        v = gen_vapid()
        return {
            "RADAR_ADMIN_TOKEN": ADMIN_TOKEN,
            "VAPID_PUBLIC_KEY": v["publicKey"],
            "VAPID_PRIVATE_KEY": v["privateKey"],
            "VAPID_SUBJECT": v["subject"],
        }, v

    def _seed_subs(self, endpoints):
        subs = [make_sub(ep) for ep in endpoints]
        seed = {}
        for s in subs:
            seed[sub_kv_key(s["endpoint"])] = make_sub_record(s)
        return subs, seed

    def _body(self, **kw):
        b = {"count": 12, "date": "2026-12-28"}
        b.update(kw)
        return json.dumps(b)

    def test_auth_kv_vapid_errors(self):
        env, _ = self._vapid_env()
        subs, seed = self._seed_subs(["https://fcm.googleapis.com/fcm/send/a"])
        # admin token 미설정
        e = dict(env); e.pop("RADAR_ADMIN_TOKEN")
        res = run_fn("send", method="POST", url=self.URL, body=self._body(), headers={"x-radar-admin": ADMIN_TOKEN}, env=e, seed=seed)
        self.assertEqual(res["status"], 503)
        self.assertEqual(res["body"]["error"], "admin_not_configured")
        # 헤더 없음/불일치
        for headers in [{}, {"x-radar-admin": "nope"}]:
            res = run_fn("send", method="POST", url=self.URL, body=self._body(), headers=headers, env=env, seed=seed)
            self.assertEqual(res["status"], 401)
            self.assertEqual(res["body"]["error"], "unauthorized")
        # KV 없음
        e = dict(env); e["hasKv"] = False
        res = run_fn("send", method="POST", url=self.URL, body=self._body(), headers={"x-radar-admin": ADMIN_TOKEN}, env=e, seed=seed)
        self.assertEqual(res["status"], 503)
        self.assertEqual(res["body"]["error"], "kv_not_bound")
        # VAPID 미설정
        e = {"RADAR_ADMIN_TOKEN": ADMIN_TOKEN}
        res = run_fn("send", method="POST", url=self.URL, body=self._body(), headers={"x-radar-admin": ADMIN_TOKEN}, env=e, seed=seed)
        self.assertEqual(res["status"], 503)
        self.assertEqual(res["body"]["error"], "vapid_not_configured")
        self.assertEqual(res["fetchCalls"], [])

    def test_count_validation_and_zero_skip(self):
        env, _ = self._vapid_env()
        subs, seed = self._seed_subs(["https://fcm.googleapis.com/fcm/send/a"])
        for bad in [None, "abc", -1, 1.5, 100000, ""]:
            res = run_fn("send", method="POST", url=self.URL, body=json.dumps({"count": bad}),
                         headers={"x-radar-admin": ADMIN_TOKEN}, env=env, seed=seed)
            self.assertEqual(res["status"], 400, bad)
            self.assertEqual(res["body"]["error"], "bad_count")
            self.assertEqual(res["fetchCalls"], [])
        res = run_fn("send", method="POST", url=self.URL, body=json.dumps({"count": 0}),
                     headers={"x-radar-admin": ADMIN_TOKEN}, env=env, seed=seed)
        self.assertEqual(res["status"], 200)
        self.assertEqual(res["body"]["skipped"], "no_changes")
        self.assertEqual(res["fetchCalls"], [])

    def test_dry_run_reads_nothing_and_sends_nothing(self):
        env, _ = self._vapid_env()
        subs, seed = self._seed_subs(["https://fcm.googleapis.com/fcm/send/a", "https://web.push.apple.com/b"])
        res = run_fn("send", method="POST", url=self.URL, body=self._body(count=7, dryRun=True),
                     headers={"x-radar-admin": ADMIN_TOKEN}, env=env, seed=seed)
        self.assertEqual(res["status"], 200)
        b = res["body"]
        self.assertTrue(b["dryRun"])
        self.assertEqual(b["subscribers"], 2)
        self.assertEqual(b["wouldSend"], 2)
        self.assertEqual(b["payload"]["title"], "내집컷 · 오늘의 변동")
        self.assertEqual(b["payload"]["body"], "새로 7곳이 갱신됐어요. 내 조건 기준으로 확인해 보세요.")
        self.assertEqual(b["payload"]["url"], SITE + "/?utm_source=webpush&utm_campaign=daily_change&utm_content=20261228")
        self.assertEqual(res["fetchCalls"], [])
        self.assertEqual(res["calls"]["get"], 0)
        self.assertEqual(res["calls"]["delete"], 0)

    def test_full_send_encrypts_payload_signs_vapid_and_cleans_expired(self):
        env, vapid = self._vapid_env()
        endpoints = [
            "https://fcm.googleapis.com/fcm/send/aaa111",
            "https://web.push.apple.com/bbb222",
            "https://updates.push.services.mozilla.com/wpush/v2/ccc333",
        ]
        subs, seed = self._seed_subs(endpoints)
        seed["push:count"] = "3"
        fetch_map = {endpoints[0]: 201, endpoints[1]: 201, endpoints[2]: 410}
        res = run_fn("send", method="POST", url=self.URL, body=self._body(count=12),
                     headers={"x-radar-admin": ADMIN_TOKEN}, env=env, seed=seed, fetch_map=fetch_map)
        self.assertEqual(res["status"], 200, res.get("raw"))
        b = res["body"]
        self.assertEqual(b["sent"], 2)
        self.assertEqual(b["removed"], 1)
        self.assertEqual(b["failed"], 0)
        self.assertEqual(b["invalid"], 0)
        self.assertTrue(b["done"])
        self.assertEqual(len(b["statuses"]) >= 2, True)
        self.assertEqual(len(res["fetchCalls"]), 3)
        # 만료(410) 구독만 삭제, push:last 저장, 즉시 카운터도 삭제만큼 감소
        expired_key = sub_kv_key(endpoints[2])
        self.assertEqual(res["calls"]["deleted"], [expired_key])
        self.assertNotIn(expired_key, res["store"])
        self.assertEqual(res["store"].get("push:count"), "2")
        self.assertIn(sub_kv_key(endpoints[0]), res["store"])
        last = json.loads(res["store"]["push:last"])
        self.assertEqual(last["sent"], 2)
        self.assertEqual(last["removed"], 1)
        self.assertEqual(last["count"], 12)
        # 비밀키는 응답 어디에도 없다
        self.assertNotIn(vapid["privateKey"], res["raw"])
        # 각 요청 검증
        by_url = {c["url"]: c for c in res["fetchCalls"]}
        sub_by_ep = {s["endpoint"]: s for s in subs}
        for ep, call in by_url.items():
            self.assertEqual(call["method"], "POST")
            hdrs = {k.lower(): v for k, v in call["headers"].items()}
            self.assertEqual(hdrs["content-encoding"], "aes128gcm")
            self.assertEqual(hdrs["ttl"], "86400")
            self.assertEqual(hdrs["content-type"], "application/octet-stream")
            origin = ep.split("/")[0] + "//" + ep.split("/")[2]
            verify_vapid_header(hdrs["authorization"], vapid["publicKey"], origin, vapid["subject"])
            payload = decrypt_aes128gcm(sub_by_ep[ep], bytes.fromhex(call["bodyHex"]))
            self.assertEqual(payload["title"], "내집컷 · 오늘의 변동")
            self.assertEqual(payload["body"], "새로 12곳이 갱신됐어요. 내 조건 기준으로 확인해 보세요.")
            self.assertEqual(payload["url"], SITE + "/?utm_source=webpush&utm_campaign=daily_change&utm_content=20261228")
            self.assertEqual(payload["tag"], "naejipcut-daily-change-2026-12-28")

    def test_same_origin_reuses_jwt_and_failures_counted(self):
        env, vapid = self._vapid_env()
        endpoints = [
            "https://fcm.googleapis.com/fcm/send/a1",
            "https://fcm.googleapis.com/fcm/send/a2",
            "https://fcm.googleapis.com/fcm/send/a3",
            "https://fcm.googleapis.com/fcm/send/a4",
        ]
        subs, seed = self._seed_subs(endpoints)
        fetch_map = {endpoints[0]: 201, endpoints[1]: 404, endpoints[2]: 500, endpoints[3]: -1}
        res = run_fn("send", method="POST", url=self.URL, body=self._body(count=1),
                     headers={"x-radar-admin": ADMIN_TOKEN}, env=env, seed=seed, fetch_map=fetch_map)
        self.assertEqual(res["status"], 200, res.get("raw"))
        b = res["body"]
        self.assertEqual(b["sent"], 1)
        self.assertEqual(b["removed"], 1)
        self.assertEqual(b["failed"], 2)
        # 같은 푸시 서비스(오리진) 구독은 JWT 하나를 재사용
        tokens = set(c["headers"]["authorization"] for c in res["fetchCalls"] if c["url"].startswith("https://fcm"))
        tokens = set(c["headers"]["authorization"].split(", k=")[0] for c in res["fetchCalls"])
        self.assertEqual(len(tokens), 1)
        self.assertEqual(res["calls"]["deleted"], [sub_kv_key(endpoints[1])])

    def test_invalid_record_is_skipped_without_crash(self):
        env, _ = self._vapid_env()
        subs, seed = self._seed_subs(["https://fcm.googleapis.com/fcm/send/ok1"])
        seed["push:sub:" + "0" * 64] = "{not json"
        seed["push:sub:" + "1" * 64] = json.dumps({"v": 1})
        res = run_fn("send", method="POST", url=self.URL, body=self._body(count=2),
                     headers={"x-radar-admin": ADMIN_TOKEN}, env=env, seed=seed, fetch_map={subs[0]["endpoint"]: 201})
        self.assertEqual(res["status"], 200, res.get("raw"))
        self.assertEqual(res["body"]["sent"], 1)
        self.assertEqual(res["body"]["invalid"], 2)
        self.assertEqual(res["body"]["failed"], 0)

    def test_batch_skip_and_next_skip(self):
        env, _ = self._vapid_env()
        endpoints = ["https://fcm.googleapis.com/fcm/send/p%d" % i for i in range(5)]
        subs, seed = self._seed_subs(endpoints)
        fetch_map = {ep: 201 for ep in endpoints}
        res1 = run_fn("send", method="POST", url=self.URL, body=self._body(count=5, max=2),
                      headers={"x-radar-admin": ADMIN_TOKEN}, env=env, seed=seed, fetch_map=fetch_map)
        b1 = res1["body"]
        self.assertEqual(b1["processed"], 2)
        self.assertEqual(b1["sent"], 2)
        self.assertEqual(b1["deferred"], 3)
        self.assertFalse(b1["done"])
        self.assertEqual(b1["nextSkip"], 2)
        res2 = run_fn("send", method="POST", url=self.URL, body=self._body(count=5, max=2, skip=2),
                      headers={"x-radar-admin": ADMIN_TOKEN}, env=env, seed=seed, fetch_map=fetch_map)
        b2 = res2["body"]
        self.assertEqual(b2["processed"], 2)
        self.assertEqual(b2["deferred"], 1)
        self.assertEqual(b2["nextSkip"], 4)
        res3 = run_fn("send", method="POST", url=self.URL, body=self._body(count=5, max=2, skip=4),
                      headers={"x-radar-admin": ADMIN_TOKEN}, env=env, seed=seed, fetch_map=fetch_map)
        b3 = res3["body"]
        self.assertEqual(b3["processed"], 1)
        self.assertTrue(b3["done"])
        # max 상한(45)으로 잘린다
        res4 = run_fn("send", method="POST", url=self.URL, body=self._body(count=5, max=999),
                      headers={"x-radar-admin": ADMIN_TOKEN}, env=env, seed=seed, fetch_map=fetch_map)
        self.assertEqual(res4["body"]["processed"], 5)
        self.assertTrue(res4["body"]["done"])

    def test_no_subscribers_returns_zero(self):
        env, _ = self._vapid_env()
        res = run_fn("send", method="POST", url=self.URL, body=self._body(count=3),
                     headers={"x-radar-admin": ADMIN_TOKEN}, env=env, seed={})
        self.assertEqual(res["status"], 200)
        self.assertEqual(res["body"]["subscribers"], 0)
        self.assertEqual(res["body"]["sent"], 0)
        self.assertTrue(res["body"]["done"])
        self.assertEqual(res["fetchCalls"], [])

    def test_date_defaults_and_bad_date_falls_back_to_kst_today(self):
        env, _ = self._vapid_env()
        res = run_fn("send", method="POST", url=self.URL, body=json.dumps({"count": 1, "dryRun": True, "date": "2026/12/28"}),
                     headers={"x-radar-admin": ADMIN_TOKEN}, env=env, seed={})
        today = datetime.now(KST).strftime("%Y-%m-%d")
        self.assertEqual(res["body"]["date"], today)
        self.assertIn("utm_content=" + today.replace("-", ""), res["body"]["payload"]["url"])


# ── sw.js: push · notificationclick ─────────────────────────────────────────

SW_SHIM = r'''
function URL(input, base) {
  var s = String(input);
  if (base && !/^[a-zA-Z][a-zA-Z0-9+.-]*:/.test(s)) {
    var bm = String(base).match(/^([a-zA-Z][a-zA-Z0-9+.-]*):\/\/([^\/?#]+)/);
    if (bm) { s = (s.charAt(0) === "/") ? (bm[1] + "://" + bm[2] + s) : (String(base).replace(/[^\/]*$/, "") + s); }
  }
  var m = s.match(/^([a-zA-Z][a-zA-Z0-9+.-]*):\/\/([^\/?#]*)([^?#]*)(\?[^#]*)?/);
  this.protocol = m ? (m[1].toLowerCase() + ":") : "";
  this.host = m ? m[2].toLowerCase() : "";
  this.pathname = (m && m[3]) ? m[3] : "/";
  this.origin = this.protocol ? (this.protocol + "//" + this.host) : "";
  this.href = this.origin + this.pathname + ((m && m[4]) || "");
}
var __swListeners = {};
var __swOut = { show: [], focus: [], navigate: [], openWindow: [] };
var self = {
  location: { origin: "https://apt-radar-5gh.pages.dev" },
  addEventListener: function (name, fn) { __swListeners[name] = fn; },
  skipWaiting: function () { return Promise.resolve(); },
  clients: { claim: function () { return Promise.resolve(); } }
};
function __setReg(v) { self.registration = v; }
function __doneResult() { return JSON.stringify(__swOut); }
'''

SW_DRIVER = r'''
function __runPush(eventData, throws) {
  var ev = {
    waitUntil: function (p) { __swOut.pushWait = true; return p; },
    data: eventData === null ? null : { json: function () { if (throws) throw new Error("bad json"); return eventData; } }
  };
  __swListeners["push"](ev);
}
function __runClick(url, windows) {
  self.registration = { showNotification: function () {} };
  self.clients.matchAll = function () { return Promise.resolve(windows || []); };
  self.clients.openWindow = function (u) { __swOut.openWindow.push(u); return Promise.resolve(); };
  var ev = {
    waitUntil: function (p) { __swOut.clickWait = true; return p; },
    notification: { close: function () { __swOut.closed = true; }, data: url ? { url: url } : {} }
  };
  __swListeners["notificationclick"](ev);
}
'''


def run_sw_script(driver_body, show_notification_cb=None):
    if quickjs is None:
        raise unittest.SkipTest("quickjs 없음")
    ctx = quickjs.Context()
    ctx.eval(SW_SHIM)
    ctx.eval("self.registration = { showNotification: function (t, o) { __swOut.show.push({ title: t, opts: o }); return Promise.resolve(); } };")
    ctx.eval(bs.PWA_SW_JS)
    ctx.eval(SW_DRIVER)
    ctx.eval(driver_body)
    for _ in range(3000):
        if not ctx.execute_pending_job():
            break
    return json.loads(ctx.eval("__doneResult()"))


@unittest.skipIf(quickjs is None, "quickjs 없음")
class ServiceWorkerPushTest(unittest.TestCase):
    def test_push_shows_notification_with_payload(self):
        out = run_sw_script(r'''
          __runPush({ title: "내집컷 · 오늘의 변동", body: "새로 12곳이 갱신됐어요. 내 조건 기준으로 확인해 보세요.",
                      url: "https://apt-radar-5gh.pages.dev/?utm_source=webpush&utm_campaign=daily_change&utm_content=20261228",
                      tag: "naejipcut-daily-change-2026-12-28" }, false);
        ''')
        self.assertEqual(len(out["show"]), 1)
        n = out["show"][0]
        self.assertEqual(n["title"], "내집컷 · 오늘의 변동")
        self.assertEqual(n["opts"]["body"], "새로 12곳이 갱신됐어요. 내 조건 기준으로 확인해 보세요.")
        self.assertEqual(n["opts"]["icon"], "/icon-192.png")
        self.assertEqual(n["opts"]["tag"], "naejipcut-daily-change-2026-12-28")
        self.assertIn("utm_source=webpush", n["opts"]["data"]["url"])

    def test_push_without_or_broken_data_uses_default_message(self):
        out = run_sw_script(r'''
          __runPush(null, false);
          __runPush({}, true);
        ''')
        self.assertEqual(len(out["show"]), 2)
        for n in out["show"]:
            self.assertEqual(n["title"], "내집컷 · 오늘의 변동")
            self.assertIn("새로 갱신된 단지가 있어요", n["opts"]["body"])
            self.assertTrue(n["opts"]["data"]["url"].startswith("/?utm_source=webpush&utm_campaign=daily_change"))

    def test_notificationclick_focuses_existing_window_and_navigates(self):
        out = run_sw_script(r'''
          var w = { url: "https://apt-radar-5gh.pages.dev/", focus: function () { __swOut.focus.push("yes"); return Promise.resolve(this); },
                    navigate: function (u) { __swOut.navigate.push(u); return Promise.resolve(); } };
          __runClick("https://apt-radar-5gh.pages.dev/?utm_source=webpush&utm_campaign=daily_change&utm_content=20261228", [w]);
        ''')
        self.assertTrue(out["closed"])
        self.assertEqual(out["focus"], ["yes"])
        self.assertEqual(out["navigate"], ["https://apt-radar-5gh.pages.dev/?utm_source=webpush&utm_campaign=daily_change&utm_content=20261228"])
        self.assertEqual(out["openWindow"], [])

    def test_notificationclick_opens_window_when_none_and_blocks_cross_origin(self):
        out = run_sw_script(r'''
          __runClick("https://evil.example/phish", []);
        ''')
        self.assertEqual(out["openWindow"], ["https://apt-radar-5gh.pages.dev/"])
        self.assertEqual(out["navigate"], [])
        out2 = run_sw_script(r'''
          __runClick("", [{ url: "https://other.example/x", focus: function () { __swOut.focus.push("no"); } }]);
        ''')
        self.assertEqual(out2["focus"], [])
        self.assertEqual(out2["openWindow"], ["https://apt-radar-5gh.pages.dev/?utm_source=webpush&utm_campaign=daily_change"])


# ── 프런트: v2aPush* (quickjs 가짜 DOM) ─────────────────────────────────────

PUSH_UI_HEAD = r'''
var __out = { fetch: [], permCalls: 0, unsubCalls: 0, subCalls: 0, regCalls: 0, toasts: [] };
var window = {};
var navigator = {};
function showAppToast(msg, kind) { __out.toasts.push({ msg: String(msg || ""), kind: kind || "" }); }
var __aborts = [];
function AbortController() { this.aborted = false; this.signal = { aborted: false }; __aborts.push(this); }
AbortController.prototype.abort = function () { if (!this.aborted) { this.aborted = true; this.signal.aborted = true; __out.abortCalls = (__out.abortCalls || 0) + 1; } };
var __timers = [], __timerSeq = 1;
function setTimeout(fn, ms) { var id = __timerSeq++; __timers.push({ id: id, fn: fn, ms: ms, cleared: false, fired: false }); return id; }
function clearTimeout(t) { for (var i = 0; i < __timers.length; i++) { if (__timers[i].id === t) __timers[i].cleared = true; } }
function __pendingTimerMs() { var a = []; for (var i = 0; i < __timers.length; i++) { var x = __timers[i]; if (!x.cleared && !x.fired) a.push(x.ms); } return a; }
function __fireTimerMs(ms) {
  var due = [];
  for (var i = 0; i < __timers.length; i++) { var x = __timers[i]; if (!x.cleared && !x.fired && x.ms === ms) due.push(x); }
  for (var j = 0; j < due.length; j++) due[j].fired = true;
  for (var k = 0; k < due.length; k++) due[k].fn();
  return due.length;
}
var __B64 = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
function btoa(bin) {
  bin = String(bin);
  var out = "";
  for (var i = 0; i < bin.length; i += 3) {
    var b0 = bin.charCodeAt(i), h1 = i + 1 < bin.length, h2 = i + 2 < bin.length;
    var b1 = h1 ? bin.charCodeAt(i + 1) : 0, b2 = h2 ? bin.charCodeAt(i + 2) : 0;
    out += __B64.charAt(b0 >> 2) + __B64.charAt(((b0 & 3) << 4) | (b1 >> 4));
    out += h1 ? __B64.charAt(((b1 & 15) << 2) | (b2 >> 6)) : "=";
    out += h2 ? __B64.charAt(b2 & 63) : "=";
  }
  return out;
}
function atob(s) {
  s = String(s).replace(/=+$/, "");
  var out = "", bits = 0, acc = 0;
  for (var i = 0; i < s.length; i++) {
    var idx = __B64.indexOf(s.charAt(i));
    if (idx < 0) throw new Error("bad base64");
    acc = (acc << 6) | idx; bits += 6;
    if (bits >= 8) { bits -= 8; out += String.fromCharCode((acc >> bits) & 255); }
  }
  return out;
}
function El(id) {
  this.id = id; this.hidden = false; this.textContent = ""; this.disabled = false; this.attrs = {};
  var cls = {};
  this.classList = { toggle: function (c, on) { if (on === undefined) on = !cls[c]; cls[c] = !!on; return !!cls[c]; }, contains: function (c) { return !!cls[c]; } };
}
El.prototype.setAttribute = function (k, v) { this.attrs[k] = String(v); };
El.prototype.getAttribute = function (k) { return Object.prototype.hasOwnProperty.call(this.attrs, k) ? this.attrs[k] : null; };
var __els = {};
function __mk(id) { if (!__els[id]) { __els[id] = new El(id); if (id === "v2aPushBox" || id === "v2aPushBtn" || id === "v2aPushHint" || id === "v2aPushNote") __els[id].hidden = true; } return __els[id]; }var document = { getElementById: function (id) { return __mk(id); } };
function isIosDevice() { return !!__cfg.isIos; }
function isStandaloneApp() { return !!__cfg.standalone; }
function isInAppBrowser() { return !!__cfg.inApp; }
var __fetchResponses = {};
function fetch(url, init) {
  __out.fetch.push({ url: url, method: (init && init.method) || "GET", body: (init && init.body) || "", hasSignal: !!(init && init.signal) });
  var r = __fetchResponses[url] || { status: 200, body: {} };
  if (r && r.hang) return new Promise(function () {});
  var st = r.status || 200, bd = r.body || {};
  return Promise.resolve({ ok: st >= 200 && st < 300, status: st, json: function () { return Promise.resolve(bd); } });
}
var __sub = null;
function __makeSub() {
  var ep = __cfg.subEndpoint, p2 = __cfg.p256dh, au = __cfg.auth;
  return {
    endpoint: ep,
    toJSON: function () { return { endpoint: ep, keys: { p256dh: p2, auth: au } }; },
    unsubscribe: function () { __out.unsubCalls++; __sub = null; return Promise.resolve(true); }
  };
}
if (__cfg.hasNotification) {
  var Notification = {
    permission: __cfg.permission || "default",
    requestPermission: function () {
      __out.permCalls++;
      if (__cfg.permPending) return new Promise(function () {});
      Notification.permission = __cfg.permissionResult || "granted";
      return Promise.resolve(Notification.permission);
    }
  };
  window.Notification = Notification;
}
window.PushManager = __cfg.hasPushManager ? function () {} : undefined;
if (!__cfg.hasPushManager) delete window.PushManager;
if (__cfg.hasSW) {
  var __reg = {
    pushManager: {
      getSubscription: function () { return Promise.resolve(__sub); },
      subscribe: function (opts) {
        __out.subCalls++;
        __out.subscribeOpts = { userVisibleOnly: opts.userVisibleOnly, keyLen: opts.applicationServerKey && opts.applicationServerKey.length };
        if (__cfg.subscribeHang) return new Promise(function () {});
        if (__cfg.subscribeThrows) {
          var eSub = new Error(__cfg.subscribeErrorMessage || "denied");
          if (__cfg.subscribeErrorName) eSub.name = __cfg.subscribeErrorName;
          return Promise.reject(eSub);
        }
        __sub = __makeSub();
        return Promise.resolve(__sub);
      }
    }
  };
  if (__cfg.existingSub) __sub = __makeSub();
  navigator.serviceWorker = {
    ready: __cfg.swReadyReject ? Promise.reject(new Error("timeout")) : Promise.resolve(__reg),
    register: function (u) { __out.regCalls++; __out.regUrl = u; return Promise.resolve(__reg); }
  };
}
'''


def _push_ui_js():
    app = bs.APP_JS_CODE
    return app[app.index(V2A_PUSH_START):app.index(V2A_NEWS_START)]


def run_push_ui(cfg, responses, body_js):
    if quickjs is None:
        raise unittest.SkipTest("quickjs 없음")
    ctx = quickjs.Context()
    ctx.eval("var __cfg = " + json.dumps(cfg, ensure_ascii=False) + ";")
    ctx.eval(PUSH_UI_HEAD)
    ctx.eval("__fetchResponses = " + json.dumps(responses, ensure_ascii=False) + ";")
    ctx.eval(_push_ui_js())
    steps = [body_js] if isinstance(body_js, str) else list(body_js)
    for step in steps:
        ctx.eval(step)
        for _ in range(3000):
            if not ctx.execute_pending_job():
                break
    out = ctx.eval("JSON.stringify({ out: __out, state: { mode: V2A_PUSH.mode, subscribed: V2A_PUSH.subscribed, note: V2A_PUSH.note, noteKind: V2A_PUSH.noteKind, busy: V2A_PUSH.busy }, box: __els['v2aPushBox'] || null, btn: __els['v2aPushBtn'] ? { hidden: __els['v2aPushBtn'].hidden, text: __els['v2aPushBtn'].textContent, disabled: __els['v2aPushBtn'].disabled, attrs: __els['v2aPushBtn'].attrs, cls: __els['v2aPushBtn'].classList.contains('on'), busyCls: __els['v2aPushBtn'].classList.contains('is-busy') } : null, pill: __els['v2aPushPill'] ? { text: (__els['v2aPushPillLb'] || {}).textContent, attrs: __els['v2aPushPill'].attrs, disabled: __els['v2aPushPill'].disabled, on: __els['v2aPushPill'].classList.contains('on'), busyCls: __els['v2aPushPill'].classList.contains('is-busy'), offCls: __els['v2aPushPill'].classList.contains('is-off') } : null, hint: __els['v2aPushHint'] ? { hidden: __els['v2aPushHint'].hidden } : null, noteEl: __els['v2aPushNote'] ? { hidden: __els['v2aPushNote'].hidden, text: __els['v2aPushNote'].textContent, okCls: __els['v2aPushNote'].classList.contains('to-ok') } : null, pendingTimers: __pendingTimerMs() })")
    return json.loads(out)


BASE_CFG = {
    "isIos": False, "standalone": False, "inApp": False,
    "hasNotification": True, "hasPushManager": True, "hasSW": True,
    "permission": "default", "permissionResult": "granted",
    "subEndpoint": "https://fcm.googleapis.com/fcm/send/ui-1",
    "p256dh": b64u(b"\x04" + b"\x11" * 64),
    "auth": b64u(b"\x22" * 16),
    "existingSub": False, "subscribeThrows": False,
}
VAPID_PUB_B64 = b64u(b"\x04" + b"\x33" * 64)


@unittest.skipIf(quickjs is None, "quickjs 없음")
class PushUiRuntimeTest(unittest.TestCase):
    def _cfg(self, **kw):
        c = dict(BASE_CFG)
        c.update(kw)
        return c

    def _responses(self, enabled=True):
        return {
            "/api/push/config": {"status": 200, "body": {"enabled": enabled, "publicKey": VAPID_PUB_B64 if enabled else None}},
            "/api/push/subscribe": {"status": 201, "body": {"ok": True, "subscribed": True, "id": "abcd1234"}},
        }

    def test_unsupported_env_shows_one_line_note_no_button(self):
        cfg = self._cfg(hasPushManager=False)
        res = run_push_ui(cfg, self._responses(), "v2aPushInit();")
        self.assertEqual(res["state"]["mode"], "unsupported")
        self.assertEqual(res["out"]["permCalls"], 0)
        self.assertFalse(res["box"]["hidden"])
        self.assertTrue(res["btn"]["hidden"])
        self.assertFalse(res["noteEl"]["hidden"])
        self.assertIn("홈 화면에 앱을 추가한 브라우저에서 알림을 켤 수 있어요", res["noteEl"]["text"])
        self.assertEqual(res["out"]["fetch"], [])
        # 첫 화면 알약은 남아 있고(미지원 표시), 누르면 조용히 끝나지 않고 정확한 이유를 토스트로 알린다
        self.assertEqual(res["pill"]["text"], "알림")
        self.assertTrue(res["pill"]["offCls"])
        res2 = run_push_ui(cfg, self._responses(), ["v2aPushInit();", "v2aPushPillTap();"])
        self.assertEqual(res2["out"]["permCalls"], 0)
        self.assertEqual(len(res2["out"]["toasts"]), 1)
        self.assertIn("홈 화면에 앱을 추가한 브라우저에서 알림을 켤 수 있어요", res2["out"]["toasts"][0]["msg"])
        self.assertEqual(res2["out"]["toasts"][0]["kind"], "err")

    def test_ios_safari_before_install_gets_install_hint(self):
        cfg = self._cfg(isIos=True, standalone=False)
        res = run_push_ui(cfg, self._responses(), "v2aPushInit();")
        self.assertEqual(res["state"]["mode"], "unsupported")
        self.assertTrue(res["btn"]["hidden"])
        self.assertEqual(res["noteEl"]["text"], "홈 화면에 앱 추가 후 알림을 켤 수 있어요")
        self.assertEqual(res["out"]["permCalls"], 0)

    def test_ios_standalone_is_supported(self):
        cfg = self._cfg(isIos=True, standalone=True)
        res = run_push_ui(cfg, self._responses(), "v2aPushInit();")
        self.assertEqual(res["state"]["mode"], "supported")
        self.assertFalse(res["btn"]["hidden"])
        self.assertEqual(res["btn"]["text"], "변동 알림 받기")

    def test_in_app_browser_is_unsupported(self):
        cfg = self._cfg(inApp=True)
        res = run_push_ui(cfg, self._responses(), "v2aPushInit();")
        self.assertEqual(res["state"]["mode"], "unsupported")
        self.assertTrue(res["btn"]["hidden"])

    def test_unconfigured_server_shows_preparing_note(self):
        cfg = self._cfg()
        res = run_push_ui(cfg, self._responses(enabled=False), "v2aPushInit();")
        self.assertEqual(res["state"]["mode"], "unconfigured")
        self.assertEqual(res["noteEl"]["text"], "알림 준비 중이에요")
        self.assertTrue(res["btn"]["hidden"])
        self.assertFalse(res["noteEl"]["hidden"])

    def test_config_fetch_failure_shows_preparing_note(self):
        cfg = self._cfg()
        res = run_push_ui(cfg, {"/api/push/config": {"status": 500, "body": {}}}, "v2aPushInit();")
        self.assertEqual(res["state"]["mode"], "unconfigured")
        self.assertEqual(res["noteEl"]["text"], "알림 준비 중이에요")
        self.assertTrue(res["btn"]["hidden"])

    def test_init_shows_button_and_never_requests_permission(self):
        cfg = self._cfg()
        res = run_push_ui(cfg, self._responses(), "v2aPushInit();")
        self.assertEqual(res["state"]["mode"], "supported")
        self.assertEqual(res["out"]["permCalls"], 0)
        self.assertFalse(res["btn"]["hidden"])
        self.assertEqual(res["btn"]["text"], "변동 알림 받기")
        self.assertEqual(res["btn"]["attrs"]["aria-pressed"], "false")
        self.assertFalse(res["btn"]["cls"])
        self.assertFalse(res["hint"]["hidden"])
        self.assertTrue(res["noteEl"]["hidden"])
        # 첫 화면 알약은 대기 상태 '알림' (켜짐·처리 중 클래스 없음)
        self.assertEqual(res["pill"]["text"], "알림")
        self.assertFalse(res["pill"]["on"])
        self.assertFalse(res["pill"]["busyCls"])
        self.assertEqual(res["out"]["toasts"], [])

    def test_existing_subscription_shows_on_state(self):
        cfg = self._cfg(existingSub=True)
        res = run_push_ui(cfg, self._responses(), "v2aPushInit();")
        self.assertEqual(res["state"]["mode"], "supported")
        self.assertTrue(res["state"]["subscribed"])
        self.assertEqual(res["btn"]["text"], "알림 켜짐 · 끄기")
        self.assertEqual(res["btn"]["attrs"]["aria-pressed"], "true")
        self.assertTrue(res["btn"]["cls"])
        # 첫 화면 알약도 켜짐 상태로 색을 바꿔 보여 준다
        self.assertEqual(res["pill"]["text"], "알림 켜짐")
        self.assertTrue(res["pill"]["on"])
        self.assertEqual(res["pill"]["attrs"]["aria-pressed"], "true")

    def test_denied_permission_from_start_blocks_button(self):
        cfg = self._cfg(permission="denied")
        res = run_push_ui(cfg, self._responses(), "v2aPushInit();")
        self.assertEqual(res["state"]["mode"], "denied")
        self.assertTrue(res["btn"]["hidden"])
        self.assertIn("알림 권한이 차단돼 있어요", res["noteEl"]["text"])
        self.assertIn("사이트 설정에서 알림을 허용해 주세요", res["noteEl"]["text"])
        # 홈 알약을 누르면 같은 이유를 토스트로 알려 준다(조용히 실패 0)
        res2 = run_push_ui(cfg, self._responses(), ["v2aPushInit();", "v2aPushPillTap();"])
        self.assertEqual(res2["out"]["permCalls"], 0)
        self.assertEqual(len(res2["out"]["toasts"]), 1)
        self.assertIn("알림 권한이 차단돼 있어요", res2["out"]["toasts"][0]["msg"])

    def test_toggle_on_requests_permission_subscribes_and_posts(self):
        cfg = self._cfg()
        res = run_push_ui(cfg, self._responses(), ["v2aPushInit();", "v2aPushToggle();"])
        self.assertEqual(res["out"]["permCalls"], 1)
        self.assertEqual(res["out"]["subCalls"], 1)
        self.assertTrue(res["out"]["subscribeOpts"]["userVisibleOnly"])
        self.assertEqual(res["out"]["subscribeOpts"]["keyLen"], 65)  # 공개키 65바이트 Uint8Array
        posts = [f for f in res["out"]["fetch"] if f["url"] == "/api/push/subscribe" and f["method"] == "POST"]
        self.assertEqual(len(posts), 1)
        body = json.loads(posts[0]["body"])
        self.assertEqual(body["endpoint"], cfg["subEndpoint"])
        self.assertEqual(body["keys"]["p256dh"], cfg["p256dh"])
        self.assertEqual(body["keys"]["auth"], cfg["auth"])
        self.assertTrue(res["state"]["subscribed"])
        self.assertEqual(res["btn"]["text"], "알림 켜짐 · 끄기")
        self.assertTrue(res["btn"]["cls"])
        self.assertFalse(res["btn"]["disabled"])
        self.assertIn("오늘의 변동 알림을 켰어요", res["noteEl"]["text"])
        self.assertTrue(res["noteEl"]["okCls"])
        # 첫 화면 알약: 켜짐 색(테라코타) + '알림 켜짐' + 토스트
        self.assertEqual(res["pill"]["text"], "알림 켜짐")
        self.assertTrue(res["pill"]["on"])
        self.assertEqual(res["out"]["toasts"], [{"msg": "오늘의 변동 알림을 켰어요", "kind": ""}])

    def test_toggle_shows_busy_state_while_permission_pending(self):
        cfg = self._cfg(permPending=True)
        res = run_push_ui(cfg, self._responses(), ["v2aPushInit();", "v2aPushToggle();"])
        self.assertEqual(res["out"]["permCalls"], 1)
        self.assertTrue(res["state"]["busy"])
        self.assertEqual(res["btn"]["text"], "설정 중...")
        self.assertTrue(res["btn"]["disabled"])
        self.assertTrue(res["btn"]["busyCls"])
        self.assertFalse(res["btn"]["cls"])
        self.assertEqual(res["pill"]["text"], "설정 중...")
        self.assertTrue(res["pill"]["busyCls"])
        self.assertTrue(res["pill"]["disabled"])

    def test_pill_tap_toggles_on_from_home(self):
        cfg = self._cfg()
        res = run_push_ui(cfg, self._responses(), ["v2aPushInit();", "v2aPushPillTap();"])
        self.assertEqual(res["out"]["permCalls"], 1)
        self.assertEqual(res["out"]["subCalls"], 1)
        self.assertTrue(res["state"]["subscribed"])
        self.assertEqual(res["pill"]["text"], "알림 켜짐")
        self.assertTrue(res["pill"]["on"])
        self.assertEqual(res["btn"]["text"], "알림 켜짐 · 끄기")
        self.assertEqual(res["out"]["toasts"][-1]["msg"], "오늘의 변동 알림을 켰어요")

    def test_pill_tap_turns_off_when_subscribed(self):
        cfg = self._cfg(existingSub=True)
        res = run_push_ui(cfg, self._responses(), ["v2aPushInit();", "v2aPushPillTap();"])
        self.assertEqual(res["out"]["unsubCalls"], 1)
        self.assertFalse(res["state"]["subscribed"])
        self.assertEqual(res["pill"]["text"], "알림")
        self.assertFalse(res["pill"]["on"])
        self.assertEqual(res["out"]["toasts"][-1]["msg"], "변동 알림을 껐어요.")

    def test_toggle_off_unsubscribes_and_deletes(self):
        cfg = self._cfg(existingSub=True)
        res = run_push_ui(cfg, self._responses(), ["v2aPushInit();", "v2aPushToggle();"])
        self.assertEqual(res["out"]["unsubCalls"], 1)
        dels = [f for f in res["out"]["fetch"] if f["url"] == "/api/push/subscribe" and f["method"] == "DELETE"]
        self.assertEqual(len(dels), 1)
        self.assertEqual(json.loads(dels[0]["body"])["endpoint"], cfg["subEndpoint"])
        self.assertFalse(res["state"]["subscribed"])
        self.assertEqual(res["btn"]["text"], "변동 알림 받기")
        self.assertEqual(res["noteEl"]["text"], "변동 알림을 껐어요.")

    def test_permission_denied_on_toggle_shows_settings_note(self):
        cfg = self._cfg(permissionResult="denied")
        res = run_push_ui(cfg, self._responses(), ["v2aPushInit();", "v2aPushToggle();"])
        self.assertEqual(res["out"]["permCalls"], 1)
        self.assertEqual(res["out"]["subCalls"], 0)
        self.assertEqual(res["state"]["mode"], "denied")
        self.assertTrue(res["btn"]["hidden"])
        self.assertIn("알림 권한이 차단돼 있어요", res["noteEl"]["text"])
        self.assertIn("사이트 설정에서 알림을 허용해 주세요", res["noteEl"]["text"])
        self.assertEqual(res["out"]["toasts"][-1]["kind"], "err")

    def test_permission_dismissed_keeps_button(self):
        cfg = self._cfg(permissionResult="default")
        res = run_push_ui(cfg, self._responses(), ["v2aPushInit();", "v2aPushToggle();"])
        self.assertEqual(res["out"]["subCalls"], 0)
        self.assertEqual(res["state"]["mode"], "supported")
        self.assertFalse(res["state"]["subscribed"])
        self.assertEqual(res["btn"]["text"], "변동 알림 받기")
        self.assertIn("알림 권한 허용", res["noteEl"]["text"])
        self.assertEqual(res["out"]["toasts"][-1]["msg"], "알림 권한 허용을 눌러야 켤 수 있어요")

    def test_permission_already_granted_skips_request_permission_and_subscribes(self):
        # 안드로이드 WebAPK·삼성인터넷: 이미 허용(granted)인데 requestPermission 이 멈추는 환경.
        # granted 면 requestPermission 을 아예 부르지 않고(0회) 바로 구독으로 통과해야 한다.
        cfg = self._cfg(permission="granted", permPending=True)
        res = run_push_ui(cfg, self._responses(), ["v2aPushInit();", "v2aPushToggle();"])
        self.assertEqual(res["out"]["permCalls"], 0)
        self.assertEqual(res["out"]["subCalls"], 1)
        self.assertTrue(res["state"]["subscribed"])
        self.assertFalse(res["state"]["busy"])
        self.assertEqual(res["btn"]["text"], "알림 켜짐 · 끄기")
        self.assertEqual(res["pill"]["text"], "알림 켜짐")
        posts = [f for f in res["out"]["fetch"] if f["url"] == "/api/push/subscribe" and f["method"] == "POST"]
        self.assertEqual(len(posts), 1)
        self.assertEqual(res["pendingTimers"], [])

    def test_permission_callback_only_browser_still_subscribes(self):
        # 구형/특수 브라우저: requestPermission(cb) 콜백만 부르고 Promise 를 돌려주지 않는다.
        cfg = self._cfg(permission="default")
        res = run_push_ui(cfg, self._responses(), [
            "v2aPushInit();",
            "Notification.requestPermission = function (cb) { __out.permCalls++; Notification.permission = 'granted'; if (typeof cb === 'function') cb('granted'); };",
            "v2aPushToggle();",
        ])
        self.assertEqual(res["out"]["permCalls"], 1)
        self.assertEqual(res["out"]["subCalls"], 1)
        self.assertTrue(res["state"]["subscribed"])
        self.assertFalse(res["state"]["busy"])
        self.assertEqual(res["btn"]["text"], "알림 켜짐 · 끄기")
        self.assertEqual(res["out"]["toasts"][-1], {"msg": "오늘의 변동 알림을 켰어요", "kind": ""})
        self.assertEqual(res["pendingTimers"], [])

    def test_save_failure_rolls_back_subscription(self):
        cfg = self._cfg()
        responses = self._responses()
        responses["/api/push/subscribe"] = {"status": 503, "body": {"ok": False, "error": "kv_not_bound"}}
        res = run_push_ui(cfg, responses, ["v2aPushInit();", "v2aPushToggle();"])
        self.assertEqual(res["out"]["subCalls"], 1)
        self.assertEqual(res["out"]["unsubCalls"], 1)  # 방금 만든 구독 롤백
        self.assertFalse(res["state"]["subscribed"])
        self.assertEqual(res["btn"]["text"], "변동 알림 받기")
        self.assertEqual(res["noteEl"]["text"], "서버 저장에 실패했어요 (503)")
        self.assertEqual(res["out"]["toasts"][-1]["msg"], "서버 저장에 실패했어요 (503)")
        self.assertEqual(res["out"]["toasts"][-1]["kind"], "err")
        self.assertFalse(res["pill"]["on"])
        self.assertEqual(res["pill"]["text"], "알림")

    def test_subscribe_failure_shows_error_code(self):
        cfg = self._cfg(subscribeThrows=True)
        res = run_push_ui(cfg, self._responses(), ["v2aPushInit();", "v2aPushToggle();"])
        self.assertEqual(res["out"]["subCalls"], 1)
        self.assertFalse(res["state"]["subscribed"])
        self.assertEqual(res["state"]["mode"], "supported")
        self.assertEqual(res["btn"]["text"], "변동 알림 받기")
        self.assertIn("알림 구독에 실패했어요 (", res["noteEl"]["text"])
        self.assertEqual(res["out"]["toasts"][-1]["kind"], "err")

    def test_sw_not_ready_shows_sw_error_and_allows_retry(self):
        cfg = self._cfg()
        res = run_push_ui(cfg, self._responses(), "v2aPushInit();")
        self.assertEqual(res["state"]["mode"], "supported")
        self.assertGreaterEqual(res["out"]["regCalls"], 1)  # 준비 대기 전에 /sw.js 등록을 한 번 더 시도
        self.assertEqual(res["out"]["regUrl"], "/sw.js")
        # serviceWorker.ready 가 거절되면 '알림 준비 중(서버 미설정)'이 아니라 서비스워커 오류를 보여 준다
        cfg2 = self._cfg(swReadyReject=True)
        res2 = run_push_ui(cfg2, self._responses(), "v2aPushInit();")
        self.assertEqual(res2["state"]["mode"], "sw_error")
        self.assertIn("알림 서비스를 불러오지 못했어요", res2["noteEl"]["text"])
        self.assertTrue(res2["btn"]["hidden"])
        self.assertTrue(res2["pill"]["offCls"])
        # 알약을 누르면 이유를 알리고 다시 초기화를 시도한다(영구 고장 고정 0)
        res3 = run_push_ui(cfg2, self._responses(), ["v2aPushInit();", "v2aPushPillTap();"])
        self.assertEqual(res3["out"]["toasts"][0]["kind"], "err")
        self.assertIn("알림 서비스를 불러오지 못했어요", res3["out"]["toasts"][0]["msg"])
        self.assertEqual(res3["out"]["permCalls"], 0)

    def test_refresh_flips_state_when_browser_revokes_permission(self):
        cfg = self._cfg(existingSub=True)
        res = run_push_ui(cfg, self._responses(), ["v2aPushInit();", "Notification.permission = 'denied'; v2aPushRefresh();"])
        self.assertEqual(res["state"]["mode"], "denied")
        self.assertFalse(res["state"]["subscribed"])
        self.assertTrue(res["btn"]["hidden"])
        self.assertIn("사이트 설정에서 알림을 허용해 주세요", res["noteEl"]["text"])
        self.assertFalse(res["pill"]["on"])
        self.assertEqual(res["pill"]["text"], "알림")

    def test_refresh_reinits_when_user_unblocks_permission_in_browser_settings(self):
        cfg = self._cfg(permission="denied")
        res = run_push_ui(cfg, self._responses(), [
            "v2aPushInit();",
            "Notification.permission = 'default'; v2aPushRefresh();",
        ])
        self.assertEqual(res["state"]["mode"], "supported")
        self.assertFalse(res["btn"]["hidden"])
        self.assertEqual(res["btn"]["text"], "변동 알림 받기")
        self.assertEqual(res["out"]["permCalls"], 0)  # 재초기화만 — 권한 요청은 클릭 때만

    # ── 타임아웃 워치독: 어느 단계가 멈춰도 '설정 중...' 잠김 0 · 정확한 이유 표시 ──────
    MSG_SW_TIMEOUT = "서비스워커 준비가 늦어졌어요 · 새로고침 후 다시 눌러 주세요"
    MSG_SUB_TIMEOUT = "브라우저 알림 서버 응답이 지연돼요 (push) · 다시 눌러 주세요"
    MSG_API_TIMEOUT = "서버 저장 응답이 늦어졌어요 · 다시 눌러 주세요"
    MSG_PERM_WATCHDOG = "알림 권한 응답을 기다리다 멈췄어요 (perm) · 다시 눌러 주세요"

    def test_subscribe_timeout_releases_busy_and_shows_exact_message(self):
        cfg = self._cfg(subscribeHang=True)
        res = run_push_ui(cfg, self._responses(), ["v2aPushInit();", "v2aPushToggle();"])
        self.assertTrue(res["state"]["busy"])
        self.assertEqual(res["out"]["subCalls"], 1)
        # subscribe 대기(10초) + 강제 안전망(20초) 타이머가 걸려 있다
        self.assertEqual(sorted(res["pendingTimers"]), [10000, 20000])
        res2 = run_push_ui(cfg, self._responses(), ["v2aPushInit();", "v2aPushToggle();", "__fireTimerMs(10000);"])
        self.assertFalse(res2["state"]["busy"])
        self.assertEqual(res2["state"]["note"], self.MSG_SUB_TIMEOUT)
        self.assertEqual(res2["state"]["noteKind"], "err")
        self.assertEqual(res2["noteEl"]["text"], self.MSG_SUB_TIMEOUT)
        self.assertEqual(res2["out"]["toasts"][-1], {"msg": self.MSG_SUB_TIMEOUT, "kind": "err"})
        self.assertFalse(res2["state"]["subscribed"])
        self.assertEqual(res2["btn"]["text"], "변동 알림 받기")
        self.assertFalse(res2["btn"]["disabled"])
        self.assertFalse(res2["btn"]["busyCls"])
        self.assertEqual(res2["pill"]["text"], "알림")
        self.assertFalse(res2["pill"]["busyCls"])
        self.assertFalse(res2["pill"]["disabled"])
        self.assertEqual(res2["pendingTimers"], [])  # 워치독까지 정리됨

    def test_api_timeout_aborts_rolls_back_and_releases_busy(self):
        cfg = self._cfg()
        responses = self._responses()
        responses["/api/push/subscribe"] = {"hang": True}
        res = run_push_ui(cfg, responses, ["v2aPushInit();", "v2aPushToggle();"])
        self.assertTrue(res["state"]["busy"])
        self.assertEqual(sorted(res["pendingTimers"]), [10000, 20000])
        res2 = run_push_ui(cfg, responses, ["v2aPushInit();", "v2aPushToggle();", "__fireTimerMs(10000);"])
        self.assertFalse(res2["state"]["busy"])
        self.assertEqual(res2["state"]["note"], self.MSG_API_TIMEOUT)
        self.assertEqual(res2["state"]["noteKind"], "err")
        self.assertEqual(res2["noteEl"]["text"], self.MSG_API_TIMEOUT)
        self.assertEqual(res2["out"]["toasts"][-1], {"msg": self.MSG_API_TIMEOUT, "kind": "err"})
        self.assertFalse(res2["state"]["subscribed"])
        self.assertEqual(res2["out"]["unsubCalls"], 1)  # 방금 만든 구독 롤백
        posts = [f for f in res2["out"]["fetch"] if f["url"] == "/api/push/subscribe" and f["method"] == "POST"]
        self.assertEqual(len(posts), 1)
        self.assertTrue(posts[0]["hasSignal"])  # AbortController signal을 넘긴다
        self.assertGreaterEqual(res2["out"].get("abortCalls", 0), 1)  # 타임아웃 시 요청 중단
        self.assertEqual(res2["pill"]["text"], "알림")
        self.assertFalse(res2["pill"]["busyCls"])
        self.assertEqual(res2["pendingTimers"], [])

    def test_sw_timeout_releases_busy_and_shows_exact_message(self):
        cfg = self._cfg()
        res = run_push_ui(cfg, self._responses(), [
            "v2aPushInit();",
            "V2A_PUSH.reg = null; navigator.serviceWorker.ready = new Promise(function () {}); v2aPushToggle();",
            "__fireTimerMs(8000);",
        ])
        self.assertFalse(res["state"]["busy"])
        self.assertEqual(res["state"]["note"], self.MSG_SW_TIMEOUT)
        self.assertEqual(res["state"]["noteKind"], "err")
        self.assertEqual(res["noteEl"]["text"], self.MSG_SW_TIMEOUT)
        self.assertEqual(res["out"]["toasts"][-1], {"msg": self.MSG_SW_TIMEOUT, "kind": "err"})
        self.assertEqual(res["out"]["subCalls"], 0)
        self.assertEqual(res["pill"]["text"], "알림")
        self.assertFalse(res["pill"]["busyCls"])
        self.assertEqual(res["pendingTimers"], [])

    def test_hard_watchdog_20s_releases_busy_during_permission_popup(self):
        cfg = self._cfg(permPending=True)
        res = run_push_ui(cfg, self._responses(), ["v2aPushInit();", "v2aPushToggle();"])
        self.assertTrue(res["state"]["busy"])
        self.assertEqual(res["pendingTimers"], [20000])  # 20초 강제 안전망
        res2 = run_push_ui(cfg, self._responses(), ["v2aPushInit();", "v2aPushToggle();", "__fireTimerMs(20000);"])
        self.assertFalse(res2["state"]["busy"])
        self.assertEqual(res2["state"]["note"], self.MSG_PERM_WATCHDOG)
        self.assertEqual(res2["state"]["noteKind"], "err")
        self.assertEqual(res2["noteEl"]["text"], self.MSG_PERM_WATCHDOG)
        self.assertEqual(res2["out"]["toasts"][-1], {"msg": self.MSG_PERM_WATCHDOG, "kind": "err"})
        self.assertEqual(res2["btn"]["text"], "변동 알림 받기")
        self.assertFalse(res2["btn"]["disabled"])
        self.assertEqual(res2["pill"]["text"], "알림")
        self.assertFalse(res2["pill"]["disabled"])
        self.assertEqual(res2["pendingTimers"], [])
        # 워치독으로 풀린 뒤 다시 누르면 정상 진행(영구 잠김 0)
        res3 = run_push_ui(cfg, self._responses(), [
            "v2aPushInit();",
            "v2aPushToggle();",
            "__fireTimerMs(20000);",
            "Notification.requestPermission = function () { __out.permCalls++; Notification.permission = 'granted'; return Promise.resolve('granted'); };",
            "v2aPushToggle();",
        ])
        self.assertTrue(res3["state"]["subscribed"])
        self.assertFalse(res3["state"]["busy"])
        self.assertEqual(res3["pill"]["text"], "알림 켜짐")
        self.assertEqual(res3["out"]["toasts"][-1], {"msg": "오늘의 변동 알림을 켰어요", "kind": ""})
        self.assertEqual(res3["pendingTimers"], [])

    def test_getsub_timeout_shows_phase_and_code(self):
        cfg = self._cfg()
        res = run_push_ui(cfg, self._responses(), [
            "v2aPushInit();",
            "V2A_PUSH.reg.pushManager.getSubscription = function () { return new Promise(function () {}); }; v2aPushToggle();",
            "__fireTimerMs(5000);",
        ])
        self.assertFalse(res["state"]["busy"])
        self.assertEqual(res["state"]["note"], "알림 구독에 실패했어요 (sub / getsub_timeout)")
        self.assertEqual(res["out"]["toasts"][-1], {"msg": "알림 구독에 실패했어요 (sub / getsub_timeout)", "kind": "err"})
        self.assertEqual(res["out"]["subCalls"], 0)
        self.assertEqual(res["pendingTimers"], [])

    def test_generic_error_includes_phase_and_error_name(self):
        cfg = self._cfg(subscribeThrows=True, subscribeErrorName="AbortError")
        res = run_push_ui(cfg, self._responses(), ["v2aPushInit();", "v2aPushToggle();"])
        self.assertFalse(res["state"]["busy"])
        self.assertEqual(res["state"]["note"], "알림 구독에 실패했어요 (sub / AbortError)")
        self.assertEqual(res["out"]["toasts"][-1], {"msg": "알림 구독에 실패했어요 (sub / AbortError)", "kind": "err"})
        self.assertEqual(res["pill"]["text"], "알림")
        self.assertEqual(res["pendingTimers"], [])

    def test_toggle_off_delete_timeout_releases_busy(self):
        cfg = self._cfg(existingSub=True)
        responses = self._responses()
        responses["/api/push/subscribe"] = {"hang": True}
        res = run_push_ui(cfg, responses, ["v2aPushInit();", "v2aPushToggle();"])
        self.assertTrue(res["state"]["busy"])
        self.assertEqual(res["pendingTimers"], [10000])
        res2 = run_push_ui(cfg, responses, ["v2aPushInit();", "v2aPushToggle();", "__fireTimerMs(10000);"])
        self.assertFalse(res2["state"]["busy"])
        self.assertFalse(res2["state"]["subscribed"])
        self.assertEqual(res2["noteEl"]["text"], "변동 알림을 껐어요.")
        self.assertGreaterEqual(res2["out"].get("abortCalls", 0), 1)
        self.assertEqual(res2["pill"]["text"], "알림")
        self.assertEqual(res2["pendingTimers"], [])

    def test_successful_toggle_clears_watchdog_and_timeout_timers(self):
        cfg = self._cfg()
        res = run_push_ui(cfg, self._responses(), ["v2aPushInit();", "v2aPushToggle();"])
        self.assertTrue(res["state"]["subscribed"])
        self.assertFalse(res["state"]["busy"])
        self.assertEqual(res["pendingTimers"], [])
        posts = [f for f in res["out"]["fetch"] if f["url"] == "/api/push/subscribe" and f["method"] == "POST"]
        self.assertTrue(posts[0]["hasSignal"])


# ── Python 스크립트: send_daily_push.py · generate_vapid_keys.py ─────────────

def _row(cid, sale=50000, j_ratio=50.0, score=40, sig="", rt_date="2026.12.20", rt_amt=50000, sgg="해운대구", nm="단지"):
    a = [0] * 29
    a[0] = cid; a[1] = "BUSAN"; a[2] = sgg; a[3] = "동"; a[4] = nm; a[5] = 500
    a[6] = sale; a[7] = 0; a[8] = j_ratio; a[13] = score; a[17] = sig
    a[23] = rt_date; a[24] = rt_amt; a[25] = 84.9; a[27] = "2019.06"
    return a


def _snap(cid, sale=50000, j_ratio=50.0, score=40, sig="", rt_amt=50000):
    return {"cid": cid, "grp": "BUSAN", "sgg": "해운대구", "emd": "동", "nm": "단지", "sale": sale,
            "j_ratio": j_ratio, "score": score, "sig": sig, "rt_date": "2026.12.20", "rt_amt": rt_amt}


def _write_data_js(path, rows):
    with open(path, "w", encoding="utf-8") as f:
        f.write("window.FULL_ROWS=" + json.dumps(rows, ensure_ascii=False, separators=(",", ":")) + ";if(window.onFullRowsLoaded)window.onFullRowsLoaded();")


class SendDailyPushScriptTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.script = os.path.join(REPO_ROOT, "scripts/send_daily_push.py")
        import importlib.util
        spec = importlib.util.spec_from_file_location("send_daily_push", cls.script)
        cls.mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.mod)

    def test_compute_changes_mirrors_alert_rules_and_dedups(self):
        rows = [
            _row("A", sale=48000),                     # 가격 하락 (50000→48000) → drop
            _row("B", sale=52000),                     # 가격 상승 → surge
            _row("C", sale=50000, j_ratio=82.0),       # 전세가율 80% 신규 돌파 → warn (가격 그대로)
            _row("D", sale=50000, sig="DROP", rt_amt=47000),  # 신규 급매 실거래 → drop
            _row("E", sale=50000, sig="SURGE", rt_amt=55000), # 신규 상한돌파 실거래 → surge
            _row("F", sale=50000),                     # 변동 없음
            _row("G_new", sale=50000, score=90, rt_amt=0),    # 신규 편입 급매 88+ → drop
            _row("H_new", sale=50000, sig="SURGE", rt_amt=60000),  # 신규 편입 상한돌파 → surge
            _row("I_both", sale=48000, j_ratio=85.0),  # 가격 하락 + 전세가율 돌파 → 단지 1곳으로 집계
            _row("J_new_low", sale=50000, score=50, rt_amt=0),  # 신규 편입이지만 급매·돌파 아님 → 제외
        ]
        prev = {
            "A": _snap("A", sale=50000),
            "B": _snap("B", sale=50000),
            "C": _snap("C", sale=50000, j_ratio=70.0),
            "D": _snap("D", sale=50000, rt_amt=50000),
            "E": _snap("E", sale=50000, rt_amt=50000),
            "F": _snap("F", sale=50000),
            "I_both": _snap("I_both", sale=50000, j_ratio=70.0),
        }
        out = self.mod.compute_changes(rows, prev)
        # A, B, C, D, E, G_new, H_new, I_both = 8곳 (중복 제거)
        self.assertEqual(out["count"], 8)
        self.assertEqual(out["drops"], 4)   # A, D, G_new, I_both
        self.assertEqual(out["surges"], 3)  # B, E, H_new
        self.assertEqual(out["warns"], 2)   # C, I_both
        self.assertIn("I_both", out["cids"])
        self.assertNotIn("F", out["cids"])
        self.assertNotIn("J_new_low", out["cids"])
        # 스냅샷을 건드리지 않는다(부작용 없음)
        self.assertEqual(prev["A"]["sale"], 50000)

    def _run(self, args, env=None, cwd=None):
        e = dict(os.environ)
        for k in ("RADAR_ADMIN_TOKEN", "SITE_URL"):
            e.pop(k, None)
        if env:
            e.update(env)
        return subprocess.run([sys.executable, self.script] + args, capture_output=True, text=True, env=e, cwd=cwd, timeout=60)

    def test_dry_run_prints_count_and_message_without_network(self):
        with tempfile.TemporaryDirectory() as td:
            data_js = os.path.join(td, "data.js")
            snap = os.path.join(td, "snap.json")
            _write_data_js(data_js, [_row("A", sale=48000), _row("B", sale=52000), _row("C")])
            with open(snap, "w", encoding="utf-8") as f:
                json.dump({"A": _snap("A"), "B": _snap("B"), "C": _snap("C")}, f)
            p = self._run(["--dry-run", "--data-js", data_js, "--snapshot", snap, "--site-url", "http://127.0.0.1:9", "--date", "2026-12-28"])
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertIn("오늘의 변동 2곳", p.stdout)
            self.assertIn("하락·급매 1 · 상승·돌파 1 · 전세가율 80% 0", p.stdout)
            self.assertIn("내집컷 · 오늘의 변동", p.stdout)
            self.assertIn("새로 2곳이 갱신됐어요. 내 조건 기준으로 확인해 보세요.", p.stdout)
            self.assertIn("http://127.0.0.1:9/?utm_source=webpush&utm_campaign=daily_change&utm_content=20261228", p.stdout)
            self.assertIn("dry-run", p.stdout)

    def test_zero_changes_skips_without_calling(self):
        with tempfile.TemporaryDirectory() as td:
            data_js = os.path.join(td, "data.js")
            snap = os.path.join(td, "snap.json")
            _write_data_js(data_js, [_row("A"), _row("B")])
            with open(snap, "w", encoding="utf-8") as f:
                json.dump({"A": _snap("A"), "B": _snap("B")}, f)
            p = self._run(["--data-js", data_js, "--snapshot", snap, "--site-url", "http://127.0.0.1:9"])
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertIn("오늘의 변동 0곳", p.stdout)
            self.assertIn("발송 생략", p.stdout)

    def test_missing_snapshot_skips_and_missing_token_exits_2(self):
        with tempfile.TemporaryDirectory() as td:
            data_js = os.path.join(td, "data.js")
            _write_data_js(data_js, [_row("A", sale=48000)])
            p = self._run(["--data-js", data_js, "--snapshot", os.path.join(td, "nope.json")])
            self.assertEqual(p.returncode, 0)
            self.assertIn("기준 스냅샷이 없습니다", p.stdout)
            p2 = self._run(["--count", "3", "--site-url", "http://127.0.0.1:9"])
            self.assertEqual(p2.returncode, 2)
            self.assertIn("RADAR_ADMIN_TOKEN", p2.stderr)

    def test_dry_run_with_explicit_count(self):
        p = self._run(["--count", "15", "--dry-run", "--date", "2026-12-28"])
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("오늘의 변동 15곳 (직접 지정)", p.stdout)
        self.assertIn("새로 15곳이 갱신됐어요", p.stdout)

    def test_actual_call_loop_headers_body_and_vapid_skip(self):
        calls = []

        class Handler(BaseHTTPRequestHandler):
            responses = []
            mode = {"v": "ok"}

            def do_POST(self):
                length = int(self.headers.get("content-length") or 0)
                raw = self.rfile.read(length).decode("utf-8") if length else ""
                calls.append({
                    "path": self.path,
                    "token": self.headers.get("x-radar-admin"),
                    "ctype": self.headers.get("content-type"),
                    "body": json.loads(raw) if raw else None,
                })
                if self.mode["v"] == "vapid":
                    self._send(503, {"error": "vapid_not_configured"})
                    return
                self._send(200, self.responses.pop(0))

            def _send(self, status, obj):
                data = json.dumps(obj).encode("utf-8")
                self.send_response(status)
                self.send_header("content-type", "application/json")
                self.send_header("content-length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *a):
                pass

        srv = HTTPServer(("127.0.0.1", 0), Handler)
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            site = "http://127.0.0.1:%d" % port
            Handler.responses = [
                {"ok": True, "date": "2026-12-28", "count": 3, "subscribers": 50, "processed": 45, "sent": 44,
                 "removed": 1, "failed": 0, "deferred": 5, "done": False, "nextSkip": 44},
                {"ok": True, "date": "2026-12-28", "count": 3, "subscribers": 49, "processed": 5, "sent": 5,
                 "removed": 0, "failed": 0, "deferred": 0, "done": True, "nextSkip": 49},
            ]
            p = self._run(["--count", "3", "--site-url", site, "--date", "2026-12-28"], env={"RADAR_ADMIN_TOKEN": "tok-123"})
            self.assertEqual(p.returncode, 0, p.stderr + p.stdout)
            self.assertEqual(len(calls), 2)
            self.assertEqual(calls[0]["path"], "/api/push/send")
            self.assertEqual(calls[0]["token"], "tok-123")
            self.assertEqual(calls[0]["ctype"], "application/json")
            self.assertEqual(calls[0]["body"], {"count": 3, "date": "2026-12-28", "skip": 0})
            self.assertEqual(calls[1]["body"], {"count": 3, "date": "2026-12-28", "skip": 44})
            self.assertIn("발송 회차 1", p.stdout)
            self.assertIn("발송 회차 2", p.stdout)
            self.assertIn("완료: 발송 49명 · 만료 정리 1 · 실패 0", p.stdout)

            # VAPID 미설정(503 vapid_not_configured) → 조용히 정상 종료
            calls.clear()
            Handler.mode["v"] = "vapid"
            p2 = self._run(["--count", "3", "--site-url", site], env={"RADAR_ADMIN_TOKEN": "tok-123"})
            self.assertEqual(p2.returncode, 0, p2.stderr)
            self.assertIn("VAPID 환경변수가 아직 설정되지 않아", p2.stdout)

            # 서버 오류(401) → exit 1
            calls.clear()
            Handler.mode["v"] = "ok"
            Handler.responses = [{"error": "unauthorized"}]
            orig_send = Handler._send

            def send401(self, status, obj):
                orig_send(self, 401, obj)
            Handler._send = send401
            p3 = self._run(["--count", "3", "--site-url", site], env={"RADAR_ADMIN_TOKEN": "bad"})
            self.assertEqual(p3.returncode, 1)
            self.assertIn("401", p3.stderr)
            Handler._send = orig_send
        finally:
            srv.shutdown()
            srv.server_close()

    def test_generate_vapid_keys_script(self):
        if not HAVE_CRYPTOGRAPHY:
            self.skipTest("cryptography 없음")
        p = subprocess.run([sys.executable, os.path.join(REPO_ROOT, "scripts/generate_vapid_keys.py"), "--subject", "mailto:a@b.com"],
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(p.returncode, 0, p.stderr)
        vals = {}
        for line in p.stdout.splitlines():
            if "=" in line and not line.startswith("#"):
                k, v = line.strip().split("=", 1)
                vals[k] = v
        self.assertEqual(sorted(vals.keys()), ["VAPID_PRIVATE_KEY", "VAPID_PUBLIC_KEY", "VAPID_SUBJECT"])
        pub = b64u_decode(vals["VAPID_PUBLIC_KEY"])
        priv = b64u_decode(vals["VAPID_PRIVATE_KEY"])
        self.assertEqual(len(pub), 65)
        self.assertEqual(pub[0], 4)
        self.assertEqual(len(priv), 32)
        # 키 쌍이 서로 맞는지: 비밀키로 만든 공개키 == 공개키
        priv_key = ec.derive_private_key(int.from_bytes(priv, "big"), ec.SECP256R1())
        derived = priv_key.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
        self.assertEqual(derived, pub)
        self.assertEqual(vals["VAPID_SUBJECT"], "mailto:a@b.com")
        self.assertIn("Secret", p.stdout)


if __name__ == "__main__":
    unittest.main()
