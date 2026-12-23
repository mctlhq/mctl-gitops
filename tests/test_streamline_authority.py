"""Render the opt-in authority without applying resources or creating credentials."""
import subprocess
import unittest

import yaml

CHART = "platform-gitops/bootstrap"
DIGEST = "sha256:" + "a" * 64


def render(*args):
    return subprocess.run(
        ["helm", "template", "root", CHART, "--namespace", "argocd", *args],
        text=True, capture_output=True, check=False,
    )


class AuthorityTest(unittest.TestCase):
    def test_default_off(self):
        result = render()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("streamline-authority", "\n".join(
            line for line in result.stdout.splitlines() if not line.startswith("# Source:")
        ))
        self.assertNotIn("streamline-grants", result.stdout)

    def test_no_unpinned_images_or_string_flags(self):
        for args in [
            ["--set", "streamlineAuthority.enabled=true"],
            ["--set-string", "streamlineAuthority.enabled=false", "--set", "streamlineAuthority.digest=" + DIGEST],
            ["--set", "streamlineAuthority.enabled=true,streamlineAuthority.digest=latest"],
        ]:
            result = render(*args)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("pinned API digest", result.stderr)

    def test_single_writer_and_private_ingress(self):
        result = render("--set", "streamlineAuthority.enabled=true,streamlineAuthority.digest=" + DIGEST,
                        "--show-only", "templates/mctl-platform/streamline-authority.yaml")
        self.assertEqual(result.returncode, 0, result.stderr)
        objects = list(yaml.safe_load_all(result.stdout))
        self.assertCountEqual([o["kind"] for o in objects], [
            "Namespace", "NetworkPolicy", "NetworkPolicy", "Service", "Deployment",
            "PersistentVolumeClaim",
        ])
        specs = {obj["kind"]: obj.get("spec") for obj in objects}
        deploy = specs["Deployment"]
        self.assertEqual(deploy["replicas"], 1)
        self.assertEqual(deploy["strategy"]["type"], "Recreate")
        pod = deploy["template"]["spec"]
        self.assertFalse(pod["automountServiceAccountToken"])
        self.assertEqual(len(pod["containers"]), 1)
        c = pod["containers"][0]
        self.assertEqual(c["args"], ["--streamline-authority"])
        self.assertEqual(c["image"], "ghcr.io/mctlhq/mctl-api@" + DIGEST)
        self.assertTrue(c["securityContext"]["readOnlyRootFilesystem"])
        self.assertEqual(specs["Service"]["type"], "ClusterIP")
        policies = {o["metadata"]["name"]: o["spec"] for o in objects if o["kind"] == "NetworkPolicy"}
        policy = policies["relay-only"]
        egress = policies["authority-egress"]
        self.assertEqual(policy["podSelector"]["matchLabels"], deploy["template"]["metadata"]["labels"])
        self.assertEqual(policy["ingress"], [{
            "from": [{"namespaceSelector": {"matchLabels": {"kubernetes.io/metadata.name": "labs"}},
                      "podSelector": {"matchLabels": {"app.kubernetes.io/instance": "labs-streamline-pilot"}}}],
            "ports": [{"protocol": "TCP", "port": 9443}],
        }])
        self.assertEqual(egress["podSelector"], policy["podSelector"])
        self.assertEqual(egress["policyTypes"], ["Egress"])

        def namespace(name):
            return {"matchLabels": {"kubernetes.io/metadata.name": name}}

        self.assertEqual(egress["egress"], [
            {"to": [{"namespaceSelector": namespace("kube-system")}],
             "ports": [{"protocol": "UDP", "port": 53}, {"protocol": "TCP", "port": 53}]},
            {"to": [{"namespaceSelector": namespace("platform-db"),
                     "podSelector": {"matchLabels": {"cnpg.io/cluster": "shared-pg"}}}],
             "ports": [{"protocol": "TCP", "port": 5432}]},
            {"to": [{"ipBlock": {"cidr": "0.0.0.0/0", "except": [
                "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16",
                "100.64.0.0/10", "169.254.0.0/16"]}}],
             "ports": [{"protocol": "TCP", "port": 443}]},
        ])
        # The database has its own ingress allowlist.
        with open("platform-gitops/infra-components/data/cnpg/shared/networkpolicy.yaml") as f:
            database = yaml.safe_load(f)
        self.assertIn(
            {"namespaceSelector": namespace("mctl-streamline-authority"),
             "podSelector": {"matchLabels": deploy["template"]["metadata"]["labels"]}},
            [peer for rule in database["spec"]["ingress"]
             if {"protocol": "TCP", "port": 5432} in rule.get("ports", []) for peer in rule["from"]])
        for obj in objects:
            if obj["kind"] == "PersistentVolumeClaim":
                self.assertEqual(obj["spec"]["accessModes"], ["ReadWriteOncePod"])
            if obj["kind"] in ("Namespace", "PersistentVolumeClaim"):
                self.assertEqual(obj["metadata"]["annotations"]["argocd.argoproj.io/sync-options"],
                                 "Prune=false,Delete=false")

    def test_relay_grants_claim_has_its_own_switch(self):
        base = "streamlineAuthority.enabled=true,streamlineAuthority.digest=" + DIGEST
        only = ("--show-only", "templates/mctl-platform/streamline-authority.yaml")

        def claims(flags):
            result = render("--set", flags, *only)
            self.assertEqual(result.returncode, 0, result.stderr)
            return sorted(o["metadata"]["name"] for o in yaml.safe_load_all(result.stdout)
                          if o["kind"] == "PersistentVolumeClaim")

        self.assertEqual(claims(base), ["owner-history"])
        self.assertEqual(claims(base + ",streamlineAuthority.relayGrants=true"),
                         ["owner-history", "streamline-grants"])
        result = render("--set", base, "--set-string", "streamlineAuthority.relayGrants=false", *only)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("relayGrants must be a boolean", result.stderr)


if __name__ == "__main__":
    unittest.main()
