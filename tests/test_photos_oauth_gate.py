#!/usr/bin/env python3
"""OAuth in Immich needs the verified e-mail gate in ZITADEL.

Immich 4.0.1 links a sign-in to a not yet linked account by e-mail and does
not check email_verified, and a ZITADEL user can change their own e-mail
without verifying it. While bootstrap/templates/data/photos.yaml has OAuth on,
helm-charts/zitadel-iac/iac/photos-verified-email.tf must refuse the immich
client an unverified address. The Action script is run with node.

This reads the declarations; it cannot see that the zitadel-iac Job applied
them.
"""
import json
import pathlib
import re
import subprocess
import sys

import yaml

ROOT = pathlib.Path(__file__).resolve().parent.parent
BOOTSTRAP = ROOT / "platform-gitops/bootstrap"
IAC = ROOT / "platform-gitops/helm-charts/zitadel-iac/iac"
CLIENT_ID = "${zitadel_application_oidc.immich.client_id}"


def oauth_enabled():
    out = subprocess.run(
        ["helm", "template", "root", str(BOOTSTRAP), "-f", str(BOOTSTRAP / "values.yaml")],
        check=True, capture_output=True, text=True,
    ).stdout
    app = next(d for d in yaml.safe_load_all(out)
               if d and d["kind"] == "Application" and d["metadata"]["name"] == "photos")
    values = yaml.safe_load(app["spec"]["sources"][0]["helm"]["values"])
    return values["immich"]["configuration"]["oauth"]["enabled"] is True


def block(text, kind, name):
    found = re.search(rf'^resource "{kind}" "{name}" \{{\n(.*?)^\}}', text, re.M | re.S)
    return found.group(1) if found else ""


def uncommented(text):
    """HCL without comments, so a commented-out reference does not count."""
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    return "\n".join(re.sub(r'("(?:\\.|[^"\\])*")|(?:#|//).*', lambda m: m.group(1) or "", line)
                     for line in text.split("\n"))


def refuses(script, client, user):
    """True if the Action throws for this client and user."""
    js = (f"{script}\nconst user = {json.dumps(user)};\n"
          f"const ctx = {{v1: {{application: {{getClientId: () => {json.dumps(client)}}}, getUser: () => user}}}};\n"
          "try { photosVerifiedEmail(ctx, {}); process.exit(0); }\n"
          "catch (e) { process.exit(e === 'e-mail not verified' ? 3 : 1); }\n")
    code = subprocess.run(["node", "-e", js], capture_output=True).returncode
    if code not in (0, 3):
        sys.exit(f"FAIL: the Action script did not run (node exit {code})")
    return code == 3


def problems(gate, argocd):
    gate, argocd = uncommented(gate), uncommented(argocd)
    action = block(gate, "zitadel_action", "photos_verified_email")
    if not action:
        return ["photos-verified-email.tf declares no zitadel_action photos_verified_email"]
    found = []
    if not re.search(r"^\s*allowed_to_fail\s*=\s*false\s*$", action, re.M):
        found.append("the Action is allowed to fail")
    if not re.search(r"^\s*for_each\s*=\s*local\.photos_user_orgs\s*$", action, re.M) or not all(
            re.search(rf"^\s*{org}\s*=\s*{ref}\s*$", gate, re.M)
            for org, ref in (("family", r"zitadel_org\.family\.id"), ("MCTL", r"local\.mctl_org_id"))):
        found.append("the Action is not declared in both organizations that hold Photos")
    family = block(gate, "zitadel_trigger_actions", "photos_verified_email_family")
    if ('"TRIGGER_TYPE_PRE_USERINFO_CREATION"' not in family
            or 'zitadel_action.photos_verified_email["family"].id' not in family):
        found.append("the family organization does not run the Action on userinfo")
    mctl = r'^\s*each\.key == "MCTL" \? \[zitadel_action\.photos_verified_email\["MCTL"\]\.id\] : \[\],\s*$'
    if not re.search(mctl, block(argocd, "zitadel_trigger_actions", "argocd_groups"), re.M):
        found.append("the MCTL organization does not run the Action on userinfo")
    script = re.search(r"<<-EOT\n(.*?)^\s*EOT$", action, re.M | re.S)
    if not script or CLIENT_ID not in script.group(1):
        return found + ["the Action script is not scoped to the immich client"]
    script = script.group(1).replace(CLIENT_ID, "immich")
    for user in ({"human": {"isEmailVerified": False}}, {"human": {}}, {}, None):
        if not refuses(script, "immich", user):
            found.append(f"the Action lets this user in: {json.dumps(user)}")
    if refuses(script, "immich", {"human": {"isEmailVerified": True}}):
        found.append("the Action refuses a verified address")
    if refuses(script, "another-client", {"human": {"isEmailVerified": False}}):
        found.append("the Action refuses another application")
    return found


def main():
    if not oauth_enabled():
        print("ok: OAuth is off in Immich")
        return
    path = IAC / "photos-verified-email.tf"
    gate = path.read_text() if path.exists() else ""
    argocd = (IAC / "argocd.tf").read_text()
    found = problems(gate, argocd)
    if found:
        sys.exit("FAIL: OAuth is on in Immich, but " + "; ".join(found))

    mutations = {
        "no gate": ("", argocd),
        "allowed to fail": (gate.replace("allowed_to_fail = false", "allowed_to_fail = true"), argocd),
        "flag not checked": (gate.replace("isEmailVerified !== true", "isEmailVerified === null"), argocd),
        "no family trigger": (gate.replace('resource "zitadel_trigger_actions"', 'resource "removed"'), argocd),
        "not in the MCTL trigger": (gate, argocd.replace('zitadel_action.photos_verified_email["MCTL"].id', "")),
        "MCTL line commented out": (gate, argocd.replace('each.key == "MCTL" ?', '# each.key == "MCTL" ?')),
        "MCTL ID in a block comment": (gate, argocd.replace('[zitadel_action.photos_verified_email["MCTL"].id]',
                                                           '[/* zitadel_action.photos_verified_email["MCTL"].id */]')),
        "gated on another organization": (gate, argocd.replace('each.key == "MCTL" ?', 'each.key == "none" ?')),
        "family ID commented out": (gate.replace('[zitadel_action.photos_verified_email["family"].id]',
                                                 '[] # zitadel_action.photos_verified_email["family"].id'), argocd),
    }
    for name, (mutated_gate, mutated_argocd) in mutations.items():
        if (mutated_gate, mutated_argocd) == (gate, argocd) or not problems(mutated_gate, mutated_argocd):
            sys.exit(f"FAIL: the check does not notice: {name}")
    print(f"ok: OAuth is on and the verified e-mail gate is declared, {len(mutations)} mutations noticed")


if __name__ == "__main__":
    main()
