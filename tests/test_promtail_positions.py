#!/usr/bin/env python3
"""Promtail can persist its positions across pod replacement (#1664).

Pins, on the bootstrap render of loki.yaml:
  - the volume mounted for positions is the node directory labelled for
    containers, not the chart default under /run;
  - the chart's log volumes are still there, since overriding the list
    replaces it;
  - the SELinux level is fixed, so a new pod can read the old pod's file;
  - the user is left to the chart default.

Run: python3 tests/test_promtail_positions.py   (needs helm, pyyaml)
"""
import pathlib
import subprocess

import yaml

ROOT = pathlib.Path(__file__).resolve().parents[1]
CHART = ROOT / "platform-gitops" / "bootstrap"
TEMPLATE = "templates/observability/loki.yaml"


def promtail_values():
    out = subprocess.run(["helm", "template", "t", str(CHART), "-f", str(CHART / "values.yaml"),
                          "--show-only", TEMPLATE], capture_output=True, text=True)
    if out.returncode != 0:
        raise SystemExit(f"helm template failed: {out.stderr.strip()}")
    for d in yaml.safe_load_all(out.stdout):
        if d and d.get("kind") == "Application" and d["metadata"]["name"] == "loki-stack":
            return yaml.safe_load(d["spec"]["source"]["helm"]["values"])["promtail"]
    raise SystemExit("loki-stack Application not rendered")


def main():
    values = promtail_values()
    volumes = {v["name"]: v.get("hostPath", {}) for v in values.get("defaultVolumes", [])}
    failures = []
    if volumes.get("run") != {"path": "/var/lib/promtail", "type": "DirectoryOrCreate"}:
        failures.append(f"positions volume is {volumes.get('run')}")
    for name, path in (("containers", "/var/lib/docker/containers"), ("pods", "/var/log/pods")):
        if volumes.get(name, {}).get("path") != path:
            failures.append(f"log volume {name} is {volumes.get(name)}")
    security = values.get("podSecurityContext", {})
    if security != {"seLinuxOptions": {"level": "s0"}}:
        failures.append(f"podSecurityContext override is {security}")
    if failures:
        raise SystemExit("FAIL: " + "; ".join(failures))
    print("OK: promtail positions volume and SELinux level")


if __name__ == "__main__":
    main()
