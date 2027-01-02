# Move cert-manager from the kube-hetzner module to Argo CD

Status: proposed, design only. Nothing here has been applied.
Facts were read from `origin/main` and from the live cluster on 2027-01-02.

## Recommendation

Do it, as a handover in place: Argo CD takes over the running objects, and
nothing is uninstalled or reinstalled. The controller pods keep running, and
Certificates, issuers, CRDs and TLS Secrets are not touched.

The one dangerous step is removing the k3s `HelmChart` object. Deleting it the
ordinary way runs `helm uninstall`. It must first be marked unmanaged, and
the procedure must be rehearsed on a throwaway cluster (gate 0).

## Current state

| Item | Where |
| --- | --- |
| Chart v1.21.4 | `HelmChart kube-system/cert-manager`, written by kube-hetzner 2.19.1 |
| Values `crds.enabled`, `crds.keep` | module default |
| Resource requests and limits | `extra-manifests/cert-manager-helmchartconfig.yaml.tpl` |
| `ClusterIssuer` `letsencrypt-prod`, `letsencrypt-staging` | `extra-manifests/letsencrypt-{prod,staging}.yaml.tpl` |
| `letsencrypt-http01` | template exists, is not listed in the kustomization, is not in the cluster |
| DNS-01 token Secret | already Argo CD: `core-infra/cert-manager-dns01.yaml` (ExternalSecret) |
| Helm release | `cert-manager` in namespace `cert-manager`, Secret storage |

Live: 45 of 45 Certificates Ready (39 created from Ingress annotations, 6
standalone); 39 use `letsencrypt-prod`, the rest use namespaced self-signed or
internal CA Issuers. The next scheduled renewal is 2027-01-03 14:00 UTC.

The v1.21.4 chart rendered with the values above matches all 46 non-hook
objects in the cluster (every rendered field is present and equal). The only
extra object is the `startupapicheck` post-install hook Job.

## What happens when the module stops managing cert-manager

**Setting `enable_cert_manager = false` removes nothing.**

- The flag only drops `cert_manager.yaml` from the module's `kustomization.yaml`
  (`locals.tf`) and drops `cert-manager` from one wait loop (`init.tf`).
- `kubectl apply -k` does not prune, so the `HelmChart`, its release and the
  namespace stay.
- The flag is not part of `terraform_data.kustomization.triggers_replace`, so
  flipping it should not even rewrite the file on the node. The new list is
  uploaded at the next replacement of that resource, before it is applied.
- The flag has no other effect here: `enable_rancher` is off, and the output
  `cert_manager_values` is computed either way.
- **Flipping it back does not recreate anything either**, for the same reason.
  This matters for rollback.

**Deleting the `HelmChart` runs `helm uninstall`.** The finalizer
`wrangler.cattle.io/on-helm-chart-remove` starts an uninstall Job. In
helm-controller v0.16.27 (bundled with k3s v1.34.12+k3s1), the annotation
`helmcharts.helm.cattle.io/unmanaged` makes both the change handler and the
remove handler skip the object. The finalizer is then **not** removed for you:
it has to be cleared by hand before the delete can finish.

**Objects owned by the `HelmChart`** (the install Job, the `helm-cert-manager`
ServiceAccount, the chart ConfigMap and values) are garbage collected. The
`ClusterRoleBinding helm-kube-system-cert-manager` (`cluster-admin`) has no
owner reference and stays behind, so it is removed explicitly.

## How the certificates survive

- CRDs carry `helm.sh/resource-policy: keep`. Argo CD honours that annotation
  and also never deletes CRDs in a cascading Application delete.
- The Application has **no** `resources-finalizer`, so deleting it orphans the
  workloads. This differs from the other core add-ons, on purpose.
- Auto-sync runs with `prune: false`.
- Certificates and namespaced Issuers are owned by their Ingresses and by
  other Applications; this change does not touch them.
- TLS Secrets have no owner reference to a Certificate (the controller does not
  run with `--enable-certificate-owner-ref`).
- ACME account keys (`issuer-mctl-ru`, `issuer-mctl-ru-staging`) and the webhook
  CA are plain Secrets outside the Helm release. The issuers keep the same
  `privateKeySecretRef` names, so the ACME accounts are reused.

## Target layout

1. `platform-gitops/bootstrap/templates/core-infra/cert-manager.yaml`, an
   Application with two sources:
   - chart `cert-manager` from `https://charts.jetstack.io`,
     `targetRevision: v1.21.4`, release name `cert-manager` (selectors are
     immutable and include the release name);
   - path `platform-gitops/infra-components/core/cert-manager-issuers/` from
     this repository.
2. Values: `crds.enabled: true`, `crds.keep: true`,
   `startupapicheck.enabled: false` (Argo CD would run that hook on every
   sync), and the three resource blocks copied from the `HelmChartConfig`.
3. The two `ClusterIssuer` manifests, copied unchanged, each with
   `argocd.argoproj.io/sync-wave: "1"` and
   `argocd.argoproj.io/sync-options: Prune=false,Delete=false,SkipDryRunOnMissingResource=true`.
4. Sync options: `ServerSideApply=true` (the CRDs are too large for client-side
   apply), `CreateNamespace=true`, plus a retry block.
5. The Application itself carries `Prune=false`, so that `root-app` pruning
   cannot remove it by accident.
6. Add `https://charts.jetstack.io` to `sourceRepos` in
   `projects/project-default.yaml`. Its destinations already include
   `cert-manager` and `kube-system`.

`letsencrypt-http01.yaml.tpl` is unused and is deleted, not migrated. The
DNS-01 ExternalSecret stays where it is; only its comment changes.

## Steps

Every step that changes the cluster needs its own owner approval. Merging an
OpenTofu change applies nothing.

### Gate 0: rehearsal (local, no approval needed for the cluster)

On a disposable k3s of the same version: install the chart through a
`HelmChart`, create a self-signed Certificate, run the handover script below,
then check that no uninstall Job appeared, the pods did not restart, the
finalizer did not come back, and a plain `helm upgrade --install` still adopts
the objects (rollback). **Do not continue if any of these fails.**

### Preconditions for every live step

- All Certificates Ready, no open `Order` or `Challenge`.
- No k3s upgrade and no `cert_manager_version` change for the whole migration.
- The last etcd snapshot is recent.
- Save, outside the repository, the `HelmChart` and `HelmChartConfig` YAML, and
  the `ClusterIssuer`, `Issuer` and `Certificate` objects. No Secrets.

### Step 1: stop the module (PR, then `k3s-preview` apply)

- `enable_cert_manager = false` in `kube.tf`.
- Remove from `extra-manifests/` and from its kustomization: the
  `HelmChartConfig`, both listed issuers; delete the `http01` template.
- Keep `cert_manager_version` and the `local` as they are. Removing the module
  argument changes the trigger value and re-runs the whole base kustomization;
  that is a separate cleanup, if ever.
- Update the README tree and the comment in `cert-manager-dns01.yaml`.

The issuers must leave `extra-manifests` together with the module: on a
from-zero rebuild, `kubectl apply -k` would fail on a `ClusterIssuer` with no
CRD.

Expected plan: only `terraform_data.kustomization_user*` changes, which the
plan guard treats as routine (no `allow_destroy`, no `allow_reprovision`).
`terraform_data.kustomization` must **not** appear; if it does, stop. Live
objects do not change.

Approval: the apply dispatch and the `k3s-apply` environment review.

### Step 2: declare in Argo CD, manual sync (PR merge)

Add the Application **without** `automated`, the issuers and the project
source. `root-app` creates the Application; it stays OutOfSync and changes
nothing in cert-manager. Review the diff in Argo CD. Expected: tracking
annotations only. Any change to a pod template, a selector or a CRD schema is a
stop.

Step 2 comes after step 1 so that a module run cannot recreate the `HelmChart`
on top of Argo CD. Between them, git does not declare the issuers; the live
objects are unaffected, so keep the gap short.

Approval: the merge.

### Step 3: release the HelmChart (manual `kubectl`)

Order matters: annotate, verify, clear the finalizer, delete.

```bash
set -euo pipefail
k() { kubectl -n kube-system "$@"; }

k annotate helmchart.helm.cattle.io cert-manager \
  helmcharts.helm.cattle.io/unmanaged=true
test "$(k get helmchart.helm.cattle.io cert-manager \
  -o jsonpath='{.metadata.annotations.helmcharts\.helm\.cattle\.io/unmanaged}')" = true
k patch helmchart.helm.cattle.io cert-manager --type=merge \
  -p '{"metadata":{"finalizers":null}}'
k delete helmchart.helm.cattle.io cert-manager
k delete helmchartconfig.helm.cattle.io cert-manager
kubectl delete clusterrolebinding helm-kube-system-cert-manager
```

Check: no `helm-delete-cert-manager` Job, the three Deployments unchanged and
not restarted, six CRDs present, all Certificates Ready. Confirm the owned Job
and ServiceAccount are gone.

Approval: explicit, immediately before running.

### Step 4: Argo CD takes ownership (manual sync)

Sync once by hand, without prune or force. Check: Application Synced and
Healthy, no new ReplicaSet, both `ClusterIssuer` objects Ready with the same
ACME account URI as before.

Approval: explicit, before the sync.

### Step 5: enable auto-sync (PR merge)

`automated: {selfHeal: true, prune: false}`.

Approval: the merge.

### Step 6: remove the old release records (manual `kubectl`, after a week)

```bash
kubectl -n cert-manager delete secret -l owner=helm,name=cert-manager
```

This selects by label and reads no data. It stops a stray `helm uninstall`
from acting on objects Argo CD now owns. It is irreversible and ends the
simple rollback, so wait for at least one successful renewal.

Approval: explicit.

## Rollback

| After | How |
| --- | --- |
| Step 1 | Revert the PR and apply. Issuers and `HelmChartConfig` are re-applied. The `HelmChart` never left. |
| Step 2 | Revert the PR. `root-app` would not prune the Application because of `Prune=false`; delete it by hand. No finalizer, so nothing else goes. |
| Step 3 or 4 | Delete the Application if present (no cascade), then apply the saved `HelmChart` and `HelmChartConfig`. Before applying: remove `uid`, `resourceVersion`, `status`, `finalizers` and the unmanaged annotation, and set `failurePolicy: abort` in **both**. helm-controller upgrades the existing release in place. Then revert the step 1 PR. |
| Step 5 | Revert the PR. |
| Step 6 | Recreating the `HelmChart` installs over existing objects; rely on the gate 0 rehearsal, or roll forward in Argo CD. |

`failurePolicy: reinstall`, the current value, turns a failed upgrade into an
uninstall. That is why a rollback must use `abort`.

## Verifying renewals

1. Right after step 4, issue a short test Certificate for a throwaway name with
   `letsencrypt-staging`. This exercises the webhook, the ACME account, the
   DNS-01 token and the `Order` and `Challenge` path. Delete the Certificate and
   its Secret afterwards.
2. Issue one Certificate from a namespaced self-signed Issuer the same way.
3. Watch the next real renewal: `notAfter` moves forward, `status.revision`
   increases, no failed `CertificateRequest`. `CertificateRequest` is excluded
   from Argo CD's view, so use `kubectl`.
4. Before steps 3 to 6, and daily for a week after step 5: every Certificate
   Ready, and none with a `renewalTime` in the past.

Rebuild from zero is covered by design but not tested: `root-app` creates the
Application, and the DNS-01 ExternalSecret and other cert-manager consumers
retry until the namespace and CRDs exist. Add a line about this to the restore
runbook.

## Risks

| Risk | Effect | Mitigation |
| --- | --- | --- |
| `HelmChart` deleted without the annotation | `helm uninstall`: controller, webhook and RBAC removed; CRDs and Certificates stay; no issuance until restored | Gate 0; guarded script; sync in Argo CD restores the objects |
| helm-controller behaves differently live than in source | Same as above | Gate 0 on the same k3s version |
| A module run recreates the `HelmChart` | Two owners, and `reinstall` on failure | Step 1 before everything else |
| Webhook unavailable during the sync | Certificate and issuer writes rejected for a short time | Expected diff has no pod template change |
| Silent renewal failure | Found only when a certificate expires | See below |

The repository has one certificate expiry alert, on public blackbox probes. For
hosts served through a CDN it observes the edge certificate, not the one
cert-manager issued, and no rule uses `certmanager_*` metrics. Adding a scrape
and an alert on Certificate readiness and expiry is worth doing on its own,
preferably before this migration.

## Not in scope

Changing the chart version, moving Traefik or any other module add-on, and
removing the module's `cert_manager_version` argument.
