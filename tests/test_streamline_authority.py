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
            "Namespace", "NetworkPolicy", "Service", "Deployment",
            "PersistentVolumeClaim", "PersistentVolumeClaim",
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
        policy = specs["NetworkPolicy"]
        self.assertEqual(policy["podSelector"]["matchLabels"], deploy["template"]["metadata"]["labels"])
        self.assertEqual(policy["ingress"], [{
            "from": [{"namespaceSelector": {"matchLabels": {"kubernetes.io/metadata.name": "labs"}},
                      "podSelector": {"matchLabels": {"app.kubernetes.io/instance": "labs-streamline-pilot"}}}],
            "ports": [{"protocol": "TCP", "port": 9443}],
        }])
        for obj in objects:
            if obj["kind"] == "PersistentVolumeClaim":
                self.assertEqual(obj["spec"]["accessModes"], ["ReadWriteOncePod"])
            if obj["kind"] in ("Namespace", "PersistentVolumeClaim"):
                self.assertEqual(obj["metadata"]["annotations"]["argocd.argoproj.io/sync-options"],
                                 "Prune=false,Delete=false")
