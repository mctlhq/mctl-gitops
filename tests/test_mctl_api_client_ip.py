"""mctl-api's client address settings match the ingress they describe.

T1. TRUSTED_EDGE_CIDRS equals the ranges of the Cloudflare origin allowlist
    (which cloudflare-origin-allowlist.yml keeps equal to Cloudflare's list).
T2. TRUSTED_PROXY_HOSTS names the headless Service of the Traefik pods.
T3. No fixed Traefik pod address is left in TRUSTED_PROXY_CIDRS.

Run: python3 tests/test_mctl_api_client_ip.py
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
API = ROOT / "platform-gitops/bootstrap/templates/mctl-platform/mctl-api.yaml"
DISCOVERY = ROOT / "platform-gitops/bootstrap/templates/core-infra/traefik-proxy-discovery.yaml"
ALLOWLIST = ROOT / "infrastructure/k3s-preview/extra-manifests/cloudflare-origin-allowlist.yaml.tpl"


def env_values(name: str) -> list[str]:
    # The template is not YAML before Helm renders it, so read the line.
    return re.findall(rf'^\s+{name}: "([^"]*)"\s*$', API.read_text(), re.M)


def main() -> int:
    failures = []

    allow = yaml.safe_load(ALLOWLIST.read_text())["spec"]["ipAllowList"]["sourceRange"]
    edge = env_values("TRUSTED_EDGE_CIDRS")
    if len(edge) != 1 or sorted(edge[0].split(",")) != sorted(allow):
        failures.append("T1: TRUSTED_EDGE_CIDRS differs from the origin allowlist")

    svc = yaml.safe_load(DISCOVERY.read_text())
    want = f'{svc["metadata"]["name"]}.{svc["metadata"]["namespace"]}.svc.cluster.local'
    if env_values("TRUSTED_PROXY_HOSTS") != [want]:
        failures.append(f"T2: TRUSTED_PROXY_HOSTS is not {want}")
    spec = svc["spec"]
    if (spec.get("clusterIP") != "None"
            or spec.get("selector", {}).get("app.kubernetes.io/name") != "traefik"):
        failures.append("T2: the discovery Service is not a headless Service of Traefik")

    if env_values("TRUSTED_PROXY_CIDRS"):
        failures.append("T3: TRUSTED_PROXY_CIDRS pins pod addresses that change on rollout")

    for f in failures:
        print(f"FAIL {f}")
    if not failures:
        print("ok: mctl-api client address settings")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
