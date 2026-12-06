#!/usr/bin/env bash
# Offline test of scripts/archive-collab-project.sh: what it sends, when it
# sends nothing, how it reads every kind of answer, and that the token goes
# only to the target. Two local stubs, a generated throwaway token, no network
# beyond loopback. Needs curl and python3.
set -u

HERE="$(cd "$(dirname "$0")" && pwd)"
SCRIPT="$HERE/archive-collab-project.sh"
WORK="$(mktemp -d)"
STUB_PID=""
cleanup() {
  if [ -n "$STUB_PID" ]; then kill "$STUB_PID" 2>/dev/null; wait "$STUB_PID" 2>/dev/null; fi
  rm -rf "$WORK"
}
trap cleanup EXIT

# One process, two listeners. The target answers the n-th request with the n-th
# line of $WORK/plan ("<status> <body name>", "drop -" closes without a word,
# "cut <name>" closes before the announced length) and appends
# "METHOD path host auth|noauth body" to target.log. The proxy logs and answers
# 502, so nothing it sees can turn a case green.
cat >"$WORK/stubs.py" <<'PY'
import json, os, sys, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

work = sys.argv[1]
ID = sys.argv[2]
TOKEN = open(os.path.join(work, "token")).read().strip()

def view(pid=ID, **extra):
    d = {"id": pid, "owner_principal": "prn_synthetic", "owner_tenant": "synthetic",
         "title": "Synthetic", "authority_revision": 1, "created_at": "2026-01-01T00:00:00Z"}
    d.update(extra)
    return json.dumps(d)

def err(message, code=None):
    d = {"error": message}
    if code:
        d["code"] = code
    return json.dumps(d)

BODIES = {
    "open": view(),
    "archived": view(archived_at="2026-01-02T03:04:05.123456Z", authority_revision=2),
    "other-id": view("cprj_11111111111111111111111111", archived_at="2026-01-02T03:04:05Z"),
    "null-at": view(archived_at=None),
    "zero-at": view(archived_at="0001-01-01T00:00:00Z"),
    "junk-at": view(archived_at="yes"),
    "bare": json.dumps({"archived": True}),
    "html": "<html>bad gateway</html>",
    "empty": "",
    "unauth": err("invalid token"),
    "not-owner": err("only the project owner may do this", "collab_not_owner"),
    "audience": err("collab_audience_refused"),
    "caller": err("request refused", "collab_caller_refused"),
    "not-found": err("collab: not found", "collab_project_not_found"),
    "no-route": err("not_found"),
    "invalid": err("exactly one of title or archived:true is required", "collab_invalid"),
    "is-archived": err("collab: project is archived", "collab_project_archived"),
    "store": err("the collaboration store is unavailable", "collab_store_unavailable"),
    "dark": err("connect_unavailable"),
    "limited": err("too many requests", "collab_rate_limited"),
}

def serve(name, is_proxy):
    class H(BaseHTTPRequestHandler):
        def handle_any(self):
            data = self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode()
            auth = self.headers.get("Authorization")
            kind = "noauth" if not auth else ("auth" if auth == "Bearer " + TOKEN else "badauth")
            log = os.path.join(work, name + ".log")
            with open(log, "a") as f:
                f.write("%s %s %s %s %s\n" % (self.command, self.path, self.headers.get("Host"), kind, data or "-"))
            status, body = "502", "html"
            if not is_proxy:
                with open(log) as f:
                    n = len(f.read().splitlines())
                with open(os.path.join(work, "plan")) as f:
                    plan = f.read().splitlines()
                status, body = plan[n - 1].split() if n <= len(plan) else ("599", "empty")
            if status == "drop":
                self.close_connection = True
                return
            payload = BODIES[body].encode()
            cut = status == "cut"
            self.send_response(200 if cut else int(status))
            self.send_header("Content-Length", str(len(payload) + (10 if cut else 0)))
            if status == "302":
                self.send_header("Location", "/elsewhere")
            self.end_headers()
            self.wfile.write(payload)
            if cut:
                self.close_connection = True
        do_GET = do_PATCH = do_POST = handle_any
        def log_message(self, *args):
            pass
    return ThreadingHTTPServer(("127.0.0.1", 0), H)

target, proxy = serve("target", False), serve("proxy", True)
threading.Thread(target=proxy.serve_forever, daemon=True).start()
with open(os.path.join(work, "ports.tmp"), "w") as f:
    f.write("%d %d\n" % (target.server_port, proxy.server_port))
os.rename(os.path.join(work, "ports.tmp"), os.path.join(work, "ports"))
target.serve_forever()
PY

ID="cprj_00000000000000000000000000"
SECRET="throwaway-$$-token"
printf '%s\n' "$SECRET" >"$WORK/token"
python3 -I "$WORK/stubs.py" "$WORK" "$ID" &
STUB_PID=$!
for _ in $(seq 1 100); do [ -f "$WORK/ports" ] && break; sleep 0.1; done
[ -f "$WORK/ports" ] || { echo "FAIL  the stubs did not start" >&2; exit 1; }
read -r TARGET_PORT PROXY_PORT <"$WORK/ports"
PROXY="http://127.0.0.1:${PROXY_PORT}"
BASE="http://127.0.0.1:${TARGET_PORT}"

# A curl in front of the real one that records every argument.
mkdir "$WORK/bin" "$WORK/home" "$WORK/home-proxy" "$WORK/home-connect"
REAL_CURL="$(command -v curl)"
printf '#!/usr/bin/env bash\nprintf "%%s\\n" "$@" >>"%s/argv.log"\nexec "%s" "$@"\n' "$WORK" "$REAL_CURL" >"$WORK/bin/curl"
chmod +x "$WORK/bin/curl"
printf 'proxy = "%s"\n' "$PROXY" >"$WORK/home-proxy/.curlrc"
printf 'connect-to = "::127.0.0.1:%s"\n' "$PROXY_PORT" >"$WORK/home-connect/.curlrc"

FAILED=0
ok() { printf 'ok    %s\n' "$1"; }
bad() { FAILED=1; printf 'FAIL  %s\n' "$1"; sed 's/^/        | /' "$WORK/out"; }

# run PLAN ARG...: PLAN is the target's answers, one "status body" per ";".
# EXTRA_ENV (an array) adds environment settings. Sets RC, SENT.
EXTRA_ENV=()
run() {
  local plan="$1"; shift
  printf '%s\n' "$plan" | tr ';' '\n' | sed 's/^ *//' >"$WORK/plan"
  : >"$WORK/target.log"; : >"$WORK/proxy.log"; : >"$WORK/argv.log"
  env -u no_proxy -u NO_PROXY -u http_proxy -u https_proxy -u HTTPS_PROXY -u all_proxy -u ALL_PROXY -u CURL_HOME \
    HOME="$WORK/home" PATH="$WORK/bin:$PATH" ${EXTRA_ENV[@]+"${EXTRA_ENV[@]}"} \
    "$SCRIPT" "$@" >"$WORK/out" 2>&1
  RC=$?
  SENT="$(awk '{printf "%s%s", sep, $1; sep=" "}' "$WORK/target.log")"
}

STD=(--token-file "$WORK/token" --base "$BASE" --confirm-irreversible)

# expect NAME RC WORD SENT: the last run's status, the first word of its last
# line, and the methods the target saw.
expect() {
  local name="$1" rc="$2" word="$3" sent="$4" last
  last="$(tail -n 1 "$WORK/out")"
  if [ "$RC" != "$rc" ]; then bad "${name}: exit ${RC}, expected ${rc}"; return; fi
  case "$last" in "$word"*) ;; *) bad "${name}: the verdict is not ${word}"; return ;; esac
  if [ "$SENT" != "$sent" ]; then bad "${name}: sent '${SENT}', expected '${sent}'"; return; fi
  if grep -q -F -- "$SECRET" "$WORK/out"; then bad "${name}: the token was printed"; return; fi
  if grep -q -F -- "$SECRET" "$WORK/argv.log"; then bad "${name}: the token was on a curl command line"; return; fi
  ok "$name"
}

# --- success -----------------------------------------------------------------
run "200 open; 200 archived; 200 archived" "$ID" "${STD[@]}"
expect "success: read, archive, read back" 0 ARCHIVED: "GET PATCH GET"
PATH_WANT="/api/v1/collab/projects/${ID}"
if [ "$(cat "$WORK/target.log")" = "GET ${PATH_WANT} connect.mctl.ai auth -
PATCH ${PATH_WANT} connect.mctl.ai auth {\"archived\":true}
GET ${PATH_WANT} connect.mctl.ai auth -" ]; then
  ok "success: route, Host, bearer and body are exactly the documented ones"
else
  cp "$WORK/target.log" "$WORK/out"; bad "success: the requests differ"
fi

# --- nothing is sent ----------------------------------------------------------
# refused NAME ARG...: exit 2 and no request at all.
refused() {
  local name="$1"; shift
  run "200 open; 200 archived; 200 archived" "$@"
  if [ "$RC" = 2 ] && [ ! -s "$WORK/target.log" ] && [ ! -s "$WORK/argv.log" ]; then
    ok "nothing sent: ${name}"
  else
    bad "nothing sent: ${name}: exit ${RC}, sent '${SENT}'"
  fi
}
refused "no confirmation flag" "$ID" --token-file "$WORK/token" --base "$BASE"
refused "no project id" "${STD[@]}"
refused "two project ids" "$ID" "$ID" "${STD[@]}"
refused "an invitation id" "cinv_00000000000000000000000000" "${STD[@]}"
refused "a short id" "cprj_0000000000000000000000000" "${STD[@]}"
refused "a long id" "${ID}0" "${STD[@]}"
refused "a lower case id" "cprj_abcdefghjkmnpqrstvwxyz0000" "${STD[@]}"
refused "a letter outside Crockford base32" "cprj_0000000000000000000000000U" "${STD[@]}"
refused "an id with a path" "${ID}/members/x" "${STD[@]}"
refused "an id with a query" "${ID}?x=1" "${STD[@]}"
refused "an id with a second line" "${ID}
x" "${STD[@]}"
refused "no token file" "$ID" --base "$BASE" --confirm-irreversible
refused "a missing token file" "$ID" --token-file "$WORK/absent" --base "$BASE" --confirm-irreversible
printf 'one\ntwo\n' >"$WORK/two"
refused "a token file of two lines" "$ID" --token-file "$WORK/two" --base "$BASE" --confirm-irreversible
: >"$WORK/blank"
refused "an empty token file" "$ID" --token-file "$WORK/blank" --base "$BASE" --confirm-irreversible
refused "no target" "$ID" --token-file "$WORK/token" --confirm-irreversible
refused "both targets" "$ID" "${STD[@]}" --public
refused "plain http off loopback" "$ID" --token-file "$WORK/token" --base http://host.invalid --confirm-irreversible
refused "a loopback name as a prefix" "$ID" --token-file "$WORK/token" --base http://127.0.0.1.host.invalid --confirm-irreversible
refused "userinfo before another host" "$ID" --token-file "$WORK/token" --base "http://127.0.0.1:1@host.invalid" --confirm-irreversible

# --- the read before ----------------------------------------------------------
run "200 archived" "$ID" "${STD[@]}"
expect "before: already archived, nothing is patched" 4 "ALREADY ARCHIVED:" "GET"
for answer in "401 unauth" "403 audience" "403 caller" "404 not-found"; do
  run "$answer" "$ID" "${STD[@]}"
  expect "before: ${answer} is a refusal" 1 REFUSED: "GET"
done
for answer in "503 dark" "503 store" "500 empty" "502 html" "429 limited" "404 no-route" "404 html" "403 html" \
  "302 empty" "200 html" "200 empty" "200 bare" "200 other-id" "200 null-at" "200 zero-at" "200 junk-at" "cut archived" "drop -"; do
  run "$answer" "$ID" "${STD[@]}"
  expect "before: ${answer} is unknown, nothing is patched" 3 UNKNOWN: "GET"
done

# --- the archive request ------------------------------------------------------
for answer in "400 invalid" "401 unauth" "403 not-owner" "403 caller" "404 not-found"; do
  run "200 open; $answer" "$ID" "${STD[@]}"
  expect "archive: ${answer} is a refusal" 1 REFUSED: "GET PATCH"
done
# Every other answer is unknown, whatever a read afterwards shows.
for answer in "503 dark" "503 store" "500 empty" "502 html" "429 limited" "404 no-route" "403 html" "409 html" \
  "302 empty" "201 archived" "200 html" "200 empty" "200 bare" "200 open" "200 other-id" "200 null-at" \
  "200 junk-at" "200 not-owner" "cut archived" "drop -"; do
  for after in "200 archived" "200 open" "503 store"; do
    run "200 open; $answer; $after" "$ID" "${STD[@]}"
    expect "archive: ${answer}, then ${after}: unknown" 3 UNKNOWN: "GET PATCH GET"
  done
done
run "200 open; 409 is-archived; 200 archived" "$ID" "${STD[@]}"
expect "archive: 409 archived, confirmed by a read" 4 "ALREADY ARCHIVED:" "GET PATCH GET"
for after in "200 open" "503 store" "drop -"; do
  run "200 open; 409 is-archived; $after" "$ID" "${STD[@]}"
  expect "archive: 409 archived, then ${after}: unknown" 3 UNKNOWN: "GET PATCH GET"
done

# --- the read back ------------------------------------------------------------
for after in "200 open" "200 html" "200 empty" "200 other-id" "404 not-found" "401 unauth" "503 store" "cut archived" "drop -"; do
  run "200 open; 200 archived; $after" "$ID" "${STD[@]}"
  expect "read back: success, then ${after}: unknown" 3 UNKNOWN: "GET PATCH GET"
done

# --- the token goes only to the target -----------------------------------------
# The proxy stub must be able to see a request, or its empty log proves nothing.
: >"$WORK/proxy.log"
env -u no_proxy -u NO_PROXY http_proxy="$PROXY" curl -q -s -o /dev/null --max-time 10 "${BASE}/control"
if grep -q '/control' "$WORK/proxy.log"; then
  ok "control: the proxy stub sees a proxied loopback request"
else
  cp "$WORK/proxy.log" "$WORK/out"; bad "control: the proxy stub saw nothing; these cases observe nothing"
fi
# proxy_case NAME BASE ENV...
proxy_case() {
  local name="$1" base="$2"; shift 2
  EXTRA_ENV=("$@")
  run "200 open; 200 archived; 200 archived" "$ID" --token-file "$WORK/token" --base "$base" --confirm-irreversible
  EXTRA_ENV=()
  if [ -s "$WORK/proxy.log" ]; then
    cp "$WORK/proxy.log" "$WORK/out"; bad "${name}: the proxy received a request"
  else
    expect "${name}: all three requests went to the target directly" 0 ARCHIVED: "GET PATCH GET"
  fi
}
proxy_case "http_proxy, 127.0.0.1" "$BASE" http_proxy="$PROXY"
proxy_case "ALL_PROXY, localhost" "http://localhost:${TARGET_PORT}" ALL_PROXY="$PROXY"
proxy_case "curlrc proxy" "$BASE" HOME="$WORK/home-proxy"
proxy_case "curlrc connect-to" "$BASE" HOME="$WORK/home-connect"

# A traced run prints no token either.
printf '200 open\n200 archived\n200 archived\n' >"$WORK/plan"
: >"$WORK/target.log"
env -u http_proxy -u ALL_PROXY -u all_proxy HOME="$WORK/home" bash -x "$SCRIPT" "$ID" "${STD[@]}" >"$WORK/out" 2>&1
if grep -q '^ARCHIVED:' "$WORK/out" && ! grep -q -F -- "$SECRET" "$WORK/out"; then
  ok "bash -x: the token is not traced"
else
  : >"$WORK/out"; bad "bash -x: the run failed or traced the token"
fi

[ "$FAILED" -eq 0 ]
