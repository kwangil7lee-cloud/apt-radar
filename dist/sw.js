/* 내집컷(naejipcut · 구 apt-radar) 서비스 워커
 * 원칙
 *  - /api/* (건의사항·이벤트 집계)는 절대 캐시하지 않고 네트워크로 그대로 통과시킨다.
 *  - HTML(/, /index.html, /apt/*.html)은 시세·실거래가 매일 바뀌므로 Network-First.
 *    네트워크가 실패(오프라인)할 때만 캐시로 응답한다.
 *  - 아이콘·매니페스트 같은 정적 파일만 가볍게 캐시한다.
 *  - app.js·data.js 등 나머지 요청은 브라우저 기본 처리(캐시 개입 없음).
 */
var APT_RADAR_STATIC_CACHE = "apt-radar-static-v2";
var APT_RADAR_HTML_CACHE = "apt-radar-html-v1";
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
