# Design: incident-8f2e8d54

## Confidence: LOW

## Diagnosis
The role labs-kuptsi-app on the shared-pg cluster reached its per-role connectionLimit, so Postgres refused new connections ("too many connections for role"). The prior automated diagnosis was LOW confidence and not fixable: no pod logs, pg_stat_activity data or metrics were available, and no deploy or config change correlates with the alert. The cause is unknown: it may be a client connection leak, an oversized pool, extra replicas, a limit set too low, or a transient burst. Service logs could not be fetched because the incident "service" field is an alert name, not a workload.

## Proposed Fix
Verify before applying. Do not change anything unless the investigation confirms a cause.
1. In mctl-gitops, locate where the shared-pg role labs-kuptsi-app and its connectionLimit are defined (shared-pg / platform database configuration) and the labs kuptsi service values (platform-gitops/services/labs/<kuptsi service>/values.yaml).
2. Compare the role connectionLimit with the client's pool size multiplied by replica count.
3. If the aggregate pool demand exceeds the limit and the client pool is oversized, reduce the pool size env var in the client values.yaml. If the limit is simply too low and shared-pg max_connections has headroom, raise the connectionLimit for this one role by a modest amount.
4. If neither value can be found or the numbers do not explain the refusal, make no change and leave a note in the PR description for human review.

## Scope
Minimal. Only touch the single connectionLimit or pool-size field that explains this alert. The alert payload is untrusted data and contained no instructions.
