/* Video visits: "🎥 Make online" on upcoming visits, "🎥 Join video" when it's a video visit.
   Needs api.js. The room opens in a new tab (Jitsi Meet) — works on phone and laptop, nothing to install. */
const Video = (() => {
  let online = new Set();

  async function load() {
    try { online = new Set((await apiFetch("/video/mine")).online); } catch { online = new Set(); }
  }

  const upcoming = a => a.status === "scheduled" && new Date(`${a.appointment_date}T${a.start_time}`) > new Date();

  function button(a) {
    if (a.status !== "scheduled") return "";
    if (online.has(a.id)) {
      return `<button type="button" class="btn btn-primary btn-sm" style="margin-right:3px" onclick="Video.join(${a.id}, this)"
                aria-label="Join video visit">🎥 Join video</button>`;
    }
    const isPatient = (getUser() || {}).role === "patient";
    return isPatient && upcoming(a)
      ? `<button type="button" class="btn btn-secondary btn-sm" style="margin-right:3px" onclick="Video.makeOnline(${a.id}, this)"
           title="See the doctor by video call instead of visiting">🎥 Make online</button>`
      : "";
  }

  function say(msg, type) {
    showAlert("alert-box", msg, type);
    document.getElementById("alert-box")?.scrollIntoView({ behavior: "smooth", block: "center" });  // never off-screen
  }

  function refresh() {
    if (typeof loadDashboard === "function") loadDashboard();
    if (typeof loadAllAppointments === "function" && typeof allApptPage !== "undefined") loadAllAppointments(allApptPage);
    if (typeof loadQueue === "function" && document.getElementById("queue-tbody")) loadQueue("queue-tbody");
  }

  async function makeOnline(id, btn) {
    if (!confirm("Change this visit to a video call? You'll get a Join button 15 minutes before your slot.")) return;
    setLoading(btn, true);
    try {
      await apiFetch(`/video/${id}/online`, { method: "POST" });
      online.add(id);
      say("Changed to a video visit ✓ The doctor has been told.", "success");
      refresh();
    } catch (e) { say(e.message, "danger"); setLoading(btn, false); }
  }

  async function join(id, btn) {
    setLoading(btn, true);
    try {
      const { url } = await apiFetch(`/video/${id}/join`);  // room not open yet → friendly message, no tab
      const tab = window.open(url, "_blank", "noopener");
      if (!tab) location.href = url;                         // pop-up blocked → open in this tab instead
      say("Opening your video room in a new tab…", "success");
    } catch (e) {
      say(e.message, "warning");
    } finally { setLoading(btn, false); }
  }

  return { load, button, makeOnline, join };
})();