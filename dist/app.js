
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
    // 유튜브 쇼츠 딥링크 ?preset=<대표 키> — URL cash·inc 처럼 우선 적용한다(없는 키는 무시)
    var rawPreset = String(params.get("preset") || "").trim().toLowerCase();
    var presetCond = (rawPreset && typeof resolvePresetParam === "function") ? resolvePresetParam(rawPreset) : null;
    // URL 쿼리가 명시돼 있으면 localStorage 저장 조건보다 우선 적용한다 (cash=0도 그대로 인정)
    var cashRaw = params.get("cash");
    if ((cashRaw === null || cashRaw === "") && presetCond && presetCond.cash != null) cashRaw = String(presetCond.cash);
    if (cashRaw === null || cashRaw === "") cashRaw = (saved.cash !== undefined && saved.cash !== null) ? String(saved.cash) : "20000";
    var pCash = parseInt(cashRaw, 10);
    curCash = (isNaN(pCash) || pCash < 0) ? 20000 : pCash;
    var rawGoal = params.get("goal") || saved.goal || "MAX";
    curGoal = (["MAX", "REBOUND", "BARGAIN", "SURGE", "SAFE", "NEWBIG"].indexOf(rawGoal) === -1) ? "MAX" : rawGoal;
    var incRaw = params.get("inc");
    if (incRaw === null && presetCond && presetCond.inc != null) incRaw = String(presetCond.inc);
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
    if ((pFirst === null || pFirst === undefined) && presetCond && presetCond.first) pFirst = 1;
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
  if (!base) base = "https://naejipcut.kr/";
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
  // 2027-01-02: 조건 링크 공유도 utm_source=share 로 유입 출처를 남긴다(전에는 share 유입이 direct 로 잡혔다)
  params.set("utm_source", "share");
  params.set("utm_campaign", (opts && opts.campaign) ? String(opts.campaign) : "condition_link");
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
  if (typeof trackShareClick === "function") trackShareClick("condition", "copy_link");
  return shareOrCopyLink(buildConditionLink(), "내집컷 · " + buildFilterSummary());
}

function shareSheetLink() {
  var nm = (currentSheetRow && currentSheetRow[4]) ? String(currentSheetRow[4]) : "";
  var url = buildConditionLink(nm ? { q: nm } : null);
  if (typeof trackShareClick === "function") trackShareClick("sheet", "copy_link");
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
  // 유입별 1줄 훅 — 유튜브 프리셋 딥링크는 영상 조건이 미리 채워졌음을, 공유 유입은 방금 본 단지·성적표와 내 조건 비교를 먼저 말한다
  try {
    var titleEl = (g.querySelector) ? g.querySelector(".lg-title") : null;
    var ctaEl = document.getElementById("landingGuideCta");
    var descEl = document.getElementById("landingGuideDesc");
    if (typeof ytPresetLanding !== "undefined" && ytPresetLanding) {
      if (titleEl) titleEl.textContent = "영상에서 본 조건이 미리 채워져 있어요";
      if (ctaEl) ctaEl.textContent = "내 숫자로 바꿔보기";
      if (descEl) {
        var pre = "";
        try { pre = "현금 " + shortCashText(curCash) + " · " + shortIncomeText(curIncome) + "으로 미리 채웠어요. "; } catch (e1) {}
        descEl.textContent = pre + "내 현금·연봉만 바꾸면 바로 내 등급 성적표가 나와요.";
      }
      if (ex && ex.style) ex.style.display = "none";
    } else if (typeof isShareLanding !== "undefined" && isShareLanding) {
      if (titleEl) titleEl.textContent = "방금 본 단지·성적표와 내 조건 3초 비교하기";
      if (ctaEl) ctaEl.textContent = "내 조건으로 비교하기";
      if (descEl) descEl.textContent = "내 현금·연봉만 넣으면 3초 만에 내 등급과 가능한 집이 바로 바뀌어요.";
    }
  } catch (e2) {}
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
  if ((typeof needsOwnConditionLanding !== "undefined" && needsOwnConditionLanding) || (typeof ytPresetLanding !== "undefined" && ytPresetLanding)) {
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
// 유튜브 쇼츠 고정 댓글 딥링크 ?preset=<키> — 기존 대표 프리셋 키에 없는 영상 대표 조합 2개만 안전하게 매핑한다
var PRESET_PARAM_ALIASES = {
  cash3_inc9: { cash: 30000, inc: 9000 },
  cash3_inc10: { cash: 30000, inc: 10000 }
};
function resolvePresetParam(key) {
  key = String(key || "").trim().toLowerCase().replace(/[^a-z0-9_]/g, "");
  if (!key) return null;
  if (Object.prototype.hasOwnProperty.call(QUICK_PRESETS, key)) {
    var p = QUICK_PRESETS[key];
    return { cash: p.cash, inc: p.inc, first: p.first ? 1 : 0 };
  }
  if (Object.prototype.hasOwnProperty.call(PRESET_PARAM_ALIASES, key)) {
    var a = PRESET_PARAM_ALIASES[key];
    return { cash: a.cash, inc: a.inc, first: a.first ? 1 : 0 };
  }
  if (Object.prototype.hasOwnProperty.call(QUICK_CASH_STRIP, key)) {
    return { cash: QUICK_CASH_STRIP[key], inc: null, first: 0 };
  }
  return null;
}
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
  if (typeof trackShareClick === "function") trackShareClick("summary", "copy_link");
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
// 공유 버튼 클릭은 슬롯·종류만 익명 집계한다 (단지명·금액 등 개인정보 금지 · event.js 허용 목록 share_click)
function trackShareClick(slot, kind) {
  try {
    if (typeof window !== "undefined" && typeof window.radarTrack === "function") window.radarTrack("share_click", { slot: slot, kind: kind });
  } catch (e) {}
}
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
var NY2027_RAM_PATHS = {"hornL": "M24.63 19.53L24.29 18.90L23.91 18.30L23.50 17.73L23.05 17.19L22.56 16.69L22.05 16.22L21.50 15.79L20.94 15.40L20.35 15.05L19.74 14.74L19.12 14.48L18.48 14.26L17.83 14.08L17.18 13.95L16.52 13.87L15.87 13.83L15.21 13.83L14.56 13.88L13.92 13.97L13.29 14.11L12.67 14.28L12.07 14.50L11.49 14.75L10.93 15.04L10.40 15.37L9.89 15.73L9.41 16.12L8.96 16.54L8.55 16.99L8.16 17.46L7.81 17.96L7.50 18.47L7.23 19.00L6.99 19.55L6.79 20.10L6.63 20.66L6.51 21.24L6.43 21.81L6.39 22.38L6.39 22.95L6.43 23.52L6.50 24.08L6.61 24.63L6.76 25.17L6.94 25.69L7.16 26.20L7.41 26.68L7.69 27.15L7.99 27.59L8.33 28.01L8.69 28.40L9.07 28.76L9.48 29.10L9.90 29.40L10.34 29.67L10.79 29.91L11.26 30.12L11.74 30.29L12.22 30.43L12.71 30.54L13.20 30.61L13.69 30.65L14.17 30.65L14.66 30.62L15.13 30.56L15.60 30.47L16.06 30.35L16.50 30.19L16.93 30.01L17.35 29.80L17.74 29.57L18.12 29.31L18.47 29.03L18.80 28.73L19.11 28.41L19.39 28.07L19.65 27.71L19.87 27.34L20.08 26.96L20.25 26.57L20.40 26.18L20.51 25.77L20.60 25.37L20.66 24.96L20.69 24.55L20.70 24.15L20.67 23.75L20.62 23.35L20.54 22.97L20.44 22.59L20.31 22.23L20.16 21.87L19.99 21.54L19.80 21.21L19.59 20.91L19.36 20.62L19.11 20.35L18.84 20.11L18.57 19.88L18.28 19.67L17.98 19.49L17.67 19.33L17.36 19.19L17.04 19.08L16.71 18.99L16.39 18.92L16.06 18.88L15.74 18.86L15.42 18.86L15.10 18.88L14.79 18.93L14.48 18.99L14.19 19.08L13.90 19.18L13.63 19.30L13.37 19.44L13.12 19.60L12.89 19.77L12.67 19.95L12.46 20.15L12.28 20.35L12.11 20.57L11.96 20.80L11.82 21.03L11.71 21.27L11.61 21.51L11.53 21.75L11.47 22.00L11.43 22.24L11.40 22.49L11.40 22.73L11.41 22.97L11.43 23.21L11.47 23.43L11.53 23.65L11.60 23.87L11.69 24.07L11.79 24.27L11.90 24.45L12.02 24.62", "hornR": "M39.37 19.53L39.71 18.90L40.09 18.30L40.50 17.73L40.95 17.19L41.44 16.69L41.95 16.22L42.50 15.79L43.06 15.40L43.65 15.05L44.26 14.74L44.88 14.48L45.52 14.26L46.17 14.08L46.82 13.95L47.48 13.87L48.13 13.83L48.79 13.83L49.44 13.88L50.08 13.97L50.71 14.11L51.33 14.28L51.93 14.50L52.51 14.75L53.07 15.04L53.60 15.37L54.11 15.73L54.59 16.12L55.04 16.54L55.45 16.99L55.84 17.46L56.19 17.96L56.50 18.47L56.77 19.00L57.01 19.55L57.21 20.10L57.37 20.66L57.49 21.24L57.57 21.81L57.61 22.38L57.61 22.95L57.57 23.52L57.50 24.08L57.39 24.63L57.24 25.17L57.06 25.69L56.84 26.20L56.59 26.68L56.31 27.15L56.01 27.59L55.67 28.01L55.31 28.40L54.93 28.76L54.52 29.10L54.10 29.40L53.66 29.67L53.21 29.91L52.74 30.12L52.26 30.29L51.78 30.43L51.29 30.54L50.80 30.61L50.31 30.65L49.83 30.65L49.34 30.62L48.87 30.56L48.40 30.47L47.94 30.35L47.50 30.19L47.07 30.01L46.65 29.80L46.26 29.57L45.88 29.31L45.53 29.03L45.20 28.73L44.89 28.41L44.61 28.07L44.35 27.71L44.13 27.34L43.92 26.96L43.75 26.57L43.60 26.18L43.49 25.77L43.40 25.37L43.34 24.96L43.31 24.55L43.30 24.15L43.33 23.75L43.38 23.35L43.46 22.97L43.56 22.59L43.69 22.23L43.84 21.87L44.01 21.54L44.20 21.21L44.41 20.91L44.64 20.62L44.89 20.35L45.16 20.11L45.43 19.88L45.72 19.67L46.02 19.49L46.33 19.33L46.64 19.19L46.96 19.08L47.29 18.99L47.61 18.92L47.94 18.88L48.26 18.86L48.58 18.86L48.90 18.88L49.21 18.93L49.52 18.99L49.81 19.08L50.10 19.18L50.37 19.30L50.63 19.44L50.88 19.60L51.11 19.77L51.33 19.95L51.54 20.15L51.72 20.35L51.89 20.57L52.04 20.80L52.18 21.03L52.29 21.27L52.39 21.51L52.47 21.75L52.53 22.00L52.57 22.24L52.60 22.49L52.60 22.73L52.59 22.97L52.57 23.21L52.53 23.43L52.47 23.65L52.40 23.87L52.31 24.07L52.21 24.27L52.10 24.45L51.98 24.62", "face": "M32 15.5 C28.2 15.5 24.4 18.3 23.8 23.2 C23.3 27.5 24.6 31.2 26.8 34.4 C28.8 37.4 29.9 41 30.4 45.2 C30.7 47.8 31.1 50.4 32 51.6 C32.9 50.4 33.3 47.8 33.6 45.2 C34.1 41 35.2 37.4 37.2 34.4 C39.4 31.2 40.7 27.5 40.2 23.2 C39.6 18.3 35.8 15.5 32 15.5 Z"};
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
  html += '<div class="fc-foot">내집컷 naejipcut.kr · 매일 08:30 업데이트</div>';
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
var FLEX_SHARE_URL = "https://naejipcut.kr/?utm_source=share&utm_campaign=max_card";
var FLEX_COMPARE_URL_BASE = "https://naejipcut.kr/";
var FLEX_NEXT_TARGET = { D: 60, C: 35, B: 15, A: 5 };
var FLEX_CANVAS_W = 1080;
var FLEX_CANVAS_H = 1350;
var FLEX_CARD_FOOTER = "내집컷 naejipcut.kr · 매일 08:30 업데이트";
var FLEX_CARD_TAGLINE = "대출이 되는 집보다, 매달 마음이 편한 집.";
var FLEX_CARD_TAGLINE_LEAD = "대출이 되는 집보다, ";
var FLEX_CARD_TAGLINE_GOLD = "매달 마음이 편한 집.";
var FLEX_CARD_TAGLINE_GOLD_COLOR = "#E2C799";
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
    return "지금 내 컷은 " + scopeLine + ".\n다음 목표는 상위 " + target + "% 가격대." + flexShareTaglineLine();
  }
  return "내집컷 등급 " + r.grade + " · " + r.title + "\n상위 " + r.reachEm + " 가격대까지 도달 · " + scopeLine + "." + flexShareTaglineLine();
}
// 2027-01-02: 공유 문구 끝에 브랜드 한 줄(대출이 되는 집보다, 매달 마음이 편한 집.)을 붙인다 — 호갱노노·아실과 다른 내집컷의 한 줄
function flexShareTaglineLine() {
  var tag = (typeof FLEX_CARD_TAGLINE !== "undefined" && FLEX_CARD_TAGLINE) ? String(FLEX_CARD_TAGLINE) : "대출이 되는 집보다, 매달 마음이 편한 집.";
  return "\n" + tag;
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
    trackShareClick("flex_report", "save_image");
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
    trackShareClick("flex_report", "share_image");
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
      pd = navigator.share({ files: [file], title: "내집컷 · 내 조건 등급표", text: buildFlexSharePayload(r, true) });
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
    trackShareClick("flex_report", withLink ? "copy_link" : "copy_text");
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
    trackShareClick("flex_compare", "copy_link");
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
  try { if (typeof v2aMhSyncSheetBtn === "function") v2aMhSyncSheetBtn(); } catch (eMh) {}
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
    ctx.fillText("내 현금 역산 조회: naejipcut.kr", 188, 1301);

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
// 생활 제휴 컴팩트 배너(계약 전 이사 견적 미리 확인 · 결과 시트 하단·내집 분석 갈아타기 아래) 클릭 기록 — 업체·자리·캠페인 태그만 보낸다(연봉·현금·지역·단지명 금지)
// 2026-12-29~2027-01-03 2주 테스트 때의 자리(07 임장 준비팩 아래) 그대로 slot="imjang_below"로 집계한다(2026-12-30 상단 이동 때만 top_banner였고 2026-12-31 하단으로 되돌림)
// 2027-01-02: 결과 하단 맥락형 배치 추가 — 버틸 수 있는 집 결과 아래 survive_below · 청약 상세 아래 apply_below (허용 자리 외 값은 기존 imjang_below로)
function trackCpaClick(slot) {
  try {
    if (!window.radarTrack) return;
    var known = { myhome_tradeup_below: 1, survive_below: 1, apply_below: 1 };
    var s = (slot && known[slot]) ? slot : "imjang_below";
    window.radarTrack("cpa_click", { partner: "modooisa", slot: s, campaign: "naejipcut_cpa_2wk" });
  } catch (e) {}
}
// 고정 제휴 배너(#shCpaBox)를 ids 없이 복제해 다른 결과 화면 하단에 붙인다 — 링크·공정위 문구·개인정보 미전달 한 줄은 원본 그대로, 제목만 자리 맥락에 맞춘다
function v2aCpaInject(hostId, slot, title) {
  try {
    var host = document.getElementById(hostId);
    var src = document.getElementById("shCpaBox");
    if (!host || !src) return;
    host.innerHTML = "";
    var clone = src.cloneNode(true);
    clone.removeAttribute("id");
    var withId = clone.querySelectorAll ? clone.querySelectorAll("[id]") : [];
    for (var i = 0; i < withId.length; i++) withId[i].removeAttribute("id");
    var lnk = clone.querySelector ? clone.querySelector("a.sh-cpa-banner") : null;
    if (lnk) lnk.setAttribute("onclick", "trackCpaClick('" + slot + "')");
    if (title) {
      var tt = clone.querySelector ? clone.querySelector(".sh-cpa-btitle") : null;
      if (tt) tt.textContent = title;
    }
    host.appendChild(clone);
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

/* ── 정식 도메인 이사 안내(naejipcut.kr) ──
   MIGRATION_ENABLED=false 면 팝업 전원 OFF. 운영 호스트(MIGRATION_FROM_HOST)에서만 하루 한 번 뜨고,
   새 주소(naejipcut.kr·www.naejipcut.kr)에서는 절대 뜨지 않는다. 로컬·브랜치 프리뷰는 ?preview_migration=1 로만 확인. */
var MIGRATION_ENABLED = true;
var MIGRATION_FROM_HOST = "apt-radar-5gh.pages.dev";
var MIGRATION_TO_ORIGIN = "https://naejipcut.kr";
var MIGRATION_TO_HOST = "naejipcut.kr";
var MIGRATION_STAY_HOSTS = {"naejipcut.kr": 1, "www.naejipcut.kr": 1};
var MIGRATION_PREVIEW_PARAM = "preview_migration";
var MIGRATION_DISMISS_KEY = "naejipcut_migration_dismissed";

function v2aMigTodayKst(nowMs) {
  var ms = (typeof nowMs === "number") ? nowMs : Date.now();
  return new Date(ms + 9 * 60 * 60 * 1000).toISOString().slice(0, 10);
}
function v2aMigHasPreview(search) {
  var parts = String(search || "").replace(/^\?/, "").split("&");
  for (var i = 0; i < parts.length; i++) {
    var seg = parts[i] || "";
    if (!seg) continue;
    var at = seg.indexOf("=");
    var k = at >= 0 ? seg.slice(0, at) : seg;
    var v = at >= 0 ? seg.slice(at + 1) : "";
    try { k = decodeURIComponent(k); } catch (e) {}
    if (k === MIGRATION_PREVIEW_PARAM) return v === "1";
  }
  return false;
}
// 운영 호스트면 true. 새 주소(apex·www)는 항상 false. 그 밖(로컬·프리뷰)은 ?preview_migration=1 일 때만 true.
function v2aMigHostEligible(host, search) {
  var h = String(host || "").toLowerCase().replace(/\.$/, "");
  if (!h) return false;
  if (MIGRATION_STAY_HOSTS[h]) return false;
  if (h === MIGRATION_FROM_HOST) return true;
  return v2aMigHasPreview(search);
}
// 현재 경로·쿼리·해시를 새 주소로 그대로 옮긴다(테스트용 preview_migration 파라미터만 걷어낸다).
function v2aMigTargetUrl(pathname, search, hash) {
  var p = String(pathname || "/");
  if (p.charAt(0) !== "/") p = "/" + p;
  var q = String(search || "");
  if (q && q.charAt(0) !== "?") q = "?" + q;
  if (q) {
    var keep = [];
    var parts = q.slice(1).split("&");
    for (var i = 0; i < parts.length; i++) {
      var seg = parts[i] || "";
      if (!seg) continue;
      var at = seg.indexOf("=");
      var k = at >= 0 ? seg.slice(0, at) : seg;
      try { k = decodeURIComponent(k); } catch (e) {}
      if (k === MIGRATION_PREVIEW_PARAM) continue;
      keep.push(seg);
    }
    q = keep.length ? ("?" + keep.join("&")) : "";
  }
  return MIGRATION_TO_ORIGIN + p + q + String(hash || "");
}
function v2aMigDismissedToday(nowMs) {
  try { return (localStorage.getItem(MIGRATION_DISMISS_KEY) || "") === v2aMigTodayKst(nowMs); } catch (e) { return false; }
}
// 비로그인 사용자에게만 "먼저 로그인해서 조건 저장하기" 한 줄을 보인다. 로그인 불가 환경(configured=false)에서는 숨긴다.
function v2aMigSyncHint() {
  var hint = document.getElementById("migHint");
  if (!hint) return;
  var logged = false, blocked = false;
  try {
    if (typeof V2A_AUTH !== "undefined" && V2A_AUTH) {
      logged = !!V2A_AUTH.loggedIn;
      blocked = !!V2A_AUTH.ready && !V2A_AUTH.configured;
    }
  } catch (e) {}
  hint.hidden = logged || blocked;
}
function v2aMigOpen() {
  var el = document.getElementById("migModal");
  if (!el) return false;
  var go = document.getElementById("migGoBtn");
  if (go) go.setAttribute("href", v2aMigTargetUrl(location.pathname, location.search, location.hash));
  el.hidden = false;
  try { if (document.body && document.body.classList) document.body.classList.add("mig-open"); } catch (e) {}
  v2aMigSyncHint();
  // 초점은 카드 컨테이너로(스크린리더가 대화상자를 읽게) — 버튼에 바로 걸면 모바일에서 검은 링이 보인다
  var card = document.getElementById("migCard");
  try { if (card && card.focus) card.focus({ preventScroll: true }); } catch (e2) {}
  return true;
}
function v2aMigClose() {
  var el = document.getElementById("migModal");
  if (el) el.hidden = true;
  try { if (document.body && document.body.classList) document.body.classList.remove("mig-open"); } catch (e) {}
}
function v2aMigDismissToday(nowMs) {
  try { localStorage.setItem(MIGRATION_DISMISS_KEY, v2aMigTodayKst(nowMs)); } catch (e) {}
  v2aMigClose();
}
function v2aMigLogin() {
  v2aMigClose();
  try {
    if (typeof V2A_AUTH !== "undefined" && V2A_AUTH && V2A_AUTH.configured && typeof v2aAuthOpen === "function") v2aAuthOpen();
  } catch (e) {}
}
function v2aMigBoot() {
  if (!MIGRATION_ENABLED) return false;
  if (typeof location === "undefined" || typeof document === "undefined") return false;
  if (!v2aMigHostEligible(location.hostname, location.search)) return false;
  if (v2aMigDismissedToday()) return false;
  if (!v2aMigOpen()) return false;
  try {
    document.addEventListener("keydown", function (ev) {
      if (!ev || ev.key !== "Escape") return;
      var el = document.getElementById("migModal");
      if (el && !el.hidden) v2aMigDismissToday();
    });
  } catch (e3) {}
  return true;
}


/* ── V2A 홈(첫 화면 A안): 처음 방문 판정 티저 · 저장 후 재방문 대시보드 ──
   37행 3인 합의: ① 담백한 '내 월급 기준 컷' 톤 ② 성적표 카드 닥은 입력·저장 전 맨 뒤 비활성 → 저장 후 골드 활성
   ③ 단지 수는 ROWS.length 실데이터 바인딩(하드코딩 금지). q 검색과 조건만 미리 채운 결과 직행 링크(단지 상세·SEO 랜딩·조건 링크)는 기존 결과 화면 흐름 유지.
   2027-01-01: 유튜브 프리셋·공유·세금/월급 유입(v2aSoftLanding)은 최신 V2-A 홈으로 열고, URL로 미리 채운 조건이 있으면 첫 방문이어도 그 조건으로 판정한다(상단 1줄 안내 띠 #v2aLandingBand).
   42행: 도크 4개는 body[data-v2a-view] 전용 화면(home | buy | survive | input | card)으로만 열고,
   모든 서브 화면에 ← 홈(#v2aSubBar) 고정 · history.pushState/popstate 로 폰 물리 뒤로가기도 홈 복귀.
   43행: 단지 검색(search) · 관심 단지(watch) · 건의하기(feedback) 전용 화면과 홈 돋보기 · 하단 관심/임장/건의 · 1회성 업데이트 칩.
   45행: 오늘의 변동(changes) — 홈 작은 칩 + 전용 화면. 저장 스냅샷(jikno_saved_condition.items·snap)과 오늘 데이터를 비교해 어제와 달라진 단지만 보여 준다(거짓 숫자 금지).
   앵커링 대비: '은행 최대 한도' vs '월급이 편한 안전 컷' — 첫 방문 예시 카드(빌드 시 계산) · 재방문 홈(#v2aAnchor) · 버틸 수 있는 집 요약에 같은 SSOT 공식으로 채운다. */
var V2A_ON = false;
var V2A_MGMT_MAN = 60; // 관리비 월 가정(만 원) — build_site.py V2A_MGMT_MAN과 같은 값
var __v2aCache = { rowsRef: null, key: "", data: null };
var V2A_VIEW = "home"; // home | buy | survive | input | card | search | watch | feedback — body[data-v2a-view] 단일 뷰 상태 머신
var V2A_VIEW_TITLES = { buy: "살 수 있는 집", survive: "버틸 수 있는 집", input: "내 정보 입력", card: "성적표 카드", search: "단지 검색", watch: "관심 단지", feedback: "건의하기", changes: "오늘의 변동", news: "부동산 뉴스", signal: "전국 시·도 신호등 지도", rank: "내집 순위", myhomes: "내집 분석", apply: "청약 캘린더" };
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
// ── 2027-01-01 유입 랜딩(유튜브 프리셋·공유·세금/월급) → 최신 V2-A 홈 ──
// URL로 미리 채운 조건(현금·연봉)을 첫 호출 때 한 번만 기억해 두고, 사용자가 숫자를 바꾸기 전까지는 그 조건으로 판정을 보여 준다.
var __v2aLandSeed = null, __v2aLandSeedDone = false;
function v2aLandingCondSeed() {
  if (__v2aLandSeedDone) return __v2aLandSeed;
  __v2aLandSeedDone = true;
  try {
    if (typeof v2aSoftLanding === "undefined" || !v2aSoftLanding) return null;
    var hasBudget = (typeof hasBudgetQuery !== "undefined" && hasBudgetQuery) || (typeof hasPresetQuery !== "undefined" && hasPresetQuery);
    if (!hasBudget || typeof currentCond !== "function" || typeof condKey !== "function") return null;
    __v2aLandSeed = condKey(currentCond());
  } catch (e) { __v2aLandSeed = null; }
  return __v2aLandSeed;
}
function v2aLandingCond() {
  var seed = v2aLandingCondSeed();
  if (!seed) return null;
  try {
    var cur = currentCond();
    if (!cur || condKey(cur) !== seed) return null; // 사용자가 숫자를 바꾸면 '미리 채운 조건' 판정·안내를 걷어낸다
    return cur;
  } catch (e2) { return null; }
}
// 저장을 마치면 유입 랜딩(미리 채운 조건) 상태를 끝내고 저장한 내 조건의 재방문 대시보드로 돌아간다
function v2aLandingConsume() { __v2aLandSeed = null; __v2aLandSeedDone = true; }
function v2aLandingSourceLabel() {
  try {
    if (typeof ytPresetLanding !== "undefined" && ytPresetLanding) return "영상에서 본";
    if (typeof isShareLanding !== "undefined" && isShareLanding) return "공유 링크의";
    if (typeof isTaxLanding !== "undefined" && isTaxLanding) return "월급 성적표의";
    if (typeof isSalaryLanding !== "undefined" && isSalaryLanding) return "월급 성적표의";
  } catch (e) {}
  return "링크에서 가져온";
}
function v2aLandingTagText() {
  try {
    if (typeof ytPresetLanding !== "undefined" && ytPresetLanding) return "영상 조건";
    if (typeof isShareLanding !== "undefined" && isShareLanding) return "공유 조건";
    if (typeof isTaxLanding !== "undefined" && isTaxLanding) return "성적표 조건";
    if (typeof isSalaryLanding !== "undefined" && isSalaryLanding) return "성적표 조건";
  } catch (e) {}
  return "미리 채움";
}
function v2aShouldShow() {
  // 유튜브 프리셋·공유·세금/월급 랜딩(v2aSoftLanding)은 조건 쿼리가 있어도 구버전 랜딩 대신 최신 V2-A 홈으로 연다(q 검색만 기존 흐름 유지)
  if (typeof v2aSoftLanding !== "undefined" && v2aSoftLanding) return !(typeof initQ !== "undefined" && initQ);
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
function v2aUpdLabel(baseOverride) {
  var ds = (typeof window !== "undefined" && window.DATA_DATE) ? String(window.DATA_DATE) : "";
  var m = ds.match(/^(\d{4})\.(\d{1,2})\.(\d{1,2})$/);
  var base = baseOverride || "내 조건 기준";
  if (!baseOverride) { try { if (typeof v2aAuthNickPrefix === "function") base = v2aAuthNickPrefix(); } catch (e) {} }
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
  try { if (typeof v2aMhRenderHomeCard === "function") v2aMhRenderHomeCard(); } catch (eMh) {}
  if (V2A_VIEW !== "home") v2aRenderView(V2A_VIEW);
}
function v2aRenderHome() {
  var sv = null;
  try { sv = getSavedCondition(); } catch (e) { sv = null; }
  // 유입 랜딩(유튜브 프리셋·공유·세금/월급)으로 URL에서 미리 채운 조건 — 있으면 첫 방문이어도 예시 대신 그 조건으로 바로 판정한다
  var lc = null;
  try { if (typeof v2aLandingCond === "function") lc = v2aLandingCond(); } catch (eLc) { lc = null; }
  var isPreset = !!lc;
  var isRet = !!sv && !isPreset;
  try { if (document.body && document.body.classList) {
    document.body.classList.toggle("v2a-returning", isRet);
    document.body.classList.toggle("v2a-preset", isPreset);
  } } catch (e) {}
  var rc = document.getElementById("v2aDockRc");
  if (rc) rc.setAttribute("aria-disabled", isRet ? "false" : "true");
  v2aRenderLandingBand();
  // 재방문 대시보드는 '내 조건 저장됨', 유입 랜딩의 미리 채운 조건은 '미리 채움'·'영상 조건'으로 표시한다
  try {
    if (document.querySelector) {
      var tagEl = document.querySelector("#v2aHome .v2a-saved-tag");
      if (tagEl) { tagEl.textContent = isPreset ? "미리 채움" : "저장됨"; tagEl.setAttribute("aria-label", isPreset ? "유입 링크에서 미리 채운 조건 · 매일 08:30 실거래 반영" : "내 조건 저장됨 · 매일 08:30 실거래 변동 반영"); }
      var mineEl = document.querySelector("#v2aProof .v2a-mine");
      if (mineEl) mineEl.textContent = isPreset ? v2aLandingTagText() : "내 기준";
      var heroRetEl = document.querySelector("#v2aHome .v2a-hero-return");
      if (heroRetEl) heroRetEl.setAttribute("aria-label", isPreset ? "미리 채운 조건 판정" : "저장한 조건 재방문 판정");
    }
  } catch (eTag) {}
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
      var chgLabel = v2aChgChipLabel(chg);
      chgTxt.textContent = chgLabel;
      __v2aChgBaseRet = chgLabel;
    }
  }
  // 45행+: 오늘의 변동 바에 임박 청약 1건(D-2 반포124 등)을 같이 — applyhome.json 이 아직 없으면 기존 문구 그대로
  try { v2aChgApplySync(); } catch (eSoonSync) {}
  if (!isRet && !isPreset) return;
  var d = v2aReturningData(isPreset ? { cond: lc } : sv);
  function setTxt(id, txt) { var el = document.getElementById(id); if (el) el.textContent = txt; }
  setTxt("v2aUpdTxt", isPreset ? v2aUpdLabel("미리 채운 조건 기준") : v2aUpdLabel());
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

// 유입별 1줄 안내 띠(최신 V2-A 홈 상단) — 유튜브 프리셋·공유 랜딩에서만 보인다. 누르면 조건이 채워진 '내 정보 입력' 화면으로 간다.
function v2aRenderLandingBand() {
  var el = document.getElementById("v2aLandingBand");
  if (!el) return;
  var txtEl = document.getElementById("v2aLandingBandTxt");
  var actEl = document.getElementById("v2aLandingBandAct");
  var show = false, txt = "", act = "";
  try {
    var sv = null; try { sv = getSavedCondition(); } catch (e1) { sv = null; }
    if (typeof v2aSoftLanding !== "undefined" && v2aSoftLanding && !sv) {
      var lc = (typeof v2aLandingCond === "function") ? v2aLandingCond() : null;
      if (typeof ytPresetLanding !== "undefined" && ytPresetLanding) {
        if (lc) {
          show = true;
          txt = "영상에서 본 조건 미리 채움 (현금 " + shortCashText(lc.cash) + "·" + shortIncomeText(lc.inc) + ")";
          act = " · 내 숫자로 바꿔보기";
        }
      } else if (typeof isShareLanding !== "undefined" && isShareLanding) {
        show = true;
        txt = "방금 본 단지·성적표와 내 조건 3초 비교하기";
      }
    }
  } catch (e2) {}
  if (txtEl) txtEl.textContent = txt;
  if (actEl) { actEl.textContent = act; actEl.hidden = !act; }
  el.hidden = !show;
}
function v2aBandGo() {
  // 띠 클릭: 영상·공유에서 미리 채운 조건 그대로 '내 정보 입력' 화면을 열어 숫자만 바꾸게 한다
  v2aOpenView("input");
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
    out.push(v2aShareBtnHtml("v2aSvShareBtn", "survive_verdict", "내 생존 등급 공유"));
  }
  out.push('<div class="v2a-pnote">' + v2aEsc(d.note) + '</div>');
  out.push('</div>');
  if (d.cnt > 0 && d.topRow) {
    // 2027-01-02: 결과 요약 카드 바로 아래 맥락형 제휴 배너 자리(눈에 보이는 첫 결과 하단)
    if (hasNet) out.push('<div class="v2a-cpa-host" id="v2aSvCpaHost"></div>');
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
  try { if (hasNet && d.cnt > 0 && d.topRow && typeof v2aCpaInject === "function") v2aCpaInject("v2aSvCpaHost", "survive_below", "후보 집 골랐다면, 계약 전 이사 견적 미리 확인 →"); } catch (eCpa) {}
}
/* ── 결과 순간 공유 CTA (2027-01-02) ──
   입력 완료 직후 홈 대시보드(#v2aHomeShareBtn)와 [버틸 수 있는 집] 결과(#v2aSvShareBtn)에서
   바로 공유할 수 있게 한다. 문구는 화면에 보이는 실계산값(진짜 남는 돈·부담률·가능 단지)과
   브랜드 한 줄, 그리고 utm_source=share 링크만 담는다(현금·연봉 금액은 넣지 않는다). */
var V2A_VERDICT_SHARE_URL = "https://naejipcut.kr/?utm_source=share&utm_campaign=verdict";
var V2A_ICO_SHARE = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="17.5" cy="5.5" r="2.4"/><circle cx="6.5" cy="12" r="2.4"/><circle cx="17.5" cy="18.5" r="2.4"/><path d="m8.6 10.8 6.8-4M8.6 13.2l6.8 4"/></svg>';
function v2aShareTagline() {
  return (typeof FLEX_CARD_TAGLINE !== "undefined" && FLEX_CARD_TAGLINE) ? String(FLEX_CARD_TAGLINE) : "대출이 되는 집보다, 매달 마음이 편한 집.";
}
function v2aVerdictSharePayload() {
  var cond = null;
  try { cond = v2aViewCond(); } catch (e0) { cond = null; }
  if (!cond) return null;
  var d = null;
  try { d = v2aReturningData({ cond: cond }); } catch (e1) { d = null; }
  if (!d) return null;
  var line = "";
  if (d.cnt > 0 && d.topRow) {
    var parts = [];
    if (d.netMan > 0) {
      var remTxt = (d.remain < 0 ? "−" : "") + Math.abs(d.remain).toLocaleString();
      parts.push("진짜 남는 돈 " + remTxt + "만 원/월");
      parts.push("월급 부담률 " + d.pct + "%(" + d.verdict.txt + ")");
    } else {
      parts.push("최고 도달가 " + fmtEok(d.topSale));
    }
    parts.push("가능 단지 " + d.cnt.toLocaleString() + "곳");
    line = parts.join(" · ");
  }
  var text = "내집컷 · 지금 내 월급으로 버틸 수 있는 집";
  if (line) text += "\n" + line;
  text += "\n" + v2aShareTagline();
  return { title: "내집컷 · 내 월급으로 버틸 수 있는 집", text: text, url: V2A_VERDICT_SHARE_URL };
}
function v2aCopySharePayload(payload, toastMsg) {
  var full = payload.text + "\n" + payload.url;
  var handle = function(ok) {
    try { if (typeof showAppToast === "function") showAppToast(ok ? (toastMsg || "공유 문구와 링크를 복사했어요") : "문구를 복사하지 못했어요"); } catch (e) {}
  };
  var pr = copyTextToClipboard(full);
  if (pr && typeof pr.then === "function") pr.then(handle); else handle(true);
}
function v2aShareVerdict(slot) {
  try {
    var payload = v2aVerdictSharePayload();
    if (!payload) { try { if (typeof showAppToast === "function") showAppToast("공유할 판정을 준비 중이에요"); } catch (e0) {} return; }
    var useNative = (typeof navigator !== "undefined" && typeof navigator.share === "function");
    if (typeof trackShareClick === "function") trackShareClick(slot || "home_verdict", useNative ? "native" : "copy_link");
    if (useNative) {
      var pd;
      try { pd = navigator.share({ title: payload.title, text: payload.text, url: payload.url }); } catch (e1) { pd = null; }
      if (pd && typeof pd.then === "function") {
        pd.then(function() {}).catch(function(err) {
          if (err && (err.name === "AbortError" || err.name === "NotAllowedError")) return;
          v2aCopySharePayload(payload);
        });
        return;
      }
      if (pd) return;
    }
    v2aCopySharePayload(payload);
  } catch (err) {
    try { if (typeof showAppToast === "function") showAppToast("공유하지 못했어요. 잠시 후 다시 시도해 주세요"); } catch (e2) {}
  }
}
function v2aShareBtnHtml(id, slot, label) {
  return '<button type="button" class="v2a-share-btn" id="' + id + '" onclick="v2aShareVerdict(\'' + slot + '\')">' + V2A_ICO_SHARE + '<span>' + label + '</span></button>';
}
function v2aRenderView(view) {
  if (view === "buy") v2aRenderBuy();
  else if (view === "survive") v2aRenderSurvive();
  else if (view === "search") v2aRenderSearch();
  else if (view === "watch") v2aRenderWatch();
  else if (view === "feedback") v2aRenderFeedback();
  else if (view === "changes") v2aRenderChanges();
  else if (view === "news") v2aRenderNews();
  else if (view === "apply") v2aRenderApply();
  else if (view === "signal") v2aRenderSignal();
  else if (view === "rank") v2aRenderRank();
  else if (view === "myhomes") v2aRenderMyHomes();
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

/* ── 2027-01-02 청약 캘린더 전용 화면 — dist/applyhome.json (매일 08:25 KST 자동 수집: scripts/fetch_applyhome.py) ──
   월간 달력(기본) · 목록 보기 전환 · 유형(전체·APT 분양·무순위·접수 임박/진행) / 지역(전체·서울·경기·인천·지방) 칩 공통
   · 날짜를 누르면 그날 청약 일정 목록이 바로 갱신 · 단지 카드를 누르면 세부 바텀시트(일정 타임라인·주택형별 분양가 표·내 현금 비교)
   · 데이터 없음/실패 안내 + 부동산 뉴스 청약·공급 탭 이동. */
var V2A_APPLY_URL = "/applyhome.json";
var V2A_APPLY_MODE = "cal";     // cal(달력, 기본) | list(목록)
var V2A_APPLY_KIND = "all";    // all | apt | remndr | soon
var V2A_APPLY_REGION = "ALL";  // ALL | SEOUL | METRO | LOCAL
var V2A_APPLY_YM = "";         // "2027-01" 현재 보여 주는 달
var V2A_APPLY_SEL = "";        // "2027-01-04" 선택한 날짜
var V2A_APPLY_DETAIL = "";     // 세부 시트를 연 공고 id
var V2A_APPLY_TODAY = "";      // 테스트·고정용(빈 문자열이면 오늘 KST)
var V2A_APPLY_KINDS = ["all", "apt", "remndr", "soon"];
var V2A_APPLY_REGIONS = ["ALL", "SEOUL", "METRO", "LOCAL"];
var V2A_APPLY_WD = ["일", "월", "화", "수", "목", "금", "토"];
var V2A_APPLY_EVT = ["special", "rank1", "remndr", "winner"];
var __v2aApply = { state: "idle", data: null }; // idle | loading | ready | error
function v2aApplyPad2(n) { return (n < 10 ? "0" : "") + n; }
function v2aApplyEsc(s) { return v2aEsc(s); }
function v2aApplySafeUrl(u) { u = String(u == null ? "" : u); return /^https?:\/\//i.test(u) ? u : ""; }
function v2aApplyTodayStr() {
  if (V2A_APPLY_TODAY) return V2A_APPLY_TODAY;
  var k = new Date((new Date()).getTime() + 9 * 3600 * 1000);
  return k.getUTCFullYear() + "-" + v2aApplyPad2(k.getUTCMonth() + 1) + "-" + v2aApplyPad2(k.getUTCDate());
}
function v2aApplyParse(d) {
  var m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(d == null ? "" : d));
  if (!m) return null;
  var y = Number(m[1]), mo = Number(m[2]), da = Number(m[3]);
  var dow = new Date(Date.UTC(y, mo - 1, da)).getUTCDay();
  return { y: y, m: mo, d: da, dow: dow };
}
function v2aApplyDiffDays(a, b) {
  var pa = v2aApplyParse(a), pb = v2aApplyParse(b);
  if (!pa || !pb) return 0;
  return Math.round((Date.UTC(pa.y, pa.m - 1, pa.d) - Date.UTC(pb.y, pb.m - 1, pb.d)) / 86400000);
}
function v2aApplyManText(man) {
  man = Math.max(0, Math.round(Number(man) || 0));
  if (man <= 0) return "-";
  if (man >= 10000) {
    var eok = Math.floor(man / 10000), rest = man % 10000;
    return rest ? (eok + "억 " + rest.toLocaleString() + "만") : (eok + "억");
  }
  return man.toLocaleString() + "만";
}
function v2aApplyEok1(man) {
  man = Number(man) || 0;
  if (man <= 0) return "-";
  if (man >= 10000) { var v = Math.round(man / 1000) / 10; return (Math.round(v) === v ? String(Math.round(v)) : v.toFixed(1)) + "억"; }
  return Math.round(man).toLocaleString() + "만";
}
function v2aApplyMd(d) {
  var p = v2aApplyParse(d);
  return p ? (p.m + "." + p.d) : "";
}
function v2aApplyFullDate(d) {
  var p = v2aApplyParse(d);
  if (!p) return "-";
  return p.y + "." + v2aApplyPad2(p.m) + "." + v2aApplyPad2(p.d) + " (" + V2A_APPLY_WD[p.dow] + ")";
}
function v2aApplyRegionKey(r) {
  r = String(r == null ? "" : r);
  if (r.indexOf("서울") === 0) return "SEOUL";
  if (r.indexOf("경기") === 0 || r.indexOf("인천") === 0) return "METRO";
  return "LOCAL";
}
function v2aApplyItems() {
  var data = __v2aApply.data || {};
  return Array.isArray(data.items) ? data.items : [];
}
// 접수 시작일 = 특공·1순위·2순위 중 가장 이른 날(무순위는 접수 시작일)
function v2aApplyStartDate(it) {
  if (!it) return "";
  if (it.kind === "remndr") return it.rank1_date || it.special_date || it.end_date || "";
  var xs = [];
  if (it.special_date) xs.push(it.special_date);
  if (it.rank1_date) xs.push(it.rank1_date);
  if (it.rank2_date) xs.push(it.rank2_date);
  xs.sort();
  return xs.length ? xs[0] : (it.end_date || "");
}
function v2aApplyStatus(it, today) {
  today = today || v2aApplyTodayStr();
  var start = v2aApplyStartDate(it);
  var end = (it && it.end_date) || start;
  if (!start && !end) return { key: "unknown", label: "일정 확인", dday: null };
  if (today < start) { var n = v2aApplyDiffDays(start, today); return { key: "upcoming", label: "D-" + n, dday: n }; }
  if (today <= end) return { key: "receiving", label: "접수중", dday: 0 };
  if (it && it.winner_date && today <= it.winner_date) return { key: "awaiting", label: "발표대기", dday: null };
  return { key: "closed", label: "마감", dday: null };
}
function v2aApplyStatusClass(key) {
  if (key === "receiving") return "v2a-ap-st-receiving";
  if (key === "upcoming") return "v2a-ap-st-upcoming";
  if (key === "awaiting") return "v2a-ap-st-awaiting";
  if (key === "closed") return "v2a-ap-st-closed";
  return "v2a-ap-st-unknown";
}
// 달력 이벤트: 특공(special) · 1순위(rank1) · 무순위(remndr) · 발표(winner)
function v2aApplyEvents(it) {
  var out = [];
  if (!it) return out;
  if (it.kind === "remndr") {
    if (it.rank1_date) out.push({ date: it.rank1_date, type: "remndr" });
    if (it.winner_date) out.push({ date: it.winner_date, type: "winner" });
  } else {
    if (it.special_date) out.push({ date: it.special_date, type: "special" });
    if (it.rank1_date) out.push({ date: it.rank1_date, type: "rank1" });
    if (it.winner_date) out.push({ date: it.winner_date, type: "winner" });
  }
  return out;
}
function v2aApplyPassKind(it, today) {
  var st = v2aApplyStatus(it, today);
  if (V2A_APPLY_KIND === "apt") return it.kind === "apt";
  if (V2A_APPLY_KIND === "remndr") return it.kind === "remndr";
  if (V2A_APPLY_KIND === "soon") return st.key === "receiving" || (st.key === "upcoming" && st.dday != null && st.dday <= 7);
  return true;
}
function v2aApplyPassRegion(it) {
  if (V2A_APPLY_REGION === "ALL") return true;
  return v2aApplyRegionKey(it.region) === V2A_APPLY_REGION;
}
function v2aApplyFiltered() {
  var today = v2aApplyTodayStr();
  var list = v2aApplyItems(), out = [];
  for (var i = 0; i < list.length; i++) {
    var it = list[i];
    if (!it) continue;
    if (!v2aApplyPassKind(it, today)) continue;
    if (!v2aApplyPassRegion(it)) continue;
    out.push(it);
  }
  return out;
}
function v2aApplyFind(id) {
  var list = v2aApplyItems();
  for (var i = 0; i < list.length; i++) { if (list[i] && String(list[i].id) === String(id)) return list[i]; }
  return null;
}
function v2aApplyLoad(force) {
  if (__v2aApply.state === "loading") return;
  if (__v2aApply.state === "ready" && !force) { if (V2A_VIEW === "apply") v2aRenderApply(); return; }
  __v2aApply.state = "loading";
  if (V2A_VIEW === "apply") v2aRenderApply();
  try {
    if (typeof fetch !== "function") throw new Error("no_fetch");
    fetch(V2A_APPLY_URL, { cache: "no-store" })
      .then(function(res) { if (!res || !res.ok) throw new Error("bad_status"); return res.json(); })
      .then(function(data) { v2aApplyApply(data); })
      .catch(function() { v2aApplyFail(); });
  } catch (e) { v2aApplyFail(); }
}
function v2aApplyApply(data) {
  if (!data || !Array.isArray(data.items)) { v2aApplyFail(); return; }
  __v2aApply.data = data;
  __v2aApply.state = "ready";
  if (V2A_VIEW === "apply") v2aRenderApply();
}
function v2aApplyFail() {
  __v2aApply.state = "error";
  if (V2A_VIEW === "apply") v2aRenderApply();
}
function v2aApplyReload() { __v2aApply.state = "idle"; v2aApplyLoad(true); }
function v2aApplyReset() {
  V2A_APPLY_MODE = "cal";
  V2A_APPLY_KIND = "all";
  V2A_APPLY_REGION = "ALL";
  var today = v2aApplyTodayStr();
  V2A_APPLY_YM = today.slice(0, 7);
  V2A_APPLY_SEL = today;
  v2aApplyCloseDetail();
}
function v2aApplySetMode(mode) {
  V2A_APPLY_MODE = (mode === "list") ? "list" : "cal";
  if (V2A_VIEW === "apply") v2aRenderApply();
}
function v2aApplySetKind(kind) {
  if (V2A_APPLY_KINDS.indexOf(kind) === -1) kind = "all";
  V2A_APPLY_KIND = kind;
  if (V2A_VIEW === "apply") v2aRenderApply();
}
function v2aApplySetRegion(reg) {
  if (V2A_APPLY_REGIONS.indexOf(reg) === -1) reg = "ALL";
  V2A_APPLY_REGION = reg;
  if (V2A_VIEW === "apply") v2aRenderApply();
}
function v2aApplyClearFilter() {
  V2A_APPLY_KIND = "all";
  V2A_APPLY_REGION = "ALL";
  if (V2A_VIEW === "apply") v2aRenderApply();
}
function v2aApplySelectDay(date) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(String(date || ""))) return;
  V2A_APPLY_SEL = String(date);
  V2A_APPLY_YM = V2A_APPLY_SEL.slice(0, 7);
  if (V2A_VIEW === "apply") v2aRenderApply();
}
function v2aApplyFirstDay(ym) {
  var today = v2aApplyTodayStr();
  if (today.slice(0, 7) === ym) return today;
  var list = v2aApplyFiltered(), best = "";
  for (var i = 0; i < list.length; i++) {
    var evs = v2aApplyEvents(list[i]);
    for (var j = 0; j < evs.length; j++) {
      if (evs[j].date.slice(0, 7) === ym && (!best || evs[j].date < best)) best = evs[j].date;
    }
  }
  return best || (ym + "-01");
}
function v2aApplyMonthShift(delta) {
  var ym = V2A_APPLY_YM || v2aApplyTodayStr().slice(0, 7);
  var y = Number(ym.slice(0, 4)), m = Number(ym.slice(5, 7)) + Number(delta || 0);
  y += Math.floor((m - 1) / 12);
  m = ((m - 1) % 12 + 12) % 12 + 1;
  V2A_APPLY_YM = y + "-" + v2aApplyPad2(m);
  V2A_APPLY_SEL = v2aApplyFirstDay(V2A_APPLY_YM);
  if (V2A_VIEW === "apply") v2aRenderApply();
}
function v2aApplyGoToday() {
  var today = v2aApplyTodayStr();
  V2A_APPLY_YM = today.slice(0, 7);
  V2A_APPLY_SEL = today;
  if (V2A_VIEW === "apply") v2aRenderApply();
}
function v2aApplySyncChips() {
  var i, k, el, on;
  for (i = 0; i < V2A_APPLY_KINDS.length; i++) {
    k = V2A_APPLY_KINDS[i];
    el = document.getElementById("v2aApplyKind_" + k);
    if (!el || !el.classList) continue;
    on = (k === V2A_APPLY_KIND);
    if (el.classList.toggle) el.classList.toggle("on", on); else if (on) el.classList.add("on"); else el.classList.remove("on");
    try { el.setAttribute("aria-pressed", on ? "true" : "false"); } catch (e) {}
  }
  for (i = 0; i < V2A_APPLY_REGIONS.length; i++) {
    k = V2A_APPLY_REGIONS[i];
    el = document.getElementById("v2aApplyRegion_" + k);
    if (!el || !el.classList) continue;
    on = (k === V2A_APPLY_REGION);
    if (el.classList.toggle) el.classList.toggle("on", on); else if (on) el.classList.add("on"); else el.classList.remove("on");
    try { el.setAttribute("aria-pressed", on ? "true" : "false"); } catch (e2) {}
  }
  var mc = document.getElementById("v2aApplyMode_btn_cal"), ml = document.getElementById("v2aApplyMode_btn_list");
  var isList = V2A_APPLY_MODE === "list";
  if (mc && mc.classList) { if (mc.classList.toggle) mc.classList.toggle("on", !isList); try { mc.setAttribute("aria-pressed", isList ? "false" : "true"); } catch (e3) {} }
  if (ml && ml.classList) { if (ml.classList.toggle) ml.classList.toggle("on", isList); try { ml.setAttribute("aria-pressed", isList ? "true" : "false"); } catch (e4) {} }
}
// 내 현금: 저장 조건 → 현금 입력칸(#cashNum) 순. 둘 다 없으면 0(→ '내 현금 컷 확인하기' 링크)
function v2aApplyCashMan() {
  var sv = null; try { sv = getSavedCondition(); } catch (e) { sv = null; }
  if (sv && sv.cond) { var c = Number(sv.cond.cash) || 0; if (c > 0) return c; }
  try {
    var el = document.getElementById("cashNum");
    if (el && el.value !== "" && el.value != null) { var v = Number(el.value); if (v > 0) return v; }
  } catch (e2) {}
  return 0;
}
function v2aApplyCashInfo(it, cashMan) {
  var dep = Number(it && it.deposit20_man) || 0;
  if (!(cashMan > 0) || !(dep > 0)) return null;
  return { cash: cashMan, deposit: dep, diff: cashMan - dep, ok: cashMan >= dep };
}
function v2aApplyPriceText(it) {
  var mn = Number(it && it.min_price_man) || 0, mx = Number(it && it.max_price_man) || 0, p84 = Number(it && it.price84_man) || 0;
  if (mn > 0 && mx > 0) return (mn === mx) ? ("분양가 " + v2aApplyEok1(mn)) : ("분양가 " + v2aApplyEok1(mn) + "~" + v2aApplyEok1(mx));
  if (p84 > 0) return "84㎡ 최고가 " + v2aApplyEok1(p84);
  if (mx > 0) return "분양가 " + v2aApplyEok1(mx);
  if (mn > 0) return "분양가 " + v2aApplyEok1(mn);
  return "분양가 공고문 참고";
}
function v2aApplySchedText(it) {
  var parts = [];
  if (it.kind === "remndr") {
    if (it.rank1_date) parts.push("접수 " + v2aApplyMd(it.rank1_date));
    if (it.end_date) parts.push("마감 " + v2aApplyMd(it.end_date));
  } else {
    if (it.special_date) parts.push("특공 " + v2aApplyMd(it.special_date));
    if (it.rank1_date) parts.push("1순위 " + v2aApplyMd(it.rank1_date));
    if (it.end_date) parts.push("마감 " + v2aApplyMd(it.end_date));
  }
  if (it.winner_date) parts.push("발표 " + v2aApplyMd(it.winner_date));
  return parts.join(" · ");
}
function v2aApplyCashLine(it, cashMan) {
  var info = v2aApplyCashInfo(it, cashMan);
  if (!info) return '<button type="button" class="v2a-ap-cashlink" onclick="event.stopPropagation(); v2aApplyCashCta()">내 현금 컷 확인하기 →</button>';
  if (info.ok) return '<div class="v2a-ap-cash is-ok">내 현금 ' + v2aApplyEsc(v2aApplyEok1(info.cash)) + '으로 계약금 여유</div>';
  return '<div class="v2a-ap-cash is-short">계약금 ' + v2aApplyEsc(v2aApplyEok1(-info.diff)) + ' 부족</div>';
}
function v2aApplyCardKey(e) {
  if (!e) return;
  if (e.key !== "Enter" && e.key !== " " && e.key !== "Spacebar") return;
  var t = e.currentTarget || e.target;
  var id = t && t.getAttribute ? t.getAttribute("data-apply-id") : "";
  if (!id) return;
  try { e.preventDefault(); } catch (err) {}
  v2aApplyOpenDetail(id);
}
function v2aApplyCardHtml(it, today) {
  if (!it) return "";
  var st = v2aApplyStatus(it, today);
  var isRem = it.kind === "remndr";
  var cashMan = v2aApplyCashMan();
  var idAttr = v2aApplyEsc(String(it.id || ""));
  var out = [];
  out.push('<article class="v2a-ap-card" role="button" tabindex="0" data-apply-id="' + idAttr + '" onclick="v2aApplyOpenDetail(\'' + idAttr + '\')" onkeydown="v2aApplyCardKey(event)" aria-label="' + v2aApplyEsc(String(it.name || "청약 공고")) + ' 세부 보기">');
  out.push('<div class="v2a-ap-c-top"><span class="v2a-ap-badge ' + (isRem ? "v2a-ap-b-remndr" : "v2a-ap-b-apt") + '">' + (isRem ? "무순위" : "APT") + '</span>' +
    '<span class="v2a-ap-stat ' + v2aApplyStatusClass(st.key) + '">' + v2aApplyEsc(st.label) + '</span>' +
    (it.region ? '<span class="v2a-ap-c-reg">' + v2aApplyEsc(String(it.region)) + '</span>' : '') + '</div>');
  out.push('<div class="v2a-ap-c-name">' + v2aApplyEsc(String(it.name || "청약 공고")) + '</div>');
  var meta = [];
  if (Number(it.total_supply) > 0) meta.push("총 " + Number(it.total_supply).toLocaleString() + "세대");
  if (it.move_in) meta.push("입주 " + String(it.move_in).replace("-", "."));
  if (meta.length) out.push('<div class="v2a-ap-c-meta">' + v2aApplyEsc(meta.join(" · ")) + '</div>');
  var sched = v2aApplySchedText(it);
  if (sched) out.push('<div class="v2a-ap-c-sched">' + v2aApplyEsc(sched) + '</div>');
  var depTxt = (Number(it.deposit20_man) > 0) ? ('<span>계약금 20% 약 ' + v2aApplyEsc(v2aApplyManText(it.deposit20_man)) + '</span>') : '';
  out.push('<div class="v2a-ap-c-price"><b>' + v2aApplyEsc(v2aApplyPriceText(it)) + '</b>' + depTxt + '</div>');
  out.push(v2aApplyCashLine(it, cashMan));
  var url = v2aApplySafeUrl(it.url);
  out.push('<div class="v2a-ap-c-acts">');
  if (url) out.push('<a class="v2a-ap-btn v2a-ap-btn-orig" href="' + v2aApplyEsc(url) + '" target="_blank" rel="noopener noreferrer" onclick="event.stopPropagation()">모집공고 원문 ↗</a>');
  out.push('<button type="button" class="v2a-ap-btn v2a-ap-btn-judge" onclick="event.stopPropagation(); v2aApplyJudge()">내 조건 10초 판정</button>');
  out.push('</div></article>');
  return out.join("");
}
function v2aApplyDayEventsMap(list, ym) {
  var map = {};
  for (var i = 0; i < list.length; i++) {
    var evs = v2aApplyEvents(list[i]);
    for (var j = 0; j < evs.length; j++) {
      if (evs[j].date.slice(0, 7) !== ym) continue;
      var d = evs[j].date;
      if (!map[d]) map[d] = { types: {}, count: 0 };
      if (!map[d].types[evs[j].type]) map[d].types[evs[j].type] = true;
      map[d].count++;
    }
  }
  return map;
}
function v2aApplyDayEntries(list, date) {
  var out = [];
  for (var i = 0; i < list.length; i++) {
    var evs = v2aApplyEvents(list[i]), types = [];
    for (var j = 0; j < evs.length; j++) {
      if (evs[j].date === date && types.indexOf(evs[j].type) === -1) types.push(evs[j].type);
    }
    if (types.length) out.push({ it: list[i], types: types });
  }
  return out;
}
function v2aApplyCalHtml(list, today) {
  var ym = (/^\d{4}-\d{2}$/.test(String(V2A_APPLY_YM || "")) ? V2A_APPLY_YM : today.slice(0, 7));
  var y = Number(ym.slice(0, 4)), mo = Number(ym.slice(5, 7));
  var firstDow = new Date(Date.UTC(y, mo - 1, 1)).getUTCDay();
  var dim = new Date(Date.UTC(y, mo, 0)).getUTCDate();
  var sel = (/^\d{4}-\d{2}-\d{2}$/.test(String(V2A_APPLY_SEL || "")) && V2A_APPLY_SEL.slice(0, 7) === ym) ? V2A_APPLY_SEL : "";
  var evMap = v2aApplyDayEventsMap(list, ym);
  var out = [], w, b, d, e, t, u;
  out.push('<div class="v2a-ap-cal">');
  out.push('<div class="v2a-ap-calnav">');
  out.push('<button type="button" class="v2a-ap-nav" id="v2aApplyPrev" onclick="v2aApplyMonthShift(-1)" aria-label="이전 달">‹ 이전 달</button>');
  out.push('<div class="v2a-ap-ym" id="v2aApplyYm">' + y + '년 ' + mo + '월</div>');
  out.push('<button type="button" class="v2a-ap-nav" id="v2aApplyNext" onclick="v2aApplyMonthShift(1)" aria-label="다음 달">다음 달 ›</button>');
  out.push('<button type="button" class="v2a-ap-today" id="v2aApplyTodayBtn" onclick="v2aApplyGoToday()">오늘</button>');
  out.push('</div>');
  out.push('<div class="v2a-ap-wd">');
  for (w = 0; w < 7; w++) out.push('<span class="' + (w === 0 ? "is-sun" : (w === 6 ? "is-sat" : "")) + '">' + V2A_APPLY_WD[w] + '</span>');
  out.push('</div>');
  out.push('<div class="v2a-ap-grid">');
  for (b = 0; b < firstDow; b++) out.push('<span class="v2a-ap-blank" aria-hidden="true"></span>');
  for (d = 1; d <= dim; d++) {
    var date = ym + "-" + v2aApplyPad2(d);
    var ev = evMap[date];
    var dow = (firstDow + d - 1) % 7;
    var cls = "v2a-ap-day" + (dow === 0 ? " is-sun" : (dow === 6 ? " is-sat" : ""));
    if (ev) cls += " has-ev";
    if (date === today) cls += " is-today";
    if (date === sel) cls += " is-sel";
    var dots = "", cnt = "";
    if (ev) {
      for (t = 0; t < V2A_APPLY_EVT.length; t++) { if (ev.types[V2A_APPLY_EVT[t]]) dots += '<i class="v2a-ap-dot is-' + V2A_APPLY_EVT[t] + '"></i>'; }
      if (ev.count > 1) cnt = '<span class="v2a-ap-dcnt">' + ev.count + '</span>';
    }
    var aria = mo + '월 ' + d + '일 ' + V2A_APPLY_WD[dow] + '요일' + (ev ? (', 청약 일정 ' + ev.count + '건') : ', 일정 없음');
    out.push('<button type="button" class="' + cls + '" data-date="' + date + '" onclick="v2aApplySelectDay(\'' + date + '\')" aria-label="' + aria + '" aria-pressed="' + (date === sel ? "true" : "false") + '">' +
      '<span class="v2a-ap-dnum">' + d + '</span>' + cnt + (dots ? '<span class="v2a-ap-dots">' + dots + '</span>' : '<span class="v2a-ap-dots v2a-ap-dots-none"></span>') + '</button>');
  }
  var tail = (7 - ((firstDow + dim) % 7)) % 7;
  for (e = 0; e < tail; e++) out.push('<span class="v2a-ap-blank" aria-hidden="true"></span>');
  out.push('</div>');
  out.push('<div class="v2a-ap-legend" aria-label="범례"><span><i class="v2a-ap-dot is-special"></i>특공</span><span><i class="v2a-ap-dot is-rank1"></i>1순위</span><span><i class="v2a-ap-dot is-remndr"></i>무순위</span><span><i class="v2a-ap-dot is-winner"></i>발표</span></div>');
  out.push('</div>');
  if (!sel) {
    out.push('<div class="v2a-ap-selhead" id="v2aApplySelHead">날짜를 선택해 주세요</div>');
    out.push('<div class="v2a-ap-dayempty">달력에서 날짜를 누르면 그날의 청약 일정을 보여드려요.</div>');
    return out.join("");
  }
  var entries = v2aApplyDayEntries(list, sel);
  var sp = v2aApplyParse(sel);
  out.push('<div class="v2a-ap-selhead" id="v2aApplySelHead">' + sp.m + '월 ' + sp.d + '일(' + V2A_APPLY_WD[sp.dow] + ') 청약 <b>' + entries.length + '건</b></div>');
  if (!entries.length) {
    out.push('<div class="v2a-ap-dayempty">이 날은 청약 일정이 없어요. 다른 날짜를 누르거나 달력을 넘겨 보세요.</div>');
    return out.join("");
  }
  out.push('<div class="v2a-ap-cards">');
  for (u = 0; u < entries.length; u++) out.push(v2aApplyCardHtml(entries[u].it, today));
  out.push('</div>');
  return out.join("");
}
function v2aApplyListHtml(list, today) {
  var out = [];
  out.push('<div class="v2a-ap-listmeta"><b>청약 공고 ' + list.length + '건</b> · 접수 임박·진행 우선 · 최근 공고순</div>');
  out.push('<div class="v2a-ap-cards">');
  for (var i = 0; i < list.length; i++) out.push(v2aApplyCardHtml(list[i], today));
  out.push('</div>');
  return out.join("");
}
function v2aApplyEmptyHtml() {
  return '<div class="v2a-ap-empty"><b>청약 일정이 아직 비어 있어요</b><p>매일 08:25 KST에 청약홈에서 새 APT 분양·무순위(줍줍) 공고를 모아 와요.<br>그동안 부동산 뉴스의 청약·공급 탭에서 새 소식을 볼 수 있어요.</p><button type="button" class="v2a-ap-ebtn" id="v2aApplyGoNews" onclick="v2aApplyOpenNewsSupply()">부동산 뉴스 청약·공급 보기 →</button></div>';
}
function v2aApplyNoMatchHtml() {
  return '<div class="v2a-ap-empty"><b>조건에 맞는 청약이 없어요</b><p>유형이나 지역을 넓히면 다른 청약 일정을 볼 수 있어요.</p><button type="button" class="v2a-ap-ebtn" onclick="v2aApplyClearFilter()">전체 청약 보기</button></div>';
}
function v2aApplyUpdatedLabel(iso) {
  var d = new Date(String(iso || ""));
  if (isNaN(d.getTime())) return "";
  var k = new Date(d.getTime() + 9 * 3600 * 1000);
  return (k.getUTCMonth() + 1) + "월 " + k.getUTCDate() + "일 " + v2aApplyPad2(k.getUTCHours()) + ":" + v2aApplyPad2(k.getUTCMinutes()) + " KST 갱신";
}
function v2aApplyOpenNewsSupply() {
  v2aOpenView("news");
  V2A_NEWS_CAT = "supply";
  if (V2A_VIEW === "news") v2aRenderNews();
}
function v2aRenderApply() {
  var bodyEl = document.getElementById("v2aApplyBody");
  var updEl = document.getElementById("v2aApplyUpdated");
  if (!bodyEl) return;
  v2aApplySyncChips();
  if (__v2aApply.state === "idle") { v2aApplyLoad(false); return; }
  if (__v2aApply.state === "loading") {
    if (updEl) updEl.textContent = "불러오는 중…";
    bodyEl.innerHTML = '<div class="v2a-loading">청약 일정을 불러오는 중…</div>';
    return;
  }
  if (__v2aApply.state === "error") {
    if (updEl) updEl.textContent = "자동 수집 연결 안 됨";
    bodyEl.innerHTML = '<div class="v2a-ap-empty"><b>청약 일정을 불러오지 못했어요</b><p>잠시 후 다시 열어 주세요. 잠깐 네트워크가 끊겼거나 자동 수집이 지연됐을 수 있어요.</p><button type="button" class="v2a-ap-ebtn" onclick="v2aApplyReload()">다시 불러오기</button></div>';
    return;
  }
  var data = __v2aApply.data || {};
  var items = v2aApplyItems();
  if (updEl) updEl.textContent = v2aApplyUpdatedLabel(data.updated_at) || "갱신 시각 없음";
  if (!items.length) { bodyEl.innerHTML = v2aApplyEmptyHtml(); return; }
  var today = v2aApplyTodayStr();
  var list = v2aApplyFiltered();
  if (!list.length) { bodyEl.innerHTML = v2aApplyNoMatchHtml(); return; }
  if (V2A_APPLY_MODE === "list") { bodyEl.innerHTML = v2aApplyListHtml(list, today); return; }
  bodyEl.innerHTML = v2aApplyCalHtml(list, today);
}
function v2aApplySteps(it) {
  var s = [];
  s.push({ k: "공고일", v: it.notice_date });
  if (it.kind === "remndr") {
    s.push({ k: "접수 시작", v: it.rank1_date });
    s.push({ k: "접수 마감", v: it.end_date });
  } else {
    s.push({ k: "특공", v: it.special_date });
    s.push({ k: "1순위", v: it.rank1_date });
    s.push({ k: "2순위", v: it.rank2_date });
    s.push({ k: "접수 마감", v: it.end_date });
  }
  s.push({ k: "당첨 발표", v: it.winner_date });
  s.push({ k: "계약 시작", v: it.contract_start });
  var out = [];
  for (var i = 0; i < s.length; i++) { if (s[i].v) out.push(s[i]); }
  return out;
}
// 2027-01-02 디자인 시각화: 세부 시트 '일정' = 가로 진행 스텝퍼(공고→특공→1순위→발표→계약 / 무순위는 공고→접수→발표→계약) + 세로 연결 타임라인 카드
// 오늘(today) 기준으로 지나간 단계(done) · 오늘 단계(today) · 다음 단계(next, 가장 가까운 미래) · 남은 단계(upcoming)로 나눈다.
var V2A_APPLY_ICO_CHECK = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3.4" stroke-linecap="round" stroke-linejoin="round"><path d="m5 12.5 4.5 4.5L19 6.8"/></svg>';
function v2aApplyShortDate(d) {
  var p = v2aApplyParse(d);
  return p ? (p.m + "." + p.d) : "–";
}
function v2aApplyPlan(it, today) {
  var steps = v2aApplySteps(it), i, d, nextIdx = -1, todayIdx = -1;
  for (i = 0; i < steps.length; i++) {
    d = v2aApplyDiffDays(steps[i].v, today);
    steps[i].diff = d;
    if (d < 0) steps[i].state = "done";
    else if (d === 0) { steps[i].state = "today"; if (todayIdx === -1) todayIdx = i; }
    else { steps[i].state = "upcoming"; if (nextIdx === -1) nextIdx = i; }
  }
  if (nextIdx >= 0) steps[nextIdx].state = "next";
  var raw;
  if (it.kind === "remndr") {
    raw = [ { k: "공고", v: it.notice_date }, { k: "접수", v: it.rank1_date || it.end_date }, { k: "발표", v: it.winner_date }, { k: "계약", v: it.contract_start } ];
  } else {
    raw = [ { k: "공고", v: it.notice_date }, { k: "특공", v: it.special_date }, { k: "1순위", v: it.rank1_date }, { k: "발표", v: it.winner_date }, { k: "계약", v: it.contract_start } ];
  }
  var stages = [], sNext = -1;
  for (i = 0; i < raw.length; i++) {
    if (!raw[i].v) continue;
    var st = { k: raw[i].k, v: raw[i].v, short: v2aApplyShortDate(raw[i].v), diff: v2aApplyDiffDays(raw[i].v, today), state: "upcoming" };
    if (st.diff < 0) st.state = "done";
    else if (st.diff === 0) st.state = "today";
    else if (sNext === -1) sNext = stages.length;
    stages.push(st);
  }
  if (sNext >= 0) stages[sNext].state = "next";
  return { steps: steps, stages: stages, nextIdx: nextIdx, todayIdx: todayIdx };
}
function v2aApplyStepperHtml(plan) {
  if (!plan || !plan.stages || !plan.stages.length) return "";
  var stages = plan.stages, sp = v2aApplyParse(v2aApplyTodayStr()), out = [], i, s, cls, aria;
  var base = "오늘 " + (sp ? (sp.m + "." + sp.d) : "") + " 기준";
  var nowCls, nowHtml;
  if (plan.todayIdx >= 0) {
    nowCls = "is-today";
    nowHtml = '<span>오늘</span><b>' + v2aApplyEsc(plan.steps[plan.todayIdx].k) + '</b>';
  } else if (plan.nextIdx >= 0) {
    nowCls = "is-next";
    nowHtml = '<span>다음</span><b>' + v2aApplyEsc(plan.steps[plan.nextIdx].k) + '</b><i>D-' + plan.steps[plan.nextIdx].diff + '</i>';
  } else {
    nowCls = "is-done";
    nowHtml = '<span>모든 일정 지남</span>';
  }
  out.push('<div class="v2a-ap-stpcard">');
  out.push('<div class="v2a-ap-stp-top"><span class="v2a-ap-stp-base">' + v2aApplyEsc(base) + '</span>' +
    '<span class="v2a-ap-stp-now ' + nowCls + '">' + nowHtml + '</span></div>');
  out.push('<ol class="v2a-ap-stp" aria-label="청약 일정 진행 단계">');
  for (i = 0; i < stages.length; i++) {
    s = stages[i];
    cls = s.state === "done" ? " is-done" : (s.state === "today" ? " is-today" : (s.state === "next" ? " is-next" : " is-upcoming"));
    aria = " aria-label=\"" + v2aApplyEsc(s.k) + ' ' + (s.state === "done" ? '완료' : (s.state === "today" ? '오늘' : (s.state === "next" ? ('다음 단계 D-' + s.diff) : s.short))) + '\"';
    out.push('<li class="v2a-ap-stp-i' + cls + '"' + aria + '>' +
      '<span class="v2a-ap-stp-dot" aria-hidden="true">' + (s.state === "done" ? V2A_APPLY_ICO_CHECK : '') + '</span>' +
      '<span class="v2a-ap-stp-k">' + v2aApplyEsc(s.k) + '</span>' +
      '<span class="v2a-ap-stp-d">' + v2aApplyEsc(s.short) + '</span></li>');
  }
  out.push('</ol></div>');
  return out.join("");
}
function v2aApplyTimelineHtml(plan) {
  if (!plan || !plan.steps || !plan.steps.length) return "";
  var steps = plan.steps, out = [], i, st, cls;
  out.push('<ol class="v2a-ap-tl">');
  for (i = 0; i < steps.length; i++) {
    st = steps[i];
    cls = st.state === "done" ? " is-done" : (st.state === "today" ? " is-today" : (st.state === "next" ? " is-next" : " is-upcoming"));
    out.push('<li class="v2a-ap-tl-i' + cls + '">');
    out.push('<i class="v2a-ap-tl-dot" aria-hidden="true">' + (st.state === "done" ? V2A_APPLY_ICO_CHECK : '') + '</i>');
    out.push('<div class="v2a-ap-tl-card">');
    out.push('<span class="v2a-ap-tl-k">' + v2aApplyEsc(st.k) + '</span>');
    if (st.state === "today") out.push('<span class="v2a-ap-tl-b is-today">오늘</span>');
    else if (st.state === "next") out.push('<span class="v2a-ap-tl-b is-next">다음</span><span class="v2a-ap-tl-b is-dd">D-' + st.diff + '</span>');
    out.push('<b class="v2a-ap-tl-v">' + v2aApplyEsc(v2aApplyFullDate(st.v)) + '</b>');
    out.push('</div></li>');
  }
  out.push('</ol>');
  return out.join("");
}
function v2aApplyModelsTableHtml(it) {
  var models = Array.isArray(it && it.models) ? it.models : [];
  if (!models.length) return "";
  var out = ['<table class="v2a-ap-tbl"><thead><tr><th>전용면적</th><th>공급</th><th>최고가</th><th>계약금 20%</th></tr></thead><tbody>'];
  for (var i = 0; i < models.length; i++) {
    var m = models[i] || {};
    var area = (Number(m.area) > 0) ? (Number(m.area).toFixed(2) + "㎡") : (m.type ? String(m.type) : "-");
    var hh = Number(m.households) > 0 ? (Number(m.households).toLocaleString() + "세대") : "-";
    var pr = Number(m.price_man) > 0 ? v2aApplyManText(m.price_man) : "-";
    var dp = Number(m.deposit20_man) > 0 ? v2aApplyManText(m.deposit20_man) : "-";
    out.push('<tr><td>' + v2aApplyEsc(area) + '</td><td>' + v2aApplyEsc(hh) + '</td><td>' + v2aApplyEsc(pr) + '</td><td>' + v2aApplyEsc(dp) + '</td></tr>');
  }
  out.push('</tbody></table>');
  return out.join("");
}
function v2aApplySheetHtml(it, today) {
  var st = v2aApplyStatus(it, today);
  var isRem = it.kind === "remndr";
  var out = [], i;
  out.push('<div class="v2a-apm-top"><span class="v2a-ap-badge ' + (isRem ? "v2a-ap-b-remndr" : "v2a-ap-b-apt") + '">' + (isRem ? "무순위" : "APT") + '</span>' +
    '<span class="v2a-ap-stat ' + v2aApplyStatusClass(st.key) + '">' + v2aApplyEsc(st.label) + '</span>' +
    (it.region ? '<span class="v2a-apm-reg">' + v2aApplyEsc(String(it.region)) + '</span>' : '') + '</div>');
  out.push('<h3 class="v2a-apm-name" id="v2aApplySheetTitle">' + v2aApplyEsc(String(it.name || "청약 공고")) + '</h3>');
  var bits = [];
  if (Number(it.total_supply) > 0) bits.push("총 공급 " + Number(it.total_supply).toLocaleString() + "세대");
  if (it.move_in) bits.push("입주 예정 " + String(it.move_in).replace("-", "."));
  if (bits.length) out.push('<div class="v2a-apm-meta">' + v2aApplyEsc(bits.join(" · ")) + '</div>');
  if (it.address) out.push('<div class="v2a-apm-addr">' + v2aApplyEsc(String(it.address)) + '</div>');

  out.push('<div class="v2a-apm-sec-t">일정</div>');
  var plan = v2aApplyPlan(it, today);
  if (plan.steps.length) {
    out.push(v2aApplyStepperHtml(plan));
    out.push(v2aApplyTimelineHtml(plan));
  } else {
    out.push('<div class="v2a-apm-none">일정 정보가 없어요. 모집공고 원문을 확인해 주세요.</div>');
  }

  out.push('<div class="v2a-apm-sec-t">분양가 · 주택형</div>');
  var tbl = v2aApplyModelsTableHtml(it);
  if (tbl) {
    out.push(tbl);
    out.push('<div class="v2a-apm-note">주택형별 최고가(분양최고금액) 기준 · 계약금은 20% 가정 추정치예요</div>');
  } else if (Number(it.min_price_man) > 0 || Number(it.max_price_man) > 0 || Number(it.price84_man) > 0) {
    out.push('<div class="v2a-apm-range"><b>' + v2aApplyEsc(v2aApplyPriceText(it)) + '</b>' + (Number(it.deposit20_man) > 0 ? '<span>계약금 20% 약 ' + v2aApplyEsc(v2aApplyManText(it.deposit20_man)) + '</span>' : '') + '</div>');
    out.push('<div class="v2a-apm-note">계약금은 20% 가정 추정치예요</div>');
  } else {
    out.push('<div class="v2a-apm-none">분양가 정보는 공고문에서 확인해 주세요.</div>');
  }

  var cashMan = v2aApplyCashMan();
  var info = v2aApplyCashInfo(it, cashMan);
  out.push('<div class="v2a-apm-cash ' + (info ? (info.ok ? 'is-ok' : 'is-short') : 'is-link') + '">');
  out.push('<div class="v2a-apm-cash-k">내 현금 비교</div>');
  if (info) {
    out.push('<b>' + (info.ok ? ('내 현금 ' + v2aApplyEsc(v2aApplyEok1(info.cash)) + '으로 계약금 여유') : ('계약금 ' + v2aApplyEsc(v2aApplyEok1(-info.diff)) + ' 부족')) + '</b>');
    out.push('<p>계약금 20% 약 ' + v2aApplyEsc(v2aApplyManText(info.deposit)) + ' · 내 현금 ' + v2aApplyEsc(v2aApplyManText(info.cash)) + (info.ok ? (' · 남는 현금 ' + v2aApplyEsc(v2aApplyManText(info.diff))) : '') + '</p>');
  } else {
    out.push('<b>내 현금으로 계약금이 되는지 확인해 보세요</b>');
    out.push('<button type="button" class="v2a-ap-cashlink" onclick="v2aApplyCashCta()">내 현금 컷 확인하기 →</button>');
  }
  out.push('</div>');

  var url = v2aApplySafeUrl(it.url);
  out.push('<div class="v2a-apm-acts">');
  if (url) out.push('<a class="v2a-ap-btn v2a-ap-btn-orig" href="' + v2aApplyEsc(url) + '" target="_blank" rel="noopener noreferrer">모집공고 원문 ↗</a>');
  out.push('<button type="button" class="v2a-ap-btn v2a-ap-btn-judge" onclick="v2aApplyJudge()">내 조건 10초 판정</button>');
  out.push('</div>');
  out.push('<div class="v2a-apm-note">분양가·일정은 청약홈 공고 원문이 기준이에요. 최종 확인은 모집공고 원문에서 해 주세요.</div>');
  // 2027-01-02: 청약 상세 아래 맥락형 제휴 배너 자리(공고 확인 다음, 입주 준비 동선의 이사 견적)
  out.push('<div class="v2a-cpa-host" id="v2aApplyCpaHost"></div>');
  return out.join("");
}
function v2aApplyOpenDetail(id) {
  var it = v2aApplyFind(id);
  if (!it) return;
  V2A_APPLY_DETAIL = String(id);
  var bd = document.getElementById("v2aApplySheetBody");
  if (bd) bd.innerHTML = v2aApplySheetHtml(it, v2aApplyTodayStr());
  try { if (typeof v2aCpaInject === "function") v2aCpaInject("v2aApplyCpaHost", "apply_below", "청약 당첨 후 입주 준비, 이사 견적 미리 확인 →"); } catch (eCpa) {}
  var el = document.getElementById("v2aApplyModal");
  if (el) el.hidden = false;
  try { if (document.body && document.body.classList) document.body.classList.add("v2a-apm-open"); } catch (e) {}
}
function v2aApplyCloseDetail() {
  V2A_APPLY_DETAIL = "";
  var el = document.getElementById("v2aApplyModal");
  if (el && el.hidden !== true) el.hidden = true;
  try { if (document.body && document.body.classList) document.body.classList.remove("v2a-apm-open"); } catch (e) {}
}
function v2aApplyJudge() { v2aApplyCloseDetail(); v2aStart(); }
function v2aApplyCashCta() { v2aApplyCloseDetail(); v2aOpenView("input"); }
(function() {
  try {
    if (typeof window !== "undefined" && window.addEventListener) {
      window.addEventListener("keydown", function(e) { if (e && e.key === "Escape" && V2A_APPLY_DETAIL) v2aApplyCloseDetail(); });
    }
  } catch (e) {}
})();

/* ── 45행+: 오늘의 변동 바에 임박 청약 1건 같이 표시 ──
   applyhome.json(매일 08:25 KST 자동 수집 · dist/applyhome.json)에서 가장 가까운 접수 예정(D-N) 청약을 고른다.
   · 접수 예정(upcoming)을 먼저 보고, 없으면 진행 중(receiving) 1건. 가까운 날짜 우선, 같은 날이면 세대수 큰 단지.
   · 문구: '청약 D-2 반포124' (이름은 짧은 토막) · 폭이 모자라면 '청약 D-2' · 그래도 넘치면 '청약 78건' · 없으면 기존 문구 그대로.
   · 데이터가 없거나 임박 건이 없으면 아무것도 덧붙이지 않는다(거짓 숫자·지어낸 D-day 금지). */
var __v2aApplySoon = { state: "idle", data: null, loading: false };   // idle | loading | ready | error
var __v2aChgBaseRet = "";
function v2aApplyShortName(name) {
  var s = String(name == null ? "" : name).replace(/\([^)]*\)/g, " ").replace(/\[[^\]]*\]/g, " ").replace(/\s+/g, " ").trim();
  var generic = /^(공공분양주택|공공분양|신혼희망타운|분양주택|아파트|주택|본청약|조합원|취소분|재건축|재개발)$/;
  var raw = s.split(" ").filter(function(t) { return !!t; });
  var toks = raw.filter(function(t) { return !generic.test(t); });
  if (!toks.length) toks = raw;
  var pick = "";
  for (var i = toks.length - 1; i >= 0; i--) {
    var t = toks[i];
    if (/^[A-Za-z0-9]+(-[A-Za-z0-9]+)?블록$/.test(t)) continue;   // 'A-10블록' 같은 구획 코드는 단지 이름에서 밀어낸다
    if (t.length >= 2 && t.length <= 8) { pick = t; break; }
  }
  if (!pick) pick = toks[0] || s;
  if (pick.length > 8) pick = pick.slice(0, 8);
  return pick;
}
function v2aApplySoonPick(data, today) {
  var items = (data && Array.isArray(data.items)) ? data.items : [];
  var up = null, rec = null;
  for (var i = 0; i < items.length; i++) {
    var it = items[i];
    if (!it) continue;
    var st = v2aApplyStatus(it, today);
    var sup = Number(it.total_supply) || 0;
    if (st.key === "upcoming" && st.dday != null) {
      if (!up || st.dday < up.dday || (st.dday === up.dday && sup > up.sup)) up = { dday: st.dday, sup: sup, item: it };
    } else if (st.key === "receiving") {
      var end = it.end_date || v2aApplyStartDate(it);
      var left = end ? v2aApplyDiffDays(end, today) : 0;
      if (!rec || left < rec.left || (left === rec.left && sup > rec.sup)) rec = { left: left, sup: sup, item: it };
    }
  }
  if (up) return { kind: "upcoming", dday: up.dday, item: up.item };
  if (rec) return { kind: "receiving", left: rec.left, item: rec.item };
  return null;
}
function v2aApplySoonLabel(p, short) {
  if (!p || !p.item) return "";
  if (p.kind === "upcoming") return short ? ("청약 D-" + p.dday) : ("청약 D-" + p.dday + (v2aApplyShortName(p.item.name) ? " " + v2aApplyShortName(p.item.name) : ""));
  return short ? "청약 접수중" : ("청약 접수중" + (v2aApplyShortName(p.item.name) ? " " + v2aApplyShortName(p.item.name) : ""));
}
function v2aApplySoonBoot() {
  var st = __v2aApplySoon;
  if (st.state === "ready") { try { v2aChgApplySync(); } catch (e0) {} return; }
  if (st.loading) return;
  // 청약 화면에서 이미 받아 둔 데이터가 있으면 그대로 쓴다(중복 요청 없음)
  if (__v2aApply.state === "ready" && __v2aApply.data) { st.data = __v2aApply.data; st.state = "ready"; try { v2aChgApplySync(); } catch (e1) {} return; }
  st.loading = true;
  var go = function() { try { v2aApplySoonFetch(); } catch (e2) { st.loading = false; st.state = "error"; } };
  try { setTimeout(go, 0); } catch (e3) { go(); }
}
function v2aApplySoonFetch() {
  var st = __v2aApplySoon;
  try {
    if (typeof fetch !== "function") throw new Error("no_fetch");
    fetch(V2A_APPLY_URL, { cache: "no-store" })
      .then(function(res) { if (!res || !res.ok) throw new Error("bad_status"); return res.json(); })
      .then(function(data) {
        if (!data || !Array.isArray(data.items)) throw new Error("bad_data");
        st.data = data; st.state = "ready"; st.loading = false;
        // 청약 화면을 아직 안 열었으면 받아 둔 데이터를 넘겨 준다 — 청약 캘린더는 다시 요청하지 않는다
        if (__v2aApply.state === "idle") { __v2aApply.data = data; __v2aApply.state = "ready"; }
        try { v2aChgApplySync(); } catch (eSync) {}
      })
      .catch(function() { st.loading = false; st.state = "error"; });
  } catch (e) { st.loading = false; st.state = "error"; }
}
function v2aChgApplyFirstSpan() {
  var chip = document.getElementById("v2aChgChip");
  if (!chip || !chip.children) return null;
  for (var i = 0; i < chip.children.length; i++) {
    var c = chip.children[i];
    if (c && c.className && String(c.className).indexOf("v2a-only-first") !== -1 && String(c.className).indexOf("v2a-tday-t") !== -1) return c;
  }
  return null;
}
function v2aChgApplyWrite(el, base, ap) {
  if (!el) return;
  if (!ap) { el.textContent = base; return; }
  el.innerHTML = base + '<span class="v2a-tday-sep">·</span><span class="v2a-tday-ap">' + v2aEsc(ap) + '</span>';
}
// 말줄임(…) 상태에서는 scrollWidth 가 실제 글자 폭을 알려 주지 않는다(크롬) — Range 로 그린 글자 폭을 잰다
function v2aChgTextWidth(el) {
  try {
    if (document.createRange) {
      var r = document.createRange();
      r.selectNodeContents(el);
      var rects = r.getClientRects(), minL = 1e9, maxR = -1e9;
      if (rects && rects.length) {
        for (var i = 0; i < rects.length; i++) {
          if (!rects[i].width) continue;
          if (rects[i].left < minL) minL = rects[i].left;
          if (rects[i].right > maxR) maxR = rects[i].right;
        }
        if (maxR > minL) return maxR - minL;
      }
    }
  } catch (eR) {}
  return el.scrollWidth || 0;
}
function v2aChgApplyFits(el) {
  if (!el.clientWidth) return true;   // 숨은 쪽(토글 반대편)은 재지 않는다
  return v2aChgTextWidth(el) <= el.clientWidth + 0.5;
}
function v2aChgApplyFit(el, base, apFull, apShort, apCount) {
  if (!el) return "";
  if (!apFull) { el.textContent = base; return ""; }
  v2aChgApplyWrite(el, base, apFull);
  if (!el.clientWidth) return apFull;
  if (!v2aChgApplyFits(el)) {
    v2aChgApplyWrite(el, base, apShort);
    if (!v2aChgApplyFits(el)) v2aChgApplyWrite(el, base, apCount);
    if (!v2aChgApplyFits(el)) { el.textContent = base; return ""; }
    return (apShort && el.innerHTML.indexOf(v2aEsc(apShort)) !== -1) ? apShort : apCount;
  }
  return apFull;
}
function v2aChgApplySync() {
  if (typeof document === "undefined" || !document.getElementById) return;
  // 보이는 쪽(저장 조건 재방문/미리 채움 ↔ 첫 방문)만 문구를 다시 쓴다 — 반대편은 그대로 둔다
  var returning = false;
  try {
    var cl = document.body && document.body.classList;
    returning = !!(cl && typeof cl.contains === "function" && (cl.contains("v2a-returning") || cl.contains("v2a-preset")));
  } catch (eCls) { returning = false; }
  var st = __v2aApplySoon;
  var p = (st && st.state === "ready") ? v2aApplySoonPick(st.data, v2aApplyTodayStr()) : null;
  var apFull = p ? v2aApplySoonLabel(p, false) : "";
  var apShort = p ? v2aApplySoonLabel(p, true) : "";
  var apCount = (p && st.data) ? ("청약 " + ((st.data.items && st.data.items.length) || 0) + "건") : "";
  if (returning) {
    var ret = document.getElementById("v2aChgRetTxt");
    if (ret) v2aChgApplyFit(ret, __v2aChgBaseRet || "어제 대비 변동 확인", apFull, apShort, apCount);
  } else {
    var first = v2aChgApplyFirstSpan();
    if (first) v2aChgApplyFit(first, "매일 08:30 시세 갱신", apFull, apShort, apCount);
  }
  var chip = document.getElementById("v2aChgChip");
  if (chip && chip.setAttribute) chip.setAttribute("aria-label", apFull ? ("오늘의 변동 보기 · " + apFull) : "오늘의 변동 보기");
  // 웹폰트가 늦게 적용되면 글자 폭이 달라진다 — 폰트 준비 뒤 한 번 더 맞추고, 폭이 바뀌어도 다시 맞춘다(1줄 유지)
  if (apFull && !v2aChgApplySync.__binds) {
    v2aChgApplySync.__binds = true;
    try { if (document.fonts && document.fonts.ready && document.fonts.ready.then) document.fonts.ready.then(function() { try { v2aChgApplySync(); } catch (eF) {} }); } catch (eF2) {}
    try { if (window && window.addEventListener) window.addEventListener("resize", function() { try { v2aChgApplySync(); } catch (eR) {} }); } catch (eR2) {}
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
  /* 내집 분석 04 [윗급지 보기] · 유입 링크(유튜브 프리셋·공유·세금)로 미리 채운 경우에만 상단 안내 1줄 */
  var notice = document.getElementById("v2aInputNotice");
  var lcIn = null;
  if (typeof v2aLandingCond === "function") { try { lcIn = v2aLandingCond(); } catch (eLcIn) { lcIn = null; } }
  if (notice) {
    var msg = (V2A_MH_VIEW && V2A_MH_VIEW.prefilled) ? String(V2A_MH_VIEW.prefillNote || "") : "";
    if (!msg && lcIn) msg = "현금 " + shortCashText(lcIn.cash) + " · " + shortIncomeText(lcIn.inc) + " 적용됨 — 아래에서 숫자를 바꾸면 바로 다시 계산돼요";
    notice.textContent = msg;
    notice.hidden = !msg;
  }
  // 기본 문구는 '가장 흔한 조건으로 미리 채워 뒀어요' — 유입 링크의 조건을 미리 채웠으면 그 조건이라고 밝힌다
  try {
    var leadP = document.querySelector ? document.querySelector("#v2aViewInput .v2a-inlead p") : null;
    if (leadP) leadP.textContent = lcIn ? (v2aLandingSourceLabel() + " 조건으로 미리 채워 뒀어요. 내 숫자 하나만 바꿔도 바로 판정돼요.") : "가장 흔한 조건으로 미리 채워 뒀어요. 내 숫자 하나만 바꿔도 바로 판정돼요.";
  } catch (eLead) {}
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
  // 유입 링크로 미리 채운 조건이 화면 기준이면 저장 조건으로 덮지 않는다
  try { if (typeof v2aLandingCond === "function" && v2aLandingCond()) return; } catch (eLc0) {}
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
  if (view !== "apply") v2aApplyCloseDetail();
  if (view !== prev) {
    if (view === "buy") { V2A_BUY_DETAIL = false; V2A_BUY_REGION = "ALL"; V2A_BUY_LIMIT = 20; }
    if (view === "survive") { V2A_SURVIVE_BAND = "ALL"; V2A_SURV_LIMIT = 20; }
    if (view === "search") { V2A_SEARCH_LIMIT = 20; }
    if (view === "changes") { V2A_CHG_FILTER = "ALL"; V2A_CHG_LIMIT = 20; }
    if (view === "news") { V2A_NEWS_CAT = "all"; }
    if (view === "apply") { v2aApplyReset(); }
    if (view === "myhomes") { V2A_MH_VIEW.trackOnce = false; }
    if (view === "input") v2aPrepareInput();
    if (view === "card") v2aPrepareCard();
    if (view !== "home" && view !== "rank" && view !== "myhomes" && !(view === "input" && V2A_MH_VIEW.prefilled)) v2aApplySavedForView();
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
  if (view === "signal" || view === "apply") { /* 66행: 전국 시·도 신호등 지도 · 2027-01-02 청약 캘린더 */ }
  else if (view !== "news" && ["buy", "survive", "input", "card", "search", "watch", "feedback", "rank", "myhomes"].indexOf(view) === -1 && view !== "changes") view = "home";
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
  // 저장을 마치면 유입 랜딩(미리 채운 조건) 상태를 끝낸다 — 저장한 내 조건의 재방문 대시보드로 돌아간다
  try { if (ok && typeof v2aLandingConsume === "function") v2aLandingConsume(); } catch (e3) {}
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
      document.body.classList.remove("v2a-preset");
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
  // 조건 쿼리·유입 랜딩이어도 V2-A 홈이 떴으면 구버전 결과로 자동 스크롤·포커스하지 않는다
  try { if (typeof landingFocusPending !== "undefined") landingFocusPending = false; } catch (eLF) {}
  v2aSetView("home", { noScroll: true });
  v2aResetScroll();
  v2aInitUpdateChip();
  v2aRender();
  // 66행: 홈 1줄 신호등 바 — 빌드 스냅샷으로 먼저 그리고, 19호기 공개 JSON을 실시간으로 다시 받아 덮어쓴다
  try { v2aSignalBoot(); } catch (e) {}
  // 45행+: 오늘의 변동 바 임박 청약(D-day) — applyhome.json 을 부트 다음 틱에 받아 온다
  try { v2aApplySoonBoot(); } catch (eSoonBoot) {}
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
    if (typeof trackShareClick === "function") trackShareClick("condition", "copy_link");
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
  try { if (typeof v2aMigSyncHint === "function") v2aMigSyncHint(); } catch (eMig) {}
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
  var out = { condition: null, savedSnapshot: null, watchlist: [], imjang: null, myHomes: [], myHomesAt: "" };
  try { var f = JSON.parse(localStorage.getItem("jikno_filter_state") || "null"); if (f && typeof f === "object" && !Array.isArray(f)) out.condition = f; } catch (e) {}
  try { var sc = JSON.parse(localStorage.getItem("jikno_saved_condition") || "null"); if (sc && typeof sc === "object" && sc.cond && sc.items) out.savedSnapshot = sc; } catch (e) {}
  try { var w = JSON.parse(localStorage.getItem("jikno_favs") || "[]"); if (Array.isArray(w)) out.watchlist = w.map(function(x) { return String(x); }).slice(0, 200); } catch (e) {}
  try { var ij = JSON.parse(localStorage.getItem("naejipcut_imjang_v1") || "null"); if (ij && typeof ij === "object" && !Array.isArray(ij)) out.imjang = ij; } catch (e) {}
  try { var mh = v2aMhLoad(); out.myHomes = (mh && mh.homes) ? mh.homes : []; out.myHomesAt = String(mh.myHomesAt || ""); } catch (eMh) { out.myHomes = []; out.myHomesAt = ""; }
  return out;
}
// 내집 목록 병합 — 로그인 백업의 내집 목록은 '마지막으로 바뀐 시각(myHomesAt)'이 더 늦은 쪽이 이긴다(삭제가 합집합으로 되살아나지 않게).
// preferRemote(수동 '불러오기')면 서버 값을 쓰고, 시각 정보가 없는 옛 데이터만 예전처럼 합집합.
// 반환: { homes: [...], at: "ISO" }
function v2aAuthMergeMyHomes(localList, remoteList, preferRemote, localAt, remoteAt) {
  var l = Array.isArray(localList) ? localList : [];
  var r = Array.isArray(remoteList) ? remoteList : [];
  localAt = String(localAt || ""); remoteAt = String(remoteAt || "");
  function cleaned(arr) {
    var out = [], seen = {};
    for (var i = 0; i < arr.length && out.length < V2A_MH_MAX; i++) {
      var h = arr[i]; if (!h || typeof h !== "object") continue;
      var key = v2aMhKeyOf(h.cid, h.area);
      if (!h.cid || !(Number(h.area) > 0) || seen[key]) continue;
      seen[key] = 1; out.push(h);
    }
    return out;
  }
  var la = Date.parse(localAt) || 0, ra = Date.parse(remoteAt) || 0;
  if (preferRemote && (remoteAt || r.length)) return { homes: cleaned(r), at: remoteAt || localAt };
  if (la && ra && la !== ra) return la > ra ? { homes: cleaned(l), at: localAt } : { homes: cleaned(r), at: remoteAt };
  if (la && !ra) return { homes: cleaned(l), at: localAt };
  // 시각 정보가 없는 옛 백업: 단지|평형 키 기준 합집합(이 기기 먼저)
  return { homes: cleaned(l.concat(r)), at: localAt || remoteAt || "" };
}
function v2aAuthHasLocal(d) {
  if (!d) return false;
  if (d.condition || d.savedSnapshot) return true;
  if (d.watchlist && d.watchlist.length) return true;
  if (d.imjang && typeof d.imjang === "object" && Object.keys(d.imjang).length) return true;
  if (d.myHomes && d.myHomes.length) return true;
  if (d.myHomesAt) return true;  // 내집을 전부 빼서 빈 목록이 돼도 그 사실을 서버에 올려야 한다
  return false;
}
// 서버 백업과 이 기기 데이터 병합. preferRemote(수동 불러오기)면 저장 조각은 서버 것을 우선하고,
// 그 밖에는 savedAt 이 더 최근인 쪽을 쓴다. 관심 단지·임장 기록은 단지별 합집합(이 기기 우선).
function v2aAuthMerge(local, remote, preferRemote) {
  remote = remote || {};
  local = local || { condition: null, savedSnapshot: null, watchlist: [], imjang: null, myHomes: [] };
  var out = { condition: local.condition, savedSnapshot: local.savedSnapshot, watchlist: (local.watchlist || []).slice(), imjang: local.imjang, myHomes: (local.myHomes || []).slice(), myHomesAt: String(local.myHomesAt || "") };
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
  var mhMerged = v2aAuthMergeMyHomes(local.myHomes, remote.myHomes, !!preferRemote, local.myHomesAt, remote.myHomesAt);
  out.myHomes = mhMerged.homes;
  out.myHomesAt = mhMerged.at;
  return out;
}
function v2aAuthApplyLocal(merged) {
  if (!merged) return;
  try { if (merged.savedSnapshot) localStorage.setItem("jikno_saved_condition", JSON.stringify(merged.savedSnapshot)); } catch (e) {}
  try { if (merged.condition) localStorage.setItem("jikno_filter_state", JSON.stringify(merged.condition)); } catch (e) {}
  try { localStorage.setItem("jikno_favs", JSON.stringify(merged.watchlist || [])); } catch (e) {}
  try { if (merged.imjang) localStorage.setItem("naejipcut_imjang_v1", JSON.stringify(merged.imjang)); } catch (e) {}
  try {
    if (Array.isArray(merged.myHomes)) {
      var curMh = v2aMhLoad();
      v2aMhStore({ v: 1, costPct: curMh.costPct, homes: merged.myHomes, myHomesAt: merged.myHomesAt || curMh.myHomesAt || "" });
    }
  } catch (eMh) {}
  try { __savedCondLoaded = false; } catch (e) {}
  try { __cmpCache = { savedRef: null, rowsRef: null, key: "", result: null }; } catch (e) {}
  try { if (merged.condition && typeof applyCondToCurrent === "function") applyCondToCurrent(merged.condition); } catch (e) {}
  try { if (typeof updateFavBadge === "function") updateFavBadge(); } catch (e) {}
  try { if (V2A_ON) v2aRender(); } catch (e) {}
  try { if (V2A_ON && V2A_VIEW === "watch") v2aRenderView("watch"); } catch (e) {}
  try { if (V2A_ON && V2A_VIEW === "changes") v2aRenderView("changes"); } catch (e) {}
  try { if (typeof v2aMhRenderHomeCard === "function") v2aMhRenderHomeCard(); } catch (eMh2) {}
  try { if (V2A_ON && V2A_VIEW === "myhomes") v2aMhRender(); } catch (eMh3) {}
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
var V2A_RANK_BASE = "https://naejipcut.kr/";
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
function v2aRankShareUrl(cid) { return V2A_RANK_BASE + "?rank=" + encodeURIComponent(String(cid)) + (V2A_RANK_EX_PRE ? "&ex_pre=1" : "") + "&utm_source=share&utm_campaign=rank_card"; }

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
    v2aMhRankSaveHtml(R) +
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
  v2aMhRankEnsureType(R);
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
    if (typeof trackShareClick === "function") trackShareClick("rank_card", "save_image");
    v2aRankTrack("rank_card_save", { cid: R.cid, region: String(R.group || "").toLowerCase(), from: V2A_RANK_FROM || "home" });
    try { showAppToast("내집 순위 카드를 저장했어요"); } catch (e1) {}
  } catch (err) {
    try { showAppToast("이미지를 저장하지 못했어요. 잠시 후 다시 시도해 주세요"); } catch (e2) {}
  }
}
function v2aRankShareText(R, link) {
  return R.name + " · " + (R.sgg || "") + " " + R.gu.n.toLocaleString() + "개 단지 중 " + R.gu.rank.toLocaleString() + "위 (상위 " + v2aRankPctText(R.gu.rank, R.gu.n) + (R.exPre ? " · 분양권 제외" : "") + ")\n" +
    "전국 " + R.nat.n.toLocaleString() + "개 단지 중 " + R.nat.rank.toLocaleString() + "위 · 내집컷 내집 순위\n" +
    ((typeof FLEX_CARD_TAGLINE !== "undefined" && FLEX_CARD_TAGLINE) ? (FLEX_CARD_TAGLINE + "\n") : "") + link;
}
function v2aRankShareLink() {
  try {
    var R = v2aRankCurrent();
    if (!R) return;
    var link = v2aRankShareUrl(R.cid);
    var text = v2aRankShareText(R, link);
    var base = { cid: R.cid, region: String(R.group || "").toLowerCase(), from: V2A_RANK_FROM || "home" };
    if (typeof trackShareClick === "function") trackShareClick("rank_card", "share_link");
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
  var l2Right = "naejipcut · naejipcut.kr";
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

/* ── [내집 등록·분석] 저장한 내 집(다주택·평형 선택) — 첫 화면 '내 집' 요약 카드 · 내집 분석 전용 화면(myhomes) ──
   - 저장: 이 기기 localStorage(naejipcut_my_homes_v1). 로그인 상태면 /api/me/sync 백업(v2aAuth*)에 myHomes 배열로 함께 실린다.
   - 숫자는 전부 실데이터(ROWS · FULL_ROWS)에서만 계산한다 — 없으면 '-'(지어내지 않음).
   - 분석 5블록: ① 자산 합계(매매 시세 합·실거래 합·남은 주담대·순자산) ② 등수·KB vs 실거래 괴리율 ③ 같은 구 1위 격차·전세가율
     ④ 갈아타기 실가용 현금 계산기(내 조건 현금 프리필 이동 + 모두이사 배너 재사용) ⑤ 보유 성적표(간단 입력 → 상승률·CAGR·세전 차익). */
var V2A_MH_KEY = "naejipcut_my_homes_v1";
var V2A_MH_MAX = 12;
var V2A_MH_COST_PCT = 1.5;
var V2A_MH_ALL_KEY = "__all__";
var V2A_MH_PY_M2 = 3.3058;
var V2A_MH_VIEW = { from: "home", calcKey: "", oneKey: "", trackOnce: false, prefilled: false, prefillNote: "" };
var __v2aMhLeaders = { rowsRef: null, exPre: null, map: null };
var V2A_RANK_SAVE_AREA = 0;
var V2A_RANK_SAVE_CID = "";

function v2aMhTrack(ev, props) {
  try { if (typeof window !== "undefined" && typeof window.radarTrack === "function") window.radarTrack(ev, props || {}); } catch (e) {}
}
function v2aMhBucket(v) {
  v = Number(v) || 0;
  if (v < 10000) return "lt1eok";
  if (v < 30000) return "1to3eok";
  if (v < 50000) return "3to5eok";
  return "gte5eok";
}
function v2aMhNum(v, min, max) {
  v = Number(v);
  if (!isFinite(v)) return 0;
  if (v < min) return min;
  if (v > max) return max;
  return v;
}
function v2aMhAreaRound(a) { return Math.round(Number(a || 0) * 10) / 10; }
function v2aMhKeyOf(cid, area) { return String(cid == null ? "" : cid) + "|" + v2aMhAreaRound(area).toFixed(1); }
function v2aMhAreaLabel(a) {
  var v = v2aMhAreaRound(a);
  return (Math.round(v) === v ? String(Math.round(v)) : v.toFixed(1)) + "㎡";
}
function v2aMhEok(v, short) {
  v = Math.round(Number(v) || 0);
  var sign = v < 0 ? "-" : "";
  var a = Math.abs(v);
  if (a <= 0) return "0원";
  var e = Math.floor(a / 10000), r = a % 10000;
  var body = (e > 0 && r > 0) ? (e + "억 " + r.toLocaleString() + "만") : (e > 0 ? (e + "억") : (r.toLocaleString() + "만"));
  return sign + body + (short ? "" : " 원");
}
function v2aMhSignedPct(v) {
  if (v === null || v === undefined || !isFinite(v)) return "-";
  var r = Math.round(v * 10) / 10;
  var a = Math.abs(r);
  return (r > 0 ? "+" : (r < 0 ? "-" : "")) + (a % 1 === 0 ? String(a) : a.toFixed(1)) + "%";
}
function v2aMhSignedEok(v) {
  v = Math.round(Number(v) || 0);
  if (v === 0) return "0원";
  return (v > 0 ? "+" : "-") + v2aMhEok(Math.abs(v), false);
}
function v2aMhSignedEokShort(v) {
  v = Math.round(Number(v) || 0);
  if (v === 0) return "0원";
  return (v > 0 ? "+" : "-") + v2aMhEok(Math.abs(v), true);
}
function v2aMhSignedMan(v) {
  v = Math.round(Number(v) || 0);
  var s = v > 0 ? "+" : (v < 0 ? "-" : "");
  var a = Math.abs(v);
  if (a === 0) return "0만";
  if (a >= 10000) { var e = Math.floor(a / 10000), r = a % 10000; return s + e + "억" + (r > 0 ? " " + r.toLocaleString() + "만" : ""); }
  return s + a.toLocaleString() + "만";
}

/* ── 저장(정규화 · 로드 · 세이브) — 깨진 저장값이 앱을 막지 않게 화이트리스트로만 읽는다 ── */
function v2aMhNormalize(raw) {
  var out = { v: 1, costPct: V2A_MH_COST_PCT, homes: [], myHomesAt: "" };
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) return out;
  if (raw.costPct !== undefined && raw.costPct !== null && isFinite(Number(raw.costPct))) out.costPct = Math.round(v2aMhNum(raw.costPct, 0, 10) * 100) / 100;
  /* 내집 목록이 마지막으로 바뀐 시각(추가·삭제·평형 변경·입력 저장) — 로그인 백업 병합 때 '더 최근에 바뀐 쪽'을 이긴다(삭제가 다시 살아나지 않게) */
  if (typeof raw.myHomesAt === "string") out.myHomesAt = raw.myHomesAt.slice(0, 40);
  var arr = Array.isArray(raw.homes) ? raw.homes : [];
  var seen = {};
  for (var i = 0; i < arr.length && out.homes.length < V2A_MH_MAX; i++) {
    var h = arr[i];
    if (!h || typeof h !== "object" || Array.isArray(h)) continue;
    var cid = String(h.cid == null ? "" : h.cid).trim().slice(0, 90);
    var area = v2aMhNum(h.area, 0, 1000);
    if (!cid || !(area > 0)) continue;
    var key = v2aMhKeyOf(cid, area);
    if (seen[key]) continue;
    seen[key] = 1;
    var by = Math.round(v2aMhNum(h.buyYear, 0, 2100));
    if (by > 0 && (by < 1980 || by > 2100)) by = 0;
    out.homes.push({
      cid: cid, area: v2aMhAreaRound(area),
      name: String(h.name == null ? "" : h.name).slice(0, 80),
      sgg: String(h.sgg == null ? "" : h.sgg).slice(0, 40),
      emd: String(h.emd == null ? "" : h.emd).slice(0, 40),
      sale: Math.round(v2aMhNum(h.sale, 0, 1000000000)),
      loan: Math.round(v2aMhNum(h.loan, 0, 1000000000)),
      ask: Math.round(v2aMhNum(h.ask, 0, 1000000000)),
      buyPrice: Math.round(v2aMhNum(h.buyPrice, 0, 1000000000)),
      buyYear: by,
      addedAt: String(h.addedAt == null ? "" : h.addedAt).slice(0, 40)
    });
  }
  return out;
}
function v2aMhLoad() {
  var raw = null;
  try { raw = JSON.parse(localStorage.getItem(V2A_MH_KEY) || "null"); } catch (e) { raw = null; }
  return v2aMhNormalize(raw);
}
function v2aMhStore(data) {
  var norm = v2aMhNormalize(data);
  try { localStorage.setItem(V2A_MH_KEY, JSON.stringify(norm)); } catch (e) {}
  return norm;
}
function v2aMhCount() { return v2aMhLoad().homes.length; }
function v2aMhTouch(data) { try { data.myHomesAt = new Date().toISOString(); } catch (e) {} return data; }

/* ── 실데이터 조회: 단지 행 · 매매 시세가 있는 타입 목록 · 구 1위 ── */
function v2aMhRow(cid) {
  cid = String(cid == null ? "" : cid);
  if (typeof ROW_MAP !== "undefined" && ROW_MAP && ROW_MAP.get) { var d = ROW_MAP.get(cid); if (d) return d; }
  if (typeof ROWS !== "undefined" && ROWS) {
    for (var i = 0; i < ROWS.length; i++) { if (ROWS[i] && String(ROWS[i][0]) === cid) return ROWS[i]; }
  }
  return null;
}
function v2aMhPricedTypes(row) {
  var out = [];
  if (!row) return out;
  var ts = row[28];
  if (ts && ts.length) {
    for (var i = 0; i < ts.length; i++) {
      var t = ts[i]; if (!t) continue;
      var a = Number(t[0]) || 0, sv = Number(t[2]) || 0;
      if (a > 0 && sv > 0) out.push({ area: a, pyeong: Number(t[1]) || 0, sale: sv, lease: Number(t[3]) || 0, dealDate: String(t[4] || ""), dealAmt: Number(t[5]) || 0 });
    }
  }
  if (!out.length) {
    var ra = Number(row[25]) || 0, rp = Number(row[6]) || 0;
    if (ra > 0 && rp > 0) out.push({ area: ra, pyeong: 0, sale: rp, lease: Number(row[7]) || 0, dealDate: String(row[23] || ""), dealAmt: Number(row[24]) || 0 });
  }
  return out;
}
function v2aMhFindType(types, area) {
  if (!types || !types.length) return null;
  var best = null, bd = Infinity;
  area = Number(area) || 0;
  for (var i = 0; i < types.length; i++) {
    var df = Math.abs(types[i].area - area);
    if (df < bd) { bd = df; best = types[i]; }
  }
  return (best && bd <= 0.3) ? best : null;
}
function v2aMhDefaultArea(row) {
  if (!row) return 0;
  var types = v2aMhPricedTypes(row);
  if (!types.length) return Number(row[25]) || 0;
  var rep = Number(row[25]) || 0;
  if (rep > 0) { var hit = v2aMhFindType(types, rep); if (hit) return hit.area; }
  return types[0].area;
}
function v2aMhGuLeaders() {
  var full = (typeof ROWS !== "undefined" && ROWS) ? ROWS : null;
  if (!full) return {};
  var ex = !!V2A_RANK_EX_PRE;
  if (__v2aMhLeaders.rowsRef === full && __v2aMhLeaders.exPre === ex && __v2aMhLeaders.map) return __v2aMhLeaders.map;
  var map = {};
  for (var i = 0; i < full.length; i++) {
    var r = full[i]; if (!r) continue;
    var p = v2aRankUnitPyeong(r); if (!(p > 0)) continue;
    if (ex && v2aRankIsPresale(r)) continue;
    var sgg = String(r[2] || ""), grp = String(r[1] || "");
    // 시·군·구 이름만으로 묶으면 다른 시·도의 같은 이름(부산 동구 vs 대전·광주 동구)이 섞이므로 group|sgg 로 묶는다
    var lk = grp + "|" + sgg;
    var cur = map[lk];
    if (!cur || p > cur.unitPy + 1e-6) map[lk] = { name: String(r[4] || ""), unitPy: p, cid: String(r[0]), sgg: sgg, grp: grp };
  }
  __v2aMhLeaders = { rowsRef: full, exPre: ex, map: map };
  return map;
}
function v2aMhYearsSince(year) {
  year = Number(year) || 0;
  if (!(year >= 1980 && year <= 2100)) return 0;
  var now = new Date();
  var start = new Date(year, 0, 1);
  var y = (now.getTime() - start.getTime()) / (365.25 * 86400000);
  if (!(y > 0)) y = 0;
  return y;
}

/* ── 내 집 한 채 계산 — 저장된 평형(area) 기준 시세·실거래·순위·격차·전세가율·현금·성과 ── */
function v2aMhComputeHome(home, data, leaders) {
  var row = v2aMhRow(home.cid);
  var types = v2aMhPricedTypes(row);
  var type = v2aMhFindType(types, home.area);
  var name = row ? String(row[4] || "") : String(home.name || "");
  var sgg = row ? String(row[2] || "") : String(home.sgg || "");
  var emd = row ? String(row[3] || "") : String(home.emd || "");
  var grp = row ? String(row[1] || "") : "";
  var sale = type ? type.sale : (row ? (Number(row[6]) || 0) : (home.sale || 0));
  if (!(sale > 0)) sale = home.sale || 0;
  var lease = type ? (type.lease || 0) : 0;
  var dealAmt = 0, dealDate = "";
  if (type && type.dealAmt > 0) { dealAmt = type.dealAmt; dealDate = type.dealDate || ""; }
  else if (row && Number(row[24]) > 0 && Math.abs((Number(row[25]) || 0) - home.area) <= 5) { dealAmt = Number(row[24]); dealDate = String(row[23] || ""); }
  var unitPy = (type && type.area > 0 && sale > 0) ? (sale / type.area * V2A_MH_PY_M2) : 0;
  var avgPy = row ? v2aRankUnitPyeong(row) : 0;
  var gapPct = (dealAmt > 0 && sale > 0) ? ((sale - dealAmt) / dealAmt * 100) : null;
  var jRatio = (lease > 0 && sale > 0) ? (lease / sale * 100) : ((row && Number(row[8]) > 0) ? Number(row[8]) : 0);
  var R = null;
  try { R = v2aRankCompute(home.cid); } catch (e0) { R = null; }
  var top = (leaders && grp && sgg) ? leaders[grp + "|" + sgg] : null;
  var gapPy = (top && avgPy > 0) ? (avgPy - top.unitPy) : null;
  var topRatio = (top && top.unitPy > 0 && avgPy > 0) ? (avgPy / top.unitPy * 100) : null;
  var ask = home.ask > 0 ? home.ask : sale;
  var loan = home.loan > 0 ? home.loan : 0;
  var costPct = data.costPct;
  var cost = ask * costPct / 100;
  var cash = ask - loan - cost;
  var buyPrice = home.buyPrice > 0 ? home.buyPrice : 0;
  var buyYear = home.buyYear > 0 ? home.buyYear : 0;
  var gain = (buyPrice > 0 && ask > 0) ? (ask - buyPrice) : null;
  var retPct = (gain !== null && buyPrice > 0) ? (gain / buyPrice * 100) : null;
  var years = buyYear > 0 ? v2aMhYearsSince(buyYear) : 0;
  var cagr = (gain !== null && buyPrice > 0 && ask > 0 && years >= 0.2) ? ((Math.pow(ask / buyPrice, 1 / years) - 1) * 100) : null;
  return { home: home, key: v2aMhKeyOf(home.cid, home.area), row: row, types: types, type: type, name: name, sgg: sgg, emd: emd,
    area: home.area, sale: sale, lease: lease, dealAmt: dealAmt, dealDate: dealDate, unitPy: unitPy, avgPy: avgPy,
    gapPct: gapPct, jRatio: jRatio, R: R, top: top, gapPy: gapPy, topRatio: topRatio, ask: ask, loan: loan, costPct: costPct,
    cost: cost, cash: cash, buyPrice: buyPrice, buyYear: buyYear, gain: gain, retPct: retPct, years: years, cagr: cagr };
}

/* ── 전체 합산 모드 — 저장된 내 집이 2채 이상일 때 매도가·주담대를 모두 더해 'N채 합산 실가용 현금'을 계산한다 ── */
function v2aMhComputeAll(list, data) {
  var totalAsk = 0, totalLoan = 0, parts = [];
  for (var i = 0; i < list.length; i++) {
    totalAsk += list[i].ask;
    totalLoan += list[i].loan;
    parts.push({ name: list[i].name, ask: list[i].ask, loan: list[i].loan, key: list[i].key, area: list[i].area });
  }
  var costPct = data.costPct;
  var cost = totalAsk * costPct / 100;
  return { n: list.length, parts: parts, ask: totalAsk, loan: totalLoan, costPct: costPct, cost: cost, cash: totalAsk - totalLoan - cost };
}
/* 04 계산기 선택 — 2채 이상이면 기본은 전체 합산(V2A_MH_ALL_KEY), 1채면 그 집 하나 */
function v2aMhCalcPick(list, data) {
  var selKey = V2A_MH_VIEW.calcKey || "";
  if (list.length > 1) {
    if (!selKey || selKey === V2A_MH_ALL_KEY) return { mode: "all", key: V2A_MH_ALL_KEY, all: v2aMhComputeAll(list, data) };
    for (var i = 0; i < list.length; i++) { if (list[i].key === selKey) return { mode: "one", key: selKey, c: list[i] }; }
    return { mode: "all", key: V2A_MH_ALL_KEY, all: v2aMhComputeAll(list, data) };
  }
  return { mode: "one", key: list[0].key, c: list[0] };
}

/* ── 첫 화면: 저장된 내 집이 1채 이상이면 [내집 순위] 티켓 자리를 '내 집' 요약 미니 티켓으로 바꾼다 ── */
function v2aMhRenderHomeCard() {
  var card = document.getElementById("v2aMyHomesCard");
  var entry = document.getElementById("v2aRankEntry");
  if (!card || !entry) return;
  var data = v2aMhLoad();
  var n = data.homes.length;
  if (!n) { card.hidden = true; entry.hidden = false; return; }
  var leaders = v2aMhGuLeaders();
  var totalSale = 0, rep = null;
  for (var i = 0; i < n; i++) {
    var c = v2aMhComputeHome(data.homes[i], data, leaders);
    if (c.sale > 0) totalSale += c.sale;
    if (!rep) rep = c;
  }
  var l1 = document.getElementById("v2aMhCardLine1");
  var l2 = document.getElementById("v2aMhCardLine2");
  if (l1) l1.textContent = "내 집 " + n + "채 · " + v2aMhEok(totalSale, true);
  var loc = "";
  if (rep) {
    var sgg = rep.sgg || (rep.R && rep.R.sgg) || "";
    if (rep.R && rep.R.gu && rep.R.gu.n > 0) loc = (sgg ? sgg + " " : "") + "상위 " + v2aRankPctText(rep.R.gu.rank, rep.R.gu.n);
    else if (sgg) loc = sgg;
  }
  if (l2) l2.textContent = (loc ? loc + " · " : "") + "탭해서 분석 →";
  card.hidden = false;
  entry.hidden = true;
}
function v2aOpenMyHomes(from) {
  V2A_MH_VIEW.from = (from === "rank" || from === "sheet") ? from : "home";
  try { v2aRankEnsureOn(); } catch (e) {}
  v2aOpenView("myhomes");
}

/* ── 저장/변경 핸들러 ── */
function v2aMhAddHome(cid, area, opts) {
  cid = String(cid == null ? "" : cid);
  area = v2aMhAreaRound(area);
  if (!cid || !(area > 0)) return null;
  var row = v2aMhRow(cid);
  var types = v2aMhPricedTypes(row);
  var tp = v2aMhFindType(types, area) || (types.length ? types[0] : null);
  if (tp) area = v2aMhAreaRound(tp.area);
  var data = v2aMhLoad();
  var key = v2aMhKeyOf(cid, area);
  for (var i = 0; i < data.homes.length; i++) {
    if (v2aMhKeyOf(data.homes[i].cid, data.homes[i].area) === key) {
      try { if (typeof showAppToast === "function") showAppToast("이미 내집에 저장된 평형이에요"); } catch (e0) {}
      return { home: data.homes[i], added: false };
    }
  }
  if (data.homes.length >= V2A_MH_MAX) {
    try { if (typeof showAppToast === "function") showAppToast("내집은 최대 " + V2A_MH_MAX + "채까지 저장할 수 있어요"); } catch (e1) {}
    return null;
  }
  var home = {
    cid: cid, area: area,
    name: row ? String(row[4] || "") : "", sgg: row ? String(row[2] || "") : "", emd: row ? String(row[3] || "") : "",
    sale: tp ? Math.round(tp.sale) : (row ? Math.round(Number(row[6]) || 0) : 0),
    loan: 0, ask: 0, buyPrice: 0, buyYear: 0, addedAt: new Date().toISOString()
  };
  data.homes.push(home);
  v2aMhTouch(data);
  data = v2aMhStore(data);
  var saved = data.homes[data.homes.length - 1];
  var from = (opts && opts.from) || "rank";
  v2aMhTrack("myhome_save", { from: from, count: String(data.homes.length), type: String(Math.round(area)) });
  try { if (typeof showAppToast === "function") showAppToast("내집에 저장했어요 · 첫 화면 [내 집] 카드에 바로 반영돼요"); } catch (e2) {}
  try { v2aMhRenderHomeCard(); } catch (e3) {}
  try { v2aMhAutoPush(); } catch (e4) {}
  return { home: saved, added: true };
}
function v2aMhRemove(el) {
  var key = el ? (el.getAttribute("data-mh-key") || "") : "";
  if (!key) return;
  var data = v2aMhLoad();
  var before = data.homes.length;
  var kept = [];
  for (var i = 0; i < data.homes.length; i++) { if (v2aMhKeyOf(data.homes[i].cid, data.homes[i].area) !== key) kept.push(data.homes[i]); }
  if (kept.length === before) return;
  data.homes = kept;
  v2aMhTouch(data);
  v2aMhStore(data);
  if (V2A_MH_VIEW.calcKey === key) V2A_MH_VIEW.calcKey = "";
  v2aMhRender();
  try { v2aMhRenderHomeCard(); } catch (e1) {}
  try { if (typeof showAppToast === "function") showAppToast("내집에서 뺐어요"); } catch (e2) {}
  try { v2aMhAutoPush(); } catch (e3) {}
}
function v2aMhPickType(el) {
  if (!el) return;
  var key = el.getAttribute("data-mh-key") || "";
  var area = Number(el.getAttribute("data-mh-area") || 0);
  if (!(area > 0)) return;
  var data = v2aMhLoad();
  var newKey = "";
  for (var i = 0; i < data.homes.length; i++) {
    var h = data.homes[i];
    if (v2aMhKeyOf(h.cid, h.area) !== key) continue;
    var nk = v2aMhKeyOf(h.cid, area);
    var dup = false;
    for (var j = 0; j < data.homes.length; j++) { if (j !== i && v2aMhKeyOf(data.homes[j].cid, data.homes[j].area) === nk) dup = true; }
    if (dup) data.homes.splice(i, 1);
    else {
      h.area = v2aMhAreaRound(area);
      var tp = v2aMhFindType(v2aMhPricedTypes(v2aMhRow(h.cid)), area);
      if (tp) h.sale = Math.round(tp.sale);
    }
    newKey = nk;
    break;
  }
  v2aMhTouch(data);
  v2aMhStore(data);
  if (newKey && V2A_MH_VIEW.calcKey === key) V2A_MH_VIEW.calcKey = newKey;
  v2aMhRender();
  try { v2aMhRenderHomeCard(); } catch (e1) {}
  try { v2aMhAutoPush(); } catch (e2) {}
}
function v2aMhSelectCalc(el) {
  if (!el) return;
  var key = el.getAttribute("data-mh-key") || el.value || "";
  if (!key || key === V2A_MH_ALL_KEY) return;
  V2A_MH_VIEW.calcKey = key;
  V2A_MH_VIEW.oneKey = key;
  v2aMhRender();
}
/* 04 상단 2등분 탭 — 전체 합산(__all__) ↔ 집별 계산(1채 선택) */
function v2aMhSelectTab(el) {
  var tab = el ? (el.getAttribute("data-mh-tab") || "") : "";
  if (tab === "all") {
    if (V2A_MH_VIEW.calcKey === V2A_MH_ALL_KEY) return;
    V2A_MH_VIEW.calcKey = V2A_MH_ALL_KEY;
    v2aMhRender();
    return;
  }
  if (tab !== "one") return;
  var data = v2aMhLoad();
  if (!data.homes.length) return;
  var key = V2A_MH_VIEW.calcKey || "";
  var valid = false;
  var i;
  for (i = 0; i < data.homes.length; i++) {
    if (v2aMhKeyOf(data.homes[i].cid, data.homes[i].area) === key) { valid = true; break; }
  }
  if (!valid) {
    var pick = V2A_MH_VIEW.oneKey || "";
    for (i = 0; i < data.homes.length; i++) {
      if (v2aMhKeyOf(data.homes[i].cid, data.homes[i].area) === pick) { valid = true; break; }
    }
    if (valid) key = pick;
  }
  if (!valid) key = v2aMhKeyOf(data.homes[0].cid, data.homes[0].area);
  if (V2A_MH_VIEW.calcKey === key) return;
  V2A_MH_VIEW.calcKey = key;
  V2A_MH_VIEW.oneKey = key;
  v2aMhRender();
}
/* 매도 전제 주택 수 — 앱 주택 수 옵션은 data-h 1(무주택·1주택)~4(4주택+) 네 단계라
   무주택과 1주택은 같은 1에 매핑하고, 남은 집 수가 2채 이상이면 그 수(최대 4)로 맞춘다. */
function v2aMhSoldState(total, isAll) {
  var sold = isAll ? total : 1;
  var rem = Math.max(0, total - sold);
  var houses = rem <= 1 ? 1 : Math.min(4, rem);
  var label = rem <= 0 ? "무주택" : (rem === 1 ? "1주택" : (rem >= 4 ? "4주택+" : rem + "주택"));
  return { sold: sold, rem: rem, houses: houses, label: label };
}
/* 입력값을 저장 데이터에 반영(화이트리스트 필드만) — v2aMhField(자동 저장)와 v2aMhSaveAll([저장하기])이 같이 쓴다 */
function v2aMhApplyField(data, key, field, value) {
  var raw = String(value == null ? "" : value).replace(/[^0-9.]/g, "");
  var v = Number(raw);
  if (!isFinite(v) || v < 0) v = 0;
  if (field === "costPct") {
    if (v > 10) v = 10;
    data.costPct = Math.round(v * 100) / 100;
    return true;
  }
  if (field === "buyYear") { v = Math.round(v); if (v > 0 && (v < 1980 || v > 2100)) v = 0; }
  else v = Math.round(v);
  if (field !== "loan" && field !== "ask" && field !== "buyPrice" && field !== "buyYear") return false;
  for (var i = 0; i < data.homes.length; i++) {
    if (v2aMhKeyOf(data.homes[i].cid, data.homes[i].area) === key) { data.homes[i][field] = v; return true; }
  }
  return false;
}
/* 입력칸 변경(blur) — 저장 즉시 반영하되 화면은 전체 재렌더 대신 숫자만 제자리에서 바꾼다.
   전체 innerHTML 재렌더를 하면 '입력칸에 포커스가 있는 상태에서 누른 버튼(×·저장하기 등)'이 클릭 직전에 사라져 첫 탭이 먹지 않는다(모바일 삭제 안 됨의 원인). */
function v2aMhField(el) {
  if (!el) return;
  var key = el.getAttribute("data-mh-key") || "";
  var field = el.getAttribute("data-mh-field") || "";
  var data = v2aMhLoad();
  if (!v2aMhApplyField(data, key, field, el.value)) return;
  v2aMhTouch(data);
  v2aMhStore(data);
  var host = document.getElementById("mhBody");
  if (host && host.querySelectorAll) { var dn = host.querySelectorAll(".mh-save-done"); for (var i = 0; i < dn.length; i++) dn[i].textContent = ""; }
  v2aMhPatch();
  try { v2aMhRenderHomeCard(); } catch (e1) {}
  try { v2aMhAutoPush(); } catch (e2) {}
}
/* 모바일 키보드 Enter(완료) — 칸을 닫고 [저장하기]와 같은 확정 저장 */
function v2aMhInputKey(ev, el) {
  if (!ev || (ev.key !== "Enter" && ev.keyCode !== 13)) return;
  try { ev.preventDefault(); } catch (e1) {}
  try { if (el && el.blur) el.blur(); } catch (e2) {}
  v2aMhSaveAll(el);
}
/* [저장하기] — 지금 화면의 모든 입력값을 그대로 저장하고 저장됐다고 알려준다 */
function v2aMhSaveAll(btn) {
  var host = document.getElementById("mhBody");
  var data = v2aMhLoad();
  if (host && host.querySelectorAll) {
    var inputs = host.querySelectorAll("input.mh-in");
    for (var i = 0; i < inputs.length; i++) {
      var el = inputs[i];
      v2aMhApplyField(data, el.getAttribute("data-mh-key") || "", el.getAttribute("data-mh-field") || "", el.value);
    }
  }
  v2aMhTouch(data);
  v2aMhStore(data);
  v2aMhPatch();
  try { v2aMhRenderHomeCard(); } catch (e1) {}
  var bar = (btn && btn.parentNode) ? btn.parentNode : btn;
  if (bar && bar.querySelector) { var dn = bar.querySelector(".mh-save-done"); if (dn) dn.textContent = "방금 저장됨"; }
  try { if (typeof showAppToast === "function") showAppToast("저장했어요"); } catch (e2) {}
  try { v2aMhAutoPush(); } catch (e3) {}
}
function v2aMhToggleExPre() {
  V2A_RANK_EX_PRE = !V2A_RANK_EX_PRE;
  __v2aMhLeaders = { rowsRef: null, exPre: null, map: null };
  v2aMhRender();
  try { v2aMhRenderHomeCard(); } catch (e) {}
}
function v2aMhTradeUp() {
  var data = v2aMhLoad();
  if (!data.homes.length) return;
  var leaders = v2aMhGuLeaders();
  var list = [];
  for (var i = 0; i < data.homes.length; i++) list.push(v2aMhComputeHome(data.homes[i], data, leaders));
  var pk = v2aMhCalcPick(list, data);
  var isAll = pk.mode === "all";
  var cash = Math.max(0, Math.round(isAll ? pk.all.cash : pk.c.cash));
  /* 매도 전제: 전체 합산은 N채 모두 매도 → 무주택, 집별 계산은 1채만 매도 → 남은 집 수만큼 주택 수 */
  var st = v2aMhSoldState(data.homes.length, isAll);
  var cond = null;
  try { cond = currentCond(); } catch (e0) { cond = null; }
  if (!cond) cond = { mode: "LIVE", reg: "ALL", sggs: [], cash: cash, houses: st.houses, first: 0, inc: 6000, goal: "MAX", hh300: true, net: 0 };
  cond.cash = cash;
  cond.houses = st.houses;
  if (st.rem >= 1) cond.first = 0; // 생애최초는 무주택 구입 기준 — 남는 집이 있으면 생애최초를 풀어야 주택 수가 반영된다
  try { applyCondToCurrent(cond); } catch (e1) {}
  v2aMhTrack("myhome_tradeup_click", { count: String(data.homes.length), bucket: v2aMhBucket(cash), from: V2A_MH_VIEW.from || "home" });
  V2A_MH_VIEW.prefillNote = st.sold + "채 매도 전제 · " + st.label + " · 현금 " + v2aMhEok(cash) + "으로 채웠어요";
  V2A_MH_VIEW.prefilled = true;
  try { v2aOpenView("input"); } catch (e2) {}
  V2A_MH_VIEW.prefilled = false;
  try { if (typeof showAppToast === "function") showAppToast("현금 " + v2aMhEok(cash) + "으로 내 조건을 채웠어요"); } catch (e3) {}
}

/* ── 분석 화면 HTML ── */
function v2aMhEmptyHtml() {
  return '<div class="mh-empty" id="mhEmpty">' +
    '<div class="mh-empty-k"><span class="mh-badge">내집</span>내집 분석</div>' +
    '<div class="mh-empty-t">우리 집을 저장하면<br>자산 합계부터 갈아타기 현금까지 한 번에</div>' +
    '<p class="mh-empty-d">내집 순위 화면에서 단지와 평형을 고르고 [내집으로 저장]을 누르면, 이 화면에 내 집만의 리포트가 쌓여요. 여러 채도 저장할 수 있어요.</p>' +
    '<ul class="mh-empty-list">' +
      '<li><i aria-hidden="true"></i><span>우리 집 자산 합계 · 순자산</span></li>' +
      '<li><i aria-hidden="true"></i><span>전국·시·도·시군구 순위 · KB 시세 vs 실거래 괴리율</span></li>' +
      '<li><i aria-hidden="true"></i><span>같은 구 1위 격차 · 전세가율 · 보유 성과</span></li>' +
      '<li><i aria-hidden="true"></i><span>갈아타기 실가용 현금 계산기</span></li>' +
    '</ul>' +
    '<button type="button" class="mh-empty-btn" id="mhEmptyBtn" onclick="v2aOpenRank(\'home\')">내집 등록하러 가기 <span aria-hidden="true">→</span></button>' +
    '</div>';
}
function v2aMhHomeHtml(c) {
  var esc = v2aEsc;
  var keyAttr = esc(c.key);
  var out = [];
  out.push('<section class="mh-home" aria-label="' + esc(c.name) + ' 분석">');
  out.push('<div class="mh-home-hd"><div class="mh-home-ttl">');
  out.push('<span class="mh-home-loc">' + esc((c.sgg || "") + " " + (c.emd || "")) + '</span>');
  out.push('<strong>' + esc(c.name || "단지") + '</strong>');
  out.push('<span class="mh-home-meta">전용 ' + esc(v2aMhAreaLabel(c.area)) + (fmtSupplyPyeong(c.area) ? ' · ' + esc(fmtSupplyPyeong(c.area)) : '') + '</span>');
  out.push('</div><button type="button" class="mh-home-del" data-mh-key="' + keyAttr + '" onclick="v2aMhRemove(this)" aria-label="내집에서 빼기">×</button></div>');
  if (c.types && c.types.length > 1) {
    var chips = [];
    for (var t = 0; t < c.types.length; t++) {
      var tp = c.types[t];
      var on = c.type && Math.abs(tp.area - c.type.area) < 0.05;
      chips.push('<button type="button" class="mh-type-chip' + (on ? " on" : "") + '" data-mh-key="' + keyAttr + '" data-mh-area="' + esc(String(tp.area)) + '" aria-pressed="' + (on ? "true" : "false") + '" onclick="v2aMhPickType(this)">' + esc(v2aMhAreaLabel(tp.area)) + '</button>');
    }
    out.push('<div class="mh-types" role="group" aria-label="내 평형 선택"><span class="mh-types-lbl">내 평형</span>' + chips.join("") + '</div>');
  }
  out.push('<div class="mh-kv">');
  out.push('<div><span>' + esc(v2aMhAreaLabel(c.area)) + ' KB 시세</span><b>' + esc(c.sale > 0 ? v2aMhEok(c.sale) : "-") + '</b></div>');
  out.push('<div><span>전용 평당가</span><b>' + (c.unitPy > 0 ? esc(Math.round(c.unitPy).toLocaleString()) + '만/평' : '-') + '</b></div>');
  out.push('<div><span>남은 주담대</span><b data-mh-kv="loan">' + esc(v2aMhEok(c.loan)) + '</b></div>');
  out.push('</div>');
  out.push('<div class="mh-blk">');
  out.push('<div class="mh-blk-t"><span class="mh-num">02</span>등수 · 시세 vs 실거래 괴리율</div>');
  var R = c.R;
  if (R && R.gu && R.gu.n > 0) {
    out.push('<div class="mh-ranks">');
    out.push('<div><span>전국</span><b>' + R.nat.rank.toLocaleString() + '위</b><i>상위 ' + esc(v2aRankPctText(R.nat.rank, R.nat.n)) + '</i></div>');
    out.push('<div><span>' + esc(R.grpLabel || "시·도") + '</span><b>' + R.grp.rank.toLocaleString() + '위</b><i>상위 ' + esc(v2aRankPctText(R.grp.rank, R.grp.n)) + '</i></div>');
    out.push('<div class="on"><span>' + esc(R.sgg || c.sgg) + '</span><b>' + R.gu.rank.toLocaleString() + '위</b><i>상위 ' + esc(v2aRankPctText(R.gu.rank, R.gu.n)) + '</i></div>');
    out.push('</div>');
    out.push('<p class="mh-rank-note">단지 타입 평균 전용 평당가 ' + esc(Math.round(c.avgPy).toLocaleString()) + '만 원/평 기준' + (R.exPre ? ' · 분양권 제외' : '') + '</p>');
  } else {
    out.push('<p class="mh-na">순위 정보를 계산할 수 없어요</p>');
  }
  if (c.gapPct === null) {
    out.push('<div class="mh-gap"><div class="mh-gap-v mh-na-v">-</div><div class="mh-gap-d">KB ' + esc(c.sale > 0 ? v2aMhEok(c.sale) : "-") + ' · 최근 실거래 없음<br>최근 실거래가 없어 괴리율을 계산할 수 없어요</div></div>');
  } else {
    var gp = Math.round(c.gapPct * 10) / 10;
    var cls = gp > 0.05 ? "is-high" : (gp < -0.05 ? "is-low" : "is-flat");
    var ab = Math.abs(gp);
    var absTxt = (ab % 1 === 0 ? String(ab) : ab.toFixed(1));
    var gapWord = gp > 0.05 ? ('KB 시세가 실거래보다 ' + absTxt + '% 높아요') : (gp < -0.05 ? ('실거래가 KB 시세보다 ' + absTxt + '% 높아요') : 'KB 시세와 실거래가 비슷해요');
    out.push('<div class="mh-gap ' + cls + '"><div class="mh-gap-v">' + esc(v2aMhSignedPct(c.gapPct)) + '</div><div class="mh-gap-d">KB ' + esc(v2aMhEok(c.sale)) + ' · 최근 실거래 ' + esc(v2aMhEok(c.dealAmt)) + (c.dealDate ? ' (' + esc(c.dealDate) + ')' : '') + '<br>' + esc(gapWord) + '</div></div>');
  }
  out.push('</div>');
  out.push('<div class="mh-blk">');
  out.push('<div class="mh-blk-t"><span class="mh-num">03</span>같은 구 1위 격차 · 전세가율</div>');
  if (c.top && c.avgPy > 0) {
    var same = c.top.cid === String(c.home.cid);
    out.push('<div class="mh-lead">');
    out.push('<div class="mh-lead-l"><span>' + esc(c.sgg) + ' 1위</span><b>' + esc(c.top.name) + '</b><i>' + Math.round(c.top.unitPy).toLocaleString() + '만 원/평</i></div>');
    if (same) out.push('<div class="mh-lead-r on"><span>우리 단지가 1위</span><b>100%</b><i>격차 없음</i></div>');
    else out.push('<div class="mh-lead-r"><span>우리 단지와</span><b>' + esc(v2aMhSignedMan(c.gapPy)) + ' 원/평</b><i>' + Math.round(c.topRatio) + '%</i></div>');
    out.push('</div>');
  } else {
    out.push('<p class="mh-na">같은 구 1위 정보를 계산할 수 없어요</p>');
  }
  var jr = Math.max(0, Math.round(c.jRatio * 10) / 10);
  var jw = Math.max(0, Math.min(100, jr));
  var jDanger = jr >= 80;
  out.push('<div class="mh-jeonse' + (jDanger ? ' is-danger' : '') + '">');
  if (jr > 0) {
    out.push('<div class="mh-jeonse-h"><span>전세가율</span><b>' + esc(String(jr)) + '%</b><em>' + (jDanger ? '역전세 주의' : '80% 미만') + '</em></div>');
    out.push('<div class="mh-jeonse-bar" role="img" aria-label="전세가율 ' + esc(String(jr)) + '%"><i style="width:' + jw + '%"></i><s style="left:80%"></s></div>');
    out.push('<div class="mh-jeonse-note">' + (c.lease > 0 ? ('전용 ' + esc(v2aMhAreaLabel(c.area)) + ' 전세 시세 ' + esc(v2aMhEok(c.lease)) + ' 기준') : '단지 대표 전세가율 기준') + ' · 80% 넘으면 역전세 주의</div>');
  } else {
    out.push('<div class="mh-jeonse-h"><span>전세가율</span><b>-</b><em>전세 데이터 없음</em></div>');
    out.push('<div class="mh-jeonse-note">이 평형은 전세 시세가 없어 전세가율을 계산할 수 없어요.</div>');
  }
  out.push('</div>');
  out.push('</div>');
  out.push('<p class="mh-rank-note">1위·우리 단지 모두 단지 타입 평균 전용 평당가 기준' + (V2A_RANK_EX_PRE ? ' · 분양권 제외' : '') + '</p>');
  out.push('</section>');
  return out.join("");
}
function v2aMhCalcHtml(list, data) {
  var esc = v2aEsc;
  var pk = v2aMhCalcPick(list, data);
  var multi = list.length > 1;
  var isAll = pk.mode === "all";
  var c = isAll ? null : pk.c;
  if (list.length === 1) V2A_MH_VIEW.calcKey = list[0].key;
  var st = v2aMhSoldState(list.length, isAll);
  var out = [];
  out.push('<section class="mh-sec mh-calc" aria-label="갈아타기 실가용 현금 계산기">');
  out.push('<div class="mh-sec-t"><span class="mh-num">04</span>갈아타기 실가용 현금</div>');
  if (multi) {
    out.push('<div class="mh-tabs" role="tablist" aria-label="갈아타기 계산 방식">');
    out.push('<button type="button" role="tab" class="mh-tab' + (isAll ? " on" : "") + '" id="mhTabAll" data-mh-tab="all" aria-selected="' + (isAll ? "true" : "false") + '" aria-controls="mhCalcPane" onclick="v2aMhSelectTab(this)">전체 합산 (' + list.length + '채)</button>');
    out.push('<button type="button" role="tab" class="mh-tab' + (!isAll ? " on" : "") + '" id="mhTabOne" data-mh-tab="one" aria-selected="' + (!isAll ? "true" : "false") + '" aria-controls="mhCalcPane" onclick="v2aMhSelectTab(this)">집별 계산</button>');
    out.push('</div>');
  }
  out.push('<div class="mh-pane" id="mhCalcPane"' + (multi ? (' role="tabpanel" aria-labelledby="' + (isAll ? "mhTabAll" : "mhTabOne") + '"') : '') + '>');
  if (isAll) {
    out.push('<ul class="mh-sumlist" aria-label="집별 합산 내역">');
    for (var i = 0; i < pk.all.parts.length; i++) {
      var pt = pk.all.parts[i];
      out.push('<li class="mh-sumrow" data-mh-sumrow="' + i + '"><span class="mh-sumrow-l"><span class="mh-sumrow-n">' + esc(pt.name) + '</span>' + (pt.loan > 0 ? '<i class="mh-sumrow-sub">주담대 ' + esc(v2aMhEok(pt.loan, true)) + '</i>' : '') + '</span><b class="mh-sumrow-v">' + esc(v2aMhEok(pt.ask, true)) + '</b></li>');
    }
    out.push('</ul>');
  } else if (multi) {
    out.push('<label class="mh-pick" for="mhPickSel"><span>계산할 집 <i>' + list.length + '채 중 1채</i></span><div class="mh-pick-wrap"><select class="mh-pick-sel" id="mhPickSel" onchange="v2aMhSelectCalc(this)" aria-label="계산할 집">');
    for (i = 0; i < list.length; i++) {
      out.push('<option value="' + esc(list[i].key) + '"' + (list[i].key === pk.key ? ' selected' : '') + '>' + esc(list[i].name + ' · 전용 ' + v2aMhAreaLabel(list[i].area)) + '</option>');
    }
    out.push('</select><span class="mh-pick-arrow" aria-hidden="true">▾</span></div></label>');
  } else {
    out.push('<div class="mh-calc-home">' + esc(c.name) + ' · 전용 ' + esc(v2aMhAreaLabel(c.area)) + '</div>');
  }
  out.push('<div class="mh-calc-grid">');
  if (!isAll) {
    out.push('<label class="mh-field"><span>예상 매도가 <i>기본 KB 시세 · 직접 수정</i></span><div class="mh-in-wrap"><input type="text" inputmode="numeric" enterkeyhint="done" class="mh-in" data-mh-key="' + esc(c.key) + '" data-mh-field="ask" value="' + esc(String(Math.round(c.ask))) + '" onchange="v2aMhField(this)" onkeydown="v2aMhInputKey(event,this)" aria-label="예상 매도가 (만 원)"><em>만 원</em></div><small data-mh-small="ask">' + esc(v2aMhEok(c.ask)) + '</small></label>');
    out.push('<label class="mh-field"><span>남은 주담대 <i>선택 입력</i></span><div class="mh-in-wrap"><input type="text" inputmode="numeric" enterkeyhint="done" class="mh-in" data-mh-key="' + esc(c.key) + '" data-mh-field="loan" value="' + esc(String(Math.round(c.loan))) + '" onchange="v2aMhField(this)" onkeydown="v2aMhInputKey(event,this)" aria-label="남은 주담대 (만 원)"><em>만 원</em></div><small data-mh-small="loan">' + esc(v2aMhEok(c.loan)) + '</small></label>');
  }
  out.push('<label class="mh-field"><span>부대비용 요율 <i>' + (isAll ? (list.length + '채 합산 매도가에 일괄 적용') : '중개·세금 등 추정') + '</i></span><div class="mh-in-wrap"><input type="text" inputmode="decimal" enterkeyhint="done" class="mh-in" data-mh-key="" data-mh-field="costPct" value="' + esc(String(data.costPct)) + '" onchange="v2aMhField(this)" onkeydown="v2aMhInputKey(event,this)" aria-label="부대비용 요율 (%)"><em>%</em></div><small data-mh-small="costPct">' + esc(v2aMhEok(isAll ? pk.all.cost : c.cost)) + '</small></label>');
  out.push('</div>');
  out.push('<div class="mh-savebar"><button type="button" class="mh-save-act" id="mhSaveCalcBtn" onclick="v2aMhSaveAll(this)">저장하기</button><span class="mh-save-done" aria-live="polite"></span></div>');
  var vAsk = isAll ? pk.all.ask : c.ask, vLoan = isAll ? pk.all.loan : c.loan, vCost = isAll ? pk.all.cost : c.cost, vCash = isAll ? pk.all.cash : c.cash;
  out.push('<div class="mh-cash" aria-live="polite"><div class="mh-cash-lo">' + (isAll ? '실제 손에 쥐는 현금 (' + pk.all.n + '채 합산)' : '실제 손에 쥐는 현금') + '</div><div class="mh-cash-val" id="mhCashVal">' + esc(v2aMhEok(vCash)) + '</div>');
  out.push('<div class="mh-cash-ledger"><span data-mh-led="ask">매도가 ' + esc(v2aMhEok(vAsk, true)) + '</span><span class="op">-</span><span data-mh-led="loan">주담대 ' + esc(v2aMhEok(vLoan, true)) + '</span><span class="op">-</span><span data-mh-led="cost">부대비용 ' + esc(v2aMhEok(vCost, true)) + '</span><span class="op">=</span><span class="res" data-mh-led="cash">' + esc(v2aMhEok(vCash, true)) + '</span></div></div>');
  out.push('<button type="button" class="mh-tradeup" id="mhTradeUpBtn" onclick="v2aMhTradeUp()">이 돈으로 갈아탈 수 있는 윗급지 보기 <span aria-hidden="true">→</span></button>');
  if (!isAll && multi) {
    out.push('<p class="mh-all-note">' + list.length + '채 합산 현금 <b data-mh-all-cash>' + esc(v2aMhEok(v2aMhComputeAll(list, data).cash)) + '</b></p>');
  }
  var note = isAll ? (list.length + '채를 모두 팔아 합친 현금이에요. 부대비용은 합산 매도가에 요율을 적용한 추정치이고, 실제 비용은 거래 조건에 따라 달라요. 버튼을 누르면 이 현금과 함께 주택 수도 무주택 기준으로 채워져요.')
    : (multi ? ('이 집 1채만 팔아 계산했어요(나머지 ' + st.rem + '채 보유). 부대비용은 추정치이고 실제 비용은 거래 조건에 따라 달라요. 버튼을 누르면 이 현금과 함께 주택 수도 ' + st.label + ' 기준으로 채워져요.')
    : '부대비용은 중개보수·세금 등을 합친 추정치예요. 실제 비용은 거래 조건에 따라 달라요. 버튼을 누르면 이 현금과 함께 주택 수도 무주택 기준으로 채워져요.');
  out.push('<p class="mh-calc-note">' + note + '</p>');
  out.push('<div class="mh-cpa" id="mhCpaHost"></div>');
  out.push('</div>');
  out.push('</section>');
  return out.join("");
}
function v2aMhRetOutHtml(c) {
  var esc = v2aEsc;
  var out = [];
  if (c.gain !== null) {
    var upCls = c.gain >= 0 ? "up" : "down";
    out.push('<div class="mh-ret-out">');
    out.push('<div class="mh-ret-cell"><span>세전 차익</span><b class="' + upCls + '">' + esc(v2aMhSignedEokShort(c.gain)) + '</b></div>');
    out.push('<div class="mh-ret-cell"><span>상승률</span><b class="' + upCls + '">' + esc(v2aMhSignedPct(c.retPct)) + '</b></div>');
    out.push('<div class="mh-ret-cell"><span>연평균 (CAGR)</span><b>' + (c.cagr === null ? '-' : esc(v2aMhSignedPct(c.cagr))) + '</b></div>');
    out.push('</div>');
    out.push('<p class="mh-ret-note">현재 평가액 ' + esc(v2aMhEok(c.ask)) + ' (예상 매도가)' + (c.cagr === null && !(c.buyYear > 0) ? ' · 취득 연도를 넣으면 CAGR을 계산해요' : ' · ' + esc((Math.round(c.years * 10) / 10) + '년 보유')) + '</p>');
  } else {
    out.push('<div class="mh-ret-empty">매수가를 입력하면 차익·상승률·CAGR이 나타나요</div>');
  }
  return out.join("");
}
function v2aMhReturnsHtml(list) {
  var esc = v2aEsc;
  var out = [];
  out.push('<section class="mh-sec mh-ret" aria-label="보유 성적표">');
  out.push('<div class="mh-sec-t"><span class="mh-num">05</span>보유 성적표 <i>선택 입력</i></div>');
  out.push('<p class="mh-sec-d">매수가와 취득 연도를 넣으면 상승률·연평균 수익률(CAGR)·세전 차익을 계산해 드려요. 이 기기에만 저장돼요.</p>');
  for (var i = 0; i < list.length; i++) {
    var c = list[i];
    out.push('<div class="mh-ret-row">');
    out.push('<div class="mh-ret-name">' + esc(c.name) + ' <i>' + esc(v2aMhAreaLabel(c.area)) + '</i></div>');
    out.push('<div class="mh-ret-in">');
    out.push('<label class="mh-field mh-field-sm"><span>매수가 (만 원)</span><div class="mh-in-wrap"><input type="text" inputmode="numeric" enterkeyhint="done" class="mh-in" data-mh-key="' + esc(c.key) + '" data-mh-field="buyPrice" value="' + esc(c.buyPrice > 0 ? String(Math.round(c.buyPrice)) : "") + '" placeholder="예: 55000" onchange="v2aMhField(this)" onkeydown="v2aMhInputKey(event,this)" aria-label="매수가 (만 원)"><em>만 원</em></div><small data-mh-small="buyPrice">' + (c.buyPrice > 0 ? esc(v2aMhEok(c.buyPrice)) : '미입력') + '</small></label>');
    out.push('<label class="mh-field mh-field-sm"><span>취득 연도</span><div class="mh-in-wrap"><input type="text" inputmode="numeric" enterkeyhint="done" class="mh-in" data-mh-key="' + esc(c.key) + '" data-mh-field="buyYear" value="' + esc(c.buyYear > 0 ? String(c.buyYear) : "") + '" placeholder="예: 2019" maxlength="4" onchange="v2aMhField(this)" onkeydown="v2aMhInputKey(event,this)" aria-label="취득 연도"><em>년</em></div><small data-mh-small="buyYear">' + (c.buyYear > 0 ? esc(c.buyYear + '년 취득') : '미입력') + '</small></label>');
    out.push('</div>');
    out.push('<div class="mh-savebar mh-savebar-sm"><button type="button" class="mh-save-act" onclick="v2aMhSaveAll(this)">저장하기</button><span class="mh-save-done" aria-live="polite"></span></div>');
    out.push('<div class="mh-ret-dyn">' + v2aMhRetOutHtml(c) + '</div>');
    out.push('</div>');
  }
  out.push('</section>');
  return out.join("");
}

/* ── 입력값 저장 후 숫자만 제자리에서 다시 계산(전체 재렌더 없이) ── */
function v2aMhPatch() {
  var host = document.getElementById("mhBody");
  if (!host || !host.querySelector) return;
  if (typeof v2aDataReady === "function" && !v2aDataReady()) return;
  var data = v2aMhLoad();
  var n = data.homes.length;
  if (!n) return;
  var leaders = v2aMhGuLeaders();
  var list = [];
  for (var i = 0; i < n; i++) list.push(v2aMhComputeHome(data.homes[i], data, leaders));
  var totalSale = 0, totalDeal = 0, dealCnt = 0, totalLoan = 0;
  for (i = 0; i < list.length; i++) {
    if (list[i].sale > 0) totalSale += list[i].sale;
    if (list[i].dealAmt > 0) { totalDeal += list[i].dealAmt; dealCnt++; }
    totalLoan += list[i].loan;
  }
  var netWorth = totalSale - totalLoan;
  var q = function(sel) { return host.querySelector(sel); };
  var setTxt = function(el, t) { if (el) el.textContent = t; };
  setTxt(q("#mhNetWorth"), v2aMhEok(netWorth));
  setTxt(q('.mh-hero [data-mh-hero="sale"]'), v2aMhEok(totalSale));
  var hd = q('.mh-hero [data-mh-hero="deal"]');
  if (hd) hd.innerHTML = dealCnt ? (v2aEsc(v2aMhEok(totalDeal)) + ' <i>' + dealCnt + '/' + n + '채</i>') : '-';
  setTxt(q('.mh-hero [data-mh-hero="loan"]'), v2aMhEok(totalLoan));
  setTxt(q('.mh-hero [data-mh-hero="net"]'), v2aMhEok(netWorth));
  var kvs = host.querySelectorAll('.mh-home [data-mh-kv="loan"]');
  for (i = 0; i < kvs.length && i < list.length; i++) kvs[i].textContent = v2aMhEok(list[i].loan);
  var pk = v2aMhCalcPick(list, data);
  if (pk.mode === "all") {
    var al = pk.all;
    setTxt(q('.mh-calc [data-mh-small="costPct"]'), v2aMhEok(al.cost));
    setTxt(q("#mhCashVal"), v2aMhEok(al.cash));
    setTxt(q('.mh-calc [data-mh-led="ask"]'), '매도가 ' + v2aMhEok(al.ask, true));
    setTxt(q('.mh-calc [data-mh-led="loan"]'), '주담대 ' + v2aMhEok(al.loan, true));
    setTxt(q('.mh-calc [data-mh-led="cost"]'), '부대비용 ' + v2aMhEok(al.cost, true));
    setTxt(q('.mh-calc [data-mh-led="cash"]'), v2aMhEok(al.cash, true));
  } else {
    var c = pk.c;
    setTxt(q('.mh-calc [data-mh-small="ask"]'), v2aMhEok(c.ask));
    setTxt(q('.mh-calc [data-mh-small="loan"]'), v2aMhEok(c.loan));
    setTxt(q('.mh-calc [data-mh-small="costPct"]'), v2aMhEok(c.cost));
    setTxt(q("#mhCashVal"), v2aMhEok(c.cash));
    setTxt(q('.mh-calc [data-mh-led="ask"]'), '매도가 ' + v2aMhEok(c.ask, true));
    setTxt(q('.mh-calc [data-mh-led="loan"]'), '주담대 ' + v2aMhEok(c.loan, true));
    setTxt(q('.mh-calc [data-mh-led="cost"]'), '부대비용 ' + v2aMhEok(c.cost, true));
    setTxt(q('.mh-calc [data-mh-led="cash"]'), v2aMhEok(c.cash, true));
    var allNote = q("[data-mh-all-cash]");
    if (allNote) setTxt(allNote, v2aMhEok(v2aMhComputeAll(list, data).cash));
  }
  var rows = host.querySelectorAll(".mh-ret-row");
  for (i = 0; i < rows.length && i < list.length; i++) {
    var cc = list[i], row = rows[i];
    setTxt(row.querySelector('[data-mh-small="buyPrice"]'), cc.buyPrice > 0 ? v2aMhEok(cc.buyPrice) : '미입력');
    setTxt(row.querySelector('[data-mh-small="buyYear"]'), cc.buyYear > 0 ? cc.buyYear + '년 취득' : '미입력');
    var dyn = row.querySelector(".mh-ret-dyn");
    if (dyn) dyn.innerHTML = v2aMhRetOutHtml(cc);
  }
}

function v2aCopyRankShareText(text) {
  var handle = function(ok) { try { showAppToast(ok ? "우리집 등수 문구와 링크를 복사했어요" : "문구를 복사하지 못했어요"); } catch (e) {} };
  var pr = copyTextToClipboard(text);
  if (pr && typeof pr.then === "function") pr.then(handle); else handle(true);
}
// 2027-01-02: 내집 분석 첫 번째 집의 순위를 [우리집 등수 카드 공유]로 바로 보낸다(share_click slot myhome_rank)
function v2aMhShareRank() {
  try {
    var data = v2aMhLoad();
    if (!data || !data.homes.length) return;
    var R = null;
    try { R = v2aRankCompute(data.homes[0].cid); } catch (e0) { R = null; }
    if (!R) { try { showAppToast("순위 정보를 찾지 못했어요"); } catch (e1) {} return; }
    var link = v2aRankShareUrl(R.cid);
    var text = v2aRankShareText(R, link);
    var useNative = (typeof navigator !== "undefined" && typeof navigator.share === "function");
    if (typeof trackShareClick === "function") trackShareClick("myhome_rank", useNative ? "native" : "copy_link");
    if (useNative) {
      var pd;
      try { pd = navigator.share({ title: "내집컷 · " + R.name + " 내집 순위", text: text, url: link }); } catch (e2) { pd = null; }
      if (pd && typeof pd.then === "function") {
        pd.then(function() {}).catch(function(err) {
          if (err && (err.name === "AbortError" || err.name === "NotAllowedError")) return;
          v2aCopyRankShareText(text);
        });
        return;
      }
      if (pd) return;
    }
    v2aCopyRankShareText(text);
  } catch (err) { try { showAppToast("등수 카드를 공유하지 못했어요"); } catch (e3) {} }
}
function v2aMhCloneCpa() {
  var host = document.getElementById("mhCpaHost");
  var src = document.getElementById("shCpaBox");
  if (!host || !src) return;
  host.innerHTML = "";
  var clone = src.cloneNode(true);
  clone.removeAttribute("id");
  var withId = clone.querySelectorAll ? clone.querySelectorAll("[id]") : [];
  for (var i = 0; i < withId.length; i++) withId[i].removeAttribute("id");
  // 복제 배너는 별도 자리(slot)로 집계한다 — 결과 시트 하단(imjang_below)과 구분
  var lnk = clone.querySelector ? clone.querySelector("a.sh-cpa-banner") : null;
  if (lnk) lnk.setAttribute("onclick", "trackCpaClick('myhome_tradeup_below')");
  // 2027-01-02: 이 자리 맥락에 맞는 제목으로만 바꿔 단다(링크·공정위 문구·미전달 한 줄은 원본 그대로)
  var tt = clone.querySelector ? clone.querySelector(".sh-cpa-btitle") : null;
  if (tt) tt.textContent = "갈아탈 집 정했다면, 계약 전 이사 견적 미리 확인 →";
  host.appendChild(clone);
}

function v2aMhRender() {
  var host = document.getElementById("mhBody");
  if (!host) return;
  var asofEl = document.getElementById("mhAsofYm");
  if (asofEl) asofEl.textContent = v2aRankAsOf() || "-";
  var tg = document.getElementById("mhExPreToggle");
  if (tg) {
    if (V2A_RANK_EX_PRE) tg.classList.add("on"); else tg.classList.remove("on");
    tg.setAttribute("aria-checked", V2A_RANK_EX_PRE ? "true" : "false");
  }
  if (!v2aDataReady()) { host.innerHTML = '<div class="mh-loading">불러오는 중…</div>'; return; }
  var data = v2aMhLoad();
  var n = data.homes.length;
  if (!V2A_MH_VIEW.trackOnce) {
    V2A_MH_VIEW.trackOnce = true;
    v2aMhTrack("myhome_analysis_view", { count: String(n), from: V2A_MH_VIEW.from || "home" });
  }
  try { v2aMhRenderHomeCard(); } catch (eHC) {}
  if (!n) { host.innerHTML = v2aMhEmptyHtml(); return; }
  var leaders = v2aMhGuLeaders();
  var list = [];
  for (var i = 0; i < n; i++) list.push(v2aMhComputeHome(data.homes[i], data, leaders));
  var totalSale = 0, totalDeal = 0, dealCnt = 0, totalLoan = 0;
  for (i = 0; i < list.length; i++) {
    if (list[i].sale > 0) totalSale += list[i].sale;
    if (list[i].dealAmt > 0) { totalDeal += list[i].dealAmt; dealCnt++; }
    totalLoan += list[i].loan;
  }
  var netWorth = totalSale - totalLoan;
  var h = [];
  h.push('<section class="mh-sec mh-hero" aria-label="우리 집 자산 합계">');
  h.push('<div class="mh-hero-k"><span class="mh-badge">내집</span><span>우리 집 자산 합계</span><span class="mh-hero-n">' + n + '채</span></div>');
  h.push('<div class="mh-hero-lbl">순자산 <i>KB 매매 시세 합 - 남은 주담대</i></div>');
  h.push('<div class="mh-hero-val" id="mhNetWorth">' + v2aEsc(v2aMhEok(netWorth)) + '</div>');
  h.push('<div class="mh-hero-grid">');
  h.push('<div><span>총 KB 매매 시세</span><b data-mh-hero="sale">' + v2aEsc(v2aMhEok(totalSale)) + '</b></div>');
  h.push('<div><span>총 최근 실거래 기준</span><b data-mh-hero="deal">' + (dealCnt ? v2aEsc(v2aMhEok(totalDeal)) + ' <i>' + dealCnt + '/' + n + '채</i>' : '-') + '</b></div>');
  h.push('<div><span>총 남은 주담대</span><b data-mh-hero="loan">' + v2aEsc(v2aMhEok(totalLoan)) + '</b></div>');
  h.push('<div class="on"><span>순자산</span><b data-mh-hero="net">' + v2aEsc(v2aMhEok(netWorth)) + '</b></div>');
  h.push('</div>');
  h.push('<p class="mh-hero-note">' + (n > 1 ? '2채 이상은 합계로 보여드려요. ' : '') + 'KB 매매 시세는 저장한 평형 기준 · 실거래 합계는 최근 실거래가 있는 집만 더했어요.</p>');
  h.push('<button type="button" class="v2a-share-btn mh-share-btn" id="mhShareRankBtn" onclick="v2aMhShareRank()">' + V2A_ICO_SHARE + '<span>우리집 등수 카드 공유</span></button>');
  h.push('</section>');
  for (i = 0; i < list.length; i++) h.push(v2aMhHomeHtml(list[i]));
  h.push(v2aMhCalcHtml(list, data));
  h.push(v2aMhReturnsHtml(list));
  host.innerHTML = h.join("");
  try { v2aMhCloneCpa(); } catch (eCpa) {}
}

/* ── 내집 순위 화면: 평형 선택 + [내집으로 저장] / [저장됨 · 내집 관리] ── */
function v2aMhRankEnsureType(R) {
  if (!R) return;
  var cid = String(R.cid);
  if (V2A_RANK_SAVE_CID !== cid) { V2A_RANK_SAVE_CID = cid; V2A_RANK_SAVE_AREA = 0; }
  var row = v2aMhRow(cid);
  var types = v2aMhPricedTypes(row);
  var def = v2aMhDefaultArea(row) || R.area || 0;
  if (!V2A_RANK_SAVE_AREA || !v2aMhFindType(types, V2A_RANK_SAVE_AREA)) V2A_RANK_SAVE_AREA = def;
}
function v2aMhRankSaveHtml(R) {
  var row = v2aMhRow(R.cid);
  var types = v2aMhPricedTypes(row);
  var area = V2A_RANK_SAVE_AREA || v2aMhDefaultArea(row) || R.area || 0;
  var tp = v2aMhFindType(types, area);
  if (tp) area = tp.area;
  var key = v2aMhKeyOf(R.cid, area);
  var data = v2aMhLoad();
  var saved = false;
  for (var i = 0; i < data.homes.length; i++) { if (v2aMhKeyOf(data.homes[i].cid, data.homes[i].area) === key) { saved = true; break; } }
  var out = ['<div class="mh-save" id="rnkSaveBox">'];
  if (types.length > 1) {
    var chips = [];
    for (var t = 0; t < types.length; t++) {
      var ty = types[t];
      var on = tp && Math.abs(ty.area - tp.area) < 0.05;
      chips.push('<button type="button" class="mh-save-chip' + (on ? " on" : "") + '" data-mh-area="' + v2aEsc(String(ty.area)) + '" aria-pressed="' + (on ? "true" : "false") + '" onclick="v2aMhRankPickType(this)">' + v2aEsc(v2aMhAreaLabel(ty.area)) + '</button>');
    }
    out.push('<div class="mh-save-types" role="group" aria-label="내 평형 선택"><span class="mh-save-lbl">내 평형</span>' + chips.join("") + '</div>');
  }
  var saleTxt = tp ? fmtEok(tp.sale) : fmtEok(R.price);
  var star = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m12 3.6 2.5 5.2 5.7.8-4.1 4 1 5.7L12 16.6l-5.1 2.7 1-5.7-4.1-4 5.7-.8L12 3.6Z"/></svg>';
  out.push('<div class="mh-save-row">');
  if (saved) out.push('<button type="button" class="mh-save-btn is-saved" id="rnkMyHomeBtn" onclick="v2aOpenMyHomes(\'rank\')">저장됨 · 내집 관리 <span class="mh-save-go" aria-hidden="true">→</span></button>');
  else out.push('<button type="button" class="mh-save-btn" id="rnkMyHomeBtn" onclick="v2aMhSaveFromRank()">' + star + '내집으로 저장</button>');
  out.push('<span class="mh-save-info">전용 ' + v2aEsc(v2aMhAreaLabel(area)) + ' · ' + v2aEsc(saleTxt) + '</span>');
  out.push('</div></div>');
  return out.join("");
}
function v2aMhRankPickType(el) {
  var area = el ? Number(el.getAttribute("data-mh-area") || 0) : 0;
  if (!(area > 0)) return;
  V2A_RANK_SAVE_AREA = v2aMhAreaRound(area);
  v2aRenderRank();
}
function v2aMhSaveFromRank() {
  var R = null;
  try { R = v2aRankCurrent(); } catch (e) { R = null; }
  if (!R) return;
  var row = v2aMhRow(R.cid);
  var types = v2aMhPricedTypes(row);
  var area = V2A_RANK_SAVE_AREA || v2aMhDefaultArea(row) || R.area;
  var tp = v2aMhFindType(types, area);
  var rec = v2aMhAddHome(R.cid, tp ? tp.area : area, { from: "rank" });
  if (!rec) return;
  v2aRenderRank();
  try { v2aMhRenderHomeCard(); } catch (e1) {}
}

/* ── 단지 상세 시트: [내집으로 저장] / [저장됨 · 내집 관리] ── */
function v2aMhSheetArea() {
  var cid = "";
  try { cid = currentSheetCid ? String(currentSheetCid) : ""; } catch (eS) { cid = ""; }
  if (!cid) return { area: 0, saved: false, types: [] };
  var base = (typeof ROW_MAP !== "undefined" && ROW_MAP && ROW_MAP.get) ? (ROW_MAP.get(cid) || null) : null;
  var types = v2aMhPricedTypes(base);
  var area = v2aMhDefaultArea(base);
  var idx = (typeof currentSheetTypeIdx === "number") ? currentSheetTypeIdx : -1;
  if (idx >= 0 && base && Array.isArray(base[28]) && base[28][idx]) {
    var ta = Number(base[28][idx][0]) || 0, tsv = Number(base[28][idx][2]) || 0;
    if (ta > 0 && tsv > 0) area = ta;
  }
  var key = v2aMhKeyOf(cid, area);
  var data = v2aMhLoad(), saved = false;
  for (var i = 0; i < data.homes.length; i++) { if (v2aMhKeyOf(data.homes[i].cid, data.homes[i].area) === key) { saved = true; break; } }
  return { area: area, saved: saved, types: types };
}
function v2aMhSyncSheetBtn() {
  var btn = document.getElementById("shMyHomeBtn");
  if (!btn) return;
  var st = v2aMhSheetArea();
  var tx = document.getElementById("shMyHomeBtnTx");
  var sub = document.getElementById("shMyHomeBtnSub");
  if (st.saved) btn.className = "sheet-mh-btn is-saved"; else btn.className = "sheet-mh-btn";
  if (tx) tx.textContent = st.saved ? "저장됨 · 내집 관리" : "내집으로 저장";
  if (sub) sub.textContent = st.area > 0 ? ((st.saved ? "전용 " : "대표 평형 ") + v2aMhAreaLabel(st.area)) : "";
  try { btn.setAttribute("aria-label", st.saved ? "저장됨 · 내집 관리로 이동" : "이 단지를 내집으로 저장"); } catch (e) {}
}
function v2aMhFromSheet() {
  var cid = "";
  try { cid = currentSheetCid ? String(currentSheetCid) : ""; } catch (e0) { cid = ""; }
  if (!cid) return;
  var st = v2aMhSheetArea();
  if (st.saved) { try { if (typeof closeSheet === "function") closeSheet(); } catch (e1) {} v2aOpenMyHomes("sheet"); return; }
  var rec = v2aMhAddHome(cid, st.area, { from: "sheet" });
  if (!rec) return;
  v2aMhSyncSheetBtn();
  try { if (typeof showAppToast === "function") showAppToast("대표 평형 " + v2aMhAreaLabel(st.area) + "으로 내집에 저장했어요 · 평형은 내집 분석에서 바꿀 수 있어요"); } catch (e2) {}
}
function v2aMhAutoPush() {
  try { if (typeof v2aAuthReadLocal === "function" && typeof V2A_AUTH !== "undefined" && V2A_AUTH && V2A_AUTH.loggedIn) v2aAuthAutoPush(); } catch (e) {}
}
function v2aRenderMyHomes() { v2aMhRender(); }


var initQ = new URLSearchParams(location.search).get("q");
var initParams = new URLSearchParams(location.search);
var initPresetKey = String(initParams.get("preset") || "").trim().toLowerCase();
var hasPresetQuery = !!(initPresetKey && typeof resolvePresetParam === "function" && resolvePresetParam(initPresetKey));
var hasFilterQuery = ["mode", "reg", "cash", "goal", "inc", "net", "houses", "first", "hh300"].some(function(k) { return initParams.has(k); }) || hasPresetQuery;
var hasBudgetQuery = initParams.has("cash") || initParams.has("inc");
var initUtmSource = String(initParams.get("utm_source") || "").toLowerCase();
var initUtmCampaign = String(initParams.get("utm_campaign") || "").toLowerCase();
var isShareLanding = initUtmSource === "share" || initUtmCampaign === "max_card" || initUtmCampaign === "compare_link";
var isTaxLanding = initUtmSource === "tax" || initUtmCampaign === "salary_to_tier";
// 월급 성적표 유입(utm_source=salary)도 같은 랜딩으로 묶는다
var isSalaryLanding = initUtmSource === "salary";
// 유튜브 쇼츠 유입 + 프리셋·금액 파라미터: 영상에서 본 조건이 미리 채워졌다는 1줄 안내 띠를 V2-A 홈 위에 띄운다
var ytPresetLanding = initUtmSource === "youtube" && (hasPresetQuery || hasBudgetQuery);
// 2027-01-01: 유튜브 프리셋·공유·세금/월급 성적표 유입은 구버전('2027, 내 현금 컷부터 다시') 랜딩 대신 최신 V2-A 홈(상단 1줄 안내 띠 + 미리 채운 조건 판정)으로 맞이한다
var v2aSoftLanding = isShareLanding || isTaxLanding || isSalaryLanding || ytPresetLanding;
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
  // V2A 홈은 첫 renderAll()보다 먼저 켠다 — 기본 조건으로 주소창·저장 조건을 덮어쓰지 않도록(saveFilterState 가드)
  try { v2aHomeBoot(); } catch (e) {}
  // 유튜브 프리셋·공유·세금/월급 유입은 최신 V2-A 홈(1줄 안내 띠 + 미리 채운 조건)으로 맞이한다 — 구버전 랜딩 안내(#landingGuide)는 V2-A 홈이 뜨지 않을 때만 쓴다
  if (!(typeof v2aHomeActive === "function" && v2aHomeActive())) {
    if (needsOwnConditionLanding) showLandingGuide();
    if (ytPresetLanding) showLandingGuide();
  }
  // 조건 쿼리 랜딩은 펼쳐진 조건 패널이 접히는 애니메이션 없이 바로 접힌 상태로 시작한다
  var __fw = document.getElementById("filterPanelWrap");
  if (autoResultLanding && __fw && __fw.style) __fw.style.transition = "none";
  curFilterCollapsed = autoResultLanding;
  updateFilterSummary();
  if (autoResultLanding && __fw && __fw.style) setTimeout(function() { __fw.style.transition = ""; }, 60);
  renderAll();
}
// 정식 도메인(naejipcut.kr) 이사 안내 — 화면을 다 그린 뒤 호스트·오늘 닫기 기록을 보고 연다
try { v2aMigBoot(); } catch (eMig) {}
