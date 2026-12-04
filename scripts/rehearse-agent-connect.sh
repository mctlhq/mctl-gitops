#!/usr/bin/env bash
# Rehearse the Agent Connect activation on a throwaway stack, with the REAL
# mctl-api image and no cluster (mctlhq/.github#453,
# docs/runbooks/agent-connect-dark-release.md, "Rehearsal").
#
# The Connect host is a constant in mctl-api (auth.ConnectHost), so a cluster
# preprod cannot be given another name; what CAN be proven without touching
# production is the behaviour of the binary behind the fixed Host header and
# against two separate databases, which is how production will run.
#
# Stack: one disposable Postgres on a private Docker network with TWO databases
# and TWO roles, mirroring production:
#
#   audit_rehearsal         owned by audit_user   (stands for the mctl-api audit DB)
#   mctl_collab_rehearsal   owned by collab_user  (stands for mctl_collab)
#
# Scenarios (each asserts, and the first failure of a scenario does not stop the
# others, so one run reports every red):
#
#   1 dark          COLLAB_ENABLED=false, valid DSN   smoke --expect dark; no collab_*
#                   table in either database.
#   2 ready         COLLAB_ENABLED=true, valid DSN    smoke --expect ready; exactly
#                   the five M1 collab_* tables, by name, in the collab database
#                   and NONE in audit.
#   3 invalid DSN   COLLAB_DB_URL set but unparsable  boot refused; no collab_* table
#                   in audit (the mctl-api#1252 regression).
#   4 unset DSN     COLLAB_ENABLED=true, no DSN       boot refused; none in audit.
#   5 audit DSN     COLLAB_DB_URL = the audit DB      boot refused; none in audit.
#   6 missing       COLLAB_DB_URL carrying the unexpanded $(COLLAB_DB_USER) and
#     secret        $(COLLAB_DB_PASSWORD), which is what a pod gets when the Secret
#                   has not synced: not ready (503 on /readyz, 503 on the Connect
#                   host), and no collab_* table anywhere.
#   7 detector      smoke --expect dark and smoke --expect ready-ui must FAIL
#                   against the ready instance (pages off).
#   8 pages         COLLAB_UI_ENABLED=true with the client credentials and a
#                   sign-in provider: smoke --expect ready-ui passes, and
#                   smoke --expect ready, --expect dark and --expect ready-ui
#                   --snapshots on FAIL against it. The M1 table set only.
#   9 pages, no     COLLAB_UI_ENABLED=true but no COLLAB_UI_CLIENT_ID/SECRET,
#     credentials   which is what a pod gets when the Secret has not been
#                   written yet: the pod starts, Connect is ready, the pages are
#                   silently unmounted. smoke --expect ready passes and
#                   smoke --expect ready-ui FAILS: that is how stage 6 notices.
#  10 snapshots     scenario 8 plus COLLAB_SNAPSHOTS_ENABLED=true (mctl-api#1231):
#                   smoke --expect ready-ui --snapshots on passes, the same
#                   without --snapshots on FAILS, and the collab database holds
#                   exactly the seven snapshot tables, NONE in audit.
#  11 rollback      the flag back to "false" over the database of scenario 10:
#                   the publication page is gone (smoke --expect ready-ui) and
#                   the seven tables stay.
#  12 inbox         scenario 10 plus COLLAB_INBOX_ENABLED=true (mctl-api#1232),
#                   over the database of scenario 11, as production would turn
#                   it on: smoke --expect ready-ui --snapshots on --inbox on
#                   passes, the same without --inbox on FAILS, and the collab
#                   database holds exactly the eight tables, NONE in audit.
#  13 inbox         the inbox flag back to "false", snapshots still on: the
#     rollback      reply page is gone (smoke --expect ready-ui --snapshots on)
#                   and the eight tables stay.
#  14 inbox without the inbox flag "true" with the snapshot flag "false", over
#     snapshots     an emptied collab database: the inbox is not mounted without
#                   snapshots, so neither page is there (smoke --expect
#                   ready-ui), and the store creates exactly the five M1 tables
#                   and collab_requests, because table creation follows the
#                   flag, not the mount. NONE in audit.
#
# The snapshot flag is "true" only in scenarios 10, 12 and 13, the inbox flag
# only in 12 and 14; every other scenario runs with them "false". Scenarios 10
# and 11 need an image that has published snapshots, 12-14 one that has the
# question inbox wiring (the application reads COLLAB_INBOX_ENABLED; inbox code
# without the wiring is not enough), and each is red against one without.
# --without-inbox skips 12-14, --without-snapshots skips 10-14, for rehearsing
# such a tag only; the last line then says what was not run, and such a
# rehearsal does not allow turning the skipped flag on.
#
# Scenarios 3-5 need an image that contains the mctl-api#1252 fix. The released
# 4.185.0 does NOT: it falls back to the audit database, so against it 3 and 4
# are RED, which is the point of the detector. Pass --image to test a build.
#
# Nothing here reads or writes a production credential, Vault, ZITADEL,
# Cloudflare or the cluster. Every password, the OAuth client, the JWT secret and
# the synthetic admin principal are generated for this run and die with the
# containers. The passwords are passed with `docker -e`, so they show in
# `docker inspect` of a throwaway container: acceptable for generated values,
# and they are never printed by this script.
#
# Usage: rehearse-agent-connect.sh [--image-tag TAG | --image REF]
#                                  [--without-inbox | --without-snapshots]
#   default: image.tag of admins-mctl-api in the bootstrap template, pulled from
#   ghcr.io/mctlhq/mctl-api. --image REF uses a local or other image as is
#   (no pull), for example one built from a branch.
# Requires: docker (the image is linux/amd64; Apple silicon runs it emulated),
#           curl, openssl, python3.
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TEMPLATE="$ROOT/platform-gitops/bootstrap/templates/mctl-platform/mctl-api.yaml"
REPO="ghcr.io/mctlhq/mctl-api"
TAG=""
IMAGE=""
SNAPSHOT_SCENARIOS=1
INBOX_SCENARIOS=1

while [ $# -gt 0 ]; do
  case "$1" in
    --without-snapshots) SNAPSHOT_SCENARIOS=0; shift ;;
    --without-inbox) INBOX_SCENARIOS=0; shift ;;
    --image-tag|--image)
      [ $# -ge 2 ] || { echo "$1 needs a value" >&2; exit 2; }
      if [ "$1" = "--image" ]; then IMAGE="$2"; else TAG="$2"; fi
      shift 2 ;;
    -h|--help) sed -n '2,/^set -uo/p' "$0" | sed '$d' | sed 's/^# \{0,1\}//'; exit 2 ;;
    *) echo "unknown argument: $1" >&2; exit 2 ;;
  esac
done
# The inbox is mounted only with snapshots, and 12-14 build on 10 and 11.
if [ "$SNAPSHOT_SCENARIOS" -eq 0 ]; then INBOX_SCENARIOS=0; fi
PULL=1
if [ -n "$IMAGE" ]; then
  PULL=0
else
  if [ -z "$TAG" ]; then
    TAG="$(python3 - "$TEMPLATE" <<'PY'
import re, sys
s = open(sys.argv[1]).read()
m = re.search(r'image:\n\s+repository: ghcr\.io/mctlhq/mctl-api\n\s+tag: "([^"]+)"', s)
print(m.group(1) if m else "")
PY
)"
  fi
  [ -n "$TAG" ] || { echo "could not read the image tag; pass --image-tag or --image" >&2; exit 2; }
  IMAGE="${REPO}:${TAG}"
fi

RUN="connect-rehearsal-$$"
NET="$RUN-net"
PG="$RUN-pg"
APPS=()
AUDIT_DB="audit_rehearsal"
COLLAB_DB="mctl_collab_rehearsal"
PGPASS="$(openssl rand -hex 12)"      # postgres superuser, used only for the checks
AUDIT_PASS="$(openssl rand -hex 12)"
COLLAB_PASS="$(openssl rand -hex 12)"
JWT="$(openssl rand -hex 24)"
# A syntactically valid synthetic principal id (prn_ + 26 Crockford chars).
ADMIN="prn_01ABCDEFGHJKMNPQRSTVWXYZ00"
FAILS=0
PORT=""

cleanup() {
  local a
  for a in "${APPS[@]:-}"; do [ -n "$a" ] && docker rm -f "$a" >/dev/null 2>&1; done
  docker rm -f -v "$PG" >/dev/null 2>&1
  docker network rm "$NET" >/dev/null 2>&1
}
trap cleanup EXIT

step() { printf '\n== %s\n' "$1"; }
ok() { printf 'ok    %s\n' "$1"; }
bad() { FAILS=$((FAILS + 1)); printf 'FAIL  %s\n' "$1"; }
die() { printf 'FAIL  %s\n' "$1" >&2; exit 1; }

# The collab_* tables by name, in byte order. A count would accept a missing
# table replaced by another one.
NO_TABLES="none"
M1_TABLES="collab_events collab_grants collab_invitations collab_memberships collab_projects"
SNAPSHOT_TABLES="collab_events collab_grants collab_invitations collab_memberships collab_projects collab_snapshot_documents collab_snapshots"
INBOX_TABLES="collab_events collab_grants collab_invitations collab_memberships collab_projects collab_requests collab_snapshot_documents collab_snapshots"
INBOX_ONLY_TABLES="collab_events collab_grants collab_invitations collab_memberships collab_projects collab_requests"

# tables DB -> the collab_* table names in DB, space separated, or "none"; "?"
# when it could not be read. The query always returns one row, so empty output
# is a failed read, not an empty database.
tables() {
  local n
  n="$(docker exec "$PG" psql -U postgres -d "$1" -Atc \
    "select coalesce(string_agg(table_name::text, ' ' order by table_name::text collate \"C\"), '${NO_TABLES}') from information_schema.tables where table_name like 'collab\\_%'" 2>/dev/null)" || { echo "?"; return; }
  [ -n "$n" ] && echo "$n" || echo "?"
}

# reset_audit: drop what an earlier scenario left in the audit database, so a
# red in one scenario is not blamed on the next ones. The checks run after it.
reset_audit() { docker exec "$PG" psql -U postgres -d "$AUDIT_DB" -qAtc "drop owned by audit_user" >/dev/null 2>&1; }

# assert_tables DB WANT LABEL
assert_tables() {
  local got; got="$(tables "$1")"
  if [ "$got" = "$2" ]; then ok "$3: collab_* tables in $1: $2"; else bad "$3: collab_* tables in $1: got [${got}], expected [$2]"; fi
}

# run_app NAME ENABLED COLLAB_URL   (COLLAB_URL "-" leaves COLLAB_DB_URL unset)
# UI (default false) is COLLAB_UI_ENABLED, SNAP (default false) is
# COLLAB_SNAPSHOTS_ENABLED, INBOX (default false) is COLLAB_INBOX_ENABLED; EXTRA
# holds further `-e K=V` pairs.
UI=false
SNAP=false
INBOX=false
EXTRA=()
run_app() {
  local name="$1" enabled="$2" curl_="$3"
  APPS+=("$name")
  local args=(run -d --name "$name" --network "$NET" --platform linux/amd64 -p 127.0.0.1::8080
    -e PORT=8080 -e ALLOW_INSECURE_DB=1
    -e "AUDIT_DB_URL=postgres://audit_user:${AUDIT_PASS}@${PG}:5432/${AUDIT_DB}?sslmode=disable"
    -e "OAUTH_DB_URL=postgres://audit_user:${AUDIT_PASS}@${PG}:5432/${AUDIT_DB}?sslmode=disable"
    -e TENANT_AUTHZ_MODE=principal -e "ADMIN_PRINCIPALS=${ADMIN}" -e "OAUTH_JWT_SECRET=${JWT}"
    -e OAUTH_GITHUB_CLIENT_ID=rehearsal-client -e OAUTH_GITHUB_CLIENT_SECRET=rehearsal-secret
    -e SELF_URL=http://localhost:8080 -e GITOPS_REPO_URL=file:///nonexistent
    -e "COLLAB_ENABLED=${enabled}" -e "COLLAB_UI_ENABLED=${UI}"
    -e "COLLAB_SNAPSHOTS_ENABLED=${SNAP}" -e "COLLAB_INBOX_ENABLED=${INBOX}")
  if [ "$curl_" != "-" ]; then args+=(-e "COLLAB_DB_URL=${curl_}"); fi
  if [ "${#EXTRA[@]}" -gt 0 ]; then args+=("${EXTRA[@]}"); fi
  docker "${args[@]}" "$IMAGE" >/dev/null || return 1
}

# show_log NAME: the lines of the app log that explain a missing surface (the
# app names a missing dependency in one log line and carries on). Generated
# throwaway values only; nothing here is a production credential.
show_log() {
  docker logs "$1" 2>&1 | grep -i -E "collab|oidc|connect" | cut -c1-260 | tail -8 | sed 's/^/      log: /'
}

# wait_up NAME: wait for the listener; sets PORT. Fails if the container exits.
wait_up() {
  local name="$1"
  PORT=""
  for _ in $(seq 1 75); do
    if [ "$(docker inspect -f '{{.State.Running}}' "$name" 2>/dev/null)" != "true" ]; then return 1; fi
    PORT="$(docker port "$name" 8080/tcp 2>/dev/null | head -1 | sed 's/.*://')"
    if [ -n "$PORT" ] && curl -s -o /dev/null --max-time 2 "http://127.0.0.1:${PORT}/healthz"; then return 0; fi
    sleep 2
  done
  return 1
}

# smoke EXPECT LABEL [SMOKE_ARG...]: run the smoke test against $PORT and
# record the outcome.
smoke() {
  local expect="$1" label="$2"
  shift 2
  if "$ROOT/scripts/smoke-agent-connect.sh" --expect "$expect" --base "http://127.0.0.1:${PORT}" "$@" >/dev/null; then ok "$label"; else bad "$label"; fi
}

# expect_refused NAME LABEL: the container must exit non-zero within the wait.
expect_refused() {
  local name="$1" label="$2" code
  for _ in $(seq 1 45); do
    if [ "$(docker inspect -f '{{.State.Running}}' "$name" 2>/dev/null)" != "true" ]; then
      code="$(docker inspect -f '{{.State.ExitCode}}' "$name" 2>/dev/null)"
      if [ "$code" != "0" ]; then ok "$label: boot refused (exit ${code})"; else bad "$label: exited 0, expected a refusal"; fi
      return
    fi
    sleep 2
  done
  bad "$label: still running after 90s, the invalid configuration was ACCEPTED"
}

step "image ${IMAGE}"
if [ "$PULL" -eq 1 ]; then
  docker pull --platform linux/amd64 "$IMAGE" >/dev/null || die "could not pull the image (a pull problem is not a pass)"
else
  docker image inspect "$IMAGE" >/dev/null 2>&1 || die "image ${IMAGE} is not available locally"
fi

step "disposable Postgres: two databases, two roles"
docker network create "$NET" >/dev/null || die "network"
docker run -d --name "$PG" --network "$NET" -e "POSTGRES_PASSWORD=${PGPASS}" postgres:16-alpine >/dev/null || die "postgres"
for _ in $(seq 1 40); do docker exec "$PG" pg_isready -U postgres >/dev/null 2>&1 && break; sleep 1; done
docker exec "$PG" pg_isready -U postgres >/dev/null 2>&1 || die "postgres did not come up"
docker exec -i "$PG" psql -U postgres -v ON_ERROR_STOP=1 >/dev/null <<SQL || die "could not create roles and databases"
CREATE ROLE audit_user LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD '${AUDIT_PASS}';
CREATE ROLE collab_user LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT PASSWORD '${COLLAB_PASS}';
CREATE DATABASE ${AUDIT_DB} OWNER audit_user;
CREATE DATABASE ${COLLAB_DB} OWNER collab_user;
SQL
# The heredoc above only counts if it actually ran: prove both databases exist
# with their owners before trusting any "0 tables" later.
[ "$(docker exec "$PG" psql -U postgres -Atc "select count(*) from pg_database d join pg_roles r on r.oid=d.datdba where (d.datname='${AUDIT_DB}' and r.rolname='audit_user') or (d.datname='${COLLAB_DB}' and r.rolname='collab_user')" 2>/dev/null)" = "2" ] \
  || die "the two databases and their owners were not created"
# pool_max_conns=4 is what the production URL carries (see the connection budget
# in the runbook); the ready scenario proves the binary boots with it.
VALID="postgres://collab_user:${COLLAB_PASS}@${PG}:5432/${COLLAB_DB}?sslmode=disable&pool_max_conns=4"

step "1. DARK (COLLAB_ENABLED=false, valid COLLAB_DB_URL)"
if run_app "$RUN-dark" false "$VALID" && wait_up "$RUN-dark"; then
  smoke dark "smoke --expect dark"
  assert_tables "$AUDIT_DB" "$NO_TABLES" "dark"; assert_tables "$COLLAB_DB" "$NO_TABLES" "dark"
else bad "dark instance did not start"; fi
docker rm -f "$RUN-dark" >/dev/null 2>&1

step "2. READY (COLLAB_ENABLED=true, separate collab database and role)"
if run_app "$RUN-ready" true "$VALID" && wait_up "$RUN-ready"; then
  READY_PORT="$PORT"
  smoke ready "smoke --expect ready"
  assert_tables "$COLLAB_DB" "$M1_TABLES" "ready"; assert_tables "$AUDIT_DB" "$NO_TABLES" "ready"
  # Idle-pool bound only: these requests carry no bearer and never reach the database.
  CONN="$(docker exec "$PG" psql -U postgres -Atc "select count(*) from pg_stat_activity where usename='collab_user'" 2>/dev/null)"
  if [ -n "$CONN" ] && [ "$CONN" -le 4 ]; then ok "collab_user holds ${CONN} connection(s), within pool_max_conns=4 (idle pool)"; else bad "collab_user holds '${CONN:-?}' connections, expected at most 4"; fi
else bad "ready instance did not start"; READY_PORT=""; fi

step "7. the detector must also go red (against the ready instance, before anything drops its tables)"
if [ -n "${READY_PORT:-}" ] && docker inspect -f '{{.State.Running}}' "$RUN-ready" 2>/dev/null | grep -q true; then
  if "$ROOT/scripts/smoke-agent-connect.sh" --expect dark --base "http://127.0.0.1:${READY_PORT}" >/dev/null 2>&1; then
    bad "smoke --expect dark PASSED against a ready instance: it cannot detect a ready host"
  else ok "smoke --expect dark fails against the ready instance"; fi
else bad "no ready instance left to test the detector against"; fi
# ready-ui must not pass on a host whose pages are off, or it would be a smoke
# that cannot see the pages missing.
if [ -n "${READY_PORT:-}" ] && docker inspect -f '{{.State.Running}}' "$RUN-ready" 2>/dev/null | grep -q true; then
  if "$ROOT/scripts/smoke-agent-connect.sh" --expect ready-ui --base "http://127.0.0.1:${READY_PORT}" >/dev/null 2>&1; then
    bad "smoke --expect ready-ui PASSED against an instance with the pages off: it cannot detect missing pages"
  else ok "smoke --expect ready-ui fails against the instance with the pages off"; fi
fi
docker rm -f "$RUN-ready" >/dev/null 2>&1

step "3. INVALID DSN (password containing a slash, unencoded)"
reset_audit
BADURL="postgres://collab_user:${COLLAB_PASS}/x@${PG}:5432/${COLLAB_DB}?sslmode=disable"
docker exec "$PG" psql -U postgres -d "$COLLAB_DB" -qAtc "drop owned by collab_user" >/dev/null 2>&1   # clean slate for the audit check
if run_app "$RUN-invalid" true "$BADURL"; then expect_refused "$RUN-invalid" "invalid DSN"; else bad "invalid-DSN instance did not start"; fi
assert_tables "$AUDIT_DB" "$NO_TABLES" "invalid DSN"
docker rm -f "$RUN-invalid" >/dev/null 2>&1

step "4. UNSET COLLAB_DB_URL"
reset_audit
if run_app "$RUN-unset" true "-"; then expect_refused "$RUN-unset" "unset DSN"; else bad "unset-DSN instance did not start"; fi
assert_tables "$AUDIT_DB" "$NO_TABLES" "unset DSN"
docker rm -f "$RUN-unset" >/dev/null 2>&1

step "5. COLLAB_DB_URL naming the audit database"
reset_audit
SAME="postgres://collab_user:${COLLAB_PASS}@${PG}:5432/${AUDIT_DB}?sslmode=disable"
if run_app "$RUN-same" true "$SAME"; then expect_refused "$RUN-same" "audit DSN"; else bad "audit-DSN instance did not start"; fi
assert_tables "$AUDIT_DB" "$NO_TABLES" "audit DSN"
docker rm -f "$RUN-same" >/dev/null 2>&1

step "6. MISSING SECRET (unexpanded \$(COLLAB_DB_USER) / \$(COLLAB_DB_PASSWORD))"
reset_audit
# Single quotes on purpose: the literal text is what a pod gets when the Secret
# that feeds the variables has not synced.
# shellcheck disable=SC2016
UNEXP='postgresql://$(COLLAB_DB_USER):$(COLLAB_DB_PASSWORD)@'"${PG}"':5432/'"${COLLAB_DB}"'?sslmode=disable'
docker exec "$PG" psql -U postgres -d "$COLLAB_DB" -qAtc "drop owned by collab_user" >/dev/null 2>&1
if run_app "$RUN-nosecret" true "$UNEXP" && wait_up "$RUN-nosecret"; then
  RC="$(curl -s -o /dev/null -w '%{http_code}' --max-time 15 "http://127.0.0.1:${PORT}/readyz" 2>/dev/null)" || RC="000"
  if [ "$RC" = "503" ]; then ok "/readyz answers 503 (not ready)"; else bad "/readyz answered ${RC}, expected 503"; fi
  smoke dark "Connect host stays dark (503 connect_unavailable)"
else bad "missing-secret instance did not start (a refused boot is also acceptable, but it must be deliberate: check the log)"; fi
assert_tables "$AUDIT_DB" "$NO_TABLES" "missing secret"; assert_tables "$COLLAB_DB" "$NO_TABLES" "missing secret"
docker rm -f "$RUN-nosecret" >/dev/null 2>&1

# The sign-in provider is never contacted by the GET-only smoke (discovery runs
# on POST /collab/start), so a name that does not resolve is enough here.
OIDC='[{"name":"zitadel","issuer":"https://zitadel.rehearsal.invalid","audiences":["rehearsal"]}]'

step "8. PAGES (COLLAB_UI_ENABLED=true with client credentials and a sign-in provider)"
reset_audit
docker exec "$PG" psql -U postgres -d "$COLLAB_DB" -qAtc "drop owned by collab_user" >/dev/null 2>&1
UI=true
EXTRA=(-e "MCTL_OIDC_PROVIDERS=${OIDC}" -e COLLAB_UI_CLIENT_ID=rehearsal-ui-client -e COLLAB_UI_CLIENT_SECRET=rehearsal-ui-secret)
if run_app "$RUN-pages" true "$VALID" && wait_up "$RUN-pages"; then
  PAGES_PORT="$PORT"
  smoke ready-ui "smoke --expect ready-ui"
  [ "$FAILS" -gt 0 ] && show_log "$RUN-pages"
  assert_tables "$COLLAB_DB" "$M1_TABLES" "pages"; assert_tables "$AUDIT_DB" "$NO_TABLES" "pages"
  if "$ROOT/scripts/smoke-agent-connect.sh" --expect ready --base "http://127.0.0.1:${PAGES_PORT}" >/dev/null 2>&1; then
    bad "smoke --expect ready PASSED against an instance with the pages on: it cannot detect mounted pages"
  else ok "smoke --expect ready fails against the instance with the pages on"; fi
  if "$ROOT/scripts/smoke-agent-connect.sh" --expect dark --base "http://127.0.0.1:${PAGES_PORT}" >/dev/null 2>&1; then
    bad "smoke --expect dark PASSED against an instance with the pages on"
  else ok "smoke --expect dark fails against the instance with the pages on"; fi
  if "$ROOT/scripts/smoke-agent-connect.sh" --expect ready-ui --snapshots on --base "http://127.0.0.1:${PAGES_PORT}" >/dev/null 2>&1; then
    bad "smoke --snapshots on PASSED with COLLAB_SNAPSHOTS_ENABLED=false: it cannot detect missing snapshots"
  else ok "smoke --snapshots on fails with the snapshot flag off"; fi
else bad "pages instance did not start"; fi
docker rm -f "$RUN-pages" >/dev/null 2>&1

step "9. PAGES FLAG ON, CLIENT CREDENTIALS MISSING (the Secret has no keys yet)"
reset_audit
UI=true
EXTRA=(-e "MCTL_OIDC_PROVIDERS=${OIDC}")
if run_app "$RUN-nocreds" true "$VALID" && wait_up "$RUN-nocreds"; then
  smoke ready "Connect stays ready with the pages unmounted (smoke --expect ready)"
  if "$ROOT/scripts/smoke-agent-connect.sh" --expect ready-ui --base "http://127.0.0.1:${PORT}" >/dev/null 2>&1; then
    bad "smoke --expect ready-ui PASSED with the client credentials missing: stage 6 would not notice silent pages"
  else ok "smoke --expect ready-ui fails when the credentials are missing"; fi
else bad "no-credentials instance did not start (it should start, with the pages unmounted)"; fi
docker rm -f "$RUN-nocreds" >/dev/null 2>&1

NOTE=""
if [ "$SNAPSHOT_SCENARIOS" -eq 1 ]; then
  step "10. SNAPSHOTS (pages on and COLLAB_SNAPSHOTS_ENABLED=true)"
  reset_audit
  docker exec "$PG" psql -U postgres -d "$COLLAB_DB" -qAtc "drop owned by collab_user" >/dev/null 2>&1
  UI=true
  SNAP=true
  EXTRA=(-e "MCTL_OIDC_PROVIDERS=${OIDC}" -e COLLAB_UI_CLIENT_ID=rehearsal-ui-client -e COLLAB_UI_CLIENT_SECRET=rehearsal-ui-secret)
  if run_app "$RUN-snap" true "$VALID" && wait_up "$RUN-snap"; then
    before=$FAILS
    smoke ready-ui "smoke --expect ready-ui --snapshots on" --snapshots on
    [ "$FAILS" -gt "$before" ] && show_log "$RUN-snap"
    if "$ROOT/scripts/smoke-agent-connect.sh" --expect ready-ui --base "http://127.0.0.1:${PORT}" >/dev/null 2>&1; then
      bad "smoke with snapshots expected off PASSED against an instance with snapshots on"
    else ok "smoke with snapshots expected off fails against the snapshot instance"; fi
    if "$ROOT/scripts/smoke-agent-connect.sh" --expect ready-ui --snapshots on --inbox on --base "http://127.0.0.1:${PORT}" >/dev/null 2>&1; then
      bad "smoke --inbox on PASSED with COLLAB_INBOX_ENABLED=false: it cannot detect a missing inbox"
    else ok "smoke --inbox on fails with the inbox flag off"; fi
    assert_tables "$COLLAB_DB" "$SNAPSHOT_TABLES" "snapshots"; assert_tables "$AUDIT_DB" "$NO_TABLES" "snapshots"
  else bad "snapshot instance did not start"; fi
  docker rm -f "$RUN-snap" >/dev/null 2>&1

  step "11. SNAPSHOT ROLLBACK (the flag back to false over the same database)"
  SNAP=false
  if run_app "$RUN-rollback" true "$VALID" && wait_up "$RUN-rollback"; then
    smoke ready-ui "smoke --expect ready-ui: the publication page is gone"
    assert_tables "$COLLAB_DB" "$SNAPSHOT_TABLES" "snapshot rollback"; assert_tables "$AUDIT_DB" "$NO_TABLES" "snapshot rollback"
  else bad "rolled-back instance did not start"; fi
  docker rm -f "$RUN-rollback" >/dev/null 2>&1
else
  step "10, 11. SNAPSHOTS: SKIPPED (--without-snapshots)"
fi

if [ "$INBOX_SCENARIOS" -eq 1 ]; then
  # No reset of either database: the inbox is turned on over the tables that
  # scenarios 10 and 11 left, as it would be in production.
  step "12. INBOX (snapshots on and COLLAB_INBOX_ENABLED=true)"
  UI=true
  SNAP=true
  INBOX=true
  EXTRA=(-e "MCTL_OIDC_PROVIDERS=${OIDC}" -e COLLAB_UI_CLIENT_ID=rehearsal-ui-client -e COLLAB_UI_CLIENT_SECRET=rehearsal-ui-secret)
  if run_app "$RUN-inbox" true "$VALID" && wait_up "$RUN-inbox"; then
    before=$FAILS
    smoke ready-ui "smoke --expect ready-ui --snapshots on --inbox on" --snapshots on --inbox on
    [ "$FAILS" -gt "$before" ] && show_log "$RUN-inbox"
    if "$ROOT/scripts/smoke-agent-connect.sh" --expect ready-ui --snapshots on --base "http://127.0.0.1:${PORT}" >/dev/null 2>&1; then
      bad "smoke with the inbox expected off PASSED against an instance with the inbox on"
    else ok "smoke with the inbox expected off fails against the inbox instance"; fi
    assert_tables "$COLLAB_DB" "$INBOX_TABLES" "inbox"; assert_tables "$AUDIT_DB" "$NO_TABLES" "inbox"
  else bad "inbox instance did not start"; fi
  docker rm -f "$RUN-inbox" >/dev/null 2>&1

  step "13. INBOX ROLLBACK (the inbox flag back to false, snapshots still on)"
  INBOX=false
  if run_app "$RUN-inbox-rollback" true "$VALID" && wait_up "$RUN-inbox-rollback"; then
    smoke ready-ui "smoke --expect ready-ui --snapshots on: the reply page is gone" --snapshots on
    assert_tables "$COLLAB_DB" "$INBOX_TABLES" "inbox rollback"; assert_tables "$AUDIT_DB" "$NO_TABLES" "inbox rollback"
  else bad "inbox rolled-back instance did not start"; fi
  docker rm -f "$RUN-inbox-rollback" >/dev/null 2>&1

  step "14. INBOX FLAG WITHOUT SNAPSHOTS (inbox flag true, snapshot flag false, emptied database)"
  # Emptied on purpose: over the tables of scenario 12 this could not tell
  # whether this instance creates anything. A failed drop leaves the eight
  # tables and turns the table check red.
  reset_audit
  docker exec "$PG" psql -U postgres -d "$COLLAB_DB" -qAtc "drop owned by collab_user" >/dev/null 2>&1
  SNAP=false
  INBOX=true
  if run_app "$RUN-inbox-alone" true "$VALID" && wait_up "$RUN-inbox-alone"; then
    before=$FAILS
    smoke ready-ui "smoke --expect ready-ui: neither the publication nor the reply page is there"
    [ "$FAILS" -gt "$before" ] && show_log "$RUN-inbox-alone"
    assert_tables "$COLLAB_DB" "$INBOX_ONLY_TABLES" "inbox without snapshots"; assert_tables "$AUDIT_DB" "$NO_TABLES" "inbox without snapshots"
  else bad "inbox-without-snapshots instance did not start"; fi
  docker rm -f "$RUN-inbox-alone" >/dev/null 2>&1
elif [ "$SNAPSHOT_SCENARIOS" -eq 1 ]; then
  step "12-14. INBOX: SKIPPED (--without-inbox)"
else
  step "12-14. INBOX: SKIPPED (--without-snapshots)"
fi
if [ "$SNAPSHOT_SCENARIOS" -eq 0 ]; then
  NOTE=" (snapshot scenarios 10 and 11 and inbox scenarios 12-14 NOT run: --without-snapshots)"
elif [ "$INBOX_SCENARIOS" -eq 0 ]; then
  NOTE=" (inbox scenarios 12-14 NOT run: --without-inbox)"
fi
UI=false
SNAP=false
INBOX=false
EXTRA=()

echo
if [ "$FAILS" -eq 0 ]; then
  printf 'rehearsal passed for %s%s\n' "$IMAGE" "$NOTE"
else
  printf 'rehearsal FAILED for %s: %d check(s) red%s\n' "$IMAGE" "$FAILS" "$NOTE"
  exit 1
fi
