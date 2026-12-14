"""
amenaExim - local HTTPS certificates for the phone app.

iPhone web apps only work offline (service worker) on HTTPS. The laptop creates
its own small certificate authority (CA) once. You install that CA on the
iPhone one time (Settings > Profile Downloaded > Install, then
Settings > General > About > Certificate Trust Settings > turn on).
The laptop then signs a server certificate for its current Wi-Fi addresses.
When the laptop's address changes, a new server certificate is signed by the
same CA, so the iPhone keeps trusting it without reinstalling anything.
"""
import base64
import ipaddress
import socket
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

from core import config


def cert_dir() -> Path:
    d = config.get_data_dir() / "sync_certs"
    d.mkdir(parents=True, exist_ok=True)
    return d


def hostname() -> str:
    try:
        return socket.gethostname().split(".")[0] or "amenaexim"
    except OSError:
        return "amenaexim"


def local_ips() -> list:
    """IPv4 addresses of this computer on the local network (best effort, no internet needed)."""
    ips, routed = [], set()
    for target in ("10.255.255.255", "192.168.255.255", "172.31.255.255", "8.8.8.8"):
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.connect((target, 1))
            ip = s.getsockname()[0]
            if ip and not ip.startswith("127.") and ip not in ips:
                ips.append(ip)
                routed.add(ip)
        except OSError:
            pass
        finally:
            s.close()
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if not ip.startswith(("127.", "169.254.")) and ip not in ips:
                ips.append(ip)
    except OSError:
        pass
    # Prefer the adapter Windows actually routes through (normally the Wi-Fi), then typical
    # home / shop ranges. Known virtual adapters (VirtualBox, Docker / WSL, VPN ranges) go last.
    def virtual(i):
        return (i.startswith(("192.168.56.", "192.168.99.", "10.0.75.", "100.")) or
                (i.startswith("172.") and 16 <= int(i.split(".")[1]) <= 31))
    ips.sort(key=lambda i: (virtual(i), i not in routed, not i.startswith("192.168."),
                            not i.startswith("10."), i))
    return ips


def _write(path, data: bytes):
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(data)
    tmp.replace(path)


def ensure_ca():
    """Return (ca_key, ca_cert), creating them on first use."""
    d = cert_dir()
    kp, cp = d / "amenaExim_CA.key", d / "amenaExim_CA.crt"
    if kp.exists() and cp.exists():
        key = serialization.load_pem_private_key(kp.read_bytes(), password=None)
        cert = x509.load_pem_x509_certificate(cp.read_bytes())
        if cert.not_valid_after_utc > datetime.now(timezone.utc) + timedelta(days=60):
            return key, cert
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, f"amenaExim Local CA ({hostname()})"),
                      x509.NameAttribute(NameOID.ORGANIZATION_NAME, "amenaExim")])
    now = datetime.now(timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
            .public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(days=1)).not_valid_after(now + timedelta(days=3650))
            .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
            .add_extension(x509.KeyUsage(digital_signature=True, key_cert_sign=True, crl_sign=True,
                                         content_commitment=False, key_encipherment=False,
                                         data_encipherment=False, key_agreement=False,
                                         encipher_only=False, decipher_only=False), critical=True)
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
            .sign(key, hashes.SHA256()))
    _write(kp, key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                 serialization.NoEncryption()))
    _write(cp, cert.public_bytes(serialization.Encoding.PEM))
    return key, cert


def server_names(ips=None):
    host = hostname()
    dns = sorted({host, f"{host}.local", host.lower(), f"{host.lower()}.local", "localhost"})
    ips = list(ips if ips is not None else local_ips()) + ["127.0.0.1"]
    return dns, ips


def ensure_server_cert(ips=None):
    """(cert_path, key_path) valid for this computer's current names / addresses."""
    ca_key, ca_cert = ensure_ca()
    d = cert_dir()
    kp, cp = d / "server.key", d / "server.crt"
    dns, ips = server_names(ips)
    want = set(dns) | set(ips)
    if kp.exists() and cp.exists():
        try:
            cur = x509.load_pem_x509_certificate(cp.read_bytes())
            san = cur.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
            have = set(san.get_values_for_type(x509.DNSName)) | {
                str(i) for i in san.get_values_for_type(x509.IPAddress)}
            ok_dates = cur.not_valid_after_utc > datetime.now(timezone.utc) + timedelta(days=30)
            if want <= have and ok_dates and cur.issuer == ca_cert.subject:
                return cp, kp
        except (ValueError, x509.ExtensionNotFound):
            pass
    key = ec.generate_private_key(ec.SECP256R1())
    now = datetime.now(timezone.utc)
    alt = [x509.DNSName(n) for n in dns] + [x509.IPAddress(ipaddress.ip_address(i)) for i in ips]
    cert = (x509.CertificateBuilder()
            .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, f"{hostname()} amenaExim")]))
            .issuer_name(ca_cert.subject).public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(days=1)).not_valid_after(now + timedelta(days=397))
            .add_extension(x509.SubjectAlternativeName(alt), critical=False)
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(x509.KeyUsage(digital_signature=True, key_encipherment=False,
                                         content_commitment=False, data_encipherment=False,
                                         key_agreement=False, key_cert_sign=False, crl_sign=False,
                                         encipher_only=False, decipher_only=False), critical=True)
            .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
            .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()),
                           critical=False)
            .sign(ca_key, hashes.SHA256()))
    _write(kp, key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                 serialization.NoEncryption()))
    _write(cp, cert.public_bytes(serialization.Encoding.PEM) +
           ca_cert.public_bytes(serialization.Encoding.PEM))       # full chain
    return cp, kp


def ca_der() -> bytes:
    return ensure_ca()[1].public_bytes(serialization.Encoding.DER)


def ca_pem() -> bytes:
    return ensure_ca()[1].public_bytes(serialization.Encoding.PEM)


def mobileconfig() -> bytes:
    """iOS configuration profile that installs the amenaExim CA."""
    cert = ensure_ca()[1]
    b64 = base64.b64encode(ca_der()).decode()
    fp = cert.fingerprint(hashes.SHA256()).hex()
    pid = str(uuid.UUID(fp[:32]))
    cid = str(uuid.UUID(fp[32:64]))
    plist = f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>PayloadContent</key>
  <array>
    <dict>
      <key>PayloadCertificateFileName</key><string>amenaExim_CA.cer</string>
      <key>PayloadContent</key><data>{b64}</data>
      <key>PayloadDescription</key><string>Lets the amenaExim app talk securely to your laptop</string>
      <key>PayloadDisplayName</key><string>amenaExim Local CA</string>
      <key>PayloadIdentifier</key><string>com.amenaexim.ca.{cid}</string>
      <key>PayloadType</key><string>com.apple.security.root</string>
      <key>PayloadUUID</key><string>{cid}</string>
      <key>PayloadVersion</key><integer>1</integer>
    </dict>
  </array>
  <key>PayloadDescription</key><string>Install this so the amenaExim phone app can sync with your laptop over Wi-Fi.</string>
  <key>PayloadDisplayName</key><string>amenaExim ({hostname()})</string>
  <key>PayloadIdentifier</key><string>com.amenaexim.profile.{pid}</string>
  <key>PayloadOrganization</key><string>amenaExim</string>
  <key>PayloadRemovalDisallowed</key><false/>
  <key>PayloadType</key><string>Configuration</string>
  <key>PayloadUUID</key><string>{pid}</string>
  <key>PayloadVersion</key><integer>1</integer>
</dict>
</plist>
"""
    return plist.encode("utf-8")
