# Upgrade Nuxt to 4.7.1 (CVE-2026-128074/75/76/70)

## Context
Nuxt versions below 4.6.4 are affected by a ReDoS in payload URL handling (CVE-2026-128074, CVSS 6.9) and a production error data leak (CVE-2026-128075). 4.7.1 (30 Nov) also hardens island and payload URL handling. Earlier proposals exist for 4.6.4; this one targets 4.7.1 directly.

## User stories
- AS a platform owner I WANT Upgrade Nuxt to 4.7.1 (CVE-2026-128074/75/76/70) SO THAT the public mctl.ai site stays secure and deployable.

## Acceptance criteria (EARS)
- WHEN the site is built THE SYSTEM SHALL use nuxt >= 4.7.1.
- WHEN a request with a long run of trailing slashes hits a payload URL THE SYSTEM SHALL respond in bounded time.
- IF a non-HTTP error is thrown during SSR THEN THE SYSTEM SHALL NOT expose its message or data to the client.
- WHILE building for production THE SYSTEM SHALL pass nuxt build and prerender of /, /docs, /privacy.

## Out of scope
- Framework replacement (ADR-0001), changes to vee-validate/yup, and any resource increase in tenant `labs`.
