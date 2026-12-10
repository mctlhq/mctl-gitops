#!/usr/bin/env bash
# Archive one Agent Connect project, as its owner
# (mctlhq/.github#453, docs/runbooks/agent-connect-dark-release.md,
# "Archiving a project").
#
# ARCHIVING CANNOT BE UNDONE. It ends the whole project, and the next purge run
# of mctl-api deletes its stored content.
#
# Usage:
#   archive-collab-project.sh PROJECT_ID --token-file F
#                             (--public | --base URL) --confirm-irreversible
#
#   PROJECT_ID       cprj_ followed by 26 Crockford base32 characters.
#   --token-file F   a file holding one Connect access token (audience
#                    https://connect.mctl.ai/mcp) of the PROJECT OWNER, on one
#                    line. The token is read from the file, handed to curl
#                    through a private header file (never on a command line)
#                    and never printed. No command here creates such a file:
#                    see the runbook for what is and is not possible today.
#   --public         send to https://connect.mctl.ai.
#   --base URL       send to the instance at URL (for example a kubectl
#                    port-forward, http://127.0.0.1:18080) with the Host header
#                    connect.mctl.ai. It must be https or loopback. A loopback
#                    URL is always reached directly, whatever proxy the
#                    environment names. No curlrc is read.
#   --confirm-irreversible
#                    required. Without it nothing is sent.
#
# What it sends, in order:
#   1. GET   /api/v1/collab/projects/{id}     the state before; nothing else is
#                                             sent unless this reads cleanly
#                                             and shows a project not archived;
#   2. PATCH /api/v1/collab/projects/{id}     {"archived":true}
#   3. GET   /api/v1/collab/projects/{id}     the state after.
#
# Exit status. "Could not observe" is never "archived" and never "not
# archived":
#   0  ARCHIVED          this run: the PATCH answered 200 with the project and
#                        its archived_at, and the read back shows it too.
#   1  REFUSED           the server answered with a refusal of its own
#                        (401, 403, 404 project not found, 400): this run
#                        archived nothing.
#   2  usage             a bad argument or an unusable token file; nothing was
#                        sent.
#   3  UNKNOWN           anything else: no answer, a timeout, a 5xx, a rate
#                        limit, an answer that cannot be read, or a success
#                        that the read back does not confirm. Run it again: it
#                        reads the state first.
#   4  ALREADY ARCHIVED  a read shows the project archived, and not by an
#                        answered request of this run.
#
# Needs curl and python3.
set +x # a trace would print the token
set -u
export LC_ALL=C

CONNECT_HOST="connect.mctl.ai"
TIMEOUT=45 # above mctl-api's 30s deadline of a Connect request

usage() {
  sed -n '2,/^set +x/p' "$0" | sed '$d' | sed 's/^# \{0,1\}//'
  exit 2
}

die() { echo "$1" >&2; exit 2; }

ID=""
BASE=""
PUBLIC=0
CONFIRM=0
TOKEN_FILE=""

while [ $# -gt 0 ]; do
  case "$1" in
    --base|--token-file)
      [ $# -ge 2 ] && [ -n "$2" ] || die "$1 needs a value"
      if [ "$1" = --base ]; then BASE="$2"; else TOKEN_FILE="$2"; fi
      shift 2 ;;
    --public) PUBLIC=1; shift ;;
    --confirm-irreversible) CONFIRM=1; shift ;;
    -h|--help) usage ;;
    -*) die "unknown argument: $1" ;;
    *)
      [ -z "$ID" ] || die "give exactly one project id"
      ID="$1"; shift ;;
  esac
done

[[ "$ID" =~ ^cprj_[0-9A-HJKMNP-TV-Z]{26}$ ]] || die "a project id is required: cprj_ and 26 Crockford base32 characters"
if [ "$PUBLIC" -eq 1 ] && [ -n "$BASE" ]; then die "--public and --base are exclusive"; fi
if [ "$PUBLIC" -eq 0 ] && [ -z "$BASE" ]; then die "give --base URL or --public"; fi
[ -n "$TOKEN_FILE" ] || die "--token-file is required"
LOOPBACK='^(https://.+|http://(127\.0\.0\.1|localhost)(:[0-9]+)?/?)$'
if [ "$PUBLIC" -eq 0 ] && ! [[ "$BASE" =~ $LOOPBACK ]]; then
  die "--base must be https or loopback, the token is not sent in clear"
fi
[ "$CONFIRM" -eq 1 ] || die "archiving cannot be undone: give --confirm-irreversible; nothing was sent"
command -v curl >/dev/null 2>&1 || die "curl is required"
command -v python3 >/dev/null 2>&1 || die "python3 is required"
[ -f "$TOKEN_FILE" ] && [ -r "$TOKEN_FILE" ] || die "--token-file: not a readable file"
unset TOKEN # never inherit an exported variable of this name
TOKEN="$(cat "$TOKEN_FILE")" || die "--token-file: could not read the file"
[[ "$TOKEN" =~ ^[A-Za-z0-9._~+/=-]+$ ]] || die "--token-file: the file must hold one bare token on one line"

# A loopback base is reached directly. curl would otherwise hand a plain http
# request, Authorization header included, to the proxy named by http_proxy or
# ALL_PROXY unless no_proxy happens to list the loopback names.
DIRECT=()
LOOPBACK_BASE='^https?://(127\.0\.0\.1|localhost)(:[0-9]+)?(/.*)?$'
HOST_HEADER=()
if [ "$PUBLIC" -eq 1 ]; then
  URL="https://${CONNECT_HOST}/api/v1/collab/projects/${ID}"
else
  URL="${BASE%/}/api/v1/collab/projects/${ID}"
  HOST_HEADER=(-H "Host: ${CONNECT_HOST}")
  if [[ "$BASE" =~ $LOOPBACK_BASE ]]; then DIRECT=(--noproxy '*'); fi
fi

BODY="$(mktemp)" || die "mktemp failed"
AUTH="$(mktemp)" || die "mktemp failed" # mktemp creates it readable by the owner only
trap 'rm -f "$BODY" "$AUTH"' EXIT
printf 'Authorization: Bearer %s\n' "$TOKEN" >"$AUTH" || die "could not write the header file"
unset TOKEN

# Reads an answer body (argv[1]) about the project argv[2] and prints one of:
#   open | archived   the documented project view of exactly that project
#   code <code>       an error object; <code> is "-" when it names none
#   unreadable        anything else
ANSWER_PY='
import json, re, sys

def main():
    with open(sys.argv[1], "rb") as f:
        doc = json.loads(f.read().decode("utf-8"))
    if not isinstance(doc, dict):
        return "unreadable"
    if "error" in doc:
        if not isinstance(doc["error"], str) or "id" in doc:
            return "unreadable"
        code = doc.get("code", doc["error"])
        if not isinstance(code, str) or not re.fullmatch(r"[a-z0-9_]{1,64}", code):
            code = "-"
        return "code " + code
    if doc.get("id") != sys.argv[2]:
        return "unreadable"
    if not isinstance(doc.get("owner_principal"), str) or not doc["owner_principal"]:
        return "unreadable"
    if type(doc.get("authority_revision")) is not int:
        return "unreadable"
    if "archived_at" not in doc:
        return "open"
    at = doc["archived_at"]
    stamp = r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(\.[0-9]+)?(Z|[+-][0-9]{2}:[0-9]{2})"
    if not isinstance(at, str) or not re.fullmatch(stamp, at) or at.startswith("0001-"):
        return "unreadable"
    return "archived"

try:
    print(main())
except Exception:  # an answer that cannot be read is "unreadable", nothing else
    print("unreadable")
'

# request METHOD [DATA] -> sets CODE (000: no complete answer) and ANSWER.
request() {
  local method="$1" data=()
  if [ $# -ge 2 ]; then data=(-H 'Content-Type: application/json' --data "$2"); fi
  : >"$BODY" # not every curl truncates the file for an empty body
  # -q (it must come first): no curlrc may redirect, trace or proxy a request
  # that carries the token. No redirect is followed.
  CODE="$(curl -q -s -o "$BODY" -w '%{http_code}' --max-time "$TIMEOUT" -X "$method" \
    ${DIRECT[@]+"${DIRECT[@]}"} ${HOST_HEADER[@]+"${HOST_HEADER[@]}"} \
    -H "@${AUTH}" -H 'Accept: application/json' ${data[@]+"${data[@]}"} "$URL" 2>/dev/null)" || CODE="000"
  ANSWER="unreadable"
  if [ "$CODE" != "000" ]; then
    ANSWER="$(python3 -I -c "$ANSWER_PY" "$BODY" "$ID")" || ANSWER="unreadable"
  fi
}

# state_of: what the last GET showed: open, archived or unread.
state_of() {
  if [ "$CODE" = "200" ] && { [ "$ANSWER" = open ] || [ "$ANSWER" = archived ]; }; then
    echo "$ANSWER"
  else
    echo unread
  fi
}

# refusal: true when the last answer is a refusal of mctl-api itself, which is
# given before anything is written. A status without the matching error body is
# not one: some other hop may have produced it.
refusal() {
  case "$CODE $ANSWER" in
    "400 code collab_invalid") return 0 ;;
    "401 code "*) return 0 ;;
    "403 code collab_not_owner"|"403 code collab_caller_refused"|"403 code collab_audience_refused") return 0 ;;
    "404 code collab_project_not_found") return 0 ;;
  esac
  return 1
}

# describe: the last answer in words, never its body.
describe() {
  if [ "$CODE" = "000" ]; then
    echo "no complete answer: connection error or timeout"
  else
    echo "HTTP ${CODE}, ${ANSWER}"
  fi
}

finish() { # STATUS TEXT
  echo "$2"
  exit "$1"
}

request GET
case "$(state_of)" in
  open) echo "read before: ${ID} is not archived" ;;
  archived) finish 4 "ALREADY ARCHIVED: a read shows ${ID} archived; no archive request was sent" ;;
  *)
    if refusal; then
      finish 1 "REFUSED: the project could not be read ($(describe)); no archive request was sent"
    fi
    finish 3 "UNKNOWN: the project could not be read ($(describe)); no archive request was sent" ;;
esac

request PATCH '{"archived":true}'
PATCH_SAID="$(describe)"

if [ "$CODE" = "200" ] && [ "$ANSWER" = archived ]; then
  request GET
  case "$(state_of)" in
    archived) finish 0 "ARCHIVED: ${ID}; the request answered success and the read back confirms it" ;;
    open) finish 3 "UNKNOWN: the archive request answered success, but the read back shows ${ID} not archived" ;;
    *) finish 3 "UNKNOWN: the archive request answered success, but the read back failed ($(describe))" ;;
  esac
fi

if refusal; then
  finish 1 "REFUSED: ${PATCH_SAID}; this run archived nothing"
fi

# No success and no refusal. The read back is reported, it decides nothing
# about this request.
CONFLICT=0
if [ "$CODE $ANSWER" = "409 code collab_project_archived" ]; then CONFLICT=1; fi
request GET
AFTER="$(state_of)"
if [ "$CONFLICT" -eq 1 ] && [ "$AFTER" = archived ]; then
  finish 4 "ALREADY ARCHIVED: the server refused the request because ${ID} is archived, and a read shows it"
fi
case "$AFTER" in
  archived) SEEN="a read afterwards shows the project archived" ;;
  open) SEEN="a read afterwards did not show it archived; the request may still take effect" ;;
  *) SEEN="the read afterwards failed too ($(describe))" ;;
esac
finish 3 "UNKNOWN: the archive request was not answered with success (${PATCH_SAID}); ${SEEN}. Run the command again."
