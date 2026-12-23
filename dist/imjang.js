var IMJANG_CONFIG = {"lsKey":"naejipcut_imjang_v1","items":["채광·방향","뷰·동간 거리","소음","수압·배수","곰팡이·결로","누수 흔적","창호·바닥","엘리베이터·복도","저녁 주차","실제 도보 동선"],"requiredItems":["곰팡이·결로","누수 흔적","저녁 주차"],"ratings":[["good","좋음"],["mid","보통"],["bad","나쁨"]],"photoSpots":["거실 뷰","베란다 모서리","화장실 천장","복도","저녁 주차장"],"questions":["현재 호가와 협의 가능 폭은 어느 정도인가요?","전세 시세와 전세가율은 어떻게 되나요?","입주 시기와 임대차 현황(보증금·만기)은 어떤가요?","관리비·장기수선충당금·최근 수리 내역은요?","누수·결로·소음 이력이 있는 세대인가요?","1세대당 주차 대수와 저녁 주차 상황은요?","취득세·중개보수 포함 실제 필요 자금은 얼마인가요?"],"localNote":"이 기기 브라우저에만 저장돼요","photoNote":"사진은 이 기기에만 저장 · 서버 업로드 없음","signalNote":"채광·소음·주차는 방문 시간대에 따라 달라져요. 누수·결로 흔적, 관리비·장기수선충당금, 입주 시기·잔금 조건은 가격 협의의 근거가 될 수 있어요. 내집컷은 현장에서 확인할 포인트만 정리해요."};

(function () {
  "use strict";
  var CFG = IMJANG_CONFIG;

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
  function applyRating(cid, idx, rating) {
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
      store[String(cid == null ? "" : cid)] = state;
      saveStore(store);
    }
    return { changed: changed, firstCheck: firstCheck, count: ratingCount(state), state: state };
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

    var initialState = getCidState(loadStore(), D.cid);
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
              '<div class="ij-card"><h3>06. 사진 찍을 자리 5곳</h3><div class="ij-photo"><div class="ij-photo-grid">' + spotsHtml + '</div><div class="ij-note">' + esc(CFG.photoNote) + '</div></div></div>' +
              '<div class="ij-card ij-signal"><h3>07. 추가 확인·협상 신호</h3><p>' + esc(CFG.signalNote) + '</p></div>' +
            '</section>' +
          '</div>' +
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
    buildSheetHtml: buildSheetHtml
  };
  if (typeof window !== "undefined") window.NaejipcutImjangCore = Core;
  if (typeof document === "undefined") return;

  var dataEl = document.getElementById("imjangData");
  var ctaBtn = document.getElementById("imjangCta");
  var mount = document.getElementById("imjangMount");
  if (!dataEl || !ctaBtn || !mount) return;
  var D = {};
  try { D = JSON.parse(dataEl.textContent || dataEl.innerText || "{}"); } catch (e) { return; }
  if (!D || !D.cid) return;

  var rendered = false, opened = false, closeTimer = null, copyTimer = null;
  var backdrop, sheetEl, tabPrep, tabCheck, panelPrep, panelCheck, listEl, progressEl, copyBtn, copyLabel, copyStatus, closeBtn;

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

  function renderSheet() {
    mount.innerHTML = buildSheetHtml(D);
    backdrop = document.getElementById("imjangBackdrop");
    sheetEl = document.getElementById("imjangSheet");
    tabPrep = document.getElementById("ijTabBtnPrep");
    tabCheck = document.getElementById("ijTabBtnCheck");
    panelPrep = document.getElementById("ijPanelPrep");
    panelCheck = document.getElementById("ijPanelCheck");
    listEl = document.getElementById("ijList");
    progressEl = document.getElementById("ijProgress");
    copyBtn = document.getElementById("ijCopyBtn");
    copyLabel = document.getElementById("ijCopyLabel");
    copyStatus = document.getElementById("ijCopyStatus");
    closeBtn = document.getElementById("ijClose");
    if (!backdrop || !sheetEl) return;
    backdrop.addEventListener("click", function (e) { if (e.target === backdrop) closeSheet(); });
    if (closeBtn) closeBtn.addEventListener("click", closeSheet);
    if (tabPrep) tabPrep.addEventListener("click", function () { selectTab("prep"); });
    if (tabCheck) tabCheck.addEventListener("click", function () { selectTab("check"); });
    if (listEl) listEl.addEventListener("click", onListClick);
    if (copyBtn) copyBtn.addEventListener("click", onCopyClick);
    document.addEventListener("keydown", function (e) { if (e.key === "Escape" && opened) closeSheet(); });
    rendered = true;
  }

  function selectTab(tab) {
    var showCheck = tab === "check";
    if (tabPrep) { tabPrep.className = "ij-tab" + (showCheck ? "" : " is-active"); tabPrep.setAttribute("aria-selected", showCheck ? "false" : "true"); }
    if (tabCheck) { tabCheck.className = "ij-tab" + (showCheck ? " is-active" : ""); tabCheck.setAttribute("aria-selected", showCheck ? "true" : "false"); }
    if (panelPrep) panelPrep.hidden = showCheck;
    if (panelCheck) panelCheck.hidden = !showCheck;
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
    var res = applyRating(D.cid, btn.getAttribute("data-idx"), btn.getAttribute("data-rating"));
    if (!res.changed) return;
    applyStateToDom();
    if (res.firstCheck) track("imjang_check", {});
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
    applyStateToDom();
    if (closeTimer) { clearTimeout(closeTimer); closeTimer = null; }
    backdrop.hidden = false;
    if (backdrop.classList) backdrop.classList.add("is-open");
    document.documentElement.classList.add("ij-lock");
    ctaBtn.setAttribute("aria-expanded", "true");
    opened = true;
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
    if (String(location.hash || "").toLowerCase() === "#imjang") openSheet("hash");
  }

  ctaBtn.addEventListener("click", function () { openSheet("cta"); });
  window.addEventListener("hashchange", maybeOpenFromHash);
  maybeOpenFromHash();
})();
