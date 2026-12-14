"""
amenaExim - Customer History with smart dual search.

* Search a buyer by phone (full or partial) or by name.
* Shows every bill of the buyer with combined total, paid and pending balance.
"""
import logging
import sqlite3

import customtkinter as ctk

from ui import bill_actions as BA
from ui.bills_view import BillsPanel
from core.database import ValidationError, format_amount, format_bill_no, format_date, format_qty
from ui.icons import icon
from ui.widgets import (C, Card, DataTable, Field, IconTile, Modal, PageHeader, ask_confirm, font,
                     footer_bar,
                     link_button, primary_button, secondary_button, segmented, show_error,
                     show_info, show_success)

log = logging.getLogger("amenaExim.search")

BUYER_KEYS = ["bill", "date", "items", "total", "paid", "pending", "status", "days",
              "delivery", "files"]


class CustomerSearchView(ctk.CTkFrame):
    def __init__(self, parent, app):
        super().__init__(parent, fg_color="transparent")
        self.app = app
        self.current = None          # {"kind": "buyer"/"party", "key": id or name, ...}
        self.matches = []
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        PageHeader(self, "Customer History",
                   "Search a buyer by name or phone to see all their bills",
                   right_widget_factory=lambda p: secondary_button(
                       p, "Back to Dashboard", command=lambda: app.show("dashboard"),
                       icon_name="back", width=180)).grid(row=0, column=0, sticky="ew", pady=(0, 16))

        bar = Card(self)
        bar.grid(row=1, column=0, sticky="ew")
        bar.grid_columnconfigure((0, 1), weight=1)
        self.f_phone = Field(bar, "Phone Number", "Full or partial phone number (buyer)",
                             required=False)
        self.f_phone.grid(row=0, column=0, sticky="ew", padx=(22, 9), pady=(18, 6))
        self.f_name = Field(bar, "Buyer Name", "e.g. Sarah Traders",
                            required=False)
        self.f_name.grid(row=0, column=1, sticky="ew", padx=9, pady=(18, 6))
        btns = ctk.CTkFrame(bar, fg_color="transparent")
        btns.grid(row=0, column=2, sticky="w", padx=(9, 22), pady=(18, 6))
        ctk.CTkLabel(btns, text=" ", font=font(12, "bold")).pack(anchor="w", pady=(0, 4))
        row = ctk.CTkFrame(btns, fg_color="transparent")
        row.pack(anchor="w")
        primary_button(row, "Search", command=self.search, icon_name="search", width=120).pack(
            side="left", padx=(0, 8))
        secondary_button(row, "Clear", command=self.clear, icon_name="close", width=100).pack(side="left")
        ctk.CTkLabel(btns, text="", height=18).pack()
        for f in (self.f_phone, self.f_name):
            f.entry.bind("<Return>", lambda e: self.search())

        self.results = ctk.CTkFrame(self, fg_color="transparent")
        self.results.grid(row=2, column=0, sticky="nsew", pady=(16, 0))
        self.results.grid_columnconfigure(0, weight=1)
        self.results.grid_rowconfigure(1, weight=1)

        # -- message state --
        self.msg_card = Card(self.results)
        self.msg_card.grid_columnconfigure(0, weight=1)
        self.msg_card.grid_rowconfigure((0, 4), weight=1)
        self.msg_icon = IconTile(self.msg_card, "search", size=64, icon_size=30)
        self.msg_icon.grid(row=1, column=0, pady=(30, 14))
        self.msg_title = ctk.CTkLabel(self.msg_card, text="", font=font(16, "bold"), text_color=C["text"])
        self.msg_title.grid(row=2, column=0)
        self.msg_text = ctk.CTkLabel(self.msg_card, text="", font=font(13), text_color=C["text_muted"],
                                     wraplength=560, justify="center")
        self.msg_text.grid(row=3, column=0, pady=(4, 30))

        # -- info card --
        self.info = Card(self.results)
        self.info.grid_columnconfigure(1, weight=1)
        av = ctk.CTkFrame(self.info, width=56, height=56, corner_radius=28, fg_color=C["navy"])
        av.grid(row=0, column=0, rowspan=2, padx=(22, 16), pady=18)
        av.pack_propagate(False)
        self.avatar_frame = av
        self.avatar = ctk.CTkLabel(av, text="", text_color="white", font=font(18, "bold"))
        self.avatar.place(relx=0.5, rely=0.5, anchor="center")
        name_row = ctk.CTkFrame(self.info, fg_color="transparent")
        name_row.grid(row=0, column=1, sticky="sw", pady=(18, 0))
        self.lbl_name = ctk.CTkLabel(name_row, text="", font=font(19, "bold"), text_color=C["text"])
        self.lbl_name.pack(side="left")
        self.kind_pill = ctk.CTkLabel(name_row, text="", font=font(11, "bold"), corner_radius=10,
                                      height=22)
        self.kind_pill.pack(side="left", padx=(10, 0))
        self.rename_btn = link_button(name_row, "Edit details", self.rename_customer, "edit", width=110)
        self.rename_btn.pack(side="left", padx=(6, 0))
        # only for buyers with no bills (e.g. after their bills were deleted)
        self.delete_btn = link_button(name_row, "Delete buyer", self.delete_buyer, "trash", width=120,
                                      color=C["danger"], hover=C["danger_soft"])
        self.lbl_phone = ctk.CTkLabel(self.info, text="", font=font(13), text_color=C["text_muted"],
                                      anchor="w", justify="left")
        self.lbl_phone.grid(row=1, column=1, sticky="nw", pady=(0, 18))
        stats = ctk.CTkFrame(self.info, fg_color="transparent")
        stats.grid(row=0, column=2, rowspan=2, padx=(0, 16), pady=14, sticky="e")
        self.st_bills = self._stat(stats, "Bills / Items", C["bg"], C["text"])
        self.st_total = self._stat(stats, "Total Purchases", C["primary_soft"], C["primary"])
        self.st_paid = self._stat(stats, "Paid", C["success_soft"], C["success"])
        self.st_pending = self._stat(stats, "Pending Balance", C["navy"], "white", muted="#AFC3E3")
        for i, w in enumerate((self.st_bills, self.st_total, self.st_paid, self.st_pending)):
            w.grid(row=0, column=i, padx=(0 if i == 0 else 8, 0), sticky="ns")

        # -- history card --
        self.hist_card = Card(self.results)
        self.hist_card.grid_columnconfigure(0, weight=1)
        self.hist_card.grid_rowconfigure(1, weight=1)
        hh = ctk.CTkFrame(self.hist_card, fg_color="transparent")
        hh.grid(row=0, column=0, sticky="ew", padx=18, pady=(12, 8))
        self.seg_view = segmented(hh, ["Bills", "Items"], command=self._switch_view, width=180)
        self.seg_view.pack(side="left")
        self.hist_count = ctk.CTkLabel(hh, text="", font=font(12), text_color=C["text_muted"])
        self.hist_count.pack(side="left", padx=(12, 0))
        self.hist_back = secondary_button(hh, "Back to matches", command=self.show_matches,
                                          icon_name="back", width=160, height=32)
        self.bills_buyer = BillsPanel(self.hist_card, app, BUYER_KEYS, on_changed=self.reload,
                                      height=7, empty_text="No bills yet.")
        self.bills_party = self.bills_buyer       # Party was removed in v2.1
        self.items_box = ctk.CTkFrame(self.hist_card, fg_color="transparent")
        self.items_box.grid_columnconfigure(0, weight=1)
        self.items_box.grid_rowconfigure(0, weight=1)
        self.items = DataTable(self.items_box, [
            ("n", "#", 46, "center", False),
            ("date", "Purchase Date", 110, "w", False),
            ("bill", "Bill", 70, "w", False),
            ("product", "Product Name", 220, "w", True),
            ("qty", "Qty", 70, "e", False),
            ("price", "Rate", 110, "e", False),
            ("amount", "Amount", 120, "e", False),
        ], height=7, empty_text="No purchases yet.")
        self.items.grid(row=0, column=0, sticky="nsew")
        self.items.on_double(self.open_item_bill)
        ib = ctk.CTkFrame(self.items_box, fg_color=C["bg"], corner_radius=0)
        ib.grid(row=1, column=0, sticky="ew")
        link_button(ib, "Open bill", self.open_item_bill, "edit", width=100).pack(side="left", padx=(8, 0), pady=6)
        link_button(ib, "Delete item (order cancelled)", self.delete_item, "trash", color=C["danger"],
                    hover=C["danger_soft"], width=230).pack(side="left", pady=6)

        # -- matches card --
        self.match_card = Card(self.results)
        self.match_card.grid_columnconfigure(0, weight=1)
        self.match_card.grid_rowconfigure(1, weight=1)
        mh = ctk.CTkFrame(self.match_card, fg_color="transparent")
        mh.grid(row=0, column=0, sticky="ew", padx=22, pady=(16, 10))
        self.match_title = ctk.CTkLabel(mh, text="", font=font(15, "bold"), text_color=C["text"])
        self.match_title.pack(side="left")
        ctk.CTkLabel(mh, text="Double-click to view history", font=font(12),
                     text_color=C["text_muted"]).pack(side="left", padx=(10, 0))
        primary_button(mh, "View History", command=self.open_selected_match, width=140,
                       height=34).pack(side="right")
        self.match_table = DataTable(self.match_card, [
            ("kind", "Type", 120, "w", False),
            ("name", "Name", 240, "w", True),
            ("phone", "Phone Number", 140, "w", False),
            ("bills", "Bills", 70, "center", False),
            ("total", "Total", 140, "e", False),
            ("pending", "Pending", 140, "e", False),
        ], height=6)
        self.match_table.grid(row=1, column=0, sticky="nsew", padx=1, pady=(0, 14))
        self.match_table.on_double(self.open_selected_match)

        self._show_message("search", "Search for a buyer",
                           "Type a phone number or a name above and press Search.")

    # -- helpers -------------------------------------------------------------
    def _stat(self, parent, label, bg, fg, muted=None):
        box = ctk.CTkFrame(parent, fg_color=bg, corner_radius=10)
        ctk.CTkLabel(box, text=label, font=font(11), text_color=muted or C["text_muted"]).pack(
            anchor="w", padx=14, pady=(10, 0))
        val = ctk.CTkLabel(box, text="", font=font(17, "bold"), text_color=fg)
        val.pack(anchor="w", padx=14, pady=(0, 10))
        box.value = val
        return box

    def _hide_all(self):
        for w in (self.msg_card, self.info, self.hist_card, self.match_card):
            w.grid_remove()

    def _show_message(self, icon_name, title, text, kind="info"):
        self._hide_all()
        color, bg = {"info": (C["primary"], C["primary_soft"]),
                     "warning": (C["warning"], C["warning_soft"])}[kind]
        self.msg_icon.configure(image=icon(icon_name, color, 30), fg_color=bg)
        self.msg_title.configure(text=title)
        self.msg_text.configure(text=text)
        self.msg_card.grid(row=0, column=0, rowspan=2, sticky="nsew")
        self.state = "message"

    # -- actions -------------------------------------------------------------
    def on_show(self):
        if self.current:
            self.reload()
        self.after(120, self.f_phone.focus)

    def search(self, phone=None, name=None):
        if phone is not None:
            self.f_phone.set(phone)
        if name is not None:
            self.f_name.set(name)
        p, n = self.f_phone.get(), self.f_name.get()
        self.f_phone.clear_error()
        self.f_name.clear_error()
        try:
            found = self.app.db.smart_search(name=n, phone=p)
        except ValidationError as exc:
            (self.f_phone if p.strip() else self.f_name).error(str(exc))
            return []
        except sqlite3.Error as exc:
            log.exception("search failed")
            show_error(self, "Database error", "Search could not be completed.", detail=str(exc))
            return []
        self.matches = found
        self.current = None
        if not found:
            what = f"phone number “{p.strip()}”" if p.strip() else f"name “{n.strip()}”"
            self._show_message("alert", "No matching buyer found",
                               f"Nothing was found for {what}.\nCheck the number or try part of "
                               "the name.", kind="warning")
        elif len(found) == 1:
            self.show_entity(found[0])
        else:
            self.show_matches()
        return found

    def show_matches(self):
        self._hide_all()
        self.current = None
        self.match_title.configure(text=f"{len(self.matches)} matches")
        self.match_table.set_rows(
            [("Buyer", m["name"], m["phone"] or "\u2013", m["bills"], format_amount(m["total"]),
              format_amount(m["pending"]) if m["pending"] > 0 else "–") for m in self.matches],
            ids=[f"{m['kind']}|{i}" for i, m in enumerate(self.matches)])
        self.match_card.grid(row=0, column=0, rowspan=2, sticky="nsew")
        kids = self.match_table.tree.get_children()
        if kids:
            self.match_table.tree.selection_set(kids[0])
            self.match_table.tree.focus(kids[0])
        self.state = "matches"

    def open_selected_match(self):
        sel = self.match_table.selected_id()
        if sel:
            self.show_entity(self.matches[int(sel.split("|")[1])], from_matches=True)

    def show_entity(self, entity, from_matches=False):
        self.current = dict(entity)
        self.current["from_matches"] = from_matches or len(self.matches) > 1
        self.reload()

    # kept for compatibility with v1 callers
    def show_customer(self, customer_id, from_matches=False):
        c = self.app.db.get_customer(customer_id)
        if c:
            self.show_entity({"kind": "buyer", "key": customer_id, "name": c["customer_name"],
                              "phone": c["phone_number"]}, from_matches)

    def reload(self):
        cur = self.current
        if not cur:
            return
        db = self.app.db
        if cur["kind"] == "buyer":
            cust = db.get_customer(cur["key"])
            if not cust:
                self._show_message("alert", "Buyer not found",
                                   "This buyer no longer exists (the data may have been restored "
                                   "from a backup).", kind="warning")
                self.current = None
                return
            t = db.customer_totals(cust["customer_id"])
            bills = db.list_bills(customer_id=cust["customer_id"])
            hist = db.get_history(cust["customer_id"])
            name = cust["customer_name"]
            sub = f"Phone  {cust['phone_number']}" if cust["phone_number"] else "No phone number saved"
            self.kind_pill.configure(text="  BUYER  ", fg_color=C["primary_soft"],
                                     text_color=C["primary"])
            self.rename_btn.pack(side="left", padx=(6, 0))
            panel, other = self.bills_buyer, self.bills_party
            item_rows = [(i, format_date(h["purchase_date"]), format_bill_no(h["bill_no"]),
                          h["product_name"], format_qty(h["quantity"]),
                          format_amount(h["unit_price"]), format_amount(h["amount"]))
                         for i, h in enumerate(hist, start=1)]
        else:
            self.current = None
            return
        self._hide_all()
        self.avatar.configure(text=_initials(name))
        self.avatar_frame.configure(fg_color=C["navy"] if cur["kind"] == "buyer" else C["warning"])
        self.lbl_name.configure(text=name)
        self.lbl_phone.configure(text=sub)
        if cur["kind"] == "buyer" and not t["bills"]:
            self.delete_btn.pack(side="left", padx=(2, 0))
        else:
            self.delete_btn.pack_forget()
        self.st_bills.value.configure(text=f"{t['bills']:,} / {t['entries']:,}")
        self.st_total.value.configure(text=format_amount(t["total"]))
        self.st_paid.value.configure(text=format_amount(t["paid"]))
        self.st_pending.value.configure(text=format_amount(t["pending"]))
        self.hist_items = hist
        self.items.set_rows(item_rows, ids=[h["sale_id"] for h in hist])
        self.active_panel = panel
        panel.set_bills(bills)
        self.hist_count.configure(text=f"{len(bills):,} bill{'s' if len(bills) != 1 else ''}, "
                                       f"{len(hist):,} item{'s' if len(hist) != 1 else ''} • newest first")
        if cur.get("from_matches"):
            self.hist_back.pack(side="right")
        else:
            self.hist_back.pack_forget()
        self._switch_view()
        self.info.grid(row=0, column=0, sticky="ew", pady=(0, 14))
        self.hist_card.grid(row=1, column=0, sticky="nsew")
        self.state = "customer"
        self.shown = {"entity": cur, "bills": bills, "history": hist, "totals": t}

    def _switch_view(self):
        if not self.current:
            return
        if self.seg_view.get() == "Bills":
            self.items_box.grid_remove()
            self.active_panel.grid(row=1, column=0, sticky="nsew", padx=1, pady=(0, 1))
        else:
            self.active_panel.grid_remove()
            self.items_box.grid(row=1, column=0, sticky="nsew", padx=1, pady=(0, 1))

    def set_view(self, which):
        self.seg_view.set(which)
        self.seg_view.restyle()
        self._switch_view()

    def _selected_item(self):
        sid = self.items.selected_id()
        if not sid:
            show_info(self, "Select an item", "Click an item in the list first.")
            return None
        return next((h for h in self.hist_items if h["sale_id"] == int(sid)), None)

    def open_item_bill(self):
        h = self._selected_item()
        if h and h.get("bill_id"):
            BA.open_bill(self, self.app, h["bill_id"], on_close=self.reload)

    def delete_item(self, confirmed=None):
        h = self._selected_item()
        if not h:
            return False
        b = self.app.db.get_bill(h["bill_id"]) if h.get("bill_id") else None
        if b and b["item_count"] <= 1:
            if ask_confirm(self, "Only item on the bill",
                           f"“{h['product_name']}” is the only item on bill "
                           f"{format_bill_no(b['bill_no'])}. Delete the whole bill instead?",
                           confirm_text="Delete Bill", danger=True) if confirmed is None else confirmed:
                ok = BA.delete_bill(self, self.app, b["bill_id"], confirmed=True)
                self.reload()
                return ok
            return False
        if confirmed is None:
            confirmed = ask_confirm(
                self, "Delete item?",
                f"Are you sure you want to delete this entry?\n\n{h['product_name']}  "
                f"({format_qty(h['quantity'])} × {format_amount(h['unit_price'])} = "
                f"{format_amount(h['amount'])})" + (f"\nBill {format_bill_no(b['bill_no'])}" if b else ""),
                confirm_text="Delete", danger=True,
                detail="The item is moved to the Recycle Bin and can be restored.")
        if not confirmed:
            return False
        try:
            self.app.db.delete_item(h["sale_id"])
        except (ValidationError, sqlite3.Error) as exc:
            show_error(self, "Could not delete", str(exc))
            return False
        BA.notify_changed(self.app)
        self.reload()
        return True

    def rename_customer(self, name=None, phone=None):
        """Edit the buyer's name and phone number (add a phone later, history is kept)."""
        if not self.current or self.current["kind"] != "buyer":
            return None
        cust = self.app.db.get_customer(self.current["key"])
        if name is None:
            dlg = EditBuyerDialog(self, cust)
            res = dlg.show()
            if not res:
                return None
            name, phone = res
        try:
            upd = self.app.db.update_customer(cust["customer_id"], name, phone)
        except ValidationError as exc:
            show_error(self, "Could not save", str(exc))
            return None
        except sqlite3.Error as exc:
            show_error(self, "Could not save", "The buyer could not be updated.", detail=str(exc))
            return None
        for m in self.matches:
            if m["kind"] == "buyer" and m["key"] == cust["customer_id"]:
                m["name"], m["phone"] = upd["customer_name"], upd["phone_number"]
        self.reload()
        BA.notify_changed(self.app)
        show_success(self, "Buyer updated", f"Saved \u201c{upd['customer_name']}\u201d"
                     + (f" \u2022 {upd['phone_number']}" if upd["phone_number"] else "") + ".",
                     detail="All history is kept.")
        return upd

    def delete_buyer(self, confirmed=None):
        """Remove a buyer who has no bills left (their name will no longer be suggested)."""
        if not self.current or self.current["kind"] != "buyer":
            return False
        cust = self.app.db.get_customer(self.current["key"])
        if not cust:
            return False
        if confirmed is None:
            confirmed = ask_confirm(
                self, "Delete this buyer?",
                f"{cust['customer_name']}" + (f" • {cust['phone_number']}" if cust["phone_number"] else "")
                + "\n\nThis buyer has no bills. Their name and phone will be removed and no longer suggested.",
                confirm_text="Delete buyer", danger=True)
        if not confirmed:
            return False
        try:
            self.app.db.delete_customer(cust["customer_id"])
        except (ValidationError, sqlite3.Error) as exc:
            show_error(self, "Could not delete", str(exc))
            return False
        self.matches = [m for m in self.matches
                        if not (m["kind"] == "buyer" and m["key"] == cust["customer_id"])]
        BA.notify_changed(self.app)
        self.clear()
        show_success(self, "Buyer deleted", f"“{cust['customer_name']}” was removed.")
        return True

    def clear(self):
        self.f_phone.clear()
        self.f_name.clear()
        self.matches = []
        self.current = None
        self._show_message("search", "Search for a buyer",
                           "Type a phone number or a name above and press Search.")
        self.f_phone.focus()

    def reset_after_restore(self):
        self.clear()


def _initials(name):
    parts = [p for p in name.split() if p[:1].isalnum()]
    if not parts:
        return "?"
    return (parts[0][0] + (parts[1][0] if len(parts) > 1 else "")).upper()


class EditBuyerDialog(Modal):
    def __init__(self, parent, cust):
        super().__init__(parent, "Edit buyer", width=440)
        body = ctk.CTkFrame(self, fg_color=C["card"], corner_radius=0)
        body.pack(fill="both", expand=True)
        ctk.CTkLabel(body, text="Edit buyer details", font=font(17, "bold"),
                     text_color=C["text"]).pack(anchor="w", padx=24, pady=(20, 10))
        self.f_name = Field(body, "Buyer Name", "", width=300)
        self.f_name.pack(fill="x", padx=24)
        self.f_name.set(cust["customer_name"])
        self.f_phone = Field(body, "Phone Number", "optional", required=False, width=300)
        self.f_phone.pack(fill="x", padx=24, pady=(4, 16))
        self.f_phone.set(cust["phone_number"] or "")
        bar = footer_bar(self)
        bar.pack(fill="x", side="bottom")
        inner = ctk.CTkFrame(bar, fg_color="transparent")
        inner.pack(side="right", padx=20, pady=14)
        secondary_button(inner, "Cancel", command=self.close, width=100, height=38).pack(side="left")
        primary_button(inner, "Save", command=self._ok, icon_name="check", width=120,
                       height=38).pack(side="left", padx=(10, 0))
        self.bind("<Return>", lambda e: self._ok())

    def _ok(self):
        from core.database import normalize_name, normalize_phone_opt
        try:
            name = normalize_name(self.f_name.get(), "Buyer name")
        except ValidationError as exc:
            self.f_name.error(str(exc))
            return
        try:
            phone = normalize_phone_opt(self.f_phone.get())
        except ValidationError as exc:
            self.f_phone.error(str(exc))
            return
        self.close((name, phone))
