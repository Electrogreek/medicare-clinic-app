/* Polish layer — no template edits needed, it reads the existing page:
   dashboards: phone bottom tabs + slide-in menu, counting numbers
   website:    phone menu button, scroll reveal, header shadow, sticky "Book" bar on phones */
(() => {
  function iconOf(item) {
    const svg = item.querySelector("svg");
    if (svg) return svg.cloneNode(true).outerHTML;
    const m = item.textContent.trim().match(/^\p{Extended_Pictographic}\uFE0F?/u);
    return m ? m[0] : "•";
  }
  const SHORT = { "Book Appointment": "Book", "Medical History": "History", "Leave Days": "Leave",
                  "Today's queue": "Queue", "Clinic details": "Clinic", "Plan & billing": "Plan" };
  const labelOf = item => {
    const full = item.textContent.trim().replace(/^\p{Extended_Pictographic}\uFE0F?\s*/u, "").split(/\s{2,}/)[0];
    return SHORT[full] || full.replace(/^My /, "");  // short labels fit 5 tabs on a phone
  };

  function buildAppShell() {
    const sidebar = document.querySelector(".sidebar");
    const topbar = document.querySelector(".topbar");
    if (!sidebar || !topbar) return;

    // slide-in menu (phones): ☰ button + tap-outside to close
    const backdrop = document.createElement("div");
    backdrop.className = "mc-backdrop";
    document.body.appendChild(backdrop);
    const menuBtn = document.createElement("button");
    menuBtn.type = "button";
    menuBtn.className = "icon-btn mc-menu";
    menuBtn.setAttribute("aria-label", "Open menu");
    menuBtn.setAttribute("aria-expanded", "false");
    menuBtn.textContent = "☰";
    topbar.insertBefore(menuBtn, topbar.firstChild);
    const openMenu = on => {
      sidebar.classList.toggle("open", on);
      backdrop.classList.toggle("on", on);
      menuBtn.setAttribute("aria-expanded", String(on));
      if (on) sidebar.querySelector(".nav-item")?.focus();
    };
    menuBtn.onclick = () => openMenu(true);
    backdrop.onclick = () => openMenu(false);
    document.addEventListener("keydown", e => { if (e.key === "Escape") openMenu(false); });
    sidebar.addEventListener("click", e => { if (e.target.closest(".nav-item")) openMenu(false); });

    // bottom tabs = first 4 sidebar items + "More" (phones only, hidden by CSS on desktop)
    const items = [...sidebar.querySelectorAll(".sidebar-nav .nav-item")];
    if (items.length < 2) return;
    const nav = document.createElement("nav");
    nav.className = "bottom-nav";
    nav.setAttribute("aria-label", "Main");
    items.slice(0, 4).forEach(item => {
      const b = document.createElement("button");
      b.type = "button";
      b.innerHTML = `<span class="bn-ico" aria-hidden="true">${iconOf(item)}</span><span>${labelOf(item)}</span>`;
      b.onclick = () => { item.click(); window.scrollTo({ top: 0, behavior: "smooth" }); };
      const sync = () => {
        b.classList.toggle("on", item.classList.contains("active"));
        b.toggleAttribute("aria-current", item.classList.contains("active"));
      };
      new MutationObserver(sync).observe(item, { attributes: true, attributeFilter: ["class"] });
      sync();
      nav.appendChild(b);
    });
    const more = document.createElement("button");
    more.type = "button";
    more.innerHTML = '<span class="bn-ico" aria-hidden="true">☰</span><span>More</span>';
    more.onclick = () => openMenu(true);
    nav.appendChild(more);
    document.body.appendChild(nav);
  }

  // ── Numbers count up the first time they appear (stat cards / KPIs) ──
  const counted = new WeakSet();
  function countUp(el) {
    const m = el.textContent.trim().match(/^([^\d-]*)(\d[\d,]*)(.*)$/);
    if (!m || counted.has(el) || m[3].startsWith(".")) return;  // decimals (4.6★) just appear
    const target = parseInt(m[2].replace(/,/g, ""), 10);
    if (!(target > 1)) return;
    counted.add(el);
    const t0 = performance.now(), dur = 700;
    const step = now => {
      const p = Math.min(1, (now - t0) / dur), eased = 1 - Math.pow(1 - p, 3);
      el.textContent = m[1] + Math.round(target * eased).toLocaleString("en-IN") + m[3];
      if (p < 1) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  }
  function watchNumbers() {
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const obs = new MutationObserver(muts => muts.forEach(mu => {
      const el = mu.target.nodeType === 1 ? mu.target : mu.target.parentElement;
      if (el?.matches?.(".stat-value, .kpi-value")) countUp(el);
    }));
    document.querySelectorAll(".stat-value, .kpi-value").forEach(el => obs.observe(el, { childList: true, characterData: true, subtree: true }));
  }

  // ── Website pages ──
  function buildSite() {
    const header = document.querySelector(".site-header");
    if (!header) return;
    const wrap = header.querySelector(".wrap");

    // phone menu button (home page has its own; for-clinics + clinic pages get one here)
    if (wrap && !header.querySelector(".menu-btn") && header.querySelector(".site-nav, .header-cta")) {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "btn btn-secondary menu-btn";
      b.textContent = "☰";
      b.setAttribute("aria-label", "Open menu");
      b.setAttribute("aria-expanded", "false");
      b.onclick = () => b.setAttribute("aria-expanded", String(header.classList.toggle("open")));
      wrap.appendChild(b);
    }
    header.addEventListener("click", e => {  // close the phone menu after choosing a link
      if (e.target.closest(".site-nav a, .header-cta a")) header.classList.remove("open");
    });

    addEventListener("scroll", () => header.classList.toggle("scrolled", scrollY > 8), { passive: true });

    // sticky main action on phones: copy of the header's primary button, shown after the hero
    const main = header.querySelector(".header-cta .btn-primary");
    if (main) {
      const bar = document.createElement("div");
      bar.className = "mc-cta";
      const btn = main.cloneNode(true);
      btn.removeAttribute("id");
      bar.appendChild(btn);
      document.body.appendChild(bar);
      document.body.classList.add("has-cta");
      addEventListener("scroll", () => bar.classList.toggle("show", scrollY > 420), { passive: true });
    }

    // fade sections up as they scroll into view
    if (matchMedia("(prefers-reduced-motion: reduce)").matches || !("IntersectionObserver" in window)) return;
    const io = new IntersectionObserver(es => es.forEach(e => {
      if (e.isIntersecting) { e.target.classList.add("mc-in"); io.unobserve(e.target); }
    }), { rootMargin: "0px 0px -8% 0px" });
    const reveal = el => { el.classList.add("mc-reveal"); io.observe(el); };
    document.querySelectorAll(".site main section .sec-head, .stats-card, .contact-card, .signup-wrap > div:first-child")
      .forEach(reveal);
    document.querySelectorAll(".feat-grid, .doc-dir, .steps-grid, .quotes, .spec-grid, .price-grid").forEach(grid => {
      [...grid.children].forEach((el, i) => { el.style.transitionDelay = `${(i % 4) * 70}ms`; reveal(el); });
      // cards loaded later (doctor list) also animate in
      new MutationObserver(ms => ms.forEach(m => m.addedNodes.forEach(n => n.nodeType === 1 && reveal(n))))
        .observe(grid, { childList: true });
    });
  }

  document.addEventListener("DOMContentLoaded", () => { buildAppShell(); buildSite(); watchNumbers(); });
})();