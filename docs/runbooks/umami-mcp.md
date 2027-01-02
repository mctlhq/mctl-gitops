# Umami MCP (umami-mcp.mctl.ai)

Read-only web analytics of the platform's sites for the owner's MCP portal at
mcp.mctl.ai: visits, sources, events, funnels, retention, without a browser
session. Why this route and not another:
[docs/plans/umami-3-5-and-mcp.md](../plans/umami-3-5-and-mcp.md).

| Piece | Where |
| --- | --- |
| MCP endpoint (`MCP_ENABLED`) | `platform-gitops/services/admins/umami/values.yaml` |
| Gate (Envoy) | `platform-gitops/services/admins/umami-mcp/values.yaml` |
| Access application (OAuth for the origin) | `infrastructure/cloudflare/account/umami-mcp.tf` |
| Portal member and upstream server | `infrastructure/cloudflare/account/portal-mcp-apps.tf`, `infrastructure/cloudflare/portal/mcp-servers.tf` |
| Umami key | Vault `secret/teams/admins/umami-mcp`, property `UMAMI_API_KEY` |

What limits a caller:

- **Who:** Access admits holders of the ZITADEL `access` role, and only the
  portal and the Cloudflare dashboard may register as OAuth clients.
- **What can be reached:** Envoy passes `/mcp` and nothing else, at most 120
  requests a minute.
- **What can be read:** the key belongs to a view-only user, and the portal
  allowlist hides the tools that return single visitors.

## Turning it on (once, in order)

Umami must already run 3.5.1.

1. In Umami, signed in as the admin: create a team, transfer the six websites to
   it, create a user `mcp-reader` with the role "View only", and add it to the
   team, also as "View only". The admin still sees every website, and the seed Job
   does not undo the transfer.
2. Signed in as `mcp-reader`: Settings, API keys, create a key. Store it without
   echoing it (paste, then Ctrl-D):
   `vault kv put secret/teams/admins/umami-mcp UMAMI_API_KEY=-`
3. Merge the pull request. The pod starts and answers 401 to every MCP request,
   because the AUD is still a placeholder. Merged before step 2, the pod stays in
   `CreateContainerConfigError` until the key exists.
4. Approve Cloudflare Apply for `infrastructure/cloudflare/account` and
   `infrastructure/cloudflare/portal`. Read the AUD:
   `tofu -chdir=infrastructure/cloudflare/account output -raw umami_mcp_aud`.
5. Pull request: replace `SET-AFTER-APPLY-terraform-output-umami_mcp_aud` in
   `platform-gitops/services/admins/umami-mcp/values.yaml`.
6. Cloudflare dashboard, AI controls, MCP servers, `umami`, "Authenticate
   server", from the owner address. The server leaves `waiting` and its catalogue
   syncs. Until then the hourly portal health check reports `umami` red. If the
   sign-in ends with "Redirect URI not allowed", add the shared callback named in
   `umami-mcp.tf` for the time of this step only.
7. Pull request: add `umami` to `infrastructure/cloudflare/portal/allowlists`
   (mapping.json, catalogue.json, baseline.json) with the decisions below, and
   to `MAPPING_OWNED` in `scripts/portal-catalogue-drift.py`. Nobody sees the
   server in the portal before this.

## Tools

On (19): `list_websites`, `get_website_daterange`, `get_website_stats`,
`get_website_traffic`, `get_website_metrics`, `get_realtime`,
`get_event_stats`, `get_event_series`, `get_session_stats`, `get_annotations`,
`list_segments`, `list_funnels`, `run_funnel`, `get_goals`, `run_journey`,
`run_retention`, `run_attribution`, `get_revenue`, `get_performance`.

Off (4): `get_events`, `get_sessions` and `get_session` return single visitors;
`get_event_properties` returns raw values sent with events.

Known limit: `get_website_metrics` can still break traffic down to a city or list
`distinctId`. Umami cannot suppress small groups (#3041).

Page addresses, referrers and UTM values come from visitors. Treat them as
untrusted text.

## Checks

- Closed without an assertion:
  `curl -s -o /dev/null -w '%{http_code}' -X POST https://umami-mcp.mctl.ai/mcp`
  is 302 or 401, never 200.
- Still closed on the dashboard host:
  `curl -s -o /dev/null -w '%{http_code}' -X POST https://stats.mctl.ai/mcp`
  is never 200.
- In the portal, `list_websites` returns the six websites, and the four tools
  that are off do not appear.

## Key rotation

Umami keys do not expire. Create a second key as `mcp-reader`, update Vault, wait
for the ExternalSecret (1h), restart `admins-umami-mcp-base-service` (Envoy reads
the key at start), check `list_websites`, then delete the first key in Umami.

## Turning it off

- At once: delete the key in Umami. Every tool call then fails with 401.
- For good: remove `MCP_ENABLED` and delete
  `platform-gitops/services/admins/umami-mcp/`, then remove the portal mapping, the
  portal server, the portal member and the Access application in their roots.
