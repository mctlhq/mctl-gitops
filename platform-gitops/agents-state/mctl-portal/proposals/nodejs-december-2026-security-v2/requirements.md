# Verify Node 22.24.0 / 24.24.0 rollout

## Context
Node.js December 2026 releases fix 4 High CVEs (HTTP/2 use-after-free, TLS renegotiation `socket.authorized`, IPv6 SAN matching, PEM passphrase block). Deployed version is not recorded in context; an earlier proposal with the base slug exists.

## User stories
- AS a platform admin I WANT proof the runtime is patched SO THAT the portal backend is not exposed.

## Acceptance criteria (EARS)
- WHEN the image is built THE SYSTEM SHALL use Node 22.24.0 or later (or 24.24.0 or later).
- IF the Node version is below the minimum THEN THE SYSTEM SHALL fail the CI build.
- WHEN deployed THE SYSTEM SHALL report the patched `process.version` in the running pod.

## Out of scope
- Node 26 adoption; engines range changes.
