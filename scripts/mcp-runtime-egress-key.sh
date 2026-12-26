#!/usr/bin/env bash
# Creates the key with which the MCP runtime signs its calls to the egress
# proxy. Run by the owner after `vault login`. The private key goes straight to
# Vault and is never printed; the only output is the public key, for git.
#
#   scripts/mcp-runtime-egress-key.sh        first key
#   scripts/mcp-runtime-egress-key.sh 1      rotation; 1 is the current version
#
# Vault refuses the write if the current version is another one, so a second
# run cannot replace a key by accident. Runbook: docs/runbooks/mcp-runtime-egress.md
set -euo pipefail
umask 077
current=${1-0}
case $current in ''|*[!0-9]*|0?*) echo "the argument is the current version" >&2; exit 2 ;; esac
cd "$(dirname "$0")/../infrastructure/k3s-preview/cluster-bootstrap/vault-config"
vault token lookup >/dev/null || { echo "log in to Vault first" >&2; exit 1; }

dir=$(mktemp -d)
trap 'rm -rf "$dir"' EXIT
openssl genpkey -algorithm ed25519 -out "$dir/key.pem" 2>/dev/null \
  || { echo "this openssl has no Ed25519" >&2; exit 1; }
openssl pkey -in "$dir/key.pem" -pubout -outform DER -out "$dir/pub.der"
[ "$(wc -c <"$dir/pub.der")" -eq 44 ] || { echo "unexpected public key" >&2; exit 1; }
# Before the write to Vault: afterwards a failure here would lose the key.
public=$(tail -c 32 "$dir/pub.der" | base64)
[ "${#public}" -eq 44 ] || { echo "could not encode the public key" >&2; exit 1; }

vault policy write mcp-runtime-egress-signer vault-policy-mcp-runtime-egress-signer.hcl >/dev/null
vault write auth/kubernetes/role/mcp-runtime-egress-signer \
  bound_service_account_names=egress-signer-eso \
  bound_service_account_namespaces=mctl-mcp-runtime \
  policies=mcp-runtime-egress-signer ttl=1h >/dev/null
vault kv put -mount=secret -cas="$current" mcp-runtime/egress-signer \
  private_key=@"$dir/key.pem" >/dev/null

echo "version:    $((current + 1))"
echo "public key: $public"
