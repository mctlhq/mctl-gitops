# Proposed content: tenants-reserved-names

> **Apply to:** `mctl-docs/docs/guides/tenants.md` (UPDATE, add a new section)
> **Source:** mctl-api@1e87279
> **version-status:** unverified, see commit SHA

---

## Before

(No reserved-names section is known. Verify first.)

## After (add as a new section, after the create-tenant instructions)

```markdown
## Reserved tenant names

Some names cannot be used for a tenant because they would collide with platform namespaces or Argo CD resources. Creating a tenant with one of them fails validation before any workflow starts. There is no admin bypass, and `reprovision=true` does not skip the check.

**Exact names**

`argocd`, `argo-workflows`, `argo-events`, `kube-system`, `kube-public`, `kube-node-lease`, `default`, `cert-manager`, `traefik`, `vault`, `external-secrets`, `monitoring`, `platform`, `temporal`, `backstage`, `minio`, `database`, `forgejo`, `zitadel`, `local-path-storage`, `system-upgrade`, `observability-eval`, `tracing`, `photos`

**Prefixes** (the name may not start with)

`kube-`, `argo` (no hyphen: `argocd` and `argonaut` match), `platform-`, `mctl-`, `grafana-`, `vault` (no hyphen: `vault2` matches), `tenant-`, `otel-`

**Suffixes** (the name may not end with)

`-system`

Examples: `kube-system-team` and `my-system` are reserved. `team-kube` and `systems` are not.

Names that equal a platform Argo CD Application name, or that are a hyphen-prefix of one, are also refused. <TODO: confirm with author of 1e87279 whether to describe this rule publicly>

::: tip
This list is a snapshot (it includes `photos`, added in 1e87279) and can grow. The create-tenant workflow is the authoritative check. If a name is refused and you do not see it here, pick a different name.
:::
```

---
