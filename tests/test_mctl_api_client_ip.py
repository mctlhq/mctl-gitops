"""mctl-api's client address settings match the ingress they describe.

The checks read the real `helm template` render of the bootstrap chart: the
env the admins-mctl-api Application hands to the chart, and the discovery
Service as ArgoCD would apply it.

T1. The Cloudflare origin allowlist is, as a whole document, the expected
    Middleware with Cloudflare's ranges as listed here, and TRUSTED_EDGE_CIDRS
    holds exactly the same ranges. (cloudflare-origin-allowlist.yml compares
    the allowlist with Cloudflare's published list.)
T2. TRUSTED_PROXY_HOSTS is exactly the discovery Service's name, and that
    Service is, as a whole document, the expected one: a headless Service of
    the Traefik pods in namespace traefik that also lists pods not yet ready,
    which already forward requests.
T3. TRUSTED_PROXY_CIDRS is set to the empty string: a pod address goes
    stale on the next rollout, and an explicit env entry is what stops a
    Secret or ConfigMap loaded through envFrom from supplying one. A missing
    or null entry would let it.
T4. The env read above is the one ArgoCD deploys. The admins-mctl-api
    Application is, as a whole document, the expected one (only the inline
    values and the chart's full commit id are free), and the further source's
    directory holds exactly the expected files and objects, so nothing there
    can replace the chart's Deployment.

Every comparison is exact, types included (1 is not true), and a key given
twice, a merge key or a non-string key is an error, so any other change fails
until it is also made here, deliberately. Object schemas in the directory are kubeconform's job.

A failed render is a failure, not a skip.

Run: python3 tests/test_mctl_api_client_ip.py   (needs helm)
"""
from __future__ import annotations

import json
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
EXTRA_PATH = "platform-gitops/infra-components/mctl-platform/mctl-api"


def ignore(kind: str, name: str) -> dict:
    return {"kind": kind, "name": name, "jsonPointers": ["/data"]}


# The whole Application, without helm.values and the chart's targetRevision.
APPLICATION = {
    "apiVersion": "argoproj.io/v1alpha1",
    "kind": "Application",
    "metadata": {"name": "admins-mctl-api", "namespace": "argocd"},
    "spec": {
        "project": "platform",
        "sources": [
            {"repoURL": "https://github.com/mctlhq/mctl-api.git", "path": "helm",
             "helm": {"releaseName": "mctl-api"}},
            {"repoURL": "https://github.com/mctlhq/mctl-gitops.git",
             "targetRevision": "main", "path": EXTRA_PATH},
        ],
        "ignoreDifferences": [
            ignore("Secret", "mctl-api-oidc-zitadel"),
            ignore("Secret", "mctl-api-zitadel-hook"),
            ignore("Secret", "mctl-api-orchestrator-devloop"),
            ignore("ConfigMap", "mctl-api-orchestrator-devloop-ids"),
            ignore("Secret", "mctl-api-collab-ui"),
            ignore("ConfigMap", "mctl-api-c2-machine-ids"),
            {"group": "external-secrets.io", "kind": "ExternalSecret",
             "jqPathExpressions": [".metadata.annotations", ".spec.target.deletionPolicy", ".status"]},
        ],
        "destination": {"server": "https://kubernetes.default.svc", "namespace": "mctl-api"},
        "syncPolicy": {
            "automated": {"prune": True, "selfHeal": True},
            "syncOptions": ["CreateNamespace=true", "ApplyOutOfSyncOnly=true",
                            "ServerSideApply=true", "RespectIgnoreDifferences=true"],
            "retry": {"limit": 5, "backoff": {"duration": "5s", "factor": 2, "maxDuration": "3m"}},
        },
    },
}
DISCOVERY = {
    "apiVersion": "v1",
    "kind": "Service",
    "metadata": {"name": SERVICE, "namespace": NAMESPACE},
    "spec": {
        "clusterIP": "None",
        "publishNotReadyAddresses": True,
        "selector": {"app.kubernetes.io/name": "traefik",
                     "app.kubernetes.io/instance": "traefik-traefik"},
        "ports": [{"name": "websecure", "port": 8443, "protocol": "TCP"}],
    },
}
# The further source: file -> (kind, name) of each object, in order.
EXTRA_OBJECTS = {
    "c2-machine-users.yaml": [("ConfigMap", "mctl-api-c2-machine-ids"),
                              ("Role", "zitadel-iac-c2-machine-users"),
                              ("RoleBinding", "zitadel-iac-c2-machine-users")],
    "collab-ui.yaml": [("Secret", "mctl-api-collab-ui"),
                       ("Role", "zitadel-iac-collab-ui"),
                       ("RoleBinding", "zitadel-iac-collab-ui")],
    "oidc-zitadel.yaml": [("Secret", "mctl-api-oidc-zitadel"),
                          ("Role", "zitadel-iac-oidc-client"),
                          ("RoleBinding", "zitadel-iac-oidc-client")],
    "orchestrator-devloop.yaml": [("Secret", "mctl-api-orchestrator-devloop"),
                                  ("ConfigMap", "mctl-api-orchestrator-devloop-ids"),
                                  ("Role", "zitadel-iac-orchestrator-devloop"),
                                  ("RoleBinding", "zitadel-iac-orchestrator-devloop")],
    "zitadel-hook.yaml": [("Secret", "mctl-api-zitadel-hook"),
                          ("Role", "zitadel-iac-zitadel-hook"),
                          ("RoleBinding", "zitadel-iac-zitadel-hook")],
}
# kind -> (apiVersion, the keys it has besides apiVersion, kind and metadata).
SHAPES = {
    "ConfigMap": ("v1", set()),
    "Secret": ("v1", {"type"}),
    "Role": ("rbac.authorization.k8s.io/v1", {"rules"}),
    "RoleBinding": ("rbac.authorization.k8s.io/v1", {"roleRef", "subjects"}),
}


# Cloudflare's ranges, pinned: a peer trusted as the edge chooses the recorded
# client IP, so no other range may appear on either side. When Cloudflare
# changes its list, change it here too.
CLOUDFLARE = [
    "173.245.48.0/20", "103.21.244.0/22", "103.22.200.0/22", "103.31.4.0/22", "141.101.64.0/18",
    "108.162.192.0/18", "190.93.240.0/20", "188.114.96.0/20", "197.234.240.0/22", "198.41.128.0/17",
    "162.158.0.0/15", "104.16.0.0/13", "104.24.0.0/14", "172.64.0.0/13", "131.0.72.0/22",
    "2400:cb00::/32", "2606:4700::/32", "2803:f800::/32", "2405:b500::/32", "2405:8100::/32",
    "2a06:98c0::/29", "2c0f:f248::/32",
]
# The whole origin Middleware. Any other field (ipStrategy would make Traefik
# match on X-Forwarded-For) fails.
MIDDLEWARE = {
    "apiVersion": "traefik.io/v1alpha1",
    "kind": "Middleware",
    "metadata": {"name": "cloudflare-origin", "namespace": "traefik",
                 "labels": {"app.kubernetes.io/part-of": "mctl-platform",
                            "mctl.me/component": "origin-allowlist"}},
    "spec": {"ipAllowList": {"sourceRange": CLOUDFLARE}},
}


class StrictLoader(yaml.SafeLoader):
    """Refuses mappings this loader could read differently from the deployer.

    SafeLoader keeps the last of two equal keys, a merge key ("<<") brings in
    values that a second merge or a later key silently overrides, and a key
    that is not a string (1, true) can turn into the same name as a string
    key. Nothing the test reads needs any of these.
    """

    def construct_mapping(self, node, deep=False):
        for k, _ in node.value:
            if k.tag != "tag:yaml.org,2002:str" or k.value == "<<":
                raise SystemExit(f"FAIL a merge key or a non-string key at {k.start_mark}")
        keys = [k.value for k, _ in node.value]
        if len(keys) != len(set(keys)):
            raise SystemExit(f"FAIL a key is given twice in the mapping at {node.start_mark}")
        return super().construct_mapping(node, deep)


def load_all(text: str) -> list:
    return list(yaml.load_all(text, Loader=StrictLoader))


def same(a, b) -> bool:
    """Equality that keeps types apart: Python's == takes 1 for True."""
    return json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)


def render() -> list[dict]:
    out = subprocess.run(["helm", "template", "t", str(CHART), "-f", str(CHART / "values.yaml")],
                         capture_output=True, text=True)
    if out.returncode != 0:
        raise SystemExit(f"FAIL helm template: {out.stderr[-500:]}")
    # Only an empty document is skipped: `{}` is a document a template emitted.
    return [d for d in load_all(out.stdout) if d is not None]


def one(docs: list[dict], kind: str, namespace: str, name: str) -> dict:
    found = [d for d in docs if d["kind"] == kind and d["metadata"]["name"] == name
             and d["metadata"].get("namespace") == namespace]
    if len(found) != 1:
        raise SystemExit(f"FAIL {kind} {name}: rendered {len(found)} times")
    return found[0]


def extra_directory_problems(directory: Path) -> list[str]:
    """How the further source's directory differs from the expected objects."""
    names = sorted(f.name for f in directory.iterdir() if f.name != ".DS_Store")
    if names != sorted(EXTRA_OBJECTS):
        return [f"holds {names}, expected {sorted(EXTRA_OBJECTS)}"]
    problems = []
    for name, objects in EXTRA_OBJECTS.items():
        # Only an empty document is skipped: `[]` or `0` are not.
        docs = [d for d in load_all((directory / name).read_text()) if d is not None]
        if len(docs) != len(objects):
            problems.append(f"{name} holds {len(docs)} documents, expected {len(objects)}")
            continue
        for d, (kind, obj) in zip(docs, objects):
            version, keys = SHAPES[kind]
            metadata = {"name": obj, "labels": {"app.kubernetes.io/name": "mctl-api",
                                                "app.kubernetes.io/component": Path(name).stem}}
            if not (isinstance(d, dict)
                    and set(d) == keys | {"apiVersion", "kind", "metadata"}
                    and (d["apiVersion"], d["kind"], d["metadata"]) == (version, kind, metadata)
                    and d.get("type", "Opaque") == "Opaque"):
                problems.append(f"{name}: not the expected {kind} {obj}")
    return problems


def main() -> int:
    failures = []
    docs = render()
    app = one(docs, "Application", "argocd", "admins-mctl-api")
    chart = app["spec"]["sources"][0]
    values = chart["helm"].pop("values")
    revision = chart.pop("targetRevision")
    if not same(app, APPLICATION):
        failures.append("T4: admins-mctl-api differs from the expected Application")
    # All zeros is git's null object id. Whether a commit exists is not checked.
    if (not isinstance(revision, str) or re.fullmatch(r"[0-9a-f]{40}", revision) is None
            or revision == "0" * 40):
        failures.append("T4: the chart is not pinned to a full commit id")
    failures += [f"T4: {EXTRA_PATH}: {p}" for p in extra_directory_problems(ROOT / EXTRA_PATH)]
    # Exactly one document: a later one can be merged over the first.
    documents = load_all(values)
    if len(documents) != 1:
        raise SystemExit(f"FAIL T3: the inline values hold {len(documents)} documents, expected 1")
    env = documents[0]["env"]

    allowed = [d for d in load_all(ALLOWLIST.read_text()) if d is not None]
    if len(allowed) != 1:
        raise SystemExit(f"FAIL T1: the allowlist holds {len(allowed)} documents, expected 1")
    if not same(allowed[0], MIDDLEWARE):
        failures.append("T1: the origin allowlist Middleware differs from the expected one")
    edge = env.get("TRUSTED_EDGE_CIDRS")
    if not isinstance(edge, str) or sorted(edge.split(",")) != sorted(CLOUDFLARE):
        failures.append("T1: TRUSTED_EDGE_CIDRS differs from Cloudflare's ranges")

    if env.get("TRUSTED_PROXY_HOSTS") != HOST:
        failures.append(f"T2: TRUSTED_PROXY_HOSTS is not {HOST}")
    if not same(one(docs, "Service", NAMESPACE, SERVICE), DISCOVERY):
        failures.append("T2: the discovery Service differs from the expected one")

    if env.get("TRUSTED_PROXY_CIDRS") != "":
        failures.append("T3: TRUSTED_PROXY_CIDRS is not set to the empty string")

    for f in failures:
        print(f"FAIL {f}")
    if not failures:
        print("ok: mctl-api client address settings")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
