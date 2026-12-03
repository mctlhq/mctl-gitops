# Agent Connect dark release

Plan and runbook for taking Agent Connect (mctlhq/.github#453, mctl-api 4.185.0)
from merged-and-dark to a live pilot. Nothing here activates anything by
itself: every stage is its own reviewed change and its own owner GO, and the
production flags stay `"false"` until stage 4.

Related: `docs/runbooks/reserved-hosts.md`, `docs/runbooks/glovo-c2-cutover.md`
(the same "route last" rule), mctl-api `docs/collaboration.md`.

## Facts the plan rests on

Observed in the repositories on 2026-12-03 (mctl-api `main`, mctl-gitops
`origin/main`) and, where marked, on the running pods:

- The Connect host is a **constant** in mctl-api (`auth.ConnectHost` =
  `connect.mctl.ai`), as are the OAuth audience `https://connect.mctl.ai/mcp`
  and the decide-page callback `https://connect.mctl.ai/collab/callback`. No
  environment variable moves them, so no other name can serve Connect.
- **There is one cluster, and it is production.** The cluster is named
  `mctl-preprod`, but `docs/soc2/system-description.md` states that there is no
  separate production cluster: preprod *is* the running platform. A "preprod"
  for Connect can only mean a separate namespace and database on this cluster,
  or no cluster at all.
- Default boot (the pods run 4.185.0, checked 2026-12-03 through a
  port-forward): a request with `Host: connect.mctl.ai` answers 503
  `connect_unavailable` on every path; the collaboration paths on the main host
  answer 404.
- Connect is ready only when `COLLAB_ENABLED` is exactly `true`,
  `TENANT_AUTHZ_MODE=principal` and the collaboration store was built. The store
  creates its five `collab_*` tables when it is built, so nothing exists in the
  database until the flag is on (proven in the rehearsal below).
- Routing: the Ingress entry for the host is the last thing added, because a
  host routed before the running image has the Connect wrapper would reach the
  main router of an older image.

## Rehearsal (no cluster, no secrets)

`scripts/rehearse-agent-connect.sh` starts a disposable Postgres with **two
databases and two roles** (an audit database and a collab database, separate
owners, no superuser: how production will run) and the mctl-api image on a
private Docker network. It uses generated, throwaway credentials only and
removes everything it started. `--image REF` tests a local build instead of a
published tag. Scenarios, each proving how many `collab_*` tables every database
holds (an unreadable count is a failure, never a zero):

| # | Scenario | Expected |
|---|---|---|
| 1 | dark, valid DSN | `smoke --expect dark`; no `collab_*` table in either database |
| 2 | ready, valid DSN (`pool_max_conns=4`) | `smoke --expect ready`; five tables in the collab database, none in audit; the role holds at most 4 connections (idle pool only: unauthenticated requests do not touch the database, so the load case is not exercised) |
| 3 | `COLLAB_DB_URL` unparsable (password with a `/`) | boot refused; none in audit |
| 4 | `COLLAB_DB_URL` unset, `COLLAB_ENABLED=true` | boot refused; none in audit |
| 5 | `COLLAB_DB_URL` naming the audit database | boot refused; none in audit |
| 6 | unexpanded `$(COLLAB_DB_USER)` / `$(COLLAB_DB_PASSWORD)` (the Secret has not synced) | `/readyz` 503, Connect host 503, no table anywhere |
| 7 | detector (run right after 2, against the ready instance) | `smoke --expect dark` and `smoke --expect ready-ui` fail |
| 8 | `COLLAB_UI_ENABLED=true` with the client credentials and a sign-in provider | `smoke --expect ready-ui` passes; `smoke --expect ready` and `smoke --expect dark` fail; five tables in the collab database, none in audit |
| 9 | `COLLAB_UI_ENABLED=true`, client credentials missing (the Secret has no keys yet) | the pod starts, Connect is ready and the pages are silently unmounted: `smoke --expect ready` passes, `smoke --expect ready-ui` fails |

**The image must contain the mctl-api#1252 fix** (PR mctl-api#1253). Run on
2026-12-03:

- against a build of that PR: all checks green;
- against the released `ghcr.io/mctlhq/mctl-api:4.185.0`: scenarios 3, 4 and 5 are
  red, because 4.185.0 falls back to the audit database and creates the five
  `collab_*` tables there (and accepts the invalid and the audit DSN).

So the rehearsal is also the regression detector for that defect: it was
confirmed red on the unfixed image and green on the fixed one. Rerun it for the
exact tag that stage 4 will run, and do not start stage 4 on a tag it has not
passed.

What the rehearsal does not prove: Helm, Traefik, TLS, the real role's `pg_hba`
rule, two replicas, a real sign-in, a minted token, or the eleven tools on a
live client. The stages below prove those, in this order.

### Why a second in-cluster instance is not part of this plan

A second mctl-api in another namespace would need its own `SELF_URL` (the
default `https://api.mctl.ai` would silently impersonate production), its own
OAuth signing secret and database (the OAuth flow and principal stores fall
back to the same DSN, so a shared one breaks isolation), a stand-in identity
provider, a seeded principal, and Vault entries for all of it. None of that is
verified here (readiness of a second instance without Kubernetes, Vault and
Argo access, and whether a mock identity provider satisfies the claims the
pages read, were **not observed**), and it would add real credentials. The
rehearsal covers the binary; stage 4 covers the cluster with data isolated in
its own database. If the owner wants the second instance anyway, it is a
separate proposal.

## Stages

Each stage lists its change, its gate, its proof and its rollback. Do not
start a stage before the previous proof is green.

The five PRs map to stages as follows. PR descriptions use these stage numbers
and no other; "step N of 4" in an older description means the stage given here.

| PR | Stage |
|---|---|
| mctl-gitops#3192 | 1 |
| mctl-gitops#3194 | 2 |
| mctl-gitops#3193 | 3 |
| mctl-gitops#3195 | 5 |
| mctl-gitops#3196 | docs and scripts, merges first, changes nothing in the cluster |
| mctl-api#1253 | prerequisite of stage 4: a release that contains it |

| # | Change | Where | Owner decision |
|---|---|---|---|
| 0 | Rehearsal | local | none (rerun per tag) |
| 1 | Reserve the host, `mctl_collab` role and database, ExternalSecrets | gitops #3192 | Vault entry first, then merge |
| 2 | `COLLAB_*` settings, switched off, and the optional Secrets | gitops #3194 | after `mctl_collab` is Ready |
| 3 | ZITADEL web client for the decide pages | gitops #3193 | creates a production client |
| 4 | First enablement, data isolated, no public route | gitops (flag PR) | explicit GO |
| 5 | Route `connect.mctl.ai` | gitops #3195 | explicit GO |
| 6 | Decide pages on (`COLLAB_UI_ENABLED`) | gitops (flag PR) | explicit GO |
| 7 | Pilot | none | separate GO |

### Stage 1: host and database

Owner first. Log in with the admin token kept out of the transcript, then create
the Vault entry the ExternalSecrets read:

```
VAULT_ADDR=https://secrets.mctl.ai vault login -no-print -method=oidc -path=mctl
scripts/create-collab-db-vault-secret.sh
```

The script creates `secret/platform/mctl-api/collab-database` with
`username=mctl_collab` and a generated 48-hex-character `password`. The password
is generated locally, piped to `vault kv put` on stdin, and never printed, put
on a command line or written to a file; only the version number, the username and
the *shape* of the password are shown. It is create-only (`-cas=0`): it refuses
to run when the entry exists, so it cannot overwrite a password the database role
already uses.

Without the script, the same thing in one command (the output is metadata only). The `printf '%s'` matters: `openssl` ends its output with a newline, `password=-` stores stdin exactly as given, and a stored newline would make `COLLAB_DB_URL` unparsable:

```
printf '%s' "$(openssl rand -hex 24)" | VAULT_ADDR=https://secrets.mctl.ai vault kv put -mount=secret -cas=0 platform/mctl-api/collab-database username=mctl_collab password=- >/dev/null && echo created
```

**The password must be hex or alphanumeric:** `COLLAB_DB_URL` embeds it without
percent-encoding, and a `/`, `#` or `@` makes the URL unparsable. On an image
with the mctl-api#1252 fix that refuses to boot; on 4.185.0 it silently fell back
to the audit database. A managed role whose `passwordSecret` is missing is not
reconciled, so the entry must exist before the merge. Then run
`scripts/test-reserved-hosts-policy.sh --admit <dump>` against a dump of the live
Ingress objects (`docs/runbooks/reserved-hosts.md`).

Proof after merge (reads only): the `Database` `mctl-collab-db` is
`applied: true`; `\du mctl_collab` shows no superuser, createdb or createrole;
`\dt` on `mctl_collab` is empty.

Rollback: revert the PR. The Database keeps its data (`retain`).

### Stage 2: settings, switched off

Merges only after stage 1 is Ready (the `mctl-lifecycle` ordering rule: the
database first, the variable in a later merge). Proof: pods roll, `/readyz`
ready, `scripts/smoke-agent-connect.sh --expect dark --base <port-forward>`
passes, and `\dt` on `mctl_collab` is still empty.

Rollback: revert the PR (a pod restart; nothing was created).

### Stage 3: ZITADEL client

Merging creates the client in the production ZITADEL and its secret in the
cluster, so it has its own GO. It is only needed for stage 6 and may wait, but it
must be merged and applied **before** the stage 6 flag PR, which carries the
`ROLLOUT_MARKER` bump that makes the pods read the two new keys.
Proof: the Job log is clean, `mctl-api-collab-ui` has the two keys (names only,
never values), and the client has exactly one redirect.

Rollback: revert; the Job destroys the client on its next apply.

### Stage 4: first enablement, data isolated

Prerequisites: stages 1 and 2 done; the running image is a release that contains
mctl-api#1252 (mctl-api#1253), bumped through the normal release flow with its own
approval; and the rehearsal passed for that exact tag. Without that image an
invalid `COLLAB_DB_URL` would put the tables in the audit database.

Change: `COLLAB_ENABLED: "true"` (UI stays `"false"`) and a `ROLLOUT_MARKER`
bump so the rollout is explicit and also picks up the Secrets if they were
written after the pods started (`envFrom` is read at container start). No Ingress entry exists, so
the Connect host is not reachable from outside; it is reachable only through a
port-forward that sets the Host header. Data is isolated in `mctl_collab`.

What it does expose: with the flag on, the OAuth server on `api.mctl.ai` can
mint a token for the Connect audience (it refuses to while Connect is not
ready). That token is accepted only on the Connect host, which has no route. So
this stage is a real activation of the OAuth path and needs its own GO.

Proof, in order:
1. Both pods ready; the log shows the store built and no `collaboration store
   unavailable` line; `/readyz` has no failed store. A bad `COLLAB_DB_URL` shows
   up differently on the fixed image: the new pod exits at boot with `needs its
   own COLLAB_DB_URL` or `names the same database as AUDIT_DB_URL`, the rolling
   update stalls on that pod, and the old pods keep serving. Roll back by setting
   the flag to `"false"`.
2. `\dt` on `mctl_collab` lists exactly five `collab_*` tables; `\dt` on
   the audit database lists none; `pg_stat_activity` shows the `mctl_collab`
   role at no more than 4 connections per pod (the rehearsal only checks the idle
   pool; the load case is observed here, for the first time).
3. `scripts/smoke-agent-connect.sh --expect ready --base <port-forward>`: 11/11.
4. Main surface unchanged: the main MCP tool list (compare with a capture taken
   before the flip; mctl-api has no golden file for it), and the main
   `/.well-known/oauth-authorization-server` and the Glovo discovery document
   (golden files in mctl-api `internal/api/testdata/discovery/`) are identical
   to before.
5. By hand, never printing a token: mint one Connect token through a real
   client login, call `tools/list` on the Connect `/mcp` through the
   port-forward, expect exactly the eleven Connect tools and none of the main
   ones; call a Connect token against `api.mctl.ai` and expect 401
   `invalid_token`; call a default-audience token against the Connect host and
   expect 403 `collab_audience_refused`.

Abort and roll back on any red proof.

Rollback: `COLLAB_ENABLED: "false"` and a `ROLLOUT_MARKER` bump. The whole host
answers 503 again, the pages unmount and access checks fail closed. The
`collab_*` tables stay and are inert. Tokens already minted stay verifiable but
are bounded by `OAUTH_TOKEN_TTL` and unusable without a route.

### Stage 5: route the host

Merge #3195 only after stage 4 is green. Proof:
`scripts/smoke-agent-connect.sh --expect ready --public` (11/11), TLS answers
for `connect.mctl.ai`, and `api.mctl.ai` keeps its thirteen paths. Optionally
add the host to the no-index header rule at the edge (a Cloudflare change, so a
manual Apply with owner approval); do not add it to the bot-fight skip rule
unless server-to-server callers get 403.

Rollback: delete the Ingress entry (a plain Traefik 404 returns). **Remove the
entry before reverting the image**, never the other way round.

### Stage 6: decide pages

Needs stage 3 (the Secret `mctl-api-collab-ui` holds both keys: check the field
ownership in `managedFields`, never `.data`) and stage 5. Change:
`COLLAB_UI_ENABLED: "true"` and a `ROLLOUT_MARKER` bump.

Automated proof, in this order, after the rollout:

1. Both pods ready, no `collab page` or startup error in the logs.
2. `scripts/smoke-agent-connect.sh --expect ready-ui --public`. The smoke has
   three mutually exclusive states (`dark`, `ready`, `ready-ui`); the rehearsal
   proves that each one fails the other two. Under `/collab/`, with no cookie and
   no store read, the contract is: a link page for a well-formed id (`cinv_` or
   `cgr_` plus 26 characters) answers 200, sets no cookie of its own and forbids framing (the edge's
   sticky-session cookie `mctl_api_affinity` is the one allowed exception; the
   page cookie `__Host-mctl_collab_page` must never appear on a link page); a
   malformed id answers 400; `/collab/callback` without state answers 400;
   `/collab/start` and `/collab/confirm` are POST-only and answer 405 to a GET;
   any other `/collab/` path answers 404; the main host still answers 404 for
   all of it. **A red `ready-ui` with a green `ready` means the pages did not
   mount** (a missing client key or a missing sign-in provider logs one line and
   leaves them off): fix the Secret, bump `ROLLOUT_MARKER`, do not widen the
   check.
3. The earlier stages still hold: `--expect ready` is no longer the right
   expectation once the pages are on, so use `ready-ui` from here on.

Proof by hand, with the owner at the screen: one invitation and one grant
completed on the decide pages with a fresh sign-in; an agent token cannot
confirm anything; a replayed form is refused; a forged `Host` or
`X-Forwarded-Host` has no effect.

Rollback: `COLLAB_UI_ENABLED: "false"` (pages unmount, 404).

### Stage 7: pilot

Outside this plan: a named user, and a record of every prompt, time and outcome
in mctl-api `docs/collaboration-pilot-record.md`.

## Connection budget

Measured on 2026-12-03 with read-only queries on `shared-pg-1` (aggregate counts
from `pg_stat_activity` and `pg_roles`; no query text and no data were read):

| Quantity | Value |
|---|---|
| `max_connections` | 200 |
| `superuser_reserved_connections` | 3, so 197 usable |
| client backends now | 76 (0 active; 83 including background workers) |
| of which role `mctl-api` | 9, role limit 64 |
| sum of `connectionLimit` over the 35 limited roles | 710 |
| mctl-api replicas / rolling update | 2 / `maxSurge` 25% rounded up, so **3 pods** during a rollout |

The sum of role limits (710) is far above `max_connections` and was before this
change: the limits are per-role ceilings, not reservations, so what matters is
real use. The new role adds:

- `mctl_collab`, `connectionLimit` 32 (stage 1), no connection until
  `COLLAB_ENABLED` is `"true"`. The store builds one pool per URL; the URL carries
  `pool_max_conns=4` (stage 2), so 3 pods x 4 = **12** during a rolling update
  (24 with the default pool of 8, still inside the role limit of 32). A fourth pod
  would make it 16.
- The store holds one extra connection only while it creates its tables at
  start-up.

Result: 76 + 12 = 88 of 197 usable, 109 spare (55%). Pessimistic case: the
`mctl-api` role at its limit of 64 (55 more than now) plus the 12: 143 of 197. The
existing `mctl-api` worst case (57 against its limit of 64) is unchanged because
the collab store does not use that role.

Limits of this number: one snapshot of a quiet moment; other roles can burst
(`temporal` has a limit of 140, `backstage` 100) and nothing here reserves
connections for `mctl_collab`. Recheck the same aggregate (`select usename,
count(*) from pg_stat_activity where backend_type = 'client backend' group by 1`)
immediately before stage 4 and after it, and abort stage 4 if the total is above
150 before the flip. Stages 1 to 3 add no connection.

## Rollback order, in one place

1. Flags to `"false"` (UI first, then `COLLAB_ENABLED`), with a `ROLLOUT_MARKER`
   bump.
2. Remove the Ingress entry for `connect.mctl.ai`.
3. Only then revert the image, never before step 2.
4. The `mctl_collab` Database, role, Vault entry and ZITADEL client are removed
   last and only if the feature is abandoned; the Database is `retain`.

## Not observed

- Live DNS and whether Cloudflare matches Git (the nightly drift run).
- That Claude Code and Codex register their redirect with this authorization
  server (the client compatibility spike has its own pending token run).
- Behaviour of the decide pages against the real ZITADEL (`max_age=0`, the
  second factor): provable only at stage 6.
- Edge rate limiting for the host: no Cloudflare rule exists; the handlers
  limit in the application only.
- Whether `OAUTH_TOKEN_TTL` in production is below the code ceiling: read it
  before stage 4.
