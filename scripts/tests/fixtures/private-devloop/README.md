# S3 private proposal fixtures

These offline fixtures live outside the Argo CD application paths. The images
use the reserved .invalid domain. There is no runner, executor identity, RBAC,
credential, endpoint or usable image supplied here. Never submit these objects.
Rollback consists of reverting the test and validation step.

## Contract

Render one template for investigation and one for implementation. Each sample
submission uses a cluster template reference. The pair shares one synthetic
execution ID. Both names use the API reservation format with a fixed test
suffix. The controller probe enables strict template references, assigns
different synthetic Workflow UIDs and checks the resulting Pod owner and label.
The sample suffix is never a real reservation.
The job names, runner account and exchange audience match mctlhq/mctl-api#1325.
Only the trusted controller gets the projected token at the default path used
by mctlhq/mctl-agents#1217. Kubernetes token automount is disabled. Argo's init
and wait containers have their own executor identity.

The layout initializer must create fixed, distinct source, workspace and
control directories under /job before Kubernetes binds the two producer
subpaths. UID 10001 owns all three. Keep control at mode 0700. Mount source
read-only at /source and workspace separately at /workspace. Neither the
parent directory nor the token volume may be visible to the producer.

For an offline rehearsal, stage under the source directory with both parent
directories initially at mode 0700. After validating the tree and the grant,
allow the job group to read source files (0440) and traverse their directories
(0750). Keep output parents at 0750. Grant write access only to the dedicated
output leaf (0770). Producer UID 10002 uses group 20000 and umask 0027 so
the controller can snapshot regular files. Keep these permissions within
the single per-job volume. A separate supervisor must verify quiescence and
stop the producer before snapshotting, including any child processes.
Volume modes alone cannot establish an independent trust boundary.

Private proposal bytes must stay in
that single memory-backed emptyDir or move directly to or from S2. The two
containers start concurrently. A trusted supervisor must coordinate checkout,
readiness and writer termination before taking a snapshot. A success file in the
workspace cannot authorize publication. The controller must check the verified
job and run on every operation. No retry or artifact path is defined.

Argo v3.7.14 mirrors main container mounts into wait. Neither member of the
container set is named main. Keep volumes template-local because discovery of
workflow-level volumes looks at the container set's shared mounts. Recheck both
behaviors on upgrade. See the [controller source](https://github.com/argoproj/argo-workflows/blob/ca37b537cd34d18029146a755bf42a9b2364c49b/workflow/controller/workflowpod.go).

## Checks

From the repository root with Helm 3.16.4, Python 3 and PyYAML, run the same
render and mutation checks as manifest CI.

```sh
python3 scripts/validate-private-devloop.py
```

The worker check uses the ApplicationSet release and namespace for all
three roles. It checks the complete resource inventory and effective
namespace, including the control worker's image preloading DaemonSet,
verification Job and ServiceAccount. An extra workload or duplicate
resource fails validation. Both auxiliary workloads must be free of
worker credential mounts. Staging a new image before moving the Deployment
is supported. The verifier must still refer to the Deployment's image.
The DaemonSet mirrors worker node selectors, affinity and tolerations.
The offline fixture validates node label expressions and required or weighted
Pod affinity and anti-affinity within the worker namespace (implicit, empty
namespace list, or that namespace explicitly). Cross-namespace placement,
namespace selectors, node field selectors and topology spread need a separate
review before use. Preload workloads support weighted inter-pod preferences
only. Required inter-pod rules can deadlock a rollout even if the worker and
the preload express identical rules. Secret refresh intervals must be positive
so updates can propagate. The fixture does not replace Kubernetes API validation.
Resource annotations must preserve the PreSync service account and Job
ordering. Only the control Deployment may optionally use Replace. A Skip hook on a
required resource fails validation. The rendered verifier command must
match PREPULL_VERIFY_SHA256 even if a chart change also replaces the script.
For an intentional change review the script and its refusal cases first,
then compare the rendered bytes with the digest from
`sha256sum platform-gitops/helm-charts/base-service/files/prepull-verify.sh`.
Include the reviewed digest update in the same PR.

The verifier runs as a single Job with the default completion policy,
no retries and a positive deadline. Each worker uses literal environment
values. Even an allowlisted setting must not expand a value from envFrom.
The [control worker values](../../../../platform-gitops/services/admins/mctl-agents-worker/values.yaml)
explain why all three workers intentionally omit probes. They poll Temporal
and do not serve HTTP. Restoring the base chart's HTTP probes would break
these workers. Review a future health endpoint and its probes together.
Both worker and container security contexts are checked in full. The
container inherits the approved UID and group from its Pod. Pod and container
fields that would override this boundary require review. The preload
DaemonSet must use IfNotPresent so an uncached node can pull the staged
digest. Worker scheduling, resources and rollout timing remain adjustable.
Keep Deployment and Service selectors aligned with the worker Pod labels.
The preload DaemonSet must roll out the staged digest and select exactly
the Pods watched by the verifier. Its Job has separate labels.
For these charts express CPU in whole cores or millicores and memory
in Ki, Mi or Gi. Check positive requests against memory and optional CPU
limits for each worker and both preload containers. These checks cover
the reviewed chart conventions. Cluster admission is still a separate gate.

The worker check inspects literal environment names, role commands, exec probes,
envFrom and secret references. Operators can still change rollout values,
turn off telemetry and tune concurrency. Only the control worker may use
the GitHub credential file. The path, key and read-only mount must agree.
A failure names the worker. Inspect the rendered Deployment privately,
confirm the change with the owner and update WORKER_ENV or WORKER_ROLES in
the validator only for reviewed public settings. Do not put credentials
in a literal or allowlist. Existing public credentials remain in place.
The check cannot establish actual secret values, permissions or the
absence of out-of-band mutations.

For controller-level evidence, use a disposable checkout of Argo Workflows
v3.7.14 at the commit above, its matching CLI, and Go compatible with its
go.mod. The following commands assume ARGO_SRC points to that checkout.
The test uses upstream fake Kubernetes clients in the argo-workflows
namespace. It writes synthetic Pod specs to a temporary directory. It
never starts the containers. The Pod check compares Argo variables, field
references, embedded template, commands, images and volume mounts for all
five containers. It checks each Pod's role-specific owner UID, name,
namespace, labels and annotations against the fixture. Revisit the
expected injection on each Argo upgrade.
The fixture runner uses the upstream fake controller's executor image.

```sh
set -eu
d=scripts/tests/fixtures/private-devloop
export S3_RENDER_DIR="$(mktemp -d)"
trap 'rm -rf "$S3_RENDER_DIR"' EXIT
helm lint --strict "$d"
helm template test "$d" > "$S3_RENDER_DIR/render.yaml"
argo lint --strict --offline "$S3_RENDER_DIR/render.yaml"
python3 scripts/validate-private-devloop.py --export "$S3_RENDER_DIR"
cp "$d/controller_test.go.txt" "$ARGO_SRC/workflow/controller/private_devloop_test.go"
(cd "$ARGO_SRC" && go test -p 3 -vet=off ./workflow/controller -run '^TestPrivateDevLoop$' -count=1)
python3 scripts/validate-private-devloop.py --pods "$S3_RENDER_DIR"
```

## Outstanding gates

Argo injects a shared runtime volume at /var/run/argo. It must never carry
private output. A separate trust boundary for untrusted code, enforced
egress, log suppression, writer quiescence and cleanup after termination
remain unverified. Keep production dispatch disabled. The fake controller
does not test cluster webhooks, the platform completion hook, Vault, network
policy, service account provisioning, token exchange or deletion by kubelet.
No live private job may be inferred from these results.
