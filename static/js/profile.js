/**
 * MediCare Clinic — profile pages (doctor + patient) and change-password modal (all roles).
 * Load AFTER api.js and features.js (uses esc(), starsHtml()).
 */
const Profile = (() => {
  let data = null, rootId = null;
  const WEEK = [["Monday","M"],["Tuesday","T"],["Wednesday","W"],["Thursday","T"],["Friday","F"],["Saturday","S"],["Sunday","S"]];
  const ICON = {
    user:  '<svg width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24" aria-hidden="true"><path d="M20 21v-2a4 4 0 00-4-4H8a4 4 0 00-4 4v2"/><circle cx="12" cy="7" r="4"/></svg>',
    heart: '<svg width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24" aria-hidden="true"><path d="M20.8 4.6a5.5 5.5 0 00-7.8 0L12 5.7l-1-1.1a5.5 5.5 0 00-7.8 7.8L12 21l8.8-8.6a5.5 5.5 0 000-7.8z"/></svg>',
    phone: '<svg width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24" aria-hidden="true"><path d="M22 16.9v3a2 2 0 01-2.2 2 19.8 19.8 0 01-8.6-3.1 19.5 19.5 0 01-6-6A19.8 19.8 0 012.1 4.2 2 2 0 014.1 2h3a2 2 0 012 1.7c.1.9.4 1.8.7 2.7a2 2 0 01-.5 2.1L8 9.8a16 16 0 006 6l1.3-1.3a2 2 0 012.1-.4c.9.3 1.8.6 2.7.7a2 2 0 011.7 2z"/></svg>',
    clock: '<svg width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></svg>',
    book:  '<svg width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24" aria-hidden="true"><path d="M4 19.5A2.5 2.5 0 016.5 17H20V3H6.5A2.5 2.5 0 004 5.5v14zM20 17v4H6.5A2.5 2.5 0 014 18.5"/></svg>',
    lock:  '<svg width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="11" width="18" height="11" rx="2"/><path d="M7 11V7a5 5 0 0110 0v4"/></svg>',
    pin:   '<svg width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24" aria-hidden="true"><path d="M21 10c0 7-9 13-9 13S3 17 3 10a9 9 0 0118 0z"/><circle cx="12" cy="10" r="3"/></svg>',
    check: '<svg width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24" aria-hidden="true"><path d="M9 12l2 2 4-4M21 12a9 9 0 11-18 0 9 9 0 0118 0z"/></svg>',
  };
  const initials = n => (n || "?").replace("Dr. ", "").split(" ").map(w => w[0]).join("").slice(0, 2).toUpperCase();
  const val = (v, fallback = "Not added yet") => v || v === 0 ? esc(v) : `<span class="muted">${fallback}</span>`;
  const since = iso => new Date(iso).toLocaleDateString("en-GB", { month: "short", year: "numeric" });
  const age = dob => { const d = new Date(dob + "T00:00:00"), t = new Date(); let a = t.getFullYear() - d.getFullYear();
    if (t < new Date(t.getFullYear(), d.getMonth(), d.getDate())) a--; return a; };

  function bmi(h, w) {
    if (!h || !w) return null;
    const v = w / ((h / 100) ** 2);
    const cat = v < 18.5 ? "Underweight" : v < 25 ? "Healthy" : v < 30 ? "Overweight" : "Obese";
    return { v: v.toFixed(1), cat, pos: Math.min(100, Math.max(0, (v - 12) / (40 - 12) * 100)) };
  }

  function completeness(items) {
    const done = items.filter(i => i[1]).length;
    const pct = Math.round(done / items.length * 100);
    return `<div class="pf-card"><h3>${ICON.check}Profile strength</h3>
      <div class="complete"><div class="ring" style="--p:${pct}" role="img" aria-label="Profile ${pct}% complete"><span>${pct}%</span></div>
      <ul class="todo">${items.map(([label, ok]) => `<li class="${ok ? "done" : ""}">${label}</li>`).join("")}</ul></div>
      ${pct < 100 ? `<button class="btn btn-outline btn-sm mt-16" onclick="Profile.edit()">Complete profile</button>` : ""}</div>`;
  }

  function securityCard() {
    return `<div class="pf-card"><h3>${ICON.lock}Security</h3>
      <p class="text-secondary text-sm mb-16">Signed in as <strong>${esc(data.email)}</strong></p>
      <button class="btn btn-secondary btn-sm" onclick="Profile.openPassword()">Change password</button></div>`;
  }

  // ── Doctor ──
  function renderDoctor(d) {
    const s = d.stats;
    return `<div class="pf">
      <section class="pf-hero">
        <div class="pf-cover"></div>
        <div class="pf-head">
          <div class="pf-avatar" aria-hidden="true">${esc(initials(d.full_name))}</div>
          <div class="pf-id">
            <div class="pf-name">${esc(d.full_name)}</div>
            <div class="pf-chips">
              <span class="pf-chip tone">${esc(d.specialization)}</span>
              ${d.experience_years != null ? `<span class="pf-chip">${esc(d.experience_years)} yrs experience</span>` : ""}
              ${d.consultation_fee != null ? `<span class="pf-chip">₹${esc(d.consultation_fee)} / visit</span>` : ""}
              ${badgeHtml(d.status)}
            </div>
          </div>
          <div class="pf-actions"><button class="btn btn-primary" onclick="Profile.edit()">Edit profile</button></div>
        </div>
        <div class="pf-stats">
          <div class="pf-stat"><strong>${s.rating ? "★ " + s.rating : "—"}</strong><span>${s.review_count} review${s.review_count === 1 ? "" : "s"}</span></div>
          <div class="pf-stat"><strong>${s.patients_seen}</strong><span>Patients seen</span></div>
          <div class="pf-stat"><strong>${s.visits_completed}</strong><span>Visits completed</span></div>
          <div class="pf-stat"><strong>${since(d.member_since)}</strong><span>Member since</span></div>
        </div>
      </section>
      <div class="pf-grid">
        <div class="pf-col">
          <div class="pf-card"><h3>${ICON.user}About</h3>
            ${d.bio ? `<p class="pf-about">${esc(d.bio)}</p>` : `<p class="pf-empty">Add a short bio so patients know your approach and interests.</p>`}</div>
          <div class="pf-card"><h3>${ICON.book}Credentials</h3>
            <div class="pf-rows">
              <div class="pf-row"><label>Qualifications</label><div>${val(d.qualifications)}</div></div>
              <div class="pf-row"><label>Experience</label><div>${d.experience_years != null ? esc(d.experience_years) + " years" : val("")}</div></div>
              <div class="pf-row"><label>Languages</label><div>${val(d.languages)}</div></div>
              <div class="pf-row"><label>Consultation fee</label><div>${d.consultation_fee != null ? "₹" + esc(d.consultation_fee) : val("")}</div></div>
            </div></div>
          <div class="pf-card"><h3>${ICON.clock}Weekly schedule</h3>
            <div class="pf-week">${WEEK.map(([f, l]) => `<span class="${d.working_days.includes(f) ? "on" : ""}" title="${f}">${l}</span>`).join("")}</div>
            <p class="text-secondary">${esc(d.working_start_time)} – ${esc(d.working_end_time)} · 30-minute appointments</p>
            <p class="text-muted text-sm mt-8">Need a day off? Use <strong>Leave Days</strong> in the menu. Hours are managed by the clinic admin.</p></div>
        </div>
        <div class="pf-col">
          ${completeness([["Bio", !!d.bio], ["Qualifications", !!d.qualifications], ["Experience", d.experience_years != null],
                          ["Languages", !!d.languages], ["Consultation fee", d.consultation_fee != null]])}
          <div class="pf-card"><h3>${ICON.phone}Contact</h3>
            <div class="pf-rows" style="grid-template-columns:1fr">
              <div class="pf-row"><label>Email</label><div>${esc(d.email)}</div></div>
              <div class="pf-row"><label>Phone</label><div>${esc(d.contact_number)}</div></div>
            </div></div>
          ${securityCard()}
        </div>
      </div></div>`;
  }

  // ── Patient ──
  function renderPatient(p) {
    const s = p.stats, b = bmi(p.height_cm, p.weight_kg);
    return `<div class="pf">
      <section class="pf-hero">
        <div class="pf-cover"></div>
        <div class="pf-head">
          <div class="pf-avatar" aria-hidden="true">${esc(initials(p.full_name))}</div>
          <div class="pf-id">
            <div class="pf-name">${esc(p.full_name)}</div>
            <div class="pf-chips">
              <span class="pf-chip">${age(p.date_of_birth)} yrs · <span style="text-transform:capitalize">${esc(p.gender)}</span></span>
              ${p.blood_group ? `<span class="pf-chip red">🩸 ${esc(p.blood_group)}</span>` : ""}
              <span class="pf-chip tone">Patient since ${since(p.member_since)}</span>
            </div>
          </div>
          <div class="pf-actions"><button class="btn btn-primary" onclick="Profile.edit()">Edit profile</button></div>
        </div>
        <div class="pf-stats">
          <div class="pf-stat"><strong>${s.visits_completed}</strong><span>Visits completed</span></div>
          <div class="pf-stat"><strong>${s.upcoming}</strong><span>Upcoming</span></div>
          <div class="pf-stat"><strong>${s.doctors_seen}</strong><span>Doctors seen</span></div>
          <div class="pf-stat"><strong>${b ? b.v : "—"}</strong><span>BMI${b ? " · " + b.cat : ""}</span></div>
        </div>
      </section>
      <div class="pf-grid">
        <div class="pf-col">
          <div class="pf-card"><h3>${ICON.user}Personal details</h3>
            <div class="pf-rows">
              <div class="pf-row"><label>Date of birth</label><div>${formatDate(p.date_of_birth)}</div></div>
              <div class="pf-row"><label>Gender</label><div style="text-transform:capitalize">${esc(p.gender)}</div></div>
              <div class="pf-row"><label>Phone</label><div>${esc(p.contact_number)}</div></div>
              <div class="pf-row"><label>Email</label><div>${esc(p.email)}</div></div>
            </div></div>
          <div class="pf-card"><h3>${ICON.heart}Health information</h3>
            <div class="pf-rows">
              <div class="pf-row"><label>Blood group</label><div>${val(p.blood_group)}</div></div>
              <div class="pf-row"><label>Height</label><div>${p.height_cm ? esc(p.height_cm) + " cm" : val("")}</div></div>
              <div class="pf-row"><label>Weight</label><div>${p.weight_kg ? esc(p.weight_kg) + " kg" : val("")}</div></div>
              <div class="pf-row"><label>Allergies</label><div>${p.allergies ? '<span class="muted">See below</span>' : val("", "None recorded")}</div></div>
            </div>
            ${p.allergies ? `<div class="pf-allergy mt-8">⚠ ${esc(p.allergies)}</div>` : ""}
            ${b ? `<div class="bmi"><div><strong>${b.v}</strong><div class="text-sm text-muted">${b.cat}</div></div>
                   <div class="bmi-bar" aria-hidden="true"><i style="left:${b.pos}%"></i></div></div>` : ""}</div>
          <div class="pf-card"><h3>${ICON.pin}Emergency contact & address</h3>
            <div class="pf-rows">
              <div class="pf-row"><label>Emergency contact</label><div>${val(p.emergency_name)}</div></div>
              <div class="pf-row"><label>Emergency phone</label><div>${val(p.emergency_phone)}</div></div>
              <div class="pf-row" style="grid-column:1/-1"><label>Address</label><div>${val(p.address)}</div></div>
            </div></div>
        </div>
        <div class="pf-col">
          ${completeness([["Blood group", !!p.blood_group], ["Height & weight", !!(p.height_cm && p.weight_kg)],
                          ["Emergency contact", !!(p.emergency_name && p.emergency_phone)], ["Address", !!p.address]])}
          <div class="pf-card"><h3>${ICON.book}Quick links</h3>
            <button class="pf-link" onclick="openHistory(user.patient_id)">Medical history <span>→</span></button>
            <button class="pf-link" onclick="showSection('book',document.getElementById('nav-book'))">Book an appointment <span>→</span></button>
            <button class="pf-link" onclick="showSection('appointments',document.getElementById('nav-appts'))">My appointments <span>→</span></button>
          </div>
          ${securityCard()}
        </div>
      </div></div>`;
  }

  // ── Edit modal ──
  function field(id, label, value, attrs = "", type = "text") {
    return `<div class="form-group"><label class="form-label" for="${id}">${label}</label>
      <input id="${id}" type="${type}" class="form-control" value="${esc(value ?? "")}" ${attrs}><div class="form-error" id="${id}-error"></div></div>`;
  }
  function editForm() {
    if (data.role === "doctor") return `
      <div class="form-group"><label class="form-label" for="pe-bio">About you</label>
        <textarea id="pe-bio" class="form-control" rows="4" maxlength="1000" placeholder="Your approach, interests and what patients can expect"
          oninput="document.getElementById('pe-bio-count').textContent=this.value.length+' / 1000'">${esc(data.bio)}</textarea>
        <div class="counter" id="pe-bio-count">${data.bio.length} / 1000</div></div>
      ${field("pe-qual", "Qualifications", data.qualifications, 'maxlength="200" placeholder="MBBS, MD (Medicine)"')}
      <div class="form-row">${field("pe-exp", "Experience (years)", data.experience_years, 'min="0" max="60"', "number")}
        ${field("pe-fee", "Consultation fee (₹)", data.consultation_fee, 'min="0" max="100000"', "number")}</div>
      <div class="form-row">${field("pe-lang", "Languages", data.languages, 'maxlength="120" placeholder="English, Hindi"')}
        ${field("pe-phone", "Phone", data.contact_number, 'maxlength="20"', "tel")}</div>`;
    const bg = ["", "A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"];
    return `
      <div class="form-row">${field("pe-name", "Full name", data.full_name, 'maxlength="100"')}
        ${field("pe-phone", "Phone", data.contact_number, 'maxlength="20"', "tel")}</div>
      <div class="form-row">
        <div class="form-group"><label class="form-label" for="pe-blood">Blood group</label>
          <select id="pe-blood" class="form-control">${bg.map(g => `<option value="${g}" ${g === data.blood_group ? "selected" : ""}>${g || "Select"}</option>`).join("")}</select></div>
        <div class="form-row" style="gap:10px">${field("pe-h", "Height (cm)", data.height_cm, 'min="40" max="250"', "number")}
          ${field("pe-w", "Weight (kg)", data.weight_kg, 'min="2" max="350" step="0.1"', "number")}</div></div>
      <div class="form-group"><label class="form-label" for="pe-allergy">Allergies</label>
        <textarea id="pe-allergy" class="form-control" rows="2" maxlength="500" placeholder="e.g. Penicillin, nuts">${esc(data.allergies)}</textarea></div>
      <div class="form-row">${field("pe-en", "Emergency contact name", data.emergency_name, 'maxlength="100"')}
        ${field("pe-ep", "Emergency contact phone", data.emergency_phone, 'maxlength="20"', "tel")}</div>
      ${field("pe-addr", "Address", data.address, 'maxlength="250" placeholder="Street, city, PIN"')}`;
  }

  function ensureModals() {
    if (document.getElementById("pf-edit-modal")) return;
    document.body.insertAdjacentHTML("beforeend", `
      <div class="modal-overlay" id="pf-edit-modal"><div class="modal" role="dialog" aria-modal="true" aria-labelledby="pf-edit-title">
        <div class="modal-header"><span class="modal-title" id="pf-edit-title">Edit profile</span>
          <button class="modal-close" onclick="closeModal('pf-edit-modal')" aria-label="Close">✕</button></div>
        <div class="modal-body"><div id="pf-edit-alert" class="alert" style="display:none" role="alert"></div><div id="pf-edit-body"></div></div>
        <div class="modal-footer"><button class="btn btn-secondary" onclick="closeModal('pf-edit-modal')">Cancel</button>
          <button class="btn btn-primary" id="pf-save" onclick="Profile.save()">Save changes</button></div></div></div>
      <div class="modal-overlay" id="pf-pw-modal"><div class="modal" role="dialog" aria-modal="true" aria-labelledby="pf-pw-title" style="max-width:440px">
        <div class="modal-header"><span class="modal-title" id="pf-pw-title">Change password</span>
          <button class="modal-close" onclick="closeModal('pf-pw-modal')" aria-label="Close">✕</button></div>
        <div class="modal-body"><div id="pf-pw-alert" class="alert" style="display:none" role="alert"></div>
          ${field("pw-current", "Current password", "", 'autocomplete="current-password"', "password")}
          ${field("pw-new", "New password", "", 'autocomplete="new-password" placeholder="At least 8 characters"', "password")}
          ${field("pw-confirm", "Confirm new password", "", 'autocomplete="new-password"', "password")}</div>
        <div class="modal-footer"><button class="btn btn-secondary" onclick="closeModal('pf-pw-modal')">Cancel</button>
          <button class="btn btn-primary" id="pf-pw-save" onclick="Profile.savePassword()">Update password</button></div></div></div>`);
  }

  const num = id => { const v = document.getElementById(id).value.trim(); return v === "" ? null : Number(v); };
  const txt = id => document.getElementById(id).value.trim();

  return {
    async mount(id) {
      rootId = id;
      const root = document.getElementById(id);
      root.innerHTML = '<div class="empty-state"><span class="spinner"></span></div>';
      try {
        data = await apiFetch("/profile/me");
        root.innerHTML = data.role === "doctor" ? renderDoctor(data) : renderPatient(data);
      } catch (e) { root.innerHTML = `<div class="alert alert-danger">${esc(e.message)}</div>`; }
    },
    edit() {
      ensureModals();
      document.getElementById("pf-edit-body").innerHTML = editForm();
      document.getElementById("pf-edit-alert").style.display = "none";
      openModal("pf-edit-modal");
    },
    async save() {
      const btn = document.getElementById("pf-save"); setLoading(btn, true);
      const payload = data.role === "doctor"
        ? { bio: txt("pe-bio"), qualifications: txt("pe-qual"), experience_years: num("pe-exp"), consultation_fee: num("pe-fee"),
            languages: txt("pe-lang"), contact_number: txt("pe-phone") }
        : { full_name: txt("pe-name"), contact_number: txt("pe-phone"), blood_group: document.getElementById("pe-blood").value,
            height_cm: num("pe-h"), weight_kg: num("pe-w"), allergies: txt("pe-allergy"),
            emergency_name: txt("pe-en"), emergency_phone: txt("pe-ep"), address: txt("pe-addr") };
      try {
        data = await apiFetch(`/profile/me/${data.role}`, { method: "PUT", body: JSON.stringify(payload) });
        closeModal("pf-edit-modal");
        document.getElementById(rootId).innerHTML = data.role === "doctor" ? renderDoctor(data) : renderPatient(data);
        showAlert("alert-box", "Profile updated", "success");
      } catch (e) {
        showAlert("pf-edit-alert", e.details && Object.keys(e.details).length
          ? "Please check: " + Object.keys(e.details).map(k => k.split(".").pop().replace(/_/g, " ")).join(", ") : e.message, "danger");
      } finally { setLoading(btn, false); }
    },
    openPassword() {
      ensureModals();
      ["pw-current", "pw-new", "pw-confirm"].forEach(i => document.getElementById(i).value = "");
      document.getElementById("pf-pw-alert").style.display = "none";
      openModal("pf-pw-modal");
    },
    async savePassword() {
      const cur = document.getElementById("pw-current").value, nw = document.getElementById("pw-new").value;
      if (nw.length < 8) return showAlert("pf-pw-alert", "New password must be at least 8 characters.", "danger");
      if (nw !== document.getElementById("pw-confirm").value) return showAlert("pf-pw-alert", "New passwords don't match.", "danger");
      const btn = document.getElementById("pf-pw-save"); setLoading(btn, true);
      try {
        await apiFetch("/profile/change-password", { method: "POST", body: JSON.stringify({ current_password: cur, new_password: nw }) });
        closeModal("pf-pw-modal");
        showAlert("alert-box", "Password changed. Use the new one next time you sign in.", "success");
      } catch (e) { showAlert("pf-pw-alert", e.message, "danger"); }
      finally { setLoading(btn, false); }
    },
  };
})();

// Greeting for dashboard welcome heroes
function greeting() {
  const h = new Date().getHours();
  return h < 12 ? "Good morning" : h < 17 ? "Good afternoon" : "Good evening";
}