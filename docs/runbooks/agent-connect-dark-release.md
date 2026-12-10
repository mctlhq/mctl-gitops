# Agent Connect dark release

Plan and runbook for taking Agent Connect (mctlhq/.github#453, mctl-api 4.185.0)
from merged-and-dark to a live pilot. Nothing here activates anything by
itself: every stage is its own reviewed change and its own owner GO, and the
production flags stay `"false"` until stage 4.

Published snapshots (mctl-api#1231) are a later, separate activation on top of
that plan: stage 8. The question inbox (mctl-api#1232) is another one on top of
that: stage 9.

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
  database until the flag is on (proven in the rehearsal below). What
  `COLLAB_SNAPSHOTS_ENABLED` and `COLLAB_INBOX_ENABLED` add is not an
  observation of that date: see stages 8 and 9.
- Routing: the Ingress entry for the host is the last thing added, because a
  host routed before the running image has the Connect wrapper would reach the
  main router of an older image.

## Rehearsal (no cluster, no secrets)

`scripts/rehearse-agent-connect.sh` starts a disposable Postgres with **two
databases and two roles** (an audit database and a collab database, separate
owners, no superuser: how production will run) and the mctl-api image on a
private Docker network. It uses generated, throwaway credentials only and
removes everything it started. `--image REF` tests a local build instead of a
published tag. Scenarios, each proving by name which `collab_*` tables every
database holds (an unreadable list is a failure, never an empty one). The five
M1 tables are `collab_events`, `collab_grants`, `collab_invitations`,
`collab_memberships` and `collab_projects`; snapshots add `collab_snapshots` and
`collab_snapshot_documents`; the question inbox adds `collab_requests`.
`COLLAB_SNAPSHOTS_ENABLED` is `"true"` only in scenarios 10, 12 and 13,
`COLLAB_INBOX_ENABLED` only in 12 and 14:

| # | Scenario | Expected |
|---|---|---|
| 1 | dark, valid DSN | `smoke --expect dark`; no `collab_*` table in either database |
| 2 | ready, valid DSN (`pool_max_conns=4`) | `smoke --expect ready`; the five M1 tables in the collab database, none in audit; the role holds at most 4 connections (idle pool only: unauthenticated requests do not touch the database, so the load case is not exercised) |
| 3 | `COLLAB_DB_URL` unparsable (password with a `/`) | boot refused; none in audit |
| 4 | `COLLAB_DB_URL` unset, `COLLAB_ENABLED=true` | boot refused; none in audit |
| 5 | `COLLAB_DB_URL` naming the audit database | boot refused; none in audit |
| 6 | unexpanded `$(COLLAB_DB_USER)` / `$(COLLAB_DB_PASSWORD)` (the Secret has not synced) | `/readyz` 503, Connect host 503, no table anywhere |
| 7 | detector (run right after 2, against the ready instance) | `smoke --expect dark` and `smoke --expect ready-ui` fail |
| 8 | `COLLAB_UI_ENABLED=true` with the client credentials and a sign-in provider | `smoke --expect ready-ui` passes; `smoke --expect ready`, `smoke --expect dark` and `smoke --expect ready-ui --snapshots on` fail; the five M1 tables in the collab database, none in audit |
| 9 | `COLLAB_UI_ENABLED=true`, client credentials missing (the Secret has no keys yet) | the pod starts, Connect is ready and the pages are silently unmounted: `smoke --expect ready` passes, `smoke --expect ready-ui` fails |
| 10 | scenario 8 plus `COLLAB_SNAPSHOTS_ENABLED=true` | `smoke --expect ready-ui --snapshots on` passes; the same smoke expecting snapshots off fails, and so does one expecting the inbox on; the seven tables in the collab database, none in audit |
| 11 | the snapshot flag back to `"false"` over the database of scenario 10 | `smoke --expect ready-ui` passes (the publication page is gone); the seven tables stay |
| 12 | scenario 10 plus `COLLAB_INBOX_ENABLED=true`, over the database of scenario 11 | `smoke --expect ready-ui --snapshots on --inbox on` passes, the same smoke expecting the inbox off fails; the eight tables in the collab database, none in audit |
| 13 | the inbox flag back to `"false"`, snapshots still on | `smoke --expect ready-ui --snapshots on` passes (the reply page is gone); the eight tables stay |
| 14 | inbox flag `"true"`, snapshot flag `"false"`, over an emptied collab database | `smoke --expect ready-ui` passes: the inbox is not mounted without snapshots; exactly the five M1 tables and `collab_requests` are created in the collab database (table creation follows the flag, not the mount), none in audit |

Scenarios 10 and 11 need a release that contains published snapshots, 12 to 14
one that contains the question inbox wiring (the application reads
`COLLAB_INBOX_ENABLED`; inbox code without the wiring is not enough), and each
is red against a tag without. `--without-inbox` skips 12 to 14, and
`--without-snapshots` skips 10 to 14, for rehearsing such a tag only: the last
line then says what was not run. A run that skipped 10 and 11 does not count for
stage 8, and one that skipped 12 to 14 does not count for stage 9. The
rehearsal mints no token, signs nobody in, publishes nothing and asks nothing,
so it does not exercise the snapshot or inbox tools, a publication, a question,
a reply or the purge of stored content.

Run on 2026-12-04 with every scenario, against an image built from the unmerged
mctl-api inbox wiring (pull request mctlhq/mctl-api#1280, commit `d1c71c8`): all
checks green. That is not a run
against a release tag, which stages 8 and 9 still require.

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
| 8 | Published snapshots on (`COLLAB_SNAPSHOTS_ENABLED`) | gitops (flag PR) | explicit GO |
| 9 | Question inbox on (`COLLAB_INBOX_ENABLED`) | gitops (flag PR) | explicit GO of its own |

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
   expect 403 `collab_audience_refused`. The tool list can be checked by name
   with `scripts/smoke-agent-connect.sh --expect ready --base <port-forward>
   --token-file <file>` (see stage 8 for how to handle the file).

Abort and roll back on any red proof.

Rollback: `COLLAB_ENABLED: "false"` and a `ROLLOUT_MARKER` bump. The whole host
answers 503 again, the pages unmount and access checks fail closed. The
`collab_*` tables stay and are inert. Once stage 8 has run this also stops the
purge of snapshot content: follow "Stored content" under stage 8, and after
stage 9 also "Stored requests" under stage 9. Tokens already minted stay verifiable but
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

Rollback: `COLLAB_UI_ENABLED: "false"` (pages unmount, 404). After stage 8 this
unmounts published snapshots too, since they need the pages, and after stage 9
the question inbox, since it needs snapshots.

### Stage 7: pilot

Outside this plan: a named user, and a record of every prompt, time and outcome
in mctl-api `docs/collaboration-pilot-record.md`.

### Stage 8: published snapshots

A project owner stages selected documents, publishes them on a trusted page, and
the named members read that version (mctl-api#1231). Stored content is new here:
the two snapshot tables hold document text in `mctl_collab` until it is deleted.

**Checked against the source.** What this runbook says
`COLLAB_SNAPSHOTS_ENABLED` does (the two tables, the mount rule, the log lines,
the hourly purge) was checked on 2026-12-04 against mctl-api `main` at the merge
of the snapshot wiring (mctlhq/mctl-api#1277, `e1dc1d8`). It is not yet an
observation of a deployed release. The inbox wiring (pull request
mctlhq/mctl-api#1280) changes how stored content is read and purged; what this
stage marks "with mctl-api#1280" was read at its commit `d1c71c8`, which was not
merged then, and is **not** in `e1dc1d8` or in a release without that change. The
log messages are:

| Message | Meaning |
|---|---|
| `collab snapshots mounted` | the tools, routes and publication page are served |
| `collab snapshots not mounted`, with `reason` | the flag is on and has no effect on the surface |
| `collaboration store init failed; connect not ready` | the store is unavailable, a failed snapshot schema change included |
| `connect: not ready; connect.mctl.ai answers 503`, with `reason` | the whole Connect host is down |
| `collab snapshot purge deleted content` | a purge run removed stored content |
| `collab snapshot purge failed` | a purge run did not finish; the next run retries. With mctl-api#1280 also: the run found or deleted a row that contradicts its record (see "Stored rows that contradict their record"); a retry alone does not clear a row that is kept |
| `collab request purge failed` | with mctl-api#1280, on a database that has the inbox table: the same for inbox requests, also while the inbox flag is off |

Prerequisites, all of them:

- the stage 6 proofs are green, including the ones by hand at the decide pages;
- the live-client proof of M1 is done on the public host: a real client login,
  exactly the eleven Connect tools, and the refusals of stage 4 proof 5;
- the running image is a release that contains published snapshots **and their
  wiring**, bumped through the normal release flow with its own approval. In the
  mctl-api source of that tag the application reads `COLLAB_SNAPSHOTS_ENABLED`
  and runs a loop that calls `PurgeSnapshotContent`
  (`git grep -n -E 'COLLAB_SNAPSHOTS_ENABLED|PurgeSnapshotContent' <tag> -- cmd`
  shows both). A release with the store and the tools but without the loop
  purges nothing, and the rehearsal does not exercise the purge;
- the rehearsal passed for that exact tag, with scenarios 10 and 11 run (not
  `--without-snapshots`; `--without-inbox` is for a tag without the inbox
  wiring, one whose application does not read `COLLAB_INBOX_ENABLED`, even if
  it already contains inbox code);
- an owner GO for this activation. It does not follow from any earlier GO, and
  it authorizes no pilot.

Change, in a PR of its own: `COLLAB_SNAPSHOTS_ENABLED: "true"` and a
`ROLLOUT_MARKER` bump. Snapshots are mounted only if the flag is exactly `true`,
Connect is ready and the decide pages are configured; otherwise the application
logs why (`collab snapshots not mounted`) and does not serve them. M1 keeps
working only while Connect itself is ready: if it is not, the whole Connect host
answers 503 `connect_unavailable`, and a failed schema change of the snapshot
tables fails the whole collaboration store. The two tables are created when the
store is built with the flag on.

Proof, in this order:

1. Both pods ready. The log of each pod holds `collab snapshots mounted` and
   none of `collab snapshots not mounted`,
   `collaboration store init failed; connect not ready`,
   `collab snapshot purge failed`, `collab request purge failed` or
   `collab inbox schema failed`. Read the log of each pod by name, from its
   start: a read that fails, covers one pod only or does not reach back to
   start-up shows nothing and is not green.
2. `\dt` on `mctl_collab` lists exactly the seven tables named under
   "Rehearsal"; `\dt` on the audit database lists none.
3. `scripts/smoke-agent-connect.sh --expect ready-ui --snapshots on --public`.
4. Authenticated `tools/list` shows 17 tools: the same command with
   `--token-file <file>`, where the file holds one Connect access token from a
   real client login. Create the file outside any repository with mode 0600
   (`umask 077`), never print the token or put it on a command line, and delete
   the file afterwards. The script compares the names, not only the count.
5. One synthetic publication, with the owner at the screen. Use text written for
   this proof, containing a unique marker string, and no real document.
   - In a project with one accepted second member who holds a live
     `agent.context.query` grant, the owner's client stages that one document
     with that member as the audience (`mctl_stage_collab_snapshot`). Nothing is
     readable by the member yet.
   - The owner opens the returned `decide_url`, signs in afresh, checks that the
     page shows the exact text, the audience and the retention, and publishes.
   - The member lists, searches and reads it. The text and `content_sha256`
     match what was staged (`shasum -a 256` of the same bytes).
   - Before the unshare, this count on `mctl_collab` for the proof project is 1
     (so that a later 0 is not a wrong id):

     ```sql
     select count(*)
     from collab_snapshot_documents d
     join collab_snapshots s on s.id = d.snapshot_id
     where s.project_id = '<proof project id, cprj_...>';
     ```

   - The owner calls `mctl_unshare_collab_snapshot`. The member's next read is
     refused, and the same count is 0. Other projects may hold content of their
     own, so the count over the whole table proves nothing.
   - The marker string appears in no mctl-api log line and no audit record. An
     absence counts only if the same read is shown to see the proof:
     - audit database, for the time since just before the stage: among the rows
       that name the `csn_` id, each of `collab.snapshot.stage`,
       `collab.page.publication.publish`, `collab.snapshot.read` and
       `collab.snapshot.unshare` has at least one succeeded row. Other rows are
       expected beside them (the page sign-in, search and list, and a denied
       read after the unshare). Then no row of that window contains the marker:

       ```sql
       select operation, status, count(*)
       from audit_events a
       where timestamp >= '<just before the stage, UTC>'
         and row_to_json(a)::text like '%<csn_ id>%'
       group by operation, status
       order by operation, status;

       select count(*)
       from audit_events a
       where timestamp >= '<just before the stage, UTC>'
         and row_to_json(a)::text like '%<marker>%';
       ```

     - logs: read each pod by name, for both pods, from the same time, with no
       restart since. Together the two reads hold the `audit` lines of those
       four operations (the log lines carry the operation, not the id), and
       neither contains the marker.

     A failed or empty read, a missing pod or a missing control line is a red
     proof, not a clean one.

Abort and roll back on any red proof. If anything has been staged by then, **the
owner unshares first** (`mctl_unshare_collab_snapshot` on the proof project; it
also discards stages) and sees the project count above at 0, and only then is
the flag turned off: with the flag off the unshare tool is gone and the
synthetic content would stay until it expires. If the unshare fails or the count
stays above 0, turn the flag off and archive the proof project (see "Archiving a
project"; there is no supported way to get its token yet). A count that is still
above 0 after the next purge run, or a project that could not be archived,
leaves the manual delete under "Stored content", with the owner's approval. A
purge failure that names a contradiction is also an abort: turning a flag off
neither repairs nor deletes the row.

Rollback: `COLLAB_SNAPSHOTS_ENABLED: "false"` and a `ROLLOUT_MARKER` bump (after
stage 9, `COLLAB_INBOX_ENABLED: "false"` in the same change: the inbox is not
mounted without snapshots anyway, see stage 9 for its stored requests). The
six tools, the snapshot routes and the publication page vanish
(`scripts/smoke-agent-connect.sh --expect ready-ui --public`, and `--token-file`
shows the eleven). M1 keeps working. Content already delivered to a member or a
client cannot be recalled.

#### Stored rows that contradict their record

This applies with mctl-api#1280 (read at `d1c71c8`, not merged then). A release
with published snapshots but without it, `main` at `e1dc1d8` included, has none
of these checks, ceilings or messages: it purges by the times stored on the row.
`git grep -n 'contradicts its record' <tag> -- internal/collab` shows nothing on
such a tag.

The application holds the stored times and state of snapshots and requests, the
invitation an audience entry names and the archive mark of a project to other
stored facts, mostly the project events. A call that meets a contradiction
answers 409 `collab_digest_mismatch` and releases, voids and deletes nothing;
one such snapshot fails a whole snapshot list it would be part of. Both purges
keep the content of such a row, past its retention, and fail their run. The
text is in the `error` field of `collab snapshot purge failed` or
`collab request purge failed`:

| Error text | Meaning |
|---|---|
| `snapshot <id> contradicts its record and keeps its content` | due by its stored times, not deleted |
| `<n> requests contradict their record and keep their content` | the same for requests |
| `project <id> is stored as archived without having been archived` | there is no `project_archived` event: nothing is deleted for the archive; what is due by its own expiry still goes |
| `project is archived at the revision of an open request` | the same kind of damage as a mounted inbox meets it on an open or completed request |
| `snapshot <id> contradicted its record past any retention; its content was deleted` | the ceiling was reached |
| `<n> requests contradicted their record past any retention; their content was deleted` | the ceiling was reached |
| `snapshot <id> is older than any retention by its history but not by its record, and keeps its content` | the row agrees with itself and only its staging event is older: not deleted early, reported on every run |

The ceiling is 31 days for snapshot documents, counted from the
`snapshot_staged` event, and 33 days for request content, counted from the
`request_asked` event. Past it the content of a row that contradicts its record,
or of an ended snapshot that still has documents, is deleted, and that run both
logs the deletion and fails. Without the event
the age is taken from the latest time on the row, so the ceiling does not bound
a row whose event is missing and whose times were moved forward. A row moved
forward is also not found due, and nothing reports it before the ceiling. Some
rewrites are not detected at all (mctl-api `docs/collaboration.md`).

A failure of this kind is not one the next run clears. Do not wait for the
ceiling. Unsharing, refusing and cancelling still work on such a row: the owner
unshares the project while snapshots are mounted (this ends its snapshots and
the open and completed requests pinned to the publication; discarding a stage may
not work, because its page has to read the stage first) or archives it. Content
that neither removes, such as content on a request in a state that should hold
none, goes with an archive, at the ceiling, or by hand with the owner's approval
(the manual delete under "Stored content"). That delete removes content and does
not repair a damaged row, which can go on answering `collab_digest_mismatch`.

#### Stored content

Turning the flag off deletes nothing by itself. What happens next depends on
what is still running:

"Image with the feature" below means a release that has the wiring, the purge
loop included (the stage 8 prerequisite). Any other release counts as one
without the feature.

| State after the change | Readable | Purge of stored content |
|---|---|---|
| snapshot flag off, `COLLAB_ENABLED: "true"`, image with the feature | no | continues, hourly: documents of expired stages (24h after staging), of publications past retention (at most 30 days) and of archived projects; with mctl-api#1280, rows that contradict their record are the exception below |
| `COLLAB_UI_ENABLED` off, otherwise unchanged | no (snapshots need the pages) | continues |
| `COLLAB_ENABLED` not `"true"` | no | **none** |
| image reverted to a release without the feature | no | **none**; the tables stay, unused |

While the snapshot flag is off, the unshare tool and route are gone with the
rest. An owner who needs content deleted before it expires archives the project
(see "Archiving a project"; it needs `COLLAB_ENABLED: "true"`). Archiving ends
the whole project, not only its snapshots; the documents go on the next purge
run. The call has a script, but there is no supported way yet to get the token
it needs. Wherever this runbook says to archive, do not count on it before that
is settled: the manual delete below is the fallback.

If `COLLAB_ENABLED` is turned off or the image is downgraded, one of these two
is **required**:

- restore a configuration that purges (`COLLAB_ENABLED: "true"` on a release
  with the feature; the snapshot flag may stay off) before the earliest content
  falls due. Read the deadline first, on `mctl_collab` (metadata only; content
  of an archived project is due from the moment it was archived, if the archive
  has its event (see above), content of an ended row from its end). The query takes the earlier of what the row says and
  the 31 day ceiling from its staging event, so that a row with moved times does
  not push the answer out. An `earliest_due` in the past means content is
  overdue now, and `-infinity` that no due time can be read, which counts as
  overdue:

  ```sql
  select s.state, p.archived_at is not null as archived, count(*),
         min(coalesce(least(
               case
                 when p.archived_at is not null then p.archived_at
                 when s.ended_at is not null then s.ended_at
                 when s.state = 'staged' then s.stage_expires_at
                 else s.retain_until
               end,
               (select min(e.created_at) from collab_events e
                 where e.project_id = s.project_id and e.kind = 'snapshot_staged'
                   and e.detail->>'snapshot_id' = s.id) + interval '31 days'
             ), '-infinity')) as earliest_due
  from collab_snapshots s
  join collab_projects p on p.id = s.project_id
  where exists (select 1 from collab_snapshot_documents d where d.snapshot_id = s.id)
  group by s.state, p.archived_at is not null
  order by earliest_due;
  ```

- or, with the owner's explicit approval, delete the content by hand. This
  removes the documents of every snapshot (text, paths, section and revision
  labels) and ends the open rows, in one transaction. On a database that has the
  inbox table the same transaction also ends, as `authority_lost`, every inbox
  request that is open or completed, and deletes the question, draft and reply of
  every request in any state. Content on a request in another state is damage; its
  state is kept. Every request is pinned to a publication by construction
  (`collab_requests.snapshot_id`, `snapshot_version` and `manifest_digest` are
  `NOT NULL`, and an ask pins the current publication), so no filter on the
  publication is needed. It writes no
  collaboration event, so record who approved it and when.

  Run it only after **every** mctl-api pod runs a configuration that does not
  serve snapshots (a flag off, or the reverted image): the rollout is complete
  and no pod of the previous configuration is left, also none kept by a stalled
  rollout. The delete takes no project lock, so a pod that still serves can
  commit a new stage or publication after it, and nothing would purge that.

  ```sql
  begin;
  delete from collab_snapshot_documents;
  update collab_snapshots
     set state = case state when 'published' then 'unshared' else 'discarded' end,
         ended_at = now()
   where state in ('staged', 'published') and ended_at is null;
  do $$
  begin
    if to_regclass('collab_requests') is not null then
      update collab_requests
         set state = 'authority_lost', ended_at = now(), lease_expires_at = null,
             claim_key = null, question = null, reply_outcome = null,
             reply_text = null, reply_citations = null, reply_digest = null
       where state in ('pending', 'claimed', 'running', 'awaiting_approval', 'completed');
      update collab_requests
         set question = null, reply_outcome = null, reply_text = null,
             reply_citations = null, reply_digest = null
       where question is not null or reply_outcome is not null or reply_text is not null
          or reply_citations is not null or reply_digest is not null;
    end if;
  end $$;
  commit;
  ```

  Then check again. Both counts of the first statement must be 0:

  ```sql
  select (select count(*) from collab_snapshot_documents) as documents,
         (select count(*) from collab_snapshots
           where state in ('staged', 'published') and ended_at is null) as open_rows;
  ```

  The second statement checks the inbox requests, on a database with or without
  their table. It must print one of its two notices: `collab_requests: absent`
  (the database never had the inbox) or `collab_requests: 0 open, completed or
  holding content`. It raises an error while any request is open or completed, or
  holds a question, a draft or a reply in any state. An error, or no notice, is
  not green.

  ```sql
  do $$
  declare n bigint;
  begin
    if to_regclass('collab_requests') is null then
      raise notice 'collab_requests: absent';
      return;
    end if;
    select count(*) into n
    from collab_requests
    where state in ('pending', 'claimed', 'running', 'awaiting_approval', 'completed')
       or question is not null or reply_outcome is not null or reply_text is not null
       or reply_citations is not null or reply_digest is not null;
    if n > 0 then
      raise exception 'collab_requests: % open, completed or holding content', n;
    end if;
    raise notice 'collab_requests: 0 open, completed or holding content';
  end $$;
  ```

Neither the purge nor this delete rewrites database backups taken earlier. After
stage 9 the first of the two options above must also satisfy "Stored requests"
under stage 9: a release with snapshots but without the inbox deletes no request
content by time.

### Stage 9: question inbox

A member who holds both grants asks the project owner one question about the
current publication; the owner's client claims it and stages a reply with
citations; the owner approves that exact text on a trusted page; only then can
the member read it (mctl-api#1232). The server runs nothing for the owner: no
push, no automatic claim, no automatic reply. Stored content is new again:
`collab_requests` holds the question, the draft and the reply in `mctl_collab`
until they are deleted.

**Checked against unmerged source.** What this stage says
`COLLAB_INBOX_ENABLED` does (the mount rule, what is mounted, the table being
created, the log lines, the purge of request content in the hourly loop, an inbox
that is off refusing the ask grant) was checked on 2026-12-04 against commit
`d1c71c8` of the mctl-api inbox wiring change (pull request
mctlhq/mctl-api#1280, for mctlhq/mctl-api#1232), which was
not merged then, and the rehearsal ran against an image built from it. Check this
stage again against the merged change. It is not an observation of a release or
of a deployment. The log messages of that source, beside those of stage 8, are:

| Message | Meaning |
|---|---|
| `collab inbox mounted` | the eight tools, the inbox routes and the reply page are served, and `agent.question.ask` is allowed |
| `collab inbox not mounted`, with `reason` | the flag is on and has no effect on the surface |
| `collab inbox schema failed`, with `error` | the inbox schema step failed after its retries; Connect and snapshots are still served, and `collab inbox not mounted` is logged as well |
| `collab request purge deleted content` | a purge run removed request content |
| `collab request purge failed` | a purge run did not finish; the next run retries. It also reports rows that contradict their record, which a retry alone does not clear (stage 8, "Stored rows that contradict their record") |

Prerequisites, all of them:

- the stage 8 proofs are green and the snapshot flag is on;
- the running image is a release that contains the question inbox **and its
  wiring**, bumped through the normal release flow with its own approval. In the
  mctl-api source of that tag the application reads `COLLAB_INBOX_ENABLED`, sets
  a snapshot gate on the store and calls `PurgeRequestContent` in its purge loop
  (`git grep -n -E 'COLLAB_INBOX_ENABLED|SnapshotGate|PurgeRequestContent' <tag> -- cmd ':(exclude)*_test.go'`
  shows all three). Without the gate every question fails; without the purge call
  no request content is deleted by time, and the rehearsal exercises neither;
- the rehearsal passed for that exact tag with every scenario run (neither
  `--without-inbox` nor `--without-snapshots`);
- an owner GO of its own for this activation. It does not follow from the
  stage 8 GO or any earlier one, and it authorizes no pilot: M4-C is a later,
  separate GO.

Change, in a PR of its own: `COLLAB_INBOX_ENABLED: "true"` and a
`ROLLOUT_MARKER` bump. The inbox is mounted only if its flag is exactly `true`
**and** published snapshots are mounted; otherwise the application logs why
(`collab inbox not mounted`) and serves without it. The table is created when the
store is built with the flag on, mounted or not. Its schema step runs after, and
apart from, that of Connect and the snapshots, and is retried within the start
budget. If it still fails, that pod logs `collab inbox schema failed`, serves
Connect and snapshots, leaves the inbox unmounted and tries again only at its
next start, so one pod can serve the inbox while the other does not. Its request
purge then deletes by age and archive only. If a `collab_requests` table exists
that cannot be read, that purge fails, and so does every end of a published
snapshot on that pod (publishing over it, unsharing, its purge). While
pods of both configurations serve during the rollout, an old one does not know
the inbox and refuses the `agent.question.ask` operation; that voids nothing.
Start the proof when the rollout is complete.

Proof, in this order:

1. Both pods ready. The log of each pod holds `collab snapshots mounted` and
   `collab inbox mounted`, and none of `collab snapshots not mounted`,
   `collab inbox not mounted`, `collab inbox schema failed`,
   `collaboration store init failed; connect not ready`,
   `collab snapshot purge failed` or `collab request purge failed`. Read the log
   of each pod by name, from its start, as in stage 8.
2. `\dt` on `mctl_collab` lists exactly the eight tables named under
   "Rehearsal"; `\dt` on the audit database lists none.
3. `scripts/smoke-agent-connect.sh --expect ready-ui --snapshots on --inbox on --public`.
4. Authenticated `tools/list` shows 25 tools: the same command with
   `--token-file <file>`, with the file handled as in stage 8 proof 4. The script
   compares the names, not only the count.
5. One synthetic question and approved reply, with the owner at the screen. Use
   text written for this proof only, with one unique marker string in the
   document, one in the question and one in the reply.
   - In a project with one accepted second member, the owner publishes one
     synthetic document with that member in the audience (as in stage 8 proof 5).
     The member holds a live `agent.context.query` grant and a live
     `agent.question.ask` grant; each is confirmed on its grant page, which says
     what the operation allows.
   - The member's client asks (`mctl_ask_collab_question`). The request is
     `pending`.
   - The owner's client lists the inbox (`mctl_list_collab_inbox`: the request,
     without the question), claims it (`mctl_claim_collab_request`, which
     returns the question), starts it (`mctl_start_collab_request`), reads the
     cited source (`mctl_read_collab_source`) and stages an `answered` reply with
     that citation (`mctl_stage_collab_reply`). The member's
     `mctl_get_collab_request` shows `awaiting_approval` and no reply.
   - The owner opens the returned `decide_url`, signs in afresh, checks that the
     page shows the sender, the exact question, the exact reply and the cited
     source, and approves.
   - The member's `mctl_get_collab_request` shows `completed`, exactly that text
     and citation, and the attestation `owner_approved_text`.
   - This count on `mctl_collab` for the proof project is 1:

     ```sql
     select count(*)
     from collab_requests
     where project_id = '<proof project id, cprj_...>'
       and (question is not null or reply_outcome is not null or reply_text is not null
            or reply_citations is not null or reply_digest is not null);
     ```

   - The owner calls `mctl_unshare_collab_snapshot`. The member's status read now
     shows `authority_lost` with neither question nor reply, the same count is 0
     and so is the document count of stage 8 proof 5.
   - None of the three markers appears in an mctl-api log line or an audit
     record, with the positive controls of stage 8 proof 5:
     - audit database, from just before the publication was staged: among the rows
       that name the `creq_` id, each of `collab.request.ask`,
       `collab.request.inbox`, `collab.request.claim`, `collab.request.start`,
       `collab.reply.stage`, `collab.page.reply.approve` and
       `collab.request.status` has at least one succeeded row (other rows, such
       as the page sign-in, are expected beside them). Then no row of that window
       contains any marker (the two queries of stage 8 proof 5, with the `creq_`
       id and each marker);
     - logs: both pods by name, from the same time, with no restart since.
       Together the reads hold the `audit` lines of those operations, and none
       contains a marker.

     A failed or empty read, a missing pod or a missing control line is a red
     proof, not a clean one.

Abort and roll back on any red proof. If anything has been staged, published or
asked by then, or that cannot be ruled out (a call whose outcome is unknown
counts as done), **the owner unshares the proof project first** (that discards
stages, ends the publication and every request pinned to it, and deletes their
content) and sees both counts at 0, the request count of proof 5 and the
document count of stage 8 proof 5, even if no request exists. Only then are the
flags changed. If the unshare fails or a count stays above 0 or cannot be read,
turn the inbox flag off and archive the proof project (see "Archiving a
project"; where that is not possible, the manual delete under "Stored content",
stage 8, with the owner's approval). Where the unshare failed because the inbox
table cannot be read, the purge of the archived project fails for the same
reason: that leaves the manual delete under "Stored content", stage
8, with the owner's approval, or repairing the table first.

A draft can still be rejected on a reply page that is already open when the
snapshot can no longer be read, or when the page changed around the same draft
(a renamed project, a changed record). It deletes the draft that was shown and no
other; a newer draft is kept. A page opened after the damage does not offer it.

Rollback: `COLLAB_INBOX_ENABLED: "false"` and a `ROLLOUT_MARKER` bump. The eight
tools, the inbox routes and the reply page vanish
(`scripts/smoke-agent-connect.sh --expect ready-ui --snapshots on --public`, and
`--token-file` shows the 17). Snapshots and M1 keep working. An
`agent.question.ask` grant can no longer be requested, confirmed or used; it can
still be revoked. The flag voids no request: turned on again, one that has not
expired and still has its authority is served again. A reply already delivered
cannot be recalled.

#### Stored requests

Turning a flag off deletes nothing by itself. "Image with the inbox" below means
a release that has the wiring, the call of `PurgeRequestContent` in the purge
loop included (the stage 9 prerequisite). The purge runs only where the
collaboration store was built: while a pod logs
`collaboration store init failed; connect not ready`, it purges nothing.

| State after the change | Readable | Deletion of request content |
|---|---|---|
| inbox flag off, or snapshots or pages off, `COLLAB_ENABLED: "true"`, image with the inbox | no | continues, hourly: 30 days after a request ended (after its deadline if it never did), unless the row contradicts its record, which keeps its content until the 33 day ceiling; and every request of an archived project that has its `project_archived` event |
| `COLLAB_ENABLED` not `"true"` | no | **none** |
| image reverted to a release without the inbox | no | **none by time or by archive**; the table stays |

While the inbox is mounted the same purge also ends every request whose authority
is definitively gone, those of an archived project included, and deletes in an
archived project the content still on refused, cancelled and already lost
requests. Rows that contradict their record are handled as under "Stored rows
that contradict their record", stage 8.

While the inbox is not mounted the purge checks no authority: a revoked grant or
a removed member deletes nothing early. The end of the pinned publication still
ends the request and deletes its content, on an image whose store knows the
inbox: at the latest when the publication passes retention (at most 30 days; a
publication that contradicts its record, at the 31 day ceiling) and
the purge ends it, and earlier through a new publication or an unshare while
snapshots are still mounted. Do not count on this on a reverted image.

An owner who needs content deleted at once, with the inbox off, unshares the
project while snapshots are on, or archives it (see "Archiving a project" and
what it lacks today; the content goes on the next purge run).

If `COLLAB_ENABLED` is turned off or the image is reverted to a release without
the inbox, one of these two is **required**:

- restore a configuration that purges (`COLLAB_ENABLED: "true"` on an image with
  the inbox; both feature flags may stay off) before the earliest content falls
  due. Read the deadline first, on `mctl_collab` (metadata only). The query takes
  the earlier of what the row says and the 33 day ceiling from the event of the
  ask. An `earliest_due` in the past means content is overdue now, and
  `-infinity` that no due time can be read, which counts as overdue:

  ```sql
  select r.state, p.archived_at is not null as archived, count(*),
         min(coalesce(least(
               case
                 when p.archived_at is not null then p.archived_at
                 when r.state in ('refused', 'cancelled', 'authority_lost') then r.ended_at
                 else coalesce(r.ended_at, r.deadline) + interval '30 days'
               end,
               (select min(e.created_at) from collab_events e
                 where e.project_id = r.project_id and e.kind = 'request_asked'
                   and e.detail->>'request_id' = r.id) + interval '33 days'
             ), '-infinity')) as earliest_due
  from collab_requests r
  join collab_projects p on p.id = r.project_id
  where r.question is not null or r.reply_outcome is not null or r.reply_text is not null
     or r.reply_citations is not null or r.reply_digest is not null
  group by r.state, p.archived_at is not null
  order by earliest_due;
  ```

- or, with the owner's explicit approval, delete the content by hand, with the
  statements under "Stored content", stage 8:
  - if the snapshot content goes too, run that manual delete and both of its
    checks. It already ends the requests and deletes their content; nothing more
    is needed here;
  - if the snapshots stay (for example on a release that has snapshots but not
    the inbox), run only the `do $$ ... end $$;` statement inside that delete, as
    a transaction of its own, and then the second check (the one on
    `collab_requests`). Do not run the rest of that block: it deletes every
    snapshot document.

  The statement writes no collaboration event, so record who approved it and
  when. It takes no project lock: run it only after **every** mctl-api pod runs a
  configuration that does not serve the inbox and no pod of the previous
  configuration is left.

Neither the purge nor this delete rewrites database backups taken earlier.

## Archiving a project

Only the project owner can archive, and **archiving cannot be undone**. It ends
the whole project; the next purge run deletes its stored content (see "Stored
content" and "Stored requests"). It needs Connect ready (`COLLAB_ENABLED:
"true"`). No MCP tool and no page archives. The only call is
`PATCH /api/v1/collab/projects/{id}` with `{"archived":true}` on the Connect
host, and `scripts/archive-collab-project.sh` makes it:

```
scripts/archive-collab-project.sh <cprj_...> --token-file <file> \
  --public --confirm-irreversible
```

`--base http://127.0.0.1:<port>` instead of `--public` goes through a
port-forward. The token file is handled as in stage 8 proof 4. The script reads
the project first, sends the request only if that read shows it not archived,
and reads it back.

| Exit | Last line starts with | Meaning |
|---|---|---|
| 0 | `ARCHIVED:` | the request answered 200 with `archived_at` and the read back shows it |
| 4 | `ALREADY ARCHIVED:` | a read shows it archived; this run got no success answer of its own |
| 1 | `REFUSED:` | mctl-api refused (401, 403, 404 project not found, 400): this run archived nothing |
| 2 | (usage message) | nothing was sent |
| 3 | `UNKNOWN:` | no answer, a 5xx, a rate limit, an unreadable answer, or a success the read back does not confirm. It is neither archived nor not archived. Run it again: it reads first |

Only exit 0 or 4 lets a rollback step count the project as archived.

**The token is the missing part.** The file must hold a Connect access token
(audience exactly `https://connect.mctl.ai/mcp`) of the owner as a person; a
default-audience token is refused with 403 `collab_audience_refused`. **No
supported way to put such a token into a file exists today:**

- the MCP clients (Claude Code, Codex) sign in to Connect and keep the token to
  themselves; taking it out of a client's credential store is not a supported
  path and this runbook does not describe it;
- `mctl auth login` (`cli/mctl`) asks for no resource, so its token has the
  default audience, and the Connect host serves no authorization server metadata
  to point it at;
- mctl-api `docs/collaboration.md` records the same: how a person obtains such a
  token outside their MCP client is not defined.

So the script is ready, but **the archive path is not yet usable by an owner
during an abort or a rollback**. Closing that takes a login helper that requests
the Connect resource and writes the token to a 0600 file (or another way to
archive), with its own review. Until then, plan every abort on the unshare and
the manual delete. The same gap applies to the proofs above that take
`--token-file`.

Rehearsed on 2026-12-04, locally only: the script against the Connect router,
the authentication middleware and the collaboration store of mctl-api `b7e68c6`
on a throwaway Postgres, with synthetic people and tokens signed by the test
itself (no login). The owner's run archived the project and wrote
`project_archived`; a second run reported it already archived; a member who is
not the owner, a stranger, an absent id, a default-audience token and a garbage
token were refused with nothing archived; a stopped server was `UNKNOWN`. It has
not been run against production, the purge that follows was not part of that
run, and no token from a real sign-in was used.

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

1. Flags to `"false"` (`COLLAB_INBOX_ENABLED` first, then
   `COLLAB_SNAPSHOTS_ENABLED`, then UI, then `COLLAB_ENABLED`), with a
   `ROLLOUT_MARKER` bump. To withdraw the inbox alone, stop after the first; to
   withdraw snapshots and the inbox, after the second. After stage 8, turning off
   `COLLAB_ENABLED` stops the purge of stored content: see "Stored content"
   under stage 8 and, after stage 9, "Stored requests" under stage 9.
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
