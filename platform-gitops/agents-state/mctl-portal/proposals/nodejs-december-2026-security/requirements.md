# Move runtime to Node 22.24.0 / 24.24.0

## Context
The Node.js 9 Dec 2026 security release fixes four High CVEs (CVE-2026-143941 HTTP/2 use-after-free crash, 143942 TLS renegotiation auth flag, 143943 IPv6 SAN matching, 143948 PEM passphrase block) and many Medium TLS/HTTP/2 issues. The portal backend runs on Node 22 || 24 and makes TLS calls to mctl-api, Vault and Dex.

## User stories
- AS a platform operator I WANT the portal on patched Node SO THAT TLS and HTTP/2 flaws cannot be exploited.

## Acceptance criteria (EARS)
- WHEN the portal image is built THE SYSTEM SHALL use Node >= 22.24.0 (or >= 24.24.0 on the 24 line).
- WHEN the pod starts THE SYSTEM SHALL report `process.version` at or above the patched version.
- IF the deployed Node is below the patched version THEN THE SYSTEM SHALL fail the CI image check.
- WHILE running in `labs` THE SYSTEM SHALL not exceed its current memory footprint.

## Out of scope
- Moving to Node 26; changing the `engines` range.
