/* Installable app: registers the service worker, shows "Install app", and handles push alerts. */
if ("serviceWorker" in navigator) {
  window.addEventListener("load", () => navigator.serviceWorker.register("/sw.js").catch(() => {}));
}

// ── Install button ───────────────────────────────────────────
let installPrompt = null;
window.addEventListener("beforeinstallprompt", (e) => {
  e.preventDefault();               // keep Chrome's mini-bar away; we show our own button
  installPrompt = e;
  if (document.getElementById("pwa-install")) return;
  const btn = document.createElement("button");
  btn.id = "pwa-install";
  btn.type = "button";
  btn.textContent = "📲 Install app";
  btn.setAttribute("aria-label", "Install MediCare app on this device");
  btn.style.cssText = "position:fixed;right:16px;bottom:16px;z-index:999;padding:12px 18px;border:0;border-radius:999px;" +
    "background:#2563eb;color:#fff;font:600 14px system-ui,sans-serif;box-shadow:0 8px 24px rgba(37,99,235,.35);cursor:pointer";
  btn.onclick = async () => {
    btn.remove();
    installPrompt.prompt();
    installPrompt = null;
  };
  document.body.appendChild(btn);
});
window.addEventListener("appinstalled", () => document.getElementById("pwa-install")?.remove());

// ── Push alerts (appointment updates, "you're next", reminders) ──
const Push = {
  supported: "serviceWorker" in navigator && "PushManager" in window && "Notification" in window,

  async publicKey() {
    try { return (await (await fetch("/api/v1/push/public-key")).json()).public_key; } catch { return null; }
  },

  async on() {
    const key = await this.publicKey();
    if (!key || (await Notification.requestPermission()) !== "granted") return false;
    const reg = await navigator.serviceWorker.ready;
    const raw = atob(key.replace(/-/g, "+").replace(/_/g, "/"));
    const sub = (await reg.pushManager.getSubscription()) || (await reg.pushManager.subscribe({
      userVisibleOnly: true, applicationServerKey: Uint8Array.from(raw, (c) => c.charCodeAt(0)),
    }));
    await apiFetch("/push/subscribe", { method: "POST", body: JSON.stringify(sub.toJSON()) });
    return true;
  },

  /** Called on logout so the next person on a shared phone doesn't get your alerts. */
  async off() {
    try {
      const sub = await (await navigator.serviceWorker.getRegistration())?.pushManager.getSubscription();
      if (!sub) return;
      await apiFetch("/push/unsubscribe", { method: "POST", body: JSON.stringify({ endpoint: sub.endpoint }) });
      await sub.unsubscribe();
    } catch { /* logging out must never fail */ }
  },
};

window.addEventListener("load", async () => {
  const bar = document.querySelector(".topbar-right");
  if (!Push.supported || !bar || typeof getToken !== "function" || !getToken()) return;
  if (Notification.permission === "granted") { Push.on().catch(() => {}); return; }  // keep this device linked to whoever is signed in
  if (Notification.permission !== "default" || !(await Push.publicKey())) return;
  const btn = document.createElement("button");
  btn.type = "button";
  btn.className = "btn btn-secondary btn-sm";
  btn.textContent = "🔔 Turn on alerts";
  btn.title = "Get reminders and \"you're next\" alerts on this device, even when the app is closed";
  btn.onclick = async () => {
    btn.disabled = true;
    try { if (await Push.on()) btn.remove(); else btn.disabled = false; } catch { btn.disabled = false; }
  };
  bar.insertBefore(btn, bar.firstChild);
});