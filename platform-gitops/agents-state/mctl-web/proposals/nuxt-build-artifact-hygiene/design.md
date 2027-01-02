# Design: nuxt-build-artifact-hygiene

## Current state
Nuxt 4.6.2 SSG (context/architecture.md). Scripts do not clean `.output`/`.nuxt` before `nuxt dev`. `runtimeConfig.apiSecret` is a placeholder only.

## Proposed solution
- Add a `predev` npm script that removes `.output` and `.nuxt` (e.g. `rm -rf .output .nuxt`).
- Add a CI step after build running a small grep-based script that searches build output for the names of Worker secrets (`BACKSTAGE_LANDING_TOKEN`, `RESEND_API_KEY`, `TELEGRAM_BOT_TOKEN`, `GITHUB_CLIENT_SECRET`, `GITHUB_OAUTH_HMAC_KEY`) and for the placeholder `apiSecret` value.
- Remove the placeholder `runtimeConfig.apiSecret` if unused.

## Alternatives
- Rely on Nuxt 4.7.x fixes only: no defense in depth against future similar issues.
- Full secret-scanning tool (gitleaks) on artifacts: heavier; can be added later.

## Platform impact
- Migrations: none.
- Backward compatibility: dev start is slightly slower because of a cold cache.
- Resource impact: build/CI only; no effect on `labs` memory.
- Risks: false positives in the scan; mitigated by matching exact secret names and an allowlist.
