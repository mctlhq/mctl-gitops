"""Render the labs pilot as Argo CD does. Run from the repository root."""
import subprocess
import unittest

import yaml


BASE = "platform-gitops/helm-charts/base-service"
VALUES = "platform-gitops/services/labs/streamline-pilot/values.yaml"
HOST = "streamline.mctl.ai"
RELEASE = "labs-streamline-pilot"
PATHS = {
    "/streamline/mcp",
    "/.well-known/oauth-protected-resource",
    "/.well-known/oauth-protected-resource/streamline/mcp",
    "/.well-known/oauth-authorization-server",
    "/authorize",
    "/oauth/token",
    "/approve",
    "/device",
}


class PilotTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        rendered = subprocess.check_output([
            "helm", "template", RELEASE, BASE, "--namespace", "labs", "-f", VALUES
        ])
        cls.objects = list(yaml.safe_load_all(rendered))

    def one(self, kind):
        matches = [o for o in self.objects if o["kind"] == kind]
        self.assertEqual(len(matches), 1, kind)
        self.assertEqual(matches[0]["metadata"].get("namespace", "labs"), "labs")
        return matches[0]

    def test_exact_routes(self):
        self.assertCountEqual(
            [obj["kind"] for obj in self.objects],
            ["ConfigMap", "Service", "Deployment", "Ingress", "Middleware",
             "ServiceAccount", "SecretStore", "ExternalSecret"],
        )
        ingress = self.one("Ingress")
        spec = ingress["spec"]
        self.assertNotIn("defaultBackend", spec)
        self.assertEqual(spec["ingressClassName"], "traefik")
        self.assertEqual(spec["tls"], [{"hosts": [HOST], "secretName": "streamline-pilot-tls"}])
        self.assertEqual(len(spec["rules"]), 1)
        rule = spec["rules"][0]
        self.assertEqual(rule["host"], HOST)
        service = self.one("Service")
        self.assertEqual(service["spec"]["type"], "ClusterIP")
        self.assertEqual(service["spec"]["ports"], [
            {"port": 8080, "targetPort": "http", "name": "http", "protocol": "TCP"}
        ])
        backend = {"service": {"name": service["metadata"]["name"], "port": {"number": 8080}}}
        paths = rule["http"]["paths"]
        self.assertCountEqual([entry["path"] for entry in paths], PATHS)
        for entry in paths:
            self.assertEqual(entry["pathType"], "Exact", entry["path"])
            self.assertEqual(entry["backend"], backend, entry["path"])

    def test_middleware(self):
        annotations = self.one("Ingress")["metadata"]["annotations"]
        middleware = self.one("Middleware")
        self.assertEqual(annotations["cert-manager.io/cluster-issuer"], "letsencrypt-prod")
        self.assertEqual(
            annotations["traefik.ingress.kubernetes.io/router.middlewares"],
            "labs-" + middleware["metadata"]["name"] + "@kubernetescrd",
        )
        self.assertEqual(middleware["spec"]["rateLimit"], {
            "average": 10, "period": "1s", "burst": 20,
            "sourceCriterion": {"requestHeaderName": "CF-Connecting-IP"},
        })

    def test_mctl_owner_login_requires_both_secret_keys(self):
        container, = self.one("Deployment")["spec"]["template"]["spec"]["containers"]
        self.assertFalse(container.get("envFrom"))
        env = {entry["name"]: entry for entry in container["env"]}
        self.assertEqual(len(env), len(container["env"]))
        self.assertEqual(sorted(env), [
            "MCTL_OIDC_CLIENT_ID", "MCTL_OWNER_BINDING",
            "STREAMLINE_AUTHORITY_HOST", "STREAMLINE_DIRECT_CHANGES",
            "STREAMLINE_RENEWABLE",
        ])
        for key in ("MCTL_OIDC_CLIENT_ID", "MCTL_OWNER_BINDING"):
            self.assertEqual(env[key]["valueFrom"], {"secretKeyRef": {
                "name": "streamline-pilot-oidc-zitadel", "key": key,
            }})
        self.assertEqual(env["STREAMLINE_RENEWABLE"]["value"], "1")
        self.assertEqual(env["STREAMLINE_AUTHORITY_HOST"]["value"],
                         "authority.mctl-streamline-authority.svc")

    def test_authority_client_certificate_comes_from_its_own_store(self):
        store = self.one("SecretStore")
        auth = store["spec"]["provider"]["vault"]["auth"]["kubernetes"]
        self.assertEqual(store["metadata"]["name"], "streamline-vault")
        self.assertEqual(auth["role"], "streamline-relay")
        self.assertEqual(auth["serviceAccountRef"], {"name": "streamline-secrets"})
        self.assertFalse(self.one("ServiceAccount")["automountServiceAccountToken"])
        external = self.one("ExternalSecret")["spec"]
        self.assertEqual(external["secretStoreRef"], {"kind": "SecretStore", "name": "streamline-vault"})
        self.assertEqual(external["target"]["name"], "streamline-relay-client")
        self.assertEqual(
            sorted((d["secretKey"], d["remoteRef"]["key"], d["remoteRef"]["property"])
                   for d in external["data"]),
            [(k, "streamline/relay-client", k) for k in ("ca.crt", "tls.crt", "tls.key")],
        )
        pod = self.one("Deployment")["spec"]["template"]["spec"]
        self.assertNotIn("serviceAccountName", pod)
        volume, = [v for v in pod["volumes"] if v["name"] == "authority"]
        self.assertEqual(volume["secret"]["secretName"], "streamline-relay-client")
        self.assertEqual(volume["secret"]["defaultMode"], 0o440)
        mount, = [m for m in pod["containers"][0]["volumeMounts"] if m["name"] == "authority"]
        self.assertEqual(mount, {"name": "authority", "mountPath": "/authority", "readOnly": True})

    def test_grants_volume_is_private_and_restricted(self):
        pod = self.one("Deployment")["spec"]["template"]["spec"]
        self.assertEqual(pod["securityContext"], {
            "fsGroup": 65532, "fsGroupChangePolicy": "OnRootMismatch",
            "seccompProfile": {"type": "RuntimeDefault"},
        })
        volume, = [v for v in pod["volumes"] if v["name"] == "grants"]
        self.assertEqual(volume["persistentVolumeClaim"], {"claimName": "streamline-grants"})
        mount, = [m for m in pod["containers"][0]["volumeMounts"] if m["name"] == "grants"]
        self.assertEqual(mount, {"name": "grants", "mountPath": "/state", "subPath": "state"})
        init, = pod["initContainers"]
        self.assertEqual(init["securityContext"], {
            "allowPrivilegeEscalation": False, "capabilities": {"drop": ["ALL"]},
            "readOnlyRootFilesystem": True, "runAsNonRoot": True,
            "runAsUser": 65532, "runAsGroup": 65532,
        })
        self.assertRegex(init["image"], r"@sha256:[0-9a-f]{64}$")
        for line in ('chmod g-s "$dir"', 'chmod 0700 "$dir"', 'chmod 0600 "$db"'):
            self.assertIn(line, init["args"][0])

    def test_renewable_mode_refuses_the_image_without_a_poller(self):
        result = subprocess.run([
            "helm", "template", RELEASE, BASE, "--namespace", "labs", "-f", VALUES,
            "--set", "image.digest=sha256:dd97495b9cb2c3d6d27bb2abc5713c76d10526bb6e5e65ce122eeaa4f2859964",
        ], text=True, capture_output=True, check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("authority-poller", result.stderr)

    def test_authority_is_enabled_before_the_relay_depends_on_it(self):
        # The pod mounts the streamline-grants claim, which only root-app makes,
        # and Recreate takes the old pod down first: both switches must be set
        # no later than this change.
        with open("platform-gitops/bootstrap/values.yaml", encoding="utf-8") as f:
            cfg = yaml.safe_load(f).get("streamlineAuthority") or {}
        self.assertIs(cfg.get("enabled"), True)
        self.assertIs(cfg.get("relayGrants"), True)

    def test_single_session_owner_and_internal_probes(self):
        deployment = self.one("Deployment")["spec"]
        # Stopped, together with the authority it depends on.
        self.assertEqual(deployment["replicas"], 0)
        with open("platform-gitops/bootstrap/values.yaml", encoding="utf-8") as f:
            self.assertIs(yaml.safe_load(f)["streamlineAuthority"]["stopped"], True)
        self.assertEqual(deployment["strategy"], {"type": "Recreate"})
        template = deployment["template"]
        selector = self.one("Service")["spec"]["selector"]
        self.assertEqual(selector["app.kubernetes.io/instance"], RELEASE)
        for key, value in selector.items():
            self.assertEqual(template["metadata"]["labels"][key], value)
        container, = template["spec"]["containers"]
        self.assertIn({"containerPort": 8080, "name": "http", "protocol": "TCP"}, container["ports"])
        for probe, path in (("readinessProbe", "/readyz"), ("livenessProbe", "/healthz")):
            self.assertEqual(container[probe]["httpGet"], {"port": "http", "path": path})


if __name__ == "__main__":
    unittest.main()
