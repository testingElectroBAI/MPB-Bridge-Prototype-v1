from __future__ import annotations

import hashlib
import ipaddress
import socket
from datetime import datetime, timedelta, timezone
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

from .db import DATA_DIR


def generate_server_certificate(password: str) -> tuple[Path, Path, str]:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    hostname = socket.gethostname()
    addresses: set[ipaddress.IPv4Address | ipaddress.IPv6Address] = {
        ipaddress.ip_address("127.0.0.1"), ipaddress.ip_address("::1")
    }
    for item in socket.getaddrinfo(hostname, None):
        try:
            address = ipaddress.ip_address(item[4][0].split("%", 1)[0])
        except ValueError:
            continue
        if address.is_private or address.is_loopback:
            addresses.add(address)
    names = [x509.DNSName("localhost"), x509.DNSName(hostname)]
    names.extend(x509.IPAddress(address) for address in sorted(addresses, key=str))
    key = ec.generate_private_key(ec.SECP256R1())
    subject = issuer = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "MPB Bridge local server")])
    now = datetime.now(timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=5))
        .not_valid_after(now + timedelta(days=397))
        .add_extension(x509.SubjectAlternativeName(names), critical=False)
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(x509.KeyUsage(
            digital_signature=True, content_commitment=False, key_encipherment=False,
            data_encipherment=False, key_agreement=True, key_cert_sign=False,
            crl_sign=False, encipher_only=False, decipher_only=False,
        ), critical=True)
        .sign(key, hashes.SHA256())
    )
    cert_path = DATA_DIR / "server-cert.pem"
    key_path = DATA_DIR / "server-key.pem"
    if cert_path.exists() or key_path.exists():
        raise FileExistsError("A server certificate or key already exists; move both files before generating a replacement")
    cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    key_path.write_bytes(key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.BestAvailableEncryption(password.encode("utf-8")),
    ))
    fingerprint = hashlib.sha256(cert.public_bytes(serialization.Encoding.DER)).hexdigest()
    return cert_path, key_path, fingerprint
