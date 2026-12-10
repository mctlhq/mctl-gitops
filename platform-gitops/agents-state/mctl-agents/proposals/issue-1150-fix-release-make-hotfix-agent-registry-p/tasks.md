# Tasks: issue-1150-fix-release-make-hotfix-agent-registry-p

Basis: mctl-agents `cbecc0678ff55f86e5baf3c9846967cebcdb2e49`; ADR 007.
Dependencies: #1151 none in code, #1153 none in code. #990 edits the same
publisher tool and release workflow; rebase if it lands first. Re-read both on
current main.

Scope: slice 1 only. Do not add registry reads, GETs, credentials, Vault roles,
publish or promote modes, or HOLD changes, and do not edit `hold.json`,
`check_hold.py` or workflow code under `orchestrator/`.

PR linkage: the implementation PR must use `Refs mctlhq/mctl-agents#1150`, never
`Closes`; the issue stays open for the follow-up slices. Today the implementer
chooses the keyword itself (`run_implementer.py` `_issue_reference_line`), so
the operator must verify `closingIssuesReferences` is empty before merge.

- [ ] 1. In `tools/publish_agent_release.py` add the defaulted `Outcome.row` field, mark a 409 as `preexisting_unverified` ("existing row not compared"), write the publication record to `REGISTRY_RECEIPT_PATH` under R1-R3 (unbound quiet refusals as `refused_unbound`), and add the "resolve and running images not verified" summary line. Tests T1, T2.
- [ ] 2. In the same tool send `reason` on promotion and add `_redact()` for every error detail. Change `tests/test_promotion_requires_binding.py::test_a_matching_binding_is_promoted`: assert `version` and `environment` exactly, the payload key set exactly `{version, environment, reason}` and a non-empty `reason`; change no other assertion in that file. (depends on 1) Tests T3, T4.
- [ ] 3. In `.github/workflows/release-please.yml` mask the JWT and Vault token, set `REGISTRY_RECEIPT_PATH` on "Refresh agent registry", and add the upload step after it (design section 2). Keep the job layout. Tests T5, T6.
- [ ] 4. Add `tools/check_registry_receipts.py` and `.github/release/registry-ack.json` (`floor` `1.117.5`, empty `acknowledged`). (depends on 1) Tests T7-T10, T13.
- [ ] 5. Add `.github/workflows/agent-registry-publication.yml` (design section 3). (depends on 4) Test T11.
- [ ] 6. Write `docs/runbooks/agent-registry-publication.md` (R14, every verdict, "What slice 1 does not detect", the 1.118.0 note) and link it from `docs/runbooks/agent-yaml-binding-repin.md`. (depends on 4, 5) Check T12.

## Tests

Each test must fail when its guard is removed.

- T1. A full successful run writes a record with every field and agent. No record for: dry run, `--agent`, one failed or refused bound agent, unset variable. An unwritable path keeps exit 0 and warns.
- T2. The summary states that resolve and running images were not verified. A 409 yields `preexisting_unverified` and the "not compared" text, still promotes and exits 0; a 201 yields `created`. A 409 on an unbound agent also yields `preexisting_unverified`. An unbound refusal yields `refused_unbound`.
- T3. The promotion payload `reason` holds tag, SHA, actor and run URL; missing environment values read `unknown`.
- T4. Error bodies and exceptions echoing the token or a `Bearer` value leave neither in stdout, stderr, annotations or summary.
- T5. The upload step script run with a fake `gh`: uploads when the file exists; exits 0 with a warning and no upload when it does not (older tool at the tag). Structure: gated on `release_created`, directly after the refresh step, `continue-on-error`, same variable value in both steps, and the tool is passed no new flag.
- T6. The refresh step script run with fake `curl` and `uv` emits `::add-mask::` for the JWT, Vault token and publisher token.
- T7. `reported` (green; the record is the one the real writer produced in the T1
  run, and an unknown `schema` or a missing field is `record_mismatch`). The asset
  request sends `Accept: application/octet-stream` and the token is not forwarded
  on redirect. Each red mutation: no release, release without asset, wrong uploader, moved tag SHA, missing agent, non-promoted agent, wrong environment, unrecognised tag name (`1.117.6-rc1` and a name without an `X.Y.Z` prefix are red; `1.0.0-rc1` below the floor is skipped).
- T8. A record with `preexisting_unverified` is `row_unverified`, exit 1.
- T9. Exit 2 `unobserved` for: first-page error, later-page error after good pages, non-list body, asset download error, malformed asset JSON, git failure, empty manifest list, malformed ack file, missing floor tag. A complete empty listing is `no_record`, exit 1. `unobserved` plus a red tag exits 2 and prints both.
- T10. Ack with matching tag and SHA is `acknowledged`; wrong SHA or empty `reason`/`approved_by` is not. `pending` only for a bot-authored release under 60 minutes; red when older or human-authored. Floor comparison is numeric (`1.117.10` above floor `1.117.5`).
- T11. Workflow structure: triggers are exactly schedule and `workflow_dispatch`; permissions exactly `contents: read`; main-only guard; full clone; no `id-token`, Vault, `MCTL_TOKEN` or mctl-api reference; notify on failure or cancellation.
- T12. Review check: the runbook covers R14, including the four-fact checklist.
- T13. Incident replay: floor `1.117.4`, tag `1.117.5` with a human-authored release and no asset is `no_record`, exit 1.

Existing tests that must pass unmodified (none is expected to break):
`tests/test_release_hold.py`, `tests/test_publish_agent_release.py`,
`tests/test_check_binding_hash.py`,
`tests/test_check_agent_bindings.py`, `tests/test_authoring_canary.py`. The one
expected break is the payload assertion named in task 2; the `_Registry` fake in
`tests/test_promotion_requires_binding.py` needs no change because no read is added.

## Rollback

Revert the PR. The release path returns to today's behaviour and the scheduled
check disappears. Uploaded assets and registry rows are unaffected.
