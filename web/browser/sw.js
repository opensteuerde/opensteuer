// Service worker of the browser edition. vite.config.ts fills in the version and the files of the build.
// It knows only the files of the program; the data of the person never pass through here.

const VERSION = '__VERSION__';
const FILES = __FILES__;
const PREFIX = 'opensteuer-page-';
/** Addresses of the host itself: its login and its services. They always go over the network. */
const HOST = /^\/(oauth2|ki|passkey)(\/|$)|^\/host\.json$/;
const PAGE = new URL('./', self.location.href).href;

self.addEventListener('install', (event) => {
  // Past the cache of the browser, so that an old file never gets into a new version.
  const requests = FILES.map((file) => new Request(new URL(file, PAGE), { cache: 'reload' }));
  event.waitUntil(caches.open(PREFIX + VERSION).then((cache) => cache.addAll(requests)));
});

self.addEventListener('message', (event) => {
  if (event.data === 'take over') void self.skipWaiting();
});

self.addEventListener('activate', (event) => {
  const old = (name) => name.startsWith(PREFIX) && name !== PREFIX + VERSION;
  event.waitUntil(caches.keys().then((names) => Promise.all(names.filter(old).map((name) => caches.delete(name)))));
});

self.addEventListener('fetch', (event) => {
  const { request } = event;
  if (request.method !== 'GET' || !request.url.startsWith(PAGE) || HOST.test(new URL(request.url).pathname)) return;
  // Every address of the app is the same page; only the frame that asks a language model is a file of its own.
  const wanted = request.mode === 'navigate' && request.destination !== 'iframe' ? PAGE : request;
  event.respondWith(caches.match(wanted).then((known) => known ?? fetch(request)));
});
