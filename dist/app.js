
var ROWS = window.SEED_ROWS || [];
var ROW_MAP = new Map();
var DATA_DATE = window.DATA_DATE || "";
var isFullLoaded = false;


if ("serviceWorker" in navigator) {
  navigator.serviceWorker.register("/sw.js").catch(function() {});
}

var deferredPrompt = null;
window.addEventListener("beforeinstallprompt", function(e) {
  e.preventDefault();
  deferredPrompt = e;
  var btn = document.getElementById("btnNativeInstall");
  if (btn) btn.innerText = "지금 바로 바탕화면에 아이콘 설치하기";
});

function openInstallGuide() {
  var msgEl = document.getElementById("installStatusMsg");
  if (msgEl) {
    var ua = navigator.userAgent.toLowerCase();
    var isInApp = ua.indexOf("kakaotalk") !== -1 || ua.indexOf("instagram") !== -1 || ua.indexOf("barcelona") !== -1 || ua.indexOf("threads") !== -1;
    if (isInApp) {
      msgEl.innerHTML = "⚠️ 현재 <strong>카톡/스레드 내부 브라우저</strong>입니다. 우측 상단(또는 하단) <strong>⋮ → 다른 브라우저로 열기(크롬/삼성 인터넷/Safari)</strong>를 먼저 누르셔야 바탕화면 아이콘이 생성됩니다.";
      msgEl.style.display = "block";
    } else if (!deferredPrompt) {
      msgEl.innerHTML = "ℹ️ 현재 브라우저에서는 아래 <strong>1~2번 순서(메뉴 → 홈 화면에 추가)</strong>로 3초 만에 추가할 수 있습니다.";
      msgEl.style.display = "block";
    } else {
      msgEl.style.display = "none";
    }
  }
  document.getElementById("installModal").classList.add("open");
}
function closeInstallGuide() {
  document.getElementById("installModal").classList.remove("open");
}
function triggerInstallPrompt() {
  if (deferredPrompt) {
    deferredPrompt.prompt();
    deferredPrompt.userChoice.then(function() {
      deferredPrompt = null;
      closeInstallGuide();
    });
  } else {
    alert("카톡/스레드 안에서는 차단됩니다.\n화면 우측 상단(또는 하단) 메뉴(⋮)에서 [다른 브라우저로 열기]를 누른 뒤 [홈 화면에 추가]를 선택해 주세요.");
  }
}

var curView = "FILTER";
var curMode = "LIVE";
var curRegion = "ALL";
var curCash = 30000;
var curHouses = 1;
var curIncome = 10000;
var curNetMonthly = 0;
var curGoal = "MAX";
var showLimit = 25;
var currentSheetCid = null;
var currentSheetRow = null;
var curHh300 = true;
var curFilterCollapsed = false;

function saveFilterState() {
  try {
    var st = { mode: curMode, reg: curRegion, cash: curCash, goal: curGoal, inc: curIncome, net: curNetMonthly, houses: curHouses, hh300: curHh300 ? 1 : 0 };
    localStorage.setItem("jikno_filter_state", JSON.stringify(st));
    var params = new URLSearchParams(location.search);
    params.set("mode", curMode);
    params.set("reg", curRegion);
    params.set("cash", String(curCash));
    params.set("goal", curGoal);
    params.set("houses", String(curHouses));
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
    curMode = params.get("mode") || saved.mode || "LIVE";
    curRegion = params.get("reg") || saved.reg || "ALL";
    curCash = parseInt(params.get("cash") || saved.cash || "30000", 10) || 30000;
    curGoal = params.get("goal") || saved.goal || "MAX";
    var pInc = parseInt(params.get("inc") || saved.inc || "10000", 10);
    if (!isNaN(pInc) && pInc >= 0) curIncome = pInc;
    var pNet = parseInt(params.get("net") || saved.net || "0", 10);
    if (!isNaN(pNet) && pNet >= 0) curNetMonthly = pNet;
    var pHouses = parseInt(params.get("houses") || saved.houses || "1", 10) || 1;
    if (pHouses < 1 || pHouses > 4) pHouses = 1;
    curHouses = pHouses;
    var pHh300 = params.get("hh300");
    if (pHh300 === null) pHh300 = saved.hh300;
    curHh300 = (pHh300 === null || pHh300 === undefined || pHh300 === "") ? true : (String(pHh300) !== "0" && String(pHh300) !== "false");

    document.getElementById("m-LIVE").classList.toggle("active", curMode === "LIVE");
    document.getElementById("m-GAP").classList.toggle("active", curMode === "GAP");
    document.querySelectorAll(".reg-btn").forEach(function(el) {
      el.classList.toggle("active", el.getAttribute("data-r") === curRegion);
    });
    document.querySelectorAll(".goal-btn").forEach(function(el) {
      el.classList.toggle("active", el.getAttribute("data-g") === curGoal);
    });
    document.querySelectorAll(".house-btn").forEach(function(el) {
      el.classList.toggle("active", parseInt(el.getAttribute("data-h"), 10) === curHouses);
    });
    syncHh300Btn();

    var presets = [10000, 20000, 30000, 50000, 100000];
    if (presets.indexOf(curCash) !== -1) {
      document.querySelectorAll(".bud-btn").forEach(function(el) {
        el.classList.toggle("active", parseInt(el.getAttribute("data-v"), 10) === curCash);
      });
      document.getElementById("btnCustomCash").classList.remove("active");
      document.getElementById("customCashWrap").style.display = "none";
    } else {
      document.querySelectorAll(".bud-btn").forEach(function(el) { el.classList.remove("active"); });
      document.getElementById("btnCustomCash").classList.add("active");
      document.getElementById("customCashWrap").style.display = "block";
    }
    document.getElementById("cashNum").value = curCash;
    document.getElementById("cashRange").value = Math.min(150000, Math.max(5000, curCash));
    document.getElementById("customCashLabel").innerText = fmtEok(curCash);
  } catch (e) {}
}


var curSgg = "ALL";
var curAreaF = "ALL";
var curAgeF = "ALL";
var curHhF = 0;
var curPriceF = "ALL";
var curSortF = "DEFAULT";

function matchRegion(d, reg) {
  if (reg === "ALL") return true;
  if (reg === "SEOUL" || reg === "GYEONGGI" || reg === "BUSAN") return d[1] === reg;
  var g = String(d[2] || "");
  if (reg === "DAEGU") return g.indexOf("대구") !== -1;
  if (reg === "DAEJEON") return g.indexOf("대전") !== -1;
  if (reg === "GWANGJU") return g.indexOf("광주") !== -1;
  if (reg === "ULSAN") return g.indexOf("울산") !== -1;
  if (reg === "ETC") {
    return d[1] === "ETC" && g.indexOf("대구") === -1 && g.indexOf("대전") === -1 && g.indexOf("광주") === -1 && g.indexOf("울산") === -1;
  }
  return d[1] === reg;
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
  var m = { ALL: "전국", SEOUL: "서울", METRO: "경기·인천", BUSAN: "부산", DAEGU: "대구", DAEJEON: "대전", GWANGJU: "광주", ULSAN: "울산", LOCAL: "기타 지방", GYEONGGI: "경기" };
  return m[r] || r;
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
  parts.push(regTxt);
  parts.push(filterCashLabel(curCash));
  parts.push(filterHouseLabel(curHouses));
  parts.push(filterIncomeLabel(curIncome));
  if (curGoal !== "MAX") parts.push(filterGoalLabel(curGoal));
  parts.push(curHh300 ? "300세대+" : "300세대 미만 포함");
  var advCnt = 0;
  if (curAreaF !== "ALL") advCnt++;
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
  setFilterCollapsed(true);
  var listEl = document.getElementById("listSection");
  if (listEl) {
    try { listEl.scrollIntoView({ behavior: "smooth", block: "start" }); }
    catch (e) { try { listEl.scrollIntoView(true); } catch (e2) {} }
  }
}
function expandFilterPanel() {
  setFilterCollapsed(false);
  var vf = document.getElementById("viewFilter");
  if (vf) {
    try { vf.scrollIntoView({ behavior: "smooth", block: "start" }); }
    catch (e) { try { vf.scrollIntoView(true); } catch (e2) {} }
  }
}

function onSubFilterChange() {
  curSgg = (document.getElementById("sggSelect") || {}).value || "ALL";
  curAreaF = (document.getElementById("areaSelect") || {}).value || "ALL";
  curAgeF = (document.getElementById("ageSelect") || {}).value || "ALL";
  curHhF = parseInt((document.getElementById("hhSelect") || {}).value || "0", 10) || 0;
  curPriceF = (document.getElementById("priceSelect") || {}).value || "ALL";
  curSortF = (document.getElementById("sortSelect") || {}).value || "DEFAULT";

  var activeCnt = 0;
  if (curAreaF !== "ALL") activeCnt++;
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
  var area = Number(d[25] || 0);
  if (curAreaF === "S" && !(area > 0 && area <= 59.99)) return false;
  if (curAreaF === "M" && !(area > 59.99 && area <= 84.99)) return false;
  if (curAreaF === "L" && !(area > 84.99)) return false;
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
        updateSggOptions();
    renderAll();
  }
};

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
  return hh > 0 ? hh.toLocaleString() + "세대" : "세대수 미확인";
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
  curRegion = r;
  curSgg = "ALL";
  updateSggOptions();
  curSgg = "ALL";
  updateSggOptions();
  document.querySelectorAll(".reg-btn").forEach(function(el) {
    el.classList.toggle("active", el.getAttribute("data-r") === r);
  });
  showLimit = 25;
  renderAll();
}

function setPresetCash(val) {
  curCash = val;
  document.getElementById("cashNum").value = val;
  document.getElementById("cashRange").value = Math.min(150000, Math.max(5000, val));
  document.getElementById("customCashWrap").style.display = "none";
  document.querySelectorAll(".bud-btn").forEach(function(el) {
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
    document.querySelectorAll(".bud-btn").forEach(function(el) { el.classList.remove("active"); });
    document.getElementById("btnCustomCash").classList.add("active");
  }
}

function onCustomCashInput() {
  var v = Math.max(0, parseInt(document.getElementById("cashNum").value, 10) || 0);
  curCash = v;
  document.getElementById("cashRange").value = Math.min(150000, Math.max(5000, v));
  document.getElementById("customCashLabel").innerText = v > 0 ? fmtEok(v) : "0원";
  showLimit = 25;
  renderAll();
}

function onCustomRangeInput() {
  var v = parseInt(document.getElementById("cashRange").value, 10) || 30000;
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

function getMaxLoanMan(saleMan, isToheo) {
  if (!isToheo) return Math.round(saleMan * 0.70);
  var ltv50 = Math.round(saleMan * 0.50);
  var cap = saleMan <= 150000 ? 60000 : (saleMan <= 250000 ? 40000 : 20000);
  return Math.min(ltv50, cap);
}

function calcDynamicAcqTax(priceMan, areaM2, houses, isToheo) {
  var over85 = Number(areaM2 || 84) > 85;
  var rate = 0.011;
  if (houses >= 4) {
    rate = over85 ? 0.134 : 0.124;
  } else if (houses === 3 || (houses === 2 && isToheo)) {
    rate = over85 ? 0.090 : 0.084;
  } else {
    if (priceMan <= 60000) rate = 0.01;
    else if (priceMan <= 90000) rate = ((priceMan / 10000) * 2 / 3 - 3) / 100;
    else rate = 0.03;
    var edu = rate * 0.1;
    var nong = over85 ? 0.002 : 0.0;
    rate = rate + edu + nong;
  }
  return Math.round(priceMan * rate);
}

function calcDynamicLoan(priceMan, isToheo, houses, incomeMan) {
  var ltv = 0.7;
  if (isToheo) {
    ltv = houses === 1 ? 0.5 : 0.0;
  } else {
    ltv = houses === 1 ? 0.7 : 0.6;
  }
  if (ltv <= 0) return 0;
  var ltvCap = Math.floor(priceMan * ltv);
  var regCap = isToheo ? 40000 : 999999;
  var dsrCap = (incomeMan && incomeMan > 0) ? Math.floor(incomeMan * 6.0) : 999999;
  return Math.max(0, Math.min(ltvCap, regCap, dsrCap));
}

function setHouses(h) {
  curHouses = h;
  document.querySelectorAll(".house-btn").forEach(function(el) {
    el.classList.toggle("active", parseInt(el.getAttribute("data-h"), 10) === h);
  });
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

function calcRealBurden(d, mode) {
  var isToheo = d[26] === 1;
  var acqTax = calcDynamicAcqTax(Number(d[6]), Number(d[25] || 84), curHouses, isToheo);
  var extra = acqTax + Number(d[12] || 0);
  if (mode === "GAP") {
    if (isToheo || curHouses >= 3) return -1;
    return d[9] > 0 ? (d[9] + extra) : 0;
  }
  var loan = calcDynamicLoan(Number(d[6]), isToheo, curHouses, curIncome);
  return (Number(d[6]) - loan) + extra;
}

function addExtraCash(addMan) {
  curCash = curCash + addMan;
  document.getElementById("cashNum").value = curCash;
  document.getElementById("cashRange").value = Math.min(150000, Math.max(5000, curCash));
  document.getElementById("customCashLabel").innerText = fmtEok(curCash);
  document.getElementById("customCashWrap").style.display = "block";
  document.querySelectorAll(".bud-btn").forEach(function(el) { el.classList.remove("active"); });
  document.getElementById("btnCustomCash").classList.add("active");
  showLimit = 25;
  renderAll();
}

function renderAll() {
  saveFilterState();
  updateFilterSummary();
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

  if (curView === "FAV") {
    list = ROWS.filter(function(d) { return favs.indexOf(d[0]) !== -1; });
  } else if (curView === "SEARCH") {
    var rawQ = (document.getElementById("qInput").value || "").trim();
    var tokens = rawQ ? rawQ.split(" ").map(cleanStr).filter(Boolean) : [];
    if (tokens.length === 0) {
      list = ROWS.slice(0, 30);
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
      if (curGoal === "BARGAIN" && d[13] < 70 && d[17] !== "DROP" && d[17] !== "KB_LOW") return false;
      if (curGoal === "SURGE" && d[17] !== "SURGE" && d[17] !== "KB_TOP") return false;
      if (curGoal === "SAFE" && (d[8] <= 0 || d[8] > 78 || d[21] === "RED")) return false;
      if (curGoal === "REBOUND") {
        var hasDrop = (d[13] >= 72 || d[17] === "DROP" || d[17] === "KB_LOW");
        var hasSupport = (d[8] >= 58.0 && d[8] <= 78.0 && d[21] !== "RED");
        if (!hasDrop || !hasSupport) return false;
      }
      if (curGoal === "NEWBIG") {
        var yr = d[27] ? parseInt(String(d[27]).slice(0, 4), 10) : 0;
        if (Number(d[5]) < 1000 || yr < 2016) return false;
      }
      return true;
    });
  }

  list.sort(function(a, b) {
    if (b[6] !== a[6]) return b[6] - a[6];
    return b[13] - a[13] || b[5] - a[5];
  });

  var statText = "";
  if (curView === "FAV") {
    statText = "저장한 관심 단지 " + list.length + "개";
  } else if (curView === "SEARCH") {
    statText = kw ? ("검색 결과 " + list.length.toLocaleString() + "개 단지") : "인기 대단지 TOP 30 · 단지명·구·동을 입력하세요";
  } else {
    var modeTxt = (curMode === "LIVE") ? "실거주" : "전세 낀 갭";
    var maxPrcTxt = list.length > 0 ? (" · 최대 " + fmtEok(list[0][6]) + " 가능") : "";
    statText = modeTxt + " " + fmtEok(curCash) + " 이하" + maxPrcTxt + " (" + list.length.toLocaleString() + "개)" + (isFullLoaded ? "" : " · 로딩중");
  }
  document.getElementById("statusLine").innerText = statText;
  var applyBtnEl = document.getElementById("filterApplyBtn");
  if (applyBtnEl) {
    applyBtnEl.innerText = (curView === "FILTER" ? ("✓ 조건 적용하고 단지 목록 보기 (" + list.length.toLocaleString() + "개)") : "✓ 조건 적용하고 단지 목록 보기");
  }

  var container = document.getElementById("cardList");
  if (list.length === 0) {
    if (curView === "FAV") {
      container.innerHTML = '<div class="empty-card"><h3>저장한 관심 단지가 없습니다</h3><p>마음에 드는 단지를 눌러 상세 화면에서 [관심 단지 저장]을 눌러보세요.</p></div>';
    } else if (curView === "SEARCH") {
      container.innerHTML = '<div class="empty-card"><h3>검색 결과가 없습니다</h3><p>띄어쓰기 없이 단지명이나 구·동 이름으로 다시 검색해 보세요.</p></div>';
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
          if (curGoal === "BARGAIN" && d[13] < 70 && d[17] !== "DROP" && d[17] !== "KB_LOW") return false;
          if (curGoal === "SURGE" && d[17] !== "SURGE" && d[17] !== "KB_TOP") return false;
          if (curGoal === "SAFE" && (d[8] <= 0 || d[8] > 78 || d[21] === "RED")) return false;
          if (curGoal === "REBOUND") {
            var hasDrop = (d[13] >= 72 || d[17] === "DROP" || d[17] === "KB_LOW");
            var hasSupport = (d[8] >= 58.0 && d[8] <= 78.0 && d[21] !== "RED");
            if (!hasDrop || !hasSupport) return false;
          }
          if (curGoal === "NEWBIG") {
            var yr = d[27] ? parseInt(String(d[27]).slice(0, 4), 10) : 0;
            if (Number(d[5]) < 1000 || yr < 2016) return false;
          }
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
    var rtTxt = d[23] ? ("거래 " + d[23]) : "최근 거래 없음";
    var tag1Cls = (d[17] === "SURGE" || d[17] === "KB_TOP") ? "surge" : (d[17] === "DROP" ? "drop" : "");
    var tag1 = d[18] ? ('<span class="r-tag ' + tag1Cls + '">' + d[18] + '</span>') : "";
    var tag2 = d[19] ? ('<span class="r-tag">' + d[19] + '</span>') : "";

    var ymStr = fmtBuiltYear(d[27]);
    var specTxt = "전용 " + d[25] + "㎡" + (ymStr ? (" · " + ymStr) : "");
    var srcNote = String(d[0]).indexOf("RT_") === 0 ? "실거래 기준 추정 · 호가 아님" : "KB시세 추정 · 실제 호가 아님";
    var payBadge = "";
    if (curMode === "LIVE") {
      var psi = calcStressInfo(d);
      if (psi) {
        if (!psi.hasLoan) {
          payBadge = '<span class="pay-badge pay-none">현금 매수 · 월 원리금 없음</span>';
        } else if (!psi.hasNet) {
          payBadge = '<span class="pay-badge pay-none">월 ' + psi.m4.toLocaleString() + '만 (소득 미입력)</span>';
        } else {
          payBadge = '<span class="pay-badge ' + psi.cls + '" title="' + psi.fullTxt + '">월 ' + psi.m4.toLocaleString() + '만 (' + psi.pct + '% · ' + psi.shortTxt + ')</span>';
        }
      }
    }
    htmlArr.push(
      '<div class="apt-card ' + warnCls + '" data-cid="' + d[0] + '">' +
        '<div class="c-row1">' +
          '<div class="c-loc">' + d[2] + ' ' + d[3] + (d[5] > 0 ? (' · ' + d[5].toLocaleString() + '세대') : '') + ' · ' + specTxt + '</div>' +
          '<span class="score-badge ' + sbCls + '">' + sbTxt + '</span>' +
        '</div>' +
        '<div class="c-name">' + d[4] + '</div>' +
        '<div class="c-row2"><span class="c-price">' + fmtEok(d[6]) + '</span>' + okHtml + payBadge + '</div>' +
        '<div class="c-row3"><span class="kb-est-note">' + srcNote + '</span><span>' + jTxt + ' · ' + rtTxt + '</span>' + tag1 + tag2 + '</div>' +
      '</div>'
    );
  }
  container.innerHTML = htmlArr.join("");
  document.getElementById("moreBtn").style.display = list.length > showLimit ? "block" : "none";
}

function loadMore() {
  showLimit += 25;
  renderAll();
}


function calcPMTMan(loanMan, annualRatePct, years) {
  if (!loanMan || loanMan <= 0) return 0;
  var r = (annualRatePct / 100) / 12;
  var n = (years || 30) * 12;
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
  var ltvPct = isToheo ? (curHouses === 1 ? 50 : 0) : (curHouses === 1 ? 70 : 60);
  if (ltvPct <= 0) return { hasLoan: false, hasNet: false, m4: 0, pct: 0, cls: "pay-none", shortTxt: "대출 제한", fullTxt: "규제지역 다주택 대출 제한 (LTV 0%)" };
  var loan = calcDynamicLoan(Number(d[6]), isToheo, curHouses, curIncome);
  var netMan = curNetMonthly > 0 ? curNetMonthly : estimateNetMonthlyMan(curIncome);
  if (!loan || loan <= 0) return { hasLoan: false, hasNet: netMan > 0, m4: 0, pct: 0, cls: "pay-none", shortTxt: "대출 없음", fullTxt: "대출 없음 · 현금 매수" };
  var m4 = Math.round(calcPMTMan(loan, 4.0, 30));
  var m6 = Math.round(calcPMTMan(loan, 6.0, 30));
  if (!netMan || netMan <= 0) return { hasLoan: true, hasNet: false, m4: m4, pct: 0, cls: "pay-none", shortTxt: "소득 미입력", fullTxt: "월 " + m4.toLocaleString() + "만 원 (연소득 미입력)" };
  var p4 = Math.round((m4 / netMan) * 100);
  var p6 = Math.round((m6 / netMan) * 100);
  var jd = judgeStress(p4, p6);
  var cls = "pay-warn", shortTxt = "주의";
  if (p4 <= 25 && p6 <= 32) { cls = "pay-safe"; shortTxt = "안정"; }
  else if (p4 <= 35 && p6 <= 42) { cls = "pay-warn"; shortTxt = "주의"; }
  else if (p4 <= 42) { cls = "pay-press"; shortTxt = "압박"; }
  else { cls = "pay-risk"; shortTxt = "위험"; }
  return { hasLoan: true, hasNet: true, m4: m4, pct: p4, cls: cls, shortTxt: shortTxt, fullTxt: jd.txt };
}

function selectSheetType(cid, idx) {
  var d = ROW_MAP.get(cid);
  if (!d || !Array.isArray(d[28]) || !d[28][idx]) return;
  var t = d[28][idx];
  var area = t[0], sale = t[2], lease = t[3];
  var clone = d.slice();
  clone[6] = sale;
  clone[7] = lease;
  clone[9] = lease > 0 ? Math.max(0, sale - lease) : 0;
  clone[25] = area;
  if (t.length >= 6) {
    clone[23] = t[4] || "";
    clone[24] = Number(t[5]) > 0 ? Number(t[5]) : 0;
  }
  openSheet(cid, clone, idx);
}

function openSheet(cid, overrideRow, activeTypeIdx) {
  var base = ROW_MAP.get(cid);
  var d = overrideRow || base;
  if (!d) return;
  currentSheetCid = cid;
  currentSheetRow = d;

  var typesWrap = document.getElementById("shTypes");
  if (typesWrap) {
    var tlist = (base && Array.isArray(base[28])) ? base[28] : [];
    if (tlist.length > 1) {
      var curIdx = (typeof activeTypeIdx === "number") ? activeTypeIdx : -1;
      if (curIdx === -1) {
        for (var ti = 0; ti < tlist.length; ti++) {
          if (Math.abs(Number(tlist[ti][0]) - Number(base[25])) < 0.2) { curIdx = ti; break; }
        }
        if (curIdx === -1) curIdx = 0;
      }
      var chipHtml = "";
      var seenTypeLabels = {};
      for (var ci = 0; ci < tlist.length; ci++) {
        var tp = tlist[ci];
        if (!tp) continue;
        var typeLabel = tp[0] + "㎡ (" + tp[1] + "평)";
        if (seenTypeLabels[typeLabel]) continue;
        seenTypeLabels[typeLabel] = true;
        var isAct = ci === curIdx;
        var st = isAct
          ? "background:#FBBF24;color:#0F172A;border:1px solid #FBBF24;"
          : "background:#1E293B;color:#CBD5E1;border:1px solid #334155;";
        chipHtml += '<button type="button" onclick="selectSheetType(\'' + cid + '\',' + ci + ')" style="padding:4px 9px;border-radius:999px;font-size:12px;font-weight:800;cursor:pointer;' + st + '">' + typeLabel + '</button>';
      }
      typesWrap.innerHTML = chipHtml;
      typesWrap.style.display = "flex";
    } else {
      typesWrap.innerHTML = "";
      typesWrap.style.display = "none";
    }
  }

  document.getElementById("shLoc").innerText = d[2] + " " + d[3] + " · " + fmtHhCount(d[5]);
  document.getElementById("shName").innerText = d[4];
  document.getElementById("shArea").innerText = d[25];
  document.getElementById("shSale").innerText = fmtEok(d[6]);

  var linkQuery = [d[2], d[3], d[4]].filter(Boolean).join(" ");
  var encLinkQuery = encodeURIComponent(linkQuery);
  var naverLink = document.getElementById("shLinkNaver");
  if (naverLink) naverLink.href = "https://m.land.naver.com/search/result/" + encLinkQuery;
  var hogangLink = document.getElementById("shLinkHogang");
  if (hogangLink) hogangLink.href = "https://hogangnono.com/search?q=" + encLinkQuery;
  var kakaoLink = document.getElementById("shLinkKakao");
  if (kakaoLink) kakaoLink.href = "https://map.kakao.com/?q=" + encLinkQuery;

  var isToheo = d[26] === 1;
  var dynLoan = calcDynamicLoan(Number(d[6]), isToheo, curHouses, curIncome);
  var dynTax = calcDynamicAcqTax(Number(d[6]), Number(d[25] || 84), curHouses, isToheo);
  var ltvPct = isToheo ? (curHouses === 1 ? 50 : 0) : (curHouses === 1 ? 70 : 60);
  var dsrNote = curIncome > 0 ? (" · DSR " + fmtEok(curIncome)) : "";

  if (curMode === "GAP") {
    var gapBlocked = isToheo || curHouses >= 3;
    document.getElementById("shDeductLbl").innerText = isToheo ? "토지거래허가구역 (갭투자 불가)" : (curHouses >= 3 ? "다주택(3주택+) 갭투자 제한" : "전세 보증금 차감 (KB 전세)");
    document.getElementById("shDeduct").innerText = gapBlocked ? "매수 제한" : (d[7] > 0 ? ("-" + fmtEok(d[7])) : "데이터 없음");
  } else if (ltvPct <= 0) {
    document.getElementById("shDeductLbl").innerText = "규제지역 다주택 대출 제한 (LTV 0%)";
    document.getElementById("shDeduct").innerText = "-0만 원";
  } else {
    var regTag = isToheo ? "규제" : "비규제";
    document.getElementById("shDeductLbl").innerText = regTag + " 대출 추정 (" + curHouses + "주택 LTV " + ltvPct + "%" + dsrNote + ")";
    document.getElementById("shDeduct").innerText = "-" + fmtEok(dynLoan);
  }

  var over85 = Number(d[25] || 84) > 85;
  var taxDesc = "1주택 기본";
  if (curHouses >= 4) taxDesc = "4주택+ 중과 " + (over85 ? "13.4%" : "12.4%");
  else if (curHouses === 3 || (curHouses === 2 && isToheo)) taxDesc = curHouses + "주택 중과 " + (over85 ? "9.0%" : "8.4%");
  else if (curHouses === 2) taxDesc = "비규제 2주택 일반";
  var taxLblEl = document.getElementById("shTaxLbl");
  if (taxLblEl) taxLblEl.innerText = "취득세 추정 (" + taxDesc + ")";
  document.getElementById("shTax").innerText = "+" + fmtEok(dynTax);
  document.getElementById("shFee").innerText = "+" + fmtEok(d[12]);
  var totalBurden = calcRealBurden(d, curMode);
  document.getElementById("shTotal").innerText = totalBurden === -1 ? "토허제 갭투자 불가 (실거주 선택)" : (totalBurden > 0 ? fmtEok(totalBurden) : "전세 데이터 없음");

  document.getElementById("shScore").innerText = d[13];
  document.getElementById("shPtsDisc").innerText = d[14] + "점";
  if (d[8] <= 0) {
    document.getElementById("shPtsJ").innerText = "0점 (데이터 없음)";
  } else if (d[8] >= 80) {
    document.getElementById("shPtsJ").innerText = Math.min(d[15], 10) + "점 (전세가율 80%+ 주의)";
  } else {
    document.getElementById("shPtsJ").innerText = d[15] + "점";
  }
  document.getElementById("shPtsHh").innerText = d[5] > 0 ? (d[16] + "점") : "세대수 미확인 (미산정)";
  document.getElementById("shReason").innerText = d[20] || "KB 일반가 밴드 내 안정 흐름";

  document.getElementById("shJeonse").innerText = d[8] > 0 ? (fmtEok(d[7]) + " (" + d[8] + "%)") : "데이터 없음";
  document.getElementById("shRt").innerText = d[24] > 0 ? (fmtEok(d[24]) + " (" + d[23] + ")") : "데이터 없음";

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
    document.getElementById("shStBase").innerText = loanForStress > 0 ? ("월 " + m4.toLocaleString() + "만 원 (실수령액의 " + p4 + "%)") : "대출 없음 (갭투자/제한)";
    document.getElementById("shStP1").innerText = loanForStress > 0 ? ("월 " + m5.toLocaleString() + "만 원 (" + p5 + "% · +" + (m5 - m4).toLocaleString() + "만)") : "-";
    document.getElementById("shStP2").innerText = loanForStress > 0 ? ("월 " + m6.toLocaleString() + "만 원 (" + p6 + "% · +" + (m6 - m4).toLocaleString() + "만)") : "-";
    var stVerdict = document.getElementById("shStVerdict");
    stVerdict.innerText = loanForStress > 0 ? jd.txt : "전세·현금 중심 거래 (월 원리금 없음)";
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
    ctx.fillText("APT RADAR · 살 수 있고, 버틸 수 있는 집 판정", 162, 116);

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
    ctx.font = "700 29px sans-serif";
    ctx.fillText(d[2] + " " + d[3] + (Number(d[5] || 0) > 0 ? (" · " + Number(d[5]).toLocaleString() + "세대") : "") + " · 전용 " + d[25] + "㎡" + ymTxt, 68, 276);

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
    var isToheo = Number(d[26]) === 1;
    var dynTax = calcDynamicAcqTax(Number(d[6]), Number(d[25] || 84), hNow, isToheo);
    var dynBroker = Number(d[12] || 0);
    var maxLoan = calcDynamicLoan(Number(d[6]), isToheo, hNow, incNow);
    var reqCash = 0;
    if (modeNow === "GAP") {
      reqCash = (isToheo || hNow >= 3) ? -1 : (Number(d[6]) - Number(d[14]) + dynTax + dynBroker);
    } else {
      reqCash = Number(d[6]) - maxLoan + dynTax + dynBroker;
    }
    var ltvPct = isToheo ? (hNow === 1 ? 50 : 0) : (hNow === 1 ? 70 : 60);
    var modeLabel = modeNow === "GAP"
      ? ("갭투자 · " + hNow + "주택")
      : (hNow + "주택 · LTV " + ltvPct + "%" + (incNow > 0 ? (" · 연소득 " + fmtCardEok(incNow)) : ""));

    ctx.fillStyle = "#94A3B8";
    ctx.font = "700 26px sans-serif";
    ctx.fillText("KB 매매 일반가 (추정)", 108, 380);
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

    var loanMan = modeNow === "GAP" ? Number(d[14]) : maxLoan;
    var loanDesc = modeNow === "GAP" ? ("전세보증금 -" + fmtCardEok(d[14])) : ("대출차감 -" + fmtCardEok(loanMan));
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
    var rtMain = Number(d[24]) > 0 ? fmtCardEok(d[24]) : "최근 거래 없음";
    var rtSub = Number(d[24]) > 0 && d[23] ? ("(" + d[23] + ")") : "";
    var statusTxt = d[20] ? String(d[20]) : "KB 일반가 밴드 내 안정";
    var metrics = [
      { lbl: "급매 저평가 점수", val: d[13] + "점 / 100점", sub: "", col: Number(d[13]) >= 75 ? "#38BDF8" : "#F8FAFC" },
      { lbl: "KB 전세가 · 전세가율", val: jeonseTxt, sub: "", col: (Number(d[8]) >= 58 && Number(d[8]) <= 78) ? "#34D399" : (Number(d[8]) >= 80 ? "#F87171" : "#F8FAFC") },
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

    var cashNow = (typeof curCash !== "undefined") ? Number(curCash) : 30000;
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

    var fileName = "직노20퍼센트_아파트레이더_" + d[2] + "_" + rawName.replace(/\s+/g, "") + ".png";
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
}

document.getElementById("cardList").addEventListener("click", function(e) {
  var card = e.target.closest(".apt-card");
  if (card) {
    var cid = card.getAttribute("data-cid");
    if (cid) openSheet(cid);
  }
});

var initQ = new URLSearchParams(location.search).get("q");
var initParams = new URLSearchParams(location.search);
var hasFilterQuery = ["mode", "reg", "cash", "goal", "inc", "net", "houses", "hh300"].some(function(k) { return initParams.has(k); });
restoreFilterState();
rebuildMap();
updateSggOptions();
updateFavBadge();
if (initQ) {
  document.getElementById("qInput").value = initQ;
  setView("SEARCH");
} else {
  curFilterCollapsed = hasFilterQuery;
  updateFilterSummary();
  renderAll();
}
