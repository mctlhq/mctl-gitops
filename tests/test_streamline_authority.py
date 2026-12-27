"""Render the opt-in authority without applying resources or creating credentials."""
import atexit
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

import yaml

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import test_vault_policy_files as vault  # noqa: E402

CHART = "platform-gitops/bootstrap"
DIGEST = "sha256:" + "a" * 64
SECRETS = "streamlineAuthority.secrets=true"
ON = SECRETS + ",streamlineAuthority.enabled=true,streamlineAuthority.digest=" + DIGEST
SECRETS_DIR = pathlib.Path("platform-gitops/infra-components/data/streamline-authority-secrets")
SHARED = pathlib.Path("platform-gitops/infra-components/data/cnpg/shared")
MIGRATE_CHART = "platform-gitops/helm-charts/streamline-authority-migrate"
ROLE = "streamline_authority_reader"


def switches_off():
    """A copy of the chart without the live switches, so that turning one on in
    values.yaml does not change what these cases start from."""
    target = pathlib.Path(tempfile.mkdtemp()) / "bootstrap"
    shutil.copytree(CHART, target)
    values = target / "values.yaml"
    kept, skipping = [], False
    for line in values.read_text().splitlines(keepends=True):
        if line.startswith("streamlineAuthority:"):
            skipping = True
        elif skipping and line[:1] not in (" ", "#", "\n"):
            skipping = False
        if not skipping:
            kept.append(line)
    values.write_text("".join(kept))
    return str(target)


BASE = switches_off()
atexit.register(shutil.rmtree, str(pathlib.Path(BASE).parent), ignore_errors=True)


def render(*args):
    return subprocess.run(
        ["helm", "template", "root", BASE, "--namespace", "argocd", *args],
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

    def test_stopped_keeps_the_volumes_and_runs_no_pod(self):
        only = ["--show-only", "templates/mctl-platform/streamline-authority.yaml"]
        result = render("--set", ON + ",streamlineAuthority.relayGrants=true,streamlineAuthority.stopped=true", *only)
        self.assertEqual(result.returncode, 0, result.stderr)
        objects = list(yaml.safe_load_all(result.stdout))
        self.assertCountEqual([o["kind"] for o in objects], [
            "Namespace", "NetworkPolicy", "NetworkPolicy", "Service",
            "PersistentVolumeClaim", "PersistentVolumeClaim",
        ])
        self.assertCountEqual(
            [o["metadata"]["name"] for o in objects if o["kind"] == "PersistentVolumeClaim"],
            ["owner-history", "streamline-grants"])
        result = render("--set", ON, "--set-string", "streamlineAuthority.stopped=false", *only)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("stopped must be a boolean", result.stderr)

    def test_single_writer_and_private_ingress(self):
        result = render("--set", ON,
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
        base = ON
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

    def test_secrets_switch_comes_first_and_permits_the_namespace(self):
        def destinations(*flags):
            result = render(*flags, "--show-only", "templates/projects/project-default.yaml")
            self.assertEqual(result.returncode, 0, result.stderr)
            return {d["namespace"] for d in yaml.safe_load(result.stdout)["spec"]["destinations"]}

        self.assertNotIn("mctl-streamline-authority", destinations())
        self.assertIn("mctl-streamline-authority", destinations("--set", SECRETS))
        # The secrets step puts nothing into the namespace through root-app.
        result = render("--set", SECRETS)
        self.assertEqual(result.returncode, 0, result.stderr)
        objects = [o for o in yaml.safe_load_all(result.stdout) if o]
        self.assertEqual([o["metadata"]["name"] for o in objects
                          if o["metadata"].get("namespace") == "mctl-streamline-authority"], [])
        app = next(o for o in objects if o["metadata"]["name"] == "streamline-authority-secrets")
        self.assertEqual(app["kind"], "Application")
        self.assertEqual(app["spec"]["destination"]["namespace"], "mctl-streamline-authority")
        self.assertEqual(app["spec"]["source"]["path"], str(SECRETS_DIR))
        # Rollback drops the project destination in the sync that prunes this
        # Application, so it must not wait on a cascading delete.
        self.assertNotIn("finalizers", app["metadata"])
        bad = render("--set", "streamlineAuthority.enabled=true,streamlineAuthority.digest=" + DIGEST)
        self.assertNotEqual(bad.returncode, 0)
        self.assertIn("requires streamlineAuthority.secrets", bad.stderr)
        bad = render("--set-string", "streamlineAuthority.secrets=false")
        self.assertNotEqual(bad.returncode, 0)
        self.assertIn("secrets must be a boolean", bad.stderr)

    def test_secrets_come_from_the_dedicated_vault_prefix(self):
        objects = [o for f in sorted(SECRETS_DIR.glob("*.yaml")) for o in yaml.safe_load_all(f.read_text()) if o]
        self.assertCountEqual([o["kind"] for o in objects],
                              ["ServiceAccount", "SecretStore", "ExternalSecret", "ExternalSecret", "ExternalSecret"])
        for obj in objects:
            self.assertEqual(obj["metadata"]["namespace"], "mctl-streamline-authority")
        store = next(o for o in objects if o["kind"] == "SecretStore")
        self.assertEqual(store["metadata"]["name"], "streamline-vault")
        auth = store["spec"]["provider"]["vault"]["auth"]["kubernetes"]
        self.assertEqual((auth["role"], auth["serviceAccountRef"]["name"]),
                         ("streamline-authority", "streamline-secrets"))
        got, deletion = {}, {}
        for es in (o for o in objects if o["kind"] == "ExternalSecret"):
            self.assertEqual(es["spec"]["secretStoreRef"], {"kind": "SecretStore", "name": "streamline-vault"})
            target = es["spec"]["target"]
            deletion[target["name"]] = target.get("deletionPolicy")
            got[target["name"]] = {
                d["secretKey"]: (d["remoteRef"]["key"], d["remoteRef"]["property"])
                for d in es["spec"].get("data", [])}
            got[target["name"]].update(
                {"*": d["extract"]["key"] for d in es["spec"].get("dataFrom", [])})
        tls = "streamline/authority-tls"
        self.assertEqual(got, {
            "authority-policy": {
                "tls.crt": (tls, "tls.crt"), "tls.key": (tls, "tls.key"), "ca.crt": (tls, "ca.crt")},
            "authority-enrollment": {"*": "streamline/enrollment"},
            "authority-reader": {"dsn": ("streamline/reader", "dsn")},
        })
        # Every Secret the pod consumes is one of these.
        result = render("--set", ON, "--show-only", "templates/mctl-platform/streamline-authority.yaml")
        self.assertEqual(result.returncode, 0, result.stderr)
        deploy = next(o for o in yaml.safe_load_all(result.stdout)
                      if o["kind"] == "Deployment")["spec"]["template"]["spec"]
        sources = [s["secret"] for v in deploy["volumes"] if "projected" in v
                   for s in v["projected"]["sources"]]
        used = {s["name"] for s in sources}
        # Only the enrollment may vanish: deleting it has to revoke.
        self.assertEqual({s["name"] for s in sources if s.get("optional")}, {"authority-enrollment"})
        self.assertEqual(deletion["authority-enrollment"], "Delete")
        self.assertEqual(next(s["items"] for s in sources if s["name"] == "authority-enrollment"),
                         [{"key": "enrollment.json", "path": "enrollment.json"}])
        used |= {e["valueFrom"]["secretKeyRef"]["name"]
                 for e in deploy["containers"][0]["env"] if "valueFrom" in e}
        self.assertEqual(used, set(got))

    def test_vault_policies_grant_only_their_own_entries(self):
        expected = {
            "streamline-authority": {"authority-tls", "enrollment", "reader"},
            "streamline-db-creds": {"reader"},
            "streamline-relay": {"relay-client"},
        }
        files = sorted(vault.D.glob("vault-policy-*.hcl")) + sorted(vault.D.glob("vault-policy-*.hcl.tmpl"))
        mine = {"vault-policy-%s.hcl" % name for name in expected}
        self.assertTrue(mine <= {f.name for f in files})
        for f in files:
            rules = vault.parse_template(f) if f.suffix == ".tmpl" else vault.parse(f)
            rules = vault.canonical_rules(rules)
            name = f.name[len("vault-policy-"):].split(".")[0]
            if f.name in mine:
                self.assertCountEqual(
                    [(p, c) for p, c in rules],
                    [("secret/data/streamline/" + e, ["read"]) for e in expected[name]], f.name)
                continue
            # No other policy file may reach the prefix, through a glob either.
            for form in vault.GRANT_FORMS:
                for entry in ("authority-tls", "enrollment", "reader", "relay-client"):
                    path = "secret/%s/streamline/%s" % (form, entry)
                    hits = [p for p, c in rules if c != ["deny"] and vault.rule_matches(p, path)]
                    self.assertEqual(hits, [], "%s grants %s" % (f.name, path))

    def test_database_role_is_minimal_and_reaches_one_database(self):
        cluster = yaml.safe_load((SHARED / "cluster.yaml").read_text())["spec"]
        role = next(r for r in cluster["managed"]["roles"] if r["name"] == ROLE)
        for flag in ("inherit", "superuser", "createdb", "createrole", "replication", "bypassrls"):
            self.assertIs(role[flag], False, flag)
        self.assertNotIn("inRoles", role)
        hba = cluster["postgresql"]["pg_hba"]
        rule = "host mctl-api %s all scram-sha-256" % ROLE
        self.assertEqual([line for line in hba if ROLE in line], [rule])
        self.assertLess(hba.index(rule), hba.index("host all all 0.0.0.0/0 reject"))
        secrets = list(yaml.safe_load_all((SHARED / "secrets.yaml").read_text()))
        es = next(s for s in secrets if s and s["metadata"]["name"] == role["passwordSecret"]["name"])
        self.assertEqual(es["spec"]["secretStoreRef"], {"kind": "SecretStore", "name": "streamline-db-creds"})
        self.assertEqual(es["spec"]["target"]["template"]["metadata"]["labels"], {"cnpg.io/reload": "true"})
        self.assertEqual({d["remoteRef"]["key"] for d in es["spec"]["data"]}, {"streamline/reader"})
        stores = list(yaml.safe_load_all((SHARED / "secretstore.yaml").read_text()))
        store = next(s for s in stores
                     if s["kind"] == "SecretStore" and s["metadata"]["name"] == "streamline-db-creds")
        self.assertEqual(store["spec"]["provider"]["vault"]["auth"]["kubernetes"]["role"], "streamline-db-creds")

    def test_migration_is_a_separate_default_off_application(self):
        only = ("--show-only", "templates/mctl-platform/streamline-authority-migrate.yaml")
        for off in (render(), render("--set", ON)):
            self.assertEqual(off.returncode, 0, off.stderr)
            self.assertNotIn("name: streamline-authority-migrate", off.stdout)
        result = render("--set", "streamlineAuthority.migrate=true,streamlineAuthority.digest=" + DIGEST, *only)
        self.assertEqual(result.returncode, 0, result.stderr)
        objects = [o for o in yaml.safe_load_all(result.stdout) if o]
        self.assertEqual([o["kind"] for o in objects], ["Application"])
        spec = objects[0]["spec"]
        self.assertEqual(spec["destination"]["namespace"], "mctl-api")
        self.assertEqual(spec["syncPolicy"]["retry"], {"limit": 0})
        self.assertEqual(spec["source"]["path"], MIGRATE_CHART)
        self.assertEqual(spec["source"]["helm"]["parameters"], [{"name": "image.digest", "value": DIGEST}])
        for flags, message in [
            (["--set", "streamlineAuthority.migrate=true"], "pinned API digest"),
            (["--set-string", "streamlineAuthority.migrate=false"], "migrate must be a boolean"),
        ]:
            bad = render(*flags)
            self.assertNotEqual(bad.returncode, 0)
            self.assertIn(message, bad.stderr)

    def test_migration_job_uses_the_released_binary_then_grants(self):
        def chart(*args):
            return subprocess.run(["helm", "template", "m", MIGRATE_CHART, *args],
                                  text=True, capture_output=True, check=False)

        for args in ([], ["--set", "image.digest=latest"]):
            self.assertNotEqual(chart(*args).returncode, 0)
        result = chart("--set", "image.digest=" + DIGEST)
        self.assertEqual(result.returncode, 0, result.stderr)
        objects = {o["kind"]: o for o in yaml.safe_load_all(result.stdout)}
        self.assertEqual(sorted(objects), ["ConfigMap", "Job"])
        job = objects["Job"]
        self.assertEqual(job["metadata"]["annotations"]["argocd.argoproj.io/hook"], "PostSync")
        self.assertEqual(objects["ConfigMap"]["data"]["image-digest"], DIGEST)
        self.assertEqual(job["spec"]["backoffLimit"], 0)
        pod = job["spec"]["template"]["spec"]
        self.assertFalse(pod["automountServiceAccountToken"])
        wait, migrate = pod["initContainers"]
        # The wait step must connect exactly as the grants step does.
        self.assertEqual(wait["command"], ["bash", "/sql/wait-db.sh"])
        self.assertIn("psql ", objects["ConfigMap"]["data"]["wait-db.sh"])
        self.assertEqual(wait["env"][:-1], pod["containers"][0]["env"])
        self.assertEqual(migrate["image"], "ghcr.io/mctlhq/mctl-api@" + DIGEST)
        self.assertEqual(migrate["args"], ["--streamline-authority-migrate"])
        env = {e["name"]: e for e in migrate["env"]}
        self.assertNotIn("@", env["STREAMLINE_DIRECTORY_DB_URL"]["value"])
        for name, key in (("PGUSER", "DB_USER"), ("PGPASSWORD", "DB_PASSWORD")):
            self.assertEqual(env[name]["valueFrom"]["secretKeyRef"], {"name": "mctl-api-secrets", "key": key})
        grants, = pod["containers"]
        self.assertIn("@sha256:", grants["image"])
        sql = objects["ConfigMap"]["data"]["grants.sql"]
        self.assertEqual(sql.strip(), pathlib.Path(MIGRATE_CHART, "grants.sql").read_text().strip())
        # The job's pod must not be selected as an mctl-api replica.
        self.assertNotIn("mctl-api", json.dumps(job["spec"]["template"]["metadata"]["labels"]))


if __name__ == "__main__":
    unittest.main()
