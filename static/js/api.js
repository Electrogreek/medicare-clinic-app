/**
 * MediCare Clinic — API client
 * All API calls go through this module. URLs use relative paths only.
 */

const API_BASE = "/api/v1";

// ── Token management ─────────────────────────────────────

function getToken() {
  return localStorage.getItem("mc_token");
}

function setToken(token) {
  localStorage.setItem("mc_token", token);
}

function clearToken() {
  localStorage.removeItem("mc_token");
  localStorage.removeItem("mc_user");
}

function getUser() {
  try {
    return JSON.parse(localStorage.getItem("mc_user") || "null");
  } catch {
    return null;
  }
}

function setUser(user) {
  localStorage.setItem("mc_user", JSON.stringify(user));
}

// ── Core fetch wrapper ────────────────────────────────────

async function apiFetch(path, options = {}) {
  const token = getToken();
  const headers = { "Content-Type": "application/json", ...options.headers };

  if (token) headers["Authorization"] = `Bearer ${token}`;

  const response = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  });

  // 401 → redirect to login
  if (response.status === 401) {
    clearToken();
    window.location.href = "/login";
    return;
  }

  let data;
  const contentType = response.headers.get("content-type") || "";
  if (contentType.includes("application/json")) {
    data = await response.json();
  } else {
    data = { message: await response.text() };
  }

  if (!response.ok) {
    const err = data.error || {};
    const msg = err.message || data.detail || "An unexpected error occurred.";
    const error = new Error(msg);
    error.status = response.status;
    error.code = err.code || "ERROR";
    error.details = err.details || {};
    throw error;
  }

  return data;
}

// ── Auth ──────────────────────────────────────────────────

const Auth = {
  async login(email, password) {
    const data = await apiFetch("/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    });
    setToken(data.access_token);
    const me = await Auth.me();
    setUser(me);
    return me;
  },

  async register(payload) {
    return apiFetch("/auth/register", { method: "POST", body: JSON.stringify(payload) });
  },

  async me() {
    return apiFetch("/auth/me");
  },

  async logout() {
    if (typeof Push !== "undefined") await Push.off();  // stop this device's alerts first (needs the token)
    clearToken();
    window.location.href = "/login";
  },
};

// ── Patients ──────────────────────────────────────────────

const Patients = {
  list(params = {}) {
    return apiFetch("/patients?" + new URLSearchParams(params));
  },
  get(id) {
    return apiFetch(`/patients/${id}`);
  },
  create(payload) {
    return apiFetch("/patients", { method: "POST", body: JSON.stringify(payload) });
  },
  update(id, payload) {
    return apiFetch(`/patients/${id}`, { method: "PUT", body: JSON.stringify(payload) });
  },
  deactivate(id) {
    return apiFetch(`/patients/${id}/deactivate`, { method: "PATCH" });
  },
};

// ── Doctors ───────────────────────────────────────────────

const Doctors = {
  list(params = {}) {
    return apiFetch("/doctors?" + new URLSearchParams(params));
  },
  get(id) {
    return apiFetch(`/doctors/${id}`);
  },
  create(payload) {
    return apiFetch("/doctors", { method: "POST", body: JSON.stringify(payload) });
  },
  update(id, payload) {
    return apiFetch(`/doctors/${id}`, { method: "PUT", body: JSON.stringify(payload) });
  },
  deactivate(id) {
    return apiFetch(`/doctors/${id}/deactivate`, { method: "PATCH" });
  },
};

// ── Appointments ──────────────────────────────────────────

const Appointments = {
  list(params = {}) {
    return apiFetch("/appointments?" + new URLSearchParams(params));
  },
  get(id) {
    return apiFetch(`/appointments/${id}`);
  },
  create(payload) {
    return apiFetch("/appointments", { method: "POST", body: JSON.stringify(payload) });
  },
  reschedule(id, payload) {
    return apiFetch(`/appointments/${id}/reschedule`, { method: "PUT", body: JSON.stringify(payload) });
  },
  cancel(id) {
    return apiFetch(`/appointments/${id}/cancel`, { method: "PATCH" });
  },
  complete(id) {
    return apiFetch(`/appointments/${id}/complete`, { method: "PATCH" });
  },
  availability(doctorId, date) {
    return apiFetch(`/appointments/availability?doctor_id=${doctorId}&appointment_date=${date}`);
  },
};

// ── Dashboard ─────────────────────────────────────────────

const Dashboard = {
  admin()  { return apiFetch("/dashboard/admin"); },
  patient(){ return apiFetch("/dashboard/patient"); },
  doctor() { return apiFetch("/dashboard/doctor"); },
  schedule(date) { return apiFetch(`/dashboard/schedule?schedule_date=${date}`); },
};

// ── UI Helpers ────────────────────────────────────────────

function showAlert(elementId, message, type = "danger") {
  const el = document.getElementById(elementId);
  if (!el) return;
  el.className = `alert alert-${type}`;
  el.textContent = message;
  el.style.display = "flex";
  setTimeout(() => { el.style.display = "none"; }, 6000);
}

function setLoading(btn, loading) {
  if (loading) {
    btn.disabled = true;
    btn.dataset.originalText = btn.innerHTML;
    btn.innerHTML = '<span class="spinner"></span> Loading...';
  } else {
    btn.disabled = false;
    btn.innerHTML = btn.dataset.originalText || btn.innerHTML;
  }
}

function formatDate(dateStr) {
  if (!dateStr) return "—";
  return new Date(dateStr + "T00:00:00").toLocaleDateString("en-GB", {
    day: "2-digit", month: "short", year: "numeric"
  });
}

function formatDateTime(dtStr) {
  if (!dtStr) return "—";
  return new Date(dtStr).toLocaleString("en-GB", {
    day: "2-digit", month: "short", year: "numeric",
    hour: "2-digit", minute: "2-digit"
  });
}

function badgeHtml(status) {
  const map = {
    active: "badge-active", inactive: "badge-inactive",
    scheduled: "badge-scheduled", completed: "badge-completed",
    cancelled: "badge-cancelled", admin: "badge-admin",
    patient: "badge-patient", doctor: "badge-doctor"
  };
  return `<span class="badge ${map[status] || ''}">${status}</span>`;
}

function requireAuth(expectedRole) {
  const user = getUser();
  if (!user || !getToken()) {
    clearToken();
    window.location.href = "/login";
    return false;
  }
  if (expectedRole && user.role !== expectedRole) {
    const dest = { admin: "/admin/dashboard", doctor: "/doctor/dashboard", patient: "/patient/dashboard", clinic_admin: "/clinic/dashboard" };
    window.location.href = dest[user.role] || "/login";
    return false;
  }
  return true;
}

function openModal(id) {
  document.getElementById(id).classList.add("open");
}

function closeModal(id) {
  document.getElementById(id).classList.remove("open");
}

// Close modal on overlay click
document.addEventListener("click", (e) => {
  if (e.target.classList.contains("modal-overlay")) {
    e.target.classList.remove("open");
  }
});

// Close on Escape
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") {
    document.querySelectorAll(".modal-overlay.open").forEach(m => m.classList.remove("open"));
  }
});