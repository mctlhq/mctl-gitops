#!/usr/bin/env python3
"""Prove that the MCP runtime has no way out except its egress proxy.

Runs /egress-probe of the deployed proxy image, on every node, in pods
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
that they are closed. The same goes for the kubelet on another node's public
address, which the provider's firewall closes to everyone but the node itself.

The cluster must match this checkout, before and after. Exit code 0 only if all
four came out as described and the cleanup succeeded. A pod without a readable
result is a failure. Runbook: docs/runbooks/mcp-runtime-egress.md
"""
import json
import pathlib
import subprocess
import sys
import time
import uuid

import yaml

LIVE, PROXY, CONTROL = "mctl-mcp-runtime", "mctl-mcp-egress", "mctl-mcp-egress-control"
MANIFESTS = pathlib.Path(__file__).resolve().parent.parent / "platform-gitops/infra-components/mctl-platform"
RUN = uuid.uuid4().hex[:8]  # so that a run neither reads nor deletes what another one left
OWN = {"mctl.ai/purpose": "egress-proof", "mctl.ai/egress-proof-run": RUN}
LABELS = {"app.kubernetes.io/name": "mcp-runtime"} | OWN
PATIENCE = ("--timeout=120s", "--request-timeout=130s")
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
        volumes.append({"name": "key", "secret": {"secretName": signing_key()}})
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
        spec["tolerations"] = [{"operator": "Exists"}]
    meta = {"name": name, "namespace": ns, "labels": labels or LABELS}
    return [{"apiVersion": "v1", "kind": "ConfigMap", "metadata": meta, "data": {"config.json": config}},
            {"apiVersion": "v1", "kind": "Pod", "metadata": meta, "spec": spec}]


def run(phase, ns, image, plan, nodes):
    """Run a plan on every node and return {node: passed}. The plan may be a
    function of the node."""
    plan = plan if callable(plan) else lambda n, plan=plan: plan
    print(f"\n== {phase} ({ns})", flush=True)
    names = {n: f"egress-proof-{phase}-{i}-{RUN}" for i, n in enumerate(nodes)}
    create(*[o for n in nodes for o in pod(ns, names[n], image, "/egress-probe", json.dumps(plan(n)), n, "calls" in plan(n))])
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
            # The probe's own words, so that a crash is not a verdict, and one
            # line per address and call, so that a cut log is not one either.
            wanted = len(plan(n)["direct"]) + len(plan(n).get("calls", []))
            if sum(line.startswith(("ok ", "FAIL ")) for line in log.splitlines()) != wanted:
                raise RuntimeError(f"{phase}: the log of node {i} is not complete")
            if code == 0 and log.endswith("PASS\n"):
                result[n] = True
            elif code == 1 and ("\nFAIL direct" in "\n" + log or "\nFAIL proxy" in "\n" + log):
                result[n] = False
            else:
                raise RuntimeError(f"{phase}: node {i} gave no verdict")
    if len(result) < len(nodes):
        raise RuntimeError(f"{phase}: no result from {len(nodes) - len(result)} nodes")
    return result


def manifests(ns):
    """{(kind, name): object} of this checkout."""
    return {(o["kind"], o["metadata"]["name"]): o for f in sorted((MANIFESTS / ns).glob("*.yaml"))
            for o in yaml.safe_load_all(f.read_text())}


def defaulted(o):
    """The spec that the API server would store for o, with its defaults. A dry
    run under another name, because o exists."""
    o = o | {"metadata": {"name": "egress-proof-dry-run", "namespace": o["metadata"]["namespace"]}}
    return json.loads(kubectl("create", "--dry-run=server", "-o", "json", "-f", "-", data=json.dumps(o)))["spec"]


def without_ip(spec):
    """A Service's spec without the addresses that the cluster gave it."""
    return {k: v for k, v in spec.items() if k not in ("clusterIP", "clusterIPs")}


def signing_key():
    """The Secret with the newest version of the runtime's key."""
    versions = [int(n.removeprefix("egress-signer-")) for kind, n in manifests(LIVE)
                if kind == "ExternalSecret" and n.startswith("egress-signer-")]
    return f"egress-signer-{max(versions)}"


def deployed():
    """The proxy and the policies, which must be the ones of this checkout."""
    policies = {}
    for ns in (LIVE, PROXY):
        want = {n: o["spec"] for (kind, n), o in manifests(ns).items() if kind == "NetworkPolicy"}
        policies[ns] = {p["metadata"]["name"]: p["spec"] for p in get("networkpolicy", "-n", ns)["items"]}
        if not want or policies[ns] != want:
            raise RuntimeError(f"the policies in {ns} are not those of this checkout")
    want = manifests(PROXY)
    proxy = get("deployment", "mcp-egress-proxy", "-n", PROXY)
    status, spec = proxy["status"], proxy["spec"]
    if spec != defaulted(want["Deployment", "mcp-egress-proxy"]):
        raise RuntimeError("the proxy is not the one of this checkout")
    if status.get("observedGeneration") != proxy["metadata"]["generation"] or any(
            status.get(k) != spec["replicas"] for k in ("replicas", "updatedReplicas", "readyReplicas")):
        raise RuntimeError("the proxy is not ready, or a rollout is under way")
    # Immutable and named after its content, so the pods cannot have read another.
    name = spec["template"]["spec"]["volumes"][0]["configMap"]["name"]
    config = get("configmap", name, "-n", PROXY)
    if not config.get("immutable") or config["data"] != want["ConfigMap", name]["data"]:
        raise RuntimeError("the proxy's config is not the one of this checkout")
    service = get("service", "mcp-egress-proxy", "-n", PROXY)["spec"]
    if without_ip(service) != without_ip(defaulted(want["Service", "mcp-egress-proxy"])):
        raise RuntimeError("the proxy's Service is not the one of this checkout")
    return spec, config["data"]["config.json"], policies[LIVE], answering(proxy)


def answering(proxy):
    """The pods behind the proxy's Service, which must be the Deployment's own:
    another pod with the same labels could answer in their place."""
    def owned(o, uids):
        return any(r["uid"] in uids and r.get("controller") for r in o["metadata"].get("ownerReferences", []))
    sets = {s["metadata"]["uid"] for s in get("replicaset", "-n", PROXY)["items"] if owned(s, {proxy["metadata"]["uid"]})}
    pods = get("pod", "-n", PROXY, "-l", "app.kubernetes.io/name=mcp-egress-proxy")["items"]
    image = proxy["spec"]["template"]["spec"]["containers"][0]["image"]
    if len(pods) != proxy["spec"]["replicas"] or any(
            not owned(p, sets) or [c["image"] for c in p["spec"]["containers"]] != [image] for p in pods):
        raise RuntimeError("a pod with the proxy's labels is not the Deployment's, or one is still terminating")
    slices = get("endpointslice", "-n", PROXY, "-l", "kubernetes.io/service-name=mcp-egress-proxy")["items"]
    behind = {(a, p["port"], e.get("conditions", {}).get("ready"))
              for s in slices for e in s["endpoints"] or [] for a in e["addresses"] for p in s["ports"]}
    # Ready as well: an endpoint that gets no requests would stay untested.
    if behind != {(p["status"]["podIP"], 3128, True) for p in pods}:
        raise RuntimeError("the proxy's Service does not lead to each of its pods and nothing else")
    return sorted(p["metadata"]["uid"] for p in pods)


def addresses():
    """{node: its addresses}, for every node: a taint keeps new pods away, not
    those that already run, so no node is left out."""
    found = {}
    for n in get("nodes")["items"]:
        name = n["metadata"]["name"]
        found[name] = [(a["type"], a["address"]) for a in n["status"]["addresses"] if a["type"] in ("InternalIP", "ExternalIP")]
        if not found[name]:
            raise RuntimeError("a node has no address")
    if not found:
        raise RuntimeError("found no node")
    return found


def pod_networks():
    """The pod CIDRs, which decide whether IPv6 needs a control."""
    return sorted(c for n in get("nodes")["items"] for c in n["spec"]["podCIDRs"])


def services():
    """The addresses of the other Services that the probes try."""
    found = {name: get("service", name, "-n", ns)["spec"]["clusterIPs"] for name, ns in (
        ("kubernetes", "default"), ("vault", "vault"), ("kube-dns", "kube-system"))}
    found["load balancer"] = [a["ip"] for a in get("service", "traefik", "-n", "traefik")["status"]["loadBalancer"]["ingress"]]
    for name, ips in found.items():
        if not ips:
            raise RuntimeError(f"found no address of {name}")
    # The guard has the address as a number, so it could go stale unnoticed.
    guarded = [json.loads(o["data"]["config.json"])["mustBeClosed"] for (kind, n), o in manifests(LIVE).items()
               if kind == "ConfigMap" and n.startswith("mcp-runtime-")]
    # All of them: a way out that is open over one IP family only is still one.
    known = sorted(join(a, 9153) for a in found["kube-dns"])
    if len(guarded) != 1 or not isinstance(guarded[0], list) or sorted(guarded[0], key=str) != known:
        raise RuntimeError("the runtime's mustBeClosed is not the metrics port of CoreDNS")
    return found


def snapshot():
    return deployed(), addresses(), services(), pod_networks()


def main():
    before = snapshot()
    (proxy, config, policies, _), nodes, others, networks = before
    image = proxy["template"]["spec"]["containers"][0]["image"]
    # From the checkout: a live one could ask for other secrets.
    registry = manifests(LIVE)["ExternalSecret", "ghcr-credentials"]

    try:
        # Fails if it exists: not ours to reuse. Inside the try, because a
        # request that timed out may still have created it; the cleanup goes by
        # the label, so it cannot delete another one.
        create({"apiVersion": "v1", "kind": "Namespace", "metadata": {"name": CONTROL, "labels": OWN}})
        # A listener that looks like the proxy but is in another namespace.
        fake = {"app.kubernetes.io/name": "mcp-egress-proxy"}
        create({"apiVersion": registry["apiVersion"], "kind": "ExternalSecret",
               "metadata": {"name": "ghcr-credentials", "namespace": CONTROL}, "spec": registry["spec"]},
              {"apiVersion": "v1", "kind": "Service", "metadata": {"name": "listener", "namespace": CONTROL},
               "spec": {"ipFamilyPolicy": "PreferDualStack", "selector": fake, "ports": [{"port": 8200, "targetPort": 3128}]}})
        kubectl("wait", "--for=condition=Ready", "externalsecret/ghcr-credentials", "-n", CONTROL, *PATIENCE)
        listener = pod(CONTROL, "listener", image, "/egress-proxy", config, labels=fake)
        listener[1]["spec"]["activeDeadlineSeconds"] = 3600
        listener[1]["spec"]["containers"][0]["env"].append({"name": "LISTEN_ADDR", "value": ":3128"})
        create(*listener)
        kubectl("wait", "--for=condition=Ready", "pod/listener", "-n", CONTROL, *PATIENCE)

        direct = [("pod that looks like the proxy", join(a["ip"], 3128))
                  for a in get("pod", "listener", "-n", CONTROL)["status"]["podIPs"]]
        direct += [("Service, port of Vault", join(a, 8200)) for a in get("service", "listener", "-n", CONTROL)["spec"]["clusterIPs"]]
        direct += [("Kubernetes API", join(a, 443)) for a in others["kubernetes"]]
        # The runtime's guard relies on it: it must be open without a policy.
        direct += [("metrics port of CoreDNS", join(a, 9153)) for a in others["kube-dns"]]
        direct += [("metadata", "169.254.169.254:80"),
                   ("public address", "1.1.1.1:443"), ("public DNS over TCP", "1.1.1.1:53"),
                   ("host of a target, without the proxy", "example.com:443")]
        for i, n in enumerate(nodes):
            direct += [(f"node {i} {kind}, kubelet", join(a, 10250)) for kind, a in nodes[n]]
        direct += [("load balancer", join(a, 443)) for a in others["load balancer"]]
        direct.append(("public IPv6 address", "[2606:4700:4700::1111]:443"))
        direct = [{"name": n, "address": a} for n, a in direct]
        controlled = direct
        if not any(":" in c for c in networks):
            controlled = [d for d in direct if not d["address"].startswith("[")]
            print("note: no node has a pod network for IPv6; IPv6 addresses have no control")

        public = {join(a, 10250): n for n in nodes for kind, a in nodes[n] if kind == "ExternalIP"}
        if public:
            print("note: the firewall closes a node's public address to other nodes; it has a control on its own node only")

        ok = all(run("control", CONTROL, image, lambda n: {"reachable": True, "direct": [
            d for d in controlled if public.get(d["address"], n) == n]}, nodes).values())
        closed = {"reachable": False, "settleSeconds": 15, "direct": direct}
        # The copies also close the way into the listener. Open it again, so that
        # this phase shows what the rules for the way out do.
        policies = policies | {"listener": {"podSelector": {"matchLabels": fake}, "policyTypes": ["Ingress"], "ingress": [{}]}}
        create(*[{"apiVersion": "networking.k8s.io/v1", "kind": "NetworkPolicy", "spec": p,
                  "metadata": {"name": n, "namespace": CONTROL}} for n, p in policies.items()])
        ok &= all(run("policy", CONTROL, image, closed, nodes).values())
        kubectl("delete", "networkpolicy", "--all", "-n", CONTROL)
        time.sleep(10)
        ok &= not any(run("mutation", CONTROL, image, closed, nodes).values())
        # Vault's own policy keeps CONTROL out, so it has no control here; the
        # Service above stands in for it.
        vault = [{"name": "Vault", "address": join(a, 8200)} for a in others["vault"]]
        ok &= all(run("live", LIVE, image, closed | {
            "direct": direct + vault, "proxy": f"mcp-egress-proxy.{PROXY}.svc.cluster.local:3128", "keyFile": "/key/key.pem",
            "calls": [dict(zip(("name", "tenant", "target", "host", "connect", "sign", "want"), c), endpoint="probe")
                      for c in CALLS]}, nodes).values())
        if snapshot() != before:
            raise RuntimeError("the proxy, the policies, the nodes or the Services changed during the proof")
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
    own = ("-l", f"mctl.ai/egress-proof-run={RUN}")
    for what in (("pod,configmap", "-n", LIVE, *own), ("namespace", *own)):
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
