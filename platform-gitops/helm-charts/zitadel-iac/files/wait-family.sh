# Sets TF_VAR_family_users to family data that ESO read from Vault after this
# run started, or ends the run. ESO keeps the old Secret when it cannot read
# Vault (and for a deleted Vault secret), so the data in place when the run
# starts may predate a revocation.
#
# $1 is the mounted Secret zitadel-iac-family. Its synced_at is the Unix time
# of the render, which ESO makes after the Vault read of the same refresh. The
# margin covers the longest that read's response can take (the Vault client
# gives up after 60s) and clock difference between nodes, so a stamp this far
# past the start means a read after the start.
wait_for_fresh_family() {
  margin=90
  timeout=360
  start="$(date +%s)"
  echo "zitadel-iac: waiting for family data read from Vault after this run started (at least ${margin}s)"
  while :; do
    # One revision for both files: the kubelet swaps ..data atomically.
    rev="$(readlink -f "$1/..data")" || rev=""
    stamp="$(cat "$rev/synced_at" 2>/dev/null)" || stamp=""
    case "$stamp" in
      "" | *[!0-9]*) ;;
      *)
        if [ "$stamp" -ge "$((start + margin))" ] && data="$(cat "$rev/family.json" 2>/dev/null)"; then
          TF_VAR_family_users="$data"
          export TF_VAR_family_users
          echo "zitadel-iac: family data was synced $((stamp - start))s after this run started"
          return 0
        fi
        ;;
    esac
    if [ "$(($(date +%s) - start))" -ge "$timeout" ]; then
      echo "zitadel-iac: no family data synced after this run started within ${timeout}s; refusing (see ExternalSecret zitadel/zitadel-iac-family)"
      exit 1
    fi
    sleep 5
  done
}
