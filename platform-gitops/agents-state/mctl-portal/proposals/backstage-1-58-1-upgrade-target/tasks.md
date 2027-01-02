# Tasks: backstage-1-58-1-upgrade-target

- [ ] 1. Grep workspaces and yarn.lock for `plugin-api-docs-module-protoc-gen-doc` — DoD: presence or absence documented.
- [ ] 2. Run `versions:bump --release 1.58.1` (depends on 1) — DoD: all `@backstage/*` match the manifest.
- [ ] 3. Run the 1.58.0 pre-flight checks from the v2 plan (depends on 2) — DoD: all pass.
- [ ] 4. Clean CI `yarn install --immutable`, build, lint (depends on 2) — DoD: green, no certificate errors.
- [ ] 5. Deploy to `admins` via ArgoCD and check memory (depends on 3, 4) — DoD: healthy, memory flat.

## Tests
- [ ] T1. Playwright e2e passes.
- [ ] T2. Login via Dex and a scaffolder dry-run work.

## Rollback
Revert the version bump commit and let ArgoCD sync the previous image.
