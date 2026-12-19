# MPB Bridge

MPB Bridge is a personal phone-to-PC companion for information surfaced by the M P Birla Foundation Android app. It captures notifications posted by `com.mpbirlafoundation` and accepts files the user explicitly shares or imports. Captures are stored locally on the phone, synchronized to a Windows PC, and shown in a local dashboard.

The original school app remains the source of truth. MPB Bridge does not sign in to the school service, call its private APIs, read its private database, or invent missing assignment fields.

See [public reverse-engineering notes about the original app](docs/MPBFHSS-APP-RE-NOTES.md). They are version-specific and provisional; no original APK, decompiled app source, credentials, private endpoint details, or student records are included.

## Prototype status

This is a development prototype, not a release build.

- The Android app has an opt-in `NotificationListenerService` filtered to `com.mpbirlafoundation`.
- Captures are stored in a private SQLite queue and uploaded with WorkManager when the PC is reachable. Retries survive app restarts; Android may delay background work for battery management.
- A PC dashboard and FastAPI service store and display received captures, search, source and capture method, heuristic classification, timestamps, sync receipt, and attachments.
- One-time, role-bound pairing codes and a pinned HTTPS certificate protect phone-to-PC pairing and uploads.
- The Android app supports explicit Sharesheet and document-picker imports. **It does not automatically watch the Downloads folder or capture attachment files from a school notification.**
- The current keyword classifier is a heuristic, not a verified category or probability. The original text is retained and unknown items remain visible.

Owner-provided screenshots show an assignment details screen and a successful JPG download to the phone's shared Downloads location. A separate screenshot shows MPB Bridge paired with Notification Access enabled, but with zero captures. This confirms the school app has a user-facing download path; it does not verify automatic notification capture, attachment import, or end-to-end sync. See [capture coverage](docs/CAPTURE-COVERAGE.md).

## Architecture

```mermaid
flowchart LR
  SchoolApp[Original school app] -->|posted notification| Listener[Opt-in Android listener]
  User[Phone owner] -->|share or file picker| Import[Explicit import]
  Listener --> Local[(Phone SQLite queue)]
  Import --> Local
  Local -->|HTTPS, retry on failure| PhoneAPI[PC phone API on private LAN]
  PhoneAPI --> PC[(PC SQLite and attachments)]
  Browser[PC browser] -->|loopback HTTP| Dashboard[PC dashboard API]
  Dashboard --> PC
```

The desktop dashboard service binds to `127.0.0.1:8765`. A separate phone API service binds to an explicit private LAN IP on HTTPS port `8766`; both processes use the same PC database and attachment directory. The two services must be running for phone-to-PC sync.

## Requirements

- Windows 10 or 11 PC
- Python 3.11 or newer
- Android Studio with its bundled JDK and Android SDK, or an equivalent Android build setup
- Samsung Galaxy F13 or another Android device running Android 7.0 (API 24) or newer for capture testing
- A private Wi-Fi network shared by the phone and PC for LAN sync

## Run the PC dashboard

Open PowerShell in the repository root:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
.\.venv\Scripts\python.exe -m backend.app serve
```

The dashboard service listens on `http://127.0.0.1:8765`. Open that address in a browser. Open a second PowerShell window at the repository root and create a one-use dashboard pairing code:

```powershell
.\.venv\Scripts\python.exe -m backend.app pair-code --role dashboard
```

Enter the code on the dashboard page. Codes expire after ten minutes and can be used once. The browser stores its device token locally; **Lock dashboard** revokes it and clears the browser copy.

## Enable phone-to-PC sync

Keep the dashboard service running. In a PowerShell window at the repository root, generate a TLS certificate once:

```powershell
.\.venv\Scripts\python.exe -m backend.app tls-cert
```

Use a unique password of at least 16 characters. Save the printed SHA-256 certificate fingerprint and remember the password. The certificate and encrypted private key are written under `storage/`. Do not rerun this command while those files exist; the command intentionally refuses to overwrite them.

Find the PC's Wi-Fi IPv4 address with `ipconfig`. Open another PowerShell window at the repository root and replace the example address with that private IP:

```powershell
$env:MPB_BRIDGE_BIND = '192.168.1.20'
$env:MPB_BRIDGE_PORT = '8766'
$env:MPB_BRIDGE_TLS_CERT = 'storage\server-cert.pem'
$env:MPB_BRIDGE_TLS_KEY = 'storage\server-key.pem'
.\.venv\Scripts\python.exe -m backend.app serve
```

Enter the certificate password when prompted. If Windows Firewall blocks the connection, allow TCP port `8766` on the **Private** network profile only. Do not expose this service on a public network or forward the port from a router.

Create a one-use companion pairing code in another PowerShell window at the repository root:

```powershell
.\.venv\Scripts\python.exe -m backend.app pair-code --role companion
```

In MPB Bridge on the phone, enter `https://<PC-Wi-Fi-IP>:8766`, the certificate fingerprint, and the companion code. The phone and PC must be on a network where the phone can reach that IP and port.

## Build and install the Android app

From the repository root:

```powershell
cd android
.\gradlew.bat assembleDebug
```

The first build downloads the Gradle distribution and resolves Android dependencies. The debug APK is written to `android/app/build/outputs/apk/debug/app-debug.apk`.

To install or update it with ADB:

```powershell
adb install -r .\app\build\outputs\apk\debug\app-debug.apk
```

On first use, explicitly enable MPB Bridge under Android's **Notification Access** settings. Capture only begins after this special access is granted. If the original app has not posted a notification, the capture list remains empty. Notifications dismissed before Bridge observes them cannot be recovered by the listener.

## Attachments

The school app's user-facing download action can save a file to the phone's Downloads location. In the current prototype, import that file using **Import a document** in MPB Bridge (or share it to Bridge from the Sharesheet). The imported file is copied into Bridge's private storage and queued for automatic sync.

Automatic monitoring of the Downloads folder, automatic extraction of assignment details from the original app's screens, and automatic capture of files attached to notifications are not implemented. The Android file picker uses the system Storage Access Framework and requires the user to select files explicitly. See [Android's storage access guidance](https://developer.android.com/training/data-storage/shared/documents-files).

## Run backend tests

Install development dependencies and run the synthetic tests:

```powershell
.\.venv\Scripts\python.exe -m pip install -r backend\requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
```

Tests use synthetic data. They do not access the school service, private school records, or attachments.

## Data and security

- The dashboard is loopback-only. Phone sync uses HTTPS on an explicit private LAN IP, a certificate pin, and a role-bound device token.
- No public listener, router port forwarding, school API probing, credential reuse, or access to the original app's private database is part of this project.
- PC databases and attachments are stored under `storage/` and are **not encrypted by MPB Bridge**. Protect the PC account and backups.
- Android captures and imported attachments are stored in the app's private storage. The app disables Android cloud backup.
- Runtime databases, certificates, keys, tokens, Android build output, and local caches are excluded by `.gitignore`. Never commit real school captures, pairing codes, passwords, or private keys.

## Repository layout

```text
android/       Kotlin Android companion and Gradle build
backend/       FastAPI service, SQLite storage, pairing and TLS setup
docs/          Architecture, API, database, and capture-coverage notes
tests/         Synthetic backend API tests
web/           Local PC dashboard
PRODUCT.md     Product scope and safety boundaries
```

The launcher icon source image is stored at `android/app/icon-source.png` and rendered into Android density-specific and adaptive launcher resources.

## License

### MIT License

Copyright (c) 2026 testingElectroBAI
