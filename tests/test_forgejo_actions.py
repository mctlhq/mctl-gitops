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
expr = re.search(r"^\s*has_actions\s*=\s*(.*)$", tf, re.M).group(1)
# Evaluate the exact condition for each possible repository in one console call.
cases = [
    ({}, {}, False),
    ({"actions_pilot": "demo/ci"}, {}, False),
    ({"actions_pilot": "other/ci"}, {"synthetic": True}, False),
    ({"actions_pilot": "demo/ci"}, {"synthetic": "true"}, False),
    ({"actions_pilot": "demo/ci"}, {"synthetic": True, "branches": [{"name": "main"}]}, False),
    ({"actions_pilot": "demo/ci"}, {"synthetic": True, "branches": None}, False),
    ({"actions_pilot": "demo/ci"}, {"synthetic": True}, True),
    ({"actions_pilot": "demo/ci"}, {"synthetic": True, "branches": []}, True),
]
checks = []
for manifest, repo, expected in cases:
    actual = (expr.replace("local.m.", json.dumps(manifest) + ".")
              .replace("each.key", '"demo/ci"').replace("each.value.", json.dumps(repo) + "."))
    checks.append(f"({actual}) == {json.dumps(expected)}")
with tempfile.TemporaryDirectory() as tmp:
    result = subprocess.run(["tofu", "console", "-no-color"], cwd=tmp, text=True, check=True,
                            input="alltrue([" + ", ".join(checks) + "])\n", stdout=subprocess.PIPE)
assert result.stdout.strip() == "true", result.stdout
print("PASS Actions server, three repository defaults and eight pilot cases")
