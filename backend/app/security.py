from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from typing import Literal
from uuid import uuid4

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .db import connect


bearer = HTTPBearer(auto_error=False)


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def hash_secret(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def issue_pairing_code(role: Literal["dashboard", "companion"] = "companion") -> tuple[str, datetime]:
    code = secrets.token_urlsafe(24)
    expires = utc_now() + timedelta(minutes=10)
    with connect() as db:
        db.execute("DELETE FROM pairing_codes WHERE used_at IS NOT NULL OR expires_at < ?", (utc_now().isoformat(),))
        db.execute(
            "INSERT INTO pairing_codes(code_hash, role, expires_at) VALUES (?, ?, ?)",
            (hash_secret(code), role, expires.isoformat()),
        )
    return code, expires


def pair_device(code: str, name: str, requested_role: Literal["dashboard", "companion"]) -> tuple[str, str, str] | None:
    now = utc_now().isoformat()
    with connect() as db:
        row = db.execute(
            "SELECT code_hash, role FROM pairing_codes WHERE code_hash = ? AND used_at IS NULL AND expires_at >= ?",
            (hash_secret(code), now),
        ).fetchone()
        if row is None or row["role"] != requested_role:
            return None
        changed = db.execute(
            "UPDATE pairing_codes SET used_at = ? WHERE code_hash = ? AND used_at IS NULL",
            (now, row["code_hash"]),
        ).rowcount
        if changed != 1:
            return None
        device_id = str(uuid4())
        token = secrets.token_urlsafe(32)
        db.execute(
            "INSERT INTO devices(id, name, role, token_hash, created_at) VALUES (?, ?, ?, ?, ?)",
            (device_id, name.strip(), row["role"], hash_secret(token), now),
        )
        return device_id, token, row["role"]


async def authenticated_device(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
) -> dict[str, str]:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Pair this device first")
    with connect() as db:
        rows = db.execute("SELECT id, role, token_hash FROM devices WHERE revoked_at IS NULL").fetchall()
    candidate = hash_secret(credentials.credentials)
    for row in rows:
        if hmac.compare_digest(candidate, row["token_hash"]):
            return {"id": row["id"], "role": row["role"]}
    raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or revoked device token")
