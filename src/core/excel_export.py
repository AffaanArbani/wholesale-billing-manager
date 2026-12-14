"""
amenaExim - Excel / CSV export (read-only: never modifies the database).
"""
import csv
from datetime import date, datetime
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from core import config
from core.database import format_bill_no

# Full export of every item (Export / Backup screen)
HEADERS = ["Bill No.", "Bill Date", "Buyer", "Phone Number",
           "Product Name", "Quantity", "Unit Price", "Amount", "Delivery Status", "Challan No."]
WIDTHS = [10, 14, 30, 16, 38, 11, 15, 16, 16, 14]

BILL_HEADERS = ["Bill No.", "Bill Date", "Buyer", "Phone Number",
                "Items", "Total", "Paid", "Pending", "Status", "Pending Days", "Delivery Status",
                "Challan No.", "Dispatch Date", "Note", "Files"]
BILL_WIDTHS = [10, 13, 28, 15, 42, 15, 15, 15, 10, 13, 16, 14, 14, 30, 7]


def default_export_filename() -> str:
    return f"{config.APP_NAME}_Sales_Export_{date.today():%Y-%m-%d}.xlsx"


def _amount_format() -> str:
    sym = config.CURRENCY_SYMBOL
    if config.INDIAN_DIGIT_GROUPING:
        # Excel conditional format giving Indian grouping (12,34,56,789.00)
        return (f'[>=10000000]"{sym} "##\\,##\\,##\\,##0.00;'
                f'[>=100000]"{sym} "##\\,##\\,##0.00;"{sym} "##,##0.00')
    return f'"{sym} "#,##0.00'


def _d(text):
    try:
        return datetime.strptime(text, config.DB_DATE_FORMAT).date()
    except (TypeError, ValueError):
        return text or None


def _qty(v):
    q = float(v) if v is not None else 1.0
    return int(q) if q.is_integer() else q


def _write_sheet(ws, headers, widths, rows, kinds):
    """kinds: per column one of text/date/money/qty/int/center."""
    navy = config.COLORS["navy"].lstrip("#")
    header_font = Font(name="Segoe UI", bold=True, color="FFFFFF", size=11)
    header_fill = PatternFill("solid", fgColor=navy)
    body_font = Font(name="Segoe UI", size=10)
    border = Border(bottom=Side(style="thin", color="D9DEE7"))
    alt_fill = PatternFill("solid", fgColor="F5F7FB")
    amount_fmt = _amount_format()

    def align(kind):
        if kind in ("date", "center"):
            return Alignment(horizontal="center", vertical="center")
        if kind in ("money", "qty", "int"):
            return Alignment(horizontal="right", vertical="center", indent=1)
        return Alignment(horizontal="left", vertical="center", indent=1)

    ws.append(headers)
    for col, width in enumerate(widths, start=1):
        cell = ws.cell(row=1, column=col)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = align(kinds[col - 1])
        ws.column_dimensions[get_column_letter(col)].width = width
    ws.row_dimensions[1].height = 26
    for i, values in enumerate(rows, start=2):
        ws.append(values)
        for col, kind in enumerate(kinds, start=1):
            c = ws.cell(row=i, column=col)
            c.font = body_font
            c.border = border
            c.alignment = align(kind)
            if i % 2 == 1:
                c.fill = alt_fill
            if kind == "date":
                c.number_format = "DD-MM-YYYY"
            elif kind == "money":
                c.number_format = amount_fmt
            elif kind == "text":
                c.number_format = "@"
        ws.row_dimensions[i].height = 20
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(headers))}{max(1, len(rows) + 1)}"
    ws.sheet_view.showGridLines = False
    ws.print_title_rows = "1:1"
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True


ITEM_KINDS = ["center", "date", "text", "text", "text", "qty", "money", "money", "text", "text"]
BILL_KINDS = ["center", "date", "text", "text", "text", "money", "money", "money", "center",
              "int", "text", "text", "date", "text", "int"]


def _item_row(r):
    return [format_bill_no(r["bill_no"]) if r.get("bill_no") else "", _d(r["purchase_date"]),
            r["customer_name"], r["phone_number"] or "", r["product_name"],
            _qty(r["quantity"]), float(r["unit_price"]), float(r["amount"]),
            r.get("delivery_status") or "", r.get("challan_no") or ""]


def _bill_row(b):
    return [format_bill_no(b["bill_no"]), _d(b["bill_date"]), b["customer_name"], b["phone_number"] or "",
            b.get("items_text") or "", b["total"], b["paid"], b["pending"],
            b["status"], b["pending_days"] if b["pending_days"] is not None else None,
            b["delivery_status"], b.get("challan_no") or "", _d(b.get("dispatch_date")),
            b.get("notes") or "", b["attach_count"] or None]


def _save(wb, path) -> Path:
    path = Path(path)
    if path.suffix.lower() != ".xlsx":
        path = path.with_suffix(".xlsx")
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.stem + ".partial.xlsx")
    wb.save(tmp)
    tmp.replace(path)
    return path


def export_sales(db, path) -> int:
    """Every item of every bill, plus a Bills sheet. Returns the number of item rows."""
    rows = db.all_sales_for_export()
    wb = Workbook()
    ws = wb.active
    ws.title = "Sales History"
    _write_sheet(ws, HEADERS, WIDTHS, [_item_row(r) for r in rows], ITEM_KINDS)
    bills = db.list_bills()
    _write_sheet(wb.create_sheet("Bills"), BILL_HEADERS, BILL_WIDTHS, [_bill_row(b) for b in bills],
                 BILL_KINDS)
    wb.properties.title = f"{config.APP_NAME} Sales Export"
    wb.properties.creator = config.APP_NAME
    _save(wb, path)
    return len(rows)


def export_bills_xlsx(db, bills, path, title="") -> Path:
    """Filtered bills (sheet 'Bills') and their items (sheet 'Items')."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Bills"
    _write_sheet(ws, BILL_HEADERS, BILL_WIDTHS, [_bill_row(b) for b in bills], BILL_KINDS)
    n = len(bills) + 2
    ws.cell(row=n, column=5, value="TOTAL").font = Font(name="Segoe UI", bold=True)
    for col in (6, 7, 8):
        letter = get_column_letter(col)
        c = ws.cell(row=n, column=col, value=f"=SUBTOTAL(9,{letter}2:{letter}{n - 1})")
        c.font = Font(name="Segoe UI", bold=True)
        c.number_format = _amount_format()
        c.alignment = Alignment(horizontal="right", indent=1)
    items = db.all_sales_for_export(bill_ids=[b["bill_id"] for b in bills])
    _write_sheet(wb.create_sheet("Items"), HEADERS, WIDTHS, [_item_row(r) for r in items], ITEM_KINDS)
    wb.properties.title = f"{config.APP_NAME} Bills {title}".strip()
    wb.properties.creator = config.APP_NAME
    return _save(wb, path)


def export_bills_csv(db, bills, path) -> Path:
    """One row per bill (opens directly in Excel; UTF-8 with BOM so ₹ shows correctly)."""
    path = Path(path)
    if path.suffix.lower() != ".csv":
        path = path.with_suffix(".csv")
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.stem + ".partial.csv")
    with open(tmp, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(BILL_HEADERS)
        for b in bills:
            r = _bill_row(b)
            r[1] = r[1].strftime(config.DISPLAY_DATE_FORMAT) if isinstance(r[1], date) else r[1]
            r[12] = r[12].strftime(config.DISPLAY_DATE_FORMAT) if isinstance(r[12], date) else (r[12] or "")
            r[5], r[6], r[7] = f"{r[5]:.2f}", f"{r[6]:.2f}", f"{r[7]:.2f}"
            w.writerow(["" if v is None else v for v in r])
    tmp.replace(path)
    return path
