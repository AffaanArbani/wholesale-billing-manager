"""
amenaExim - Wi-Fi sync server for the phone app.

  https://<laptop>:8765/   the phone app itself and its API (/api/...)
  http://<laptop>:8766/    one-time setup page: install the certificate on the iPhone

Run on its own:  python sync_server.py      (Ctrl+C to stop)
"""
import gzip
import json
import logging
import mimetypes
import socket
import ssl
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from sync import certs
from core import config
from core.database import ValidationError
from sync.sync_api import AuthError, SyncService

log = logging.getLogger("amenaExim.server")

HTTPS_PORT = 8765
SETUP_PORT = 8766
MAX_BODY = 60 * 1024 * 1024
APP_DIR = "mobile"


def app_dir() -> Path:
    return config.resource_path(APP_DIR)


def https_urls(port=HTTPS_PORT):
    host = certs.hostname()
    return [f"https://{ip}:{port}" for ip in certs.local_ips()] + [f"https://{host}.local:{port}"]


class _Handler(BaseHTTPRequestHandler):
    server_version = "amenaExim"
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):          # keep the console quiet
        log.debug("%s %s", self.address_string(), fmt % args)

    # -- helpers ----------------------------------------------------------------
    def _send(self, code, body=b"", ctype="application/json; charset=utf-8", headers=None,
              compress=False):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, separators=(",", ":")).encode()
        elif isinstance(body, str):
            body = body.encode("utf-8")
        if compress and len(body) > 2048 and "gzip" in (self.headers.get("Accept-Encoding") or ""):
            body = gzip.compress(body, 6)
            headers = dict(headers or {}, **{"Content-Encoding": "gzip"})
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json_body(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n > MAX_BODY:
            raise ValidationError("Too much data in one request.")
        raw = self.rfile.read(n) if n else b"{}"
        try:
            return json.loads(raw.decode("utf-8") or "{}")
        except (ValueError, UnicodeDecodeError):
            raise ValidationError("Bad request.")

    def _token(self, query):
        auth = self.headers.get("Authorization") or ""
        if auth.lower().startswith("bearer "):
            return auth[7:].strip()
        return (query.get("t") or [""])[0]

    def do_OPTIONS(self):
        self._send(204, b"")

    def do_HEAD(self):
        self.do_GET()


class AppHandler(_Handler):
    """HTTPS: phone app + API."""

    def do_GET(self):
        url = urlparse(self.path)
        q = parse_qs(url.query)
        svc = self.server.svc
        try:
            if url.path == "/api/ping":
                return self._send(200, {"ok": True, "app": config.APP_NAME,
                                        "version": config.APP_VERSION, "host": certs.hostname(),
                                        "epoch": svc.epoch()})
            if url.path.startswith("/api/"):
                if not svc.check_token(self._token(q)):
                    return self._send(401, {"error": "Please log in again."})
                if url.path == "/api/snapshot":
                    return self._send(200, svc.snapshot(self.server.addresses), compress=True,
                                      headers={"Cache-Control": "no-store"})
                parts = url.path.strip("/").split("/")
                if len(parts) == 3 and parts[1] == "files":
                    a = svc.attachment(parts[2])
                    if not a:
                        return self._send(404, {"error": "File not found."})
                    ctype = mimetypes.guess_type(a["file_name"])[0] or "application/octet-stream"
                    return self._send(200, bytes(a["data"]), ctype,
                                      {"Content-Disposition": f'inline; filename="{_ascii(a["file_name"])}"',
                                       "Cache-Control": "private, max-age=86400"})
                if len(parts) == 3 and parts[1] == "docs":
                    d = svc.bill_doc(parts[2])
                    if not d:
                        return self._send(404, {"error": "Saved bill not found."})
                    return self._send(200, bytes(d["data"]), "application/pdf",
                                      {"Content-Disposition": f'inline; filename="{_ascii(d["file_name"])}"',
                                       "Cache-Control": "private, max-age=86400"})
                if len(parts) == 4 and parts[1] == "bills" and parts[3] == "pdf":
                    kind = (q.get("kind") or ["final"])[0]
                    path = svc.pdf(int(parts[2]), "rough" if kind == "rough" else "final")
                    return self._send(200, path.read_bytes(), "application/pdf",
                                      {"Content-Disposition": f'inline; filename="{path.name}"',
                                       "Cache-Control": "no-store"})
                return self._send(404, {"error": "Not found."})
            return self._static(url.path)
        except ValidationError as exc:
            return self._send(400, {"error": str(exc)})
        except Exception as exc:  # never crash the server
            log.exception("GET %s failed", url.path)
            return self._send(500, {"error": f"Laptop error: {exc}"})

    def do_POST(self):
        url = urlparse(self.path)
        svc = self.server.svc
        try:
            body = self._json_body()
            if url.path == "/api/login":
                try:
                    token = svc.login(body.get("username"), body.get("password"), body.get("device"))
                except AuthError as exc:
                    return self._send(401, {"error": str(exc)})
                return self._send(200, {"token": token, "shop": svc.db.get_settings()["shop_name"]})
            if not svc.check_token(self._token(parse_qs(url.query))):
                return self._send(401, {"error": "Please log in again."})
            if url.path == "/api/sync":
                results = svc.apply_ops(body.get("ops") or [])
                return self._send(200, {"results": results})
            return self._send(404, {"error": "Not found."})
        except ValidationError as exc:
            return self._send(400, {"error": str(exc)})
        except Exception as exc:
            log.exception("POST %s failed", url.path)
            return self._send(500, {"error": f"Laptop error: {exc}"})

    def _static(self, path):
        root = app_dir().resolve()
        rel = path.lstrip("/") or "index.html"
        f = (root / rel).resolve()
        inside = f == root or root in f.parents
        if not inside or not f.is_file():
            f = root / "index.html"               # single-page app
        ctype = mimetypes.guess_type(f.name)[0] or "application/octet-stream"
        if f.suffix == ".webmanifest":
            ctype = "application/manifest+json"
        if f.suffix == ".js":
            ctype = "text/javascript; charset=utf-8"
        cache = "no-cache"                        # the service worker does the caching
        return self._send(200, f.read_bytes(), ctype, {"Cache-Control": cache},
                          compress=f.suffix in (".js", ".css", ".html"))


class SetupHandler(_Handler):
    """Plain HTTP: first-time setup on the iPhone (certificate install)."""

    def do_GET(self):
        url = urlparse(self.path)
        if url.path in ("/amenaExim.mobileconfig", "/profile"):
            return self._send(200, certs.mobileconfig(), "application/x-apple-aspen-config",
                              {"Content-Disposition": 'attachment; filename="amenaExim.mobileconfig"'})
        if url.path in ("/amenaExim_CA.crt", "/ca.crt"):
            return self._send(200, certs.ca_der(), "application/x-x509-ca-cert",
                              {"Content-Disposition": 'attachment; filename="amenaExim_CA.crt"'})
        host = (self.headers.get("Host") or "").split(":")[0] or (certs.local_ips() or ["localhost"])[0]
        app_url = f"https://{host}:{self.server.https_port}/"
        return self._send(200, SETUP_HTML.replace("{APP_URL}", app_url), "text/html; charset=utf-8")


class SyncServer:
    def __init__(self, db_path=None, https_port=HTTPS_PORT, setup_port=SETUP_PORT, host="0.0.0.0"):
        self.svc = SyncService(db_path)
        self.https_port, self.setup_port, self.host = https_port, setup_port, host
        self.httpd = self.setup = None
        self.threads = []

    def start(self):
        ips = certs.local_ips()
        cert, key = certs.ensure_server_cert(ips)
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.minimum_version = ssl.TLSVersion.TLSv1_2
        ctx.load_cert_chain(str(cert), str(key))
        self.httpd = ThreadingHTTPServer((self.host, self.https_port), AppHandler)
        self.httpd.daemon_threads = True
        self.httpd.socket = ctx.wrap_socket(self.httpd.socket, server_side=True)
        self.httpd.svc = self.svc
        self.httpd.addresses = https_urls(self.https_port)
        self.setup = ThreadingHTTPServer((self.host, self.setup_port), SetupHandler)
        self.setup.daemon_threads = True
        self.setup.svc = self.svc
        self.setup.https_port = self.https_port
        for srv in (self.httpd, self.setup):
            t = threading.Thread(target=srv.serve_forever, daemon=True)
            t.start()
            self.threads.append(t)
        log.info("Sync server on %s", ", ".join(self.httpd.addresses))
        return self

    @property
    def setup_urls(self):
        return [f"http://{ip}:{self.setup_port}/" for ip in certs.local_ips()]

    @property
    def app_urls(self):
        return https_urls(self.https_port)

    def stop(self):
        for srv in (self.httpd, self.setup):
            if srv:
                srv.shutdown()
                srv.server_close()
        self.svc.close()


def _ascii(name):
    return "".join(ch if 32 <= ord(ch) < 127 and ch != '"' else "_" for ch in name)


def port_free(port) -> bool:
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.bind(("0.0.0.0", port))
        return True
    except OSError:
        return False
    finally:
        s.close()


SETUP_HTML = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>amenaExim - iPhone setup</title>
<style>
 body{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;margin:0;background:#F3F5F9;color:#1B2430}
 header{background:#14284B;color:#fff;padding:28px 22px 22px}
 header h1{margin:0;font-size:24px} header p{margin:6px 0 0;color:#AFC3E3;font-size:15px}
 main{padding:18px;max-width:560px;margin:auto}
 .step{background:#fff;border:1px solid #E1E6EE;border-radius:14px;padding:16px 18px;margin-bottom:14px}
 .n{display:inline-flex;width:28px;height:28px;border-radius:14px;background:#1F4E9C;color:#fff;
    align-items:center;justify-content:center;font-weight:700;margin-right:10px}
 h2{font-size:17px;margin:0 0 8px;display:flex;align-items:center}
 p,li{font-size:15px;line-height:1.45;color:#334155} b{color:#1B2430}
 a.btn{display:block;text-align:center;background:#1F4E9C;color:#fff;text-decoration:none;
    padding:14px;border-radius:12px;font-weight:700;font-size:16px;margin-top:10px}
 .note{font-size:13px;color:#64748B}
</style></head><body>
<header><h1>amenaExim on iPhone</h1><p>One-time setup &middot; about 2 minutes &middot; use Safari</p></header>
<main>
<div class="step"><h2><span class="n">1</span>Download the security profile</h2>
<p>This lets your iPhone talk securely to this laptop over the shop Wi-Fi.</p>
<a class="btn" href="/amenaExim.mobileconfig">Download profile</a>
<p class="note">Tap <b>Allow</b> when Safari asks, then <b>Close</b>.</p></div>
<div class="step"><h2><span class="n">2</span>Install it</h2>
<ol><li>Open the <b>Settings</b> app.</li><li>Tap <b>Profile Downloaded</b> near the top
(or General &rsaquo; VPN &amp; Device Management).</li><li>Tap <b>Install</b>, enter your iPhone passcode,
then <b>Install</b> again.</li></ol></div>
<div class="step"><h2><span class="n">3</span>Turn on trust</h2>
<ol><li>Settings &rsaquo; <b>General</b> &rsaquo; <b>About</b>.</li><li>Scroll to the bottom:
<b>Certificate Trust Settings</b>.</li><li>Turn on <b>amenaExim Local CA</b> and tap <b>Continue</b>.</li></ol></div>
<div class="step"><h2><span class="n">4</span>Open the app and add it to your Home Screen</h2>
<a class="btn" href="{APP_URL}">Open amenaExim</a>
<p>In Safari tap the <b>Share</b> button (square with an arrow), then <b>Add to Home Screen</b>,
then <b>Add</b>. From now on always open amenaExim from its Home Screen icon.</p>
<p class="note">If Safari says the connection is not private, step 3 is not done yet.</p></div>
<div class="step"><h2>Android phone instead?</h2>
<ol><li>Download the certificate: <a href="/amenaExim_CA.crt">amenaExim_CA.crt</a></li>
<li>Settings &rsaquo; Security (or Security &amp; privacy) &rsaquo; More security settings &rsaquo;
<b>Install from device storage</b> (or Encryption &amp; credentials &rsaquo; Install a certificate) &rsaquo;
<b>CA certificate</b> &rsaquo; Install anyway &rsaquo; choose the downloaded file.</li>
<li>In <b>Chrome</b> open the link in step 4, then menu &rsaquo; <b>Add to Home screen</b> / <b>Install app</b>.</li></ol></div>
</main></body></html>
"""


def main():
    import time
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    srv = SyncServer().start()
    print("\namenaExim sync server is running.")
    print("iPhone first-time setup (Safari):", ", ".join(srv.setup_urls) or "no network found")
    print("Phone app:", ", ".join(srv.app_urls))
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        srv.stop()


if __name__ == "__main__":
    main()
