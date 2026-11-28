# Tasks: issue-430-spike-product-mctl-mcp-app-builder-gener

All tasks are offline and stay inside `mctlhq/.github`. No network call, OAuth, MCP connection, model call or spend.

- [ ] 1. Re-verify the code trace. Re-read the cited files at current main of mctl-telegram, mctl-api, mctl-web and
  mctl-portal, update the pinned SHAs and line numbers, and keep each row's label (`code-confirmed`, `test-confirmed`,
  `reuse candidate`, `missing`). — DoD: every trace row in the report cites repo@SHA and file:line, or says `missing`.
  No row is labelled from documentation alone.
- [ ] 2. Write the synthetic fixtures in `docs/spikes/mcp-app-builder/fixtures/`: `tools.json` (`list_tasks`,
  `list_users`, a drifted variant, a no-outputSchema variant, and one write tool annotated `readOnlyHint: true`),
  `pages/` (three pages with a null assignee, a markup title, one malformed item and a cursor loop),
  `principals.json` (two principals, one revoked grant), `oracle.json`, and `libertex_schema_example.json`
  (schema-level, synthetic values, marked unverified). — DoD: all data is synthetic, and the oracle is computed by
  hand and documented in a header comment of the report.
- [ ] 3. Implement `docs/spikes/mcp-app-builder/model.py` (depends on 2): `validate_url` with an injected resolver,
  `derive_bindings`, `validate_definition`, `refresh` with a `model_calls` counter and correlated trace records, and
  `render_text`. Stdlib only, docstring marked non-normative. — DoD: `python3 -I -m unittest discover -s
  docs/spikes/mcp-app-builder/tests -v` passes, and the model imports no network module.
- [ ] 4. Write `docs/spikes/mcp-app-builder/tests/test_app_builder.py` (depends on 3), covering T1-T14. — DoD: every
  EARS criterion of requirements.md that concerns the model has at least one test.
- [ ] 5. Write the report `docs/spikes/mcp-app-builder.md` (depends on 1, 3). It covers: scope boundary, trace table,
  side-by-side semantics, A/B/C/D comparison, competitor map marked unverified, trust boundaries, fixture and blind
  pilot protocols, metric definitions, effort and cost estimates, a REVISE recommendation with next approval scope and
  stop conditions, and the product verdict left `proposed`. — DoD: the report contains no live-data claim, no
  uniqueness claim and no unverified date or price, and the Deployed state checked list is carried over.
- [ ] 6. Add `roadmap/spikes/mcp-app-builder.yaml`: lifecycle `proposed`, issue mctlhq/.github#430, outcomes
  `EXPORT_FIRST, HOSTED_OVERLAY, REUSE_EXISTING, WORKSPACE_ONLY, DEFER`, `evidence.report`,
  `execution.devloop: true`, and no `decision`. — DoD: `python3 roadmap/scripts/validate.py` (as run by CI) passes, and
  `roadmap/tests/test_validate_spike.py` still passes.
- [ ] 7. Wire CI (depends on 4). Add `docs/spikes/mcp-app-builder/**` to both path filters in
  `.github/workflows/workflow-tests.yml`, and add a step that runs the new unittest discover with `python3 -I`. — DoD:
  the workflow runs on a PR touching the spike and passes.
- [ ] 8. Add the AGENTS.md "Spikes" entry: "MCP App Builder: spike report for mctlhq/.github#430, proposed, with an
  offline stdlib reference model in `docs/spikes/mcp-app-builder/`". (Depends on 5.) — DoD: the entry follows the
  existing list format.

## Tests

- [ ] T1. Happy path: the fixture tools, the three pages and the intent "open tasks, filter by assignee" yield a definition
  whose rows, open count and per-assignee results equal `oracle.json`.
- [ ] T2. Null assignee is shown as "Unassigned" and counted. It is not dropped.
- [ ] T3. No `outputSchema` gives `rejected: no_output_schema`. No field is inferred from the sample page.
- [ ] T4. Ambiguous "open" (free-text status variant) returns `ambiguous` with candidates, and nothing is persisted.
- [ ] T5. Pagination: reaching `max_pages`, or a cursor loop, marks the result `incomplete` and is not reported as a
  complete list.
- [ ] T6. Reopen, filter and refresh perform zero model calls. Every trace record, including failed calls, carries a
  correlation id and `model_calls == 0`.
- [ ] T7. Revoked grant: refresh stops with `reauth_required` before any tool call, and no stale rows are marked current.
- [ ] T8. Schema drift (changed output-schema hash) gives `schema_drift`. The refresh is refused and nothing is
  regenerated.
- [ ] T9. Malformed item and markup title: the malformed item is rejected with a reason, the markup is escaped in
  `render_text`, and no component type outside the fixed catalog validates.
- [ ] T10. A write tool annotated `readOnlyHint: true` but absent from the read allowlist is rejected at validation.
- [ ] T11. Cross-account: principal B cannot load or refresh principal A's definition. Two sources exposing `list_tasks`
  stay distinct as (source id, tool name).
- [ ] T12. URL safety: `http://`, `127.0.0.1`, `10.0.0.5`, `169.254.169.254` and `[::1]` are refused, and a resolver
  returning a public address at check time and a private one at connect time is refused.
- [ ] T13. Pushdown filter via `assignee_id` and client-side filter give identical results on the fixture.
- [ ] T14. Libertex schema-level example: `has_more`/`offset` pagination, a nullable quote field and
  `is_market_open=false` are shown as stale or closed, never as a live quote. Synthetic values only.

## Rollback

All changes are additive documentation, an offline test suite, one SpikeDefinition and a CI step in `mctlhq/.github`.
To roll back, revert the merge commit. That removes `docs/spikes/mcp-app-builder*`, `roadmap/spikes/mcp-app-builder.yaml`,
the AGENTS.md entry and the workflow-tests lines. No service, database, flag, credential or deployment is touched, so
nothing else needs reverting.
