# Pin Cloudflare Worker tooling to the v1 line

## Context
Cloudflare announced that the `latest` dist tag will move to v2, which reads cloudflare.config.ts instead of Wrangler config. deploy.yml lives in this repo, so an unpinned install could break Worker deploys (OAuth, /api/submit).

## User stories
- AS a platform owner I WANT Pin Cloudflare Worker tooling to the v1 line SO THAT the public mctl.ai site stays secure and deployable.

## Acceptance criteria (EARS)
- WHEN deploy.yml installs Wrangler or the Cloudflare vite plugin THE SYSTEM SHALL use an exact v1 version or the `latest-1` tag.
- WHEN a v2 release is published THE SYSTEM SHALL continue to deploy the Worker unchanged.

## Out of scope
- Framework replacement (ADR-0001), changes to vee-validate/yup, and any resource increase in tenant `labs`.
