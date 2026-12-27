"""Immich creates an account at first sign-in only behind the ZITADEL gate.

With autoRegister on, every sign-in that ZITADEL lets through gets an account,
so the settings that decide who gets through are checked together with it.
"""

import json
import pathlib
import re
import subprocess
import unittest

import yaml

ROOT = pathlib.Path(__file__).resolve().parents[1]
BOOTSTRAP = ROOT / "platform-gitops/bootstrap"
TF = ROOT / "platform-gitops/helm-charts/zitadel-iac/iac/photos.tf"
GATE = TF.with_name("photos-verified-email.tf")

# Runs the action as ZITADEL would and prints whether the token was refused.
HARNESS = """
const user = JSON.parse(process.argv[1]), client = process.argv[2];
const ctx = {v1: {application: {getClientId: () => client}, getUser: () => user}};
try { photosVerifiedEmail(ctx, {}); console.log("allowed"); }
catch (e) { console.log(e === "e-mail not verified" ? "refused" : "error: " + e); }
"""


def gate(user, client="immich-id"):
    match = re.search(r"script\s*=\s*<<-EOT\n(.*?)\n\s*EOT\n", GATE.read_text(), re.S)
    script = match.group(1).replace("${zitadel_application_oidc.immich.client_id}", "immich-id")
    return subprocess.run(
        ["node", "-e", script + HARNESS, json.dumps(user), client],
        check=True, capture_output=True, text=True,
    ).stdout.strip()


def oauth_block():
    out = subprocess.run(
        ["helm", "template", "root", str(BOOTSTRAP), "-f", str(BOOTSTRAP / "values.yaml")],
        check=True, capture_output=True, text=True,
    ).stdout
    app = next(
        d for d in yaml.safe_load_all(out)
        if d and d["kind"] == "Application" and d["metadata"]["name"] == "photos"
    )
    found = []

    def walk(node):
        if isinstance(node, dict):
            if "oauth" in node:
                found.append(node["oauth"])
            node = list(node.values())
        if isinstance(node, list):
            for child in node:
                walk(child)
        elif isinstance(node, str) and "autoRegister" in node:
            walk(yaml.safe_load(node))

    walk(app["spec"])
    assert len(found) == 1, f"expected one oauth block, found {len(found)}"
    return found[0]


def resource(tf, kind, name):
    match = re.search(rf'^resource "{kind}" "{name}" \{{\n(.*?)^\}}', tf, re.M | re.S)
    return match.group(1) if match else ""


def problems(oauth, tf):
    found = []
    tf = re.sub(r"/\*.*?\*/", "", tf, flags=re.S)
    tf = re.sub(r"(?m)(#|//).*$", "", tf) if tf else tf
    if oauth.get("autoRegister") is not True:
        found.append("autoRegister is not true")
    if oauth.get("defaultStorageQuota") != 20:
        found.append("a new account has no 20 GiB quota")
    project = resource(tf, "zitadel_project", "photos")
    for flag in ("project_role_check", "has_project_check"):
        if not re.search(rf"^\s*{flag}\s*=\s*true$", project, re.M):
            found.append(f"the Photos project lacks {flag}")
    secret = resource(tf, "kubernetes_secret_v1_data", "photos_oidc")
    for trigger in ("photos_verified_email_family", "argocd_groups"):
        if f"zitadel_trigger_actions.{trigger}," not in secret:
            found.append(f"the client secret does not wait for {trigger}")
    return found


class AutoRegister(unittest.TestCase):
    def setUp(self):
        self.oauth = oauth_block()
        self.tf = TF.read_text()

    def test_accounts_are_created_behind_the_gate(self):
        self.assertEqual([], problems(self.oauth, self.tf))

    def test_each_loosened_setting_is_reported(self):
        for key, value in (("autoRegister", False), ("defaultStorageQuota", None)):
            self.assertTrue(problems({**self.oauth, key: value}, self.tf), key)
        for old, new in (
            ("project_role_check = true", "project_role_check = false"),
            ("has_project_check  = true", "has_project_check  = false"),
            ("zitadel_trigger_actions.photos_verified_email_family,\n    zitadel", "zitadel"),
        ):
            self.assertIn(old, self.tf)
            self.assertTrue(problems(self.oauth, self.tf.replace(old, new)), old)
        for dep in ("photos_verified_email_family", "argocd_groups"):
            line = f"    zitadel_trigger_actions.{dep},"
            self.assertIn(line, self.tf)
            for commented in (f"    # {line.strip()}", f"    // {line.strip()}", f"    /* {line.strip()} */"):
                self.assertTrue(problems(self.oauth, self.tf.replace(line, commented)), commented)

    def test_only_a_verified_address_reaches_registration(self):
        self.assertEqual("allowed", gate({"human": {"isEmailVerified": True}}))
        for user in (
            {"human": {"isEmailVerified": False}},
            {"human": {"isEmailVerified": "true"}},
            {"human": {}},
            {},
            None,
        ):
            self.assertEqual("refused", gate(user), user)
        self.assertEqual("allowed", gate({"human": {}}, "another-client"))


if __name__ == "__main__":
    unittest.main()
