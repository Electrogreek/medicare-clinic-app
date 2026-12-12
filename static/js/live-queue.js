/* Patient live queue — "wait at home, not in the waiting room".
   Polls /queue/my-today every 30 s while the tab is visible. Needs api.js (apiFetch) + features.js (esc). */
const LiveQueue = (() => {
  const box = () => document.getElementById("live-queue");
  let timer = null;

  const STATUS = {
    waiting:    { label: "Not checked in", tone: "lq-wait" },
    checked_in: { label: "Checked in · waiting", tone: "lq-in" },
    in_consult: { label: "With the doctor now", tone: "lq-now" },
  };

  function card(q) {
    const s = STATUS[q.queue_status] || STATUS.waiting;
    const now = q.queue_status === "in_consult";
    const headline = now ? "It's your turn 🎉"
      : q.people_ahead === 0 ? "You're next"
      : `${q.people_ahead} ${q.people_ahead === 1 ? "person" : "people"} ahead of you`;
    const eta = now ? "" : q.wait_minutes <= 1 ? "Please be at the clinic now"
      : `Expected around <b>${esc(q.estimated_start)}</b> · ~${q.wait_minutes} min`;
    return `
      <article class="lq-card ${s.tone}" aria-live="polite">
        <div class="lq-pulse" aria-hidden="true"></div>
        <div class="lq-main">
          <div class="lq-kicker">Live queue · ${esc(q.doctor_name)} · slot ${esc(q.start_time)}</div>
          <div class="lq-head">${headline}</div>
          ${eta ? `<div class="lq-eta">${eta}</div>` : ""}
          <div class="lq-meta">
            <span class="lq-chip">${s.label}</span>
            ${q.now_serving && !now ? `<span class="lq-chip">Now serving ${esc(q.now_serving)} slot</span>` : ""}
            ${q.running_late_minutes >= 10 ? `<span class="lq-chip lq-late">Running ~${q.running_late_minutes} min late</span>` : ""}
            <span class="lq-chip">Avg consult ${q.avg_consult_minutes} min</span>
          </div>
        </div>
      </article>`;
  }

  async function refresh() {
    const el = box();
    if (!el) return;
    try {
      const rows = await apiFetch("/queue/my-today");
      el.hidden = !rows || !rows.length;
      if (!el.hidden) el.innerHTML = rows.map(card).join("");
    } catch { /* keep last good view on a network blip */ }
  }

  function start() {
    refresh();
    clearInterval(timer);
    timer = setInterval(() => { if (!document.hidden) refresh(); }, 30000);
    document.addEventListener("visibilitychange", () => { if (!document.hidden) refresh(); });
  }

  return { start, refresh };
})();