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
        self.set_auto_page_break(False, margin=m)     # keeps the "Printed ..." line on the page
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


def _amount(value):
    """1234.5 -> '1,234.50' (Indian grouping)."""
    rs, p = _rs_p(value)
    return f"{rs}.{p}"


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

    def __init__(self, pdf, title, settings, bill, items, summary_rows, extra_lines=(), signature=False,
                 payments=()):
        self.pdf, self.title, self.st, self.bill = pdf, title, settings, bill
        self.items, self.summary, self.extra = items, summary_rows, list(extra_lines)
        self.payments = list(payments or [])
        self.signature = signature
        w = pdf.epw
        # No. | Particulars | Qty | Rate | Amount
        self.cols = [w * 0.08, w * 0.41, w * 0.13, w * 0.155, w * 0.225]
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
        # Bill To box
        my = y0 + top_h + pdf.h_(2.5)
        mh = pdf.h_(19)
        pdf.set_draw_color(*LINE)
        pdf.rect(x0, my, w, mh, "D")
        pdf.set_xy(x0 + 2, my + pdf.h_(3))
        pdf.set_text_color(*INK)
        pdf.set_font("Body", "B", pdf.fs(10.5))
        pdf.cell(pdf.h_(20), pdf.h_(6), "Bill To:")
        pdf.set_text_color(*HAND)
        pdf.set_font("Body", "B", pdf.fs(12.5))
        pdf.cell(w - pdf.h_(24), pdf.h_(6), self.bill["customer_name"])
        pdf.set_draw_color(*LINE)
        pdf.line(x0 + pdf.h_(22), my + pdf.h_(9.2), x0 + w - 3, my + pdf.h_(9.2))
        second = []
        if self.bill.get("phone_number"):
            second.append("Ph: " + self.bill["phone_number"])
        second += self.extra
        pdf.set_xy(x0 + pdf.h_(22), my + pdf.h_(10.5))
        pdf.set_font("Body", "", pdf.fs(9))
        pdf.cell(w - pdf.h_(26), pdf.h_(6), "     ".join(second))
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
        h = pdf.h_(10)
        pdf.set_draw_color(*LINE)
        pdf.set_fill_color(*PINK)
        pdf.set_text_color(*INK)
        xx = x
        for text, wd in zip(("No.", "PARTICULARS", "Qty", "Rate", "Amount"), self.cols):
            pdf.rect(xx, y, wd, h, "DF")
            pdf.set_font("Body", "B", pdf.fs(10.5 if text == "PARTICULARS" else 9.5))
            pdf.set_xy(xx, y)
            pdf.cell(wd, h, text, align="C")
            xx += wd
        return y + h

    def row(self, y, qty="", text="", rate="", amount=None, h=None, no=""):
        pdf = self.pdf
        h = h or self.row_h
        c = self.cols
        x = pdf.l_margin
        xx = x
        for wd, fill in zip(c, (LAV_DARK, None, LAV_DARK, LAV_DARK, None)):
            if fill:
                pdf.set_fill_color(*fill)
                pdf.rect(xx, y, wd, h, "DF")
            else:
                pdf.rect(xx, y, wd, h, "D")
            xx += wd
        pdf.set_text_color(*HAND)
        pdf.set_font("Body", "B", pdf.fs(9.5))
        pdf.set_xy(x, y)
        pdf.cell(c[0], h, str(no), align="C")
        # particulars: shrink font for long names
        size = 9.5
        while size > 6.5 and pdf.get_string_width(text) > c[1] - 3:
            size -= 0.5
            pdf.set_font("Body", "B", pdf.fs(size))
        pdf.set_xy(x + c[0] + 1.5, y)
        pdf.cell(c[1] - 3, h, text if pdf.get_string_width(text) <= c[1] - 3 else text[:60] + "…")
        pdf.set_font("Body", "B", pdf.fs(9.5))
        pdf.set_xy(x + c[0] + c[1], y)
        pdf.cell(c[2] - 1.5, h, qty, align="R")
        pdf.cell(c[3] - 1.5, h, rate, align="R")
        if amount is not None:
            pdf.set_xy(x + c[0] + c[1] + c[2] + c[3], y)
            pdf.cell(c[4] - 1.5, h, _amount(amount), align="R")

    def summary_row(self, y, label, value, strong=False, left_text=""):
        pdf = self.pdf
        c = self.cols
        x = pdf.l_margin
        h = pdf.h_(8.6)
        lw = c[0] + c[1] + c[2]
        lab_w, val_w = c[3], c[4]
        pdf.set_draw_color(*LINE)
        pdf.rect(x, y, lw, h, "D")
        pdf.set_fill_color(*PINK)
        pdf.rect(x + lw, y, lab_w, h, "DF")
        pdf.set_fill_color(*(PINK if strong else (255, 255, 255)))
        pdf.rect(x + lw + lab_w, y, val_w, h, "DF" if strong else "D")
        if left_text == "Thank you":
            pdf.set_text_color(*INK)
            pdf.set_font("Script", "BI", pdf.fs(12))
            pdf.set_xy(x + 4, y)
            pdf.cell(lw, h, left_text)
        elif left_text:                       # installments received
            pdf.set_text_color(*HAND)
            pdf.set_font("Body", "", pdf.fs(7.5))
            pdf.set_xy(x + 1.5, y)
            pdf.cell(lw - 3, h, left_text)
        pdf.set_text_color(*INK)
        pdf.set_font("Cond", "B", pdf.fs(7.5 if len(label) > 9 else 8.5 if len(label) > 6 else 10))
        pdf.set_xy(x + lw, y)
        pdf.cell(lab_w, h, label, align="C")
        pdf.set_text_color(*HAND)
        pdf.set_font("Body", "B", pdf.fs(11 if strong else 10))
        pdf.cell(val_w - 1.5, h, _amount(value), align="R")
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
        terms = (self.st.get("bill_footer") or "").upper()      # blank unless the shop typed one
        pdf.cell(pdf.epw * 0.72, h, terms[:90])
        pdf.set_font("Body", "B", pdf.fs(9))
        pdf.cell(pdf.epw * 0.28 - 6, h, "E. & O. E.", align="R")
        pdf.set_font("Body", "", pdf.fs(6.5))
        pdf.set_text_color(*LINE)
        pdf.set_xy(pdf.l_margin, y + h + 0.5)
        pdf.cell(pdf.epw, pdf.h_(3.5), f"Printed {datetime.now():%d-%m-%Y %H:%M}  •  page "
                                        f"{pdf.page_no()}", align="R")
        return y

    def _status_stamp(self, y):
        """PAID / PARTLY PAID / PENDING stamp, bottom left."""
        pdf = self.pdf
        total, paid = money(self.bill.get("total") or 0), money(self.bill.get("paid") or 0)
        if total > 0 and paid >= total:
            text, col = "PAID", (22, 128, 61)
        elif paid > 0:
            text, col = "PARTLY PAID", (194, 110, 0)
        else:
            text, col = "PENDING", (192, 57, 43)
        pdf.set_font("Body", "B", pdf.fs(11))
        w = pdf.get_string_width(text) + pdf.h_(8)
        h = pdf.h_(8.5)
        pdf.set_draw_color(*col)
        pdf.set_line_width(0.6)
        pdf.rect(pdf.l_margin, y, w, h, "D", round_corners=True, corner_radius=1.5)
        pdf.set_line_width(0.3)
        pdf.set_text_color(*col)
        pdf.set_xy(pdf.l_margin, y)
        pdf.cell(w, h, text, align="C")
        pdf.set_draw_color(*LINE)

    def _payment_lines(self, max_lines):
        """Installments received, e.g. 'Received: 05/12/26 Rs. 5,000 · 10/12/26 Rs. 2,000'."""
        if not self.payments or max_lines <= 0:
            return []
        pdf, c = self.pdf, self.cols
        width = c[0] + c[1] + c[2] - 4
        pdf.set_font("Body", "", pdf.fs(7.5))
        parts = [f"{_short_date(p['payment_date'])} Rs. {_rs_p(p['amount'])[0]}" for p in self.payments]
        lines, cur = [], "Received: "
        for i, part in enumerate(parts):
            piece = part + (" \u00b7 " if i < len(parts) - 1 else "")
            if pdf.get_string_width(cur + piece) > width and cur.strip() not in ("", "Received:"):
                lines.append(cur.rstrip(" \u00b7"))
                cur = ""
            cur += piece
        if cur:
            lines.append(cur.rstrip(" \u00b7"))
        if len(lines) > max_lines:
            lines = lines[:max_lines]
            lines[-1] = lines[-1][:max(0, len(lines[-1]) - 12)] + " \u2026 (more)"
        return lines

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
                             rate=_rate(it["unit_price"]), amount=it["amount"], no=idx + 1)
                    idx += 1
                else:
                    self.row(y)                       # blank ruled line, like the pad
                y += self.row_h
            if last:
                lefts = ["Thank you"] + self._payment_lines(len(self.summary) - 1)
                for n, (label, value, strong) in enumerate(self.summary):
                    y = self.summary_row(y, label, value, strong, lefts[n] if n < len(lefts) else "")
                if self.signature:
                    self._status_stamp(y + pdf.h_(2.5))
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


def _paid_rows(paid, payments):
    """One PAID row, or PAID BEFORE + PAID NOW when money came in on more than one day
    (PAID NOW = payments on the latest payment date)."""
    pays = [p for p in (payments or []) if p.get("payment_date")]
    if pays:
        last = max(str(p["payment_date"]) for p in pays)
        now = sum((money(p["amount"]) for p in pays if str(p["payment_date"]) == last), Decimal("0"))
        before = paid - now
        if now > 0 and before > 0:
            return [("PAID BEFORE", before, False), ("PAID NOW", now, False)]
    return [("PAID", paid, False)]


def final_bill_pdf(bill: dict, items: list, settings: dict, payments=None, folder=None,
                   paper=None, previous_balance=0) -> Path:
    """BILL: memo-pad design with total, paid (installments listed), balance, older dues and challan no."""
    pdf = _PDF(paper or settings.get("bill_paper") or config.DEFAULT_BILL_PAPER)
    total, paid = money(bill["total"]), money(bill["paid"])
    balance = max(Decimal("0"), total - paid)
    prev = money(previous_balance or 0)
    summary = [("TOTAL", total, True)] + _paid_rows(paid, payments) + [("BALANCE", balance, True)]
    if prev > 0:
        summary += [("PREV. BAL.", prev, False), ("NET DUE", balance + prev, True)]
    extra = []
    if bill.get("challan_no"):
        extra.append("Challan No: " + bill["challan_no"])
    if bill.get("dispatch_date"):
        extra.append("Dispatched: " + format_date(bill["dispatch_date"]))
    _Memo(pdf, "BILL", settings, bill, items, summary, extra, signature=True, payments=payments).draw()
    folder = Path(folder) if folder else config.get_bills_dir()
    out = _unique_path(folder, f"Bill_{format_bill_no(bill['bill_no']).lstrip('#')}_"
                               f"{_safe_name(bill['customer_name'])}")
    pdf.output(str(out))
    return out
