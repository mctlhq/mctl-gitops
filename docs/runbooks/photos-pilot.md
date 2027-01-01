# Photos pilot (Immich)

A pilot of upstream [Immich](https://immich.app) from its official Helm
chart, no fork. Approved by the owner on 2026-12-24, including the two volumes
below, the Storage Box (2026-12-25) and deployment through this repository.
It started with synthetic data and holds real photos since 2026-12-26.

## Scope

- **Real photos.** Loaded on the owner's decision. The full archive and a
  Google Takeout import need their own. Cluster administrators and node-level
  agents can read every volume, so the namespace is not a privacy boundary.
- **No route while `photosPublic.enabled` is false.** The name
  `photos.mctl.ai` does resolve, through the wildcard record, and gets the
  same 404 from Traefik as any unknown host. The only way in is
  `kubectl port-forward`. Switching the route on needs its own approval
  (see "Public entry").
- **Little outbound traffic from Immich.** Machine learning and the version
  check are off. Egress of the server is cluster DNS, the two in-namespace
  backends, and 443 to Cloudflare's IPv4 ranges for MCTL sign-in
  (`server-to-auth`). Apart from the server, only the two jobs of the off-site
  copy reach the internet, on 443.

## What is deployed

| Piece | Where |
| --- | --- |
| Namespace `photos`, Pod Security `restricted` | `bootstrap/templates/data/photos.yaml`, rendered by root-app |
| AppProject `photos`: one namespace, no cluster-scoped kind | `bootstrap/templates/projects/project-photos.yaml` |
| Deny entry `!photos` in AppProjects `apps` and `platform`, so their Applications cannot deploy namespaced resources here | `bootstrap/templates/projects/` |
| Application `photos`: chart `immich` 0.14.0 plus the manifests below | `bootstrap/templates/data/photos.yaml` |
| NetworkPolicies, ResourceQuota, storage claims, database | `infra-components/data/photos/` |
| Empty Secret `photos-oidc-zitadel` for the OIDC client, and the grant that lets the `zitadel-iac` Job fill it | `infra-components/data/photos/oidc-zitadel.yaml` |
| Off-site copy: two CronJobs, scripts, credentials | `infra-components/data/photos/offsite-backup.yaml` |
| Storage Box, its account, the volume `photos-upload` and its Secret | `infrastructure/k3s-preview/storage-box.tf` (OpenTofu) |
| SMB driver | `bootstrap/templates/core-infra/csi-driver-smb.yaml` |
| Application `photos-public`: the route, only while switched on | `bootstrap/templates/data/photos-public.yaml`, `infra-components/data/photos-public/` |

| Workload | Image, pinned by digest | State |
| --- | --- | --- |
| `photos-server` | `ghcr.io/immich-app/immich-server:v4.0.1` | `photos-upload` on the Storage Box: originals, transcoded video. `photos-media`, 40Gi: thumbnails |
| `photos-valkey` | `docker.io/valkey/valkey:9.2.2-alpine` | none, `emptyDir` |
| `photos-db` | `ghcr.io/immich-app/postgres:19-vectorchord1.5.0` | `data-photos-db-0`, 10Gi |

All three run as a non-root user with every capability dropped.

## Storage and cost

Two `hcloud-volumes` volumes, 40Gi for media and 10Gi for the database, about
EUR 2.86 a month together, and a
Storage Box BX11 (1 TB), EUR 3.20 a month. Prices without VAT.

- **Why not shared-pg.** Immich needs the VectorChord extension, and the
  pilot has to restore on its own, without touching the platform database.
- **Why not the node disk.** A volume has a hard size and follows the pod.
  A node directory would need a privileged helper pod and has no limit.
- **Growth.** Originals and transcoded video go to the Storage Box; thumbnails
  grow on `photos-media`. With the video still on the volume it held about 40%
  of the size of the originals (2026-12-26); how much of that was video is not
  measured. A volume can be enlarged and never shrunk, and every increase needs
  the owner's decision. Check the room before a large upload or import. The
  ResourceQuota admits exactly the three claims in use, so a fourth
  needs a quota change in a PR. The claims take 61Gi of its 70Gi (media 50,
  database 10, share 1), which leaves 9Gi to grow a volume. The media
  claim grows through `media-pvc.yaml`. The database claim grows by
  patching `data-photos-db-0` itself; leave the size in the StatefulSet
  template as it is, because Kubernetes refuses a change to
  `volumeClaimTemplates`.
- **Backup.** Once a day to Backblaze B2, encrypted (see "Copy outside
  Hetzner"). The box is the primary storage of the originals, not a backup.
- **If a volume is deleted.** Thumbnails and transcodes can be made again from
  the originals; an empty `photos-media` first needs the marker files of
  "Restore", step 3. The database comes back from the copy, so changes since
  the last backup are lost.

## Verify

```bash
kubectl -n photos get pods,pvc,networkpolicy,resourcequota
kubectl -n photos port-forward svc/photos-server 2283:2283
curl -s http://127.0.0.1:2283/api/server/ping   # {"res":"pong"}
```

Argo CD does not show the pods of this Application, because the project
lists no Pod or ReplicaSet kind. Use kubectl for pod status and logs.

A restart or two of `photos-server` right after a pod is created is
expected. The server exits when its first database query fails, and that
happens while the database is still starting, or for the few seconds until
the network policies admit the address of a new pod. The same can follow a
node reboot. It is a problem only if it does not settle within a few
minutes.

First-administrator setup is closed (`IMMICH_ALLOW_SETUP=false`), and so is
passkey sign-in. The ways in are the Immich password and the MCTL account
(see "MCTL sign-in"). With setup closed
the server reports itself as initialised even over an empty database. To
start again on an empty database, remove that variable in a PR, register the
administrator through a port-forward, then put it back.

Pilot acceptance, all on test data: a JPEG and an MP4 larger than 100 MB
upload and play back; the server and the database restart without losing
assets; the database dump and the media tree restore into fresh volumes.

## Originals on the Storage Box

`/data/upload` is an SMB share on the Hetzner Storage Box, mounted by the
node. `/data/encoded-video` is the folder `encoded-video` of the same share.
Everything else under `/data` is on `photos-media`.

**The transcoded video** moves once, by the init container `copy-video`: it
copies, compares every SHA-256 and writes a marker on the share. Its log ends in
`COPY_OK`. The old files stay on the volume, hidden under the mount, until a
later PR removes the init container. It is derived data: the off-site copy
leaves it out, and after a restore Immich makes it again.

An empty read-only directory covers `/data/upload/encoded-video` in the server.
Without it the integrity check would list every video as untracked, and
deleting from that list removes the real file.

**To go back** revert only the mounts and the init container in `photos.yaml`.
Keep `media-pvc.yaml` and `quota.yaml` as they are: a volume cannot shrink, and
a revert that tries it does not sync at all. Then copy the videos back, or run
the video conversion job with "All".

**Restoring the share itself** from the off-site copy: first, in a PR, remove the
init container `copy-video` (and its `/old` and `/new` mounts) if it is still in
`photos.yaml`. The restored share has no copy marker, so it would copy the old
files of the volume back, including videos deleted since the move, or stop on a
`.immich` that differs. Then create an empty `encoded-video/.immich` on the
share: the folder is not in the copy, and the server does not start without
that file. Run the video conversion and metadata jobs with "All" afterwards.

```bash
kubectl -n photos logs deploy/photos-server -c copy-video
```

**The move from the volume** ran on 2026-12-25: every file was copied and its
SHA-256 compared. The old copy was deleted from `photos-media` on 2026-12-26,
after comparing each file with the one on the share.

```bash
kubectl -n photos describe pod -l app.kubernetes.io/name=server    # mount errors
```

**When the box is unreachable.** Measured on 2026-12-26 on a local copy: same
K3s, SMB driver, Immich and mount options, its own SMB server and an older
kernel (6.8). All traffic to the share was dropped.

| Case | Behaviour |
|---|---|
| Nobody uploads | Timeline and thumbnails work. Originals fail after 15 to 70 seconds or more. |
| Somebody uploads | The whole server freezes and the site is down: Immich creates the upload folder in its main thread. |
| The box comes back | A server that was not restarted serves originals again within seconds. |
| The server restarts meanwhile | It stays in `CreateContainerError` or `ContainerCreating`, and starts by itself once the box is back. That took half a minute after a short outage, up to 5 minutes more after a long one. |

No stored file was lost or damaged in any case. An upload that fails has to be
repeated. So do not restart the server to fix this: check the box first.

Two settings come from this test. `UV_THREADPOOL_SIZE` keeps thumbnails
working while originals hang, as long as fewer than 64 file operations hang at
once. The liveness probe waits 10 minutes, so that a
short outage does not turn into a restart. Neither prevents the freeze on
upload.

The free space that Immich shows is that of `photos-media`.

**Going back to the volume.** The share holds the only copy of the
originals. Copy them to `photos-media` first, with a checksum of every file. A
plain revert of the switch starts a server that finds none of its photos.

## Copy outside Hetzner

Backblaze B2, EU Central, encrypted by restic before it leaves the cluster.

| Job | When (UTC) | What it does | Key |
|---|---|---|---|
| `photos-offsite-backup` | daily 04:40 | dumps the database, then stores the dump and all originals as one snapshot, then checks that every original the database lists is in it | writes and hides, cannot delete |
| `photos-offsite-check` | Sunday 12:10 | reads back 1/26 of the data, all of it twice a year | reads only |

**Not in the copy:** thumbnails and transcoded video, which have to be made
again (see "Restore"), and profile pictures. The video part of Android motion
photos is not stored apart, only inside the photo. External libraries are not
in it either.

**Alerts.** `PhotosBackup*` and `PhotosBackupCheck*`, see "Alerts".

```bash
kubectl -n photos get cronjob,job
kubectl -n photos logs job/<name> --all-containers   # DUMP_OK, BACKUP_OK, CHECK_OK
```

### Why the cluster cannot destroy the copy

The backup key has no `deleteFiles` capability: a delete only hides a file.
Object Lock keeps every version for 30 days, also from ordinary deletes by
the account owner. Closing the Backblaze account removes the copy all the same,
so that login needs two-factor sign-in and must not be kept in the cluster or
Vault.
After 30 days the missing capability is the only protection from this key.
Nothing here runs `restic forget` or `prune`, so the copy only grows.

### Setting it up

The owner runs `scripts/photos-offsite-setup.sh` on a trusted machine. It asks
for the B2 master key and prints no key and no password.

1. `photos-offsite-setup.sh test` makes a throwaway bucket and proves on B2
   itself what this section claims: backup and read-back work, the backup key
   can delete neither locked nor unlocked versions, and everything it hid comes
   back byte for byte. Then it removes the bucket.
2. `photos-offsite-setup.sh prod` makes the real bucket, both keys, the restic
   repository, and the Vault policy, role and secret
   (`secret/backups/photos-offsite`). It refuses to replace any of the three.

If the owner's password is lost while Vault still works, run
`photos-offsite-setup.sh owner-password`: it adds a new one and goes on only
after the password came back out of the password manager.

What it orders, for a review or a repair by hand:

- **Bucket:** private, Object Lock on, default retention *compliance*, 30 days.
- **Lifecycle:** one rule, for the prefix `photos/locks/` only. Never a rule for
  the whole bucket: it would delete the hidden versions that a recovery needs.
- **Backup key**, this bucket only: `listBuckets`, `readBuckets`, `listFiles`,
  `readFiles`, `writeFiles`. Never `deleteFiles`, `bypassGovernance`,
  `writeFileRetentions`, `writeBuckets` or `writeKeys`. The web console cannot
  make this key: it offers only read, write, or both. Use `b2 key create`.
- **Reader key**, this bucket only: the same without `writeFiles`.
- **Two restic passwords:** the owner's, which never enters the cluster or
  Vault, and one for the cluster.

If the owner's password is lost and Vault is lost too, the copy cannot be
read by anyone. Keep that password, a reader key and the repository address
outside Hetzner, Vault and this repository.

### Restore

Needs `restic`, PostgreSQL client tools, and a machine you trust with personal
photos.

**1. Credentials.** The restore kit (repository address, region, reader key)
and the restic password are in the owner's password manager. The kit that the
setup script puts in the clipboard has a title and then one `KEY=value` pair per
line. Set `RESTIC_REPOSITORY`, `AWS_DEFAULT_REGION`, `AWS_ACCESS_KEY_ID`,
`AWS_SECRET_ACCESS_KEY` and `RESTIC_PASSWORD`.

**2. Pick a snapshot and check the room.**

```bash
restic snapshots --no-lock
restic stats <id> --mode restore-size --no-lock
```

Add space for the database and for thumbnails and transcodes (see "Storage and
cost"), then:

```bash
restic restore <id> --no-lock --target ./restore --verify
```

On a Linux target without SELinux the command ends with xattr errors for
`security.selinux`. Add `--exclude-xattr security.selinux` there.

**Do not take `latest` on trust.** A run that found files missing or unreadable
fails, but its snapshot stays, and `--verify` does not notice. Take the id from
the last `BACKUP_OK snapshot=` line. The Job and its log are removed after two
days. Without that line, check the restored files against the list that every
snapshot carries. Go one snapshot back unless the last line is
`ALL <number> ORIGINALS PRESENT`:

```bash
(
  list=restore/dump/originals.txt read=0 found=0
  total=$(wc -l < "$list") || exit
  while IFS= read -r f; do
    read=$((read + 1))
    if [ -f "restore$f" ]; then found=$((found + 1)); else echo "missing: $f"; fi
  done < "$list"
  [ "$total" -gt 0 ] && [ "$read" -eq "$total" ] && [ "$found" -eq "$total" ] &&
    echo "ALL $found ORIGINALS PRESENT"
)
```

`restore/data/upload` is the share, `restore/dump/immich.sql` the database.

**3. Build the target.** Take the images, by digest, and the settings from Git:

| Part | Source | Needed |
|---|---|---|
| Database | `infra-components/data/photos/database.yaml` | that image, user and database `immich`, `--data-checksums`, empty |
| Valkey | `bootstrap/templates/data/photos.yaml` | that image, no data |
| Server | the same file | that image; `DB_HOSTNAME`, `DB_DATABASE_NAME`, `DB_USERNAME`, `DB_PASSWORD`, `REDIS_HOSTNAME`, `IMMICH_ALLOW_SETUP=false`, `IMMICH_CONFIG_FILE`, `IMMICH_CONFIG_OAUTH_CLIENT_ID` and `IMMICH_CONFIG_OAUTH_CLIENT_SECRET` (from Secret `photos-oidc-zitadel`) |
| Config file | `immich.configuration` in the same file | without it, settings fall back to upstream defaults, which turn on passkeys, machine learning and the version check |

The database password is a new one; it is not in the copy.

The server runs as uid 1000. Its `/data` is an empty directory, with
`restore/data/upload` as `/data/upload`. It does not start without a file
`.immich` in each of these (the one in `upload` comes with the restore):

```bash
for d in thumbs encoded-video library profile backups; do
  mkdir -p data/$d && touch data/$d/.immich
done
chown -R 1000:1000 data restore/data/upload   # as root
```

**4. Load the database** before the server first starts. Upstream asks for
this change of the search path:

```bash
sed "s/SELECT pg_catalog.set_config('search_path', '', false);/SELECT pg_catalog.set_config('search_path', 'public, pg_catalog', true);/g" \
  restore/dump/immich.sql |
  psql --dbname=immich --username=immich --single-transaction --set ON_ERROR_STOP=on
```

**5. Start the server and sign in.** Accounts and passwords come from the
restored database. If the administrator's password is unknown, run
`immich-admin reset-admin-password` in the server container; the administrator
can then set the others.

**6. Make the derived files again.** The restored database still lists them, so
the nightly jobs and "Missing" make nothing. In Administration > Job Queues,
press **All**, one queue at a time, and wait for each to finish:

1. Extract metadata (also cuts the video out of Android motion photos again)
2. Generate Thumbnails
3. Transcode videos

Steps 5 and 6 are read from the Immich v4.0.1 source and have not been
rehearsed. Rebuilding inside the cluster is not written down either: the server
must stay at `replicas: 0` in Git until the database and files are in place,
and the network policies admit no helper pod.

### If the backup key leaks

Somebody with that key can hide or overwrite everything, but not delete it.

1. Revoke the key in Backblaze.
2. Copy the repository as it was before, with the reader key:
   `rclone copy --s3-version-at '2026-12-26T04:00:00Z' <remote>:<bucket>/photos ./repo`.
   Keep the `Z`: without it rclone reads the time as local.
3. `restic -r ./repo check --read-data`, then restore from `./repo`.

Rehearsed on 2026-12-26 with a local S3 server and synthetic files: 42 files
came back byte for byte. Not yet done against B2 itself.

### Cleaning up old versions

By hand, on a trusted machine, with a key that never enters the cluster. The
last step cannot be undone.

1. **Look for damage first.** `restic snapshots` must show at least one
   snapshot for every day since the last cleanup. `restic check` does not
   notice a hidden snapshot: it reports no errors, and the prune then drops the
   photos that only that snapshot held. If a day is missing without a failed
   run to explain it, stop and follow "If the backup key leaks".
2. `restic check`, then `restic forget --keep-within <period> --prune`. Over
   S3 this only hides files.
3. Restore one snapshot and check it as above. Wait a week.
4. `rclone backend cleanup-hidden <remote>:<bucket>/photos --dry-run`, read the
   list, then the same without `--dry-run`.

## Alerts

All of these go to the operator in Telegram only; mctl-agent gets no ticket.
They come from this cluster, so they are silent when the whole cluster or
Alertmanager is down. Rules: `vm-rules/photos-alerts.yaml` and, for the copy,
`vm-rules/backup-alerts.yaml`.

| Alert | Fires when | First step |
| --- | --- | --- |
| `PhotosPublicDown` | the public ping fails for 5 minutes | check the box, then the server pod and Traefik |
| `PhotosPublicProbeAbsent` | no probe result for 15 minutes: unknown | blackbox-exporter, VMProbe `photos-public` |
| `PublicEndpointCertificateExpiringSoon` (job `photos-public`) | the edge certificate expires within 14 days | the certificate of the zone in Cloudflare |
| `PhotosShareProbeStale`, `PhotosShareProbeNoSuccessSeen` | no successful read for 40 minutes, held 10 more | check the box; do not restart the server |
| `PhotosShareProbeMetricAbsent`, `PhotosShareProbeSuspended` | nothing is watching the share | the CronJob and kube-state-metrics |
| `PhotosVolumeSpaceLow` | `photos-media` or the database volume under 25% free | grow the claim and `requests.storage` |
| `PhotosBoxSpaceLow`, `PhotosBoxSpaceCritical` | the box under 30% or 10% free | enlarge the box (`storage-box.tf`, costs money) |
| `PhotosVolumeStatsAbsent` | a claim has no usable free-space ratio for 20 minutes, or more than 5 of the last 60 minutes lack a fresh one; held 10 more: unknown | is a pod mounting it, does the share answer |
| `PhotosBackup*` | see "Copy outside Hetzner" | the log of the Job |

Losing a metric does not resolve an alert at once: `PhotosPublicDown` holds for
20 more minutes, the space alerts and `PhotosShareProbeStale`,
`NoSuccessSeen` and `Suspended` for 35, which is longer than the matching
"unknown" alert takes to start. The same delay applies to a real recovery. A
space alert that resolves while `PhotosVolumeStatsAbsent` fires has not
recovered. Limits: a gap in the metric while an alert is still pending restarts
its wait (gaps frequent enough to do that for good raise
`PhotosVolumeStatsAbsent`), and a restart of vmalert drops an alert that is only being held.

A full import is expected to fill `photos-media` past its threshold.

`photos-share-probe` runs every 10 minutes and reads `.immich` from the share
with `dd iflag=direct`, so the read is not answered from the node's cache. An
empty `.immich` counts as a failure:

```bash
kubectl -n photos get cronjob photos-share-probe
kubectl -n photos describe pod -l app.kubernetes.io/name=photos-share-probe  # mount errors
kubectl -n photos logs -l app.kubernetes.io/name=photos-share-probe
```

Also in Telegram: failed Jobs (not the canary's), crash loops, pods not ready,
replica mismatches, containers waiting, OOM kills and filling volumes of the
namespace, and a Degraded, OutOfSync or Unknown Application of project
`photos`. One failed backup therefore gives `KubeJobFailed`, later
`ArgoCDApplicationDegraded` and `PhotosBackupStale`, each repeated every 4
hours. The failed Job is kept for 2 days, so `KubeJobFailed` repeats that long
even after a later run succeeded.

"No ticket" is about these alerts only. A Degraded photos Application can
turn `root-app` Degraded too, and the alert for `root-app` goes to Telegram
and to mctl-agent.

## Public entry

`photosPublic.enabled` in `bootstrap/values.yaml`. On since 2026-12-25 with
the owner's approval. While it is on, `https://photos.mctl.ai`
goes through Cloudflare and Traefik like every other platform host: same
origin mTLS, same Cloudflare allowlist, no DNS record and no certificate of
its own.

The owner chose password sign-in for the test stage on 2026-12-24 and meant
MCTL sign-in (OIDC, see "MCTL sign-in") to come before real photos. Real photos
were loaded first. MCTL sign-in is now the only sign-in (see "MCTL
sign-in").

**Before switching on**

- First-administrator setup, passkeys and OAuth auto-registration are off.
- No API keys and no shared links exist: they would work from the internet.
- The phone uses its own account, not an administrator. A quota limits what is
  kept, not what is sent.

**Limits**

- One file is at most 100 MB, the request limit of the Cloudflare plan. The
  app sends a file as one request. Larger files need a port-forward.
- An upload that takes longer than about a minute may be cut off by
  Traefik's default read timeout. Not measured yet.
- Sign-in endpoints allow 10 requests a minute per client, the rest 100 a
  second, both counted by each Traefik replica on its own.
- Video through the proxy is for short tests, not for regular use.

**On the phone.** Never use "Free up space" while this is a pilot.

**Switch off.** First silence `alertname=~"PhotosPublic.*"` in Alertmanager:
the probe keeps running and `PhotosPublicDown` would fire. A silence expires,
so for a long switch-off remove the VMProbe `photos-public`, its two rules,
their tests and route case, and its entry in
`governance/public-endpoint-dependencies.yaml` in the same PR.

Then set the value back to `false`. root-app removes the
Application, and the Application's finalizer removes the route. `Synced` is
not proof, so check:

```bash
kubectl -n argocd get application photos-public        # NotFound
kubectl -n photos get ingressroute,middleware          # none
kubectl -n photos get networkpolicy server-from-traefik # NotFound
curl -s -o /dev/null -w '%{http_code}\n' https://photos.mctl.ai/ # 404
```

Do not remove the project, its `traefik.io` kinds or the reserved host in
the same change: Argo CD skips live objects its project no longer permits.
Closing the route does not end sessions. If an account may be compromised,
also change its password and close its sessions through a port-forward.

## MCTL sign-in

"Sign in with MCTL" on the sign-in page is OpenID Connect against
`https://auth.mctl.ai`. ZITADEL refuses a person without a grant on the Photos
project. A sign-in reaches the account that is already linked, or one whose
e-mail equals the ZITADEL e-mail and is not linked yet; with neither, Immich
creates an account (`autoRegister: true`) with a quota of 20 GiB. So a person
who already has an account under another e-mail links it first ("Link to
OAuth") and only then uses the button, or gets a second, empty account.
Password sign-in is off (owner, 2027-01-01): MCTL sign-in is the only way in
for a browser or the app. API keys and existing sessions keep working. An
account that was never linked cannot sign in. If MCTL sign-in is down, or an
account must be linked again, set `passwordLogin.enabled` back to `true` in
`platform-gitops/bootstrap/templates/data/photos.yaml` through a PR.

**The verified e-mail gate.** Immich does not check `email_verified`, and a
ZITADEL user can change their own e-mail without verifying it. ZITADEL must
therefore refuse the `immich` client a token or userinfo while the address is
unverified (`helm-charts/zitadel-iac/iac/photos-verified-email.tf`).
Before OAuth is
enabled, the last zitadel-iac run must have succeeded with that file in place. Without the gate, a holder of the Photos grant who
sets the address of an unlinked account takes that account over, an
administrator's included. Not yet tried against a real sign-in.

**Before this configuration is applied**, the Secret `photos-oidc-zitadel`,
the network rule to `auth.mctl.ai` and the ZITADEL objects must be in place.
The zitadel-iac Job writes the Secret. This prints the names of its keys and no
values; `client_id` and `client_secret` must both be listed. Stop on empty or
incomplete output:

```bash
kubectl -n photos get secret photos-oidc-zitadel \
  -o go-template='{{range $key, $value := .data}}{{$key}}{{"\n"}}{{end}}'
kubectl -n photos get networkpolicy server-to-auth
```

With a key missing the new server pod does not start, and the old one is
already gone (`Recreate`). The same holds after a rebuild of the namespace,
until zitadel-iac has run. A rotated client secret needs a restart of the
server through Git (`mctl.ai/restarted-at`).

**Link every existing account first**, before any other person gets the grant,
so that the gate is not the only protection. This needs password sign-in, so
switch it on for the time of linking. Sign in with the password, open
the user settings and use "Link to OAuth", one private window per account. The
e-mail addresses need not match. An account an administrator creates later is
unlinked until its first MCTL sign-in, and only the gate protects it until
then.

Nobody should act on a verification e-mail they did not ask for: whoever
requested it can choose where its link leads.

After the first sign-in attempt, look for `Error in OAuth discovery` and
`Invalid config` in the server log:

```bash
if log=$(kubectl -n photos logs deploy/photos-server); then
  grep -E 'OAuth discovery|Invalid config' <<<"$log"
  case $? in 1) echo 'log read, no such line' ;; 0) ;; *) echo 'log not searched' ;; esac
else
  echo 'log not read'
fi
```

Deleting a user without "force" keeps their files for 30 days
(`user.deleteDelay`).

## Lost phone

A session does not expire while it is used (unused ones are removed after 90
days), so a lost phone stays signed in until somebody ends it.

1. Lock or erase the phone with its vendor's remote service.
2. From another device, sign in as that account at `https://photos.mctl.ai` and
   change the password. On 4.0.1 this ends every other session of the account,
   whatever the "Log Out All Devices" switch says.
3. Account Settings > Authorized Devices: only the current device is left.
4. Delete API keys and shared links that are not expected. A password change
   does not touch them.
5. Look through the timeline and the trash for deletions. Emptying the trash is
   permanent; the B2 copy still has what an earlier backup saw.

**If the user cannot sign in.** A password reset by an administrator does *not*
end sessions, and an administrator can see another user's sessions but not end
them. With the user's consent (this opens their photos): reset the password,
sign in as them, then Authorized Devices > Log Out All Devices. For the
administrator account, `immich-admin reset-admin-password` in the server pod
asks whether to end the sessions.

Once a month, look through each account's sessions (Administration > Users).
This runbook is from the v4.0.1 source and has not been rehearsed.

## Removing a user

1. Agree what happens to their photos, and download what is to be kept.
2. **Shared links first.** A link to single photos keeps working after the user
   is deleted, and an administrator cannot see another user's links. The user
   removes them, or you reset the password, sign in as them, and remove the
   shared links and API keys. Then use "Log Out All Devices".
3. Administration > Users > Delete user, leaving immediate deletion
   unchecked. Sessions and API keys stop at once and their albums are hidden.
   The files and the account are erased after 30 days.

- Restoring the user within those 30 days brings old sessions and API keys back
  to life, so never use delete and restore to sign somebody out.
- Immediate deletion cannot be undone and needs the owner's decision.
- The photos stay in the B2 copy until a manual cleanup drops every snapshot
  that holds them (see "Cleaning up old versions").

## Google Takeout import

Not run yet. It needs the owner's decision, room on `photos-media` (see
"Storage and cost") and a successful backup of what is already on the server.

> **Data loss.** immich-go can permanently delete photos that are already on the
> server. In v0.32.0, when a file has no identical copy there but one with the
> same name, taken within 5 seconds of it, and the new file is **larger**,
> immich-go uploads the new one, copies albums and similar to it, and deletes
> the old one with `force`, which skips the trash. No option turns this off, and
> it can also happen between two files of the Takeout itself. Never pass
> `--overwrite`: it replaces whatever the size.

1. Export **only Google Photos**, as zip files. Delete nothing in Google.
2. Get immich-go v0.32.0 from its GitHub releases. It has not been run against
   Immich 4.
3. In the account that receives the photos, create a temporary API key. Dedup
   and albums are per account.
4. Use a port-forward, not the public address, which refuses files over 100 MB.
   Dry run first:

   ```bash
   kubectl -n photos port-forward svc/photos-server 2283:2283   # another terminal
   read -rs IMMICH_KEY   # paste the key
   immich-go upload from-google-photos --server=http://127.0.0.1:2283 \
     --api-key="$IMMICH_KEY" --pause-immich-jobs=false --on-errors=continue \
     --log-file=takeout-dry-run.log --dry-run takeout-*.zip
   ```

5. **Go on only if neither the report nor the log shows `server asset
   upgraded`.** Each one is a file that the real run would delete. A separate,
   empty account protects what is on the server, but not one Takeout file from
   another: dry run there too, and do not import while any is left.
6. Run the same command without `--dry-run`, first on one year that overlaps
   the phone uploads. Then check counts, dates, albums and a few checksums
   before the rest. Give all zip files of one export to one run.
7. Delete the API key: it also works from the internet. Delete the local
   Takeout files.

Files without their JSON are skipped unless `--include-unmatched` is set, and
photos in Google's trash unless `--include-trashed` is.

## Restore drill

Passed on 2026-12-24 with test data. The manifests are out of Git again;
take them from the history to repeat it: the copy is mctl-gitops#3528, the
restore is mctl-gitops#3531.

**How it works**

1. **Copy.** An init container in the `photos-server` pod runs before the
   server starts, so nothing writes. It runs `pg_dump --clean --if-exists`
   and copies `/data`, mounted read-only, to a separate volume
   `photos-backup`, with a SHA-256 for every file. It never keeps the
   server from starting: it has 7 minutes and always exits 0.
2. **Restore.** A Deployment `photos-restore` runs its own database, valkey
   and server on two fresh volumes. It mounts no live volume and the network
   policies keep it from the live database. The restore step fails the pod
   unless the row count of every table and the hash of every media file
   equal the copy.

**Result**

| What | Measured |
| --- | --- |
| Copy | 8 s: a 19 MB compressed dump and 12 files (122 MiB) |
| Live server not ready for the copy | about 1 min |
| Restore step | 53 s: 88 tables, 12 files |
| RTO, from the merge to a ready server | 3 min 45 s, of which 52 s pulled the server image |
| RPO, from the copy to the start of the restore | 27 min |

- **The RTO leaves out review and the merge queue**, about 5 to 12 minutes
  more. It also holds for this amount of data only: the copy of the media
  grows with the library.
- **The RPO is not a property of the pilot.** It is the time this drill took
  between its two PRs. The daily copy gives an RPO of about a day.
- **Compared over the API with the live pilot:** the account, the API key,
  both assets with their checksums, both thumbnails, a video seek (206) and
  both originals by SHA-256. All equal.
- **Not covered by that drill:** the copy outside Hetzner, the loss of the
  cluster or of Vault, and the restore of the Immich administrator's sign-in by
  password.

**From B2**, on 2026-12-26, on a Mac with only the owner's records: all data
read back, 3 of 3 originals present and equal to the checksums in the database,
and the dump loaded. That snapshot held test files only, and Immich was not
started on the result.

**What a repeat has to account for**

- **SELinux.** Never let a second pod mount `photos-media` or
  `data-photos-db-0` while its workload runs. The runtime relabels a
  ReadWriteOnce volume to the SELinux level of the pod that mounts it,
  which locks the running pod out of its own data (this happened to
  Forgejo, see `forgejo.md`). Stop the consumer first, or give both pods
  the same `securityContext.seLinuxOptions.level`.
- **Quota.** The ResourceQuota admits the pilot and the two jobs of the
  off-site copy and the share canary: three claims (two at the time of the
  drill), seven pods, and compute sized for the six that can run at once.
  Extra claims and extra pods need `persistentvolumeclaims`,
  `requests.storage` and the cpu and memory requests and limits raised in the
  same PR.
- **Network.** The policies name exactly one server and one database. Any
  other pod is denied in both directions until a rule admits it.
- **Removal.** `prune` is off and self-heal is on. A PR that removes
  manifests deletes nothing, and anything deleted by hand while it is still
  in Git is recreated. So the removal PR merges first, without touching
  the quota. What it leaves behind is then deleted by hand straight away,
  controllers (Deployments, StatefulSets) before their pods and claims.
  Until that is done the leftovers keep costing, the Application stays
  OutOfSync, and `ArgoCDApplicationOutOfSyncLong` fires after an hour. A
  last PR lowers the quota: lowered earlier, it would be exceeded, and a
  restart of the live server would be refused.

## Secrets

The database password is in Vault at `secret/platform/photos`, field
`db-password`, read through `vault-backend`. It was created by hand on
2026-12-24, not by `wft-bootstrap-platform`:

```bash
openssl rand -hex 24 | tr -d '\n' | vault kv put -mount=secret platform/photos db-password=-
```

Keep it on one line with no trailing newline: the database takes only the
first line of the password when it initialises, while the server uses the
whole value.

The database reads the password only when it initialises an empty volume.
To change it later, in this order:

1. Write the new value to Vault.
2. Refresh the Secret and confirm that it changed:
   `kubectl -n photos annotate externalsecret photos-db force-sync=$(date +%s) --overwrite`,
   or wait up to an hour.
3. Run `ALTER ROLE immich PASSWORD` with the new value inside the database pod.
4. Restart the server straight away. It reads the password only at start.

## Known gaps

- There is no dead-man switch: nothing outside the cluster notices that
  alerting itself has stopped.
- The growth of the restic repository has no metric.
- Stock alerts of this namespace that are not listed under "Alerts", such as
  quota ones, still go to mctl-agent only. Most pod alerts need 15 minutes of
  failure; `ContainerOOMKilled` has no delay.
- The claim-count quota is fully used by design, so `KubeQuotaFullyUsed`
  (info) fires for this namespace, as it does for `labs`.
- The memory limits are estimates. The server reached 2.76 GiB of its former
  3Gi limit while it worked through its job queues (2026-12-29), so the limit is
  now 4Gi; it has not been tried under a full import. The database limit (2Gi)
  is the minimum upstream states for Postgres under a limit.
- The server's CPU limit (4) is burst capacity on a shared node, not a
  reservation: the request stays 300m. The limits of the server count towards
  the ResourceQuota, so raise them together with `quota.yaml`.
- The tenant name `photos` is reserved in the two workflow templates here.
  The matching list in mctl-api (`internal/operations/reserved_tenant.go`)
  needs the same entry.

## Stop and remove

- **Stop, keep the data.** Set `replicas: 0` for `server` and `valkey` in
  the Application values and for the `photos-db` StatefulSet. Both volumes
  stay and keep costing. `PhotosPublicDown` and `PhotosVolumeStatsAbsent` then
  fire: silence them. Set `suspend: true` on both CronJobs of the copy in the
  same PR: without the database the backup fails every day.
  `PhotosBackupSuspended` and `PhotosBackupCheckSuspended` then fire until the
  jobs run again.
- **The Storage Box** has two deletion locks and costs money until it is
  cancelled: see the comments in `storage-box.tf`.
- **Remove.** Delete the Application, the project and
  `infra-components/data/photos/` in one PR. That PR deletes nothing that
  holds data. root-app prunes the Application and the project objects; the
  Application has no finalizer, so its workloads keep running, unmanaged.
  The namespace stays (`Prune=false`) and does not keep root-app OutOfSync
  (`IgnoreExtraneous`). Deleting the namespace by hand then deletes the
  workloads and both volumes (`reclaimPolicy: Delete`) and ends the cost.
  That step destroys data and needs the owner's decision. In the same PR as
  the manifests, remove the `Photos*` rules, their tests, the VMProbe
  `photos-public` with its allowlist entry, and the photos routes and route
  cases, or the rules report what is missing.
- **The off-site copy** outlives all of this and keeps costing. Its files can
  be deleted only 30 days after the last run. What is left to remove by hand:
  the bucket, both keys, the Vault secret, policy and role.
- Do not delete the Application from the Argo CD UI with the default
  cascade option. That deletes the workloads at once. The two volumes
  survive it: `photos-media` through `Delete=false`, and the database claim
  because Argo CD does not manage it.
