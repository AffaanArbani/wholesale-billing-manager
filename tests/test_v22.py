"""v2.2: saved bills, delete buyer / all data, recycle bin, data id for the phone, bill PDF."""
import base64
import os
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
os.environ.setdefault("AMENAEXIM_DATA_DIR", tempfile.mkdtemp(prefix="amena_v22_"))

from core import database as dbm  # noqa: E402
from core import pdf_bills  # noqa: E402
from core.backup import create_backup, restore_backup  # noqa: E402
from sync.sync_api import SyncService  # noqa: E402


class TestV22(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="amena_v22c_"))
        self.db = dbm.Database(self.tmp / "t.db")
        t = date.today()
        self.b1 = self.db.create_bill("Sarah", "9876543210", [("Rice", 2, 100)], t - timedelta(days=5))
        self.b2 = self.db.create_bill("Sarah", "9876543210", [("Dal", 1, 500), ("Oil", 2, 250)], t,
                                      paid_now=300)

    def tearDown(self):
        self.db.close()

    def pdf(self, bid):
        b = self.db.get_bill(bid)
        return pdf_bills.final_bill_pdf(b, self.db.get_bill_items(bid), self.db.get_settings(),
                                        payments=self.db.get_payments(bid),
                                        previous_balance=self.db.previous_balance(b["customer_id"], bid),
                                        folder=self.tmp)

    def test_bill_pdf_and_saved_bills(self):
        self.db.add_payment(self.b2["bill_id"], 200, date.today(), "cash")
        p = self.pdf(self.b2["bill_id"])
        data = p.read_bytes()
        self.assertEqual(data[:4], b"%PDF")
        d1 = self.db.add_bill_doc(self.b2["bill_id"], data, p.name)
        self.db.add_payment(self.b2["bill_id"], 100, date.today(), "cash")
        d2 = self.db.add_bill_doc(self.b2["bill_id"], self.pdf(self.b2["bill_id"]).read_bytes())
        docs = self.db.list_bill_docs(self.b2["bill_id"])
        self.assertEqual([d["doc_id"] for d in docs], [d1, d2])
        self.assertEqual((docs[0]["paid"], docs[0]["balance"]), (500.0, 500.0))
        self.assertEqual((docs[1]["paid"], docs[1]["balance"]), (600.0, 400.0))
        self.assertEqual(self.db.get_bill(self.b2["bill_id"])["attach_count"], 0)   # not a challan file
        with self.assertRaises(dbm.ValidationError):
            self.db.add_bill_doc(self.b2["bill_id"], b"not a pdf")
        # delete -> recycle bin -> restore
        g = self.db.delete_bill_doc(d1)["group_id"]
        self.assertEqual(len(self.db.list_bill_docs(self.b2["bill_id"])), 1)
        self.db.restore_deleted(g)
        self.assertEqual(len(self.db.list_bill_docs(self.b2["bill_id"])), 2)
        # deleting the bill keeps its saved bills in the recycle bin, restore brings them back
        g = self.db.delete_bill(self.b2["bill_id"])["group_id"]
        self.db.restore_deleted(g)
        nb = [b for b in self.db.list_bills() if b["total"] == 1000][0]
        self.assertEqual(len(self.db.list_bill_docs(nb["bill_id"])), 2)

    def test_customers_count_and_delete_buyer(self):
        self.db.create_bill("Ravi", None, [("Salt", 1, 10)], date.today())
        self.assertEqual(self.db.stats()["customers"], 2)
        ravi = self.db.find_customer_by_name("Ravi")
        bid = self.db.list_bills(customer_id=ravi["customer_id"])[0]["bill_id"]
        with self.assertRaises(dbm.ValidationError):
            self.db.delete_customer(ravi["customer_id"])            # still has a bill
        self.db.delete_bill(bid)
        self.assertEqual(self.db.stats()["customers"], 1)           # no bills -> not counted
        self.db.delete_customer(ravi["customer_id"])
        self.assertIsNone(self.db.get_customer(ravi["customer_id"]))

    def test_recycle_bin_purge_and_empty(self):
        g1 = self.db.delete_bill(self.b1["bill_id"])["group_id"]
        self.db.delete_bill(self.b2["bill_id"])
        self.assertEqual(self.db.purge_deleted(g1) > 0, True)
        self.assertEqual(len(self.db.list_deleted()), 1)
        self.assertEqual(self.db.empty_recycle_bin(), 1)
        self.assertEqual(self.db.list_deleted(), [])

    def test_delete_all_and_restore_change_data_id(self):
        self.db.add_bill_doc(self.b2["bill_id"], self.pdf(self.b2["bill_id"]).read_bytes())
        self.db.save_settings({"shop_name": "My Shop"})
        bk = create_backup(self.db, self.tmp / "before.db")
        e0 = self.db.data_epoch()
        e1 = self.db.delete_all_data()
        self.assertNotEqual(e0, e1)
        s = self.db.stats()
        self.assertEqual((s["bills"], s["sales"], s["customers"]), (0, 0, 0))
        self.assertEqual(self.db.conn.execute("SELECT COUNT(*) FROM customers").fetchone()[0], 0)
        self.assertEqual(self.db.list_deleted(), [])
        self.assertEqual(self.db.get_settings()["shop_name"], "My Shop")         # shop details kept
        r = self.db.create_bill("New", None, [("A", 1, 10)], date.today())
        self.assertEqual(r["bill_no"], 1)                                       # numbering restarts
        restore_backup(self.db, bk)
        self.assertEqual(self.db.stats()["bills"], 2)
        self.assertNotIn(self.db.data_epoch(), ("", e1))                        # phone will refresh
        self.assertEqual(len(self.db.list_bill_docs(self.b2["bill_id"])), 1)

    def test_sync_ops_for_saved_bills(self):
        svc = SyncService(self.tmp / "t.db")
        try:
            data = base64.b64encode(self.pdf(self.b1["bill_id"]).read_bytes()).decode()
            r = svc.apply_ops([{"op_id": "d1", "kind": "add_bill_doc",
                                "data": {"bill": {"id": self.b1["bill_id"]}, "name": "Bill_x.pdf", "data": data}}])
            self.assertEqual(r[0]["status"], "ok")
            snap = svc.snapshot()
            b = [x for x in snap["bills"] if x["id"] == self.b1["bill_id"]][0]
            self.assertEqual(len(b["docs"]), 1)
            self.assertIn("epoch", snap)
            self.assertEqual(svc.bill_doc(b["docs"][0]["id"])["data"][:4], b"%PDF")
            r = svc.apply_ops([{"op_id": "d2", "kind": "delete_bill_doc", "data": {"doc_id": b["docs"][0]["id"]}}])
            self.assertEqual(r[0]["status"], "ok")
            self.assertEqual(svc.snapshot()["shop"]["paper"] in ("A4", "A5"), True)
        finally:
            svc.close() if hasattr(svc, "close") else None


if __name__ == "__main__":
    unittest.main()
