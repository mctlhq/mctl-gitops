#!/usr/bin/env bash
# Creates the Backblaze B2 side of the off-site copy of the photos.
# Run by the owner, on a trusted machine. Needs: b2, restic, rclone, python3,
# and vault for "prod". See docs/runbooks/photos-pilot.md.
#
#   photos-offsite-setup.sh test   a throwaway bucket: proves that the keys
#                                  allow a backup and a recovery, and do not
#                                  allow a deletion. Then removes the bucket.
#   photos-offsite-setup.sh prod   the real bucket, keys, repository, Vault.
#   photos-offsite-setup.sh owner-password
#                                  a new restic password for the owner, when the
#                                  old one is lost and Vault still works.
#
# Asks for the B2 master key without showing it. Prints no key and no password.
set -euo pipefail
umask 077

mode=${1:-}
case "$mode" in
  test | prod | owner-password) ;;
  *) echo "usage: $0 test|prod|owner-password" >&2; exit 2 ;;
esac
for tool in b2 restic rclone python3; do
  command -v "$tool" > /dev/null || { echo "missing: $tool" >&2; exit 2; }
done
# Settings of the caller for another repository or account would win over the
# ones below, and a check would then prove the wrong thing.
unset "${!RESTIC_@}" "${!RCLONE_@}" "${!B2_@}" "${!AWS_@}" "${!PYTHON@}" VAULT_FORMAT CDPATH

tmp=$(mktemp -d)
# b2 keeps the authorisation in a file. Not in the home directory, and not
# after this script.
export B2_ACCOUNT_INFO="$tmp/b2-owner"
bucket='' pending='' backup_id='' reader_id='' in_vault='' finished=''
cleanup() {
  rc=$?
  trap - EXIT
  # A call that failed can still have done its work. Name it, but never delete
  # what this script does not know to be its own.
  [ -z "$pending" ] || echo "MAY BE LEFT BEHIND in Backblaze: $pending" >&2
  if [ "$mode" = test ] && [ -n "$bucket" ]; then
    echo "Removing the test bucket and its keys"
    export B2_ACCOUNT_INFO="$tmp/b2-owner"
    b2 rm --versions --recursive --bypass-governance --no-progress "b2://$bucket" > /dev/null 2>&1 || true
    left=''
    b2 bucket delete "$bucket" > /dev/null 2>&1 || left=" bucket $bucket"
    for id in $backup_id $reader_id; do
      b2 key delete "$id" > /dev/null 2>&1 || left="$left key $id"
    done
    if [ -n "$left" ]; then
      echo "FAILED: LEFT BEHIND in Backblaze:$left" >&2
      [ "$rc" != 0 ] || rc=1
    elif [ "$rc" = 0 ]; then
      echo "TEST_OK"
    fi
  elif [ -n "$bucket" ] && [ -z "$finished" ]; then
    echo "NOT FINISHED. Look for what is left. In Backblaze: bucket $bucket, keys: ${backup_id:-none} ${reader_id:-none}. In Vault: ${in_vault:-nothing}" >&2
  fi
  rm -rf "$tmp"
  exit "$rc"
}
trap cleanup EXIT

fail() { echo "FAILED: $1" >&2; exit 1; }
ok() { echo "ok: $1"; }
# Words of a refusal only. Not "403": a full storage cap answers with that too,
# and a random bucket name can contain it. Not the option "--...-retention".
denied='unauthori[sz]ed|access ?denied|not entitled|not authorized|not allowed for this auth token|forbidden|(^|[^-])retention|object lock'
# The command must be refused, and refused for lack of permission: a typo or a
# network error is not proof of protection.
refused() {
  what=$1
  shift
  if "$@" > "$tmp/out" 2>&1; then fail "$what was allowed"; fi
  grep -qiE "$denied" "$tmp/out" ||
    { tail -n 5 "$tmp/out" >&2; fail "$what failed, but not for lack of permission"; }
  ok "refused: $what"
}
master_id='' master_key='' again=''
secret() {
  # shellcheck disable=SC2229
  read -rsp "$2: " "$1"
  echo
  [ -n "${!1}" ] || fail "empty input"
}
# Puts what a restore needs, except the password, into the clipboard.
restore_kit() {
  printf 'Photos off-site copy: restore kit\nRESTIC_REPOSITORY=%s\nAWS_DEFAULT_REGION=%s\nAWS_ACCESS_KEY_ID=%s\nAWS_SECRET_ACCESS_KEY=%s\nRunbook: mctl-gitops docs/runbooks/photos-pilot.md\n' \
    "$RESTIC_REPOSITORY" "$region" "$reader_id" "$reader_key" | pbcopy
  echo
  echo "The restore kit is in the clipboard. Paste it into your password manager,"
  read -rp "next to the restic password. Then press Enter to clear the clipboard. " _
  printf '' | pbcopy
}
random() { python3 -c 'import secrets; print(secrets.token_hex(int(__import__("sys").argv[1])))' "$1"; }

# A policy or a role that somebody made for something else stays as it is.
policy_free() {
  if vault policy read photos-offsite > "$tmp/vault" 2>&1; then fail "the Vault policy photos-offsite exists already"; fi
  grep -qi 'no policy named' "$tmp/vault" || { cat "$tmp/vault" >&2; fail "cannot tell whether the policy exists"; }
}
role_free() {
  if vault read auth/kubernetes/role/photos-offsite > "$tmp/vault" 2>&1; then fail "the Vault role photos-offsite exists already"; fi
  grep -qi 'no value found' "$tmp/vault" || { cat "$tmp/vault" >&2; fail "cannot tell whether the role exists"; }
}

if [ "$mode" = prod ]; then
  command -v vault > /dev/null || fail "missing: vault"
  vault token lookup > /dev/null 2>&1 || fail "no Vault session"
  # Find a missing right now, not after a bucket exists that nobody can shorten.
  for path in sys/policies/acl/photos-offsite auth/kubernetes/role/photos-offsite \
    secret/data/backups/photos-offsite; do
    vault token capabilities "$path" | grep -qE 'root|create' ||
      fail "this Vault session may not write $path"
  done
  # Never replace the credentials of an existing copy.
  if vault kv metadata get secret/backups/photos-offsite > "$tmp/vault" 2>&1; then
    fail "secret/backups/photos-offsite exists already"
  fi
  grep -qi 'no value found' "$tmp/vault" || { cat "$tmp/vault" >&2; fail "cannot tell whether the secret exists"; }
  policy_free
  role_free
  policy=$(cd "$(dirname "$0")/.." && pwd)/infrastructure/k3s-preview/cluster-bootstrap/vault-config/vault-policy-photos-offsite.hcl
  [ -f "$policy" ] || fail "missing: $policy"
fi

if [ "$mode" = owner-password ]; then
  command -v pbcopy > /dev/null || fail "missing: pbcopy"
  field() { vault kv get -field="$1" secret/backups/photos-offsite; }
  reader_id=$(field reader-key-id) reader_key=$(field reader-key)
  region=$(field region) RESTIC_REPOSITORY=$(field repository)
  cluster_password=$(field password)
  AWS_ACCESS_KEY_ID=$(field backup-key-id) AWS_SECRET_ACCESS_KEY=$(field backup-key)
  for value in "$reader_id" "$reader_key" "$region" "$RESTIC_REPOSITORY" \
    "$cluster_password" "$AWS_ACCESS_KEY_ID" "$AWS_SECRET_ACCESS_KEY"; do
    [ -n "$value" ] || fail "cannot read secret/backups/photos-offsite. Is the Vault session valid?"
  done
  export RESTIC_REPOSITORY AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY
  export AWS_DEFAULT_REGION=$region RESTIC_CACHE_DIR="$tmp/cache"
  owner_password=$(random 20)
  printf %s "$owner_password" | pbcopy
  echo "A new restic password is in the clipboard."
  read -rp "Save it in your password manager, then press Enter to clear the clipboard. " _
  printf '' | pbcopy
  # Only a password that comes back out of the password manager is a saved one.
  again=''
  while [ "$again" != "$owner_password" ]; do
    read -rsp "Now copy it from the password manager and paste it here (not shown): " again
    echo
    [ "$again" = "$owner_password" ] || echo "That is not the saved password. Try again, or stop with Ctrl-C."
  done
  printf %s "$owner_password" > "$tmp/owner-password"
  RESTIC_PASSWORD=$cluster_password restic key add --quiet \
    --user owner --host owner --new-password-file "$tmp/owner-password" > /dev/null
  RESTIC_PASSWORD=$owner_password restic snapshots --no-lock --quiet > /dev/null ||
    fail "the new password does not open the repository"
  ok "the new password opens the repository"
  restore_kit
  echo "OWNER_PASSWORD_OK"
  exit 0
fi

secret master_id "B2 master keyID (not shown)"
secret master_key "B2 master applicationKey (not shown)"
B2_APPLICATION_KEY_ID=$master_id B2_APPLICATION_KEY=$master_key b2 account authorize > /dev/null ||
  fail "Backblaze refused the master key"
unset master_id master_key
endpoint=$(b2 account get | python3 -c 'import json,sys; print(json.load(sys.stdin)["s3endpoint"])')
region=$(printf %s "$endpoint" | sed -E 's#^https?://s3\.([a-z0-9-]+)\..*#\1#')
case "$region" in
  eu-central-*) ok "the account is in $region" ;;
  *) fail "the account is in $region, not in EU Central. The region of an account cannot be changed" ;;
esac

if [ "$mode" = prod ]; then
  echo
  echo "This creates a bucket that keeps every file for 30 days. Nobody can shorten that."
  read -rp "Type yes to go on: " answer
  [ "$answer" = yes ] || fail "stopped before any change"
  retention_mode=compliance retention='30 days'
  secret owner_password "Your restic password, from your password manager (not shown)"
  secret again "The same again"
  [ "$owner_password" = "$again" ] || fail "the two do not match"
  [ "${#owner_password}" -ge 20 ] || fail "use at least 20 characters"
else
  retention_mode=governance retention='1 days'
  owner_password=$(random 16)
fi
cluster_password=$(random 32)

name="mctl-$mode-$(random 8)"
pending="bucket $name"
b2 bucket create --file-lock-enabled \
  --lifecycle-rule '{"daysFromHidingToDeleting": 1, "daysFromUploadingToHiding": 1, "fileNamePrefix": "photos/locks/"}' \
  "$name" allPrivate > /dev/null
bucket=$name pending=''
if [ "$mode" = test ]; then
  # Two versions from before the retention, so no lock protects them: only the
  # missing permission can stop the backup key from deleting these.
  for i in 1 2; do
    echo "$i" > "$tmp/probe"
    b2 file upload --no-progress "$bucket" "$tmp/probe" unlocked/probe > /dev/null
  done
fi
b2 bucket update --default-retention-mode "$retention_mode" \
  --default-retention-period "$retention" "$bucket" > /dev/null
b2 bucket get "$bucket" | python3 -c '
import json, sys
def need(good, why): good or sys.exit(str(why))
b, mode = json.load(sys.stdin), sys.argv[1]
days = {"compliance": 30, "governance": 1}[mode]
r = b["defaultRetention"]
need(b["bucketType"] == "allPrivate", "the bucket is not private")
need(b["isFileLockEnabled"] is True, "Object Lock is off")
need(r["mode"] == mode and r["period"] == {"duration": days, "unit": "days"}, r)
rules = b["lifecycleRules"]
need([x["fileNamePrefix"] for x in rules] == ["photos/locks/"], rules)
' "$retention_mode" || fail "the bucket is not as ordered"
ok "bucket: private, Object Lock, $retention_mode, $retention"

pending="key photos-$mode-backup"
b2 key create --bucket "$bucket" "photos-$mode-backup" \
  listBuckets,readBuckets,listFiles,readFiles,writeFiles > "$tmp/backup"
read -r backup_id backup_key < "$tmp/backup"
pending="key photos-$mode-reader"
b2 key create --bucket "$bucket" "photos-$mode-reader" \
  listBuckets,readBuckets,listFiles,readFiles > "$tmp/reader"
read -r reader_id reader_key < "$tmp/reader"
pending=''
b2 key list --long | python3 -c '
import sys
def need(good, why): good or sys.exit(str(why))
want = {sys.argv[1]: {"listBuckets", "readBuckets", "listFiles", "readFiles", "writeFiles"},
        sys.argv[2]: {"listBuckets", "readBuckets", "listFiles", "readFiles"}}
for line in sys.stdin:
    f = line.split()
    if f and f[0] in want:
        got = set(f[-1].split(","))
        need(f[2] == sys.argv[3], "the key is not limited to the bucket")
        need(got == want.pop(f[0]), got)
need(not want, "a key is not listed")
' "$backup_id" "$reader_id" "$bucket" || fail "the keys do not have the ordered permissions"
ok "keys: the backup key and the reader key cannot delete"

export RESTIC_REPOSITORY="s3:$endpoint/$bucket/photos" RESTIC_CACHE_DIR="$tmp/cache"
as_backup() { AWS_DEFAULT_REGION=$region AWS_ACCESS_KEY_ID=$backup_id AWS_SECRET_ACCESS_KEY=$backup_key "$@"; }
as_reader() { AWS_DEFAULT_REGION=$region AWS_ACCESS_KEY_ID=$reader_id AWS_SECRET_ACCESS_KEY=$reader_key "$@"; }
RESTIC_PASSWORD=$owner_password as_backup restic init --quiet
printf %s "$cluster_password" > "$tmp/cluster-password"
RESTIC_PASSWORD=$owner_password as_backup restic key add --quiet \
  --user backup --host photos-cluster --new-password-file "$tmp/cluster-password" > /dev/null
RESTIC_PASSWORD=$owner_password as_reader restic snapshots --no-lock --quiet > /dev/null ||
  fail "your password does not open the repository"
RESTIC_PASSWORD=$cluster_password as_reader restic snapshots --no-lock --quiet > /dev/null ||
  fail "the cluster password does not open the repository"
ok "repository: opens with your password and with the one for the cluster"

if [ "$mode" = prod ]; then
  # The secret first: of two runs at once, -cas=0 lets only one go on. Vault has
  # no such option for a policy or a role, so look again right before writing.
  policy_free
  role_free
  in_vault=secret/backups/photos-offsite
  BI=$backup_id BK=$backup_key RI=$reader_id RK=$reader_key RG=$region \
    RP=$RESTIC_REPOSITORY PW=$cluster_password python3 -c '
import json, os
names = {"backup-key-id": "BI", "backup-key": "BK", "reader-key-id": "RI",
         "reader-key": "RK", "region": "RG", "repository": "RP", "password": "PW"}
print(json.dumps({k: os.environ[v] for k, v in names.items()}))
' | vault kv put -cas=0 secret/backups/photos-offsite - > /dev/null
  policy_free
  in_vault="$in_vault, policy photos-offsite"
  vault policy write photos-offsite "$policy" > /dev/null
  role_free
  in_vault="$in_vault, role photos-offsite"
  vault write auth/kubernetes/role/photos-offsite \
    bound_service_account_names=photos-offsite \
    bound_service_account_namespaces=photos \
    policies=photos-offsite ttl=1h > /dev/null
  finished=1
  ok "Vault: policy, role and secret"
  if command -v pbcopy > /dev/null; then
    restore_kit
  else
    echo "Take the reader key from Vault into your password manager." >&2
  fi
  echo "SETUP_OK"
  exit 0
fi

# --- test: a backup, an attack with the backup key, a recovery ---
versions() { B2_ACCOUNT_INFO="$tmp/b2-owner" b2 ls --versions --recursive --json "b2://$bucket/$1" |
  python3 -c 'import json,sys; print(sum(f["action"] == "upload" for f in json.load(sys.stdin)))'; }
has_versions() {
  seen=$(versions "$1") || fail "the versions cannot be listed"
  [ "$seen" = "$2" ] || fail "$3"
}
remote() {
  RCLONE_CONFIG=/dev/null RCLONE_CONFIG_B_TYPE=s3 RCLONE_CONFIG_B_PROVIDER=Other \
    RCLONE_CONFIG_B_ENDPOINT=$endpoint RCLONE_CONFIG_B_REGION=$region \
    RCLONE_CONFIG_B_ENV_AUTH=true RCLONE_CONFIG_B_NO_CHECK_BUCKET=true rclone "$@"
}
mkdir "$tmp/files"
python3 -c '
import os, sys
for i in range(8):
    open(f"{sys.argv[1]}/f{i}", "wb").write(os.urandom(3_000_000))
' "$tmp/files"
export RESTIC_PASSWORD=$cluster_password
(cd "$tmp" && as_backup restic backup --quiet --host photos files)
echo second > "$tmp/files/f8"
(cd "$tmp" && as_backup restic backup --quiet --host photos files)
as_reader restic check --no-lock --quiet --read-data > /dev/null || fail "the check with the reader key"
ok "two backups, read back in full with the reader key"
as_reader remote lsf -R --files-only "B:$bucket/photos" > "$tmp/visible" || fail "the bucket cannot be listed"
grep -qx config "$tmp/visible" || fail "the listing does not show the repository"
rc=0
grep -q '^locks/' "$tmp/visible" || rc=$?
# 1 is "no such line", anything above is a listing that could not be read.
[ "$rc" = 1 ] || fail "restic could not remove its lock files, or the listing cannot be read"
ok "no lock file is left visible"
refused "a write with the reader key" as_reader restic backup --quiet "$tmp/files/f8"

before=$(versions photos/data) || fail "the versions cannot be listed"
has_versions unlocked 2 "the two unlocked versions are not there"
[ "$before" -gt 0 ] || fail "no stored data is visible"
sleep 3
moment=$(date -u +%Y-%m-%dT%H:%M:%SZ)
sleep 3
B2_ACCOUNT_INFO="$tmp/b2-backup" B2_APPLICATION_KEY_ID=$backup_id \
  B2_APPLICATION_KEY=$backup_key b2 account authorize > /dev/null
b2_backup() { B2_ACCOUNT_INFO="$tmp/b2-backup" b2 "$@"; }
refused "deleting an unlocked version, B2 API" b2_backup rm --versions --recursive --no-progress --fail-fast "b2://$bucket/unlocked"
refused "changing the retention" b2_backup bucket update --default-retention-mode none "$bucket"
refused "changing the lifecycle" b2_backup bucket update --lifecycle-rule '{"daysFromHidingToDeleting": 1, "fileNamePrefix": ""}' "$bucket"
as_backup remote delete "B:$bucket/photos" || fail "hiding, which restic needs"
echo junk | as_backup remote rcat "B:$bucket/photos/config"
# rclone can end with 0 although every single deletion was refused. The proof is
# the refusal in its log, and the number of versions that are still there.
for path in unlocked photos; do
  as_backup remote backend cleanup-hidden "B:$bucket/$path" > "$tmp/out" 2>&1 || true
  grep -qiE "$denied" "$tmp/out" ||
    { tail -n 5 "$tmp/out" >&2; fail "no refusal seen for deleting versions in $path, S3 API"; }
done
has_versions unlocked 2 "the backup key can delete an unlocked version, S3 API"
ok "refused: deleting an unlocked version, S3 API"
# Seen in a listing that worked: an error of restic could also be a timeout.
as_reader remote lsf -R --files-only "B:$bucket/photos" > "$tmp/visible" || fail "the bucket cannot be listed"
printf 'config\n' | cmp -s - "$tmp/visible" || fail "the attack did not hide everything, so it proves nothing"
has_versions photos/data "$before" "stored data is gone"
ok "everything hidden with the backup key, no stored version lost"
refused "deleting a locked version as the account owner" b2 rm --versions --recursive --no-progress --fail-fast "b2://$bucket/photos/data"

as_reader remote copy --s3-version-at "$moment" "B:$bucket/photos" "$tmp/repo"
export RESTIC_REPOSITORY="$tmp/repo" RESTIC_PASSWORD=$owner_password
restic check --quiet --read-data > /dev/null || fail "the recovered repository"
restic restore latest --quiet --target "$tmp/restore" --verify > /dev/null
diff -r "$tmp/files" "$tmp/restore/files" || fail "the restored files differ"
ok "recovered as of $moment and restored, byte for byte"
# cleanup prints TEST_OK once the test bucket and its keys are gone.
