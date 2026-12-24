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
  if [ "$rc" -eq 0 ] || [ "$n" -ge "$attempts" ] \
      || ! grep -qE 'failed downloading schema|error while downloading schema|failed parsing schema from' "$work/out" "$work/err"; then
    cat "$work/out"
    cat "$work/err" >&2
    exit "$rc"
  fi
  echo "::warning::kubeconform could not download a schema (attempt $n of $attempts), retrying in ${delay}s" >&2
  sleep "$delay"
  delay=$((delay * 2))
done
