#!/usr/bin/env bash
# Stage 1 of the Agent Connect dark release
# (docs/runbooks/agent-connect-dark-release.md): create the Vault entry that the
# `mctl-collab-db-creds` and `mctl-api-collab-db` ExternalSecrets read.
#
#   secret/platform/mctl-api/collab-database
#       username = mctl_collab
#       password = <48 hex characters, generated here>
#
# The password is generated on this machine, piped straight into `vault kv put`
# on stdin, and never printed, never put on a command line, never written to a
# file. Hex is deliberate: COLLAB_DB_URL embeds it without percent-encoding, and
# a `/`, `#` or `@` would make the URL unparsable (mctl-api#1252).
#
# Create-only: `-cas=0` makes Vault refuse the write if the entry already exists,
# so a second run cannot overwrite a password that the database role already
# uses. Rotation is a different procedure and is not done here.
#
# Needs a Vault token with write access to secret/platform/mctl-api/*. Log in
# first, with the admin token kept out of the transcript:
#   VAULT_ADDR=https://secrets.mctl.ai vault login -no-print -method=oidc -path=mctl
#
# Usage: scripts/create-collab-db-vault-secret.sh
#        VAULT_ADDR=http://127.0.0.1:PORT scripts/create-collab-db-vault-secret.sh   # test
set -uo pipefail

export VAULT_ADDR="${VAULT_ADDR:-https://secrets.mctl.ai}"
MOUNT="secret"
KVPATH="platform/mctl-api/collab-database"

command -v vault >/dev/null 2>&1 || { echo "vault CLI is required" >&2; exit 2; }
command -v openssl >/dev/null 2>&1 || { echo "openssl is required" >&2; exit 2; }
command -v python3 >/dev/null 2>&1 || { echo "python3 is required" >&2; exit 2; }

echo "Vault: ${VAULT_ADDR}"
vault token lookup >/dev/null 2>&1 || {
  echo "No valid Vault token. Log in first:" >&2
  echo "  VAULT_ADDR=${VAULT_ADDR} vault login -no-print -method=oidc -path=mctl" >&2
  exit 1
}

# Refuse to continue when the entry exists, or when that cannot be told. Only
# Vault's own "no value found" answer means absent; any other failure (403,
# network error, wrong mount) stops here instead of falling through to the write.
if EXISTING="$(vault kv metadata get -mount="$MOUNT" "$KVPATH" 2>&1)"; then
  echo "REFUSED: ${MOUNT}/${KVPATH} already exists. Nothing was changed." >&2
  exit 1
elif ! printf '%s' "$EXISTING" | grep -q "No value found"; then
  echo "REFUSED: could not tell whether ${MOUNT}/${KVPATH} exists. Nothing was changed. Vault said:" >&2
  printf '%s\n' "$EXISTING" | sed 's/^/  /' >&2
  exit 1
fi

PW="$(openssl rand -hex 24)" || { echo "could not generate a password" >&2; exit 1; }
[ "${#PW}" -eq 48 ] || { echo "generated password has an unexpected length" >&2; exit 1; }

# `password=-` reads the value from stdin; the output is metadata only, and it
# is parsed for the version number instead of being shown.
if ! OUT="$(printf '%s' "$PW" | vault kv put -mount="$MOUNT" -cas=0 -format=json "$KVPATH" username=mctl_collab password=- 2>&1)"; then
  unset PW
  echo "FAILED: vault kv put did not succeed (nothing is known to be written):" >&2
  printf '%s\n' "$OUT" | sed 's/^/  /' >&2
  exit 1
fi
unset PW

VERSION="$(printf '%s' "$OUT" | python3 -c 'import json,sys; print(json.load(sys.stdin)["data"]["version"])' 2>/dev/null)" || VERSION="?"
echo "created ${MOUNT}/${KVPATH} (version ${VERSION})"

# Verify by reading back, again without showing the password: the username is
# not secret; for the password only its shape is reported.
USER_READ="$(vault kv get -mount="$MOUNT" -field=username "$KVPATH" 2>/dev/null)" || USER_READ="?"
SHAPE="$(vault kv get -mount="$MOUNT" -field=password "$KVPATH" 2>/dev/null | python3 -c '
import re, sys
v = sys.stdin.read().strip()
print("48 hex characters" if re.fullmatch(r"[0-9a-f]{48}", v) else "UNEXPECTED SHAPE (length %d)" % len(v))
' 2>/dev/null)" || SHAPE="?"
echo "username: ${USER_READ}"
echo "password: ${SHAPE}"
[ "$USER_READ" = "mctl_collab" ] && [ "$SHAPE" = "48 hex characters" ] || { echo "VERIFY FAILED: do not merge the PR; investigate" >&2; exit 1; }
echo "done. Next: merge the stage 1 PR (mctlhq/mctl-gitops#3192) through the merge queue."
