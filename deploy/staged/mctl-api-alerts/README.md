# Staged incident schema migration

Companion to [mctl-api PR 1364](https://github.com/mctlhq/mctl-api/pull/1364). Review only. This directory is outside the Argo CD application sources. No tag, release ledger, chart pin, active workload, cluster secret or automatic sync changes here. The Job renders suspended.

## Offline review

Run `python3 check.py` with PyYAML. For schema validation add a local Kubernetes standalone strict Job JSON schema as the first argument and install jsonschema. The rehearsal used Kubernetes 1.32.0. Check the actual cluster version and ExternalSecret CRD before promotion. Render with `python3 render.py "$APPROVED_DIGEST"` for review. The test digest is synthetic and must never be promoted.

## Separate promotion requirements

1. Confirm both Linux binaries in the released image and run the image in preproduction. Use the exact digest authorized by the existing release ledger under platform-gitops/release-gates.yaml. Do not use the current API tag by default. Verify the effective DB selection on both replicas including envFrom overrides. ALERT_DB_URL takes precedence over AUDIT_DB_URL. The application template currently sets the latter. Match cluster, database, search path and schema ownership between the owner and app roles. A successful connection alone is insufficient.
2. Confirm a trusted Vault path with the platform owner. The proposed path in owner.yaml.in is unprovisioned until verified. Use a dedicated short-lived owner credential with TLS and appropriate CA configuration. Require ExternalSecret Ready before the Job. No runtime envFrom reference to this secret. Check secret access, namespace egress to DNS and PostgreSQL, and image pull access for the migration pod. Keep its labels distinct from the API service selector.
3. Drain old writers and startup DDL. Check for long transactions and an available restore point. Verify additive schema and compatible rollback binary. Promote through a separate reviewed change in the approved deployment path. Do not depend on a sync hook during selective sync. Keep the owner Job separate from API rollout. Unsuspend only after authorization. A completed Job with the same name is not a new attempt. For an approved retry reconcile the outcome first, then use a fresh job name.
4. Require Complete for the exact Job UID and digest before the API bump. Stop on a failed migration, lock timeout, unexpected schema, or ambiguous status. The owner command already has bounded retries. Do not remove conflicting indexes automatically. Verify trigger, bigint revision, active fingerprint predicate and runtime grants including SELECT/INSERT/UPDATE on alerts, SELECT/INSERT on alert_evidence and sequence USAGE. Exercise a synthetic insert and deduplication in preproduction.
5. Require both replicas ready and an authenticated, tenant-scoped incident read through each replica after rollout. Check audit, evidence count and competing updates in preproduction. The API can serve unrelated routes while incident endpoints return 503. Stop on 503s, stale attribution, duplicate evidence or elevated lock waits. Retain the previous compatible writer and additive schema. If no safe writer is available, pause writes. Retire owner credentials and the ephemeral Secret after recording the outcome. Never log a DSN.

## Validation and chart integration

Run `python3 test_check.py` with PyYAML and jsonschema. The checker accepts zero arguments for contract checks or one schema path for both checks. Extra arguments fail before any checks are reported.

Use only one migration path per release. For a reviewed chart hook, provision the dedicated owner Secret and CA ahead of a full sync. Select the same approved image digest for the migration and API. Do not also activate the standalone Job. For selective sync or a chart revision without the hook, complete the standalone Job first and verify its exact digest and target before updating replicas. Both paths require a separate release decision. No hook or image is activated by these files.
