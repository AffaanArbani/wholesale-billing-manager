"""
amenaExim - Sales Charts: weekly / monthly sales vs amount collected.

Drawn on a plain Tk canvas (no extra libraries), so it stays fast and offline.
"""
import tkinter as tk
from decimal import Decimal

import customtkinter as ctk

from core import config
from core.database import format_amount
from ui.widgets import C, Card, DataTable, PageHeader, font, segmented


def short_money(v) -> str:
    """₹1.2L / ₹45K style labels for the axis."""
    v = float(v or 0)
    sym = config.CURRENCY_SYMBOL
    if v >= 1e7:
        return f"{sym}{v / 1e7:.1f}Cr".replace(".0Cr", "Cr")
    if v >= 1e5:
        return f"{sym}{v / 1e5:.1f}L".replace(".0L", "L")
    if v >= 1e3:
        return f"{sym}{v / 1e3:.0f}K"
    return f"{sym}{v:.0f}"


def nice_max(v):
    if v <= 0:
        return 1000
    import math
    exp = 10 ** math.floor(math.log10(v))
    for m in (1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10):
        if v <= m * exp:
            return m * exp
    return 10 * exp


class BarChart(tk.Canvas):
    def __init__(self, parent, height=300):
        super().__init__(parent, bg=C["card"], highlightthickness=0, bd=0, height=height)
        self.data = []
        self.bind("<Configure>", lambda e: self.draw())
        self.bind("<Motion>", self._hover)
        self.bind("<Leave>", lambda e: self.delete("tip"))
        self._bars = []

    def set_data(self, data):
        self.data = data
        self.draw()

    def _f(self, size, bold=False):
        scale = ctk.ScalingTracker.get_widget_scaling(self)
        return (config.FONT_FAMILY, -int(size * scale), "bold" if bold else "normal")

    def draw(self):
        self.delete("all")
        self._bars = []
        w, h = self.winfo_width(), self.winfo_height()
        if w < 50 or h < 50 or not self.data:
            return
        s = ctk.ScalingTracker.get_widget_scaling(self)
        left, right, top, bottom = 70 * s, 20 * s, 34 * s, 46 * s
        pw, ph = w - left - right, h - top - bottom
        top_val = nice_max(max(max(d["sales"], d["collected"]) for d in self.data))
        # legend
        lx = left
        for color, text in ((C["chart_sales"], "Sales"), (C["chart_collected"], "Amount collected")):
            self.create_rectangle(lx, 10 * s, lx + 12 * s, 22 * s, fill=color, width=0)
            self.create_text(lx + 18 * s, 16 * s, text=text, anchor="w", fill=C["text"], font=self._f(11))
            lx += (len(text) * 7 + 44) * s
        # grid
        for i in range(5):
            v = top_val * i / 4
            y = top + ph - ph * i / 4
            self.create_line(left, y, left + pw, y, fill=C["border"], dash=(2, 3) if i else ())
            self.create_text(left - 8 * s, y, text=short_money(v), anchor="e", fill=C["text_muted"],
                             font=self._f(10))
        n = len(self.data)
        slot = pw / n
        bw = max(4, min(26 * s, slot * 0.32))
        every = max(1, int(n / max(1, pw / (64 * s))) + (1 if n > 14 else 0))
        for i, d in enumerate(self.data):
            cx = left + slot * (i + 0.5)
            for j, (key, color) in enumerate((("sales", C["chart_sales"]),
                                              ("collected", C["chart_collected"]))):
                val = d[key]
                bh = ph * val / top_val if top_val else 0
                x0 = cx - bw - 1 if j == 0 else cx + 1
                if bh > 0:
                    self.create_rectangle(x0, top + ph - bh, x0 + bw, top + ph, fill=color, width=0)
            self._bars.append((cx - slot / 2, cx + slot / 2, d))
            if i % every == 0 or i == n - 1:
                self.create_text(cx, top + ph + 14 * s, text=d["label"], fill=C["text_muted"],
                                 font=self._f(10))
        self.create_line(left, top + ph, left + pw, top + ph, fill=C["border_strong"])

    def _hover(self, event):
        self.delete("tip")
        for x0, x1, d in self._bars:
            if x0 <= event.x <= x1:
                s = ctk.ScalingTracker.get_widget_scaling(self)
                lines = [f"{d['start']:%d %b %Y} – {d['end']:%d %b %Y}",
                         f"Sales: {format_amount(d['sales'])}",
                         f"Collected: {format_amount(d['collected'])}"]
                tx = min(event.x + 14 * s, self.winfo_width() - 230 * s)
                ty = max(6 * s, event.y - 70 * s)
                t = self.create_text(tx + 10 * s, ty + 8 * s, text="\n".join(lines), anchor="nw",
                                     fill="white", font=self._f(11), tags="tip")
                bx = self.bbox(t)
                r = self.create_rectangle(bx[0] - 8 * s, bx[1] - 6 * s, bx[2] + 8 * s, bx[3] + 6 * s,
                                          fill=C["navy"], width=0, tags="tip")
                self.tag_raise(t, r)
                return


class ReportsView(ctk.CTkFrame):
    def __init__(self, parent, app):
        super().__init__(parent, fg_color="transparent")
        self.app = app
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(3, weight=1)

        PageHeader(self, "Sales Charts", "Sales vs amount collected, to see business trends at a glance"
                   ).grid(row=0, column=0, sticky="ew", pady=(0, 14))

        bar = Card(self)
        bar.grid(row=1, column=0, sticky="ew")
        ctk.CTkLabel(bar, text="Show", font=font(13, "bold"), text_color=C["text"]).pack(
            side="left", padx=(18, 10), pady=12)
        self.seg = segmented(bar, ["Weekly", "Monthly"], command=self.refresh, width=200)
        self.seg.pack(side="left")
        ctk.CTkLabel(bar, text="Period", font=font(13, "bold"), text_color=C["text"]).pack(
            side="left", padx=(20, 10))
        self.seg_n = segmented(bar, ["Last 12", "Last 26", "Last 52"], command=self.refresh, width=240)
        self.seg_n.pack(side="left")
        self.note = ctk.CTkLabel(bar, text="", font=font(12), text_color=C["text_muted"])
        self.note.pack(side="right", padx=18)

        sums = ctk.CTkFrame(self, fg_color="transparent")
        sums.grid(row=2, column=0, sticky="ew", pady=12)
        sums.grid_columnconfigure((0, 1, 2), weight=1, uniform="s")
        self.k_sales = self._kpi(sums, "Sales in period", C["primary"], C["primary_soft"], 0)
        self.k_coll = self._kpi(sums, "Collected in period", C["success"], C["success_soft"], 1)
        self.k_pend = self._kpi(sums, "Total pending now (all bills)", C["danger"], C["danger_soft"], 2)

        card = Card(self)
        card.grid(row=3, column=0, sticky="nsew")
        card.grid_columnconfigure(0, weight=1)
        card.grid_rowconfigure(0, weight=3)
        card.grid_rowconfigure(1, weight=2)
        self.chart = BarChart(card, height=300)
        self.chart.grid(row=0, column=0, sticky="nsew", padx=14, pady=(10, 4))
        self.table = DataTable(card, [
            ("period", "Period", 200, "w", True),
            ("sales", "Sales", 150, "e", False),
            ("coll", "Collected", 150, "e", False),
            ("diff", "Sales − Collected", 170, "e", False),
        ], height=5, empty_text="No data")
        self.table.grid(row=1, column=0, sticky="nsew", padx=1, pady=(0, 1))

    def _kpi(self, parent, label, color, soft, col):
        f = ctk.CTkFrame(parent, fg_color=soft, corner_radius=10)
        f.grid(row=0, column=col, sticky="nsew", padx=(0 if col == 0 else 6, 0 if col == 2 else 6))
        ctk.CTkLabel(f, text=label, font=font(12), text_color=color).pack(anchor="w", padx=16, pady=(10, 0))
        v = ctk.CTkLabel(f, text="", font=font(20, "bold"), text_color=color)
        v.pack(anchor="w", padx=16, pady=(0, 10))
        return v

    def on_show(self):
        self.refresh()

    def refresh(self):
        mode = "weekly" if self.seg.get() == "Weekly" else "monthly"
        n = int(self.seg_n.get().split()[-1])
        if mode == "monthly":
            n = min(n, 24) if n > 12 else n
        data = self.app.db.sales_series(mode, n)
        self.series = data
        self.chart.set_data(data)
        ts = sum((Decimal(str(d["sales"])) for d in data), Decimal("0"))
        tc = sum((Decimal(str(d["collected"])) for d in data), Decimal("0"))
        self.k_sales.configure(text=format_amount(ts))
        self.k_coll.configure(text=format_amount(tc))
        self.k_pend.configure(text=format_amount(self.app.db.stats()["pending"]))
        unit = "weeks" if mode == "weekly" else "months"
        self.note.configure(text=f"{len(data)} {unit}: {data[0]['start']:%d-%m-%Y} to "
                                 f"{data[-1]['end']:%d-%m-%Y}  •  hover a bar for details")
        rows = []
        for d in reversed(data):
            label = (f"Week of {d['start']:%d %b %Y}" if mode == "weekly" else f"{d['start']:%B %Y}")
            rows.append((label, format_amount(d["sales"]), format_amount(d["collected"]),
                         format_amount(d["sales"] - d["collected"])))
        self.table.set_rows(rows)
