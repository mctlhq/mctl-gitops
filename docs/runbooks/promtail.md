# Promtail

## Positions directory on the nodes

Promtail keeps its read positions in `/var/lib/promtail` on each node (hostPath, mounted at `/run/promtail`). SELinux is enforcing, so the directory must be labelled `container_file_t`. The label is node state that OpenTofu does not apply to existing servers, and nothing sets it on a new one yet.

On a new or rebuilt node, as root:

```bash
semanage fcontext -a -t container_file_t '/var/lib/promtail(/.*)?'
mkdir -p /var/lib/promtail
restorecon -R /var/lib/promtail
```

Then delete the Promtail pod on that node.

**Symptom of a missing label.** The pod logs `error writing positions file ... permission denied` every 10 s. Logs still ship, but every restart replays all files on the node: Loki rejects the old entries (`PromtailDroppedEntries`) and log-derived counters count recent lines again.

**Check.** `ls -ldZ /var/lib/promtail` on the node shows `container_file_t:s0`; `positions.yaml` inside it is rewritten every few seconds.

**Rollback.** Revert the `defaultVolumes` and `podSecurityContext` values in `bootstrap/templates/observability/loki.yaml`. On the node: `semanage fcontext -d '/var/lib/promtail(/.*)?'` and remove the directory.
