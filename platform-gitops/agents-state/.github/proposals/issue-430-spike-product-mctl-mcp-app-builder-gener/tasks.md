# Tasks: issue-430-spike-product-mctl-mcp-app-builder-gener

Every task below runs offline and stays inside `mctlhq/.github`. None of them makes a network call, starts an OAuth flow,
opens an MCP connection, calls a model or spends money.

Executing the browser fixture is a separate, future piece of work. It needs its own owner GO and its own model budget.
Task 6 specifies that work but does not perform it.

- [ ] 1. Re-verify the code trace (rows 1-21 in design.md).
  - Re-read the cited files at current main of mctl-telegram (pinned `844e1de`), mctl-api (`2ac976a`), mctl-web
    (`57738cb`) and mctl-portal.
  - Refresh the SHAs and line numbers.
  - Keep one label per row.
  - Re-run `mctl_get_service_config(labs, mctl-telegram)` and record the result under "Deployed state checked".

  DoD:
  - Every row cites repo@SHA:file:line, or says `missing`.
  - No row is labelled from documentation alone.
  - Unobserved facts are listed as unobserved.
- [ ] 2. Write the synthetic fixtures in `docs/spikes/mcp-app-builder/fixtures/`:
  - `tools.json`: `list_tasks` with `priority` and no due date, `list_users`, a drifted variant, a no-outputSchema
    variant, and a write tool annotated `readOnlyHint: true`.
  - `pages/`: pages with a null assignee, a markup title, a malformed item and a cursor loop.
  - `pages_after_change/`: the scripted next-day source change.
  - `principals.json`: accounts A and B, with one revoked grant.
  - `oracle.json`: open count, rows, per-assignee and per-priority results, before and after the change.
  - `recorded/create_v1.json` and `recorded/edit_v2.json`: hand-written candidates in the recorded-output format, labelled
    `synthetic_not_model_output`. `edit_v2` includes the declined due-date sort.
  - `libertex_schema_example.json`: the four tools, with synthetic values and the three case oracles. Marked unverified.

  DoD:
  - All data is synthetic.
  - The oracle derivation is documented in the report.
- [ ] 3. Implement `docs/spikes/mcp-app-builder/model.py` (depends on 2):
  - `validate_url`, taking an injected resolver.
  - `derive_bindings`, the deterministic baseline (variant D). It returns a definition, `ambiguous` or `rejected`.
  - `validate_definition`. It enforces the allowlist, the declared schemas only, the strict `no_output_schema` default,
    the fixed component catalog, the path and filter grammar, and the formula catalog.
  - `check_revision_invariants`. It compares owner, source, grant, allowlist and schema hashes.
  - `Store`, with `create`, `apply(candidate, expected_version)`, `cancel`, `restore` and an append-only history.
  - `refresh`, with a fixture transport, per-operation trace records (correlation id, version, `builder_model_calls`),
    grant revalidation, drift detection and freshness and truncation flags.
  - `render_text`, which escapes all output.

  The model uses the stdlib only, and its docstring says it is non-normative.

  DoD:
  - `python3 -I -m unittest discover -s docs/spikes/mcp-app-builder/tests -v` passes.
  - No network module is imported.
  - The runtime has no branch on a tool name or a source name.
- [ ] 4. Write `docs/spikes/mcp-app-builder/tests/test_app_builder.py`, covering T1-T22 (depends on 3).

  DoD: every model-related EARS criterion in requirements.md has at least one test.
- [ ] 5. Write the report `docs/spikes/mcp-app-builder.md` (depends on 1 and 3). It contains:
  - the authorization boundary;
  - the trace table;
  - the tasks semantics shown side by side;
  - the outputSchema strict default, and the user-confirmed sample mode assessment with its DEFER reason and re-entry
    criterion;
  - the three Libertex cases, each with its persisted bindings;
  - the Edit with AI and revision model;
  - the A/B/C/D comparison, placed after the semantics;
  - a competitor map, with every entry marked unverified;
  - trust boundaries;
  - the blind pilot protocol;
  - the metric definitions, including Edit Success;
  - the two separate estimates (fixture 28-42 and pilot 24-38 engineer-days), with dependencies and caps;
  - the recommendation: GO for the controlled fixture only, gated on its three entry conditions;
  - the product verdict, left `proposed` with no leading option.

  DoD:
  - No live-data claim, uniqueness claim, unverified date or price, or claim based on an HTTP error.
  - The old 8-12 and 15-25 figures are absent.
- [ ] 6. Write the fixture runbook section of the report (depends on 5). It covers:
  - the host: mctl-telegram `internal/appbuilder`, `internal/web/appbuilder.go`, `cmd/tasks-fixture`, the flag
    `APP_BUILDER_FIXTURE_ENABLED`, and a non-production deployment only;
  - the owner, and the decisions needed from #416, #393 and #1048;
  - the reused seams, cited by file:line;
  - the fixture server and its test issuer;
  - the 18-step flow, including Edit with AI, the two-tab conflict, Cancel, the fresh login next day, the new filter, the
    scripted source change, revoke, drift and the cross-account read;
  - the model caps: 4000 output tokens per call, 2 calls per attempt, 40 calls per run, and a 20 USD hard cap, with
    unknown cost counted as reaching the cap;
  - how recorded outputs are handled;
  - the trace and usage-ledger join;
  - the stop conditions.

  DoD:
  - A future implementer could build the fixture without re-deciding scope.
  - Every step names the observable evidence it produces.
- [ ] 7. Add `roadmap/spikes/mcp-app-builder.yaml`. It has lifecycle `proposed`, issue mctlhq/.github#430, the outcomes
  `EXPORT_FIRST, HOSTED_OVERLAY, REUSE_EXISTING, WORKSPACE_ONLY, DEFER`, `evidence.report`, and no `decision` block.

  DoD: `python3 roadmap/scripts/validate.py` and `roadmap/tests/test_validate_spike.py` pass.
- [ ] 8. Wire CI (depends on 4). Add `docs/spikes/mcp-app-builder/**` to both path filters in
  `.github/workflows/workflow-tests.yml`, and add a `python3 -I` unittest step for it.

  DoD: the workflow runs and passes on a PR that touches the spike.
- [ ] 9. Add an entry to the AGENTS.md "Spikes" list (depends on 5): "MCP App Builder: spike report and functional web
  fixture plan for mctlhq/.github#430, proposed, with an offline stdlib reference model in `docs/spikes/mcp-app-builder/`".

  DoD: the entry matches the existing list format.

## Tests

- [ ] T1. Happy path. The baseline definition and `recorded/create_v1.json` each produce rows, an open count and
  per-assignee results equal to `oracle.json`.
- [ ] T2. A null assignee is shown as "Unassigned" and counted, not dropped.
- [ ] T3. A tool with no `outputSchema` gives `rejected: no_output_schema` by default. No field is inferred from the
  sample, a description or an annotation.
- [ ] T4. An ambiguous "open" (the free-text status variant) gives `ambiguous` with candidates, and nothing is persisted.
- [ ] T5. Pagination: reaching `max_pages`, or hitting a cursor loop, gives `incomplete`.
- [ ] T6. Reopen, filter, sort, paginate and refresh each make zero Builder model calls. Every trace record, failures
  included, carries a correlation id, the version and `builder_model_calls == 0`.
- [ ] T7. With a revoked grant, refresh returns `reauth_required` before any tool call, and no stale rows are marked
  current.
- [ ] T8. Schema drift: a changed output-schema hash gives `schema_drift`. The refresh is refused and nothing is
  regenerated.
- [ ] T9. A malformed item is rejected with a reason. A markup title is escaped. A component outside the catalog is
  refused, as is any HTML or script candidate.
- [ ] T10. A write tool annotated `readOnlyHint: true` but missing from the allowlist is rejected.
- [ ] T11. Cross-account: account B cannot load, edit, apply, restore or refresh account A's app. Two sources that both
  expose `list_tasks` stay distinct.
- [ ] T12. URL safety: `http://`, `127.0.0.1`, `10.0.0.5`, `169.254.169.254`, `[::1]` and a public-then-private
  resolution are all refused.
- [ ] T13. Filtering through the `assignee_id` pushdown and filtering on the client give identical results.
- [ ] T14. Edit: `recorded/edit_v2.json` adds a priority filter. Its `declined` list contains the due-date sort and its
  reason. The preview rows match the oracle.
- [ ] T15. Cancel: after a candidate is cancelled, the current version number and the body sha256 are unchanged.
- [ ] T16. Apply and conflict. Two candidates are built from v1. The first apply gives v2. The second gives
  `version_conflict`, and the history is exactly [v1, v2].
- [ ] T17. Scope invariant: a candidate that adds a tool, source or grant gets `scope_change_refused`.
- [ ] T18. Restore v1 appends v3, whose body equals v1, with zero model calls.
- [ ] T19. Next-day run. Open a new session for account A, reopen v2, apply the priority filter, switch to
  `pages_after_change` and refresh. The result equals the after-change oracle with zero Builder model calls.
- [ ] T20. Libertex quotes: a percent-change request is declined, and the column is omitted. A `pct_change` binding is
  accepted only when it has an explicit reference binding, a period and a reference timestamp.
- [ ] T21. Libertex history: range 2026-01-01..2026-06-30 with `M1` gives 6 rows. With `limit` 3 it gives 3 rows and
  `truncated`. An `m1` or unknown interval is refused against the declared enum. "One month of data" binds the range, not
  `M1`.
- [ ] T22. Libertex refresh. The source timestamp and the fetch time are shown separately. `is_market_open=false` shows
  "Market closed". Data past the threshold shows "Stale". An unchanged body shows "No change". A truncated calendar gives
  `incomplete`. Null values stay null. The runtime code has no branch on a tool or source name.

## Rollback

Every change in this proposal is additive in `mctlhq/.github`: documentation, an offline test suite, one SpikeDefinition
and a CI step. To roll back, revert the merge commit. That removes `docs/spikes/mcp-app-builder*`,
`roadmap/spikes/mcp-app-builder.yaml`, the AGENTS.md entry and the `workflow-tests.yml` lines.

No service, database, flag, credential or deployment is touched, so nothing else needs reverting. The future fixture
execution, if it is approved separately, has its own rollback: turn off `APP_BUILDER_FIXTURE_ENABLED` and drop the three
fixture tables.
