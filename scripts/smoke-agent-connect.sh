#!/usr/bin/env bash
# Read-only smoke test of the Agent Connect surface of mctl-api
# (mctlhq/.github#453, docs/runbooks/agent-connect-dark-release.md).
#
# It carries no cookie and creates nothing. Without --token-file it sends GET
# requests only and carries no token. It asserts the HTTP status (and, where it matters, the body) of the
# Connect host and of the main host, for one expected state:
#
#   --expect dark    Connect not ready (COLLAB_ENABLED not "true"): every path
#                    on the Connect host answers 503 connect_unavailable, and
#                    the collaboration paths on the main host answer 404.
#   --expect ready   Connect ready, pages off: the discovery documents answer
#                    200 and name exactly https://connect.mctl.ai/mcp; /mcp and
#                    the REST routes demand a bearer (401); everything outside
#                    the allowed paths, and the pages, answer 404.
#   --expect ready-ui
#                    Connect ready AND the decide pages mounted
#                    (COLLAB_UI_ENABLED "true" with its client credentials).
#                    Everything `ready` asserts outside /collab/ still holds.
#                    Under /collab/ the contract of the application is, with no
#                    cookie and no store read: a link page for a well-formed id
#                    answers 200 and sets no cookie of its own, a malformed id 400, the
#                    callback without state 400, the POST-only start and
#                    confirm routes 405 on GET, anything else 404. The three
#                    states are mutually exclusive: a host in one state fails
#                    the expectation of the other two.
#
# Published snapshots (mctl-api#1231, COLLAB_SNAPSHOTS_ENABLED):
#   --snapshots off  the default. Under ready-ui the publication page
#                    /collab/publications/{csn_...} answers 404.
#   --snapshots on   only with --expect ready-ui, since snapshots are mounted
#                    only with the decide pages: the publication page answers
#                    200 like the other link pages, a malformed id 400, and the
#                    main host 404.
#
# Question inbox (mctl-api#1232, COLLAB_INBOX_ENABLED):
#   --inbox off      the default. Under ready-ui the reply page
#                    /collab/replies/{creq_...} answers 404.
#   --inbox on       only with --snapshots on, since the inbox is mounted only
#                    with snapshots: the reply page answers 200 like the other
#                    link pages, a malformed id 400, and the main host 404.
#
#   --token-file F   with ready or ready-ui: also send one POST tools/list to
#                    the Connect /mcp with the Connect access token held in
#                    file F, and require exactly the eleven M1 tools, plus the
#                    six snapshot tools with --snapshots on (17), plus the eight
#                    inbox tools with --inbox on (25). The token is
#                    read from the file, handed to curl through a private
#                    header file (never on a command line) and never printed.
#                    Needs python3. A --base that is not https or loopback is
#                    refused.
#
# Targets:
#   --base URL       reach the instance at URL (for example a kubectl
#                    port-forward, http://127.0.0.1:18080) and SEND the Host
#                    header explicitly: the Host header is the only routing
#                    input of the Connect host, so this proves the behaviour of
#                    the pod without any ingress or DNS. The main-host checks
#                    send Host: api.mctl.ai the same way. A loopback base
#                    (127.0.0.1 or localhost) is always reached directly: proxy
#                    variables are ignored, so a token on plain http never
#                    leaves the machine.
#   --public         reach the real names: https://connect.mctl.ai for Connect
#                    and https://api.mctl.ai for the main host. Use it only
#                    after the Ingress entry exists.
#
# "Could not observe" is never "observed as expected": a connection error, a
# timeout or a status of 000 is a FAILURE, not a pass and not a skip. The exit
# code is 0 only when every check observed what it expected.
#
# What this does NOT prove (done by hand, see the runbook): how a Connect token
# is obtained by a real client login, the tools on that client, a publication, a
# question and its reply, and the decide pages with a real sign-in.
set -u

CONNECT_HOST="connect.mctl.ai"
MAIN_HOST="api.mctl.ai"
EXPECT=""
BASE=""
PUBLIC=0
SNAPSHOTS="off"
INBOX="off"
TOKEN_FILE=""
TIMEOUT=15

# The Connect registry, by name (mctl-api internal/mcp: collab.go and
# collab_snapshot.go). A count alone would accept a swapped tool.
BASE_TOOLS="mctl_check_collab_access mctl_create_collab_project mctl_get_collab_identity
mctl_get_collab_project mctl_leave_collab_project mctl_list_collab_grants
mctl_list_collab_invitations mctl_list_collab_projects mctl_request_collab_grant
mctl_request_collab_invitation mctl_revoke_collab_grant"
SNAPSHOT_TOOLS="mctl_get_collab_snapshot mctl_list_collab_snapshots mctl_read_collab_source
mctl_search_collab_snapshot mctl_stage_collab_snapshot mctl_unshare_collab_snapshot"
INBOX_TOOLS="mctl_ask_collab_question mctl_cancel_collab_request mctl_claim_collab_request
mctl_get_collab_request mctl_list_collab_inbox mctl_refuse_collab_request
mctl_stage_collab_reply mctl_start_collab_request"

usage() {
  sed -n '2,/^set -u/p' "$0" | sed '$d' | sed 's/^# \{0,1\}//'
  exit 2
}

while [ $# -gt 0 ]; do
  case "$1" in
    --expect|--base|--snapshots|--inbox|--token-file)
      [ $# -ge 2 ] || { echo "$1 needs a value" >&2; exit 2; }
      case "$1" in
        --expect) EXPECT="$2" ;;
        --base) BASE="$2" ;;
        --snapshots) SNAPSHOTS="$2" ;;
        --inbox) INBOX="$2" ;;
        --token-file)
          [ -n "$2" ] || { echo "--token-file needs a path" >&2; exit 2; }
          TOKEN_FILE="$2" ;;
      esac
      shift 2 ;;
    --public) PUBLIC=1; shift ;;
    -h|--help) usage ;;
    *) echo "unknown argument: $1" >&2; usage ;;
  esac
done

case "$EXPECT" in dark|ready|ready-ui) ;; *) echo "--expect dark|ready|ready-ui is required" >&2; exit 2 ;; esac
if [ "$PUBLIC" -eq 1 ] && [ -n "$BASE" ]; then echo "--public and --base are exclusive" >&2; exit 2; fi
if [ "$PUBLIC" -eq 0 ] && [ -z "$BASE" ]; then echo "give --base URL or --public" >&2; exit 2; fi
case "$SNAPSHOTS" in on|off) ;; *) echo "--snapshots is on or off" >&2; exit 2 ;; esac
if [ "$SNAPSHOTS" = on ] && [ "$EXPECT" != ready-ui ]; then
  echo "--snapshots on needs --expect ready-ui: snapshots are mounted only with the decide pages" >&2; exit 2
fi
case "$INBOX" in on|off) ;; *) echo "--inbox is on or off" >&2; exit 2 ;; esac
if [ "$INBOX" = on ] && [ "$SNAPSHOTS" != on ]; then
  echo "--inbox on needs --snapshots on: the inbox is mounted only with snapshots" >&2; exit 2
fi
command -v curl >/dev/null 2>&1 || { echo "curl is required" >&2; exit 2; }
TOKEN=""
if [ -n "$TOKEN_FILE" ]; then
  [ "$EXPECT" != dark ] || { echo "--token-file needs --expect ready or ready-ui" >&2; exit 2; }
  LOOPBACK='^(https://.+|http://(127\.0\.0\.1|localhost)(:[0-9]+)?/?)$'
  if [ "$PUBLIC" -eq 0 ] && ! [[ "$BASE" =~ $LOOPBACK ]]; then
    echo "--token-file: --base must be https or loopback, the token is not sent in clear" >&2; exit 2
  fi
  command -v python3 >/dev/null 2>&1 || { echo "python3 is required with --token-file" >&2; exit 2; }
  [ -f "$TOKEN_FILE" ] && [ -r "$TOKEN_FILE" ] || { echo "--token-file: not a readable file" >&2; exit 2; }
  TOKEN="$(cat "$TOKEN_FILE")" || { echo "--token-file: could not read the file" >&2; exit 2; }
  [[ "$TOKEN" =~ ^[A-Za-z0-9._~+/=-]+$ ]] || { echo "--token-file: the file must hold one bare token on one line" >&2; exit 2; }
fi

# A loopback base is reached directly. curl would otherwise hand a plain http
# request, Authorization header included, to the proxy named by http_proxy or
# ALL_PROXY unless no_proxy happens to list the loopback names.
DIRECT=()
LOOPBACK_BASE='^https?://(127\.0\.0\.1|localhost)(:[0-9]+)?(/.*)?$'
if [ "$PUBLIC" -eq 0 ] && [[ "$BASE" =~ $LOOPBACK_BASE ]]; then DIRECT=(--noproxy '*'); fi

PASS=0
FAIL=0
BODY="$(mktemp)"
HDR="$(mktemp)"
AUTH="$(mktemp)" # mktemp creates it readable by the owner only
trap 'rm -f "$BODY" "$HDR" "$AUTH"' EXIT

# probe HOSTKIND PATH -> sets CODE and BODY. HOSTKIND is connect|main.
probe() {
  local kind="$1" path="$2" host url
  if [ "$kind" = connect ]; then host="$CONNECT_HOST"; else host="$MAIN_HOST"; fi
  if [ "$PUBLIC" -eq 1 ]; then
    url="https://${host}${path}"
    CODE="$(curl -s -o "$BODY" -D "$HDR" -w '%{http_code}' --max-time "$TIMEOUT" "$url" 2>/dev/null)" || CODE="000"
  else
    url="${BASE%/}${path}"
    CODE="$(curl -s -o "$BODY" -D "$HDR" -w '%{http_code}' --max-time "$TIMEOUT" ${DIRECT[@]+"${DIRECT[@]}"} -H "Host: ${host}" "$url" 2>/dev/null)" || CODE="000"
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

# check_page PATH WANT_CODE BODY_SUBSTRING: a decide-page GET. Besides the code
# and the body it asserts what the page promises: no cookie is set (a link page
# reads no store and starts nothing) and the CSP forbids framing.
check_page() {
  local path="$1" want="$2" sub="$3" label
  label="connect ${path} -> ${want} page, no cookie, not frameable"
  probe connect "$path"
  if [ "$CODE" = "000" ]; then bad "${label} (not observed: connection error or timeout)"; return; fi
  if [ "$CODE" != "$want" ]; then bad "${label} (got ${CODE})"; return; fi
  if ! grep -q -F -- "$sub" "$BODY"; then bad "${label} (body lacks: ${sub})"; return; fi
  # The edge may add its own sticky-session cookie (Traefik `mctl_api_affinity`,
  # set on every response of the service, see the ingress annotations in the
  # mctl-api template). That one is named and allowed; ANY other cookie, above
  # all the page cookie `__Host-mctl_collab_page`, means the page set state.
  local cookies
  cookies="$(grep -i '^set-cookie:' "$HDR" | sed -E 's/^[Ss]et-[Cc]ookie:[[:space:]]*([^=;]+).*/\1/' | grep -v -x 'mctl_api_affinity' | tr '\n' ' ')"
  if [ -n "${cookies// /}" ]; then bad "${label} (a cookie was set: ${cookies})"; return; fi
  if ! grep -i '^content-security-policy:' "$HDR" | grep -q -F "frame-ancestors 'none'"; then bad "${label} (CSP lacks frame-ancestors 'none')"; return; fi
  ok "$label"
}

# check_tools NAME...: one authenticated tools/list on the Connect /mcp must
# answer exactly these tool names. A refused call, an unreadable answer or a
# paginated list is a failure to observe, never a shorter list.
check_tools() {
  local label url args=() verdict
  label="connect /mcp tools/list is exactly the $# expected tools"
  printf 'Authorization: Bearer %s\n' "$TOKEN" >"$AUTH"
  if [ "$PUBLIC" -eq 1 ]; then
    url="https://${CONNECT_HOST}/mcp"
  else
    url="${BASE%/}/mcp"
    args=(-H "Host: ${CONNECT_HOST}")
  fi
  # -q (it must come first): no curlrc may redirect, trace or proxy a request
  # that carries the token.
  CODE="$(curl -q -s -o "$BODY" -w '%{http_code}' --max-time "$TIMEOUT" ${DIRECT[@]+"${DIRECT[@]}"} ${args[@]+"${args[@]}"} \
    -H "@${AUTH}" -H 'Content-Type: application/json' -H 'Accept: application/json, text/event-stream' \
    --data '{"jsonrpc":"2.0","id":1,"method":"tools/list"}' "$url" 2>/dev/null)" || CODE="000"
  if [ "$CODE" = "000" ]; then bad "${label} (not observed: connection error or timeout)"; return; fi
  if [ "$CODE" != "200" ]; then bad "${label} (got ${CODE})"; return; fi
  if verdict="$(python3 -I -c "$TOOLS_PY" "$BODY" "$@")"; then ok "$label"; else bad "${label} (${verdict:-not observed: the check did not run})"; fi
}

# Compares the tool names of a tools/list answer (argv[1]) with argv[2:].
TOOLS_PY='
import json, sys

try:
    raw = open(sys.argv[1], encoding="utf-8").read()
    if not raw.lstrip().startswith("{"):  # a text/event-stream answer
        data = [l[5:].strip() for l in raw.splitlines() if l.startswith("data:")]
        if len(data) != 1:
            raise ValueError("not exactly one event")
        raw = data[0]
    result = json.loads(raw)["result"]
    if result.get("nextCursor"):
        raise ValueError("the list is paginated")
    got = sorted(t["name"] for t in result["tools"])
except Exception as exc:  # any unreadable answer is "not observed"
    print("not observed: unreadable tools/list answer: %s" % type(exc).__name__)
    sys.exit(1)
want = sorted(sys.argv[2:])
if got != want:
    missing = sorted(set(want) - set(got))
    extra = sorted(set(got) - set(want))
    print("got %d tools; missing: %s; unexpected: %s"
          % (len(got), " ".join(missing) or "-", " ".join(extra) or "-"))
    sys.exit(1)
'

echo "== Agent Connect smoke: expect=${EXPECT} snapshots=${SNAPSHOTS} inbox=${INBOX} target=$([ "$PUBLIC" -eq 1 ] && echo public || echo "$BASE")"

# Well-formed ids (cinv_ / cgr_ plus 26 Crockford base32 characters). They name
# no record: a link page reads no store, so these never touch the database.
INV_ID="cinv_00000000000000000000000000"
GR_ID="cgr_00000000000000000000000000"
SNAP_ID="csn_00000000000000000000000000"
REQ_ID="creq_00000000000000000000000000"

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
  for p in /oauth/token /api/v1/tenants /healthz /docs; do
    check connect "$p" 404
  done
  if [ "$EXPECT" = ready ]; then
    # Pages off: the whole /collab/ tree is absent.
    for p in /collab/start /collab/confirm /collab/callback "/collab/invitations/${INV_ID}" "/collab/grants/${GR_ID}"; do
      check connect "$p" 404
    done
  else
    # Pages on. The contract of the application, as observed with no cookie.
    check_page "/collab/invitations/${INV_ID}" 200 "Review an Agent Connect invitation"
    check_page "/collab/grants/${GR_ID}" 200 "Review an Agent Connect grant"
    check connect /collab/invitations/not-an-id 400 "This link is malformed"
    check connect /collab/grants/cinv_00000000000000000000000000 400 "This link is malformed"
    check connect /collab/callback 400
    # start and confirm are POST-only: a GET is refused, not routed and not hidden.
    check connect /collab/start 405
    check connect /collab/confirm 405
    check connect /collab/nothing-here 404
    if [ "$SNAPSHOTS" = on ]; then
      check_page "/collab/publications/${SNAP_ID}" 200 "Review an Agent Connect publication"
      check connect /collab/publications/not-an-id 400 "This link is malformed"
    else
      check connect "/collab/publications/${SNAP_ID}" 404
    fi
    if [ "$INBOX" = on ]; then
      check_page "/collab/replies/${REQ_ID}" 200 "Review an Agent Connect reply"
      check connect /collab/replies/not-an-id 400 "This link is malformed"
    else
      check connect "/collab/replies/${REQ_ID}" 404
    fi
  fi
  if [ -n "$TOKEN_FILE" ]; then
    want_tools="$BASE_TOOLS"
    if [ "$SNAPSHOTS" = on ]; then want_tools="$want_tools $SNAPSHOT_TOOLS"; fi
    if [ "$INBOX" = on ]; then want_tools="$want_tools $INBOX_TOOLS"; fi
    # Word splitting is intended: the lists are tool names.
    # shellcheck disable=SC2086
    check_tools $want_tools
  fi
fi

# Both states: the collaboration paths do not exist on the main host.
check main /api/v1/collab/identity 404
check main /collab/start 404
# The pages live on the Connect host only: never on the main host.
if [ "$EXPECT" = ready-ui ]; then
  check main "/collab/invitations/${INV_ID}" 404
  check main /collab/callback 404
  if [ "$SNAPSHOTS" = on ]; then check main "/collab/publications/${SNAP_ID}" 404; fi
  if [ "$INBOX" = on ]; then check main "/collab/replies/${REQ_ID}" 404; fi
fi

echo "== ${PASS} passed, ${FAIL} failed"
[ "$FAIL" -eq 0 ]
