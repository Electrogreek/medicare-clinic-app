/* Pay consultation fee online (Razorpay Checkout: UPI / card / netbanking).
   Needs api.js. Button only shows when the server has Razorpay keys; otherwise patients pay at the clinic. */
const Pay = (() => {
  let enabled = false;
  let paid = new Set();

  async function load() {
    try {
      const r = await apiFetch("/payments/mine");
      enabled = r.enabled;
      paid = new Set(r.paid);
    } catch { enabled = false; }
  }

  function button(a) {
    if (!enabled || a.status !== "scheduled") return "";
    if (paid.has(a.id)) return `<span class="badge badge-completed" style="margin-right:3px">Paid ✓</span>`;
    return `<button class="btn btn-success btn-sm" style="margin-right:3px" onclick="Pay.start(${a.id}, this)">💳 Pay online</button>`;
  }

  function checkoutScript() {
    if (window.Razorpay) return Promise.resolve();
    return new Promise((ok, fail) => {
      const s = document.createElement("script");
      s.src = "https://checkout.razorpay.com/v1/checkout.js";
      s.onload = ok;
      s.onerror = () => fail(new Error("Couldn't reach the payment page. Check your internet and try again."));
      document.head.appendChild(s);
    });
  }

  function refreshLists() {
    if (typeof loadDashboard === "function") loadDashboard();
    if (typeof loadAllAppointments === "function" && typeof allApptPage !== "undefined") loadAllAppointments(allApptPage);
  }

  async function start(appointmentId, btn) {
    setLoading(btn, true);
    try {
      const [o] = await Promise.all([
        apiFetch("/payments/order", { method: "POST", body: JSON.stringify({ appointment_id: appointmentId }) }),
        checkoutScript(),
      ]);
      new Razorpay({
        key: o.key_id, order_id: o.order_id, amount: o.amount, currency: o.currency,
        name: o.name, description: o.description, prefill: o.prefill,
        image: "/static/img/icon-192.png", theme: { color: "#2563eb" },
        handler: async (r) => {
          try {
            await apiFetch("/payments/verify", { method: "POST", body: JSON.stringify(r) });
            paid.add(appointmentId);
            showAlert("alert-box", "Payment successful ✓ Your visit is confirmed.", "success");
            refreshLists();
          } catch (e) { showAlert("alert-box", e.message, "danger"); }
        },
        modal: { ondismiss: () => setLoading(btn, false) },
      }).open();
    } catch (e) {
      showAlert("alert-box", e.message, "danger");
      setLoading(btn, false);
    }
  }

  return { load, button, start };
})();