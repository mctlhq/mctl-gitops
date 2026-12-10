# Design: issue-1178-spike-devloop-proposalstore-for-private

## Deliverable (read this first)

The implementation step **adds one file to this repository**: `docs/spikes/1173-private-proposal-store.md`
(optional evidence files under `docs/spikes/1173/`), committed on the implementer branch and opened as
one docs-only pull request, with `Refs mctlhq/mctl-agents#1173` in the commit message. That is a
repository change, the same shape as `docs/spikes/1169-forgejo-source-provider.md`. It is not an issue
comment. The file name keeps 1173 because the issue requires it; this proposal is the retry of #1173
under the same owner GO (D4 of mctlhq/mctl-agents#1174).

Why the retry: the #1173 proposal (gitops `platform-gitops/agents-state/mctl-agents/proposals/issue-1173-spike-devloop-proposalstore-for-private/.status.yaml`,
status `needs-triage`, `failure.code: refused-scope`) opened its tasks with "Planning only. Every task
produces documents or research results. No code, tests, modules, ...", and the implementer read that
as "the deliverable is a research report posted to public surfaces, not a change to this repository".
`orchestrator/run_implementer.py:425-431` defines the `scope` refusal exactly as "the deliverable is
not a change to this repository (a research-only spike)". This proposal therefore names the repository
change first and keeps "public" only as a sanitization rule for the content of the text.

The rest of this design is the draft content the implementer finalizes into that file. The
implementation sketches (interface, tests, slices) exist only to make the comparison and oracles
concrete; none of them is built by this issue.

## Decision (working hypothesis, not a result)

| Field | Value |
|---|---|
| proposal_store_decision | hypothesis: FORGEJO_PRIVATE_REPO. Task 4 writes the final value from the evidence and may change it. |

## Current state

Pins: mctl-agents `e3a072c2271ee01645811b179eb98c6b5b36c492` (this clone); mctl-gitops checkout at
`82c73d7d163f19b7275ff6390ef7322f799c2efa` (read-only, `platform-gitops/`). Line numbers are at these
SHAs. mctl-api and mctlhq/.github were not read in this run.

### How a proposal is written, digested, approved and read today

1. **Investigate.** `orchestrator/run_issue_investigator.py` runs in the `mctl-agents-investigate` CWFT.
   It clones the target with `gh repo clone` into a 0700 `mkdtemp` wrapper (`_clone_repo`, line 1189).
   The agent writes the triplet into `$PROPOSAL_DIR` under the CWFT's gitops clone; the CWFT commits
   with pathspec `platform-gitops/agents-state/*/proposals/*/**` (docstring line 490). The slug comes
   from the issue title (`build_slug`, line 463). `post_proposal_comment` (line 1409) posts an issue
   comment with `_gitops_tree_url(service, slug)` (line 1402), a public GitOps URL, behind the policy
   checkpoint `GITHUB_ISSUE_COMMENT`, which records the body as a digest only (lines 1464-1468).
2. **Digest.** `PROPOSAL_DIGEST_FILES` (`orchestrator/proposal_state.py:167`) and `content_digest_of`
   (line 191) are pure. `read_proposal_content_digest`
   (`orchestrator/temporal/activities/proposals.py:289`) reads the four files at one resolved commit of
   `GITOPS_REPO = "mctlhq/mctl-gitops"` (line 48) over the GitHub contents API; only 404 means absent,
   every other failure raises `ProposalListingError` (already fail-closed). Error strings include the
   URL (lines 129, 184, 265).
3. **Grant and freshness.** `orchestrator/temporal/activities/delegated_approval.py` binds the `aar_`
   grant to that digest; `check_grant_freshness` (line 200) re-reads it, and an unreadable digest is
   `UNAVAILABLE`, never "fresh". `orchestrator/temporal/workflows/dev_loop.py` supersedes on change
   (`GRANT_FRESHNESS_PATCH` line 373, `SUPERSEDE_REASON` line 382) and posts a `GRANT_SUPERSEDED` issue
   comment (around line 2586).
4. **Decide notification.** `orchestrator/temporal/activities/decide_notify.py` sends a Telegram button
   URL with workflow id, `grant`, `cd` (context digest) and `xd` (content digest); no proposal text. The
   decide page lives in mctl-api (not read).
5. **Flip.** The `mctl-agents-approve` CWFT (`argo-workflows/cluster-templates/cwft-mctl-agents-approve.yaml`
   in gitops) SSH-clones mctl-gitops "via the shared deploy key" (line 15), flips `.status.yaml` to
   `accepted` and commits under the `mctl-gitops-main-writes` mutex (lines 29, 103). The Temporal
   worker holds no gitops checkout or deploy key (lines 12-13).
6. **Implement.** `orchestrator/run_implementer.py` reads the triplet from the gitops state dir
   (`DEFAULT_STATE_DIR`, line 247), pushes `feat/agents-<slug>` (line 1987), opens a PR whose title is
   `feat(agents): <slug>` and whose body links the public GitOps spec URL (`_pr_title_and_body`,
   line 3798), and may comment on the issue (around line 3951). The fallback step can receive
   `/tmp/prior-state` (`PRIOR_STATE_DIR`, line 5717). For spike-titled issues the body uses `Refs`
   (`orchestrator/spike_issue.py`, `SPIKE_TITLE_RE` line 27).
7. **Shepherd, reconcile, human input.** `orchestrator/run_shepherd.py` and
   `orchestrator/temporal/activities/gitops_state.py` read `.status.yaml` over the GitHub API;
   `GATING_BOTS` (`run_shepherd.py:157`) are the Claude and Codex review bots.
   `orchestrator/temporal/activities/human_input.py` reads `human-input/request.json` from public
   gitops (docstring line 14).
8. **Telemetry and records.** `orchestrator/redaction.py` is a credential-shape and key denylist screen
   applied to trace attributes (`tracing_sdk.redact_attributes`, `GuardedExporter`) and evidence
   envelopes. It is not applied to CWFT stdout/stderr (58 `print(` calls in `run_issue_investigator.py`),
   Temporal activity error text or issue comments. `orchestrator/usage_ledger.py` posts counts only.
   `orchestrator/context_snapshot.py` seals hashes plus `locator`/`selector` (rule at line 104), which
   can name a private path.

No ProposalStore abstraction exists; every reader and writer above hard-codes public GitOps. F0 found
no Forgejo code path (`docs/spikes/1169-forgejo-source-provider.md` section 4).

### Deployed state checked

- `services/<platform tenant>/mctl-agents-worker/values.yaml` (gitops pin above): image tag `1.117.5` (line 45);
  `MCTL_TRACE_WORKFLOW_TYPES: DevLoopWorkflow` (line 138), `MCTL_TRACE_ARGO_PARAM: "true"` (line 142),
  `otel:` block (line 264) exporting to the tracing backend (endpoint withheld: needs private
  appendix). Status CONFIGURED. Sibling `mctl-agents-worker-exec` and `mctl-agents-worker-implement`
  directories exist; not read in detail. In the report the tenant name is written as "platform tenant".
- No `DEVLOOP_NOTIFY_TELEGRAM_*` key found in the worker values: means "not set in this file", not
  "disabled" (NOT_RUN).
- `argo-workflows/cluster-templates/cwft-mctl-agents-investigate.yaml`: `ttlStrategy.secondsAfterCompletion: 86400`
  (line 59) and `volumeClaimGC: OnWorkflowCompletion` (line 66) govern the Workflow object and work
  volume, not the log archive. Log archive retention: NOT_RUN.
- `cwft-mctl-agents-approve.yaml`: flip via shared gitops deploy key under a mutex (CONFIGURED).
- No mctl MCP tool calls were made in this run; live health, Temporal, Argo archive, log aggregation and
  provider behaviour are NOT_RUN. mctl-api, mctlhq/.github and the issues mctlhq/mctl-api#218,
  mctlhq/mctl-gitops#2543, #2159, mctlhq/.github#426, #414 were not read (NOT_RUN).
- Prior art read: the #1173 proposal directory in gitops (approved digest, then `refused-scope`). Its
  content is the basis of this draft; its files are not modified.

## Proposed solution

The report `docs/spikes/1173-private-proposal-store.md` follows the layout of the 1169 spike:
1. decision; 2. method and pins; 3. leak-channel matrix; 4. ProposalStore comparison; 5. fail-closed
semantics; 6. identity and authority; 7. provider data handling; 8. threat model; 9. acceptance
oracles; 10. estimate and decomposition; 11. blockers and unknowns; 12. sanitization check.
Header line: `Refs mctlhq/mctl-agents#1173` (retry issue mctlhq/mctl-agents#1178).

### 1. Leak-channel matrix (draft, 28 rows)

Draft rows 8, 15 and 22 carry two statuses in one cell because each describes two sub-channels. The
implementer splits each into two rows with exactly one status each in the final report (T2).

P? = can private-derived content reach it under today's code if a bound run existed (Y / N / ?).
IMPLEMENTED = code read; CONFIGURED = gitops desired state read; NOT_RUN = not observed. No LIVE_*.
Y rows are not findings of a leak today (no bound run exists); they are channels a bound run would
reach unchanged.

| # | Channel | Writer | Reader | Storage / visibility | Retention | Redaction today | P? | Status | Evidence |
|---|---|---|---|---|---|---|---|---|---|
| 1 | Proposal triplet + `proposed-content.md` | investigator, investigate CWFT | everyone | git, public GitOps | permanent | none | Y | IMPLEMENTED | `run_issue_investigator.py:490,1402`; `proposal_state.py:167` |
| 2 | `.status.yaml` (reasons, failure text, refusal) | investigator, approve CWFT, implementer, shepherd, reconcile | everyone | git, public | permanent | none on free text | ? | IMPLEMENTED | `proposal_state.py:399`; `run_implementer.py` `MAX_REFUSAL_REASON_CHARS` |
| 3 | `human-input/request.json` | investigator | worker, issue author | git, public | permanent | none | Y | IMPLEMENTED | `activities/human_input.py:14,58` |
| 4 | Issue comments (proposal link, supersede, implementer notes, reconcile markers) | investigator, worker, implementer | public | GitHub issue | permanent | checkpoint stores digest; body not screened | Y | IMPLEMENTED | `run_issue_investigator.py:1409`; `dev_loop.py` ~2586; `issue_state.py:114,178` |
| 5 | Issue title/body | issue author | public | GitHub | permanent | none | ? (author-controlled; slug source) | IMPLEMENTED | `build_slug` line 463 |
| 6 | Branch `feat/agents-<slug>` | implementer | target repo readers | git ref | until deleted | none | N (slug only) | IMPLEMENTED | `run_implementer.py:1987` |
| 7 | PR title, body, diff, comments; commit messages | implementer, shepherd | target repo readers | target host | permanent | none | Y (diff is source) | IMPLEMENTED | `run_implementer.py:3798,3885` |
| 8 | Review bot comments | Claude and Codex review bots | PR readers | GitHub PR | permanent | none | Y if a bound diff reaches GitHub | IMPLEMENTED (gate) / NOT_RUN (bot) | `run_shepherd.py:157` |
| 9 | Argo workflow parameters | mctl-api submit | cluster admins, Argo UI | Argo CR + archive (private appendix) | 86400 s for the CR (investigate CWFT); archive NOT_RUN | none | ? (service, slug, repo) | CONFIGURED | `cwft-mctl-agents-investigate.yaml:59`; `activities/argo.py` |
| 10 | CWFT step logs (stdout/stderr, `gh`/`git` errors) | investigator, implementer, shepherd | platform admins | Argo log archive (private appendix) | NOT_RUN | not applied to stdout | Y | IMPLEMENTED | 58 `print(` in `run_issue_investigator.py` |
| 11 | Worker logs / log aggregation | Temporal worker | platform admins | log aggregation (private appendix) | NOT_RUN | none on error text | ? (URLs in `ProposalListingError`) | IMPLEMENTED | `proposals.py:129,184,265` |
| 12 | Temporal history (inputs, results, errors, memo) | worker | platform admins, Temporal UI | Temporal persistence (private appendix) | NOT_RUN | token kept out; no content screen | ? | IMPLEMENTED | `delegated_approval.py` header |
| 13 | Traces | worker, agents | platform admins | tracing backend | NOT_RUN | key denylist, 256-char cap, credential shapes | ? (short ids pass) | CONFIGURED | worker values lines 138,142,264; `tracing_sdk.py`; `redaction.py` |
| 14 | Model-usage records | `usage_ledger` | platform admins | mctl-api ledger | NOT_RUN | counts only | N (but `target_repo` names a repo) | IMPLEMENTED | `usage_ledger.py` header |
| 15 | Telegram decide notification | `decide_notify` | chat members, third party | Telegram | third party | no text; ids checked | N text; `xd` digest leaves platform | IMPLEMENTED / NOT_RUN (enablement) | `decide_notify.py` header |
| 16 | Work items, intents, executions, requests | mctl-api via `work_context/client.py` | tenant members | mctl-api DB | NOT_RUN | secret-shape refusal on intents | ? (free text) | IMPLEMENTED (client) | `orchestrator/work_context/client.py` |
| 17 | ContextSnapshots | investigator | tenant members | mctl-api | NOT_RUN | hashes only | ? (locator may name private path) | IMPLEMENTED | `context_snapshot.py:104` |
| 18 | Evidence envelopes | `evidence_producer` | platform admins | mctl-api | NOT_RUN | shape screen | ? | IMPLEMENTED | `evidence_producer.py`; `execution_evidence.py` |
| 19 | Review receipts and spike reports | reviewers, `review_receipts.py` | admins / public | mctl-api + public repo | permanent | none | Y (a report about a private run) | IMPLEMENTED | `review_receipts.py` header |
| 20 | Grants and decision contexts | mctl-api | admins, decide page | mctl-api DB | NOT_RUN | n/a | digest only | NOT_RUN | `delegated_approval.py`; mctl-api not read |
| 21 | Decide page rendering | mctl-api | owner | mctl-api web | n/a | NOT_RUN | ? | NOT_RUN | not read |
| 22 | Caches and temp volumes (clone, `/tmp/prior-state`, blob cache) | CWFT pods, worker | pod | ephemeral volume / memory | pod lifetime; PVC GC on completion | cleanup on exit | Y | IMPLEMENTED / CONFIGURED | `_clone_repo` 1189; `run_implementer.py:5717`; `cwft-...-investigate.yaml:66` |
| 23 | Argo input/output artifacts (implementer handoff) | implement CWFT | fallback step | artifact repository (private appendix) | NOT_RUN | none | Y if enabled | NOT_RUN | `run_implementer.py:5717` |
| 24 | Model provider requests/responses (agent runs, shepherd normalize) | agent SDK in CWFT pods | Anthropic | provider | NOT_RUN | none (prompt is content) | Y | IMPLEMENTED | `config/model-policy.yaml`; `tracing.agent_run` |
| 25 | Review bots' provider calls | GitHub Apps | Anthropic, OpenAI | provider | NOT_RUN | none | Y if a bound diff reaches GitHub | NOT_RUN | `run_shepherd.py:157` |
| 26 | Handoff files between lead, Codex and slots | operators/agents outside this repo | operators | unknown | unknown | unknown | ? | NOT_RUN | not in any repo read |
| 27 | Policy checkpoint records | `policy_checkpoint` | platform admins | mctl-api / evidence | NOT_RUN | body as digest only | N body; metadata service/slug | IMPLEMENTED | `run_issue_investigator.py:1464-1468` |
| 28 | Approve CWFT gitops commit (flip) | approve CWFT, shared deploy key | everyone | git, public | permanent | none | ? (status text, approver id) | CONFIGURED | `cwft-mctl-agents-approve.yaml:15,29` |

The implementer re-checks every row at its pin and adds rows found by the greps of task 2.

### 2. ProposalStore comparison (draft, for the hypothesis)

Interface (illustrative, not created): `ProposalStore` selected only by the binding record, never by
issue text, labels or comments. `GitHubGitopsStore` wraps today's functions unchanged;
`ForgejoPrivateStore` is new. Methods: `find_slug`, `read_status`, `read_content_digest -> (digest, commit)`,
`read_human_input`, `write_proposal` (CWFT), `flip_status` (CWFT). No binding -> `GitHubGitopsStore`;
binding -> private store; binding that exists but is unreadable -> no store, park `unknown`.

| Criterion | (a) FORGEJO_PRIVATE_REPO | (b) MCTL_API_STORE | (c) HYBRID_OPAQUE_REFERENCE |
|---|---|---|---|
| Digest-bound approval | same `content_digest_of`, four files at one private commit; reader swap | server-side digest must equal `content_digest_of` byte-for-byte | public digest must match private content; two reads |
| Decide page | digest + link (owner signs in to Forgejo) or read-only mctl-api credential | native | as the private half |
| Supersede / freshness | logic unchanged; `check_grant_freshness` calls store reader | unchanged; reader is an API call | stub and content may diverge -> `unknown` |
| Implementer / shepherd reads | CWFT clones private repo; state-dir semantics kept | new API reader; file paths change | as (a) or (b) plus stub |
| Flip writer | approve CWFT with a single-repo Forgejo bot, own mutex (not the shared gitops deploy key) | mctl-api, atomic with grant | two writes |
| Reconcile (`gitops_state.py`) | second enumerator, or loop-owned reconcile for bound proposals | API enumerator | public sweep sees stub; stub leaks existence and timing |
| Recovery | git history; Forgejo daily backup (CONFIGURED in F0) | DB backups (not read) | both |
| Rollback | stop selecting store; bound runs park `unknown`; archive repo | disable endpoint; content stays in DB | both |
| Added leak surface | none public; same host as the source | private content in multi-tenant control-plane DB | public digest allows guess-and-confirm unless keyed; existence/timing |
| GitHub byte-identity | kept | kept | kept |
| Effort (estimated) | 10-15 days, 3 repos | 15-22 days, mctl-api heavy | 16-24 days |

Hypothesis reasoning for (a): reuses the pure digest functions and git-native contract; adds no trust
boundary beyond F1's (an agent must reach Forgejo to read source anyway); keeps private bytes on the
host of the source. Costs: a second reconcile enumerator; Forgejo is single-replica, so an outage parks
bound runs `unknown`. If the evidence ranks (b) or (c) higher, the report restates sections 2, 5 and
O1, O2, O6 for that option.

### 3. Fail-closed semantics

- Store kind is selected once at loop start from the binding and recorded in loop state.
- The private store raises a typed `StoreUnknown` on transport errors and non-2xx; 404 means absent only
  for a path at a resolved commit (mirrors `_read_file_at`, `proposals.py:331`). A 404 from lost access
  is not proof of absence (F0 warning on `pr_state.py`).
- The write path takes its remote only from the store object; a guard refuses any bound write whose
  resolved host/repository equals `GITOPS_REPO` or the public GitHub host.
- Tests the next slice adds (specified, not written): T-fc-1 bound run with store config pointing at
  public GitOps is refused before any write; T-fc-2 store transport error parks `unknown` with no
  comment and no public write; T-fc-3 unbound run equals golden vectors for digest, path, comment body,
  PR title and body.

### 4. Identity and authority (draft)

- Read: Forgejo bot in a read-only team scoped to the store repository, used by investigator,
  implementer and shepherd CWFT pods (and the decide page if it reads content).
- Write: separate Forgejo bot in a single-repository write team, used only by investigate and approve
  CWFT steps under a dedicated mutex; never mounted in the Temporal worker (keeps the "worker holds no
  write credential" rule of `cwft-mctl-agents-approve.yaml:12-13`).
- mctlhq/mctl-api#218 (scoped tokens) could mint short-lived per-execution read tokens; the shared
  gitops deploy key and its bypass (mctlhq/mctl-gitops#2543) must not be extended to the private store.
  State of both: NOT_RUN here.
- Credential names: "needs private appendix".

### 5. Provider data handling (draft)

| Path | Provider | Control today | Gate |
|---|---|---|---|
| Investigator, implementer, shepherd agent runs | Anthropic | `config/model-policy.yaml` picks models, not data classes | D1 of mctlhq/mctl-agents#1174 (default deny per repository class; mctlhq/.github#426 W4 candidate); egress enforcement mctlhq/mctl-gitops#2159 (open per F0) |
| Shepherd review-findings normalize | Anthropic | same | same |
| Claude review bot on GitHub PRs | Anthropic via GitHub App | app installation (not read; NOT_RUN) | D1 of mctlhq/mctl-agents#1174 is the required condition for any future private transfer; mctlhq/.github#414 is a candidate mechanism |
| Codex review bot | OpenAI via GitHub App | app installation (not read; NOT_RUN) | D1 of mctlhq/mctl-agents#1174 is the required condition for any future private transfer; mctlhq/.github#414 is a candidate mechanism |
| Operator Codex handoffs | OpenAI | unknown (NOT_RUN) | D1 of mctlhq/mctl-agents#1174 is the required condition for any future private transfer |

Rule carried from F0 (oracle 22): without an approved provider-policy entry for the repository class
and provider, no private-derived content is sent to any provider.

### 6. Threat model (draft)

| Threat | Rows | Control (hypothesis a) | Oracle |
|---|---|---|---|
| Bound proposal written to public gitops | 1, 2, 3, 28 | binding-selected store; public-remote guard | O1, O2 |
| Fallback to public store on outage | 1, 20 | `StoreUnknown`, park `unknown` | O3 |
| Comment or PR body reveals private path/content | 4, 7 | templated bodies with `sb_` id only | O4 |
| Error text carries private names into logs/Temporal | 10, 11, 12 | error text names store kind and `sb_` id only | O5 |
| Public digest enables content confirmation | 15, (c) | no digest on public surfaces; `xd` omitted or keyed | O6 |
| Private content to a provider without decision | 24, 25 | provider-policy gate (D1) | O7 |
| Store write credential reaches worker or PR code | identity | CWFT-only credential | O8 |
| Binding revoked mid-run | all | treated as bound; park `unknown` | O9 |
| Rollback deletes evidence | store | archive, tombstone binding | O10 |

### 7. Acceptance oracles (future implementation; none executed)

- O1 a bound run writes nothing under public `agents-state/`; public GitOps diff for that issue is empty.
- O2 bound run with store resolving to public GitOps is refused before any write.
- O3 Forgejo timeout or 5xx during read, write, digest or flip parks `unknown`; no comment; public store untouched.
- O4 every issue comment and PR body of a bound run matches a fixed template (`sb_` id, workflow id, closed-vocabulary status).
- O5 logs and Temporal failures of a bound run contain no private name or path (checked with a synthetic canary string).
- O6 no content digest of a bound proposal appears on a public surface or third-party notification.
- O7 without a provider-policy entry, a bound run makes no model call over private-derived content.
- O8 rendered worker pod spec mounts no private-store write credential.
- O9 a binding revoked after start leads to `unknown`, never the GitHub default.
- O10 unbound issue: path, slug, digest, comment body, PR title/body, workflow id equal golden vectors.
- O11 existing GitHub DevLoop regression suite passes unchanged.

### 8. Estimate and decomposition (all estimated; nothing measured)

| Slice | Scope | Repos | Estimate | Rollback |
|---|---|---|---|---|
| S0 | this report | mctl-agents (docs) | 2-3 days | revert docs PR |
| S1 (smallest next) | `ProposalStore` protocol, `GitHubGitopsStore` wrapping today's readers byte-identically, golden vectors, T-fc-1/T-fc-3 | mctl-agents | 3-4 days | revert; no runtime change |
| S2 | store repository, read and write bot teams, NetworkPolicy admission | mctl-gitops | 2-3 days | remove teams/policy; archive repo |
| S3 | private store reader/writer, CWFT store selection, fail-closed parks | mctl-agents, mctl-gitops | 4-6 days | stop selecting; bound runs park `unknown` |
| S4 | decide page digest/link for bound grants; binding-to-store field | mctl-api | 2-4 days | feature off |
| S5 | channel remediation: templated comments/PR bodies, error scrubbing, `xd` omission, locator policy | mctl-agents, mctl-api | 4-7 days | per-change revert |
| S6 | synthetic E2E on a synthetic private repo (O1-O11) | all | 3-5 days | n/a |

Dependencies: S1 -> S3 -> S6; S2 -> S3; S4 needs the mctl-api binding store (D2); S5 after S1; S3-S6
gated on D1 (provider policy) and an F1 GO. Ownership: mctl-agents (store, guards, templates),
mctl-gitops (repository, teams, policies, CWFTs), mctl-api (decide page, bindings).
Measured in this run: digest file list, reader/writer sites cited, worker image tag `1.117.5`, CWFT
`ttlStrategy` 86400 s.

## Alternatives

- **(b) MCTL_API_STORE.** Decide page and grant sit next to the content; the flip could be atomic with
  the decision. Dropped as hypothesis: moves private-derived content into a multi-tenant control-plane
  database with an unreviewed retention class, rewrites every file-based reader, and must re-prove the
  digest. Stays the fallback if Forgejo availability is unacceptable.
- **(c) HYBRID_OPAQUE_REFERENCE.** Public sweepers keep a record. Dropped as hypothesis: a public digest
  of short private text can be confirmed by guessing unless keyed; the stub reveals existence and
  timing; two stores need a two-phase write.
- **Private proposals in public gitops with redaction.** Rejected: a proposal summarizes source by
  design and redaction cannot be proven complete.
- **Deliver the research as an issue comment** (the #1173 implementer's recommendation). Rejected: the
  issue requires a committed file and a docs PR, and an issue comment has no review or pin history.

## Platform impact

- This issue adds one Markdown file to mctl-agents. No migration, configuration, runtime or resource
  impact; existing proposals and approved digests (including #1173's) are untouched.
- Risks of the deliverable: leaking names by citation (mitigated by the sanitization rule, the
  "needs private appendix" label and the task 6 grep); overstating safety (mitigated by NOT_RUN for
  every unobserved row and no LIVE_* status); a second scope refusal (mitigated by naming the
  repository change up front in tasks.md).
- Backward compatibility for future slices: unbound GitHub issues stay byte-identical (O10, O11).

## Open questions

- Decide page: content or digest-plus-link (assumed digest-plus-link).
- State of mctlhq/mctl-api#218, mctlhq/mctl-gitops#2543, #2159, mctlhq/.github#426 W4, #414 (NOT_RUN).
- Retention of the Argo log archive, Temporal history, log aggregation and tracing backend (NOT_RUN).
- Telegram notifier enablement in production (NOT_RUN, not "disabled").
- Location and retention of lead/Codex/slot handoff files (NOT_RUN; owner statement needed).
- Reconcile of bound proposals: second enumerator or loop-owned reconcile.
