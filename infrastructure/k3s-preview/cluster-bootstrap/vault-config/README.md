# Vault Policies

Apply after Vault is initialized and unsealed.

## Policies

### external-secrets-read
Used by the ExternalSecrets Operator (ESO) service account.
Grants read access to all platform and team secrets.

The policy file also carries an explicit `deny` on `platform/github-app-agents*`
(data and metadata). A deny overrides the `platform/*` read grant, so the
GitHub App signing key is not readable through the ClusterSecretStore. Apply
with the command below and verify with a canary secret first (#1033).

```bash
vault policy write external-secrets-read vault-policy-external-secrets-read.hcl
```

### gitops-writer-read, plus `writers/*` denies (policy files only)
Policy files for a dedicated writer path, `secret/{data,metadata}/writers/*`.
This change only adds the files; nothing here has been applied to Vault, and no
workload reads the path yet.

- `vault-policy-gitops-writer-read.hcl` (new): read on `secret/data/writers/gitops/*`
  and read/list on the matching metadata path. Nothing else.
- `vault-policy-external-secrets-read.hcl` and
  `vault-policy-argo-workflow-teams-rw.hcl`: an explicit `deny` on
  `secret/{data,metadata}/writers/*` appended. The existing grants are unchanged.

Owner steps, to run later and in this order (read-only check first, new policy,
then the two updated policies; canary before the denies on a shared policy):

```bash
cd infrastructure/k3s-preview/cluster-bootstrap/vault-config

# 1. Before: record what the two existing policies grant today.
vault policy read external-secrets-read > /tmp/esr.before.hcl
vault policy read argo-workflow-teams-rw > /tmp/awtrw.before.hcl

# 2. New policy (additive, affects no existing token).
vault policy write gitops-writer-read vault-policy-gitops-writer-read.hcl

# 3. Updated policies (only the appended deny blocks differ from step 1).
vault policy write external-secrets-read vault-policy-external-secrets-read.hcl
vault policy write argo-workflow-teams-rw vault-policy-argo-workflow-teams-rw.hcl

# 4. After: the diff must show only the appended deny blocks.
diff /tmp/esr.before.hcl <(vault policy read external-secrets-read)
diff /tmp/awtrw.before.hcl <(vault policy read argo-workflow-teams-rw)

# 5. Existing platform reads must still work for the ESO identity, for example:
vault token capabilities secret/data/platform/<existing-secret> # expect: read
```

Rollback: write the saved `*.before.hcl` files back with `vault policy write`
and remove the new policy with `vault policy delete gitops-writer-read`.

`tests/test_vault_policy_files.py` checks the repo text only (structure and
the grants described above). It does not prove how a live Vault evaluates them.

### backstage-teams-rw
Used by `vault-secrets-backend` in Backstage to read and write service secrets
under `secret/teams/*/*`.

```bash
vault policy write backstage-teams-rw vault-policy-backstage-teams-rw.hcl
```

### Backstage auth: Kubernetes auth (switched 2026-08-01)

`mctl-portal.yaml` sets `vaultSecrets.kubernetesRole: backstage`. Backstage
authenticates with the projected token of its own `backstage` ServiceAccount
— the same pattern as `vault-backup` below — instead of the long-lived
static token this replaced, which was revoked once with nothing to renew it
and took every Vault-backed route down until it was reissued by hand
(2026-08-01 incident, root cause for the switch).

```bash
vault write auth/kubernetes/role/backstage \
  bound_service_account_names=backstage \
  bound_service_account_namespaces=backstage \
  policies=backstage-teams-rw \
  ttl=1h
```

The plugin caches the issued token until 80% of its lease has elapsed and
re-logs in on expiry, or immediately if Vault rejects it, so a revoked token
self-heals. Confirmed working live 2026-08-01: `Vault kubernetes auth
succeeded` in the pod logs, DB-credentials card verified loading real
values. `vaultSecrets.token` and the `VAULT_TOKEN` key in the
`backstage-oauth` ExternalSecret are gone — Backstage itself no longer reads
`secret/platform/backstage/vault-token` at all.

**Rollback for Backstage specifically:** re-add `token: ${VAULT_TOKEN}` to
`vaultSecrets` in `mctl-portal.yaml` and the `VAULT_TOKEN` /
`secretKey: vault_token` entries to the `backstage-oauth` ExternalSecret
(reverting gitops#700 does both). No new token needs minting as long as the
token below is still live.

### mctl-api-erpact-deployer-read

Read-only access to one tenant secret, `secret/teams/erpact/deployer`'s
`DEPLOYER_API_TOKEN` property: the bearer token mctl-api uses to call the
erpact tenant's own site-deployer (mctl-api#486, cmd/api/main.go's
`erpactDeployer` construction), backing the temporary
`/api/v1/tenants/erpact/sites*` routes. Read at request time through
mctl-api's own `VaultReader`, not through an ExternalSecret env var -- the cluster-wide `vault-backend`
ClusterSecretStore's policy (`vault-policy-external-secrets-read.hcl`)
deliberately denies all of `secret/data/teams/*`, since it is reachable
from every namespace and any tenant path granted there becomes readable by
every other tenant. This policy, bound only to mctl-api's own Kubernetes
auth role below, is the narrow alternative.

```bash
vault policy write mctl-api-erpact-deployer-read vault-policy-mctl-api-erpact-deployer-read.hcl
```

### mctl-api auth: Kubernetes auth (migration in progress)

`mctl-api.yaml` sets `VAULT_KUBERNETES_ROLE: mctl-api`, which takes
precedence over `VAULT_TOKEN` (`mctl-api-secrets.yaml`) the same way
`kubernetesRole` does for Backstage. mctl-api already runs under its own
dedicated `mctl-api` ServiceAccount (`helm/templates/serviceaccount.yaml` in
the mctl-api repo) — no new identity needed, just the Vault role:

```bash
vault write auth/kubernetes/role/mctl-api \
  bound_service_account_names=mctl-api \
  bound_service_account_namespaces=mctl-api \
  policies=mctl-api-erpact-deployer-read \
  ttl=1h
```

Not confirmed live yet. Once the image with the Kubernetes-auth support
lands and this config change deploys: confirm `"auth":"kubernetes"` in the
`vault client enabled` startup log line and `vault kubernetes auth
succeeded` on first use, and exercise a route that reads Vault through it,
such as the ERPact site routes (or at minimum confirm no `vault auth:`
errors under load). Only after both
Backstage AND mctl-api are confirmed on Kubernetes auth does revoking
`secret/platform/backstage/vault-token` become safe — it is a shared
credential between the two, not a Backstage-only concern.

**Rollback for mctl-api specifically:** delete the `VAULT_KUBERNETES_ROLE`
line from `mctl-api.yaml` — `VAULT_TOKEN` is still configured and takes
over on the next pod restart, same one-line-revert pattern as Backstage.

### github-actions (GitHub OIDC JWT)

`build-image.yaml` no longer uses a long-lived `VAULT_TOKEN` GitHub Actions
secret. The job requests an OIDC JWT from `token.actions.githubusercontent.com`
(`permissions.id-token: write`) and logs into Vault `auth/jwt` as role
`github-actions`. The resulting token can only read
`secret/data/teams/+/+/repo-pat`.

**Applied and confirmed end to end on 2026-08-15**: `auth/jwt` is mounted, the
policy and role exist, and a real `build-image.yaml` run authenticated against
them. The block below is kept as the recreate-from-scratch recipe.

One-time apply (Vault admin token; `VAULT_ADDR=https://secrets.mctl.ai`).
Vault 1.17+ requires `bound_audiences` to match the JWT `aud` claim.

```bash
vault auth enable jwt

vault write auth/jwt/config \
  oidc_discovery_url="https://token.actions.githubusercontent.com" \
  bound_issuer="https://token.actions.githubusercontent.com"

vault policy write github-actions-repo-pat \
  infrastructure/k3s-preview/cluster-bootstrap/vault-config/vault-policy-github-actions-repo-pat.hcl

vault write auth/jwt/role/github-actions -<<'EOF'
{
  "role_type": "jwt",
  "user_claim": "sub",
  "bound_audiences": "https://github.com/mctlhq",
  "bound_claims_type": "glob",
  "bound_claims": {
    "repository": "mctlhq/mctl-gitops",
    "job_workflow_ref": "mctlhq/mctl-gitops/.github/workflows/build-image.yaml@*"
  },
  "policies": ["github-actions-repo-pat"],
  "ttl": "10m"
}
EOF
```

Vault must be able to fetch GitHub's OIDC JWKS over HTTPS (egress from the
vault namespace to `token.actions.githubusercontent.com`). The vault
namespace's NetworkPolicy is ingress-only, so nothing blocks this.

#### No Vault GitHub Actions secrets remain

All three were deleted on 2026-08-15, each after an org-wide
`gh search code` confirmed nothing referenced it:

- **`VAULT_ADDR`** (repo, `mctlhq/mctl-gitops`) — this one was actively
  breaking the JWT login. Its value had gone stale and answered
  `HTTP 410 Gone` from a runner. Because the step does
  `VAULT_ADDR="${VAULT_ADDR:-https://secrets.mctl.ai}"`, the stale secret
  silently *shadowed* the correct default, so every login died in ~0.3s with
  `Vault JWT login failed; skipping Vault PAT` while the Vault side was
  perfectly healthy. The step still reads `secrets.VAULT_ADDR` into its env,
  so recreating the secret remains a supported override — but it must be
  exactly `https://secrets.mctl.ai`. A `${SECRET:-sane-default}` fallback
  buys nothing while a wrong secret exists.
- **`VAULT_TOKEN`** (org, visibility ALL) — an earlier revision of this file
  said other repositories still read it. They do not: the only match for
  `secrets.VAULT_TOKEN` anywhere in the org was that sentence itself. There
  was never a repo-level `VAULT_TOKEN` on `mctlhq/mctl-gitops`.
- **`VAULT_PROVISION_TOKEN`** (repo and org) — zero references, unrelated to
  this flow, removed in the same sweep.

Actions secret *values* can never be read back, only names and update
timestamps. Verify consumers by searching code, not by inspecting the secret.

#### Reading a run

`build-image.yaml` discards Vault's error body, so the step log is all you get:

| Log line | Meaning |
|---|---|
| `Vault HTTP status: 200` | Login worked, PAT found |
| `Vault HTTP status: 404` | **Also success** — login and policy are fine, there is simply no `repo-pat` at that path |
| `Vault HTTP status: 403` | Login worked, the policy is wrong |
| `Vault JWT login failed` | Login itself was rejected — wrong `VAULT_ADDR`, or a claim does not match the role |

To probe without building anything, dispatch `build-image.yaml` with a
deliberately nonexistent `git_ref`: the Vault step runs first and checkout
then fails before GHCR login. Do not let a probe run to completion — a
successful build also pushes `:latest`.

To debug a *rejected* login, push a throwaway branch carrying an `on: push`
workflow with `id-token: write` that decodes the JWT payload claims and curls
`auth/jwt/login` with `-w '%{http_code}'`. Never log the raw JWT — it is a
bearer credential; print decoded claims only. `workflow_dispatch` will not
work here, as it only fires from the default branch.

**Rollback:** `vault auth disable jwt` plus
`vault policy delete github-actions-repo-pat`. No workflow change is needed —
`build-image.yaml` falls back to the GitHub App token on its own, which is
exactly what it did for the whole period this role did not exist.

### vault-backup
Used by the `vault-backup` CronJob (namespace `vault`) to take a raft snapshot.
No long-lived token: the CronJob authenticates via Kubernetes auth using the
projected SA token of the `vault-backup` ServiceAccount.

```bash
# 1. Policy
vault policy write vault-backup vault-policy-vault-backup.hcl

# 2. Kubernetes auth role binding the vault-backup SA to the policy.
#    Short TTL is fine — the CronJob only needs the token for one snapshot.
vault write auth/kubernetes/role/vault-backup \
  bound_service_account_names=vault-backup \
  bound_service_account_namespaces=vault \
  policies=vault-backup \
  ttl=10m
```

After both commands run, the CronJob is self-sufficient and rotates auth on
every run. The legacy static token at `secret/platform/vault/backup-token`
can be deleted once the next scheduled run succeeds.

### coolify-mcp
Used by `mctl-coolify-mcp`'s multi-tenant mode (`mctlhq/mctl-coolify-mcp`,
`MCP_TENANCY=multi`) to store per-tenant Coolify credentials and OAuth AS
state, self-service: each tenant enrolls and revokes their own record while
the process runs, which is why this cannot be served by ESO (read-only
mount, no write path) the way `projects-mcp` is.

**This service gets its own dedicated KV v2 mount, `coolify-mcp-users/`, not
a path under the shared `secret/` mount.** Its `VaultClient` (`src/lib/vault.ts`
in that repo) takes a single `mount` string and uses it verbatim as the Vault
API path segment (`${mount}/data/${key}`), which only resolves if a secrets
engine is actually enabled at that exact path — a subpath of `secret/` would
404, since `secret/` itself is the mount and Vault does not treat `secret/teams/labs/coolify-mcp`
as anything special within it. A small dedicated mount per hosted service
that needs a write path (unlike everything else here, which reads through
ESO) keeps its ACL off the shared mount's surface entirely. No `delete`
capability anywhere — only `destroy`, since KV v2's `delete` tombstones the
current version but leaves every prior version readable, which would make a
revocation not actually revoke.

No dedicated ServiceAccount exists yet for this service — `labs` currently
shares its `default` SA across 15+ deployments in `platform-gitops/services/labs/`,
and binding this role to `default` would let every one of them authenticate
as `coolify-mcp` and read tenant Coolify tokens. This role is bound ahead of
that ServiceAccount's creation; **do not deploy `coolify-mcp` until
`platform-gitops/services/labs/coolify-mcp/values.yaml` sets
`serviceAccount: {create: true}`** (the `claude-remote` pattern), or the
Kubernetes-auth login will fail closed — safe, but worth knowing why up
front, since the failure mode looks like a login bug rather than a missing
identity.

```bash
# 1. Dedicated KV v2 mount — not a path under secret/, see above.
vault secrets enable -path=coolify-mcp-users -version=2 kv

# 2. Policy
vault policy write coolify-mcp vault-policy-coolify-mcp.hcl

# 3. Kubernetes auth role, bound to the ServiceAccount the service's own
#    values.yaml must create before this role can ever be assumed.
vault write auth/kubernetes/role/coolify-mcp \
  bound_service_account_names=labs-coolify-mcp-base-service \
  bound_service_account_namespaces=labs \
  policies=coolify-mcp \
  ttl=1h
```

Deployment must set `VAULT_KV_MOUNT=coolify-mcp-users` (not a `teams/...`
path) to match.

Applied and confirmed live 2026-09-20: mount, policy and role all three, plus
the dedicated ServiceAccount from a follow-up PR. First deploy crash-looped
until three separate fixes landed — wrong container command, `undici`/Node 20
incompatibility, and this policy missing `create` on `metadata/*` — the last
of which 403'd every first-ever write (including `oauth-state` on first boot)
until fixed live, then backported to the `.hcl` file above.

### pa-telegram (PA transit KEK)
Used by the production Personal Assistant in `mctl-telegram`
(mctlhq/mctl-telegram#1539; client in mctlhq/mctl-telegram#1540). A linked
account's OAuth token is sealed with its own DEK, and the DEK is wrapped by the
transit key `pa-connections` (threat model T3). The key is non-exportable and
only this role can encrypt or decrypt with it, so a database copy alone yields
no token.

The server logs in with Kubernetes auth using a projected token of the
platform-owned ServiceAccount `labs-mctl-telegram-pa` with audience `vault`,
mounted at `/var/run/secrets/vault/token` (stage B2 of the rollout). The
role's `audience=vault` refuses the default ServiceAccount token, which has the
API server audience.

The transit mount does not exist yet; step 1 creates it. Nothing else on this
Vault uses transit today.

```bash
# 1. Transit engine and the key. exportable=false and
#    allow_plaintext_backup=false are the defaults; set them explicitly so
#    the intent is on record.
vault secrets enable transit
vault write -f transit/keys/pa-connections type=aes256-gcm96 \
  exportable=false allow_plaintext_backup=false

# 2. Policy: update on transit/encrypt and transit/decrypt of that key only.
vault policy write pa-telegram vault-policy-pa-telegram.hcl

# 3. Kubernetes auth role, bound to the one ServiceAccount and audience.
vault write auth/kubernetes/role/pa-telegram \
  bound_service_account_names=labs-mctl-telegram-pa \
  bound_service_account_namespaces=labs \
  audience=vault \
  policies=pa-telegram \
  ttl=1h

# 4. Check: the policy grants nothing but the two paths.
vault policy read pa-telegram
```

Residual risks:
- Anyone who can schedule a pod in `labs` can use the ServiceAccount. Doing
  that takes a merge to this repository, which already controls the server.
- A Vault administrator can grant themselves decrypt. The Vault audit log
  records every call.
- The in-cluster listener has no TLS (F15, mctl-gitops#3078), so the Vault
  token and an unwrapped DEK cross the pod network in clear. The owner
  accepted this on 2026-11-29 until #3078 is done.

### libertex-mcp (Libertex session transit)

Used by admins/libertex-mcp (mctlhq/mctl-libertex-mcp, src/vault.ts). When
DATABASE_URL is set, the Libertex session JSON is encrypted with Vault Transit
and stored as ciphertext in Postgres. The code always sends a derivation
context (libertex-mcp/session/v1|<owner_id>), so the key must be derived=true;
Vault rejects a context on a non-derived key. Defaults in the code: mount
libertex-transit, key libertex-session, Kubernetes JWT at the default
ServiceAccount token path unless VAULT_JWT_PATH is set.

The server logs in with Kubernetes auth (role libertex-mcp) using a projected
token of the platform-owned ServiceAccount admins-libertex-mcp with audience
vault, mounted at /var/run/secrets/vault/token (same pattern as pa-telegram).
The deployment sets VAULT_ADDR, VAULT_ROLE and VAULT_JWT_PATH
(platform-gitops/services/admins/libertex-mcp/values.yaml), and the Vault
ingress allowlist admits only this pod from admins
(bootstrap/templates/core-infra/vault-netpol.yaml).

Applied on 2026-12-18. For a new Vault instance, an administrator runs the
following once from this directory with `VAULT_ADDR=https://secrets.mctl.ai`.
Keep the existing mount and key when updating a role or policy. Losing the key
would make stored sessions unreadable.

```bash
# 1. Dedicated transit mount and the derived key.
vault secrets enable -path=libertex-transit transit
vault write -f libertex-transit/keys/libertex-session type=aes256-gcm96 \
  derived=true exportable=false allow_plaintext_backup=false

# 2. Policy: update on encrypt and decrypt of that key only.
vault policy write libertex-mcp vault-policy-libertex-mcp.hcl

# 3. Kubernetes auth role, bound to the one ServiceAccount and audience.
vault write auth/kubernetes/role/libertex-mcp \
  bound_service_account_names=admins-libertex-mcp \
  bound_service_account_namespaces=admins \
  audience=vault policies=libertex-mcp ttl=1h

# 4. Check.
vault read libertex-transit/keys/libertex-session   # derived=true
vault policy read libertex-mcp
vault read auth/kubernetes/role/libertex-mcp
```

### Streamline authority and relay

The KV prefix `secret/streamline/` holds the material of the Streamline
access-decision process. It is deliberately outside `platform/` (read by the
cluster-wide `vault-backend` store) and `teams/` (read and written by the
Backstage and Argo Workflows roles), so no other policy grants it
(`tests/test_streamline_authority.py`).

| Entry | Properties | Read by |
|---|---|---|
| `streamline/authority-tls` | `tls.crt`, `tls.key`, `ca.crt` (client CA) | `streamline-authority` |
| `streamline/enrollment` | `enrollment.json`, one string of canonical JSON | `streamline-authority` |
| `streamline/reader` | `username`, `password`, `dsn` | `streamline-authority`, `streamline-db-creds` |
| `streamline/relay-client` | `ca.crt` (server CA), `tls.crt`, `tls.key` | `streamline-relay` |

`username` is `streamline_authority_reader`. `dsn` is a URL for database
`mctl-api` on `shared-pg-rw.platform-db.svc:5432` with `sslmode=require` and
`pool_max_conns=2`; percent-encode the password in it, or generate one from
letters and digits only.

The policy and role commands are in the header of each
`vault-policy-streamline-*.hcl`; the owner's bootstrap script, kept outside
this repository, writes the same rules and roles. Write the entries, policies
and roles before merging the change that reads them.

### vault-human-auth-iac (human sign-in through ZITADEL)

Humans sign in to Vault through ZITADEL (`auth.mctl.ai`) on the `auth/mctl`
mount, and get access from the `groups` claim: `admins` maps to the `admin`
policy, a tenant name to `human-tenant-<tenant>`: read and write on
`secret/teams/<tenant>/*`. That policy grants no destroy and no metadata
write, and keeps `<service>/database` read only
(docs/runbooks/vault-human-auth.md). None of that is typed here: the
`vault-human-auth-iac` Job (Argo CD Application of the same name, namespace
`vault-human-auth-iac`) declares the mount, its role, the external groups,
their aliases and the tenant policies with OpenTofu, and re-applies hourly.

The only hand-applied part is the Job's own identity: the policy
`vault-human-auth-iac` and the Kubernetes auth role that hands it out. The
policy covers `sys/auth/mctl` (no delete), `sys/mounts/auth/mctl` (+`tune`),
`auth/mctl/{config,role/*}`, `identity/group*`,
`identity/group-alias*`, `sys/policies/acl/human-tenant-*`, and the audit
device at `sys/audit/stdout` (plus listing `sys/audit`; no delete), and no
secret data. It cannot write the `admin` policy, create tokens, or touch any other
auth mount. It is still admin-equivalent in effect, since it decides which
identity lands in which policy group; read the header of the `.hcl`.

One-time apply (owner, admin token, `VAULT_ADDR=https://secrets.mctl.ai`).
Safe before the Job exists: the role binds a ServiceAccount that Argo CD
creates later.

```bash
vault policy write vault-human-auth-iac \
  infrastructure/k3s-preview/cluster-bootstrap/vault-config/vault-policy-vault-human-auth-iac.hcl

vault write auth/kubernetes/role/vault-human-auth-iac \
  bound_service_account_names=vault-human-auth-iac \
  bound_service_account_namespaces=vault-human-auth-iac \
  token_policies=vault-human-auth-iac \
  token_ttl=10m \
  token_max_ttl=10m
```

Check: `vault policy read vault-human-auth-iac` matches the file, and
`vault read auth/kubernetes/role/vault-human-auth-iac` shows the one
ServiceAccount, the one namespace and the one policy.

Proven on a local Vault 1.17.2 (the live version) with a token holding only
this policy: the OpenTofu root creates everything, re-plans clean, adds and
removes a tenant, and rotates the client; reading any `secret/` path, reading
or writing any other policy (`admin` included), disabling the mount, enabling
another auth method, writing a Kubernetes auth role and creating a token are
all refused (403). Each grant was checked by removing it: without
`sys/mounts/auth/mctl` the apply fails, while `read` on `sys/auth/mctl`,
`sudo` on `sys/mounts/auth/mctl`, `list` anywhere and `create` on the
`identity/*/id` paths turned out unneeded and are not granted.

**The audit device** (`iac/audit.tf`, docs/runbooks/vault-audit.md) added
`read`+`sudo` on `sys/audit` and `update`+`sudo` on `sys/audit/stdout`.
Proven the same way on a local Vault 1.17.2 with a token holding only this
policy: the root enables the device, re-plans clean, and re-enables it after
root disables it; removing any one of the four capabilities makes the apply
fail with 403; disabling `stdout`, enabling any other audit path, and
re-enabling `stdout` with other options (`log_raw=true`) are all refused.

**The move from `auth/oidc` to `auth/mctl`** (docs/runbooks/vault-human-auth.md)
needed a temporary `sys/remount` grant, limited by `allowed_parameters` to
`from=auth/oidc`, `to=auth/mctl`. The cleanup step removed it and renamed the
`oidc` paths to `mctl`, so the Job keeps no remount ability. The owner
applied that file before the cleanup change merged, as above, and it was
diffed byte-identical (the Job touches only `mctl` paths by then). The end
state was proven on a local Vault 1.17.2: the root re-plans clean, and
`sys/remount` gets a 403.

**Rollback:** `vault delete auth/kubernetes/role/vault-human-auth-iac` and
`vault policy delete vault-human-auth-iac`. The Job then fails at login and
changes nothing; what it already declared stays as it is.

## ESO tenant isolation

ESO reads Vault through separate identities. The split exists because a
`ClusterSecretStore` is usable from every namespace and authenticates as the ESO
controller's own ServiceAccount — so any path it can read is readable by every
tenant, regardless of which namespace the `ExternalSecret` lives in. A tenant
naming another tenant's `remoteRef.key` is enough to read it.

| Store | Kind | Vault role | Scope |
|---|---|---|---|
| `vault-backend` | ClusterSecretStore | `external-secrets` | `secret/data/platform/*` only |
| `tenant-store` (per tenant ns) | SecretStore | `eso-tenant-{name}` | `secret/data/teams/{name}/*` |
| `cnpg-db-creds` (platform-db) | SecretStore | `cnpg-db-creds` | `secret/data/teams/+/+/database` |
| `cnpg-postgres-backup` (platform-db) | SecretStore | `cnpg-postgres-backup` | `secret/data/backups/postgres-backup` |
| `photos-offsite` (photos) | SecretStore | `photos-offsite` | `secret/data/backups/photos-offsite` |
| `glovo-db-creds` (platform-db) | SecretStore | `glovo-db-creds` | `secret/data/platform/mctl-glovo/database-*` |
| `egress-signer` (mctl-mcp-runtime) | SecretStore | `mcp-runtime-egress-signer` | `secret/data/mcp-runtime/egress-signer` |
| `mcp-store` (mctl-mcp-runtime, platform-db) | SecretStore | `mcp-runtime-store` | `secret/data/mcp-runtime/database` |
| `grant-signer` (mctl-mcp-runtime) | SecretStore | `mcp-runtime-grant-signer` | `secret/data/mcp-runtime/grant-signer` |

**Never add `teams/*` back to `external-secrets-read`** — that single line is
what made every tenant's secrets readable from every other tenant namespace.

Per-tenant roles are created by the `wft-create-tenant` workflow. To create one
by hand (or to backfill an existing tenant):

```bash
sed 's/${TENANT}/labs/g' vault-policy-tenant-eso.hcl.tmpl \
  | vault policy write eso-tenant-labs -

vault write auth/kubernetes/role/eso-tenant-labs \
  bound_service_account_names=tenant-eso \
  bound_service_account_namespaces=labs \
  policies=eso-tenant-labs \
  ttl=1h
```

The `platform-db` store is a one-off, created the same way from
`vault-policy-cnpg-db-creds-read.hcl` (see the header of that file).

**Multi-team tenants (`tenant.teams`).** The role name follows the *namespace*,
not the tenant: a tenant with teams renders one namespace per team
(`{tenant}-{team}`) and therefore needs one `eso-tenant-{namespace}` role each,
since `bound_service_account_namespaces` matches exact namespaces. No tenant
uses `tenant.teams` today, and `wft-create-tenant` only creates the single
bare-tenant role — create the extra roles by hand before enabling teams for a
real tenant, or ExternalSecrets in the sub-namespaces will fail with a 403.

Verify a tenant cannot reach another tenant's prefix:

```bash
vault token capabilities <tenant-token> secret/data/teams/<other-tenant>/x  # → deny
```

### Glovo C2 ESO roles

The Glovo C2 service's keys under `secret/platform/mctl-glovo/*` are read through
namespaced SecretStores with their own Vault roles, never through `vault-backend`
(mctlhq/mctl-gitops#2759). `vault-backend` and `argo-workflow-teams-rw` both deny
the prefix once the last step below is done.

| Store | Kind | Vault role | Policy | Scope |
|---|---|---|---|---|
| `mctl-glovo-vault` (mctl-glovo ns) | SecretStore | `eso-mctl-glovo` (SA `mctl-glovo-eso`) | `eso-mctl-glovo` | `secret/data/platform/mctl-glovo/*` |
| `glovo-db-creds` (platform-db ns) | SecretStore | `glovo-db-creds` (SA `glovo-db-creds`) | `glovo-db-creds-read` | `secret/data/platform/mctl-glovo/database-*` |
| `mctl-api-control-vault` (mctl-api ns) | SecretStore | `eso-mctl-api-control` (SA `mctl-api-control-eso`) | `eso-mctl-api-control` | `secret/data/platform/mctl-glovo/control-caller` only |

The second store exists because the CNPG managed-role passwords are synced into
platform-db (`glovo-c2-runtime-db-creds`, `glovo-c2-migrator-db-creds` in
`infra-components/data/cnpg/shared/secrets.yaml`), so the service's own namespace
store cannot serve them. It follows the `cnpg-db-creds` pattern exactly; the policy
grants only the two `database-*` keys, not the signing keys or the control-caller.

Policy files: `vault-policy-eso-mctl-glovo.hcl`, `vault-policy-glovo-db-creds-read.hcl`,
`vault-policy-eso-mctl-api-control.hcl` (read on `secret/data/...`, read and list on
`secret/metadata/...`).

```bash
vault policy write eso-mctl-glovo vault-policy-eso-mctl-glovo.hcl
vault write auth/kubernetes/role/eso-mctl-glovo \
  bound_service_account_names=mctl-glovo-eso \
  bound_service_account_namespaces=mctl-glovo \
  policies=eso-mctl-glovo ttl=1h

vault policy write glovo-db-creds-read vault-policy-glovo-db-creds-read.hcl
vault write auth/kubernetes/role/glovo-db-creds \
  bound_service_account_names=glovo-db-creds \
  bound_service_account_namespaces=platform-db \
  policies=glovo-db-creds-read ttl=1h

vault policy write eso-mctl-api-control vault-policy-eso-mctl-api-control.hcl
vault write auth/kubernetes/role/eso-mctl-api-control \
  bound_service_account_names=mctl-api-control-eso \
  bound_service_account_namespaces=mctl-api \
  policies=eso-mctl-api-control ttl=1h
```

No `audience` is set, same as the `eso-tenant-*` roles. Whoever runs these writes
should first compare any existing live policy or role with the repo file and not
overwrite a different one blindly.

**Order matters.** Two policies deny the prefix: `external-secrets-read` (the
`vault-backend` identity) and `argo-workflow-teams-rw` (identity `argo-workflow`).
Applying either early cuts off every consumer still on `vault-backend`. Order:

1. Create both policies and both roles (above).
2. Merge this PR and the namespace PR (mctlhq/mctl-gitops#2736); Argo CD syncs the
   platform-db SecretStore and the switched ExternalSecrets. The `mctl-glovo`
   namespace, SecretStore and ExternalSecrets render only while Glovo is deployed
   (`deploy=true`); while it is dark they do not exist.
3. Verify every ExternalSecret that reads the prefix is `Ready` through the new
   stores (`kubectl get externalsecret -A`, status only, never Secret data):
   `platform-db` -> `glovo-db-creds` always, and `mctl-glovo` -> `mctl-glovo-vault`
   whenever that namespace exists.
4. Write BOTH `external-secrets-read` and `argo-workflow-teams-rw` from the repo
   files with `glovo-eso-vault-setup.sh deny` (operator script, kept outside the
   repo). Its read-only pre-flight observes the namespace explicitly:
   - `mctl-glovo` observed `NotFound` (Glovo dark): it requires only the two C2
     ExternalSecrets in platform-db (`glovo-c2-runtime-db-creds`,
     `glovo-c2-migrator-db-creds`), both on `glovo-db-creds` and `Ready`;
   - `mctl-glovo` exists: its ExternalSecrets must also be present, on
     `mctl-glovo-vault` and `Ready`;
   - any other failure to observe (timeout, forbidden, unreachable) aborts.
   In both states no ExternalSecret or ClusterExternalSecret anywhere may read the
   prefix through a ClusterSecretStore. The drift guard compares each live policy
   with its repo file per path block (path to capability set, through the parser in
   `scripts/check-vault-policy-capabilities.py`): the only differences allowed are
   added `deny` blocks (the prefix denies; the `writers/*` denies that the live
   `external-secrets-read` still lacks); a live block absent from the repo file, or
   present with different capabilities, aborts. The structural diff is printed
   before anything is written, and the write needs `CONFIRM=yes` or an interactive
   `yes` on a tty (no tty and no `CONFIRM=yes` refuses).

The deny may be applied while Glovo is dark, and applying it BEFORE Glovo's own
deploy flips is the intended safe order: the deny then lands while no consumer of
the prefix exists outside the two new stores. The `mctl-glovo` role and store are
validated at the first deploy.

Pre-deploy checklist (before flipping `deploy=true` for Glovo): the `eso-mctl-glovo`
role and policy exist (`glovo-eso-vault-setup.sh verify`); after the sync, confirm the
`mctl-glovo` ExternalSecrets go `Ready` through `mctl-glovo-vault`. If they do not,
fix the role or store before anything depends on them; the deny is already in place,
so there is no fallback to `vault-backend`.

`tests/test_no_glovo_prefix_on_vault_backend.py` (CI, `vault-policy-check`) fails if
any ExternalSecret in the repository, plain YAML or Helm template, reads the prefix
through a ClusterSecretStore, so the deny cannot silently break a consumer again.

**The `argo-workflow-teams-rw` deny and what it does not do.** The live role
`argo-workflow` (SA `argo-workflow-sa` in `argo-workflows`) carries three policies:
`argo-workflow-platform-rotator`, `argo-workflow-provisioner` and
`argo-workflow-teams-rw`. The last one's `platform/*` grant could read, overwrite and
delete the prefix; the explicit deny removes that. The other platform-path policies do
not reach the prefix directly (`github-actions-repo-pat`: `teams/+/+/repo-pat`; `argo-workflow-platform-rotator`:
`github-app`, `mctl-agent/tokens`; `backstage-teams-rw` and `provisioning`:
`platform/teams/*` only).

An earlier note here said tenant SSO users can write WorkflowTemplates. A live check
does not corroborate it: `kubectl auth can-i create workflows`, `workflowtemplates`,
`clusterworkflowtemplates` and `cronworkflows` in `argo-workflows` is `no` for a
tenant SSO user and for the `sso-team-*` ServiceAccounts, which are bound to a
view role. The claim was withdrawn (mctlhq/mctl-gitops#2759).

**Platform trust boundary (open, accepted until the owner decides otherwise).** The
prefix is unreadable outside Glovo's stores except for the platform-admin-equivalent
identities listed here:

- Vault role `argo-workflow` (SA `argo-workflow-sa`, ns `argo-workflows`):
  `argo-workflow-provisioner` can create and update `sys/policies/acl/tenant-*` and
  `eso-tenant-*`, and `auth/kubernetes/role/eso-tenant-*` and `argo-workflow-tenant-*`.
  A holder can mint a policy that reads `platform/mctl-glovo/*`, bind a role to a
  ServiceAccount it controls and read the prefix; the deny in
  `argo-workflow-teams-rw` does not stop that, because the policy is new. In practice
  `argo-workflow == Vault admin-equivalent`. Platform actors that can run as that SA:
  SSO group admins (`argo-workflows-admin`), the `mctl-api` ServiceAccount through
  RoleBinding `mctl-api-workflow-submitter` (create workflows in `argo-workflows`),
  and cluster-admin. Narrowing `argo-workflow-provisioner` is an owner decision and is
  not done here.
- `vault-human-auth-iac`: admin-equivalent, platform-only.
- The ESO controller: its ClusterRole `external-secrets-controller` can create
  `serviceaccounts/token` cluster-wide with no `resourceNames`. Anyone who can create
  a SecretStore in `mctl-glovo` or `platform-db` that names the SA reads the prefix.
  The gate is review of PRs to mctl-gitops, and tenant values must never choose the
  destination namespace `mctl-glovo` or `platform-db`.

**mctl-api control-caller store.** `platform/mctl-glovo/control-caller` is read by
mctl-api for the kill switch (mctlhq/mctl-gitops#2742) through its own namespaced
store, `mctl-api-control-vault` in the `mctl-api` namespace, and not through
`vault-backend` (denied) and not through the service's `mctl-glovo-vault` (a
different namespace). Its identity is separate from everything above: ServiceAccount
`mctl-api-control-eso` (used only by ESO token requests, `automountServiceAccountToken:
false`, no pod runs as it) bound to Vault role `eso-mctl-api-control`, whose policy
`eso-mctl-api-control` reads exactly `secret/data/platform/mctl-glovo/control-caller`
and read,list on its metadata path: no wildcard, so the service's signing keys,
database passwords and tailnet key stay out of reach of a compromised mctl-api
namespace. `tests/test_vault_glovo_eso_policy.py` pins the one-key shape (a glob, the
prefix wildcard, an extra capability or a missing rule each fail it) and the
expectations table pins the denied neighbours.

Ordering for #2742: the template renders nothing until `apiC2Control.enabled` (which
itself needs the released chart slots, see mctlhq/mctl-api's extra* values). Create
the role and policy first (`glovo-eso-vault-setup.sh verify` checks all three roles);
after the sync the ExternalSecret `mctl-api-c2-control-caller` must go `Ready` on
`mctl-api-control-vault`. Do not write the control-caller value into Vault before the
deny is in place; the deny may be applied first, as the consumer does not exist until
the switch is lit.

**Identity caveats.** A pod creator in a namespace can set `serviceAccountName` to any
ServiceAccount there, so `mctl-glovo-eso` (and `glovo-db-creds` in platform-db, and `mctl-api-control-eso` in mctl-api) is only
as private as the namespace's RBAC: keep pod creation in `mctl-glovo` and `platform-db`
platform-only (no tenant RoleBindings there; the mctl-api namespace is platform-owned, created and synced by Argo CD only). `automountServiceAccountToken: false` on
the SA does not stop a pod spec that opts in. ESO obtains tokens for these SAs through
its ClusterRole `external-secrets-controller` (`serviceaccounts/token` `create`,
cluster-wide, no `resourceNames`).

Verify the split: a token from the `eso-mctl-glovo` role must not read
`secret/data/platform/argocd/*` (nothing outside its prefix is granted), and a token
from the `external-secrets` role or the `argo-workflow` role must get `deny` on
`secret/data/platform/mctl-glovo/x`
(`vault token capabilities <token> secret/data/platform/mctl-glovo/x`).

## Vault Secret Structure

```
secret/
├── platform/
│   ├── github-app          ← GitHub App credentials (ArgoCD + Backstage)
│   │   app-id, client-id, client-secret, installation-id, private-key
│   ├── argocd/
│   │   └── github-oauth    ← no reader in this repo (was the ArgoCD Dex GitHub connector)
│   ├── backstage/
│   │   └── database        ← Backstage PostgreSQL credentials
│   └── vault/
│       └── r2-backup       ← Vault backup R2 credentials
└── teams/
    └── {team}/
        └── {service}       ← Service secrets (KEY=value, managed via Backstage UI)
            /database        ← DB credentials (written by wft-provision-database)
            /repo-pat        ← Private registry PAT (optional)
```

Note the absence of a `platform/teams/...` branch. Nothing writes one; a
reader that assumed it existed is what broke the DB-credentials card
(mctl-portal#51).
