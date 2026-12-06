#!/usr/bin/env python3
"""shared-pg role refusals are counted from the Postgres log (#3242).

Pins, on the bootstrap render of loki.yaml:
  - a promtail match block selects the shared-pg postgres log streams;
  - its pattern extracts the role from a CNPG JSON log line, and does not match
    a logged statement that only quotes the phrase;
  - the counter is the one SharedPgRoleConnectionRefused reads, labelled by role;
  - lines replayed after a Promtail restart are dropped before they are counted.

Run: python3 tests/test_promtail_shared_pg_refusals.py   (needs helm, pyyaml)
"""
import json
import pathlib
import re
import subprocess
import sys

import yaml

ROOT = pathlib.Path(__file__).resolve().parents[1]
CHART = ROOT / "platform-gitops" / "bootstrap"
RULES = ROOT / "platform-gitops" / "infra-components" / "observability" / "vm-rules" / "shared-pg-alerts.yaml"
TEMPLATE = "templates/observability/loki.yaml"
COUNTER = "shared_pg_role_connection_refused_total"


def pipeline_stages():
    out = subprocess.run(["helm", "template", "t", str(CHART), "-f", str(CHART / "values.yaml"),
                          "--show-only", TEMPLATE], capture_output=True, text=True)
    if out.returncode != 0:
        raise SystemExit(f"helm template failed: {out.stderr.strip()}")
    for d in yaml.safe_load_all(out.stdout):
        if d and d.get("kind") == "Application" and d["metadata"]["name"] == "loki-stack":
            values = yaml.safe_load(d["spec"]["source"]["helm"]["values"])
            return values["promtail"]["config"]["snippets"]["pipelineStages"]
    raise SystemExit("loki-stack Application not rendered")


def log_line(message, **extra):
    record = {"user_name": "labs-x", "error_severity": "FATAL", **extra, "message": message}
    return json.dumps({"level": "info", "logger": "postgres", "msg": "record", "record": record},
                      separators=(",", ":"))


def main():
    blocks = [s["match"] for s in pipeline_stages()
              if "match" in s and 'namespace="platform-db"' in s["match"]["selector"]]
    if len(blocks) != 1:
        raise SystemExit(f"expected one platform-db match block, found {len(blocks)}")
    selector, stages = blocks[0]["selector"], blocks[0]["stages"]
    failures = []
    if 'container="postgres"' not in selector:
        failures.append("selector does not pin the postgres container")
    kinds = [next(iter(s)) for s in stages]
    drop = next((s["drop"] for s in stages if "drop" in s), {})
    if drop.get("older_than") != "30m" or "metrics" not in kinds or kinds.index("drop") > kinds.index("metrics"):
        failures.append("replayed old lines are not dropped before they are counted (#1664)")
    regex = next(s["regex"]["expression"] for s in stages if "regex" in s)
    labels = next((s["labels"] for s in stages if "labels" in s), {})
    metrics = next((s["metrics"] for s in stages if "metrics" in s), {})
    if "pg_role" not in labels:
        failures.append("pg_role is not promoted to a label, so the counter cannot name the role")
    if metrics.get(COUNTER, {}).get("source") != "pg_role":
        failures.append(f"{COUNTER} is not counted from pg_role")
    if COUNTER not in RULES.read_text():
        failures.append(f"no rule reads {COUNTER}")

    real = log_line('too many connections for role "labs-mctl-telegram"')
    m = re.search(regex, real)
    if not m or m.group("pg_role") != "labs-mctl-telegram":
        failures.append(f"pattern does not extract the role from: {real}")
    quoted = [
        log_line('duration: 1500.000 ms  statement: select \'"message":"too many connections for role "x""\''),
        log_line("duration: 1500.000 ms  statement: select 1",
                 query='too many connections for role "x"'),
        log_line('sorry, too many connections for role "x"'),
    ]
    for line in quoted:
        if re.search(regex, line):
            failures.append(f"pattern matches a line that is not a refusal: {line}")

    for f in failures:
        print(f"FAIL: {f}")
    if failures:
        return 1
    print("ok: shared-pg role refusals are counted per role")
    return 0


if __name__ == "__main__":
    sys.exit(main())
