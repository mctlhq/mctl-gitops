# Argo Workflows kinds and Argo CD server-side diff

## What went wrong

From the Argo CD 3.6.2 upgrade (2026-11-21) until #3076 (2026-11-29), Argo CD
reported `argo-workflows-config` as Synced and applied nothing to it. That app
uses `ServerSideApply=true` and `ApplyOutOfSyncOnly=true`. The CRDs of
ClusterWorkflowTemplate, CronWorkflow, WorkflowTemplate, Workflow and
WorkflowTaskSet declare `spec` as `x-kubernetes-map-type: atomic` with
preserve-unknown-fields. For those objects the client-side structured-merge
diff predicted the old live spec, so an out-of-sync object read as in sync.
The live mctl-agents CWFTs stayed on 1.117.1 after git moved to 1.117.2.

The fix is the annotation
`argocd.argoproj.io/compare-options: ServerSideDiff=true,IncludeMutationWebhook=true`,
which diffs through a server-side dry-run apply. Where it lives:

| App | Where the annotation is | PR |
| --- | --- | --- |
| `argo-workflows-config` (42 files under `platform-gitops/argo-workflows`) | `metadata.annotations` | #3076 |
| ApplicationSet `tenants` (`preview-reaper` CronWorkflow in `helm-charts/tenant`) | `spec.template.metadata.annotations` | #3079 |

## Static guard (every PR)

`scripts/validate-argo-workflows-ssd.py` runs in `validate-manifests`. It
renders the bootstrap chart and fails when

- an Application or ApplicationSet whose source path holds a top-level
  Argo Workflows `kind:` lacks `ServerSideDiff=true`, or
- such a file is covered by no app source path. The guard cannot speak for
  it, so that counts as a failure, not a pass.

`--selftest` shows it green on the converged layout and red on each mutation
(missing annotation on either app, `ServerSideDiff=false`, an uncovered file,
a templated path).

What the static guard cannot prove: that Argo CD actually computes the diff
correctly at runtime. For that, use the live check below.

## Controlled live check

Run this after an Argo CD upgrade, after a change to an app's compare options,
or whenever a CWFT or CronWorkflow seems stale. It needs only read access plus
one normal reviewed PR.

1. **Baseline, read-only.** For each app in the table:
   `argocd_get_application_managed_resources` (or the UI) shows every
   ClusterWorkflowTemplate and CronWorkflow with `targetState` equal to
   `predictedLiveState`, and the app is Synced/Healthy. Record the live
   image or label of one marker object, e.g.
   `kubectl get cwft mctl-agents-implement -o jsonpath='{..image}'`.
2. **Real change, normal PR.** Pick the next legitimate change to a file the
   app deploys, such as an image bump in a `cwft-mctl-agents-*.yaml` or a
   change to `helm-charts/tenant/templates/preview-reaper.yaml`. Do not create
   a dummy change only for the test.
3. **Red before green.** After the merge, before or during the next sync,
   the changed object must show **OutOfSync** in managed resources, with
   `predictedLiveState` different from the live object. If it stays Synced
   while git and live differ, the bug is back: stop and compare against
   `kubectl apply --server-side --dry-run=server -f <rendered file>`.
4. **Applied.** After the sync, the marker object shows the new value live,
   and the app is Synced/Healthy with no permanent drift.
5. **Tenants.** For a `preview-reaper` change, step 3 must hold for each of
   the `tenant-*` apps. A change that renders identically for a tenant
   correctly stays Synced there.

Status on 2026-11-29: step 4 was observed for `argo-workflows-config` (13 CWFTs and the
`mctl-agents-daily` CronWorkflow applied at 10:53:16Z). For the tenants, steps
1 and 4 hold; step 3 waits for the next real `preview-reaper` change.

## Rollback

Removing the annotation brings back the false Synced. If server-side diff
itself misbehaves, remove `ApplyOutOfSyncOnly=true` from the affected app
as well, so every sync applies all objects. Do that only as a temporary
measure and in a reviewed PR.
