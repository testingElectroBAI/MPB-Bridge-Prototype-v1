# Capture coverage — Galaxy F13

**Status: PARTIALLY OBSERVED; AUTOMATIC CAPTURE NOT VERIFIED.** Owner-provided screenshots show the original app's assignment-details screen and a successful JPG download to shared Downloads. Another screenshot shows MPB Bridge paired with Notification Access on, but its capture list is empty. No live notification has been shown to arrive in Bridge or sync to the PC.

## Test record

| Item | Result |
|---|---|
| Device model / Android version | Samsung Galaxy F13 per project context; Android version not checked |
| Original app package/version | Static APK: `com.mpbirlafoundation`, version 1.0.25; installed package not checked |
| Companion paired / Notification Access | Owner screenshot shows paired capture screen and access on; ADB/package state not checked |
| Assignment notification posted and fields visible | No notification observed; assignment details are visible after opening the original app (owner screenshot) |
| Notice/circular notification posted and fields visible | Unknown |
| Homework notification posted and fields visible | Unknown |
| Updates, duplicates, group summaries and removed notifications | Unknown |
| Assignment details available in original app | Yes, user-facing details screen shown; specific school content is intentionally not recorded here |
| Attachment download from original app | Owner screenshot shows a JPG downloaded successfully to shared `Download` storage |
| User-facing share/export available for records | Download action observed; share/export action not observed |
| Bridge import and PC sync of downloaded attachment | Not tested |
| Automatic detection of files saved to Downloads | Not implemented in this prototype |
| Information unavailable to Bridge | Unknown |

## Method and privacy boundary

Complete only on the owner's Galaxy F13 with the owner present and notification access granted by the owner in Android Settings. Use a small set of the owner's own school updates; do not inspect unrelated notifications, other students' records, app-private storage, credentials or network traffic. Record only observed fields and outcomes. Keep raw school content in local device/PC storage; do not paste it into a report or source control. Ask before exporting content from the device for review.

## Current conclusion

The screenshots establish that assignment details can be viewed in the original app and that at least one attachment can be downloaded to shared Downloads. They do not show that those details are present in Android notifications or that Bridge can read the screen. The current companion requires the user to select a downloaded file through the system picker; it does not monitor Downloads. Notification payload coverage, automatic file capture, and end-to-end phone-to-PC sync remain **unverified** until tested on the F13.
