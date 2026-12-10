# Design: SIWC review worker

## What exists (read from the origin/main snapshot, not from a live system)

- `cli/mctl/internal/review` builds the evidence from anonymous reads (`proposal`, `issue`, `encodeEvidence`), holds the rubric text and parses the verdict strictly. Its exported entry point, `Run`, always reads GitHub itself.
- `internal/auth/openai_responses.go` makes one non-replayable request without tools. Quota, timeout and stream failures are distinct only as message text.
- `usableOpenAISession` refreshes under a file lock and does not retry. After a failed exchange or a failed Keychain save the old refresh token stays stored, so a later command presents it again.
- The Keychain code needs `darwin && cgo` and uses the default keychain through the legacy generic-password API.
- `.github/workflows/cli-mctl.yml` builds, vets and scans on Linux. It runs no `go test` and never compiles the Keychain file.
- The `Makefile` sets the version on `.../tools/mctl/cmd.version`, but the module path is `.../cli/mctl`.
- `helm-charts/zitadel-iac/iac/orchestrator-devloop.tf` is the precedent for a machine user with a self-generated key. Its Job refuses any delete or replace whose address is not in `ALLOWED_DELETES`.

## Machine identity and key delivery

`iac/review-host.tf`: `zitadel_machine_user` `review_host` (`with_secret = false`, JWT access tokens, no grant or role) and, in a later change, `zitadel_machine_key` with an expiry of at most one year.

Also needed, following the orchestrator:

- a `subject_audiences` entry for this subject in `mctl-api.tf`, because such a token carries only the project id in `aud`;
- Secret `mctl-api/mctl-api-review-host` with `MCTL_REVIEW_HOST_PROVIDER` and `_SUBJECT`, plus ConfigMap `mctl-api-review-host-ids` (user id, key id, scope, token endpoint, key expiry);
- `PROPOSAL_REVIEW_HOST_REQUIRED=true` in the mctl-api values, set once the Secret holds both variables and always before the machine key is added;
- the empty Argo manifests with a name-scoped Role, `ignoreDifferences`, `envFromOptionalSecrets`, and a `ROLLOUT_MARKER` bump after the Job has written them.

No secret is delivered to the host. The RSA key pair is generated on it, by the worker account with `review-worker keygen`, into a mode 0600 file; only the public half goes into the pull request. The operator copies the ids from the ConfigMap into the host configuration.

Order: mctl-api release with the host principal; user, Secret and audience entry (no key); restart mctl-api; only then the key. Until mctl-api maps the subject it is an ordinary signed-in caller.

The worker signs an RS256 assertion (`iss` = `sub` = user id, `aud` = the issuer, `kid`, short lifetime) and exchanges it by JWT-bearer grant, as in `docs/runbooks/zitadel.md`. The access token is kept in memory only. The issuer and API origin are fixed in the binary, and redirects are refused.

## Command

```
mctl openai review-worker keygen    # new key, refuses to overwrite, prints the public half
mctl openai review-worker check     # machine token, whoami and one refused read; claims nothing
mctl openai review-worker enable    # consent
mctl openai review-worker disable   # revoke consent
mctl openai review-worker status    # consent, session, pause, halt, last run; claims nothing
mctl openai review-worker run       # at most one job, then exit
```

There is no loop; launchd provides the schedule.

### Consent

`enable` requires a terminal and a typed confirmation. It shows what is sent (public proposal files and public issue title and body), that requests then run unattended on the owner's plan, that the plan's five-hour limit is shared with all the owner's apps, and the two policy texts with their date. It records: consent text version, `granted_at`, expiry (90 days), the OpenAI subject of the saved session, and the numeric GitHub ids of accepted issue authors. The record is a mode 0600 file in the worker account. `disable` removes it. `mctl auth openai logout` removes it too. During a model request `run` re-reads the record every 2 seconds and cancels the request when it is no longer current.

### One run

1. Stop if consent is not current, or a halt or pause marker is active.
2. Obtain a usable SIWC session, refreshing if due. On failure claim nothing, so no daily slot is spent.
3. Obtain the machine token, then `POST /api/v1/proposal-review/claim` once, with `worker_version` and `consent_granted_at`. The request is not replayable.
4. Check the job: `rubric` is `proposal_v1`, `evidence` is at most 256 KiB and matches `evidence_digest`.
5. Require by anonymous compare that `gitops_commit` is an ancestor of mctl-gitops `main` (the S1 reader takes a given commit unchecked). Rebuild the evidence at that commit with the S1 reader; require an identical string, `content_digest`, `issue_hash` and an accepted author. A mismatch is `evidence_rejected`; a failed read is `internal`.
6. Re-check consent, then make the one model request with the job's `model` and the smaller of 300 s and `model_deadline_seconds`.
7. Parse with the S1 parser. Upload `model_outcome` as the model stated it, all five criteria, findings, models and usage. The server derives the outcome. A result over the contract's limits (50 findings, 2000 bytes per text, 64 KiB) is `result_too_large`, never truncated.
8. After a transport error or 503 resend the same bytes until `deadline_at`. The model is not called again.

`internal/review` gains exported functions for steps 5 and 7 (rebuild, with the issue author id; evaluate a given evidence string), shared with `Run` so there is one prompt and one parser. The request code returns typed errors. A hard process deadline of 10 minutes ends a hung run, including a blocked Keychain call. Nothing about a job is written to disk apart from its id, times and result code.

## Refresh-token reuse protection

Add a `refresh_attempted` field to the Keychain session record. Under the existing lock: save the record with the field set, and only if that save succeeded call the token endpoint. A successful rotation saves the new session without it. A session that carries it is unusable: no refresh, no inference, "sign out and sign in again". This covers a lost response, a crash and a failed save of the replacement. The refresh request also sets `GetBody = nil`, as the inference request does, so the HTTP client cannot resend it (`openAIJSON` leaves it replayable today). Logout still sends the token to the revocation endpoint, which is not a refresh. An older binary would drop the field, so sign out before downgrading.

## Dedicated account and LaunchAgent

- A standard (non-admin) OS account used for nothing else. Precondition: no other person controls the host, and no other agent account on it has administrator rights or passwordless sudo. If that cannot be established, do not schedule: the isolation of the session and of verdicts depends on it.
- The binary is built from a fresh clone of a reviewed commit, under the dedicated account or an administrator, with a root-owned or checksum-verified toolchain and a private module and build cache, so no agent account can write any input. It is installed root-owned and its hash recorded. Updates are manual.
- A LaunchAgent in that account's own domain runs `review-worker run` every 120 seconds. The browser sign-in is done once inside that account's desktop session.
- After a reboot the worker does not run until the owner signs in to that account once; it then stays in the background. No automatic login and no stored account or keychain password. The alert reports the gap.
- UNVERIFIED, to be settled by the manual run: that this LaunchAgent reads and updates the Keychain item with no prompt, while another account is in front, with the screen locked, and after a rebuild of an unsigned binary. If a rebuild prompts, sign with a stable local identity. A LaunchDaemon is not a fallback: it has no unlocked login keychain (also UNVERIFIED).

## Failure behaviour

| Event | Behaviour |
|---|---|
| No job (204), `proposal_review_off`, concurrency or daily limit, claim 503 | exit; next interval |
| 400, 401 or 403 on claim | write a halt marker; nothing more is claimed until the owner runs `enable` again |
| Claim response lost, crash, reboot or sleep mid-job | job expires on the server, one slot spent, no retry |
| Quota exhausted | `fail quota_exhausted`; pause 5 hours |
| Model timeout; incomplete stream; refusal or other provider error; unparsable output | `fail timeout`; `incomplete_stream`; `model_error`; `invalid_output` |
| SIWC session expired, app disconnected in ChatGPT, refresh failed | no claim; if found mid-job, `fail session_unavailable`; browser sign-in needed |
| Consent revoked or expired | no claim; mid-job cancel the request and `fail consent_revoked` |
| DevLoop grant decided or superseded while running | upload is accepted; the result decides nothing |
| Mode set `off` while running, or job past its deadline | upload answers 409 or 401: stop and discard |
| Machine key expired or removed | token exchange fails; claim nothing |

## Observability

The claim is the heartbeat. mctl-api already counts requests as `http_requests_total{method,path,code}` by route pattern, so no contract change is needed. In `infra-components/observability/vm-rules/`, routed like the `MctlApi.*` alerts:

- `ProposalReviewWorkerNotPolling` (warning): no claim answered 200, 204, 409 or 429 for 30 minutes, held 15 minutes, with `or vector(0)` so a missing series fires. It covers a dead or asleep host, logout, missing consent, no session, quota pause, halt and an expired key. It states that polling was not observed, not why; `status` on the host says why.
- `ProposalReviewJobsFailing` (warning): more claims answered 200 than findings answered 201 over 24 hours, held 15 minutes so that a job in flight (420 seconds at most) does not fire it.

UNVERIFIED: the label names after scraping; confirm against a live query before merging the rules. Rules ship only when the schedule is enabled. The decide page independently shows "Not checked yet" or "Could not check".

## Kill switches, fastest first

1. On the host: `review-worker disable`, or unload the LaunchAgent. Nothing more is sent.
2. `PROPOSAL_REVIEW_MODE=off` in the mctl-api values: no claims, issued job tokens refused.
3. Disconnect the app in ChatGPT settings, or `mctl auth openai logout`.
4. Revoke the identity: remove the machine key (the address must be added to `ALLOWED_DELETES`), then remove the `subject_audiences` entry and restart mctl-api, and only then remove `PROPOSAL_REVIEW_HOST_REQUIRED` and unset the host variables. Unsetting them first would leave an already issued access token acting as an ordinary caller. The operator can deactivate the user in ZITADEL at once; that alone does not kill an issued job token. To stop issued tokens at once use item 2: mctl-api's principal disable route refuses service principals.

## Risks

- A host administrator, or malware with that right, can read the session and forge a verdict. The verdict is advisory.
- The host trusts mctl-api for who started the loop. It checks the content and issue author itself.
- Someone with edit rights on a listed repository can change the body of an owner-authored issue; the author check does not see that.
- A `PASS` is a model's opinion about text, which can try to steer it.
- Anonymous GitHub limits are shared by everything behind the same address; the rebuild in step 5 can fail for that reason and spend a slot.
- Reviews compete with the owner's own plan use.
- A lost refresh response now needs a manual sign-in.
