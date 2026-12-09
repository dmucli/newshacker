// newshacker service worker: lets the site be installed as an app and read offline.
// Pages: network first (news should be fresh), the saved copy when offline.
// Fonts and icons: saved copy first, they never change.
var CACHE = "newshacker-v1";
var SHELL = ["./", "./index.html", "./icon.svg", "./icon-192.png"];

self.addEventListener("install", function (event) {
  event.waitUntil(caches.open(CACHE).then(function (cache) { return cache.addAll(SHELL); }));
  self.skipWaiting();
});

self.addEventListener("activate", function (event) {
  event.waitUntil(caches.keys().then(function (keys) {
    return Promise.all(keys.filter(function (k) { return k !== CACHE; }).map(function (k) { return caches.delete(k); }));
  }).then(function () { return self.clients.claim(); }));
});

function save(request, response) {
  if (response && response.ok) {
    var copy = response.clone();
    caches.open(CACHE).then(function (cache) { cache.put(request, copy); });
  }
  return response;
}

self.addEventListener("fetch", function (event) {
  var request = event.request;
  if (request.method !== "GET" || new URL(request.url).origin !== location.origin) return;

  var isPage = request.mode === "navigate" || (request.headers.get("accept") || "").indexOf("text/html") !== -1;
  if (isPage || /\.(xml|webmanifest)$/.test(request.url)) {
    event.respondWith(
      fetch(request).then(function (response) { return save(request, response); }).catch(function () {
        return caches.match(request).then(function (hit) {
          return hit || (isPage ? caches.match("./index.html") : undefined);
        });
      })
    );
    return;
  }
  event.respondWith(caches.match(request).then(function (hit) {
    return hit || fetch(request).then(function (response) { return save(request, response); });
  }));
});
