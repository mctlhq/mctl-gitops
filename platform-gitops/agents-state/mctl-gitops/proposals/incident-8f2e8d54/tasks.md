# Tasks: incident-8f2e8d54

1. [ ] Find the definition of role labs-kuptsi-app and its connectionLimit in mctl-gitops, and the labs kuptsi service values.yaml (pool size, replicas).
2. [ ] Verify the diagnosis: compare connectionLimit against pool size x replicas and shared-pg max_connections headroom. If no cause is confirmed, make no change.
3. [ ] If confirmed, make the single minimal change (reduce the pool size, or modestly raise this role's connectionLimit) and check the diff touches only that field.
