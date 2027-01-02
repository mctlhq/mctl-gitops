# Clean build outputs before dev and guard against secrets in build output

## Context
CVE-2026-147611 (`@nuxt/vite-builder` before 4.7.0) lets `nuxt dev` serve Nitro server bundles left by an earlier `nuxt build`/`generate`, exposing private runtime config. CVE-2026-119201 stored the generated appSecret in `.nuxt/app-secret`, within Vite's allowed `server.fs` paths. Both are fixed upstream, but stale artifacts and secrets in build output remain a class of risk. Note that `runtimeConfig.apiSecret = '123'` is a placeholder in `nuxt.config.ts`.

## User stories
- AS a maintainer I WANT stale build artifacts removed before dev runs SO THAT server bundles are never served by the dev server.
- AS a security owner I WANT CI to detect secrets in build output SO THAT config leaks are caught before deploy.

## Acceptance criteria (EARS)
- WHEN `npm run dev` starts THE SYSTEM SHALL remove `.output` and `.nuxt` server bundles first.
- WHEN CI finishes `nuxt build` THE SYSTEM SHALL scan `.output` and `dist/` for known secret names and values and fail on a match.
- IF a private runtime config key appears in client-visible output THEN THE SYSTEM SHALL fail the build.
- WHILE in production THE SYSTEM SHALL keep Worker secrets only in Cloudflare secrets, never in Nuxt runtimeConfig.

## Out of scope
- Nuxt version upgrade.
- Rotating Worker secrets.
