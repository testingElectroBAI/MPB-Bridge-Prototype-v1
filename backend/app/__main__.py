from __future__ import annotations

import argparse
import getpass
import ipaddress
import os
import sys

import uvicorn

from .db import initialize
from .certificates import generate_server_certificate
from .security import issue_pairing_code


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m app")
    parser.add_argument("command", nargs="?", choices=["serve", "pair-code", "tls-cert"], default="serve")
    parser.add_argument("--role", choices=["dashboard", "companion"], default="companion")
    args = parser.parse_args()
    if args.command == "pair-code":
        initialize()
        code, expires = issue_pairing_code(args.role)
        print(f"One-use {args.role} pairing code (expires {expires.isoformat()}): {code}")
        return
    if args.command == "tls-cert":
        password = getpass.getpass("New private-key password: ")
        if len(password) < 16:
            sys.exit("Use a password of at least 16 characters")
        cert, key, fingerprint = generate_server_certificate(password)
        print(f"Certificate: {cert}\nPrivate key: {key}\nCertificate SHA-256 fingerprint: {fingerprint}")
        return

    host = os.environ.get("MPB_BRIDGE_BIND", "127.0.0.1")
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        sys.exit("MPB_BRIDGE_BIND must be an explicit IP address; wildcards and hostnames are not accepted")
    tls_cert = os.environ.get("MPB_BRIDGE_TLS_CERT")
    tls_key = os.environ.get("MPB_BRIDGE_TLS_KEY")
    if not address.is_loopback:
        if not address.is_private:
            sys.exit("Only a private LAN IP can be used for phone sync")
        if not tls_cert or not tls_key:
            sys.exit("Phone/LAN sync requires HTTPS: set MPB_BRIDGE_TLS_CERT and MPB_BRIDGE_TLS_KEY")
    key_password = getpass.getpass("Private-key password: ") if tls_key else None
    uvicorn.run(
        "backend.app.main:app", host=str(address), port=int(os.environ.get("MPB_BRIDGE_PORT", "8765")),
        ssl_certfile=tls_cert, ssl_keyfile=tls_key, ssl_keyfile_password=key_password, reload=False,
    )


if __name__ == "__main__":
    main()
