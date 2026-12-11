"""The agent onExit incident leg talks to mctl-api over the internal Service.

#3279 row M5: the four cwft-mctl-agents-* notify-telegram templates read
MCTL_API_URL from ConfigMap mctl-platform-config, never from a public host,
and a failed call is logged as ERROR but does not fail the step.
"""
import os
import pathlib
import re
import subprocess
import sys
import tempfile

import yaml

DIR = pathlib.Path("platform-gitops/argo-workflows/cluster-templates")
NAMES = ["implement", "investigate", "run", "shepherd"]
FAILURES = []


def check(name, cond, detail=""):
    if cond:
        print(f"ok   {name}")
    else:
        print(f"FAIL {name} {detail}")
        FAILURES.append(name)


def load(n):
    doc = yaml.safe_load((DIR / f"cwft-mctl-agents-{n}.yaml").read_text())
    return next(t for t in doc["spec"]["templates"] if t["name"] == "notify-telegram")


def run(src, status, code, api_url, extra=None):
    with tempfile.TemporaryDirectory() as d:
        tmp = pathlib.Path(d)
        b = tmp / "bin"
        b.mkdir()
        (b / "apk").write_text("#!/bin/sh\nexit 0\n")
        (b / "curl").write_text(
            '#!/bin/sh\necho "$*" >> "$CURL_LOG"\n'
            'case "$*" in *%{http_code}*) printf "%s" "$CURL_CODE";; esac\n')
        for p in b.iterdir():
            p.chmod(0o755)
        env = dict(os.environ)
        env.update(PATH=f"{b}:{env['PATH']}", CURL_LOG=str(tmp / "curl.log"),
                   CURL_CODE=code, WORKFLOW_STATUS=status, MCTL_TOKEN="t",
                   MCTL_API_URL=api_url, WORKFLOW_NAME="wf", WORKFLOW_DURATION="1",
                   WORKFLOW_SERVICE="", WORKFLOW_SLUG="", WORKFLOW_DRY_RUN="false",
                   WORKFLOW_ACTIVITY="yes", SHEPHERD_STATUS="succeeded",
                   WORKFLOW_DEGRADED_APPS_UNFILTERED="",
                   WORKFLOW_TEMPLATE_KIND="x")
        env.pop("TG_BOT_TOKEN", None)
        (tmp / "in/commit").mkdir(parents=True)
        (tmp / "in/commit/activity").write_text("yes")
        (tmp / "in/commit/transitions.txt").write_text("")
        (tmp / "in/shepherd").mkdir()
        (tmp / "in/shepherd/shepherd_status").write_text("succeeded")
        (tmp / "out").mkdir()
        s = src.replace("/tmp/onexit", f"{tmp}/out").replace("/onexit/", f"{tmp}/in/")
        r = subprocess.run(["sh", "-c", s], env=env, capture_output=True, text=True)
        log = tmp / "curl.log"
        calls = log.read_text().splitlines() if log.exists() else []
        return r, calls


for n in NAMES:
    t = load(n)
    src = t["script"]["source"]
    env = {e["name"]: e for e in t["script"]["env"]}
    ref = env.get("MCTL_API_URL", {}).get("valueFrom", {}).get("configMapKeyRef")
    check(f"{n}: MCTL_API_URL configMapKeyRef, not optional",
          ref == {"name": "mctl-platform-config", "key": "MCTL_API_URL"}, ref)
    check(f"{n}: no public mctl host", not re.search(r"https?://[a-z0-9.-]*\.mctl\.(ai|me|ru)/api/", src)
          and "api.mctl.ai" not in src)
    ends = re.findall(r'"\$\{MCTL_API_URL\}(/api/v1/[^"]+)"', src)
    check(f"{n}: both endpoints via MCTL_API_URL",
          sorted(ends) == ["/api/v1/incidents", "/api/v1/incidents/resolve-by-fingerprint"], ends)
    check(f"{n}: guard precedes first incident curl",
          0 <= src.find("ERROR: MCTL_API_URL is empty; incident leg not run")
          < src.find("${MCTL_API_URL}/api/v1/incidents"))
    check(f"{n}: no retry / insecure",
          not re.search(r"--retry|--insecure|\bcurl\b[^\n]* -k\b", src))

    r, _ = run(src, "Failed", "201", "")
    check(f"{n}: empty URL -> rc 1 with guard line",
          r.returncode == 1 and "ERROR: MCTL_API_URL is empty; incident leg not run" in r.stderr,
          (r.returncode, r.stderr))
    for status, label in (("Failed", "incident"), ("Succeeded", "resolve")):
        r, calls = run(src, status, "000", "http://api.internal:8080")
        inc = [c for c in calls if "api.internal:8080/api/v1/incidents" in c]
        check(f"{n}/{status}: 000 -> rc 0, ERROR line, one call",
              r.returncode == 0 and "ERROR: incident leg failed: http=000" in r.stderr
              and len(inc) == 1, (r.returncode, r.stderr, calls))
        r, calls = run(src, status, "200", "http://api.internal:8080")
        check(f"{n}/{status}: 2xx logs {label} http=200",
              r.returncode == 0 and f"{label} http=200" in r.stdout, (r.stdout, r.stderr))

if FAILURES:
    print(f"\n{len(FAILURES)} failure(s)")
    sys.exit(1)
print("\nall checks passed")
