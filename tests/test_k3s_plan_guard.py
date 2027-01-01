"""k3s-preview apply guard (.github/scripts/k3s-plan-guard.sh, #1534).

terraform.yml runs the guard on every plan it might apply. It only ever
meets a real plan during an apply of the preprod cluster, so a bug in it is
found by a destroyed node or a restarted control plane. This exercises it
against synthetic plans instead:

G1. A routine plan (local files created, the kubeconfig resource updated in
    place, kustomization re-run) passes.
G2. A replacement of terraform_data.control_plane_config / agent_config is
    refused, and passes only with ALLOW_REPROVISION=true. The guard before
    #1534 treated every terraform_data as bookkeeping and let this through.
G3. A delete of a server or a replace of the Hetzner SSH key is refused, and
    passes only with ALLOW_DESTROY=true. ALLOW_REPROVISION does not unlock it.
G4. A plan with no changes passes; an unreadable plan is refused, never
    read as "nothing to destroy".
G5. An allowed override reports a warning, never an ::error:: annotation,
    and never the all-clear line printed for a plan with nothing to allow.
G6. The two PLAN_PROJECTION copies in terraform.yml are identical. The digest
    comparison is the approval-integrity check, and a drift between them would
    refuse every apply as "something changed after approval".

No pytest, matching the plain `python3 tests/<file>.py` convention.

Run: python3 tests/test_k3s_plan_guard.py
"""
from __future__ import annotations

import copy
import json
import os
import runpy
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

import yaml

ROOT = Path(__file__).resolve().parent.parent
GUARD = ROOT / ".github/scripts/k3s-plan-guard.sh"


def rc(name: str, type_: str, actions: list[str], index=None) -> dict:
    address = f"module.kube-hetzner.{type_}.{name}"
    if index is not None:
        address += f"[{json.dumps(index)}]"
    change = {"address": address, "type": type_, "name": name, "change": {"actions": actions}}
    if index is not None:
        change["index"] = index
    return change


ROUTINE = [
    rc("kustomization_backup", "local_file", ["create"], 0),
    rc("kubeconfig", "local_sensitive_file", ["create"], 0),
    rc("kubeconfig", "ssh_sensitive_resource", ["update"]),
    rc("kustomization", "terraform_data", ["delete", "create"]),
    rc("server", "hcloud_server", ["no-op"]),
]


def run(plan, env: dict[str, str] | None = None) -> tuple[int, str]:
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "plan.json"
        path.write_text(plan if isinstance(plan, str) else json.dumps(plan))
        full_env = {k: v for k, v in os.environ.items() if not k.startswith("ALLOW_")}
        full_env.update(env or {})
        p = subprocess.run([str(GUARD), str(path)], env=full_env, capture_output=True, text=True)
        return p.returncode, p.stdout + p.stderr


def plan_of(changes: list[dict]) -> dict:
    return {"format_version": "1.2", "resource_changes": changes}


failures: list[str] = []


def expect(label: str, plan, want_rc: int, env: dict[str, str] | None = None, must_say: str = "") -> None:
    got, out = run(plan, env)
    if got != want_rc or (must_say and must_say not in out):
        failures.append(f"{label}: rc={got} (want {want_rc})\n{out}")


# G1
expect("G1 routine", plan_of(ROUTINE), 0)

# G2
for name in ("control_plane_config", "agent_config", "registries", "kubelet_config"):
    bad = plan_of(ROUTINE + [rc(name, "terraform_data", ["delete", "create"], "0-0-worker")])
    expect(f"G2 {name} refused", bad, 1, must_say=name)
    expect(f"G2 {name} allowed", bad, 0, {"ALLOW_REPROVISION": "true"})
    expect(f"G2 {name} not unlocked by allow_destroy", bad, 1, {"ALLOW_DESTROY": "true"})

# G3
for name, type_, actions in (
    ("server", "hcloud_server", ["delete"]),
    ("k3s", "hcloud_ssh_key", ["create", "delete"]),
    ("k3s", "hcloud_network", ["delete", "create"]),
):
    bad = plan_of(ROUTINE + [rc(name, type_, actions, 0)])
    expect(f"G3 {type_} refused", bad, 1, must_say=type_)
    expect(f"G3 {type_} allowed", bad, 0, {"ALLOW_DESTROY": "true"})
    expect(f"G3 {type_} not unlocked by allow_reprovision", bad, 1, {"ALLOW_REPROVISION": "true"})

# G4
expect("G4 no changes", {"format_version": "1.2"}, 0)
expect("G4 empty object", {}, 1, must_say="refusing")
expect("G4 resource_changes not a list", {"format_version": "1.2", "resource_changes": {}}, 1, must_say="refusing")
expect("G4 not JSON", "garbage", 1, must_say="refusing")

# G5
for env, bad in (
    ({"ALLOW_REPROVISION": "true"}, plan_of(ROUTINE + [rc("control_plane_config", "terraform_data", ["delete", "create"], "x")])),
    ({"ALLOW_DESTROY": "true"}, plan_of(ROUTINE + [rc("server", "hcloud_server", ["delete"], 0)])),
):
    got, out = run(bad, env)
    if got != 0 or "::error::" in out or "::warning::" not in out or "no destroy, no reprovision" in out:
        failures.append(f"G5 override {env}: rc={got}, want 0 with a warning and no error\n{out}")

# G6
wf = yaml.safe_load((ROOT / ".github/workflows/terraform.yml").read_text())
projections = {job: wf["jobs"][job]["env"].get("PLAN_PROJECTION") for job in ("plan", "apply")}
if not projections["plan"] or projections["plan"] != projections["apply"]:
    failures.append(f"G6 PLAN_PROJECTION differs between jobs: {projections}")

# G7. Even with restart approval, only the compression configuration delta
# is allowed. Exercise the validation used in both jobs without a backend.

planner = runpy.run_path(str(GUARD.with_name("k3s-plan.py")))
check_scope = planner["check_scope"]
target = rc("control_plane_config", "terraform_data", ["no-op"], "0-0-control")
dependency = rc("server", "hcloud_server", ["no-op"])
for resource in (target, dependency):
    resource["mode"] = "managed"
    resource["change"].update(before={"id": "1"}, after={"id": "1"})
triggers = {"config": "a" * 40, "control_plane_id": "1"}
for side in ("before", "after"):
    target["change"][side]["triggers_replace"] = triggers.copy()
baseline = dict(plan_of([target, dependency]), errored=False)
candidate = copy.deepcopy(baseline)
candidate["resource_changes"][0]["change"].update(
    actions=["delete", "create"], replace_paths=[["triggers_replace"]],
    after_unknown={"id": True, "triggers_replace": {}},
    after={"triggers_replace": dict(triggers, config="b" * 40)},
)
check_scope(baseline, candidate)


def reject(label, original, proposed):
    try:
        check_scope(original, proposed)
    except (ValueError, TypeError, KeyError, AttributeError):
        return
    failures.append(f"G7 accepted {label}")


for key, value in (
    ("errored", True), ("resource_changes", None), ("resource_changes", []),
    ("resource_drift", [dependency]), ("output_changes", {"other": {}}),
):
    reject(key, baseline, {**candidate, key: value})
reject("no replacement", baseline, baseline)
reject("pending baseline restart", candidate, candidate)
for mutation in ("node", "extra", "dependency", "duplicate", "missing", "unknown", "hash", "import"):
    bad = copy.deepcopy(candidate)
    items = bad["resource_changes"]
    change = items[0]["change"]
    if mutation == "node":
        change["after"]["triggers_replace"]["control_plane_id"] = "2"
    elif mutation == "extra":
        change["after"]["input"] = "unexpected"
    elif mutation == "dependency":
        items[1]["change"]["actions"] = ["update"]
    elif mutation == "duplicate":
        items.append(items[0])
    elif mutation == "missing":
        items.pop()
    elif mutation == "unknown":
        change["after_unknown"]["triggers_replace"]["config"] = True
    elif mutation == "hash":
        change["after"]["triggers_replace"]["config"] = "a" * 40
    elif mutation == "import":
        change["importing"] = {}
    reject(mutation, baseline, bad)

# G8. Both jobs must plan with the same fixed scope. Only the read-only
# job skips locking. No dispatch input can supply a resource address.
for job in ("plan", "apply"):
    steps = wf["jobs"][job]["steps"]
    step, = [step for step in steps if step["name"] == "Tofu Plan"]
    if step["run"] != f"python3 ../../.github/scripts/k3s-plan.py {job}":
        failures.append(f"G8 {job} bypasses the planner")
    if step["env"]["PLAN_SCOPE"] != "${{ github.event_name == 'push' && 'full' || inputs.scope }}":
        failures.append(f"G8 {job} unexpected scope")
    with tempfile.TemporaryDirectory() as tmp:
        previous = Path.cwd()
        try:
            os.chdir(tmp)
            Path(".terraform").mkdir()
            setting = '    etcd-snapshot-compress      = "true"\n'
            Path("kube.tf").write_text(setting)
            calls = []

            def fake_plan(directory, flags, output):
                output.write_text("")
                calls.append((flags.copy(), (directory / "kube.tf").read_text()))
                return json.dumps(baseline if len(calls) == 1 else candidate).encode()

            with patch.dict(planner["build"].__globals__, {"plan": fake_plan}):
                for scope, destroy, restart in (
                    ("-target=anything", "false", "true"),
                    ("etcd-compression", "true", "true"),
                    ("etcd-compression", "false", "false"),
                ):
                    with patch.dict(os.environ, ALLOW_DESTROY=destroy, ALLOW_REPROVISION=restart):
                        try:
                            planner["build"](scope, job)
                        except ValueError:
                            continue
                        failures.append(f"G8 {job} accepts unsafe inputs")
                with patch.dict(os.environ, ALLOW_DESTROY="false", ALLOW_REPROVISION="true"):
                    planner["build"]("etcd-compression", job)
                flags = ["-lock=false"] if job == "plan" else []
                targeted = flags + ["-target=module.kube-hetzner.terraform_data.control_plane_config"]
                if calls != [(targeted, ""), (targeted, setting)]:
                    failures.append(f"G8 {job} wrong target, locking or baseline")
                calls.clear()
                planner["build"]("full", job)
                if calls != [(flags, setting)]:
                    failures.append(f"G8 {job} affected full plan")
        finally:
            os.chdir(previous)

if failures:
    print("\n\n".join(failures))
    sys.exit(1)
print("k3s plan guard: all checks passed")
