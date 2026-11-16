/**
 * MediCare Clinic — tiny SVG/HTML chart kit (no libraries).
 * Charts.kpis · donut · bars · stacked · hbars · area · calendar  +  localISO()
 * Every chart gets role="img" + an aria-label summary; legends are real text.
 */

// Local YYYY-MM-DD (toISOString() is UTC → wrong date after midnight in India)
function localISO(d = new Date()) {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

const Charts = (() => {
  const PALETTE = ["#2563eb", "#10b981", "#f59e0b", "#ef4444", "#8b5cf6", "#06b6d4", "#ec4899", "#64748b"];
  const TONES = {
    scheduled: "#2563eb", completed: "#10b981", cancelled: "#ef4444",
    Cardiology: "#ef4444", Paediatrics: "#f59e0b", "General Medicine": "#10b981", Dermatology: "#8b5cf6", Orthopedics: "#06b6d4",
    male: "#3b82f6", female: "#ec4899", other: "#8b5cf6",
  };
  const color = (label, i) => TONES[label] || PALETTE[i % PALETTE.length];
  const el = x => typeof x === "string" ? document.getElementById(x) : x;
  const cap = s => String(s).charAt(0).toUpperCase() + String(s).slice(1);
  const monthLabel = k => new Date(k + "-01T00:00:00").toLocaleDateString("en-GB", { month: "short" });
  const empty = msg => `<div class="ch-empty">${msg || "No data yet"}</div>`;

  /** KPI tiles: [{label, value, sub, tone:"blue|green|amber|red|violet|teal", icon}] */
  function kpis(target, items) {
    el(target).innerHTML = items.map(k => `
      <div class="kpi kpi-${k.tone || "blue"}">
        <div class="kpi-top"><span class="kpi-label">${esc(k.label)}</span>${k.icon ? `<span class="kpi-ico" aria-hidden="true">${k.icon}</span>` : ""}</div>
        <div class="kpi-value">${k.value ?? "—"}</div>
        ${k.sub ? `<div class="kpi-sub">${k.sub}</div>` : ""}
      </div>`).join("");
  }

  /** Donut: items [{label, value}] → SVG ring + legend */
  function donut(target, items, opts = {}) {
    const node = el(target), data = items.filter(i => i.value > 0);
    const total = data.reduce((s, i) => s + i.value, 0);
    if (!total) { node.innerHTML = empty(opts.empty); return; }
    const r = 42, C = 2 * Math.PI * r;
    let offset = 0;
    const arcs = data.map((d, i) => {
      const len = d.value / total * C, gap = data.length > 1 ? 1.5 : 0;
      const arc = `<circle r="${r}" cx="60" cy="60" fill="none" stroke="${color(d.label, i)}" stroke-width="16"
        stroke-dasharray="${Math.max(0, len - gap)} ${C}" stroke-dashoffset="${-offset}" class="ch-arc"><title>${esc(cap(d.label))}: ${d.value}</title></circle>`;
      offset += len;
      return arc;
    }).join("");
    node.innerHTML = `
      <div class="donut">
        <svg viewBox="0 0 120 120" role="img" aria-label="${esc(opts.title || "Breakdown")}: ${data.map(d => `${cap(d.label)} ${d.value}`).join(", ")}">
          <circle r="${r}" cx="60" cy="60" fill="none" stroke="#f1f5f9" stroke-width="16"/>
          <g transform="rotate(-90 60 60)">${arcs}</g>
          <text x="60" y="58" text-anchor="middle" class="donut-num">${opts.center ?? total}</text>
          <text x="60" y="74" text-anchor="middle" class="donut-lbl">${esc(opts.centerLabel || "total")}</text>
        </svg>
        <ul class="legend">${data.map((d, i) => `
          <li><i style="background:${color(d.label, i)}"></i><span>${esc(cap(d.label))}</span>
            <strong>${d.value}</strong><em>${Math.round(d.value / total * 100)}%</em></li>`).join("")}</ul>
      </div>`;
  }

  /** Vertical bars: items [{label, value}] */
  function bars(target, items, opts = {}) {
    const node = el(target), max = Math.max(1, ...items.map(i => i.value));
    if (!items.some(i => i.value)) { node.innerHTML = empty(opts.empty); return; }
    const best = items.reduce((a, b) => b.value > a.value ? b : a, items[0]);
    node.innerHTML = `<div class="vbars" role="img" aria-label="${esc(opts.title || "Chart")}: ${items.map(i => `${i.label} ${i.value}`).join(", ")}">
      ${items.map((it, i) => `<div class="vbar${opts.highlight && it === best ? " hot" : ""}" title="${esc(it.label)}: ${it.value}">
        <span class="vbar-val">${it.value || ""}</span>
        <div class="vbar-fill" style="--h:${it.value / max * 100}%;--c:${opts.color || color(it.label, opts.multi ? i : 0)}"></div>
        <span class="vbar-lbl">${esc(it.label)}</span></div>`).join("")}</div>`;
  }

  /** Stacked monthly bars: rows [{month, scheduled, completed, cancelled}] */
  function stacked(target, rows, keys = ["completed", "scheduled", "cancelled"]) {
    const node = el(target), max = Math.max(1, ...rows.map(r => keys.reduce((s, k) => s + r[k], 0)));
    if (!rows.some(r => keys.some(k => r[k]))) { node.innerHTML = empty(); return; }
    node.innerHTML = `<div class="vbars stacked" role="img" aria-label="Appointments per month: ${rows.map(r => `${monthLabel(r.month)} ${keys.reduce((s, k) => s + r[k], 0)}`).join(", ")}">
      ${rows.map(r => { const tot = keys.reduce((s, k) => s + r[k], 0); return `
        <div class="vbar" title="${monthLabel(r.month)}: ${keys.map(k => `${k} ${r[k]}`).join(", ")}">
          <span class="vbar-val">${tot || ""}</span>
          <div class="vbar-stack" style="--h:${tot / max * 100}%">${keys.map(k => r[k] ? `<i style="flex:${r[k]};background:${TONES[k]}"></i>` : "").join("")}</div>
          <span class="vbar-lbl">${monthLabel(r.month)}</span></div>`; }).join("")}
    </div><ul class="legend inline">${keys.map(k => `<li><i style="background:${TONES[k]}"></i><span>${cap(k)}</span></li>`).join("")}</ul>`;
  }

  /** Horizontal bars: items [{label, value, sub?}] */
  function hbars(target, items, opts = {}) {
    const node = el(target), max = Math.max(1, ...items.map(i => i.value));
    if (!items.some(i => i.value)) { node.innerHTML = empty(opts.empty); return; }
    node.innerHTML = `<div class="hbars" role="img" aria-label="${esc(opts.title || "Chart")}: ${items.map(i => `${i.label} ${i.value}`).join(", ")}">
      ${items.map((it, i) => `<div class="hbar">
        <span class="hbar-lbl">${esc(cap(it.label))}${it.sub ? `<small>${esc(it.sub)}</small>` : ""}</span>
        <div class="hbar-track"><div class="hbar-fill" style="--w:${it.value / max * 100}%;--c:${opts.color || color(it.label, i)}"></div></div>
        <span class="hbar-val">${opts.format ? opts.format(it.value) : it.value}</span></div>`).join("")}</div>`;
  }

  /** Area/line chart: points [{label, value}] */
  function area(target, points, opts = {}) {
    const node = el(target), W = Math.max(320, Math.round(node.clientWidth || 600)), H = 210, P = 30;  // 1:1 px → text stays crisp
    const max = Math.max(1, ...points.map(p => p.value));
    const x = i => P + i * (W - 2 * P) / Math.max(1, points.length - 1);
    const y = v => H - P - v / max * (H - 2 * P);
    const line = points.map((p, i) => `${i ? "L" : "M"}${x(i)},${y(p.value)}`).join(" ");
    const c = opts.color || "#2563eb", id = "g" + Math.random().toString(36).slice(2, 8);
    node.innerHTML = `<svg viewBox="0 0 ${W} ${H}" class="area" role="img" aria-label="${esc(opts.title || "Trend")}: ${points.map(p => `${p.label} ${p.value}`).join(", ")}">
      <defs><linearGradient id="${id}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${c}" stop-opacity=".28"/><stop offset="1" stop-color="${c}" stop-opacity="0"/></linearGradient></defs>
      ${[0, .5, 1].map(f => `<line x1="${P}" x2="${W - P}" y1="${y(max * f)}" y2="${y(max * f)}" class="grid"/>`).join("")}
      <path d="${line} L${x(points.length - 1)},${H - P} L${x(0)},${H - P} Z" fill="url(#${id})"/>
      <path d="${line}" fill="none" stroke="${c}" stroke-width="3" stroke-linecap="round" stroke-linejoin="round" class="area-line"/>
      ${points.map((p, i) => `<g><circle cx="${x(i)}" cy="${y(p.value)}" r="4.5" fill="#fff" stroke="${c}" stroke-width="2.5"><title>${esc(p.label)}: ${p.value}</title></circle>
        ${p.value ? `<text x="${x(i)}" y="${y(p.value) - 10}" text-anchor="middle" class="area-val">${p.value}</text>` : ""}
        <text x="${x(i)}" y="${H - 8}" text-anchor="middle" class="area-lbl">${esc(p.label)}</text></g>`).join("")}
    </svg>`;
  }

  /** Month calendar. marks: {"YYYY-MM-DD": "leave|booked|..."}; workDays: ["Monday",…]; onPick(iso) */
  function calendar(target, { year, month, marks = {}, workDays = null, onPick = null, minISO = null }) {
    const node = el(target), first = new Date(year, month, 1), days = new Date(year, month + 1, 0).getDate();
    const names = ["Sunday","Monday","Tuesday","Wednesday","Thursday","Friday","Saturday"];
    const lead = (first.getDay() + 6) % 7, today = localISO();
    let cells = "";
    for (let i = 0; i < lead; i++) cells += `<span class="cal-cell pad"></span>`;
    for (let d = 1; d <= days; d++) {
      const dt = new Date(year, month, d), iso = localISO(dt);
      const off = workDays && !workDays.includes(names[dt.getDay()]);
      const past = minISO && iso < minISO;
      const cls = ["cal-cell", marks[iso] || "", off ? "off" : "", iso === today ? "today" : "", past ? "past" : ""].join(" ");
      const clickable = onPick && !past && !off;
      cells += clickable
        ? `<button type="button" class="${cls}" data-iso="${iso}" aria-label="${dt.toDateString()}${marks[iso] ? ", " + marks[iso] : ""}">${d}</button>`
        : `<span class="${cls}" aria-label="${dt.toDateString()}">${d}</span>`;
    }
    node.innerHTML = `<div class="cal">
      <div class="cal-head"><button type="button" class="cal-nav" data-nav="-1" aria-label="Previous month">‹</button>
        <strong>${first.toLocaleDateString("en-GB", { month: "long", year: "numeric" })}</strong>
        <button type="button" class="cal-nav" data-nav="1" aria-label="Next month">›</button></div>
      <div class="cal-grid">${["M","T","W","T","F","S","S"].map(w => `<span class="cal-wd">${w}</span>`).join("")}${cells}</div></div>`;
    node.querySelectorAll("[data-nav]").forEach(b => b.onclick = () => {
      const m = new Date(year, month + +b.dataset.nav, 1);
      calendar(target, { year: m.getFullYear(), month: m.getMonth(), marks, workDays, onPick, minISO });
    });
    if (onPick) node.querySelectorAll("[data-iso]").forEach(b => b.onclick = () => onPick(b.dataset.iso));
  }

  const ICONS = {
    users: '<svg width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24"><path d="M17 21v-2a4 4 0 00-4-4H5a4 4 0 00-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M23 21v-2a4 4 0 00-3-3.87M16 3.13a4 4 0 010 7.75"/></svg>',
    user: '<svg width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24"><path d="M20 21v-2a4 4 0 00-4-4H8a4 4 0 00-4 4v2"/><circle cx="12" cy="7" r="4"/></svg>',
    cal: '<svg width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24"><rect x="3" y="4" width="18" height="18" rx="2"/><path d="M16 2v4M8 2v4M3 10h18"/></svg>',
    check: '<svg width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24"><path d="M9 12l2 2 4-4M21 12a9 9 0 11-18 0 9 9 0 0118 0z"/></svg>',
    x: '<svg width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24"><circle cx="12" cy="12" r="10"/><path d="M15 9l-6 6M9 9l6 6"/></svg>',
    star: '<svg width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24"><path d="M12 2l3 7h7l-5.5 4 2 7-6.5-4.5L5.5 20l2-7L2 9h7z"/></svg>',
    money: '<svg width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24"><path d="M6 3h12M6 8h12M15 21L6 12h3a5 5 0 000-10"/></svg>',
    clock: '<svg width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></svg>',
    trend: '<svg width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24"><path d="M23 6l-9.5 9.5-5-5L1 18"/><path d="M17 6h6v6"/></svg>',
    heart: '<svg width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24"><path d="M20.8 4.6a5.5 5.5 0 00-7.8 0L12 5.7l-1-1.1a5.5 5.5 0 00-7.8 7.8L12 21l8.8-8.6a5.5 5.5 0 000-7.8z"/></svg>',
  };

  return { kpis, donut, bars, stacked, hbars, area, calendar, ICONS, monthLabel, color };
})();

// Stable avatar colour from a name (same person → same colour everywhere)
function avatarColor(name) {
  let h = 0;
  for (const ch of String(name)) h = (h * 31 + ch.charCodeAt(0)) % 360;
  return `hsl(${h} 62% 48%)`;
}
function initialsOf(name) {
  return String(name || "?").replace("Dr. ", "").split(" ").map(w => w[0]).join("").slice(0, 2).toUpperCase();
}