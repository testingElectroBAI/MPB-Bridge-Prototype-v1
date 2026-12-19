# M P Birla Foundation Android App — Public Reverse-Engineering Notes

> **Unofficial and provisional.** These notes may be incomplete, inaccurate, or outdated. They describe one analyzed app package, version **1.0.25 (version code 25)**, plus a small number of owner-provided screenshots. They are not official documentation, a security audit, or confirmation of current production behavior. Names, function indexes, and configuration can change between app versions.

This is a public summary for developers studying Android school-information apps. It contains no student records, notification payloads, credentials, API keys, private server addresses, or copied decompiled source. The original APK and full decompilation are not included. Analyze only an app copy you are authorized to possess and study.

This project is not affiliated with or endorsed by M P Birla Foundation or the app's publisher. Names and marks belong to their respective owners.

## Evidence labels and limits

| Label | Meaning |
|---|---|
| **Static verified** | Directly present in the analyzed APK manifest, resources, native classes, or Hermes bundle. This proves the artifact contains the item; it does not prove every code path runs. |
| **Observed** | Visible in the owner's screenshots. The screenshot content itself is not reproduced here. |
| **Inferred** | A plausible interpretation of static names or code relationships, not confirmed at runtime. |
| **Unknown** | Not established from the available artifact or observations. |

The analysis used manifest/resource inspection, JADX output, and Hermes v96 string/function-table inspection. The decompiler reported some non-fatal failures, mainly in bundled third-party code; function-table recovery was not complete. Hermes function indexes below are analysis references, not source line numbers or stable IDs.

## App identity and Android packaging

| Item | Finding | Evidence |
|---|---|---|
| Display name | M P Birla Foundation | Static verified: app resources |
| Package | `com.mpbirlafoundation` | Static verified: manifest/build metadata |
| Examined version | `1.0.25`, version code `25` | Static verified: package metadata |
| Minimum Android API | 24 (Android 7.0) | Static verified: manifest |
| Target / compile API | 36 | Static verified: package/build metadata |
| Main application activity | `com.mpbirlafoundation.MainActivity` | Static verified: manifest |
| Application framework | React Native, old architecture; Hermes v96 bundle | Strongly supported by native host and bundle metadata |

The manifest includes network, notification, storage/media, and location permissions. Permissions can be contributed by dependencies; their presence alone does not establish that a feature is used in a given session. The analyzed manifest sets `usesCleartextTraffic` to `true`; that platform setting does not prove that any particular request uses HTTP. A network-security resource was present but not referenced by the application element in this build.

The core academic interface is implemented as React Native screens. A WebView integration was found for maps, so the app does not appear to be a full-screen WebView wrapper.

## Framework and feature map

| Area | Static evidence | Confidence / boundary |
|---|---|---|
| State and HTTP | Redux Toolkit and Axios references; slices include common, fees, school, and base state | Strongly supported; complete runtime request/state flow was not established |
| Realtime transport | Socket.IO client references and event string `busLocationUpdate` | Static verified as a string; likely bus-location functionality is an inference. No server connection was made. |
| Push notifications | Firebase Cloud Messaging integration, React Native Firebase messaging components, Notifee, and headless messaging support | Static verified as packaged/integrated components; actual payload coverage is unknown |
| Notification sound | Bundled `notification.mp3` and native sound-related code | Static verified; exact foreground/background sound behavior is unknown |
| Attachments | React Native FS references and a native downloader using `HttpURLConnection` | Static verified; exact live URL, authentication headers, and response behavior are intentionally not published |
| Maps | `react-native-webview` integration through `LeafletView`; local `leaflet.html`, OpenStreetMap tiles, and OSRM routing references | Static verified; map behavior is separate from academic records in the inspected code |
| File sharing/viewing | Native document-picker, file-viewer, and sharing packages are present | Package presence does not prove every package is reachable from the app UI |

Student/parent screen names found in the bundle include `StudentDashboard`, `StudentAssignmentScreen`, `StudentAttendanceScreen`, `StudentReportCardScreen`, `StudentProfileScreen`, `StudentSecurityScreen`, and `StudentSettingsScreen`. Teacher/admin and transport/map screens are also present. A screen name does not prove that a particular account role can access it.

## Selected Hermes function references

| Function name | Bundle index | Static interpretation |
|---|---:|---|
| `checkInitialNotification` | 8080 | Initial-notification handling path |
| `setupNotifications` / `_setupNotifications` | 8082 / 8083 | Notification setup path |
| `goToNotificationDetailsScreen` | 8104 | Notification-to-screen navigation helper |
| `getFcmToken` / `_getFcmToken` | 8754 / 8755 | FCM token helper names; token values are not part of these notes |
| `displayNotification` / `_displayNotification` | 13947 / 13948 | Notification display helper names |
| `notificationSoundService` | 13953 | Sound-related helper name |
| `AssignmentAddScreen` | 16987 | Assignment-related screen name |
| `AssignmentNoticeDetails` | 17152 | Assignment/notice detail screen name |
| `getAttachments` | 17174 | Attachment metadata helper name |
| `downloadFile` | 17180 | Download helper name |
| `removeFile` | 17188 | File-removal helper name |
| `StudentDashboard` | 26785 | Student dashboard screen name |
| `StudentAssignmentScreen` | 26830 | Student assignment screen name |
| `StudentAttendanceScreen` | 26899 | Student attendance screen name |
| `StudentReportCardScreen` | 24798 | Student report-card screen name |
| `LeafletView` / `useWebViewLogic` | 25343 / 25413 | Map WebView integration names |

These identifiers are useful for comparing the same analyzed bundle. They are not a public API and may change in another build.

## Assignments, notices, and attachments

Static bundle strings include assignment and notice list/detail flows and grouped-list variants. The strings do **not** establish the authenticated user's permissions, complete response schemas, whether a route is active, or whether all records are returned. Exact service hosts, private route paths, request credentials, and authorization details are intentionally omitted. No private endpoint was contacted for this research.

An owner-provided screenshot shows an assignment-details page with class/section, subject, date, title, teacher, description, and an attachment entry. A second screenshot shows a user-initiated JPG download completing to shared Downloads. The school content and populated field values are deliberately not included. This is evidence of a user-facing screen and download action only; it does not show that another app can read the screen or capture the file automatically.

The static app code includes assignment/notice attachment helpers and a native HTTP downloader. The downloader has support for request headers and uses shared Downloads with an app-specific external-storage fallback in the analyzed code. The exact URL construction and authentication dependency remain unverified in the public evidence. Package references for document picking, file viewing, and sharing were found, but automatic export of assignment records or attachments was not established.

## Notification flow and remaining questions

The package includes Firebase messaging and Notifee components, plus JavaScript helpers named for setup, display, initial-notification handling, and navigation to details. The inspected static artifacts do not establish:

- Which assignment, notice, circular, or homework notifications are actually posted to a device.
- The complete FCM data keys or notification payload schema.
- Whether payloads contain stable record IDs, full descriptions, or attachment links.
- Exact notification channel names, per-category sound behavior, or duplicate behavior at runtime.
- Whether notification tap navigation succeeds for every app state.

An external notification listener can observe only notification content Android exposes to that listener after the device owner grants Notification Access. It cannot read the school's app-private database or recover all fields shown inside the original app. The available Bridge screenshot showed Notification Access enabled but an empty capture list; no live assignment or notice notification was verified in that observation.

## Maps and realtime strings

The analyzed map component uses a local Leaflet page in a React Native WebView and references OpenStreetMap tiles and OSRM routing. `busLocationUpdate` appears as a Socket.IO event string associated with transport/location features. No server was contacted, so event payload, server configuration, and runtime use remain unknown. These features are not evidence of academic-data synchronization.

## Reproducibility and responsible use

To compare findings, work from your own authorized copy of the relevant APK and record its version. Inspect the manifest/resources and decompile locally; label string-only findings as static evidence and verify runtime behavior only on an account/device you are allowed to use. Do not publish student content, screenshots with personal information, credentials, tokens, private keys, or live session data. Do not probe private school services or reuse another user's session.

This note intentionally withholds secret-like configuration values, service addresses, private API paths, and personal school content. That keeps the public research useful for app-architecture comparison without turning it into instructions for accessing private school data.

## Related MPB Bridge notes

- [Capture coverage and device observations](CAPTURE-COVERAGE.md)
- [Bridge architecture](ARCHITECTURE.md)
- [Bridge API contract](API.md)
