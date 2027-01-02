# Tasks: nuxt-build-artifact-hygiene

- [ ] 1. Add `predev` script cleaning `.output` and `.nuxt` — DoD: running `npm run dev` after a build leaves no stale server bundle.
- [ ] 2. Check whether `runtimeConfig.apiSecret` is used; remove if not — DoD: no placeholder secret in `nuxt.config.ts`.
- [ ] 3. Write the build-output secret scan script (depends on 2) — DoD: script exits non-zero when a listed secret name or value is found.
- [ ] 4. Wire the scan into CI after the build step (depends on 3) — DoD: CI fails on a seeded test secret, passes on clean output.

## Tests
- [ ] T1. Seed a fake secret into `dist/` and confirm the scan fails.
- [ ] T2. Build then `npm run dev`; confirm no server bundle is served from the old output.

## Rollback
Remove the `predev` script and the CI step; no runtime state is affected.
