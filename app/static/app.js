/* LabReserve web UI (Week 3 - Member B).
 * Plain JavaScript, no framework/build step.
 * Security: all server data is rendered with textContent (never innerHTML) to prevent XSS.
 * Every data region implements the 4 mandatory states: loading, empty, error, success.
 *
 * Demo helpers for the report/video (client-side only, never affect the server):
 *   ?simulate=slow     -> adds 2.5 s latency to every API call (shows "loading" state)
 *   ?simulate=offline  -> makes every data GET fail like a network outage (shows "error" state)
 */
"use strict";

(() => {
  const API = "/api/v1";
  const TOKEN_KEY = "labreserve.token";
  const USER_KEY = "labreserve.user";
  const simulate = new URLSearchParams(window.location.search).get("simulate");

  const STATUS_LABELS = {
    confirmed: "Onaylandı",
    checked_in: "Giriş yapıldı",
    cancelled: "İptal edildi",
    expired: "Süresi doldu",
  };
  const TYPE_LABELS = { room: "Oda", equipment: "Ekipman" };

  let session = loadSession();
  let resourcesById = new Map();

  // ------------------------------------------------------------------ helpers
  const $ = (sel) => document.querySelector(sel);

  function el(tag, attrs = {}, children = []) {
    const node = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) {
      if (v === undefined || v === null || v === false) continue;
      if (k === "text") node.textContent = v;
      else if (k === "className") node.className = v;
      else if (k.startsWith("on") && typeof v === "function") node.addEventListener(k.slice(2), v);
      else node.setAttribute(k, v === true ? "" : String(v));
    }
    for (const child of [].concat(children)) {
      if (child === null || child === undefined) continue;
      node.append(child instanceof Node ? child : document.createTextNode(String(child)));
    }
    return node;
  }

  function announce(message) {
    const a = $("#announcer");
    a.textContent = "";
    window.setTimeout(() => { a.textContent = message; }, 50);
  }

  function fmtDate(iso) {
    if (!iso) return "—";
    const d = new Date(iso);
    return d.toLocaleString("tr-TR", { dateStyle: "medium", timeStyle: "short" });
  }

  function toLocalInputValue(date) {
    const pad = (n) => String(n).padStart(2, "0");
    return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
  }

  function loadSession() {
    try {
      const token = sessionStorage.getItem(TOKEN_KEY);
      const user = JSON.parse(sessionStorage.getItem(USER_KEY) || "null");
      return token && user ? { token, user } : null;
    } catch {
      return null;
    }
  }

  function saveSession(s) {
    session = s;
    if (s) {
      sessionStorage.setItem(TOKEN_KEY, s.token);
      sessionStorage.setItem(USER_KEY, JSON.stringify(s.user));
    } else {
      sessionStorage.removeItem(TOKEN_KEY);
      sessionStorage.removeItem(USER_KEY);
    }
  }

  class ApiError extends Error {
    constructor(status, code, message) {
      super(message);
      this.status = status;
      this.code = code;
    }
  }

  async function api(path, { method = "GET", body, headers = {} } = {}) {
    if (simulate === "slow") await new Promise((r) => setTimeout(r, 2500));
    if (simulate === "offline" && method === "GET") {
      throw new ApiError(0, "NETWORK_ERROR", "Sunucuya ulaşılamadı. İnternet bağlantınızı kontrol edip tekrar deneyin.");
    }
    const h = { Accept: "application/json", ...headers };
    if (body !== undefined) h["Content-Type"] = "application/json";
    if (session) h.Authorization = `Bearer ${session.token}`;

    let res;
    try {
      res = await fetch(API + path, { method, headers: h, body: body !== undefined ? JSON.stringify(body) : undefined });
    } catch {
      throw new ApiError(0, "NETWORK_ERROR", "Sunucuya ulaşılamadı. İnternet bağlantınızı kontrol edip tekrar deneyin.");
    }
    let data = null;
    try { data = await res.json(); } catch { data = null; }

    if (!res.ok) {
      if (res.status === 401 && session && !path.startsWith("/auth/login")) {
        handleSessionExpired();
      }
      let code = `HTTP_${res.status}`;
      let message = `Beklenmeyen bir hata oluştu (HTTP ${res.status}).`;
      if (data && data.error) {
        code = data.error.code;
        message = data.error.message;
      } else if (data && Array.isArray(data.detail)) {
        code = "VALIDATION_ERROR";
        message = "Girdi doğrulanamadı: " + data.detail.map((d) => `${(d.loc || []).slice(1).join(".")}: ${d.msg}`).join("; ");
      }
      throw new ApiError(res.status, code, message);
    }
    return data;
  }

  // ------------------------------------------------------------------ 4 UI states
  /**
   * Render one of the 4 mandatory states inside a data region.
   * @param {string} key   region prefix, e.g. "resources" -> #resources-state / #resources-table
   * @param {"loading"|"empty"|"error"|"success"} state
   */
  function renderState(key, state, opts = {}) {
    const region = $(`#${key}-region`);
    const box = $(`#${key}-state`);
    const table = $(`#${key}-table`);
    box.replaceChildren();
    box.className = "state";
    box.removeAttribute("role");
    region.setAttribute("aria-busy", state === "loading" ? "true" : "false");

    if (state === "loading") {
      table.hidden = true;
      box.classList.add("state-loading");
      box.setAttribute("role", "status");
      box.append(el("span", { className: "spinner", "aria-hidden": "true" }), el("p", { text: opts.message || "Yükleniyor…" }));
    } else if (state === "empty") {
      table.hidden = true;
      box.classList.add("state-empty");
      box.setAttribute("role", "status");
      box.append(el("span", { className: "state-icon", "aria-hidden": "true", text: "📭" }), el("p", { text: opts.message || "Gösterilecek kayıt yok." }));
      if (opts.action) box.append(opts.action);
    } else if (state === "error") {
      table.hidden = true;
      box.classList.add("state-error");
      box.setAttribute("role", "alert");
      box.append(
        el("span", { className: "state-icon", "aria-hidden": "true", text: "⚠️" }),
        el("p", { text: opts.message || "Veriler yüklenemedi." }),
        el("button", { type: "button", className: "btn btn-secondary btn-small", text: "Tekrar dene", onclick: opts.retry }),
      );
    } else if (state === "success") {
      table.hidden = false;
      if (opts.message) {
        box.classList.add("state-success");
        box.setAttribute("role", "status");
        box.append(el("span", { className: "state-icon", "aria-hidden": "true", text: "✅" }), el("p", { text: opts.message }));
      } else {
        box.className = "state";
      }
    }
  }

  function renderFormStatus(target, kind, message) {
    const box = $(target);
    box.replaceChildren();
    box.className = "form-status";
    box.removeAttribute("role");
    if (!kind) return;
    box.classList.add(`state-${kind}`);
    if (kind === "error") box.setAttribute("role", "alert");
    const icon = { loading: null, success: "✅", error: "⚠️" }[kind];
    if (kind === "loading") box.append(el("span", { className: "spinner", "aria-hidden": "true" }));
    else box.append(el("span", { className: "state-icon", "aria-hidden": "true", text: icon }));
    box.append(el("p", { text: message }));
  }

  function badge(status) {
    return el("span", { className: `badge badge-${status}`, text: STATUS_LABELS[status] || status });
  }

  function resourceLabel(id) {
    const r = resourcesById.get(id);
    return r ? `${r.code} – ${r.name}` : `Kaynak #${id}`;
  }

  // ------------------------------------------------------------------ data loaders
  async function loadResources() {
    renderState("resources", "loading", { message: "Kaynaklar yükleniyor…" });
    const select = $("#create-resource");
    try {
      const list = await api("/resources");
      resourcesById = new Map(list.map((r) => [r.id, r]));
      select.replaceChildren(el("option", { value: "", text: list.length ? "Bir kaynak seçin" : "Uygun kaynak yok" }));
      list.forEach((r) => select.append(el("option", { value: r.id, text: `${r.code} – ${r.name}` })));
      if (!list.length) {
        renderState("resources", "empty", { message: "Şu anda rezerve edilebilir aktif kaynak bulunmuyor." });
        return;
      }
      const tbody = $("#resources-table tbody");
      tbody.replaceChildren(...list.map((r) =>
        el("tr", {}, [el("td", { text: r.code }), el("td", { text: r.name }), el("td", { text: TYPE_LABELS[r.resource_type] || r.resource_type }), el("td", { text: r.capacity })]),
      ));
      renderState("resources", "success", { message: `${list.length} kaynak listelendi.` });
    } catch (err) {
      select.replaceChildren(el("option", { value: "", text: "Kaynaklar yüklenemedi" }));
      renderState("resources", "error", { message: err.message, retry: loadResources });
    }
  }

  function actionButtons(r, reload) {
    const wrap = el("div", { className: "actions" });
    if (r.status === "confirmed") {
      wrap.append(
        el("button", {
          type: "button", className: "btn btn-secondary btn-small",
          "aria-label": `Rezervasyon ${r.id} için giriş (check-in) yap`, text: "Check-in",
          onclick: () => reservationAction(r.id, "check-in", reload),
        }),
        el("button", {
          type: "button", className: "btn btn-danger btn-small",
          "aria-label": `Rezervasyon ${r.id} iptal et`, text: "İptal et",
          onclick: () => reservationAction(r.id, "cancel", reload),
        }),
      );
    } else {
      wrap.append(el("span", { className: "hint-inline", text: "İşlem yok" }));
    }
    return wrap;
  }

  async function loadMyReservations(successMessage) {
    renderState("my", "loading", { message: "Rezervasyonlarınız yükleniyor…" });
    try {
      const list = await api(`/reservations?user_id=${encodeURIComponent(session.user.id)}`);
      if (!list.length) {
        renderState("my", "empty", {
          message: "Henüz bir rezervasyonunuz yok.",
          action: el("a", { href: "#create-section", className: "btn btn-primary btn-small", text: "İlk rezervasyonu oluştur" }),
        });
        return;
      }
      const tbody = $("#my-table tbody");
      tbody.replaceChildren(...list.map((r) =>
        el("tr", {}, [
          el("td", { text: r.id }), el("td", { text: resourceLabel(r.resource_id) }),
          el("td", { text: fmtDate(r.start_time) }), el("td", { text: fmtDate(r.end_time) }),
          el("td", { text: r.purpose || "—" }), el("td", {}, badge(r.status)),
          el("td", {}, actionButtons(r, loadMyReservations)),
        ]),
      ));
      renderState("my", "success", { message: successMessage || `${list.length} rezervasyon listelendi.` });
    } catch (err) {
      renderState("my", "error", { message: err.message, retry: () => loadMyReservations() });
    }
  }

  async function loadAdminReservations(successMessage) {
    renderState("admin-res", "loading");
    try {
      const list = await api("/reservations");
      if (!list.length) { renderState("admin-res", "empty", { message: "Sistemde henüz rezervasyon yok." }); return; }
      $("#admin-res-table tbody").replaceChildren(...list.map((r) =>
        el("tr", {}, [
          el("td", { text: r.id }), el("td", { text: `#${r.user_id}` }), el("td", { text: resourceLabel(r.resource_id) }),
          el("td", { text: fmtDate(r.start_time) }), el("td", { text: fmtDate(r.end_time) }),
          el("td", {}, badge(r.status)), el("td", {}, actionButtons(r, loadAdminReservations)),
        ]),
      ));
      renderState("admin-res", "success", { message: successMessage || `${list.length} rezervasyon (tüm kullanıcılar).` });
    } catch (err) {
      renderState("admin-res", "error", { message: err.message, retry: () => loadAdminReservations() });
    }
  }

  async function loadAuditLogs() {
    renderState("admin-audit", "loading");
    try {
      const list = await api("/admin/audit-logs?limit=100");
      if (!list.length) { renderState("admin-audit", "empty", { message: "Henüz denetim kaydı yok." }); return; }
      $("#admin-audit-table tbody").replaceChildren(...list.map((a) =>
        el("tr", {}, [
          el("td", { text: a.id }), el("td", { text: fmtDate(a.created_at) }),
          el("td", { text: a.actor_user_id === null ? "—" : `#${a.actor_user_id}` }),
          el("td", { text: a.action }), el("td", { text: `${a.entity_type}:${a.entity_id}` }),
          el("td", { className: "details-cell", text: JSON.stringify(a.details) }),
        ]),
      ));
      renderState("admin-audit", "success", { message: `Son ${list.length} denetim kaydı.` });
    } catch (err) {
      renderState("admin-audit", "error", { message: err.message, retry: loadAuditLogs });
    }
  }

  async function loadUsers() {
    renderState("admin-users", "loading");
    try {
      const list = await api("/users");
      if (!list.length) { renderState("admin-users", "empty", { message: "Kayıtlı kullanıcı yok." }); return; }
      $("#admin-users-table tbody").replaceChildren(...list.map((u) =>
        el("tr", {}, [el("td", { text: u.id }), el("td", { text: u.student_no }), el("td", { text: u.full_name }), el("td", { text: u.email }), el("td", { text: u.role })]),
      ));
      renderState("admin-users", "success", { message: `${list.length} kullanıcı.` });
    } catch (err) {
      renderState("admin-users", "error", { message: err.message, retry: loadUsers });
    }
  }

  // ------------------------------------------------------------------ actions
  async function reservationAction(id, action, reload) {
    const verb = action === "cancel" ? "iptal etmek" : "check-in yapmak";
    if (!window.confirm(`Rezervasyon #${id} için ${verb} istediğinize emin misiniz?`)) return;
    try {
      await api(`/reservations/${id}/${action}`, { method: "POST" });
      const msg = action === "cancel" ? `Rezervasyon #${id} iptal edildi.` : `Rezervasyon #${id} için check-in yapıldı.`;
      announce(msg);
      await reload(msg);
      if (session.user.role === "admin" && reload !== loadAdminReservations) loadAdminReservations();
      if (reload === loadAdminReservations) loadMyReservations();
    } catch (err) {
      const key = reload === loadAdminReservations ? "admin-res" : "my";
      renderState(key, "error", { message: `İşlem başarısız: ${err.message}`, retry: () => reload() });
    }
  }

  function validateCreateForm(form) {
    const errors = [];
    const fields = ["create-resource", "create-start", "create-end"].map((id) => document.getElementById(id));
    fields.forEach((f) => f.removeAttribute("aria-invalid"));
    if (!form.resource_id.value) { errors.push("Lütfen bir kaynak seçin."); fields[0].setAttribute("aria-invalid", "true"); }
    if (!form.start_time.value) { errors.push("Başlangıç zamanı gerekli."); fields[1].setAttribute("aria-invalid", "true"); }
    if (!form.end_time.value) { errors.push("Bitiş zamanı gerekli."); fields[2].setAttribute("aria-invalid", "true"); }
    if (form.start_time.value && form.end_time.value) {
      const mins = (new Date(form.end_time.value) - new Date(form.start_time.value)) / 60000;
      if (mins <= 0) { errors.push("Bitiş zamanı başlangıçtan sonra olmalıdır."); fields[2].setAttribute("aria-invalid", "true"); }
      else if (mins < 30) { errors.push("Süre en az 30 dakika olmalıdır."); fields[2].setAttribute("aria-invalid", "true"); }
      else if (mins > 240) { errors.push("Süre en fazla 4 saat olabilir."); fields[2].setAttribute("aria-invalid", "true"); }
    }
    return { errors, firstInvalid: fields.find((f) => f.getAttribute("aria-invalid") === "true") };
  }

  async function onCreateSubmit(ev) {
    ev.preventDefault();
    const form = ev.currentTarget;
    const { errors, firstInvalid } = validateCreateForm(form);
    if (errors.length) {
      renderFormStatus("#create-status", "error", errors.join(" "));
      if (firstInvalid) firstInvalid.focus();
      return;
    }
    const submit = $("#create-submit");
    submit.disabled = true;
    renderFormStatus("#create-status", "loading", "Rezervasyon oluşturuluyor…");
    try {
      const created = await api("/reservations", {
        method: "POST",
        headers: { "Idempotency-Key": (crypto.randomUUID && crypto.randomUUID()) || String(Date.now()) },
        body: {
          resource_id: Number(form.resource_id.value),
          start_time: new Date(form.start_time.value).toISOString(),
          end_time: new Date(form.end_time.value).toISOString(),
          purpose: form.purpose.value.trim() || "Genel Çalışma",
        },
      });
      const msg = `Rezervasyon #${created.id} oluşturuldu: ${resourceLabel(created.resource_id)}, ${fmtDate(created.start_time)}.`;
      renderFormStatus("#create-status", "success", msg);
      announce(msg);
      loadMyReservations(msg);
      if (session.user.role === "admin") loadAdminReservations();
    } catch (err) {
      renderFormStatus("#create-status", "error", err.message);
    } finally {
      submit.disabled = false;
    }
  }

  async function onLoginSubmit(ev) {
    ev.preventDefault();
    const form = ev.currentTarget;
    const email = form.email.value.trim();
    const password = form.password.value;
    form.email.removeAttribute("aria-invalid");
    form.password.removeAttribute("aria-invalid");
    if (!email || !password) {
      if (!email) form.email.setAttribute("aria-invalid", "true");
      if (!password) form.password.setAttribute("aria-invalid", "true");
      renderFormStatus("#login-status", "error", "E-posta ve şifre alanları zorunludur.");
      (email ? form.password : form.email).focus();
      return;
    }
    const submit = $("#login-submit");
    submit.disabled = true;
    renderFormStatus("#login-status", "loading", "Giriş yapılıyor…");
    try {
      const data = await api("/auth/login", { method: "POST", body: { email, password } });
      saveSession({ token: data.access_token, user: data.user });
      form.reset();
      renderFormStatus("#login-status", null);
      showApp(`Hoş geldiniz, ${data.user.full_name}. Giriş başarılı.`);
    } catch (err) {
      renderFormStatus("#login-status", "error", err.message);
      form.password.select();
    } finally {
      submit.disabled = false;
    }
  }

  async function onLogout() {
    try { await api("/auth/logout", { method: "POST" }); } catch { /* token may already be invalid */ }
    saveSession(null);
    showLogin("Oturum kapatıldı.");
  }

  function handleSessionExpired() {
    saveSession(null);
    showLogin("Oturumunuzun süresi doldu. Lütfen tekrar giriş yapın.", "error");
  }

  // ------------------------------------------------------------------ views
  function showLogin(message, kind = "success") {
    $("#app-sections").hidden = true;
    $("#main-nav").hidden = true;
    $("#session-bar").hidden = true;
    $("#login-section").hidden = false;
    if (message) renderFormStatus("#login-status", kind, message);
    $("#login-email").focus();
  }

  function showApp(welcome) {
    const { user } = session;
    const isAdmin = user.role === "admin";
    $("#login-section").hidden = true;
    $("#app-sections").hidden = false;
    $("#main-nav").hidden = false;
    $("#session-bar").hidden = false;
    $("#whoami").textContent = `${user.full_name} (${isAdmin ? "admin" : "öğrenci"})`;
    $("#admin-section").hidden = !isAdmin;
    $("#admin-nav-item").hidden = !isAdmin;

    const now = new Date();
    now.setMinutes(0, 0, 0);
    const start = new Date(now.getTime() + 60 * 60000);
    $("#create-start").value = toLocalInputValue(start);
    $("#create-end").value = toLocalInputValue(new Date(start.getTime() + 60 * 60000));
    renderFormStatus("#create-status", null);

    loadResources().then(() => {
      loadMyReservations();
      if (isAdmin) { loadAdminReservations(); loadAuditLogs(); loadUsers(); }
    });
    if (welcome) announce(welcome);
    $("#page-title").setAttribute("tabindex", "-1");
    $("#page-title").focus();
  }

  // Move focus to the target section when using in-page nav (keyboard & screen-reader friendly).
  function onNavClick(ev) {
    const link = ev.target.closest("a[href^='#']");
    if (!link) return;
    const target = document.querySelector(link.getAttribute("href"));
    if (target) {
      ev.preventDefault();
      target.scrollIntoView({ behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
      target.focus({ preventScroll: true });
    }
  }

  const RELOADERS = {
    resources: loadResources,
    my: () => loadMyReservations(),
    "admin-res": () => loadAdminReservations(),
    "admin-audit": loadAuditLogs,
    "admin-users": loadUsers,
  };

  document.addEventListener("DOMContentLoaded", () => {
    $("#login-form").addEventListener("submit", onLoginSubmit);
    $("#create-form").addEventListener("submit", onCreateSubmit);
    $("#logout-btn").addEventListener("click", onLogout);
    $("#main-nav").addEventListener("click", onNavClick);
    document.addEventListener("click", (ev) => {
      const btn = ev.target.closest("[data-reload]");
      if (btn) RELOADERS[btn.dataset.reload]();
      if (ev.target.closest("#my-state a[href^='#']")) onNavClick(ev);
    });
    if (session) showApp(); else showLogin();
  });
})();
