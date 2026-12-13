"""mctl-api's client address settings match the ingress they describe.

The checks read the real `helm template` render of the bootstrap chart: the
env the admins-mctl-api Application hands to the chart, and the discovery
Service as ArgoCD would apply it.

T1. TRUSTED_EDGE_CIDRS equals the ranges of the Cloudflare origin allowlist
    (which cloudflare-origin-allowlist.yml keeps equal to Cloudflare's list).
T2. TRUSTED_PROXY_HOSTS is exactly the discovery Service's name, and that
    Service is a headless Service of the Traefik pods in namespace traefik
    that also lists pods not yet ready, which already forward requests.
T3. TRUSTED_PROXY_CIDRS is not set at all: a pod address goes stale on the
    next rollout.
T4. The env read above is the one ArgoCD deploys: the chart source has no
    Helm setting besides the inline values, which parameters, valuesObject or
    a values file would override, and no other source configures a tool.

A failed render is a failure, not a skip.

Run: python3 tests/test_mctl_api_client_ip.py   (needs helm)
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
CHART = ROOT / "platform-gitops" / "bootstrap"
ALLOWLIST = ROOT / "infrastructure/k3s-preview/extra-manifests/cloudflare-origin-allowlist.yaml.tpl"
SERVICE = "traefik-proxy-discovery"
NAMESPACE = "traefik"
HOST = f"{SERVICE}.{NAMESPACE}.svc.cluster.local"
# A further source may only point at a directory of manifests.
PLAIN_SOURCE_KEYS = {"repoURL", "targetRevision", "path"}
SELECTOR = {"app.kubernetes.io/name": "traefik", "app.kubernetes.io/instance": "traefik-traefik"}


def render() -> list[dict]:
    out = subprocess.run(["helm", "template", "t", str(CHART), "-f", str(CHART / "values.yaml")],
                         capture_output=True, text=True)
    if out.returncode != 0:
        raise SystemExit(f"FAIL helm template: {out.stderr[-500:]}")
    return [d for d in yaml.safe_load_all(out.stdout) if d]


def one(docs: list[dict], kind: str, name: str) -> dict:
    found = [d for d in docs if d["kind"] == kind and d["metadata"]["name"] == name]
    if len(found) != 1:
        raise SystemExit(f"FAIL {kind} {name}: rendered {len(found)} times")
    return found[0]


def main() -> int:
    failures = []
    docs = render()
    app = one(docs, "Application", "admins-mctl-api")
    spec = app["spec"]
    sources = spec.get("sources", [])
    helm = sources[0].get("helm", {}) if sources else {}
    if ("source" in spec or set(helm) != {"releaseName", "values"}
            or any(set(s) - PLAIN_SOURCE_KEYS for s in sources[1:])):
        failures.append("T4: admins-mctl-api has a source or Helm setting that can override the inline values")
    env = yaml.safe_load(helm["values"])["env"]

    allow = yaml.safe_load(ALLOWLIST.read_text())["spec"]["ipAllowList"]["sourceRange"]
    if sorted(str(env.get("TRUSTED_EDGE_CIDRS", "")).split(",")) != sorted(allow):
        failures.append("T1: TRUSTED_EDGE_CIDRS differs from the origin allowlist")

    if env.get("TRUSTED_PROXY_HOSTS") != HOST:
        failures.append(f"T2: TRUSTED_PROXY_HOSTS is not {HOST}")
    svc = one(docs, "Service", SERVICE)
    spec = svc["spec"]
    if svc["metadata"].get("namespace") != NAMESPACE:
        failures.append(f"T2: the discovery Service is not in namespace {NAMESPACE}")
    if spec.get("clusterIP") != "None" or spec.get("selector") != SELECTOR:
        failures.append("T2: the discovery Service is not a headless Service of the Traefik pods")
    if spec.get("publishNotReadyAddresses") is not True:
        failures.append("T2: the discovery Service drops Traefik pods that are not ready")

    if "TRUSTED_PROXY_CIDRS" in env:
        failures.append("T3: TRUSTED_PROXY_CIDRS is set; pod addresses change on rollout")

    for f in failures:
        print(f"FAIL {f}")
    if not failures:
        print("ok: mctl-api client address settings")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
