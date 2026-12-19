# Database schema — Prototype V1

The loopback dashboard API and private-IP TLS phone API use the same SQLite database at `storage/mpb-bridge.sqlite3` and attachment files under `storage/attachments/`. SQLite WAL coordinates the two local processes. Both paths are ignored by git. Each phone also has a private durable capture database and a local attachment copy until PC acknowledgement.

## PC tables

- **devices** — generated device ID, display name, role (`dashboard` or `companion`), token hash, creation time and revocation time.
- **pairing_codes** — one-way hash, bound device role, expiry and used time. Plaintext codes are shown only by the one-time CLI command.
- **captures** — immutable Bridge UUID, originating device, original package, capture method, notification identifiers and times, available title/text, raw text/metadata, Bridge category and confidence, processing status, capture time, request hash, notification content hash and server receive time.
- **attachments** — generated attachment UUID and filename, owning capture/device, display name, MIME, byte length, SHA-256 and creation time.

Notification content hash excludes Bridge capture UUID and capture time, so a duplicate callback does not create a second row. Changed raw text/metadata produces a new row; earlier revisions stay in history. Capture UUID retries are separately checked against the complete request hash to reject accidental overwrites.
The confidence value currently marks a literal keyword heuristic; it is not a calibrated probability or a claim that the category is correct.

## Android records

The companion stores the same capture fields plus local attachment paths, `pending/synced/conflict/blocked/retry` state and last error category. Raw school text is not put in diagnostic logs. The file and database are private to the app; there is no claim of app-level encryption at rest. Protect the PC data directory with the Windows account/BitLocker and back it up using a user-controlled process.
