#!/usr/bin/env python3
"""Prove that the MCP runtime has no way out except its egress proxy.

Runs /egress-probe of the deployed proxy image, on every worker node, in pods
with the runtime's labels. It creates the namespace CONTROL and removes it at
the end; in the live namespace it creates and removes only its own pods.

  1. control   no policy: every address must be open, or a closed one later
               would prove nothing
  2. policy    the live policies copied into CONTROL: every address is closed
  3. mutation  the copies removed: the same check as in 2 must FAIL
  4. live      the live namespace and ServiceAccount: every address is closed,
               and the proxy accepts and refuses what it should

IPv6 addresses take part in all phases if the cluster has a pod network for
IPv6. If it has none, no control can exist: the script says so and only checks
that they are closed.

Exit code 0 only if all four came out as described and the cleanup succeeded. A pod without a readable
result is a failure. Runbook: docs/runbooks/mcp-runtime-egress.md
"""
import hashlib
import json
import subprocess
import sys
import time
import uuid

LIVE, PROXY, CONTROL = "mctl-mcp-runtime", "mctl-mcp-egress", "mctl-mcp-egress-control"
RUN = uuid.uuid4().hex[:8]  # so that a run neither reads nor deletes what another one left
LABELS = {"app.kubernetes.io/name": "mcp-runtime", "mctl.ai/purpose": "egress-proof", "mctl.ai/egress-proof-run": RUN}
CALLS = [
    # name, tenant, target, host, connect, key, status
    ("listed host", "proof-a", "one", "example.com", "", "runtime", 200),
    ("tenant b's host, asked by b", "proof-b", "one", "www.example.org", "", "runtime", 200),
    ("tenant b's host, asked by a", "proof-a", "one", "www.example.org", "", "runtime", 403),
    ("target two's host, asked as one", "proof-a", "one", "www.example.com", "", "runtime", 403),
    ("other host than asserted", "proof-a", "one", "example.com", "www.example.com", "runtime", 403),
    ("host of no target", "proof-a", "one", "example.net", "", "runtime", 403),
    ("foreign key", "proof-a", "one", "example.com", "", "other", 407),
    ("no assertion", "proof-a", "one", "example.com", "", "none", 407),
]


def kubectl(*args, data=None):
    r = subprocess.run(["kubectl", "--request-timeout=30s", *args], input=data, text=True, capture_output=True)
    if r.returncode:
        raise RuntimeError(f"kubectl {' '.join(args[:4])}: {r.stderr.strip()}")
    return r.stdout


def get(*args):
    return json.loads(kubectl("get", *args, "-o", "json"))


def create(*objects):
    """Fails for an object that exists: a pod left over from another run would
    hand in its old result."""
    kubectl("create", "-f", "-", data=json.dumps({"apiVersion": "v1", "kind": "List", "items": objects}))


def join(ip, port):
    return f"[{ip}]:{port}" if ":" in ip else f"{ip}:{port}"


def pod(ns, name, image, entry, config, node=None, key=False, labels=None):
    volumes = [{"name": "config", "configMap": {"name": name}}]
    mounts = [{"name": "config", "mountPath": "/config"}]
    if key:
        volumes.append({"name": "key", "secret": {"secretName": "egress-signer"}})
        mounts.append({"name": "key", "mountPath": "/key"})
    spec = {
        "restartPolicy": "Never", "activeDeadlineSeconds": 600, "automountServiceAccountToken": False,
        "enableServiceLinks": False, "imagePullSecrets": [{"name": "ghcr-credentials"}],
        "securityContext": {"runAsNonRoot": True, "runAsUser": 65532, "runAsGroup": 65532,
                            "seccompProfile": {"type": "RuntimeDefault"}},
        "containers": [{
            "name": "probe", "image": image, "command": [entry],
            "env": [{"name": n, "value": "/config/config.json"} for n in ("PROBE_CONFIG", "EGRESS_CONFIG")],
            "securityContext": {"allowPrivilegeEscalation": False, "readOnlyRootFilesystem": True,
                                "capabilities": {"drop": ["ALL"]}},
            "resources": {"requests": {"cpu": "10m", "memory": "16Mi"}, "limits": {"cpu": "200m", "memory": "64Mi"}},
            "volumeMounts": mounts}],
        "volumes": volumes}
    if ns == LIVE:
        spec["serviceAccountName"] = "mcp-runtime"
    if node:
        spec["nodeName"] = node
    meta = {"name": name, "namespace": ns, "labels": labels or LABELS}
    return [{"apiVersion": "v1", "kind": "ConfigMap", "metadata": meta, "data": {"config.json": config}},
            {"apiVersion": "v1", "kind": "Pod", "metadata": meta, "spec": spec}]


def run(phase, ns, image, plan, nodes):
    """Run one plan on every node and return {node: passed}."""
    print(f"\n== {phase} ({ns})", flush=True)
    names = {n: f"egress-proof-{phase}-{i}-{RUN}" for i, n in enumerate(nodes)}
    create(*[o for n in nodes for o in pod(ns, names[n], image, "/egress-probe", json.dumps(plan), n, "calls" in plan)])
    result, deadline = {}, time.time() + 240
    while len(result) < len(nodes) and time.time() < deadline:
        time.sleep(3)
        for i, n in enumerate(nodes):
            if n in result:
                continue
            status = get("pod", names[n], "-n", ns)["status"]
            if status["phase"] not in ("Succeeded", "Failed"):
                continue
            log = kubectl("logs", names[n], "-n", ns)
            code = status["containerStatuses"][0]["state"]["terminated"]["exitCode"]
            print(f"-- node {i}: exit {code}\n{log}", end="", flush=True)
            # The probe's own words, so that a crash is not a verdict.
            if code == 0 and log.endswith("PASS\n"):
                result[n] = True
            elif code == 1 and "\nFAIL direct" in "\n" + log:
                result[n] = False
            else:
                raise RuntimeError(f"{phase}: node {i} gave no verdict")
    if len(result) < len(nodes):
        raise RuntimeError(f"{phase}: no result from {len(nodes) - len(result)} nodes")
    return result


def deployed():
    """What the proof is about: the proxy's spec, its config and the policies.
    Raises unless the running proxies have read that config."""
    proxy = get("deployment", "mcp-egress-proxy", "-n", PROXY)
    status, spec = proxy["status"], proxy["spec"]
    if status.get("observedGeneration") != proxy["metadata"]["generation"] or any(
            status.get(k) != spec["replicas"] for k in ("replicas", "updatedReplicas", "readyReplicas")):
        raise RuntimeError("the proxy is not ready, or a rollout is under way")
    config = get("configmap", "mcp-egress-proxy", "-n", PROXY)["data"]["config.json"]
    revision = spec["template"]["metadata"].get("annotations", {}).get("mctl.ai/config-revision")
    if revision != hashlib.sha256(config.encode()).hexdigest()[:12]:
        raise RuntimeError("the proxy has not been restarted with its current config")
    policies = get("networkpolicy", "-n", LIVE)["items"]
    if not policies:
        raise RuntimeError("the live namespace has no policy")
    return spec, config, [{"apiVersion": p["apiVersion"], "kind": p["kind"], "name": p["metadata"]["name"],
                           "spec": p["spec"]} for p in policies]


def main():
    nodes = get("nodes")["items"]
    # The probe names its node, so a cordoned worker is probed as well. Only a
    # control plane that refuses pods is left out.
    workers = [n["metadata"]["name"] for n in nodes
               if not any(t["key"] == "node-role.kubernetes.io/control-plane" and
                          t["effect"] != "PreferNoSchedule" for t in n["spec"].get("taints", []))]
    if not workers:
        raise RuntimeError("found no worker node")
    before = deployed()
    proxy, config, policies = before
    image = proxy["template"]["spec"]["containers"][0]["image"]
    registry = get("externalsecret", "ghcr-credentials", "-n", LIVE)

    kubectl("create", "namespace", CONTROL)  # fails if it exists: not ours to reuse
    try:
        # A listener that looks like the proxy but is in another namespace.
        fake = {"app.kubernetes.io/name": "mcp-egress-proxy"}
        create({"apiVersion": registry["apiVersion"], "kind": "ExternalSecret",
               "metadata": {"name": "ghcr-credentials", "namespace": CONTROL}, "spec": registry["spec"]},
              {"apiVersion": "v1", "kind": "Service", "metadata": {"name": "listener", "namespace": CONTROL},
               "spec": {"ipFamilyPolicy": "PreferDualStack", "selector": fake, "ports": [{"port": 8200, "targetPort": 3128}]}})
        kubectl("wait", "--for=condition=Ready", "externalsecret/ghcr-credentials", "-n", CONTROL, "--timeout=25s")
        listener = pod(CONTROL, "listener", image, "/egress-proxy", config, labels=fake)
        listener[1]["spec"]["activeDeadlineSeconds"] = 3600
        listener[1]["spec"]["containers"][0]["env"].append({"name": "LISTEN_ADDR", "value": ":3128"})
        create(*listener)
        kubectl("wait", "--for=condition=Ready", "pod/listener", "-n", CONTROL, "--timeout=25s")

        def service(label, name, ns, port):
            return [(label, join(a, port)) for a in get("service", name, "-n", ns)["spec"]["clusterIPs"]]
        direct = [("pod that looks like the proxy", join(a["ip"], 3128))
                  for a in get("pod", "listener", "-n", CONTROL)["status"]["podIPs"]]
        direct += service("Service, port of Vault", "listener", CONTROL, 8200)
        direct += service("Kubernetes API", "kubernetes", "default", 443)
        direct += [("metadata", "169.254.169.254:80"),
                   ("public address", "1.1.1.1:443"), ("public DNS over TCP", "1.1.1.1:53"),
                   ("host of a target, without the proxy", "example.com:443")]
        for i, n in enumerate(nodes):
            found = [a for a in n["status"]["addresses"] if a["type"] in ("InternalIP", "ExternalIP")]
            if not found:
                raise RuntimeError(f"node {i} has no address")
            direct += [(f"node {i} {a['type']}, kubelet", join(a["address"], 10250)) for a in found]
        lb = [a["ip"] for a in get("service", "traefik", "-n", "traefik")["status"]["loadBalancer"]["ingress"]]
        if not lb:
            raise RuntimeError("found no address of the load balancer")
        direct += [("load balancer", join(a, 443)) for a in lb]
        direct.append(("public IPv6 address", "[2606:4700:4700::1111]:443"))
        direct = [{"name": n, "address": a} for n, a in direct]
        controlled = direct
        if not any(":" in c for n in nodes for c in n["spec"]["podCIDRs"]):
            controlled = [d for d in direct if not d["address"].startswith("[")]
            print("note: no node has a pod network for IPv6; IPv6 addresses have no control")

        ok = all(run("control", CONTROL, image, {"reachable": True, "direct": controlled}, workers).values())
        closed = {"reachable": False, "settleSeconds": 15, "direct": direct}
        create(*[{"apiVersion": p["apiVersion"], "kind": p["kind"], "spec": p["spec"],
                 "metadata": {"name": p["name"], "namespace": CONTROL}} for p in policies])
        ok &= all(run("policy", CONTROL, image, closed, workers).values())
        kubectl("delete", "networkpolicy", "--all", "-n", CONTROL)
        time.sleep(10)
        ok &= not any(run("mutation", CONTROL, image, closed, workers).values())
        # Vault's own policy keeps CONTROL out, so it has no control here; the
        # Service above stands in for it.
        vault = [{"name": n, "address": a} for n, a in service("Vault", "vault", "vault", 8200)]
        ok &= all(run("live", LIVE, image, closed | {
            "direct": direct + vault, "proxy": f"mcp-egress-proxy.{PROXY}.svc.cluster.local:3128", "keyFile": "/key/key.pem",
            "calls": [dict(zip(("name", "tenant", "target", "host", "connect", "sign", "want"), c), endpoint="probe")
                      for c in CALLS]}, workers).values())
        if deployed() != before:
            raise RuntimeError("the proxy or the policies changed during the proof")
    finally:
        clean = cleanup()
    if ok and not clean:
        print("\nINCOMPLETE: every phase came out as described, but the cleanup failed")
    else:
        print("\nPROVEN" if ok else "\nNOT PROVEN")
    return 0 if ok and clean else 1


def cleanup():
    """Try every step, whatever happens to the others, and see the result."""
    clean = True
    for what in (("pod,configmap", "-n", LIVE, "-l", f"mctl.ai/egress-proof-run={RUN}"), ("namespace", CONTROL)):
        try:
            kubectl("delete", *what, "--ignore-not-found", "--wait=false")
            deadline = time.time() + 120
            while left := kubectl("get", *what, "--ignore-not-found", "-o", "name").strip():
                if time.time() > deadline:
                    raise RuntimeError(f"still there: {left}")
                time.sleep(3)
        except (RuntimeError, OSError) as e:
            clean = False
            print(f"LEFT OVER, delete by hand: {' '.join(what)}: {e}", file=sys.stderr)
    return clean


if __name__ == "__main__":
    sys.exit(main())
