"""Tests for the phone sync server.  Run:  python -m unittest discover tests"""
import base64
import gzip
import json
import os
import ssl
import sys
import tempfile
import unittest
import urllib.error
import urllib.request
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
os.environ.setdefault("AMENAEXIM_DATA_DIR", tempfile.mkdtemp(prefix="amena_sync_"))

from sync import certs  # noqa: E402
from core import config  # noqa: E402
from sync.sync_server import SyncServer, port_free  # noqa: E402

HTTPS, SETUP = 18765, 18766


class TestSyncServer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="amena_srv_"))
        cls.srv = SyncServer(cls.tmp / "sync.db", https_port=HTTPS, setup_port=SETUP,
                             host="127.0.0.1").start()
        cls.ctx = ssl.create_default_context(cafile=str(certs.cert_dir() / "amenaExim_CA.crt"))
        cls.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}),
                                                 urllib.request.HTTPSHandler(context=cls.ctx))
        cls.token = cls.call("POST", "/api/login", {"username": "Admin", "password": config.LOGIN_PASSWORD,
                                                    "device": "test"})[1]["token"]

    @classmethod
    def tearDownClass(cls):
        cls.srv.stop()

    @classmethod
    def call(cls, method, path, body=None, token=None, raw=False):
        req = urllib.request.Request(f"https://localhost:{HTTPS}{path}", method=method,
                                     data=json.dumps(body).encode() if body is not None else None)
        if token:
            req.add_header("Authorization", f"Bearer {token}")
        req.add_header("Accept-Encoding", "gzip")
        try:
            with cls.opener.open(req, timeout=15) as r:
                data = r.read()
                if r.headers.get("Content-Encoding") == "gzip":
                    data = gzip.decompress(data)
                return r.status, (data if raw else json.loads(data)), r.headers
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}"), e.headers

    def sync(self, *ops):
        code, body, _ = self.call("POST", "/api/sync", {"ops": list(ops)}, self.token)
        self.assertEqual(code, 200)
        return body["results"]

    def test_01_tls_trusted_by_ca_and_ping(self):
        code, body, _ = self.call("GET", "/api/ping")
        self.assertEqual((code, body["ok"]), (200, True))

    def test_02_auth(self):
        self.assertEqual(self.call("POST", "/api/login", {"username": "admin", "password": "no"})[0], 401)
        self.assertEqual(self.call("GET", "/api/snapshot")[0], 401)
        self.assertEqual(self.call("GET", "/api/snapshot", token="bad")[0], 401)

    def test_03_create_bill_idempotent_and_client_refs(self):
        t = date.today().isoformat()
        op = {"op_id": "op-1", "kind": "create_bill",
              "data": {"client_id": "cl-1", "name": "Sarah", "phone": "98765 43210", "party": "Khan",
                       "date": t, "items": [["Rice", 2, 100], ["Dal", 1, 50]], "paid": 50,
                       "delivery": "Dispatched", "challan": "C-9"}}
        r = self.sync(op, {"op_id": "op-2", "kind": "add_payment",
                           "data": {"bill": {"client": "cl-1"}, "amount": 100, "date": t, "note": "cash"}})
        self.assertEqual([x["status"] for x in r], ["ok", "ok"])
        r2 = self.sync(op)                                   # re-sent after a dropped connection
        self.assertTrue(r2[0]["duplicate"])
        self.assertEqual(r2[0]["bill_no"], r[0]["bill_no"])
        snap = self.call("GET", "/api/snapshot", token=self.token)[1]
        bills = [b for b in snap["bills"] if b["client_id"] == "cl-1"]
        self.assertEqual(len(bills), 1)
        b = bills[0]
        self.assertEqual((len(b["items"]), sum(p["amount"] for p in b["payments"]), b["notes"],
                          b["challan"]), (2, 150.0, "Party: Khan", "C-9"))

    def test_04_rejections_keep_data_clean(self):
        t = date.today().isoformat()
        r = self.sync({"op_id": "bad-1", "kind": "create_bill",
                       "data": {"client_id": "cl-bad", "name": "X", "phone": "12", "date": t,
                                "items": [["A", 1, 10]]}},
                      {"op_id": "bad-2", "kind": "add_payment",
                       "data": {"bill": {"client": "cl-bad"}, "amount": 5, "date": t}},
                      {"op_id": "bad-3", "kind": "create_bill",
                       "data": {"client_id": "cl-x", "name": "Y", "phone": "9000000001", "date": t,
                                "items": [["A", 1, 10]], "paid": 20}})
        self.assertEqual([x["status"] for x in r], ["rejected"] * 3)
        self.assertIn("phone", r[0]["error"].lower())
        self.assertIn("not saved", r[1]["error"])

    def test_05_edit_delete_attach_pdf(self):
        t = (date.today() - timedelta(days=3)).isoformat()
        r = self.sync({"op_id": "e-1", "kind": "create_bill",
                       "data": {"client_id": "cl-e", "name": "Ravi", "phone": "9123456780", "date": t,
                                "items": [["Oil", 2, 500], ["Salt", 10, 20]]}})
        bid = r[0]["bill_id"]
        snap = self.call("GET", "/api/snapshot", token=self.token)[1]
        b = next(x for x in snap["bills"] if x["id"] == bid)
        oil = b["items"][0]["id"]
        img = base64.b64encode(b"\xff\xd8\xff\xe0fakejpeg" * 50).decode()
        r = self.sync(
            {"op_id": "e-2", "kind": "update_bill",
             "data": {"bill": {"id": bid}, "name": "Ravi", "phone": "9123456780", "party": "Mehta",
                      "date": t, "items": [[oil, "Oil", 3, 500], [None, "Sugar", 1, 40]],
                      "delivery": "Delivered", "challan": "", "dispatch": "", "notes": "edited"}},
            {"op_id": "e-3", "kind": "add_attachment",
             "data": {"bill": {"id": bid}, "name": "challan photo.jpg", "data": img}},
            {"op_id": "e-4", "kind": "set_delivery",
             "data": {"bill": {"id": bid}, "delivery": "Dispatched", "challan": "CH-5", "dispatch": t}})
        self.assertEqual([x["status"] for x in r], ["ok", "ok", "ok"], r)
        snap = self.call("GET", "/api/snapshot", token=self.token)[1]
        b = next(x for x in snap["bills"] if x["id"] == bid)
        self.assertEqual(sorted(i["product"] for i in b["items"]), ["Oil", "Sugar"])
        self.assertEqual((b["notes"], b["delivery"], b["challan"], len(b["files"])),
                         ("edited \u2022 Party: Mehta", "Dispatched", "CH-5", 1))
        code, data, hdr = self.call("GET", f"/api/files/{b['files'][0]['id']}", token=self.token, raw=True)
        self.assertEqual((code, data), (200, base64.b64decode(img)))
        code, pdf, hdr = self.call("GET", f"/api/bills/{bid}/pdf?kind=final", token=self.token, raw=True)
        self.assertEqual((code, pdf[:5], hdr.get("Content-Type")), (200, b"%PDF-", "application/pdf"))
        r = self.sync({"op_id": "e-5", "kind": "delete_bill", "data": {"bill": {"id": bid}}})
        self.assertEqual(r[0]["status"], "ok")
        snap = self.call("GET", "/api/snapshot", token=self.token)[1]
        self.assertFalse(any(x["id"] == bid for x in snap["bills"]))

    def test_06_setup_page_and_profile(self):
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(f"http://127.0.0.1:{SETUP}/", timeout=10) as r:
            html = r.read().decode()
        self.assertIn(f"https://127.0.0.1:{HTTPS}/", html)
        with opener.open(f"http://127.0.0.1:{SETUP}/amenaExim.mobileconfig", timeout=10) as r:
            self.assertEqual(r.headers["Content-Type"], "application/x-apple-aspen-config")
            self.assertIn(b"com.apple.security.root", r.read())

    def test_07_static_app_and_no_path_escape(self):
        code, body, hdr = self.call("GET", "/", raw=True)
        self.assertEqual(code, 200)
        code, body, hdr = self.call("GET", "/../../config.py", raw=True)
        self.assertNotIn(b"LOGIN_PASSWORD", body)


if __name__ == "__main__":
    unittest.main()
