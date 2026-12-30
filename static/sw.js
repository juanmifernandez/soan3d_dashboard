/* Service Worker de SOAN 3D
 * Estrategia: network-first con fallback a caché.
 *  - GET same-origin: intenta red; si falla (sin conexión en mercadillo),
 *    devuelve la copia en caché de la última carga.
 *  - POST y demás: NO se interceptan (las ventas van siempre a la red).
 */
const CACHE = "soan3d-cache-v1";

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(CACHE).then((c) => c.add("/ventas/registrar").catch(() => null)));
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k)))
    )
  );
});

self.addEventListener("fetch", (event) => {
  const req = event.request;
  if (req.method !== "GET") return;

  // Solo se cachean respuestas válidas del mismo origen
  const esMismoOrigen = new URL(req.url).origin === self.location.origin;

  event.respondWith(
    fetch(req)
      .then((res) => {
        if (res.ok && esMismoOrigen) {
          const copia = res.clone();
          caches.open(CACHE).then((c) => c.put(req, copia)).catch(() => null);
        }
        return res;
      })
      .catch(() => {
        if (esMismoOrigen) {
          return caches.match(req).catch(() => Response.error());
        }
        return Response.error();
      })
  );
});