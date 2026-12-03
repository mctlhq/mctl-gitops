#!/usr/bin/env bash
# Rehearse the Agent Connect activation on a throwaway stack, with the REAL
# release image and no cluster (mctlhq/.github#453,
# docs/runbooks/agent-connect-dark-release.md, "Rehearsal").
#
# The Connect host is a constant in mctl-api (auth.ConnectHost), so a cluster
# preprod cannot be given another name; what CAN be proven without touching
# production is the behaviour of the binary behind the fixed Host header. This
# starts a disposable Postgres and the mctl-api image on a private Docker
# network, then:
#
#   1. boots the image DARK (COLLAB_ENABLED=false): runs smoke --expect dark and
#      proves that NO collab_* table was created;
#   2. boots it READY (COLLAB_ENABLED=true, principal mode, its own database):
#      runs smoke --expect ready and proves that exactly the five collab_*
#      tables exist.
#
# Nothing here reads or writes a production credential, Vault, ZITADEL,
# Cloudflare or the cluster. The OAuth client, the JWT secret, the database
# password and the synthetic admin principal are generated for this run only and
# die with the containers. Every container and the network are removed on exit,
# by name.
#
# Usage: rehearse-agent-connect.sh [--image-tag TAG]
#   default tag: image.tag of admins-mctl-api in the bootstrap template.
# Requires: docker (the image is linux/amd64; Apple silicon runs it emulated),
#           curl, openssl, python3.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TEMPLATE="$ROOT/platform-gitops/bootstrap/templates/mctl-platform/mctl-api.yaml"
REPO="ghcr.io/mctlhq/mctl-api"
TAG=""

while [ $# -gt 0 ]; do
  case "$1" in
    --image-tag) TAG="${2:-}"; shift 2 ;;
    -h|--help) sed -n '2,/^set -euo/p' "$0" | sed '$d' | sed 's/^# \{0,1\}//'; exit 2 ;;
    *) echo "unknown argument: $1" >&2; exit 2 ;;
  esac
done
if [ -z "$TAG" ]; then
  TAG="$(python3 - "$TEMPLATE" <<'PY'
import re, sys
s = open(sys.argv[1]).read()
m = re.search(r'image:\n\s+repository: ghcr\.io/mctlhq/mctl-api\n\s+tag: "([^"]+)"', s)
print(m.group(1) if m else "")
PY
)"
fi
[ -n "$TAG" ] || { echo "could not read the image tag; pass --image-tag" >&2; exit 2; }

RUN="connect-rehearsal-$$"
NET="$RUN-net"
PG="$RUN-pg"
APP_DARK="$RUN-dark"
APP_READY="$RUN-ready"
PGPASS="$(openssl rand -hex 12)"
JWT="$(openssl rand -hex 24)"
# A syntactically valid synthetic principal id (prn_ + 26 Crockford chars).
ADMIN="prn_01ABCDEFGHJKMNPQRSTVWXYZ00"
PASS=0

cleanup() {
  docker rm -f "$APP_DARK" "$APP_READY" "$PG" >/dev/null 2>&1 || true
  docker network rm "$NET" >/dev/null 2>&1 || true
}
trap cleanup EXIT

step() { printf '\n== %s\n' "$1"; }
fail() { printf 'FAIL  %s\n' "$1" >&2; exit 1; }

psql_count() {
  docker exec "$PG" psql -U postgres -d "$1" -Atc \
    "select count(*) from information_schema.tables where table_name like 'collab\\_%'"
}

start_app() { # name collab_enabled db -> prints the host port
  local name="$1" enabled="$2" db="$3"
  docker run -d --name "$name" --network "$NET" --platform linux/amd64 \
    -p 127.0.0.1::8080 \
    -e PORT=8080 \
    -e ALLOW_INSECURE_DB=1 \
    -e "AUDIT_DB_URL=postgres://postgres:${PGPASS}@${PG}:5432/${db}?sslmode=disable" \
    -e "OAUTH_DB_URL=postgres://postgres:${PGPASS}@${PG}:5432/${db}?sslmode=disable" \
    -e TENANT_AUTHZ_MODE=principal \
    -e "ADMIN_PRINCIPALS=${ADMIN}" \
    -e "OAUTH_JWT_SECRET=${JWT}" \
    -e OAUTH_GITHUB_CLIENT_ID=rehearsal-client \
    -e OAUTH_GITHUB_CLIENT_SECRET=rehearsal-secret \
    -e SELF_URL=http://localhost:8080 \
    -e GITOPS_REPO_URL=file:///nonexistent \
    -e "COLLAB_ENABLED=${enabled}" \
    -e COLLAB_UI_ENABLED=false \
    "${REPO}:${TAG}" >/dev/null
  local port="" i
  for i in $(seq 1 60); do
    port="$(docker port "$name" 8080/tcp 2>/dev/null | head -1 | sed 's/.*://')"
    if [ -n "$port" ] && curl -s -o /dev/null --max-time 2 "http://127.0.0.1:${port}/healthz"; then
      echo "$port"
      return 0
    fi
    sleep 2
  done
  docker logs "$name" 2>&1 | tail -5 >&2
  return 1
}

step "image ${REPO}:${TAG}"
docker pull --platform linux/amd64 "${REPO}:${TAG}" >/dev/null || fail "could not pull the image (a pull problem is not a pass)"

step "disposable Postgres on a private network"
docker network create "$NET" >/dev/null
docker run -d --name "$PG" --network "$NET" -e "POSTGRES_PASSWORD=${PGPASS}" postgres:16-alpine >/dev/null
for i in $(seq 1 40); do
  docker exec "$PG" pg_isready -U postgres >/dev/null 2>&1 && break
  sleep 1
done
docker exec "$PG" pg_isready -U postgres >/dev/null 2>&1 || fail "postgres did not come up"
docker exec "$PG" psql -U postgres -c "CREATE DATABASE mctl_collab_rehearsal" >/dev/null

step "1. DARK boot (COLLAB_ENABLED=false)"
PORT_DARK="$(start_app "$APP_DARK" false mctl_collab_rehearsal)" || fail "dark instance did not start"
"$ROOT/scripts/smoke-agent-connect.sh" --expect dark --base "http://127.0.0.1:${PORT_DARK}" || fail "dark smoke"
N="$(psql_count mctl_collab_rehearsal)"
[ "$N" = "0" ] || fail "dark boot created ${N} collab_* tables; expected 0"
echo "ok    no collab_* table after the dark boot"
docker rm -f "$APP_DARK" >/dev/null

step "2. READY boot (COLLAB_ENABLED=true, own database)"
PORT_READY="$(start_app "$APP_READY" true mctl_collab_rehearsal)" || fail "ready instance did not start"
"$ROOT/scripts/smoke-agent-connect.sh" --expect ready --base "http://127.0.0.1:${PORT_READY}" || fail "ready smoke"
N="$(psql_count mctl_collab_rehearsal)"
[ "$N" = "5" ] || fail "ready boot created ${N} collab_* tables; expected 5"
echo "ok    exactly five collab_* tables after the ready boot"

step "3. the detector must also go red"
if "$ROOT/scripts/smoke-agent-connect.sh" --expect dark --base "http://127.0.0.1:${PORT_READY}" >/dev/null 2>&1; then
  fail "smoke --expect dark PASSED against a ready instance: the smoke cannot detect a ready host"
fi
echo "ok    smoke --expect dark fails against the ready instance"

printf '\nrehearsal passed for %s:%s\n' "$REPO" "$TAG"
