# Design: issue-1173-spike-devloop-proposalstore-for-private

Planning only. This design describes a research deliverable: one spike report, committed as
`docs/spikes/1173-private-proposal-store.md` in mctl-agents through a docs-only pull request, plus
a recommended ProposalStore option. The implementation sketches below exist only so the comparison
and oracles are concrete. None of them is authorized by this issue.

## Decision

| Field | Value |
|---|---|
| proposal_store_decision | working hypothesis only: FORGEJO_PRIVATE_REPO. The research task writes the final value from the evidence and may change it. |

Option (a): a private repository on the platform Forgejo holds the full proposal directory for
bound runs. Public surfaces carry the opaque source binding id (`sb_...`, F0 section 6) and a
closed-vocabulary status only. They carry no content digest, slug text or path from the private
store. The reasoning is in "Proposed solution" and "Alternatives".

## Current state

Pins: mctl-agents `2503ee10c46292637c1962309e094a094bf25e5c` (this clone), and the mctl-gitops
checkout at `13169d3a46b335d5baf9704b1e67c9df58c8b9b9` (read-only, `platform-gitops/` subset).
Line numbers are at those SHAs.

### How a proposal is written, digested, approved and read today

1. **Investigate.** `orchestrator/run_issue_investigator.py` runs inside the
   `mctl-agents-investigate` CWFT.
   - It clones the target with `gh repo clone <repo> -- --depth=1` (`_clone_repo`, line 1189),
     into a 0700 `mkdtemp` wrapper.
   - The agent writes the triplet into `$PROPOSAL_DIR`, a staging directory under the CWFT's
     gitops clone. The CWFT commits it to mctl-gitops `main` with the pathspec
     `platform-gitops/agents-state/*/proposals/*/**` (docstring at line 490).
   - `post_proposal_comment` (line 1409) posts a GitHub issue comment containing
     `_gitops_tree_url(service, slug)` (line 1402). The URL points at the public GitOps tree. The
     comment goes behind the policy checkpoint `GITHUB_ISSUE_COMMENT`, which records only a
     digest of the body.
2. **Digest.** `PROPOSAL_DIGEST_FILES` = `requirements.md`, `design.md`, `tasks.md`,
   `proposed-content.md`, and `content_digest_of` computes the digest
   (`orchestrator/proposal_state.py:167,191`). Both are pure.
   `read_proposal_content_digest` (`orchestrator/temporal/activities/proposals.py:289`) reads
   the four files at one resolved commit of mctl-gitops `main`. It uses the GitHub REST
   contents API (`GITOPS_REPO = "mctlhq/mctl-gitops"`, line 48). Only a 404 means absent, and
   every other failure raises `ProposalListingError`. This already fails closed.
3. **Grant and freshness.** `orchestrator/temporal/activities/delegated_approval.py` binds the
   `aar_` grant to that digest. `check_grant_freshness` (line 200) re-reads it through the same
   reader, and an unreadable digest raises `UNAVAILABLE_TYPE`, never "fresh". On a digest change,
   `orchestrator/temporal/workflows/dev_loop.py` (docstring lines 26-36, `GRANT_FRESHNESS_PATCH`
   line 373, `SUPERSEDE_REASON` line 382) supersedes the grant. It then posts a
   `GRANT_SUPERSEDED` issue comment naming the fresh `aar_` (line 2588) and asks again.
4. **Decide page and notification.** `orchestrator/temporal/activities/decide_notify.py` sends one
   Telegram message whose button URL carries the workflow id, `grant=<aar_>`, `cd=<context
   digest>` and `xd=<content digest>`. Its docstring states that no proposal text is copied. The
   page itself lives in mctl-api and was not read in this run.
5. **Flip.** After a decision, `submit_delegated_approve` exercises the grant through mctl-api,
   which runs the `mctl-agents-approve` CWFT. The CWFT flips `.status.yaml` to `accepted` as a
   gitops commit under the `mctl-gitops-main-writes` mutex (`dev_loop.py` docstring lines
   12-24). The Temporal worker "deliberately holds no gitops checkout or deploy key".
6. **Implement.**
   - `orchestrator/run_implementer.py` reads the triplet from the gitops checkout (`STATE_DIR`,
     line 245).
   - It pushes `feat/agents-<slug>` (line 1987) and opens a PR. The title is
     `feat(agents): <slug>` and the body links to the public GitOps spec URL
     (`_pr_title_and_body`, line 3798).
   - It may comment on the issue (line 3951).
   - The fallback step receives a handoff input artifact at `/tmp/prior-state` (line 5717). The
     source comments call it "Absent today".
7. **Shepherd, reconcile and human input.**
   - `orchestrator/run_shepherd.py` and `orchestrator/temporal/activities/gitops_state.py` read
     `.status.yaml` over the GitHub API. gitops_state does this every 15 minutes over every
     proposal, by docstring.
   - `GATING_BOTS = ("claude[bot]", "chatgpt-codex-connector[bot]")` (`run_shepherd.py:157`)
     gate the merge.
   - `orchestrator/temporal/activities/human_input.py` reads
     `proposals/<slug>/human-input/request.json` from public gitops.
8. **Telemetry and records.**
   - `orchestrator/redaction.py` is a credential-shape and key denylist screen. Its denylist
     includes `body`, `content`, `diff`, `prompt`, `stdout` and similar keys. It is applied to
     trace attributes (`tracing_sdk.redact_attributes`, `GuardedExporter`) and to evidence
     envelopes.
   - It is **not** applied to stdout and stderr of CWFT steps (for example the `print` calls in
     `run_issue_investigator.py` at lines 2861, 3279, 4446), to Temporal activity error text, or
     to issue comments.
   - `orchestrator/usage_ledger.py` posts token counts only, with a write-only token.
   - `orchestrator/context_snapshot.py` seals `content_hash`, `locator` and `selector` per source
     (line 356 onward). It holds no content, but a locator can name a private path.
   - `orchestrator/human_input.py` carries free-text `question` and `reason`.

`git grep -i forgejo` finds no code path (F0 section 3.2; unchanged here). No ProposalStore
abstraction exists. Every proposal reader and writer above hard-codes the public GitOps
repository.

### Deployed state checked

- `mctl_get_service_status` for the DevLoop worker service in the platform's own tenant
  (tenant name withheld per the sanitization rule). Result: Argo CD Healthy and Synced, image
  tag `1.117.5`. This is a live read of the worker's health only; no channel was probed.
- `services/<platform tenant>/mctl-agents-worker/values.yaml`, `.../mctl-agents-worker-exec/values.yaml`
  and `.../mctl-agents-worker-implement/values.yaml` at the gitops pin:
  - `MCTL_TRACE_WORKFLOW_TYPES: DevLoopWorkflow` and `MCTL_TRACE_ARGO_PARAM: "true"` are set.
    `otel:` exports spans to the tracing backend through the Collector. The endpoint is withheld
    and needs a private appendix. Status: CONFIGURED.
  - No `DEVLOOP_NOTIFY_TELEGRAM_*` key appears in the three files. That means "not set in these
    values files", **not** "disabled": the variables may come from another source. Status:
    NOT_RUN.
- Not read in this run, and recorded as NOT_RUN:
  - the CWFT definitions (`argo-workflows/` is outside the available gitops subset);
  - the Forgejo manifests (cited from F0 at gitops `005bced`);
  - mctl-api source (decide page, grant store, work-item store);
  - retention settings of the Argo log archive, Temporal and the tracing backend;
  - mctlhq/mctl-api#218, mctlhq/mctl-gitops#2543, mctlhq/mctl-gitops#2159, mctlhq/.github#426
    and mctlhq/.github#414.

## Proposed solution

The deliverable is `docs/spikes/1173-private-proposal-store.md`, structured like
`docs/spikes/1169-forgejo-source-provider.md`. Its sections are:
1. decision;
2. method and pins;
3. the leak-channel matrix;
4. the ProposalStore comparison;
5. fail-closed semantics;
6. identity and authority;
7. provider data handling;
8. the threat model;
9. acceptance oracles;
10. estimate and decomposition;
11. blockers and unknowns.

The content below is the draft the implementer finalizes and re-verifies at a fresh pin.

### 1. Leak-channel matrix (draft)

Columns: P? = can private-derived content reach it under today's code if a bound run existed
(Y / N / ?). Status is the evidence status of the channel's **current behaviour** as described.
IMPLEMENTED means code read. CONFIGURED means gitops values read. NOT_RUN means not observed. No
row is LIVE_* because live probes are out of scope. "Private appendix" marks rows whose concrete
location must not be published.

| # | Channel | Writer | Reader | Storage class / visibility | Retention | Redaction today | P? | Status | Evidence |
|---|---|---|---|---|---|---|---|---|---|
| 1 | Proposal triplet + `proposed-content.md` | investigator agent, investigate CWFT commit | owner, implementer, shepherd, anyone | git, public GitOps repo | permanent (git history) | none | Y (by design it summarizes source) | IMPLEMENTED | `run_issue_investigator.py:490,1402`; `proposal_state.py:167` |
| 2 | `.status.yaml` (status, approval block, reasons) | investigator, approve CWFT, implementer, shepherd, reconcile | everyone | git, public | permanent | none on free-text reason fields | ? (failure reasons and error text) | IMPLEMENTED | `proposal_state.py:399` `update_status_file(**fields)` |
| 3 | `human-input/request.json` (question, reason) | investigator `_seal_draft` | worker, issue author | git, public | permanent | none | Y | IMPLEMENTED | `activities/human_input.py` docstring; `human_input.py` fields |
| 4 | Issue comments (proposal link, supersede notice, implementer notes, reconcile markers) | investigator, worker, implementer | public | GitHub issue | permanent | policy checkpoint records a digest only; the body is not screened | Y (link reveals path; free-text notes) | IMPLEMENTED | `run_issue_investigator.py:1409`; `dev_loop.py:2588`; `run_implementer.py:3951`; `issue_state.py:114,228` |
| 5 | Issue body/title | issue author | public | GitHub | permanent | none | ? (author-controlled; slug source) | IMPLEMENTED | `build_slug` line 463 |
| 6 | Branch name `feat/agents-<slug>` | implementer | repo readers | git ref on target host | until deleted | none | N for content; slug only | IMPLEMENTED | `run_implementer.py:1987` |
| 7 | PR title/body/diff/comments, commit messages | implementer, shepherd | target repo readers | target host (GitHub today) | permanent | none | Y (diff is source) | IMPLEMENTED | `run_implementer.py:3798,3885` |
| 8 | Review bot comments | `claude[bot]`, `chatgpt-codex-connector[bot]` | PR readers | GitHub PR | permanent | none | Y if a bound diff reaches a GitHub PR | IMPLEMENTED (gate) / NOT_RUN (bot behaviour) | `run_shepherd.py:157` |
| 9 | Argo workflow parameters | mctl-api operation submit | cluster administrators, Argo UI | Argo CR + archive (private appendix) | NOT_RUN | none | ? (service, slug, repo name) | IMPLEMENTED | `activities/argo.py` docstring |
| 10 | CWFT step logs (stdout/stderr, agent prints, `gh`/`git` errors with URLs) | investigator, implementer, shepherd | platform administrators via `mctl_get_workflow_logs` | Argo log archive (private appendix) | NOT_RUN ("far longer than the cluster", tool description) | `redaction.py` not applied to stdout | Y | IMPLEMENTED | `run_issue_investigator.py:2861,3279,4446` |
| 11 | Worker pod logs / log aggregation | Temporal worker | platform administrators via `mctl_get_service_logs` | log aggregation (private appendix) | NOT_RUN | none on activity error text | ? (paths, repo names in `ProposalListingError` text) | IMPLEMENTED | `proposals.py:316-327` error strings include repo and path |
| 12 | Temporal history (inputs, results, error messages, memo, search attributes) | worker | platform administrators, Temporal UI | Temporal persistence (private appendix) | NOT_RUN | token deliberately kept out (`delegated_approval.py` docstring); no content screen | ? (slug, digest, error text) | IMPLEMENTED | `delegated_approval.py` header |
| 13 | Traces | worker, agents | platform administrators | tracing backend via Collector | NOT_RUN | `redact_attributes` + `GuardedExporter` (key denylist, 256-char cap, credential shapes) | ? (short identifiers such as repo names pass the screen) | CONFIGURED | worker values `otel:`, `MCTL_TRACE_*`; `tracing_sdk.py`, `redaction.py` |
| 14 | Model-usage records | `usage_ledger.UsageRecorder` | platform administrators | mctl-api ledger | NOT_RUN | counts only; write-only token | N (by code), `target_repo` dimension carries a repo name | IMPLEMENTED | `usage_ledger.py` header |
| 15 | Notification (Telegram decide link) | `decide_notify` | chat members, third-party transport | Telegram | third-party | ids pattern-checked; no proposal text | N for text; content digest `xd` leaves the platform | IMPLEMENTED / NOT_RUN (enablement) | `decide_notify.py` header; no notify key in worker values |
| 16 | Work items, intents, executions, execution requests | mctl-api via `work_context/client.py` | tenant members | mctl-api DB | NOT_RUN | intents refuse secret-shaped text (tool contract); no private-source screen known | ? (intent free text) | IMPLEMENTED (client) | `work_context/client.py:61-79` |
| 17 | ContextSnapshots | investigator | tenant members | mctl-api | NOT_RUN | hashes only | ? (`locator`/`selector` may name private paths) | IMPLEMENTED | `context_snapshot.py:356` |
| 18 | Execution evidence envelopes | `evidence_producer` | platform administrators | mctl-api Tier B | NOT_RUN | `redaction` shape screen; references only | ? (subject identifiers) | IMPLEMENTED | `evidence_producer.py` header; `execution_evidence.py` |
| 19 | Review receipts and spike reports | reviewers, `review_receipts.py` | platform administrators / public (spike reports in repo) | mctl-api + public repo docs | permanent | none | Y (a spike report about a private run) | IMPLEMENTED | `review_receipts.py` header |
| 20 | Grants and decision contexts (`aar_`, `artifact_hash`, `context_digest`) | mctl-api | platform administrators, decide page | mctl-api DB | NOT_RUN | n/a | digest only | NOT_RUN | `delegated_approval.py`; mctl-api not read |
| 21 | Decide page rendering | mctl-api | owner | mctl-api web | n/a | NOT_RUN | ? (depends on whether it renders content) | NOT_RUN | not read |
| 22 | Caches and temp volumes (`mkdtemp` clone, `/tmp/prior-state`, gitops blob cache in `gitops_state.py`) | CWFT pods, worker | pod only | ephemeral volume / worker memory | pod lifetime | cleanup on exit | Y (clone is source) | IMPLEMENTED | `_clone_repo` line 1189; `run_implementer.py:5717`; `gitops_state.py` header |
| 23 | Argo input/output artifacts (implementer handoff) | implement CWFT | fallback step | artifact repository (private appendix) | NOT_RUN | none | Y if enabled ("Absent today" per code comment) | NOT_RUN | `run_implementer.py:5714-5717` |
| 24 | Model provider requests/responses (investigator, implementer, shepherd normalize) | Claude Agent SDK in CWFT pods | Anthropic | provider | provider retention and handling not verified (NOT_RUN); the gate is D1 of mctlhq/mctl-agents#1174 | none (prompt is the content) | Y | IMPLEMENTED | `config/model-policy.yaml`; `tracing.agent_run`; `activities/argo.py` (OAuth token fallback) |
| 25 | Review bots' provider calls | GitHub Apps | Anthropic, OpenAI | provider | provider policy | none | Y if a bound diff reaches a GitHub PR | NOT_RUN | `run_shepherd.py:149-157` |
| 26 | Operator handoff files between lead, Codex and slots | operators/agents outside this repo | operators | unknown | unknown | unknown | ? | NOT_RUN | not in repository |
| 27 | Policy checkpoint records | `policy_checkpoint` | platform administrators | mctl-api / evidence | NOT_RUN | body recorded as digest only | N for body; target and metadata (service, slug) recorded | IMPLEMENTED | `run_issue_investigator.py:1466-1469` |

Matrix notes:
- Y rows are **not** findings of a leak today: no bound run exists. They are channels that a
  bound run would reach unchanged.
- The implementer must re-check every row at a fresh pin and add rows it finds, for example
  through `grep -rn '"gh",\|print(\|post_issue_comment\|ApplicationError(' orchestrator`. Each
  added row cites its own evidence.

### 2. ProposalStore comparison

Everything in this section, the "Why (a)" text, the oracles of section 7 and the "Alternatives"
entries for (b) and (c) are written for the working hypothesis (a) so that the comparison is
concrete. They are a hypothesis for the research to test, not a result: if the evidence ranks
another option higher, the report restates the option-dependent parts (at least the interface
sketch, O1, O2 and O6) for that option.

Interface (illustrative, not created). It is a `ProposalStore` selected by the binding.
`GitHubGitopsStore` wraps today's functions unchanged and `ForgejoPrivateStore` is new:
`find_slug`, `read_status`, `read_content_digest -> (digest, commit)`, `read_human_input`,
`write_proposal` (CWFT), `flip_status` (CWFT). The store kind is derived **only** from the
binding record. Issue text, labels and comments never select it. No binding gives
`GitHubGitopsStore`. A binding gives `ForgejoPrivateStore`. A binding that exists but is
unreadable selects no store and parks `unknown`.

| Criterion | (a) FORGEJO_PRIVATE_REPO | (b) MCTL_API_STORE | (c) HYBRID_OPAQUE_REFERENCE |
|---|---|---|---|
| Digest-bound approval | Same `content_digest_of` over the same four files, read at one commit of the private repo; reader swap only | New content-addressed blobs; digest computed server-side; must reproduce `content_digest_of` byte-for-byte or migrate grants | Digest in public stub must match private content; two reads, two stores |
| Decide page | Shows digest + link to Forgejo (owner signs in there) or reads via a read-only mctl-api credential | Native: mctl-api already renders grants | Same as underlying private store |
| Supersede-on-rewrite / freshness tick | Unchanged logic; `check_grant_freshness` calls the store reader | Unchanged logic; reader is an mctl-api call | Two-phase: stub and content can diverge; divergence must be `unknown` |
| Implementer / shepherd reads | CWFT clones the private repo instead of gitops; `STATE_DIR` semantics kept | New API reader in CWFT; file-based code paths change | As (a) or (b) plus stub |
| `.status.yaml` flip writer | approve CWFT, Forgejo bot with single-repo write, own mutex | mctl-api itself (atomic with grant) | two writes (public stub + private) |
| Reconcile sweep (`gitops_state.py`) | Needs a second enumerator for the private repo, or bound proposals excluded and reconciled by the loop | Needs an API enumerator | Stub keeps public sweep working, but stub leaks existence and timing |
| Recovery after failure | git history; Forgejo daily volume backup to R2 (CONFIGURED, F0) | DB backups (not read) | both |
| Rollback | stop selecting the store; bound runs park `unknown`; repo archived, not deleted | disable endpoint; content stays in DB | both |
| Leak surface added | none public; Forgejo is already the source host | private content now in a DB that also serves tenants; new retention class | public digest enables guess-and-confirm on short or low-entropy content unless keyed (HMAC), and reveals existence and timing |
| New trust boundary | none beyond F1's (agent to Forgejo already required to read source) | mctl-api holds private-source-derived content | both |
| GitHub byte-identity for unbound issues | kept: `GitHubGitopsStore` is today's code | kept | kept |
| Estimated effort (estimate) | 10-15 days across 3 repos | 15-22 days, mctl-api heavy | 16-24 days |

Why (a):
- It keeps the git-native contract. The pure digest functions are reused, and the CWFT keeps
  being the only writer.
- It adds no new trust boundary beyond the one F1 already needs.
- It keeps every private byte on the same host as the private source it was derived from.

The residual cost is a second enumerator for reconcile, plus Forgejo as a single replica (an
outage parks bound runs `unknown`).

### 3. Fail-closed semantics

- Bound run selection happens once, at loop start, from the binding. The selected store kind is
  recorded in the loop state. A missing or unreadable binding for a run that started bound parks
  `unknown`.
- `ForgejoPrivateStore` raises a typed `StoreUnknown` on transport errors and non-2xx. A 404
  counts as absent only for a path at a resolved commit, mirroring `_read_file_at`. The F0
  warning on `pr_state.py:179-190` applies: a 404 caused by lost access is not proof of absence.
- The write path resolves its remote from the store object only. A guard compares the resolved
  remote host and repository with the public GitOps identity (`GITOPS_REPO`) and refuses on
  equality for any bound run.
- Tests the next slice must add (specified here, not written):
  - T-fc-1: a bound run whose store configuration points at the public GitOps repo is refused
    before any write.
  - T-fc-2: a store read raising a transport error parks `unknown`, and no comment or public
    write happens.
  - T-fc-3: an unbound run produces the same digest, path, comment body and PR body as the golden
    vectors taken at the pinned SHA.

### 4. Identity and authority (draft)

- Read: a Forgejo bot in a read-only team scoped to the store repository. The investigator,
  implementer and shepherd pods use it, along with the decide page if it reads content.
- Write: a separate Forgejo bot in a single-repository write team, used only by the investigate
  and approve CWFTs, under a dedicated mutex. It is never mounted in the Temporal worker, which
  keeps the existing "worker holds no write credential" rule.
- Scoped tokens (mctlhq/mctl-api#218) would let mctl-api mint short-lived, per-execution read
  tokens. The deploy-key bypass (mctlhq/mctl-gitops#2543) must not be extended to the private
  store. The current state of both is NOT_RUN in this run.
- Credential names are recorded as "needs private appendix".

### 5. Provider data handling (draft)

| Path | Provider | Control today | Gate |
|---|---|---|---|
| Investigator, implementer, shepherd agent runs (Claude Agent SDK in CWFT pods) | Anthropic | model policy (`config/model-policy.yaml`) selects models, not data classes; no private-data control | D1 of mctlhq/mctl-agents#1174 (provider policy, default deny; mctlhq/.github#426 W4 is a candidate mechanism); egress enforcement mctlhq/mctl-gitops#2159 (NOT_RUN here) |
| Shepherd `review_findings_normalize` | Anthropic | same | same |
| `claude[bot]` review on GitHub PRs | Anthropic via GitHub App | org app installation (not read) | mctlhq/.github#414 |
| `chatgpt-codex-connector[bot]` review | OpenAI via GitHub App | org app installation (not read) | mctlhq/.github#414 |
| Operator Codex handoffs | OpenAI | unknown | NOT_RUN |

Rule carried from F0: until an approved provider-policy entry exists for the repository class and
the provider, no private-derived content is sent to any provider (F0 oracle 22). The contract is
owner decision D1 of mctlhq/mctl-agents#1174: a versioned policy per repository class, default
deny, with a separate permission per provider. mctlhq/.github#426 W4 is a candidate mechanism for
it, not the decision.

### 6. Threat model (draft)

| Threat | Channel rows | Control in (a) | Oracle |
|---|---|---|---|
| Bound proposal written to public gitops | 1, 2, 3 | store selected by binding; public-remote guard | O1, O2 |
| Fallback to public store on outage | 1, 20 | typed `StoreUnknown`, park `unknown` | O3 |
| Comment or PR body reveals private path or content | 4, 7 | templated bodies with `sb_` id only for bound runs | O4 |
| Error text carries private repo name or path into logs or Temporal | 10, 11, 12 | error text names store kind and `sb_` id only | O5 |
| Public digest allows content confirmation | 15, (c) | no digest on public surfaces; Telegram `xd` omitted or keyed for bound runs | O6 |
| Private content sent to a provider without decision | 24, 25 | provider-policy gate (D1 of mctlhq/mctl-agents#1174) | O7 |
| Store write credential reaches worker or PR code | identity | credential only in CWFT steps; never in worker | O8 |
| Binding revoked mid-run | all | treated as bound; park `unknown` | O9 |
| Rollback deletes evidence | store | archive, never delete; tombstone binding | O10 |

### 7. Acceptance oracles (for the future implementation)

- O1. A bound run writes no file under the public `agents-state/` tree. A diff of public GitOps
  before and after the run is empty for that issue.
- O2. A bound run whose store configuration resolves to the public GitOps repository is refused
  before any write.
- O3. A Forgejo timeout or 5xx during read, write, digest or flip parks `unknown`. No comment is
  posted and the public store is not touched.
- O4. Every issue comment and PR body of a bound run matches a fixed template containing only the
  `sb_` id, the workflow id and closed-vocabulary status.
- O5. Worker and CWFT log lines and Temporal failure messages of a bound run contain no private
  repository name or path. This is checked against a synthetic canary string.
- O6. No content digest of a bound proposal appears on a public surface or in a third-party
  notification.
- O7. Without an approved provider-policy entry for the repository class and provider (D1 of
  mctlhq/mctl-agents#1174, default deny), a bound run makes no model call over private-derived
  content.
- O8. The rendered worker pod spec mounts no private-store write credential.
- O9. A binding revoked after start leads to `unknown`, never to the GitHub default.
- O10. For an unbound issue, path, slug, digest, comment body, PR title and body, and workflow id
  equal the golden vectors (F0 section 6 plus the values at this pin).
- O11. The existing GitHub DevLoop regression suite passes unchanged.

### 8. Estimate and decomposition (all numbers estimated; nothing measured)

| Slice | Scope | Repos | Estimate | Rollback |
|---|---|---|---|---|
| S0 | this spike report | mctl-agents (docs) | 2-3 days | revert docs PR |
| S1 (smallest next slice) | `ProposalStore` protocol with `GitHubGitopsStore` wrapping today's readers byte-identically, golden vectors, public-remote guard test (T-fc-1, T-fc-3); no Forgejo code | mctl-agents | 3-4 days | revert; no runtime change |
| S2 | private store repository, read-only and write bot teams, NetworkPolicy admission | mctl-gitops | 2-3 days | remove team and policy; archive repo |
| S3 | `ForgejoPrivateStore` reader/writer, CWFT store selection, fail-closed parks | mctl-agents, mctl-gitops | 4-6 days | stop selecting the store; bound runs park `unknown` |
| S4 | decide page link/digest for bound grants, binding-to-store field | mctl-api | 2-4 days | feature off |
| S5 | channel remediation: templated comments/PR bodies, error text scrubbing, `xd` omission, snapshot locator policy | mctl-agents, mctl-api | 4-7 days | per-change revert |
| S6 | synthetic E2E on a synthetic private repo (oracles O1-O11) | all | 3-5 days | n/a |

Dependency map:
- S1 -> S3 -> S6.
- S2 -> S3.
- S4 depends on F0's source-binding store, which is owned by mctl-api with the final owner still
  open.
- S5 can start after S1.
- All of S3-S6 are gated on the provider policy (D1 of mctlhq/mctl-agents#1174) and on F1 GO.

Ownership: mctl-agents (store, guards, templates), mctl-gitops (repository, teams, policies,
CWFTs), mctl-api (decide page, bindings).

Measured in this run: the four `PROPOSAL_DIGEST_FILES`, the reader and writer sites cited above,
and the worker image tag `1.117.5`. Everything else is estimated.

## Alternatives

- **(b) MCTL_API_STORE.**
  - Gains: the decide page and the grant live next to the content, and the flip could be atomic
    with the decision.
  - Dropped because:
    - it moves private-source-derived content into a multi-tenant control-plane database with a
      retention class that has not been reviewed;
    - every file-based reader (implementer, shepherd, human input, reconcile) would have to be
      rewritten;
    - the digest must be re-proven byte-identical with `content_digest_of`.
  - It stays the fallback if Forgejo availability proves unacceptable.
- **(c) HYBRID_OPAQUE_REFERENCE.**
  - Gains: the public sweepers keep seeing a record.
  - Dropped because:
    - a public digest of short private text can be confirmed by guessing, unless it is keyed;
    - a public stub reveals existence and timing;
    - two stores need a two-phase write whose divergence is a new `unknown` state.
  - It costs more than (a) and leaks more.
- **Keeping private proposals in public gitops with redaction.** Rejected. The proposal is a
  summary of source by design, and redaction cannot be proven complete.

## Platform impact

- This issue changes nothing at runtime: one docs file in mctl-agents. No migration, no
  configuration change, no resource impact.
- Risks of the deliverable itself:
  - The report could leak by citing concrete names. Mitigation: the sanitization rule applies, a
    grep check is planned (task 6), and an opaque "needs private appendix" label is used.
  - The matrix could overstate safety. Mitigation: NOT_RUN for every unobserved row, and no
    LIVE_* status at all.
- Risks for the future slices are listed in the threat model.
- Backward compatibility: every future slice keeps unbound GitHub issues byte-identical (O10,
  O11).

## Open questions

- Whether the decide page renders content or only a digest and link (this design assumes link
  and digest).
- The current state of mctlhq/mctl-api#218, mctlhq/mctl-gitops#2543, mctlhq/mctl-gitops#2159,
  mctlhq/.github#426 W4 and mctlhq/.github#414. None was read in this run (NOT_RUN).
- Retention of the Argo log archive, Temporal history and the tracing backend (NOT_RUN; private
  appendix).
- Whether the Telegram notifier is enabled in production. No key was found in the worker values
  read; the result is NOT_RUN, not "disabled".
- Location and retention of operator handoff files (NOT_RUN; owner statement needed).
- How the reconcile sweep should treat bound proposals: a second enumerator, or loop-owned
  reconciliation.
