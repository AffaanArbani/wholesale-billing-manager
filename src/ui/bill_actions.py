"""
amenaExim - everything you can do with one saved bill:

* BillWindow        view / edit details and items, payments, challan files, PDFs, delete
* PaymentDialog     record a follow-up payment (udhaar collection)
* AttachmentsPanel  up to 5 challan PDFs / images, opened with one click
* helper functions  used by the Bills, Customer History and Dashboard screens
"""
import logging
import sqlite3
from datetime import date, datetime
from pathlib import Path
from decimal import Decimal
from tkinter import filedialog

import customtkinter as ctk

from core import config
from core.database import (DELIVERY_STATUSES, ValidationError, format_amount, format_bill_no,
                      format_date, format_qty, from_db_date, line_total, money, normalize_name,
                      normalize_phone_opt, parse_price, parse_quantity)
from ui.icons import icon
from ui.widgets import (C, Card, ComboField, DataTable, DateField, Field, Modal, Pill, ask_choice,
                     ask_confirm, danger_button, font, footer_bar, human_size, link_button,
                     open_path, primary_button, secondary_button, segmented, show_error,
                     show_info, show_success)

log = logging.getLogger("amenaExim.bill")

FILE_TYPES = [("PDF or image", " ".join("*" + e for e in config.ATTACHMENT_TYPES)),
              ("All files", "*.*")]


def pending_label(b) -> str:
    if b.get("pending_days") is None:
        return ""
    d = b["pending_days"]
    return "Today" if d == 0 else f"{d} day{'s' if d != 1 else ''}"


def row_tag(b):
    d = b.get("pending_days")
    if d is None:
        return None
    if d > config.PENDING_ALERT_DAYS:
        return "alert"
    if d > config.PENDING_WARN_DAYS:
        return "warn"
    return None


def notify_changed(app):
    """Refresh figures everywhere after a bill changed."""
    try:
        app.data_changed()
    except AttributeError:
        app.refresh_stats()


# ---------------------------------------------------------------------------
# Quick actions (used by several screens)
# ---------------------------------------------------------------------------
def make_bill_pdf(app, bill_id):
    """Build the bill PDF (items, payments / installments, balance, older dues). Returns its path."""
    db = app.db
    b = db.get_bill(bill_id)
    if not b:
        raise ValidationError("This bill no longer exists.")
    from core.pdf_bills import final_bill_pdf
    return final_bill_pdf(b, db.get_bill_items(bill_id), db.get_settings(),
                          payments=db.get_payments(bill_id),
                          previous_balance=db.previous_balance(b["customer_id"], bill_id))


def generate_bill(parent, app, bill_id, approve=None, open_file=True):
    """Generate -> preview (opens in the PDF viewer) -> Approve & Save (kept with the bill).

    Returns the new saved-bill id, or None if cancelled / failed.
    """
    try:
        path = make_bill_pdf(app, bill_id)
    except ValidationError as exc:
        show_error(parent, "Could not create the bill", str(exc))
        return None
    except (OSError, RuntimeError, ValueError) as exc:
        log.exception("bill pdf failed")
        show_error(parent, "Could not create the bill", "The bill PDF could not be created.", detail=str(exc))
        return None
    if open_file and not open_path(path):
        show_info(parent, "Preview", "The bill was created but could not be opened.", detail=str(path))
    if approve is None:
        approve = ask_confirm(parent, "Save this bill?",
                              "Check the bill that just opened.\n\nApprove it to save it with this bill. "
                              "You can view and print it any time under Saved Bills.",
                              confirm_text="Approve & Save", cancel_text="Discard")
    if not approve:
        return None
    try:
        doc_id = app.db.add_bill_doc(bill_id, Path(path).read_bytes(), Path(path).name)
    except (ValidationError, sqlite3.Error, OSError) as exc:
        show_error(parent, "Could not save the bill", str(exc))
        return None
    notify_changed(app)
    return doc_id


def view_bill_doc(parent, app, doc_id, open_file=True):
    try:
        path = app.db.export_bill_doc(doc_id)
    except (ValidationError, OSError) as exc:
        show_error(parent, "Could not open", str(exc))
        return None
    if open_file and not open_path(path):
        show_info(parent, "Saved bill", "The bill could not be opened.", detail=str(path))
    return path


# kept for older callers
def make_final_pdf(parent, app, bill_id, open_file=True):
    try:
        path = make_bill_pdf(app, bill_id)
    except (ValidationError, OSError, RuntimeError, ValueError) as exc:
        show_error(parent, "Could not create PDF", str(exc))
        return None
    if open_file:
        open_path(path)
    return path


def delete_bill(parent, app, bill_id, confirmed=None):
    db = app.db
    b = db.get_bill(bill_id)
    if not b:
        return False
    if confirmed is None:
        confirmed = ask_confirm(
            parent, "Delete this bill?",
            f"Are you sure you want to delete this entry?\n\nBill {format_bill_no(b['bill_no'])} – "
            f"{b['customer_name']}, {b['item_count']} item(s), "
            f"{format_amount(b['total'])}.",
            confirm_text="Delete Bill", danger=True,
            detail="Its items, payments and attachments are moved to the Recycle Bin "
                   "(Export / Backup screen), where it can be restored.")
    if not confirmed:
        return False
    try:
        db.delete_bill(bill_id)
    except (ValidationError, sqlite3.Error) as exc:
        log.exception("delete bill failed")
        show_error(parent, "Could not delete", str(exc))
        return False
    notify_changed(app)
    return True


def record_payment(parent, app, bill_id, amount=None, payment_date=None, note=None):
    """Open the payment dialog (or record directly when amount is given)."""
    db = app.db
    b = db.get_bill(bill_id)
    if not b:
        return None
    if b["pending"] <= 0:
        show_info(parent, "Bill already paid",
                  f"Bill {format_bill_no(b['bill_no'])} is fully paid. Nothing is pending.")
        return None
    if amount is None:
        return PaymentDialog(parent, app, b).show()
    try:
        pid = db.add_payment(bill_id, amount, payment_date, note)
    except (ValidationError, sqlite3.Error) as exc:
        show_error(parent, "Payment not saved", str(exc))
        return None
    notify_changed(app)
    return pid


def open_bill(parent, app, bill_id, on_close=None):
    if not app.db.get_bill(bill_id):
        show_error(parent, "Bill not found", "This bill no longer exists.")
        return None
    win = BillWindow(parent, app, bill_id, on_close=on_close)
    win.present(modal=True)
    return win


def open_files(parent, app, bill_id):
    """One click: open the single attached file, or show the list when there are several."""
    b = app.db.get_bill(bill_id)
    if not b:
        return None
    atts = app.db.list_attachments(bill_id)
    if len(atts) == 1:
        return open_attachment(parent, app, atts[0]["attachment_id"])
    win = AttachmentsWindow(parent, app, bill_id)
    win.present(modal=True)
    return win


def open_attachment(parent, app, attachment_id):
    try:
        path = app.db.export_attachment(attachment_id)
    except (ValidationError, OSError, sqlite3.Error) as exc:
        show_error(parent, "Could not open file", str(exc))
        return None
    open_path(path)
    return path


# ---------------------------------------------------------------------------
# Payment dialog
# ---------------------------------------------------------------------------
class PaymentDialog(Modal):
    def __init__(self, parent, app, bill):
        super().__init__(parent, "Record payment", width=470)
        self.app, self.bill = app, bill
        body = ctk.CTkFrame(self, fg_color=C["card"], corner_radius=0)
        body.pack(fill="both", expand=True)
        body.grid_columnconfigure((0, 1), weight=1)
        head = ctk.CTkFrame(body, fg_color="transparent")
        head.grid(row=0, column=0, columnspan=2, sticky="ew", padx=24, pady=(22, 12))
        ctk.CTkLabel(head, text="Record payment", font=font(17, "bold"),
                     text_color=C["text"]).pack(anchor="w")
        ctk.CTkLabel(head, text=f"Bill {format_bill_no(bill['bill_no'])}  •  {bill['customer_name']}"
                                , font=font(12),
                     text_color=C["text_muted"]).pack(anchor="w")
        box = ctk.CTkFrame(body, fg_color=C["warning_soft"], corner_radius=10)
        box.grid(row=1, column=0, columnspan=2, sticky="ew", padx=24, pady=(0, 14))
        ctk.CTkLabel(box, text=f"Total {format_amount(bill['total'])}    Paid {format_amount(bill['paid'])}",
                     font=font(12), text_color=C["text_muted"]).pack(anchor="w", padx=16, pady=(10, 0))
        ctk.CTkLabel(box, text=f"Pending  {format_amount(bill['pending'])}", font=font(18, "bold"),
                     text_color=C["warning"]).pack(anchor="w", padx=16, pady=(0, 10))
        self.f_amount = Field(body, "Amount received", "0.00", width=180, hint=f"In {config.CURRENCY_SYMBOL}")
        self.f_amount.grid(row=2, column=0, sticky="ew", padx=(24, 8))
        self.f_amount.set(f"{money(bill['pending'])}")
        self.f_date = DateField(body, "Payment date", width=130)
        self.f_date.grid(row=2, column=1, sticky="ew", padx=(8, 24))
        self.f_note = Field(body, "Note", "e.g. cash, UPI, cheque no.", required=False, width=200)
        self.f_note.grid(row=3, column=0, columnspan=2, sticky="ew", padx=24, pady=(6, 18))
        bar = footer_bar(self)
        bar.pack(fill="x", side="bottom")
        inner = ctk.CTkFrame(bar, fg_color="transparent")
        inner.pack(side="right", padx=20, pady=14)
        secondary_button(inner, "Cancel", command=self.close, width=100, height=38).pack(side="left")
        primary_button(inner, "Save Payment", command=self.save, icon_name="check", width=160,
                       height=38).pack(side="left", padx=(10, 0))
        self.bind("<Return>", lambda e: self.save())
        self.after(150, lambda: (self.f_amount.focus(), self.f_amount.entry.select_range(0, "end")))

    def save(self):
        try:
            pid = self.app.db.add_payment(self.bill["bill_id"], self.f_amount.get(),
                                          self.f_date.get(), self.f_note.get())
        except ValidationError as exc:
            msg = str(exc)
            (self.f_date if "date" in msg.lower() else self.f_amount).error(msg)
            return None
        except sqlite3.Error as exc:
            show_error(self, "Payment not saved", "The payment could not be saved.", detail=str(exc))
            return None
        notify_changed(self.app)
        self.close(pid)
        return pid


# ---------------------------------------------------------------------------
# Attachments
# ---------------------------------------------------------------------------
class SavedBillsPanel(ctk.CTkFrame):
    """Bills generated and approved for this bill (one more after each payment, if wanted)."""

    def __init__(self, parent, app, bill_id, height=2, before_generate=None):
        super().__init__(parent, fg_color="transparent")
        self.app, self.bill_id, self.before_generate = app, bill_id, before_generate
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)
        head = ctk.CTkFrame(self, fg_color="transparent")
        head.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        ctk.CTkLabel(head, text="", image=icon("printer", C["primary"], 17)).pack(side="left")
        ctk.CTkLabel(head, text="Saved Bills", font=font(14, "bold"),
                     text_color=C["text"]).pack(side="left", padx=(6, 0))
        self.count_lbl = ctk.CTkLabel(head, text="", font=font(12), text_color=C["text_muted"])
        self.count_lbl.pack(side="left", padx=(8, 0))
        link_button(head, "Generate Bill", self.generate, "plus", width=130).pack(side="right")
        self.table = DataTable(self, [
            ("when", "Saved On", 130, "w", True),
            ("paid", "Paid", 90, "e", False),
            ("bal", "Balance", 90, "e", False),
        ], height=height, empty_text="No bill saved yet – click Generate Bill")
        self.table.grid(row=1, column=0, sticky="nsew")
        self.table.on_double(self.view_selected)
        foot = ctk.CTkFrame(self, fg_color="transparent")
        foot.grid(row=2, column=0, sticky="ew", pady=(4, 0))
        link_button(foot, "View / Print", self.view_selected, "eye", width=110).pack(side="left")
        link_button(foot, "Delete", self.delete_selected, "trash", color=C["danger"],
                    hover=C["danger_soft"], width=90).pack(side="left", padx=(4, 0))
        self.refresh()

    def refresh(self):
        docs = self.app.db.list_bill_docs(self.bill_id)
        self.docs = docs

        def when(t):
            try:
                return datetime.strptime(t, "%Y-%m-%d %H:%M:%S").strftime("%d-%m-%Y %H:%M")
            except (TypeError, ValueError):
                return t or ""
        rows = [(when(d["created_at"]) + ("  (phone)" if d["made_on"] == "phone" else ""),
                 format_amount(d["paid"] or 0), format_amount(d["balance"] or 0)) for d in reversed(docs)]
        self.table.set_rows(rows, ids=[d["doc_id"] for d in reversed(docs)])
        self.count_lbl.configure(text=str(len(docs)) if docs else "")
        kids = self.table.tree.get_children()
        if kids:
            self.table.tree.selection_set(kids[0])

    def generate(self, approve=None, open_file=True):
        if self.before_generate and not self.before_generate():
            return None
        doc_id = generate_bill(self, self.app, self.bill_id, approve=approve, open_file=open_file)
        self.refresh()
        return doc_id

    def view_selected(self, doc_id=None, open_file=True):
        doc_id = doc_id or self.table.selected_id()
        if not doc_id:
            show_info(self, "Select a bill", "Click a saved bill first, or Generate Bill to make one.")
            return None
        return view_bill_doc(self, self.app, int(doc_id), open_file=open_file)

    def delete_selected(self, doc_id=None, confirmed=None):
        doc_id = doc_id or self.table.selected_id()
        if not doc_id:
            return False
        if confirmed is None:
            confirmed = ask_confirm(self, "Delete saved bill?",
                                    "It can be restored from Export / Backup › Recycle Bin.",
                                    confirm_text="Delete", danger=True)
        if not confirmed:
            return False
        try:
            self.app.db.delete_bill_doc(int(doc_id))
        except ValidationError as exc:
            show_error(self, "Could not delete", str(exc))
            return False
        self.refresh()
        notify_changed(self.app)
        return True


class AttachmentsPanel(ctk.CTkFrame):
    """List of a bill's challan files with Add / Open / Remove."""

    def __init__(self, parent, app, bill_id, on_change=None, height=4):
        super().__init__(parent, fg_color="transparent")
        self.app, self.bill_id, self.on_change = app, bill_id, on_change
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)
        head = ctk.CTkFrame(self, fg_color="transparent")
        head.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        ctk.CTkLabel(head, text="", image=icon("paperclip", C["primary"], 17)).pack(side="left")
        ctk.CTkLabel(head, text="Challan / Files", font=font(14, "bold"),
                     text_color=C["text"]).pack(side="left", padx=(6, 0))
        self.count_lbl = ctk.CTkLabel(head, text="", font=font(12), text_color=C["text_muted"])
        self.count_lbl.pack(side="left", padx=(8, 0))
        self.add_btn = link_button(head, "Add Files", self.add_files, "plus", width=100)
        self.add_btn.pack(side="right")
        self.table = DataTable(self, [
            ("name", "File", 200, "w", True),
            ("size", "Size", 80, "e", False),
        ], height=height, empty_text="No challan attached yet")
        self.table.grid(row=1, column=0, sticky="nsew")
        self.table.on_double(self.open_selected)
        foot = ctk.CTkFrame(self, fg_color="transparent")
        foot.grid(row=2, column=0, sticky="ew", pady=(4, 0))
        link_button(foot, "Open", self.open_selected, "eye", width=80).pack(side="left")
        link_button(foot, "Remove", self.remove_selected, "trash", color=C["danger"],
                    hover=C["danger_soft"], width=96).pack(side="left", padx=(4, 0))
        self.refresh()

    def refresh(self):
        atts = self.app.db.list_attachments(self.bill_id)
        self.atts = atts
        self.table.set_rows([(a["file_name"], human_size(a["size_bytes"])) for a in atts],
                            ids=[a["attachment_id"] for a in atts])
        n, mx = len(atts), config.MAX_ATTACHMENTS_PER_BILL
        self.count_lbl.configure(text=f"{n} of {mx}")
        self.add_btn.configure(state="normal" if n < mx else "disabled")
        kids = self.table.tree.get_children()
        if kids:
            self.table.tree.selection_set(kids[0])

    def add_files(self, paths=None):
        free = config.MAX_ATTACHMENTS_PER_BILL - len(self.atts)
        if free <= 0:
            show_info(self, "Limit reached",
                      f"A bill can have at most {config.MAX_ATTACHMENTS_PER_BILL} files. Remove one first.")
            return 0
        if paths is None:
            paths = filedialog.askopenfilenames(parent=self, title="Attach challan (PDF or image)",
                                                filetypes=FILE_TYPES)
            if not paths:
                return 0
        try:
            n = self.app.db.add_attachments(self.bill_id, list(paths))
        except ValidationError as exc:
            show_error(self, "Could not attach", str(exc), detail="No files were added.")
            return 0
        except (OSError, sqlite3.Error) as exc:
            log.exception("attach failed")
            show_error(self, "Could not attach", "The files could not be saved.", detail=str(exc))
            return 0
        self.refresh()
        if self.on_change:
            self.on_change()
        return n

    def open_selected(self):
        aid = self.table.selected_id()
        if aid:
            return open_attachment(self, self.app, int(aid))
        return None

    def remove_selected(self, confirmed=None):
        aid = self.table.selected_id()
        if not aid:
            return False
        a = next((x for x in self.atts if x["attachment_id"] == int(aid)), None)
        if confirmed is None:
            confirmed = ask_confirm(self, "Remove file?",
                                    f"Are you sure you want to delete this entry?\n\n{a['file_name']}",
                                    confirm_text="Remove", danger=True,
                                    detail="The file is kept in the Recycle Bin and can be restored.")
        if not confirmed:
            return False
        try:
            self.app.db.delete_attachment(int(aid))
        except (ValidationError, sqlite3.Error) as exc:
            show_error(self, "Could not remove", str(exc))
            return False
        self.refresh()
        if self.on_change:
            self.on_change()
        return True


class AttachmentsWindow(Modal):
    def __init__(self, parent, app, bill_id):
        super().__init__(parent, "Challan / Files", width=520, height=420)
        b = app.db.get_bill(bill_id)
        self.app = app
        card = ctk.CTkFrame(self, fg_color=C["card"], corner_radius=0)
        card.pack(fill="both", expand=True)
        ctk.CTkLabel(card, text=f"Bill {format_bill_no(b['bill_no'])}  •  {b['customer_name']}"
                                , font=font(13, "bold"),
                     text_color=C["text"]).pack(anchor="w", padx=22, pady=(18, 10))
        self.panel = AttachmentsPanel(card, app, bill_id, on_change=lambda: notify_changed(app), height=5)
        self.panel.pack(fill="both", expand=True, padx=22, pady=(0, 18))
        bar = footer_bar(self)
        bar.pack(fill="x", side="bottom")
        secondary_button(bar, "Close", command=self.close, width=100, height=36).pack(
            side="right", padx=20, pady=12)


# ---------------------------------------------------------------------------
# Bill window
# ---------------------------------------------------------------------------
class BillWindow(Modal):
    def __init__(self, parent, app, bill_id, on_close=None):
        super().__init__(parent, "Bill details", width=1160, height=790, resizable=True)
        self.app, self.db, self.bill_id, self.on_close = app, app.db, bill_id, on_close
        self.minsize(980, 600)
        self.items = []
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        # ---- header strip ----
        top = ctk.CTkFrame(self, fg_color=C["card"], corner_radius=0)
        top.grid(row=0, column=0, sticky="ew")
        top.grid_columnconfigure(1, weight=1)
        self.h_title = ctk.CTkLabel(top, text="", font=font(20, "bold"), text_color=C["text"])
        self.h_title.grid(row=0, column=0, sticky="w", padx=(24, 12), pady=(16, 0))
        pills = ctk.CTkFrame(top, fg_color="transparent")
        pills.grid(row=0, column=1, sticky="w", pady=(16, 0))
        self.p_status = Pill(pills)
        self.p_status.pack(side="left")
        self.p_deliv = Pill(pills)
        self.p_deliv.pack(side="left", padx=(6, 0))
        self.h_sub = ctk.CTkLabel(top, text="", font=font(12), text_color=C["text_muted"])
        self.h_sub.grid(row=1, column=0, columnspan=2, sticky="w", padx=24, pady=(0, 14))
        ctk.CTkFrame(top, height=1, fg_color=C["border"]).grid(row=2, column=0, columnspan=3, sticky="ew")

        # ---- body ----
        # scrolls when the screen is too short (e.g. laptop with 125-150 % display scaling),
        # so tables keep their rows instead of being squeezed to just a header
        body = ctk.CTkScrollableFrame(self, fg_color=C["bg"], corner_radius=0,
                                      scrollbar_button_color=C["border_strong"],
                                      scrollbar_button_hover_color=C["text_light"])
        body.grid(row=1, column=0, sticky="nsew")
        self.body = body
        body.grid_columnconfigure(0, weight=3)
        body.grid_columnconfigure(1, weight=2, minsize=330)
        body.grid_rowconfigure(0, weight=1)
        self._build_left(body)
        self._build_right(body)

        # ---- footer ----
        bar = footer_bar(self)
        bar.grid(row=2, column=0, sticky="ew")
        left = ctk.CTkFrame(bar, fg_color="transparent")
        left.pack(side="left", padx=20, pady=12)
        danger_button(left, "Delete Bill", command=self.delete, icon_name="trash", width=136,
                      height=38).pack(side="left")
        secondary_button(left, "Generate Bill", command=self.final_pdf, icon_name="printer",
                         width=160, height=38).pack(side="left", padx=(10, 0))
        right = ctk.CTkFrame(bar, fg_color="transparent")
        right.pack(side="right", padx=20, pady=12)
        self.dirty_lbl = ctk.CTkLabel(right, text="", font=font(12), text_color=C["warning"])
        self.dirty_lbl.pack(side="left", padx=(0, 12))
        secondary_button(right, "Close", command=self.close, width=100, height=38).pack(side="left")
        self.save_btn = primary_button(right, "Save Changes", command=self.save, icon_name="check",
                                       width=160, height=38)
        self.save_btn.pack(side="left", padx=(10, 0))
        self.bind("<Control-s>", lambda e: self.save())
        self.load()

    # ---------------- layout ----------------
    def _build_left(self, body):
        card = Card(body)
        card.grid(row=0, column=0, sticky="nsew", padx=(18, 8), pady=14)
        card.grid_columnconfigure((0, 1, 2, 3), weight=1, uniform="bf")
        card.grid_rowconfigure(5, weight=1)
        self.f_phone = Field(card, "Phone Number", "optional", required=False, width=90)
        self.f_phone.grid(row=0, column=0, sticky="ew", padx=(18, 5), pady=(12, 0))
        self.f_name = Field(card, "Buyer Name", "", width=90)
        self.f_name.grid(row=0, column=1, columnspan=2, sticky="ew", padx=5, pady=(12, 0))
        self.f_date = DateField(card, "Bill Date", width=84)
        self.f_date.grid(row=0, column=3, sticky="ew", padx=(5, 18), pady=(12, 0))
        drow = ctk.CTkFrame(card, fg_color="transparent")
        drow.grid(row=1, column=0, columnspan=2, sticky="new", padx=(18, 5))
        ctk.CTkLabel(drow, text="Delivery Status", font=font(12, "bold"), text_color=C["text"],
                     anchor="w").pack(anchor="w", pady=(0, 4))
        self.seg_deliv = segmented(drow, DELIVERY_STATUSES, command=self._mark_dirty, height=40)
        self.seg_deliv.pack(anchor="w", fill="x")
        self.f_challan = Field(card, "Challan No.", "optional", required=False, width=90)
        self.f_challan.grid(row=1, column=2, sticky="ew", padx=5)
        self.f_dispatch = DateField(card, "Dispatch Date", width=84, required=False,
                                    default_today=False)
        self.f_dispatch.grid(row=1, column=3, sticky="ew", padx=(5, 18))
        ctk.CTkFrame(card, height=1, fg_color=C["border"]).grid(
            row=2, column=0, columnspan=4, sticky="ew", padx=18, pady=(2, 6))

        # items
        irow = ctk.CTkFrame(card, fg_color="transparent")
        irow.grid(row=3, column=0, columnspan=4, sticky="ew", padx=18)
        irow.grid_columnconfigure(0, weight=4)
        irow.grid_columnconfigure(1, weight=1)
        irow.grid_columnconfigure(2, weight=2)
        self.i_product = Field(irow, "Product", "", width=120)
        self.i_product.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        self.i_qty = Field(irow, "Qty", "1", width=60)
        self.i_qty.grid(row=0, column=1, sticky="ew", padx=6)
        self.i_qty.set("1")
        self.i_price = Field(irow, "Rate", "0.00", width=90)
        self.i_price.grid(row=0, column=2, sticky="ew", padx=6)
        bx = ctk.CTkFrame(irow, fg_color="transparent")
        bx.grid(row=0, column=3, sticky="n", padx=(6, 0))
        ctk.CTkLabel(bx, text=" ", font=font(12, "bold")).pack(pady=(0, 4))
        self.add_item_btn = primary_button(bx, "Add Item", command=self.add_item, icon_name="plus",
                                           width=124)
        self.add_item_btn.pack()
        self.i_price.entry.bind("<Return>", lambda e: self.add_item())
        self.i_product.entry.bind("<Return>", lambda e: self.i_qty.focus())
        self.i_qty.entry.bind("<Return>", lambda e: self.i_price.focus())

        box = ctk.CTkFrame(card, fg_color=C["card"], corner_radius=10, border_width=1,
                           border_color=C["border"])
        box.grid(row=5, column=0, columnspan=4, sticky="nsew", padx=18, pady=(0, 6))
        box.grid_columnconfigure(0, weight=1)
        box.grid_rowconfigure(1, weight=1)
        foot = ctk.CTkFrame(box, fg_color=C["bg"], corner_radius=0)
        foot.grid(row=0, column=0, sticky="ew", padx=1, pady=(1, 0))
        link_button(foot, "Edit item", self.edit_item, "edit", width=96).pack(side="left", padx=(8, 0), pady=4)
        link_button(foot, "Delete item", self.delete_item, "trash", color=C["danger"],
                    hover=C["danger_soft"], width=110).pack(side="left", pady=4)
        self.items_total = ctk.CTkLabel(foot, text="", font=font(13, "bold"), text_color=C["text"])
        self.items_total.pack(side="right", padx=14)
        self.items_table = DataTable(box, [
            ("n", "#", 40, "center", False),
            ("product", "Product", 200, "w", True),
            ("qty", "Qty", 70, "e", False),
            ("price", "Rate", 110, "e", False),
            ("amount", "Amount", 120, "e", False),
        ], height=6, empty_text="No items")
        self.items_table.grid(row=1, column=0, sticky="nsew", padx=1, pady=(0, 1))
        self.items_table.on_double(self.edit_item)
        self.items_table.tree.bind("<Delete>", lambda e: self.delete_item())

        nrow = ctk.CTkFrame(card, fg_color="transparent")
        nrow.grid(row=6, column=0, columnspan=4, sticky="ew", padx=18, pady=(0, 12))
        ctk.CTkLabel(nrow, text="Note", font=font(12, "bold"), text_color=C["text"]).pack(side="left")
        self.f_note = Field(nrow, "", "optional note for this bill", required=False, width=200)
        self.f_note.winfo_children()[0].grid_remove()        # no separate label row
        self.f_note.msg.grid_remove()
        self.f_note.entry.configure(height=34)
        self.f_note.pack(side="left", fill="x", expand=True, padx=(10, 0))

        for f in (self.f_phone, self.f_name, self.f_date, self.f_challan, self.f_dispatch, self.f_note):
            f.entry.bind("<KeyRelease>", lambda e: self._mark_dirty(), add="+")

    def _build_right(self, body):
        col = ctk.CTkFrame(body, fg_color="transparent")
        col.grid(row=0, column=1, sticky="nsew", padx=(8, 18), pady=14)
        col.grid_columnconfigure(0, weight=1)
        col.grid_rowconfigure(1, weight=1)
        col.grid_rowconfigure(2, weight=1)

        summ = ctk.CTkFrame(col, fg_color=C["navy"], corner_radius=12)
        summ.grid(row=0, column=0, sticky="ew")
        summ.grid_columnconfigure((0, 1), weight=1)
        self.s_total = self._sum_cell(summ, "Total", 0, 0)
        self.s_paid = self._sum_cell(summ, "Paid", 0, 1)
        self.s_pending = self._sum_cell(summ, "Pending", 1, 0, big=True)
        self.s_days = self._sum_cell(summ, "Pending for", 1, 1)

        pay = Card(col)
        pay.grid(row=1, column=0, sticky="nsew", pady=(12, 0))
        pay.grid_columnconfigure(0, weight=1)
        pay.grid_rowconfigure(1, weight=1)
        ph = ctk.CTkFrame(pay, fg_color="transparent")
        ph.grid(row=0, column=0, sticky="ew", padx=16, pady=(12, 6))
        ctk.CTkLabel(ph, text="", image=icon("wallet", C["primary"], 17)).pack(side="left")
        ctk.CTkLabel(ph, text="Payments", font=font(14, "bold"), text_color=C["text"]).pack(
            side="left", padx=(6, 0))
        self.pay_btn = link_button(ph, "Add Payment", self.add_payment, "plus", width=124)
        self.pay_btn.pack(side="right")
        self.pay_table = DataTable(pay, [
            ("date", "Date", 104, "w", False),
            ("amount", "Amount", 110, "e", False),
            ("note", "Note", 100, "w", True),
        ], height=4, empty_text="No payment received yet")
        self.pay_table.grid(row=1, column=0, sticky="nsew", padx=1)
        pf = ctk.CTkFrame(pay, fg_color="transparent")
        pf.grid(row=2, column=0, sticky="ew", padx=12, pady=(2, 8))
        link_button(pf, "Delete payment", self.delete_payment, "trash", color=C["danger"],
                    hover=C["danger_soft"], width=140).pack(side="left")

        # challan files and saved bills share one box (two tabs)
        att = Card(col)
        att.grid(row=2, column=0, sticky="nsew", pady=(12, 0))
        att.grid_columnconfigure(0, weight=1)
        att.grid_rowconfigure(1, weight=1)
        self.tabs = segmented(att, ["Challan Files", "Saved Bills"], height=32,
                              command=lambda: self._show_tab(self.tabs.get()))
        self.tabs.grid(row=0, column=0, sticky="w", padx=16, pady=(12, 0))
        self.att_panel = AttachmentsPanel(att, self.app, self.bill_id,
                                          on_change=self._attachments_changed, height=4)
        self.att_panel.grid(row=1, column=0, sticky="nsew", padx=16, pady=(8, 12))
        self.docs_panel = SavedBillsPanel(att, self.app, self.bill_id, height=4,
                                          before_generate=lambda: self._unsaved_guard("creating the bill"))
        self.docs_panel.grid(row=1, column=0, sticky="nsew", padx=16, pady=(8, 12))
        self._show_tab("Challan Files")

    def _sum_cell(self, parent, label, r, c, big=False):
        f = ctk.CTkFrame(parent, fg_color="transparent")
        f.grid(row=r, column=c, sticky="w", padx=18, pady=(12 if r == 0 else 2, 2 if r == 0 else 12))
        ctk.CTkLabel(f, text=label, font=font(11), text_color="#AFC3E3").pack(anchor="w")
        v = ctk.CTkLabel(f, text="", font=font(19 if big else 15, "bold"), text_color="white")
        v.pack(anchor="w")
        return v

    # ---------------- data ----------------
    def load(self):
        b = self.db.get_bill(self.bill_id)
        if not b:
            show_error(self, "Bill not found", "This bill no longer exists.")
            self.close()
            return
        self.bill = b
        self.title(f"Bill {format_bill_no(b['bill_no'])} – {b['customer_name']}")
        self.f_phone.set(b["phone_number"] or "")
        self.f_name.set(b["customer_name"])
        self.f_date.set(format_date(b["bill_date"]))
        self.f_challan.set(b["challan_no"] or "")
        self.f_dispatch.set(format_date(b["dispatch_date"]) if b["dispatch_date"] else "")
        self.f_note.set(b["notes"] or "")
        self.seg_deliv.set(b["delivery_status"])
        self.seg_deliv.restyle()
        for f in (self.f_phone, self.f_name, self.f_date, self.f_challan, self.f_dispatch, self.f_note):
            f.clear_error()
        self.items = [{"sale_id": it["sale_id"], "product": it["product_name"],
                       "qty": Decimal(str(it["quantity"])), "price": money(it["unit_price"])}
                      for it in self.db.get_bill_items(self.bill_id)]
        self._editing = None
        self._reset_item_fields()
        self._refresh_items()
        self._refresh_money()
        self._snapshot = self._state()
        self._mark_dirty()

    def _refresh_money(self):
        b = self.db.get_bill(self.bill_id)
        if not b:
            return
        self.bill.update({k: b[k] for k in ("total", "paid", "pending", "status", "pending_days",
                                            "attach_count")})
        self.h_title.configure(text=f"Bill {format_bill_no(b['bill_no'])}")
        self.h_sub.configure(text=f"{b['customer_name']}  •  {b['phone_number'] or 'no phone'}  •  "
                                  f"{format_date(b['bill_date'])}"
                                  + (f"  •  Challan {b['challan_no']}" if b["challan_no"] else ""))
        self.p_status.set(b["status"])
        self.p_deliv.set(b["delivery_status"])
        self.s_total.configure(text=format_amount(b["total"]))
        self.s_paid.configure(text=format_amount(b["paid"]))
        self.s_pending.configure(text=format_amount(b["pending"]),
                                 text_color="#FFD27A" if b["pending"] > 0 else "#9BE7B5")
        self.s_days.configure(text=pending_label(b) or "–")
        pays = self.db.get_payments(self.bill_id)
        self.pays = pays
        self.pay_table.set_rows([(format_date(p["payment_date"]), format_amount(p["amount"]),
                                  p["note"] or "") for p in pays], ids=[p["payment_id"] for p in pays])
        self.pay_btn.configure(state="normal" if b["pending"] > 0 else "disabled")

    def _state(self):
        return (self.f_phone.get().strip(), self.f_name.get().strip(), self.f_date.get().strip(),
                self.f_challan.get().strip(), self.f_dispatch.get().strip(),
                self.f_note.get().strip(), self.seg_deliv.get(),
                tuple((i["sale_id"], i["product"], str(i["qty"]), str(i["price"])) for i in self.items))

    def is_dirty(self):
        return getattr(self, "_snapshot", None) is not None and self._state() != self._snapshot

    def _mark_dirty(self):
        if not hasattr(self, "dirty_lbl"):
            return
        dirty = self.is_dirty()
        self.dirty_lbl.configure(text="Unsaved changes" if dirty else "", text_color=C["warning"])
        self.save_btn.configure(state="normal" if dirty else "disabled")

    # ---------------- items ----------------
    def _reset_item_fields(self):
        self.i_product.clear()
        self.i_price.clear()
        self.i_qty.set("1")
        self.i_qty.clear_error()
        self._editing = None
        self.add_item_btn.configure(text="Add Item")

    def _refresh_items(self):
        rows = []
        for n, it in enumerate(self.items, start=1):
            rows.append((n, it["product"] + ("   (new)" if it["sale_id"] is None else ""),
                         format_qty(it["qty"]), format_amount(it["price"]),
                         format_amount(line_total(it["qty"], it["price"]))))
        self.items_table.set_rows(rows)
        total = sum((line_total(i["qty"], i["price"]) for i in self.items), Decimal("0"))
        self.items_total.configure(text=f"{len(self.items)} item(s)   •   Total {format_amount(total)}")
        self._mark_dirty()

    def _sel_index(self):
        sel = self.items_table.tree.selection()
        return self.items_table.tree.index(sel[0]) if sel else None

    def add_item(self, product=None, qty=None, price=None):
        if product is not None:
            self.i_product.set(product)
            self.i_qty.set(str(qty if qty is not None else 1))
            self.i_price.set(str(price))
        bad = []
        try:
            p = normalize_name(self.i_product.get(), "Product name")
        except ValidationError as exc:
            self.i_product.error(str(exc))
            bad.append(self.i_product)
        try:
            q = parse_quantity(self.i_qty.get())
        except ValidationError as exc:
            self.i_qty.error("Invalid qty.")
            bad.append(self.i_qty)
        try:
            pr = parse_price(self.i_price.get())
        except ValidationError as exc:
            self.i_price.error("Enter the rate.")
            bad.append(self.i_price)
        if bad:
            bad[0].focus()
            return False
        if self._editing is not None:
            self.items[self._editing].update(product=p, qty=q, price=pr)
        else:
            self.items.append({"sale_id": None, "product": p, "qty": q, "price": pr})
        self._reset_item_fields()
        self._refresh_items()
        self.i_product.focus()
        return True

    def edit_item(self):
        idx = self._sel_index()
        if idx is None:
            return False
        it = self.items[idx]
        self._editing = idx
        self.i_product.set(it["product"])
        self.i_qty.set(format_qty(it["qty"]))
        self.i_price.set(str(it["price"]))
        self.add_item_btn.configure(text="Update Item")
        self.i_price.focus()
        return True

    def delete_item(self, confirmed=None):
        idx = self._sel_index()
        if idx is None:
            show_info(self, "Select an item", "Click an item in the list first.")
            return False
        if len(self.items) <= 1:
            show_info(self, "Only item on the bill",
                      "A bill needs at least one item. To cancel the whole order, use Delete Bill.")
            return False
        it = self.items[idx]
        if confirmed is None:
            confirmed = ask_confirm(self, "Delete item?",
                                    f"Are you sure you want to delete this entry?\n\n{it['product']}  "
                                    f"({format_qty(it['qty'])} × {format_amount(it['price'])})",
                                    confirm_text="Delete", danger=True,
                                    detail="It is removed when you click Save Changes, and kept "
                                           "in the Recycle Bin.")
        if not confirmed:
            return False
        self.items.pop(idx)
        if self._editing is not None:
            self._reset_item_fields()
        self._refresh_items()
        return True

    # ---------------- actions ----------------
    def save(self):
        if not self.is_dirty():
            return None
        if self.i_product.get().strip() or self.i_price.get().strip():
            if not self.add_item():
                return None
        errors = False
        try:
            phone = normalize_phone_opt(self.f_phone.get())
        except ValidationError as exc:
            self.f_phone.error(str(exc))
            errors = True
        try:
            name = normalize_name(self.f_name.get())
        except ValidationError as exc:
            self.f_name.error(str(exc))
            errors = True
        if errors:
            return None
        update_name = False
        existing = self.db.get_customer_by_phone(phone) if phone else None
        if existing and existing["customer_name"] != name:
            choice = ask_choice(
                self, "Buyer name is different",
                f"Phone {phone} is saved as “{existing['customer_name']}”.\n"
                f"You entered “{name}”.",
                [("Cancel", None, "secondary"), ("Keep existing", "keep", "secondary"),
                 ("Update name", "update", "primary")],
                detail="Updating the name keeps all of this buyer's history.")
            if choice is None:
                return None
            update_name = choice == "update"
            if not update_name:
                name = existing["customer_name"]
        try:
            res = self.db.update_bill(
                self.bill_id, name, phone, None, self.f_date.get(),
                [(i["sale_id"], i["product"], i["qty"], i["price"]) for i in self.items],
                self.seg_deliv.get(), self.f_challan.get(), self.f_dispatch.get(), self.f_note.get(),
                update_name=update_name)
        except ValidationError as exc:
            msg = str(exc)
            target = {"bill date": self.f_date, "dispatch": self.f_dispatch, "challan": self.f_challan,
                      "note": self.f_note}
            for key, field in target.items():
                if key in msg.lower():
                    field.error(msg)
                    break
            else:
                show_error(self, "Could not save", msg, detail="Nothing was changed.")
            return None
        except sqlite3.Error as exc:
            log.exception("update bill failed")
            show_error(self, "Database error", "The changes could not be saved. Nothing was changed.",
                       detail=str(exc))
            return None
        notify_changed(self.app)
        self.load()
        self.dirty_lbl.configure(text="Saved ✓", text_color=C["success"])
        self.after(2500, self._clear_saved_note)
        return res

    def _clear_saved_note(self):
        try:
            if self.winfo_exists():
                self.dirty_lbl.configure(text_color=C["warning"])
                self._mark_dirty()
        except Exception:  # window already closed
            pass

    def add_payment(self, amount=None, payment_date=None, note=None):
        pid = record_payment(self, self.app, self.bill_id, amount, payment_date, note)
        self._refresh_money()
        return pid

    def delete_payment(self, confirmed=None):
        pid = self.pay_table.selected_id()
        if not pid:
            show_info(self, "Select a payment", "Click a payment in the list first.")
            return False
        p = next(x for x in self.pays if x["payment_id"] == int(pid))
        if confirmed is None:
            confirmed = ask_confirm(self, "Delete payment?",
                                    f"Are you sure you want to delete this entry?\n\n"
                                    f"{format_amount(p['amount'])} received on "
                                    f"{format_date(p['payment_date'])}",
                                    confirm_text="Delete", danger=True,
                                    detail="The pending balance goes up again. The payment is kept "
                                           "in the Recycle Bin.")
        if not confirmed:
            return False
        try:
            self.db.delete_payment(int(pid))
        except (ValidationError, sqlite3.Error) as exc:
            show_error(self, "Could not delete", str(exc))
            return False
        notify_changed(self.app)
        self._refresh_money()
        return True

    def _attachments_changed(self):
        notify_changed(self.app)

    def _unsaved_guard(self, action):
        if not self.is_dirty():
            return True
        choice = ask_choice(self, "Unsaved changes",
                            f"Save your changes before {action}?",
                            [("Cancel", None, "secondary"), ("Don't Save", "discard", "secondary"),
                             ("Save", "save", "primary")])
        if choice is None:
            return False
        if choice == "save":
            return self.save() is not None
        self.load()
        return True

    def _show_tab(self, name):
        if self.tabs.get() != name:
            self.tabs.set(name)
            self.tabs.restyle()
        if name == "Saved Bills":
            self.att_panel.grid_remove()
            self.docs_panel.grid()
        else:
            self.docs_panel.grid_remove()
            self.att_panel.grid()

    def final_pdf(self, approve=None, open_file=True):
        """Generate Bill: preview, then Approve & Save."""
        self._show_tab("Saved Bills")
        return self.docs_panel.generate(approve=approve, open_file=open_file)

    def delete(self, confirmed=None):
        if delete_bill(self, self.app, self.bill_id, confirmed=confirmed):
            self._snapshot = None
            self.close()
            return True
        return False

    def close(self, result=None, force=False):
        if not force and self.is_dirty():
            if not ask_confirm(self, "Discard changes?",
                               "You have changes that are not saved. Close without saving?",
                               confirm_text="Discard", danger=True):
                return
        cb = self.on_close
        super().close(result)
        if cb:
            cb()
