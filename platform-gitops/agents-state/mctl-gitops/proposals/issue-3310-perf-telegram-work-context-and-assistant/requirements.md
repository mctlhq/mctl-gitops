# Telegram work context and assistant registry reach mctl-api through its in-cluster Service (#3279 PR F, rows M7/M8)

## Context

mctl-telegram and mctl-telegram-preview (namespace `labs`) poll mctl-api for
human input (`GET /api/v1/human-input`) and fetch the assistant catalog
(`/api/v1/assistant-catalog/...`). Both values files set
`workContext.apiBaseUrl: ""`, so the base-service chart omits
`MCTL_API_BASE_URL` and mctl-telegram falls back to its code default
`https://api.mctl.ai`. Every poll therefore leaves the cluster, crosses
Cloudflare and comes back through Traefik: about 25.9k requests a week
(20.2k human-input, 5.7k assistant-catalog, 2026-11-29 to 2026-12-06).

Issue #3310 is PR F of the in-cluster service discovery effort (#3279 task 6,
epic mctlhq/.github#462; runbook `docs/runbooks/in-cluster-service-discovery.md`
rows M7, M8). It sets the internal Service URL
`http://mctl-api.mctl-api.svc.cluster.local:8080` in both values files and adds
one narrow ingress rule to mctl-api's NetworkPolicy so only the two telegram
pods are admitted, on TCP 8080. The token and the mctl-api routes do not change.

## User stories

- AS the platform operator I WANT the telegram pods to call mctl-api over the
  cluster network SO THAT the human-input and assistant-catalog traffic stops
  going through Cloudflare and the public edge.
- AS the platform security owner I WANT the new network path admitted only for
  the two telegram pods, on port 8080 only, SO THAT the mctl-api ingress
  allowlist does not grow into another namespace-wide allowance.
- AS an on-call engineer I WANT a one-commit revert SO THAT the public path can
  be restored at once if the internal path misbehaves.

## Acceptance criteria (EARS)

- WHEN `platform-gitops/services/labs/mctl-telegram/values.yaml` is rendered
  with `platform-gitops/helm-charts/base-service` THE SYSTEM SHALL emit
  `MCTL_API_BASE_URL=http://mctl-api.mctl-api.svc.cluster.local:8080` in the
  Deployment's container env.
- WHEN `platform-gitops/services/labs/mctl-telegram-preview/values.yaml` is
  rendered the same way THE SYSTEM SHALL emit the same env entry.
- WHILE `workContext.enabled` is true for either release THE SYSTEM SHALL keep
  `workContext.apiBaseUrl` set and non-empty, with a comment stating that an
  empty value falls back to the public code default and that only the
  transport changes (the surface token is unchanged).
- THE SYSTEM SHALL add to `allow-mctl-api-ingress`
  (`platform-gitops/bootstrap/templates/mctl-platform/mctl-api-netpol.yaml`)
  exactly one new, separate `ingress` element whose single `from` peer combines
  `namespaceSelector` `kubernetes.io/metadata.name: labs` AND `podSelector`
  `app.kubernetes.io/name: base-service` with
  `app.kubernetes.io/instance In [labs-mctl-telegram, labs-mctl-telegram-preview]`,
  and whose `ports` list contains only TCP 8080.
- THE SYSTEM SHALL leave the existing `ingress[0]` element (its `from` list and
  its absence of `ports`) byte-for-byte unchanged.
- THE SYSTEM SHALL NOT admit `labs-pa-server` or any other `labs` workload in
  the new rule.
- WHEN the touched lines and the rendered env of both releases are grepped with
  `https?://[a-z0-9.-]*\.mctl\.(ai|me|ru)` THE SYSTEM SHALL produce no hit that
  is the mctl-api base URL.
- IF `platform-gitops/governance/public-endpoint-dependencies.yaml` exists on
  `main` when the PR is opened and it has entries for M7 or M8 THEN THE SYSTEM
  SHALL remove those entries in the same PR, and the PR SHALL state whether any
  were present.
- WHEN the PR is opened THE SYSTEM SHALL pass `validate-manifests.yml`.
- IF the change is reverted THEN THE SYSTEM SHALL render without
  `MCTL_API_BASE_URL` and without the new netpol rule, restoring the public
  default path.

## Out of scope

- Any change to mctl-telegram code (failing closed when `MCTL_API_BASE_URL` is
  unset in production, restricting `http` to `*.svc.cluster.local`). That is a
  follow-up issue in mctl-telegram, filed by the lead.
- Any change to tokens, scopes, mctl-api routes, rate limits or edge controls.
- pa-server (`services/labs/pa-server`): it has no mctl-api client.
- Other public-URL hits in these values files (issuer, redirect URIs, links,
  PA tool hosts).
- Tightening the pre-existing namespace-wide entries of `allow-mctl-api-ingress`.
- Egress policy changes in `labs`: `allow-cluster-egress` already covers it.
- All runtime verification (startup logs, T2/T3/T4 at runtime, Cloudflare
  before/after, runbook M7/M8 before/after numbers): run by the lead after merge.

## Open questions

- `platform-gitops/governance/public-endpoint-dependencies.yaml` (#3305/#3284)
  is not on `main` at `0053444`. The implementer must re-check at PR time; if
  it is still absent, the PR says so and removes nothing.
- The pod labels (`app.kubernetes.io/name: base-service`,
  `app.kubernetes.io/instance: labs-mctl-telegram[-preview]`) come from the
  issue (read from running pods on 2026-12-06) and match the chart's
  `_helpers.tpl` labels; this run did not read live pod labels. The rendered
  Deployment's pod template labels in T1 are the static confirmation.
