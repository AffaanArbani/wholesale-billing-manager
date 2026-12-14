"""Unit tests for the data layer, export and backup.  Run:  python -m unittest discover tests"""
import os
import sqlite3
import sys
import tempfile
import unittest
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
os.environ["AMENAEXIM_DATA_DIR"] = tempfile.mkdtemp(prefix="amena_test_")

from core import config  # noqa: E402
from core import database as dbm  # noqa: E402
from core.backup import restore_backup, create_backup, daily_auto_backup  # noqa: E402
from core.excel_export import export_sales  # noqa: E402
from ui.auth import check_credentials  # noqa: E402


class Sub:
    def assertSub(self, actual, expected):
        self.assertEqual({k: actual[k] for k in expected}, expected)


unittest.TestCase.assertSub = Sub.assertSub


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="amena_case_"))
        self.db = dbm.Database(self.tmp / "t.db")

    def tearDown(self):
        self.db.close()


class TestValidation(unittest.TestCase):
    def test_phone(self):
        self.assertEqual(dbm.normalize_phone("98765 43210"), "9876543210")
        self.assertEqual(dbm.normalize_phone("+91 98765-43210"), "9876543210")
        self.assertEqual(dbm.normalize_phone("09876543210"), "9876543210")
        for bad in ("", "12ab", "123", "1" * 16, "98765x43210"):
            with self.assertRaises(dbm.ValidationError):
                dbm.normalize_phone(bad)

    def test_amount(self):
        self.assertEqual(dbm.parse_amount("1,250.5"), Decimal("1250.50"))
        self.assertEqual(dbm.parse_amount("₹ 99"), Decimal("99.00"))
        for bad in ("", "abc", "-1", "0", "0.001", "nan", "inf", "1e20"):
            with self.assertRaises(dbm.ValidationError, msg=bad):
                dbm.parse_amount(bad)

    def test_date(self):
        self.assertEqual(dbm.parse_date("05-03-2025"), date(2025, 3, 5))
        self.assertEqual(dbm.parse_date("05/03/2025"), date(2025, 3, 5))
        for bad in ("", "31-02-2025", "2025-13-01", "hello",
                    (date.today() + timedelta(days=1)).strftime("%d-%m-%Y")):
            with self.assertRaises(dbm.ValidationError, msg=bad):
                dbm.parse_date(bad)

    def test_format(self):
        self.assertEqual(dbm.format_amount(1234567.5), "₹ 12,34,567.50")
        self.assertEqual(dbm.format_amount(999), "₹ 999.00")

    def test_credentials(self):
        self.assertTrue(check_credentials("admin", "Admin@123"))
        self.assertTrue(check_credentials(" Admin ", "Admin@123"))
        self.assertFalse(check_credentials("admin", "admin@123"))
        self.assertFalse(check_credentials("admin", ""))
        self.assertFalse(check_credentials("other", "Admin@123"))


class TestDatabase(Base):
    def test_sales_and_customers(self):
        r1 = self.db.add_sale("Ravi", "9876543210", "Rice", "100", date.today())
        r2 = self.db.add_sale("Ravi", "+91 9876543210", "Rice", "100", date.today())
        self.assertTrue(r1["customer_created"])
        self.assertFalse(r2["customer_created"])
        self.assertNotEqual(r1["sale_id"], r2["sale_id"])       # never overwritten
        self.assertSub(self.db.stats(), {"customers": 1, "sales": 2, "total": 200.0})

    def test_name_update_keeps_history(self):
        self.db.add_sale("Ravi", "9876543210", "A", "10", date.today())
        r = self.db.add_sale("Ravi K", "9876543210", "B", "20", date.today(), update_name=True)
        self.assertTrue(r["name_updated"])
        c = self.db.get_customer_by_phone("9876543210")
        self.assertEqual(c["customer_name"], "Ravi K")
        self.assertEqual(len(self.db.get_history(c["customer_id"])), 2)
        self.db.add_sale("Other", "9876543210", "C", "5", date.today(), update_name=False)
        self.assertEqual(self.db.get_customer_by_phone("9876543210")["customer_name"], "Ravi K")

    def test_invalid_sale_writes_nothing(self):
        with self.assertRaises(dbm.ValidationError):
            self.db.add_sale("New", "9000000000", "", "10", date.today())
        self.assertEqual(self.db.stats()["customers"], 0)

    def test_unique_phone_constraint(self):
        self.db.add_sale("A", "9000000000", "x", "1", date.today())
        with self.assertRaises(sqlite3.IntegrityError):
            with self.db.conn:
                self.db.conn.execute("INSERT INTO customers (customer_name, phone_number) VALUES (?, ?)",
                                     ("B", "9000000000"))

    def test_history_order_and_totals(self):
        t = date.today()
        self.db.add_sale("A", "9000000000", "old", "1.10", t - timedelta(days=9))
        self.db.add_sale("A", "9000000000", "new", "2.20", t)
        self.db.add_sale("A", "9000000000", "mid", "3.30", t - timedelta(days=2))
        cid = self.db.get_customer_by_phone("9000000000")["customer_id"]
        self.assertEqual([h["product_name"] for h in self.db.get_history(cid)], ["new", "mid", "old"])
        self.assertSub(self.db.customer_totals(cid), {"entries": 3, "total": 6.6})

    def test_search(self):
        self.db.add_sale("Ravi Traders", "9876543210", "x", "1", date.today())
        self.db.add_sale("Ravi Kumar", "9000011111", "x", "1", date.today())
        self.db.add_sale("Meena 100%_Stores", "9123456780", "x", "1", date.today())
        self.assertEqual(len(self.db.search_customers(phone="98765 43210")), 1)
        self.assertEqual(len(self.db.search_customers(phone="43210")), 1)
        self.assertEqual(len(self.db.search_customers(name="ravi")), 2)
        self.assertEqual(len(self.db.search_customers(name="100%_")), 1)
        self.assertEqual(len(self.db.search_customers(name="%")), 1)   # literal, not wildcard
        self.assertEqual(self.db.search_customers(phone="9999999999"), [])
        with self.assertRaises(dbm.ValidationError):
            self.db.search_customers()
        with self.assertRaises(dbm.ValidationError):
            self.db.search_customers(phone="12")

    def test_many_records(self):
        with self.db.conn:
            self.db.conn.execute("INSERT INTO customers (customer_name, phone_number) VALUES ('Big', '9111111111')")
        for i in range(3000):
            self.db.add_sale("Big", "9111111111", f"Item {i}", "1.25", date.today())
        cid = self.db.get_customer_by_phone("9111111111")["customer_id"]
        self.assertEqual(len(self.db.get_history(cid)), 3000)
        self.assertEqual(self.db.customer_totals(cid)["total"], 3750.0)


class TestMultiItemAndPeriods(Base):
    def test_add_sales_batch(self):
        r = self.db.add_sales("Ravi", "9876543210", [("Rice", "100"), ("Dal", "50.25"), ("Rice", "100")],
                              date.today())
        self.assertEqual(len(r["sale_ids"]), 3)
        self.assertEqual(r["total"], Decimal("250.25"))
        self.assertEqual(self.db.stats()["sales"], 3)

    def test_batch_is_all_or_nothing(self):
        with self.assertRaises(dbm.ValidationError) as cm:
            self.db.add_sales("Ravi", "9876543210", [("Rice", "100"), ("", "5")], date.today())
        self.assertIn("Item 2", str(cm.exception))
        with self.assertRaises(dbm.ValidationError):
            self.db.add_sales("Ravi", "9876543210", [], date.today())
        self.assertSub(self.db.stats(), {"customers": 0, "sales": 0, "total": 0})

    def test_periods(self):
        t = date.today()
        jan1 = date(t.year, 1, 1)
        self.db.add_sales("A", "9000000000", [("x", "10"), ("y", "20")], t)
        self.db.add_sale("B", "9000000001", "z", "5", jan1)
        self.db.add_sale("A", "9000000000", "old", "7", date(t.year - 2, 6, 15))
        self.assertEqual(self.db.period_stats(t, t)["sales"], 2 + (1 if t == jan1 else 0))
        y = self.db.period_stats(jan1, date(t.year, 12, 31))
        self.assertEqual((y["customers"], y["sales"], y["total"]), (2, 3, 35.0))
        old = self.db.period_stats(date(t.year - 2, 6, 1), date(t.year - 2, 6, 30))
        self.assertEqual((old["customers"], old["sales"], old["total"]), (1, 1, 7.0))
        self.assertEqual(self.db.period_stats()["sales"], 4)
        self.assertEqual(len(self.db.period_sales(jan1, date(t.year, 12, 31))), 3)
        self.assertEqual(self.db.period_stats(date(1999, 1, 1), date(1999, 12, 31))["total"], 0)
        self.assertIn(t.year - 2, self.db.sale_years())


class TestQuantity(Base):
    def test_qty_price(self):
        r = self.db.add_sales("A", "9000000000", [("Rice", "3", "1050.50"), ("Oil", "2.5", "99.99")],
                              date.today())
        self.assertEqual(r["total"], Decimal("3151.50") + Decimal("249.98"))   # 249.975 -> 249.98
        h = {x["product_name"]: x for x in self.db.get_history(r["customer_id"])}
        self.assertEqual((h["Rice"]["quantity"], h["Rice"]["unit_price"], h["Rice"]["amount"]),
                         (3, 1050.5, 3151.5))
        for bad in ("0", "-1", "abc", "1.0001", ""):
            with self.assertRaises(dbm.ValidationError):
                self.db.add_sales("A", "9000000000", [("x", bad, "10")], date.today())
        self.assertEqual(dbm.format_qty(Decimal("2.500")), "2.5")
        self.assertEqual(dbm.format_qty(3), "3")

    def test_upgrade_v1_database(self):
        old = self.tmp / "v1.db"
        c = sqlite3.connect(old)
        c.executescript("""
            CREATE TABLE customers (customer_id INTEGER PRIMARY KEY AUTOINCREMENT,
                customer_name TEXT NOT NULL, phone_number TEXT NOT NULL UNIQUE);
            CREATE TABLE sales (sale_id INTEGER PRIMARY KEY AUTOINCREMENT,
                customer_id INTEGER NOT NULL REFERENCES customers(customer_id),
                product_name TEXT NOT NULL, amount NUMERIC NOT NULL CHECK (amount > 0),
                purchase_date DATE NOT NULL, created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP);
            INSERT INTO customers VALUES (1, 'Old', '9000000000');
            INSERT INTO sales (customer_id, product_name, amount, purchase_date)
                VALUES (1, 'Rice', 1850, '2026-11-01');""")
        c.commit()
        c.close()
        self.assertEqual(dbm.validate_backup_file(old)["sales"], 1)   # old backups still valid
        before = set(config.get_auto_backup_dir().glob("*PreUpgrade*"))
        d = dbm.Database(old)
        try:
            h = d.get_history(1)[0]
            self.assertEqual((h["quantity"], h["unit_price"], h["amount"]), (1, 1850, 1850))
            self.assertEqual(d.stats()["total"], 1850.0)
            self.assertTrue(set(config.get_auto_backup_dir().glob("*PreUpgrade*")) - before)
            d.add_sales("Old", "9000000000", [("Dal", 2, 100)], date.today())
            self.assertEqual(d.stats()["sales"], 2)
        finally:
            d.close()

    def test_restore_v1_backup_into_v2(self):
        old = self.tmp / "v1_backup.db"
        c = sqlite3.connect(old)
        c.executescript("""
            CREATE TABLE customers (customer_id INTEGER PRIMARY KEY AUTOINCREMENT,
                customer_name TEXT NOT NULL, phone_number TEXT NOT NULL UNIQUE);
            CREATE TABLE sales (sale_id INTEGER PRIMARY KEY AUTOINCREMENT,
                customer_id INTEGER NOT NULL REFERENCES customers(customer_id),
                product_name TEXT NOT NULL, amount NUMERIC NOT NULL CHECK (amount > 0),
                purchase_date DATE NOT NULL, created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP);
            INSERT INTO customers VALUES (1, 'Old', '9000000000');
            INSERT INTO sales (customer_id, product_name, amount, purchase_date)
                VALUES (1, 'Rice', 500, '2026-11-01');""")
        c.commit()
        c.close()
        self.db.add_sales("New", "9111111111", [("x", 2, 5)], date.today())
        restore_backup(self.db, old)
        h = self.db.get_history(1)[0]
        self.assertEqual((h["quantity"], h["unit_price"], h["amount"]), (1, 500, 500))
        self.db.add_sales("Old", "9000000000", [("Dal", 3, 10)], date.today())
        self.assertSub(self.db.stats(), {"customers": 1, "sales": 2, "total": 530.0})


class TestBackupExport(Base):
    def test_backup_restore_cycle(self):
        self.db.add_sale("A", "9000000000", "x", "10", date.today())
        b = create_backup(self.db, self.tmp / "backup")          # .db added
        self.assertEqual(b.suffix, ".db")
        self.db.add_sale("B", "9000000001", "y", "20", date.today())
        info = restore_backup(self.db, b)
        self.assertEqual(self.db.stats()["sales"], 1)
        self.assertTrue(Path(info["safety_copy"]).exists())
        self.assertEqual(dbm.validate_backup_file(info["safety_copy"])["sales"], 2)
        # app keeps working after restore
        self.db.add_sale("C", "9000000002", "z", "5", date.today())
        self.assertEqual(self.db.stats()["sales"], 2)

    def test_invalid_backups_rejected(self):
        self.db.add_sale("A", "9000000000", "x", "10", date.today())
        junk = self.tmp / "junk.db"
        junk.write_bytes(b"not a database" * 50)
        other = self.tmp / "other.db"
        c = sqlite3.connect(other)
        c.execute("CREATE TABLE foo (x)")
        c.commit()
        c.close()
        for bad in (junk, other, self.tmp / "missing.db"):
            with self.assertRaises(dbm.ValidationError):
                restore_backup(self.db, bad)
        self.assertEqual(self.db.stats()["sales"], 1)

    def test_export(self):
        from openpyxl import load_workbook
        self.db.add_sale("A", "9000000000", "x", "10.5", date.today())
        self.db.add_sale("B", "0123456789", "y", "1500", date.today() - timedelta(days=1))
        out = self.tmp / "e.xlsx"
        self.assertEqual(export_sales(self.db, out), 2)
        ws = load_workbook(out).active
        self.assertEqual(ws.freeze_panes, "A2")
        self.assertEqual(ws.auto_filter.ref, "A1:J3")
        self.assertEqual([r[3] for r in ws.iter_rows(min_row=2, values_only=True)],
                         ["9000000000", "0123456789"])   # leading zero kept as text
        self.assertEqual(self.db.stats()["sales"], 2)     # export didn't change data

    def test_daily_auto_backup(self):
        self.db.add_sale("A", "9000000000", "x", "10", date.today())
        self.assertIsNotNone(daily_auto_backup(self.db))
        self.assertIsNone(daily_auto_backup(self.db))     # once per day


if __name__ == "__main__":
    unittest.main()


# ---------------------------------------------------------------------------
# v2.0: bills, party, payments, attachments, recycle bin
# ---------------------------------------------------------------------------
class TestBillsV2(Base):
    def test_one_save_is_one_bill_with_party_and_payment(self):
        r = self.db.create_bill("Sarah", "9876543210", [("Rice", 2, 100), ("Dal", 1, 50)],
                                date.today(), party="Khan Stores", paid_now=100,
                                delivery_status="Dispatched", challan_no="C-1")
        b = self.db.get_bill(r["bill_id"])
        self.assertEqual((b["item_count"], b["total"], b["paid"], b["pending"], b["status"]),
                         (2, 250.0, 100.0, 150.0, "Partial"))
        # v2.1: Party is no longer a field - an old-style party value is kept in the note
        self.assertEqual((b["party_name"], b["notes"], b["challan_no"], b["bill_no"]),
                         (None, "Party: Khan Stores", "C-1", 1))
        r2 = self.db.create_bill("Sarah", "9876543210", [("Oil", 1, 10)], date.today(), party="self")
        self.assertIsNone(self.db.get_bill(r2["bill_id"])["notes"])
        self.assertEqual(self.db.get_bill(r2["bill_id"])["bill_no"], 2)

    def test_validation(self):
        with self.assertRaises(dbm.ValidationError):
            self.db.create_bill("A", "9000000000", [("x", 1, 10)], date.today(), paid_now=11)
        with self.assertRaises(dbm.ValidationError):
            self.db.create_bill("A", "9000000000", [("x", 1, 10)], date.today(), delivery_status="Lost")
        with self.assertRaises(dbm.ValidationError):
            self.db.create_bill("A", "9000000000", [("x", 1, 10)], date.today() - timedelta(days=2),
                                dispatch_date=date.today() - timedelta(days=5))
        self.assertEqual(self.db.stats()["bills"], 0)

    def test_payments_and_status(self):
        r = self.db.create_bill("A", "9000000000", [("x", 1, 1000)], date.today() - timedelta(days=20))
        b = self.db.get_bill(r["bill_id"])
        self.assertEqual((b["status"], b["pending_days"]), ("Pending", 20))
        self.db.add_payment(r["bill_id"], 400, date.today())
        self.assertEqual(self.db.get_bill(r["bill_id"])["status"], "Partial")
        with self.assertRaises(dbm.ValidationError):
            self.db.add_payment(r["bill_id"], 601, date.today())
        with self.assertRaises(dbm.ValidationError):        # before bill date
            self.db.add_payment(r["bill_id"], 1, date.today() - timedelta(days=30))
        self.db.add_payment(r["bill_id"], 600, date.today())
        b = self.db.get_bill(r["bill_id"])
        self.assertEqual((b["status"], b["pending"], b["pending_days"]), ("Paid", 0.0, None))

    def test_filters_and_sort(self):
        t = date.today()
        a = self.db.create_bill("A", "9000000000", [("x", 1, 100)], t - timedelta(days=40))
        b = self.db.create_bill("B", "9000000001", [("y", 1, 100)], t - timedelta(days=5), paid_now=100)
        c = self.db.create_bill("A", "9000000000", [("z", 1, 100)], t, paid_now=50, party="P1")
        self.assertEqual([x["bill_id"] for x in self.db.list_bills(status="Paid")], [b["bill_id"]])
        self.assertEqual([x["bill_id"] for x in self.db.list_bills(status="Partial")], [c["bill_id"]])
        self.assertEqual(self.db.list_bills(sort="oldest_pending")[0]["bill_id"], a["bill_id"])
        self.assertEqual(len(self.db.list_bills(start=t - timedelta(days=6), end=t)), 2)
        self.assertEqual(len(self.db.list_bills(text="p1")), 1)
        tot = self.db.totals_of(self.db.list_bills())
        self.assertEqual((tot["total"], tot["paid"], tot["pending"]), (300.0, 150.0, 150.0))

    def test_optional_phone_same_name_same_customer(self):
        r1 = self.db.create_bill("Ramesh", "", [("x", 1, 100)], date.today())
        r2 = self.db.create_bill("  ramesh ", None, [("y", 1, 200)], date.today())
        self.assertEqual(r1["customer_id"], r2["customer_id"])
        self.assertTrue(r1["customer_created"])
        self.assertFalse(r2["customer_created"])
        self.assertIsNone(self.db.get_customer(r1["customer_id"])["phone_number"])
        r3 = self.db.create_bill("Suresh", "", [("z", 1, 5)], date.today())
        self.assertNotEqual(r3["customer_id"], r1["customer_id"])
        # adding the phone later keeps the same buyer and history
        self.db.update_customer(r1["customer_id"], "Ramesh", "98111 22233")
        self.assertEqual(self.db.get_customer_by_phone("9811122233")["customer_id"], r1["customer_id"])
        res = self.db.smart_search(name="ramesh")
        self.assertEqual([(m["kind"], m["bills"], m["total"]) for m in res], [("buyer", 2, 300.0)])
        with self.assertRaises(dbm.ValidationError):        # phone already used by another buyer
            self.db.update_customer(r3["customer_id"], "Suresh", "9811122233")

    def test_edit_bill_and_recycle_bin(self):
        r = self.db.create_bill("A", "9000000000", [("x", 2, 100), ("y", 1, 50)], date.today(),
                                paid_now=100)
        items = self.db.get_bill_items(r["bill_id"])
        self.db.update_bill(r["bill_id"], "A", "9000000000", "P", date.today(),
                            [(items[0]["sale_id"], "x", 3, 100), (None, "new", 1, 5)], "Delivered")
        b = self.db.get_bill(r["bill_id"])
        self.assertEqual((b["total"], b["item_count"], b["notes"]), (305.0, 2, "Party: P"))
        self.assertEqual([d["kind"] for d in self.db.list_deleted()], ["item"])
        with self.assertRaises(dbm.ValidationError):      # total below paid
            self.db.update_bill(r["bill_id"], "A", "9000000000", "P", date.today(),
                                [(items[0]["sale_id"], "x", 1, 50)], "Delivered")
        g = self.db.delete_bill(r["bill_id"])["group_id"]
        self.assertIsNone(self.db.get_bill(r["bill_id"]))
        self.assertEqual(self.db.stats()["sales"], 0)
        self.db.restore_deleted(g)
        b = self.db.get_bill(r["bill_id"])
        self.assertEqual((b["total"], b["paid"], b["item_count"]), (305.0, 100.0, 2))
        with self.assertRaises(dbm.ValidationError):
            self.db.restore_deleted(g)                    # only once

    def test_attachments_limit_and_backup(self):
        f = self.tmp / "c.pdf"
        f.write_bytes(b"%PDF-1.4 test challan")
        r = self.db.create_bill("A", "9000000000", [("x", 1, 10)], date.today(), attachments=[f, f])
        self.assertEqual(self.db.get_bill(r["bill_id"])["attach_count"], 2)
        self.db.add_attachments(r["bill_id"], [f, f, f])
        with self.assertRaises(dbm.ValidationError):
            self.db.add_attachments(r["bill_id"], [f])
        bad = self.tmp / "x.exe"
        bad.write_bytes(b"MZ")
        with self.assertRaises(dbm.ValidationError):
            self.db.create_bill("A", "9000000000", [("x", 1, 10)], date.today(), attachments=[bad])
        a = self.db.list_attachments(r["bill_id"])[0]
        out = self.db.export_attachment(a["attachment_id"], folder=self.tmp)
        self.assertEqual(out.read_bytes(), f.read_bytes())
        b = create_backup(self.db, self.tmp / "with_files.db")
        d2 = dbm.Database(b)
        try:
            self.assertEqual(d2.get_bill(r["bill_id"])["attach_count"], 5)
        finally:
            d2.close()

    def test_delete_last_item_refused(self):
        r = self.db.create_bill("A", "9000000000", [("x", 1, 10)], date.today())
        with self.assertRaises(dbm.ValidationError):
            self.db.delete_item(r["sale_ids"][0])

    def test_series(self):
        t = date.today()
        r = self.db.create_bill("A", "9000000000", [("x", 1, 1000)], t, paid_now=300)
        w = self.db.sales_series("weekly", 4)
        m = self.db.sales_series("monthly", 3)
        self.assertEqual((w[-1]["sales"], w[-1]["collected"], len(w)), (1000.0, 300.0, 4))
        self.assertEqual((m[-1]["sales"], m[-1]["collected"], len(m)), (1000.0, 300.0, 3))

    def test_pdfs(self):
        from core import pdf_bills
        r = self.db.create_bill("A", "9000000000", [("x", 2, 1000)], date.today(), paid_now=500)
        b = self.db.get_bill(r["bill_id"])
        it = self.db.get_bill_items(r["bill_id"])
        st = self.db.get_settings()
        p1 = pdf_bills.final_bill_pdf(b, it, st, self.db.get_payments(r["bill_id"]), folder=self.tmp)
        p2 = pdf_bills.rough_estimate_pdf(b, it, 0, st, folder=self.tmp)
        for p in (p1, p2):
            self.assertEqual(p.read_bytes()[:5], b"%PDF-")
