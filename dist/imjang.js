var IMJANG_CONFIG = {"lsKey":"naejipcut_imjang_v1","items":["채광·방향","뷰·동간 거리","소음","수압·배수","곰팡이·결로","누수 흔적","창호·바닥","엘리베이터·복도","저녁 주차","실제 도보 동선"],"requiredItems":["곰팡이·결로","누수 흔적","저녁 주차"],"ratings":[["good","좋음"],["mid","보통"],["bad","나쁨"]],"photoSpots":["거실 뷰","베란다 모서리","화장실 천장","복도","저녁 주차장"],"questions":["현재 호가와 협의 가능 폭은 어느 정도인가요?","전세 시세와 전세가율은 어떻게 되나요?","입주 시기와 임대차 현황(보증금·만기)은 어떤가요?","관리비·장기수선충당금·최근 수리 내역은요?","누수·결로·소음 이력이 있는 세대인가요?","1세대당 주차 대수와 저녁 주차 상황은요?","취득세·중개보수 포함 실제 필요 자금은 얼마인가요?"],"localNote":"이 기기 브라우저에만 저장돼요","photoNote":"사진은 이 기기에만 저장 · 서버 업로드 없음","signalNote":"채광·소음·주차는 방문 시간대에 따라 달라져요. 누수·결로 흔적, 관리비·장기수선충당금, 입주 시기·잔금 조건은 가격 협의의 근거가 될 수 있어요. 내집컷은 현장에서 확인할 포인트만 정리해요."};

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
