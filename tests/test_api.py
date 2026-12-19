from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from backend.app import certificates, db, main
from backend.app.security import issue_pairing_code


@pytest.fixture
def client(tmp_path, monkeypatch):
    data = tmp_path / "data"
    attachments = data / "attachments"
    monkeypatch.setattr(db, "DATA_DIR", data)
    monkeypatch.setattr(db, "ATTACHMENTS_DIR", attachments)
    monkeypatch.setattr(db, "DB_PATH", data / "test.sqlite3")
    monkeypatch.setattr(main, "ATTACHMENTS_DIR", attachments)
    with TestClient(main.app, client=("127.0.0.1", 50000)) as test_client:
        yield test_client


def pair(client, role="companion"):
    code, _ = issue_pairing_code(role)
    response = client.post("/api/pair", json={
        "pairing_code": code,
        "device_name": "synthetic test device",
        "device_role": role,
    })
    assert response.status_code == 201
    assert response.json()["device_role"] == role
    return response.json()["access_token"]


def capture_payload(**changes):
    payload = {
        "id": str(uuid4()),
        "source_package": "com.mpbirlafoundation",
        "capture_method": "notification",
        "notification_key": "notification-key-1",
        "notification_id": 42,
        "notification_tag": "assignment",
        "posted_at": "2026-12-18T10:00:00Z",
        "title": "Synthetic assignment",
        "text": "Read chapter 3",
        "big_text": "Read chapter 3 before Friday",
        "raw_text": "Synthetic assignment\nRead chapter 3 before Friday",
        "raw_metadata_json": json.dumps({"category": "msg", "channel_id": "synthetic"}),
        "record_type": "assignment",
        "confidence": 0.55,
        "processing_status": "classified",
        "captured_at": datetime.now(timezone.utc).isoformat(),
    }
    payload.update(changes)
    return payload


def test_records_and_attachments_require_auth(client):
    health = client.get("/api/health")
    assert health.status_code == 200 and health.json()["status"] == "ok"
    assert client.get("/api/captures").status_code == 401
    assert client.post("/api/captures", json=capture_payload()).status_code == 401
    assert client.get("/api/attachments/00000000-0000-0000-0000-000000000000").status_code == 401


def test_dashboard_assets_are_served_by_the_backend(client):
    page = client.get("/")
    script = client.get("/app.js")
    assert page.status_code == 200 and "School inbox" in page.text
    assert r".\.venv\Scripts\python.exe -m backend.app pair-code --role dashboard" in page.text
    assert script.status_code == 200 and "loadCaptures" in script.text


def test_remote_plain_http_is_rejected_and_https_is_allowed():
    with TestClient(main.app, base_url="http://192.168.50.10", client=("192.168.50.10", 50001)) as remote_http:
        assert remote_http.get("/api/health").status_code == 400
    with TestClient(main.app, base_url="https://192.168.50.10", client=("192.168.50.10", 50001)) as remote_https:
        assert remote_https.get("/api/health").status_code == 200


def test_tls_certificate_generation_does_not_overwrite_existing_key(tmp_path, monkeypatch):
    monkeypatch.setattr(certificates, "DATA_DIR", tmp_path)
    monkeypatch.setattr(certificates.socket, "getaddrinfo", lambda *args: [])
    cert, key, fingerprint = certificates.generate_server_certificate("synthetic test password 16+")
    original_key = key.read_bytes()
    assert cert.is_file() and fingerprint == fingerprint.lower() and len(fingerprint) == 64
    with pytest.raises(FileExistsError):
        certificates.generate_server_certificate("another synthetic password 16+")
    assert key.read_bytes() == original_key


def test_pairing_code_cannot_be_escalated_to_dashboard(client):
    code, _ = issue_pairing_code("companion")
    response = client.post("/api/pair", json={
        "pairing_code": code,
        "device_name": "synthetic test device",
        "device_role": "dashboard",
    })
    assert response.status_code == 401
    paired = client.post("/api/pair", json={
        "pairing_code": code,
        "device_name": "synthetic test device",
        "device_role": "companion",
    })
    assert paired.status_code == 201
    assert paired.json()["device_role"] == "companion"


def test_capture_retry_is_idempotent_and_updates_are_preserved(client):
    token = pair(client)
    headers = {"Authorization": f"Bearer {token}"}
    original = capture_payload()
    first = client.post("/api/captures", headers=headers, json=original)
    assert first.status_code == 200 and first.json()["duplicate"] is False
    retry = client.post("/api/captures", headers=headers, json=original)
    assert retry.status_code == 200 and retry.json()["duplicate"] is True

    duplicate_callback = capture_payload(
        captured_at="2026-12-18T10:02:00Z",
        id=str(uuid4()),
    )
    assert client.post("/api/captures", headers=headers, json=duplicate_callback).json()["duplicate"] is True

    changed = capture_payload(
        id=str(uuid4()),
        text="Read chapters 3 and 4",
        big_text="Read chapters 3 and 4 before Friday",
        raw_text="Synthetic assignment\nRead chapters 3 and 4 before Friday",
    )
    assert client.post("/api/captures", headers=headers, json=changed).json()["duplicate"] is False
    records = client.get("/api/captures", headers=headers).json()
    assert len(records) == 2
    assert {record["raw_text"] for record in records} == {original["raw_text"], changed["raw_text"]}


def test_notification_capture_requires_exact_source_package(client):
    token = pair(client)
    response = client.post(
        "/api/captures",
        headers={"Authorization": f"Bearer {token}"},
        json=capture_payload(source_package="com.example.other"),
    )
    assert response.status_code == 422


def test_same_capture_id_cannot_silently_overwrite(client):
    token = pair(client)
    headers = {"Authorization": f"Bearer {token}"}
    payload = capture_payload()
    assert client.post("/api/captures", headers=headers, json=payload).status_code == 200
    changed = {**payload, "text": "changed without new id"}
    assert client.post("/api/captures", headers=headers, json=changed).status_code == 409


def test_dashboard_role_sees_companion_captures(client):
    companion = pair(client, "companion")
    dashboard = pair(client, "dashboard")
    payload = capture_payload()
    assert client.post("/api/captures", headers={"Authorization": f"Bearer {companion}"}, json=payload).status_code == 200
    result = client.get("/api/captures", headers={"Authorization": f"Bearer {dashboard}"})
    assert result.status_code == 200 and len(result.json()) == 1


def test_companions_are_isolated_and_revocation_invalidates_access(client):
    first = pair(client)
    second = pair(client)
    payload = capture_payload()
    headers = {"Authorization": f"Bearer {first}"}
    assert client.post("/api/captures", headers=headers, json=payload).status_code == 200
    second_headers = {"Authorization": f"Bearer {second}"}
    assert client.get("/api/captures", headers=second_headers).json() == []
    assert client.get(f"/api/captures/{payload['id']}", headers=second_headers).status_code == 404
    assert client.delete("/api/devices/me", headers=headers).status_code == 204
    assert client.get("/api/captures", headers=headers).status_code == 401


def test_attachment_uses_safe_generated_path_and_checks_content(client):
    token = pair(client)
    headers = {"Authorization": f"Bearer {token}"}
    capture = capture_payload()
    capture_id = capture["id"]
    client.post("/api/captures", headers=headers, json=capture)
    upload = client.post(
        f"/api/captures/{capture_id}/attachments",
        headers=headers,
        data={"display_name": "বিদ্যালয় চিঠি.pdf"},
        files={"file": ("private.pdf", b"%PDF-1.7\nsynthetic", "application/pdf")},
    )
    assert upload.status_code == 201
    attachment = upload.json()
    assert attachment["display_name"] == "বিদ্যালয় চিঠি.pdf"
    repeated = client.post(
        f"/api/captures/{capture_id}/attachments",
        headers=headers,
        files={"file": ("renamed.pdf", b"%PDF-1.7\nsynthetic", "application/pdf")},
    )
    assert repeated.status_code == 201
    assert repeated.json()["duplicate"] is True and repeated.json()["id"] == attachment["id"]
    downloaded = client.get(f"/api/attachments/{attachment['id']}", headers=headers)
    assert downloaded.status_code == 200 and downloaded.content == b"%PDF-1.7\nsynthetic"
    listed = client.get("/api/captures", headers=headers).json()
    assert listed[0]["attachments"][0]["id"] == attachment["id"]
    stored = list(Path(db.ATTACHMENTS_DIR).glob("*"))
    assert len(stored) == 1 and stored[0].name != attachment["display_name"]
    invalid = client.post(
        f"/api/captures/{capture_id}/attachments",
        headers=headers,
        files={"file": ("bad.pdf", b"not a pdf", "application/pdf")},
    )
    assert invalid.status_code == 415
