"""Build the saved K3s plan in both workflow jobs, before the normal gates."""

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

TARGET = "module.kube-hetzner.terraform_data.control_plane_config"
SETTING = re.compile(r'^    etcd-snapshot-compress += "true"\n', re.MULTILINE)


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def inventory(plan):
    # Targeted plans omit unrelated resources. Reject changes even to dependencies.
    require(plan["format_version"] == "1.2" and plan["errored"] is False, "invalid plan")
    require(plan.get("resource_drift", []) == [] and plan.get("output_changes", {}) == {},
            "unexpected drift or outputs")
    require(isinstance(plan["resource_changes"], list), "missing resource list")
    changes = {}
    for resource in plan["resource_changes"]:
        address = resource["address"]
        change = resource["change"]
        require(isinstance(address, str) and address and address not in changes
                and resource["mode"] == "managed" and "previous_address" not in resource
                and "importing" not in change, "invalid, moved or imported resource")
        changes[address] = change
    return changes


def check_scope(baseline, candidate):
    before = inventory(baseline)
    after = inventory(candidate)
    require(before.keys() == after.keys(), "target dependencies changed")
    targets = [a for a in before if re.fullmatch(re.escape(TARGET) + r'\["[^"]+"\]', a)]
    require(len(targets) == 1, "expected one control plane")
    target = targets[0]
    for address, old in before.items():
        new = after[address]
        require(old["actions"] == ["no-op"] and old["before"] == old["after"],
                "pending changes without compression")
        require(new["before"] == old["before"], "state changed between plans")
        if address != target:
            require(new["actions"] == ["no-op"] and new["after"] == old["after"],
                    "unexpected dependency change")

    change = after[target]
    require(change["actions"] == ["delete", "create"]
            and change["replace_paths"] == [["triggers_replace"]]
            and change["after_unknown"] == {"id": True, "triggers_replace": {}},
            "expected a configuration replacement")
    old = change["before"].copy()
    new = change["after"].copy()
    require(old.pop("id"), "missing configuration ID")
    for item in (old, new):
        triggers = item["triggers_replace"]
        require(set(triggers) == {"config", "control_plane_id"}
                and triggers["control_plane_id"] and re.fullmatch("[a-f0-9]{40}", triggers["config"]),
                "invalid node or configuration digest")
    require(old["triggers_replace"]["config"] != new["triggers_replace"]["config"],
            "unchanged configuration")
    old["triggers_replace"] = dict(old["triggers_replace"], config=new["triggers_replace"]["config"])
    require(old == new, "change outside configuration digest")


def plan(directory, flags, output):
    with output.open("w") as log:
        subprocess.run(["tofu", "plan", "-no-color", "-input=false", *flags, "-out=tfplan"],
                       cwd=directory, stdout=log, check=True)
    return subprocess.check_output(["tofu", "show", "-json", "tfplan"], cwd=directory)


def build(scope, job):
    require(job in ("plan", "apply"), "unknown job")
    flags = ["-lock=false"] if job == "plan" else []
    if scope == "full":
        result = plan(Path.cwd(), flags, Path("plan.txt"))
        print(Path("plan.txt").read_text())
        return result

    require(scope == "etcd-compression", "unknown scope")
    require(os.environ.get("ALLOW_DESTROY") == "false"
            and os.environ.get("ALLOW_REPROVISION") == "true",
            "compression requires allow_reprovision only")
    flags.append("-target=" + TARGET)
    # The provider records a hash of the entire YAML. Prove the baseline is
    # converged by omitting just the opt-in line in a private root copy.
    source, count = SETTING.subn("", Path("kube.tf").read_text())
    require(count == 1, "expected one enabled compression setting")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "baseline"
        shutil.copytree(".", root, ignore=shutil.ignore_patterns(".terraform", "tfplan", "plan.json", "plan.txt"))
        (root / ".terraform").symlink_to(Path(".terraform").resolve())
        (root / "kube.tf").write_text(source)
        baseline = plan(root, flags, root / "plan.txt")
        candidate = plan(Path.cwd(), flags, Path("plan.txt"))
        check_scope(json.loads(baseline), json.loads(candidate))
        print("Verified compression-only configuration replacement. K3s will restart.")
        return candidate


if __name__ == "__main__":
    os.umask(0o077)
    try:
        Path("plan.json").write_bytes(build(os.environ["PLAN_SCOPE"], sys.argv[1]))
    except (KeyError, TypeError, AttributeError, json.JSONDecodeError):
        sys.exit("::error::Incomplete or invalid K3s plan")
    except ValueError as exc:
        sys.exit(f"::error::{exc}")
