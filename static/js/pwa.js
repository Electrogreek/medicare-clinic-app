/* Registers the service worker + shows an "Install app" button where the browser allows it. */
if ("serviceWorker" in navigator) {
  window.addEventListener("load", () => navigator.serviceWorker.register("/sw.js").catch(() => {}));
}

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