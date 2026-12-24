#!/usr/bin/env bash
# Read-only listing of Secret annotation METADATA for scripts/check-live-reflector-drift.py.
# Writes nothing to the cluster. Needs KUBECONFIG pointing at the target cluster, kubectl, curl and python3.
#
# Secret data is never requested. `kubectl get` has no metadata-only output for annotations (it fetches the full
# objects, data included), so the one Secret request goes through `kubectl proxy` with an Accept header that
# allows ONLY PartialObjectMetadataList. An API server that cannot answer in that form refuses (406); it has no
# permission to fall back to full objects, and a reply of any other kind is rejected here. The proxy listens on a
# unix socket in a private directory, serves GET /api/v1/secrets and nothing else, and is stopped on exit.
# The API still requires the RBAC right to list Secrets. Annotations can themselves hold sensitive text (for
# example last-applied-configuration): the reply stays in memory and only the six fields below are written out.
#
# Output: a header "#CLUSTER context=<c> server=<s>" naming the cluster the rows came from (the checker
# refuses a listing whose identity it was not told to expect), then rows
# ns|name|allowed|auto|reflects|auto-reflects|reflected-version|reflected-at, then a trailer "#END rows=N".
# On any failure (kubectl, HTTP status, cut or paginated reply, unexpected shape) the exit code is non-zero and
# NO header or trailer is printed (the checker reads that as UNKNOWN). All kubectl calls are pinned to the one
# context that was read first.
set -u
ctx=$(kubectl config current-context) || exit $?
srv=$(kubectl --context "$ctx" config view --minify -o 'jsonpath={.clusters[0].cluster.server}') || exit $?
case "$ctx$srv" in
  ""|*[[:space:]]*) echo "collector: empty or whitespace-containing context/server name" >&2; exit 1 ;;
esac

dir=$(mktemp -d) || exit 1      # mode 0700: only this user can reach the socket
proxy=
# shellcheck disable=SC2329  # called by the EXIT trap
cleanup() {
  if [ -n "$proxy" ]; then kill "$proxy" 2>/dev/null; wait "$proxy" 2>/dev/null; fi
  rm -rf "$dir"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

kubectl --context "$ctx" proxy --unix-socket="$dir/s" --accept-paths='^/api/v1/secrets$' \
  --reject-methods='^(POST|PUT|PATCH|DELETE)$' >/dev/null &
proxy=$!
tries=0
until [ -S "$dir/s" ]; do
  if ! kill -0 "$proxy" 2>/dev/null; then
    wait "$proxy"; rc=$?; proxy=
    echo "collector: kubectl proxy exited before serving (rc $rc)" >&2
    [ "$rc" -ne 0 ] || rc=1
    exit "$rc"
  fi
  tries=$((tries + 1))
  if [ "$tries" -gt 300 ]; then echo "collector: kubectl proxy did not start in 30 s" >&2; exit 1; fi
  sleep 0.1
done

# No limit= parameter: the server returns the whole list in one reply. A continue token is refused below.
reply=$(curl -q --silent --show-error --fail --noproxy '*' --max-time 120 --unix-socket "$dir/s" \
  -H 'Accept: application/json;as=PartialObjectMetadataList;g=meta.k8s.io;v=v1' \
  http://localhost/api/v1/secrets) || exit $?

# Turns the reply into rows. Anything it cannot read completely is an error, never a shorter list or an empty
# field. Messages name the problem and never quote the reply.
to_rows=$(cat <<'PY'
import json, sys
P = "reflector.v1.k8s.emberstack.com/"
KEYS = ("reflection-allowed", "reflection-auto-enabled", "reflects", "auto-reflects", "reflected-version", "reflected-at")
def refuse(why): sys.exit("collector: " + why)
def field(v, what):
    if not isinstance(v, str): refuse(what + " is not a string")
    # "|" separates fields and a line break separates rows: such a value could forge or hide a row
    if "|" in v or not v.isprintable(): refuse(what + " contains a separator or control character")
    return v
try: doc = json.load(sys.stdin)
except ValueError: refuse("reply is not complete JSON")
if not isinstance(doc, dict) or (doc.get("apiVersion"), doc.get("kind")) != ("meta.k8s.io/v1", "PartialObjectMetadataList"):
    refuse("reply is not a PartialObjectMetadataList")
meta, items = doc.get("metadata"), doc.get("items")
if not isinstance(meta, dict) or not isinstance(items, list): refuse("reply has no list metadata or no items")
if meta.get("continue") or meta.get("remainingItemCount"): refuse("reply is one page of a longer list")
for it in items:
    if not isinstance(it, dict) or it.get("kind") != "PartialObjectMetadata" or set(it) - {"apiVersion", "kind", "metadata"}:
        refuse("an item is not metadata only")
    md = it.get("metadata")
    if not isinstance(md, dict) or not md.get("namespace") or not md.get("name"): refuse("an item has no namespace or name")
    an = md.get("annotations", {})
    if not isinstance(an, dict): refuse("an item has unreadable annotations")
    print("|".join([field(md["namespace"], "a namespace"), field(md["name"], "a name")]
                   + [field(an.get(P + k, ""), "annotation " + k) for k in KEYS]))
PY
)
out=$(printf '%s' "$reply" | python3 -I -c "$to_rows") || exit $?
printf '#CLUSTER context=%s server=%s\n' "$ctx" "$srv"
printf '%s\n' "$out"
printf '#END rows=%s\n' "$(printf '%s\n' "$out" | grep -c . || true)"
