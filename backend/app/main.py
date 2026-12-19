from __future__ import annotations

import hashlib
import io
import json
import os
import re
import sqlite3
import tempfile
import zipfile
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .db import ATTACHMENTS_DIR, PROJECT_ROOT, capture_payload_hash, connect, initialize
from .schemas import CaptureIn, CaptureReceipt, CaptureResponse, PairRequest, PairResponse
from .security import authenticated_device, pair_device


MAX_ATTACHMENT_BYTES = 20 * 1024 * 1024
ALLOWED_TYPES = {
    ".pdf": {"application/pdf"},
    ".png": {"image/png"},
    ".jpg": {"image/jpeg"},
    ".jpeg": {"image/jpeg"},
    ".txt": {"text/plain"},
    ".csv": {"text/csv", "text/plain", "application/vnd.ms-excel"},
    ".doc": {"application/msword", "application/octet-stream"},
    ".xls": {"application/vnd.ms-excel", "application/octet-stream"},
    ".ppt": {"application/vnd.ms-powerpoint", "application/octet-stream"},
    ".docx": {"application/vnd.openxmlformats-officedocument.wordprocessingml.document", "application/zip"},
    ".xlsx": {"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "application/zip"},
    ".pptx": {"application/vnd.openxmlformats-officedocument.presentationml.presentation", "application/zip"},
    ".zip": {"application/zip", "application/x-zip-compressed"},
}
OFFICE_MIME_BY_EXT = {
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
}


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def _safe_name(filename: str | None) -> tuple[str, str]:
    name = Path((filename or "attachment").replace("\\", "/")).name
    name = re.sub(r"[\x00-\x1f\x7f]", "", name).strip(" .") or "attachment"
    if len(name) > 180:
        stem, ext = os.path.splitext(name)
        name = stem[: max(1, 180 - len(ext))] + ext[:20]
    return name, Path(name).suffix.lower()


def _validate_attachment(data: bytes, ext: str, mime: str) -> str:
    allowed = ALLOWED_TYPES.get(ext)
    if allowed is None or mime not in allowed:
        raise HTTPException(415, "Unsupported file extension or MIME type")
    if ext == ".pdf" and not data.startswith(b"%PDF-"):
        raise HTTPException(415, "File content does not match PDF type")
    if ext == ".png" and not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise HTTPException(415, "File content does not match PNG type")
    if ext in {".jpg", ".jpeg"} and not data.startswith(b"\xff\xd8\xff"):
        raise HTTPException(415, "File content does not match JPEG type")
    if ext in {".doc", ".xls", ".ppt"} and not data.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"):
        raise HTTPException(415, "File content does not match Office document type")
    if ext in {".docx", ".xlsx", ".pptx", ".zip"}:
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                names = set(archive.namelist())
        except (zipfile.BadZipFile, OSError):
            raise HTTPException(415, "File content is not a valid ZIP document") from None
        expected = {
            ".docx": "word/document.xml",
            ".xlsx": "xl/workbook.xml",
            ".pptx": "ppt/presentation.xml",
        }.get(ext)
        if expected and expected not in names:
            raise HTTPException(415, "Office document type does not match file content")
        return OFFICE_MIME_BY_EXT.get(ext, mime)
    if ext in {".txt", ".csv"}:
        try:
            data.decode("utf-8-sig")
        except UnicodeDecodeError:
            raise HTTPException(415, "Text attachment must be UTF-8") from None
    return mime


def _capture_row(row, db, attachments=None) -> dict:
    if attachments is None:
        attachments = db.execute(
            "SELECT id, display_name, mime_type, size_bytes, sha256 FROM attachments WHERE capture_id = ? ORDER BY created_at",
            (row["id"],),
        ).fetchall()
    return {
        "id": row["id"],
        "source_package": row["source_package"],
        "capture_method": row["capture_method"],
        "notification_key": row["notification_key"],
        "notification_id": row["notification_id"],
        "notification_tag": row["notification_tag"],
        "posted_at": row["posted_at"],
        "title": row["title"],
        "text": row["text"],
        "big_text": row["big_text"],
        "raw_text": row["raw_text"],
        "raw_metadata_json": row["raw_metadata_json"],
        "record_type": row["record_type"],
        "confidence": row["confidence"],
        "processing_status": row["processing_status"],
        "captured_at": row["captured_at"],
        "received_at": row["received_at"],
        "sync_status": "received",
        "attachments": [dict(a) for a in attachments],
    }


@asynccontextmanager
async def lifespan(_: FastAPI):
    initialize()
    yield


app = FastAPI(title="MPB Bridge", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[],
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.middleware("http")
async def require_tls_for_remote_clients(request, call_next):
    client = request.client.host if request.client else "127.0.0.1"
    try:
        import ipaddress

        is_loopback = ipaddress.ip_address(client).is_loopback
    except ValueError:
        is_loopback = False
    if not is_loopback and request.url.scheme != "https":
        return JSONResponse(
            {"detail": "Remote phone/PC access requires HTTPS"}, status_code=400
        )
    return await call_next(request)


@app.get("/api/health")
def health():
    return {"status": "ok", "service": "mpb-bridge", "version": app.version}


@app.post("/api/pair", response_model=PairResponse, status_code=201)
def pair(request: PairRequest):
    result = pair_device(request.pairing_code, request.device_name, request.device_role)
    if result is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Pairing code is invalid, expired, used, or for a different device role")
    device_id, token, role = result
    return {"device_id": device_id, "access_token": token, "device_role": role}


@app.post("/api/captures", response_model=CaptureReceipt)
def create_capture(payload: CaptureIn, device: Annotated[dict[str, str], Depends(authenticated_device)]):
    device_id = device["id"]
    canonical = payload.model_dump_json()
    digest = capture_payload_hash(canonical)
    notification_content = json.dumps(
        {
            "source_package": payload.source_package,
            "notification_key": payload.notification_key,
            "notification_id": payload.notification_id,
            "notification_tag": payload.notification_tag,
            "posted_at": payload.posted_at.isoformat() if payload.posted_at else None,
            "title": payload.title,
            "text": payload.text,
            "big_text": payload.big_text,
            "raw_text": payload.raw_text,
            "raw_metadata_json": payload.raw_metadata_json,
        },
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    notification_hash = capture_payload_hash(notification_content) if payload.capture_method == "notification" else None
    capture_id = str(payload.id)
    with connect() as db:
        existing = db.execute("SELECT device_id, content_hash FROM captures WHERE id = ?", (capture_id,)).fetchone()
        if existing:
            if existing["device_id"] != device_id or existing["content_hash"] != digest:
                raise HTTPException(409, "Capture ID already exists with different content")
            return {"capture_id": capture_id, "duplicate": True}
        if payload.capture_method == "notification" and payload.notification_key:
            duplicate = db.execute(
                "SELECT id FROM captures WHERE device_id = ? AND source_package = ? AND notification_key = ? AND notification_hash = ?",
                (device_id, payload.source_package, payload.notification_key, notification_hash),
            ).fetchone()
            if duplicate:
                return {"capture_id": duplicate["id"], "duplicate": True}
        db.execute(
            """INSERT INTO captures (
                id, device_id, source_package, capture_method, notification_key, notification_id,
                notification_tag, posted_at, title, text, big_text, raw_text, raw_metadata_json,
                record_type, confidence, processing_status, captured_at, content_hash, notification_hash, received_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                capture_id, device_id, payload.source_package, payload.capture_method,
                payload.notification_key, payload.notification_id, payload.notification_tag,
                payload.posted_at.isoformat() if payload.posted_at else None,
                payload.title, payload.text, payload.big_text, payload.raw_text,
                payload.raw_metadata_json, payload.record_type, payload.confidence,
                payload.processing_status, payload.captured_at.isoformat(), digest, notification_hash, now_utc(),
            ),
        )
    return {"capture_id": capture_id, "duplicate": False}


@app.get("/api/captures", response_model=list[CaptureResponse])
def list_captures(
    device: Annotated[dict[str, str], Depends(authenticated_device)],
    q: str = Query(default="", max_length=200),
    record_type: str | None = Query(default=None, pattern="^(assignment|notice|circular|homework|other)$"),
    capture_method: str | None = Query(default=None, pattern="^(notification|share|document|manual)$"),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
):
    clauses = [] if device["role"] == "dashboard" else ["device_id = ?"]
    params: list[object] = [] if device["role"] == "dashboard" else [device["id"]]
    if record_type:
        clauses.append("record_type = ?")
        params.append(record_type)
    if capture_method:
        clauses.append("capture_method = ?")
        params.append(capture_method)
    if q:
        escaped = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        clauses.append("(COALESCE(title, '') LIKE ? ESCAPE '\\' OR raw_text LIKE ? ESCAPE '\\')")
        params.extend([f"%{escaped}%", f"%{escaped}%"])
    params.extend([limit, offset])
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    with connect() as db:
        rows = db.execute(
            f"SELECT * FROM captures {where} ORDER BY captured_at DESC, id LIMIT ? OFFSET ?",
            params,
        ).fetchall()
        attachments_by_capture: dict[str, list[sqlite3.Row]] = {}
        if rows:
            capture_ids = [row["id"] for row in rows]
            placeholders = ",".join("?" for _ in capture_ids)
            attachments = db.execute(
                f"SELECT id, capture_id, display_name, mime_type, size_bytes, sha256 "
                f"FROM attachments WHERE capture_id IN ({placeholders}) ORDER BY created_at",
                capture_ids,
            ).fetchall()
            for attachment in attachments:
                attachments_by_capture.setdefault(attachment["capture_id"], []).append(attachment)
        return [_capture_row(row, db, attachments_by_capture.get(row["id"], [])) for row in rows]


@app.get("/api/captures/{capture_id}", response_model=CaptureResponse)
def get_capture(capture_id: UUID, device: Annotated[dict[str, str], Depends(authenticated_device)]):
    with connect() as db:
        if device["role"] == "dashboard":
            row = db.execute("SELECT * FROM captures WHERE id = ?", (str(capture_id),)).fetchone()
        else:
            row = db.execute("SELECT * FROM captures WHERE id = ? AND device_id = ?", (str(capture_id), device["id"])).fetchone()
        if row is None:
            raise HTTPException(404, "Capture not found")
        return _capture_row(row, db)


@app.post("/api/captures/{capture_id}/attachments", response_model=dict, status_code=201)
async def upload_attachment(
    capture_id: UUID,
    device: Annotated[dict[str, str], Depends(authenticated_device)],
    file: Annotated[UploadFile, File()],
    display_name: Annotated[str | None, Form()] = None,
):
    display_name, ext = _safe_name(display_name or file.filename)
    data = await file.read(MAX_ATTACHMENT_BYTES + 1)
    if len(data) > MAX_ATTACHMENT_BYTES:
        raise HTTPException(413, "Attachment exceeds the 20 MiB limit")
    mime = (file.content_type or "application/octet-stream").split(";", 1)[0].lower()
    verified_mime = _validate_attachment(data, ext, mime)
    digest = hashlib.sha256(data).hexdigest()
    temp_path: Path | None = None
    target: Path | None = None
    try:
        with connect() as db:
            if device["role"] == "dashboard":
                capture = db.execute("SELECT id FROM captures WHERE id = ?", (str(capture_id),)).fetchone()
            else:
                capture = db.execute("SELECT id FROM captures WHERE id = ? AND device_id = ?", (str(capture_id), device["id"])).fetchone()
            if capture is None:
                raise HTTPException(404, "Capture not found")
            duplicate = db.execute(
                "SELECT id, display_name, mime_type, size_bytes, sha256 FROM attachments WHERE capture_id = ? AND sha256 = ?",
                (str(capture_id), digest),
            ).fetchone()
            if duplicate:
                return {**dict(duplicate), "duplicate": True}
            attachment_id = str(uuid4())
            stored_name = f"{attachment_id}{ext}"
            target = (ATTACHMENTS_DIR / stored_name).resolve()
            if target.parent != ATTACHMENTS_DIR.resolve():
                raise HTTPException(400, "Invalid attachment path")
            with tempfile.NamedTemporaryFile(dir=ATTACHMENTS_DIR, prefix="upload-", delete=False) as temp:
                temp_path = Path(temp.name)
                temp.write(data)
                temp.flush()
                os.fsync(temp.fileno())
            os.replace(temp_path, target)
            db.execute(
                """INSERT INTO attachments(id, capture_id, device_id, display_name, stored_name, mime_type, size_bytes, sha256, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (attachment_id, str(capture_id), device["id"], display_name, stored_name, verified_mime,
                 len(data), digest, now_utc()),
            )
    except sqlite3.IntegrityError:
        if target:
            target.unlink(missing_ok=True)
        if temp_path:
            temp_path.unlink(missing_ok=True)
        with connect() as db:
            duplicate = db.execute(
                "SELECT id, display_name, mime_type, size_bytes, sha256 FROM attachments WHERE capture_id = ? AND sha256 = ?",
                (str(capture_id), digest),
            ).fetchone()
        if duplicate:
            return {**dict(duplicate), "duplicate": True}
        raise
    except Exception:
        if target:
            target.unlink(missing_ok=True)
        if temp_path:
            temp_path.unlink(missing_ok=True)
        raise
    return {"id": attachment_id, "display_name": display_name, "mime_type": verified_mime,
            "size_bytes": len(data), "sha256": digest, "duplicate": False}


@app.get("/api/attachments/{attachment_id}")
def download_attachment(attachment_id: UUID, device: Annotated[dict[str, str], Depends(authenticated_device)]):
    with connect() as db:
        query = (
            "SELECT a.display_name, a.stored_name, a.mime_type FROM attachments a "
            "JOIN captures c ON c.id = a.capture_id WHERE a.id = ?"
        )
        params = [str(attachment_id)]
        if device["role"] != "dashboard":
            query += " AND a.device_id = ? AND c.device_id = ?"
            params.extend([device["id"], device["id"]])
        row = db.execute(query, params).fetchone()
    if row is None:
        raise HTTPException(404, "Attachment not found")
    path = (ATTACHMENTS_DIR / row["stored_name"]).resolve()
    if path.parent != ATTACHMENTS_DIR.resolve() or not path.is_file():
        raise HTTPException(404, "Attachment file is missing")
    return FileResponse(path, media_type=row["mime_type"], filename=row["display_name"], content_disposition_type="attachment")


@app.delete("/api/devices/me", status_code=204)
def revoke_current_device(device: Annotated[dict[str, str], Depends(authenticated_device)]):
    with connect() as db:
        db.execute("UPDATE devices SET revoked_at = ? WHERE id = ?", (now_utc(), device["id"]))


@app.get("/api/devices")
def list_devices(device: Annotated[dict[str, str], Depends(authenticated_device)]):
    with connect() as db:
        if device["role"] == "dashboard":
            rows = db.execute("SELECT id, name, role, created_at, revoked_at FROM devices ORDER BY created_at").fetchall()
        else:
            rows = db.execute(
                "SELECT id, name, role, created_at, revoked_at FROM devices WHERE id = ?", (device["id"],)
            ).fetchall()
        return [dict(row) for row in rows]


@app.delete("/api/devices/{device_id}", status_code=204)
def revoke_device(device_id: UUID, device: Annotated[dict[str, str], Depends(authenticated_device)]):
    if device["role"] != "dashboard":
        raise HTTPException(403, "Only a paired dashboard can revoke devices")
    with connect() as db:
        cursor = db.execute("UPDATE devices SET revoked_at = ? WHERE id = ?", (now_utc(), str(device_id)))
        if cursor.rowcount == 0:
            raise HTTPException(404, "Device not found")


WEB_DIR = PROJECT_ROOT / "web"
if WEB_DIR.is_dir():
    app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="web")
