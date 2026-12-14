"""
amenaExim - New Bill (Add Sales Record) view.

One save = one bill: buyer (phone optional), the items, money
received now, delivery status, challan number and up to 5 challan files.
"""
import logging
import sqlite3
from datetime import date
from decimal import Decimal
from pathlib import Path
from tkinter import filedialog

import customtkinter as ctk

from core import config
from core.database import (DELIVERY_STATUSES, ValidationError, format_amount, format_bill_no,
                      format_date, format_qty, line_total, normalize_name,
                      normalize_phone, normalize_phone_opt, parse_date, parse_paid, parse_price,
                      parse_quantity)
from ui.widgets import (C, Banner, Card, ComboField, DataTable, DateField, Field, IconTile, PageHeader,
                     SectionTitle, ask_choice, auto_wrap, font, human_size, link_button, open_path,
                     primary_button, secondary_button, segmented, show_error, show_info)

log = logging.getLogger("amenaExim.sales")


class SalesView(ctk.CTkFrame):
    def __init__(self, parent, app):
        super().__init__(parent, fg_color="transparent")
        self.app = app
        self._lookup_job = None
        self.files = []          # challan files chosen for the next save
        self.items = []          # list of (product, Decimal qty, Decimal price)
        self.last_result = None
        self.grid_columnconfigure(0, weight=5, minsize=560)
        self.grid_columnconfigure(1, weight=2, minsize=300)
        self.grid_rowconfigure(2, weight=1)

        PageHeader(self, "New Bill", "Record what a buyer purchased – one save is one bill",
                   right_widget_factory=self._header_buttons).grid(
            row=0, column=0, columnspan=2, sticky="ew", pady=(0, 12))

        self.banner = Banner(self)
        self.banner.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(0, 12))
        self.banner.grid_remove()

        form = Card(self)
        form.grid(row=2, column=0, sticky="nsew", padx=(0, 9))
        form.grid_columnconfigure((0, 1, 2, 3), weight=1, uniform="f")
        form.grid_rowconfigure(6, weight=1)

        # ---- buyer ----
        SectionTitle(form, "Buyer", "user",
                     "Phone is optional – without it, the same name means the same buyer").grid(
            row=0, column=0, columnspan=4, sticky="w", padx=24, pady=(16, 8))
        self.f_phone = Field(form, "Phone Number", "optional", required=False, width=100)
        self.f_phone.grid(row=1, column=0, sticky="ew", padx=(24, 6))
        self.f_name = Field(form, "Buyer Name", "e.g. Sarah Traders", width=100)
        self.f_name.grid(row=1, column=1, columnspan=2, sticky="ew", padx=6)
        self.f_date = DateField(form, "Bill Date", width=94)
        self.f_date.grid(row=1, column=3, sticky="ew", padx=(6, 24))

        ctk.CTkFrame(form, height=1, fg_color=C["border"]).grid(
            row=3, column=0, columnspan=4, sticky="ew", padx=24, pady=(2, 2))

        # ---- items ----
        SectionTitle(form, "Items", "bag").grid(
            row=4, column=0, columnspan=4, sticky="w", padx=24, pady=(8, 6))
        entry_row = ctk.CTkFrame(form, fg_color="transparent")
        entry_row.grid(row=5, column=0, columnspan=4, sticky="ew", padx=24)
        entry_row.grid_columnconfigure(0, weight=4)
        entry_row.grid_columnconfigure(1, weight=1)
        entry_row.grid_columnconfigure(2, weight=2)
        self.f_product = Field(entry_row, "Product Name", "e.g. Basmati Rice 25 kg", width=150)
        self.f_product.grid(row=0, column=0, sticky="ew", padx=(0, 7))
        self.f_qty = Field(entry_row, "Qty", "1", width=60)
        self.f_qty.grid(row=0, column=1, sticky="ew", padx=7)
        self.f_qty.set("1")
        self.f_price = Field(entry_row, "Rate (per unit)", "0.00", hint=f"In {config.CURRENCY_SYMBOL}",
                             width=100)
        self.f_price.grid(row=0, column=2, sticky="ew", padx=7)
        add_box = ctk.CTkFrame(entry_row, fg_color="transparent")
        add_box.grid(row=0, column=3, sticky="n", padx=(7, 0))
        ctk.CTkLabel(add_box, text=" ", font=font(12, "bold")).pack(pady=(0, 4))
        self.add_btn = primary_button(add_box, "Add Item", command=self.add_item, icon_name="plus",
                                      width=120)
        self.add_btn.pack()

        items_card = ctk.CTkFrame(form, fg_color=C["card"], corner_radius=10, border_width=1,
                                  border_color=C["border"])
        items_card.grid(row=6, column=0, columnspan=4, sticky="nsew", padx=24, pady=(2, 0))
        items_card.grid_columnconfigure(0, weight=1)
        items_card.grid_rowconfigure(0, weight=1)
        self.items_table = DataTable(items_card, [
            ("n", "#", 40, "center", False),
            ("product", "Product", 200, "w", True),
            ("qty", "Qty", 70, "e", False),
            ("price", "Rate", 110, "e", False),
            ("amount", "Amount", 120, "e", False),
        ], height=3, empty_text="No items yet – type product, qty and rate, then press Enter")
        self.items_table.grid(row=0, column=0, sticky="nsew", padx=1, pady=(1, 0))
        self.items_table.tree.bind("<Double-1>", lambda e: self.edit_selected_item())
        self.items_table.tree.bind("<Delete>", lambda e: self.remove_selected_item())
        foot = ctk.CTkFrame(items_card, fg_color=C["bg"], corner_radius=0, height=44)
        foot.grid(row=1, column=0, sticky="ew", padx=1, pady=(0, 1))
        link_button(foot, "Edit", self.edit_selected_item, "edit", width=74).pack(side="left", padx=(8, 0), pady=6)
        link_button(foot, "Remove", self.remove_selected_item, "close", color=C["danger"],
                    hover=C["danger_soft"], width=90).pack(side="left", pady=6)
        self.items_total = ctk.CTkLabel(foot, text="", font=font(13, "bold"), text_color=C["text"])
        self.items_total.pack(side="right", padx=14)

        # ---- payment & delivery ----
        pd = ctk.CTkFrame(form, fg_color=C["bg"], corner_radius=10)
        pd.grid(row=7, column=0, columnspan=4, sticky="ew", padx=24, pady=(10, 0))
        pd.grid_columnconfigure((0, 1, 2), weight=1, uniform="pd")
        pay_box = ctk.CTkFrame(pd, fg_color="transparent")
        pay_box.grid(row=0, column=0, sticky="nsew", padx=(14, 6), pady=(10, 2))
        pay_box.grid_columnconfigure(0, weight=1)
        self.f_paid = Field(pay_box, "Amount Received Now", "0", required=False, width=100,
                            hint="Blank = udhaar")
        self.f_paid.grid(row=0, column=0, sticky="ew")
        fb = ctk.CTkFrame(pay_box, fg_color="transparent")
        fb.grid(row=0, column=1, sticky="n", padx=(6, 0))
        ctk.CTkLabel(fb, text=" ", font=font(12, "bold")).pack(pady=(0, 4))
        secondary_button(fb, "Full", command=self.fill_full_payment, width=58, height=40).pack()

        dl = ctk.CTkFrame(pd, fg_color="transparent")
        dl.grid(row=0, column=1, columnspan=2, sticky="nsew", padx=(6, 14), pady=(10, 2))
        ctk.CTkLabel(dl, text="Delivery Status", font=font(12, "bold"), text_color=C["text"],
                     anchor="w").pack(anchor="w", pady=(0, 4))
        self.seg_deliv = segmented(dl, DELIVERY_STATUSES, height=40)
        self.seg_deliv.pack(anchor="w", fill="x")

        self.f_challan = Field(pd, "Challan No.", "optional", required=False, width=100)
        self.f_challan.grid(row=1, column=0, sticky="ew", padx=(14, 6), pady=(0, 8))
        self.f_dispatch = DateField(pd, "Dispatch Date", width=100, required=False,
                                    default_today=False)
        self.f_dispatch.grid(row=1, column=1, sticky="ew", padx=6, pady=(0, 8))
        att = ctk.CTkFrame(pd, fg_color="transparent")
        att.grid(row=1, column=2, sticky="nsew", padx=(6, 14), pady=(0, 8))
        ctk.CTkLabel(att, text="Challan Files (PDF / photo)", font=font(12, "bold"),
                     text_color=C["text"], anchor="w").pack(anchor="w", pady=(0, 4))
        arow = ctk.CTkFrame(att, fg_color="transparent")
        arow.pack(anchor="w", fill="x")
        self.attach_btn = secondary_button(arow, "Attach", command=self.choose_files,
                                           icon_name="paperclip", width=104, height=40)
        self.attach_btn.pack(side="left")
        self.clear_files_btn = link_button(arow, "Clear", self.clear_files, None, color=C["danger"],
                                           hover=C["danger_soft"], width=56)
        self.files_lbl = ctk.CTkLabel(att, text="", font=font(11), text_color=C["text_muted"],
                                      anchor="w", justify="left", wraplength=200)
        self.files_lbl.pack(anchor="w", pady=(2, 0))
        auto_wrap(self.files_lbl, att, reserved=4, minimum=120)

        btns = ctk.CTkFrame(form, fg_color="transparent")
        btns.grid(row=8, column=0, columnspan=4, sticky="ew", padx=24, pady=(10, 16))
        secondary_button(btns, "Rough Estimate", command=self.rough_estimate, icon_name="file",
                         width=160).pack(side="left")
        self.save_btn = primary_button(btns, "Save Bill", command=self.save, icon_name="check",
                                       width=170)
        self.save_btn.pack(side="right")
        secondary_button(btns, "Clear", command=self.clear_all, icon_name="close",
                         width=100).pack(side="right", padx=(0, 10))
        self._refresh_items()
        self._refresh_files()

        # ---------------- buyer panel ----------------
        side = Card(self)
        side.grid(row=2, column=1, sticky="nsew", padx=(9, 0))
        side.grid_columnconfigure(0, weight=1)
        side.grid_rowconfigure(4, weight=1)
        ctk.CTkLabel(side, text="Buyer", font=font(15, "bold"), text_color=C["text"],
                     anchor="w").grid(row=0, column=0, sticky="w", padx=20, pady=(22, 10))
        self.status = ctk.CTkFrame(side, fg_color=C["bg"], corner_radius=10)
        self.status.grid(row=1, column=0, sticky="ew", padx=20)
        self.status.grid_columnconfigure(1, weight=1)
        self.st_icon = IconTile(self.status, "search", color=C["text_muted"], bg=C["card"],
                                size=40, icon_size=20)
        self.st_icon.grid(row=0, column=0, rowspan=2, padx=14, pady=14)
        self.st_title = ctk.CTkLabel(self.status, text="", font=font(13, "bold"),
                                     text_color=C["text"], anchor="w", justify="left", wraplength=180)
        self.st_title.grid(row=0, column=1, sticky="sw", padx=(0, 12), pady=(14, 0))
        self.st_text = ctk.CTkLabel(self.status, text="", font=font(12), anchor="w",
                                    text_color=C["text_muted"], justify="left", wraplength=180)
        self.st_text.grid(row=1, column=1, sticky="nw", padx=(0, 12), pady=(0, 14))
        auto_wrap(self.st_text, self.status, reserved=14 + 40 + 14 + 12 + 6, minimum=100)
        auto_wrap(self.st_title, self.status, reserved=14 + 40 + 14 + 12 + 6, minimum=100)

        self.due_box = ctk.CTkFrame(side, fg_color=C["warning_soft"], corner_radius=10)
        self.due_box.grid(row=2, column=0, sticky="ew", padx=20, pady=(10, 0))
        ctk.CTkLabel(self.due_box, text="Previous balance pending", font=font(11),
                     text_color=C["warning"]).pack(anchor="w", padx=14, pady=(8, 0))
        self.due_lbl = ctk.CTkLabel(self.due_box, text="", font=font(17, "bold"),
                                    text_color=C["warning"])
        self.due_lbl.pack(anchor="w", padx=14, pady=(0, 8))
        self.due_box.grid_remove()

        ctk.CTkLabel(side, text="Recent bills of this buyer", font=font(12, "bold"),
                     text_color=C["text_muted"], anchor="w").grid(
            row=3, column=0, sticky="w", padx=20, pady=(16, 6))
        self.mini = DataTable(side, [
            ("date", "Date", 70, "w", False),
            ("total", "Total", 96, "e", True),
            ("pending", "Pending", 104, "e", False),
        ], height=4, empty_text="No bills yet")
        self.mini.grid(row=4, column=0, sticky="nsew", padx=1, pady=(0, 16))

        # keyboard flow
        order = [self.f_phone, self.f_name, self.f_product, self.f_qty, self.f_price]
        for a, b in zip(order, order[1:]):
            a.entry.bind("<Return>", lambda e, b=b: b.focus())
        self.f_price.entry.bind("<Return>", lambda e: self.add_item())
        for f in (self.f_qty, self.f_price):
            f.entry.bind("<KeyRelease>", lambda e: self._update_line_hint(), add="+")
        self.app.bind("<Control-s>", lambda e: self.save() if self.app.current == "sales" else None,
                      add="+")
        self.f_phone.entry.bind("<KeyRelease>", lambda e: self._schedule_lookup(), add="+")
        self.f_phone.entry.bind("<FocusOut>", lambda e: self.lookup_customer(autofill=True), add="+")
        self.f_name.entry.bind("<KeyRelease>", lambda e: self._schedule_lookup(), add="+")
        self._set_status_idle()

    def _header_buttons(self, parent):
        box = ctk.CTkFrame(parent, fg_color="transparent")
        self.top_save_btn = primary_button(box, "Save Bill  (Ctrl+S)", command=self.save,
                                           icon_name="check", width=190)
        self.top_save_btn.pack(side="right")
        return box

    # ------------------------------------------------------------------
    def on_show(self):
        if not self.has_unsaved_items():
            self.f_date.set_today()
        self.lookup_customer()
        self.after(120, self.f_phone.focus if not self.f_phone.get() else self.f_product.focus)

    def _schedule_lookup(self):
        if self._lookup_job:
            self.after_cancel(self._lookup_job)
        self._lookup_job = self.after(300, self.lookup_customer)

    def _set_status_idle(self):
        self.st_icon.configure(image=_icon("search", C["text_muted"]), fg_color=C["card"])
        self.st_title.configure(text="Enter a phone number or name")
        self.st_text.configure(text="We will check whether this buyer already exists.")
        self.mini.set_rows([])
        self.due_box.grid_remove()

    def lookup_customer(self, autofill=False):
        self._lookup_job = None
        raw = self.f_phone.get()
        db = self.app.db
        if not raw.strip():
            name = self.f_name.get().strip()
            cust = db.find_customer_by_name(name) if name else None
            if not name:
                self._set_status_idle()
            elif cust:
                self._show_buyer(cust, autofill=False)
            else:
                self.st_icon.configure(image=_icon("add", C["primary"]), fg_color=C["primary_soft"])
                self.st_title.configure(text="New buyer (no phone)")
                self.st_text.configure(text="Bills with this exact name will be grouped together.")
                self.mini.set_rows([])
                self.due_box.grid_remove()
            return cust
        try:
            phone = normalize_phone(raw)
        except ValidationError:
            self.st_icon.configure(image=_icon("info", C["text_muted"]), fg_color=C["card"])
            self.st_title.configure(text="Keep typing…")
            self.st_text.configure(text="Enter the full phone number.")
            self.mini.set_rows([])
            self.due_box.grid_remove()
            return None
        cust = db.get_customer_by_phone(phone)
        if cust:
            self._show_buyer(cust, autofill)
        else:
            self.st_icon.configure(image=_icon("add", C["primary"]), fg_color=C["primary_soft"])
            self.st_title.configure(text="New buyer")
            self.st_text.configure(text="This buyer will be created when you save.")
            self.mini.set_rows([])
            self.due_box.grid_remove()
        return cust

    def _show_buyer(self, cust, autofill):
        db = self.app.db
        if True:
            t = db.customer_totals(cust["customer_id"])
            self.st_icon.configure(image=_icon("check_circle", C["success"]), fg_color=C["success_soft"])
            self.st_title.configure(text=cust["customer_name"])
            self.st_text.configure(
                text=f"Existing buyer • {t['bills']} bill(s)\n"
                     f"{cust['phone_number'] or 'No phone saved'} • Total {format_amount(t['total'])}")
            bills = db.list_bills(customer_id=cust["customer_id"])[:20]
            self.mini.set_rows([(_short_date(b["bill_date"]), format_amount(b["total"]),
                                 format_amount(b["pending"]) if b["pending"] > 0 else "Paid")
                                for b in bills])
            if t["pending"] > 0:
                self.due_lbl.configure(text=f"{format_amount(t['pending'])}  ({t['unpaid_bills']} bill"
                                            f"{'s' if t['unpaid_bills'] != 1 else ''})")
                self.due_box.grid()
            else:
                self.due_box.grid_remove()
            if autofill and not self.f_name.get().strip():
                self.f_name.set(cust["customer_name"])

    # ------------------------------------------------------------------
    # item list
    # ------------------------------------------------------------------
    def _validate_item_fields(self):
        failed = []
        try:
            product = normalize_name(self.f_product.get(), "Product name")
            self.f_product.clear_error()
        except ValidationError as exc:
            self.f_product.error(str(exc))
            failed.append(self.f_product)
        try:
            qty = parse_quantity(self.f_qty.get())
            self.f_qty.clear_error()
        except ValidationError as exc:
            self.f_qty.error(_short_err(exc))
            failed.append(self.f_qty)
        try:
            price = parse_price(self.f_price.get())
            self.f_price.clear_error()
        except ValidationError as exc:
            self.f_price.error(_short_err(exc))
            failed.append(self.f_price)
        if failed:
            failed[0].focus()
            return None
        return product, qty, price

    def _item_fields_empty(self):
        return not self.f_product.get().strip() and not self.f_price.get().strip()

    def _reset_item_fields(self):
        self.f_product.clear()
        self.f_price.clear()
        self.f_qty.set("1")
        self.f_qty.clear_error()
        self._update_line_hint()

    def _update_line_hint(self):
        try:
            total = line_total(parse_quantity(self.f_qty.get()), parse_price(self.f_price.get()))
            hint = f"Line total {format_amount(total)}"
        except ValidationError:
            hint = f"In {config.CURRENCY_SYMBOL}"
        self.f_price._hint = hint
        if self.f_price.msg.cget("text_color") != C["danger"]:
            self.f_price.msg.configure(text=hint, text_color=C["primary"] if hint.startswith("Line")
                                       else C["text_muted"])

    def add_item(self, product=None, price=None, qty=None):
        if product is not None:
            self.f_product.set(product)
            self.f_price.set(str(price))
            self.f_qty.set(str(qty if qty is not None else 1))
        item = self._validate_item_fields()
        if item is None:
            return False
        self.items.append(item)
        self._reset_item_fields()
        self._refresh_items(select_last=True)
        self.f_product.focus()
        return True

    def _refresh_items(self, select_last=False):
        self.items_table.set_rows([(i, p, format_qty(q), format_amount(pr),
                                    format_amount(line_total(q, pr)))
                                   for i, (p, q, pr) in enumerate(self.items, start=1)])
        n = len(self.items)
        total = self.order_total()
        self.items_total.configure(
            text=f"{n} item{'s' if n != 1 else ''}   •   Bill total {format_amount(total)}" if n
            else "")
        self.save_btn.configure(text=f"Save Bill ({n} items)" if n > 1 else "Save Bill")
        kids = self.items_table.tree.get_children()
        if select_last and kids:
            self.items_table.tree.see(kids[-1])

    def order_total(self):
        return sum((line_total(q, pr) for _, q, pr in self.items), Decimal("0"))

    def _selected_index(self):
        sel = self.items_table.tree.selection()
        if not sel:
            return None
        return self.items_table.tree.index(sel[0])

    def remove_selected_item(self):
        idx = self._selected_index()
        if idx is None:
            if self.items:
                self.banner.show("Select an item in the list first.", "info", seconds=3)
            return None
        removed = self.items.pop(idx)
        self._refresh_items()
        return removed

    def edit_selected_item(self):
        idx = self._selected_index()
        if idx is None:
            return None
        if not self._item_fields_empty():
            self.banner.show("Add or clear the product you are typing before editing another item.",
                             "warning", seconds=5)
            return None
        product, qty, price = self.items.pop(idx)
        self._refresh_items()
        self.f_product.set(product)
        self.f_qty.set(format_qty(qty))
        self.f_price.set(f"{price}")
        self._update_line_hint()
        self.f_price.focus()
        return product

    def has_unsaved_items(self):
        return bool(self.items) or not self._item_fields_empty() or bool(self.files)

    # ------------------------------------------------------------------
    # payment / files
    # ------------------------------------------------------------------
    def fill_full_payment(self):
        total = self.order_total()
        if not self._item_fields_empty():
            item = self._validate_item_fields()
            if item:
                total += line_total(item[1], item[2])
        self.f_paid.set(f"{total}" if total > 0 else "")
        self.f_paid.clear_error()

    def choose_files(self, paths=None):
        free = config.MAX_ATTACHMENTS_PER_BILL - len(self.files)
        if free <= 0:
            show_info(self, "Limit reached",
                      f"You can attach at most {config.MAX_ATTACHMENTS_PER_BILL} files to one bill.")
            return 0
        if paths is None:
            from ui.bill_actions import FILE_TYPES
            paths = filedialog.askopenfilenames(parent=self, title="Attach challan (PDF or image)",
                                                filetypes=FILE_TYPES)
            if not paths:
                return 0
        added, problems = 0, []
        for p in paths:
            if len(self.files) >= config.MAX_ATTACHMENTS_PER_BILL:
                problems.append(f"Only {config.MAX_ATTACHMENTS_PER_BILL} files allowed – "
                                f"{Path(p).name} was skipped.")
                continue
            try:
                self.app.db._check_attachment_file(p)
            except ValidationError as exc:
                problems.append(str(exc))
                continue
            if str(Path(p)) not in self.files:
                self.files.append(str(Path(p)))
                added += 1
        self._refresh_files()
        if problems:
            show_info(self, "Some files were not added", "\n".join(problems[:6]))
        return added

    def clear_files(self):
        self.files = []
        self._refresh_files()

    def _refresh_files(self):
        n = len(self.files)
        self.attach_btn.configure(text=f"Attach ({n}/{config.MAX_ATTACHMENTS_PER_BILL})" if n
                                  else "Attach")
        if n:
            self.files_lbl.configure(text=", ".join(Path(f).name for f in self.files))
            self.clear_files_btn.pack(side="left", padx=(4, 0))
        else:
            self.files_lbl.configure(text=f"Up to {config.MAX_ATTACHMENTS_PER_BILL} files")
            self.clear_files_btn.pack_forget()

    # ------------------------------------------------------------------
    # rough estimate (unsaved)
    # ------------------------------------------------------------------
    def rough_estimate(self):
        items = list(self.items)
        if not self._item_fields_empty():
            pending = self._validate_item_fields()
            if pending is None:
                return None
            items.append(pending)
        if not items:
            self.f_product.error("Add at least one item.")
            return None
        name = self.f_name.get().strip() or "Customer"
        phone = self.f_phone.get().strip()
        prev = 0.0
        try:
            cust = self.app.db.find_customer(name, normalize_phone_opt(phone))
            if cust:
                prev = self.app.db.previous_balance(cust["customer_id"])
                name = self.f_name.get().strip() or cust["customer_name"]
        except ValidationError:
            pass
        try:
            bdate = parse_date(self.f_date.get(), "Bill date")
        except ValidationError:
            bdate = date.today()
        try:
            paid = parse_paid(self.f_paid.get())
        except ValidationError:
            paid = Decimal("0")
        rows = [{"product_name": p, "quantity": q, "unit_price": pr, "amount": line_total(q, pr)}
                for p, q, pr in items]
        bill = {"bill_no": None, "bill_date": bdate.strftime(config.DB_DATE_FORMAT),
                "customer_name": name, "phone_number": phone,
                "total": sum((r["amount"] for r in rows), Decimal("0")), "paid": paid}
        try:
            from core.pdf_bills import rough_estimate_pdf
            path = rough_estimate_pdf(bill, rows, prev, self.app.db.get_settings())
        except (OSError, RuntimeError, ValueError) as exc:
            log.exception("rough estimate failed")
            show_error(self, "Could not create PDF", str(exc))
            return None
        open_path(path)
        self.banner.show("Rough estimate created (not saved as a bill).", "info", seconds=5)
        return path

    # ------------------------------------------------------------------
    # save
    # ------------------------------------------------------------------
    def save(self):
        errors = False
        values = {}
        for key, field, fn in (("phone", self.f_phone, normalize_phone_opt),
                               ("name", self.f_name, normalize_name),
                               ("date", self.f_date, lambda v: parse_date(v, "Bill date"))):
            try:
                values[key] = fn(field.get())
                field.clear_error()
            except ValidationError as exc:
                field.error(str(exc))
                errors = True
        pending = None
        if not self._item_fields_empty():
            pending = self._validate_item_fields()
            if pending is None:
                errors = True
        elif not self.items:
            self.f_product.error("Add at least one item.")
            errors = True
        total = self.order_total() + (line_total(pending[1], pending[2]) if pending else 0)
        try:
            values["paid"] = parse_paid(self.f_paid.get())
            if values["paid"] > total and total > 0:
                raise ValidationError("More than the bill total.")
            self.f_paid.clear_error()
        except ValidationError as exc:
            self.f_paid.error(str(exc))
            errors = True
        try:
            from core.database import parse_optional_date
            dd = parse_optional_date(self.f_dispatch.get(), "Dispatch date")
            if dd and "date" in values and dd < values["date"]:
                raise ValidationError("Before the bill date.")
            values["dispatch"] = dd
            self.f_dispatch.clear_error()
        except ValidationError as exc:
            self.f_dispatch.error(str(exc))
            errors = True
        if errors:
            self.banner.show("Please correct the highlighted fields.", "error", seconds=5)
            for f in (self.f_phone, self.f_name, self.f_date, self.f_product,
                      self.f_qty, self.f_price, self.f_paid, self.f_dispatch):
                if f.msg.cget("text_color") == C["danger"]:
                    f.focus()
                    break
            return None
        if pending:                       # typed but not yet added -> include it
            self.items.append(pending)
            self._reset_item_fields()
            self._refresh_items()

        db = self.app.db
        update_name = False
        existing = db.get_customer_by_phone(values["phone"]) if values["phone"] else None
        if existing and existing["customer_name"] != values["name"]:
            choice = ask_choice(
                self, "Buyer name is different",
                f"Phone {values['phone']} is already saved as “{existing['customer_name']}”.\n"
                f"You entered “{values['name']}”.",
                [("Cancel", None, "secondary"),
                 (f"Keep “{_short(existing['customer_name'])}”", "keep", "secondary"),
                 ("Update name", "update", "primary")],
                detail="Updating the name keeps all of this buyer's history.")
            if choice is None:
                return None
            update_name = choice == "update"
            if not update_name:
                self.f_name.set(existing["customer_name"])
                values["name"] = existing["customer_name"]
        try:
            res = db.create_bill(values["name"], values["phone"], list(self.items), values["date"],
                                 paid_now=values["paid"],
                                 delivery_status=self.seg_deliv.get(),
                                 challan_no=self.f_challan.get(), dispatch_date=values["dispatch"],
                                 attachments=list(self.files), update_name=update_name)
        except ValidationError as exc:
            show_error(self, "Could not save", str(exc), detail="Nothing was saved.")
            return None
        except (sqlite3.Error, OSError) as exc:
            log.exception("Database error while saving bill")
            show_error(self, "Database error",
                       "The bill could not be saved. Nothing was changed.", detail=str(exc))
            return None

        n = len(res["sale_ids"])
        who = values["name"] + (" (new buyer)" if res["customer_created"] else "")
        if res["name_updated"]:
            who += " – name updated"
        due = res["total"] - res["paid"]
        money_txt = ("fully paid" if due <= 0 else
                     f"{format_amount(due)} pending" if res["paid"] > 0 else "udhaar (nothing paid)")
        files_txt = f"  •  {len(self.files)} file(s)" if self.files else ""
        self.banner.show(f"Saved bill {format_bill_no(res['bill_no'])}: {n} item{'s' if n != 1 else ''}, "
                         f"{format_amount(res['total'])}, {money_txt}{files_txt}  •  {who}",
                         "success", seconds=9)
        res["sale_id"] = res["sale_ids"][0]
        self.last_result = res
        # keep the buyer, clear the purchase
        self.items = []
        self._refresh_items()
        self.f_name.set(values["name"])
        self.f_phone.set(values["phone"] or "")
        self._reset_item_fields()
        self._reset_bill_extras()
        self.f_date.set_today()
        self.lookup_customer()
        self.app.data_changed()
        self.f_product.focus()
        return res

    def _reset_bill_extras(self):
        self.f_paid.clear()
        self.f_challan.clear()
        self.f_dispatch.clear()
        self.seg_deliv.set(DELIVERY_STATUSES[0])
        self.seg_deliv.restyle()
        self.files = []
        self._refresh_files()

    def clear_all(self):
        for f in (self.f_phone, self.f_name):
            f.clear()
        self._reset_item_fields()
        self._reset_bill_extras()
        self.items = []
        self._refresh_items()
        self.f_date.set_today()
        self.banner.hide()
        self._set_status_idle()
        self.f_phone.focus()

    def fill(self, phone="", name="", product="", price="", purchase_date=None, qty=1, party=""):
        """Used by the automated self-test."""
        self.f_phone.set(phone)
        self.f_name.set(name)
        self.f_product.set(product)
        self.f_price.set(str(price))
        self.f_qty.set(str(qty))
        if purchase_date:
            self.f_date.set(purchase_date)
        else:
            self.f_date.set_today()
        self.lookup_customer()


def _short_date(db_value):
    from core.database import from_db_date
    d = from_db_date(db_value)
    return d.strftime("%d-%m-%y") if d else ""


def _short_err(exc):
    text = str(exc)
    return text.split(",")[0].rstrip(".") + "." if len(text) > 34 else text


def _short(text, n=18):
    return text if len(text) <= n else text[: n - 1] + "…"


def _icon(name, color):
    from ui.icons import icon
    return icon(name, color, 20)
