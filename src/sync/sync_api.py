"""
amenaExim - sync service used by the phone app.

The phone keeps a full copy of the data and works offline. Every change made
on the phone is queued as an "operation" with a unique op_id. When the phone
is back on the shop Wi-Fi it sends the queue here; each operation is applied
with the SAME validation as the laptop screens, exactly once (re-sending an
op_id returns the stored result, so a dropped connection never duplicates a
bill or payment). The phone then downloads a fresh snapshot.

Bills created on the phone carry a client id (UUID) until the laptop gives
them a bill number; later operations can refer to {"client": "<uuid>"}.
"""
import base64
import hashlib
import hmac
import json
import logging
import re
import secrets
import shutil
import sqlite3
import tempfile
import threading
import time
from datetime import datetime
from pathlib import Path

from core import config
from core.database import Database, ValidationError, format_bill_no, set_future_slack

log = logging.getLogger("amenaExim.sync")

SYNC_SCHEMA = """
CREATE TABLE IF NOT EXISTS sync_tokens (
    token_hash  TEXT PRIMARY KEY,
    device      TEXT,
    created_at  TIMESTAMP NOT NULL DEFAULT (strftime('%Y-%m-%d %H:%M:%S', 'now', 'localtime')),
    last_seen   TIMESTAMP
);
CREATE TABLE IF NOT EXISTS sync_ops (
    op_id       TEXT PRIMARY KEY,
    kind        TEXT,
    status      TEXT NOT NULL,
    result      TEXT,
    applied_at  TIMESTAMP NOT NULL DEFAULT (strftime('%Y-%m-%d %H:%M:%S', 'now', 'localtime'))
);
CREATE TABLE IF NOT EXISTS sync_map (
    client_id   TEXT PRIMARY KEY,
    bill_id     INTEGER NOT NULL
);
"""

TOKEN_DAYS = 120
OP_KINDS = {"create_bill", "update_bill", "add_payment", "delete_payment", "delete_bill",
            "delete_item", "set_delivery", "add_attachment", "delete_attachment", "update_customer",
            "add_bill_doc", "delete_bill_doc"}


class AuthError(Exception):
    pass


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def check_credentials(username, password) -> bool:
    user_ok = hmac.compare_digest((username or "").strip().lower().encode(),
                                  config.LOGIN_USERNAME.strip().lower().encode())
    pass_ok = hmac.compare_digest((password or "").encode(), config.LOGIN_PASSWORD.encode())
    return user_ok and pass_ok


class SyncService:
    def __init__(self, db_path=None):
        self.db = Database(db_path, check_same_thread=False)
        self.lock = threading.RLock()
        self._fails = []
        self.events = []                 # recent activity, shown on the Phone App page
        self.changes = 0                 # increases whenever the phone changed data
        self.last_phone_sync = None
        with self.lock, self.db.conn:
            self.db.conn.executescript(SYNC_SCHEMA)

    def close(self):
        with self.lock:
            self.db.close()

    def _event(self, text):
        self.events.append((datetime.now(), text))
        self.events = self.events[-200:]
        log.info(text)

    # -- auth -----------------------------------------------------------------
    def login(self, username, password, device="iPhone") -> str:
        now = time.time()
        self._fails = [t for t in self._fails if now - t < 60]
        if len(self._fails) >= 5:
            raise AuthError("Too many wrong attempts. Wait one minute and try again.")
        if not check_credentials(username, password):
            self._fails.append(now)
            raise AuthError("Incorrect username or password.")
        token = secrets.token_urlsafe(32)
        with self.lock, self.db.conn:
            self.db.conn.execute("INSERT INTO sync_tokens (token_hash, device, last_seen) VALUES "
                                 "(?, ?, strftime('%Y-%m-%d %H:%M:%S', 'now', 'localtime'))",
                                 (_hash_token(token), (device or "phone")[:60]))
            self.db.conn.execute(f"DELETE FROM sync_tokens WHERE created_at < datetime('now', "
                                 f"'localtime', '-{TOKEN_DAYS} days')")
        self._event(f"Phone logged in ({device})")
        return token

    def epoch(self) -> str:
        """Changes when the laptop's data is deleted (Delete all data): the phone then starts fresh."""
        with self.lock:
            return self.db.data_epoch()

    def check_token(self, token) -> bool:
        if not token:
            return False
        with self.lock:
            row = self.db.conn.execute(
                f"SELECT 1 FROM sync_tokens WHERE token_hash = ? AND created_at >= datetime('now', "
                f"'localtime', '-{TOKEN_DAYS} days')", (_hash_token(token),)).fetchone()
            if row:
                with self.db.conn:
                    self.db.conn.execute(
                        "UPDATE sync_tokens SET last_seen = strftime('%Y-%m-%d %H:%M:%S', 'now', "
                        "'localtime') WHERE token_hash = ?", (_hash_token(token),))
        return bool(row)

    # -- snapshot ---------------------------------------------------------------
    def snapshot(self, addresses=()) -> dict:
        self.last_phone_sync = datetime.now()
        with self.lock:
            c = self.db.conn
            customers = [{"id": r[0], "name": r[1], "phone": r[2] or ""} for r in c.execute(
                "SELECT customer_id, customer_name, phone_number FROM customers")]
            items, pays, files = {}, {}, {}
            for r in c.execute("SELECT sale_id, bill_id, product_name, quantity, "
                               "COALESCE(unit_price, amount), amount FROM sales ORDER BY sale_id"):
                items.setdefault(r[1], []).append({"id": r[0], "product": r[2], "qty": float(r[3]),
                                                   "rate": float(r[4]), "amount": float(r[5])})
            for r in c.execute("SELECT payment_id, bill_id, amount, payment_date, note FROM payments "
                               "ORDER BY payment_date, payment_id"):
                pays.setdefault(r[1], []).append({"id": r[0], "amount": float(r[2]), "date": r[3],
                                                  "note": r[4] or ""})
            for r in c.execute("SELECT attachment_id, bill_id, file_name, size_bytes FROM attachments "
                               "ORDER BY attachment_id"):
                files.setdefault(r[1], []).append({"id": r[0], "name": r[2], "size": r[3]})
            docs = {}
            for r in c.execute("SELECT doc_id, bill_id, file_name, size_bytes, total, paid, balance, created_at "
                               "FROM bill_docs ORDER BY doc_id"):
                docs.setdefault(r[1], []).append({"id": r[0], "name": r[2], "size": r[3], "total": float(r[4] or 0),
                                                  "paid": float(r[5] or 0), "balance": float(r[6] or 0),
                                                  "created": r[7]})
            client_ids = {r[1]: r[0] for r in c.execute("SELECT client_id, bill_id FROM sync_map")}
            bills = []
            for r in c.execute("SELECT bill_id, bill_no, customer_id, party_name, bill_date, "
                               "delivery_status, challan_no, dispatch_date, notes, created_at "
                               "FROM bills"):
                bills.append({"id": r[0], "no": r[1], "customer_id": r[2], "party": r[3] or "",
                              "date": r[4], "delivery": r[5], "challan": r[6] or "",
                              "dispatch": r[7] or "", "notes": r[8] or "", "created": r[9],
                              "client_id": client_ids.get(r[0]),
                              "items": items.get(r[0], []), "payments": pays.get(r[0], []),
                              "files": files.get(r[0], []), "docs": docs.get(r[0], [])})
            settings = self.db.get_settings()
        return {"server_time": datetime.now().isoformat(timespec="seconds"), "epoch": settings.get("data_epoch", ""),
                "shop": {"name": settings["shop_name"], "currency": config.CURRENCY_SYMBOL,
                         "address": settings.get("shop_address", ""), "phone": settings.get("shop_phone", ""),
                         "gstin": settings.get("shop_gstin", ""), "footer": settings.get("bill_footer", ""),
                         "paper": settings.get("bill_paper") or config.DEFAULT_BILL_PAPER,
                         "warn_days": config.PENDING_WARN_DAYS, "alert_days": config.PENDING_ALERT_DAYS,
                         "max_files": config.MAX_ATTACHMENTS_PER_BILL,
                         "max_file_mb": config.MAX_ATTACHMENT_MB},
                "addresses": list(addresses), "customers": customers, "bills": bills}

    # -- operations -------------------------------------------------------------
    def _bill_id(self, ref):
        if isinstance(ref, dict):
            if ref.get("id"):
                return int(ref["id"])
            if ref.get("client"):
                row = self.db.conn.execute("SELECT bill_id FROM sync_map WHERE client_id = ?",
                                           (str(ref["client"]),)).fetchone()
                if row:
                    return row[0]
                raise ValidationError("This bill was not saved on the laptop "
                                      "(an earlier change for it was refused).")
        raise ValidationError("Unknown bill.")

    def apply_ops(self, ops) -> list:
        set_future_slack(1)           # this thread only: tolerate a phone clock slightly ahead
        try:
            return self._apply_ops(ops)
        finally:
            set_future_slack(0)

    def _apply_ops(self, ops) -> list:
        results = []
        for op in ops or []:
            op_id = str(op.get("op_id") or "")[:80]
            kind = op.get("kind")
            if not op_id or kind not in OP_KINDS:
                results.append({"op_id": op_id, "status": "rejected", "error": "Unknown change."})
                continue
            with self.lock:
                done = self.db.conn.execute("SELECT status, result FROM sync_ops WHERE op_id = ?",
                                            (op_id,)).fetchone()
                if done:
                    res = json.loads(done[1] or "{}")
                    res.update(op_id=op_id, status=done[0], duplicate=True)
                    results.append(res)
                    continue
                try:
                    res = getattr(self, "_op_" + kind)(op.get("data") or {})
                    status = "ok"
                except ValidationError as exc:
                    res, status = {"error": str(exc)}, "rejected"
                except (sqlite3.Error, OSError) as exc:      # temporary problem: phone retries
                    log.exception("sync op failed")
                    results.append({"op_id": op_id, "status": "error", "error": str(exc)})
                    continue
                with self.db.conn:
                    self.db.conn.execute(
                        "INSERT INTO sync_ops (op_id, kind, status, result) VALUES (?, ?, ?, ?)",
                        (op_id, kind, status, json.dumps(res, default=str)))
            self._event(f"{'Saved' if status == 'ok' else 'Refused'}: {kind.replace('_', ' ')}"
                        + (f" – {res.get('label')}" if res.get("label") else "")
                        + (f" ({res['error']})" if status != "ok" else ""))
            res = dict(res, op_id=op_id, status=status)
            results.append(res)
            if status == "ok":
                self.changes += 1
        return results

    def _op_create_bill(self, d):
        client = str(d.get("client_id") or "")
        if client:
            row = self.db.conn.execute("SELECT bill_id FROM sync_map WHERE client_id = ?",
                                       (client,)).fetchone()
            if row and self.db.get_bill(row[0]):
                b = self.db.get_bill(row[0])
                return {"bill_id": b["bill_id"], "bill_no": b["bill_no"], "label": format_bill_no(b["bill_no"])}
        res = self.db.create_bill(
            d.get("name"), d.get("phone"), [(i[0], i[1], i[2]) for i in d.get("items") or []],
            d.get("date"), party=d.get("party"), paid_now=d.get("paid") or 0,
            delivery_status=d.get("delivery") or "Not Delivered", challan_no=d.get("challan"),
            dispatch_date=d.get("dispatch") or None, notes=d.get("notes"),
            update_name=bool(d.get("update_name")))
        if client:
            with self.db.conn:
                self.db.conn.execute("INSERT OR REPLACE INTO sync_map (client_id, bill_id) VALUES (?, ?)",
                                     (client, res["bill_id"]))
        return {"bill_id": res["bill_id"], "bill_no": res["bill_no"],
                "label": f"bill {format_bill_no(res['bill_no'])} for {d.get('name')}"}

    def _op_update_customer(self, d):
        try:
            cid = int(d.get("customer_id"))
        except (TypeError, ValueError):
            raise ValidationError("This buyer is not on the laptop yet.")
        u = self.db.update_customer(cid, d.get("name"), d.get("phone"))
        return {"label": f"buyer {u['customer_name']} updated"}

    def _op_update_bill(self, d):
        bid = self._bill_id(d.get("bill"))
        self.db.update_bill(bid, d.get("name"), d.get("phone"), d.get("party"), d.get("date"),
                            [(i[0], i[1], i[2], i[3]) for i in d.get("items") or []],
                            d.get("delivery") or "Not Delivered", d.get("challan"),
                            d.get("dispatch") or None, d.get("notes"),
                            update_name=bool(d.get("update_name")))
        b = self.db.get_bill(bid)
        return {"bill_id": bid, "label": f"bill {format_bill_no(b['bill_no'])} edited"}

    def _op_add_payment(self, d):
        bid = self._bill_id(d.get("bill"))
        pid = self.db.add_payment(bid, d.get("amount"), d.get("date"), d.get("note"))
        b = self.db.get_bill(bid)
        return {"payment_id": pid, "label": f"payment on bill {format_bill_no(b['bill_no'])}"}

    def _op_delete_payment(self, d):
        self.db.delete_payment(int(d.get("payment_id") or 0))
        return {"label": "payment deleted"}

    def _op_delete_bill(self, d):
        bid = self._bill_id(d.get("bill"))
        r = self.db.delete_bill(bid)
        return {"label": f"bill {format_bill_no(r['bill_no'])} deleted (in Recycle Bin)"}

    def _op_delete_item(self, d):
        self.db.delete_item(int(d.get("sale_id") or 0))
        return {"label": "item deleted"}

    def _op_set_delivery(self, d):
        bid = self._bill_id(d.get("bill"))
        self.db.set_delivery(bid, d.get("delivery"), d.get("challan"), d.get("dispatch") or None)
        return {"label": "delivery updated"}

    def _op_add_attachment(self, d):
        bid = self._bill_id(d.get("bill"))
        name = re.sub(r'[\\/:*?"<>|]+', "_", str(d.get("name") or "challan.jpg"))[:100]
        try:
            data = base64.b64decode(d.get("data") or "", validate=True)
        except (ValueError, TypeError):
            raise ValidationError("The file was damaged while sending.")
        tmpdir = Path(tempfile.mkdtemp(prefix="amena_up_"))
        try:
            p = tmpdir / name
            p.write_bytes(data)
            self.db.add_attachments(bid, [p])
        finally:
            shutil.rmtree(tmpdir, ignore_errors=True)
        return {"label": f"file {name}"}

    def _op_delete_attachment(self, d):
        self.db.delete_attachment(int(d.get("attachment_id") or 0))
        return {"label": "file removed"}

    def _op_add_bill_doc(self, d):
        bid = self._bill_id(d.get("bill"))
        try:
            data = base64.b64decode(d.get("data") or "", validate=True)
        except (ValueError, TypeError):
            raise ValidationError("The bill PDF was damaged while sending.")
        self.db.add_bill_doc(bid, data, str(d.get("name") or ""), made_on="phone")
        return {"label": "saved bill"}

    def _op_delete_bill_doc(self, d):
        self.db.delete_bill_doc(int(d.get("doc_id") or 0))
        return {"label": "saved bill removed"}

    def bill_doc(self, doc_id):
        with self.lock:
            return self.db.get_bill_doc(int(doc_id))

    # -- files ------------------------------------------------------------------
    def attachment(self, attachment_id):
        with self.lock:
            return self.db.get_attachment(int(attachment_id))

    def pdf(self, bill_id, kind="final") -> Path:
        from core import pdf_bills
        with self.lock:
            b = self.db.get_bill(int(bill_id))
            if not b:
                raise ValidationError("Bill not found.")
            items = self.db.get_bill_items(b["bill_id"])
            settings = self.db.get_settings()
            if kind == "rough":
                return pdf_bills.rough_estimate_pdf(
                    b, items, self.db.previous_balance(b["customer_id"], b["bill_id"]), settings)
            return pdf_bills.final_bill_pdf(b, items, settings, payments=self.db.get_payments(b["bill_id"]))
