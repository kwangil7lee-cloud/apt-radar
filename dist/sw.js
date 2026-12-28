/* 내집컷(naejipcut · 구 apt-radar) 서비스 워커
 * 원칙
 *  - /api/* (건의사항·이벤트 집계)는 절대 캐시하지 않고 네트워크로 그대로 통과시킨다.
 *  - HTML(/, /index.html, /apt/*.html)은 시세·실거래가 매일 바뀌므로 Network-First.
 *    네트워크가 실패(오프라인)할 때만 캐시로 응답한다.
 *  - 아이콘·매니페스트 같은 정적 파일만 가볍게 캐시한다.
 *  - app.js·data.js 등 나머지 요청은 브라우저 기본 처리(캐시 개입 없음).
 *  - 47행: '오늘의 변동' 웹 푸시 — push 수신(showNotification) · notificationclick(앱 열기)
 */
var APT_RADAR_STATIC_CACHE = "apt-radar-static-v3";
var APT_RADAR_HTML_CACHE = "apt-radar-html-v2";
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
