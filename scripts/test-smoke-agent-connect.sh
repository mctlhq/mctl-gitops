#!/usr/bin/env bash
# Regression test of scripts/smoke-agent-connect.sh --token-file: a token sent
# to a loopback base over plain http must go there directly, whatever proxy the
# environment or a curlrc names. Two local stubs, a generated throwaway token,
# no network beyond loopback. Needs curl and python3.
set -u

HERE="$(cd "$(dirname "$0")" && pwd)"
WORK="$(mktemp -d)"
STUB_PID=""
cleanup() {
  if [ -n "$STUB_PID" ]; then kill "$STUB_PID" 2>/dev/null; wait "$STUB_PID" 2>/dev/null; fi
  rm -rf "$WORK"
}
trap cleanup EXIT

# One process, two listeners. Each appends "METHOD target auth|noauth" to its
# own log. The target answers tools/list with the M1 tools; the proxy answers
# 502, so nothing it sees can turn a check green.
cat >"$WORK/stubs.py" <<'PY'
import json, os, sys, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

work, tools = sys.argv[1], sys.argv[2].split()

def serve(name, is_proxy):
    class H(BaseHTTPRequestHandler):
        def handle_any(self):
            self.rfile.read(int(self.headers.get("Content-Length") or 0))
            with open(os.path.join(work, name + ".log"), "a") as f:
                f.write("%s %s %s\n" % (self.command, self.path,
                        "auth" if self.headers.get("Authorization") else "noauth"))
            ok = not is_proxy and self.command == "POST" and self.path == "/mcp"
            body = json.dumps({"jsonrpc": "2.0", "id": 1, "result": {
                "tools": [{"name": t} for t in tools]}}).encode() if ok else b""
            self.send_response(200 if ok else (502 if is_proxy else 404))
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        do_GET = do_POST = handle_any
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

TOOLS="mctl_check_collab_access mctl_create_collab_project mctl_get_collab_identity
mctl_get_collab_project mctl_leave_collab_project mctl_list_collab_grants
mctl_list_collab_invitations mctl_list_collab_projects mctl_request_collab_grant
mctl_request_collab_invitation mctl_revoke_collab_grant"
python3 -I "$WORK/stubs.py" "$WORK" "$TOOLS" &
STUB_PID=$!
for _ in $(seq 1 100); do [ -f "$WORK/ports" ] && break; sleep 0.1; done
[ -f "$WORK/ports" ] || { echo "FAIL  the stubs did not start" >&2; exit 1; }
read -r TARGET_PORT PROXY_PORT <"$WORK/ports"
PROXY="http://127.0.0.1:${PROXY_PORT}"

FAILED=0
ok() { printf 'ok    %s\n' "$1"; }
bad() { FAILED=1; printf 'FAIL  %s\n' "$1"; }

printf 'throwaway-%s\n' "$$" >"$WORK/token"
mkdir "$WORK/home"
printf 'proxy = "%s"\n' "$PROXY" >"$WORK/home/.curlrc"
mkdir "$WORK/home-connect"
printf 'connect-to = "::127.0.0.1:%s"\n' "$PROXY_PORT" >"$WORK/home-connect/.curlrc"

# The proxy stub must be able to see a request, or its empty log proves nothing.
env -u no_proxy -u NO_PROXY http_proxy="$PROXY" curl -q -s -o /dev/null --max-time 10 \
  "http://127.0.0.1:${TARGET_PORT}/control"
if grep -q '/control' "$WORK/proxy.log" 2>/dev/null; then
  ok "control: the proxy stub sees a proxied loopback request"
else
  bad "control: the proxy stub saw nothing; this test observes nothing"
fi

# run_case NAME BASE ENV...: run the smoke with the given proxy settings. The
# GET checks carry no token and may follow a curlrc: only a request with
# Authorization counts against the connect-to case. The smoke as a whole is red
# (the stub serves only /mcp); only the tools check and the two logs are judged.
run_case() {
  local name="$1" base="$2"; shift 2
  : >"$WORK/proxy.log"; : >"$WORK/target.log"
  env -u no_proxy -u NO_PROXY -u http_proxy -u https_proxy -u HTTPS_PROXY -u all_proxy -u ALL_PROXY -u CURL_HOME "$@" \
    "$HERE/smoke-agent-connect.sh" --expect ready --base "$base" --token-file "$WORK/token" >"$WORK/out" 2>&1
  if grep -q "${LEAK:-.}" "$WORK/proxy.log"; then
    bad "${name}: the proxy received $(wc -l <"$WORK/proxy.log" | tr -d ' ') request(s), $(grep -c ' auth$' "$WORK/proxy.log") with Authorization"
  else
    ok "${name}: the proxy received nothing it must not"
  fi
  if grep -q -x 'POST /mcp auth' "$WORK/target.log" && grep -q '^ok    connect /mcp tools/list' "$WORK/out"; then
    ok "${name}: the tools check reached the target directly"
  else
    bad "${name}: the tools check did not reach the target"
  fi
}

run_case "http_proxy, 127.0.0.1" "http://127.0.0.1:${TARGET_PORT}" http_proxy="$PROXY"
run_case "ALL_PROXY, localhost" "http://localhost:${TARGET_PORT}" ALL_PROXY="$PROXY"
run_case "curlrc proxy" "http://127.0.0.1:${TARGET_PORT}" HOME="$WORK/home"
# --noproxy does not cover connect-to; only ignoring the curlrc does.
LEAK=' auth$' run_case "curlrc connect-to" "http://127.0.0.1:${TARGET_PORT}" HOME="$WORK/home-connect"

[ "$FAILED" -eq 0 ]
