const C = "w2w-v4";
const SHELL = ["./", "index.html", "data.js", "channels.js", "logo.png", "manifest.json", "media/icon-192.png", "media/icon-512.png"];
self.addEventListener("install", e => {
  e.waitUntil(caches.open(C).then(c => c.addAll(SHELL)).then(() => self.skipWaiting()));
});
self.addEventListener("activate", e => {
  e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== C).map(k => caches.delete(k)))).then(() => self.clients.claim()));
});
self.addEventListener("fetch", e => {
  const u = new URL(e.request.url);
  if (e.request.method !== "GET" || u.origin !== location.origin) return;
  // الصفحة نفسها والجدول: نجيب الأحدث الأول (عشان أي تعديل يوصل للمستخدم فورًا)
  const isHtml = e.request.mode === "navigate" || /\.html?$|\/$/.test(u.pathname);
  if (isHtml) {
    e.respondWith(fetch(e.request).then(r => { const cp = r.clone(); caches.open(C).then(c => c.put(e.request, cp)); return r; })
      .catch(() => caches.match(e.request).then(r => r || caches.match("index.html"))));
    return;
  }
  if (/\.json$/.test(u.pathname) || /data\.js$/.test(u.pathname)) {
    e.respondWith(fetch(e.request).then(r => { const cp = r.clone(); caches.open(C).then(c => c.put(e.request, cp)); return r; })
      .catch(() => caches.match(e.request).then(r => r || caches.match("index.html"))));
    return;
  }
  e.respondWith(caches.match(e.request).then(r => r || fetch(e.request).then(res => {
    const cp = res.clone(); caches.open(C).then(c => c.put(e.request, cp)); return res;
  }).catch(() => e.request.mode === "navigate" ? caches.match("index.html") : Response.error())));
});
