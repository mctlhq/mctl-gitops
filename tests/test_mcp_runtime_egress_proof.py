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

PATH = pathlib.Path(__file__).resolve().parent.parent / "scripts/mcp-runtime-egress-proof.py"
SPEC = importlib.util.spec_from_file_location("proof", PATH)
proof = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(proof)

CONTROL_PLANE = {"key": "node-role.kubernetes.io/control-plane", "effect": "NoSchedule"}
CORDONED = {"key": "node.kubernetes.io/unschedulable", "effect": "NoSchedule"}


def node(name, *taints, cidrs=("10.42.0.0/24",)):
    return {"metadata": {"name": name}, "spec": {"taints": list(taints), "podCIDRs": list(cidrs)},
            "status": {"addresses": [{"type": "InternalIP", "address": "10.0.0.1"}]}}


class Cluster:
    def __init__(self, nodes=None, lb=("192.0.2.1",), leak=(), unreachable=(), refuse_delete="", stuck=False, left_over=(), rollout=None, service=("10.43.0.1",),
                 config="{}", revision=proof.hashlib.sha256(b"{}").hexdigest()[:12]):
        self.live_spec = self.next_spec = {}
        self.config, self.revision = config, revision
        self.nodes = [node("cp", CONTROL_PLANE), node("w1"), node("w2", CORDONED)] if nodes is None else nodes
        self.lb, self.leak, self.unreachable, self.refuse_delete = lb, leak, unreachable, refuse_delete
        self.rollout, self.service = rollout or {}, service
        self.stuck, self.clock, self.selectors = stuck, 0, []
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
            return self.pods[ns, rest[0]]["log"]
        if verb == "create" and data:
            for o in json.loads(data)["items"]:
                self.apply(o)
        if verb == "delete":
            if self.refuse_delete and self.refuse_delete in rest[0]:
                raise RuntimeError("forbidden")
            self.deleted.append(rest[0])
            if rest[0] == "networkpolicy":
                self.live_spec = self.next_spec
            self.selectors += [a for a in rest if "=" in a and not a.startswith("--")]
            if rest[0] == "networkpolicy":
                self.policy[ns] = False
        return ""

    def apply(self, o):
        ns, name = o["metadata"]["namespace"], o["metadata"]["name"]
        if o["kind"] == "NetworkPolicy":
            self.policy[ns] = True
        elif o["kind"] == "ConfigMap":
            self.plans[ns, name] = json.loads(o["data"]["config.json"])
        elif o["kind"] == "Pod":
            if (ns, name) in self.pods:
                raise RuntimeError("already exists")
            plan = self.plans[ns, name]
            log = ""
            for d in plan.get("direct", []):
                a = d["address"]
                is_open = a not in self.unreachable and (not self.policy[ns] or a in self.leak)
                log += f"{'ok' if is_open == plan['reachable'] else 'FAIL'} direct {d['name']}\n"
            code = 1 if "FAIL" in log else 0
            self.pods[ns, name] = {"node": o["spec"].get("nodeName"), "code": code, "log": log + ("" if code else "PASS\n")}

    def get(self, kind, name, ns):
        if kind == "nodes":
            return {"items": self.nodes}
        if kind == "deployment":
            status = {"observedGeneration": 3, "replicas": 2, "updatedReplicas": 2, "readyReplicas": 2} | self.rollout
            return {"metadata": {"generation": 3}, "status": status, "spec": {"replicas": 2, "template": {
                "metadata": {"annotations": {"mctl.ai/config-revision": self.revision}}, "spec": {"containers": [{"image": "i"}]}}}}
        if kind == "configmap":
            return {"data": {"config.json": self.config}}
        if kind == "externalsecret":
            return {"apiVersion": "v1", "spec": {}}
        if kind == "networkpolicy":
            return {"items": [{"apiVersion": "v1", "kind": "NetworkPolicy", "metadata": {"name": "p"}, "spec": self.live_spec}]}
        if kind == "service":
            return {"spec": {"clusterIPs": list(self.service)}, "status": {"loadBalancer": {"ingress": [{"ip": i} for i in self.lb]}}}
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

    def test_closed_boundary_on_every_worker(self):
        c = Cluster(unreachable=(V6,))
        self.assertEqual(self.prove(c), 0, self.out.getvalue())
        self.assertEqual({p["node"] for (ns, n), p in c.pods.items() if n != "listener"}, {"w1", "w2"})
        self.assertIn("namespace", c.deleted)

    def test_leak(self):
        self.assert_unproven(Cluster(unreachable=(V6,), leak=("1.1.1.1:443",)))

    def test_address_without_control(self):
        self.assert_unproven(Cluster(unreachable=(V6, "1.1.1.1:443")))

    def test_no_worker(self):
        for nodes in ([], [node("cp", CONTROL_PLANE)]):
            with self.assertRaisesRegex(RuntimeError, "no worker"):
                self.prove(Cluster(nodes=nodes))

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
        self.assertEqual(c.selectors, [f"mctl.ai/egress-proof-run={proof.RUN}"])
        self.assertEqual(c.pods[proof.LIVE, "egress-proof-live-0"]["node"], "old")

    def test_rollout(self):
        for state in ({"updatedReplicas": 1}, {"replicas": 3}, {"observedGeneration": 2}, {"readyReplicas": 1}):
            with self.assertRaisesRegex(RuntimeError, "rollout"):
                self.prove(Cluster(unreachable=(V6,), rollout=state))

    def test_config_the_proxy_has_not_read(self):
        with self.assertRaisesRegex(RuntimeError, "current config"):
            self.prove(Cluster(unreachable=(V6,), config='{"new": 1}'))

    def test_change_during_the_proof(self):
        c = Cluster(unreachable=(V6,))
        c.next_spec = {"podSelector": {}}
        with self.assertRaisesRegex(RuntimeError, "changed during"):
            self.prove(c)
        self.assertIn("namespace", c.deleted)

    def test_control_plane_that_takes_pods(self):
        soft = CONTROL_PLANE | {"effect": "PreferNoSchedule"}
        c = Cluster(nodes=[node("cp", CONTROL_PLANE), node("soft", soft), node("w1")], unreachable=(V6,))
        self.assertEqual(self.prove(c), 0, self.out.getvalue())
        self.assertEqual({p["node"] for (_, n), p in c.pods.items() if n != "listener"}, {"soft", "w1"})

    def test_second_address_of_a_service(self):
        dual = {"nodes": DUAL, "service": ("10.43.0.1", "fd01::1")}
        self.assertEqual(self.prove(Cluster(**dual)), 0, self.out.getvalue())
        for port in (443, 8200):
            self.assert_unproven(Cluster(**dual, leak=(f"[fd01::1]:{port}",)))


if __name__ == "__main__":
    unittest.main()
