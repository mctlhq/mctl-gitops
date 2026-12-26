#!/usr/bin/env python3
"""Keep the `!photos` deny entry in AppProjects `apps` and `platform`.

This only guards the two entries against removal, and catches another
AppProject that names namespace `photos` literally. It does not evaluate Argo
CD destination rules (globs, other deny entries); Argo CD enforces those.
"""
import copy
import pathlib
import subprocess
import sys

import yaml

ROOT = pathlib.Path(__file__).resolve().parent.parent
BOOTSTRAP = ROOT / "platform-gitops/bootstrap"
DENY = {"server": "https://kubernetes.default.svc", "namespace": "!photos"}


def problems(projects):
    found = [f"AppProject {name} lost the destination {DENY}"
             for name in ("apps", "platform")
             if DENY not in projects.get(name, [])]
    found += [f"AppProject {name} lists namespace photos"
              for name, destinations in projects.items()
              if name != "photos" and any(d.get("namespace") == "photos" for d in destinations)]
    return found


def main():
    out = subprocess.run(
        ["helm", "template", "root", str(BOOTSTRAP), "-f", str(BOOTSTRAP / "values.yaml")],
        check=True, capture_output=True, text=True,
    ).stdout
    projects = {d["metadata"]["name"]: d["spec"].get("destinations", [])
                for d in yaml.safe_load_all(out) if d and d["kind"] == "AppProject"}
    found = problems(projects)
    if found:
        sys.exit("FAIL: " + "; ".join(found))

    mutations = {
        "apps without the entry": lambda p: p["apps"].remove(DENY),
        "platform without the entry": lambda p: p["platform"].remove(DENY),
        "another project lists photos": lambda p: p["apps"].append({**DENY, "namespace": "photos"}),
    }
    for name, mutate in mutations.items():
        mutated = copy.deepcopy(projects)
        mutate(mutated)
        if not problems(mutated):
            sys.exit(f"FAIL: the check does not notice: {name}")
    print(f"ok: the photos deny entries are present, {len(mutations)} mutations noticed")


if __name__ == "__main__":
    main()
