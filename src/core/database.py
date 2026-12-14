"""
amenaExim - SQLite data layer.

All SQL uses parameterised queries. Writes run inside transactions.
The live database lives in config.get_data_dir() (%LOCALAPPDATA%\\amenaExim on Windows).

Data model (schema v3)
----------------------
customers   one row per buyer / broker (phone number is unique)
bills       one row per save ("order"): buyer, end-customer party, bill date,
            delivery status, challan no, dispatch date
sales       one row per item on a bill (product, qty, unit price, amount)
payments    money received against a bill (first payment can be taken at save time)
attachments up to 5 challan PDFs / images per bill, stored as BLOBs so that
            backups automatically include them
deleted_log every deleted bill / item / payment / attachment is copied here
            first, so it can be restored from the Recycle Bin
settings    shop details for printed bills
"""
import json
import uuid
import re
import sqlite3
import logging
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path

from core import config

log = logging.getLogger("amenaExim.db")

SCHEMA_VERSION = 4   # v2 qty/price, v3 bills/payments/files, v4 optional phone + no Party

DELIVERY_STATUSES = ("Not Delivered", "Dispatched", "Delivered")
PAY_STATUSES = ("Paid", "Partial", "Pending")
SELF_PARTY = "Self"

# Days a date may be "in the future". The sync server sets 1 for its own worker
# thread only (a phone clock a little ahead around midnight is not refused);
# the laptop screens always use 0.
import threading as _threading
_tls = _threading.local()


def set_future_slack(days: int):
    _tls.slack = int(days)

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS customers (
    customer_id    INTEGER PRIMARY KEY AUTOINCREMENT,
    customer_name  TEXT    NOT NULL,
    phone_number   TEXT    UNIQUE              -- optional (NULL when not known)
);

CREATE TABLE IF NOT EXISTS bills (
    bill_id          INTEGER PRIMARY KEY AUTOINCREMENT,
    bill_no          INTEGER NOT NULL UNIQUE,
    customer_id      INTEGER NOT NULL
                     REFERENCES customers(customer_id) ON UPDATE CASCADE ON DELETE RESTRICT,
    party_name       TEXT,
    bill_date        DATE    NOT NULL,
    delivery_status  TEXT    NOT NULL DEFAULT 'Not Delivered'
                     CHECK (delivery_status IN ('Not Delivered', 'Dispatched', 'Delivered')),
    challan_no       TEXT,
    dispatch_date    DATE,
    notes            TEXT,
    created_at       TIMESTAMP NOT NULL DEFAULT (strftime('%Y-%m-%d %H:%M:%S', 'now', 'localtime')),
    updated_at       TIMESTAMP
);

CREATE TABLE IF NOT EXISTS sales (
    sale_id        INTEGER PRIMARY KEY AUTOINCREMENT,
    customer_id    INTEGER NOT NULL
                   REFERENCES customers(customer_id) ON UPDATE CASCADE ON DELETE RESTRICT,
    product_name   TEXT    NOT NULL,
    quantity       NUMERIC NOT NULL DEFAULT 1 CHECK (quantity > 0),
    unit_price     NUMERIC,
    amount         NUMERIC NOT NULL CHECK (amount > 0),
    purchase_date  DATE    NOT NULL,
    created_at     TIMESTAMP NOT NULL DEFAULT (strftime('%Y-%m-%d %H:%M:%S', 'now', 'localtime')),
    bill_id        INTEGER REFERENCES bills(bill_id) ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS payments (
    payment_id     INTEGER PRIMARY KEY AUTOINCREMENT,
    bill_id        INTEGER NOT NULL REFERENCES bills(bill_id) ON DELETE RESTRICT,
    amount         NUMERIC NOT NULL CHECK (amount > 0),
    payment_date   DATE    NOT NULL,
    note           TEXT,
    created_at     TIMESTAMP NOT NULL DEFAULT (strftime('%Y-%m-%d %H:%M:%S', 'now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS attachments (
    attachment_id  INTEGER PRIMARY KEY AUTOINCREMENT,
    bill_id        INTEGER NOT NULL REFERENCES bills(bill_id) ON DELETE RESTRICT,
    file_name      TEXT    NOT NULL,
    size_bytes     INTEGER NOT NULL,
    data           BLOB    NOT NULL,
    added_at       TIMESTAMP NOT NULL DEFAULT (strftime('%Y-%m-%d %H:%M:%S', 'now', 'localtime'))
);

-- bills generated and approved (PDF), kept with the bill like the challan files
CREATE TABLE IF NOT EXISTS bill_docs (
    doc_id         INTEGER PRIMARY KEY AUTOINCREMENT,
    bill_id        INTEGER NOT NULL REFERENCES bills(bill_id) ON DELETE RESTRICT,
    file_name      TEXT    NOT NULL,
    size_bytes     INTEGER NOT NULL,
    data           BLOB    NOT NULL,
    total          NUMERIC,
    paid           NUMERIC,
    balance        NUMERIC,
    made_on        TEXT,
    created_at     TIMESTAMP NOT NULL DEFAULT (strftime('%Y-%m-%d %H:%M:%S', 'now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS deleted_log (
    log_id         INTEGER PRIMARY KEY AUTOINCREMENT,
    group_id       INTEGER NOT NULL,
    deleted_at     TIMESTAMP NOT NULL DEFAULT (strftime('%Y-%m-%d %H:%M:%S', 'now', 'localtime')),
    kind           TEXT    NOT NULL,
    ref_id         INTEGER,
    summary        TEXT,
    payload        TEXT,
    data           BLOB,
    restored_at    TIMESTAMP
);

CREATE TABLE IF NOT EXISTS settings (
    key    TEXT PRIMARY KEY,
    value  TEXT
);

CREATE INDEX IF NOT EXISTS idx_sales_customer      ON sales(customer_id);
CREATE INDEX IF NOT EXISTS idx_sales_customer_date ON sales(customer_id, purchase_date DESC);
CREATE INDEX IF NOT EXISTS idx_sales_date          ON sales(purchase_date);
CREATE INDEX IF NOT EXISTS idx_customers_name      ON customers(customer_name COLLATE NOCASE);
CREATE INDEX IF NOT EXISTS idx_bills_customer      ON bills(customer_id);
CREATE INDEX IF NOT EXISTS idx_bills_date          ON bills(bill_date);
CREATE INDEX IF NOT EXISTS idx_bills_party         ON bills(party_name COLLATE NOCASE);
CREATE INDEX IF NOT EXISTS idx_payments_bill       ON payments(bill_id);
CREATE INDEX IF NOT EXISTS idx_payments_date       ON payments(payment_date);
CREATE INDEX IF NOT EXISTS idx_attachments_bill    ON attachments(bill_id);
CREATE INDEX IF NOT EXISTS idx_deleted_group       ON deleted_log(group_id);
CREATE INDEX IF NOT EXISTS idx_bill_docs_bill      ON bill_docs(bill_id);
"""

BILL_VIEW_SQL = """
DROP VIEW IF EXISTS v_bills;
CREATE VIEW v_bills AS
SELECT b.bill_id, b.bill_no, b.customer_id, b.party_name, b.bill_date, b.delivery_status,
       b.challan_no, b.dispatch_date, b.notes, b.created_at, b.updated_at,
       c.customer_name, c.phone_number,
       COALESCE((SELECT ROUND(SUM(s.amount), 2) FROM sales s WHERE s.bill_id = b.bill_id), 0) AS total,
       (SELECT COUNT(*) FROM sales s WHERE s.bill_id = b.bill_id) AS item_count,
       (SELECT GROUP_CONCAT(product_name, ', ') FROM
            (SELECT s.product_name FROM sales s WHERE s.bill_id = b.bill_id ORDER BY s.sale_id)) AS items_text,
       COALESCE((SELECT ROUND(SUM(p.amount), 2) FROM payments p WHERE p.bill_id = b.bill_id), 0) AS paid,
       (SELECT MAX(p.payment_date) FROM payments p WHERE p.bill_id = b.bill_id) AS last_payment,
       (SELECT COUNT(*) FROM attachments a WHERE a.bill_id = b.bill_id) AS attach_count
FROM bills b JOIN customers c ON c.customer_id = b.customer_id;
"""

REQUIRED_COLUMNS = {
    "customers": {"customer_id", "customer_name", "phone_number"},
    "sales": {"sale_id", "customer_id", "product_name", "amount", "purchase_date", "created_at"},
}


# ---------------------------------------------------------------------------
# Validation / formatting helpers
# ---------------------------------------------------------------------------
class ValidationError(ValueError):
    """Raised for invalid user input. The message is shown to the user."""


def normalize_name(raw: str, field: str = "Customer name") -> str:
    name = re.sub(r"\s+", " ", (raw or "").strip())
    if not name:
        raise ValidationError(f"{field} is required.")
    if len(name) > 120:
        raise ValidationError(f"{field} is too long (maximum 120 characters).")
    return name


def normalize_party(raw) -> str | None:
    """End customer / party name. Blank or 'Self' means the buyer bought for themselves."""
    name = re.sub(r"\s+", " ", (raw or "").strip())
    if not name or name.lower() in ("self", "-", "same"):
        return None
    if len(name) > 120:
        raise ValidationError("Party name is too long (maximum 120 characters).")
    return name


def normalize_text(raw, field, max_len=60) -> str | None:
    text = re.sub(r"\s+", " ", (raw or "").strip())
    if not text:
        return None
    if len(text) > max_len:
        raise ValidationError(f"{field} is too long (maximum {max_len} characters).")
    return text


def normalize_phone(raw: str) -> str:
    """Return the phone number as digits only, or raise ValidationError.

    Spaces, dashes, brackets, dots and a leading '+' are ignored. Indian numbers
    written with the +91 / 0 prefix are reduced to the 10-digit number so the
    same customer is never created twice.
    """
    text = (raw or "").strip()
    if not text:
        raise ValidationError("Phone number is required.")
    if re.search(r"[^0-9+\-\s().]", text):
        raise ValidationError("Phone number may contain digits only.")
    digits = re.sub(r"\D", "", text)
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    if not (config.PHONE_MIN_DIGITS <= len(digits) <= config.PHONE_MAX_DIGITS):
        raise ValidationError(
            f"Enter a valid phone number ({config.PHONE_MIN_DIGITS} to "
            f"{config.PHONE_MAX_DIGITS} digits).")
    return digits


def normalize_phone_opt(raw) -> str | None:
    """Phone is optional: blank -> None, otherwise the cleaned number (or an error)."""
    if raw is None or not str(raw).strip():
        return None
    return normalize_phone(raw)


def format_phone(p) -> str:
    return p or "\u2013"


def merge_party_into_notes(notes, party) -> str | None:
    """Party is no longer a separate field: keep an old party name inside the note."""
    party = normalize_party(party)
    notes = (notes or "").strip()
    if not party:
        return notes or None
    tag = f"Party: {party}"
    if tag.lower() in notes.lower():
        return notes
    return f"{notes} \u2022 {tag}" if notes else tag


def parse_amount(raw, field: str = "Amount") -> Decimal:
    text = str(raw if raw is not None else "").strip().replace(",", "")
    text = text.replace(config.CURRENCY_SYMBOL, "").strip()
    if not text:
        raise ValidationError(f"{field} is required.")
    try:
        value = Decimal(text)
    except InvalidOperation:
        raise ValidationError(f"{field} must be a number, for example 1500 or 1500.50.")
    if not value.is_finite():
        raise ValidationError(f"{field} must be a number, for example 1500 or 1500.50.")
    if value <= 0:
        raise ValidationError(f"{field} must be greater than zero.")
    if value >= Decimal("10000000000"):
        raise ValidationError(f"{field} is too large.")
    value = value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if value <= 0:
        raise ValidationError(f"{field} must be greater than zero.")
    return value


def parse_paid(raw, field: str = "Amount received") -> Decimal:
    """Like parse_amount but blank / 0 means nothing was paid."""
    text = str(raw if raw is not None else "").strip().replace(",", "")
    text = text.replace(config.CURRENCY_SYMBOL, "").strip()
    if not text:
        return Decimal("0.00")
    try:
        value = Decimal(text)
    except InvalidOperation:
        raise ValidationError(f"{field} must be a number, for example 500.")
    if not value.is_finite() or value < 0:
        raise ValidationError(f"{field} cannot be negative.")
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def parse_price(raw) -> Decimal:
    return parse_amount(raw, "Price")


def parse_quantity(raw) -> Decimal:
    text = str(raw if raw is not None else "").strip().replace(",", "")
    if not text:
        raise ValidationError("Quantity is required.")
    try:
        value = Decimal(text)
    except InvalidOperation:
        raise ValidationError("Quantity must be a number, for example 5 or 2.5.")
    if not value.is_finite() or value <= 0:
        raise ValidationError("Quantity must be greater than zero.")
    if value >= Decimal("10000000"):
        raise ValidationError("Quantity is too large.")
    if value != value.quantize(Decimal("0.001")):
        raise ValidationError("Quantity can have at most 3 decimal places.")
    return value.quantize(Decimal("0.001"))


def line_total(quantity, price) -> Decimal:
    return (Decimal(str(quantity)) * Decimal(str(price))).quantize(Decimal("0.01"),
                                                                   rounding=ROUND_HALF_UP)


def money(value) -> Decimal:
    return Decimal(str(value or 0)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def format_qty(value) -> str:
    d = Decimal(str(value if value is not None else 1)).quantize(Decimal("0.001"))
    text = f"{d:f}".rstrip("0").rstrip(".")
    return text or "0"


def parse_date(raw, field: str = "Purchase date") -> date:
    if isinstance(raw, datetime):
        return raw.date()
    if isinstance(raw, date):
        return raw
    text = (raw or "").strip()
    if not text:
        raise ValidationError(f"{field} is required.")
    for fmt in (config.DISPLAY_DATE_FORMAT, "%d/%m/%Y", "%d.%m.%Y", config.DB_DATE_FORMAT):
        try:
            d = datetime.strptime(text, fmt).date()
            break
        except ValueError:
            continue
    else:
        raise ValidationError(f"Enter the {field.lower()} as DD-MM-YYYY, for example "
                              + date.today().strftime(config.DISPLAY_DATE_FORMAT) + ".")
    if d > date.today() + timedelta(days=getattr(_tls, "slack", 0)):
        raise ValidationError(f"{field} cannot be in the future.")
    if d.year < 1990:
        raise ValidationError(f"{field} looks incorrect. Please check the year.")
    return d


def parse_optional_date(raw, field: str) -> date | None:
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        return None
    return parse_date(raw, field)


def _group_indian(int_part: str) -> str:
    if len(int_part) <= 3:
        return int_part
    head, tail = int_part[:-3], int_part[-3:]
    groups = []
    while len(head) > 2:
        groups.insert(0, head[-2:])
        head = head[:-2]
    if head:
        groups.insert(0, head)
    return ",".join(groups) + "," + tail


def format_amount(value, symbol: bool = True) -> str:
    d = Decimal(str(value or 0)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    sign = "-" if d < 0 else ""
    int_part, frac = f"{abs(d):.2f}".split(".")
    grouped = _group_indian(int_part) if config.INDIAN_DIGIT_GROUPING else f"{int(int_part):,}"
    prefix = config.CURRENCY_SYMBOL + " " if symbol else ""
    return f"{sign}{prefix}{grouped}.{frac}"


def format_date(db_value) -> str:
    if not db_value:
        return ""
    try:
        return datetime.strptime(str(db_value), config.DB_DATE_FORMAT).strftime(config.DISPLAY_DATE_FORMAT)
    except (TypeError, ValueError):
        return str(db_value or "")


def format_bill_no(n) -> str:
    return f"#{int(n):04d}" if n is not None else ""


def to_db_date(d) -> str | None:
    return d.strftime(config.DB_DATE_FORMAT) if d else None


def from_db_date(text) -> date | None:
    try:
        return datetime.strptime(str(text), config.DB_DATE_FORMAT).date()
    except (TypeError, ValueError):
        return None


def pay_status(total, paid) -> str:
    pending = money(total) - money(paid)
    if pending <= 0:
        return "Paid"
    if money(paid) > 0:
        return "Partial"
    return "Pending"


def _enrich_bill(row) -> dict:
    """Add pending, status and pending_days to a v_bills row."""
    b = dict(row)
    b["total"] = float(money(b["total"]))
    b["paid"] = float(money(b["paid"]))
    b["pending"] = float(max(Decimal("0"), money(b["total"]) - money(b["paid"])))
    b["status"] = pay_status(b["total"], b["paid"])
    bd = from_db_date(b["bill_date"])
    b["pending_days"] = (date.today() - bd).days if (bd and b["pending"] > 0) else None
    b["party_display"] = b.get("party_name") or SELF_PARTY
    return b


# ---------------------------------------------------------------------------
# Backup validation (no open Database needed)
# ---------------------------------------------------------------------------
def validate_backup_file(path) -> dict:
    """Check that `path` is a healthy amenaExim database. Returns its counts.

    Raises ValidationError with a user-friendly message if it is not.
    Backups from every earlier version (v1.0, v1.1) are accepted.
    """
    p = Path(path)
    if not p.is_file():
        raise ValidationError("The selected file does not exist.")
    if p.stat().st_size < 100:
        raise ValidationError("The selected file is empty or is not a database backup.")
    with open(p, "rb") as fh:
        if fh.read(16) != b"SQLite format 3\x00":
            raise ValidationError("The selected file is not an amenaExim database backup.")
    try:
        uri = p.resolve().as_uri() + "?mode=ro"
        con = sqlite3.connect(uri, uri=True)
    except sqlite3.Error as exc:
        raise ValidationError(f"The backup file could not be opened ({exc}).")
    try:
        result = con.execute("PRAGMA integrity_check").fetchone()
        if not result or result[0] != "ok":
            raise ValidationError("The backup file is damaged (integrity check failed).")
        for table, cols in REQUIRED_COLUMNS.items():
            found = {row[1] for row in con.execute(f"PRAGMA table_info({table})")}
            if not found:
                raise ValidationError("The selected file is not an amenaExim backup "
                                      f"(table '{table}' is missing).")
            missing = cols - found
            if missing:
                raise ValidationError("The selected backup is missing required data "
                                      f"({table}: {', '.join(sorted(missing))}).")
        if con.execute("PRAGMA foreign_key_check").fetchone():
            raise ValidationError("The backup contains records that are not linked correctly.")
        customers = con.execute("SELECT COUNT(*) FROM customers").fetchone()[0]
        sales = con.execute("SELECT COUNT(*) FROM sales").fetchone()[0]
        total = con.execute("SELECT COALESCE(ROUND(SUM(amount), 2), 0) FROM sales").fetchone()[0]
        has_bills = bool(con.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='bills'").fetchone())
        bills = con.execute("SELECT COUNT(*) FROM bills").fetchone()[0] if has_bills else None
        return {"customers": customers, "sales": sales, "total": total, "bills": bills}
    except sqlite3.DatabaseError as exc:
        raise ValidationError(f"The selected file is not a valid database ({exc}).")
    finally:
        con.close()


# ---------------------------------------------------------------------------
# Database
# ---------------------------------------------------------------------------
class Database:
    def __init__(self, path=None, check_same_thread=True):
        self.check_same_thread = check_same_thread
        self.path = Path(path) if path else config.get_db_path()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = None
        self.migrated_bills = 0
        self.connect()

    # -- connection / schema ------------------------------------------------
    def connect(self):
        self.conn = sqlite3.connect(str(self.path), timeout=15,
                                    check_same_thread=getattr(self, "check_same_thread", True))
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.conn.execute("PRAGMA journal_mode = DELETE")
        self.conn.execute("PRAGMA synchronous = FULL")
        self._ensure_schema()
        log.info("Database opened at %s", self.path)

    def _safety_copy(self, reason):
        try:
            dest = config.get_auto_backup_dir() / (
                f"{config.APP_NAME}_{reason}_{datetime.now():%Y-%m-%d_%H%M%S_%f}.db")
            tgt = sqlite3.connect(str(dest))
            try:
                self.conn.backup(tgt)
            finally:
                tgt.close()
            log.info("%s safety copy written to %s", reason, dest)
        except (OSError, sqlite3.Error):
            log.exception("Could not write %s safety copy", reason)

    def _table_cols(self, table):
        return {r[1] for r in self.conn.execute(f"PRAGMA table_info({table})")}

    def _ensure_schema(self, safety_copy=True):
        # Detect what an older file is missing BEFORE creating anything.
        existing_tables = {r[0] for r in self.conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        sales_cols = self._table_cols("sales") if "sales" in existing_tables else set()
        needs_upgrade = bool(sales_cols) and (
            not {"quantity", "unit_price", "bill_id"} <= sales_cols or "bills" not in existing_tables)
        if needs_upgrade and safety_copy:
            has_rows = self.conn.execute("SELECT COUNT(*) FROM sales").fetchone()[0] > 0
            if has_rows:
                self._safety_copy("PreUpgrade")

        if sales_cols:
            with self.conn:
                if "quantity" not in sales_cols:
                    self.conn.execute("ALTER TABLE sales ADD COLUMN quantity NUMERIC NOT NULL "
                                      "DEFAULT 1 CHECK (quantity > 0)")
                if "unit_price" not in sales_cols:
                    self.conn.execute("ALTER TABLE sales ADD COLUMN unit_price NUMERIC")
        # Create tables / indexes that do not exist yet (never drops anything).
        # bill_id on an old sales table must exist before the index script runs.
        with self.conn:
            if sales_cols and "bill_id" not in sales_cols:
                # bills must exist before a column can reference it
                self.conn.executescript(SCHEMA_SQL.split("CREATE TABLE IF NOT EXISTS sales")[0])
                self.conn.execute("ALTER TABLE sales ADD COLUMN bill_id INTEGER "
                                  "REFERENCES bills(bill_id) ON DELETE RESTRICT")
            self.conn.executescript(SCHEMA_SQL)
            self.conn.execute("CREATE INDEX IF NOT EXISTS idx_sales_bill ON sales(bill_id)")
            self.conn.executescript(BILL_VIEW_SQL)
            self.conn.execute("UPDATE sales SET unit_price = ROUND(amount * 1.0 / quantity, 2) "
                              "WHERE unit_price IS NULL")
        self.migrated_bills = self._group_loose_sales()
        self._upgrade_v4(safety_copy)
        with self.conn:
            self.conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")

    def _upgrade_v4(self, safety_copy=True):
        """v4: phone number optional; the separate Party field is folded into the bill note."""
        cols = {r[1]: r for r in self.conn.execute("PRAGMA table_info(customers)")}
        phone_required = cols.get("phone_number") and cols["phone_number"][3] == 1
        has_party = self.conn.execute(
            "SELECT COUNT(*) FROM bills WHERE party_name IS NOT NULL AND TRIM(party_name) <> ''").fetchone()[0]
        if not phone_required and not has_party:
            return
        if safety_copy and self.conn.execute("SELECT COUNT(*) FROM customers").fetchone()[0]:
            self._safety_copy("PreUpgrade_v4")
        if has_party:
            rows = self.conn.execute("SELECT bill_id, party_name, notes FROM bills "
                                     "WHERE party_name IS NOT NULL AND TRIM(party_name) <> ''").fetchall()
            with self.conn:
                for r in rows:
                    self.conn.execute("UPDATE bills SET notes = ?, party_name = NULL WHERE bill_id = ?",
                                      (merge_party_into_notes(r["notes"], r["party_name"]), r["bill_id"]))
        if phone_required:
            # SQLite cannot drop NOT NULL in place: rebuild the table (ids kept, links unchanged)
            self.conn.commit()
            self.conn.execute("PRAGMA foreign_keys = OFF")
            try:
                self.conn.executescript("""
                    BEGIN;
                    DROP VIEW IF EXISTS v_bills;
                    CREATE TABLE customers_v4 (
                        customer_id    INTEGER PRIMARY KEY AUTOINCREMENT,
                        customer_name  TEXT    NOT NULL,
                        phone_number   TEXT    UNIQUE
                    );
                    INSERT INTO customers_v4 (customer_id, customer_name, phone_number)
                        SELECT customer_id, customer_name, phone_number FROM customers;
                    DROP TABLE customers;
                    ALTER TABLE customers_v4 RENAME TO customers;
                    CREATE INDEX IF NOT EXISTS idx_customers_name ON customers(customer_name COLLATE NOCASE);
                    COMMIT;
                """)
            except sqlite3.Error:
                self.conn.rollback()
                raise
            finally:
                self.conn.execute("PRAGMA foreign_keys = ON")
            if self.conn.execute("PRAGMA foreign_key_check").fetchone():
                raise sqlite3.DatabaseError("Upgrade check failed (links between records).")
            with self.conn:
                self.conn.executescript(BILL_VIEW_SQL)
        log.info("Upgraded to schema v4 (optional phone, party moved to notes: %d bills)", has_party)

    def _group_loose_sales(self) -> int:
        """Sales saved by v1.x have no bill. Group each earlier save into one bill.

        Items saved together (same customer, date and save time) become one bill.
        These older bills are marked Delivered and fully Paid, because v1.x
        did not track payments; any of them can be edited afterwards.
        """
        loose = self.conn.execute(
            "SELECT customer_id, purchase_date, created_at, MIN(sale_id) AS first_id, "
            "ROUND(SUM(amount), 2) AS total FROM sales WHERE bill_id IS NULL "
            "GROUP BY customer_id, purchase_date, created_at ORDER BY purchase_date, first_id"
        ).fetchall()
        if not loose:
            return 0
        with self.conn:
            next_no = self._next_bill_no()
            for g in loose:
                cur = self.conn.execute(
                    "INSERT INTO bills (bill_no, customer_id, party_name, bill_date, delivery_status, "
                    "notes, created_at) VALUES (?, ?, NULL, ?, 'Delivered', ?, ?)",
                    (next_no, g["customer_id"], g["purchase_date"],
                     "Recorded in an earlier version of amenaExim", g["created_at"]))
                bill_id = cur.lastrowid
                self.conn.execute(
                    "UPDATE sales SET bill_id = ? WHERE bill_id IS NULL AND customer_id = ? "
                    "AND purchase_date = ? AND created_at = ?",
                    (bill_id, g["customer_id"], g["purchase_date"], g["created_at"]))
                if g["total"] and g["total"] > 0:
                    self.conn.execute(
                        "INSERT INTO payments (bill_id, amount, payment_date, note) VALUES (?, ?, ?, ?)",
                        (bill_id, g["total"], g["purchase_date"],
                         "Opening entry (earlier version - treated as paid)"))
                next_no += 1
        log.info("Grouped %d earlier save(s) into bills", len(loose))
        return len(loose)

    def close(self):
        if self.conn is not None:
            self.conn.close()
            self.conn = None

    def _next_bill_no(self) -> int:
        row = self.conn.execute("SELECT COALESCE(MAX(bill_no), 0) FROM bills").fetchone()
        return int(row[0]) + 1

    def next_bill_no(self) -> int:
        return self._next_bill_no()

    # -- settings ---------------------------------------------------------------
    SETTING_DEFAULTS = {
        "shop_name": config.DEFAULT_SHOP_NAME,
        "shop_address": "",
        "shop_phone": "",
        "shop_gstin": "",
        "bill_paper": config.DEFAULT_BILL_PAPER,
        "bill_footer": "GOODS ONCE SOLD WILL NOT BE TAKEN BACK.",
        "phone_sync": "on",
    }

    def get_settings(self) -> dict:
        out = dict(self.SETTING_DEFAULTS)
        for r in self.conn.execute("SELECT key, value FROM settings"):
            if r["value"] is not None:
                out[r["key"]] = r["value"]
        return out

    def save_settings(self, values: dict):
        clean = {}
        for k, v in values.items():
            if k not in self.SETTING_DEFAULTS:
                continue
            v = (v or "").strip()
            if len(v) > 300:
                raise ValidationError("Text is too long (maximum 300 characters).")
            clean[k] = v
        if "shop_name" in clean and not clean["shop_name"]:
            raise ValidationError("Shop name is required.")
        if clean.get("bill_paper") and clean["bill_paper"] not in ("A4", "A5"):
            raise ValidationError("Paper size must be A4 or A5.")
        with self.conn:
            for k, v in clean.items():
                self.conn.execute("INSERT INTO settings (key, value) VALUES (?, ?) "
                                  "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (k, v))

    # -- customers ------------------------------------------------------------
    def get_customer_by_phone(self, phone: str):
        row = self.conn.execute(
            "SELECT customer_id, customer_name, phone_number FROM customers WHERE phone_number = ?",
            (phone,)).fetchone()
        return dict(row) if row else None

    def get_customer(self, customer_id: int):
        row = self.conn.execute(
            "SELECT customer_id, customer_name, phone_number FROM customers WHERE customer_id = ?",
            (customer_id,)).fetchone()
        return dict(row) if row else None

    def update_customer(self, customer_id: int, new_name: str, new_phone=None) -> dict:
        """Change a buyer's name and/or phone number (history is kept)."""
        name = normalize_name(new_name, "Buyer name")
        phone_n = normalize_phone_opt(new_phone)
        if phone_n:
            other = self.get_customer_by_phone(phone_n)
            if other and other["customer_id"] != customer_id:
                raise ValidationError(f"Phone {phone_n} already belongs to \u201c{other['customer_name']}\u201d.")
        with self.conn:
            cur = self.conn.execute("UPDATE customers SET customer_name = ?, phone_number = ? "
                                    "WHERE customer_id = ?", (name, phone_n, customer_id))
        if cur.rowcount != 1:
            raise ValidationError("Customer not found.")
        return {"customer_id": customer_id, "customer_name": name, "phone_number": phone_n}

    def rename_customer(self, customer_id: int, new_name: str) -> str:
        name = normalize_name(new_name)
        with self.conn:
            cur = self.conn.execute(
                "UPDATE customers SET customer_name = ? WHERE customer_id = ?", (name, customer_id))
        if cur.rowcount != 1:
            raise ValidationError("Customer not found.")
        return name

    def find_customer_by_name(self, name):
        """Customer for a bill entered WITHOUT a phone number (same name = same customer).

        A customer without a phone and the same name is used first; otherwise the
        only customer with that name (if exactly one)."""
        name = re.sub(r"\s+", " ", (name or "").strip())
        if not name:
            return None
        row = self.conn.execute(
            "SELECT customer_id, customer_name, phone_number FROM customers WHERE phone_number IS NULL "
            "AND customer_name = ? COLLATE NOCASE ORDER BY customer_id LIMIT 1", (name,)).fetchone()
        if row:
            return dict(row)
        rows = self.conn.execute(
            "SELECT customer_id, customer_name, phone_number FROM customers WHERE customer_name = ? "
            "COLLATE NOCASE", (name,)).fetchall()
        return dict(rows[0]) if len(rows) == 1 else None

    def find_customer(self, name, phone_n):
        return self.get_customer_by_phone(phone_n) if phone_n else self.find_customer_by_name(name)

    def _get_or_create_customer(self, name, phone_n, update_name):
        """Inside a transaction. Returns (customer_id, created, name_updated)."""
        if not phone_n:
            c = self.find_customer_by_name(name)
            if c:
                return c["customer_id"], False, False
            cur = self.conn.execute("INSERT INTO customers (customer_name, phone_number) VALUES (?, NULL)",
                                    (name,))
            return cur.lastrowid, True, False
        existing = self.conn.execute(
            "SELECT customer_id, customer_name FROM customers WHERE phone_number = ?",
            (phone_n,)).fetchone()
        if existing:
            if update_name and existing["customer_name"] != name:
                self.conn.execute("UPDATE customers SET customer_name = ? WHERE customer_id = ?",
                                  (name, existing["customer_id"]))
                return existing["customer_id"], False, True
            return existing["customer_id"], False, False
        cur = self.conn.execute("INSERT INTO customers (customer_name, phone_number) VALUES (?, ?)",
                                (name, phone_n))
        return cur.lastrowid, True, False

    def parties_for_customer(self, customer_id) -> list:
        rows = self.conn.execute(
            "SELECT party_name, MAX(bill_date) AS last FROM bills WHERE customer_id = ? "
            "AND party_name IS NOT NULL GROUP BY party_name COLLATE NOCASE ORDER BY last DESC",
            (customer_id,)).fetchall()
        return [r["party_name"] for r in rows]

    def all_party_names(self) -> list:
        rows = self.conn.execute(
            "SELECT party_name FROM bills WHERE party_name IS NOT NULL "
            "GROUP BY party_name COLLATE NOCASE ORDER BY party_name COLLATE NOCASE").fetchall()
        return [r[0] for r in rows]

    # -- item validation ------------------------------------------------------
    @staticmethod
    def _clean_items(items):
        """items: (product, qty, price) or (product, amount) or (sale_id, product, qty, price)."""
        if not items:
            raise ValidationError("Add at least one item.")
        clean = []
        for i, item in enumerate(items, start=1):
            try:
                sale_id = None
                if len(item) == 2:                       # (product, amount) -> qty 1
                    product_name, qty, price = item[0], 1, item[1]
                elif len(item) == 4:
                    sale_id, product_name, qty, price = item
                else:
                    product_name, qty, price = item
                product = normalize_name(product_name, "Product name")
                q = parse_quantity(qty)
                pr = parse_price(price)
                amt = line_total(q, pr)
                if amt <= 0:
                    raise ValidationError("Quantity × price must be greater than zero.")
                clean.append((sale_id, product, q, pr, amt))
            except ValidationError as exc:
                raise ValidationError(f"Item {i}: {exc}" if len(items) > 1 else str(exc))
        return clean

    @staticmethod
    def _check_attachment_file(path):
        p = Path(path)
        if not p.is_file():
            raise ValidationError(f"File not found: {p.name}")
        if p.suffix.lower() not in config.ATTACHMENT_TYPES:
            raise ValidationError(f"{p.name}: only PDF or image files can be attached.")
        size = p.stat().st_size
        if size == 0:
            raise ValidationError(f"{p.name} is empty.")
        if size > config.MAX_ATTACHMENT_MB * 1024 * 1024:
            raise ValidationError(f"{p.name} is larger than {config.MAX_ATTACHMENT_MB} MB.")
        return p, size

    # -- create bill (one save = one bill) --------------------------------------
    def create_bill(self, customer_name, phone, items, bill_date, party=None, paid_now=0,
                    delivery_status="Not Delivered", challan_no=None, dispatch_date=None,
                    notes=None, attachments=(), update_name=False) -> dict:
        """Validate and store one bill with all its items in ONE transaction.

        Every item becomes its own sales record. Existing records are never
        modified (apart from the customer's name when update_name=True).
        Returns: bill_id, bill_no, sale_ids, customer_id, customer_created,
        name_updated, total, paid.
        """
        name = normalize_name(customer_name, "Buyer name")
        phone_n = normalize_phone_opt(phone)
        bdate = parse_date(bill_date, "Bill date")
        party_n = None
        notes = merge_party_into_notes(notes, party)        # older phone apps may still send a party
        clean = self._clean_items(items)
        total = sum((c[4] for c in clean), Decimal("0"))
        paid = parse_paid(paid_now)
        if paid > total:
            raise ValidationError(f"Amount received ({format_amount(paid)}) is more than the bill "
                                  f"total ({format_amount(total)}).")
        if delivery_status not in DELIVERY_STATUSES:
            raise ValidationError("Choose a delivery status.")
        challan = normalize_text(challan_no, "Challan No.", 40)
        ddate = parse_optional_date(dispatch_date, "Dispatch date")
        if ddate and ddate < bdate:
            raise ValidationError("Dispatch date cannot be before the bill date.")
        note = normalize_text(notes, "Note", 300)
        files = [self._check_attachment_file(p) for p in (attachments or [])]
        if len(files) > config.MAX_ATTACHMENTS_PER_BILL:
            raise ValidationError(f"You can attach at most {config.MAX_ATTACHMENTS_PER_BILL} files.")
        blobs = [(p.name, size, p.read_bytes()) for p, size in files]

        d = to_db_date(bdate)
        sale_ids = []
        with self.conn:  # single transaction: customer + bill + items + payment + files
            customer_id, created, name_updated = self._get_or_create_customer(name, phone_n,
                                                                             update_name)
            bill_no = self._next_bill_no()
            cur = self.conn.execute(
                "INSERT INTO bills (bill_no, customer_id, party_name, bill_date, delivery_status, "
                "challan_no, dispatch_date, notes) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (bill_no, customer_id, party_n, d, delivery_status, challan, to_db_date(ddate), note))
            bill_id = cur.lastrowid
            for _, product, q, pr, amt in clean:
                cur = self.conn.execute(
                    "INSERT INTO sales (customer_id, product_name, quantity, unit_price, amount, "
                    "purchase_date, bill_id) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (customer_id, product, float(q), float(pr), float(amt), d, bill_id))
                sale_ids.append(cur.lastrowid)
            if paid > 0:
                self.conn.execute(
                    "INSERT INTO payments (bill_id, amount, payment_date, note) VALUES (?, ?, ?, ?)",
                    (bill_id, float(paid), d, "Received at billing"))
            for fname, size, blob in blobs:
                self.conn.execute(
                    "INSERT INTO attachments (bill_id, file_name, size_bytes, data) VALUES (?, ?, ?, ?)",
                    (bill_id, fname, size, sqlite3.Binary(blob)))
        log.info("Saved bill %s (%d item(s)) for customer %s", bill_no, len(sale_ids), customer_id)
        return {"bill_id": bill_id, "bill_no": bill_no, "sale_ids": sale_ids,
                "customer_id": customer_id, "customer_created": created,
                "name_updated": name_updated, "total": total, "paid": paid}

    # backwards-compatible helpers (v1.x API)
    def add_sales(self, customer_name, phone, items, purchase_date, update_name: bool = False,
                  **kw) -> dict:
        return self.create_bill(customer_name, phone, items, purchase_date,
                                update_name=update_name, **kw)

    def add_sale(self, customer_name, phone, product_name, amount, purchase_date,
                 update_name: bool = False) -> dict:
        res = self.add_sales(customer_name, phone, [(product_name, 1, amount)], purchase_date,
                             update_name=update_name)
        res["sale_id"] = res["sale_ids"][0]
        return res

    # -- reading bills ----------------------------------------------------------
    def get_bill(self, bill_id) -> dict | None:
        row = self.conn.execute("SELECT * FROM v_bills WHERE bill_id = ?", (bill_id,)).fetchone()
        return _enrich_bill(row) if row else None

    def get_bill_items(self, bill_id) -> list:
        rows = self.conn.execute(
            "SELECT sale_id, product_name, quantity, COALESCE(unit_price, amount) AS unit_price, "
            "amount FROM sales WHERE bill_id = ? ORDER BY sale_id", (bill_id,)).fetchall()
        return [dict(r) for r in rows]

    def get_payments(self, bill_id) -> list:
        rows = self.conn.execute(
            "SELECT payment_id, amount, payment_date, note, created_at FROM payments "
            "WHERE bill_id = ? ORDER BY payment_date, payment_id", (bill_id,)).fetchall()
        return [dict(r) for r in rows]

    def list_attachments(self, bill_id) -> list:
        rows = self.conn.execute(
            "SELECT attachment_id, file_name, size_bytes, added_at FROM attachments "
            "WHERE bill_id = ? ORDER BY attachment_id", (bill_id,)).fetchall()
        return [dict(r) for r in rows]

    def get_attachment(self, attachment_id) -> dict | None:
        row = self.conn.execute(
            "SELECT attachment_id, bill_id, file_name, size_bytes, data FROM attachments "
            "WHERE attachment_id = ?", (attachment_id,)).fetchone()
        return dict(row) if row else None

    def list_bills(self, start=None, end=None, status="All", delivery="All", text="",
                   customer_id=None, party=None, sort="newest") -> list:
        """Bills for the ledger. status: All/Paid/Partial/Pending/Unpaid (Partial+Pending)."""
        where, args = [], []
        if start is not None:
            where.append("bill_date >= ?")
            args.append(to_db_date(start))
        if end is not None:
            where.append("bill_date <= ?")
            args.append(to_db_date(end))
        if customer_id is not None:
            where.append("customer_id = ?")
            args.append(int(customer_id))
        if party is not None:
            where.append("party_name = ? COLLATE NOCASE")
            args.append(party)
        if delivery and delivery != "All":
            where.append("delivery_status = ?")
            args.append(delivery)
        text = re.sub(r"\s+", " ", (text or "").strip())
        if text:
            like = "%" + _escape_like(text) + "%"
            digits = re.sub(r"\D", "", text)
            numeric = bool(re.fullmatch(r"[\d\s+\-#()]+", text))
            parts = ["customer_name LIKE ? ESCAPE '\\'", "notes LIKE ? ESCAPE '\\'",
                     "challan_no LIKE ? ESCAPE '\\'", "items_text LIKE ? ESCAPE '\\'"]
            a = [like, like, like, like]
            if digits and numeric:
                parts.append("phone_number LIKE ?")
                a.append("%" + digits + "%")
                if text.lstrip("#").isdigit():
                    parts.append("bill_no = ?")
                    a.append(int(text.lstrip("#")))
            where.append("(" + " OR ".join(parts) + ")")
            args += a
        sql = "SELECT * FROM v_bills" + (" WHERE " + " AND ".join(where) if where else "")
        sql += " ORDER BY bill_date DESC, bill_no DESC"
        bills = [_enrich_bill(r) for r in self.conn.execute(sql, args).fetchall()]
        if status and status != "All":
            if status == "Unpaid":
                bills = [b for b in bills if b["status"] != "Paid"]
            else:
                bills = [b for b in bills if b["status"] == status]
        if sort == "oldest_pending":
            bills.sort(key=lambda b: (b["pending"] <= 0, b["bill_date"], b["bill_no"]))
        elif sort == "oldest":
            bills.sort(key=lambda b: (b["bill_date"], b["bill_no"]))
        elif sort == "pending_high":
            bills.sort(key=lambda b: -b["pending"])
        return bills

    @staticmethod
    def totals_of(bills) -> dict:
        total = sum((money(b["total"]) for b in bills), Decimal("0"))
        paid = sum((money(b["paid"]) for b in bills), Decimal("0"))
        pending = sum((money(b["pending"]) for b in bills), Decimal("0"))
        return {"bills": len(bills), "total": float(total), "paid": float(paid),
                "pending": float(pending),
                "unpaid_bills": sum(1 for b in bills if b["pending"] > 0)}

    def previous_balance(self, customer_id, exclude_bill_id=None) -> float:
        """Pending amount on the buyer's OTHER bills."""
        bills = self.list_bills(customer_id=customer_id)
        return float(sum((money(b["pending"]) for b in bills if b["bill_id"] != exclude_bill_id),
                         Decimal("0")))

    # -- editing ------------------------------------------------------------------
    def update_bill(self, bill_id, customer_name, phone, party, bill_date, items,
                    delivery_status, challan_no=None, dispatch_date=None, notes=None,
                    update_name=False) -> dict:
        """Replace a bill's details and items in ONE transaction.

        `items` is a list of (sale_id or None, product, qty, price). Items whose
        sale_id is missing from the list are deleted (and copied to deleted_log first).
        """
        old = self.get_bill(bill_id)
        if not old:
            raise ValidationError("This bill no longer exists.")
        name = normalize_name(customer_name, "Buyer name")
        phone_n = normalize_phone_opt(phone)
        bdate = parse_date(bill_date, "Bill date")
        party_n = None
        notes = merge_party_into_notes(notes, party)
        clean = self._clean_items(items)
        total = sum((c[4] for c in clean), Decimal("0"))
        if total < money(old["paid"]):
            raise ValidationError(
                f"The new bill total ({format_amount(total)}) is less than the amount already "
                f"received ({format_amount(old['paid'])}). Delete a payment first.")
        if delivery_status not in DELIVERY_STATUSES:
            raise ValidationError("Choose a delivery status.")
        challan = normalize_text(challan_no, "Challan No.", 40)
        ddate = parse_optional_date(dispatch_date, "Dispatch date")
        if ddate and ddate < bdate:
            raise ValidationError("Dispatch date cannot be before the bill date.")
        note = normalize_text(notes, "Note", 300)
        existing = {it["sale_id"]: it for it in self.get_bill_items(bill_id)}
        keep_ids = {c[0] for c in clean if c[0] is not None}
        unknown = keep_ids - set(existing)
        if unknown:
            raise ValidationError("Some items changed in the meantime. Close and reopen the bill.")
        removed = [existing[i] for i in existing if i not in keep_ids]
        d = to_db_date(bdate)
        with self.conn:
            cur_c = self.get_customer(old["customer_id"])
            if (phone_n and cur_c and not cur_c["phone_number"]
                    and not self.get_customer_by_phone(phone_n)):
                # adding a phone number to a buyer who had none: keep the same customer
                self.conn.execute("UPDATE customers SET phone_number = ?, customer_name = ? "
                                  "WHERE customer_id = ?", (phone_n, name, cur_c["customer_id"]))
                customer_id, created, name_updated = cur_c["customer_id"], False, name != cur_c["customer_name"]
            else:
                customer_id, created, name_updated = self._get_or_create_customer(name, phone_n,
                                                                                 update_name)
            if removed:
                gid = self._new_group_id()
                for it in removed:
                    self._log_deleted(gid, "item", it["sale_id"],
                                      f"Item “{it['product_name']}” from bill "
                                      f"{format_bill_no(old['bill_no'])} ({old['customer_name']})",
                                      {"item": it, "bill_id": bill_id, "bill_no": old["bill_no"],
                                       "customer_id": old["customer_id"], "bill_date": old["bill_date"]})
                    self.conn.execute("DELETE FROM sales WHERE sale_id = ?", (it["sale_id"],))
            for sale_id, product, q, pr, amt in clean:
                if sale_id is None:
                    self.conn.execute(
                        "INSERT INTO sales (customer_id, product_name, quantity, unit_price, amount, "
                        "purchase_date, bill_id) VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (customer_id, product, float(q), float(pr), float(amt), d, bill_id))
                else:
                    self.conn.execute(
                        "UPDATE sales SET customer_id = ?, product_name = ?, quantity = ?, "
                        "unit_price = ?, amount = ?, purchase_date = ? WHERE sale_id = ?",
                        (customer_id, product, float(q), float(pr), float(amt), d, sale_id))
            self.conn.execute(
                "UPDATE bills SET customer_id = ?, party_name = ?, bill_date = ?, delivery_status = ?, "
                "challan_no = ?, dispatch_date = ?, notes = ?, "
                "updated_at = strftime('%Y-%m-%d %H:%M:%S', 'now', 'localtime') WHERE bill_id = ?",
                (customer_id, party_n, d, delivery_status, challan, to_db_date(ddate), note, bill_id))
        log.info("Updated bill %s (removed %d item(s))", old["bill_no"], len(removed))
        return {"bill_id": bill_id, "removed": len(removed), "customer_created": created,
                "name_updated": name_updated, "total": total}

    def set_delivery(self, bill_id, status, challan_no=None, dispatch_date=None):
        b = self.get_bill(bill_id)
        if not b:
            raise ValidationError("This bill no longer exists.")
        if status not in DELIVERY_STATUSES:
            raise ValidationError("Choose a delivery status.")
        ddate = parse_optional_date(dispatch_date, "Dispatch date")
        with self.conn:
            self.conn.execute(
                "UPDATE bills SET delivery_status = ?, challan_no = COALESCE(?, challan_no), "
                "dispatch_date = COALESCE(?, dispatch_date), "
                "updated_at = strftime('%Y-%m-%d %H:%M:%S', 'now', 'localtime') WHERE bill_id = ?",
                (status, normalize_text(challan_no, "Challan No.", 40), to_db_date(ddate), bill_id))

    # -- payments -------------------------------------------------------------------
    def add_payment(self, bill_id, amount, payment_date=None, note=None) -> int:
        b = self.get_bill(bill_id)
        if not b:
            raise ValidationError("This bill no longer exists.")
        amt = parse_amount(amount, "Payment amount")
        pdate = parse_date(payment_date or date.today(), "Payment date")
        if pdate < from_db_date(b["bill_date"]):
            raise ValidationError("Payment date cannot be before the bill date.")
        if amt > money(b["pending"]):
            raise ValidationError(f"Payment ({format_amount(amt)}) is more than the pending "
                                  f"balance ({format_amount(b['pending'])}).")
        with self.conn:
            cur = self.conn.execute(
                "INSERT INTO payments (bill_id, amount, payment_date, note) VALUES (?, ?, ?, ?)",
                (bill_id, float(amt), to_db_date(pdate), normalize_text(note, "Note", 120)))
        log.info("Payment %s recorded on bill %s", amt, b["bill_no"])
        return cur.lastrowid

    # -- attachments ------------------------------------------------------------------
    def add_attachments(self, bill_id, paths) -> int:
        b = self.get_bill(bill_id)
        if not b:
            raise ValidationError("This bill no longer exists.")
        files = [self._check_attachment_file(p) for p in paths]
        if b["attach_count"] + len(files) > config.MAX_ATTACHMENTS_PER_BILL:
            free = config.MAX_ATTACHMENTS_PER_BILL - b["attach_count"]
            raise ValidationError(f"A bill can have at most {config.MAX_ATTACHMENTS_PER_BILL} files. "
                                  f"You can add {max(0, free)} more.")
        blobs = [(p.name, size, p.read_bytes()) for p, size in files]
        with self.conn:
            for fname, size, blob in blobs:
                self.conn.execute(
                    "INSERT INTO attachments (bill_id, file_name, size_bytes, data) VALUES (?, ?, ?, ?)",
                    (bill_id, fname, size, sqlite3.Binary(blob)))
        return len(blobs)

    # -- saved (generated + approved) bills ----------------------------------------
    def _insert_doc(self, bill_id, d, data):
        return self.conn.execute(
            "INSERT INTO bill_docs (bill_id, file_name, size_bytes, data, total, paid, balance, made_on, "
            "created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, COALESCE(?, strftime('%Y-%m-%d %H:%M:%S', 'now', "
            "'localtime')))",
            (bill_id, d["file_name"], len(data), sqlite3.Binary(data), d.get("total"), d.get("paid"),
             d.get("balance"), d.get("made_on"), d.get("created_at"))).lastrowid

    def add_bill_doc(self, bill_id, data: bytes, file_name=None, made_on="laptop") -> int:
        """Keep an approved bill PDF with the bill (as many as needed, e.g. one after each payment)."""
        b = self.get_bill(bill_id)
        if not b:
            raise ValidationError("This bill no longer exists.")
        if not data or data[:4] != b"%PDF":
            raise ValidationError("The bill PDF is damaged.")
        if len(data) > config.MAX_ATTACHMENT_MB * 1024 * 1024:
            raise ValidationError("The bill PDF is too large.")
        n = self.conn.execute("SELECT COUNT(*) FROM bill_docs WHERE bill_id = ?", (bill_id,)).fetchone()[0]
        name = re.sub(r'[\\/:*?"<>|]+', "_", file_name or "")[:100] or \
            f"Bill_{format_bill_no(b['bill_no']).lstrip('#')}_{n + 1}.pdf"
        total, paid = money(b["total"]), money(b["paid"])
        with self.conn:
            return self._insert_doc(bill_id, {"file_name": name, "total": float(total), "paid": float(paid),
                                              "balance": float(max(Decimal("0"), total - paid)),
                                              "made_on": made_on}, data)

    def list_bill_docs(self, bill_id) -> list:
        rows = self.conn.execute(
            "SELECT doc_id, bill_id, file_name, size_bytes, total, paid, balance, made_on, created_at "
            "FROM bill_docs WHERE bill_id = ? ORDER BY doc_id", (bill_id,)).fetchall()
        return [dict(r) for r in rows]

    def get_bill_doc(self, doc_id) -> dict | None:
        row = self.conn.execute("SELECT * FROM bill_docs WHERE doc_id = ?", (doc_id,)).fetchone()
        return dict(row) if row else None

    def delete_bill_doc(self, doc_id) -> dict:
        row = self.conn.execute("SELECT * FROM bill_docs WHERE doc_id = ?", (doc_id,)).fetchone()
        if not row:
            raise ValidationError("This saved bill no longer exists.")
        b = self.get_bill(row["bill_id"])
        with self.conn:
            gid = self._new_group_id()
            self._log_deleted(gid, "bill_doc", doc_id,
                              f"Saved bill {row['file_name']} – bill {format_bill_no(b['bill_no']) if b else '?'}",
                              {"doc": {k: row[k] for k in row.keys() if k != "data"}}, data=row["data"])
            self.conn.execute("DELETE FROM bill_docs WHERE doc_id = ?", (doc_id,))
        return {"group_id": gid}

    def export_bill_doc(self, doc_id, folder=None) -> Path:
        d = self.get_bill_doc(doc_id)
        if not d:
            raise ValidationError("This saved bill no longer exists.")
        folder = Path(folder) if folder else config.get_open_files_dir()
        out = folder / f"doc{d['doc_id']}_{re.sub(r'[^A-Za-z0-9_.-]+', '_', d['file_name'])}"
        out.write_bytes(d["data"])
        return out

    def export_attachment(self, attachment_id, folder=None) -> Path:
        """Write an attachment to a file so Windows can open it."""
        a = self.get_attachment(attachment_id)
        if not a:
            raise ValidationError("This file no longer exists.")
        folder = Path(folder) if folder else config.get_open_files_dir()
        safe = re.sub(r'[\\/:*?"<>|]+', "_", a["file_name"])
        out = folder / f"{a['attachment_id']}_{safe}"
        out.write_bytes(a["data"])
        return out

    # -- deleting (always copied to deleted_log first) -------------------------------
    def _new_group_id(self) -> int:
        row = self.conn.execute("SELECT COALESCE(MAX(group_id), 0) + 1 FROM deleted_log").fetchone()
        return int(row[0])

    def _log_deleted(self, group_id, kind, ref_id, summary, payload, data=None):
        self.conn.execute(
            "INSERT INTO deleted_log (group_id, kind, ref_id, summary, payload, data) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (group_id, kind, ref_id, summary, json.dumps(payload, default=str),
             sqlite3.Binary(data) if data is not None else None))

    def delete_bill(self, bill_id) -> dict:
        b = self.get_bill(bill_id)
        if not b:
            raise ValidationError("This bill no longer exists.")
        raw = dict(self.conn.execute("SELECT * FROM bills WHERE bill_id = ?", (bill_id,)).fetchone())
        items = self.get_bill_items(bill_id)
        pays = self.get_payments(bill_id)
        atts = self.conn.execute("SELECT * FROM attachments WHERE bill_id = ?", (bill_id,)).fetchall()
        docs = self.conn.execute("SELECT * FROM bill_docs WHERE bill_id = ?", (bill_id,)).fetchall()
        cust = self.get_customer(b["customer_id"])
        with self.conn:
            gid = self._new_group_id()
            self._log_deleted(gid, "bill", bill_id,
                              f"Bill {format_bill_no(b['bill_no'])} – {b['customer_name']}"
                              f" ({b['party_display']}) – {format_amount(b['total'])}",
                              {"bill": raw, "items": items, "payments": pays, "customer": cust})
            for a in atts:
                self._log_deleted(gid, "attachment", a["attachment_id"],
                                  f"File {a['file_name']}",
                                  {"attachment": {k: a[k] for k in a.keys() if k != "data"}},
                                  data=a["data"])
            for d in docs:
                self._log_deleted(gid, "bill_doc", d["doc_id"], f"Saved bill {d['file_name']}",
                                  {"doc": {k: d[k] for k in d.keys() if k != "data"}}, data=d["data"])
            self.conn.execute("DELETE FROM bill_docs WHERE bill_id = ?", (bill_id,))
            self.conn.execute("DELETE FROM attachments WHERE bill_id = ?", (bill_id,))
            self.conn.execute("DELETE FROM payments WHERE bill_id = ?", (bill_id,))
            self.conn.execute("DELETE FROM sales WHERE bill_id = ?", (bill_id,))
            self.conn.execute("DELETE FROM bills WHERE bill_id = ?", (bill_id,))
        log.info("Deleted bill %s (recycle group %s)", b["bill_no"], gid)
        return {"group_id": gid, "bill_no": b["bill_no"]}

    def delete_item(self, sale_id) -> dict:
        row = self.conn.execute(
            "SELECT s.*, COALESCE(s.unit_price, s.amount) AS unit_price FROM sales s "
            "WHERE sale_id = ?", (sale_id,)).fetchone()
        if not row:
            raise ValidationError("This item no longer exists.")
        it = dict(row)
        b = self.get_bill(it["bill_id"]) if it["bill_id"] else None
        if b and b["item_count"] <= 1:
            raise ValidationError("This is the only item on the bill. Delete the whole bill instead.")
        if b and money(b["total"]) - money(it["amount"]) < money(b["paid"]):
            raise ValidationError("After removing this item the bill total would be less than the "
                                  "amount already received. Delete a payment first.")
        with self.conn:
            gid = self._new_group_id()
            self._log_deleted(gid, "item", sale_id,
                              f"Item “{it['product_name']}”"
                              + (f" from bill {format_bill_no(b['bill_no'])} ({b['customer_name']})"
                                 if b else ""),
                              {"item": it, "bill_id": it["bill_id"],
                               "bill_no": b["bill_no"] if b else None,
                               "customer_id": it["customer_id"], "bill_date": it["purchase_date"]})
            self.conn.execute("DELETE FROM sales WHERE sale_id = ?", (sale_id,))
        return {"group_id": gid}

    def delete_payment(self, payment_id) -> dict:
        row = self.conn.execute("SELECT * FROM payments WHERE payment_id = ?", (payment_id,)).fetchone()
        if not row:
            raise ValidationError("This payment no longer exists.")
        p = dict(row)
        b = self.get_bill(p["bill_id"])
        with self.conn:
            gid = self._new_group_id()
            self._log_deleted(gid, "payment", payment_id,
                              f"Payment {format_amount(p['amount'])} on {format_date(p['payment_date'])}"
                              f" – bill {format_bill_no(b['bill_no']) if b else '?'}",
                              {"payment": p})
            self.conn.execute("DELETE FROM payments WHERE payment_id = ?", (payment_id,))
        return {"group_id": gid}

    def delete_attachment(self, attachment_id) -> dict:
        row = self.conn.execute("SELECT * FROM attachments WHERE attachment_id = ?",
                                (attachment_id,)).fetchone()
        if not row:
            raise ValidationError("This file no longer exists.")
        b = self.get_bill(row["bill_id"])
        with self.conn:
            gid = self._new_group_id()
            self._log_deleted(gid, "attachment", attachment_id,
                              f"File {row['file_name']} – bill "
                              f"{format_bill_no(b['bill_no']) if b else '?'}",
                              {"attachment": {k: row[k] for k in row.keys() if k != "data"}},
                              data=row["data"])
            self.conn.execute("DELETE FROM attachments WHERE attachment_id = ?", (attachment_id,))
        return {"group_id": gid}

    # -- recycle bin ------------------------------------------------------------------
    def purge_deleted(self, group_id) -> int:
        """Delete one Recycle Bin entry for good (it can no longer be restored)."""
        with self.conn:
            return self.conn.execute("DELETE FROM deleted_log WHERE group_id = ?", (int(group_id),)).rowcount

    def empty_recycle_bin(self) -> int:
        """Delete every Recycle Bin entry for good. Returns the number of entries removed."""
        n = self.conn.execute("SELECT COUNT(DISTINCT group_id) FROM deleted_log").fetchone()[0]
        with self.conn:
            self.conn.execute("DELETE FROM deleted_log")
        self._compact()
        return n

    def delete_customer(self, customer_id):
        """Remove a buyer who has no bills (only their name / phone is stored)."""
        cust = self.get_customer(customer_id)
        if not cust:
            raise ValidationError("This buyer no longer exists.")
        n = self.conn.execute("SELECT COUNT(*) FROM bills WHERE customer_id = ?", (customer_id,)).fetchone()[0]
        if n:
            raise ValidationError(f"{cust['customer_name']} still has {n} bill{'s' if n != 1 else ''}. "
                                  "Delete the bills first, then the buyer.")
        with self.conn:
            self.conn.execute("DELETE FROM customers WHERE customer_id = ?", (customer_id,))
        return cust

    def delete_all_data(self) -> str:
        """Start fresh: remove every bill, item, payment, file, buyer and Recycle Bin entry.

        Shop details and the phone login are kept. A new data id tells the phone to clear
        its copy (including changes it has not sent yet). Take a backup BEFORE calling this.
        """
        epoch = uuid.uuid4().hex[:12]
        with self.conn:
            for table in ("bill_docs", "attachments", "payments", "sales", "bills", "customers",
                          "deleted_log", "sync_ops", "sync_map"):
                if self.conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
                                     (table,)).fetchone():
                    self.conn.execute(f"DELETE FROM {table}")
            self.conn.execute("DELETE FROM sqlite_sequence WHERE name IN "
                              "('bill_docs','attachments','payments','sales','bills','customers','deleted_log')")
            self.conn.execute("INSERT INTO settings (key, value) VALUES ('data_epoch', ?) "
                              "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (epoch,))
        self._compact()
        return epoch

    def new_data_epoch(self) -> str:
        """Mark the data as replaced (restore): the phone drops its copy and unsent changes."""
        epoch = uuid.uuid4().hex[:12]
        with self.conn:
            self.conn.execute("INSERT INTO settings (key, value) VALUES ('data_epoch', ?) "
                              "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (epoch,))
        return epoch

    def data_epoch(self) -> str:
        row = self.conn.execute("SELECT value FROM settings WHERE key = 'data_epoch'").fetchone()
        return row[0] if row else ""

    def _compact(self):
        try:
            self.conn.execute("VACUUM")          # give the disk space back
        except sqlite3.Error:
            pass

    def list_deleted(self, include_restored=False) -> list:
        """One row per deletion (group), newest first."""
        sql = ("SELECT group_id, MIN(log_id) AS first_log, MAX(deleted_at) AS deleted_at, "
               "MAX(restored_at) AS restored_at, COUNT(*) AS rows_n FROM deleted_log "
               "GROUP BY group_id")
        if not include_restored:
            sql += " HAVING MAX(restored_at) IS NULL"
        sql += " ORDER BY group_id DESC"
        out = []
        for g in self.conn.execute(sql).fetchall():
            head = self.conn.execute("SELECT kind, summary FROM deleted_log WHERE log_id = ?",
                                     (g["first_log"],)).fetchone()
            out.append({"group_id": g["group_id"], "deleted_at": g["deleted_at"],
                        "kind": head["kind"], "summary": head["summary"],
                        "restored_at": g["restored_at"]})
        return out

    def restore_deleted(self, group_id) -> str:
        rows = self.conn.execute(
            "SELECT * FROM deleted_log WHERE group_id = ? ORDER BY log_id", (group_id,)).fetchall()
        if not rows:
            raise ValidationError("Nothing to restore.")
        if any(r["restored_at"] for r in rows):
            raise ValidationError("This has already been restored.")
        head = rows[0]
        payload = json.loads(head["payload"] or "{}")
        with self.conn:
            if head["kind"] == "bill":
                msg = self._restore_bill(payload, rows[1:])
            elif head["kind"] == "item":
                msg = ""
                for r in rows:
                    msg = self._restore_item(json.loads(r["payload"]))
            elif head["kind"] == "payment":
                msg = self._restore_payment(payload["payment"])
            elif head["kind"] == "attachment":
                msg = self._restore_attachment(payload["attachment"], head["data"])
            elif head["kind"] == "bill_doc":
                d = payload["doc"]
                b = self.get_bill(d["bill_id"])
                if not b:
                    raise ValidationError("The bill this belonged to has been deleted. Restore that bill first.")
                self._insert_doc(d["bill_id"], d, head["data"])
                msg = f"Saved bill {d['file_name']} was restored."
            else:
                raise ValidationError("Unknown deleted record.")
            self.conn.execute("UPDATE deleted_log SET restored_at = strftime('%Y-%m-%d %H:%M:%S', "
                              "'now', 'localtime') WHERE group_id = ?", (group_id,))
        return msg

    def _restore_bill(self, payload, att_rows) -> str:
        bill, items, pays, cust = payload["bill"], payload["items"], payload["payments"], payload["customer"]
        cid = bill["customer_id"]
        if not self.get_customer(cid):
            existing = self.get_customer_by_phone(cust["phone_number"]) if cust else None
            if existing:
                cid = existing["customer_id"]
            elif cust:
                cid = self.conn.execute("INSERT INTO customers (customer_name, phone_number) "
                                        "VALUES (?, ?)", (cust["customer_name"],
                                                          cust["phone_number"])).lastrowid
            else:
                raise ValidationError("The customer of this bill no longer exists.")
        bill_no = bill["bill_no"]
        if self.conn.execute("SELECT 1 FROM bills WHERE bill_no = ?", (bill_no,)).fetchone():
            bill_no = self._next_bill_no()
        id_free = not self.conn.execute("SELECT 1 FROM bills WHERE bill_id = ?",
                                        (bill["bill_id"],)).fetchone()
        cur = self.conn.execute(
            "INSERT INTO bills (bill_id, bill_no, customer_id, party_name, bill_date, delivery_status, "
            "challan_no, dispatch_date, notes, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (bill["bill_id"] if id_free else None, bill_no, cid, bill["party_name"], bill["bill_date"],
             bill["delivery_status"], bill["challan_no"], bill["dispatch_date"], bill["notes"],
             bill["created_at"], bill["updated_at"]))
        new_id = cur.lastrowid
        for it in items:
            self.conn.execute(
                "INSERT INTO sales (customer_id, product_name, quantity, unit_price, amount, "
                "purchase_date, bill_id) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (cid, it["product_name"], it["quantity"], it["unit_price"], it["amount"],
                 bill["bill_date"], new_id))
        for p in pays:
            self.conn.execute(
                "INSERT INTO payments (bill_id, amount, payment_date, note, created_at) "
                "VALUES (?, ?, ?, ?, ?)", (new_id, p["amount"], p["payment_date"], p["note"],
                                           p["created_at"]))
        for r in att_rows:
            if r["kind"] == "bill_doc" and r["data"] is not None:
                self._insert_doc(new_id, json.loads(r["payload"])["doc"], r["data"])
                continue
            if r["kind"] != "attachment" or r["data"] is None:
                continue
            a = json.loads(r["payload"])["attachment"]
            self.conn.execute(
                "INSERT INTO attachments (bill_id, file_name, size_bytes, data, added_at) "
                "VALUES (?, ?, ?, ?, ?)", (new_id, a["file_name"], a["size_bytes"], r["data"],
                                           a["added_at"]))
        return f"Bill {format_bill_no(bill_no)} was restored."

    def _restore_item(self, payload) -> str:
        it, bill_id = payload["item"], payload["bill_id"]
        b = self.get_bill(bill_id) if bill_id else None
        if bill_id and not b:
            raise ValidationError("The bill this item belonged to has been deleted. "
                                  "Restore that bill first.")
        self.conn.execute(
            "INSERT INTO sales (customer_id, product_name, quantity, unit_price, amount, "
            "purchase_date, bill_id) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (b["customer_id"] if b else it["customer_id"], it["product_name"], it["quantity"],
             it["unit_price"], it["amount"], b["bill_date"] if b else it["purchase_date"], bill_id))
        return (f"Item “{it['product_name']}” was restored"
                + (f" to bill {format_bill_no(b['bill_no'])}." if b else "."))

    def _restore_payment(self, p) -> str:
        b = self.get_bill(p["bill_id"])
        if not b:
            raise ValidationError("The bill this payment belonged to has been deleted. "
                                  "Restore that bill first.")
        if money(p["amount"]) > money(b["pending"]):
            raise ValidationError("Restoring this payment would make the amount received larger "
                                  "than the bill total.")
        self.conn.execute(
            "INSERT INTO payments (bill_id, amount, payment_date, note, created_at) VALUES (?, ?, ?, ?, ?)",
            (p["bill_id"], p["amount"], p["payment_date"], p["note"], p["created_at"]))
        return f"Payment of {format_amount(p['amount'])} was restored to bill {format_bill_no(b['bill_no'])}."

    def _restore_attachment(self, a, data) -> str:
        b = self.get_bill(a["bill_id"])
        if not b:
            raise ValidationError("The bill this file belonged to has been deleted. "
                                  "Restore that bill first.")
        if b["attach_count"] >= config.MAX_ATTACHMENTS_PER_BILL:
            raise ValidationError(f"That bill already has {config.MAX_ATTACHMENTS_PER_BILL} files. "
                                  "Remove one first.")
        self.conn.execute(
            "INSERT INTO attachments (bill_id, file_name, size_bytes, data, added_at) VALUES (?, ?, ?, ?, ?)",
            (a["bill_id"], a["file_name"], a["size_bytes"], data, a["added_at"]))
        return f"File {a['file_name']} was restored to bill {format_bill_no(b['bill_no'])}."

    # -- customer history ---------------------------------------------------------
    def get_history(self, customer_id: int):
        """Every item bought through this buyer (for self and for parties), newest first."""
        rows = self.conn.execute(
            "SELECT s.sale_id, s.purchase_date, s.product_name, s.quantity, "
            "COALESCE(s.unit_price, s.amount) AS unit_price, s.amount, s.created_at, s.bill_id, "
            "b.bill_no, b.party_name FROM sales s LEFT JOIN bills b ON b.bill_id = s.bill_id "
            "WHERE s.customer_id = ? ORDER BY s.purchase_date DESC, s.sale_id DESC",
            (customer_id,)).fetchall()
        return [dict(r) for r in rows]

    def customer_totals(self, customer_id: int) -> dict:
        row = self.conn.execute(
            "SELECT COUNT(*) AS entries, COALESCE(ROUND(SUM(amount), 2), 0) AS total "
            "FROM sales WHERE customer_id = ?", (customer_id,)).fetchone()
        bills = self.list_bills(customer_id=customer_id)
        t = self.totals_of(bills)
        return {"entries": row["entries"], "total": row["total"], "bills": t["bills"],
                "paid": t["paid"], "pending": t["pending"], "unpaid_bills": t["unpaid_bills"]}

    def party_totals(self, party: str) -> dict:
        bills = self.list_bills(party=party)
        t = self.totals_of(bills)
        t["entries"] = sum(b["item_count"] for b in bills)
        return t

    def search_customers(self, name: str = "", phone: str = ""):
        """Buyers / brokers. Phone is the primary identifier.

        * Phone given: exact match on the cleaned number; if none, partial digit match.
        * Only name given: case-insensitive "contains" match.
        """
        base = ("SELECT c.customer_id, c.customer_name, c.phone_number, "
                "COUNT(s.sale_id) AS entries, COALESCE(ROUND(SUM(s.amount), 2), 0) AS total "
                "FROM customers c LEFT JOIN sales s ON s.customer_id = c.customer_id ")
        tail = " GROUP BY c.customer_id ORDER BY c.customer_name COLLATE NOCASE, c.phone_number"
        phone = (phone or "").strip()
        name = re.sub(r"\s+", " ", (name or "").strip())
        if phone:
            digits = re.sub(r"\D", "", phone)
            if not digits:
                raise ValidationError("Phone number may contain digits only.")
            try:
                exact = normalize_phone(phone)
            except ValidationError:
                exact = None
            if exact:
                rows = self.conn.execute(base + "WHERE c.phone_number = ?" + tail, (exact,)).fetchall()
                if rows:
                    return [dict(r) for r in rows]
            if len(digits) < 4:
                raise ValidationError("Enter at least 4 digits of the phone number.")
            like = "%" + (exact or digits) + "%"
            if name:
                rows = self.conn.execute(
                    base + "WHERE c.phone_number LIKE ? AND c.customer_name LIKE ? ESCAPE '\\'" + tail,
                    (like, "%" + _escape_like(name) + "%")).fetchall()
            else:
                rows = self.conn.execute(base + "WHERE c.phone_number LIKE ?" + tail, (like,)).fetchall()
            return [dict(r) for r in rows]
        if name:
            rows = self.conn.execute(
                base + "WHERE c.customer_name LIKE ? ESCAPE '\\'" + tail,
                ("%" + _escape_like(name) + "%",)).fetchall()
            return [dict(r) for r in rows]
        raise ValidationError("Enter a phone number or a name to search.")

    def search_parties(self, name: str) -> list:
        name = re.sub(r"\s+", " ", (name or "").strip())
        if not name:
            return []
        rows = self.conn.execute(
            "SELECT party_name, COUNT(*) AS bills, COUNT(DISTINCT customer_id) AS buyers "
            "FROM bills WHERE party_name LIKE ? ESCAPE '\\' GROUP BY party_name COLLATE NOCASE "
            "ORDER BY party_name COLLATE NOCASE", ("%" + _escape_like(name) + "%",)).fetchall()
        return [dict(r) for r in rows]

    def smart_search(self, name: str = "", phone: str = "") -> list:
        """Dual search: buyers/brokers (by phone or name) and end-customer parties (by name).

        Returns dicts with kind 'buyer' or 'party' plus total / paid / pending.
        """
        out = []
        for c in self.search_customers(name=name, phone=phone):
            t = self.customer_totals(c["customer_id"])
            out.append({"kind": "buyer", "key": c["customer_id"], "name": c["customer_name"],
                        "phone": c["phone_number"], **t})
        if False:   # Party was removed in v2.1 (kept for reference)
            for p in self.search_parties(name):
                t = self.party_totals(p["party_name"])
                out.append({"kind": "party", "key": p["party_name"], "name": p["party_name"],
                            "phone": "", **t})
        return out

    # -- dashboard / reports ------------------------------------------------------
    def stats(self) -> dict:
        # buyers who have at least one bill (names kept only for suggestions are not counted)
        c = self.conn.execute("SELECT COUNT(DISTINCT customer_id) FROM bills").fetchone()[0]
        row = self.conn.execute(
            "SELECT COUNT(*), COALESCE(ROUND(SUM(amount), 2), 0) FROM sales").fetchone()
        nb = self.conn.execute("SELECT COUNT(*) FROM bills").fetchone()[0]
        paid = self.conn.execute("SELECT COALESCE(ROUND(SUM(amount), 2), 0) FROM payments").fetchone()[0]
        return {"customers": c, "sales": row[0], "total": row[1], "bills": nb, "paid": paid,
                "pending": float(max(Decimal("0"), money(row[1]) - money(paid)))}

    def period_stats(self, start=None, end=None) -> dict:
        """Bills dated start..end (inclusive). None = all time."""
        bills = self.list_bills(start=start, end=end)
        t = self.totals_of(bills)
        where, args = _period_where(start, end)
        row = self.conn.execute(
            "SELECT COUNT(DISTINCT customer_id), COUNT(*) FROM sales" + where, args).fetchone()
        return {"customers": row[0], "sales": row[1], "total": t["total"], "bills": t["bills"],
                "paid": t["paid"], "pending": t["pending"]}

    def period_sales(self, start=None, end=None, limit=None):
        """Items in a period, newest first."""
        where, args = _period_where(start, end, prefix="s.")
        sql = ("SELECT s.purchase_date, c.customer_name, c.phone_number, s.product_name, "
               "s.quantity, COALESCE(s.unit_price, s.amount) AS unit_price, s.amount, "
               "s.bill_id, b.bill_no, b.party_name "
               "FROM sales s JOIN customers c ON c.customer_id = s.customer_id "
               "LEFT JOIN bills b ON b.bill_id = s.bill_id" + where +
               " ORDER BY s.purchase_date DESC, s.sale_id DESC")
        if limit:
            sql += " LIMIT ?"
            args = args + [int(limit)]
        return [dict(r) for r in self.conn.execute(sql, args).fetchall()]

    def sale_years(self):
        rows = self.conn.execute(
            "SELECT DISTINCT substr(purchase_date, 1, 4) FROM sales ORDER BY 1 DESC").fetchall()
        years = {int(r[0]) for r in rows if r[0] and r[0][:4].isdigit()}
        years.add(date.today().year)
        return sorted(years, reverse=True)

    def recent_sales(self, limit: int = 8):
        rows = self.conn.execute(
            "SELECT s.purchase_date, c.customer_name, c.phone_number, s.product_name, "
            "s.quantity, COALESCE(s.unit_price, s.amount) AS unit_price, s.amount, "
            "s.bill_id, b.bill_no, b.party_name "
            "FROM sales s JOIN customers c ON c.customer_id = s.customer_id "
            "LEFT JOIN bills b ON b.bill_id = s.bill_id "
            "ORDER BY s.sale_id DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]

    def sales_series(self, mode="weekly", count=12, end=None) -> list:
        """Sales (by bill date) vs amount collected (by payment date) per week or month.

        Returns oldest-first list of {label, start, end, sales, collected}.
        """
        end = end or date.today()
        buckets = []
        if mode == "weekly":
            week_start = end - timedelta(days=end.weekday())          # Monday
            for i in range(count - 1, -1, -1):
                s = week_start - timedelta(weeks=i)
                e = s + timedelta(days=6)
                buckets.append((s, e, f"{s:%d %b}"))
        else:
            y, m = end.year, end.month
            months = []
            for _ in range(count):
                months.append((y, m))
                m -= 1
                if m == 0:
                    y, m = y - 1, 12
            import calendar
            for y, m in reversed(months):
                s = date(y, m, 1)
                e = date(y, m, calendar.monthrange(y, m)[1])
                buckets.append((s, e, f"{s:%b %Y}" if m == 1 or (y, m) == months[-1] else f"{s:%b}"))
        out = []
        for s, e, label in buckets:
            sales = self.conn.execute(
                "SELECT COALESCE(ROUND(SUM(amount), 2), 0) FROM sales WHERE purchase_date BETWEEN ? AND ?",
                (to_db_date(s), to_db_date(e))).fetchone()[0]
            coll = self.conn.execute(
                "SELECT COALESCE(ROUND(SUM(amount), 2), 0) FROM payments WHERE payment_date BETWEEN ? AND ?",
                (to_db_date(s), to_db_date(e))).fetchone()[0]
            out.append({"label": label, "start": s, "end": e, "sales": float(sales),
                        "collected": float(coll)})
        return out

    # -- export -------------------------------------------------------------------
    def all_sales_for_export(self, bill_ids=None):
        """One row per item, with its bill's details."""
        sql = ("SELECT c.customer_name, c.phone_number, s.product_name, s.purchase_date, "
               "s.quantity, COALESCE(s.unit_price, s.amount) AS unit_price, s.amount, "
               "s.bill_id, b.bill_no, b.party_name, b.delivery_status, b.challan_no, b.dispatch_date "
               "FROM sales s JOIN customers c ON c.customer_id = s.customer_id "
               "LEFT JOIN bills b ON b.bill_id = s.bill_id")
        args = []
        if bill_ids is not None:
            ids = [int(i) for i in bill_ids]
            if not ids:
                return []
            sql += " WHERE s.bill_id IN (SELECT value FROM json_each(?))"
            args.append(json.dumps(ids))
        sql += " ORDER BY s.purchase_date DESC, b.bill_no DESC, s.sale_id"
        return [dict(r) for r in self.conn.execute(sql, args).fetchall()]

    # -- backup / restore -----------------------------------------------------
    def backup_to(self, dest) -> Path:
        """Consistent copy of the live database using SQLite's online backup API."""
        dest = Path(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.resolve() == self.path.resolve():
            raise ValidationError("Choose a different location: this is the live database file.")
        tmp = dest.with_name(dest.name + ".partial")
        if tmp.exists():
            tmp.unlink()
        target = sqlite3.connect(str(tmp))
        try:
            self.conn.backup(target)
        finally:
            target.close()
        validate_backup_file(tmp)        # make sure what we wrote is readable
        tmp.replace(dest)
        log.info("Backup written to %s", dest)
        return dest

    def restore_from(self, source) -> dict:
        """Replace the live data with a validated backup.

        The caller is expected to have taken a safety backup first
        (see backup.py which does this automatically). Older backups are
        upgraded to the current format automatically.
        """
        info = validate_backup_file(source)
        src = sqlite3.connect(Path(source).resolve().as_uri() + "?mode=ro", uri=True)
        try:
            src.backup(self.conn)
        finally:
            src.close()
        self._ensure_schema(safety_copy=False)   # upgrade old backups, recreate indexes / views
        if self.conn.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise sqlite3.DatabaseError("Integrity check failed after restore.")
        log.info("Database restored from %s", source)
        return info


def _period_where(start, end, prefix=""):
    parts, args = [], []
    if start is not None:
        parts.append(f"{prefix}purchase_date >= ?")
        args.append(start.strftime(config.DB_DATE_FORMAT))
    if end is not None:
        parts.append(f"{prefix}purchase_date <= ?")
        args.append(end.strftime(config.DB_DATE_FORMAT))
    return ((" WHERE " + " AND ".join(parts)) if parts else ""), args


def _escape_like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
