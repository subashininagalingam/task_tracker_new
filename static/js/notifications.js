(function () {
  "use strict";

  const root = document.body;
  if (!root || root.dataset.authenticated !== "true") return;

  const POLL_URL = "/notifications/poll/";
  const PUSH_KEY_URL = "/push/public-key/";
  const PUSH_SUBSCRIBE_URL = "/push/subscribe/";
  const POLL_INTERVAL_MS = 15000;
  const LAST_ID_KEY = "tt_last_notification_id";

  function getCsrfToken() {
    const match = document.cookie.match(/csrftoken=([^;]+)/);
    return match ? match[1] : "";
  }

  function updateBadge(count) {
    const badge = document.querySelector('[data-notification-badge]');
    if (!badge) return;
    if (count > 0) {
      badge.textContent = count;
      badge.style.display = "";
    } else {
      badge.style.display = "none";
    }
  }

  // Just keeps the sidebar "unread" badge fresh without a page reload.
  // Actual notification popup + sound (open tab or fully closed browser)
  // both come from the real Web Push path below — that's the only source
  // of the popup/sound now, so there's no duplicate notification.
  function poll() {
    const since = localStorage.getItem(LAST_ID_KEY) || "0";
    fetch(`${POLL_URL}?since=${encodeURIComponent(since)}`, { credentials: "same-origin" })
      .then((res) => (res.ok ? res.json() : null))
      .then((data) => {
        if (!data) return;
        if (data.last_id) localStorage.setItem(LAST_ID_KEY, String(data.last_id));
        updateBadge(data.unread_count || 0);
      })
      .catch(() => {});
  }

  setInterval(poll, POLL_INTERVAL_MS);
  poll();

  function urlBase64ToUint8Array(base64String) {
    const padding = "=".repeat((4 - (base64String.length % 4)) % 4);
    const base64 = (base64String + padding).replace(/-/g, "+").replace(/_/g, "/");
    const rawData = window.atob(base64);
    const outputArray = new Uint8Array(rawData.length);
    for (let i = 0; i < rawData.length; ++i) outputArray[i] = rawData.charCodeAt(i);
    return outputArray;
  }

  function subscribeForPush() {
    if (!("serviceWorker" in navigator) || !("PushManager" in window)) return;

    navigator.serviceWorker
      .register("/static/js/sw.js")
      .then((registration) => {
        console.log("[push] service worker registered, scope:", registration.scope);
        return registration.pushManager.getSubscription().then((existing) => {
          if (existing) return existing;
          return fetch(PUSH_KEY_URL, { credentials: "same-origin" })
            .then((res) => res.json())
            .then((data) =>
              registration.pushManager.subscribe({
                userVisibleOnly: true,
                applicationServerKey: urlBase64ToUint8Array(data.publicKey),
              })
            );
        });
      })
      .then((subscription) => {
        if (!subscription) return;
        console.log("[push] subscription created:", subscription.endpoint);
        return fetch(PUSH_SUBSCRIBE_URL, {
          method: "POST",
          credentials: "same-origin",
          headers: { "Content-Type": "application/json", "X-CSRFToken": getCsrfToken() },
          body: JSON.stringify(subscription.toJSON()),
        }).then((res) => {
          if (!res.ok) {
            console.error("[push] server rejected subscription:", res.status);
          } else {
            console.log("[push] subscription saved on server.");
          }
        });
      })
      .catch((err) => {
        console.error("[push] setup failed:", err);
      });
  }

  function requestPushPermissionOnce() {
    if (!("Notification" in window)) return;
    if (Notification.permission === "granted") {
      subscribeForPush();
      return;
    }
    if (Notification.permission === "denied") return;

    const ask = () => {
      document.removeEventListener("click", ask);
      Notification.requestPermission().then((permission) => {
        if (permission === "granted") subscribeForPush();
      });
    };
    document.addEventListener("click", ask, { once: true });
  }

  requestPushPermissionOnce();
})();