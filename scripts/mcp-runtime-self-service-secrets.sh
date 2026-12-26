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
# A secret that was already there may hold only some of them.
for user in owner runtime publisher; do
  vault kv get -mount=secret -field="$user-password" mcp-runtime/database >/dev/null \
    || { echo "secret/mcp-runtime/database has no $user-password" >&2; exit 1; }
done

vault policy write mcp-runtime-store vault-policy-mcp-runtime-store.hcl >/dev/null
vault write auth/kubernetes/role/mcp-runtime-store \
  bound_service_account_names=mcp-store-eso \
  bound_service_account_namespaces=mctl-mcp-runtime,platform-db \
  policies=mcp-runtime-store ttl=1h >/dev/null

openssl genpkey -algorithm ed25519 -out "$dir/key.pem" 2>/dev/null \
  || { echo "this openssl has no Ed25519" >&2; exit 1; }
openssl pkey -in "$dir/key.pem" -pubout -outform DER -out "$dir/pub.der"
[ "$(wc -c <"$dir/pub.der")" -eq 44 ] || { echo "unexpected public key" >&2; exit 1; }
tail -c 32 "$dir/pub.der" | base64 | tr -d '\n' >"$dir/public"

vault policy write mcp-runtime-grant-signer vault-policy-mcp-runtime-grant-signer.hcl >/dev/null
vault write auth/kubernetes/role/mcp-runtime-grant-signer \
  bound_service_account_names=grant-signer-eso \
  bound_service_account_namespaces=mctl-mcp-runtime \
  policies=mcp-runtime-grant-signer ttl=1h >/dev/null
# The public half is stored beside the key, so that a second run can show it.
create mcp-runtime/grant-signer private_key=@"$dir/key.pem" public_key=@"$dir/public"

public=$(vault kv get -mount=secret -version="$key_version" -field=public_key mcp-runtime/grant-signer)
[ "${#public}" -eq 44 ] || { echo "the stored public key is not one" >&2; exit 1; }
echo "public key, version $key_version: $public"
