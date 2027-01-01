# Organization Linux runners

The preprod root chart installs GitHub ARC and its CRDs in the controller
Application, then the mctlhq-linux scale set. The controller watches only
platform-arc-runners. Keep the controller and listener in platform-arc-systems, outside the
job egress policy. A zero idle runner count is expected.

## Before enabling a repository

* GitHub group arc-linux must use selected private repositories only.
  Start with mctl-stackchan. Keep fork contributions on hosted runners.
  Anyone able to edit workflows in an allowed repository can submit jobs.
  Keep privileged jobs, container jobs, services and Docker builds off this pool.
* The mctl-gitops-dispatch installation needs organization Self-hosted runners
  write. The group limits job scheduling, not the authority of the App.
  Holders of its signing key can also obtain its existing Actions permissions.
  On rotation update both github-apps/mctl-gitops-dispatch (private_key)
  and platform/arc/github-app (github_app_private_key, github_app_id and
  github_app_installation_id) in Vault KV secret. Wait for ExternalSecret
  refresh and check listener health before retiring the old key.
* Build linux/amd64 from platform-gitops/images/arc-stackchan, push a new
  private GHCR tag and pin its amd64 manifest digest in core-infra/arc.yaml.
  Check the cluster pull identity can fetch it. Refresh with runner releases.
* Check both Applications are Synced and Healthy, both ExternalSecrets
  are Ready and the listener is running. Verify network policy enforcement
  on the cluster. Jobs need DNS and outbound HTTPS. No API token or Docker
  socket should be mounted. Public HTTPS remains reachable.
* Set repository variable STACKCHAN_RUNNER to mctlhq-linux. Re-run Host
  checks on trusted main, verify the job runner name, test results and
  ephemeral pod deletion. Check Claude review on a trusted PR separately.
  Leave the dedicated Codex review group unchanged.

## Rollback

Restore STACKCHAN_RUNNER to stackchan-macos and rerun queued checks.
Drain jobs before removing a scale set. Delete the scale set via Argo CD
while the controller and credentials are still available for finalizers.
Remove the controller last. Retain shared CRDs if other pools exist.
Namespace pruning requires confirmation.

The child Applications use foreground deletion. Reverse sync waves remove
the pool before controller and credentials. Controller pruning also requires
confirmation because it owns cluster-scoped CRDs. Keep the project scope
in place until both child Applications have finished deletion.

For the initial tag the cluster pull identity returned HTTP 200 on the
pinned amd64 manifest. Repeat this check after changing the package or
rotating registry credentials, without printing registry tokens.
