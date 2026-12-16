
var ROWS = window.SEED_ROWS || [];
var ROW_MAP = new Map();
var DATA_DATE = window.DATA_DATE || "";
var isFullLoaded = false;

var curView = "FILTER";
var curMode = "LIVE";
var curRegion = "ALL";
var curCash = 30000;
var curGoal = "MAX";
var showLimit = 25;
var currentSheetCid = null;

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

function calcRealBurden(d, mode) {
  var extra = d[11] + d[12];
  var isToheo = d[26] === 1;
  if (mode === "GAP") {
    if (isToheo) return -1;
    return d[9] > 0 ? (d[9] + extra) : 0;
  }
  if (isToheo) {
    return Math.round(d[6] * 0.50) + extra;
  }
  return d[10] + extra;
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
  var favs = getFavs();
  var kw = cleanStr(document.getElementById("qInput").value);
  var list = [];

  if (curView === "FAV") {
    list = ROWS.filter(function(d) { return favs.indexOf(d[0]) !== -1; });
  } else if (curView === "SEARCH") {
    if (!kw) {
      list = ROWS.slice(0, 30);
    } else {
      list = ROWS.filter(function(d) {
        var guShort = d[2].replace("구", "").replace("시", "");
        var hay = cleanStr(d[4] + " " + d[2] + d[3] + d[4] + " " + guShort + d[4] + " " + d[3] + d[4]);
        return hay.indexOf(kw) !== -1;
      });
    }
  } else {
    list = ROWS.filter(function(d) {
      if (curRegion !== "ALL" && d[1] !== curRegion) return false;
      var req = calcRealBurden(d, curMode);
      if (req <= 0 || req > curCash) return false;
      if (curGoal === "BARGAIN" && d[13] < 70 && d[17] !== "DROP" && d[17] !== "KB_LOW") return false;
      if (curGoal === "SURGE" && d[17] !== "SURGE" && d[17] !== "KB_TOP") return false;
      if (curGoal === "SAFE" && (d[8] <= 0 || d[8] > 78 || d[21] === "RED")) return false;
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
          if (curRegion !== "ALL" && d[1] !== curRegion) return false;
          var r2 = calcRealBurden(d, curMode);
          return r2 > 0 && r2 <= (curCash + step);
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

    htmlArr.push(
      '<div class="apt-card ' + warnCls + '" data-cid="' + d[0] + '">' +
        '<div class="c-row1">' +
          '<div class="c-loc">' + d[2] + ' ' + d[3] + ' · ' + d[5].toLocaleString() + '세대</div>' +
          '<span class="score-badge ' + sbCls + '">' + sbTxt + '</span>' +
        '</div>' +
        '<div class="c-name">' + d[4] + '</div>' +
        '<div class="c-row2"><span class="c-price">' + fmtEok(d[6]) + '</span>' + okHtml + '</div>' +
        '<div class="c-row3"><span>' + jTxt + ' · ' + rtTxt + '</span>' + tag1 + tag2 + '</div>' +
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

function openSheet(cid) {
  var d = ROW_MAP.get(cid);
  if (!d) return;
  currentSheetCid = cid;

  document.getElementById("shLoc").innerText = d[2] + " " + d[3] + " · " + d[5].toLocaleString() + "세대";
  document.getElementById("shName").innerText = d[4];
  document.getElementById("shArea").innerText = d[25];
  document.getElementById("shSale").innerText = fmtEok(d[6]);

  var isToheo = d[26] === 1;
  if (curMode === "GAP") {
    document.getElementById("shDeductLbl").innerText = isToheo ? "토지거래허가구역 (갭투자 불가)" : "전세 보증금 차감 (KB 전세)";
    document.getElementById("shDeduct").innerText = isToheo ? "실거주 2년 의무" : (d[7] > 0 ? ("-" + fmtEok(d[7])) : "데이터 없음");
  } else if (isToheo) {
    document.getElementById("shDeductLbl").innerText = "규제지역 대출 추정 (LTV 50%)";
    document.getElementById("shDeduct").innerText = "-" + fmtEok(Math.round(d[6] * 0.5));
  } else {
    document.getElementById("shDeductLbl").innerText = "대출 가능액 추정 (LTV 70%)";
    document.getElementById("shDeduct").innerText = "-" + fmtEok(Math.round(d[6] * 0.7));
  }

  document.getElementById("shTax").innerText = "+" + fmtEok(d[11]);
  document.getElementById("shFee").innerText = "+" + fmtEok(d[12]);
  var totalBurden = calcRealBurden(d, curMode);
  document.getElementById("shTotal").innerText = totalBurden === -1 ? "토허제 갭투자 불가 (실거주 선택)" : (totalBurden > 0 ? fmtEok(totalBurden) : "전세 데이터 없음");

  document.getElementById("shScore").innerText = d[13];
  document.getElementById("shPtsDisc").innerText = d[14] + "점";
  document.getElementById("shPtsJ").innerText = d[8] > 0 ? (d[15] + "점") : "0점 (데이터 없음)";
  document.getElementById("shPtsHh").innerText = d[16] + "점";
  document.getElementById("shReason").innerText = d[20] || "KB 일반가 밴드 내 안정 흐름";

  document.getElementById("shJeonse").innerText = d[8] > 0 ? (fmtEok(d[7]) + " (" + d[8] + "%)") : "데이터 없음";
  document.getElementById("shRt").innerText = d[24] > 0 ? (fmtEok(d[24]) + " (" + d[23] + ")") : "데이터 없음";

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
}

function syncSheetFavBtn() {
  var favs = getFavs();
  var btn = document.getElementById("shSaveBtn");
  var isSaved = favs.indexOf(currentSheetCid) !== -1;
  btn.classList.toggle("saved", isSaved);
  btn.innerText = isSaved ? "✓ 관심 단지 저장됨 (해제하려면 탭)" : "관심 단지 저장";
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
rebuildMap();
updateFavBadge();
if (initQ) {
  document.getElementById("qInput").value = initQ;
  setView("SEARCH");
} else {
  renderAll();
}
