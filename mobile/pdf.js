/* Phone app - the bill PDF made on the phone itself (works offline), plus an on-screen preview.
   Same memo-pad design as the laptop's PDFs (src/core/pdf_bills.py). Uses jsPDF + DejaVu fonts. */
(function () {
  const A = window.A;
  const LAV = [228, 221, 243], LAV_DARK = [206, 194, 233], PINK = [249, 211, 226], WHITE = [255, 255, 255];
  const MAGENTA = [210, 38, 110], LINE = [128, 104, 176], INK = [44, 33, 92], HAND = [28, 45, 120];

  let fontsB64 = null;
  const raw = {};
  async function loadFonts() {
    if (fontsB64) return fontsB64;
    const get = async f => {
      const r = await fetch("fonts/" + f);
      if (!r.ok) throw new Error("Font missing");
      const ab = await r.arrayBuffer(), buf = new Uint8Array(ab);
      raw[f] = ab;
      let s = "";
      for (let i = 0; i < buf.length; i += 0x8000) s += String.fromCharCode.apply(null, buf.subarray(i, i + 0x8000));
      return btoa(s);
    };
    fontsB64 = { r: await get("DejaVuSans.ttf"), b: await get("DejaVuSans-Bold.ttf") };
    return fontsB64;
  }

  /* amounts: rupees with Indian grouping + paise */
  function group(intStr) {
    if (intStr.length <= 3) return intStr;
    const last3 = intStr.slice(-3), rest = intStr.slice(0, -3);
    return rest.replace(/\B(?=(\d{2})+(?!\d))/g, ",") + "," + last3;
  }
  function rsP(v) {
    const n = Math.round((Number(v) || 0) * 100) / 100;
    const [rs, p] = Math.abs(n).toFixed(2).split(".");
    return [(n < 0 ? "-" : "") + group(rs), p];
  }
  const amount = v => { const [rs, p] = rsP(v); return rs + "." + p; };
  const rate = v => { const n = Math.round(Number(v) * 100) / 100; return (Number.isInteger(n) ? String(n) : n.toFixed(2)) + "/-"; };
  const shortDate = s => s ? s.slice(8, 10) + "/" + s.slice(5, 7) + "/" + s.slice(2, 4) : "";
  const safe = t => (t || "").replace(/[^A-Za-z0-9_-]+/g, "_").replace(/^_+|_+$/g, "").slice(0, 40) || "bill";

  /* A tiny stand-in for jsPDF that draws on <canvas> pages: used for the preview before approving. */
  const PX = 5;                               // pixels per mm
  const PT = 0.3528;                          // mm per point
  let canvasFonts = null;
  async function loadCanvasFonts() {
    if (canvasFonts) return canvasFonts;
    await loadFonts();
    const r = new FontFace("BillBody", raw["DejaVuSans.ttf"], { weight: "400" });
    const b = new FontFace("BillBody", raw["DejaVuSans-Bold.ttf"], { weight: "700" });
    await Promise.all([r.load(), b.load()]);
    document.fonts.add(r); document.fonts.add(b);
    canvasFonts = true;
    return true;
  }
  function CanvasDoc(paper) {
    const W = paper === "A4" ? 210 : 148, H = paper === "A4" ? 297 : 210;
    const pages = [];
    let ctx, fam = "Body", style = "normal", size = 10, lw = 0.3;
    const st = { draw: "#000", fill: "#fff", text: "#000" };
    const rgb = (r, g, b) => `rgb(${r},${g},${b})`;
    function newPage() {
      const c = document.createElement("canvas");
      c.width = W * PX; c.height = H * PX; c.className = "billpage";
      ctx = c.getContext("2d"); ctx.fillStyle = "#fff"; ctx.fillRect(0, 0, c.width, c.height);
      pages.push(c);
    }
    function applyFont() {
      if (fam === "times") ctx.font = `italic bold ${size * PT * PX}px "Times New Roman", Georgia, serif`;
      else ctx.font = `${style === "bold" ? 700 : 400} ${size * PT * PX}px BillBody, sans-serif`;
    }
    newPage();
    return {
      pages,
      internal: { pageSize: { getWidth: () => W, getHeight: () => H } },
      addFileToVFS() {}, addFont() {},
      addPage: newPage,
      setFont(f, s2) { fam = f; style = s2; applyFont(); },
      setFontSize(n) { size = n; applyFont(); },
      setTextColor(r, g, b) { st.text = rgb(r, g, b); },
      setDrawColor(r, g, b) { st.draw = rgb(r, g, b); },
      setFillColor(r, g, b) { st.fill = rgb(r, g, b); },
      setLineWidth(n) { lw = n; },
      rect(x, y, w, h, mode) {
        if (mode.includes("F")) { ctx.fillStyle = st.fill; ctx.fillRect(x * PX, y * PX, w * PX, h * PX); }
        if (mode.includes("S") || mode.includes("D")) { ctx.strokeStyle = st.draw; ctx.lineWidth = lw * PX; ctx.strokeRect(x * PX, y * PX, w * PX, h * PX); }
      },
      roundedRect(x, y, w, h, r) {
        ctx.strokeStyle = st.draw; ctx.lineWidth = lw * PX; ctx.beginPath();
        if (ctx.roundRect) ctx.roundRect(x * PX, y * PX, w * PX, h * PX, r * PX); else ctx.rect(x * PX, y * PX, w * PX, h * PX);
        ctx.stroke();
      },
      line(x1, y1, x2, y2) {
        ctx.strokeStyle = st.draw; ctx.lineWidth = lw * PX; ctx.beginPath();
        ctx.moveTo(x1 * PX, y1 * PX); ctx.lineTo(x2 * PX, y2 * PX); ctx.stroke();
      },
      text(t, x, y, o) {
        o = o || {};
        applyFont(); ctx.fillStyle = st.text; ctx.textBaseline = o.baseline === "middle" ? "middle" : "alphabetic";
        ctx.textAlign = o.align === "center" ? "center" : (o.align === "right" ? "right" : "left");
        ctx.fillText(t, x * PX, y * PX);
      },
      getTextWidth(t) { applyFont(); return ctx.measureText(t).width / PX; },
    };
  }

  function makeDoc(paper, fonts, preview) {
    const doc = preview ? CanvasDoc(paper)
      : new window.jspdf.jsPDF({ unit: "mm", format: paper === "A4" ? "a4" : "a5", orientation: "p" });
    doc.addFileToVFS("DejaVuSans.ttf", fonts.r); doc.addFont("DejaVuSans.ttf", "Body", "normal");
    doc.addFileToVFS("DejaVuSans-Bold.ttf", fonts.b); doc.addFont("DejaVuSans-Bold.ttf", "Body", "bold");
    const small = paper !== "A4";
    const P = {
      doc, k: small ? 0.8 : 1.0, m: small ? 8 : 12,
      W: doc.internal.pageSize.getWidth(), H: doc.internal.pageSize.getHeight(),
    };
    P.epw = P.W - 2 * P.m; P.cm = P.m / 10;
    P.h = mm => mm * P.k; P.fs = s => s * P.k;
    P.font = (style, size, fam) => { doc.setFont(fam || "Body", style); doc.setFontSize(P.fs(size)); };
    P.color = c => doc.setTextColor(c[0], c[1], c[2]);
    P.rect = (x, y, w, h, fill) => {
      doc.setDrawColor(LINE[0], LINE[1], LINE[2]);
      if (fill) { doc.setFillColor(fill[0], fill[1], fill[2]); doc.rect(x, y, w, h, "FD"); } else doc.rect(x, y, w, h, "S");
    };
    /* like fpdf's cell(): text vertically centred in a box, left / centre / right aligned */
    P.cell = (x, y, w, h, txt, align) => {
      if (!txt) return;
      const yy = y + h / 2;
      if (align === "C") doc.text(txt, x + w / 2, yy, { align: "center", baseline: "middle" });
      else if (align === "R") doc.text(txt, x + w - P.cm, yy, { align: "right", baseline: "middle" });
      else doc.text(txt, x + P.cm, yy, { baseline: "middle" });
    };
    P.width = t => doc.getTextWidth(t);
    doc.setLineWidth(0.3);
    return P;
  }

  function draw(P, title, shop, bill, summary, extra, signature) {
    const doc = P.doc, x0 = P.m, w = P.epw;
    const cols = [w * 0.08, w * 0.41, w * 0.13, w * 0.155, w * 0.225];   // No. | Particulars | Qty | Rate | Amount
    const rowH = P.h(8.2), sumH = P.h(8.6);
    const shopName = shop.name || "Your Shop";

    function header(first) {
      const y0 = P.m, lw = w * 0.58, rw = w * 0.40, topH = P.h(31);
      P.rect(x0, y0, lw, topH, LAV);
      P.color(INK); P.font("bold", 8.5); P.cell(x0 + 2, y0 + 1.5, 20, P.h(4), "From :");
      P.color(HAND); P.font("bold", 17);
      let sn = shopName; while (P.width(sn) > lw - 6 && sn.length > 4) sn = sn.slice(0, -1);
      P.cell(x0 + 3, y0 + P.h(6), lw - 6, P.h(9), sn);
      P.font("normal", 8); P.color(INK);
      let yy = y0 + P.h(16);
      [shop.address, shop.phone, shop.gstin ? "GSTIN: " + shop.gstin : ""].forEach(line => {
        if (line) { P.cell(x0 + 3, yy, lw - 6, P.h(4.2), String(line).slice(0, 70)); yy += P.h(4.4); }
      });
      const rx = x0 + w - rw;
      P.color(MAGENTA); P.font("bold", 30); P.cell(rx, y0 - P.h(1), rw, P.h(12), title, "C");
      const bh = topH - P.h(12.5), by = y0 + P.h(12.5);
      P.rect(rx, by, rw, bh, PINK);
      const no = bill.no ? String(bill.no).padStart(4, "0") : "";
      [["No. :", no], ["Date :", shortDate(bill.date)]].forEach(([lab, val], i) => {
        const ry = by + P.h(1.5) + i * (bh / 2), rh = bh / 2 - P.h(3);
        P.font("bold", 10); P.color(INK); P.cell(rx + 2, ry, P.h(14), rh, lab);
        P.font("bold", 11.5); P.color(HAND); P.cell(rx + 2 + P.h(14), ry, rw - P.h(16), rh, val);
      });
      const my = y0 + topH + P.h(2.5), mh = P.h(19);
      P.rect(x0, my, w, mh);
      P.color(INK); P.font("bold", 10.5); P.cell(x0 + 2, my + P.h(3), P.h(20), P.h(6), "Bill To:");
      P.color(HAND); P.font("bold", 12.5); P.cell(x0 + 2 + P.h(20), my + P.h(3), w - P.h(24), P.h(6), bill.buyer || "");
      doc.setDrawColor(LINE[0], LINE[1], LINE[2]);
      doc.line(x0 + P.h(22), my + P.h(9.2), x0 + w - 3, my + P.h(9.2));
      const second = [];
      if (bill.phone) second.push("Ph: " + bill.phone);
      P.font("normal", 9); P.color(HAND);
      P.cell(x0 + P.h(22), my + P.h(10.5), w - P.h(26), P.h(6), second.concat(extra).join("     "));
      doc.line(x0 + 3, my + P.h(16.5), x0 + w - 3, my + P.h(16.5));
      if (!first) { P.font("normal", 8); P.color(LINE); P.cell(x0, my + mh, w, P.h(4), "(continued)", "R"); }
      return my + mh + P.h(3);
    }

    function tableHead(y) {
      const h = P.h(10);
      let xx = x0;
      P.color(INK);
      ["No.", "PARTICULARS", "Qty", "Rate", "Amount"].forEach((t, i) => {
        P.rect(xx, y, cols[i], h, PINK); P.font("bold", t === "PARTICULARS" ? 10.5 : 9.5); P.cell(xx, y, cols[i], h, t, "C"); xx += cols[i];
      });
      return y + h;
    }

    function row(y, it, no) {
      let xx = x0;
      [LAV_DARK, null, LAV_DARK, LAV_DARK, null].forEach((fill, i) => { P.rect(xx, y, cols[i], rowH, fill); xx += cols[i]; });
      if (!it) return;
      P.color(HAND); P.font("bold", 9.5);
      P.cell(x0, y, cols[0], rowH, String(no), "C");
      let size = 9.5, text = it.product || "";
      while (size > 6.5 && P.width(text) > cols[1] - 3) { size -= 0.5; P.font("bold", size); }
      while (P.width(text) > cols[1] - 3 && text.length > 3) text = text.slice(0, -2) + "…";
      P.cell(x0 + cols[0] + 1.5, y, cols[1] - 3, rowH, text);
      P.font("bold", 9.5);
      let cx = x0 + cols[0] + cols[1];
      P.cell(cx, y, cols[2] - 1.5, rowH, A.qty(it.qty), "R"); cx += cols[2];
      P.cell(cx, y, cols[3] - 1.5, rowH, rate(it.rate), "R"); cx += cols[3];
      P.cell(cx, y, cols[4] - 1.5, rowH, amount(it.amount), "R");
    }

    const lw = cols[0] + cols[1] + cols[2];
    function summaryRow(y, label, value, strong, left) {
      const lx = x0 + lw, ax = lx + cols[3];
      P.rect(x0, y, lw, sumH);
      P.rect(lx, y, cols[3], sumH, PINK);
      P.rect(ax, y, cols[4], sumH, strong ? PINK : null);
      if (left === "Thank you") { P.color(INK); P.font("bolditalic", 14, "times"); P.cell(x0 + 3, y, lw, sumH, left); }
      else if (left) { P.color(HAND); P.font("normal", 7.5); P.cell(x0 + 1.5, y, lw - 3, sumH, left); }
      P.color(INK); P.font("bold", label.length > 9 ? 6.6 : label.length > 6 ? 7.8 : 9.5); P.cell(lx, y, cols[3], sumH, label, "C");
      P.color(HAND); P.font("bold", strong ? 11 : 10);
      P.cell(ax, y, cols[4] - 1.5, sumH, amount(value), "R");
      return y + sumH;
    }

    /* installments received, written in the empty boxes beside the totals */
    function paymentLines(max) {
      const pays = bill.payments || [];
      if (!pays.length || max <= 0) return [];
      P.font("normal", 7.5);
      const width = lw - 4, parts = pays.map(p => `${shortDate(p.date)} Rs. ${rsP(p.amount)[0]}`);
      const lines = []; let cur = "Received: ";
      parts.forEach((part, i) => {
        const piece = part + (i < parts.length - 1 ? " · " : "");
        if (P.width(cur + piece) > width && cur.trim() !== "Received:") { lines.push(cur.replace(/[ ·]+$/, "")); cur = ""; }
        cur += piece;
      });
      if (cur) lines.push(cur.replace(/[ ·]+$/, ""));
      if (lines.length > max) { lines.length = max; lines[max - 1] = lines[max - 1].slice(0, -12) + " … (more)"; }
      return lines;
    }

    /* PAID / PARTLY PAID / PENDING stamp, bottom left */
    function stamp(y) {
      let text = "PENDING", col = [192, 57, 43];
      if (bill.total > 0 && bill.paid >= bill.total) { text = "PAID"; col = [22, 128, 61]; }
      else if (bill.paid > 0) { text = "PARTLY PAID"; col = [194, 110, 0]; }
      P.font("bold", 11);
      const sw = P.width(text) + P.h(8), sh = P.h(8.5);
      doc.setDrawColor(col[0], col[1], col[2]); doc.setLineWidth(0.6);
      doc.roundedRect(x0, y, sw, sh, 1.5, 1.5, "S");
      doc.setLineWidth(0.3);
      P.color(col); P.cell(x0, y, sw, sh, text, "C");
    }

    function footer(page) {
      const h = P.h(9), y = P.H - P.m - h;
      P.rect(x0, y, w, h, PINK);
      P.color(INK); P.font("normal", 8);
      P.cell(x0 + 3, y, w * 0.72, h, (shop.footer || "").toUpperCase().slice(0, 90));
      P.font("bold", 9); P.cell(x0 + 3 + w * 0.72, y, w * 0.28 - 6, h, "E. & O. E.", "R");
      const d = new Date(), pad = n => String(n).padStart(2, "0");
      P.font("normal", 6.5); P.color(LINE);
      P.cell(x0, y + h + 0.5, w, P.h(3.5), `Printed ${pad(d.getDate())}-${pad(d.getMonth() + 1)}-${d.getFullYear()} ` +
        `${pad(d.getHours())}:${pad(d.getMinutes())}  •  page ${page}`, "R");
    }

    const items = bill.items || [];
    const sigH = signature ? P.h(12) : 0, summaryH = summary.length * sumH + P.h(2);
    let idx = 0, page = 0;
    for (;;) {
      if (page > 0) doc.addPage();
      page++;
      let y = tableHead(header(page === 1));
      const footY = P.H - P.m - P.h(9) - P.h(4);
      const fit = Math.max(1, Math.floor((footY - y - summaryH - sigH) / rowH));
      const last = items.length - idx <= fit;
      const nRows = last ? fit : Math.max(1, Math.floor((footY - y) / rowH));
      for (let r = 0; r < nRows; r++) { if (idx < items.length) { row(y, items[idx], idx + 1); idx++; } else row(y, null); y += rowH; }
      if (last) {
        const lefts = ["Thank you"].concat(paymentLines(summary.length - 1));
        summary.forEach(([label, value, strong], i) => { y = summaryRow(y, label, value, strong, lefts[i] || ""); });
        if (signature) { stamp(y + P.h(2.5)); P.color(INK); P.font("normal", 8.5); P.cell(x0, y + P.h(5), w, P.h(5), "For " + shopName, "R"); }
        footer(page);
        break;
      }
      footer(page);
    }
  }

  /* the bill PDF: items, total, paid (installments listed), balance, older dues, PAID / PENDING stamp.
     Returns { blob, name }. */
  A.makeBillPdf = async function (b, preview) {
    if (!preview && !window.jspdf) throw new Error("PDF maker not loaded – open the app once on the shop Wi-Fi.");
    const fonts = await loadFonts();
    if (preview) await loadCanvasFonts();
    const shop = A.shop || {};
    const P = makeDoc(shop.paper || "A5", fonts, preview);
    const no = b.no ? String(b.no).padStart(4, "0") : "new";
    const balance = Math.max(0, A.round2(b.total - b.paid));
    const prev = A.round2(A.buyerBills(b.customer_id).filter(x => x.key !== b.key).reduce((s, x) => s + x.pending, 0));
    // PAID BEFORE + PAID NOW when money came in on more than one day (NOW = latest payment date)
    let paidRows = [["PAID", b.paid, false]];
    const pays = (b.payments || []).filter(p => p.date);
    if (pays.length) {
      const last = pays.map(p => p.date).sort().pop();
      const now = A.round2(pays.filter(p => p.date === last).reduce((s, p) => s + Number(p.amount), 0));
      const before = A.round2(b.paid - now);
      if (now > 0 && before > 0) paidRows = [["PAID BEFORE", before, false], ["PAID NOW", now, false]];
    }
    const summary = [["TOTAL", b.total, true]].concat(paidRows, [["BALANCE", balance, true]]);
    if (prev > 0) summary.push(["PREV. BAL.", prev, false], ["NET DUE", A.round2(balance + prev), true]);
    const extra = [];
    if (b.challan) extra.push("Challan No: " + b.challan);
    if (b.dispatch) extra.push("Dispatched: " + A.fmtDate(b.dispatch));
    draw(P, "BILL", shop, b, summary, extra, true);
    const d = new Date(), pad = n => String(n).padStart(2, "0");
    const stampTxt = `${d.getFullYear()}${pad(d.getMonth() + 1)}${pad(d.getDate())}_${pad(d.getHours())}${pad(d.getMinutes())}`;
    const name = `Bill_${no}_${safe(b.buyer)}_${stampTxt}.pdf`;
    if (preview) return { pages: P.doc.pages, name };
    return { blob: P.doc.output("blob"), name };
  };
})();
