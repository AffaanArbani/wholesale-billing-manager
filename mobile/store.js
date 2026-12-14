/* amenaExim phone app - offline data store.
 *
 * snapshot  : last full copy of the laptop data (customers + bills)
 * outbox    : changes made on the phone, waiting to be sent (in order)
 * files     : challan photos / PDFs waiting to be uploaded
 * issues    : changes the laptop refused (shown to the user)
 * model     : snapshot + outbox applied = what the screens show
 */
"use strict";
var A = window.A || (window.A = {});

(function () {
  const DB_NAME = "amenaExim", DB_VER = 1;
  let dbp = null;

  function idb() {
    if (dbp) return dbp;
    dbp = new Promise((res, rej) => {
      const r = indexedDB.open(DB_NAME, DB_VER);
      r.onupgradeneeded = () => {
        const d = r.result;
        if (!d.objectStoreNames.contains("kv")) d.createObjectStore("kv");
        if (!d.objectStoreNames.contains("outbox")) d.createObjectStore("outbox", { keyPath: "seq", autoIncrement: true });
        if (!d.objectStoreNames.contains("files")) d.createObjectStore("files", { keyPath: "fid" });
        if (!d.objectStoreNames.contains("issues")) d.createObjectStore("issues", { keyPath: "id", autoIncrement: true });
      };
      r.onsuccess = () => res(r.result);
      r.onerror = () => rej(r.error);
    });
    return dbp;
  }
  function tx(store, mode, fn) {
    return idb().then(d => new Promise((res, rej) => {
      const t = d.transaction(store, mode);
      const st = t.objectStore(store);
      let out;
      Promise.resolve(fn(st)).then(v => { out = v; });
      t.oncomplete = () => res(out);
      t.onerror = () => rej(t.error);
      t.onabort = () => rej(t.error || new Error("aborted"));
    }));
  }
  const req = r => new Promise((res, rej) => { r.onsuccess = () => res(r.result); r.onerror = () => rej(r.error); });

  A.db = {
    get: k => tx("kv", "readonly", s => req(s.get(k))),
    set: (k, v) => tx("kv", "readwrite", s => { s.put(v, k); }),
    del: k => tx("kv", "readwrite", s => { s.delete(k); }),
    outbox: () => tx("outbox", "readonly", s => req(s.getAll())),
    addOp: op => tx("outbox", "readwrite", s => { s.add(op); }),
    putOp: op => tx("outbox", "readwrite", s => { s.put(op); }),
    delOp: seq => tx("outbox", "readwrite", s => { s.delete(seq); }),
    file: fid => tx("files", "readonly", s => req(s.get(fid))),
    putFile: f => tx("files", "readwrite", s => { s.put(f); }),
    delFile: fid => tx("files", "readwrite", s => { s.delete(fid); }),
    fileKeys: () => tx("files", "readonly", s => req(s.getAllKeys())),
    clear: store => tx(store, "readwrite", s => { s.clear(); }),
    issues: () => tx("issues", "readonly", s => req(s.getAll())),
    addIssue: i => tx("issues", "readwrite", s => { s.add(i); }),
    delIssue: id => tx("issues", "readwrite", s => { s.delete(id); }),
  };

  /* ---------------- helpers ---------------- */
  A.uuid = () => (crypto.randomUUID ? crypto.randomUUID() :
    ([1e7] + -1e3 + -4e3 + -8e3 + -1e11).replace(/[018]/g, c =>
      (c ^ crypto.getRandomValues(new Uint8Array(1))[0] & 15 >> c / 4).toString(16)));
  A.round2 = n => Math.round((Number(n) + Number.EPSILON) * 100) / 100;
  const inr = new Intl.NumberFormat("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  A.money = n => (A.shop.currency || "₹") + " " + inr.format(A.round2(n || 0));
  A.moneyShort = n => {
    n = Number(n || 0); const s = A.shop.currency || "₹";
    if (n >= 1e7) return s + (n / 1e7).toFixed(1).replace(/\.0$/, "") + "Cr";
    if (n >= 1e5) return s + (n / 1e5).toFixed(1).replace(/\.0$/, "") + "L";
    if (n >= 1e3) return s + Math.round(n / 1e3) + "K";
    return s + Math.round(n);
  };
  A.qty = q => String(Math.round(Number(q) * 1000) / 1000);
  A.today = () => { const d = new Date(); return A.iso(d); };
  A.iso = d => d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-" + String(d.getDate()).padStart(2, "0");
  A.parseIso = s => { const [y, m, d] = String(s).split("-").map(Number); return new Date(y, m - 1, d); };
  A.fmtDate = s => s ? s.slice(8, 10) + "-" + s.slice(5, 7) + "-" + s.slice(0, 4) : "";
  A.daysSince = s => Math.round((A.parseIso(A.today()) - A.parseIso(s)) / 86400000);
  A.billNo = n => n ? "#" + String(n).padStart(4, "0") : "New";
  A.esc = s => String(s == null ? "" : s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  A.shop = { name: "Aamena Exim", currency: "₹", warn_days: 15, alert_days: 30, max_files: 5, max_file_mb: 25 };

  /* ---------------- validation (same rules as the laptop) ---------------- */
  class VErr extends Error {}
  A.VErr = VErr;
  A.normPhone = raw => {
    const t = String(raw || "").trim();
    if (!t) throw new VErr("Phone number is required.");
    if (/[^0-9+\-\s().]/.test(t)) throw new VErr("Phone number may contain digits only.");
    let d = t.replace(/\D/g, "");
    if (d.length === 12 && d.startsWith("91")) d = d.slice(2);
    else if (d.length === 11 && d.startsWith("0")) d = d.slice(1);
    if (d.length < 7 || d.length > 15) throw new VErr("Enter a valid phone number (7 to 15 digits).");
    return d;
  };
  A.normPhoneOpt = raw => (String(raw || "").trim() ? A.normPhone(raw) : "");
  A.normName = (raw, field) => {
    const n = String(raw || "").trim().replace(/\s+/g, " ");
    if (!n) throw new VErr((field || "Name") + " is required.");
    if (n.length > 120) throw new VErr((field || "Name") + " is too long.");
    return n;
  };
  A.normParty = raw => {
    const n = String(raw || "").trim().replace(/\s+/g, " ");
    return (!n || ["self", "-", "same"].includes(n.toLowerCase())) ? "" : n.slice(0, 120);
  };
  A.num = (raw, field, allowZero) => {
    const t = String(raw == null ? "" : raw).replace(/[,₹\s]/g, "");
    if (!t) { if (allowZero) return 0; throw new VErr(field + " is required."); }
    if (!/^\d*\.?\d*$/.test(t) || t === ".") throw new VErr(field + " must be a number.");
    const v = A.round2(parseFloat(t));
    if (!allowZero && v <= 0) throw new VErr(field + " must be more than zero.");
    if (v >= 1e10) throw new VErr(field + " is too large.");
    return v;
  };
  A.qtyNum = raw => {
    const t = String(raw == null ? "" : raw).replace(/,/g, "").trim();
    if (!t) throw new VErr("Quantity is required.");
    if (!/^\d*\.?\d{0,3}$/.test(t) || t === ".") throw new VErr("Quantity: up to 3 decimals.");
    const v = parseFloat(t);
    if (!(v > 0)) throw new VErr("Quantity must be more than zero.");
    return Math.round(v * 1000) / 1000;
  };
  A.dateVal = (raw, field, optional) => {
    const t = String(raw || "").trim();
    if (!t) { if (optional) return ""; throw new VErr(field + " is required."); }
    if (!/^\d{4}-\d{2}-\d{2}$/.test(t)) throw new VErr(field + " is not a valid date.");
    if (t > A.today()) throw new VErr(field + " cannot be in the future.");
    if (t < "1990-01-01") throw new VErr(field + " looks incorrect.");
    return t;
  };
  A.lineTotal = (q, r) => A.round2(q * r);

  /* ---------------- model ---------------- */
  A.state = { snap: null, outbox: [], model: null, files: {} };

  function clone(o) { return JSON.parse(JSON.stringify(o)); }
  const bkey = b => b.id ? "s" + b.id : "c" + b.client_id;
  A.bkey = bkey;
  A.bref = b => b.id ? { id: b.id } : { client: b.client_id };

  function findBill(m, ref) {
    if (!ref) return null;
    if (ref.id) return m.bills.find(b => b.id === ref.id) || null;
    return m.bills.find(b => b.client_id === ref.client) || null;
  }
  A.findBill = findBill;

  function custByPhone(m, phone) { return phone ? m.customers.find(c => c.phone === phone) : null; }
  const normKey = n => String(n || "").trim().replace(/\s+/g, " ").toLowerCase();
  /* same rules as the laptop: phone first; without phone, same name = same buyer */
  function custByName(m, name) {
    const k = normKey(name);
    if (!k) return null;
    const noPhone = m.customers.find(c => !c.phone && normKey(c.name) === k);
    if (noPhone) return noPhone;
    const same = m.customers.filter(c => normKey(c.name) === k);
    return same.length === 1 ? same[0] : null;
  }
  function custFor(m, name, phone, updateName) {
    let c = phone ? custByPhone(m, phone) : custByName(m, name);
    if (!c) {
      c = { id: phone ? "p" + phone : "n" + normKey(name), phone: phone || "", name, local: true };
      m.customers.push(c);
    } else if (phone && updateName) c.name = name;
    return c;
  }
  A.findCustomer = (name, phone) => (phone ? custByPhone(A.state.model, phone) : custByName(A.state.model, name));

  function applyOp(m, op) {
    const d = op.data || {};
    if (op.kind === "create_bill") {
      const c = custFor(m, d.name, d.phone, d.update_name);
      const b = { id: null, client_id: d.client_id, no: null, customer_id: c.id,
        date: d.date, delivery: d.delivery, challan: d.challan || "", dispatch: d.dispatch || "",
        notes: d.notes || "", local: true, op_seq: op.seq, created: op.created,
        items: d.items.map(i => ({ id: null, product: i[0], qty: i[1], rate: i[2], amount: A.lineTotal(i[1], i[2]) })),
        payments: d.paid > 0 ? [{ id: null, amount: d.paid, date: d.date, note: "Received at billing", pending: true, op_seq: op.seq }] : [],
        files: [], docs: [] };
      m.bills.push(b);
    } else if (op.kind === "update_bill") {
      const b = findBill(m, d.bill); if (!b) return;
      const cur = m.customers.find(x => x.id === b.customer_id);
      let c;
      if (d.phone && cur && !cur.phone && !custByPhone(m, d.phone)) { cur.phone = d.phone; cur.name = d.name; c = cur; }
      else c = custFor(m, d.name, d.phone, d.update_name);
      Object.assign(b, { customer_id: c.id, date: d.date, delivery: d.delivery,
        challan: d.challan || "", dispatch: d.dispatch || "", notes: d.notes || "", edited: true });
      b.items = d.items.map(i => ({ id: i[0], product: i[1], qty: i[2], rate: i[3], amount: A.lineTotal(i[2], i[3]) }));
    } else if (op.kind === "update_customer") {
      const c = m.customers.find(x => x.id === d.customer_id);
      if (c) { c.name = d.name; c.phone = d.phone || ""; c.edited = true; }
    } else if (op.kind === "add_payment") {
      const b = findBill(m, d.bill); if (!b) return;
      b.payments.push({ id: null, amount: d.amount, date: d.date, note: d.note || "", pending: true, op_seq: op.seq });
    } else if (op.kind === "delete_payment") {
      m.bills.forEach(b => { b.payments = b.payments.filter(p => p.id !== d.payment_id); });
    } else if (op.kind === "delete_bill") {
      const b = findBill(m, d.bill); if (b) m.bills.splice(m.bills.indexOf(b), 1);
    } else if (op.kind === "delete_item") {
      m.bills.forEach(b => { b.items = b.items.filter(i => i.id !== d.sale_id); });
    } else if (op.kind === "set_delivery") {
      const b = findBill(m, d.bill); if (!b) return;
      b.delivery = d.delivery; if (d.challan) b.challan = d.challan; if (d.dispatch) b.dispatch = d.dispatch;
    } else if (op.kind === "add_attachment") {
      const b = findBill(m, d.bill); if (!b) return;
      b.files.push({ id: null, name: d.name, size: d.size || 0, fid: d.fid, pending: true, op_seq: op.seq });
    } else if (op.kind === "delete_attachment") {
      m.bills.forEach(b => { b.files = b.files.filter(f => f.id !== d.attachment_id); });
    } else if (op.kind === "add_bill_doc") {
      const b = findBill(m, d.bill); if (!b) return;
      b.docs = b.docs || [];
      b.docs.push({ id: null, name: d.name, fid: d.fid, total: d.total, paid: d.paid, balance: d.balance,
        created: op.created, pending: true, op_seq: op.seq });
    } else if (op.kind === "delete_bill_doc") {
      m.bills.forEach(b => { b.docs = (b.docs || []).filter(x => x.id !== d.doc_id); });
    }
  }

  function enrich(m) {
    const byId = {};
    m.customers.forEach(c => { byId[c.id] = c; });
    m.bills.forEach(b => {
      const c = byId[b.customer_id] || { name: "?", phone: "" };
      b.buyer = c.name; b.phone = c.phone; b.docs = b.docs || [];
      b.total = A.round2(b.items.reduce((s, i) => s + i.amount, 0));
      b.paid = A.round2(b.payments.reduce((s, p) => s + p.amount, 0));
      b.pending = Math.max(0, A.round2(b.total - b.paid));
      b.status = b.pending <= 0 ? "Paid" : (b.paid > 0 ? "Partial" : "Pending");
      b.days = b.pending > 0 ? A.daysSince(b.date) : null;
      b.key = bkey(b);
      b.itemsText = b.items.map(i => i.product).join(", ");
      b.unsynced = !!(b.local || b.edited || b.payments.some(p => p.pending) || b.files.some(f => f.pending) || b.docs.some(x => x.pending));
    });
    m.bills.sort((a, b) => (b.date + (b.no ? String(b.no).padStart(8, "0") : "z" + (b.created || ""))).localeCompare(
      a.date + (a.no ? String(a.no).padStart(8, "0") : "z" + (a.created || ""))));
    return m;
  }

  A.rebuild = function () {
    const base = A.state.snap ? clone({ customers: A.state.snap.customers, bills: A.state.snap.bills })
      : { customers: [], bills: [] };
    A.state.outbox.forEach(op => applyOp(base, op));
    A.state.model = enrich(base);
    return A.state.model;
  };

  A.load = async function () {
    A.state.snap = (await A.db.get("snapshot")) || null;
    if (A.state.snap && A.state.snap.shop) Object.assign(A.shop, A.state.snap.shop);
    A.state.outbox = (await A.db.outbox()) || [];
    A.rebuild();
  };

  /* queue a change, apply it locally right away */
  A.queue = async function (kind, data) {
    const op = { op_id: A.uuid(), kind, data, created: new Date().toISOString(), tries: 0 };
    await A.db.addOp(op);
    A.state.outbox = await A.db.outbox();
    A.rebuild();
    if (A.sync) A.sync.soon();
    return op;
  };
  /* change / cancel a change that has not been sent yet */
  A.replaceOpData = async function (seq, data) {
    const op = A.state.outbox.find(o => o.seq === seq); if (!op) return;
    op.data = data; await A.db.putOp(op);
    A.state.outbox = await A.db.outbox(); A.rebuild();
  };
  A.cancelOp = async function (seq) {
    const op = A.state.outbox.find(o => o.seq === seq);
    if (op && (op.kind === "add_attachment" || op.kind === "add_bill_doc") && op.data.fid) await A.db.delFile(op.data.fid);
    await A.db.delOp(seq);
    A.state.outbox = await A.db.outbox(); A.rebuild();
  };
  /* delete a bill that exists only on the phone: drop every queued change for it */
  A.cancelLocalBill = async function (clientId) {
    for (const op of A.state.outbox.slice()) {
      const d = op.data || {};
      if ((op.kind === "create_bill" && d.client_id === clientId) || (d.bill && d.bill.client === clientId)) {
        if ((op.kind === "add_attachment" || op.kind === "add_bill_doc") && d.fid) await A.db.delFile(d.fid);
        await A.db.delOp(op.seq);
      }
    }
    A.state.outbox = await A.db.outbox(); A.rebuild();
  };

  /* ---------------- queries ---------------- */
  A.customer = id => A.state.model.customers.find(c => c.id === id);
  A.customerByPhone = p => A.state.model.customers.find(c => c.phone === p);
  A.buyerBills = cid => A.state.model.bills.filter(b => b.customer_id === cid);
  A.totals = bills => {
    const t = { bills: bills.length, total: 0, paid: 0, pending: 0, unpaid: 0, items: 0 };
    bills.forEach(b => { t.total += b.total; t.paid += b.paid; t.pending += b.pending; if (b.pending > 0) t.unpaid++; t.items += b.items.length; });
    t.total = A.round2(t.total); t.paid = A.round2(t.paid); t.pending = A.round2(t.pending);
    return t;
  };
  A.products = () => {
    const seen = new Map();
    A.state.model.bills.forEach(b => b.items.forEach(i => {
      const k = i.product.toLowerCase();
      if (!seen.has(k)) seen.set(k, { name: i.product, rate: i.rate, n: 0 });
      seen.get(k).n++;
    }));
    return [...seen.values()].sort((a, b) => b.n - a.n);
  };
  A.rowClass = b => b.days == null ? "" : (b.days > A.shop.alert_days ? "alert" : (b.days > A.shop.warn_days ? "warn" : ""));
  A.pendingLabel = b => b.days == null ? "" : (b.days === 0 ? "Today" : b.days + " day" + (b.days === 1 ? "" : "s"));

  /* ---------------- images: shrink before storing ---------------- */
  A.prepareFile = function (file) {
    return new Promise((resolve, reject) => {
      const maxMb = A.shop.max_file_mb || 25;
      if (/pdf$/i.test(file.type) || /\.pdf$/i.test(file.name)) {
        if (file.size > maxMb * 1048576) return reject(new VErr(file.name + " is larger than " + maxMb + " MB."));
        return resolve({ blob: file, name: file.name || "challan.pdf", type: "application/pdf" });
      }
      if (!/^image\//.test(file.type) && !/\.(jpe?g|png|heic|heif|webp|gif|bmp)$/i.test(file.name || ""))
        return reject(new VErr((file.name || "File") + ": only photos or PDF files can be attached."));
      const url = URL.createObjectURL(file);
      const img = new Image();
      img.onload = () => {
        const max = 1800, s = Math.min(1, max / Math.max(img.naturalWidth, img.naturalHeight));
        const c = document.createElement("canvas");
        c.width = Math.round(img.naturalWidth * s); c.height = Math.round(img.naturalHeight * s);
        c.getContext("2d").drawImage(img, 0, 0, c.width, c.height);
        URL.revokeObjectURL(url);
        c.toBlob(b => {
          if (!b) return reject(new VErr("Could not read the photo."));
          const base = (file.name || "challan").replace(/\.[^.]+$/, "") || "challan";
          resolve({ blob: b, name: base + ".jpg", type: "image/jpeg" });
        }, "image/jpeg", 0.82);
      };
      img.onerror = () => { URL.revokeObjectURL(url); reject(new VErr("Could not read the photo " + (file.name || ""))); };
      img.src = url;
    });
  };
  A.blobToB64 = blob => new Promise((res, rej) => {
    const r = new FileReader();
    r.onload = () => res(String(r.result).split(",")[1] || "");
    r.onerror = () => rej(r.error);
    r.readAsDataURL(blob);
  });
})();
