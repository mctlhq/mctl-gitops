# Photos pilot (Immich)

A synthetic pilot of upstream [Immich](https://immich.app) from its official
Helm chart. No fork, test data only. Approved by the owner on 2026-12-24,
including the two volumes below and deployment through this repository.

## Scope

- **Test data only.** Real photos and any import need a separate owner
  decision. Cluster administrators and node-level agents can read every
  volume, so the namespace is not a privacy boundary.
- **No route.** There is no Ingress, IngressRoute, DNS record or
  certificate. The only way in is `kubectl port-forward`. A public entry
  with OIDC is a later stage with its own approval.
- **No outbound traffic.** Machine learning and the version check are off.
  Egress is cluster DNS plus the two in-namespace backends.

## What is deployed

| Piece | Where |
| --- | --- |
| Namespace `photos`, Pod Security `restricted` | `bootstrap/templates/data/photos.yaml`, rendered by root-app |
| AppProject `photos`: one namespace, no cluster-scoped kind | `bootstrap/templates/projects/project-photos.yaml` |
| Application `photos`: chart `immich` 0.14.0 plus the manifests below | `bootstrap/templates/data/photos.yaml` |
| NetworkPolicies, ResourceQuota, media volume, database | `infra-components/data/photos/` |

| Workload | Image, pinned by digest | State |
| --- | --- | --- |
| `photos-server` | `ghcr.io/immich-app/immich-server:v4.0.1` | `photos-media`, 10Gi |
| `photos-valkey` | `docker.io/valkey/valkey:9.2.2-alpine` | none, `emptyDir` |
| `photos-db` | `ghcr.io/immich-app/postgres:19-vectorchord1.5.0` | `data-photos-db-0`, 10Gi |

All three run as a non-root user with every capability dropped.

## Storage and cost

Two 10Gi `hcloud-volumes` volumes, about EUR 1.14 a month together.

- **Why not shared-pg.** Immich needs the VectorChord extension, and the
  pilot has to restore on its own, without touching the platform database.
- **Why not the node disk.** A volume has a hard size and follows the pod.
  A node directory would need a privileged helper pod and has no limit.
- **Growth.** None expected: the pilot holds a few test files. The
  ResourceQuota admits exactly the two claims in use, so a third volume
  needs a quota change in a PR. It leaves 5Gi to grow an existing volume.
- **Restore.** A restore drill into fresh volumes is part of the pilot.
  Fresh volumes are extra claims: the PR that adds them raises the claim
  count and `requests.storage` in the quota, and the PR that removes them
  lowers both again. There is no backup outside the cluster yet.
- **If a volume is deleted.** Test data is lost and has to be uploaded again.

## Verify

```bash
kubectl -n photos get pods,pvc,networkpolicy,resourcequota
kubectl -n photos port-forward svc/photos-server 2283:2283
curl -s http://127.0.0.1:2283/api/server/ping   # {"res":"pong"}
```

Pilot acceptance, all on test data: first administrator set up over the
port-forward; a JPEG and an MP4 larger than 100 MB upload and play back;
the server and the database restart without losing assets; the database
dump and the media tree restore into fresh volumes.

## Known gaps

- Alerts from this namespace follow the default route. A pod that fails for
  15 minutes opens an incident like in any other namespace.
- The database password is in Vault at `secret/platform/photos`
  (`db-password`). The database reads it only when it initialises an empty
  volume. After a change in Vault, run `ALTER ROLE immich PASSWORD` with the
  new value from inside the database pod, then restart the server.
- The claim-count quota is fully used by design, so `KubeQuotaFullyUsed`
  (info) fires for this namespace, as it does for `labs`.
- The server memory limit (3Gi) is an estimate: a local start passed
  650 MiB before it was measured to the end. Adjust after watching it.

## Stop and remove

- **Stop, keep the data.** Set `replicas: 0` for `server` and `valkey` in
  the Application values and for the `photos-db` StatefulSet. Both volumes
  stay and keep costing.
- **Remove.** Delete the Application, the project and
  `infra-components/data/photos/` in one PR. The Application has no
  finalizer and the namespace is `Prune=false`, so nothing in the cluster
  is deleted by that PR. Deleting the namespace by hand then deletes both
  volumes (`reclaimPolicy: Delete`) and ends the cost. That step destroys
  data and needs the owner's decision.
