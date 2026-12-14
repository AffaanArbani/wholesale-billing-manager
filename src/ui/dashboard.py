"""
amenaExim - dashboard view.
"""
from datetime import date

import customtkinter as ctk

from core.database import format_amount, format_bill_no, format_date, format_qty
from ui.icons import icon
from ui.date_filter import PeriodFilter
from ui.widgets import C, Card, DataTable, IconTile, PageHeader, auto_wrap, font


class StatCard(Card):
    def __init__(self, parent, title, icon_name, accent=None, soft=None):
        super().__init__(parent)
        self.grid_columnconfigure(1, weight=1)
        IconTile(self, icon_name, color=accent, bg=soft, size=46, icon_size=24).grid(
            row=0, column=0, rowspan=3, padx=(18, 14), pady=22)
        self.title = ctk.CTkLabel(self, text=title, font=font(13), text_color=C["text_muted"],
                                  anchor="w")
        self.title.grid(row=0, column=1, sticky="sw", pady=(20, 0), padx=(0, 16))
        self.value = ctk.CTkLabel(self, text="0", font=font(26, "bold"), text_color=C["text"],
                                  anchor="w", height=34)
        self.value.grid(row=1, column=1, sticky="nw", padx=(0, 16))
        self.caption = ctk.CTkLabel(self, text="", font=font(11), text_color=C["text_light"],
                                    anchor="w", height=16)
        self.caption.grid(row=2, column=1, sticky="nw", pady=(0, 18), padx=(0, 16))

    def set(self, text, caption=None):
        n = len(text)
        size = 26 if n <= 9 else 22 if n <= 12 else 19 if n <= 15 else 16
        self.value.configure(text=text, font=font(size, "bold"))
        if caption is not None:
            self.caption.configure(text=caption)


class ActionCard(Card):
    """Whole card is clickable; arrow button on the right."""

    def __init__(self, parent, title, text, icon_name, command, primary=True):
        super().__init__(parent)
        self.grid_columnconfigure(1, weight=1)
        tile = IconTile(self, icon_name, size=52, icon_size=26,
                        color="#FFFFFF" if primary else C["primary"],
                        bg=C["primary"] if primary else C["primary_soft"])
        tile.grid(row=0, column=0, rowspan=2, padx=(22, 16), pady=22, sticky="n")
        t = ctk.CTkLabel(self, text=title, font=font(16, "bold"), text_color=C["text"], anchor="w",
                         justify="left", wraplength=220)
        t.grid(row=0, column=1, sticky="sw", pady=(22, 0))
        auto_wrap(t, self, reserved=22 + 52 + 16 + 44 + 40 + 10)
        self.desc = ctk.CTkLabel(self, text=text, font=font(12), text_color=C["text_muted"],
                                 anchor="w", justify="left", wraplength=220)
        self.desc.grid(row=1, column=1, sticky="nw", pady=(2, 20))
        auto_wrap(self.desc, self, reserved=22 + 52 + 16 + 44 + 40 + 10)
        self.btn = ctk.CTkButton(
            self, text="", width=44, height=44, corner_radius=12, command=command,
            fg_color=C["primary"] if primary else C["primary_soft"],
            hover_color=C["primary_hover"] if primary else C["row_select"],
            image=icon("chevron_right", "#FFFFFF" if primary else C["primary"], 20))
        self.btn.grid(row=0, column=2, rowspan=2, padx=(10, 22))
        for w in (self, tile, t, self.desc):
            w.configure(cursor="hand2")
            w.bind("<Button-1>", lambda e: command(), add="+")


MAX_ROWS = 5000


class DashboardView(ctk.CTkFrame):
    def __init__(self, parent, app):
        super().__init__(parent, fg_color="transparent")
        self.app = app
        self.grid_columnconfigure((0, 1, 2, 3), weight=1, uniform="stats")
        self.grid_rowconfigure(4, weight=1)

        PageHeader(self, "Dashboard", "Overview of sales, collections and pending udhaar",
                   right_widget_factory=self._date_pill).grid(
            row=0, column=0, columnspan=4, sticky="ew", pady=(0, 18))

        self.filter = PeriodFilter(self, on_change=self.refresh,
                                   years_provider=lambda: self.app.db.sale_years())
        self.filter.grid(row=1, column=0, columnspan=4, sticky="ew", pady=(0, 16))

        self.c_customers = StatCard(self, "Total Customers", "users")
        self.c_amount = StatCard(self, "Total Sales Amount", "money",
                                 accent=C["primary"], soft=C["primary_soft"])
        self.c_paid = StatCard(self, "Collected", "wallet",
                               accent=C["success"], soft=C["success_soft"])
        self.c_pending = StatCard(self, "Pending (Udhaar)", "clock",
                                  accent=C["danger"], soft=C["danger_soft"])
        self.c_sales = self.c_amount          # v1 name kept for the self-test
        for i, card in enumerate((self.c_customers, self.c_amount, self.c_paid, self.c_pending)):
            card.grid(row=2, column=i, sticky="nsew", padx=(0 if i == 0 else 7, 0 if i == 3 else 7))

        actions = ctk.CTkFrame(self, fg_color="transparent")
        actions.grid(row=3, column=0, columnspan=4, sticky="ew", pady=16)
        actions.grid_columnconfigure((0, 1, 2), weight=1, uniform="act")
        ActionCard(actions, "New Bill",
                   "Record items for a buyer, take payment and attach the challan.",
                   "add", lambda: app.show("sales")).grid(row=0, column=0, sticky="nsew", padx=(0, 7))
        ActionCard(actions, "Bills & Udhaar",
                   "See pending balances, record payments, print bills.",
                   "receipt", lambda: app.show("bills"), primary=False).grid(
            row=0, column=1, sticky="nsew", padx=7)
        ActionCard(actions, "Customer History",
                   "Find a buyer by name or phone and see every bill.",
                   "search", lambda: app.show("search"), primary=False).grid(
            row=0, column=2, sticky="nsew", padx=(7, 0))

        recent = Card(self)
        recent.grid(row=4, column=0, columnspan=4, sticky="nsew")
        recent.grid_columnconfigure(0, weight=1)
        recent.grid_rowconfigure(1, weight=1)
        head = ctk.CTkFrame(recent, fg_color="transparent")
        head.grid(row=0, column=0, sticky="ew", padx=22, pady=(18, 12))
        self.table_title = ctk.CTkLabel(head, text="Recent Bills", font=font(15, "bold"),
                                        text_color=C["text"])
        self.table_title.pack(side="left")
        self.table_sub = ctk.CTkLabel(head, text="", font=font(12), text_color=C["text_muted"])
        self.table_sub.pack(side="left", padx=(10, 0))
        ctk.CTkLabel(head, text="Double-click a bill to open it", font=font(11),
                     text_color=C["text_light"]).pack(side="right")
        self.table = DataTable(recent, [
            ("bill", "Bill", 70, "w", False),
            ("date", "Date", 100, "w", False),
            ("customer", "Buyer", 200, "w", True),
            ("items", "Items", 200, "w", True),
            ("total", "Total", 120, "e", False),
            ("pending", "Pending", 120, "e", False),
            ("status", "Status", 80, "center", False),
        ], height=5, empty_text="No bills yet. Click \u201cNew Bill\u201d to add your first entry.")
        self.table.grid(row=1, column=0, sticky="nsew", padx=(1, 1), pady=(0, 14))
        self.table.on_double(self._open_selected)

    def _open_selected(self):
        from ui.bill_actions import open_bill
        bid = self.table.selected_id()
        if bid:
            open_bill(self, self.app, int(bid), on_close=self.refresh)

    def _date_pill(self, parent):
        pill = ctk.CTkFrame(parent, fg_color=C["card"], corner_radius=20, border_width=1,
                            border_color=C["border"])
        ctk.CTkLabel(pill, text="", image=icon("calendar", C["primary"], 16)).pack(
            side="left", padx=(14, 6), pady=8)
        self.date_lbl = ctk.CTkLabel(pill, text="", font=font(12, "bold"), text_color=C["text"])
        self.date_lbl.pack(side="left", padx=(0, 16))
        return pill

    def on_show(self):
        self.filter.refresh_years()
        self.refresh()

    def refresh(self):
        from ui.bill_actions import row_tag
        db = self.app.db
        self.date_lbl.configure(text=date.today().strftime("%A, %d %B %Y"))
        start, end, label = self.filter.period()
        all_time = start is None and end is None
        if all_time:
            s = db.stats()
            self.c_customers.title.configure(text="Total Customers")
            self.c_customers.set(f"{s['customers']:,}", "All time")
            self.c_amount.set(format_amount(s["total"]),
                              f"{s['bills']:,} bills \u2022 {s['sales']:,} entries")
            self.c_paid.set(format_amount(s["paid"]), "All time")
            bills = db.list_bills()
            unpaid = sum(1 for b in bills if b["pending"] > 0)
            self.c_pending.set(format_amount(s["pending"]),
                               f"{unpaid:,} bill{'s' if unpaid != 1 else ''} not fully paid")
            rows = bills[:12]
            self.table_title.configure(text="Recent Bills")
            self.table_sub.configure(text="Latest 12 bills")
            self.table.set_empty_text("No bills yet. Click \u201cNew Bill\u201d to add your first entry.")
        else:
            s = db.period_stats(start, end)
            cap = label if len(label) <= 24 else f"{start:%d-%m-%Y}"
            self.c_customers.title.configure(text="Customers")
            self.c_customers.set(f"{s['customers']:,}", f"Bought in {cap}" if start != end
                                 else f"Bought on {cap}")
            self.c_amount.set(format_amount(s["total"]), f"{s['bills']:,} bills \u2022 {cap}")
            self.c_paid.set(format_amount(s["paid"]), f"On bills of {cap}")
            self.c_pending.set(format_amount(s["pending"]), f"On bills of {cap}")
            rows = db.list_bills(start=start, end=end)[:MAX_ROWS]
            self.table_title.configure(text=f"Bills \u2013 {label}")
            self.table_sub.configure(
                text=f"{s['bills']:,} bill{'' if s['bills'] == 1 else 's'}, newest first")
            self.table.set_empty_text(f"No bills recorded for {label}.")
        self.stats_shown = s
        self.table.set_rows([(format_bill_no(b["bill_no"]), format_date(b["bill_date"]),
                              b["customer_name"], b.get("items_text") or "",
                              format_amount(b["total"]),
                              format_amount(b["pending"]) if b["pending"] > 0 else "\u2013",
                              b["status"]) for b in rows],
                            ids=[b["bill_id"] for b in rows], tags=[row_tag(b) for b in rows])
