# Architecture — Prototype V1

## Data path

```mermaid
flowchart LR
  SchoolApp[Original school app] -->|Android posted notification| Listener[Opt-in NotificationListenerService]
  User[Device owner] -->|SAF / Sharesheet| Import[Import receiver]
  Listener --> Capture[Private SQLite capture DB: raw content + metadata]
  Import --> Capture
  Capture --> Queue[Durable sync queue]
  Queue -->|TLS + device token, retry on network| LAN[FastAPI on explicit private IP]
  LAN --> SQLite[(Shared SQLite, WAL)]
  LAN --> Files[Local attachment files]
  Browser[Windows dashboard] -->|Loopback HTTP + dashboard token| Local[FastAPI on 127.0.0.1]
  Local --> SQLite
  Local --> Files
```

## Trust boundaries

- The school app and its API remain outside Bridge. The supported input surfaces are Android notifications, explicit share intents and user-selected documents.
- Notification Access is a user-granted special permission. The listener filters by `com.mpbirlafoundation` and stores only available human-readable fields plus relevant identifiers/timing. It does not expose the source app database or its full API response.
- Raw notification text is retained independently from Bridge classification. If classification is uncertain, keep the record as `other`/unclassified and show a confidence/source label.
- Local phone storage is private to the Bridge app. PC records and attachments remain under the project data directory and are never source-controlled.
- Every record/attachment endpoint requires a per-device bearer token. Only health/setup surfaces may be unauthenticated; setup pairing is guarded by a one-time owner-controlled code.
- The PC dashboard API binds to loopback. Phone API access uses a second process on an explicit private LAN IP, HTTPS, an authenticated device, a pinned certificate and a restrictive Windows firewall rule. Both processes share the SQLite database in WAL mode and local attachments. Do not claim plain HTTP is secure.

## Capture semantics

Treat notification callbacks as an append-only capture history. On listener connection, Bridge checks notifications that are still active; it cannot recover dismissed notifications from before Notification Access was enabled. The same notification key and same content fingerprint is a duplicate callback; the same key with changed text is a new revision, preserving both versions. A notification title/body is not assumed to contain assignment fields or attachments. Shares/imports create separate records with their own capture method and source.

## Retry semantics

Persist the capture before scheduling transfer. Android schedules work immediately with a network constraint and persistent retry policy; a PC that is off produces a queued/retry state rather than loss. Server capture creation is idempotent by Bridge UUID and canonical payload hash. A same-ID/different-content retry returns a conflict; it never overwrites silently. Attachments are separate uploads, deduplicated by SHA-256 per capture.

## Open deployment decisions

The actual device notification coverage, LAN address discovery, Windows firewall scope, real phone sync and Android release build compatibility remain to be verified. The PC dashboard stays on loopback so the phone's self-signed pinned certificate does not require a browser trust override. Tailscale can be added as a later transport option but does not replace app authentication.
