"""Exercise the bootstrap values and the actual repository expression with OpenTofu."""
import json
import re
import subprocess
import tempfile
from pathlib import Path

import yaml

root = Path(__file__).resolve().parents[1] / "platform-gitops"
app = (root / "bootstrap/templates/data/forgejo.yaml").read_text()
values = yaml.safe_load(app.split("  ignoreDifferences:", 1)[0])["spec"]["sources"][0]["helm"]["values"]
config = yaml.safe_load(values)["gitea"]["config"]
assert config["actions"]["ENABLED"] is True
for key in ("DEFAULT_REPO_UNITS", "DEFAULT_FORK_REPO_UNITS", "DEFAULT_MIRROR_REPO_UNITS"):
    assert "repo.actions" not in config["repository"][key].split(","), key
docs = yaml.safe_load_all((root / "infra-components/data/forgejo/reconcile.yaml").read_text())
tf = next(d["data"]["main.tf"] for d in docs if d and d["kind"] == "ConfigMap")
managed, pilot = tf.split('resource "forgejo_repository" "actions_pilot"')
assert re.search(r'has_actions\s*= false\s*$', managed.split('resource "forgejo_repository" "this"')[1], re.M)
assert 'for key, r in local.repos' in pilot and 'condition     = local.pilot_valid' in pilot
assert 'name               = "actions-smoke"' in pilot
settings = managed.rsplit("locals {", 1)[1].split("\n}", 1)[0]
each = re.search(r"^\s*for_each\s*=\s*(.*)$", pilot, re.M).group(1)
enable = re.search(r"^\s*has_actions\s*=\s*(.*)$", pilot, re.M).group(1)
opt = {"owner": "demo", "enabled": True}
cases = [
    (None, [], False),
    (opt, [], True),
    ({**opt, "enabled": False}, [], False),
    ({**opt, "enabled": "true"}, [], False),
    ({**opt, "owner": "missing"}, [], False),
    ({**opt, "branches": {}}, [], False),
    (opt, {}, False),
    (opt, [{"name": "seed"}], False),
    (opt, [{"name": "old", "branches": []}], False),
]
with tempfile.TemporaryDirectory() as tmp:
    variable = re.search(r'^variable "manifest" \{.*?^\}', tf, re.S | re.M).group(0)
    Path(tmp, "main.tf").write_text(variable + """
locals {
  m = jsondecode(var.manifest)
  orgs = { for o in local.m.orgs : o.name => o }
""" + settings + "\n}\n")
    for cfg, repos, expected in cases:
        manifest = {"orgs": [{"name": "demo", "repos": repos}]}
        if cfg is not None:
            manifest["actions_pilot"] = cfg
        result = subprocess.run(["tofu", "console", "-no-color", "-var", "manifest=" + json.dumps(manifest)],
                                cwd=tmp, text=True, check=True, input=(
                                    f"length({each}) == 1 && local.pilot_valid && ({enable})\n"
                                ), stdout=subprocess.PIPE)
        assert result.stdout.strip() == json.dumps(expected), (cfg, repos, result.stdout)
    print("PASS Actions server, repository defaults, permanent seed exclusion and nine pilot cases")

    # Keep state across evaluations. Exercise the same Terraform instance keys
    # and lifecycle with a built-in resource, without any Forgejo credentials.
    protect = re.search(r"^\s*prevent_destroy\s*=\s*true\s*$", pilot, re.M).group(0)
    with Path(tmp, "main.tf").open("a") as module:
        module.write(f"""
resource "terraform_data" "pilot" {{
  for_each = {each}
  input = {enable}
  lifecycle {{
    {protect}
    precondition {{
      condition = local.pilot_valid
      error_message = "invalid pilot"
    }}
  }}
}}
""")
    def plan(operation, cfg):
        manifest = {"orgs": [{"name": name, "repos": []} for name in ("demo", "other")]}
        if cfg is not None:
            manifest["actions_pilot"] = cfg
        args = ["tofu", operation, "-no-color", "-input=false", "-var", "manifest=" + json.dumps(manifest)]
        if operation == "apply":
            args.append("-auto-approve")
        return subprocess.run(args, cwd=tmp, text=True, capture_output=True)
    assert plan("plan", None).returncode == 0
    for malformed in ({"enabled": True}, {"enabled": False}, {}, "demo", {"owner": None},
                      {"owner": 12}, {"owner": " "}, {"owner": []}):
        refusal = plan("plan", malformed)
        assert refusal.returncode != 0 and "nonempty owner" in refusal.stderr, refusal.stderr
    print("PASS malformed pilot rejected even without prior state")
    assert plan("apply", opt).returncode == 0
    for change in (None, {**opt, "owner": "other"}):
        refusal = plan("plan", change)
        assert refusal.returncode != 0 and "prevent_destroy" in refusal.stderr, refusal.stderr
    disable = plan("apply", {**opt, "enabled": False})
    assert disable.returncode == 0 and "0 destroyed" in disable.stdout, disable.stderr
print("PASS pilot owner loss, removal and rename blocked, disable in place allowed")
