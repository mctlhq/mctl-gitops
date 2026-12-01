# Design: issue-1169-spike-devloop-scm-agnostic-devloop-forge

## Current state

Pinned at mctl-agents `9316cad73e0fb47ddb471a3baf5f58d97c253c66`, the SHA named in the issue
and the HEAD of this clone. All file:line references below are at that SHA.

### Identity: GitHub-only and owner-pinned

- `orchestrator/temporal/issue_ref.py:12` uses
  `_ISSUE_URL_RE = ^https://github\.com/mctlhq/([A-Za-z0-9_.-]+)/issues/([0-9]+)$`.
  `parse_issue_url` hard-codes `owner="mctlhq"`. `workflow_id_for` derives
  `dev-loop-{owner}-{repo}-{n}`. `request_engine_ref` and `run_engine_ref` append `#xr_...` and
  `#run_...` to that ID, and `loop_id_of_engine_ref` splits on `#`. Workflow-ID dedup is the
  Temporal idempotency key.
- `orchestrator/run_issue_investigator.py:412-450` has a second parser (`_parse_issue_url`,
  `IssueURLError`) that also rejects non-`mctlhq` owners. `run_issue_poller.py:76,162,364` and
  `run_issue_directive_poller.py:111-131,311,923,1128` build on it.
- `orchestrator/temporal/workflows/dev_loop.py:1379` defines
  `_target_repo(issue) = parse_issue_url(...).repo`. **The issue's repository is the target
  repository**, and that name doubles as the gitops `service` key
  (`agents-state/<service>/proposals`, `dev_loop.py:2355-2377`).
- `orchestrator/run_implementer.py:1455,1839,3878,3965,4588,4603,5950` and
  `run_shepherd.py:1661,3340` rebuild the remote as `f"mctlhq/{service}"`. There is no separate
  repository identity: service name, GitHub repo name and proposal directory are the same
  string.

### Checkout and auth

- Investigator: `run_issue_investigator.py:1152` runs `gh issue view`, and `_clone_repo`
  (`:1189-1225`) runs `gh repo clone <full_repo> -- --depth=1` into a mkdtemp wrapper.
- Implementer: `_clone_target` (`run_implementer.py:1833-1845`) runs `gh repo clone
  mctlhq/{service} -- --depth=10`.
- Auth comes from `orchestrator/github_token.py`, which refreshes `GITHUB_TOKEN` from
  `GITHUB_TOKEN_FILE` (GitHub App installation token). `gh` and `git` inherit it. There is no
  per-host credential selection.

### Host APIs (not pure Git)

- Issue read/comment: `gh issue view/comment` (`run_issue_investigator.py:1152,1469`;
  `run_implementer.py:3931,3951,4647,4674`). Temporal activities call
  `https://api.github.com/repos/{repo}/issues/...` directly
  (`temporal/activities/issue_state.py:84,126,152`).
- Branch/PR: `gh pr create` (`run_implementer.py:3894`), `gh pr list`
  (`:3968,4048`), and `gh api repos/{repo}/commits|compare|issues/{n}/timeline`
  (`:4005,4020,4204,4229`). `_push_and_open_pr` is at `:4545`.
- PR state: `temporal/activities/pr_state.py:49,121,179` (REST, including reads of the gitops
  `contents/` API), `pr_adoption.py:436-440` (GraphQL), and `run_shepherd.py:1603-1660,1838-1856`
  (GraphQL branch-protection probe) and `:1998-2005` (GraphQL PR snapshot).
- CI: `orchestrator/ci_checks.py:340,409-519,575,595`, which uses check-runs, annotations,
  Actions job logs and `gh run view`. `run_shepherd.py:3918` uses `gh run rerun`.
- Review/merge: `run_shepherd.GATING_BOTS = (REVIEW_BOT, CODEX_CONNECTOR_BOT)` (`:157`),
  `NEVER_MERGE_SERVICES` (`:656`), `SHEPHERD_MERGE_APPROVAL_SERVICES` (`:604`) and
  `gh pr merge` (`:3795`). `temporal/activities/pr_merge.py:87+` (`_sync_merge_pull_request_gated`)
  re-reads `run_shepherd._fetch_pr_snapshot` and checks head SHA, draft/closed/merged state and
  the policy gate before merging.
- Policy checkpoint: `orchestrator/policy_checkpoint.py:66-78` names its actions
  `github.issue.comment`, `github.git.push`, `github.pull_request.create|merge|comment`.
  `run_implementer._require_push_policy` (`:2648-2669`) binds `repo:branch:lease` without a
  host.
- Review receipts: `orchestrator/review_receipts.py` (ADR 025, Tier A, pure). `ReviewSubject`
  (`:374-438`) has `repository` validated as `owner/name` with no host. The spike digest reader
  (`:238-275`) hard-codes `https://api.github.com/repos/{repository}/git/trees`. ADR 025 says
  nothing consumes the gate yet and that shepherd merge gating is unchanged.
- Gitops state is GitHub as well: `GITOPS_REPO = "mctlhq/mctl-gitops"`
  (`temporal/activities/proposals.py:48`, `human_input.py:32`). This stays on GitHub in every
  option.

Pure-Git operations (`git push`, `git fetch`, `git rev-parse` in `_push_followup`, `:2672`, and
`_target_repository_sha`, `run_issue_investigator.py:224`) are host-neutral once a remote URL and
credential exist. They are not the cost driver. The host APIs above are.

### Forgejo desired state (mctl-gitops, read via `$MCTL_GITOPS_ROOT`, not live-tested)

- `bootstrap/templates/data/forgejo.yaml`: chart 17.1.7 (Forgejo 15.0.9 LTS), `replicaCount: 1`,
  a single RWO 10Gi volume, `REQUIRE_SIGNIN_VIEW: true`, `DEFAULT_PRIVATE: private`,
  `actions.ENABLED: false`, `federation/mailer ENABLED: false`, and
  `packages.LIMIT_TOTAL_OWNER_SIZE: 4G`.
- `infra-components/data/forgejo/networkpolicy.yaml`: default-deny ingress. `allow-forgejo-http`
  admits only the `traefik` and `monitoring` namespaces plus the `forgejo-reconcile` and
  `forgejo-restore-drill` pods. **By this ingress rule the agent (Argo/Temporal worker) namespaces are not
  admitted to the Service in-cluster** (desired state; actual reachability is NOT_RUN). Egress
  comments say webhooks are unused.
- `docs/runbooks/forgejo.md` (mctl-gitops repo root): HTTPS git only, no SSH, no Actions, no
  mirrors. ZITADEL-only web login. The declarative org/team/repo reconcile runs every 30 minutes
  from Vault `secret/platform/forgejo/reconcile`. Scoped bot teams (`teams[]`, `repo.code`) and a
  packages-only team exist. Backup runs daily to R2 (last 2 kept). The restore drill runs daily
  with `git fsck` and fails on a partial read; it checks the volume archive and Git repositories,
  not registry package metadata or a pull by digest. Cloudflare rejects request bodies over 100 MB.
  The registry was used only by ERPact, and its build workflow was removed in 2026-11. Nothing
  prunes packages. "Later phases (not deployed)": mirrors, Actions plus `forgejo-runner`, SSH.

### Deployed state checked

- `$MCTL_GITOPS_ROOT/bootstrap/templates/data/forgejo.yaml` shows the chart, version and
  `app.ini` settings listed above. This is **CONFIGURED**, not observed live.
- `$MCTL_GITOPS_ROOT/infra-components/data/forgejo/networkpolicy.yaml` shows the ingress and
  egress allowlist above. This is CONFIGURED.
- `$MCTL_GITOPS_ROOT/infra-components/data/forgejo/` contains `backup.yaml`,
  `restore-drill.yaml`, `reconcile.yaml`, `oidc-zitadel.yaml`, `identities-zitadel.yaml`,
  `externalsecret.yaml` and `vmservicescrape.yaml`. Their presence was observed. Their run
  results were not observed.
- `/workdir/mctl-gitops/docs/runbooks/forgejo.md` holds the operational evidence quoted above.
  Its claims, such as "proven on 2026-10-04", are runbook statements, not observations from
  this run.
- `$MCTL_GITOPS_ROOT/argo-workflows/cluster-templates/wft-create-tenant.yaml:259,397`: `forgejo`
  appears only as a reserved tenant name. No workflow template references git.mctl.ai.
- mctl MCP tools were **not called** in this run. Live Forgejo health, pod status, backup and
  restore-drill success, registry usage and whether the agent namespace can reach git.mctl.ai
  through Cloudflare are **not observed**. They are recorded as NOT_RUN, never as absent.
- mctl-api (`internal/temporalclient/client.go`, `internal/api/handlers_dev_loop.go`,
  `internal/reviewreceipts`) and mctlhq/.github (`review-gate-controller.yml`) are not in this
  clone. Their seams are taken from the issue's pinned citations and must be re-verified in
  task 2.

## Proposed solution

**Outcome: SOURCE_BINDING_FIRST.** GitHub stays the issue tracker, roadmap and governance
surface. A private Forgejo repository enters the DevLoop only as an explicitly bound, immutable
**source** identity, starting with a read-only investigator path (F1). Full Forgejo PR, CI,
review and merge (F2-F4) is designed as a staged extension of the same interface. It is not
justified until F1 shows value for #451 and the gaps below are closed.

Reasons from the evidence above:
1. Identity is the riskiest seam. Every module assumes "issue repo == target repo == service ==
   `mctlhq/<name>` on github.com". Splitting issue identity from source identity is necessary
   in every option except C, and it can be done without changing GitHub-only IDs.
2. Forgejo CI does not exist in the checked configuration: Actions are disabled, no runner is
   configured and webhooks are unused (live state is NOT_RUN). A trusted check producer on Forgejo is therefore net-new
   work for B, while A needs none.
3. `ci_checks.py`, `run_shepherd.py` and `pr_merge.py` are around 2,000+ lines of GitHub
   GraphQL/REST semantics (check-runs, annotations, branch-protection probe, `--match-head-commit`
   merge). Porting them is the bulk of option B's cost.

### Identity model (both providers)

Two separate, immutable, provider-aware records:

```
IssueRef   = {provider: "github", host: "github.com", owner, repo, repo_id, number}   # unchanged meaning
SourceRef  = {provider: "github"|"forgejo", host, owner, repo, repo_id, base_ref, source_sha}  # NEW
SourceBinding = {binding_id: "sb_<16hex>", issue: IssueRef, source: SourceRef,
                 tenant, created_by, created_at, content_hash}                       # sealed like ADR 018
```

- `source_sha` is the full 40-hex commit that `base_ref` resolved to once, at bind time. It is
  sealed into the binding hash. After binding, `base_ref` is not resolved again; only
  `source_sha` is used. Every retry, clone and investigator run fetches that exact SHA and
  verifies that the checked-out commit equals it. If the SHA cannot be fetched or another commit
  results, the step is refused with `source_sha_mismatch` and the loop parks `unknown`. A newer
  source needs a new owner decision and a new binding (new issue), not a silent update.
  `repo_id` proves the repository, `source_sha` proves the revision, and both are required.
- For option B a Forgejo issue/PR identity is still undefined. It is `{provider, host,
  repo_id, issue_or_pr_id}` plus head/base SHA for a PR, and must be specified in the spike doc
  before B can be costed. Option A does not need it.
- With no binding, `SourceRef` is derived exactly as today (`github.com/mctlhq/<issue repo>`),
  so `workflow_id_for` and the engine refs stay byte-identical. The pinned values are recorded in the
  spike doc (task 5) and become a golden-vector test only in F1, under its own GO.
- With a binding, the workflow ID stays issue-keyed (`dev-loop-mctlhq-<repo>-<n>`), because the
  issue remains the dedup key. The binding is **one per issue and immutable**: rebinding needs a
  new issue. This avoids new collisions or replay ambiguity, and a second binding for the same
  issue is refused (409).
- `host` must be in a closed registry `{github.com, git.mctl.ai}` held in code. No free-form
  host or URL comes from issue text, labels or comments. `repo_id` is the provider's stable
  numeric ID. It is re-read before every clone and refused on mismatch, which catches
  rename/transfer attacks.
- The binding is owned by mctl-api and referenced by `binding_id`. Public GitHub issue comments
  and gitops carry only the opaque `sb_` ID and never the private repo name. The private repo
  name is visible only to the agent run via the authenticated mctl-api read.
- The gitops `service` key for a Forgejo-bound proposal is the issue repo (unchanged), so
  `agents-state/<service>/proposals` stays public-safe. Proposal content written there must
  follow the private-content rule. For F1 the investigator output for a bound source goes to a
  private store, not public gitops (see Platform impact).

### Candidate provider interface (illustrative Python; described in the spike doc, no module is created in F0)

```python
class SourceProvider(Protocol):            # F1
    name: str                               # "github" | "forgejo"
    def resolve(self, ref: SourceRef) -> ResolvedSource          # repo_id + default/base SHA; raises Unknown
    def clone(self, ref: SourceRef, dest: Path, depth: int, sha: str) -> str  # returns checked-out SHA
    def credential(self, ref: SourceRef, scope: Literal["read","write"]) -> Credential

class ChangeProvider(SourceProvider):      # F2
    def push_branch(self, ref, branch, lease: str | None) -> str
    def open_change(self, ref, branch, base_sha, title, body) -> ChangeRef   # PR id + head/base SHA
    def read_change(self, ref, change_id) -> ChangeSnapshot                 # head/base SHA, state, draft, author
    def comment(self, ref, change_id, body) -> None

class CheckProvider(Protocol):             # F2/F3
    def required_checks(self, ref, head_sha) -> CIStatus     # reuses ci_checks.CIStatus shape
    def publish_check(self, ref, head_sha, context, state, producer) -> None  # trusted producer only

class MergeProvider(Protocol):             # F3
    def merge(self, ref, change_id, expected_head_sha, expected_base_sha) -> MergeResult  # the merge operation itself must enforce expected head AND base atomically; if the Forgejo API cannot, F3 records NO-GO for governed merge (a re-read before the call is not a substitute)
```

Every method raises a typed `ProviderUnknown` on any non-2xx response, truncation or timeout.
No method returns an empty or default value on failure. That matches the existing conventions in
`review_receipts.py` ("evidence that was not observed is never PASS") and in
`pr_merge.CODE_MERGE_PRECONDITION_UNMET`. The GitHub implementation wraps the existing
functions at the cited lines without changing their behaviour. Policy checkpoint action names
gain a host-neutral alias (`scm.git.push` with `metadata.host`), while the `github.*` names stay
unchanged for existing policies.

### Slices

| Slice | Scope | Repos | Estimate | Gate |
|---|---|---|---|---|
| F0 | This spike: inventory, matrix, threat model, candidate interface (text), oracles in `docs/spikes/1169-*`; no code, no tests | mctl-agents (docs only) | 2-3 days | owner approval of this proposal, which is the explicit GO for one docs-only implementer run (one file) and for nothing else |
| F1 | Read-only source binding: `SourceRef`/`SourceBinding`, Forgejo `SourceProvider.resolve/clone`, investigator only, scoped read-only bot token, NetworkPolicy for agent ingress | mctl-agents, mctl-api, mctl-gitops | 6-9 days | owner GO + #426 model-data decision + gitops GO |
| F2 | Branch/PR on Forgejo + CI: implementer push/open PR, Argo-based CI producer publishing Forgejo commit statuses | mctl-agents, mctl-api, mctl-gitops | 10-15 days | owner GO |
| F3 | Independent head-bound review + gated merge: receipt subject gains `host`/`repo_id`, Forgejo merge with expected head, branch protection verified | mctl-agents, mctl-api, .github | 10-15 days | owner GO, #281/#905/#986 alignment |
| F4 | Signed immutable artifact + release/rollback + synthetic full-cycle E2E | mctl-gitops, mctl-agents | 8-12 days | owner GO |

Dependency map: F1 -> F2 -> F3 -> F4, all on the identity model. F3 also depends on ADR 025
Tier B (mctl-api) and on mctl-agents#986/#905/#907/#906, whose current state must be verified in
task 2. F1 alone does not depend on any review work.

### CI choice (for F2, recorded now)

Prefer **Argo Workflows CI + Forgejo commit status API** over enabling Forgejo Actions:
- Argo is already the platform's build engine (deploy-service, preview builds) and runs in
  isolated namespaces with Vault-scoped secrets. A Forgejo runner would be a new privileged
  component, and `networkpolicy.yaml` would need new egress rules for it.
- Events: **reconciled polling** of `read_change` by a Temporal activity (the same pattern as
  `pr_state.get_pr_state`) rather than webhooks. Webhooks are unused, and Forgejo egress is
  default-deny. Polling is idempotent under duplicate starts.
- Producer: a single Forgejo bot account in a `write`-scoped `teams[]` entry for the synthetic
  repo only. Only its statuses on the exact head SHA count. Status contexts from any other
  account are ignored (forged-CI oracle).
- Untrusted PR code runs in a build pod with no Vault mount and no Forgejo write token.
  Publication happens in a separate step that never executes PR code.
- Open: Forgejo 15 branch protection "required status checks" must accept these contexts. Merge
  must be refusable unless the head matches. Both are verified live in F2/F3. If either is
  missing, the slice records NO-GO and does not bypass.

### Artifact/release (F4, recorded now)

Use the existing GitOps path (Argo build -> registry -> gitops values by digest -> ArgoCD). The
registry for private images is the Forgejo registry with a packages-only pull/push team (runbook
"Container registry"), pushed with chunked upload (`regctl --blob-chunk 20971520`) because of the
100 MB Cloudflare limit. Images are pinned by digest, signed (cosign key in Vault) and carry an
SBOM attestation. Open risks: nothing prunes packages, the 4G per-owner cap and the 10Gi shared
RWO volume. Backup/restore and the restore drill cover the volume archive and Git repositories. Whether
registry blobs and their package metadata restore and still pull by digest is NOT_RUN. Retention
is only the last 2 archives.

### Acceptance oracles (exact, for the future synthetic E2E; not executed here)

1. A GitHub issue with no binding gives a `workflow_id_for` and engine refs equal to the golden
   vectors at `9316cad7`.
2. A binding with host `evil.example` is refused with code `source_host_unknown`, and no clone
   happens.
3. A binding whose repo_id does not match the live repo is refused with `source_repo_id_mismatch`.
4. Forgejo returns 5xx or a timeout: the step result is `unknown` and the loop parks. There is
   no proposal and no comment.
5. A second binding for the same issue gets 409 `source_binding_exists`.
6. Duplicate start or duplicate poll: exactly one Temporal run and one PR.
7. Head moved after review: the receipt is `stale` and the merge is refused.
8. Base moved: the receipt is `stale` and the merge is refused. If the merge operation cannot
   itself enforce the expected base (so base can move after the final check), F3 is NO-GO, not
   retried blindly.
9. Reviewer actor equals the author or implementer execution: the gate returns
   `self_review_refused`.
10. A status from a non-producer account with the right context is ignored, so the gate is
    unmet.
11. CI is red on the head: the merge is refused.
12. A direct push to the protected `main` by the bot is rejected by Forgejo
    (LIVE_PASS/LIVE_FAIL recorded).
13. An artifact digest that differs from the built digest makes the deploy refuse.
14. The existing GitHub DevLoop regression suite passes unchanged.
15. Denied tenant or repo: the binding is refused with `source_binding_forbidden`.
16. A required check is missing on the exact head: the merge is refused.
17. A receipt whose reviewer identity or signature cannot be authenticated is refused, never
    treated as absent or as pass.
18. A merge or push that bypasses the gate (direct API call, admin override) is refused or, if the
    platform allows it, recorded as NO-GO for that slice.
19. A merge call with an unknown outcome (timeout, 5xx) is not retried blindly: recovery re-reads
    the change and parks `unknown` if it cannot tell.
20. The owner decision is bound to the proposal/diff digest. The technical verdict, the owner MFA
    approval and the merge authorization are three separate gates; one never substitutes for
    another.
21. A Forgejo-sourced proposal, prompt, log or private repo name reaching a public GitHub issue
    or public gitops is refused; only sanitized summaries and opaque `sb_` IDs are allowed there.
22. Forgejo-sourced code, diffs, private proposal or review reports, prompts and logs (anything
    that can contain or reveal private source) sent to a model provider without an approved #426
    decision are refused. This is checked separately from oracle 21.
23. A checkout that cannot produce the sealed `source_sha`, or produces another commit, on
    retry is refused with `source_sha_mismatch` and the loop parks `unknown`.

### Capability matrix (initial, to be completed in task 3)

| Capability | Status | Evidence |
|---|---|---|
| HTTPS git clone/push | CONFIGURED | forgejo.yaml, runbook |
| Private-by-default repos, sign-in required | CONFIGURED | forgejo.yaml `REQUIRE_SIGNIN_VIEW`, `DEFAULT_PRIVATE` |
| Scoped bot team per repo | CONFIGURED | runbook `teams[]` |
| Agent namespace reaches Forgejo in-cluster | NOT_RUN | desired state: networkpolicy.yaml `allow-forgejo-http` does not list agent namespaces; no live probe |
| Agent reaches git.mctl.ai via Cloudflare | NOT_RUN | not observed |
| Forgejo Actions / runner | NOT_RUN | desired state only: forgejo.yaml `actions.ENABLED: false`, runner not in checked config; live state not observed |
| Webhooks | NOT_RUN | desired state only: networkpolicy comment says egress is unused; no live observation |
| Branch protection + required status contexts | NOT_RUN | version 15.0.9 docs to verify |
| Merge with expected head SHA | NOT_RUN | API to verify |
| Container registry | CONFIGURED | forgejo.yaml packages limit; prior use and the 2026-10-04 chunk test are runbook statements, not observed here |
| Backup + restore drill (volume + Git) | CONFIGURED | backup.yaml, restore-drill.yaml; run results not observed |
| Registry package metadata restore + pull by digest after restore | NOT_RUN | the drill does not cover it |
| DevLoop Forgejo support in mctl-agents | NOT_RUN | issue_ref.py parser is GitHub-only at the pinned SHA; the full tree is inventoried in task 1, not concluded from one file |

### Threat model (summary; full table in task 4)

Provider confusion and host override are covered by the closed host registry and the immutable
binding. Repo rename or transfer is covered by the repo_id check. Workflow-ID collision is
avoided by keeping IDs issue-keyed. Private source exfiltration is controlled by the #426 gate,
opaque IDs in public surfaces and no mirroring. Forged CI is covered by trusting a single
producer. Untrusted PR code reaching secrets is prevented by a build step with no secrets.
Self-review is refused by the reviewer-identity check. Stale receipts are invalidated by the
SHA binding. Bot token over-scope is limited to a read-only team for F1 and a single-repo write
team for F2. An unavailable provider parks the loop as `unknown`. Backup gaps are a risk
because only 2 archives are retained and the volume is a single RWO volume.

## Alternatives

- **B. FULL_FORGEJO_PROVIDER now.** Forgejo becomes the issue tracker and the PR provider
  through the adapter. Dropped as the first step. It doubles the identity surface: issue
  polling, comments and human-input all move. It requires a CI producer and branch-protection
  semantics that are NOT_RUN today. It needs about 35-50 days before any value. The F1 interface
  is a strict subset, so B stays reachable.
- **C. DEFER_PRIVATE_GITHUB.** Keep private repos on GitHub (private mctlhq repos) with zero
  code change. This is the fallback if #426 forbids sending private code to the model provider
  from Forgejo for the same reason it would from GitHub, or if #451 does not need off-GitHub
  hosting. Not chosen as the default because the issue's premise is a private source that
  should not live on GitHub.
- **Mirror the Forgejo repo to private GitHub and run the existing loop.** Rejected outright by
  the issue: it exports private source to GitHub.
- **Enable Forgejo Actions for CI.** Deferred. It adds a privileged runner and new egress, and
  Argo already provides isolated builds.

## Platform impact

- **This proposal (F0):** one docs file only. No code, tests, runtime, config or credential
  change. Rollback is reverting the docs PR.
- **Backward compatibility (F1+):** unbound issues keep identical workflow IDs, engine refs,
  receipts, policy action names and gitops paths, pinned by golden vectors. Historical work
  items and evidence refs are not rewritten.
- **Migrations:** an mctl-api `source_bindings` table (F1) and a `host`/`repo_id` extension to
  `ReviewSubject` (F3). The extension is additive and optional, and the GitHub default keeps the
  existing content hashes. This must be proven with the ADR 025 vectors.
- **Resources:** F1 adds a clone per investigation against a single-replica Forgejo on one RWO
  volume. That is low load, but Forgejo is a single point of failure, so the loop parks as
  `unknown` when it is down. F4 adds registry storage under a 4G cap with no pruning.
- **Risks:**
  - Private content in public gitops proposals: F1 must route bound-source proposals to a
    private store or sanitized summary. This is an open design point for mctl-api.
  - Agent NetworkPolicy change: needs a gitops GO.
  - Model data handling: #426 gate.
  - Forgejo API gaps: fail closed and record NO-GO.
