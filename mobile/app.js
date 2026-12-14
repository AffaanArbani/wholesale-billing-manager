/* amenaExim phone app - screens. */
"use strict";
var A = window.A || (window.A = {});

(function () {
  const $ = (s, r) => (r || document).querySelector(s);
  const $$ = (s, r) => Array.from((r || document).querySelectorAll(s));
  const esc = s => A.esc(s);
  const VERSION = "2.2.0";

  /* ---------------- icons ---------------- */
  const P = {
    home: '<path d="M3 11l9-7 9 7v9a1 1 0 0 1-1 1h-5v-6h-6v6H4a1 1 0 0 1-1-1z"/>',
    plus: '<path d="M12 5v14M5 12h14"/>',
    bills: '<rect x="5" y="3" width="14" height="18" rx="2"/><path d="M9 8h6M9 12h6M9 16h3"/>',
    users: '<circle cx="9" cy="8" r="4"/><path d="M2 21c0-4 3-6 7-6s7 2 7 6"/><path d="M16 4a4 4 0 0 1 0 8M19 15c2 .7 3 2.6 3 6"/>',
    more: '<circle cx="5" cy="12" r="1.6"/><circle cx="12" cy="12" r="1.6"/><circle cx="19" cy="12" r="1.6"/>',
    back: '<path d="M15 5l-7 7 7 7"/>',
    chev: '<path d="M9 6l6 6-6 6"/>',
    cam: '<path d="M4 8h3l2-3h6l2 3h3v11H4z"/><circle cx="12" cy="13" r="4"/>',
    trash: '<path d="M4 7h16M9 7V4h6v3M6 7l1 14h10l1-14M10 11v6M14 11v6"/>',
    edit: '<path d="M16 3l5 5L8 21H3v-5z"/>',
    check: '<path d="M5 12l5 5L20 7"/>',
    sync: '<path d="M20 11a8 8 0 0 0-14.5-4.5L4 8M4 13a8 8 0 0 0 14.5 4.5L20 16"/><path d="M4 3v5h5M20 21v-5h-5"/>',
    share: '<path d="M12 3v12M7 8l5-5 5 5"/><path d="M5 12v8h14v-8"/>',
    file: '<path d="M14 3H6v18h12V7z"/><path d="M14 3v4h4M9 13h6M9 17h6"/>',
    print: '<path d="M7 9V3h10v6"/><rect x="3" y="9" width="18" height="8" rx="2"/><rect x="7" y="14" width="10" height="7"/>',
    truck: '<rect x="2" y="6" width="12" height="10"/><path d="M14 9h4l3 3v4h-7"/><circle cx="6.5" cy="18" r="2"/><circle cx="17.5" cy="18" r="2"/>',
    wallet: '<rect x="3" y="6" width="18" height="13" rx="2"/><path d="M21 10h-5v5h5"/>',
    chart: '<path d="M3 3v18h18"/><path d="M8 17v-5M12 17V7M16 17v-8"/>',
    out: '<path d="M9 21H4V3h5M16 7l5 5-5 5M21 12H9"/>',
    clip: '<path d="M17 7v9.5a5 5 0 0 1-10 0V6a3.5 3.5 0 0 1 7 0v10a2 2 0 0 1-4 0V8"/>',
  };
  const ic = (n, sw) => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="${sw || 2}" stroke-linecap="round" stroke-linejoin="round">${P[n]}</svg>`;

  /* ---------------- ui helpers ---------------- */
  let toastT;
  function toast(msg, kind) {
    let t = $("#toast");
    if (!t) { t = document.createElement("div"); t.id = "toast"; document.body.appendChild(t); }
    t.className = kind || ""; t.textContent = msg; t.classList.remove("hidden");
    clearTimeout(toastT); toastT = setTimeout(() => t.classList.add("hidden"), kind === "bad" ? 5000 : 3200);
  }
  A.toast = toast;

  let sheetResolve = null;
  function sheet(html, mount) {
    closeSheet();
    const w = document.createElement("div"); w.id = "sheetwrap";
    w.innerHTML = `<div id="sheet"><div class="grab"></div>${html}</div>`;
    w.addEventListener("click", e => { if (e.target === w) closeSheet(null); });
    document.body.appendChild(w);
    if (mount) mount($("#sheet"));
    return new Promise(res => { sheetResolve = res; });
  }
  function closeSheet(v) {
    const w = $("#sheetwrap"); if (w) w.remove();
    if (sheetResolve) { const r = sheetResolve; sheetResolve = null; r(v); }
  }
  function choose(title, msg, buttons) {
    return sheet(`<div class="dlg"><h3>${esc(title)}</h3><p>${esc(msg)}</p></div>
      <div style="display:flex;flex-direction:column;gap:8px;margin-top:8px">
      ${buttons.map((b, i) => `<button class="btn block ${b.cls || ""}" data-i="${i}">${esc(b.text)}</button>`).join("")}</div>`,
      el => $$("button[data-i]", el).forEach(btn => btn.onclick = () => closeSheet(buttons[+btn.dataset.i].value)));
  }
  function confirmDel(msg, okText) {
    return choose("Are you sure you want to delete this entry?", msg,
      [{ text: okText || "Delete", value: true, cls: "danger" }, { text: "Cancel", value: false, cls: "sec" }]);
  }
  A.choose = choose;

  function setTop(title, back) {
    $("#top h1").textContent = title;
    const b = $("#top .back");
    b.classList.toggle("hidden", !back);
    b.onclick = () => (typeof back === "function" ? back() : history.back());
  }
  function go(hash) { if (location.hash === hash) render(); else location.hash = hash; }
  A.go = go;

  function fieldErr(input, msg) {
    input.classList.add("err");
    let m = input.parentElement.querySelector(".errmsg");
    if (!m) { m = document.createElement("div"); m.className = "errmsg"; input.insertAdjacentElement("afterend", m); }
    m.textContent = msg;
  }
  function clearErr(root) {
    $$(".err", root).forEach(x => x.classList.remove("err"));
    $$(".errmsg", root).forEach(x => x.remove());
  }

  function billRow(b, opts) {
    opts = opts || {};
    const sub = A.fmtDate(b.date) + " • " + (b.itemsText || "");
    return `<button class="li ${A.rowClass(b)}" data-bill="${b.key}">
      <div class="main"><div class="t1">${A.billNo(b.no)} · ${esc(opts.title ? opts.title(b) : b.buyer)}
        ${b.unsynced ? '<span class="pill local">not synced</span>' : ""}</div>
        <div class="t2">${esc(sub)}${b.files.length ? " • 📎" + b.files.length : ""}</div>
        <div class="t2"><span class="pill ${b.status}">${b.status}</span> <span class="pill ${b.delivery.replace(" ", "")}">${b.delivery}</span>
        ${b.days != null ? " " + A.pendingLabel(b) : ""}</div></div>
      <div class="amt"><div class="a1">${A.money(b.total)}</div>
        <div class="a2" style="color:${b.pending > 0 ? "var(--danger)" : "var(--success)"}">${b.pending > 0 ? "Due " + A.money(b.pending) : "Paid"}</div></div>
      <div class="chev">${ic("chev")}</div></button>`;
  }
  function bindBillRows(root) {
    $$("[data-bill]", root).forEach(el => el.onclick = () => go("#bill/" + el.dataset.bill));
  }
  function getBill(key) { return A.state.model.bills.find(b => b.key === key); }

  /* ---------------- sync pill ---------------- */
  function updatePill() {
    const p = $("#syncpill"); if (!p) return;
    const n = A.state.outbox.length, S = A.sync;
    let cls = "", txt;
    if (S.status === "busy") { cls = "busy"; txt = "Syncing…"; }
    else if (n) { cls = "wait"; txt = n + " to sync"; }
    else if (S.status === "error" || S.status === "auth") { cls = "err"; txt = "Sync problem"; }
    else txt = A.state.snap ? "Synced" : "Not synced";
    p.className = cls; p.innerHTML = `<span class="dot"></span>${txt}`;
  }
  A.sync.onChange(() => {
    updatePill();
    const r = route();
    if (S_lastStatus === "busy" && A.sync.status !== "busy") {
      if (A.sync.status === "idle") { if (!["new", "edit"].includes(r.name)) render(); }
      else if (r.name === "more" || r.name === "home") render();
    }
    if (r.name === "more" || r.name === "home") { const s = $("#syncstate"); if (s) s.innerHTML = syncStateHtml(); }
    S_lastStatus = A.sync.status;
  });
  let S_lastStatus = "idle";

  function syncStateHtml() {
    const S = A.sync, n = A.state.outbox.length;
    const last = S.lastSync ? S.lastSync.toLocaleString("en-IN", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" }) : "never";
    let banner = "";
    if (S.status === "busy") banner = `<div class="banner info">${esc(S.message || "Syncing…")}</div>`;
    else if (S.status === "offline") banner = `<div class="banner warn">${esc(S.message)}</div>`;
    else if (S.status === "auth") banner = `<div class="banner bad">${esc(S.message)} <button class="btn small" data-act="relogin" style="margin-left:auto">Log in</button></div>`;
    else if (S.status === "error") banner = `<div class="banner bad">${esc(S.message)}</div>`;
    else if (S.message) banner = `<div class="banner warn">${esc(S.message)}</div>`;
    return `${banner}<div class="row" style="align-items:center"><div>
      <div style="font-weight:800;font-size:17px">${n ? n + " change" + (n > 1 ? "s" : "") + " waiting" : "Everything is synced"}</div>
      <div class="small muted">Last synced: ${esc(last)}</div></div>
      <div style="flex:none"><button class="btn small" data-act="syncnow">${ic("sync")} Sync now</button></div></div>`;
  }
  function bindSyncState(root) {
    root.addEventListener("click", async e => {
      const a = e.target.closest("[data-act]"); if (!a) return;
      if (a.dataset.act === "syncnow") {
        const ok = await A.sync.run();
        toast(ok ? "Synced with laptop" : A.sync.message, ok ? "ok" : "bad");
      }
      if (a.dataset.act === "relogin") showLogin(true);
    });
  }

  /* ---------------- routing ---------------- */
  function route() {
    const h = location.hash.replace(/^#/, "") || "home";
    const [name, ...rest] = h.split("/");
    return { name, args: rest.map(decodeURIComponent) };
  }
  function setTab(name) {
    const map = { home: "home", new: "new", edit: "new", bills: "bills", bill: "bills", customers: "customers", customer: "customers", charts: "more", more: "more" };
    $$("#tabs button").forEach(b => b.classList.toggle("active", b.dataset.tab === map[name]));
  }
  function render() {
    if (!A.ready) return;
    closeSheet(null);
    const r = route();
    setTab(r.name);
    const v = $("#view");
    v.innerHTML = "";
    window.scrollTo(0, 0);
    const s = $(".savebar"); if (s) s.remove();
    const views = { home: vHome, new: vNew, edit: vNew, bills: vBills, bill: vBill, customers: vCustomers,
      customer: vCustomer, charts: vCharts, more: vMore };
    (views[r.name] || vHome)(v, ...r.args);
    updatePill();
  }
  A.render = render;

  /* ================= HOME ================= */
  function vHome(v) {
    setTop(A.shop.name || "amenaExim");
    const bills = A.state.model.bills, today = A.today(), month = today.slice(0, 7);
    const tToday = A.totals(bills.filter(b => b.date === today));
    const tMonth = A.totals(bills.filter(b => b.date.startsWith(month)));
    const tAll = A.totals(bills);
    let collToday = 0, collMonth = 0;
    bills.forEach(b => b.payments.forEach(p => { if (p.date === today) collToday += p.amount; if (p.date.startsWith(month)) collMonth += p.amount; }));
    const dues = bills.filter(b => b.pending > 0).sort((a, b) => b.days - a.days).slice(0, 5);
    v.innerHTML = `
      <div class="card" id="syncstate">${syncStateHtml()}</div>
      ${A.state.snap ? "" : `<div class="banner info">No data from the laptop yet. Connect to the shop Wi-Fi and tap <b>Sync now</b>. You can already add bills – they will be sent later.</div>`}
      <div class="stats">
        <div class="stat blue"><div class="l">Sales today</div><div class="v">${A.money(tToday.total)}</div><div class="s">${tToday.bills} bill${tToday.bills === 1 ? "" : "s"}</div></div>
        <div class="stat green"><div class="l">Collected today</div><div class="v">${A.money(collToday)}</div><div class="s">This month ${A.moneyShort(collMonth)}</div></div>
        <div class="stat"><div class="l">Sales this month</div><div class="v">${A.money(tMonth.total)}</div><div class="s">${tMonth.bills} bill${tMonth.bills === 1 ? "" : "s"}</div></div>
        <div class="stat red"><div class="l">Pending (udhaar)</div><div class="v">${A.money(tAll.pending)}</div><div class="s">${tAll.unpaid} bill${tAll.unpaid === 1 ? "" : "s"} unpaid</div></div>
      </div>
      <button class="btn block" data-act="new" style="margin-bottom:6px">${ic("plus")} New Bill</button>
      <div class="section-title"><span>Oldest dues</span><a href="#bills/oldest" style="color:var(--primary);text-transform:none;letter-spacing:0">See all</a></div>
      <div class="list">${dues.length ? dues.map(b => billRow(b)).join("") : '<div class="empty">No pending dues 🎉</div>'}</div>
      <div class="section-title"><span>Recent bills</span></div>
      <div class="list">${bills.length ? bills.slice(0, 8).map(b => billRow(b)).join("") : '<div class="empty">No bills yet</div>'}</div>`;
    bindBillRows(v); bindSyncState(v);
    $("[data-act=new]", v).onclick = () => go("#new");
  }

  /* ================= NEW / EDIT BILL ================= */
  const DELIV = ["Not Delivered", "Dispatched", "Delivered"];
  let draftT;
  function emptyDraft(keep) {
    return { phone: keep ? keep.phone : "", name: keep ? keep.name : "", date: A.today(),
      items: [], paid: "", delivery: "Not Delivered", challan: "", dispatch: "", notes: "", files: [] };
  }
  async function saveDraft(d) {
    clearTimeout(draftT);
    draftT = setTimeout(() => A.db.set("draft", Object.assign({}, d, { files: [] })), 400);
  }

  async function vNew(v, editKey) {
    let d, bill = null;
    if (editKey) {
      bill = getBill(editKey);
      if (!bill) { v.innerHTML = '<div class="empty">This bill no longer exists.</div>'; setTop("Edit bill", true); return; }
      d = { phone: bill.phone, name: bill.buyer, date: bill.date,
        items: bill.items.map(i => ({ id: i.id, product: i.product, qty: i.qty, rate: i.rate })),
        paid: bill.local ? String(bill.payments.filter(p => p.op_seq === bill.op_seq).reduce((s, p) => s + p.amount, 0) || "") : "",
        delivery: bill.delivery, challan: bill.challan, dispatch: bill.dispatch, notes: bill.notes, files: [] };
      setTop("Edit " + A.billNo(bill.no), true);
    } else {
      d = A.form || (await A.db.get("draft")) || emptyDraft();
      d.files = d.files || [];
      A.form = d;
      setTop("New Bill");
    }
    const editingServer = bill && !bill.local;
    v.innerHTML = `
      <div class="card">
        <h2>Buyer</h2>
        <label class="f"><span>Phone number <span class="muted" style="font-weight:500">(optional)</span></span>
          <input class="in" id="f_phone" inputmode="tel" autocomplete="off" placeholder="98765 43210" value="${esc(d.phone)}"></label>
        <div id="phone_sugg"></div>
        <div id="buyer_info"></div>
        <label class="f"><span>Buyer name <i>*</i></span>
          <input class="in" id="f_name" autocomplete="off" autocapitalize="words" placeholder="e.g. Sarah" value="${esc(d.name)}"></label>
        <div id="name_sugg"></div>
        <label class="f" style="margin-bottom:0"><span>Bill date <i>*</i></span>
          <input class="in" id="f_date" type="date" max="${A.today()}" value="${esc(d.date)}"></label>
      </div>
      <div class="card">
        <h2>Items <span class="right" id="items_count"></span></h2>
        <div id="items"></div>
        <div style="margin-top:10px">
          <label class="f" style="margin-bottom:8px"><span>Product</span>
            <input class="in" id="i_product" autocomplete="off" autocapitalize="words" placeholder="e.g. Basmati Rice 25kg"></label>
          <div id="prod_sugg"></div>
          <div class="row">
            <label class="f" style="flex:.8"><span>Qty</span><input class="in" id="i_qty" inputmode="decimal" value="1"></label>
            <label class="f"><span>Rate (${esc(A.shop.currency)})</span><input class="in" id="i_rate" inputmode="decimal" placeholder="0.00"></label>
          </div>
          <div class="row" style="align-items:center">
            <div class="small muted" id="line_total"></div>
            <button class="btn soft small" id="add_item" style="flex:none">${ic("plus")} <span>Add item</span></button>
          </div>
        </div>
      </div>
      <div class="card">
        <h2>Payment &amp; Delivery</h2>
        ${editingServer ? `<div class="banner info" style="margin-bottom:10px">Payments for a saved bill are added from the bill screen.</div>` : `
        <label class="f"><span>Amount received now</span>
          <input class="in" id="f_paid" inputmode="decimal" placeholder="Blank = udhaar (nothing paid)" value="${esc(d.paid)}">
          <div class="chips"><button class="chip" data-paid="full">Full payment</button><button class="chip" data-paid="none">Nothing (udhaar)</button></div></label>`}
        <label class="f"><span>Delivery status</span>
          <div class="seg" id="f_deliv">${DELIV.map(s => `<button data-v="${s}" class="${d.delivery === s ? "on" : ""}">${s}</button>`).join("")}</div></label>
        <div class="row">
          <label class="f"><span>Challan no.</span><input class="in" id="f_challan" autocomplete="off" placeholder="optional" value="${esc(d.challan)}"></label>
          <label class="f"><span>Dispatch date</span><input class="in" id="f_dispatch" type="date" max="${A.today()}" value="${esc(d.dispatch)}"></label>
        </div>
        <label class="f" style="margin-bottom:${bill ? 0 : 12}px"><span>Note</span><input class="in" id="f_notes" autocomplete="off" placeholder="optional" value="${esc(d.notes)}"></label>
        ${bill ? "" : `<div><span style="font-size:13px;font-weight:700">Challan photos / PDF <span class="muted" style="font-weight:500">(up to ${A.shop.max_files})</span></span>
          <div class="thumbs" id="thumbs" style="margin-top:6px"></div>
          <input type="file" id="f_files" accept="image/*,application/pdf" multiple class="hidden"></div>`}
      </div>
      ${bill ? "" : `<button class="btn sec block" id="clear_form" style="margin-top:4px">Clear form</button>`}`;

    const bar = document.createElement("div");
    bar.className = "savebar";
    bar.innerHTML = `<div class="tot"><div class="l">Bill total</div><div class="v" id="bar_total">${A.money(0)}</div></div>
      <button class="btn" id="save_bill">${ic("plus")} ${bill ? "Save changes" : "Save bill"}</button>`;
    document.body.appendChild(bar);

    const f = id => $("#" + id, v);
    const persist = () => { if (!bill) saveDraft(d); };
    let editingIdx = null;

    function total() { return A.round2(d.items.reduce((s, i) => s + A.lineTotal(i.qty, i.rate), 0)); }
    function renderItems() {
      f("items").innerHTML = d.items.length ? d.items.map((i, n) => `
        <div class="item"><div class="main"><div class="p">${esc(i.product)}</div>
          <div class="q">${A.qty(i.qty)} × ${A.money(i.rate)} = <b>${A.money(A.lineTotal(i.qty, i.rate))}</b></div></div>
          <button class="x" data-edit="${n}">${ic("edit")}</button><button class="x del" data-del="${n}">${ic("trash")}</button></div>`).join("")
        + `<div class="totalline"><span>Total</span><span>${A.money(total())}</span></div>`
        : '<div class="muted small">No items yet – add the first product below.</div>';
      f("items_count").textContent = d.items.length ? d.items.length + " item" + (d.items.length > 1 ? "s" : "") : "";
      $("#bar_total").textContent = A.money(total());
      $$("[data-edit]", v).forEach(b => b.onclick = () => {
        const i = d.items[+b.dataset.edit]; editingIdx = +b.dataset.edit;
        f("i_product").value = i.product; f("i_qty").value = A.qty(i.qty); f("i_rate").value = i.rate;
        $("#add_item span").textContent = "Update item"; lineHint(); f("i_rate").focus();
      });
      $$("[data-del]", v).forEach(b => b.onclick = async () => {
        const i = d.items[+b.dataset.del];
        if (bill && !(await confirmDel(i.product + "  (" + A.qty(i.qty) + " × " + A.money(i.rate) + ")"))) return;
        d.items.splice(+b.dataset.del, 1); editingIdx = null; $("#add_item span").textContent = "Add item";
        renderItems(); persist();
      });
    }
    function lineHint() {
      try { const q = A.qtyNum(f("i_qty").value), r = A.num(f("i_rate").value, "Rate");
        f("line_total").textContent = "Line total " + A.money(A.lineTotal(q, r)); }
      catch (e) { f("line_total").textContent = ""; }
    }
    function readItem(quietIfEmpty) {
      clearErr(f("i_product").closest(".card"));
      const p = f("i_product").value, q = f("i_qty").value, r = f("i_rate").value;
      if (quietIfEmpty && !p.trim() && !r.trim()) return null;
      let bad = false, item = {};
      try { item.product = A.normName(p, "Product"); } catch (e) { fieldErr(f("i_product"), e.message); bad = true; }
      try { item.qty = A.qtyNum(q); } catch (e) { fieldErr(f("i_qty"), e.message); bad = true; }
      try { item.rate = A.num(r, "Rate"); } catch (e) { fieldErr(f("i_rate"), e.message); bad = true; }
      if (bad) throw new A.VErr("Check the item");
      return item;
    }
    function addItem() {
      let it;
      try { it = readItem(false); } catch (e) { return false; }
      if (editingIdx != null) { d.items[editingIdx] = Object.assign(d.items[editingIdx], it); editingIdx = null; }
      else d.items.push(Object.assign({ id: null }, it));
      f("i_product").value = ""; f("i_rate").value = ""; f("i_qty").value = "1"; f("prod_sugg").innerHTML = "";
      $("#add_item span").textContent = "Add item"; lineHint();
      renderItems(); persist(); f("i_product").focus();
      return true;
    }
    f("add_item").onclick = addItem;
    f("i_rate").addEventListener("keydown", e => { if (e.key === "Enter") { e.preventDefault(); addItem(); } });
    ["i_qty", "i_rate"].forEach(id => f(id).addEventListener("input", lineHint));

    // product suggestions
    f("i_product").addEventListener("input", () => {
      const q = f("i_product").value.trim().toLowerCase();
      const list = q.length < 1 ? [] : A.products().filter(p => p.name.toLowerCase().includes(q)).slice(0, 5);
      f("prod_sugg").innerHTML = list.length ? `<div class="sugg">${list.map((p, n) =>
        `<button data-p="${n}">${esc(p.name)}<small>last ${A.money(p.rate)}</small></button>`).join("")}</div>` : "";
      $$("[data-p]", f("prod_sugg")).forEach(b => b.onclick = () => {
        const p = list[+b.dataset.p]; f("i_product").value = p.name;
        if (!f("i_rate").value) f("i_rate").value = p.rate;
        f("prod_sugg").innerHTML = ""; lineHint(); f("i_qty").focus(); f("i_qty").select();
      });
    });

    // buyer lookup
    function buyerInfo() {
      let ph = "";
      try { ph = A.normPhoneOpt(f("f_phone").value); } catch (e) { ph = null; /* still typing */ }
      const typedName = f("f_name").value.trim();
      const c = ph ? A.findCustomer("", ph) : (ph === "" && typedName ? A.findCustomer(typedName, "") : null);
      if (c) {
        const t = A.totals(A.buyerBills(c.id).filter(b => !bill || b.key !== bill.key));
        f("buyer_info").innerHTML = `<div class="banner ${t.pending > 0 ? "warn" : "ok"}" style="margin-top:-4px">
          <div><b>${esc(c.name)}</b> \u2022 existing buyer${c.phone ? "" : " (no phone)"} \u2022 ${t.bills} bill${t.bills === 1 ? "" : "s"}<br>
          ${t.pending > 0 ? "Previous balance pending: <b>" + A.money(t.pending) + "</b>" : "No pending balance"}</div></div>`;
        if (!f("f_name").value.trim()) { f("f_name").value = c.name; d.name = c.name; }
      } else if (ph) f("buyer_info").innerHTML = `<div class="banner info" style="margin-top:-4px">New buyer \u2013 will be created when you save.</div>`;
      else if (ph === "" && typedName) f("buyer_info").innerHTML = `<div class="banner info" style="margin-top:-4px">New buyer without phone \u2013 bills with this exact name are grouped together.</div>`;
      else f("buyer_info").innerHTML = "";
      return c;
    }
    f("f_phone").addEventListener("input", () => {
      d.phone = f("f_phone").value; persist();
      const q = d.phone.replace(/\D/g, ""), qn = d.phone.trim().toLowerCase();
      let list = [];
      if (q.length >= 3) list = A.state.model.customers.filter(c => c.phone.includes(q));
      else if (qn.length >= 2 && /[a-z]/.test(qn)) list = A.state.model.customers.filter(c => c.name.toLowerCase().includes(qn));
      let exact = null; try { exact = A.findCustomer("", A.normPhone(d.phone)); } catch (e) { /* */ }
      if (exact) list = [];
      list = list.slice(0, 5);
      f("phone_sugg").innerHTML = list.length ? `<div class="sugg" style="margin:-6px 0 12px">${list.map((c, n) =>
        `<button data-c="${n}">${esc(c.name)}<small>${esc(c.phone || "no phone")}</small></button>`).join("")}</div>` : "";
      $$("[data-c]", f("phone_sugg")).forEach(b => b.onclick = () => {
        const c = list[+b.dataset.c]; f("f_phone").value = c.phone; f("f_name").value = c.name;
        d.phone = c.phone; d.name = c.name; f("phone_sugg").innerHTML = ""; buyerInfo(); persist();
      });
      buyerInfo();
    });
    f("f_name").addEventListener("input", () => {
      d.name = f("f_name").value; persist();
      const q = d.name.trim().toLowerCase();
      const list = q.length >= 2 && !f("f_phone").value.trim()
        ? A.state.model.customers.filter(c => c.name.toLowerCase().includes(q) && c.name.toLowerCase() !== q).slice(0, 5) : [];
      f("name_sugg").innerHTML = list.length ? `<div class="sugg" style="margin:-6px 0 12px">${list.map((c, n) =>
        `<button data-n="${n}">${esc(c.name)}<small>${esc(c.phone || "no phone")}</small></button>`).join("")}</div>` : "";
      $$("[data-n]", f("name_sugg")).forEach(b => b.onclick = () => {
        const c = list[+b.dataset.n]; f("f_name").value = c.name; f("f_phone").value = c.phone || "";
        d.name = c.name; d.phone = c.phone || ""; f("name_sugg").innerHTML = ""; buyerInfo(); persist();
      });
      buyerInfo();
    });
    f("f_date").addEventListener("change", () => { d.date = f("f_date").value; persist(); });
    ["challan", "dispatch", "notes"].forEach(k => f("f_" + k).addEventListener("input", () => { d[k] = f("f_" + k).value; persist(); }));
    f("f_dispatch").addEventListener("change", () => { d.dispatch = f("f_dispatch").value; persist(); });
    $$("#f_deliv button", v).forEach(b => b.onclick = () => {
      d.delivery = b.dataset.v; $$("#f_deliv button", v).forEach(x => x.classList.toggle("on", x === b)); persist();
    });
    if (f("f_paid")) {
      f("f_paid").addEventListener("input", () => { d.paid = f("f_paid").value; persist(); });
      $$("[data-paid]", v).forEach(b => b.onclick = e => {
        e.preventDefault();
        let t = total(); try { const it = readItem(true); if (it) t += A.lineTotal(it.qty, it.rate); } catch (x) { /* */ }
        f("f_paid").value = b.dataset.paid === "full" ? (t || "") : ""; d.paid = f("f_paid").value; persist();
      });
    }

    // files (new bills only)
    function renderThumbs() {
      const box = f("thumbs"); if (!box) return;
      box.innerHTML = d.files.map((x, n) => `<div class="thumb" style="${x.type.startsWith("image") ? `background-image:url('${x.url}')` : ""}">
        ${x.type.startsWith("image") ? "" : "PDF<br>" + esc(x.name.slice(0, 14))}<button class="rm" data-rm="${n}">×</button></div>`).join("")
        + (d.files.length < A.shop.max_files ? `<button class="thumb add" id="add_file">${ic("cam")}<span>Add</span></button>` : "");
      $$("[data-rm]", box).forEach(b => b.onclick = () => { d.files.splice(+b.dataset.rm, 1); renderThumbs(); });
      const add = f("add_file"); if (add) add.onclick = () => f("f_files").click();
    }
    if (f("f_files")) {
      f("f_files").onchange = async () => {
        const chosen = Array.from(f("f_files").files || []);
        f("f_files").value = "";
        for (const file of chosen) {
          if (d.files.length >= A.shop.max_files) { toast("Only " + A.shop.max_files + " files per bill.", "bad"); break; }
          try { const p = await A.prepareFile(file); p.url = URL.createObjectURL(p.blob); d.files.push(p); }
          catch (e) { toast(e.message, "bad"); }
        }
        renderThumbs();
      };
      renderThumbs();
    }
    if (f("clear_form")) f("clear_form").onclick = async () => {
      if (!(await choose("Clear the form?", "Everything typed on this bill will be removed.", [{ text: "Clear", value: true, cls: "danger" }, { text: "Cancel", value: false, cls: "sec" }]))) return;
      A.form = emptyDraft(); await A.db.del("draft"); render();
    };

    // save
    $("#save_bill").onclick = async () => {
      clearErr(v);
      let bad = false, phone, name, date, dispatch = "", paid = 0;
      const pend = (() => { try { return readItem(true); } catch (e) { bad = true; return null; } })();
      try { phone = A.normPhoneOpt(f("f_phone").value); } catch (e) { fieldErr(f("f_phone"), e.message); bad = true; }
      try { name = A.normName(f("f_name").value, "Buyer name"); } catch (e) { fieldErr(f("f_name"), e.message); bad = true; }
      try { date = A.dateVal(f("f_date").value, "Bill date"); } catch (e) { fieldErr(f("f_date"), e.message); bad = true; }
      try { dispatch = A.dateVal(f("f_dispatch").value, "Dispatch date", true);
        if (dispatch && date && dispatch < date) throw new A.VErr("Dispatch date cannot be before the bill date."); }
      catch (e) { fieldErr(f("f_dispatch"), e.message); bad = true; }
      const items = d.items.slice(); if (pend) items.push(Object.assign({ id: null }, pend));
      if (!items.length) { fieldErr(f("i_product"), "Add at least one item."); bad = true; }
      const tot = A.round2(items.reduce((s, i) => s + A.lineTotal(i.qty, i.rate), 0));
      if (f("f_paid")) {
        try { paid = A.num(f("f_paid").value, "Amount received", true);
          if (paid > tot) throw new A.VErr("More than the bill total (" + A.money(tot) + ")."); }
        catch (e) { fieldErr(f("f_paid"), e.message); bad = true; }
      }
      if (editingServer && tot < bill.paid) { toast("New total is less than the " + A.money(bill.paid) + " already received. Delete a payment first.", "bad"); return; }
      if (bad) { toast("Please correct the highlighted fields.", "bad"); const e = $(".err", v); if (e) e.scrollIntoView({ block: "center" }); return; }

      let update_name = false;
      const ex = phone ? A.findCustomer("", phone) : null;
      if (ex && ex.name !== name) {
        const c = await choose("Buyer name is different", `Phone ${phone} is saved as “${ex.name}”.\nYou typed “${name}”.`,
          [{ text: "Update name to “" + name + "”", value: "update" }, { text: "Keep “" + ex.name + "”", value: "keep", cls: "sec" }, { text: "Cancel", value: null, cls: "sec" }]);
        if (!c) return;
        update_name = c === "update"; if (!update_name) name = ex.name;
      }
      const common = { name, phone, date, delivery: d.delivery,
        challan: f("f_challan").value.trim(), dispatch, notes: f("f_notes").value.trim(), update_name };
      $("#save_bill").disabled = true;
      try {
        if (!bill) {
          const client_id = A.uuid();
          await A.queue("create_bill", Object.assign({ client_id, paid, items: items.map(i => [i.product, i.qty, i.rate]) }, common));
          for (const x of d.files) {
            const fid = A.uuid();
            await A.db.putFile({ fid, blob: x.blob, name: x.name, type: x.type });
            await A.queue("add_attachment", { bill: { client: client_id }, name: x.name, size: x.blob.size, fid });
          }
          const nFiles = d.files.length;
          A.form = emptyDraft({ phone, name }); await A.db.set("draft", Object.assign({}, A.form));
          toast("Bill saved" + (nFiles ? " with " + nFiles + " file" + (nFiles > 1 ? "s" : "") : "") + " – it will sync to the laptop", "ok");
          render();
        } else if (bill.local) {
          const op = A.state.outbox.find(o => o.seq === bill.op_seq);
          await A.replaceOpData(op.seq, Object.assign({}, op.data, common, { paid, items: items.map(i => [i.product, i.qty, i.rate]) }));
          A.sync.soon(); toast("Bill updated", "ok"); go("#bill/" + bill.key);
        } else {
          await A.queue("update_bill", Object.assign({ bill: A.bref(bill), items: items.map(i => [i.id, i.product, i.qty, i.rate]) }, common));
          toast("Changes saved – they will sync to the laptop", "ok"); go("#bill/" + bill.key);
        }
      } catch (e) { toast("Could not save: " + e.message, "bad"); }
      finally { const b = $("#save_bill"); if (b) b.disabled = false; }
    };

    renderItems(); lineHint(); buyerInfo.c = buyerInfo();
  }

  /* ================= BILLS ================= */
  A.ui = { bf: { q: "", status: "All", period: "all", from: "", to: "", sort: "newest" }, cq: "" };
  function periodRange(bf) {
    const t = A.parseIso(A.today());
    if (bf.period === "today") return [A.today(), A.today()];
    if (bf.period === "week") { const s = new Date(t); s.setDate(t.getDate() - ((t.getDay() + 6) % 7)); return [A.iso(s), A.today()]; }
    if (bf.period === "month") return [A.today().slice(0, 8) + "01", A.today()];
    if (bf.period === "custom") return [bf.from || "0000", bf.to || "9999"];
    return null;
  }
  function vBills(v, preset) {
    setTop("Bills & Udhaar");
    const bf = A.ui.bf;
    if (preset === "oldest") { bf.status = "All"; bf.sort = "oldest"; bf.period = "all"; history.replaceState(null, "", "#bills"); }
    v.innerHTML = `
      <input class="in" id="bq" type="search" placeholder="Search buyer, phone, item, challan, note, bill no." value="${esc(bf.q)}">
      <div class="scrollchips" style="margin:10px 0 6px">${["All", "Pending", "Partial", "Paid"].map(s => `<button class="chip ${bf.status === s ? "on" : ""}" data-st="${s}">${s}</button>`).join("")}
        <span style="width:8px;flex:none"></span>
        ${[["all", "All time"], ["today", "Today"], ["week", "This week"], ["month", "This month"], ["custom", "From–To"]].map(p => `<button class="chip ${bf.period === p[0] ? "on" : ""}" data-pe="${p[0]}">${p[1]}</button>`).join("")}</div>
      <div class="row ${bf.period === "custom" ? "" : "hidden"}" id="custom" style="margin-bottom:6px">
        <label class="f"><span>From</span><input class="in" type="date" id="bfrom" max="${A.today()}" value="${esc(bf.from)}"></label>
        <label class="f"><span>To</span><input class="in" type="date" id="bto" max="${A.today()}" value="${esc(bf.to)}"></label></div>
      <div class="seg" style="margin-bottom:10px">${[["newest", "Newest first"], ["oldest", "Oldest pending first"]].map(s => `<button data-so="${s[0]}" class="${bf.sort === s[0] ? "on" : ""}">${s[1]}</button>`).join("")}</div>
      <div id="btot"></div><div class="list" id="blist"></div>`;
    function list() {
      const q = bf.q.trim().toLowerCase(), qd = q.replace(/\D/g, ""), numeric = /^[\d\s+\-#()]+$/.test(q);
      const rng = periodRange(bf);
      let bills = A.state.model.bills.filter(b => {
        if (rng && (b.date < rng[0] || b.date > rng[1])) return false;
        if (bf.status !== "All" && b.status !== bf.status) return false;
        if (!q) return true;
        return b.buyer.toLowerCase().includes(q) || (b.notes || "").toLowerCase().includes(q) || b.challan.toLowerCase().includes(q)
          || b.itemsText.toLowerCase().includes(q) || (numeric && qd && (b.phone.includes(qd) || String(b.no || "") === qd.replace(/^0+/, "")));
      });
      if (bf.sort === "oldest") bills = bills.slice().sort((a, b) => (a.pending > 0 ? 0 : 1) - (b.pending > 0 ? 0 : 1) || a.date.localeCompare(b.date));
      const t = A.totals(bills);
      $("#btot").innerHTML = `<div class="totbar">
        <div class="stat blue"><div class="l">Sales</div><div class="v">${A.moneyShort(t.total)}</div><div class="s">${t.bills} bills</div></div>
        <div class="stat green"><div class="l">Collected</div><div class="v">${A.moneyShort(t.paid)}</div><div class="s">${A.money(t.paid)}</div></div>
        <div class="stat red"><div class="l">Pending</div><div class="v">${A.moneyShort(t.pending)}</div><div class="s">${t.unpaid} unpaid</div></div></div>`;
      const shown = bills.slice(0, 300);
      $("#blist").innerHTML = shown.length ? shown.map(b => billRow(b)).join("") + (bills.length > 300 ? `<div class="empty small">Showing first 300 of ${bills.length}. Use search or filters.</div>` : "")
        : '<div class="empty">No bills match.</div>';
      bindBillRows($("#blist"));
    }
    $("#bq", v).addEventListener("input", e => { bf.q = e.target.value; list(); });
    $$("[data-st]", v).forEach(b => b.onclick = () => { bf.status = b.dataset.st; render(); });
    $$("[data-pe]", v).forEach(b => b.onclick = () => { bf.period = b.dataset.pe; render(); });
    $$("[data-so]", v).forEach(b => b.onclick = () => { bf.sort = b.dataset.so; render(); });
    ["bfrom", "bto"].forEach(id => $("#" + id, v).addEventListener("change", e => { bf[id === "bfrom" ? "from" : "to"] = e.target.value; list(); }));
    list();
  }

  /* ================= BILL DETAIL ================= */
  function vBill(v, key) {
    const b = getBill(key);
    if (!b) { setTop("Bill", true); v.innerHTML = '<div class="empty">This bill was deleted or is no longer on this phone.</div>'; return; }
    setTop((b.no ? "Bill " + A.billNo(b.no) : "New bill (not synced)"), () => history.length > 1 ? history.back() : go("#bills"));
    v.innerHTML = `
      ${b.unsynced ? `<div class="banner warn">Saved on this phone. It will be sent to the laptop at the next sync.</div>` : ""}
      <div class="sumhead"><div style="font-weight:800;font-size:17px">${esc(b.buyer)}</div>
        <div style="margin-top:6px"><span class="pill ${b.status}">${b.status}</span> <span class="pill ${b.delivery.replace(" ", "")}">${b.delivery}</span></div>
        <div class="grid"><div><div class="l">Total</div><div class="v">${A.money(b.total)}</div></div>
          <div><div class="l">Paid</div><div class="v">${A.money(b.paid)}</div></div>
          <div><div class="l">Pending</div><div class="v big ${b.pending > 0 ? "" : "ok"}">${A.money(b.pending)}</div></div>
          <div><div class="l">Pending for</div><div class="v">${A.pendingLabel(b) || "–"}</div></div></div></div>
      <div class="btnrow" style="margin-bottom:12px">
        <button class="btn" data-act="pay" ${b.pending > 0 ? "" : "disabled"}>${ic("wallet")} Add payment</button>
        <button class="btn sec" data-act="edit">${ic("edit")} Edit</button></div>
      <div class="card"><h2>Details</h2>
        <div class="kv"><span>Buyer</span><span>${esc(b.buyer)}<br>${b.phone ? `<a href="tel:${esc(b.phone)}" style="color:var(--primary)">${esc(b.phone)}</a>` : '<span class="muted">no phone</span>'}</span></div>
        <div class="kv"><span>Bill date</span><span>${A.fmtDate(b.date)}</span></div>
        <div class="kv"><span>Delivery</span><span>${esc(b.delivery)}${b.dispatch ? "<br>dispatched " + A.fmtDate(b.dispatch) : ""}</span></div>
        <div class="kv"><span>Challan no.</span><span>${esc(b.challan) || "–"}</span></div>
        ${b.notes ? `<div class="kv"><span>Note</span><span>${esc(b.notes)}</span></div>` : ""}
        <button class="btn soft block small" data-act="deliv" style="margin-top:10px">${ic("truck")} Update delivery / challan</button></div>
      <div class="card"><h2>Items <span class="right">${b.items.length}</span></h2>
        ${b.items.map((i, n) => `<div class="item"><div class="main"><div class="p">${esc(i.product)}</div>
          <div class="q">${A.qty(i.qty)} × ${A.money(i.rate)}</div></div><div style="font-weight:700">${A.money(i.amount)}</div>
          <button class="x del" data-delitem="${n}">${ic("trash")}</button></div>`).join("")}
        <div class="totalline"><span>Total</span><span>${A.money(b.total)}</span></div></div>
      <div class="card"><h2>Payments <span class="right">${b.payments.length}</span></h2>
        ${b.payments.length ? b.payments.map((p, n) => `<div class="item"><div class="main"><div class="p">${A.money(p.amount)}
          ${p.pending ? '<span class="pill local">not synced</span>' : ""}</div><div class="q">${A.fmtDate(p.date)}${p.note ? " • " + esc(p.note) : ""}</div></div>
          <button class="x del" data-delpay="${n}">${ic("trash")}</button></div>`).join("") : '<div class="muted small">No payment received yet (udhaar).</div>'}</div>
      <div class="card"><h2>${ic("clip")} Challan files <span class="right">${b.files.length} of ${A.shop.max_files}</span></h2>
        <div class="thumbs" id="files"></div><input type="file" id="addfiles" accept="image/*,application/pdf" multiple class="hidden"></div>
      <div class="card"><h2>${ic("print")} Saved bills <span class="right">${b.docs.length}</span></h2>
        ${b.docs.length ? b.docs.slice().reverse().map(d => `<div class="item"><div class="main"><div class="p">Bill • ${esc(fmtStamp(d.created))}
          ${d.pending ? '<span class="pill local">not synced</span>' : ""}</div>
          <div class="q">Total ${A.money(d.total)} • Paid ${A.money(d.paid)} • Balance ${A.money(d.balance)}</div></div>
          <button class="btn sec small" data-viewdoc="${b.docs.indexOf(d)}">View</button>
          <button class="x del" data-deldoc="${b.docs.indexOf(d)}">${ic("trash")}</button></div>`).join("")
          : '<div class="muted small">No bill saved yet. Tap Generate Bill, check the preview and approve it.</div>'}
        <button class="btn block" data-act="genbill" style="margin-top:10px">${ic("print")} Generate Bill</button>
        ${b.no ? "" : '<div class="small muted" style="margin-top:6px">The bill number shows on the bill after this bill syncs with the laptop.</div>'}</div>
      <div class="btnrow"><button class="btn sec" data-act="share">${ic("share")} Share summary</button>
        <button class="btn ghost-danger" data-act="delbill">${ic("trash")} Delete bill</button></div>`;

    // files
    (async () => {
      const box = $("#files", v); if (!box) return;
      const parts = [];
      for (let n = 0; n < b.files.length; n++) {
        const x = b.files[n], isImg = /\.(jpe?g|png|gif|webp|bmp|heic)$/i.test(x.name);
        const url = await A.fileUrl(x);
        const label = isImg ? (url ? "" : "Photo<br><small>tap to load</small>") : "PDF<br>" + esc(x.name.slice(0, 14));
        parts.push(`<div class="thumb" data-open="${n}" style="${isImg && url ? `background-image:url('${url}')` : ""}">${label}
          ${x.pending ? "" : ""}<button class="rm" data-rmf="${n}">×</button></div>`);
        x._url = url; x._img = isImg;
      }
      if (b.files.length < A.shop.max_files) parts.push(`<button class="thumb add" id="addf">${ic("cam")}<span>Add</span></button>`);
      box.innerHTML = parts.join("");
      $$("[data-open]", box).forEach(el => el.onclick = e => { if (e.target.closest(".rm")) return; openFile(b.files[+el.dataset.open]); });
      $$("[data-rmf]", box).forEach(el => el.onclick = async e => {
        e.stopPropagation();
        const x = b.files[+el.dataset.rmf];
        if (!(await confirmDel(x.name, "Remove file"))) return;
        if (x.pending) await A.cancelOp(x.op_seq); else await A.queue("delete_attachment", { attachment_id: x.id });
        toast("File removed", "ok"); render();
      });
      const add = $("#addf", box); if (add) add.onclick = () => $("#addfiles", v).click();
    })();
    $("#addfiles", v).onchange = async e => {
      const chosen = Array.from(e.target.files || []); e.target.value = "";
      let n = 0;
      for (const file of chosen) {
        if (b.files.length + n >= A.shop.max_files) { toast("Only " + A.shop.max_files + " files per bill.", "bad"); break; }
        try {
          const p = await A.prepareFile(file), fid = A.uuid();
          await A.db.putFile({ fid, blob: p.blob, name: p.name, type: p.type });
          await A.queue("add_attachment", { bill: A.bref(b), name: p.name, size: p.blob.size, fid }); n++;
        } catch (x) { toast(x.message, "bad"); }
      }
      if (n) { toast(n + " file(s) added", "ok"); render(); }
    };

    $$("[data-delitem]", v).forEach(btn => btn.onclick = async () => {
      const it = b.items[+btn.dataset.delitem];
      if (b.items.length <= 1) {
        if (await choose("Only item on the bill", `“${it.product}” is the only item. Delete the whole bill instead?`,
          [{ text: "Delete bill", value: true, cls: "danger" }, { text: "Cancel", value: false, cls: "sec" }])) await deleteBill(b, true);
        return;
      }
      if (b.total - it.amount < b.paid - 0.001) { toast("Removing it would make the total less than the amount received. Delete a payment first.", "bad"); return; }
      if (!(await confirmDel(`${it.product}  (${A.qty(it.qty)} × ${A.money(it.rate)} = ${A.money(it.amount)})`))) return;
      if (b.local) {
        const op = A.state.outbox.find(o => o.seq === b.op_seq);
        const items = op.data.items.slice(); items.splice(+btn.dataset.delitem, 1);
        await A.replaceOpData(op.seq, Object.assign({}, op.data, { items }));
      } else if (it.id) await A.queue("delete_item", { sale_id: it.id });
      else {   // item added by an edit that has not synced yet: queue a new edit without it
        await A.queue("update_bill", { bill: A.bref(b), name: b.buyer, phone: b.phone, date: b.date,
          delivery: b.delivery, challan: b.challan, dispatch: b.dispatch, notes: b.notes,
          items: b.items.filter(x => x !== it).map(x => [x.id, x.product, x.qty, x.rate]) });
      }
      toast("Item deleted", "ok"); render();
    });
    $$("[data-viewdoc]", v).forEach(btn => btn.onclick = async () => {
      const d = b.docs[+btn.dataset.viewdoc];
      toast("Opening bill…");
      const rec = await A.getFileBlob(Object.assign({ doc: true }, d));
      if (!rec) { toast("This bill isn't saved on this phone yet. Open the app on the shop Wi-Fi once and it downloads automatically.", "bad"); return; }
      presentFile(rec.blob, d.name, "Saved bill • " + fmtStamp(d.created));
    });
    $$("[data-deldoc]", v).forEach(btn => btn.onclick = async () => {
      const d = b.docs[+btn.dataset.deldoc];
      if (!(await confirmDel("Saved bill of " + fmtStamp(d.created) + " (balance " + A.money(d.balance) + ").\nIt can be restored from the laptop's Recycle Bin.", "Delete saved bill"))) return;
      if (d.pending) await A.cancelOp(d.op_seq); else await A.queue("delete_bill_doc", { doc_id: d.id });
      toast("Saved bill deleted", "ok"); render();
    });
    $$("[data-delpay]", v).forEach(btn => btn.onclick = async () => {
      const p = b.payments[+btn.dataset.delpay];
      if (!(await confirmDel(A.money(p.amount) + " received on " + A.fmtDate(p.date)))) return;
      if (p.pending && b.local && p.op_seq === b.op_seq) {
        const op = A.state.outbox.find(o => o.seq === b.op_seq);
        await A.replaceOpData(op.seq, Object.assign({}, op.data, { paid: 0 }));
      } else if (p.pending) await A.cancelOp(p.op_seq);
      else await A.queue("delete_payment", { payment_id: p.id });
      toast("Payment deleted", "ok"); render();
    });

    v.addEventListener("click", async e => {
      const a = e.target.closest("[data-act]"); if (!a || a.disabled) return;
      const act = a.dataset.act;
      if (act === "edit") go("#edit/" + b.key);
      if (act === "pay") paymentSheet(b);
      if (act === "deliv") deliverySheet(b);
      if (act === "delbill") deleteBill(b);
      if (act === "share") shareBill(b);
      if (act === "genbill") {
        if (a.dataset.busy) return;
        a.dataset.busy = "1";
        try { await generateBill(b); }
        catch (err) { toast("Could not make the bill: " + (err.message || err), "bad"); }
        finally { delete a.dataset.busy; }
      }
    });
  }

  async function deleteBill(b, confirmed) {
    if (!confirmed && !(await confirmDel(`Bill ${A.billNo(b.no)} – ${b.buyer}, ${b.items.length} item(s), ${A.money(b.total)}.\nIt can be restored from the laptop's Recycle Bin.`, "Delete bill"))) return;
    if (b.local) await A.cancelLocalBill(b.client_id);
    else await A.queue("delete_bill", { bill: A.bref(b) });
    toast("Bill deleted", "ok"); go("#bills");
  }

  function paymentSheet(b) {
    sheet(`<h3>Record payment</h3>
      <div class="banner warn"><div>Bill ${A.billNo(b.no)} • ${esc(b.buyer)}<br>Pending <b>${A.money(b.pending)}</b></div></div>
      <label class="f"><span>Amount received <i>*</i></span><input class="in" id="p_amt" inputmode="decimal" value="${b.pending}"></label>
      <label class="f"><span>Date <i>*</i></span><input class="in" id="p_date" type="date" max="${A.today()}" min="${b.date}" value="${A.today()}"></label>
      <label class="f"><span>Note</span><input class="in" id="p_note" placeholder="cash, UPI, cheque no."></label>
      <button class="btn block" id="p_save">Save payment</button>`, el => {
      $("#p_save", el).onclick = async () => {
        clearErr(el);
        let amt, date;
        try { amt = A.num($("#p_amt", el).value, "Amount"); if (amt > b.pending + 0.001) throw new A.VErr("More than the pending " + A.money(b.pending) + "."); }
        catch (e) { fieldErr($("#p_amt", el), e.message); return; }
        try { date = A.dateVal($("#p_date", el).value, "Date"); if (date < b.date) throw new A.VErr("Before the bill date."); }
        catch (e) { fieldErr($("#p_date", el), e.message); return; }
        await A.queue("add_payment", { bill: A.bref(b), amount: amt, date, note: $("#p_note", el).value.trim() });
        closeSheet(true); toast("Payment of " + A.money(amt) + " saved", "ok"); render();
      };
    });
  }
  function deliverySheet(b) {
    let st = b.delivery;
    sheet(`<h3>Delivery</h3>
      <div class="seg" id="d_seg" style="margin-bottom:12px">${DELIV.map(s => `<button data-v="${s}" class="${st === s ? "on" : ""}">${s}</button>`).join("")}</div>
      <label class="f"><span>Challan no.</span><input class="in" id="d_ch" value="${esc(b.challan)}"></label>
      <label class="f"><span>Dispatch date</span><input class="in" type="date" id="d_dt" max="${A.today()}" min="${b.date}" value="${esc(b.dispatch || (st === "Not Delivered" ? "" : A.today()))}"></label>
      <button class="btn block" id="d_save">Save</button>`, el => {
      $$("#d_seg button", el).forEach(x => x.onclick = () => { st = x.dataset.v; $$("#d_seg button", el).forEach(y => y.classList.toggle("on", y === x));
        if (st !== "Not Delivered" && !$("#d_dt", el).value) $("#d_dt", el).value = A.today(); });
      $("#d_save", el).onclick = async () => {
        clearErr(el);
        let dt; try { dt = A.dateVal($("#d_dt", el).value, "Dispatch date", true); if (dt && dt < b.date) throw new A.VErr("Before the bill date."); }
        catch (e) { fieldErr($("#d_dt", el), e.message); return; }
        if (b.local) {
          const op = A.state.outbox.find(o => o.seq === b.op_seq);
          await A.replaceOpData(op.seq, Object.assign({}, op.data, { delivery: st, challan: $("#d_ch", el).value.trim(), dispatch: dt }));
        } else await A.queue("set_delivery", { bill: A.bref(b), delivery: st, challan: $("#d_ch", el).value.trim(), dispatch: dt });
        closeSheet(true); toast("Delivery updated", "ok"); render();
      };
    });
  }
  async function shareBill(b) {
    const lines = [`*${A.shop.name}*`, `Bill ${A.billNo(b.no)} • ${A.fmtDate(b.date)}`, `M/s. ${b.buyer}`, ""]
      .concat(b.items.map(i => `${i.product}: ${A.qty(i.qty)} × ${A.money(i.rate)} = ${A.money(i.amount)}`))
      .concat(["", `Total: ${A.money(b.total)}`, `Paid: ${A.money(b.paid)}`, `Balance: ${A.money(b.pending)}`]);
    if (b.challan) lines.push(`Challan: ${b.challan}`);
    const text = lines.join("\n");
    try {
      if (navigator.share) await navigator.share({ text });
      else { await navigator.clipboard.writeText(text); toast("Copied – paste it in WhatsApp", "ok"); }
    } catch (e) { /* cancelled */ }
  }
  function fmtStamp(t) {
    if (!t) return "";
    const d = String(t).replace("T", " ");
    return A.fmtDate(d.slice(0, 10)) + (d.length >= 16 ? " " + d.slice(11, 16) : "");
  }

  /* Generate Bill: preview first, save only when approved */
  async function generateBill(b) {
    const pv = await A.makeBillPdf(b, true);
    const w = document.createElement("div"); w.className = "viewer preview";
    w.innerHTML = `<div class="vbar"><span>Preview – check the bill</span><button data-cl>Cancel</button></div>
      <div class="pages"></div>
      <div class="pvbar"><button class="btn sec" data-cl2>Cancel</button><button class="btn" data-ok>${ic("check")} Approve &amp; Save</button></div>`;
    pv.pages.forEach(c => $(".pages", w).appendChild(c));
    document.body.appendChild(w);
    const close = () => w.remove();
    $("[data-cl]", w).onclick = close; $("[data-cl2]", w).onclick = close;
    $("[data-ok]", w).onclick = async () => {
      try {
        const out = await A.makeBillPdf(b);
        const fid = "doc-" + A.uuid();
        await A.db.putFile({ fid, blob: out.blob, name: out.name, type: "application/pdf" });
        await A.queue("add_bill_doc", { bill: A.bref(b), name: out.name, fid, size: out.blob.size,
          total: b.total, paid: b.paid, balance: Math.max(0, A.round2(b.total - b.paid)) });
        close();
        toast("Bill saved – it will sync to the laptop", "ok");
        render();
        presentFile(out.blob, out.name, "Bill saved – print or share it now?");
      } catch (err) { toast("Could not save the bill: " + (err.message || err), "bad"); }
    };
  }

  /* a PDF (or any file) made or stored on the phone: share it (WhatsApp, Print…) or open / save it */
  function presentFile(blob, name, title) {
    const type = blob.type || (name.toLowerCase().endsWith(".pdf") ? "application/pdf" : "");
    const file = new File([blob], name, { type });
    const canShare = !!(navigator.canShare && navigator.canShare({ files: [file] }));
    const btns = [];
    if (canShare) btns.push({ text: "Share / Print (WhatsApp, Print…)", value: "share" });
    btns.push({ text: "Open / Save to phone", value: "open", cls: canShare ? "sec" : "" });
    btns.push({ text: "Close", value: null, cls: "sec" });
    choose(title || name, name, btns).then(async v => {
      if (v === "share") {
        try { await navigator.share({ files: [file], title: name }); } catch (e) { /* cancelled */ }
      } else if (v === "open") {
        const url = URL.createObjectURL(file), link = document.createElement("a");
        link.href = url; link.download = name; link.rel = "noopener";
        document.body.appendChild(link); link.click(); link.remove();
        setTimeout(() => URL.revokeObjectURL(url), 60000);
      }
    });
  }
  async function openFile(x) {
    let rec = null;
    if (x._url) rec = null; else {
      toast("Loading file…");
      rec = await A.getFileBlob(x);
      if (!rec) { toast("This file isn't saved on this phone yet. Open the app on the shop Wi-Fi once and it downloads automatically.", "bad"); return; }
      x._url = URL.createObjectURL(rec.blob);
    }
    if (x._img) {
      const w = document.createElement("div"); w.className = "viewer";
      w.innerHTML = `<div class="vbar"><span>${esc(x.name)}</span><span><button data-sh>Share</button> <button data-cl>Close</button></span></div><img src="${x._url}" alt="">`;
      $("[data-cl]", w).onclick = () => w.remove();
      $("[data-sh]", w).onclick = async () => { const r = rec || await A.getFileBlob(x); if (r) presentFile(r.blob, x.name, x.name); };
      $("img", w).onerror = () => { w.remove(); toast("This photo could not be opened.", "bad"); };
      document.body.appendChild(w);
    } else {
      const r = rec || await A.getFileBlob(x);
      if (r) presentFile(r.blob, x.name, x.name);
    }
  }

  /* ================= CUSTOMERS ================= */
  function vCustomers(v) {
    setTop("Customers");
    v.innerHTML = `<input class="in" id="cq" type="search" placeholder="Search buyer name or phone" value="${esc(A.ui.cq)}">
      <div id="cres" style="margin-top:10px"></div>`;
    function results() {
      const q = A.ui.cq.trim().toLowerCase(), qd = q.replace(/\D/g, "");
      let buyers = A.state.model.customers.map(c => ({ c, bills: A.buyerBills(c.id) })).filter(x => x.bills.length);   // buyers with no bills are only kept for name suggestions
      if (q) buyers = buyers.filter(x => x.c.name.toLowerCase().includes(q) || (qd.length >= 3 && x.c.phone.includes(qd)));
      else buyers.sort((a, b) => A.totals(b.bills).pending - A.totals(a.bills).pending);
      const row = x => {
        const t = A.totals(x.bills);
        return `<button class="li" data-cust="buyer/${encodeURIComponent(x.c.id)}"><div class="avatar">${esc(initials(x.c.name))}</div>
          <div class="main"><div class="t1">${esc(x.c.name)}</div><div class="t2">${esc(x.c.phone || "No phone")} \u2022 ${t.bills} bill${t.bills === 1 ? "" : "s"}</div></div>
          <div class="amt"><div class="a1">${A.moneyShort(t.total)}</div><div class="a2" style="color:${t.pending > 0 ? "var(--danger)" : "var(--success)"}">${t.pending > 0 ? "Due " + A.moneyShort(t.pending) : "No dues"}</div></div></button>`;
      };
      $("#cres").innerHTML = buyers.length ? `<div class="section-title" style="margin-top:4px"><span>${q ? "Matching buyers" : "Buyers (most pending first)"}</span></div>
        <div class="list">${buyers.slice(0, 150).map(row).join("")}</div>` : `<div class="empty">${q ? "No matching buyer." : "No buyers yet – they appear here once they have a bill."}</div>`;
      $$("[data-cust]").forEach(el => el.onclick = () => go("#customer/" + el.dataset.cust));
    }
    $("#cq", v).addEventListener("input", e => { A.ui.cq = e.target.value; results(); });
    results();
  }
  function initials(n) { const p = String(n).split(/\s+/).filter(x => /\w/.test(x)); return ((p[0] || "?")[0] + (p[1] ? p[1][0] : "")).toUpperCase(); }

  function vCustomer(v, kind, key) {
    const c = A.customer(isNaN(+key) ? key : +key) || A.customer(key);
    if (!c) { setTop("Customer", true); v.innerHTML = '<div class="empty">Not found.</div>'; return; }
    const name = c.name, bills = A.buyerBills(c.id);
    const sub = c.phone ? `<a href="tel:${esc(c.phone)}" style="color:var(--primary)">${esc(c.phone)}</a>` : "No phone number saved";
    A._newFor = { phone: c.phone, name: c.name };
    setTop(name, true);
    const t = A.totals(bills);
    v.innerHTML = `<div class="card" style="display:flex;gap:12px;align-items:center">
        <div class="avatar" style="width:52px;height:52px;border-radius:26px;font-size:18px">${esc(initials(name))}</div>
        <div style="flex:1;min-width:0"><div style="font-weight:800;font-size:18px">${esc(name)}</div><div class="small muted">${sub}</div></div>
        <button class="btn sec small" id="editbuyer" style="flex:none">${ic("edit")} Edit</button></div>
      <div class="stats">
        <div class="stat"><div class="l">Bills / Items</div><div class="v">${t.bills} / ${t.items}</div></div>
        <div class="stat blue"><div class="l">Total purchases</div><div class="v">${A.money(t.total)}</div></div>
        <div class="stat green"><div class="l">Paid</div><div class="v">${A.money(t.paid)}</div></div>
        <div class="stat navy"><div class="l">Pending balance</div><div class="v">${A.money(t.pending)}</div><div class="s">${t.unpaid} unpaid bill${t.unpaid === 1 ? "" : "s"}</div></div></div>
      <button class="btn block" id="newfor" style="margin-bottom:6px">${ic("plus")} New bill for ${esc(name)}</button>
      <div class="section-title"><span>Bills (newest first)</span></div>
      <div class="list">${bills.length ? bills.map(b => billRow(b)).join("") : '<div class="empty">No bills</div>'}</div>`;
    bindBillRows(v);
    $("#newfor", v).onclick = () => { A.form = Object.assign(emptyDraft(A._newFor)); go("#new"); };
    $("#editbuyer", v).onclick = () => editBuyerSheet(c);
  }

  function editBuyerSheet(c) {
    if (typeof c.id !== "number") { toast("Sync first \u2013 this buyer is not on the laptop yet.", "bad"); return; }
    sheet(`<h3>Edit buyer</h3>
      <label class="f"><span>Buyer name <i>*</i></span><input class="in" id="e_name" autocapitalize="words" value="${esc(c.name)}"></label>
      <label class="f"><span>Phone number <span class="muted" style="font-weight:500">(optional)</span></span>
        <input class="in" id="e_phone" inputmode="tel" value="${esc(c.phone)}"></label>
      <div class="hint" style="margin:-6px 0 12px">All bills of this buyer are kept.</div>
      <button class="btn block" id="e_save">Save</button>`, el => {
      $("#e_save", el).onclick = async () => {
        clearErr(el);
        let name, phone;
        try { name = A.normName($("#e_name", el).value, "Buyer name"); } catch (e) { fieldErr($("#e_name", el), e.message); return; }
        try { phone = A.normPhoneOpt($("#e_phone", el).value); } catch (e) { fieldErr($("#e_phone", el), e.message); return; }
        const other = phone && A.state.model.customers.find(x => x.phone === phone && x.id !== c.id);
        if (other) { fieldErr($("#e_phone", el), "This phone already belongs to " + other.name + "."); return; }
        await A.queue("update_customer", { customer_id: c.id, name, phone });
        closeSheet(true); toast("Buyer updated", "ok"); render();
      };
    });
  }

  /* ================= CHARTS ================= */
  A.ui.ch = { mode: "Weekly", n: 12 };
  function series(mode, n) {
    const out = [], t = A.parseIso(A.today());
    if (mode === "Weekly") {
      const mon = new Date(t); mon.setDate(t.getDate() - ((t.getDay() + 6) % 7));
      for (let i = n - 1; i >= 0; i--) { const s = new Date(mon); s.setDate(mon.getDate() - 7 * i); const e = new Date(s); e.setDate(s.getDate() + 6);
        out.push({ s: A.iso(s), e: A.iso(e), label: s.toLocaleDateString("en-IN", { day: "2-digit", month: "short" }), long: "Week of " + s.toLocaleDateString("en-IN", { day: "2-digit", month: "short", year: "numeric" }) }); }
    } else {
      for (let i = n - 1; i >= 0; i--) { const s = new Date(t.getFullYear(), t.getMonth() - i, 1), e = new Date(t.getFullYear(), t.getMonth() - i + 1, 0);
        out.push({ s: A.iso(s), e: A.iso(e), label: s.toLocaleDateString("en-IN", { month: "short" }), long: s.toLocaleDateString("en-IN", { month: "long", year: "numeric" }) }); }
    }
    out.forEach(x => { x.sales = 0; x.coll = 0; });
    A.state.model.bills.forEach(b => {
      const x = out.find(o => b.date >= o.s && b.date <= o.e); if (x) x.sales += b.total;
      b.payments.forEach(p => { const y = out.find(o => p.date >= o.s && p.date <= o.e); if (y) y.coll += p.amount; });
    });
    return out;
  }
  function vCharts(v) {
    setTop("Sales Charts", () => go("#more"));
    const ch = A.ui.ch, data = series(ch.mode, ch.n);
    const W = 340, H = 220, L = 46, B = 26, T = 8, pw = W - L - 6, ph = H - B - T;
    const max = Math.max(1, ...data.map(d => Math.max(d.sales, d.coll)));
    const exp = Math.pow(10, Math.floor(Math.log10(max))), top = [1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10].map(m => m * exp).find(x => x >= max);
    const slot = pw / data.length, bw = Math.max(2, Math.min(12, slot * 0.34));
    let svg = "";
    for (let i = 0; i <= 4; i++) { const y = T + ph - ph * i / 4;
      svg += `<line x1="${L}" x2="${W - 6}" y1="${y}" y2="${y}" stroke="#E1E6EE" ${i ? 'stroke-dasharray="2 3"' : ""}/><text x="${L - 5}" y="${y + 3}" font-size="9" fill="#64748B" text-anchor="end">${A.moneyShort(top * i / 4)}</text>`; }
    const every = Math.ceil(data.length / 7);
    data.forEach((d, i) => { const cx = L + slot * (i + .5);
      const hs = ph * d.sales / top, hc = ph * d.coll / top;
      if (hs > 0) svg += `<rect x="${cx - bw - .5}" y="${T + ph - hs}" width="${bw}" height="${hs}" fill="#2F5BD3" rx="1.5"/>`;
      if (hc > 0) svg += `<rect x="${cx + .5}" y="${T + ph - hc}" width="${bw}" height="${hc}" fill="#1F9D63" rx="1.5"/>`;
      if (i % every === 0 && (i + every <= data.length - 1 || i === data.length - 1 || data.length <= 7) || i === data.length - 1 && (data.length - 1) % every >= every / 2) svg += `<text x="${cx}" y="${H - 8}" font-size="9" fill="#64748B" text-anchor="middle">${esc(d.label)}</text>`; });
    const ts = data.reduce((s, d) => s + d.sales, 0), tc = data.reduce((s, d) => s + d.coll, 0);
    v.innerHTML = `<div class="seg" style="margin-bottom:8px">${["Weekly", "Monthly"].map(m => `<button data-m="${m}" class="${ch.mode === m ? "on" : ""}">${m}</button>`).join("")}</div>
      <div class="chips" style="margin-bottom:10px">${[12, 26, 52].map(n => `<button class="chip ${ch.n === n ? "on" : ""}" data-n="${n}">Last ${n}</button>`).join("")}</div>
      <div class="stats"><div class="stat blue"><div class="l">Sales in period</div><div class="v">${A.money(ts)}</div></div>
        <div class="stat green"><div class="l">Collected in period</div><div class="v">${A.money(tc)}</div></div></div>
      <div class="card"><div class="legend"><span><i style="background:#2F5BD3"></i>Sales</span><span><i style="background:#1F9D63"></i>Amount collected</span></div>
        <svg class="chart" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none">${svg}</svg></div>
      <div class="card"><table class="t"><tr><th>Period</th><th>Sales</th><th>Collected</th></tr>
        ${data.slice().reverse().map(d => `<tr><td>${esc(d.long)}</td><td>${A.money(d.sales)}</td><td>${A.money(d.coll)}</td></tr>`).join("")}</table></div>`;
    $$("[data-m]", v).forEach(b => b.onclick = () => { ch.mode = b.dataset.m; if (ch.mode === "Monthly" && ch.n > 24) ch.n = 24; render(); });
    $$("[data-n]", v).forEach(b => b.onclick = () => { ch.n = +b.dataset.n; render(); });
  }

  /* ================= MORE / SYNC ================= */
  async function vMore(v) {
    setTop("More");
    const issues = await A.db.issues(), server = (await A.db.get("server")) || location.origin;
    const persisted = navigator.storage && navigator.storage.persisted ? await navigator.storage.persisted() : null;
    v.innerHTML = `<div class="card" id="syncstate">${syncStateHtml()}</div>
      <div class="list" style="margin-bottom:12px">
        <button class="li" data-go="#charts"><div class="main"><div class="t1">${ic("chart")} Sales charts</div><div class="t2">Weekly / monthly sales vs collected</div></div><div class="chev">${ic("chev")}</div></button>
      </div>
      ${issues.length ? `<div class="section-title"><span>Changes the laptop refused</span></div><div class="list">${issues.map(i => `<div class="li"><div class="main">
        <div class="t1" style="white-space:normal">${esc(i.what)}</div><div class="t2" style="white-space:normal;color:var(--danger)">${esc(i.error)}</div>
        <div class="t2">${new Date(i.when).toLocaleString("en-IN")}</div></div><button class="btn small sec" data-dismiss="${i.id}" style="flex:none">OK</button></div>`).join("")}</div>
        <div class="small muted" style="margin:6px 4px 12px">Nothing was saved for these. Please enter them again if needed.</div>` : ""}
      <div class="section-title"><span>Waiting to sync</span></div>
      <div class="list">${A.state.outbox.length ? A.state.outbox.map(o => `<div class="li"><div class="main"><div class="t1" style="white-space:normal;font-size:14.5px">${esc(A.describeOp(o))}</div>
        <div class="t2">${new Date(o.created).toLocaleString("en-IN")}</div></div></div>`).join("") : '<div class="empty small">Nothing waiting.</div>'}</div>
      <div class="section-title"><span>Laptop</span></div>
      <div class="card"><label class="f"><span>Laptop address</span><input class="in" id="srv" value="${esc(server)}" autocapitalize="off" autocorrect="off"></label>
        <div class="hint" style="margin:-6px 0 10px">Shown on the laptop in amenaExim › Phone App. Only change it if the laptop's address changed.</div>
        <button class="btn soft block small" id="srvsave">Save &amp; test</button></div>
      <div class="card">
        <div class="kv"><span>App version</span><span>${VERSION}</span></div>
        <div class="kv"><span>Bills on this phone</span><span>${A.state.model.bills.length}</span></div>
        <div class="kv"><span>Storage protected</span><span>${persisted == null ? "–" : persisted ? "Yes" : "Ask iPhone"}</span></div>
        <div class="small muted" style="margin-top:8px">Always open amenaExim from its Home Screen icon. Data waiting to sync is kept only on this phone – sync regularly.</div></div>
      <button class="btn sec block" id="logout">${ic("out")} Log out</button>`;
    bindSyncState(v);
    $$("[data-go]", v).forEach(b => b.onclick = () => go(b.dataset.go));
    $$("[data-dismiss]", v).forEach(b => b.onclick = async () => { await A.db.delIssue(+b.dataset.dismiss); A.sync.message = ""; render(); });
    $("#srvsave", v).onclick = async () => {
      const val = $("#srv", v).value.trim().replace(/\/+$/, "");
      if (!/^https:\/\/[^\s/]+$/.test(val)) { toast("Use the form https://192.168.1.5:8765", "bad"); return; }
      await A.db.set("server", val);
      const ok = await A.sync.run();
      toast(ok ? "Connected to the laptop" : A.sync.message, ok ? "ok" : "bad");
    };
    $("#logout", v).onclick = async () => {
      const n = A.state.outbox.length;
      if (!(await choose("Log out?", n ? n + " change(s) are still waiting to sync. They stay on this phone and will sync after you log in again." : "You will need your password to open the app.",
        [{ text: "Log out", value: true, cls: "danger" }, { text: "Cancel", value: false, cls: "sec" }]))) return;
      await A.auth.logout(); showLogin();
    };
  }

  /* ================= LOGIN / START ================= */
  function showLogin(relogin) {
    $("#app").classList.add("hidden");
    const l = $("#login"); l.classList.remove("hidden");
    l.innerHTML = `<div class="brand"><img class="logo" src="icon-192.png" alt=""><h1>amenaExim</h1><p>${relogin ? "Log in to sync with the laptop" : "Sales Manager"}</p></div>
      <div class="card"><label class="f"><span>Username</span><input class="in" id="l_user" autocapitalize="off" autocorrect="off" autocomplete="username"></label>
      <label class="f"><span>Password</span><input class="in" id="l_pass" type="password" autocomplete="current-password"></label>
      <div id="l_err" class="errmsg" style="margin:-4px 0 10px"></div>
      <button class="btn block" id="l_go">Log in</button>
      <div class="hint" style="text-align:center;margin-top:12px">The first login needs the shop Wi-Fi with amenaExim open on the laptop.</div></div>`;
    const go_ = async () => {
      $("#l_err").textContent = ""; $("#l_go").disabled = true; $("#l_go").textContent = "Checking…";
      try {
        await A.auth.login($("#l_user").value, $("#l_pass").value);
        l.classList.add("hidden"); $("#app").classList.remove("hidden");
        await start(true);
      } catch (e) { $("#l_err").textContent = e.message || String(e); }
      finally { const b = $("#l_go"); if (b) { b.disabled = false; b.textContent = "Log in"; } }
    };
    $("#l_go").onclick = go_;
    $("#l_pass").addEventListener("keydown", e => { if (e.key === "Enter") go_(); });
  }

  async function start(fromLogin) {
    await A.load();
    const ls = await A.db.get("last_sync"); if (ls) A.sync.lastSync = new Date(ls);
    A.ready = true;
    render();
    A.sync.run();
    if (fromLogin && navigator.storage && navigator.storage.persist) navigator.storage.persist().catch(() => {});
  }

  window.addEventListener("hashchange", render);
  window.addEventListener("DOMContentLoaded", async () => {
    $$("#tabs button").forEach(b => b.onclick = () => go("#" + b.dataset.tab));
    $$("#tabs button").forEach(b => { const n = b.dataset.icon; b.insertAdjacentHTML("afterbegin", b.classList.contains("add") ? `<span class="plus">${ic("plus", 2.4)}</span>` : ic(n)); });
    if ("serviceWorker" in navigator && location.protocol === "https:") {
      navigator.serviceWorker.register("sw.js").then(reg => {
        reg.addEventListener("updatefound", () => {
          const w = reg.installing;
          w && w.addEventListener("statechange", () => {
            if (w.state === "installed" && navigator.serviceWorker.controller) toast("App updated – it will refresh next time you open it.");
          });
        });
      }).catch(e => console.warn("SW", e));
    }
    try {
      if (await A.auth.isLoggedIn()) { $("#login").classList.add("hidden"); $("#app").classList.remove("hidden"); await start(); }
      else showLogin();
    } catch (e) {
      document.body.innerHTML = `<div style="padding:30px;font-family:sans-serif"><h2>amenaExim could not start</h2><p>${esc(e.message || e)}</p>
        <p>If you are in Private Browsing, turn it off. Open the app from its Home Screen icon.</p></div>`;
    }
  });
})();
