# mctl-gitops

GitOps repository. ArgoCD source of truth for the entire mctl platform.

## Stack
- Kubernetes manifests, Helm charts, Argo Workflows, Terraform
- ArgoCD watches this repo and reconciles cluster state

## Conventions
- YAML: 2-space indentation
- Helm templates: use `{{- ... }}` for whitespace control
- No hardcoded secrets — use Vault + ExternalSecrets
- Every platform change = a git commit here
- Comments explain non-obvious configuration, not what the YAML does

## Structure
- `platform-gitops/bootstrap/` — App-of-Apps bootstrap (ArgoCD entry point)
- `platform-gitops/services/` — per-tenant service values: `admins/`, `labs/`
- `platform-gitops/argo-workflows/cluster-templates/` — ClusterWorkflowTemplates and CronWorkflows
- `platform-gitops/helm-charts/` — internal charts: `base-service`, `tenant`
- `platform-gitops/backstage/templates/` — Backstage scaffolder templates
- `infrastructure/k3s-preview/` — Terraform: preprod cluster on Hetzner (kube-hetzner module)
- `cli/mctl/` — Go CLI tool

## Key Paths
- `platform-gitops/bootstrap/templates/bootstrap/applicationset-apps.yaml` — App-of-Apps ApplicationSet
- `platform-gitops/helm-charts/base-service/` — chart used by every deployed service
- `platform-gitops/argo-workflows/cluster-templates/wft-deploy-service.yaml` — deploy workflow
- `platform-gitops/argo-workflows/config/vault-auth.yaml` — Vault auth for Argo Workflows

## Active Plans
- `docs/plans/github-first-implementer-pr-lifecycle.md` — phased rollout
  that makes GitHub authoritative for implementer PR lifecycle state

## Branch Protection Exception — Automated Bot Commits

The org-wide hard rule ("NEVER commit directly to main") does not apply to
two GitHub Actions workflows in this repo, which are designed to push
directly to `main` with no PR:

- `gitops-bump.yaml` — bumps `image.tag` in a service's `values.yaml` after
  a source-repo build succeeds.
- `release-deploy.yaml` — bumps `image.tag` after `mctl_deploy_service` /
  a release tag.

This is intentional: both push with a write deploy key that only the
`gitops-bump` environment holds (released to jobs on `main` only; deploy
keys are the bypass actor on the `main-protection` ruleset) and only ever
touch a single `image.tag` field, which is
the same class of change the human "trivial changes — merge immediately"
rule already allows to skip review. Requiring a PR (and therefore a human
or Claude review) for every automated image bump would add review latency
to the deploy path without a corresponding safety benefit.

Everything else — any change to templates, RBAC, resource limits, secrets
wiring, or ApplicationSet/Application specs — still goes through a feature
branch and a PR, reviewed by `claude-review.yml` and validated by
`validate-manifests.yml`, same as any other repo.

## Merging PRs — merge queue

`main` merges through a merge queue (ruleset `main-protection`, since
2026-11-15, mctlhq/.github#351). Required checks no longer need the PR
branch to be up to date with `main`, so do not "update branch" to chase
BEHIND. Once the PR is approved and green, enqueue it with the GraphQL
`enqueuePullRequest` mutation, passing the PR node id
(`gh pr view <N> --json id`) and `expectedHeadOid` set to the reviewed head.
`gh pr merge` does not work here: on a queued branch it goes through
auto-merge, which this repository has turned off (`allow_auto_merge: false`).
The queue always merges with a merge commit; never use `--admin`.

The queue builds `gh-readonly-queue/main/pr-<N>-<sha>` and runs the
required checks on that commit: `validate`, `reserved-hosts` and
`cloudflare-plan`, through their `merge_group` triggers. A queue entry whose
checks do not report within 120 minutes is removed from the queue.
`agy-formal-review` stopped being a required check on 2026-11-29
(mctlhq/mctl-gitops#3096).

## Common Operations

### Deploy a new image tag
Use `mctl_deploy_service` MCP tool or the `release-deploy.yaml` GitHub Actions workflow.
Manual: edit `platform-gitops/services/<team>/<service>/values.yaml`, bump `image.tag`.

### Add a new service
1. Copy an existing `platform-gitops/services/<team>/<service>/` directory
2. Update `values.yaml`: `image.repository`, `image.tag`, `ingress.host`, resource limits
3. Add `catalog-info.yaml` for Backstage
4. ArgoCD picks it up automatically via the ApplicationSet

### Add a new tenant
Use the Backstage scaffolder template at `platform-gitops/backstage/templates/create-tenant/`
or run the `wft-create-tenant` workflow directly. A tenant's Argo CD RBAC
lives in its own `platform-gitops/argocd/rbac/tenants/<tenant>.csv` (one
file per tenant), assembled into `argocd-rbac-cm` by
`platform-gitops/argocd/templates/argocd-rbac-cm.yaml` — not in
`platform-gitops/argocd/values.yaml`, which now only holds the base policy.

### Update Argo Workflow templates
After merging, wait ~3 min for ArgoCD to sync before triggering a workflow —
Argo snapshots templates at submit time.

## Secrets Management

Tenant services (`platform-gitops/services/<team>/<service>/`) follow this pattern:
1. Secret lives in Vault at `secret/data/teams/<team>/<service>/<key>`
2. An `ExternalSecret` in `platform-gitops/services/<team>/<service>/` references the Vault path
3. The ESO operator syncs it to a Kubernetes Secret in the tenant namespace

Platform components (Applications rendered by root-app from
`platform-gitops/bootstrap/`, with manifests under
`platform-gitops/infra-components/`) keep their secrets at
`secret/data/platform/<component>` and read them through the `vault-backend`
ClusterSecretStore, as `infra-components/data/forgejo/externalsecret.yaml`
does. That store cannot read a `teams/` key: its Vault policy,
`infrastructure/k3s-preview/cluster-bootstrap/vault-config/vault-policy-external-secrets-read.hcl`,
grants `secret/data/platform/*` only.

Never put secret values in YAML. GitHub Actions authenticates to Vault with
OIDC JWT (`id-token: write` + `auth/jwt` role `github-actions`), not a
long-lived `VAULT_TOKEN`.

For which repos/workflows can read the `mctl-agents` GitHub App's raw
signing key (`AGENTS_APP_PRIVATE_KEY`), see
`docs/runbooks/agents-app-secret-exposure.md`.

For how agent pods receive credentials (the `github-token` file delivery,
the inventory and its CI validator, and rollback), see
`docs/runbooks/agent-credential-delivery.md`.

For which mctl-agents surfaces run under the ADR 014 policy checkpoint and
which are known gaps, see `docs/runbooks/policy-checkpoint-coverage.md`.

For the agent egress proxy and its staged rollout, see
`docs/runbooks/mctl-agents-egress.md`.

For the agent compute ResourceQuota in `argo-workflows` (enforcement pending
#2299), see `docs/runbooks/agent-compute-quota.md`.

For the GitHub Code Scanning webhook receiver (SecurityFinding ingestion),
its secret, rotation and rollback, see
`docs/runbooks/security-finding-ingestion.md`.

For approving a proposal by hand now that `mctl-agents-approve` requires the
reviewed content digest, see `docs/runbooks/proposal-approval-content-digest.md`.

For which control-plane failure paths (etcd, apiserver, admission) are
monitored and which are gaps, see `docs/runbooks/control-plane-failure-paths.md`.

For RedLoop Gate 4 (Rules of Engagement, stop conditions, kill-switch order,
the DAST edge-exception proposal) see `docs/runbooks/redloop-gate4-roe.md`,
and for the one-shot egress proof see `docs/runbooks/redloop-egress-probe.md`.

For the inert Glovo M1 staging package, its P1/P2 gates, kill switch and
rollback, see `docs/runbooks/glovo-m1.md`.

For the C2 cutover plan of the Glovo hosted service (flip order, ingress and
edge, capacity, the owner's Vault steps), see `docs/runbooks/glovo-c2-cutover.md`.

For the CI check that rejects new in-cluster dependencies on public MCTL
hostnames and its allowlist, see `docs/runbooks/public-endpoint-dependencies.md`.

For how an in-cluster caller reaches another platform service by its Service
URL instead of a public `*.mctl.ai` host (convention, plaintext threat model,
per-caller contract, the #3279 caller table), see
`docs/runbooks/in-cluster-service-discovery.md`.

For the M1 design that takes mctl-api to Argo CD over authenticated internal
TLS, without moving the live URL, see `docs/runbooks/argocd-internal-api.md`.
`ARGOCD_URL` stays `https://ops.mctl.ai` until a later migration GO.

## Terraform (k3s-preview cluster)

See `infrastructure/k3s-preview/README.md` for full runbook.
Quick ops: `source ./tfenv.sh` (exports `TF_VAR_*` from the macOS Keychain;
there is no `terraform.tfvars`) then `terraform plan` / `terraform apply`.
State backend: Cloudflare R2 bucket `mctl-terraform-state`, key `k3s-preview/terraform.tfstate`.

## Testing & Validation

```bash
# Helm lint internal charts
helm lint platform-gitops/helm-charts/base-service
helm lint platform-gitops/helm-charts/tenant

# Dry-run a service template render
helm template test platform-gitops/helm-charts/base-service \
  -f platform-gitops/services/labs/mctl-telegram/values.yaml

# Terraform validate (no credentials needed)
cd infrastructure/k3s-preview && terraform validate
```
