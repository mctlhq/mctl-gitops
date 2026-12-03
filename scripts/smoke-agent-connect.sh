#!/usr/bin/env bash
# Read-only smoke test of the Agent Connect surface of mctl-api
# (mctlhq/.github#453, docs/runbooks/agent-connect-dark-release.md).
#
# It sends GET requests only, carries no token and no cookie, and creates
# nothing. It asserts the HTTP status (and, where it matters, the body) of the
# Connect host and of the main host, for one expected state:
#
#   --expect dark    Connect not ready (COLLAB_ENABLED not "true"): every path
#                    on the Connect host answers 503 connect_unavailable, and
#                    the collaboration paths on the main host answer 404.
#   --expect ready   Connect ready, pages off: the discovery documents answer
#                    200 and name exactly https://connect.mctl.ai/mcp; /mcp and
#                    the REST routes demand a bearer (401); everything outside
#                    the allowed paths, and the pages, answer 404.
#
# Targets:
#   --base URL       reach the instance at URL (for example a kubectl
#                    port-forward, http://127.0.0.1:18080) and SEND the Host
#                    header explicitly: the Host header is the only routing
#                    input of the Connect host, so this proves the behaviour of
#                    the pod without any ingress or DNS. The main-host checks
#                    send Host: api.mctl.ai the same way.
#   --public         reach the real names: https://connect.mctl.ai for Connect
#                    and https://api.mctl.ai for the main host. Use it only
#                    after the Ingress entry exists.
#
# "Could not observe" is never "observed as expected": a connection error, a
# timeout or a status of 000 is a FAILURE, not a pass and not a skip. The exit
# code is 0 only when every check observed what it expected.
#
# What this does NOT prove (done by hand, see the runbook): a minted Connect
# token, the eleven tools on a live client, and the decide pages with a real
# sign-in.
set -u

CONNECT_HOST="connect.mctl.ai"
MAIN_HOST="api.mctl.ai"
EXPECT=""
BASE=""
PUBLIC=0
TIMEOUT=15

usage() {
  sed -n '2,/^set -u/p' "$0" | sed '$d' | sed 's/^# \{0,1\}//'
  exit 2
}

while [ $# -gt 0 ]; do
  case "$1" in
    --expect|--base)
      [ $# -ge 2 ] || { echo "$1 needs a value" >&2; exit 2; }
      if [ "$1" = "--expect" ]; then EXPECT="$2"; else BASE="$2"; fi
      shift 2 ;;
    --public) PUBLIC=1; shift ;;
    -h|--help) usage ;;
    *) echo "unknown argument: $1" >&2; usage ;;
  esac
done

case "$EXPECT" in dark|ready) ;; *) echo "--expect dark|ready is required" >&2; exit 2 ;; esac
if [ "$PUBLIC" -eq 1 ] && [ -n "$BASE" ]; then echo "--public and --base are exclusive" >&2; exit 2; fi
if [ "$PUBLIC" -eq 0 ] && [ -z "$BASE" ]; then echo "give --base URL or --public" >&2; exit 2; fi
command -v curl >/dev/null 2>&1 || { echo "curl is required" >&2; exit 2; }

PASS=0
FAIL=0
BODY="$(mktemp)"
trap 'rm -f "$BODY"' EXIT

# probe HOSTKIND PATH -> sets CODE and BODY. HOSTKIND is connect|main.
probe() {
  local kind="$1" path="$2" host url
  if [ "$kind" = connect ]; then host="$CONNECT_HOST"; else host="$MAIN_HOST"; fi
  if [ "$PUBLIC" -eq 1 ]; then
    url="https://${host}${path}"
    CODE="$(curl -s -o "$BODY" -w '%{http_code}' --max-time "$TIMEOUT" "$url" 2>/dev/null)" || CODE="000"
  else
    url="${BASE%/}${path}"
    CODE="$(curl -s -o "$BODY" -w '%{http_code}' --max-time "$TIMEOUT" -H "Host: ${host}" "$url" 2>/dev/null)" || CODE="000"
  fi
}

ok() { PASS=$((PASS + 1)); printf 'ok    %s\n' "$1"; }
bad() { FAIL=$((FAIL + 1)); printf 'FAIL  %s\n' "$1"; }

# check KIND PATH WANT_CODE [BODY_SUBSTRING]
check() {
  local kind="$1" path="$2" want="$3" sub="${4:-}" label
  label="${kind} ${path} -> ${want}"
  probe "$kind" "$path"
  if [ "$CODE" = "000" ]; then
    bad "${label} (not observed: connection error or timeout)"
    return
  fi
  if [ "$CODE" != "$want" ]; then
    bad "${label} (got ${CODE})"
    return
  fi
  if [ -n "$sub" ] && ! grep -q -F -- "$sub" "$BODY"; then
    bad "${label} (status ok, body lacks: ${sub})"
    return
  fi
  ok "$label"
}

# The documents must name exactly the Connect resource. A substring is not
# enough: https://connect.mctl.ai/mcp-evil would contain it.
check_resource() {
  local path="$1" label
  label="connect ${path} resource is exactly https://connect.mctl.ai/mcp"
  probe connect "$path"
  if [ "$CODE" != "200" ]; then bad "${label} (got ${CODE})"; return; fi
  if grep -q -F -- '"resource":"https://connect.mctl.ai/mcp"' "$BODY"; then ok "$label"; else bad "$label (resource differs)"; fi
}

echo "== Agent Connect smoke: expect=${EXPECT} target=$([ "$PUBLIC" -eq 1 ] && echo public || echo "$BASE")"

if [ "$EXPECT" = dark ]; then
  for p in /mcp /.well-known/oauth-protected-resource /.well-known/oauth-protected-resource/mcp /api/v1/collab/identity /collab/start /healthz; do
    check connect "$p" 503 connect_unavailable
  done
else
  check connect /mcp 401
  check_resource /.well-known/oauth-protected-resource
  check_resource /.well-known/oauth-protected-resource/mcp
  check connect /api/v1/collab/identity 401
  # Outside the allowed set the Connect host serves nothing.
  for p in /collab/start /oauth/token /api/v1/tenants /healthz /docs; do
    check connect "$p" 404
  done
fi

# Both states: the collaboration paths do not exist on the main host.
check main /api/v1/collab/identity 404
check main /collab/start 404

echo "== ${PASS} passed, ${FAIL} failed"
[ "$FAIL" -eq 0 ]
