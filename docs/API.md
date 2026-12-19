# API contract — Prototype V1

All times are ISO 8601 with an explicit UTC offset. All API routes except `GET /api/health` require a bearer token. The one-time `POST /api/pair` route requires a randomly generated pairing code that expires after ten minutes and is consumed by the first successful pairing.

## Pairing

- `python -m backend.app pair-code --role dashboard` issues a dashboard code; `python -m backend.app pair-code` issues a companion code. Codes are role-bound on the PC and expire after ten minutes.
- `POST /api/pair` body includes the expected role: `{ "pairing_code": "…", "device_name": "Galaxy F13", "device_role": "companion" }`. The server rejects a role mismatch without consuming the code; the role itself comes from the PC-issued code.
- A dashboard token can list all paired-device captures; a companion token can access only its own captures.
- Response returns a random device token once. The PC stores only its SHA-256 hash. Android stores its token in Android Keystore encrypted preferences.
- Pairing over a LAN is allowed only over HTTPS. The companion pins the server certificate fingerprint entered during setup.

## Captures

- `POST /api/captures` creates an immutable Bridge capture. A retry with the same UUID and identical body returns the original receipt; same UUID with changed body returns HTTP 409.
- Notification captures require `source_package: "com.mpbirlafoundation"`. For shares/imports, `source_package` remains null when Android does not identify the sender. The original notification key/ID/tag, available title/body/expanded text, raw text, available raw metadata, capture method/time, processing/confidence and sync state are retained.
- The current category rule looks for literal assignment/homework/notice/circular keywords. A nonzero `confidence` is a heuristic marker only, not a calibrated probability or verification that the record has that meaning. Raw notification content remains authoritative.
- Identical callbacks with the same notification key and content are deduplicated. Changed content under the same key creates a new capture revision; the earlier capture is kept.
- `GET /api/captures` supports `q`, `record_type`, `capture_method`, `limit` and `offset`. Dashboard role sees all devices; companion role sees its own captures.
- `GET /api/captures/{uuid}` reads one accessible capture.
- No update or delete endpoint is provided for captured content. Corrections and notification changes are new history entries, not silent overwrites.

## Attachments

- `POST /api/captures/{uuid}/attachments` accepts one multipart field named `file` and an optional UTF-8 `display_name`. Maximum size is 20 MiB.
- Only allowlisted types are accepted, and PDF/image/Office content is checked against its claimed extension/MIME. Stored filenames are Bridge-generated; the original display filename is metadata only.
- Duplicate content on the same capture returns the existing attachment receipt by SHA-256.
- `GET /api/attachments/{uuid}` downloads an attachment for an authorized paired device.

## Health and API docs

- `GET /api/health` returns service name and version only.
- FastAPI serves OpenAPI documentation at `/docs` while the server is running.

This contract does not claim the original app sends complete assignment/notice records. See `CAPTURE-COVERAGE.md` for the on-device verification status.
