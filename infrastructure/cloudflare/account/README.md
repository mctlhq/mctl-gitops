# Cloudflare — account-scoped root

Holds resources that are not attached to a single zone: R2 buckets, Access
applications/policies and the ZITADEL IdP (organization settings, the other
IdPs and Zero Trust gateway/device settings are not held yet, see below), and eventually the MCP Portal and its servers.

**What it holds.** The root was empty until `projects.mctl.ai` landed in
`projects-mcp.tf`, an Access application created here rather than imported.
It now also holds the MCP portal's own application (`portal-app.tf`, adopted)
and all six portal member applications: `projects`, `alice` and `coolify`
created in `portal-mcp-apps.tf`, and `tg`, `seerrsense` and `api` adopted in
`portal-mcp-apps-adopted.tf` (#1416). `zitadel-idp.tf` (#1500) declares the
first identity provider here, ZITADEL as a public PKCE client with no
secret, offered only by a throwaway test application
(`access-zitadel-test.mctl.ai`) until the owner's test login passes. Every policy on these applications is
app-scoped, so none has a standalone resource; each is either written inline
or referenced by id from its application.

**What `#1088` still lacks (partial; needs a live import by the owner).** Held
here from that issue: the `media` and `jellyfin` applications and the two
reusable policies (`google`, `seerrsense_service_token`) in
`access-legacy-apps.tf`. NOT held, and not guessable from Git: the App
Launcher application and the Zero Trust organization settings
(`auth_domain`, session and login-page options). Importing them needs their
live attribute values, which only a read with the account credential gives;
writing a resource block from memory would plan a diff against the live
object. They stay unmanaged until the owner runs the import and commits the
generated, reduced resource blocks. The `vault` and `workflows` applications
are not in this root either.

**Identity providers.** Only ZITADEL is declared (`zitadel-idp.tf`, a public
PKCE client with no secret). The Google and one-time PIN providers are
currently dashboard-managed (importing them, or recording that they stay
there, is an owner decision tracked in #1328): the Google OAuth
client secret lives in Cloudflare (and its client in Google Cloud), never in
this repository, and the root only references both providers by id
(`projects_mcp_google_idp_id`, `projects_mcp_otp_idp_id` in `projects-mcp.tf`).
`access-idps-read.tf` fails every plan if the plan identity cannot see them, so
a vanished or unreadable provider is an error, not an empty list. Their
settings are therefore not drift-checked; the Access login probe
(`scripts/access-login-probe.py`) watches Google through `jellyfin.mctl.ai` and
ZITADEL through its test application. Keep-alive decision: Google stays on
`media`, `jellyfin` and `projects` and keeps being probed; if it is retired,
remove the Google target from the probe and the id from `allowed_idps` in the
same change (#1328, #1329).

`ai-gateway.tf` (#2262, Phase A of the spike) declares the `mctl-support` AI
Gateway: logs off, authenticated, cache off, rate limiting off. Nothing in
production points at it until the spike report is accepted; the gateway's
bearer token is `mctl-support-ai-gateway-run` in `../tokens/manifest.tf`, its
value only in Vault. Creating it needs `AI Gateway: Edit` on
`CF_APPLY_TOKEN_ACCOUNT` and refreshing it `AI Gateway: Read` on the plan
token.

This root pins `cloudflare/cloudflare` 5.28.1 in its lock file (#2268) while
the other Cloudflare roots stay on 5.24.0: that version plans an in-place
update of every `cloudflare_ai_gateway` on every run (upstream issue 7336,
fixed in 5.26.0), which would have kept the nightly drift run red here for
good. Bumping the other roots is a separate decision with its own plan.

`ai-gateway-custom-providers.json` declares the gateway's custom providers
(Nebius, Hetzner), which are not native AI Gateway providers and have no
Terraform resource (cloudflare/cloudflare 5.28.1). They are reconciled by
`.github/scripts/cloudflare-ai-gateway-custom-providers.sh` from the same
three workflows that handle the OpenTofu roots: `cloudflare-plan.yml` plans
them on a pull request, `cloudflare-drift.yml` fails on a difference nightly,
and `cloudflare-apply.yml` re-plans them under the write credential, refuses
if the plan moved since approval, applies, and reads the account back. A
provider in the account and not in the file is a destroy and needs
`allow_destroy`. The route from a service is
`<gateway url>/custom-<slug>/<provider path>`, so `NEBIUS_BASE_URL` becomes
`<gateway url>/custom-nebius/v1` and `HETZNER_BASE_URL`
`<gateway url>/custom-hetzner/v1` (its base URL carries `/api`). Not the
dashboard: a provider created there is drift the next nightly run reports.

`email-routing.tf` holds the Email Routing destination addresses, which are
account objects even though only `zones/mctl-ai` forwards to them: the shared
mailbox (imported), `obukhov@mctl.ai`'s own and `moonqua@mctl.ai`'s own
(imported). All arrive from repository secrets. A new address must be
verified by its owner before the zone rule that forwards to it is applied,
so this root is applied first. Reading and writing them needs
`Account -> Email Routing Addresses` on the account read token and on
`CF_APPLY_TOKEN_ACCOUNT`.

A second application bypassing Access for the bare `/` path existed
2026-09-19 – 2026-09-20, so a public HTML landing page there (explaining how
to connect) was readable with no identity at all. Removed: unnecessary — a
browser hitting the domain already gets Access's own interactive login page,
not a bare 401 — and wrong, since the actual goal was "no project grant
required", not "no identity required". `/` is back under the one application
below, same as `/mcp` and `/whoami`.

`projects-mcp.tf` is the Cloudflare half of the connector customers use to ask
about their own product. Access is the OAuth authorization server for that
application; the origin only verifies the assertion Access forwards.

**Access authenticates here; it does not authorize.** The policy admits any
account from either provider below, and what each of those people may see
is decided by the server alone, from a grants list in Vault
(`secret/teams/labs/projects-mcp`, field `grants_yaml`) that this root does not
read. A caller with no grant reaches the server and is told nothing: an empty
project list, and every slug answering exactly as a slug that does not exist.

Until 2026-09-19 the policy named one address per person, built from that list
where it then lived — in `platform-gitops/services/labs/projects-mcp/values.yaml`,
committed in this PUBLIC repository. Moving the list to Vault is what ended
that, and it could not stay an input to this root afterwards: `plan` runs on
every pull request, a pull request that adds a root is code this repository
runs with that job's credentials, so a Vault token here is a Vault token any
branch can take — and the one thing it reads is the list being protected. The
policy gave up naming people rather than hand that out.

What that costs is worth stating: the origin is now reachable by anyone who can
sign in with Google or receive a one-time PIN, not by a named few. The server
holds no credential for anybody's documentation and serves it from a copy baked
into its image, and `tests/leak.test.ts` in `mctlhq/projects-mcp` sweeps every
tool for a caller with no grant at all.

Sign-in is Google, and only Google between 2026-09-18 and 2026-09-19. A
one-time PIN mailed to the address was allowed at first, on the argument that a
customer's work address is not necessarily a Google account; it was dropped
because a code sent to whoever controls an inbox is a weaker thing to hold this
behind than an account — then restored the next day, once grants (in Vault,
never in this repo) actually existed for non-Google customer domains this org
cannot confirm are Google-backed, and the alternative was a grant that is
admitted by the policy and still cannot log in. The trade is accepted
knowingly, address by address: whoever holds a granted inbox authenticates as
it.

The provider is named by UUID: a data source was tried and removed, because the
read-only plan identity cannot see the account's identity configuration and
returned an empty list instead of an error — a plan that proposed an application
with no providers at all.

The apply identity for this root (`CF_APPLY_TOKEN_ACCOUNT`, an account token)
carries `Access: Apps and Policies Write` and
`Access: Organizations, Identity Providers, and Groups Write`. The plan
identity is `CF_ACCOUNT_READ_TOKEN`, because the repository-wide read token is
zone-scoped and answers 1010 on an account-level application. It carries
`Access: Apps and Policies Read` and, since 2026-10-04 (#1500),
`Access: Identity Providers Read`. Without the second, an identity-provider
listing comes back empty rather than refused; `access-idps-read.tf` fails
every plan of this root if the Google and one-time PIN providers are missing
from it, so a lost scope is an error, not an empty account.

Every input to this root is now inside `infrastructure/cloudflare/`, so
`cloudflare-plan.yml`'s change filter no longer needs to name anything else.
It named that values file while the grants list was an input, because a pull
request could otherwise admit an address to the Access policy and never plan
it; with the policy naming nobody, there is no such pull request to catch.

Imports arrive with:

- `#1088` — Access applications, policies, organization settings, Email Routing
- ~~`#1092` — MCP Portal and MCP servers~~ — the MCP servers landed in
  `../portal/` instead, which is its own root with its own write token: the
  one-token-per-root rule means putting them here would have widened this
  root's credential to `MCP Portals`. The portal object itself was imported
  into `../portal/` in #1370 (plan `1 to import, 0 to change`, apply run
  36117508212), and its tool allowlists are vendored into that root rather
  than applied from three other repositories. The three sibling `mcp` Access
  applications (`api`, `tg`, `seerrsense`) are adopted here, in
  `portal-mcp-apps-adopted.tf`, under `#1416`.

Access user sessions for every application in this root — including the
`mcp_portal` door and its `mcp` members — are deliberately not in Git; see
`../portal/README.md`'s "Deliberately not in Git" section and the
per-resource table for the full list and the reason.

Not to be added here: the tunnel and cache ruleset owned by `mac-mini-infra`
(see the boundary table one directory up) — those move under `#1090`, into
their own root.
