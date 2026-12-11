# CI guard: reject new in-cluster dependencies on public MCTL hostnames

## Context

Issue mctlhq/mctl-gitops#3284 is part of the Edge Independence epic (mctlhq/.github#462). The root cause, found in #3144: a request from a pod to one of the cluster's own public hostnames (`api.mctl.ai`, `tg.mctl.ai`, `ops.mctl.ai`, ...) takes the path pod -> Cloudflare edge -> Hetzner LB -> Traefik -> pod. At peak hours Cloudflare can send that hop through distant data centers, which adds seconds of latency. #3279 is removing these "hairpin" calls, so each one either moves to an internal Service URL or gets a written reason to stay public. Without a guard, the next service or values change brings them back.

The owner decided GO on 2026-12-06, as an acceptance criterion of the epic. Their decision asks for a CI check in mctl-gitops that scans the rendered manifests for URLs on MCTL public domains (`mctl.ai`, `mctl.me`, `mctl.ru` and their subdomains) that point at workloads in this cluster. The scan covers every base-service tenant service, the bootstrap chart (including the inline Helm values of Argo CD Applications such as `admins-mctl-api` and `mctl-portal`), the tenant chart, raw infra-component manifests and the Argo Workflows templates. Matches are compared with a reviewed allowlist, `platform-gitops/governance/public-endpoint-dependencies.yaml`, in which every entry names the workload, the field, the exact destination, a class, a reason and an owner. A new match that is not on the allowlist fails CI.

### Owner amendments (2026-12-06, on #3284)

The owner's GO came with amendments (issue comment of 2026-12-06T12:07Z). They are binding on this proposal and are folded into the criteria below:

- Validate the rendered effective workload configuration, **plus** source-code and runtime defaults. The source half is a tracked follow-up that the owner signs off before the epic closes.
- Allowlist entries are scoped by workload, field, **exact destination**, reason and **owner**. There are no wildcard or blanket exemptions.
- URLs are **parsed**, not grepped. The public issuer *as an identifier* is kept apart from a public URL that is *fetched*.
- Tests cover:
  - env expansion;
  - alternate schemes;
  - ports;
  - case and a trailing dot;
  - redirects;
  - hard-coded runtime fallbacks.

  The last two cannot be observed in rendered config. Each is still mapped to a named test with an owner (T13 in tasks.md), so the requirement does not silently drop out.
- CI cannot prove on its own that no runtime egress happens. The result is reconciled with #3279's telemetry and #3283's negative tests.

## User stories

- AS a platform owner I WANT CI to fail when a change adds a new in-cluster call to a public MCTL hostname SO THAT the hairpins removed under #3279 cannot come back unnoticed.
- AS a service author I WANT a clear error naming the workload, the variable and the host, and the allowlist fields to fill in SO THAT I can either switch to the internal Service URL or record a justified exception.
- AS a reviewer I WANT every remaining public dependency listed in one file, with a class and a reason SO THAT the epic's "each remaining public dependency is listed, with a reason" criterion can be audited in one place.
- AS a maintainer of the check I WANT a selftest and a mutation fixture SO THAT a later change that quietly weakens the detector fails CI.

## Acceptance criteria (EARS)

- WHEN a container's `env[].value`, `command[]` or `args[]` contains a Kubernetes `$(VAR)` reference THE SYSTEM SHALL expand it the way the kubelet does, before parsing:
  - **One pass, no recursion.** A reference resolves only to a variable defined *earlier* in the same container's `env`, so cycles cannot occur.
  - **Escapes.** `$$(VAR)` is an escape that yields the literal `$(VAR)` and is not expanded.
  - **Unresolved.** A reference that does not resolve stays as literal text.
- **Reference segments.** After expansion, a *reference segment* is:
  - any `$(...)` (an unresolved reference, a `$$(VAR)` escape, or shell substitution);
  - in `script.source` only, also `${...}` and `$NAME` (shell parameter expansion).
- IF a tokenized candidate's host or port contains a reference segment, OR its host fails IDNA encoding, THEN it is a **literal-reference candidate**, and no such text ever reaches IDNA. THE SYSTEM SHALL handle it as follows:
  - **Scope.** The rule works per candidate, never on the whole field value. A reference segment only in userinfo does not make a candidate literal, because userinfo is dropped first.
  - **Parsing.** A bare candidate, with no scheme and no leading `//`, is prefixed with `//` before `urlsplit`. A candidate already starting with `//` is not prefixed again. Host and port are read from the netloc text; `.port` is never called, since the port may be a reference.
  - **Normalization.**
    - The scheme is lower-cased.
    - The host is lower-cased **outside** reference segments, which keep their exact text.
    - A trailing dot is removed, the default port elided, and query and fragment dropped, as for any destination.
    - IDNA is skipped.
  - **Domain test.** The test runs on that host's dot-separated labels, never by substring.
  - **Finding.** IF the host matches an MCTL domain THEN THE SYSTEM SHALL record a finding whose destination is that candidate alone, never the surrounding value.
  - **Allowlisting.**
    - Such a finding can be allowlisted only by an entry that repeats that exact destination and sets `literal_reference: true`.
    - The entry validator parses a `literal_reference` destination with the same literal-reference parser, in the detector's mode for that entry's field: `${...}` and `$NAME` count as reference segments if and only if the entry's `variable` ends with `.script.source`. It accepts the entry only if all of these hold:
      - the parsed host or port contains a reference segment, or the host fails IDNA encoding;
      - the host's labels match a configured MCTL domain;
      - the string equals its own normalized form.
    - Paths and referenced ports are therefore allowed, and `https://evil.com/$(X)/mctl.ai` is rejected. Every other entry keeps the strict URL and host validation.
  - It never passes silently.
- Kubelet expansion applies to container `env[].value`, `command[]` and `args[]`, including Argo `container` and `script` env, command and args, which become pod containers. It does **not** apply to `script.source`, where `$(...)` is shell command substitution.
- WHEN `validate-manifests.yml` runs on a pull request, a push to `main` or a merge group THE SYSTEM SHALL render the base-service chart for every `platform-gitops/services/*/*/values.yaml`, the bootstrap chart with `platform-gitops/bootstrap/values.yaml`, the tenant chart for every `platform-gitops/tenants/*/values.yaml` and the argocd chart. It SHALL then run `scripts/validate-public-endpoint-dependencies.py` over those renders plus the raw YAML under `platform-gitops/infra-components/` and `platform-gitops/argo-workflows/`.
- WHEN the check finds a string in a scanned field whose host is `mctl.ai`, `mctl.me`, `mctl.ru` or any subdomain of them THE SYSTEM SHALL record a match identified by (source, workload, variable, destination).
  - **Variable names are scoped to their container or template**, so that one allowlisted call cannot cover another call to the same destination elsewhere in the same workload:
    - `<containers|initContainers>.<container>.env.<NAME>`, `...<container>.command[i]`, `...<container>.args[i]`;
    - `templates.<template>.script.source`, `templates.<template>.script.env.<NAME>`, `templates.<template>.script.command[i]`, `templates.<template>.script.args[i]`;
    - `templates.<template>.container.env.<NAME>`, `...container.command[i]`, `...container.args[i]`;
    - `templates.<template>.<initContainers|sidecars|containerSet>.<container>.env.<NAME>`, `...command[i]`, `...args[i]`;
    - `configmap.<key>`, `probe.targets[i]`, `values.<dotted.path>` as before.
  - **Scanned fields:**
    - container `env[].value`, `command[]` and `args[]`, for `containers` and `initContainers` of every pod-template workload (Deployment, StatefulSet, DaemonSet, Job, CronJob, Argo Rollout);
    - `ConfigMap` `data` values, and `binaryData` values after base64 decoding, read as text with undecodable bytes replaced (fail closed: a URL in binary data is still found);
    - `VMProbe`/`Probe` static targets;
    - the env-like keys and URL-valued leaves of an Argo CD Application's inline Helm values;
    - for Argo Workflows templates: `script.source`, and `env[].value`, `command` and `args` of `container`, `script`, `initContainers[]`, `sidecars[]` and `containerSet.containers[]`.
  - **Destination:** the URL after parsing and normalization, without query or fragment:
    - scheme and host lower-cased;
    - a trailing dot on the host removed;
    - IDNA applied;
    - userinfo dropped;
    - the default port for the scheme elided, any other port kept. Default ports: `http` and `ws` 80, `https` and `wss` 443. Every other scheme (`grpc`, ...) has no default here, so its port is kept as written;
    - the path kept, except that an empty path and a lone `/` both normalize to no path: `https://api.mctl.ai/` and `https://api.mctl.ai` are the same destination, `https://api.mctl.ai`. Any other path, including its trailing slash, is kept exactly.
    - A bare `host[:port]` in an env-like value, in `command[]`/`args[]` or in `script.source` has the host and port as its destination. Bare hosts are not matched in other fields, such as ConfigMap data or Helm values outside env-like keys.
  - **Domain matching** works on the parsed host, never on a substring. `api.mctl.ai.example.com` and `notmctl.ai` do not match.
- IF a match has no allowlist entry with the same (source, workload, variable, destination) THEN THE SYSTEM SHALL fail with a GitHub `::error::` annotation that names the source file, the workload, the variable and the destination, and SHALL print a ready-to-fill allowlist stub.
- IF an allowlist entry is invalid THEN THE SYSTEM SHALL fail, whether or not the entry matches anything. An entry is invalid when:
  - `reason` or `owner` is empty or missing;
  - `class` is outside the closed set (`oidc-issuer`, `oauth-audience`, `oauth-redirect`, `link-generation`, `outside-in-probe`, `pending-migration`, `justified-exception`);
  - a `pending-migration` or `justified-exception` entry has no `tracked_by`;
  - `destination` is not an exact normalized URL or host, for example it contains `*` or is a regex. Matching is exact equality, so a bare host such as `mctl.ru` is valid and covers only that host, never its subdomains.
- IF an entry has class `oidc-issuer`, `oauth-audience` or `link-generation` THEN it SHALL carry `evidence`: a file and line in the consuming code or chart showing that the value is used only as an identifier or to build links, and never fetched.
  - A value that is both the issuer and the base of a server-side fetch (discovery, JWKS, token, introspection, userinfo) is a fetch. Its class is `pending-migration` (tracked by #3282) or `justified-exception` (tracked by the decision that keeps it public), never `oidc-issuer`.
- IF an allowlist entry matches no current finding THEN THE SYSTEM SHALL fail with a "stale entry" error, so that the allowlist shrinks as #3279 migrates callers.
- IF an input cannot be read or parsed (render output missing, allowlist missing, inline Helm values not valid YAML) THEN THE SYSTEM SHALL exit with an error distinct from a violation, never with an empty finding set.
- WHEN a workload gains `https://api.mctl.ai` as a base URL (for example `env.MCTL_API_URL: https://api.mctl.ai` in a service's `values.yaml`) and no allowlist entry covers it THE SYSTEM SHALL fail.
- WHEN the check runs with `--selftest` THE SYSTEM SHALL prove both directions on fixtures under `tests/fixtures/public-endpoint-dependencies/`: a new `api.mctl.ai` base URL fails, the same URL with a valid entry passes, an entry without a reason fails, a stale entry fails, and an internal `*.svc.cluster.local` URL passes.
- WHILE `main` holds the complete allowlist THE SYSTEM SHALL pass the check on `main`.
- WHERE a host is an MCTL public hostname not served by this cluster THE SYSTEM SHALL still treat it as a match unless `externalHosts` lists that exact host with a reason and an owner (fail closed). `externalHosts` also matches by exact equality: an apex such as `mctl.ru` exempts only the apex, never a subdomain. A wildcard (`*.mctl.ru`) or a leading-dot suffix (`.mctl.ru`) is rejected as an invalid entry.
- WHEN the PR that introduces the check is opened, its description SHALL include a reconciliation table. Each row is a line of #3279's Cloudflare traffic attribution or one of #3279's M/O rows, mapped to either:
  - the allowlist entry that covers it; or
  - a named blind spot with a tracking issue: application-code default, Secret or `envFrom` value, externally sourced chart default, or HTTP redirect.

  The table records that CI alone does not prove the absence of runtime egress. That proof comes from #3279's telemetry and #3283's negative tests.

## Out of scope

- URLs hard-coded in application source code, and runtime fallbacks used when an env var is empty. This half is a **tracked follow-up**, not optional. The follow-up issue is filed as a required work item of the epic manifest (`roadmap/epics/edge-independence.yaml` in mctlhq/.github). The owner signs it off before the epic closes.
- Defaults inside charts sourced from other repositories at a pinned commit, such as the mctl-api chart. These are a named blind spot in the reconciliation table, with their own tracking issue.
- URLs delivered through Secrets, Vault, ExternalSecrets or `envFrom`. They are a named blind spot; the check never reads Secret values.
- Migrating the existing callers to internal URLs. #3279 owns that, and #3282 owns the OIDC JWKS and introspection fetches.
- Hostnames in comments, `catalog-info.yaml` (Backstage metadata, not deployed into pods), promtool rule tests (`*_test.yaml`), Ingress/IngressRoute host declarations and NetworkPolicy objects.
- Any change to Cloudflare, Traefik, DNS or the edge configuration.

## Open questions

- (Resolved by the amendment.) Script bodies, `command` and `args` of Argo Workflows templates are scanned. They hold known hairpins: #3279 row M5, the exit-handler curls. Leaving them out would hide a known caller. The variable names are scoped: `templates.<template>.script.source`, `templates.<template>.<script|container>.{env.<NAME>|command[i]|args[i]}` and `templates.<template>.<initContainers|sidecars|containerSet>.<container>.{env.<NAME>|command[i]|args[i]}`.
- Which MCTL hostnames are *not* served by this cluster? This proposal fails closed: every MCTL hostname counts as in-cluster unless `externalHosts` lists that exact host with a reason and an owner. The issue's wording ("that point at workloads running in this cluster") would also allow deriving in-cluster hosts from rendered Ingresses only. That is weaker because an unknown host would pass.
- Charts sourced from other repositories at a pinned commit (for example mctl-api `helm/` at `ddb6f57e...`) are not rendered. Only their inline values in the Application are scanned. Defaults hard-coded in those charts' own `values.yaml` are invisible to this check, the same limitation as application code.
- The follow-up grep step for app repositories needs a tracking issue. The implementer should reference it in the runbook once it exists.
