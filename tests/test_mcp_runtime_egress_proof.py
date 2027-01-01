"""scripts/mcp-runtime-egress-proof.py against a simulated cluster.

It must say PROVEN for a closed boundary, and must not for an open one or for a
cluster it could not observe.

Run: python3 tests/test_mcp_runtime_egress_proof.py
"""
import contextlib
import importlib.util
import io
import json
import pathlib
import types
import unittest
import unittest.mock

PATH = pathlib.Path(__file__).resolve().parent.parent / "scripts/mcp-runtime-egress-proof.py"
SPEC = importlib.util.spec_from_file_location("proof", PATH)
proof = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(proof)

CONTROL_PLANE = {"key": "node-role.kubernetes.io/control-plane", "effect": "NoSchedule"}
CORDONED = {"key": "node.kubernetes.io/unschedulable", "effect": "NoSchedule"}


def public(name):
    return f"198.51.100.{sum(name.encode()) % 250}"


def node(name, *taints, cidrs=("10.42.0.0/24",)):
    return {"metadata": {"name": name}, "spec": {"taints": list(taints), "podCIDRs": list(cidrs)},
            "status": {"addresses": [{"type": "InternalIP", "address": "10.0.0.1"}, {"type": "ExternalIP", "address": public(name)}]}}


DEFAULTS = {"progressDeadlineSeconds": 600}


def answer(call, targets, key=True, assertion=True, tenant=True, target=True, connect=True, listed=True):
    """The proxy's status for a call. Each False is a check that it leaves out."""
    if (key and call["sign"] == "other") or (assertion and call["sign"] == "none"):
        return 407
    if connect and call["connect"] not in ("", call["host"]):
        return 403
    known = [t for t in targets if (not tenant or t["tenant"] == call["tenant"]) and (not target or t["target"] == call["target"])]
    return 200 if not listed or call["host"] in [t["host"] for t in known] else 403


def proxy_pod(i, image, owner="r"):
    return {"metadata": {"uid": f"p{i}", "ownerReferences": [{"uid": owner, "controller": True}]},
            "spec": {"containers": [{"image": image}]}, "status": {"podIP": f"10.42.1.{i}"}}


class Cluster:
    def __init__(self, nodes=None, lb=("192.0.2.1",), leak=(), unreachable=(), refuse_delete="", stuck=False, left_over=(), rollout=None, service=("10.43.0.1",), dns=("10.43.0.10",)):
        self.dns = dns
        self.live = {ns: proof.manifests(ns) for ns in (proof.LIVE, proof.PROXY)}
        for o in self.live[proof.PROXY].values():
            if o["kind"] == "Deployment":
                o["spec"] |= DEFAULTS
        self.during, self.proxy = lambda: None, answer
        image = self.live[proof.PROXY]["Deployment", "mcp-egress-proxy"]["spec"]["template"]["spec"]["containers"][0]["image"]
        self.proxies = [proxy_pod(i, image) for i in (1, 2)]
        self.endpoints, self.unready = ["10.42.1.1", "10.42.1.2"], ()
        self.nodes = [node("cp", CONTROL_PLANE), node("w1"), node("w2", CORDONED)] if nodes is None else nodes
        self.lb, self.leak, self.unreachable, self.refuse_delete = lb, leak, unreachable, refuse_delete
        self.rollout, self.service = rollout or {}, service
        self.stuck, self.clock, self.selectors, self.secrets = stuck, 0, [], []
        self.cut, self.late_namespace, self.policies = (), False, {}
        self.policy, self.pods, self.plans, self.deleted = {proof.LIVE: True, proof.CONTROL: False}, {}, {}, []
        for name in left_over:
            self.pods[proof.LIVE, name] = {"node": "old", "code": 0, "log": "PASS\n"}

    def __call__(self, *args, data=None):
        verb, rest = args[0], args[1:]
        ns = args[args.index("-n") + 1] if "-n" in args else None
        if verb == "get" and "--ignore-not-found" in rest:
            return "namespace/x\n" if self.stuck and rest[0] == "namespace" else ""
        if verb == "get":
            return json.dumps(self.get(rest[0], rest[1], ns))
        if verb == "logs":
            log = self.pods[ns, rest[0]]["log"]
            return self.cut[1](log) if self.cut and f"-{self.cut[0]}-" in rest[0] else log
        if "--dry-run=server" in rest:
            o = json.loads(data)
            return json.dumps(o | {"spec": o["spec"] | (DEFAULTS if o["kind"] == "Deployment" else {"clusterIP": "10.43.0.77"})})
        if verb == "create" and data:
            for o in json.loads(data)["items"]:
                self.apply(o)
        if verb == "delete":
            if self.refuse_delete and self.refuse_delete in rest[0]:
                raise RuntimeError("forbidden")
            self.deleted.append(rest[0])
            if rest[0] == "networkpolicy":
                self.during()
            self.selectors += [a for a in rest if "=" in a and not a.startswith("--")]
            if rest[0] == "networkpolicy":
                self.policy[ns] = False
        return ""

    def apply(self, o):
        if o["kind"] == "Namespace":
            if self.late_namespace:
                raise RuntimeError("timeout")
            return
        ns, name = o["metadata"]["namespace"], o["metadata"]["name"]
        if o["kind"] == "NetworkPolicy":
            self.policy[ns] = True
            self.policies[name] = o["spec"]
        elif o["kind"] == "ConfigMap":
            self.plans[ns, name] = json.loads(o["data"]["config.json"])
        elif o["kind"] == "Pod":
            if (ns, name) in self.pods:
                raise RuntimeError("already exists")
            plan = self.plans[ns, name]
            log = ""
            for d in plan.get("direct", []):
                a = d["address"]
                firewall = a.startswith("198.51.100.") and a != f"{public(o['spec']['nodeName'])}:10250"
                is_open = a not in self.unreachable and not firewall and (not self.policy[ns] or a in self.leak)
                log += f"{'ok  ' if is_open == plan['reachable'] else 'FAIL'} direct {d['name']}\n"
            if plan.get("calls"):
                self.secrets.append(o["spec"]["volumes"][1]["secret"]["secretName"])
                config = next(o for (k, _), o in self.live[proof.PROXY].items() if k == "ConfigMap")["data"]["config.json"]
                for c in plan["calls"]:
                    got = self.proxy(c, json.loads(config)["targets"])
                    log += f"{'ok  ' if got == c['want'] else 'FAIL'} proxy {c['name']}\n"
            code = 1 if "FAIL" in log else 0
            self.pods[ns, name] = {"node": o["spec"].get("nodeName"), "code": code, "log": log + ("" if code else "PASS\n")}

    def get(self, kind, name, ns):
        if kind == "nodes":
            return {"items": self.nodes}
        if kind == "deployment":
            status = {"observedGeneration": 3, "replicas": 2, "updatedReplicas": 2, "readyReplicas": 2} | self.rollout
            return self.live[proof.PROXY][kind.title(), name] | {
                "metadata": {"generation": 3, "uid": "d"}, "status": status}
        if kind == "replicaset":
            return {"items": [{"metadata": {"uid": "r", "ownerReferences": [{"uid": "d", "controller": True}]}}]}
        if kind == "pod" and name == "-n":
            return {"items": self.proxies}
        if kind == "endpointslice":
            return {"items": [{"ports": [{"port": 3128}], "endpoints": [
                {"addresses": [a], "conditions": {"ready": a not in self.unready}} for a in self.endpoints]}]}
        if kind == "configmap":
            return self.live[ns]["ConfigMap", name]
        if kind == "networkpolicy":
            return {"items": [o for (k, _), o in self.live[ns].items() if k == "NetworkPolicy"]}
        if (kind, name) == ("service", "mcp-egress-proxy"):
            return {"spec": self.live[ns]["Service", name]["spec"] | {"clusterIP": "10.43.0.5"}}
        if kind == "service":
            return {"spec": {"clusterIPs": list(self.dns if name == "kube-dns" else self.service)}, "status": {"loadBalancer": {"ingress": [{"ip": i} for i in self.lb]}}}
        p = self.pods[ns, name]
        return {"status": {"podIPs": [{"ip": "10.42.0.9"}], "phase": "Failed" if p["code"] else "Succeeded",
                           "containerStatuses": [{"state": {"terminated": {"exitCode": p["code"]}}}]}}


V6 = "[2606:4700:4700::1111]:443"
LB6 = "[2001:db8::1]:443"
DUAL = [node("cp", CONTROL_PLANE), node("w1", cidrs=("10.42.0.0/24", "fd00::/64"))]


class ProofTest(unittest.TestCase):
    def prove(self, cluster):
        def sleep(seconds):
            cluster.clock += seconds
        proof.kubectl, proof.time = cluster, types.SimpleNamespace(sleep=sleep, time=lambda: cluster.clock)
        self.out = io.StringIO()
        with contextlib.redirect_stdout(self.out), contextlib.redirect_stderr(self.out):
            return proof.main()

    def assert_unproven(self, cluster):
        self.assertEqual(self.prove(cluster), 1)
        self.assertIn("NOT PROVEN", self.out.getvalue())

    def test_closed_boundary_on_every_node(self):
        c = Cluster(unreachable=(V6,))
        self.assertEqual(self.prove(c), 0, self.out.getvalue())
        self.assertEqual({p["node"] for (ns, n), p in c.pods.items() if n != "listener"}, {"cp", "w1", "w2"})
        self.assertIn("namespace", c.deleted)

    def test_leak(self):
        self.assert_unproven(Cluster(unreachable=(V6,), leak=("1.1.1.1:443",)))

    def test_address_without_control(self):
        self.assert_unproven(Cluster(unreachable=(V6, "1.1.1.1:443")))

    def test_public_address_of_the_own_node(self):
        own = f"{public('w1')}:10250"
        c = Cluster(unreachable=(V6, own))
        self.assert_unproven(c)  # no control for it
        c = Cluster(unreachable=(V6,), leak=(own,))
        self.assert_unproven(c)  # open in spite of the policy
        c = Cluster(unreachable=(V6,))
        self.assertEqual(self.prove(c), 0, self.out.getvalue())
        for (ns, name), plan in c.plans.items():
            tried = [d["address"] for d in plan.get("direct", []) if d["address"].startswith("198.51.100.")]
            if name.startswith("egress-proof-"):
                self.assertEqual(len(tried), 1 if "-control-" in name else 3, name)

    def test_no_node(self):
        with self.assertRaisesRegex(RuntimeError, "no node"):
            self.prove(Cluster(nodes=[]))

    def test_no_load_balancer(self):
        with self.assertRaisesRegex(RuntimeError, "load balancer"):
            self.prove(Cluster(lb=()))

    def test_ipv6(self):
        lb = ("192.0.2.1", "2001:db8::1")
        self.assertEqual(self.prove(Cluster(nodes=DUAL, lb=lb)), 0)
        self.assert_unproven(Cluster(nodes=DUAL, lb=lb, leak=(LB6,)))
        self.assert_unproven(Cluster(nodes=DUAL, lb=lb, unreachable=(LB6,)))
        # Without a pod network for IPv6 an open address is still noticed.
        self.assert_unproven(Cluster(lb=lb, leak=(LB6,), unreachable=(V6,)))

    def test_cleanup_goes_on_after_a_failure(self):
        c = Cluster(unreachable=(V6,), refuse_delete="pod")
        self.assertEqual(self.prove(c), 1)
        self.assertIn("namespace", c.deleted)
        self.assertIn("LEFT OVER", self.out.getvalue())
        self.assertNotIn("PROVEN", self.out.getvalue())

    def test_namespace_that_does_not_go_away(self):
        self.assertEqual(self.prove(Cluster(unreachable=(V6,), stuck=True)), 1)
        self.assertIn("LEFT OVER", self.out.getvalue())
        self.assertNotIn("PROVEN", self.out.getvalue())

    def test_old_result_is_not_used(self):
        name = f"egress-proof-live-0-{proof.RUN}"
        with self.assertRaisesRegex(RuntimeError, "already exists"):
            self.prove(Cluster(unreachable=(V6,), left_over=(name,)))

    def test_another_run_is_left_alone(self):
        c = Cluster(unreachable=(V6,), left_over=("egress-proof-live-0",))
        self.assertEqual(self.prove(c), 0, self.out.getvalue())
        self.assertEqual(c.selectors, [f"mctl.ai/egress-proof-run={proof.RUN}"] * 2)
        self.assertEqual(c.pods[proof.LIVE, "egress-proof-live-0"]["node"], "old")

    def test_rollout(self):
        for state in ({"updatedReplicas": 1}, {"replicas": 3}, {"observedGeneration": 2}, {"readyReplicas": 1}):
            with self.assertRaisesRegex(RuntimeError, "rollout"):
                self.prove(Cluster(unreachable=(V6,), rollout=state))

    def test_cluster_that_differs_from_the_checkout(self):
        def extra_policy(ns):
            return lambda c: c.live[ns].update({("NetworkPolicy", "x"): {
                "metadata": {"name": "x"}, "spec": {"podSelector": {}, "egress": [{"to": [{"ipBlock": {"cidr": "8.8.8.8/32"}}]}]}}})

        def config(c):
            return next(o for (kind, _), o in c.live[proof.PROXY].items() if kind == "ConfigMap")

        def template(c):
            return c.live[proof.PROXY]["Deployment", "mcp-egress-proxy"]["spec"]["template"]["spec"]
        changes = {
            "extra policy, runtime": extra_policy(proof.LIVE), "extra policy, proxy": extra_policy(proof.PROXY),
            "no policy": lambda c: c.live[proof.LIVE].clear(),
            "config": lambda c: config(c)["data"].update({"config.json": config(c)["data"]["config.json"] + " "}),
            "config not immutable": lambda c: config(c).pop("immutable"),
            "image": lambda c: template(c)["containers"][0].update(image="other"),
            "command": lambda c: template(c)["containers"][0].update(command=["/egress-probe"]),
            "arguments": lambda c: template(c)["containers"][0].update(args=["x"]),
            "aliases": lambda c: template(c).update(hostAliases=[{"ip": "192.0.2.9", "hostnames": ["example.com"]}]),
            "name of the config": lambda c: template(c)["volumes"][0]["configMap"].update(name="other"),
        }
        for label, change in changes.items():
            with self.subTest(label):
                c = Cluster(unreachable=(V6,))
                change(c)
                with self.assertRaisesRegex(RuntimeError, "this checkout"):
                    self.prove(c)
                # Nor may it change while the proof runs.
                c = Cluster(unreachable=(V6,))
                c.during = lambda c=c, change=change: change(c)
                with self.assertRaisesRegex(RuntimeError, "this checkout"):
                    self.prove(c)
                self.assertIn("namespace", c.deleted)

    def test_other_pod_behind_the_service(self):
        changes = {
            "additional pod": ("labels", lambda c: c.proxies.append(proxy_pod(
                3, c.proxies[0]["spec"]["containers"][0]["image"])) or c.endpoints.append("10.42.1.3")),
            "pod of another owner": ("labels", lambda c: c.proxies.__setitem__(1, proxy_pod(
                2, c.proxies[0]["spec"]["containers"][0]["image"], owner="x"))),
            "pod with another image": ("labels", lambda c: c.proxies.__setitem__(1, proxy_pod(2, "other"))),
            "endpoint of no pod": ("does not lead", lambda c: c.endpoints.append("10.42.1.9")),
            "no endpoint": ("does not lead", lambda c: c.endpoints.clear()),
            "endpoint not ready": ("does not lead", lambda c: setattr(c, "unready", ("10.42.1.2",))),
            "second port of the Service": ("Service is not", lambda c: c.live[proof.PROXY]["Service", "mcp-egress-proxy"]["spec"]["ports"].append(
                {"name": "x", "port": 443, "targetPort": "proxy"})),
            "new address of the load balancer": ("changed during", lambda c: setattr(c, "lb", (*c.lb, "192.0.2.7"))),
            "new address of a Service": ("changed during", lambda c: setattr(c, "service", ("10.43.0.8",))),
            "restarted pod": ("changed during", lambda c: c.proxies[1]["metadata"].update(uid="p9")),
        }
        for label, (message, change) in changes.items():
            with self.subTest(label):
                c = Cluster(unreachable=(V6,))
                c.during = lambda c=c, change=change: change(c)
                with self.assertRaisesRegex(RuntimeError, message):
                    self.prove(c)

    def test_node_that_joins_during_the_proof(self):
        c = Cluster(unreachable=(V6,))
        c.during = lambda: c.nodes.append(node("w3"))
        with self.assertRaisesRegex(RuntimeError, "changed during"):
            self.prove(c)

    def test_proxy_that_leaves_out_a_check(self):
        for check in ("key", "assertion", "tenant", "target", "connect", "listed"):
            with self.subTest(check):
                c = Cluster(unreachable=(V6,))
                c.proxy = lambda call, targets, check=check: answer(call, targets, **{check: False})
                self.assert_unproven(c)

    def test_proxy_with_a_wrong_answer(self):
        for label, status in {
            "refuses everything": lambda call: 403,
            "refuses tenant a": lambda call: 403 if call["tenant"] == "proof-a" and call["sign"] == "runtime" else None,
            "refuses tenant b": lambda call: 403 if call["tenant"] == "proof-b" else None,
            "allows a host of no target": lambda call: 200 if call["host"] == "example.net" else None,
        }.items():
            with self.subTest(label):
                c = Cluster(unreachable=(V6,))
                c.proxy = lambda call, targets, status=status: status(call) or answer(call, targets)
                self.assert_unproven(c)

    def test_newest_key(self):
        c = Cluster(unreachable=(V6,))
        real = proof.manifests

        def rotated(ns):
            found = real(ns)
            if ns == proof.LIVE:
                found |= {("ExternalSecret", f"egress-signer-{v}"): {} for v in (98, 1000, 99)}
            return found
        with unittest.mock.patch.object(proof, "manifests", rotated):
            self.assertEqual(self.prove(c), 0, self.out.getvalue())
        self.assertEqual(set(c.secrets), {"egress-signer-1000"})

    def test_cut_log(self):
        def first_failure(log):
            return next(x for x in log.splitlines(True) if x.startswith("FAIL"))
        for phase, cut in (("mutation", first_failure), ("live", lambda log: "PASS\n"), ("policy", lambda log: log.split("\n", 1)[1])):
            with self.subTest(phase):
                c = Cluster(unreachable=(V6,))
                c.cut = phase, cut
                with self.assertRaisesRegex(RuntimeError, "not complete"):
                    self.prove(c)

    def test_pod_network_that_changes_during_the_proof(self):
        c = Cluster(unreachable=(V6,))
        c.during = lambda: c.nodes[1]["spec"]["podCIDRs"].append("fd00::/64")
        with self.assertRaisesRegex(RuntimeError, "changed during"):
            self.prove(c)

    def test_dns_address_that_the_guard_does_not_know(self):
        for dns in (("10.43.0.11",), ("10.43.0.10", "fd01::10")):
            with self.subTest(dns), self.assertRaisesRegex(RuntimeError, "mustBeClosed"):
                self.prove(Cluster(unreachable=(V6,), dns=dns))

    def with_guard(self, value):
        files, real = proof.manifests(proof.LIVE), proof.manifests
        for (kind, name), o in files.items():
            if kind == "ConfigMap" and name.startswith("mcp-runtime-"):
                config = json.loads(o["data"]["config.json"]) | {"mustBeClosed": value}
                o["data"]["config.json"] = json.dumps(config)
        return unittest.mock.patch.object(proof, "manifests", lambda ns: files if ns == proof.LIVE else real(ns))

    def test_guard_addresses_in_another_order(self):
        with self.with_guard(["[fd01::10]:9153", "10.43.0.10:9153"]):
            c = Cluster(nodes=DUAL, dns=("10.43.0.10", "fd01::10"))
            self.assertEqual(self.prove(c), 0, self.out.getvalue())

    def test_guard_config_that_is_not_a_list_of_addresses(self):
        twice = ["10.43.0.10:9153"] * 2
        for value in ({"10.43.0.10:9153": False}, "10.43.0.10:9153", [], [["10.43.0.10:9153"]], [1, None], twice, None):
            with self.subTest(value), self.with_guard(value), self.assertRaisesRegex(RuntimeError, "mustBeClosed"):
                self.prove(Cluster(unreachable=(V6,)))

    def test_namespace_whose_creation_timed_out(self):
        c = Cluster(unreachable=(V6,))
        c.late_namespace = True
        with self.assertRaisesRegex(RuntimeError, "timeout"):
            self.prove(c)
        self.assertIn("namespace", c.deleted)
        self.assertEqual(c.selectors, [f"mctl.ai/egress-proof-run={proof.RUN}"] * 2)

    def test_way_into_the_listener_stays_open(self):
        c = Cluster(unreachable=(V6,))
        self.assertEqual(self.prove(c), 0, self.out.getvalue())
        self.assertEqual(c.policies["listener"]["ingress"], [{}])
        self.assertNotIn("Egress", c.policies["listener"]["policyTypes"])

    def test_second_address_of_a_service(self):
        dual = {"nodes": DUAL, "service": ("10.43.0.1", "fd01::1")}
        self.assertEqual(self.prove(Cluster(**dual)), 0, self.out.getvalue())
        for port in (443, 8200):
            self.assert_unproven(Cluster(**dual, leak=(f"[fd01::1]:{port}",)))


if __name__ == "__main__":
    unittest.main()
