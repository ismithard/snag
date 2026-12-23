/// <reference lib="webworker" />
import { cleanupOutdatedCaches, createHandlerBoundToURL, precacheAndRoute } from "workbox-precaching";
import { NavigationRoute, registerRoute } from "workbox-routing";
import { CacheFirst } from "workbox-strategies";
import { ExpirationPlugin } from "workbox-expiration";

declare const self: ServiceWorkerGlobalScope;

// Offline shell: the built app is precached, every navigation gets index.html.
precacheAndRoute(self.__WB_MANIFEST);
cleanupOutdatedCaches();
registerRoute(new NavigationRoute(createHandlerBoundToURL("/index.html"), { denylist: [/^\/api\//] }));

// Listing photos: keep recent ones so the feed scrolls fast and works on a bad signal.
registerRoute(
  ({ request, url }) => request.destination === "image" && url.origin !== self.location.origin,
  new CacheFirst({
    cacheName: "listing-photos",
    plugins: [new ExpirationPlugin({ maxEntries: 400, maxAgeSeconds: 7 * 86400 })],
  }),
);

self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (e) => e.waitUntil(self.clients.claim()));

interface DealPush {
  title: string;
  body: string;
  url?: string;
  image?: string | null;
  tag?: string;
}

self.addEventListener("push", (event) => {
  let data: DealPush = { title: "Snag", body: "New deal found" };
  try {
    data = { ...data, ...(event.data?.json() as DealPush) };
  } catch {
    data.body = event.data?.text() ?? data.body;
  }
  event.waitUntil(
    (async () => {
      await self.registration.showNotification(data.title, {
        body: data.body,
        icon: "/icons/icon-192.png",
        badge: "/icons/badge-96.png",
        tag: data.tag,
        data: { url: data.url ?? "/" },
        ...(data.image ? { image: data.image } : {}),
      } as NotificationOptions);
      // Home Screen badge = deals waiting in Notification Center. Cleared when the app opens.
      const nav = self.navigator as WorkerNavigator & { setAppBadge?: (n?: number) => Promise<void> };
      const waiting = (await self.registration.getNotifications()).length;
      await nav.setAppBadge?.(Math.max(1, waiting)).catch(() => undefined);
    })(),
  );
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const url = new URL((event.notification.data as { url?: string })?.url ?? "/", self.location.origin).href;
  event.waitUntil(
    (async () => {
      const all = await self.clients.matchAll({ type: "window", includeUncontrolled: true });
      for (const c of all) {
        if ("focus" in c) {
          await (c as WindowClient).navigate(url).catch(() => undefined);
          return (c as WindowClient).focus();
        }
      }
      return self.clients.openWindow(url);
    })(),
  );
});
