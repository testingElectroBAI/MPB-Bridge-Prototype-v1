# Product

<!-- impeccable:product-schema 1 -->

## Platform

adaptive

## Stack

Python + FastAPI backend, SQLite, HTML/CSS/JavaScript PC dashboard, native Kotlin Android companion, filesystem attachments. These choices were explicitly locked in the Milestone 1 brief.

## Users

The device owner using the M P Birla Foundation Android app on a Samsung Galaxy F13 and viewing captured school information on a Windows PC. Their exact school role is not specified.

## Product Purpose

MPB Bridge captures information that the original M P Birla Foundation app makes available through Android notifications and explicit user-authorized imports/shares, then automatically transfers those captures to the owner's PC. Success is a new school update being captured, retained, retried if the PC is unavailable, and shown on the PC with its original content and capture/source status.

## Positioning

A phone-to-PC bridge for a closed-source school app. The original app remains installed and is the source of truth. Capture only information exposed by Android notifications or explicit user-authorized document/share flows. Direct undocumented ERP API integration, private app database access, credential extraction and authentication bypass are excluded.

## Operating Context

The Android listener filters notification events to package `com.mpbirlafoundation`, preserves available raw notification text and metadata, deduplicates identical callbacks, and retains changed notification revisions. Document import and Sharesheet intake are explicit user actions. New captures enter a durable local queue and automatically retry network-aware synchronization to the PC. The PC dashboard is the destination for assignments, notices, circulars, homework, other/unclassified updates, attachments, search and visible capture/confidence/sync state. The user wants a focused dashboard without too many panels or settings.

## Capabilities and Constraints

- Every capture has a Bridge UUID, capture method, available source-package value, applicable notification metadata, available title/text, capture time, attachment references, processing state and sync state. If a supported share/import flow does not identify its originating package, retain it as unknown instead of labeling it as the school app.
- Preserve raw notification text alongside any parsed fields. Unknown or unclassified captures remain visible; missing school fields stay missing.
- Current category labels use literal keyword matching. Any associated score is a heuristic marker, not a probability or verification; show that distinction in the UI.
- Use UTC timestamps and distinguish original captured content from manually created records.
- Attachments may enter through explicit user selection/sharing and live in local storage.
- Notification access requires the device owner to grant Android's special notification-listener permission.
- Synchronization is automatic with immediate attempts, durable network-aware retries, device-specific authentication, idempotent operations, visible status, and no silent overwrites.
- The backend must not expose record or attachment endpoints publicly or without authentication. The dashboard stays on loopback; phone sync uses a separate private-IP HTTPS listener with certificate pinning and device pairing. Plain HTTP is not TLS.
- Direct school ERP integration is excluded unless later explicitly authorized.
- Do not access private application databases, extract credentials, bypass authentication or call undocumented private endpoints.
- Do not claim complete extraction until the actual original app is tested on the Galaxy F13 and a verified capture-coverage report records both what is captured and what is not.
- Do not store credentials, runtime databases or private school documents in source control.
- Keep the interface focused; the user specifically wants to avoid too many panels and settings.
- The school role is unspecified. Dashboard capture coverage, real phone transport, home LAN address/firewall setup, and user preference for sorting/grouping remain to be verified. The primary dashboard task is to see new school captures arrive on the PC.

## Brand Commitments

Product name: MPB Bridge. Use clear, direct labels. Avoid presenting imported or user-entered content as verified school-system data.

## Evidence on Hand

The earlier investigation is in `../report/v1/`. The original APKs are retained outside this project. Use synthetic data for development and tests. No school records, logos or approved visual identity assets were provided.

## Product Principles

- Keep captures under the user's control on their own devices.
- Preserve source text and make capture confidence and sync state visible.
- Use notification access only after the owner opts in; use explicit import/share for documents.
- Retain unknown captures instead of discarding or guessing their school meaning.
- Make the phone-to-PC capture and retry path dependable before adding broader features.
