# Make hotfix agent registry publication explicit and verifiable

## Context

The agent registry is what DevLoopWorkflow reads to choose an agent's image.
`orchestrator/temporal/activities/registry.py::resolve_agent_release` calls
`GET /api/v1/agents/{agent}/resolve?environment=production` (the v1 contract),
and `orchestrator/temporal/workflows/dev_loop.py` passes the resolved
`image_ref` to each run as `agent_image`. That value overrides the CWFT default
`agent_image`. Only one path writes the registry: the "Refresh agent registry"
step of `.github/workflows/release-please.yml`, which runs
`tools/publish_agent_release.py <tag>` and only when
`steps.release.outputs.release_created == 'true'`. While
`.github/release/hold.json` says `hold: true` (as it does now, holding 1.118.0),
release-please cuts no release. A hand-cut hotfix tag (1.117.5) that is then
deployed through mctl-gitops PRs (mctl-gitops#3105/#3106) never reaches that
step. So workers and CWFTs ran 1.117.5 while
`resolve(issue-investigator, production)` still returned 1.117.0, and new
DevLoops ran the old investigator even though the rollout looked healthy. An
operator fixed it with a manual publish and promotion.

The issue asks for an explicit, reviewed, source-pinned hotfix publication path
that reuses `tools/publish_agent_release.py`. Publish and promote must be
separate steps, with a dry run and owner-controlled promotion. The issue also
asks for verification that tells the deployed image, the published registry
version and the active binding apart, so a release cannot report green when
the intended registry update is missing. Deliberate per-agent pins and the HOLD
semantics must stay as they are.

## User stories

- AS a release owner I WANT to publish one or more named agents at an exact hotfix tag without cutting a release-please release SO THAT a hotfix reaches the registry without lifting the HOLD.
- AS a release owner I WANT promotion to be a separate, approved, per-agent step SO THAT publishing never activates a version and no agent is promoted by accident.
- AS an operator I WANT a dry run that shows, for each agent, the exact tag, commit SHA, image digest, prompt hash, binding verdict and current active version SO THAT I can review the change before any registry write.
- AS an operator I WANT a drift check that compares the deployed image, the published versions and the effective resolve per agent, with an allowlist of deliberate pins, SO THAT a missing registry update fails loudly instead of looking healthy.
- AS an auditor I WANT every publication and promotion to record the GitHub actor, the run, the tag and SHA, and the prior active version SO THAT any change can be traced and rolled back to an exact version.

## Acceptance criteria (EARS)

- WHEN an operator dispatches the hotfix registry workflow THE SYSTEM SHALL require an explicit tag, an explicit non-empty list of agent names, an environment and a mode (`dry-run`, `publish` or `promote`), and SHALL refuse a wildcard or empty agent list.
- WHEN the workflow runs in any mode THE SYSTEM SHALL resolve the tag to its commit SHA, compare it with the `expected_sha` input, and stop without any registry write if they differ.
- WHEN the workflow publishes an agent THE SYSTEM SHALL send the version, `git_sha`, `manifest_json` read from the tag's tree, `prompt_hash` from `publish_agent_release.prompt_hash`, `image_repository`, and an `image_digest` that equals both the `expected_image_digest` input and the digest the image registry reports for `ghcr.io/mctlhq/mctl-agents:<tag>`.
- IF the digest observed in the image registry differs from `expected_image_digest`, or cannot be read THEN THE SYSTEM SHALL refuse to publish that agent and SHALL exit non-zero.
- WHEN a publish returns HTTP 409 (version already exists) THE SYSTEM SHALL read the existing version row and treat it as an idempotent success only if `git_sha`, `prompt_hash`, `image_repository` and `image_digest` all equal the intended values, and SHALL report FAILED otherwise.
- WHILE in `publish` mode THE SYSTEM SHALL NOT call the releases (promotion) route.
- WHEN the workflow runs in `promote` mode THE SYSTEM SHALL wait for approval of the protected GitHub Environment `agent-registry-promote` before it obtains a publisher credential.
- WHEN promoting an agent THE SYSTEM SHALL require a matching binding from `check_binding_hash.evaluate_promotion`, an existing published row equal to the intended provenance, and a current active version equal to that agent's `expected_current` input. If any of these fails, that agent is refused.
- WHEN a promotion call succeeds THE SYSTEM SHALL read back the effective resolve for that agent and environment and SHALL report FAILED unless the resolved version equals the promoted version and the resolved image reference names the published digest.
- IF one agent fails or is refused THEN THE SYSTEM SHALL still process the remaining agents independently and SHALL exit non-zero after all of them have been reported.
- WHILE `.github/release/hold.json` on `main` is not an explicit `hold: false` THE SYSTEM SHALL refuse to publish or promote any tag whose version is greater than or equal to the version in `.release-please-manifest.json` on `main`, and SHALL never read-modify the hold file.
- THE SYSTEM SHALL never print or write the publisher token, the Vault token or the OIDC JWT to logs, the job summary or annotations.
- WHEN the release-please "Refresh agent registry" step completes THE SYSTEM SHALL run the same effective-resolve verification for every agent it promoted and SHALL fail the step if any resolve does not match.
- WHEN the registry drift check runs THE SYSTEM SHALL report, for each agent, the deployed image (CWFT `agent_image` and worker `image.tag`/`image.digest` read from mctl-gitops), the effective resolve, and the allowlisted pin if there is one. It SHALL exit 1 when an agent's resolve differs from the deployed tag and that agent has no pin, and exit 2 when a source could not be read.
- WHILE an agent is listed in the deliberate-pin allowlist with a version and a reason THE SYSTEM SHALL accept that agent's resolve only at exactly that version.
- WHEN any job in the workflow writes the job summary THE SYSTEM SHALL record the GitHub actor, run URL, tag, SHA, digest, per-agent outcome and the prior active version of each promoted agent.

## Out of scope

- Any actual workflow dispatch, registry write, promotion, deployment or HOLD change. This proposal only designs the tooling.
- Writing v1alpha2 ReleaseBindings (`mctl_bind_agent_release`). DevLoop reads the v1 resolve, so this path manages v1 publish/promote only. v1alpha2 state is reported read-only when it can be read.
- Building or tagging images. The hotfix tag and its image must already exist (built through mctl-gitops `release-deploy.yaml`).
- Changing the reviewed two-PR worker rollout in mctl-gitops or `release-gates.yaml`.
- Changing DevLoop decide-page approval of proposals.
- A second registry mechanism or a new mctl-api endpoint, except the read-scope question below.

## Open questions

- The publisher principal (`secret/data/platform/mctl-api/registry-publisher`) is described as "confined to the three publication routes". The read-back needs `GET /resolve` and `GET /versions`. If mctl-api does not let that principal read them, the publisher scope needs a read-only widening (mctl-api change), or a separate read-only token. Proposed: widen the publisher to the two GETs, since they disclose nothing secret. This needs confirmation.
- The Vault JWT role `mctl-agents-release` is bound to `release-please.yml`. The new workflow needs its own role (proposed: `mctl-agents-registry-hotfix`, bound to the new workflow file and to the `environment` claim `agent-registry-promote` / `agent-registry-publish`). That is a Vault/mctl-gitops change outside this repo.
- Who are the required reviewers of the `agent-registry-promote` GitHub Environment? Proposed: repository admins only (the release owners), with self-review prevented.
- The operator reported "binding gate revision 13" for the manual fix, which suggests a v1alpha2 binding was also touched. Should the hotfix path eventually append v1alpha2 binding revisions too? Proposed: no for now. Report them read-only and decide later.
- `mctl_resolve_agent` and `mctl_list_agent_versions` were refused in this investigation run (outside its scope), so the current registry rows could not be observed here. The issue states that production resolve was restored to 1.117.5 at 21:41:04Z.
