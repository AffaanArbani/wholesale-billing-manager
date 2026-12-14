/* amenaExim phone app - login and Wi-Fi sync with the laptop. */
"use strict";
var A = window.A || (window.A = {});

(function () {
  const SESSION_HOURS = 12;

  /* ---------------- server address ---------------- */
  async function servers() {
    const list = [];
    const saved = (await A.db.get("server")) || "";
    if (saved) list.push(saved);
    if (location.protocol === "https:" && !list.includes(location.origin)) list.push(location.origin);
    const snapAddr = (A.state.snap && A.state.snap.addresses) || [];
    snapAddr.forEach(a => { if (!list.includes(a)) list.push(a); });
    return list;
  }

  function withTimeout(ms) {
    const c = new AbortController();
    const t = setTimeout(() => c.abort(), ms);
    return { signal: c.signal, done: () => clearTimeout(t) };
  }

  async function findServer() {
    for (const base of await servers()) {
      const to = withTimeout(4000);
      try {
        const r = await fetch(base + "/api/ping", { signal: to.signal, cache: "no-store" });
        if (r.ok) { const j = await r.json(); if (j.ok) { await A.db.set("server", base); return base; } }
      } catch (e) { /* try the next address */ } finally { to.done(); }
    }
    return null;
  }
  A.findServer = findServer;

  async function api(base, path, opts) {
    opts = opts || {};
    const token = await A.db.get("token");
    const to = withTimeout(opts.timeout || 30000);
    try {
      const r = await fetch(base + path, {
        method: opts.method || "GET", cache: "no-store", signal: to.signal,
        headers: Object.assign({ "Content-Type": "application/json" }, token ? { Authorization: "Bearer " + token } : {}),
        body: opts.body ? JSON.stringify(opts.body) : undefined,
      });
      let j = {};
      try { j = await r.json(); } catch (e) { /* empty */ }
      if (r.status === 401) { const e = new Error(j.error || "Please log in again."); e.auth = true; throw e; }
      if (!r.ok) throw new Error(j.error || ("Laptop answered " + r.status));
      return j;
    } finally { to.done(); }
  }

  /* ---------------- login ---------------- */
  async function hashCred(user, pass, salt) {
    const enc = new TextEncoder();
    if (!(crypto && crypto.subtle)) return "plain:" + user.toLowerCase() + ":" + pass.length;  // should not happen on https
    const key = await crypto.subtle.importKey("raw", enc.encode(pass), "PBKDF2", false, ["deriveBits"]);
    const bits = await crypto.subtle.deriveBits({ name: "PBKDF2", hash: "SHA-256", salt: enc.encode(salt + "|" + user.toLowerCase()), iterations: 120000 }, key, 256);
    return Array.from(new Uint8Array(bits)).map(b => b.toString(16).padStart(2, "0")).join("");
  }

  A.auth = {
    async isLoggedIn() {
      const until = (await A.db.get("session_until")) || 0;
      return Date.now() < until;
    },
    async hasOfflineLogin() { return !!(await A.db.get("cred")); },
    async login(user, pass) {
      user = String(user || "").trim();
      if (!user || !pass) throw new A.VErr("Enter your username and password.");
      const base = await findServer();
      if (base) {
        let j;
        try {
          j = await api(base, "/api/login", { method: "POST", body: { username: user, password: pass, device: deviceName() } });
        } catch (e) { if (e.auth) throw new A.VErr(e.message); throw e; }
        await A.db.set("token", j.token);
        const salt = A.uuid();
        await A.db.set("cred", { user: user.toLowerCase(), salt, hash: await hashCred(user, pass, salt) });
        if (j.shop) A.shop.name = j.shop;
      } else {
        const cred = await A.db.get("cred");
        if (!cred) throw new A.VErr("The first login needs the shop Wi-Fi with amenaExim open on the laptop.");
        const h = await hashCred(user, pass, cred.salt);
        if (cred.user !== user.toLowerCase() || h !== cred.hash) throw new A.VErr("Incorrect username or password.");
      }
      await A.db.set("session_until", Date.now() + SESSION_HOURS * 3600000);
      return true;
    },
    async logout() { await A.db.set("session_until", 0); },
  };
  function deviceName() {
    const ua = navigator.userAgent;
    return /iPhone/.test(ua) ? "iPhone" : /iPad/.test(ua) ? "iPad" : /Android/.test(ua) ? "Android phone" : "Phone";
  }

  /* ---------------- sync ---------------- */
  const listeners = [];
  const S = A.sync = {
    status: "idle",            // idle | busy | offline | error | auth
    message: "",
    lastSync: null,
    running: null,
    onChange(fn) { listeners.push(fn); },
    emit() { listeners.forEach(fn => { try { fn(S); } catch (e) { console.error(e); } }); },
    soon() { clearTimeout(S._t); S._t = setTimeout(() => S.run(), 800); },
  };

  function describe(op) {
    const d = op.data || {};
    const m = A.state.model;
    const b = d.bill ? A.findBill(m, d.bill) : null;
    const who = b ? b.buyer : (d.name || "");
    switch (op.kind) {
      case "update_customer": return "Edit buyer: " + (d.name || "") + (d.phone ? " (" + d.phone + ")" : "");
      case "create_bill": return "New bill: " + (d.name || "") + ", " + A.money((d.items || []).reduce((s, i) => s + A.lineTotal(i[1], i[2]), 0));
      case "update_bill": return "Edit bill " + (b ? A.billNo(b.no) : "") + " " + who;
      case "add_payment": return "Payment " + A.money(d.amount) + " – " + who;
      case "delete_payment": return "Delete payment";
      case "delete_bill": return "Delete bill";
      case "delete_item": return "Delete item";
      case "set_delivery": return "Delivery: " + d.delivery + " – " + who;
      case "add_attachment": return "Challan file " + (d.name || "") + " – " + who;
      case "delete_attachment": return "Remove challan file";
      default: return op.kind;
    }
  }
  A.describeOp = describe;

  S.run = function () {
    if (S.running) {             // already syncing: do one more pass afterwards
      S.again = true;
      return S.running.then(() => S.run());
    }
    S.again = false;
    S.running = (async () => {
      S.status = "busy"; S.message = "Looking for the laptop…"; S.emit();
      try {
        const base = await findServer();
        if (!base) { S.status = "offline"; S.message = "Laptop not found (not on shop Wi-Fi, or amenaExim is closed on the laptop)"; return false; }
        if (!(await A.db.get("token"))) { S.status = "auth"; S.message = "Log in once on the shop Wi-Fi to sync"; return false; }
        S.message = "Sending changes…"; S.emit();
        const ops = (await A.db.outbox()) || [];
        let batch = [], size = 0;
        const flush = async () => {
          if (!batch.length) return true;
          const res = await api(base, "/api/sync", { method: "POST", body: { ops: batch.map(o => o.wire) }, timeout: 120000 });
          const rs = res.results || [];
          for (let k = 0; k < batch.length; k++) {
            const r = rs[k], op = batch[k].op;
            if (!r || r.op_id !== batch[k].wire.op_id) throw new Error("Unexpected answer from the laptop. Will retry.");
            if (r.status === "ok") {
              if (op.kind === "add_attachment" && op.data.fid) await A.db.delFile(op.data.fid);
              await A.db.delOp(op.seq);
            } else if (r.status === "rejected") {
              await A.db.addIssue({ when: new Date().toISOString(), what: describe(op), error: r.error, kind: op.kind, data: op.kind === "add_attachment" ? { name: op.data.name } : op.data });
              if (op.kind === "add_attachment" && op.data.fid) await A.db.delFile(op.data.fid);
              await A.db.delOp(op.seq);
            } else {
              throw new Error(r.error || "The laptop could not save a change. Will retry.");
            }
          }
          batch = []; size = 0;
          return true;
        };
        for (const op of ops) {
          const wire = { op_id: op.op_id, kind: op.kind, data: Object.assign({}, op.data) };
          if (op.kind === "add_attachment") {
            const f = await A.db.file(op.data.fid);
            if (!f) { await A.db.delOp(op.seq); continue; }
            wire.data.data = await A.blobToB64(f.blob);
            delete wire.data.fid;
            await flush();                       // files go one per request
            batch = [{ op, wire }];
            await flush();
            continue;
          }
          batch.push({ op, wire }); size++;
          if (size >= 40) await flush();
        }
        await flush();
        S.message = "Downloading latest data…"; S.emit();
        const snap = await api(base, "/api/snapshot", { timeout: 120000 });
        await A.db.set("snapshot", snap);
        A.state.snap = snap;
        if (snap.shop) Object.assign(A.shop, snap.shop);
        A.state.outbox = (await A.db.outbox()) || [];
        A.rebuild();
        S.lastSync = new Date(); await A.db.set("last_sync", S.lastSync.toISOString());
        const issues = await A.db.issues();
        S.status = "idle"; S.message = issues.length ? issues.length + " change(s) refused – see Sync" : "";
        return true;
      } catch (e) {
        if (e.auth) { S.status = "auth"; S.message = "Log in again to sync"; await A.db.del("token"); }
        else if (e.name === "AbortError" || e instanceof TypeError) { S.status = "offline"; S.message = "Lost connection to the laptop – will retry"; }
        else { S.status = "error"; S.message = e.message || String(e); }
        return false;
      } finally {
        S.running = null;
        S.emit();
      }
    })();
    return S.running;
  };

  A.fileUrl = async function (f) {
    if (f.fid) { const x = await A.db.file(f.fid); return x ? URL.createObjectURL(x.blob) : null; }
    const base = (await A.db.get("server")) || location.origin, t = await A.db.get("token");
    return f.id ? base + "/api/files/" + f.id + "?t=" + encodeURIComponent(t || "") : null;
  };
  A.pdfUrl = async function (bill, kind) {
    const base = (await A.db.get("server")) || location.origin, t = await A.db.get("token");
    return base + "/api/bills/" + bill.id + "/pdf?kind=" + kind + "&t=" + encodeURIComponent(t || "");
  };

  /* auto sync: on start, when the network returns, every minute while open */
  window.addEventListener("online", () => S.soon());
  document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible") S.soon(); });
  setInterval(() => { if (document.visibilityState === "visible") S.run(); }, 60000);
})();
