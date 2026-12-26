# ZITADEL (auth.mctl.ai)

Platform identity provider: [ZITADEL](https://zitadel.com) v4, running in the
`zitadel` namespace. Chosen 2026-10-03 for the unified-identity epic
(mctlhq/.github#91); this deployment is work item `zitadel-deployment`
(mctlhq/mctl-gitops#1499).

| Piece | Where |
| --- | --- |
| ArgoCD Application + chart values | `platform-gitops/bootstrap/templates/core-infra/zitadel.yaml` |
| ExternalSecrets, login service key, NetworkPolicy, /debug edge deny, scrape | `platform-gitops/infra-components/identity/zitadel/` |
| Database (role `zitadel`, db `zitadel`) | `platform-gitops/infra-components/data/cnpg/shared/` |
| Alerts | `observability/vm-rules/zitadel-alerts.yaml` |
| Health probe | `observability/blackbox/vmprobes.yaml` (`zitadel-public`) |
| Vault | `secret/platform/zitadel`, `secret/platform/zitadel/database` |

Two Deployments: `zitadel` (API, Console at `/ui/console`, OIDC/OAuth/SAML
endpoints) and `zitadel-login` (the Login V2 UI at `/ui/v2/login`), both on
`auth.mctl.ai`.

Phase 1 scope: the instance, Console, Login UI and one break-glass admin. No
SMTP (no email verification or password reset by mail), no external identity
providers, no OIDC clients. Those come with mctl-api#434 and the
platform/tenant SSO items, each with its own change to the egress policy.

## First deploy

1. Seed Vault. Re-submitting the bootstrap workflow is safe — every path is
   `write_if_missing`, existing secrets are skipped:
   `argo submit -n argo-workflows --from clusterworkflowtemplate/bootstrap-platform`
2. ArgoCD syncs `shared-pg` (role + Database) and `zitadel`. Check
   `kubectl -n platform-db get database zitadel-db` reports `applied: true`,
   `kubectl -n zitadel get externalsecret` all `SecretSynced` and
   `kubectl -n zitadel get certificate` `Ready`.
3. The sync then runs `zitadel-init` (wave 1) and `zitadel-setup` (wave 2) as
   Sync hooks, then starts both Deployments (wave 3). The first setup builds
   every projection and can take several minutes.
4. `curl -fsS https://auth.mctl.ai/.well-known/openid-configuration` returns
   the discovery document with `"issuer":"https://auth.mctl.ai"`, and
   `curl -fsS https://auth.mctl.ai/ui/v2/login/healthy` returns 200.
5. `curl -s -o /dev/null -w '%{http_code}' https://auth.mctl.ai/debug/metrics`
   returns 403 (the edge deny), not 200.
6. Sign in to `https://auth.mctl.ai/ui/console` as the break-glass admin (below)
   and register a second-factor for it.

## Break-glass admin

User `mctl-admin` in organization `MCTL` (the login name is
`mctl-admin@mctl.auth.mctl.ai` unless the org's login policy changes it), password
in Vault `secret/platform/zitadel` → `admin-password`. It has IAM_OWNER.

The password in Vault is read by the setup job **only when the instance is
first created**. Changing it in Vault later does nothing to the account:
change it in the Console, then write the new value to Vault so the two agree.
Keep this account for emergencies; day-to-day admins get their own users
(see "Platform admins" below).

## Declarative configuration (#1520)

ZITADEL's own configuration (login policies, organizations, projects, OIDC
applications, users) is declared in `platform-gitops/helm-charts/zitadel-iac/iac/`
and applied by OpenTofu, not clicked in the Console. A change made only in the
Console is drift: the next apply either reports it or reverts it.

- **Who applies.** The `zitadel-iac` Job, a PostSync hook of the `zitadel`
  Application, so it runs after every sync. Its inputs (the root, the
  allowed actions, the image) are the regular ConfigMap `zitadel-iac-inputs`,
  so changing any of them makes the Application OutOfSync and auto-sync
  runs the Job. A hook is never diffed, so an input kept only in a hook would
  merge without ever being applied. Its image
  (`platform-gitops/images/zitadel-iac`) carries OpenTofu and the pinned
  provider. It never downloads anything at run time.
- **Credential.** The ZITADEL System API user `iac`. It is declared in the
  runtime config (`SystemAPIUsers`) by the certificate of the cert-manager key
  pair `zitadel-iac-key`, with System membership `IAM_OWNER` and `ORG_OWNER`.
  ZITADEL mounts only the certificate; only the Job mounts the private key.
  No console-created service user exists.
- **State.** The OpenTofu `kubernetes` backend, in the `zitadel` namespace:
  Secret `tfstate-default-zitadel-iac`, locked by Lease
  `lock-tfstate-default-zitadel-iac`.
- **Guard.** The Job plans, then applies only if every planned action is in
  `allowedActions` (`helm-charts/zitadel-iac/values.yaml`). Deletes are never an
  action class there: every address the plan destroys or replaces must be
  listed in `allowedDeletes`, and the count of addresses read must match the
  JSON plan's deletes. Otherwise it fails before apply, and the plan is in its
  log. Widen either list in the PR that needs it, naming exact addresses. A
  plan with no changes exits without applying.
- **Reading a run.** `kubectl -n zitadel logs job/zitadel-iac`. The Job is
  replaced on the next sync.
- **Break-glass.** If every human admin loses their passkey, the `iac` key
  can still change any policy. Declare the fix in `iac/`, or run the image by
  hand with the key mounted. Rotating the key: delete Secret `zitadel-iac-key`,
  let cert-manager reissue it, restart the `zitadel` Deployment.
- **CI.** `validate-manifests.yml`, job `zitadel-iac`, runs `fmt -check`,
  `init -lockfile=readonly` and `validate`, and renders the chart. A provider
  bump changes `iac/versions.tf`, `iac/.terraform.lock.hcl` and the image
  together.

### Sign-in policy (#1520 S2)

Every sign-in needs a WebAuthn authenticator (a passkey or a security key):

- A passkey sign-in works on its own.
- A password sign-in must add a U2F second factor (WebAuthn, not TOTP). A
  user with none enrolled is sent to enrol one, with no skip.
- Self-registration is off and the password-reset link is hidden. Accounts
  are declared here (S3), not signed up for.
- Organizations are created by this repository only
  (`instance_restrictions.tf`); `allow_register` covers user accounts, not
  organizations.

Login V2 has no "passkeys only" switch: `user_login = false` also disables
passkeys, leaving only external IdPs, and no API removes an existing password.
So passwords remain but never suffice alone.

Recovery if an admin loses every authenticator: the `iac` break-glass key
above. Remove their WebAuthn registrations through the API with it, so they can
enrol again.

### Platform admins

`iac/admins.tf` holds the one list of platform admins. Each of them holds
every admin grant: Argo CD `admins`, Vault `admins` and Cloudflare Access
`access`. The MCTL API project has no roles, so there is nothing to grant
there: any `MCTL` user, and any user of a tenant organization (see "mctl-api
audience"), gets its token, and mctl-api grants nothing based on ZITADEL
roles yet.

- **Break-glass.** `mctl-admin` is in `break_glass_admins` and is looked up
  by its login name. It is not created by this root.
- **Personal accounts.** These come from Vault
  `secret/platform/zitadel/admins`, one field per person. The field name is
  the account's stable key, a plain handle matching `^[a-z0-9][a-z0-9._-]*$`
  (no `@`, never `mctl-admin`): it addresses the user and its grants. The
  value is a JSON object
  `{"email", "first_name", "last_name", "preferred_language", "username"}`,
  where `preferred_language` is optional and defaults to `en`,
  `username`, optional, is the login name when it should differ from the key
  (same pattern; login names must be unique), and `github_login`, optional,
  is the admin's GitHub login (see "GitHub login claim"). ExternalSecret
  `zitadel-iac-admins` extracts the secret into `admins.json`, and the pod
  passes it on as `TF_VAR_platform_admins`. The owner writes the secret;
  it is never in git:

  ```sh
  vault kv put secret/platform/zitadel/admins \
    <user_name>='{"email": "<email>", "first_name": "<first>", "last_name": "<last>", "preferred_language": "en"}'
  # a second admin later: vault kv patch secret/platform/zitadel/admins <user_name2>='{...}'
  ```

  The user is created like a tenant user. It has no password and an
  unverified e-mail, so an invitation goes out. Redeeming it in Login V2
  enrols a passkey. The instance login policy is unchanged: a password alone
  never suffices.
- **Fail closed.** The pod cannot start if the Vault path is missing or was
  never read, because ESO creates no Secret and the `secretKeyRef` is not
  optional. If a later read fails, ESO keeps the last content
  (`deletionPolicy: Retain`). OpenTofu refuses an empty or malformed object
  (variable validation). In none of these cases does a plan remove an admin
  or a grant.
- **Renaming a personal admin's login** is `username` on the existing entry,
  never a new field name: a new key is a new user with a new ID, and the ID
  is the `sub` that Argo CD, Vault, Cloudflare Access, mctl-api and the
  passkeys know. The plan is an in-place update of `user_name` (proven on
  v4.19.2 with provider 3.8.7 before `username` was added); nothing that
  matches on the ID changes. What does follow the login name is display
  only: mctl-api's `User.ID` for ZITADEL callers (audit and whoami), the
  `username` metadata Vault maps from `preferred_username`, and Grafana's
  login (it finds the user by its OAuth id and updates the login).
- **Removing a personal admin** from Vault plans deletes of
  `zitadel_human_user.platform_admin["<user_name>"]` and of its
  `zitadel_user_grant.{argocd_admin,vault_admin,cloudflare_access}["<user_name>"]`.
  The guard refuses them until those addresses are in `allowedDeletes`.
- **First sign-in of a personal admin.**
  1. Open the invitation mail and follow it to Login V2 `/verify`. Choose
     Passkeys and register one. A second passkey or a security key is a
     good idea.
  2. Argo CD: sign in at `https://ops.mctl.ai` via ZITADEL. **User Info**
     must show `groups: [admins]`.
  3. Vault: run `vault login -method=oidc -path=mctl` (or use the UI at
     `https://secrets.mctl.ai`). `vault token lookup` must show
     `identity_policies` `[admin]`.
  4. Cloudflare Access: open the test application behind the ZITADEL
     identity provider and sign in.
- **Retiring mctl-admin from day-to-day grants** is a later step, and only
  after a personal account has passed all of the above. Remove
  `mctl-admin@mctl.auth.mctl.ai` from `break_glass_admins`, and list the
  deletes of `zitadel_user_grant.{argocd_admin,vault_admin,cloudflare_access}["mctl-admin@mctl.auth.mctl.ai"]`
  in `allowedDeletes` in the same PR. The account itself stays, with
  IAM_OWNER, as the ZITADEL break-glass.

### Tenant organizations and users (#1520 S3)

- **Source.** One Vault secret per tenant, `secret/platform/zitadel/users/<tenant>`.
  Each field is one user: the field name is the user name, the value a JSON
  object `{"email", "first_name", "last_name", "preferred_language", "argocd",
  "vault", "workflows", "frappe", "github_login"}` (`preferred_language` is
  optional, default `en`; `argocd`, `vault` and `workflows` are optional,
  default `false`, see "Argo CD sign-in" and "Vault sign-in" below, and
  `iac/workflows.tf`; `frappe` is for tenant `<tenant>` only, see "Tenant ERP copy
  sign-in"; `github_login` is optional, see "GitHub login claim"). This repository is public,
  so the list is never in git. ExternalSecret `zitadel-iac-users` finds every
  secret under the path and folds them into `users.json` for the pod.
- **Result.** One organization per tenant secret, named after the tenant, and
  its users. `for_each` keys are `tenant/user_name`. Email and names, display
  name included, are sensitive, so the Job log shows neither.
- **Invitation.** A user is created without a password and with an unverified
  e-mail, so ZITADEL mails a code (Resend, `noreply@mctl.ai`). The text is
  declared in `iac/messages.tf`, in English and Russian, and goes out in the
  user's `preferred_language`. The button opens Login V2 `/verify`, then
  "Choose authentication method", where the user picks Passkeys. Verified end
  to end on a local v4.19.2 with Login V2 and a mail catcher.
- **Adding a user.** Add a field to the tenant's secret, e.g.
  `vault kv patch secret/platform/zitadel/users/<tenant> <user_name>='{"email": ...}'`.
  **Adding a tenant** is a new secret. The hourly CronJob `zitadel-iac` (or
  the next sync) creates them. No PR is needed, because only data changes.
- **Removing a user or a tenant** plans a `delete`, which the guard refuses
  unless that address (e.g. `zitadel_human_user.tenant["<tenant>/alice"]`) is in
  `allowedDeletes`. The user's Argo CD grant goes with it
  (`zitadel_user_grant.argocd_tenant["<tenant>/alice"]`, see below), and a tenant
  also takes its `argocd_tenant` role, project grant, `argocd_groups` action
  and trigger. List every one of those addresses. Add them in a PR for that
  one change, and empty the list again afterwards.
- **SMTP.** `zitadel_email_provider_smtp.resend_2465`, `smtp.resend.com:2465`
  (implicit TLS). Not 465: Hetzner Cloud blocks outgoing 25 and 465. The
  password is a sending-only Resend key in Vault
  `secret/platform/zitadel/smtp` (`password`). Egress is the
  `allow-zitadel-smtp-egress` NetworkPolicy, port 2465 only.
  **Never change the SMTP provider in place:** ZITADEL v4.19.2 cannot project
  an SMTP update (the password column is written twice), so the apply
  "succeeds" while ZITADEL keeps the old settings. Change it by renaming the
  resource (a delete plus a create), with the old address in `allowedDeletes`.
  The cloud firewall (`infrastructure/k3s-preview/kube.tf`,
  `extra_firewall_rules`) must allow the port as well.

### Argo CD sign-in (#1500)

`iac/argocd.tf` declares Argo CD's ZITADEL clients and who gets which Argo CD
group:

- **Project `Argo CD`** in organization `MCTL`, separate from `MCTL platform`
  because its checks apply to every application in it. With
  `project_role_check` and `has_project_check`, a user who holds no role on it
  gets no token: ZITADEL answers `Errors.User.GrantRequired` before any
  redirect to Argo CD.
- **Roles are Argo CD group names.** `admins` (`g, admins, role:admin` in
  `platform-gitops/argocd/values.yaml`), held by the platform
  admins (`platform_admin_user_ids`, see "Platform admins"). One role per tenant
  organization, named after the tenant (`argocd/rbac/tenants/<tenant>.csv`).
  Each tenant organization is granted only its own role, and a tenant user
  holds it **only if** their Vault entry carries `"argocd": true` (opt-in,
  owner decision on #1500). Without the flag the user is refused, like any
  user without a role. Granting or revoking it is a Vault-only change; a
  revoke plans a delete of `zitadel_user_grant.argocd_tenant["<tenant>/<user>"]`,
  which needs that address in `allowedDeletes`.
- **`groups` claim.** Argo CD needs a flat list of strings. ZITADEL's own role
  claim is a map, so the Actions v1 action `argocdGroups` copies the user's
  roles on this project, and nothing else, into `groups` at
  `PRE_USERINFO_CREATION` (with `id_token_userinfo_assertion`, the ID token
  carries it). Actions v1 run in the *user's* organization, so the action and
  its trigger exist in `MCTL` and in every tenant organization.
  `project_role_assertion` must stay on: without it the grants are not loaded
  into the action at all and the claim is never set. The action may fail
  (`allowed_to_fail`), which leaves the claim out and so grants nothing.
- **Clients.** `argocd` (web, client secret) and `argocd-cli` (native, PKCE,
  `http://localhost:8085/auth/callback`, for `argocd login --sso`). Their IDs
  and the secret go into `argocd/argocd-oidc-zitadel`, which `argocd-cm`
  references as `$argocd-oidc-zitadel:<key>`.

Verified on a local v4.19.2: an admin gets `groups: ["admins"]`, a flagged
tenant user `["<tenant>"]`, an unflagged tenant user or a user of `MCTL` with
no grant is refused, and
Forgejo (another project) still signs in users without any Argo CD role, with
no `groups` claim.

### Vault sign-in

`iac/vault.tf` declares who may sign in to Vault (`secrets.mctl.ai`), and as
what. Vault's own side (the `auth/mctl` mount, groups, policies) is the
`vault-human-auth-iac` Job; see `docs/runbooks/vault-human-auth.md`.

- **Project `Vault`** in `MCTL`. It has the same three flags as `Argo CD`
  (`project_role_check`, `has_project_check`, `project_role_assertion`), and
  it is a project of its own so that no other application's tokens carry
  Vault's audience.
- **Roles.**
  - `admins` is held by the same platform admins. Vault maps it to the
    `admin` policy.
  - One role per tenant, held by a tenant user **only if** their Vault entry
    carries `"vault": true`. This works like `"argocd"`: the same users list
    and the same opt-in, and a revoke plans a delete of
    `zitadel_user_grant.vault_tenant["<tenant>/<user>"]`.
- **`groups` claim.** The `argocdGroups` action copies the user's roles on the
  Argo CD **or** the Vault project. Each token still carries only its own
  application's roles, because the grants the action sees are loaded for the
  requesting client's project only (see the comment in `argocd.tf`).
- **Client `vault`.** A web client with a client secret and code flow. Vault
  adds PKCE S256 itself. The same client serves both:
  - the UI, at `https://secrets.mctl.ai/ui/vault/auth/mctl/oidc/callback`
    (the Vault mount path; it was `auth/oidc` before the move, and that
    callback is removed);
  - the CLI, at `http://localhost:8250/oidc/callback`. ZITADEL accepts this
    plain-http loopback redirect for a confidential code-flow client without
    dev mode, matched exactly.

  The client id, the secret and the tenant list (JSON) go into
  `vault-human-auth-iac/vault-oidc-zitadel`.

Verified on a local v4.19.2 with Vault 1.17.2 and the real OpenTofu roots, by
a full code flow through the session API (`/v2/sessions`,
`/v2/oidc/auth_requests/<id>`) and Vault's own `auth_url` and `callback`
endpoints, for both redirects:

- A flagged tenant user gets `identity_policies ["human-tenant-<tenant>"]`. It
  reads its own tenant's paths, and another tenant's path returns 403.
- An admin gets `["admin"]`.
- A tenant user flagged for Argo CD only, or not flagged at all, is refused
  with `Errors.User.GrantRequired` before reaching Vault.
- Vault's authorize URL carries `code_challenge_method=S256`.
- A user holding `t1` on the Argo CD project and `admins` on the Vault project
  gets `groups: ["t1"]` from Argo CD's client and `["admins"]` from Vault's.

### mctl-api audience (mctl-api#434)

`iac/mctl-api.tf` gives mctl-api, a resource server, the audience it enforces
on ZITADEL tokens:

- **Project `MCTL API`**, separate from `MCTL platform`, because ZITADEL puts
  the client id of every application of a project into `aud`. In `platform`,
  every Forgejo token would also be valid at api.mctl.ai.
- **Application `mctl-api`**, API type, private-key JWT with no key issued:
  no credential and no flow of its own. Until a client joins this project, no
  token carries its client id, so the provider is registered in mctl-api but
  idle. A client meant to call mctl-api joins this project with
  `access_token_type = "OIDC_TOKEN_TYPE_JWT"`, because mctl-api cannot
  verify opaque access tokens. Adding one is a reviewed decision of its own.
- **Client `mctl-cli`** (owner decision on mctl-api#434): native, public,
  PKCE, authorization code + refresh token, JWT access tokens, redirects
  `http://127.0.0.1/callback` and `http://localhost/callback`. ZITADEL
  matches loopback redirects of a native app on path and query only, so the
  CLI's ephemeral port needs no entry and `dev_mode` stays off.
- **Who gets a token.** The project sets `has_project_check`: only users of
  `MCTL` and of an organization the project is granted to obtain one.
  `zitadel_project_grant.mctl_api_tenant` grants it, with no role keys, to
  every tenant organization, so tenant users can link (`mctl-api-link`) and
  later sign in to mctl-api through ZITADEL (#1500). ZITADEL accepts a grant
  to the user's organization alone; no user grant is needed while
  `project_role_check` stays off. Any other organization of the instance is
  refused. A token is authentication only: mctl-api resolves it to the
  linked principal, or to a new principal with no tenant or admin access.
- **Client `mctl-api-link`** (mctl-api#435, owner decision B): confidential
  web app, client secret plus PKCE, redirect
  `https://api.mctl.ai/identity/link/zitadel/callback` only. mctl-api signs a
  person in with it right after GitHub to link that ZITADEL identity to the
  principal they already have; it reads the ID token only. Its id and secret
  go into the same Secret as `ZITADEL_LINK_CLIENT_ID` /
  `ZITADEL_LINK_CLIENT_SECRET` (chart value `zitadelLinkSecret`).
- **Client `mctl-api-oauth`** (mctl-api#467): confidential web app, client
  secret (HTTP Basic) plus PKCE, redirect
  `https://api.mctl.ai/oauth/zitadel/callback` only, opaque access token,
  `preferred_username` in the ID token. It is the ZITADEL upstream of
  `/oauth/authorize`, which every MCP connector signs in through: with
  `OAUTH_UPSTREAM=zitadel` or `both`, mctl-api signs a person in here,
  resolves the ZITADEL identity to the principal it is linked to, and issues
  its own code for that principal's GitHub login, with the same groups as a
  GitHub sign-in. A person who is not linked is sent to the link flow; no
  principal is created. Its id and secret go into the same Secret as
  `OAUTH_ZITADEL_CLIENT_ID` / `OAUTH_ZITADEL_CLIENT_SECRET` (chart value
  `oauthZitadelSecret`). Nothing reads them while `OAUTH_UPSTREAM` is
  `github`, the default; `zitadel` and `both` refuse to start without them.
  It is separate from `mctl-api-link` so that neither flow accepts the
  other's codes and either secret can be rotated alone. Rollback of the
  upstream: set `OAUTH_UPSTREAM` back to `github` (or remove it) in
  `bootstrap/templates/mctl-platform/mctl-api.yaml`.
- **Client `mctl-api-dev`** (project `mctl-api-dev`, organization `MCTL`)
  is a development twin of `mctl-api-oauth` for local end-to-end runs of
  `/oauth/authorize` (mctl-api#693). It has the same client shape, with
  `dev_mode` on and the single redirect
  `http://localhost:8080/oauth/zitadel/callback`. A local mctl-api behind a
  `cloudflared tunnel --url` quick tunnel sets `SELF_URL` to the tunnel host
  and `OAUTH_ZITADEL_REDIRECT_BASE_URL=http://localhost:8080`, so the
  browser comes back to localhost while clients keep using the tunnel. The
  client has its own project, so its tokens never carry mctl-api's
  audience. Copy its id and secret from the keys
  `MCTL_API_DEV_ZITADEL_CLIENT_ID` / `MCTL_API_DEV_ZITADEL_CLIENT_SECRET` in
  the same Secret; the deployed mctl-api does not read them. Removal:
  delete both resources, and the two keys go with them.
- **Output.** The Job writes the complete `MCTL_OIDC_PROVIDERS` JSON (name
  `zitadel`, issuer `https://auth.mctl.ai`, audience = that client id) into
  `mctl-api/mctl-api-oidc-zitadel`, plus `MCTL_CLI_ZITADEL_CLIENT_ID`, which
  mctl-api does not read: it is where the CLI's default client id comes from
  (the provider marks every client id sensitive). The mctl-api chart reads it through
  `oidcProvidersSecret`, optionally. Rollback: drop `oidcProvidersSecret`
  from `bootstrap/templates/mctl-platform/mctl-api.yaml`. The Secret can
  stay as it is.

### Cloudflare Access sign-in (#1500 step 3)

`iac/cloudflare-access.tf` declares the client Cloudflare Access uses when
ZITADEL is offered as an Access identity provider:

- **Project `Cloudflare Access`** in organization `MCTL`, with
  `project_role_check` and `has_project_check`. Role `access` is held by the
  users in `cloudflare_access_users`, which is the platform admins (the
  holders of the Argo CD `admins` group); anyone else is refused with `Errors.User.GrantRequired` before Access sees them.
  Access policies still decide per application on top of that.
- **Client `cloudflare-access`**: web, `OIDC_AUTH_METHOD_TYPE_NONE`, PKCE
  (S256), redirect `https://mbank.cloudflareaccess.com/cdn-cgi/access/callback`.
  No secret exists, so none has to reach `infrastructure/cloudflare/account`.
  Verified on a local v4.19.2: a token request without a valid
  `code_verifier` is refused, and any client secret sent is ignored.
- **Client id.** The only value Cloudflare needs. The Job writes it into
  `zitadel/cloudflare-access-oidc` (key `clientID`); copy it into the
  `zitadel_access_client_id` variable of the Cloudflare account root. It is
  not a secret. The project and the application carry `prevent_destroy`,
  because a recreate changes the id and breaks the Access login until the
  copy is updated.

### Anthropic SSO

`iac/anthropic.tf` declares the client behind the Anthropic organization's
SSO (claude.ai, Claude Console). Anthropic's SSO runs on WorkOS, which has no
ZITADEL preset, so the connection is WorkOS "Custom OIDC":

- **Project `Anthropic`** in organization `MCTL`, with `project_role_check`,
  `has_project_check` and `project_role_assertion`. Role `owners` is held by
  the personal platform admins (not the break-glass `mctl-admin`, which has
  no mailbox). The shared groups action copies it into `groups`, which
  WorkOS requires; on Anthropic's side `owners` maps to Owner. Not named
  `admins`: Anthropic's Admin is a narrower role (membership only).
- **Client `anthropic`**: web, basic auth with a client secret, redirect
  = the WorkOS connection's callback. A new connection on Anthropic's side
  has a new callback, so it is a change to `anthropic_sso_callback`.
- **WorkOS step 4.** Discovery endpoint
  `https://auth.mctl.ai/.well-known/openid-configuration`; client id and
  secret from `zitadel/anthropic-sso-oidc` (keys `clientID`,
  `clientSecret`):

  ```
  kubectl -n zitadel get secret anthropic-sso-oidc -o jsonpath='{.data.clientID}' | base64 -d
  kubectl -n zitadel get secret anthropic-sso-oidc -o jsonpath='{.data.clientSecret}' | base64 -d
  ```

  The project and the application carry `prevent_destroy`: a recreate
  changes both values and breaks every Anthropic sign-in until they are
  entered again.
- **Tenant users.** Role `users` (maps to User) is handed out through a
  project grant to every tenant organization, and held only by a tenant user
  whose Vault entry carries `"anthropic": true`. `groups` is a flat list of
  role keys, and tenant roles elsewhere are keyed by the tenant's name, so a
  tenant named `owners` or `users` is refused at plan time.
- Anthropic routes a user to this connection by the domain of their e-mail
  address, so a grant holder whose ZITADEL e-mail is not at a domain
  verified in the Anthropic organization never reaches it.
- **Changing an existing user's e-mail in Vault marks the new address
  verified at once**, and no verification mail is sent: the provider
  re-sends the stored `is_email_verified` with the new address (observed
  2026-10-14: `user.human.email.changed` and `user.human.email.verified` in
  the same instant). Whoever can write the Vault entry therefore decides,
  unchecked, which address Anthropic and Frappe (which matches users by
  `email` alone, see the tenant ERP copy above) see for that person. Check the address
  belongs to them before writing it.

### GitHub login claim (#1500 phase 1)

`iac/github-login.tf` gives the applications that still identify people by
GitHub login (the portal and its OIDC provider) that login, as declared by
an admin. Its first client is the portal's OIDC provider (see "Portal
sign-in" below).

- **Source.** Optional field `github_login` in a user's Vault entry,
  `secret/platform/zitadel/users/<tenant>` or `secret/platform/zitadel/admins`:

  ```sh
  vault kv patch secret/platform/zitadel/users/<tenant> \
    <user_name>='{"email": "...", "first_name": "...", "last_name": "...", "github_login": "<login>"}'
  ```

  `kv patch` replaces the whole field, so the JSON must carry the user's
  other attributes too. The value must be a GitHub login: 1-39 letters,
  digits and single inner hyphens. Anything else, including `null` or an
  empty string, fails variable validation and stops the run; leave the field
  out instead. The same login twice (ignoring case), across all tenants and
  the admins, fails the plan. Never derive it from the e-mail: it is the
  admin's statement that this ZITADEL user is that GitHub account.
- **Storage.** User metadata `github_login` on the user, its value the login
  as a JSON string, marked sensitive in the plan.
- **Claim.** The Actions v1 action `mctlGithubLogin`, in every organization's
  `PRE_USERINFO_CREATION` trigger next to `argocdGroups`, sets
  `mctl:github_login` only when the client is in
  `local.github_login_clients` (the portal's clients, by reference in
  `portal.tf`, plus the variable `github_login_client_ids`, empty by
  default) and the user is one whose login this root manages (their IDs are in the script). It checks the value again and
  leaves the claim out if it is not a login. It may fail
  (`allowed_to_fail`), which leaves the claim out: a consumer must treat a
  missing claim as "not mapped" and refuse, never fall back to the e-mail.
  The claim is in userinfo, and in the ID token for a client with
  `id_token_userinfo_assertion`.
- **Who can write the metadata.** Not the user: on v4.19.2 the auth API has
  only `ListMyMetadata` and `GetMyMetadata`, and user v2 `SetUserMetadata`
  requires `user.write` with self-management off
  (`internal/api/grpc/user/v2/metadata.go`). Holders of `user.write` on the
  user's organization can (IAM owners; no organization members are declared
  here), and so can the organization's Actions, all declared here. Because
  the action trusts only the users listed in it, a key set on any other user
  is ignored, and a value changed out of band on a listed user is put back by
  the next run of the hourly CronJob.
- **Removing** a user's `github_login` plans a delete of
  `zitadel_user_metadata.github_login_tenant["<tenant>/<user_name>"]`
  (`github_login_admin["<key>"]` for an admin), which needs that address in
  `allowedDeletes`. Changing it is an in-place update.

### Portal sign-in (#1500 phase 3)

`iac/portal.tf` lets the portal (app.mctl.ai) sign people in through ZITADEL
instead of GitHub (mctlhq/mctl-portal#150). The portal keeps identifying a
person by GitHub login, which it reads from `mctl:github_login`; a ZITADEL
user without the claim is refused there, never matched by e-mail.

- **Project `MCTL Portal`**, owned by MCTL, `has_project_check` on, no
  roles. One `zitadel_project_grant.portal_tenant` per tenant organization,
  without role keys, is what lets a tenant's users obtain a token; removing a
  tenant plans a destroy of its grant, which needs the address in
  `allowedDeletes`.
- **Client `portal-oidc-provider`**: the upstream of the portal's OIDC
  provider (`plugins/oidc-provider-backend`). Confidential web app, client
  secret plus PKCE, authorization code only, the single redirect
  `https://app.mctl.ai/api/oidc-provider/zitadel/callback`, opaque access
  token, `id_token_userinfo_assertion` on so the claim reaches the ID token.
- **Secret.** The Job writes `OIDC_ZITADEL_CLIENT_ID` and
  `OIDC_ZITADEL_CLIENT_SECRET` into `backstage/backstage-oidc-zitadel`,
  which the `mctl-portal-oidc-zitadel` Application pre-creates empty
  (`infra-components/mctl-platform/mctl-portal/oidc-zitadel.yaml`).
- **Switch.** Creating the client changes nothing in the portal: it signs
  people in at GitHub until its `oidcProvider.upstream` is set to `both` or
  `zitadel`, a separate change in
  `bootstrap/templates/mctl-platform/mctl-portal.yaml` that also has to
  reference the Secret. Setting it back to `github` is the rollback.

### Customers organization and the identity hook (mctl-web onboarding B1)

Self-service accounts live in the `customers` organization
(`helm-charts/zitadel-iac/iac/customers.tf`). A first GitHub sign-in creates
`<login>@mctl.ai`, a login name and not a mailbox, in the shape the identity
hook in mctl-api sets: mctl-api `docs/zitadel-identity-hook.md`, routes
`https://api.mctl.ai/api/v1/webhooks/zitadel/{intent,create-user,token-claims}`.
The plan and the B0 evidence are in mctlhq/mctl-web
`docs/plans/site-onboarding-review.md`.

**Rollout order.** Do not skip or merge steps. Each one is its own change, and
the next starts only after the previous smoke test passes.

1. **Phase 1, `customers.tf`.** It creates the organization, the login policy,
   the `mctl-web` and `mctl-web-dev` clients, the GitHub IdP with account
   creation off, and three Actions v2 targets. The targets' signing keys are
   written to `mctl-api/mctl-api-zitadel-hook`. There are no executions, so
   ZITADEL calls nothing and no other organization changes. CI fails if an
   execution is declared outside `customers_executions.tf`.
2. **Phase 2.** The mctl-api Deployment reads `mctl-api-zitadel-hook` and runs
   a release that has the hook. Check: an unsigned POST to each route answers
   `401`, not `503`. A `503` means the configuration was not read.
3. **Phase 3, `customers_executions.tf`.** Three toggles, all off by default
   in `variables.tf`. Production sets them in
   `iac/customers_rollout.auto.tfvars.json`, turned on one per change; the
   `production_rollout_is_at_step_3_1` test pins the current step and moves
   with it:
   - **3.1 `identity_hook_token_functions_enabled`.** Routes `preuserinfo` and
     `preaccesstoken`. The target does not interrupt.
     - Smoke: an admin signs in and refreshes a token. Both work, and the
       tokens carry no `mctl:*` claims.
   - **3.2 `identity_hook_create_gate_enabled`.** Gates the 15 methods listed
     in `customers_executions.tf`. It interrupts and is instance-wide.
     - Smoke, all in the admin organization:
       - the next zitadel-iac run plans and applies cleanly;
       - creating and deleting a throwaway machine user works;
       - an `UpdateUser` on an admin works;
       - a `github_login` metadata write works.
     - Each call gets a `200` in mctl-api's hook log.
   - **3.3 `identity_hook_intent_enabled`.** Adds the intent response hook and
     turns on account creation on the customers IdP. The IdP refuses to plan
     creation while the gate is off.
     - Smoke: the B1 acceptance tests with the test group.
4. **B1b.** Project grants for `customers` to the portal and
   mctl-api, only after C0 and C2 are live. These grants carry no roles;
   tenant membership remains principal-based. The hook claim allowlist adds
   the portal UI, API OAuth and CLI clients explicitly. The legacy portal OIDC
   provider stays excluded: it still resolves users by login, without C0. After the IaC
   Job succeeds, roll out mctl-api to load the updated Secret before testing
   those clients. A changed Secret alone does not update process environment.
   Keep the website test-group restriction until end-to-end acceptance.

**Blast radius once step 3.2 is on.** The gate is an interrupting request
execution, and executions are instance-wide. While mctl-api is unreachable or
answers `503`, these fail in **every** organization:
- user creation (v1, v2, v2beta, v3alpha, admin `ImportData`);
- IdP links;
- user metadata writes;
- `UpdateUser` profile edits;
- the zitadel-iac users this root creates and its `github_login` writes.

Sign-in, password and TOTP for existing users, and token issuance keep
working. The token functions do not interrupt, so tokens come out without
`mctl:*` claims, and relying parties refuse a customer token that lacks
`mctl:github_id`. Customer sign-up stops: the intent hook interrupts. When
an execution fails, the failure page's `error` parameter shows the hook's
URL. That URL is public anyway.

The hook also answers `503` when it cannot read the gitops checkout it
checks reserved logins against (mctl-api docs, "Reserved logins"). That
stops every customer sign-up. Releases before mctlhq/mctl-api#1075 also
answer `503` when a tenant member has no `userId`, so
`scripts/validate-tenant-member-keys.py` refuses such an entry until
`PID_ONLY_ALLOWED` is flipped after that release. From then on a member may
be listed by `principalId` alone, with `catalogKey: principal`; it reserves
no login.

**Kill switch.**
1. As a platform admin in the console (Actions → Executions), delete the
   execution groups in reverse rollout order: intent, then the gate, then
   the token functions. This takes effect immediately.
2. Turn the toggle off in git. Otherwise the next hourly zitadel-iac run
   recreates the executions. Turning a toggle off plans destroys, so list the
   addresses in `allowedDeletes` in the same change, then empty it once
   applied.

Deleting the targets is not needed: a target without an execution is never
called.

**A reused GitHub login.** A new GitHub account that takes a login an older
customer account still holds fails with "User already exists" (Login V2
`V3-DKcYh`). This fails closed; nobody is signed in as the old account.
1. Confirm from the old account's `github_id` metadata that it belongs to a
   different GitHub account.
2. Rename the old account's username, or delete the account if its owner
   is gone.
3. Ask the new person to sign in again.

Never edit `github_id`: the gate refuses it in every organization, by design.

**Signing key rotation.** Each target has its own key, generated by ZITADEL
and written to `mctl-api-zitadel-hook`. ZITADEL cannot rotate a key in
place, so rotate by replacing the target:
1. Rename the target in `customers.tf`. This plans a replace, so list the
   address in `allowedDeletes`.
2. Before applying, put the current key and the coming key in the
   `ZITADEL_HOOK_*_SIGNING_KEYS` CSV. The hook accepts every listed key.
3. Apply, so the Job writes the new key.
4. Restart mctl-api, then drop the old key.

The same replace is needed to flip a target's `interrupt_on_error`: ZITADEL
accepts that update and ignores it (B0 item 5). That is why the flag is part
of each target's name.

**State.** The three signing keys are computed attributes, so they are in the
zitadel-iac state (backend `kubernetes`, namespace `zitadel`) as well as in
`mctl-api-zitadel-hook`. The GitHub client secret is write-only and is not in
state. Its source is Vault `secret/platform/zitadel/github-idp`
(`client_id`, `client_secret`), read by ExternalSecret `zitadel-iac-github-idp`.

**ZITADEL upgrades.** Re-check the gated method list in
`customers_executions.tf` against the new release's protos before bumping. A
new user-creating, IdP-linking or metadata-writing RPC is a path into
`customers` that skips the hook. SCIM is not covered by any execution:
`customers` must not get SCIM provisioning.

## C2 machine users (c2-machine-users.tf)

Two machine users, one per direction of trust, each with its own JWT-profile
key (public half in Terraform, private half held by the operator, never in
the repository or the state):

| User | Used by | Audience (`aud`) | Verified by |
|---|---|---|---|
| `c2-consent-reader` | the C2 service's token refresher | the MCTL API project id | mctl-api, `service_subjects` of the `zitadel` entry (kind `service`, this subject only, pinned to this audience) |
| `c2-control-caller` | mctl-api's kill switch client | the project `MCTL C2 control` id | the C2 service itself: issuer, JWKS, exact subject, audience |

The ids are in ConfigMap `mctl-api/mctl-api-c2-machine-ids` (no credential;
read it with `kubectl get cm`, never a Secret): `consent_user_id`,
`consent_key_id`, `consent_audience`, `consent_scope`, `control_user_id`,
`control_key_id`, `control_audience`, `control_scope`, `issuer`,
`token_endpoint`, `jwks_url` and the key expiry dates.

Token exchange (both users): sign an RS256 assertion with `iss` = `sub` = the
user id, `aud` = `https://auth.mctl.ai`, header `kid` = the key id, lifetime
at most one hour; POST it to `token_endpoint` with
`grant_type=urn:ietf:params:oauth:grant-type:jwt-bearer`, the assertion and
`scope` = the user's `*_scope` value. The answer is a JWT access token
(instance default lifetime 12 h, `expires_in`); renew at half of
`expires_in`. Keys expire after a year (rotation: new keypair, replace
`public_key`, store the new private key, point the consumer at the new key id).

After the first apply (operator, in order):

1. Read the ids: `kubectl -n mctl-api get cm mctl-api-c2-machine-ids -o yaml`.
2. Store the consumer values in Vault (operator, not an agent): the consent
   reader's private key, user id, key id and scope under the C2 service's
   `consent-reader` path; the control subject and audience under its
   `control` path; the control caller's private key where mctl-api's refresher
   reads it.
3. Bump `ROLLOUT_MARKER` in `bootstrap/templates/mctl-platform/mctl-api.yaml`
   (mctl-api reads `MCTL_OIDC_PROVIDERS` at container start), in its own PR,
   only after the Job has written the new entry.
4. Verify without printing a token: decode the claims of a freshly minted
   token locally and compare `iss`, `sub` and `aud` with the ConfigMap; the
   consent token must be refused by the control route and the control token
   by the consent route (wrong audience, 401).

## Sync hooks instead of Helm hooks

The chart ships `zitadel-init` and `zitadel-setup` as Helm pre-install hooks.
ArgoCD maps those to PreSync, which runs before every regular resource —
including the ExternalSecrets holding the masterkey and DB password — so a
first sync could never succeed. The values override them to ArgoCD Sync hooks
in waves 1 and 2, after the secrets (wave -1) and before the Deployments
(wave 3). Both Jobs re-run on every sync; setup is idempotent.

`initJob.command: zitadel` only creates ZITADEL's schemas inside the database
CNPG already created for the `zitadel` role. No Postgres superuser credential
is ever given to this namespace.

## Secrets

- **masterkey** (`secret/platform/zitadel` → `masterkey`): encrypts signing
  keys and secrets inside the database. **Never rotate or regenerate it.** A
  database without its masterkey is unrecoverable; Vault raft snapshots
  (`vault-backup`) are its only backup, so a ZITADEL restore needs a Vault
  restore from the same era if Vault itself was lost.
- **DB password** (`secret/platform/zitadel/database`): rotate in Vault; both
  the CNPG role secret (labelled `cnpg.io/reload`) and `zitadel-config` read
  it. After both are synced (≤1h or force-sync),
  `kubectl -n zitadel rollout restart deploy/zitadel`.
- **Login session cookie secret** (`login-session-secret`): a comma-separated
  list, first entry signs, all verify. To rotate without logging users out,
  write `new,old`, restart `deploy/zitadel-login`, and after the session
  lifetime write `new` alone.
- **Login service keypair** (`zitadel-login-service-key`): issued by
  cert-manager from a namespaced self-signed Issuer, ten-year validity. If it
  is ever re-issued, restart both Deployments: ZITADEL reads the public half
  at start.

## Backups and restore

All state is in the `zitadel` database on shared-pg, backed up by CNPG to R2
(`docs/runbooks/restore.md`). There is no volume. Restore = restore the
database to a point in time, keep the masterkey from Vault unchanged, and
restart both Deployments.

### Tenant ERP copy sign-in (#1501) - removed

The Frappe sign-in of the tenant ERP copy (project `<tenant>`, the `<tenant>-frappe`
OIDC application, the `<tenant>VerifiedEmail` actions, the grants, and the
Secrets `<tenant>-oidc-zitadel` and `<tenant>-frappe-users`) was removed when the
copy left this cluster; that tenant runs on its own cluster. The history of
`iac/<tenant>.tf` has the design. The tenant organization `<tenant>` and its users
stay: Forgejo signs in through ZITADEL and its accounts are linked to them.
The Frappe user grants were forgotten from state (`removed` blocks) rather than
destroyed, so no user name had to be listed in `allowedDeletes`; destroying the
project removes them in ZITADEL.

### Streamline pilot sign-in

The separate Streamline Pilot project has no tenant grants. Its public
web client uses authorization code with PKCE and the single callback
`https://streamline.mctl.ai/authorize`. The IaC job writes only
`clientID` into `zitadel/streamline-pilot-oidc`. Verify the PostSync job
and the client in the console after reconciliation. The job also populates
`labs/streamline-pilot-oidc-zitadel` with the public PKCE client ID
and a base64url SHA-256 digest of the issuer, client and existing
owner subject separated by newlines. The target Secret must be
reconciled by labs-oidc-zitadel before this job runs. Neither step
changes the workload. On an owner or client change, stop the old
home process, verify the new identity and restart the workload.
A previously enrolled Mac must reject an unexpected binding change.

Activation requires a separately reviewed release and an independently
verified owner subject. Keep user identifiers and bindings out of Git.
Never substitute a display name or a login for the subject.

### Labs apps sign-in ("Log in with MCTL account")

`iac/labs-apps.tf` gives the public labs apps a ZITADEL client each, for an
extra sign-in button next to their own GitHub/Google sign-in (never instead
of it). Creating the clients turns nothing on.

- **Projects `Coolify MCP` and `MCTL Academy`** in MCTL, one per app, with
  `has_project_check` on and a grant to every tenant organization: users of
  MCTL and of the declared tenants may sign in, nobody else. No roles.
  Nothing of the platform's is granted: a ZITADEL user gets a personal
  coolify-mcp tenant record or an academy learner account, keyed by the
  ZITADEL `sub` alone and never matched to a GitHub or Google user by
  e-mail.
- **Applications `coolify-mcp`** (redirect
  `https://coolify.mctl.ai/auth/zitadel/callback`) and **`mctl-academy`**
  (`https://academy.mctl.ai/api/auth/oauth2/callback/zitadel`): web,
  `client_secret_basic`, code flow (the apps add PKCE), opaque access token,
  user info in the ID token.
- The Job writes `ZITADEL_ISSUER`, `ZITADEL_CLIENT_ID`,
  `ZITADEL_CLIENT_SECRET` and `ZITADEL_DISPLAY_NAME` into
  `labs/coolify-mcp-oidc-zitadel` and `labs/mctl-academy-oidc-zitadel`
  (`infra-components/labs/oidc-zitadel.yaml`, Application
  `labs-oidc-zitadel`).
- **Turning it on**, per app, is a separate change with its own owner
  approval. The app's image must contain the feature (mctl-coolify-mcp#10,
  mctl-academy#279). Then add to `envFrom` in
  `services/labs/<app>/values.yaml`:

  ```yaml
  - secretRef:
      name: <app>-oidc-zitadel
      optional: true
  ```

  The Deployment rolls and the button appears. Both apps refuse to start on
  a half-set configuration, and the Job writes all keys in one apply, so
  check the Secret has its four keys before wiring it.
- **Turning it off** is removing that entry. People who signed in through
  ZITADEL keep their records but cannot reach them until it is back; GitHub
  and Google users are unaffected either way.
- **Who can get an account** is set by `login_policy.tf`: with
  `allow_register = false` nobody can create one, so the button serves the
  platform admins and tenant users this repository creates. A newcomer who
  clicks it reaches the ZITADEL login page, has no way to register, and goes
  back to GitHub.
- The academy refuses a ZITADEL sign-in whose verified e-mail already
  belongs to an academy user (it never links accounts by e-mail), so a
  person who already uses the academy through GitHub with the same address
  keeps using GitHub.
- Moderators and stats admins of the academy are listed by GitHub login; a
  ZITADEL user is listed only as `zitadel:<sub>` in
  `MCTL_ACADEMY_MODERATORS` / `MCTL_ACADEMY_STATS_ADMINS`.

## Known risk: same site as tenant workloads

`auth.mctl.ai` shares the registrable domain `mctl.ai` with tenant
applications (`<tenant>-<service>.mctl.ai` and bare names such as
`seerrsense.mctl.ai`), which run code the platform does not control. For a
browser that makes them the same site:

- a tenant page can set a cookie with `Domain=.mctl.ai` that the browser then
  sends to `auth.mctl.ai` (cookie tossing), and
- `SameSite` cookie attributes do not separate them, because a request from a
  tenant app to the IdP is same-site.

Owner decision 2026-10-04 (#1504, left open as the tracked risk): accepted,
tenant applications stay on `mctl.ai`, and tenant sign-in (#1501) proceeds;
platform session cookies get hardened against tossing instead (#1560).
Originally accepted for phase 1, while nothing signed in through ZITADEL. Two
follow-ups in the unified-identity epic close it; since the decision above they
are tracked follow-ups, not blockers:

- reserve platform hostnames (`auth`, `api`, `app`, `ops`, …) at admission,
  so no tenant Ingress can claim `auth.mctl.ai` (#1503);
- move tenant applications to a separate registrable domain listed in the
  Public Suffix List (the `github.io` / `vercel.app` pattern), leaving
  `mctl.ai` to the platform (#1504).

## Limits worth knowing

- `/debug/*` (health, readiness, metrics) is denied at the edge by
  `identity/zitadel/debug-edge-deny.yaml`; probes and the metrics scrape
  reach it in-cluster.
- The Next.js image handler of the Login UI (`/ui/v2/login/_next/image`) is
  denied by the same file: the login pages do not use it.
- The public host headers are fixed at the edge by
  `identity/zitadel/public-host-headers.yaml`, on both ingresses. A second
  public domain needs its own route and middleware, not an edit of that one.
- Egress is DNS + shared-pg only. Adding GitHub/Google as identity providers,
  SMTP, or Actions targets needs an explicit internet egress rule in
  `identity/zitadel/networkpolicy.yaml`.
- One replica of each Deployment in phase 1. Before anything depends on
  ZITADEL for sign-in, raise both to 2+, add PDBs, and make `ZitadelDown`
  critical.
- `ExternalDomain` (`auth.mctl.ai`) is part of the instance identity and of
  every issued token's issuer. Changing it later means adding the new domain
  to the instance and migrating clients, not editing one value.

## Upgrades

Bump `targetRevision` in `bootstrap/templates/core-infra/zitadel.yaml`, or both
image tags (`image.tag` and `login.image.tag`, always together) while they
override the chart's version. While the overrides are in place, a
`targetRevision` bump alone changes only the chart: the server and the Login UI
stay on the pinned release until both tags are changed or removed. Read the
ZITADEL and chart release notes first: setup migrates the schema on the next
sync, and a merge is the rollout.

Rehearse the upgrade and the rollback locally on a database that came through
the same versions. Merge only when a shared-pg backup completed shortly before
(the ObjectStore status shows it; the cluster's `lastSuccessfulBackup` field
is frozen since the move to the backup plugin), no dump or other long
transaction runs on the `zitadel` database, and the hourly zitadel-iac run
(minute 17) is over. Whether the previous release still runs on the migrated schema differs
per release. Unless a rehearsal showed that it does, a downgrade needs the
database backup.

| Upgrade | Rollback, as rehearsed |
| --- | --- |
| v4.20.5 to v4.23.2 (2026-12-24) | Set both tags back. v4.20.5 init, setup and server ran on the migrated database, and data written by v4.23.2 stayed usable. No restore needed. |

A rollback starts with ending the running Argo CD operation (Terminate in the
UI): a sync keeps the sources it started with through all its retries, so a
revert on `main` is not picked up before that operation is over. Never go below
v4.20.5: older Login UI releases answer 403 `QUERY-dsfr3` to browsers that hold
the cookie of an expired session.

"Synced" does not prove an upgrade. Check the image of both Deployments, the
setup log (`setup completed` with the new version), a zitadel-iac run without
changes, and one real sign-in of each kind (passkey, GitHub, Google).

After the bump, re-run the in-cluster probe in
`zitadel-internal-endpoint.md`: server-side OIDC callers rely on the
in-cluster discovery and JWKS documents staying byte-identical to the public
ones.

### Photos sign-in and family accounts

`iac/photos.tf` declares the sign-in of the family photo archive
(<https://photos.mctl.ai>): the Photos project in MCTL (`project_role_check`
and `has_project_check`), the role `photos-user`, the confidential web client
`immich`, the Secret `photos/photos-oidc-zitadel` (keys `client_id`,
`client_secret`), and the organization `family` with a grant of the project.
Never grant Photos to `customers`: anyone can create an account there. Immich
accepts any grant on the project; the role is a label. Family members sign in
under the same rules as the instance default login policy: a passkey, or a
password together with a security key, never a password alone. Their login name
is their e-mail address.

**Where a sign-in without an application ends.** `family` has no access to
<https://mctl.ai>, the instance's `default_redirect_uri`, so the organization
has a login policy of its own, `zitadel_login_policy.family`, with
`default_redirect_uri = https://photos.mctl.ai`. It applies to a member who
finishes the invitation (`/verify`, then the passkey) or signs in at
auth.mctl.ai directly. Every other attribute references
`zitadel_default_login_policy.default`, and `tests/photos.tftest.hcl` fails if
one differs: change sign-in rules in `login_policy.tf` only. A change made to
the instance policy in the console does not reach `family`; the next run
reverts it on the instance. A page opened without the user's organization in
its URL still uses the instance value. Removing the resource plans a delete,
which needs `zitadel_login_policy.family` in `allowedDeletes`; the organization
then inherits the instance default again. If a policy was made for `family` by
hand, the create fails with "already exists": remove it in the console first.

**Prerequisites.** The `photos` Application must have created the empty Secret
`photos-oidc-zitadel` and the Role/RoleBinding that lets ServiceAccount
`zitadel/zitadel-iac` patch it. Without them the apply fails, and every hourly
run after it, until they exist. The Vault secret below must exist before the
ExternalSecret `zitadel-iac-family` is synced, or the `zitadel` Application is
unhealthy and the Job pod does not start.

**Vault input.** `secret/platform/zitadel/family` (not under `users/`, which
makes tenants). One field per person, named by an opaque handle (`p1`, `p2`,
...), never a name: the handle appears in this public repository and in plan
logs. The value is a JSON object:

```json
{"email": "...", "first_name": "...", "last_name": "...", "preferred_language": "en", "photos": true}
```

The e-mail is lowercase, unique and not `@mctl.ai`; `preferred_language` is
`en` (default) or `ru`; `photos` is a JSON boolean. At least one entry must
remain. Add a field with `vault kv patch`, not `kv put`, which drops the other
fields. Platform admins hold Photos only with `"photos": true` in their entry
in `secret/platform/zitadel/admins`; the break-glass `mctl-admin` gets no grant.

**Opt-ins are JSON booleans.** `photos` and `kubectl` of an admin, and
`argocd`, `vault`, `workflows`, `kubectl` and `anthropic` of a tenant user,
are `true`, `false` or absent; `kubectl_tenants` is a list of strings. Anything
else, `"true"` in quotes included, fails the whole plan.
A `null` is refused too.

**Strings are JSON strings, records are objects.** `email`, `first_name`,
`last_name`, `preferred_language`, `username`, `github_login`, the
`kubectl_tenants` items and the IdP `client_id` and `client_secret` are refused
when they are a boolean, number, `null`, object or list, and the required ones
when absent or blank. Every user record is a JSON object, and every tenant
secret holds at least one user: an empty tenant secret fails the plan. To
retire a tenant, delete its secret.

**A failed Vault read keeps the old Secrets.** ESO leaves the last content in
place (for a deleted Vault secret it even reports `SecretSynced`), so a change
in Vault can be missed while the plan stays clean. For the family input every
run therefore waits for a `synced_at` made at least 90 seconds after it started
(ESO refreshes this Secret every 30 seconds), so family data is applied only if
it was read from Vault after the run started: a change written before a run is
applied by it, or the run fails. A run takes about two to three minutes because
of this. With no fresh stamp in 6 minutes the run fails and stops all identity
reconciliation; check `kubectl -n zitadel get externalsecret zitadel-iac-family`
and ESO. `users`, `admins` (the admins' `photos` opt-in included) and the other
inputs have no such wait: after withdrawing something there, confirm that the
ExternalSecret's `status.refreshTime` is later than the Vault write, then that
a later run planned the destroy.

**One Photos account per person.** A family e-mail address may already belong
to another ZITADEL account. Self-registered `customers` accounts are named
`<login>@mctl.ai` or `google.<sub>@mctl.ai`, so they do not collide: the family
user is a second, separate account, and typing the address on the sign-in page
finds it (the login name is matched before e-mail addresses). A browser already
signed in with the other account is refused for Photos and offered the account
list; choose "add another account". An admin opted in with `"photos": true`
must not also have a family entry with the same address (the plan refuses it):
Immich would refuse the second account. An account whose login name is that
address (only a hand-made one can be) makes ZITADEL refuse the family user on
every run until one of them is renamed or removed.

**Adding a person sends mail at once** (ESO refreshes in 15 minutes, then the
hourly run). Its code is an e-mail verification code, valid for 1 hour by
ZITADEL's default, so agree the time with the person. A new one can be
requested on the page; that message is the instance's "invite user" text,
which says to sign in with the login name "not this e-mail address" (written
for tenant users; for family the two are the same).

**Removing.** `"photos": false` plans a destroy of
`zitadel_user_grant.photos_family["p1"]`; removing the field also destroys
`zitadel_human_user.family["p1"]`; for an admin it is
`zitadel_user_grant.photos_admin["<key>"]`. Merge the PR that lists the exact
addresses in `allowedDeletes` first, then change Vault: in the other order
every identity run fails until the PR lands. Removing a grant stops new
sign-ins only; existing Immich sessions and shared links stay, and are handled
in Immich. Because the login name is the e-mail address, a destroy or replace
of a family user prints that address in the Job log (the provider does not
mark `login_names` sensitive), and the log reaches Loki.

### Consolidating a tenant login into an existing platform-admin login

Preserve the destination user's ID and existing roles. Add `frappe_access: true` to its Vault entry for grant-only tenant ERP SSO
access before retiring a tenant user. An opted-in Kubernetes admin
can carry additional existing tenant roles via `kubectl_tenants` in its Vault
entry; those roles are added to `kubernetes-admins`, never substituted for it.
Verify destination grants live before removing the source entry from Vault.
List only the source user and its exact managed grant addresses in
`allowedDeletes`, and clear that exception after the deletion applies.

The initial enrollment records the pre-existing account ID in
`terraform_data.streamline_pin`. A missing, ambiguous or different
identity writes an invalid binding (`disabled`) so new pilot processes
fail closed. A running pod retains its environment. Revoke access and stop
the Mac before removing or replacing the owner. To change the pin, verify
the new identity independently and use a reviewed IaC migration. Do not
delete the state or silently refresh the pin.

This deployment only proposes an enrollment candidate. First reconciliation
cannot prove historical ownership. Before any home access, the owner Mac
must derive its own digest from the original independently verified subject
and the dedicated client ID. Never enroll by trusting the server's digest,
the current username alone, or the first person to sign in. If the candidate
does not match, keep the bridge stopped. A username change can temporarily
disable enrollment until lookup and the managed account agree again.
