# Make hotfix agent registry publication explicit and verifiable

## Context

DevLoopWorkflow pins each agent step to the image the agent registry resolves
(`orchestrator/temporal/activities/registry.py::resolve_agent_release`; the ref
is passed as `agent_image` in `dev_loop.py`), and that overrides the CWFT
default. The only automated writer of the registry is the "Refresh agent
registry" step of `.github/workflows/release-please.yml`, gated on
`release_created`. While `.github/release/hold.json` says `hold: true`,
release-please cuts nothing, so a hand-cut hotfix tag never reaches that step.
Hotfix 1.117.5 was deployed to workers and CWFTs while
`resolve(issue-investigator, production)` still returned 1.117.0 (issue record).

The full goal is a reviewed hotfix publication path with separate publish and
owner-approved promotion, plus verification of deployed image, published
version, active binding and the image a new DevLoop really ran. The read and
approval parts need prerequisites that do not exist: the publisher principal
cannot read the registry at all. This proposal approves **slice 1 only**.

## Slice 1 in one sentence

The release path leaves a durable publication record on the GitHub Release it
published, and a scheduled read-only check on `main` turns red for any newer
tag that has no such record, so a hotfix tag that skipped the registry no longer
looks like a successful release.

A publication record means "the publisher's POSTs were accepted". It never
means that the version is active or that anything runs it.

## User stories

- AS a release owner I WANT a red signal for a tag whose registry publication nobody recorded SO THAT a hand-cut hotfix cannot pass as released.
- AS an operator I WANT the output to say what was not verified (existing rows, effective resolve, running image) SO THAT I do not read it as proof of activation.
- AS an auditor I WANT each release-path promotion to carry the tag, SHA, actor and run in the registry's promotion reason SO THAT a promotion can be traced.

## Acceptance criteria (EARS), slice 1

Publisher tool (`tools/publish_agent_release.py`)

- R1. WHEN the environment variable `REGISTRY_RECEIPT_PATH` is set AND the run is not a dry run AND has no `--agent` filter AND would exit 0, THE SYSTEM SHALL write a JSON record with `schema`, `tag`, `git_sha`, `environment`, `run_url`, `actor`, `resolve_verified: false` and, per agent of the tag, `state`, `row` and `prompt_hash`. In every other case it SHALL write no record.
- R2. WHEN a version publish returns HTTP 409, THE SYSTEM SHALL record `row: preexisting_unverified`, SHALL say in the log and job summary that the existing row was not compared, and SHALL otherwise behave as today.
- R3. IF the record cannot be written THEN THE SYSTEM SHALL warn and SHALL keep the exit code it would have had.
- R4. WHEN the tool sends a promotion THE SYSTEM SHALL include a `reason` naming the tag, SHA, actor and run URL, with `unknown` for any value it does not have.
- R5. THE SYSTEM SHALL NOT print the publisher token, or any `Bearer` value, in error details, annotations, the job summary or the record. WHEN the release workflow obtains the OIDC JWT or the Vault token THE SYSTEM SHALL mask it immediately.
- R6. THE SYSTEM SHALL state in the job summary that effective resolve and running images were not verified.

Release workflow

- R7. WHEN "Refresh agent registry" succeeds for a created release THE SYSTEM SHALL upload the record as the release asset `agent-registry-receipt.json`. IF the record is absent (for example the tag's tool predates it) or the upload fails THEN THE SYSTEM SHALL warn and SHALL NOT fail the release job. HOLD handling and the existing step gating SHALL be unchanged.

Publication check (`tools/check_registry_receipts.py`)

- R8. THE SYSTEM SHALL check every `X.Y.Z` tag numerically greater than the reviewed floor in `.github/release/registry-ack.json`, and every other tag whose name starts with a digit unless its leading `X.Y.Z` prefix is numerically lower than the floor (a name without such a prefix is always checked), and report one verdict per tag: `reported`, `acknowledged`, `pending`, `no_record`, `row_unverified`, `record_mismatch`, `unrecognised_tag` or `unobserved`.
- R9. A tag SHALL be `reported` only if its release carries the asset, uploaded by `github-actions[bot]`, whose `tag`, `git_sha` (the tag's current commit), `environment` and agent set (the manifests in the tag's tree) all match, with every agent `row: created` and `state` either `promoted` or `refused_unbound` (a deliberate `UNBOUND_AGENTS` entry, printed as such).
- R10. IF a complete release listing shows no release or no asset for the tag THEN the verdict SHALL be `no_record`. A GitHub Release alone SHALL NOT count as evidence. The one exception: a release authored by `mctl-agents[bot]`, published less than 60 minutes ago, without the asset is `pending`.
- R11. WHEN a reviewed ack entry matches both the tag and its current commit SHA and has a non-empty `reason` and `approved_by`, THE SYSTEM SHALL report `acknowledged`. Acknowledgement SHALL change nothing in the registry.
- R12. IF the release listing (any page), an asset download, a git read or the ack file fails or is malformed, or the floor tag is not present locally, THEN THE SYSTEM SHALL report `unobserved` and exit 2, never `reported` and never `no_record`. Otherwise it SHALL exit 1 if any tag is red and 0 if none is.
- R13. THE check SHALL run on a schedule and on manual dispatch, only on `main`, with `contents: read`, no OIDC token, no Vault access and no mctl-api call, and SHALL notify on failure or cancellation.

Documentation

- R14. A runbook SHALL explain why hotfix tags skipped the registry, the authority and failure modes of the current paths, how to resolve each verdict, rollback, and a release checklist that lists deployed image, published version, active binding and executed DevLoop image as four separate facts.

## Acceptance matrix (issue and research brief)

| Item | Status |
|---|---|
| A1 document source-pinned path, authority, failure modes, why tags skipped | slice 1 (R14, T12) |
| A2 immutable publication of exact tag/SHA/manifest/prompt hash | slice 1 records them for the release path (T1); verification against the stored row deferred to S2 |
| A2 image digest provenance | deferred to S3 |
| A2 idempotent retry and fail-closed mismatch | slice 1: a 409 is never counted as verified (T2, T8); row comparison deferred to S2 |
| A2 no secrets in logs | slice 1 (T4, T6) |
| A3 auditable actor | slice 1, release path only (T3); approver deferred to S3 |
| A3 scoped promotion, explicit authorization, least privilege, no approval bypass | deferred to S3; slice 1 adds no promotion path or credential (T11) |
| A3 rollback to exact prior version/binding | deferred to S3 |
| A4 dry run, single-agent hotfix, unapproved promotion | deferred to S3 |
| A4 deliberate older pins | deferred to S2; slice 1 reads no pins and changes none |
| A4 duplicate/retry | slice 1 (T2, T8) |
| A4 partial failure | slice 1: no record (T1, T7); per-agent hotfix behaviour deferred to S3 |
| A4 HOLD | slice 1: unchanged, existing `tests/test_release_hold.py`; hotfix HOLD rule deferred to S3 |
| A4 verify effective resolve | deferred to S2 |
| A4 verify actual new DevLoop image separately from CWFT readiness | deferred to S2 |
| A5 runbook and checklist | slice 1 (T12) |
| A5 no false green when the intended registry update is missing | slice 1 for a tag with no publication record (T7, T13); a stale resolve behind an existing record deferred to S2 |
| Brief: pinned SHA, contracts, sibling and in-flight rules, incidents | design.md "Basis and dependencies", "Incident matrix" |
| Brief: "could not observe" distinct, red and green | slice 1 (T7, T9) |

## Out of scope

Any dispatch, registry write by a human or agent, promotion, deployment or HOLD
change as part of this work. v1alpha2 ReleaseBinding writes. Image builds.
mctl-gitops rollout and `release-gates.yaml`. DevLoop workflow code.

## Open owner decisions

Listed with defaults in design.md.
