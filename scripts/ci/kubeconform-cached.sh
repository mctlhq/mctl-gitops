#!/usr/bin/env bash
# kubeconform with a schema cache and retries for failed schema downloads.
#
# .github/actions/setup-kubeconform installs this as `kubeconform`. Only a
# download failure is retried; an invalid manifest or a missing schema fails at
# once. When the attempts run out the last result stands, so a schema that could
# not be read is still a failure. Pass "-" to validate stdin.
set -euo pipefail

bin=${KUBECONFORM_BIN:?}
cache=${KUBECONFORM_CACHE:?}
attempts=${KUBECONFORM_ATTEMPTS:-4}
delay=${KUBECONFORM_RETRY_DELAY:-10}
# Written when the attempts run out. The job is red from then on, so its later
# calls try once: waiting again for each of 40 services would hold the merge
# queue for an hour.
gave_up="$cache.gave-up"
if [ -e "$gave_up" ]; then attempts=1; fi

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir -p "$cache"

stdin=/dev/null
for arg in "$@"; do
  if [ "$arg" = "-" ]; then
    cat > "$work/stdin"
    stdin="$work/stdin"
  fi
done

for ((n = 1; ; n++)); do
  rc=0
  "$bin" -cache "$cache" "$@" < "$stdin" > "$work/out" 2> "$work/err" || rc=$?
  retry=0
  if [ "$rc" -ne 0 ] && grep -qE 'failed downloading schema|error while downloading schema|failed parsing schema from' "$work/out" "$work/err"; then
    if [ "$n" -lt "$attempts" ]; then retry=1; else touch "$gave_up"; fi
  fi
  if [ "$retry" -eq 0 ]; then
    cat "$work/out"
    cat "$work/err" >&2
    exit "$rc"
  fi
  echo "::warning::kubeconform could not download a schema (attempt $n of $attempts), retrying in ${delay}s" >&2
  sleep "$delay"
  delay=$((delay * 2))
done
