# Tasks: issue-272-q34-mcp-worker-verifies-against-a-stale

- [ ] 1. Rewrite the "Upload the Worker version" step of the `deploy` job in
  `.github/workflows/mcp-worker.yml` as the bounded loop in design.md: at most
  3 attempts, `rm -f "$WRANGLER_OUTPUT_FILE_PATH"` before each, `if npx
  wrangler versions upload ...` guard, `::warning::` per failed attempt,
  `sleep 20` between attempts, `::error::` and `exit 1` when all fail; the
  `version_id` extraction, null check and `$GITHUB_OUTPUT` write unchanged.
  — DoD: step `id`, `env` and the deploy step are unchanged; the version id
  can only be read from the output file of the successful attempt.
- [ ] 2. Rewrite the "Verify the Worker and the site agree" step as the single
  loop in design.md: per attempt read `serverInfo.version` (logged),
  `portfolio_overview` `release` and `content_digest` from one response, and
  the site's `mcp-catalog.json?v=$TAG` SHA-256; succeed when
  `worker_release = $TAG`, the Worker digest is non-empty and equals the site
  digest; `seq 1 60`, `sleep 30`, break at `SECONDS >= 1800`, `--max-time 10`
  on every `curl`; the final `::error::` names `$TAG`, `worker_release`,
  `worker_digest`, `site_digest` and `${SECONDS}s`; the old `seq 1 10` pre-loop
  is removed. — DoD: no `content_digest` read outside the loop;
  `permissions`, `concurrency`, both `environment` lines,
  `timeout-minutes: 60` and the `rollback` job are byte-identical to `main`.
- [ ] 3. (depends on 1, 2) Extend `test/mcp-worker-workflow.test.ts` with the
  tests listed under "Tests" in design.md, keeping every existing test. —
  DoD: `node --test test/mcp-worker-workflow.test.ts` passes; each new test
  fails when the property it guards is removed (checked by temporarily
  reverting the workflow to `main`: the digest-outside-loop, release-check
  and upload-retry tests fail).
- [ ] 4. Add
  `src/content/journal/2026-12-09-q34-mcp-worker-verifies-against-the-release-it-deployed.md`
  with exactly the frontmatter and copy in design.md (`status: in_progress`,
  no `release`/`released_at`/`deployed_at`). — DoD: `npm test` and
  `npm run build` pass, including `test/colophon.test.ts`,
  `test/indexing.test.ts` and the journal schema.
- [ ] 5. (depends on 1-4) Run the full `npm test`. — DoD: green.

## Tests

- [ ] T1. Verify step: exactly one `for attempt in $(seq ...)` loop, and every
  `content_digest`, `portfolio_overview` and `mcp-catalog.json` occurrence lies
  inside it.
- [ ] T2. Verify loop compares `"$worker_release" = "$TAG"`, read from
  `.result.structuredContent.release`, no later than the digest comparison.
- [ ] T3. The `::error::` line names `$TAG`, `worker_release`, `worker_digest`,
  `site_digest` and `SECONDS`.
- [ ] T4. Verify step bound: attempts x sleep <= 1800, a `SECONDS` deadline
  <= 1800, every `curl` has `--max-time`.
- [ ] T5. Upload step: `for attempt in $(seq 1 N)` with 2 <= N <= 5, `sleep`,
  `rm -f "$WRANGLER_OUTPUT_FILE_PATH"` before the upload inside the loop, a
  guarded upload call, `::error::` and `exit 1` after the loop.
- [ ] T6. Deploy step `VERSION_ID` is exactly
  `${{ steps.upload.outputs.version_id }}`.
- [ ] T7. All existing tests in the file (triggers, permissions, concurrency,
  environment, step order, catalog URL, `seq 1 60`, `sleep 30`, rollback,
  credentials scope) still pass unchanged.
- [ ] Reviewer step (not an acceptance criterion): after the next release,
  read the `mcp-worker` run log and confirm the verify step reports agreement
  with the tag and digest.

## Rollback

Revert the merge commit. The change affects only the CI workflow, its test
and a journal file; no Worker, site or route state depends on it. If a
release is wrongly failed by the new check in the meantime, the Worker can
still be moved with the unchanged `rollback` job (`workflow_dispatch` with a
`version_id`).
