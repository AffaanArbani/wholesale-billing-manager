"""
amenaExim - printable bills in the style of the shop's lavender / pink memo pad.

* Rough Estimate  -> "MEMO"  (items, total, previous balance, total due)
* Final Bill      -> "BILL"  (items, total, paid, balance, challan no.)

PDFs are saved in %LOCALAPPDATA%\\amenaExim\\Bills\\ and opened in the default
viewer, where they can be printed. Paper size (A5 memo size or A4) is set in
Export / Backup > Shop Details.
"""
import re
import warnings
from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

from fpdf import FPDF

from core import config
from core.database import _group_indian, format_bill_no, format_date, format_qty, money

warnings.filterwarnings("ignore", message="Dimensions for page format")

# memo-pad colours
LAV = (228, 221, 243)        # lavender fill
LAV_DARK = (206, 194, 233)   # lavender (shaded columns)
PINK = (249, 211, 226)       # pink fill
MAGENTA = (210, 38, 110)     # "MEMO" heading
LINE = (128, 104, 176)       # purple rule lines
INK = (44, 33, 92)           # dark purple text
HAND = (28, 45, 120)         # "handwriting" blue for filled-in values


class _PDF(FPDF):
    def __init__(self, paper="A5"):
        super().__init__(orientation="P", unit="mm", format=paper)
        self.small = paper == "A5"
        self.k_ = 0.80 if self.small else 1.0            # scale for fonts / heights
        m = 8 if self.small else 12
        self.set_margins(m, m, m)
        self.set_auto_page_break(False)
        for style, f in (("", "DejaVuSans.ttf"), ("B", "DejaVuSans-Bold.ttf")):
            self.add_font("Body", style, str(config.resource_path("assets/fonts/" + f)))
        self.add_font("Cond", "B", str(config.resource_path("assets/fonts/DejaVuSansCondensed-Bold.ttf")))
        self.add_font("Script", "BI", str(config.resource_path("assets/fonts/DejaVuSerif-BoldItalic.ttf")))
        self.set_line_width(0.3)

    def fs(self, size):
        return size * self.k_

    def h_(self, mm):
        return mm * self.k_


def _rs_p(value):
    """Split an amount into rupees (Indian grouping) and paise: 1234.5 -> ('1,234', '50')."""
    d = Decimal(str(value or 0)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    rs, p = f"{abs(d):.2f}".split(".")
    rs = _group_indian(rs) if config.INDIAN_DIGIT_GROUPING else f"{int(rs):,}"
    return ("-" if d < 0 else "") + rs, p


def _safe_name(text):
    return re.sub(r"[^A-Za-z0-9_-]+", "_", text or "").strip("_")[:40] or "bill"


def _unique_path(folder: Path, stem: str) -> Path:
    p = folder / f"{stem}.pdf"
    n = 2
    while p.exists():
        try:                      # overwrite if not open in a viewer
            p.unlink()
            break
        except OSError:
            p = folder / f"{stem}_{n}.pdf"
            n += 1
    return p


def _short_date(db_date):
    try:
        return datetime.strptime(db_date, config.DB_DATE_FORMAT).strftime("%d/%m/%y")
    except (TypeError, ValueError):
        return format_date(db_date)


class _Memo:
    """Draws one memo-style document."""

    def __init__(self, pdf, title, settings, bill, items, summary_rows, extra_lines=(), signature=False):
        self.pdf, self.title, self.st, self.bill = pdf, title, settings, bill
        self.items, self.summary, self.extra = items, summary_rows, list(extra_lines)
        self.signature = signature
        w = pdf.epw
        # Quantity | Particulars | Rate | Rs. | P.
        self.cols = [w * 0.15, w * 0.47, w * 0.14, w * 0.165, w * 0.075]
        self.row_h = pdf.h_(8.2)

    # -- pieces ---------------------------------------------------------------
    def header(self, first=True):
        pdf = self.pdf
        x0, y0, w = pdf.l_margin, pdf.t_margin, pdf.epw
        lw, rw = w * 0.58, w * 0.40
        top_h = pdf.h_(31)
        # From box (lavender)
        pdf.set_draw_color(*LINE)
        pdf.set_fill_color(*LAV)
        pdf.rect(x0, y0, lw, top_h, "DF")
        pdf.set_text_color(*INK)
        pdf.set_font("Body", "B", pdf.fs(8.5))
        pdf.set_xy(x0 + 2, y0 + 1.5)
        pdf.cell(20, pdf.h_(4), "From :")
        pdf.set_text_color(*HAND)
        pdf.set_font("Body", "B", pdf.fs(17))
        pdf.set_xy(x0 + 3, y0 + pdf.h_(6))
        pdf.cell(lw - 6, pdf.h_(9), self.st.get("shop_name") or config.DEFAULT_SHOP_NAME)
        pdf.set_font("Body", "", pdf.fs(8))
        pdf.set_text_color(*INK)
        yy = y0 + pdf.h_(16)
        for line in [self.st.get("shop_address", ""), self.st.get("shop_phone", ""),
                     ("GSTIN: " + self.st["shop_gstin"]) if self.st.get("shop_gstin") else ""]:
            if line:
                pdf.set_xy(x0 + 3, yy)
                pdf.cell(lw - 6, pdf.h_(4.2), line[:70])
                yy += pdf.h_(4.4)
        # Title + No./Date box
        rx = x0 + w - rw
        pdf.set_text_color(*MAGENTA)
        pdf.set_font("Body", "B", pdf.fs(30))
        pdf.set_xy(rx, y0 - pdf.h_(1))
        pdf.cell(rw, pdf.h_(12), self.title, align="C")
        bh = top_h - pdf.h_(12.5)
        by = y0 + pdf.h_(12.5)
        pdf.set_fill_color(*PINK)
        pdf.rect(rx, by, rw, bh, "DF")
        pdf.set_text_color(*INK)
        pdf.set_font("Body", "B", pdf.fs(10))
        no = format_bill_no(self.bill.get("bill_no")).lstrip("#") if self.bill.get("bill_no") else ""
        for i, (lab, val) in enumerate((("No. :", no), ("Date :", _short_date(self.bill["bill_date"])))):
            yy = by + pdf.h_(1.5) + i * (bh / 2)
            pdf.set_xy(rx + 2, yy)
            pdf.set_font("Body", "B", pdf.fs(10))
            pdf.set_text_color(*INK)
            pdf.cell(pdf.h_(14), bh / 2 - pdf.h_(3), lab)
            pdf.set_font("Body", "B", pdf.fs(11.5))
            pdf.set_text_color(*HAND)
            pdf.cell(rw - pdf.h_(16), bh / 2 - pdf.h_(3), val)
        # M/s. box
        my = y0 + top_h + pdf.h_(2.5)
        mh = pdf.h_(19)
        pdf.set_draw_color(*LINE)
        pdf.rect(x0, my, w, mh, "D")
        pdf.set_xy(x0 + 2, my + pdf.h_(3))
        pdf.set_text_color(*INK)
        pdf.set_font("Body", "B", pdf.fs(10.5))
        pdf.cell(pdf.h_(12), pdf.h_(6), "M/s.")
        pdf.set_text_color(*HAND)
        pdf.set_font("Body", "B", pdf.fs(12.5))
        pdf.cell(w - pdf.h_(16), pdf.h_(6), self.bill["customer_name"])
        pdf.set_draw_color(*LINE)
        pdf.line(x0 + pdf.h_(14), my + pdf.h_(9.2), x0 + w - 3, my + pdf.h_(9.2))
        second = []
        if self.bill.get("phone_number"):
            second.append("Ph: " + self.bill["phone_number"])
        second += self.extra
        pdf.set_xy(x0 + pdf.h_(14), my + pdf.h_(10.5))
        pdf.set_font("Body", "", pdf.fs(9))
        pdf.cell(w - pdf.h_(18), pdf.h_(6), "     ".join(second))
        pdf.line(x0 + 3, my + pdf.h_(16.5), x0 + w - 3, my + pdf.h_(16.5))
        if not first:
            pdf.set_font("Body", "", pdf.fs(8))
            pdf.set_text_color(*LINE)
            pdf.set_xy(x0, my + mh)
            pdf.cell(w, pdf.h_(4), "(continued)", align="R")
        return my + mh + pdf.h_(3)

    def table_head(self, y):
        pdf = self.pdf
        x = pdf.l_margin
        h = pdf.h_(11)
        c = self.cols
        pdf.set_draw_color(*LINE)
        pdf.set_fill_color(*PINK)
        pdf.set_text_color(*INK)
        heads = [("Quantity", c[0]), ("PARTICULARS", c[1]), ("Rate", c[2])]
        xx = x
        for text, wd in heads:
            pdf.rect(xx, y, wd, h, "DF")
            pdf.set_font("Body", "B", pdf.fs(9.5 if text != "PARTICULARS" else 10.5))
            pdf.set_xy(xx, y)
            pdf.cell(wd, h, text, align="C")
            xx += wd
        aw = c[3] + c[4]
        pdf.rect(xx, y, aw, h, "DF")
        pdf.set_font("Body", "B", pdf.fs(9.5))
        pdf.set_xy(xx, y + 0.4)
        pdf.cell(aw, h / 2, "Amount", align="C")
        pdf.set_xy(xx, y + h / 2 - 0.4)
        pdf.cell(c[3], h / 2, "Rs.", align="C")
        pdf.cell(c[4], h / 2, "P.", align="C")
        return y + h

    def row(self, y, qty="", text="", rate="", amount=None, h=None):
        pdf = self.pdf
        h = h or self.row_h
        c = self.cols
        x = pdf.l_margin
        fills = [LAV_DARK, None, LAV_DARK, None, None]
        xx = x
        for wd, fill in zip(c, fills):
            if fill:
                pdf.set_fill_color(*fill)
                pdf.rect(xx, y, wd, h, "DF")
            else:
                pdf.rect(xx, y, wd, h, "D")
            xx += wd
        pdf.set_text_color(*HAND)
        pdf.set_font("Body", "B", pdf.fs(9.5))
        pdf.set_xy(x, y)
        pdf.cell(c[0], h, qty, align="C")
        # particulars: shrink font for long names
        size = 9.5
        while size > 6.5 and pdf.get_string_width(text) > c[1] - 3:
            size -= 0.5
            pdf.set_font("Body", "B", pdf.fs(size))
        pdf.set_xy(x + c[0] + 1.5, y)
        pdf.cell(c[1] - 3, h, text if pdf.get_string_width(text) <= c[1] - 3 else text[:60] + "…")
        pdf.set_font("Body", "B", pdf.fs(9.5))
        pdf.set_xy(x + c[0] + c[1], y)
        pdf.cell(c[2] - 1.5, h, rate, align="R")
        if amount is not None:
            rs, p = _rs_p(amount)
            pdf.cell(c[3] - 1.5, h, rs, align="R")
            pdf.set_x(x + c[0] + c[1] + c[2] + c[3])
            pdf.cell(c[4], h, p, align="C")

    def summary_row(self, y, label, value, strong=False, left_text=""):
        pdf = self.pdf
        c = self.cols
        x = pdf.l_margin
        h = pdf.h_(8.6)
        pdf.set_draw_color(*LINE)
        pdf.rect(x, y, c[0] + c[1], h, "D")
        pdf.set_fill_color(*PINK)
        pdf.rect(x + c[0] + c[1], y, c[2], h, "DF")
        pdf.set_fill_color(*(PINK if strong else (255, 255, 255)))
        pdf.rect(x + c[0] + c[1] + c[2], y, c[3], h, "DF" if strong else "D")
        pdf.rect(x + c[0] + c[1] + c[2] + c[3], y, c[4], h, "DF" if strong else "D")
        if left_text:
            pdf.set_text_color(*INK)
            pdf.set_font("Script", "BI", pdf.fs(12))
            pdf.set_xy(x + c[0] * 0.25, y)
            pdf.cell(c[0] + c[1], h, left_text)
        pdf.set_text_color(*INK)
        pdf.set_font("Cond", "B", pdf.fs(8.5 if len(label) > 6 else 10))
        pdf.set_xy(x + c[0] + c[1], y)
        pdf.cell(c[2], h, label, align="C")
        rs, p = _rs_p(value)
        pdf.set_text_color(*HAND)
        pdf.set_font("Body", "B", pdf.fs(11 if strong else 10))
        pdf.cell(c[3] - 1.5, h, rs, align="R")
        pdf.set_x(x + c[0] + c[1] + c[2] + c[3])
        pdf.cell(c[4], h, p, align="C")
        return y + h

    def footer_strip(self):
        pdf = self.pdf
        h = pdf.h_(9)
        y = pdf.h - pdf.b_margin - h
        pdf.set_fill_color(*PINK)
        pdf.set_draw_color(*LINE)
        pdf.rect(pdf.l_margin, y, pdf.epw, h, "DF")
        pdf.set_text_color(*INK)
        pdf.set_font("Body", "", pdf.fs(8))
        pdf.set_xy(pdf.l_margin + 3, y)
        terms = (self.st.get("bill_footer") or "GOODS ONCE SOLD WILL NOT BE TAKEN BACK.").upper()
        pdf.cell(pdf.epw * 0.72, h, terms[:90])
        pdf.set_font("Body", "B", pdf.fs(9))
        pdf.cell(pdf.epw * 0.28 - 6, h, "E. & O. E.", align="R")
        pdf.set_font("Body", "", pdf.fs(6.5))
        pdf.set_text_color(*LINE)
        pdf.set_xy(pdf.l_margin, y + h + 0.5)
        pdf.cell(pdf.epw, pdf.h_(3.5), f"Printed {datetime.now():%d-%m-%Y %H:%M}  •  page "
                                        f"{pdf.page_no()}", align="R")
        return y

    # -- whole document --------------------------------------------------------
    def draw(self):
        pdf = self.pdf
        items = list(self.items)
        sig_h = pdf.h_(12) if self.signature else 0
        summary_h = len(self.summary) * pdf.h_(8.6) + pdf.h_(2)
        idx = 0
        while True:
            pdf.add_page()
            y = self.header(first=pdf.page_no() == 1)
            y = self.table_head(y)
            foot_y = pdf.h - pdf.b_margin - pdf.h_(9) - pdf.h_(4)
            room = foot_y - y - summary_h - sig_h
            fit = max(1, int(room // self.row_h))
            remaining = len(items) - idx
            last = remaining <= fit
            n_rows = fit if last else max(1, int((foot_y - y) // self.row_h))
            for r in range(n_rows):
                if idx < len(items):
                    it = items[idx]
                    self.row(y, qty=format_qty(it["quantity"]), text=it["product_name"],
                             rate=_rate(it["unit_price"]), amount=it["amount"])
                    idx += 1
                else:
                    self.row(y)                       # blank ruled line, like the pad
                y += self.row_h
            if last:
                first = True
                for label, value, strong in self.summary:
                    y = self.summary_row(y, label, value, strong, "Thank you" if first else "")
                    first = False
                if self.signature:
                    pdf.set_text_color(*INK)
                    pdf.set_font("Body", "", pdf.fs(8.5))
                    pdf.set_xy(pdf.l_margin, y + pdf.h_(5))
                    pdf.cell(pdf.epw, pdf.h_(5), "For " + (self.st.get("shop_name") or
                                                           config.DEFAULT_SHOP_NAME), align="R")
                self.footer_strip()
                break
            self.footer_strip()


def _rate(v):
    d = money(v)
    return (f"{d:.2f}" if d != d.to_integral() else f"{int(d)}") + "/-"


def rough_estimate_pdf(bill: dict, items: list, previous_balance: float, settings: dict,
                       folder=None) -> Path:
    """MEMO: items, this bill total, amount received, previous balance and total due."""
    pdf = _PDF(settings.get("bill_paper") or config.DEFAULT_BILL_PAPER)
    total = money(bill.get("total") or sum((money(i["amount"]) for i in items), Decimal("0")))
    paid = money(bill.get("paid") or 0)
    prev = money(previous_balance or 0)
    summary = [("TOTAL", total, True)]
    if paid > 0:
        summary.append(("RECEIVED", paid, False))
    if prev > 0:
        summary.append(("PREV. BAL.", prev, False))
    if paid > 0 or prev > 0:
        summary.append(("NET DUE", total - paid + prev, True))
    _Memo(pdf, "MEMO", settings, bill, items, summary).draw()
    folder = Path(folder) if folder else config.get_bills_dir()
    stem = (f"Memo_{format_bill_no(bill['bill_no']).lstrip('#')}_" if bill.get("bill_no")
            else f"Memo_{date.today():%Y-%m-%d}_") + _safe_name(bill["customer_name"])
    out = _unique_path(folder, stem)
    pdf.output(str(out))
    return out


def final_bill_pdf(bill: dict, items: list, settings: dict, payments=None, folder=None,
                   paper=None) -> Path:
    """BILL: memo-pad design with total, paid, balance and challan number."""
    pdf = _PDF(paper or settings.get("bill_paper") or config.DEFAULT_BILL_PAPER)
    total, paid = money(bill["total"]), money(bill["paid"])
    summary = [("TOTAL", total, True), ("PAID", paid, False),
               ("BALANCE", max(Decimal("0"), total - paid), True)]
    extra = []
    if bill.get("challan_no"):
        extra.append("Challan No: " + bill["challan_no"])
    if bill.get("dispatch_date"):
        extra.append("Dispatched: " + format_date(bill["dispatch_date"]))
    _Memo(pdf, "BILL", settings, bill, items, summary, extra, signature=True).draw()
    folder = Path(folder) if folder else config.get_bills_dir()
    out = _unique_path(folder, f"Bill_{format_bill_no(bill['bill_no']).lstrip('#')}_"
                               f"{_safe_name(bill['customer_name'])}")
    pdf.output(str(out))
    return out
