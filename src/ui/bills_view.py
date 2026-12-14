"""
amenaExim - Bills & Udhaar screen: every bill with date / status / delivery filters,
a live totals bar, pending-days highlighting and one-click actions.
"""
import logging
import sqlite3
from datetime import date
from pathlib import Path
from tkinter import filedialog

import customtkinter as ctk

from core import config
from ui import bill_actions as BA
from core.database import format_amount, format_bill_no, format_date
from ui.date_filter import PeriodFilter
from ui.icons import icon
from ui.widgets import (C, Card, DataTable, PageHeader, combo, font, open_path, primary_button,
                     secondary_button, segmented, show_error, show_info, show_success)

log = logging.getLogger("amenaExim.bills")

ALL_COLUMNS = {
    "bill": ("Bill", 64, "w", False),
    "date": ("Date", 100, "w", False),
    "buyer": ("Buyer", 170, "w", True),
    "items": ("Items", 170, "w", True),
    "total": ("Total", 108, "e", False),
    "paid": ("Paid", 104, "e", False),
    "pending": ("Pending", 108, "e", False),
    "status": ("Status", 72, "center", False),
    "days": ("Pending For", 92, "center", False),
    "delivery": ("Delivery", 110, "w", False),
    "files": ("Files", 50, "center", False),
}
SORTS = {"Newest first": "newest", "Oldest pending first": "oldest_pending",
         "Highest pending first": "pending_high", "Oldest first": "oldest"}


def bill_cells(b, keys):
    vals = {
        "bill": format_bill_no(b["bill_no"]),
        "date": format_date(b["bill_date"]),
        "buyer": b["customer_name"],
        "items": b.get("items_text") or "",
        "total": format_amount(b["total"]),
        "paid": format_amount(b["paid"]),
        "pending": format_amount(b["pending"]) if b["pending"] > 0 else "–",
        "status": b["status"],
        "days": BA.pending_label(b),
        "delivery": b["delivery_status"],
        "files": str(b["attach_count"]) if b["attach_count"] else "",
    }
    return [vals[k] for k in keys]


class BillsPanel(ctk.CTkFrame):
    """Bill table + action buttons. Reused on the Customer History screen."""

    def __init__(self, parent, app, keys, on_changed=None, height=8, empty_text="No bills."):
        super().__init__(parent, fg_color="transparent")
        self.app, self.keys, self.on_changed = app, keys, on_changed
        self.bills = []
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)
        self.table = DataTable(self, [(k, *ALL_COLUMNS[k]) for k in keys], height=height,
                               empty_text=empty_text)
        self.table.grid(row=1, column=0, sticky="nsew")
        self.table.on_double(self.open_selected)
        self.table.tree.bind("<Delete>", lambda e: self.delete_selected())
        bar = ctk.CTkFrame(self, fg_color=C["bg"], corner_radius=0)
        bar.grid(row=0, column=0, sticky="ew")
        mk = lambda text, cmd, ic, color=None, hover=None, w=None: ctk.CTkButton(  # noqa: E731
            bar, text=text, command=cmd, height=34, width=w or (34 + 8 * len(text)), corner_radius=6,
            fg_color="transparent", hover_color=hover or C["primary_soft"],
            text_color=color or C["primary"], font=font(12), image=icon(ic, color or C["primary"], 15),
            compound="left")
        mk("Open / Edit", self.open_selected, "edit").pack(side="left", padx=(8, 0), pady=6)
        mk("Add Payment", self.pay_selected, "wallet").pack(side="left", pady=6)
        mk("Rough Estimate", self.rough_selected, "file").pack(side="left", pady=6)
        mk("Final Bill", self.final_selected, "printer").pack(side="left", pady=6)
        mk("Challan Files", self.files_selected, "paperclip").pack(side="left", pady=6)
        mk("Delete", self.delete_selected, "trash", C["danger"], C["danger_soft"]).pack(
            side="left", pady=6)
        self.hint = ctk.CTkLabel(bar, text="Double-click a bill to open it", font=font(11),
                                 text_color=C["text_light"])
        self.hint.pack(side="right", padx=12)

    def set_bills(self, bills):
        self.bills = bills
        self.table.set_rows([bill_cells(b, self.keys) for b in bills],
                            ids=[b["bill_id"] for b in bills],
                            tags=[BA.row_tag(b) for b in bills], keep_selection=True)

    def _sel(self, quiet=False):
        bid = self.table.selected_id()
        if not bid:
            if not quiet:
                show_info(self, "Select a bill", "Click a bill in the list first.")
            return None
        return int(bid)

    def _changed(self):
        if self.on_changed:
            self.on_changed()

    def open_selected(self):
        bid = self._sel()
        if bid:
            return BA.open_bill(self, self.app, bid, on_close=self._changed)
        return None

    def pay_selected(self, amount=None, payment_date=None, note=None):
        bid = self._sel()
        if bid:
            r = BA.record_payment(self, self.app, bid, amount, payment_date, note)
            self._changed()
            return r
        return None

    def rough_selected(self, open_file=True):
        bid = self._sel()
        return BA.make_rough_pdf(self, self.app, bid, open_file) if bid else None

    def final_selected(self, open_file=True):
        bid = self._sel()
        return BA.make_final_pdf(self, self.app, bid, open_file) if bid else None

    def files_selected(self):
        bid = self._sel()
        if bid:
            r = BA.open_files(self, self.app, bid)
            if isinstance(r, ctk.CTkToplevel):
                r.wait_window()
                self._changed()
            return r
        return None

    def delete_selected(self, confirmed=None):
        bid = self._sel()
        if bid and BA.delete_bill(self, self.app, bid, confirmed=confirmed):
            self._changed()
            return True
        return False


class TotalBox(ctk.CTkFrame):
    def __init__(self, parent, label, color, soft):
        super().__init__(parent, fg_color=soft, corner_radius=10)
        ctk.CTkLabel(self, text=label, font=font(12), text_color=color).pack(anchor="w", padx=16,
                                                                             pady=(10, 0))
        self.value = ctk.CTkLabel(self, text="", font=font(19, "bold"), text_color=color)
        self.value.pack(anchor="w", padx=16)
        self.sub = ctk.CTkLabel(self, text="", font=font(11), text_color=C["text_muted"])
        self.sub.pack(anchor="w", padx=16, pady=(0, 10))


class BillsView(ctk.CTkFrame):
    def __init__(self, parent, app):
        super().__init__(parent, fg_color="transparent")
        self.app = app
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(4, weight=1)
        self._search_job = None

        PageHeader(self, "Bills & Udhaar", "Every bill with what is paid and what is still pending",
                   right_widget_factory=lambda p: primary_button(
                       p, "New Bill", command=lambda: app.show("sales"), icon_name="plus",
                       width=140)).grid(row=0, column=0, sticky="ew", pady=(0, 14))

        self.period = PeriodFilter(self, on_change=self.refresh,
                                   years_provider=lambda: self.app.db.sale_years())
        self.period.grid(row=1, column=0, sticky="ew")

        fb = Card(self)
        fb.grid(row=2, column=0, sticky="ew", pady=(10, 0))
        ctk.CTkLabel(fb, text="Payment", font=font(12, "bold"), text_color=C["text"]).pack(
            side="left", padx=(18, 8), pady=12)
        self.seg_status = segmented(fb, ["All", "Paid", "Partial", "Pending"], command=self.refresh)
        self.seg_status.pack(side="left")
        ctk.CTkLabel(fb, text="Delivery", font=font(12, "bold"), text_color=C["text"]).pack(
            side="left", padx=(16, 8))
        self.cb_deliv = combo(fb, ["All", "Not Delivered", "Dispatched", "Delivered"], width=134,
                              command=self.refresh)
        self.cb_deliv.set("All")
        self.cb_deliv.pack(side="left")
        ctk.CTkLabel(fb, text="Sort", font=font(12, "bold"), text_color=C["text"]).pack(
            side="left", padx=(16, 8))
        self.cb_sort = combo(fb, list(SORTS), width=176, command=self.refresh)
        self.cb_sort.set("Newest first")
        self.cb_sort.pack(side="left")
        self.e_search = ctk.CTkEntry(fb, placeholder_text="Search buyer, phone, item, challan, note, bill no.",
                                     height=36, corner_radius=8, border_width=1,
                                     border_color=C["border_strong"], fg_color=C["input_bg"],
                                     text_color=C["text"], font=font(13))
        self.e_search.pack(side="left", fill="x", expand=True, padx=(16, 18))
        self.e_search.bind("<KeyRelease>", lambda e: self._schedule_search())
        self.e_search.bind("<Return>", lambda e: self.refresh())

        tb = ctk.CTkFrame(self, fg_color="transparent")
        tb.grid(row=3, column=0, sticky="ew", pady=(12, 12))
        tb.grid_columnconfigure((0, 1, 2, 3), weight=1, uniform="tb")
        self.t_bills = TotalBox(tb, "Bills shown", C["text"], C["card"])
        self.t_sales = TotalBox(tb, "Total Sales", C["primary"], C["primary_soft"])
        self.t_coll = TotalBox(tb, "Total Collected", C["success"], C["success_soft"])
        self.t_pend = TotalBox(tb, "Total Pending", C["danger"], C["danger_soft"])
        for i, w in enumerate((self.t_bills, self.t_sales, self.t_coll, self.t_pend)):
            w.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 6, 0 if i == 3 else 6))

        card = Card(self)
        card.grid(row=4, column=0, sticky="nsew")
        card.grid_columnconfigure(0, weight=1)
        card.grid_rowconfigure(1, weight=1)
        head = ctk.CTkFrame(card, fg_color="transparent")
        head.grid(row=0, column=0, sticky="ew", padx=18, pady=(12, 8))
        self.title_lbl = ctk.CTkLabel(head, text="Bills", font=font(15, "bold"), text_color=C["text"])
        self.title_lbl.pack(side="left")
        legend = ctk.CTkFrame(head, fg_color="transparent")
        legend.pack(side="left", padx=(16, 0))
        for color, text in ((C["row_warn"], f"Pending > {config.PENDING_WARN_DAYS} days"),
                            (C["row_alert"], f"Pending > {config.PENDING_ALERT_DAYS} days")):
            ctk.CTkFrame(legend, width=14, height=14, corner_radius=3, fg_color=color,
                         border_width=1, border_color=C["border_strong"]).pack(side="left", padx=(8, 4))
            ctk.CTkLabel(legend, text=text, font=font(11), text_color=C["text_muted"]).pack(side="left")
        secondary_button(head, "Export CSV", command=lambda: self.export("csv"), icon_name="export",
                         width=124, height=34).pack(side="right")
        secondary_button(head, "Export Excel", command=lambda: self.export("xlsx"),
                         icon_name="sheet", width=134, height=34).pack(side="right", padx=(0, 8))
        self.panel = BillsPanel(card, app, ["bill", "date", "buyer", "items", "total", "paid",
                                            "pending", "status", "days", "delivery", "files"],
                                on_changed=self.refresh, height=9,
                                empty_text="No bills match these filters.")
        self.panel.grid(row=1, column=0, sticky="nsew", padx=1, pady=(0, 1))

    # ------------------------------------------------------------------
    def on_show(self):
        self.period.refresh_years()
        self.refresh()

    def _schedule_search(self):
        if self._search_job:
            self.after_cancel(self._search_job)
        self._search_job = self.after(250, self.refresh)

    def filters(self):
        start, end, label = self.period.period()
        return dict(start=start, end=end, status=self.seg_status.get(),
                    delivery=self.cb_deliv.get(), text=self.e_search.get(),
                    sort=SORTS.get(self.cb_sort.get(), "newest")), label

    def refresh(self):
        self._search_job = None
        f, label = self.filters()
        try:
            bills = self.app.db.list_bills(**f)
        except sqlite3.Error as exc:
            log.exception("list bills failed")
            show_error(self, "Database error", "Bills could not be loaded.", detail=str(exc))
            return
        self.bills = bills
        t = self.app.db.totals_of(bills)
        self.shown_totals = t
        self.t_bills.value.configure(text=f"{t['bills']:,}")
        self.t_bills.sub.configure(text=label)
        self.t_sales.value.configure(text=format_amount(t["total"]))
        self.t_sales.sub.configure(text="Bill totals")
        self.t_coll.value.configure(text=format_amount(t["paid"]))
        self.t_coll.sub.configure(text="Received on these bills")
        self.t_pend.value.configure(text=format_amount(t["pending"]))
        self.t_pend.sub.configure(text=f"{t['unpaid_bills']} bill{'s' if t['unpaid_bills'] != 1 else ''}"
                                       " not fully paid")
        bits = [label]
        if f["status"] != "All":
            bits.append(f["status"])
        if f["delivery"] != "All":
            bits.append(f["delivery"])
        self.title_lbl.configure(text="Bills – " + " • ".join(bits))
        self.panel.set_bills(bills)

    # programmatic filter setters (self-test)
    def set_filters(self, status=None, delivery=None, text=None, sort=None):
        if status is not None:
            self.seg_status.set(status)
            self.seg_status.restyle()
        if delivery is not None:
            self.cb_deliv.set(delivery)
        if text is not None:
            self.e_search.delete(0, "end")
            self.e_search.insert(0, text)
        if sort is not None:
            self.cb_sort.set(sort)
        self.refresh()

    def export(self, kind="xlsx", path=None):
        if not getattr(self, "bills", None):
            show_info(self, "Nothing to export", "There are no bills in the current view.")
            return None
        from core.excel_export import export_bills_csv, export_bills_xlsx
        if path is None:
            ext = ".xlsx" if kind == "xlsx" else ".csv"
            path = filedialog.asksaveasfilename(
                parent=self, title="Export filtered bills", defaultextension=ext,
                initialfile=f"{config.APP_NAME}_Bills_{date.today():%Y-%m-%d}{ext}",
                filetypes=[("Excel workbook", "*.xlsx")] if kind == "xlsx" else [("CSV file", "*.csv")])
            if not path:
                return None
        f, label = self.filters()
        try:
            if kind == "xlsx":
                out = export_bills_xlsx(self.app.db, self.bills, path, title=label)
            else:
                out = export_bills_csv(self.app.db, self.bills, path)
        except PermissionError:
            show_error(self, "File is in use",
                       "The file could not be saved. If it is open in Excel, close it and try again.")
            return None
        except (OSError, sqlite3.Error) as exc:
            log.exception("export failed")
            show_error(self, "Export failed", "The file could not be created.", detail=str(exc))
            return None
        choice = show_success(self, "Export complete",
                              f"{len(self.bills):,} bills were exported.", detail=str(out),
                              buttons=[("Close", False, "secondary"), ("Open File", True, "primary")])
        if choice:
            open_path(out)
        return out
