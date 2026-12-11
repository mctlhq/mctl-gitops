# Tasks: issue-294-q40-drift-cleanup-minio-is-gone-ignore-l

- [ ] 1. In `src/i18n/ui.ts`, set `RUN_ITEMS_EN[3]` to `'CloudNativePG and Valkey'` and `RUN_ITEMS_RU[3]` to `'CloudNativePG и Valkey'`. Change nothing else. — DoD: no string in `ui.ts` matches `/minio/i`, and both arrays still have 9 items in the same order.
- [ ] 2. In `src/data/stack-evidence.json`, apply design.md section 2: rename item 3, drop the `minio.yaml` evidence, set item 3's covers to `cloudnative-pg, cnpg-rbac, shared-pg, valkey, plugin-barman-cloud`, append `cert-manager-dns01, traefik-podscrape` to Traefik, append `grafana-iac, tempo-datasource, tracing` to the observability item, and append `descheduler, obi-spike` to `ignored_components`. Keep the one-item-per-line layout. (depends on 1) — DoD: the file equals R3 to R5, contains no `/minio/i`, and its item names equal `ui.detailsStackItems.en`.
- [ ] 3. In `scripts/org-drift.mjs`, set `IGNORED_REPOS` to the R6 list: `mctl-rule` becomes `mctl-rules` with `// private, internal rules`, and three entries are appended with the comments from design.md section 3. Existing comments are unchanged, and no other line in the file changes. — DoD: the list equals R6, and `mctl-agent`, `mctl-coolify-mcp`, `mctl-getmatch` and `mctl-glovo` are absent.
- [ ] 4. Update `test/ui.test.ts` (Q20 test) and `test/approach.test.ts` (lines 118 and 120) to the new wording, and add the no-MinIO assertion over `detailsRunItems` and `detailsStackItems` in both languages. (depends on 1) — DoD: the tests pass against the new `ui.ts` and fail against the old one.
- [ ] 5. Update `test/org-drift.test.ts` per design.md section 4. (depends on 2, 3)
  - `EXPECTED`, with the comment for descheduler and obi-spike, and a raw-file `/minio/i` check.
  - The `IGNORED_REPOS` list test.
  - New `LIVE_ORG_2026_12_10` and `LIVE_BOOTSTRAP_2026_12_10` snapshots, with removed slugs built from `S_*` parts. `liveFixture()` is repointed to them.
  - The "only drift is the four repositories awaiting their cards" test.
  - The extended `SECTION_C`, covers and `ignored_components` removal loops.
  - The vault-human-auth-iac tests rebased onto the new listing.
  - The R7 not-ignored test.
  - The 2026-10-03 and 2026-10-04 snapshot constants are removed.

  DoD: `node --test test/org-drift.test.ts` passes, and `test/projects.test.ts` still passes (no literal removed slug).
- [ ] 6. Add the no-MinIO assertion on the `buildCatalog` output (in the existing MCP catalog test) and on `public/llms.txt` (in `test/llms-txt.test.ts`). (depends on 1) — DoD: both assertions pass. Recorded `test/fixtures/mcp-*` files are untouched.
- [ ] 7. Add `src/content/journal/2026-12-10-q40-drift-cleanup.md` with the exact frontmatter in design.md section 5 (`status: in_progress`). — DoD: the journal schema and the one-in-progress check pass. The file contains no `/minio/i` and no removed slug.
- [ ] 8. Run `npm test` and `npm run build`. (depends on 1-7) — DoD: both exit 0, and `git diff --stat` shows no file under `.github/` and no change to `package.json` dependencies or `package-lock.json`.

## Tests

- [ ] T1. `ui.detailsRunItems` / `ui.detailsStackItems`:
  - index 3 is `CloudNativePG and Valkey` / `CloudNativePG и Valkey`
  - lengths are 9 and 13
  - no item in either language matches `/minio/i`
- [ ] T2. `stack-evidence.json` deep-equals the new `EXPECTED`, its item names equal `ui.detailsStackItems.en`, and its raw text has no `/minio/i`.
- [ ] T3. `IGNORED_REPOS` deep-equals the R6 list. It contains none of `mctl-agent`, `mctl-coolify-mcp`, `mctl-getmatch` or `mctl-glovo`.
- [ ] T4. `computeDrift` over the 2026-12-10 snapshot returns `uncardedRepos` = [`mctl-agent`, `mctl-coolify-mcp`, `mctl-getmatch`, `mctl-glovo`], all public and non-fork, and every other section empty.
- [ ] T5. Over that snapshot:
  - Removing each of `plugin-barman-cloud`, `cert-manager-dns01`, `traefik-podscrape`, `grafana-iac`, `tempo-datasource`, `tracing`, `valkey` or `otel-collector` from covers makes it a candidate.
  - Removing each of `descheduler`, `obi-spike`, `forgejo`, `zitadel` or `reflector` from `ignored_components` makes it a candidate.
  - Removing each `SECTION_C` repository (now including `bridge-step0-sandbox`, `mctl-rules`, `mctl-support` and `pfeifenpatenschaft-backend`) from `IGNORED_REPOS` makes it uncarded.
- [ ] T6. The generated MCP catalog text and `public/llms.txt` contain no `/minio/i`.
- [ ] T7. The existing removed-slug guard (`test/projects.test.ts`) and the journal tests still pass with the new entry.
- [ ] Reviewer step (not an acceptance criterion): after the release, the next weekly-refresh run, or a manual dispatch of it, updates #134 to list exactly the four repositories and nothing else.

## Rollback

Revert the merge commit of this cycle's pull request, and let release-please cut a patch release that redeploys the previous content. The change is static content, a data file, a constant and tests. It involves no migration and no gitops or DNS change, so a revert restores the previous state completely. Re-adding MinIO to the page is not a desirable end state, though: if only the drift lists misbehave, prefer a forward fix to `stack-evidence.json` or `IGNORED_REPOS` over a full revert.
