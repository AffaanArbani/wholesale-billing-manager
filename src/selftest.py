"""
amenaExim - automated end-to-end self-test.

    amenaExim.exe --selftest <folder>      (or: python main.py --selftest <folder>)

Drives the real user interface using a separate test database inside
<folder>\\data - your real data is never touched. Run it twice: the first run
(phase A) creates data and closes the app; the second run (phase B) re-opens
it, verifies everything persisted, and tests upgrading a v1.1 backup.
Results are written to <folder>\\selftest_report_A.txt / _B.txt with screenshots.
"""
import importlib
import json
import sqlite3
import time
import traceback
from collections import deque
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

from core import config
from ui import widgets


class Runner:
    def __init__(self, app, outdir):
        self.app = app
        self.out = Path(outdir)
        self.shots = self.out / "screens"
        self.shots.mkdir(parents=True, exist_ok=True)
        self.files = self.out / "files"
        self.files.mkdir(parents=True, exist_ok=True)
        self.results = []
        self.dialogs = []
        self.opened = []
        self.responses = deque()
        widgets.DIALOG_HOOK = self._dialog_hook
        self._patch_open_path()
        self.phase = "B" if (self.out / "phaseA.json").exists() else "A"

    # -- infrastructure --------------------------------------------------------
    def _patch_open_path(self):
        import importlib
        fake = lambda p: (self.opened.append(Path(p)), True)[1]  # noqa: E731
        for mod in ("widgets", "bill_actions", "sales", "bills_view", "export_backup_view",
                    "customer_search"):
            try:
                m = importlib.import_module(f"ui.{mod}")
                if hasattr(m, "open_path"):
                    m.open_path = fake
            except Exception:
                pass

    def _dialog_hook(self, kind, title, message, buttons):
        self.dialogs.append((kind, title, message))
        if self.responses:
            return self.responses.popleft()
        return buttons[-1][1]          # default: the main (right-most) button

    def pump(self, secs=0.25):
        end = time.time() + secs
        while time.time() < end:
            self.app.update()
            time.sleep(0.02)

    def check(self, num, name, cond, detail=""):
        self.results.append((num, name, bool(cond), detail))

    def shot(self, name, win=None):
        self.pump(0.7)
        try:
            from PIL import ImageGrab
            a = win or self.app
            x, y = a.winfo_rootx(), a.winfo_rooty()
            w, h = a.winfo_width(), a.winfo_height()
            ImageGrab.grab(bbox=(x, y, x + w, y + h)).save(self.shots / f"{name}.png")
        except Exception as exc:  # screenshots are best-effort
            self.results.append(("-", f"screenshot {name}", True, f"skipped: {exc}"))

    def run(self):
        try:
            self.app.geometry("1320x820+10+10")
            self.app.state("normal")
            self.pump(1.0)
            (self.phase_a if self.phase == "A" else self.phase_b)()
        except Exception:
            self.results.append(("!", "UNEXPECTED ERROR", False, traceback.format_exc()))
        finally:
            self.write_report()
            widgets.DIALOG_HOOK = None
            self.app.exit_app()

    def write_report(self):
        passed = sum(1 for r in self.results if r[2])
        failed = [r for r in self.results if not r[2]]
        lines = [f"amenaExim {config.APP_VERSION} self-test - phase {self.phase}",
                 f"Data folder: {config.get_data_dir()}",
                 f"Result: {passed} passed, {len(failed)} failed", ""]
        for num, name, ok, detail in self.results:
            lines.append(f"[{'PASS' if ok else 'FAIL'}] {num:>3} {name}" + (f"  ({detail})" if detail else ""))
        (self.out / f"selftest_report_{self.phase}.txt").write_text("\n".join(lines), encoding="utf-8")

    # -- helpers ---------------------------------------------------------------
    def make_test_files(self):
        """A small PDF and PNG to use as 'challan' attachments."""
        from fpdf import FPDF
        from PIL import Image
        pdf = FPDF()
        pdf.add_page()
        pdf.set_font("helvetica", size=14)
        pdf.cell(0, 10, "Delivery Challan CH-101 (test)")
        p1 = self.files / "challan_CH101.pdf"
        pdf.output(str(p1))
        p2 = self.files / "challan_photo.png"
        Image.new("RGB", (320, 200), (200, 220, 240)).save(p2)
        p3 = self.files / "notes.txt"
        p3.write_text("not allowed")
        return p1, p2, p3

    def new_bill(self, phone, name, items, d=None, party="", paid="", delivery="Not Delivered",
                 challan="", dispatch="", files=(), responses=()):
        sv = self.app.views["sales"]
        self.app.show("sales")
        sv.clear_all()
        sv.f_phone.set(phone)
        sv.f_name.set(name)
        sv.f_date.set(d.strftime("%d-%m-%Y") if d else date.today().strftime("%d-%m-%Y"))
        sv.lookup_customer()
        for prod, qty, price in items:
            sv.add_item(prod, price, qty)
        sv.f_paid.set(str(paid))
        sv.seg_deliv.set(delivery)
        sv.f_challan.set(challan)
        sv.f_dispatch.set(dispatch.strftime("%d-%m-%Y") if dispatch else "")
        if files:
            sv.choose_files([str(f) for f in files])
        self.responses.extend(responses)
        res = sv.save()
        self.pump(0.15)
        return res

    # -- phase A ----------------------------------------------------------------
    def phase_a(self):
        app, db = self.app, self.app.db
        today = date.today()
        pdf_file, png_file, txt_file = self.make_test_files()

        self.check(1, "Application launches and shows login screen", app.login is not None)
        self.shot("01_login")
        ok = app.login.attempt_login("admin", "wrongpass")
        self.pump()
        err = app.login.err.cget("text")
        self.check(2, "Incorrect credentials rejected", (not ok) and "Incorrect" in err, err.strip())
        app.login.attempt_login("admin", config.LOGIN_PASSWORD)
        self.pump(0.6)
        self.check(3, "Correct credentials open the dashboard",
                   app.shell is not None and app.current == "dashboard")
        self.check(3, "All 7 menu screens exist",
                   set(app.views) == {"dashboard", "sales", "bills", "search", "reports", "phone", "data"})
        self.shot("02_dashboard_empty")

        # --- bills ---
        r1 = self.new_bill("98765 43210", "Sarah Traders",
                           [("Basmati Rice 25kg", 2, 1800), ("Toor Dal 30kg", 1, 3600)],
                           d=today - timedelta(days=3), paid="7200", delivery="Delivered")
        self.check(4, "Bill 1 saved for new buyer (Self, fully paid)",
                   r1 and r1["customer_created"] and r1["total"] == Decimal("7200.00"),
                   f"bill {r1 and r1['bill_no']}")
        b1 = db.get_bill(r1["bill_id"])
        self.check(4, "Bill 1 status Paid, 2 items",
                   b1["status"] == "Paid" and b1["item_count"] == 2)

        r2 = self.new_bill("9876543210", "Sarah Traders",
                           [("Sugar 50kg", 4, 2100.5), ("Wheat Atta 10kg", 10, 420)],
                           d=today - timedelta(days=5), paid="5000",
                           delivery="Dispatched", challan="CH-101", dispatch=today - timedelta(days=4),
                           files=(pdf_file, png_file))
        b2 = db.get_bill(r2["bill_id"]) if r2 else None
        self.check(5, "Bill 2: partial payment, challan + 2 files",
                   b2 and b2["status"] == "Partial"
                   and b2["challan_no"] == "CH-101" and b2["attach_count"] == 2
                   and abs(b2["pending"] - (4 * 2100.5 + 4200 - 5000)) < 0.001,
                   f"pending {b2 and b2['pending']}")
        sv = app.views["sales"]
        self.check(5, "Form keeps buyer, clears items / payment after save",
                   sv.f_phone.get() == "9876543210" and sv.f_name.get() == "Sarah Traders"
                   and not sv.items and sv.f_paid.get() == ""
                   and not sv.files)
        self.shot("03_new_bill_saved")

        r3 = self.new_bill("9876543210", "Sarah Traders", [("Mustard Oil 15L", 3, 2400)],
                           d=today - timedelta(days=40))
        r4 = self.new_bill("91234 56780", "Ravi Kumar", [("Chana 30kg", 2, 2700), ("Rice 10kg", 5, 600)],
                           d=today - timedelta(days=20))
        r5 = self.new_bill("", "Ramesh Kirana", [("Poha 25kg", 1, 1500)],
                           d=today - timedelta(days=1))
        self.check(6, "Bill saved WITHOUT a phone number", r5 and r5["customer_created"]
                   and db.get_customer(r5["customer_id"])["phone_number"] is None)
        self.check(6, "Unpaid (udhaar) bills saved", all([r3, r4, r5]))
        b3 = db.get_bill(r3["bill_id"])
        self.check(6, "Pending days counted from bill date (40)",
                   b3["status"] == "Pending" and b3["pending_days"] == 40, str(b3["pending_days"]))

        # --- validation ---
        n_before = db.stats()["bills"]
        bad = [
            ("bad phone", dict(phone="12ab", name="X", items=[("A", 1, 10)])),
            ("future date", dict(phone="9000000001", name="X", items=[("A", 1, 10)],
                                 d=today + timedelta(days=2))),
            ("paid more than total", dict(phone="9000000001", name="X", items=[("A", 1, 10)],
                                          paid="50")),
            ("dispatch before bill date", dict(phone="9000000001", name="X", items=[("A", 1, 10)],
                                               dispatch=today - timedelta(days=9),
                                               d=today - timedelta(days=2))),
        ]
        for label, kw in bad:
            res = self.new_bill(**kw)
            self.check(7, f"Invalid input rejected: {label}", res is None)
        sv.clear_all()
        sv.choose_files([str(txt_file)])
        self.check(7, "Non PDF/image file refused as attachment", len(sv.files) == 0)
        sv.choose_files([str(pdf_file)] * 1 + [str(png_file)])
        extra = []
        for i in range(5):
            p = self.files / f"extra_{i}.png"
            p.write_bytes(png_file.read_bytes())
            extra.append(str(p))
        sv.choose_files(extra)
        self.check(7, "No more than 5 files per bill", len(sv.files) == 5, str(len(sv.files)))
        sv.clear_all()
        self.check(7, "Nothing saved by invalid attempts", db.stats()["bills"] == n_before)

        r6 = self.new_bill("9876543210", "Sarah T.", [("Salt 1kg", 50, 18)], responses=["keep"])
        self.check(8, "Different name for existing phone -> kept existing, no duplicate buyer",
                   r6 and not r6["customer_created"]
                   and db.get_customer(r6["customer_id"])["customer_name"] == "Sarah Traders")

        # --- ledger ---
        app.show("bills")
        bv = app.views["bills"]
        self.pump(0.3)
        bv.set_filters(status="All", delivery="All", text="", sort="Newest first")
        allb = db.list_bills()
        t = db.totals_of(allb)
        self.check(9, "Ledger shows every bill", len(bv.bills) == len(allb) == 6, str(len(bv.bills)))
        self.check(9, "Totals bar = sum of bills (sales / collected / pending)",
                   abs(bv.shown_totals["total"] - t["total"]) < 0.01
                   and abs(bv.shown_totals["paid"] - 12200) < 0.01
                   and abs(bv.shown_totals["total"] - bv.shown_totals["paid"] - bv.shown_totals["pending"]) < 0.01,
                   f"{bv.shown_totals}")
        bv.set_filters(status="Pending")
        self.check(10, "Filter Pending", len(bv.bills) == 4 and all(b["status"] == "Pending" for b in bv.bills),
                   str(len(bv.bills)))
        bv.set_filters(status="Partial")
        self.check(10, "Filter Partial", len(bv.bills) == 1 and bv.bills[0]["bill_id"] == r2["bill_id"])
        bv.set_filters(status="Paid")
        self.check(10, "Filter Paid", len(bv.bills) == 1 and bv.bills[0]["bill_id"] == r1["bill_id"])
        bv.set_filters(status="All", delivery="Dispatched")
        self.check(10, "Filter delivery Dispatched", len(bv.bills) == 1)
        bv.set_filters(delivery="All", text="mustard")
        self.check(10, "Search by item name", len(bv.bills) == 1 and bv.bills[0]["bill_id"] == r3["bill_id"])
        bv.set_filters(text="ramesh")
        self.check(10, "Search a buyer without phone", len(bv.bills) == 1)
        bv.set_filters(text="CH-101")
        self.check(10, "Search by challan number", len(bv.bills) == 1)
        bv.set_filters(text="", sort="Oldest pending first")
        self.check(11, "Sort: oldest pending first", bv.bills[0]["bill_id"] == r3["bill_id"])
        tags = {iid: bv.panel.table.tree.item(iid, "tags") for iid in bv.panel.table.tree.get_children()}
        self.check(11, "Row older than 30 days highlighted red, older than 15 days yellow",
                   "alert" in tags[str(r3["bill_id"])] and "warn" in tags[str(r4["bill_id"])]
                   and "alert" not in tags[str(r5["bill_id"])] and "warn" not in tags[str(r5["bill_id"])])
        bv.period.set_range(today - timedelta(days=6), today)
        self.check(12, "From / To date filter with live totals",
                   len(bv.bills) == 4 and abs(bv.shown_totals["total"] - sum(
                       b["total"] for b in db.list_bills(start=today - timedelta(days=6), end=today))) < 0.01,
                   f"{len(bv.bills)} bills, total {bv.shown_totals['total']}")
        bv.period.set_mode("All Time")
        bv.set_filters(sort="Newest first")
        self.shot("04_bills_ledger")

        # --- payments ---
        bv.panel.table.select_id(r3["bill_id"])
        pid = bv.panel.pay_selected(amount="3000", payment_date=today.strftime("%d-%m-%Y"), note="cash")
        b3 = db.get_bill(r3["bill_id"])
        self.check(13, "Follow-up payment recorded against existing bill (no duplicate bill)",
                   pid and b3["status"] == "Partial" and b3["paid"] == 3000
                   and db.stats()["bills"] == 6 and len(db.get_payments(r3["bill_id"])) == 1)
        bad = bv.panel.pay_selected(amount="999999")
        self.check(13, "Payment larger than pending rejected", bad is None
                   and db.get_bill(r3["bill_id"])["paid"] == 3000)
        bv.panel.pay_selected(amount=str(b3["pending"]))
        self.check(13, "Paying the rest makes the bill Paid", db.get_bill(r3["bill_id"])["status"] == "Paid")

        # --- bill window: edit ---
        from ui.bill_actions import BillWindow, PaymentDialog
        win = BillWindow(app, app, r2["bill_id"])
        win.present(modal=False)
        self.pump(0.6)
        self.shot("05_bill_window", win)
        win.items_table.tree.selection_set(win.items_table.tree.get_children()[1])
        win.edit_item()
        win.i_qty.set("12")
        win.add_item()
        win.add_item("Rice Bran Oil 5L", 2, 850)
        win.items_table.tree.selection_set(win.items_table.tree.get_children()[0])
        win.delete_item(confirmed=True)
        win.seg_deliv.set("Delivered")
        win.f_note.set("Deliver to back gate")
        win._mark_dirty()
        res = win.save()
        b2 = db.get_bill(r2["bill_id"])
        items = db.get_bill_items(r2["bill_id"])
        self.check(14, "Edit bill: change qty, add item, delete item, delivery, note",
                   res is not None and len(items) == 2
                   and abs(b2["total"] - (12 * 420 + 2 * 850)) < 0.01
                   and b2["delivery_status"] == "Delivered" and b2["notes"] == "Deliver to back gate",
                   f"total {b2['total']}")
        self.check(14, "Deleted item copied to Recycle Bin",
                   any(d["kind"] == "item" and "Sugar" in d["summary"] for d in db.list_deleted()))
        win.items_table.tree.selection_set(win.items_table.tree.get_children()[1])
        win.delete_item(confirmed=True)
        win.items_table.tree.selection_set(win.items_table.tree.get_children()[0])
        win.edit_item()
        win.i_qty.set("1")
        win.add_item()
        res = win.save()
        self.check(15, "Edit that makes total less than paid is refused", res is None
                   and abs(db.get_bill(r2["bill_id"])["total"] - (12 * 420 + 2 * 850)) < 0.01)
        win.load()
        pd = PaymentDialog(win, app, db.get_bill(r2["bill_id"]))
        pd.present(modal=False)
        self.pump(0.5)
        self.shot("06_payment_dialog", pd)
        pd.f_amount.set("500")
        pid2 = pd.save()
        self.check(16, "Payment dialog saves a payment", pid2 and db.get_bill(r2["bill_id"])["paid"] == 5500)
        win._refresh_money()
        win.pay_table.tree.selection_set(win.pay_table.tree.get_children()[-1])
        win.delete_payment(confirmed=True)
        self.check(16, "Delete payment (goes to Recycle Bin)", db.get_bill(r2["bill_id"])["paid"] == 5000
                   and any(d["kind"] == "payment" for d in db.list_deleted()))

        # --- PDFs ---
        ok_pdf = lambda p: p and Path(p).is_file() and Path(p).read_bytes()[:5] == b"%PDF-" \
            and Path(p).stat().st_size > 2000  # noqa: E731
        n_open = len(self.opened)
        none = win.final_pdf(approve=False)
        self.check(17, "Generate Bill opens a preview; Discard saves nothing",
                   none is None and len(self.opened) == n_open + 1 and not db.list_bill_docs(r2["bill_id"]))
        doc1 = win.final_pdf(approve=True)
        docs = db.list_bill_docs(r2["bill_id"])
        self.check(17, "Approve & Save keeps the bill with the bill (Saved Bills)",
                   doc1 and len(docs) == 1 and len(win.docs_panel.docs) == 1)
        viewed = win.docs_panel.view_selected()
        self.check(17, "Saved bill opens (View / Print)", ok_pdf(viewed) and Path(viewed) in self.opened,
                   str(viewed))
        self.check(17, "Saved bill does not count as a challan file",
                   db.get_bill(r2["bill_id"])["attach_count"] == len(db.list_attachments(r2["bill_id"])))
        app.show("sales")

        # --- attachments ---
        ap = win.att_panel
        ap.table.tree.selection_set(ap.table.tree.get_children()[0])
        opened = ap.open_selected()
        self.check(18, "Attached challan opens (exact copy of the file)",
                   opened and Path(opened).read_bytes() == pdf_file.read_bytes())
        ap.add_files([str(png_file)])
        self.check(18, "Add file to a saved bill", db.get_bill(r2["bill_id"])["attach_count"] == 3)
        ap.table.tree.selection_set(ap.table.tree.get_children()[-1])
        ap.remove_selected(confirmed=True)
        self.check(18, "Remove file (to Recycle Bin)", db.get_bill(r2["bill_id"])["attach_count"] == 2)
        win.close(force=True)
        self.pump(0.2)

        # --- delete bill + recycle bin ---
        app.show("bills")
        bv.panel.table.select_id(r4["bill_id"])
        deleted = bv.panel.delete_selected(confirmed=True)
        self.check(19, "Delete bill after confirmation", deleted and db.get_bill(r4["bill_id"]) is None
                   and len(bv.bills) == 5)
        n_conf = len(self.dialogs)
        self.responses.append(False)     # user clicks Cancel
        bv.panel.table.select_id(r5["bill_id"])
        kept = not bv.panel.delete_selected()
        self.check(19, "'Are you sure?' popup shown; Cancel keeps the bill",
                   kept and db.get_bill(r5["bill_id"]) is not None
                   and any("Are you sure" in d[2] for d in self.dialogs[n_conf:]))
        app.show("data")
        ev = app.views["data"]
        self.pump(0.3)
        self.shot("07_export_backup")
        grp = next(d for d in db.list_deleted() if d["kind"] == "bill")
        msg = ev.restore_deleted(grp["group_id"], confirmed=True)
        rb = [b for b in db.list_bills() if b["customer_name"] == "Ravi Kumar" and b["total"] == 8400]
        self.check(20, "Deleted bill restored from Recycle Bin with its items",
                   msg and len(rb) == 1 and rb[0]["item_count"] == 2, str(msg))
        r4_id = rb[0]["bill_id"] if rb else None
        grp = next(d for d in db.list_deleted() if d["kind"] == "attachment")
        ev.restore_deleted(grp["group_id"], confirmed=True)
        self.check(20, "Removed file restored", db.get_bill(r2["bill_id"])["attach_count"] == 3)

        # --- customer history (dual search) ---
        app.show("search")
        cs = app.views["search"]
        found = cs.search(phone="98765-43210", name="")
        sarah = db.get_customer_by_phone("9876543210")
        sb = db.list_bills(customer_id=sarah["customer_id"])
        st = db.totals_of(sb)
        self.check(21, "Search buyer by phone shows all her bills",
                   cs.state == "customer" and len(cs.shown["bills"]) == 4)
        self.check(21, "Combined total and pending balance for the buyer",
                   abs(cs.shown["totals"]["total"] - st["total"]) < 0.01
                   and abs(cs.shown["totals"]["pending"] - st["pending"]) < 0.01,
                   f"total {st['total']}, pending {st['pending']}")
        self.shot("08_history_buyer")
        r7 = self.new_bill("", "ramesh kirana", [("Sugar 1kg", 10, 45)], d=today)
        self.check(22, "No phone: same name goes to the same buyer",
                   r7 and r7["customer_id"] == r5["customer_id"] and not r7["customer_created"])
        app.show("search")
        found = cs.search(phone="", name="Ramesh")
        self.check(22, "History of a buyer without phone shows both bills",
                   cs.state == "customer" and len(cs.shown["bills"]) == 2
                   and "No phone" in cs.lbl_phone.cget("text"))
        cs.set_view("Items")
        self.shot("09_history_no_phone")
        upd = cs.rename_customer(name="Ramesh Kirana", phone="90000 11111")
        self.check(22, "Phone added later - same buyer, history kept",
                   upd and db.get_customer_by_phone("9000011111")["customer_id"] == r5["customer_id"]
                   and len(db.list_bills(customer_id=r5["customer_id"])) == 2)
        cs.set_view("Bills")
        cs.search(phone="", name="Sarah")
        hits = [m for m in cs.matches if m["kind"] == "buyer"]
        if cs.state == "matches":
            cs.show_entity(hits[0], from_matches=True)
        cs.set_view("Items")
        before = len(cs.hist_items)
        tgt = next(h for h in cs.hist_items if h["product_name"] == "Rice Bran Oil 5L")
        cs.items.select_id(tgt["sale_id"])
        cs.delete_item(confirmed=True)
        self.check(23, "Delete a single item from history (order cancelled)",
                   len(cs.hist_items) == before - 1
                   and any("Rice Bran" in d["summary"] for d in db.list_deleted()))
        found = cs.search(phone="", name="nobody-xyz")
        self.check(23, "No match message", not found and cs.state == "message")

        # --- charts ---
        app.show("reports")
        rv = app.views["reports"]
        self.pump(0.4)
        series = rv.series
        start = series[0]["start"]
        exp_sales = sum(b["total"] for b in db.list_bills(start=start, end=today))
        exp_coll = db.conn.execute("SELECT COALESCE(SUM(amount),0) FROM payments WHERE payment_date >= ?",
                                   (start.strftime("%Y-%m-%d"),)).fetchone()[0]
        self.check(24, "Weekly chart: sales and collected add up",
                   abs(sum(d["sales"] for d in series) - exp_sales) < 0.01
                   and abs(sum(d["collected"] for d in series) - exp_coll) < 0.01,
                   f"sales {exp_sales}, collected {exp_coll}")
        self.shot("10_charts_weekly")
        rv.seg.set("Monthly")
        rv.seg.restyle()
        rv.refresh()
        self.check(24, "Monthly chart", len(rv.series) == 12 and rv.series[-1]["end"] >= today)
        self.shot("11_charts_monthly")

        # --- dashboard ---
        app.show("dashboard")
        dv = app.views["dashboard"]
        dv.filter.set_mode("All Time")
        s = db.stats()
        self.check(25, "Dashboard cards match database (customers, sales, collected, pending)",
                   dv.c_customers.value.cget("text") == f"{s['customers']:,}"
                   and dv.c_amount.value.cget("text").endswith(f"{s['total']:,.2f}".split(".")[1])
                   and Decimal(dv.c_pending.value.cget("text").replace(config.CURRENCY_SYMBOL, "")
                               .replace(",", "").strip()) == Decimal(str(s["pending"])).quantize(Decimal("0.01")),
                   f"{s}")
        self.shot("12_dashboard")

        # --- exports ---
        app.show("data")
        xpath = self.files / "full_export.xlsx"
        res = ev.export_excel(path=str(xpath))
        self.check(26, "Full Excel export", res and xpath.is_file())
        self.inspect_excel(xpath)
        app.show("bills")
        bv.set_filters(status="All", text="")
        bx = bv.export("xlsx", path=str(self.files / "bills_filtered.xlsx"))
        bc = bv.export("csv", path=str(self.files / "bills_filtered.csv"))
        csv_lines = Path(bc).read_text(encoding="utf-8-sig").strip().splitlines() if bc else []
        self.check(27, "Filtered bills export to .xlsx and .csv",
                   bx and Path(bx).is_file() and len(csv_lines) == len(bv.bills) + 1,
                   f"{len(csv_lines)} csv lines")
        bv.set_filters(status="Pending")
        bc2 = bv.export("csv", path=str(self.files / "bills_pending.csv"))
        n2 = len(Path(bc2).read_text(encoding="utf-8-sig").strip().splitlines()) - 1
        self.check(27, "Export uses the current filter", n2 == len(bv.bills) == len(db.list_bills(status="Pending")))
        bv.set_filters(status="All")

        # --- shop details ---
        app.show("data")
        ok = ev.save_settings({"shop_name": "Aamena Exim", "shop_address": "Test Market, Mumbai",
                               "shop_phone": "98200 00000", "shop_gstin": "", "bill_footer": "Thank you!",
                               "bill_paper": "A5"})
        self.check(28, "Shop details saved", ok and db.get_settings()["bill_paper"] == "A5")
        final2 = importlib.import_module("ui.bill_actions").make_bill_pdf(app, r1["bill_id"])
        self.check(28, "Bill on A5 paper", ok_pdf(final2))
        ev.save_settings({"bill_paper": "A4", "shop_name": "Aamena Exim"})

        # --- backup / restore ---
        bpath = self.files / "backup_test.db"
        res = ev.backup_db(path=str(bpath))
        self.check(29, "Manual backup created and valid", res and bpath.is_file())
        snap = db.stats()
        extra = self.new_bill("9000000009", "Temp Buyer", [("Temp", 1, 100)])
        self.check(29, "Extra bill added after backup", extra and db.stats()["bills"] == snap["bills"] + 1)
        app.show("data")
        res = ev.restore_db(path=str(bpath), confirmed=True)
        self.check(30, "Restore brings data back to the backup",
                   res and db.stats()["bills"] == snap["bills"]
                   and db.get_bill(r2["bill_id"])["attach_count"] == 3)
        bad = self.files / "not_a_db.db"
        bad.write_text("hello")
        res = ev.restore_db(path=str(bad), confirmed=True)
        self.check(30, "Invalid backup refused", res is None and db.stats()["bills"] == snap["bills"])
        from core.backup import auto_backup
        for _ in range(17):
            auto_backup(db, "Test", force=True)
            time.sleep(1.05)
        autos = list(config.get_auto_backup_dir().glob(f"{config.APP_NAME}_Auto_*.db"))
        self.check(31, "Automatic backups kept to the newest 15", len(autos) == config.AUTO_BACKUPS_TO_KEEP,
                   str(len(autos)))

        # --- phone sync built into the app ---
        self.phone_sync_check()

        # remember for phase B
        s = db.stats()
        expect = {"stats": s, "r2": r2["bill_id"], "attach": db.get_bill(r2["bill_id"])["attach_count"],
                  "pdf_bytes": len(pdf_file.read_bytes())}
        (self.out / "phaseA.json").write_text(json.dumps(expect, default=str), encoding="utf-8")
        self.check(32, "Phase A finished - application will close now", True)

    def phone_sync_check(self):
        import json as _j
        import ssl
        import urllib.request
        from sync import certs
        app, db = self.app, self.app.db
        ok = app.phone.start()
        self.check(36, "Phone sync starts inside amenaExim (no separate program)", ok and app.phone.running,
                   app.phone.error)
        if not ok:
            return
        app.show("phone")
        self.pump(0.6)
        self.check(36, "Phone App page shows ON and the setup address",
                   "ON" in app.views["phone"].st_title.cget("text")
                   and app.views["phone"].setup_url.cget("text").startswith("http://"))
        self.shot("14_phone_page")
        ctx = ssl.create_default_context(cafile=str(certs.cert_dir() / "amenaExim_CA.crt"))
        op = urllib.request.build_opener(urllib.request.ProxyHandler({}), urllib.request.HTTPSHandler(context=ctx))
        base = "https://127.0.0.1:8765"
        try:
            req = urllib.request.Request(base + "/api/login", method="POST", data=_j.dumps(
                {"username": "admin", "password": config.LOGIN_PASSWORD, "device": "selftest"}).encode())
            tok = _j.loads(op.open(req, timeout=15).read())["token"]
            before = db.stats()["bills"]
            body = {"ops": [{"op_id": f"st-phone-{time.time()}", "kind": "create_bill", "data": {
                "client_id": f"st-{time.time()}", "name": "Phone Buyer", "phone": "",
                "date": date.today().isoformat(), "items": [["Phone item", 3, 70]], "paid": 0}}]}
            req = urllib.request.Request(base + "/api/sync", method="POST", data=_j.dumps(body).encode(),
                                         headers={"Authorization": "Bearer " + tok})
            res = _j.loads(op.open(req, timeout=20).read())["results"][0]
            self.check(37, "Bill sent from the phone is saved by the laptop app", res["status"] == "ok", str(res))
            app.show("bills")
            self.pump(3.0)                       # the 2-second poll refreshes the screen
            shown = [b for b in app.views["bills"].bills if b["customer_name"] == "Phone Buyer"]
            self.check(37, "Laptop screen refreshes by itself after a phone sync",
                       db.stats()["bills"] == before + 1 and len(shown) == 1)
            app.show("phone")
            self.pump(2.5)
            self.check(37, "Phone activity listed on the Phone App page",
                       "Phone Buyer" in app.views["phone"].log_box.get("1.0", "end"))
        except Exception as exc:          # noqa: BLE001
            self.check(37, "Phone sync round trip", False, repr(exc))
        app.views["phone"].toggle()            # turn off
        self.check(38, "Phone sync can be turned off", not app.phone.running
                   and db.get_settings()["phone_sync"] == "off")
        db.save_settings({"phone_sync": "on"})

    def inspect_excel(self, path):
        from openpyxl import load_workbook
        wb = load_workbook(path)
        ws = wb["Sales History"]
        heads = [c.value for c in ws[1]]
        n_items = ws.max_row - 1
        db = self.app.db
        self.check(26, "Excel: item sheet columns incl. buyer, delivery, challan",
                   heads[:5] == ["Bill No.", "Bill Date", "Buyer", "Phone Number", "Product Name"]
                   and "Challan No." in heads, str(heads))
        self.check(26, "Excel: every item exported", n_items == db.stats()["sales"], str(n_items))
        bws = wb["Bills"]
        bh = [c.value for c in bws[1]]
        self.check(26, "Excel: Bills sheet with Paid / Pending / Status",
                   "Paid" in bh and "Pending" in bh and bws.max_row - 1 == db.stats()["bills"])
        self.check(26, "Excel: frozen header, filter, date cells",
                   ws.freeze_panes == "A2" and ws.auto_filter.ref and ws["B2"].is_date)

    # -- phase B ----------------------------------------------------------------
    def phase_b(self):
        app = self.app
        exp = json.loads((self.out / "phaseA.json").read_text(encoding="utf-8"))
        app.login.attempt_login("admin", config.LOGIN_PASSWORD)
        self.pump(0.6)
        db = app.db
        s = db.stats()
        self.check(33, "Re-open: login works", app.shell is not None)
        self.check(33, "Data survived closing and reopening",
                   s["bills"] == exp["stats"]["bills"] and s["sales"] == exp["stats"]["sales"]
                   and abs(s["total"] - exp["stats"]["total"]) < 0.01
                   and abs(s["paid"] - exp["stats"]["paid"]) < 0.01, f"{s}")
        self.check(33, "Challan files survived", db.get_bill(exp["r2"])["attach_count"] == exp["attach"])
        a = db.list_attachments(exp["r2"])[0]
        self.check(33, "Attachment bytes intact", len(db.get_attachment(a["attachment_id"])["data"]) == exp["pdf_bytes"])
        app.show("bills")
        self.shot("13_reopened_bills")

        # upgrade path: restore a v1.1 backup (no bills table)
        old = self.files / "v11_backup.db"
        if old.exists():
            old.unlink()
        con = sqlite3.connect(old)
        con.executescript("""
            CREATE TABLE customers (customer_id INTEGER PRIMARY KEY AUTOINCREMENT, customer_name TEXT NOT NULL,
                                    phone_number TEXT NOT NULL UNIQUE);
            CREATE TABLE sales (sale_id INTEGER PRIMARY KEY AUTOINCREMENT, customer_id INTEGER NOT NULL
                                REFERENCES customers(customer_id), product_name TEXT NOT NULL,
                                quantity NUMERIC NOT NULL DEFAULT 1, unit_price NUMERIC,
                                amount NUMERIC NOT NULL, purchase_date DATE NOT NULL,
                                created_at TIMESTAMP NOT NULL);
            INSERT INTO customers VALUES (1, 'Old Customer', '9811111111');
            INSERT INTO sales VALUES (1, 1, 'Rice', 2, 100, 200, '2026-10-01', '2026-10-01 10:00:00');
            INSERT INTO sales VALUES (2, 1, 'Dal', 1, 50, 50, '2026-10-01', '2026-10-01 10:00:00');
            INSERT INTO sales VALUES (3, 1, 'Oil', 1, 300, 300, '2026-10-05', '2026-10-05 11:00:00');
        """)
        con.commit()
        con.close()
        app.show("data")
        res = app.views["data"].restore_db(path=str(old), confirmed=True)
        bills = db.list_bills()
        self.check(34, "Old v1.1 backup restores and is upgraded (saves grouped into bills, nothing lost)",
                   res and len(bills) == 2 and db.stats()["sales"] == 3
                   and abs(db.stats()["total"] - 550) < 0.01 and all(b["status"] == "Paid" for b in bills),
                   f"{len(bills)} bills")
        app.show("dashboard")
        self.check(35, "Phase B finished", True)


def attach(app, outdir):
    runner = Runner(app, outdir)
    app.after(600, runner.run)
