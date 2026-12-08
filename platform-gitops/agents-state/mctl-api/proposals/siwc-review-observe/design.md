# Design: observe-only proposal review in mctl-api

## What exists (read from origin/main snapshots, not from a live system)

- `mctl-agents-approve` grants carry `target` (`service/slug`), `artifact_hash` and `execution_id`, and no issue, text or initiator. The execution's `engine_ref` is the workflow id `dev-loop-mctlhq-<repo>-<issue>`, alone or with `#<request_id>` or `#run_<run id>` (`parseTemporalRef`).
- The approve workflow (`cwft-mctl-agents-approve.yaml`) compares `artifact_hash` with a SHA-256 over the four proposal files. `cli/mctl/internal/review` frames them the same way.
- The decide page shows ids, target, risk and expiry only, under a no-script CSP. mctl-api does not read proposal files or issues today.
- `internal/reviewstore` holds immutable requests and receipts. It has no jobs or findings text. `SubmitWorker` requires reviewer provenance with `attached_direct_service`, and the public worker route answers 501 unless `REVIEW_WORKER_INGEST_ENABLED` is true.
- The `review` run-token scope admits only `GET whoami` and `POST /review-receipts`. A run token stops resolving when its execution is terminal.

## Configuration

| Variable | Meaning | Source |
|---|---|---|
| `PROPOSAL_REVIEW_MODE` | `off` (default) or `observe`; any other value is `off` plus an error log | GitOps values |
| `PROPOSAL_REVIEW_REPOS` | explicit `mctlhq/<repo>` list, no wildcard | GitOps values |
| `PROPOSAL_REVIEW_LABEL` | marking label; empty disables the label path | GitOps values |
| `PROPOSAL_REVIEW_MODEL` | the one model slug; empty means every claim answers `503 review_unavailable` | GitOps values |
| `PROPOSAL_REVIEW_INITIATOR_PRINCIPALS` | principals whose DevLoop starts count | Vault, ExternalSecret |
| `PROPOSAL_REVIEW_INITIATOR_GITHUB_IDS` | numeric ids of accepted issue authors and label actors | Vault, ExternalSecret |
| `MCTL_REVIEW_HOST_PROVIDER`, `MCTL_REVIEW_HOST_SUBJECT` | the host machine user | Terraform-written Secret |

An automation goes on an initiator list only if nobody but the owner can make it act. A bot that files issues or starts loops on another person's request must not be listed.

## Initiator record

A start absorbed by `USE_EXISTING` is reported as `started` or `restarted_after_abandon` (comments on `startDevLoop` and `restartIfAbandoned`), so the outcome does not prove who created the run. The DevLoop start route and the roadmap wave therefore put a random server-generated value in the memo of each start, describe the returned run, and write `(workflow_id, run_id, principal_id, started_at)` only when the memo holds that value. Records are written in both modes. A failed describe or write is logged, records nothing and never changes the start response.

The planner takes the run id from the grant execution's `engine_ref` (`#run_<run id>`) and requires a record for exactly that run. A ref that pins no run is `initiator_unknown`, as are starts that bypass mctl-api (the intake poller and the mctl-agents CLI).

UNVERIFIED: that Temporal keeps the running execution's memo on an absorbed start, and that DevLoop grants normally name a `#run_` execution. Slice 1 tests the first and measures the second.

## Planner

A sweep every 60 seconds over pending `mctl-agents-approve` grants. Grant creation is not touched. It applies the eligibility rules of requirements.md and writes exactly one of:

- a queued job (unique on `approval_ref`, and on `service, slug, content_digest, issue_hash` among `queued`, `claimed` and `completed` jobs, so two replicas cannot double-queue), or
- a check record with a reason code. Final: `not_required`, `mark_without_match`, `label_actor_not_owner`, `initiator_unknown`, `initiator_not_owner`, `execution_not_open`, `issue_not_publicly_readable`, `source_mismatch`, `evidence_too_large`. Retried with backoff: `read_failed:<which>`, `proposal_digest_mismatch`, `execution_ambiguous`, `duplicate_content`.

If the content key is held by a `queued` job of an older grant, that job is closed and the new one queued. If it is held by a `claimed` or `completed` job, the reason is `duplicate_content`. A `failed`, `expired` or `closed` job does not block a later grant.

A mark per repository and issue is stored the first time the allowlist or label matches (#891: marks are sticky). It permits nothing: sending needs a current match. A marked issue with no current match is `mark_without_match`, never `not_required`.

The same sweep marks overdue claimed jobs `expired`, retries unsettled receipts, and ends the review execution and closes the review work item of every terminal job whose receipt is settled (UNVERIFIED: which work-item transition). In mode `off` it queues nothing, reads nothing outside the database and writes no receipt, but still expires overdue jobs and ends the review execution of every terminal one.

A truncated grant listing is a read error and is counted, not treated as the whole set.

Reads: mctl-gitops head through `internal/gitopshead`, files at that commit through `deployanalyze.HTTPReader` (not the per-pod checkout), the issue, its labels and all pages of its events anonymously. Anonymous GitHub rate limiting is a read error.

The evidence string and `issue_hash` are byte-identical to the S1 CLI's. `githubReader.issue` sanitizes first: a null title or body, or a pull request, is a failed read; CRLF becomes LF in the body; control and format characters, U+2028 and U+2029 are removed, except LF in the body. `encodeEvidence` then builds `{"files":{...},"issue":{"title","body"}}` with Go's default JSON escaping and absent files as `null`, and hashes the encoded issue. The size limit is also S1's: evidence plus `.status.yaml` bytes at most 256 KiB. S1 has golden vectors only for the content digest, so slice 1 adds evidence fixtures.

## Storage

Same database and idempotent-schema pattern as `reviewstore`.

- `devloop_starts`: the initiator record.
- `proposal_review_checks`: `approval_ref`, reason, updated_at.
- `proposal_review_marks`: repository, issue, first matched at.
- `proposal_review_jobs`: id `prj_<32 hex>`, grant and execution ids, workflow id, service, slug, commit, content digest, issue hash, evidence, state (`queued`, `claimed`, `completed`, `failed`, `expired`, `closed`), next claim attempt, claim time, deadline, host subject, review execution id, run-token id, outcome, criteria, findings, models, usage, failure reason, receipt status.

A terminal job never changes state. Findings and outcome are written in one statement with `completed`, so a stored verdict is never lost to a later failure. `receipt_status` is not part of the state and is filled afterwards.

## Contract for the worker

All bodies are JSON. Unknown or duplicate fields are refused. Errors use the existing `writeErrorCode` shape.

### `POST /api/v1/proposal-review/claim` (host principal)

```json
{"worker_version": "string", "consent_granted_at": "RFC3339"}
```

`consent_granted_at` is required and audited. It is the worker's own statement; the server cannot verify consent.

`200`:

```json
{
  "job_id": "prj_...",
  "job_token": "opaque",
  "deadline_at": "RFC3339",
  "model": "slug",
  "model_deadline_seconds": 300,
  "rubric": "proposal_v1",
  "service": "...", "slug": "...",
  "gitops_commit": "40 hex",
  "content_digest": "sha256:...",
  "issue_hash": "sha256:...",
  "evidence_digest": "sha256:...",
  "evidence": "exact user-message string for the model"
}
```

| Status | Code | Worker action |
|---|---|---|
| 204 | none queued | sleep |
| 400 | `review_claim_invalid` | stop |
| 401, 403 | not the host principal | stop |
| 409 | `proposal_review_off` | sleep |
| 429 | `review_concurrency_limit`, `review_daily_limit` (with `Retry-After`) | sleep |
| 503 | `review_unavailable` | sleep |

The claim takes queued jobs oldest first. Before reserving, the server re-checks mode, the grant (pending, newest, execution open), the issue hash and author, the required rule and both initiator lists. A rule that no longer holds, or 404, 410 or a redirect on the issue read, closes the job without spending a slot. Any other read failure delays that job with backoff. Either way the next job is tried, up to five per claim; 503 means a read failed and nothing could be handed out. Reservation is one transaction under an advisory lock. The claim is not idempotent: a lost response, or a failure to create the work item or token after the reservation, costs that job and one daily slot. The deadline is 420 seconds after the claim, which leaves 120 seconds around the model call.

### `POST /api/v1/proposal-review/jobs/{job_id}/findings` (job token, 64 KiB cap)

```json
{
  "evidence_digest": "sha256:...",
  "model_requested": "slug",
  "model_reported": "string, or UNMEASURED",
  "model_outcome": "PASS|CHANGES_REQUESTED|NEEDS_HUMAN|UNOBSERVABLE",
  "criteria": [{"id": "scope_bounded", "status": "met|unmet|unobserved", "reason": "..."}],
  "findings": [{"severity": "P0|P1|P2|P3", "message": "..."}],
  "usage": {"input_tokens": null, "output_tokens": null, "total_tokens": null}
}
```

All five `proposal_v1` criteria exactly once. `findings` is required and may be empty. At most 50 findings, 2000 bytes per reason or message. A null usage count is unmeasured. The server strips control and format characters and derives the outcome with the S1 rules: it can only be worse than `model_outcome`.

`201`: `{"job_id", "state": "completed", "outcome", "receipt": "recorded|not_recorded", "receipt_reason"}`.

Refusals: `403 review_job_token_mismatch`; `409 review_job_closed`, `review_job_expired`, `proposal_review_off`; `413`; `422 review_result_invalid` (also when `model_requested` or `evidence_digest` differs from the job); `503`. A job past its deadline or already terminal answers `409` while its execution is open and `401` afterwards. The grant is not re-checked: a result that arrives after the decision is stored and used by no decision.

The worker may resend the same upload after a transport error or 503 until `deadline_at`. A 503 means nothing was stored; a receipt failure is not a 503 but a `201` with `not_recorded`. That never repeats the model call. A 401 or 409 means stop: the server's state is authoritative.

### `POST /api/v1/proposal-review/jobs/{job_id}/fail` (job token)

```json
{"reason_code": "quota_exhausted|model_error|timeout|incomplete_stream|invalid_output|session_unavailable|consent_revoked|evidence_rejected|result_too_large|internal"}
```

No free text. `200`: `{"job_id", "state": "failed"}`. Same refusals as findings. A job with no answer by its deadline reads as `expired`.

## Identity and token model

- The host is a ZITADEL machine user with a JWT-profile key, provisioned like `orchestrator-devloop.tf`. The verified (provider, subject) maps to `service:mctl-review-host`; groups are dropped.
- A gate like `orchestratorDevLoopGate` admits only the claim and `GET /api/v1/whoami`, and covers `/mcp`. The mapping does not depend on the mode. While the two variables are unset the user is an ordinary OIDC caller, so confinement must not depend on an optional Secret being present: exactly one of the two set is a startup error, and a committed value `PROPOSAL_REVIEW_HOST_REQUIRED=true` makes mctl-api refuse to start without both. A rolling update then stalls and the old pods keep serving. Set that value once both variables are present and before the machine key exists: without a key no token can be issued.
- On claim mctl-api creates a separate review work item and one execution (new engine value `review`, ref = job id), so it never blocks DevLoop resume or shares lineage with the author. It mints in process a `review` run token for agent `review-worker`, TTL up to the deadline, and records its id.
- The `review` scope gains the two job routes. The handlers require the token id recorded on that job, so a `review` token minted elsewhere, even for the same execution, is refused.
- The handlers also require that the claim's host subject is still the configured one. Mode `off` or unsetting the variables therefore kills an issued token; deactivating the ZITADEL user alone does not.
- Ending the review execution revokes the token. A failed or expired job's execution is ended at once; a completed job's after its receipt is recorded or finally refused. The job routes refuse a terminal job either way.

UNVERIFIED: which tenant and agent principal the review work item and token need, and whether `review-worker` is registered.

## Receipt and the eligibility contract

The panel reads the job table. The receipt is written for the later gate and never changes what is shown.

After the job is `completed`, and while its review execution is still open, mctl-api itself seals a worker-mode request (subject: service, slug, commit, content digest; authoring facts from the grant's execution provenance; random nonce, with the sealed bytes saved on the job so a retry replays them) and a receipt for the review execution. A failed attempt is retried by the sweep from the saved bytes; it never reopens the job or changes the verdict.

Contract change, to be security reviewed before slice 3:

- A new attach path `review_claim`, set only by the claim code. `attached_direct_service` stays false.
- A new in-process method accepts a `review_claim` reviewer only for the request that its own job created. All existing independence checks still apply.
- `SubmitWorker` and the public route are unchanged and keep refusing such an execution. `REVIEW_WORKER_INGEST_ENABLED` stays unset.

This differs from #891, which has the host submit the receipt on the public route with the job token. Sealing in the server avoids opening that route, giving the host a nonce, or letting a client state an outcome that its findings contradict.

If the authoring execution has no evidence record, ingest refuses: the job shows `not_recorded: authoring_evidence_absent`. UNVERIFIED how often evidence exists for the grant's execution; measure it before relying on receipts.

## Decide-page panel

Only the post-sign-in render. Built under a 5-second budget with its own `recover`. It looks up jobs by target and re-reads the issue to compare hashes. The headline comes from the grant's own job (`approval_ref`); without one, from the grant's own check record, where only `duplicate_content` resolves to the newest `claimed` or `completed` job with the same target, digest and issue hash; without either, `Stale` if a completed review of another digest exists, else `Not checked yet`. Another grant's job never replaces this grant's reason. The newest completed review that the headline does not come from is listed under it as not current. It shows: headline, reason, findings by severity, criteria, reviewed digest, reported model, review time, and "Advisory. It does not change Approve or Reject. Claims about repository code were not verified." Text goes through `html/template` and the existing hidden-character marking. The CSP does not change. The page does not refresh; a later result needs the link opened again.

The state shown at render is kept in the decide challenge, and the decide audit entry gains `review_mode`, `review_state` and `review_job_id` from it; the confirm path reads nothing about reviews. This gives the owner-labelled observe data and does not constrain how `enforce` records decisions.

## For the later enforce decision

Not built here: override and clearance records, mode on each decision record, the other approve paths, grant spending. Open items it must close: any holder of `evidence:write` can register a newer review request for the same binding; the #986 producer is a second producer for it (record in #1177); incident proposals never reach a grant.

## Risks

- GitHub does not show anonymously who last edited an issue body. Someone with edit rights on a listed repository can change what is sent for an owner-authored issue. Comments are never sent, but they may have shaped the proposal text.
- A `PASS` is a model's opinion about text. Proposal text can try to steer it.
- The Plus five-hour limit is shared across all the owner's apps, so reviews compete with their own use.
- Many loops may read `initiator_unknown` if they mostly start outside mctl-api. Slice 1 measures this.
- A client holding the owner's token can start a loop that counts as the owner's.
- Anonymous GitHub limits are shared per egress address.
