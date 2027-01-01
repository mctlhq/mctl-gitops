# Umami 3.5.1, then read-only MCP

Status: step 1 is the pull request that adds this file. Step 2 (MCP) is a
proposal; nothing for it is deployed, and no key, Vault secret or Cloudflare
object exists. Spike with the security conditions: #3041. Heatmaps (#3042) are
out of scope.

Two steps, not one pull request: the upgrade is rolled back by the image
tag, while MCP adds a credential, a Cloudflare Access application and a new way
to read visitor data. #3041 asks for the same split ("isolated release, not coupled
production change"). MCP also wants 3.5: 3.5 corrects event filters in the MCP
tools and closes path tricks around the routes an API key must not reach.

## Step 1: upgrade 3.4.0 to 3.5.1

Merging is the rollout: `admins-umami` syncs automatically.

What changes besides the image:

- **Retention.** Migration `27_add_error_tracking` adds `error_issue`,
  `error_event` and `error_rate_limit`. The old retention Job does not know
  them and still exits 0, so the 2-year promise would have been broken
  silently. `error_event` and `error_issue` are now covered.
- **`ERRORS_PER_MINUTE: "1"`.** `/api/send` is public and 3.5 accepts
  `type: error` on it whether or not a site enables error tracking.

Checked against the 3.5.1 source and a local PostgreSQL 16:

| Question | Result |
| --- | --- |
| 3.4.0 schema to 3.5.1 | `prisma migrate deploy` applies one additive migration |
| Seed Job on the new schema | passes |
| New retention SQL | deletes old error rows, keeps live ones and their sessions |
| Old retention SQL on the new schema | exits 0 and leaves old error rows |
| 3.4.0 on the migrated schema | `migrate deploy`: no pending migrations, exit 0 |
| `APP_SECRET` now mandatory | already set from Vault |
| Client address | `CLIENT_IP_HEADER` still wins; `TRUSTED_PROXIES` not needed |
| Read-only root | start writes files only with `COLLECT_API_ENDPOINT`, still unset |

Not checked: the 3.5.1 container itself was not run, and its memory use under
the 512Mi limit is unknown (3.4.0 peaked at about 290 MB over 7 days).

Before merging: confirm that last night's `shared-pg` backup exists.

After the sync:

1. The pod is Ready, and its log shows `27_add_error_tracking` applied.
2. A page view on mctl.ai shows up in the dashboard.
3. Run the retention CronJob once by hand, or read its result after the 04:23 run.
   It fails loudly if it runs before the migration.
4. If sign-in asks for a new password, the seeded one was still in use.

Page views can rise slightly on single-page sites: the 3.5 tracker also counts
Back and Forward.

**Rollback:** do not revert the whole pull request. Put the 3.4.0 tag and digest
back in `values.yaml` and `.github/deploy-signal.yaml`, and keep the retention
change: anyone could have sent an error to the public `/api/send` while 3.5.1 was
up, and only the new retention SQL deletes those rows. The tables exist by then,
so it keeps passing on 3.4.0, and they do not disturb 3.4.0 itself. No database
restore is needed. A restore from the `shared-pg` backup
(`docs/runbooks/restore.md`) is only for damaged data, and goes through a
separate cluster because the archive covers every database in `shared-pg`.

## Step 2: how an MCP client reaches Umami

Umami's `/mcp` takes only an account API key as a bearer token. The dashboard
host is behind Backstage forward-auth, which an MCP client cannot pass.

| Route | Verdict |
| --- | --- |
| **MCP portal `mcp.mctl.ai` with an Envoy gate in the cluster** | Recommended. Same shape as `grafana-mcp`: Access is the OAuth server, Envoy checks the Access assertion, per-tool allowlist in the portal. Nothing of Umami becomes public, and the key stays in the cluster |
| Exempt `/mcp` from forward-auth on stats.mctl.ai | Rejected. One long-lived key would be the only lock on a public endpoint |
| `@umami/mcp` on a laptop | Rejected. It needs `/api`, which is behind forward-auth, and works only on that machine |
| Own MCP gateway (mctlhq/.github#236) | Rejected for now. The epic is paused, and this does not meet its resume triggers |

Pieces of the recommended route:

1. `MCP_ENABLED: "1"` on Umami. On the public host `/mcp` stays behind
   forward-auth like every other path.
2. A service `admins/umami-mcp`: one Envoy on `umami-mcp.mctl.ai` that verifies
   `Cf-Access-Jwt-Assertion`, passes only `/mcp`, and overwrites
   `Authorization` with the Umami key before calling the in-cluster Service.
3. An Access application (ZITADEL `access` role), a portal server and a portal
   member, copied from `grafana-mcp`.
4. A dedicated Umami user with the `view-only` role in a team that holds the six
   websites, also `view-only` there. The websites belong to the first admin
   today, so they have to be moved to the team. The seed Job does not undo that.
5. Its API key in Vault at `teams/admins/umami-mcp`. Umami keys do not expire:
   rotate by creating a second key, updating Vault, then revoking the first.

Tools on (19): `list_websites`, `get_website_daterange`, `get_website_stats`,
`get_website_traffic`, `get_website_metrics`, `get_realtime`,
`get_event_stats`, `get_event_series`, `get_session_stats`, `get_annotations`,
`list_segments`, `list_funnels`, `run_funnel`, `get_goals`, `run_journey`,
`run_retention`, `run_attribution`, `get_revenue`, `get_performance`.

Tools off (4): `get_events`, `get_sessions` and `get_session` return single
visitors; `get_event_properties` returns raw values sent with events.

Order: the owner creates the team, user and key and stores the key; a pull
request adds the service, `MCP_ENABLED` and the Cloudflare objects;
`cloudflare-apply`; a second pull request sets the application's AUD; "Authenticate
server" in the Cloudflare dashboard; a last pull request sets the allowlist.

Off switch: remove `MCP_ENABLED`, or revoke the key in Umami.

## Where this differs from #3041: the owner decides

- **Test first.** #3041 wants a synthetic or staging proof before production.
  This plan goes to production with a view-only key and the portal allowlist.
- **Small groups.** #3041 wants small cells suppressed. Umami has no such
  setting: `get_website_metrics` can break traffic down to a city, or list
  `distinctId`. Either accept that for the owner's own use, or add an adapter.
- **Limits.** #3041 wants bounded rate, time and data ranges. Umami caps only
  the page size. Envoy can limit the request rate; time ranges stay open.
- **Other clients.** #3041 wants ChatGPT, Cursor and the personal assistant
  tested. This plan covers the portal only.
