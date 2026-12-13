/**
 * MediCare Clinic — shared UI features. Load AFTER api.js.
 * esc() · app shell (search + notifications) · history · today's queue · visit notes · CSV · analytics
 * · reviews · add-to-calendar
 */

// ── XSS-safe text for innerHTML templates ────────────────
function esc(v) {
  return String(v ?? "").replace(/[&<>"']/g, c =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

// Clickable patient name → opens history modal
function patientLink(id, name) {
  return `<button type="button" class="link-btn" onclick="openHistory(${+id})">${esc(name)}</button>`;
}

const ICON_SEARCH = '<svg width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="M21 21l-4.3-4.3"/></svg>';
const ICON_BELL = '<svg width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24" aria-hidden="true"><path d="M18 8a6 6 0 10-12 0c0 7-3 9-3 9h18s-3-2-3-9M13.7 21a2 2 0 01-3.4 0"/></svg>';

// ══ APP SHELL: global search (staff) + notifications bell (everyone) ══
document.addEventListener("DOMContentLoaded", () => {
  const bar = document.querySelector(".topbar");
  const user = getUser();
  if (!bar || !user || !getToken()) return;
  const right = bar.querySelector(".topbar-right");

  if (user.role === "admin" || user.role === "doctor") {
    const box = document.createElement("div");
    box.className = "gsearch";
    box.innerHTML = `${ICON_SEARCH}
      <label for="gsearch-input" class="sr-only">Search</label>
      <input id="gsearch-input" type="search" autocomplete="off"
        placeholder="${user.role === "admin" ? "Search patients, doctors, appointments" : "Search your patients and appointments"}"
        aria-controls="gsearch-results" aria-expanded="false">
      <div class="dropdown" id="gsearch-results" hidden></div>`;
    bar.insertBefore(box, right);
    initSearch(box);
  }

  const bell = document.createElement("div");
  bell.className = "bell";
  bell.innerHTML = `<button class="icon-btn" id="bell-btn" aria-label="Notifications" aria-expanded="false" aria-controls="bell-panel">${ICON_BELL}</button>
    <span class="bell-count" id="bell-count" hidden></span>
    <div class="dropdown" id="bell-panel" hidden></div>`;
  right.insertBefore(bell, right.firstChild);
  initBell(bell);
});

function closeOnOutside(root, panel, toggle) {
  document.addEventListener("click", e => { if (!root.contains(e.target)) { panel.hidden = true; toggle?.setAttribute("aria-expanded", "false"); } });
  root.addEventListener("keydown", e => { if (e.key === "Escape") { panel.hidden = true; toggle?.setAttribute("aria-expanded", "false"); } });
}

function initSearch(box) {
  const input = box.querySelector("input"), panel = box.querySelector(".dropdown");
  let timer, seq = 0;
  closeOnOutside(box, panel, input);
  input.addEventListener("input", () => {
    clearTimeout(timer);
    const q = input.value.trim();
    if (q.length < 2) { panel.hidden = true; input.setAttribute("aria-expanded", "false"); return; }
    timer = setTimeout(async () => {
      const my = ++seq;
      try {
        const r = await apiFetch(`/search?q=${encodeURIComponent(q)}`);
        if (my !== seq) return; // stale response
        panel.innerHTML = renderSearch(r);
      } catch (e) {
        panel.innerHTML = `<div class="dd-empty">${esc(e.message)}</div>`;
      }
      panel.hidden = false; input.setAttribute("aria-expanded", "true");
    }, 250);
  });
  panel.addEventListener("click", e => {
    const b = e.target.closest("[data-act]");
    if (!b) return;
    panel.hidden = true;
    const { act, id, name } = b.dataset;
    if (act === "patient") openHistory(+id);
    if (act === "doctor") location.href = "/admin/doctors?name=" + encodeURIComponent(name);
  });
}

function renderSearch(r) {
  const grp = (title, rows) => rows.length ? `<div class="dd-group">${title}</div>${rows.join("")}` : "";
  const html =
    grp("Patients", r.patients.map(p =>
      `<button class="dd-item" data-act="patient" data-id="${p.id}"><span>${esc(p.full_name)}</span><small>${esc(p.email)}</small></button>`)) +
    grp("Doctors", r.doctors.map(d =>
      `<button class="dd-item" data-act="doctor" data-name="${esc(d.full_name)}"><span>${esc(d.full_name)}</span><small>${esc(d.specialization)}</small></button>`)) +
    grp("Appointments", r.appointments.map(a =>
      `<button class="dd-item" data-act="patient" data-id="${a.patient_id}"><span>#${a.id} · ${esc(a.patient)}</span><small>${formatDate(a.appointment_date)} ${esc(a.start_time)} · ${esc(a.status)}</small></button>`));
  return html || '<div class="dd-empty">No matches</div>';
}

function initBell(root) {
  const btn = root.querySelector("#bell-btn"), panel = root.querySelector("#bell-panel"), count = root.querySelector("#bell-count");
  let data = { unread: 0, items: [] };
  closeOnOutside(root, panel, btn);

  async function refresh() {
    try { data = await apiFetch("/notifications"); } catch { return; }
    count.hidden = !data.unread;
    count.textContent = data.unread > 9 ? "9+" : data.unread;
    btn.setAttribute("aria-label", `Notifications, ${data.unread} unread`);
    if (!panel.hidden) render();
  }
  function render() {
    panel.innerHTML = `<div class="dd-head"><span>Notifications</span>${data.unread ? '<button id="bell-read">Mark all read</button>' : ""}</div>` +
      (data.items.length ? data.items.map(n =>
        `<div class="notif${n.is_read ? "" : " unread"}">${esc(n.message)}<time>${formatDateTime(n.created_at + "Z")}</time></div>`).join("")
        : '<div class="dd-empty">You\'re all caught up.</div>');
    panel.querySelector("#bell-read")?.addEventListener("click", async () => {
      try { await apiFetch("/notifications/read-all", { method: "POST" }); } catch { return; }
      refresh();
    });
  }
  btn.addEventListener("click", () => {
    panel.hidden = !panel.hidden;
    btn.setAttribute("aria-expanded", String(!panel.hidden));
    if (!panel.hidden) render();
  });
  refresh();
  setInterval(refresh, 60000);
}

// ══ PATIENT HISTORY (modal) ══
function ageFrom(dob) {
  const d = new Date(dob + "T00:00:00"), t = new Date();
  let a = t.getFullYear() - d.getFullYear();
  if (t < new Date(t.getFullYear(), d.getMonth(), d.getDate())) a--;
  return a;
}

async function openHistory(patientId) {
  const body = document.getElementById("hist-body");
  document.getElementById("hist-title").textContent = "Patient history";
  body.innerHTML = '<div class="empty-state"><span class="spinner"></span></div>';
  openModal("history-modal");
  try {
    const h = await apiFetch(`/patients/${patientId}/history`);
    const p = h.patient;
    document.getElementById("hist-title").textContent = p.full_name;
    const visits = h.visits.map(v => `
      <li class="tl-item ${esc(v.status)}">
        <div class="tl-date">${formatDate(v.appointment_date)} · ${esc(v.start_time)} ${badgeHtml(v.status)}</div>
        <div class="tl-title">${esc(v.doctor || "—")}${v.specialization ? ` <span class="text-muted text-sm">· ${esc(v.specialization)}</span>` : ""}</div>
        <div class="text-secondary text-sm">${esc(v.reason)}</div>
        ${v.note ? `<dl class="tl-note">
          ${v.note.diagnosis ? `<dt>Diagnosis</dt><dd>${esc(v.note.diagnosis)}</dd>` : ""}
          ${v.note.prescription ? `<dt>Prescription</dt><dd>${esc(v.note.prescription)}</dd>` : ""}
          ${v.note.notes ? `<dt>Advice</dt><dd>${esc(v.note.notes)}</dd>` : ""}</dl>` : ""}
      </li>`).join("");
    body.innerHTML = `
      <div class="hist-head">
        <span><strong>${ageFrom(p.date_of_birth)}</strong> yrs</span>
        <span style="text-transform:capitalize">${esc(p.gender)}</span>
        <span>Allergies: ${p.allergies ? `<span class="hist-allergy">${esc(p.allergies)}</span>` : "None recorded"}</span>
        <span>${h.visits.length} visit${h.visits.length === 1 ? "" : "s"}</span>
      </div>
      ${visits ? `<ol class="timeline">${visits}</ol>` : '<div class="empty-state"><p>No visits yet</p></div>'}`;
  } catch (e) {
    body.innerHTML = `<div class="alert alert-danger">${esc(e.message)}</div>`;
  }
}

// ══ TODAY'S QUEUE (doctor: full flow · admin: check-in) ══
const QUEUE_LABEL = { waiting: "Waiting", checked_in: "Checked in", in_consult: "In consult", completed: "Done" };

async function loadQueue(tbodyId, cols = 5) {
  const tbody = document.getElementById(tbodyId);
  const isDoctor = getUser()?.role === "doctor";
  try {
    if (typeof Video !== "undefined") await Video.load();  // which visits are video calls
    const rows = await apiFetch("/queue/today");
    if (!rows.length) {
      tbody.innerHTML = `<tr><td colspan="${cols}" class="empty-state"><p>No patients booked for today</p></td></tr>`;
      return;
    }
    tbody.innerHTML = rows.map(a => {
      const s = a.queue_status, act = [];
      if (s === "waiting") act.push(`<button class="btn btn-secondary btn-sm" onclick="queueAction(${a.id},'check-in','${tbodyId}',${cols})">Check in</button>`);
      if (isDoctor && (s === "waiting" || s === "checked_in")) act.push(`<button class="btn btn-primary btn-sm" onclick="queueAction(${a.id},'start','${tbodyId}',${cols})">Start</button>`);
      if (isDoctor && (s === "in_consult" || s === "completed")) act.push(`<button class="btn btn-outline btn-sm" onclick="openNotes(${a.id}, true)">Notes / Rx</button>`);
      if (isDoctor && s === "in_consult") act.push(`<button class="btn btn-success btn-sm" onclick="queueAction(${a.id},'complete','${tbodyId}',${cols})">Done</button>`);
      if (isDoctor && typeof Video !== "undefined") act.push(Video.button(a));
      return `<tr>
        <td><span class="cell-mono">${esc(a.start_time)}</span></td>
        <td>${patientLink(a.patient_id, a.patient?.full_name || "Patient #" + a.patient_id)}</td>
        <td class="truncate" style="max-width:220px">${isDoctor ? esc(a.reason) : esc(a.doctor?.full_name || "")}</td>
        <td><span class="badge badge-${s}">${QUEUE_LABEL[s] || esc(s)}</span></td>
        <td style="white-space:nowrap;display:flex;gap:6px">${act.join("") || '<span class="text-muted">—</span>'}</td>
      </tr>`;
    }).join("");
  } catch (e) {
    tbody.innerHTML = `<tr><td colspan="${cols}" class="empty-state"><p>${esc(e.message)}</p></td></tr>`;
  }
}

async function queueAction(id, action, tbodyId, cols) {
  try {
    await apiFetch(`/queue/${id}/${action}`, { method: "POST" });
  } catch (e) {
    showAlert("alert-box", e.message, "danger");
  }
  loadQueue(tbodyId, cols);
  if (typeof loadDashboard === "function") loadDashboard(); // refresh stat counts on doctor page
}

// ══ VISIT NOTES / PRESCRIPTION ══
const VisitNotes = {
  get(id)     { return apiFetch(`/appointments/${id}/notes`); },
  save(id, p) { return apiFetch(`/appointments/${id}/notes`, { method: "PUT", body: JSON.stringify(p) }); },
};
let _notesApptId = null;

async function openNotes(apptId, editable) {
  _notesApptId = apptId;
  ["vn-diagnosis", "vn-prescription", "vn-notes"].forEach(id => {
    const el = document.getElementById(id);
    el.value = ""; el.readOnly = !editable;
  });
  document.getElementById("vn-save").hidden = !editable;
  document.getElementById("vn-title").textContent = editable ? "Visit notes and prescription" : "Doctor's notes and prescription";
  document.getElementById("vn-meta").textContent = "Loading…";
  document.getElementById("vn-alert").style.display = "none";
  openModal("notes-modal");
  try {
    const n = await VisitNotes.get(apptId);
    document.getElementById("vn-diagnosis").value = n.diagnosis;
    document.getElementById("vn-prescription").value = n.prescription;
    document.getElementById("vn-notes").value = n.notes;
    document.getElementById("vn-meta").textContent = "Last updated " + formatDateTime(n.updated_at + "Z");
  } catch (e) {
    document.getElementById("vn-meta").textContent =
      e.status === 404 ? (editable ? "No notes yet. Add them below." : "The doctor hasn't added notes yet.") : e.message;
  }
}

async function saveNotes() {
  const btn = document.getElementById("vn-save");
  btn.disabled = true;
  try {
    await VisitNotes.save(_notesApptId, {
      diagnosis: document.getElementById("vn-diagnosis").value,
      prescription: document.getElementById("vn-prescription").value,
      notes: document.getElementById("vn-notes").value,
    });
    showAlert("vn-alert", "Notes saved", "success");
    document.getElementById("vn-meta").textContent = "Last updated just now";
  } catch (e) {
    showAlert("vn-alert", e.message, "danger");
  } finally {
    btn.disabled = false;
  }
}

function printNotes() {
  const v = id => esc(document.getElementById(id).value) || "—";
  const w = window.open("", "_blank");
  if (!w) return;
  w.document.write(`<!DOCTYPE html><title>Prescription #${_notesApptId}</title>
    <body style="font-family:system-ui,sans-serif;max-width:680px;margin:40px auto;line-height:1.6;color:#0f172a">
    <h2>MediCare Clinic — Visit summary</h2><p>Appointment #${_notesApptId}</p><hr>
    <h3>Diagnosis</h3><p style="white-space:pre-wrap">${v("vn-diagnosis")}</p>
    <h3>Prescription</h3><p style="white-space:pre-wrap">${v("vn-prescription")}</p>
    <h3>Advice</h3><p style="white-space:pre-wrap">${v("vn-notes")}</p></body>`);
  w.document.close();
  w.print();
}

// ══ CSV EXPORT (auth header → fetch + blob) ══
async function exportCsv(params = {}) {
  const qs = new URLSearchParams(Object.entries(params).filter(([, v]) => v !== "" && v != null)).toString();
  const res = await fetch(`${API_BASE}/appointments/export.csv${qs ? "?" + qs : ""}`, {
    headers: { Authorization: `Bearer ${getToken()}` },
  });
  if (res.status === 401) { clearToken(); window.location.href = "/login"; return; }
  if (!res.ok) throw new Error("Export failed (" + res.status + ")");
  const url = URL.createObjectURL(await res.blob());
  const a = Object.assign(document.createElement("a"), {
    href: url, download: `appointments_${new Date().toISOString().slice(0, 10)}.csv`,
  });
  document.body.appendChild(a); a.click(); a.remove();
  URL.revokeObjectURL(url);
}

// ══ ADMIN ANALYTICS (CSS bars, no chart library) ══
async function renderAnalytics() {
  const d = await apiFetch("/dashboard/analytics?months=6");
  const max = Math.max(1, ...d.trend.map(t => t.count));
  const trend = document.getElementById("an-trend");
  trend.innerHTML = d.trend.map(t => {
    const label = new Date(t.month + "-01T00:00:00").toLocaleDateString("en-GB", { month: "short", year: "2-digit" });
    return `<div class="an-col" title="${label}: ${t.count}">
      <span class="an-val">${t.count || ""}</span>
      <div class="an-bar" style="height:${(t.count / max) * 100}%"></div>
      <span class="an-lbl">${label}</span></div>`;
  }).join("");
  trend.setAttribute("aria-label", "Appointments per month: " + d.trend.map(t => `${t.month} ${t.count}`).join(", "));

  const rows = (list, el) => {
    const top = Math.max(1, ...list.map(x => x.count));
    document.getElementById(el).innerHTML = list.length ? list.map(x => `
      <div class="an-row">
        <span class="an-row-lbl">${esc(x.label)}</span>
        <div class="an-track"><div class="an-fill an-${esc(x.label).replace(/\s+/g, "-")}" style="width:${(x.count / top) * 100}%"></div></div>
        <span class="an-row-val">${x.count}</span>
      </div>`).join("") : '<p class="text-muted text-sm">No data yet</p>';
  };
  rows(d.by_specialization, "an-spec");
  rows(d.by_status, "an-status");
}

// ══ REVIEWS (patient rates a completed visit) ══
let _reviewApptId = null;

function starsHtml(n) {
  const r = Math.round(n || 0);
  return `<span class="stars-static" aria-label="${n} out of 5">${"★".repeat(r)}<span class="off">${"★".repeat(5 - r)}</span></span>`;
}

function openReview(apptId, doctorName) {
  _reviewApptId = apptId;
  document.getElementById("rv-doctor").textContent = doctorName || "your doctor";
  document.querySelectorAll('#review-modal input[name="rv-stars"]').forEach(i => i.checked = false);
  document.getElementById("rv-comment").value = "";
  document.getElementById("rv-alert").style.display = "none";
  openModal("review-modal");
}

async function submitReview() {
  const picked = document.querySelector('#review-modal input[name="rv-stars"]:checked');
  if (!picked) { showAlert("rv-alert", "Pick a star rating first.", "danger"); return; }
  const btn = document.getElementById("rv-save"); btn.disabled = true;
  try {
    await apiFetch(`/appointments/${_reviewApptId}/review`, {
      method: "POST",
      body: JSON.stringify({ rating: +picked.value, comment: document.getElementById("rv-comment").value.trim() }),
    });
    closeModal("review-modal");
    showAlert("alert-box", "Thanks for your feedback!", "success");
    if (typeof onReviewed === "function") onReviewed(_reviewApptId);
  } catch (e) {
    showAlert("rv-alert", e.message, "danger");
  } finally { btn.disabled = false; }
}

// ══ ADD TO CALENDAR (.ics file — works with Google, Outlook, Apple) ══
function downloadIcs(a) {
  const ymd = a.appointment_date.replace(/-/g, "");
  const hm = t => t.replace(":", "") + "00";
  const clean = s => String(s || "").replace(/[\\;,]/g, m => "\\" + m).replace(/\r?\n/g, " ");
  const ics = [
    "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//MediCare Clinic//EN", "BEGIN:VEVENT",
    `UID:medicare-appt-${a.id}@medicare`,
    `DTSTAMP:${new Date().toISOString().replace(/[-:]/g, "").split(".")[0]}Z`,
    `DTSTART:${ymd}T${hm(a.start_time)}`, `DTEND:${ymd}T${hm(a.end_time)}`,
    `SUMMARY:${clean("Appointment with " + (a.doctor?.full_name || "your doctor"))}`,
    `DESCRIPTION:${clean(a.reason)}`, "LOCATION:MediCare Clinic",
    "BEGIN:VALARM", "TRIGGER:-PT1H", "ACTION:DISPLAY", "DESCRIPTION:Appointment reminder", "END:VALARM",
    "END:VEVENT", "END:VCALENDAR",
  ].join("\r\n");
  const url = URL.createObjectURL(new Blob([ics], { type: "text/calendar" }));
  const link = Object.assign(document.createElement("a"), { href: url, download: `appointment-${a.id}.ics` });
  document.body.appendChild(link); link.click(); link.remove();
  URL.revokeObjectURL(url);
}