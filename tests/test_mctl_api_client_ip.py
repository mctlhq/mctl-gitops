"""mctl-api's client address settings match the ingress they describe.

The checks read the real `helm template` render of the bootstrap chart: the
env the admins-mctl-api Application hands to the chart, and the discovery
Service as ArgoCD would apply it.

T1. TRUSTED_EDGE_CIDRS equals the ranges of the Cloudflare origin allowlist
    (which cloudflare-origin-allowlist.yml keeps equal to Cloudflare's list).
T2. TRUSTED_PROXY_HOSTS is exactly the discovery Service's name, and that
    Service is a headless Service of the Traefik pods in namespace traefik
    that also lists pods not yet ready, which already forward requests.
T3. TRUSTED_PROXY_CIDRS is set to the empty string: a pod address goes
    stale on the next rollout, and an explicit env entry is what stops a
    Secret or ConfigMap loaded through envFrom from supplying one. A missing
    or null entry would let it.
T4. The env read above is the one ArgoCD deploys. The first source is the
    helm directory of the mctl-api repository at a full commit id, with no
    Helm setting besides the inline values, which parameters, valuesObject or
    a values file would override. The only other source is this repository's
    mctl-api directory on main, holding only .yaml files whose documents are
    mappings of the kinds listed below: a later source's Deployment of the
    same name would replace the chart's. No ignoreDifferences rule covers a
    Deployment, which would keep the live env in place of this one.

A failed render is a failure, not a skip.

Run: python3 tests/test_mctl_api_client_ip.py   (needs helm)
"""
from __future__ import annotations

import re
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
CHART_REPO = "https://github.com/mctlhq/mctl-api.git"
CHART_PATH = "helm"
EXTRA_PATH = "platform-gitops/infra-components/mctl-platform/mctl-api"
EXTRA_SOURCE = {"repoURL": "https://github.com/mctlhq/mctl-gitops.git",
                "targetRevision": "main", "path": EXTRA_PATH}
# Files that would make ArgoCD build the directory instead of reading it.
BUILD_FILES = {"kustomization.yaml", "kustomization.yml", "Kustomization", "Chart.yaml"}
# A new kind is added here deliberately. No workload, and no List to carry one.
EXTRA_KINDS = {"ConfigMap", "Role", "RoleBinding", "Secret"}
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


def chart_source_ok(source: dict) -> bool:
    return (set(source) == {"repoURL", "targetRevision", "path", "helm"}
            and source["repoURL"] == CHART_REPO
            and source["path"] == CHART_PATH
            and re.fullmatch(r"[0-9a-f]{40}", str(source["targetRevision"])) is not None
            and set(source["helm"]) == {"releaseName", "values"})


def extra_directory_problems(directory: Path) -> list[str]:
    """What in the further source's directory could replace the chart's env."""
    problems = []
    entries = sorted(f for f in directory.iterdir() if f.name != ".DS_Store")
    if not entries:
        problems.append("no manifest found")
    for f in entries:
        # ArgoCD also renders .json and .jsonnet, which are not read here.
        if not f.is_file() or f.suffix != ".yaml":
            problems.append(f"{f.name} is not a .yaml file")
        elif f.name in BUILD_FILES:
            problems.append(f"{f.name} turns the directory into a build")
        else:
            for d in yaml.safe_load_all(f.read_text()):
                # Only an empty document is skipped: `[]` or `0` are not.
                if d is None:
                    continue
                if not isinstance(d, dict):
                    problems.append(f"{f.name} holds a document that is not a mapping")
                elif d.get("kind") not in EXTRA_KINDS:
                    problems.append(f"{f.name} holds a {d.get('kind')}")
    return problems


def main() -> int:
    failures = []
    docs = render()
    app = one(docs, "Application", "admins-mctl-api")
    spec = app["spec"]
    sources = spec.get("sources", [])
    helm = sources[0].get("helm", {}) if sources else {}
    if ("source" in spec or not sources or not chart_source_ok(sources[0])
            or sources[1:] != [EXTRA_SOURCE]):
        failures.append("T4: admins-mctl-api has a source or Helm setting that can override the inline values")
    if any(rule.get("kind") in {"Deployment", "*"} for rule in spec.get("ignoreDifferences", [])):
        failures.append("T4: admins-mctl-api ignores differences on a Deployment")
    failures += [f"T4: {EXTRA_PATH}: {p}" for p in extra_directory_problems(ROOT / EXTRA_PATH)]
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

    if env.get("TRUSTED_PROXY_CIDRS") != "":
        failures.append("T3: TRUSTED_PROXY_CIDRS is not set to the empty string")

    for f in failures:
        print(f"FAIL {f}")
    if not failures:
        print("ok: mctl-api client address settings")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
