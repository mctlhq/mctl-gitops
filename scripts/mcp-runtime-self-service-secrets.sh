#!/usr/bin/env bash
# Creates what self-service publishing of the MCP runtime needs in Vault: the
# passwords of the three database users of the revision store, and the key that
# signs grants for the egress proxy. Run by the owner after `vault login`.
# Nothing secret is printed; the only value in the output is the public key, for
# git. It may be run again: what is already there is kept, never replaced.
# The one argument is the version of the grant key whose public half to print,
# 1 unless it was rotated. It must be the version that the ExternalSecret pins.
# Runbook: docs/runbooks/mcp-runtime-egress.md
set -euo pipefail
key_version=${1:-1}
umask 077
cd "$(dirname "$0")/../infrastructure/k3s-preview/cluster-bootstrap/vault-config"
vault token lookup >/dev/null || { echo "log in to Vault first" >&2; exit 1; }

dir=$(mktemp -d)
trap 'rm -rf "$dir"' EXIT

# Writes a secret only if there is none. Any other failure ends the script.
create() {
  path=$1
  shift
  if vault kv put -mount=secret -cas=0 "$path" "$@" >/dev/null 2>"$dir/error"; then
    echo "created: secret/$path"
  elif grep -q 'check-and-set' "$dir/error"; then
    echo "kept:    secret/$path"
  else
    cat "$dir/error" >&2
    exit 1
  fi
}

# Hex, so that a password needs no escaping in a connection string.
for user in owner runtime publisher; do
  openssl rand -hex 32 | tr -d '\n' >"$dir/$user"
  [ "$(wc -c <"$dir/$user")" -eq 64 ] || { echo "could not make a password" >&2; exit 1; }
done
create mcp-runtime/database \
  owner-password=@"$dir/owner" runtime-password=@"$dir/runtime" publisher-password=@"$dir/publisher"
# A secret that was already there may hold anything. A password goes into a
# connection string as it is, so only what this script would write is accepted.
for user in owner runtime publisher; do
  vault kv get -mount=secret -field="$user-password" mcp-runtime/database >"$dir/stored" \
    || { echo "could not read $user-password of secret/mcp-runtime/database" >&2; exit 1; }
  # 64 bytes, all of them hex. A check that could not run counts as failed.
  size=$(wc -c <"$dir/stored")
  hex=$(LC_ALL=C tr -cd '0-9a-f' <"$dir/stored" | wc -c)
  if [ "$size" -ne 64 ] || [ "$hex" -ne 64 ]; then
    echo "$user-password of secret/mcp-runtime/database is not 64 hex characters" >&2
    exit 1
  fi
done

vault policy write mcp-runtime-store vault-policy-mcp-runtime-store.hcl >/dev/null
vault write auth/kubernetes/role/mcp-runtime-store \
  bound_service_account_names=mcp-store-eso \
  bound_service_account_namespaces=mctl-mcp-runtime,platform-db \
  policies=mcp-runtime-store ttl=1h >/dev/null

openssl genpkey -algorithm ed25519 -out "$dir/key.pem" 2>/dev/null \
  || { echo "this openssl has no Ed25519" >&2; exit 1; }

vault policy write mcp-runtime-grant-signer vault-policy-mcp-runtime-grant-signer.hcl >/dev/null
vault write auth/kubernetes/role/mcp-runtime-grant-signer \
  bound_service_account_names=grant-signer-eso \
  bound_service_account_namespaces=mctl-mcp-runtime \
  policies=mcp-runtime-grant-signer ttl=1h >/dev/null
create mcp-runtime/grant-signer private_key=@"$dir/key.pem"

# Derived from the stored private key, which only passes through the pipe, so
# that the printed key belongs to what the publisher will sign with.
vault kv get -mount=secret -version="$key_version" -field=private_key mcp-runtime/grant-signer \
  | openssl pkey -pubout -outform DER -out "$dir/pub.der" \
  || { echo "version $key_version of secret/mcp-runtime/grant-signer has no usable private_key" >&2; exit 1; }
# The header of an Ed25519 public key. An X25519 key has the same length.
header=$(head -c 12 "$dir/pub.der" | od -An -tx1 | tr -d ' \n')
if [ "$(wc -c <"$dir/pub.der")" -ne 44 ] || [ "$header" != 302a300506032b6570032100 ]; then
  echo "version $key_version of secret/mcp-runtime/grant-signer is not an Ed25519 key" >&2
  exit 1
fi
public=$(tail -c 32 "$dir/pub.der" | base64)
echo "public key, version $key_version: $public"
# The proxy refuses what the publisher signs unless it names this very key, and
# nothing else would say so before the first published call. 3: it does not.
# Anything else but 0: it could not be checked.
proxy=../../../../platform-gitops/infra-components/mctl-platform/mctl-mcp-egress/proxy.yaml
checked=0
python3 -I - "$proxy" "$public" <<'PY' || checked=$?
import json, sys
# The proxy's config is the one block scalar "config.json: |" of its ConfigMap.
lines = open(sys.argv[1]).read().split("\n")
(start,) = [i for i, line in enumerate(lines) if line == "  config.json: |"]
block = []
for line in lines[start + 1:]:
    if line.strip() and not line.startswith("    "):
        break
    block.append(line)
sys.exit(0 if sys.argv[2] in json.loads("\n".join(block))["grants"]["keys"] else 3)
PY
case $checked in
  0) ;;
  3) echo "mctl-mcp-egress/proxy.yaml does not accept this key: put it in grants.keys there and in GRANT_KEYS of tests/test_mcp_runtime_egress.py, then merge" >&2
     exit 1 ;;
  *) echo "could not check this key against mctl-mcp-egress/proxy.yaml" >&2
     exit 1 ;;
esac
