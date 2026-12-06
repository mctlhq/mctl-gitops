#!/usr/bin/env bash
# Guard for the #3280 hard rule: Cloudflare edge steering classifies slowness
# only. It must never suppress, inhibit or downgrade an alert on failing public
# requests. Fails when, in the Alertmanager config of monitoring.yaml:
#   1. any inhibit_rules block mentions the steering signal or class names, or
#   2. a public-failure alert (or PublicAccessOutage / ServiceOutage) is routed
#      to "null", except the dated shadow entry (SHADOW_ALLOW in the checker).
# --selftest proves both the reject and the accept paths.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
FILE="${AM_CONFIG_FILE:-$ROOT/platform-gitops/bootstrap/templates/observability/monitoring.yaml}"

check() {
  python3 -I - "$1" <<'PY'
import re, sys
lines = open(sys.argv[1]).read().splitlines()
PROTECTED = {"PublicEndpointDown", "MctlApiDown", "ServiceUnavailable",
             "PlatformWebEndpointDown", "MctlAliceDown",
             "PublicAccessOutage", "ServiceOutage"}
# Shadow window for the new classes only, dated 2026-12-06. The follow-up that
# routes them to telegram (task 11 of #3280) must delete this entry.
SHADOW_ALLOW = {"PublicAccessOutage|ServiceOutage"}
bad = []

def indent(s):
    return len(s) - len(s.lstrip())

for i, l in enumerate(lines):
    # 1. inhibit_rules: the indented block under the key.
    if re.match(r"\s*inhibit_rules\s*:", l):
        blk = []
        for m in lines[i + 1:]:
            if m.strip() and not m.lstrip().startswith("#") and indent(m) <= indent(l):
                break
            blk.append(m)
        if re.search(r"cf_edge_off_region|EdgeDegradation|cf-edge-colo|class", "\n".join(blk)):
            bad.append(f"line {i+1}: inhibit_rules references the steering signal or class labels")
    # 2. a route to "null": inspect its alertname matcher.
    if re.match(r'\s*-\s*receiver:\s*"?null"?\s*$', l):
        for m in lines[i + 1:]:
            if m.strip() and not m.lstrip().startswith("#") and re.match(r"\s*-\s*receiver:", m):
                break
            mm = re.search(r'alertname\s*=~?\s*"([^"]+)"', m)
            if mm:
                expr = mm.group(1)
                hit = set(expr.split("|")) & PROTECTED
                if hit and expr not in SHADOW_ALLOW:
                    bad.append(f"line {i+1}: {sorted(hit)} routed to null")
                break

for b in bad:
    print(f"::error::{b}")
sys.exit(1 if bad else 0)
PY
}

if [ "${1:-}" = "--selftest" ]; then
  d=$(mktemp -d)
  rc=0
  printf 'routes:\n  - receiver: "null"\n    matchers:\n      - alertname = "PublicEndpointDown"\n' >"$d/a"
  printf 'inhibit_rules:\n  - source_matchers:\n      - alertname = "EdgeDegradation"\n' >"$d/b"
  printf 'routes:\n  - receiver: "null"\n    matchers:\n      - alertname =~ "PublicAccessOutage|ServiceOutage"\n  - receiver: "null"\n    matchers:\n      - alertname = "EdgeDegradation"\n' >"$d/ok"
  for f in a b; do
    if check "$d/$f" >/dev/null 2>&1; then echo "self-test FAILED: fixture $f was accepted" >&2; rc=1; fi
  done
  check "$d/ok" >/dev/null 2>&1 || { echo "self-test FAILED: accept fixture rejected" >&2; rc=1; }
  [ "$rc" -eq 0 ] && echo "self-test ok"
  exit "$rc"
fi

check "$FILE"
