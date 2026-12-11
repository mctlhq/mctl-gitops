# Tasks: observe-only proposal review

Each slice needs its own owner GO. Every safety test is shown failing with its defect restored. Tests use fake credentials, a fake GitHub and no OpenAI call.

## Slice 1: eligibility and panel; nothing leaves the platform

Useful alone: the decide page says whether each proposal could be reviewed and why not.

- [ ] The owner approves slice 1 separately.
- [ ] In `cli/mctl`, add golden fixtures from raw issue JSON and proposal files to the exact evidence string and `issue_hash` (CRLF, tab, bidi, HTML characters, an absent file, both sides of the size limit). Copy them into mctl-api.
- [ ] Add configuration, storage, initiator records, the planner and the panel. Default `off`.
- [ ] Tests, with the defect that must turn each red:
  - Off mode renders today's page, queues nothing and reads nothing outside the database (render the panel unconditionally).
  - A grant refused as `initiator_unknown` shows that reason even when an older grant for the same digest has a failed or completed job (select the job by digest first).
  - Approve and reject give identical status, grant state and signal with the panel ready, not ready, erroring, timing out and panicking (remove the `recover`; let the panel result gate the form).
  - Another author, an unlisted starter, a missing start record and a ref that pins no run queue nothing (default an unknown initiator to allowed).
  - A leftover grant of an earlier run, after a listed principal started a newer one, queues nothing (check the latest run); so does a grant of a finished execution.
  - A start absorbed into another caller's run writes no record (record on the reported outcome).
  - A review label last added by an unlisted actor queues nothing (check only that the label is present).
  - A marked issue whose label was removed reads `mark_without_match` (drop the mark).
  - Empty initiator lists queue nothing (treat empty as any).
  - An unreadable issue, labels, label events (any page), file listing, file, head or grant list is a read error (map each to absence).
  - A non-public issue queues nothing even when listed (read it with a token).
  - A digest that differs from the artifact hash, a mismatched `source` and oversized evidence queue nothing (skip the comparison; truncate).
  - After an issue edit or a newly added label, repeated sweeps queue no second job for the grant (drop the per-grant unique key).
  - Two concurrent planners queue one job.
  - A new grant for the same content queues after a failed or expired job, replaces an older grant's queued job, and reads `duplicate_content` beside a claimed or completed one (key all non-closed jobs).
  - The content digest matches the S1 vectors; the evidence string, issue hash and size limit match the fixtures (skip sanitizing).
  - Every row of the display table, including precedence: a failed issue read over a stored `PASS` is "Could not check" (compare hashes only when the read succeeds and default to equal). Include a queued job for a new digest beside an old review.
  - Finding text with markup and bidi characters is escaped and marked; CSP unchanged.
  - The decide audit carries the rendered state and confirm performs no review read.
- [ ] Release, then in GitOps add the Vault-backed lists and the allowlist, and set `observe`. A chart default for any of these keys must not override `envFrom` (render first).
- [ ] Record for a week how many grants are queueable and the count per reason.

## Slice 2: host principal and the three routes; first real verdict

- [ ] mctl-api: principal, gate, claim, findings, fail, review work item, job token.
- [ ] mctl-gitops: machine user in `zitadel-iac` and its Secret, with no identifiers in git. Variables set before the key is issued.
- [ ] Tests:
  - The host is refused on every other route and on `/mcp` (remove the gate).
  - A token for another job, a `review` token minted by the service for the same execution, an expired job and a terminal job are refused (drop the token-id check).
  - After the host variables are unset or the mode is `off`, an already issued job token is refused (check only the token).
  - Startup fails with exactly one host variable set, and with `PROPOSAL_REVIEW_HOST_REQUIRED=true` and none (fall back to an ordinary caller).
  - Two parallel claims give one job; the fourth claim in 24 hours is refused, including after failures (count completed jobs only; reserve outside the lock).
  - A failed or expired job is never offered again.
  - A superseded or decided grant, a changed issue, or a repository, label or initiator withdrawn after queueing is not handed out.
  - An oldest job whose issue is gone, or unreadable, does not stop the next one being claimed (answer 503 on the first failure).
  - With mode `off` a still valid host token cannot claim.
  - An expired job's execution is ended and its work item closed, also after the mode was switched to `off` (skip the whole sweep in `off`).
  - `PASS` with a P2, an unmet or an unobserved criterion is downgraded; a worse `model_outcome` is kept (trust the model outcome).
  - Missing or duplicate criteria, absent `findings`, another model and another evidence digest are refused.
  - Findings never reach logs, audit parameters or GitHub.
- [ ] The owner approves a separate observe change for the first claim. The worker proposal implements the contract. The owner re-checks the policy basis and who can edit issues in listed repositories, gives consent on the host, and one real review is observed end to end.

## Slice 3: receipts

- [ ] Security review of the `review_claim` eligibility change, documented in `docs/review-receipts.md`.
- [ ] Seal and ingest after findings.
- [ ] Tests: a `review_claim` execution is refused on the public route and for any other request (add it to the `SubmitWorker` condition); a retry replays the same request bytes (generate a new nonce); absent evidence gives `not_recorded`, never a recorded receipt, and leaves the panel unchanged; a receipt write that fails leaves the job `completed` with its verdict shown and is retried (write findings only after the receipt).
- [ ] After three or more owner-labelled observe reviews, write the findings on mctlhq/mctl-agents#891. `enforce` is a separate proposal.

## Rollback

1. Set `PROPOSAL_REVIEW_MODE=off`. No planning, claims or uploads; issued job tokens are refused; the decide page is as before.
2. To remove the host: delete the machine key, remove its `subject_audiences` entry and restart mctl-api, and only then remove `PROPOSAL_REVIEW_HOST_REQUIRED` and unset the host variables (worker design.md, "Kill switches", item 4). Unsetting them first makes an issued access token an ordinary caller.
3. Revert the mctl-api release if needed, after step 2 if the host identity exists: an older release does not confine it. The new tables are additive and unused by anything else; deleting their rows is safe. Receipts already written stay and are read by nothing that decides.

Approve and reject never depend on any of this, so rollback does not affect pending DevLoops.
