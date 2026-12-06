"""NetworkPolicy loki-ingress (monitoring/loki-stack) and its wiring.

The policy lives in infra-components/observability/loki-access and is applied
by the `monitoring` Application. It must select the Loki pod, admit exactly the
listed clients on the HTTP port, and admit the Loki pod itself on every port.

The checks parse the real `helm template` render of the bootstrap chart and of
the loki-stack chart with the values that Application carries:

T1. The directory holds exactly one object: NetworkPolicy monitoring/loki-ingress.
T2. Its spec equals the expected one: selector, policyTypes, two ingress rules,
    exact peers (namespaceSelector AND podSelector in one `from` element, no
    empty selector, no ipBlock) and the port.
T3. The `monitoring` Application has exactly one source for the directory, from
    this repository's main branch, with no filter that could drop the file.
T4. The selector matches the Loki pod the chart renders and no other workload;
    the promtail peer matches the rendered promtail pods; the port is the Loki
    container port and the port every configured client URL uses.
T5. The Grafana and mctl-api peers match the labels this repository uses for
    those pods.
T6. Every place in the bootstrap render that configures a Loki address is a
    known client, so a new one cannot be added without a policy entry.
T7. No other NetworkPolicy in monitoring (repository manifests, bootstrap and
    loki-stack renders) selects the Loki pod: policies are additive.

The loki-stack chart is fetched from its Helm repository. A missing `helm` or a
failed fetch is a failure, not a skip: an unrendered chart proves nothing.

Run: python3 tests/test_loki_ingress_netpol.py   (needs helm and network)
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
BOOTSTRAP = ROOT / "platform-gitops" / "bootstrap"
MANIFESTS = "platform-gitops/infra-components/observability/loki-access"
GITOPS_REPO = "https://github.com/mctlhq/mctl-gitops.git"
NS = "monitoring"
POLICY = "loki-ingress"
PORT = 3100

LOKI = {"app": "loki", "release": "loki-stack"}
PROMTAIL = {"app.kubernetes.io/instance": "loki-stack", "app.kubernetes.io/name": "promtail"}
GRAFANA = {"app.kubernetes.io/instance": "monitoring", "app.kubernetes.io/name": "grafana"}
MCTL_API = {"app.kubernetes.io/name": "mctl-api"}

# Objects of the bootstrap render that configure a Loki address, by (kind, name).
KNOWN_CLIENT_CONFIG = {
    ("Application", "loki-stack"),  # promtail push URL
    ("Application", "admins-mctl-api"),  # LOKI_URL
    ("ConfigMap", "loki-grafana-datasource"),  # Grafana
}
LOKI_ADDRESS = re.compile(
    r"\bloki-stack(?:-headless)?(?:\.monitoring(?:\.svc(?:\.cluster\.local)?)?)?:(\d+)")

failures: list[str] = []


def check(condition: bool, message: str) -> None:
    if not condition:
        failures.append(message)


def die(message: str) -> None:
    for failure in failures:
        print(f"FAIL: {failure}", file=sys.stderr)
    print(f"FAIL: {message}", file=sys.stderr)
    sys.exit(1)


def helm(*args: str, attempts: int = 1) -> list[dict]:
    if not shutil.which("helm"):
        die("helm is not on PATH; the policy was not checked against any render")
    for attempt in range(1, attempts + 1):
        with tempfile.TemporaryDirectory() as cwd:
            out = subprocess.run(["helm", "template", *args], capture_output=True,
                                 text=True, cwd=cwd)
        if out.returncode == 0:
            return [d for d in yaml.safe_load_all(out.stdout) if d]
        if attempt < attempts:
            time.sleep(5 * attempt)
    die(f"helm template {args[0]} {args[1]} failed: {out.stderr.strip()}")


def named(docs: list, kind: str, name: str) -> dict:
    found = [d for d in docs if d.get("kind") == kind and d.get("metadata", {}).get("name") == name]
    if len(found) != 1:
        die(f"expected exactly one {kind} {name} in the render, got {len(found)}")
    return found[0]


def matches(selector: dict, labels: dict) -> bool:
    """Kubernetes label selector semantics; an empty selector matches everything."""
    for key, value in (selector.get("matchLabels") or {}).items():
        if labels.get(key) != value:
            return False
    for expr in selector.get("matchExpressions") or []:
        key, op, values = expr["key"], expr["operator"], expr.get("values") or []
        if op == "In":
            ok = labels.get(key) in values
        elif op == "NotIn":
            ok = labels.get(key) not in values
        elif op == "Exists":
            ok = key in labels
        elif op == "DoesNotExist":
            ok = key not in labels
        else:
            die(f"unknown selector operator {op!r}")
        if not ok:
            return False
    return True


def peer(namespace: str, labels: dict) -> dict:
    return {"namespaceSelector": {"matchLabels": {"kubernetes.io/metadata.name": namespace}},
            "podSelector": {"matchLabels": labels}}


def canonical(items: list) -> list[str]:
    return sorted(json.dumps(i, sort_keys=True) for i in items)


def canonical_rules(rules: list) -> list[str]:
    out = []
    for rule in rules:
        rule = dict(rule)
        if "from" in rule:
            rule["from"] = canonical(rule["from"] or [])
        out.append(rule)
    return canonical(out)


# T1
directory = ROOT / MANIFESTS
files = sorted(p for p in directory.rglob("*") if p.is_file()) if directory.is_dir() else []
objects = [d for p in files for d in yaml.safe_load_all(p.read_text()) if d]
check([(o.get("kind"), o.get("metadata", {}).get("namespace"), o.get("metadata", {}).get("name"))
       for o in objects] == [("NetworkPolicy", NS, POLICY)],
      f"{MANIFESTS} must hold exactly NetworkPolicy {NS}/{POLICY}")
check(all(p.suffix in (".yaml", ".yml") and p.parent == directory for p in files),
      f"{MANIFESTS} must hold only top-level YAML files (Argo CD does not recurse)")

# T2
expected_rules = [
    {"from": [peer(NS, PROMTAIL), peer(NS, GRAFANA), peer("mctl-api", MCTL_API)],
     "ports": [{"protocol": "TCP", "port": PORT}]},
    {"from": [peer(NS, LOKI)]},
]
spec = objects[0].get("spec", {}) if objects else {}
check(set(spec) == {"podSelector", "policyTypes", "ingress"},
      f"spec must carry exactly podSelector, policyTypes and ingress, got {sorted(spec)}")
check(spec.get("podSelector") == {"matchLabels": LOKI},
      f"podSelector must be exactly {LOKI}, got {spec.get('podSelector')!r}")
check(spec.get("policyTypes") == ["Ingress"],
      f"policyTypes must be ['Ingress'], got {spec.get('policyTypes')!r}")
check(canonical_rules(spec.get("ingress") or []) == canonical_rules(expected_rules),
      "ingress rules differ from the expected clients and ports:\n  got "
      f"{json.dumps(spec.get('ingress'), sort_keys=True)}")

# T3
bootstrap = helm("root", str(BOOTSTRAP), "-f", str(BOOTSTRAP / "values.yaml"))
monitoring = named(bootstrap, "Application", "monitoring")
check(monitoring["spec"]["destination"].get("namespace") == NS,
      "the monitoring Application must deploy into monitoring")
sources = [s for s in monitoring["spec"].get("sources") or []
           if str(s.get("path", "")).strip("/") == MANIFESTS]
check(sources == [{"repoURL": GITOPS_REPO, "targetRevision": "main", "path": MANIFESTS}],
      f"the monitoring Application must have exactly one plain source for {MANIFESTS}, got {sources}")

# T4
app = named(bootstrap, "Application", "loki-stack")["spec"]
source = app["source"]
with tempfile.NamedTemporaryFile("w", suffix=".yaml") as values:
    values.write(source["helm"]["values"])
    values.flush()
    chart = helm(source["helm"].get("releaseName", "loki-stack"), source["chart"],
                 "--repo", source["repoURL"], "--version", str(source["targetRevision"]),
                 "--namespace", app["destination"]["namespace"], "-f", values.name,
                 "--skip-tests", attempts=4)
check(app["destination"]["namespace"] == NS, "loki-stack must deploy into monitoring")
workloads = {(d["kind"], d["metadata"]["name"]): d["spec"]["template"] for d in chart
             if d.get("kind") in ("StatefulSet", "DaemonSet", "Deployment", "Job")}
loki_key, promtail_key = ("StatefulSet", "loki-stack"), ("DaemonSet", "loki-stack-promtail")
if loki_key not in workloads or promtail_key not in workloads:
    die(f"the chart no longer renders {loki_key} and {promtail_key}: {sorted(workloads)}")
selector = spec.get("podSelector") or {}
selected = sorted(k for k, t in workloads.items() if matches(selector, t["metadata"].get("labels", {})))
check(selected == [loki_key], f"the policy must select the Loki pod and nothing else, selects {selected}")
admitted = sorted(k for k, t in workloads.items()
                  if matches({"matchLabels": PROMTAIL}, t["metadata"].get("labels", {})))
check(admitted == [promtail_key], f"the promtail peer must match promtail only, matches {admitted}")
check(not workloads[promtail_key]["spec"].get("hostNetwork"),
      "promtail on the host network would not match a pod selector")
loki_ports = {p.get("name"): p["containerPort"]
              for c in workloads[loki_key]["spec"]["containers"] for p in c.get("ports", [])}
check(loki_ports.get("http-metrics") == PORT,
      f"the Loki HTTP container port must be {PORT}, got {loki_ports}")

# T5
grafana_policy = yaml.safe_load(
    (ROOT / "platform-gitops/infra-components/observability/grafana-access/networkpolicy.yaml").read_text())
check(grafana_policy["spec"]["podSelector"] == {"matchLabels": GRAFANA},
      "the Grafana pod labels differ from the ones grafana-ingress selects")
api = named(bootstrap, "Application", "admins-mctl-api")["spec"]
check(api["destination"].get("namespace") == "mctl-api", "mctl-api must deploy into namespace mctl-api")
api_values = [yaml.safe_load(s["helm"]["values"]) for s in api["sources"] if s.get("helm")]
spread = [c.get("labelSelector") for v in api_values for c in v.get("topologySpreadConstraints", [])]
check({"matchLabels": MCTL_API} in spread,
      "the mctl-api pod label differs from the one its topology spread selects")

# T6
seen = {}
for doc in bootstrap:
    ports = LOKI_ADDRESS.findall(yaml.safe_dump(doc, width=10**6))
    if ports:
        seen[(doc["kind"], doc["metadata"]["name"])] = {int(p) for p in ports}
check(set(seen) == KNOWN_CLIENT_CONFIG,
      f"objects configuring a Loki address changed: unexpected {sorted(set(seen) - KNOWN_CLIENT_CONFIG)}, "
      f"missing {sorted(KNOWN_CLIENT_CONFIG - set(seen))}")
check(all(ports == {PORT} for ports in seen.values()),
      f"every configured Loki address must use port {PORT}: {seen}")

# T7
policies = []
for path in sorted((ROOT / "platform-gitops").rglob("*.y*ml")):
    if "templates" in path.parts:  # Helm sources; covered by the renders
        continue
    text = path.read_text()
    if not re.search(r"kind:\s*[\"']?NetworkPolicy\b", text):
        continue
    try:
        docs = [d for d in yaml.safe_load_all(text) if isinstance(d, dict)]
    except yaml.YAMLError as exc:
        # Unreadable is not "selects nothing".
        if re.search(r"namespace:\s*[\"']?monitoring\b", text):
            failures.append(f"{path.relative_to(ROOT)}: unparsable, cannot rule out a policy on Loki ({exc})")
        continue
    policies += [(str(path.relative_to(ROOT)), d) for d in docs if d.get("kind") == "NetworkPolicy"]
policies += [("bootstrap render", d) for d in bootstrap if d.get("kind") == "NetworkPolicy"]
policies += [("loki-stack render", d) for d in chart if d.get("kind") == "NetworkPolicy"]
# A manifest without a namespace lands in its Application's destination.
into_monitoring = set()
for doc in bootstrap:
    if doc.get("kind") != "Application":
        continue
    application = doc.get("spec", {})
    if application.get("destination", {}).get("namespace") == NS:
        for s in application.get("sources") or [application.get("source") or {}]:
            if s.get("path"):
                into_monitoring.add(s["path"].strip("/") + "/")
others = []
for origin, doc in policies:
    meta = doc.get("metadata", {})
    namespace = meta.get("namespace")
    if namespace is None and (origin == "loki-stack render"
                              or origin.startswith(tuple(into_monitoring))):
        namespace = NS
    if namespace != NS or (meta.get("name") == POLICY and origin.startswith(MANIFESTS + "/")):
        continue
    if matches(doc.get("spec", {}).get("podSelector") or {}, LOKI):
        others.append(f"{origin}: {meta.get('name')}")
check(not others, f"another NetworkPolicy also selects the Loki pod and widens access: {others}")

if failures:
    for failure in failures:
        print(f"FAIL: {failure}", file=sys.stderr)
    sys.exit(1)
print(f"loki ingress netpol: {NS}/{POLICY} is a source of the monitoring Application, selects only "
      f"the Loki pod, and admits promtail, Grafana and mctl-api on TCP {PORT} plus the pod itself")
